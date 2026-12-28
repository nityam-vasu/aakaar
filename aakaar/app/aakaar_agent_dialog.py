#
# Aakaar - Connect your agent (MCP) screen
#
# This library is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation;
# version 2.1 of the License.
#
# This library is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
# Lesser General Public License for more details.
#
# You should have received a copy of the GNU Lesser General Public
# License along with this library; if not, write to the Free Software
# Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston, MA  02110-1301  USA
#
# SPDX-License-Identifier: LGPL-2.1-only
#

import os
import re
import threading
from urllib.parse import urlparse

from gi.repository import GLib, GObject, Gio, Gtk, Adw, Pango

from aakaar import _, ngettext, utils
from aakaar import aakaar_assistant as assistant
from aakaar import aakaar_mcp_state as state
from aakaar.aakaar_providers import PROTOCOLS, AakaarModel, AakaarProvider, find_provider, get_providers

from .aakaar_agent_common import (
    EXAMPLE, AgentStatus, describe, get_effort_choices, get_effort_name, get_service_name, setup_message
)
from .aakaar_choice_page import AakaarChoicePage, Choice

WIDTH = 540
# An address of the user
CUSTOM = AakaarProvider("", "")
STEPS = 6


def caption(text, **kwargs):
    return Gtk.Label(label=text, xalign=0, wrap=True, css_classes=["dim-label", "caption-heading"], **kwargs)


def keep_options_whole(label):
    """Break lines before an option such as --root, not after its dashes"""
    attributes = Pango.AttrList()
    for match in re.finditer(r"(?<!\S)--[\w=-]+", text := label.get_text()):
        attribute = Pango.attr_allow_breaks_new(False)
        attribute.start_index = len(text[:match.start()].encode())
        attribute.end_index = len(text[:match.end()].encode())
        attributes.insert(attribute)
    label.set_attributes(attributes)


class CopyButton(Gtk.Button):
    """Says for a moment that it worked"""

    def __init__(self, text=None, **kwargs):
        super().__init__(valign=Gtk.Align.CENTER, **kwargs)
        self._text = text
        self._timeout = None
        self._show(False)

    def _show(self, copied):
        if self._text:
            self.set_label("✓ " + _("Copied") if copied else self._text)
        else:
            self.set_icon_name("object-select-symbolic" if copied else "edit-copy-symbolic")
        (self.add_css_class if copied else self.remove_css_class)("copied")

    def show_copied(self):
        def on_timeout():
            self._timeout = None
            self._show(False)
            return GLib.SOURCE_REMOVE

        if self._timeout is not None:
            GLib.source_remove(self._timeout)
        self._timeout = GLib.timeout_add_seconds(2, on_timeout)
        self._show(True)


class AakaarAgentDialog(Adw.Dialog):
    __gtype_name__ = "AakaarAgentDialog"

    def __init__(self, project_folder=None, **kwargs):
        super().__init__(title=_("Connect your agent"), follows_content_size=True, css_classes=["agent-dialog"], **kwargs)

        settings = state.load_settings()
        self.folder = project_folder or settings["folder"] or state.default_folder()
        self._steps = None
        self._project = None
        self._timeout = None

        view = Adw.ToolbarView()
        # Long lists to choose from are on a page of their own, which slides in
        self.navigation = Adw.NavigationView(hhomogeneous=True, vhomogeneous=True)
        self.navigation.add(Adw.NavigationPage(title=_("Connect your agent"), child=view))
        self.toasts = Adw.ToastOverlay(child=self.navigation)
        view.add_top_bar(self._build_header())
        view.add_bottom_bar(self._build_footer(settings["enabled"]))
        self.set_child(self.toasts)

        self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14,
                            margin_top=12, margin_bottom=18, margin_start=20, margin_end=20)
        view.set_content(Gtk.ScrolledWindow(
            child=Adw.Clamp(child=self.body, maximum_size=WIDTH, tightening_threshold=WIDTH),
            hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_width=True, propagate_natural_height=True,
        ))

        self._build_activity()
        self.stack = Adw.ViewStack()
        self.body.append(Adw.InlineViewSwitcher(stack=self.stack, homogeneous=True))
        self.body.append(self.stack)
        self._build_terminal()
        self._build_editor()
        self._build_api()
        self.stack.set_visible_child_name("api" if assistant.is_configured() else "terminal")

        self._update_folder()

        self.connect("map", self._on_map)
        self.connect("unmap", self._on_unmap)

    # Always there

    def _build_header(self):
        self.status_dot = Gtk.Box(valign=Gtk.Align.CENTER, css_classes=["status-dot"])
        self.status_label = Gtk.Label(ellipsize=Pango.EllipsizeMode.END, css_classes=["caption-heading"])
        self.status_pill = Gtk.Box(spacing=6, halign=Gtk.Align.CENTER, css_classes=["status-pill"])
        self.status_pill.append(self.status_dot)
        self.status_pill.append(self.status_label)

        title = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, valign=Gtk.Align.CENTER,
                        margin_top=8, margin_bottom=6)
        title.append(Gtk.Label(label=_("Connect your agent"), css_classes=["title-4"]))
        title.append(self.status_pill)

        header = Adw.HeaderBar(title_widget=title, centering_policy=Adw.CenteringPolicy.STRICT)
        self.folder_button = Gtk.MenuButton(
            icon_name="emblem-system-symbolic", tooltip_text=_("Folder agents can use"), valign=Gtk.Align.CENTER,
            popover=self._build_folder(), css_classes=["flat", "circular"],
        )
        header.pack_end(self.folder_button)
        return header

    def _build_folder(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, width_request=280,
                      margin_top=12, margin_bottom=12, margin_start=12, margin_end=12)
        box.append(Gtk.Label(label=_("Folder agents can use"), xalign=0, css_classes=["heading"]))
        box.append(Gtk.Label(label=_("Changing it also changes the MCP command and the JSON."),
                             xalign=0, wrap=True, max_width_chars=36, css_classes=["caption", "dim-label"]))

        self.folder_entry = Gtk.Entry(css_classes=["monospace"])
        self.folder_entry.update_property([Gtk.AccessibleProperty.LABEL], [_("Folder agents can use")])
        self.folder_entry.connect("activate", self._on_folder_apply)
        self.folder_entry.connect("changed", lambda e: self._show_folder_error(None))
        box.append(self.folder_entry)
        self.folder_error = Gtk.Label(xalign=0, wrap=True, max_width_chars=36, css_classes=["caption", "error"])
        box.append(self.folder_error)

        places = Gtk.Box(spacing=6)
        projects = os.path.join(os.path.expanduser("~"), "Projects")
        for folder in [state.default_folder()] + ([projects] if os.path.isdir(projects) else []):
            button = Gtk.Button(label=utils.friendly_homedir(folder), css_classes=["compact"])
            button.connect("clicked", lambda b, folder: self.folder_entry.set_text(folder), folder)
            places.append(button)
        button = Gtk.Button(label=_("Choose…"), css_classes=["compact"])
        button.connect("clicked", self._on_choose_clicked)
        places.append(button)
        box.append(places)

        self.folder_apply = Gtk.Button(label=_("Apply"), halign=Gtk.Align.END, css_classes=["suggested-action"])
        self.folder_apply.connect("clicked", self._on_folder_apply)
        box.append(self.folder_apply)

        popover = Gtk.Popover(child=box)
        popover.connect("show", lambda p: self.folder_entry.set_text(self.folder))
        self._show_folder_error(None)
        return popover

    def _build_footer(self, enabled):
        text = _("Allow agents to read and edit project files")
        self.enabled_switch = Gtk.Switch(
            active=enabled, valign=Gtk.Align.CENTER,
            tooltip_text=_("When off, connected agents can not read or change anything"),
        )
        self.enabled_switch.update_property([Gtk.AccessibleProperty.LABEL], [text])
        self.enabled_switch.connect("notify::active", self._on_enabled_changed)

        keep_text = _("Show their changes while they work")
        self.keep_switch = Gtk.Switch(
            valign=Gtk.Align.CENTER,
            tooltip_text=_("You can undo them. When off, Aakaar asks you each time they save"),
        )
        self.keep_switch.update_property([Gtk.AccessibleProperty.LABEL], [keep_text])
        self._settings = Gio.Settings(schema_id="io.github.nityam_vasu.Aakaar")
        self._settings.bind("keep-changes", self.keep_switch, "active", Gio.SettingsBindFlags.DEFAULT)
        self.enabled_switch.bind_property("active", self.keep_switch, "sensitive", GObject.BindingFlags.SYNC_CREATE)

        rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10,
                       margin_top=12, margin_bottom=12, margin_start=20, margin_end=20)
        for label, switch in ((text, self.enabled_switch), (keep_text, self.keep_switch)):
            row = Gtk.Box(spacing=12)
            row.append(Gtk.Label(label=label, xalign=0, hexpand=True, wrap=True))
            row.append(switch)
            rows.append(row)
        footer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        footer.append(Gtk.Separator())
        footer.append(rows)
        return footer

    # Once an agent changed something

    def _build_activity(self):
        self.activity_row = Adw.ExpanderRow(title=_("What it did"), use_markup=False, subtitle_lines=1)
        self.show_button = Gtk.Button(valign=Gtk.Align.CENTER)
        self.show_button.connect("clicked", self._on_show_clicked)
        self.activity_row.add_suffix(self.show_button)
        self._step_rows = []

        self.activity_group = Adw.PreferencesGroup(visible=False)
        self.activity_group.add(self.activity_row)
        self.body.append(self.activity_group)

    # The ways to connect

    def _add_page(self, name, title, text):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        page.append(caption(text))
        self.stack.add_titled(page, name, title)
        return page

    def _build_terminal(self):
        page = self._add_page("terminal", _("Terminal CLI"), _("Add Aakaar with your agent's MCP command"))
        self.command_label = self._add_code(page, _("MCP Command"), _("Copy command"), state.shell_command)

        self.message_button = CopyButton(_("Copy prompt"))
        self.message_button.connect("clicked", lambda b: self._copy(b, setup_message(self.folder)))
        row = Adw.ActionRow(title=_("Or let your agent configure itself"),
                            subtitle=_("Copies a one-line setup message you can paste into chat."))
        row.add_suffix(self.message_button)
        group = Adw.PreferencesGroup()
        group.add(row)
        page.append(group)
        self._add_example(page)

    def _build_editor(self):
        page = self._add_page("editor", _("Editor / Desktop"), _("Paste this into your editor's MCP settings"))
        self.config_label = self._add_code(page, _("mcpServers JSON"), _("Copy JSON"), state.host_config, 196)
        self._add_example(page)

    def _add_code(self, page, title, copy, get_text, height=-1):
        button = CopyButton(copy, css_classes=["compact"])
        button.connect("clicked", lambda b: self._copy(b, get_text(self.folder)))
        strip = Gtk.Box(margin_top=8, margin_bottom=8, margin_start=14, margin_end=10)
        strip.append(caption(title, hexpand=True))
        strip.append(button)

        label = Gtk.Label(xalign=0, yalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, selectable=True,
                          css_classes=["monospace"], margin_top=12, margin_bottom=12, margin_start=14, margin_end=14)
        label.copy_button = button

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["card"], overflow=Gtk.Overflow.HIDDEN)
        card.append(strip)
        card.append(Gtk.Separator())
        card.append(Gtk.ScrolledWindow(child=label, hscrollbar_policy=Gtk.PolicyType.NEVER,
                                       max_content_height=height, propagate_natural_height=True))
        page.append(card)
        return label

    def _add_example(self, page):
        page.append(caption(_("Restart your agent, then try:")))
        button = CopyButton(tooltip_text=_("Copy example prompt"), css_classes=["flat"])
        button.connect("clicked", lambda b: self._copy(b, EXAMPLE, folder=False))
        row = Adw.ActionRow(title=f"“{EXAMPLE}”", use_markup=False, title_lines=3)
        row.add_suffix(button)
        group = Adw.PreferencesGroup()
        group.add(row)
        page.append(group)

    def _build_api(self):
        page = self._add_page("api", _("Custom API"), _("A model of a provider, or one on your own computer"))

        # Those which were set up, to change between them
        self.services_group = Adw.PreferencesGroup()
        self._service_rows = []
        page.append(self.services_group)
        self.form_caption = caption(_("Add another one, or change one of them"))
        page.append(self.form_caption)

        self.provider_row = self._create_choice_row(_("Provider"), self._show_providers)
        self.protocol_row = Adw.ComboRow(
            title=_("Interface"), model=Gtk.StringList.new([_("OpenAI-compatible"), _("Anthropic-compatible")])
        )
        self.url_row = Adw.EntryRow(title=_("Base URL"), input_purpose=Gtk.InputPurpose.URL)
        self.key_row = Adw.PasswordEntryRow()
        # Which models there are can depend on the key
        self.key_row.connect("entry-activated", lambda row: self._show_models())
        self.model_row = self._create_choice_row(_("Model"), self._show_models)
        self.effort_row = Adw.ComboRow(title=_("Thinking"), subtitle=_("More takes longer, and can cost more"))
        self._efforts = []
        group = Adw.PreferencesGroup()
        for row in [self.provider_row, self.protocol_row, self.url_row, self.key_row, self.model_row, self.effort_row]:
            group.add(row)
        for row in [self.url_row, self.key_row]:
            row.connect("changed", lambda row: row.remove_css_class("error"))
        page.append(group)

        self.provider_page = AakaarChoicePage(
            _("Provider"), _("Search providers"), self._on_provider_chosen,
            lambda text: Choice(_("Custom"), _("Any other service, by its address"), CUSTOM),
        )
        # The servers which run on this computer, and what their models are
        self._local = {}
        self._show_provider_choices()
        self.model_page = AakaarChoicePage(
            _("Model"), _("Search models, or type a name"), self._on_model_chosen,
            lambda text: Choice(_("Use “{name}”").format(name=text), "", AakaarModel(text, text)) if text else None,
        )
        # The answers of the services, by address, key and interface
        self._models = {}
        self._asked = None

        self.result_spinner = Adw.Spinner()
        self.result_icon = Gtk.Image()
        self.result_label = Gtk.Label(xalign=0, wrap=True, hexpand=True)
        self.result = Gtk.Box(spacing=8, css_classes=["result"], visible=False)
        for widget in [self.result_spinner, self.result_icon, self.result_label]:
            self.result.append(widget)
        page.append(self.result)

        self.keyring = Gtk.Box(spacing=6, hexpand=True, valign=Gtk.Align.CENTER)
        self.keyring.append(Gtk.Image(icon_name="changes-prevent-symbolic", pixel_size=14, css_classes=["dim-label"]))
        self.keyring_label = Gtk.Label(css_classes=["caption", "dim-label"])
        self.keyring.append(self.keyring_label)
        self._show_keyring(assistant.Secret is not None)

        self.test_button = Gtk.Button(label=_("Test & Save"), css_classes=["suggested-action"])
        self.test_button.connect("clicked", self._on_test_clicked)
        buttons = Gtk.Box(spacing=8)
        for widget in [self.keyring, self.test_button]:
            buttons.append(widget)
        page.append(buttons)

        self._update_services()

    # The services which were set up

    def _update_services(self):
        for row in self._service_rows:
            self.services_group.remove(row)
        self._service_rows = []
        services, used = assistant.list_services(), assistant.load_settings()
        # A single one could be turned off without it
        group = Gtk.CheckButton()
        for service in services:
            check = Gtk.CheckButton(active=service == used, group=group, valign=Gtk.Align.CENTER)
            row = Adw.ActionRow(title=service["model"], use_markup=False, activatable_widget=check, title_lines=1,
                                subtitle=self._describe_service(service))
            check.connect("toggled", self._on_service_toggled, service)
            remove = Gtk.Button(icon_name="user-trash-symbolic", valign=Gtk.Align.CENTER, css_classes=["flat"],
                                tooltip_text=_("Remove"))
            remove.connect("clicked", lambda b, service: self._remove_service(service), service)
            row.add_prefix(check)
            row.add_suffix(remove)
            row.check, row.remove, row.group = check, remove, group
            self.services_group.add(row)
            self._service_rows.append(row)
        self.services_group.set_visible(bool(services))
        self.form_caption.set_visible(bool(services))
        self._show_service(used)

    def _describe_service(self, service):
        parts = [get_service_name(service)]
        if service["effort"]:
            parts.append(_("Thinking: {effort}").format(effort=get_effort_name(service["effort"])))
        return " · ".join(parts)

    def _on_service_toggled(self, check, service):
        if check.get_active():
            assistant.use_service(service["url"], service["model"])
            self._show_service(service)
            self.refresh_status()

    def _remove_service(self, service):
        assistant.remove_service(service["url"], service["model"])
        self._models.clear()
        self._update_services()
        self.refresh_status()

    def _show_service(self, service):
        """Fills in the form"""
        if not service["url"]:
            self._set_provider(None)
            return
        provider = find_provider(service["url"])
        # Older versions of Aakaar did not know the other interface
        self._set_provider(provider if provider and provider.protocol == service["protocol"] else CUSTOM)
        self.url_row.set_text(service["url"])
        self.protocol_row.set_selected(PROTOCOLS.index(service["protocol"]))
        self.key_row.set_text(assistant.load_key(service["url"]))
        efforts = service["efforts"]
        self._set_model(AakaarModel(
            service["model"], service["model"], service["protocol"], service["model_url"],
            None if efforts is None else tuple(efforts), service["max_tokens"], service["shows_thinking"],
        ), service["effort"])

    def _show_keyring(self, kept):
        self.keyring_label.set_label(_("Stored in system keyring") if kept else _("Kept until Aakaar is closed"))

    def _show_result(self, text, kind=None):
        """kind is success, error or None while it is not known yet"""
        for name in ["success", "error"]:
            (self.result.add_css_class if name == kind else self.result.remove_css_class)(name)
        self.result_spinner.set_visible(kind is None)
        self.result_icon.set_visible(kind is not None)
        self.result_icon.set_from_icon_name("object-select-symbolic" if kind == "success" else "dialog-warning-symbolic")
        self.result_label.set_label(text)
        self.result.set_visible(bool(text))

    def _create_choice_row(self, title, on_activated):
        row = Adw.ActionRow(title=title, activatable=True, use_markup=False, css_classes=["property"], subtitle_lines=1)
        row.add_suffix(Gtk.Image(icon_name="go-next-symbolic"))
        row.connect("activated", lambda row: on_activated())
        return row

    def _set_provider(self, provider):
        """CUSTOM is for an address of the user, None if nothing was chosen yet"""
        self.provider = provider
        self.provider_row.set_subtitle(provider.name or _("Custom") if provider else _("Choose one"))
        self.provider_row.remove_css_class("error")
        self.protocol_row.set_visible(provider is not None and not provider.url)
        self.protocol_row.set_selected(PROTOCOLS.index(provider.protocol) if provider else 0)
        self.url_row.set_visible(provider is not None and (not provider.url or provider.blank is not None))
        self.url_row.set_text(provider.url if provider else "")
        self.url_row.remove_css_class("error")
        needs_key = provider is None or (provider.url and not provider.is_local)
        self.key_row.set_title(_("API Key") if needs_key else _("API Key (optional for local servers)"))
        for row in [self.key_row, self.model_row]:
            row.set_sensitive(provider is not None)
        # The one before belongs to another service, and must not be sent to this one
        is_known = provider and any(service["url"] == provider.url for service in assistant.list_services())
        self.key_row.set_text(assistant.load_key(provider.url) if is_known else "")
        self._set_model(None)
        self._show_result("")

    def _set_model(self, model, effort=""):
        self.model = model
        self.model_row.set_subtitle(model.id if model else _("Choose one"))
        self.model_row.remove_css_class("error")
        self._efforts = get_effort_choices(model.efforts) if model else []
        self.effort_row.set_model(Gtk.StringList.new([get_effort_name(name) for name in self._efforts]))
        self.effort_row.set_selected(self._efforts.index(effort) if effort in self._efforts else 0)
        self.effort_row.set_visible(bool(self._efforts))

    def _get_effort(self):
        i = self.effort_row.get_selected()
        return self._efforts[i] if i < len(self._efforts) else ""

    def _show_provider_choices(self):
        sections = {"popular": _("Popular"), "local": _("On this computer"), "more": _("More")}
        choices = []
        for provider in get_providers():
            text = provider.host
            if provider in self._local:
                n = len(self._local[provider])
                text += " · " + (ngettext("{n} model", "{n} models", n).format(n=n) if n else _("Running"))
            choices.append(Choice(provider.name, text, provider, sections[provider.group]))
        if self._local:
            # What is there needs neither an account nor a key
            choices.sort(key=lambda choice: not choice.value.is_local)
        self.provider_page.show_choices(choices)

    def _find_local(self):
        def on_found(provider, models):
            if self._local.get(provider) != models:
                self._local[provider] = models
                self._show_provider_choices()
            return GLib.SOURCE_REMOVE

        assistant.find_local_models([provider for provider in get_providers() if provider.is_local], on_found)

    def _show_providers(self):
        self.provider_page.search.set_text("")
        self.navigation.push(self.provider_page)
        self._find_local()

    def _on_provider_chosen(self, provider):
        self.navigation.pop()
        if provider == self.provider:
            return
        self._set_provider(provider)
        if self.url_row.get_visible():
            self.url_row.grab_focus()
        else:
            (self.model_row if provider.is_local else self.key_row).grab_focus()

    def _get_protocol(self):
        return PROTOCOLS[self.protocol_row.get_selected()]

    def _get_url(self):
        return self.url_row.get_text().strip().rstrip("/")

    def _check_address(self):
        """If there is one which can be asked, and says what is wrong if not"""
        url = self._get_url()
        error = None
        if self.provider is None:
            self.provider_row.add_css_class("error")
            error = _("Choose a provider first")
        elif not url:
            error = _("Enter the base URL, such as http://localhost:11434/v1")
        else:
            try:
                assistant.check_url(url, self.key_row.get_text().strip())
            except assistant.ServiceError as e:
                error = str(e)
        if error:
            if self.provider:
                self.url_row.add_css_class("error")
            self._show_result(error, "error")
        return error is None

    def _show_models(self):
        """Asks the service which models it has, and shows them"""
        if not self._check_address():
            return
        self._show_result("")
        url, key, protocol = self._get_url(), self.key_row.get_text().strip(), self._get_protocol()
        name = self.provider.name or urlparse(url).netloc
        self.model_page.search.set_text("")
        if self.navigation.get_visible_page() is not self.model_page:
            self.navigation.push(self.model_page)

        asked = self._asked = (url, key, protocol)
        if asked in self._models:
            self._show_model_choices(name, self._models[asked])
            return
        self.model_page.show_loading(_("Asking {name} for its models…").format(name=name))

        def done(models, error):
            if error is None:
                self._models[asked] = models
            # Another one can be asked by now
            if asked == self._asked:
                if error is None:
                    self._show_model_choices(name, models)
                else:
                    self.model_page.show_message(error)
            return GLib.SOURCE_REMOVE

        def ask():
            try:
                GLib.idle_add(done, assistant.get_models(url, key, protocol), None)
            except assistant.ServiceError as e:
                text = _("{name} wants another key.").format(name=name) if key else _("{name} needs a key.").format(name=name)
                GLib.idle_add(done, None, f"{text}\n{e}" if e.code in (401, 403) else str(e))
            except Exception as e:
                GLib.idle_add(done, None, f"{type(e).__name__}: {e}")

        threading.Thread(target=ask, daemon=True).start()

    def _show_model_choices(self, name, models):
        if models:
            self.model_page.show_choices([Choice(model.name, model.id, model) for model in models])
        else:
            self.model_page.show_message(
                _("{name} does not say which models it has. Type the name of the one you want above.").format(name=name)
            )

    def _on_model_chosen(self, model):
        self.navigation.pop()
        self._set_model(model)
        self._show_result("")
        self.test_button.grab_focus()

    def _on_test_clicked(self, button):
        if not self._check_address():
            return
        url, key, model = self._get_url(), self.key_row.get_text().strip(), self.model
        if model is None:
            self.model_row.add_css_class("error")
            self._show_result(_("Choose the model to use"), "error")
            return

        details = {
            "name": self.provider.name, "protocol": model.protocol or self._get_protocol(), "effort": self._get_effort(),
            "efforts": model.efforts, "model_url": model.url, "max_tokens": model.max_tokens,
            "shows_thinking": model.shows_thinking,
        }

        def done(error):
            kept = True
            if error is None:
                try:
                    kept = assistant.save_settings(url, model.id, key, **details)
                except (OSError, assistant.ServiceError) as e:
                    error = str(e)

            self.test_button.set_sensitive(True)
            self.services_group.set_sensitive(True)
            if error is None:
                self._update_services()
                text = _("It works, saved. Press Agent at the top of a project to use it.") if kept else _(
                    "It works. There is no password store, so the key is forgotten when Aakaar is closed."
                )
                self._show_result(text, "success")
                self._show_keyring(kept and assistant.Secret is not None)
                self.refresh_status()
            else:
                self._show_result(error, "error")
            return GLib.SOURCE_REMOVE

        def test():
            try:
                messages = [{"role": "user", "content": "Reply with OK."}]
                assistant.chat(model.url or url, key, model.id, messages, timeout=120,
                               **assistant.get_chat_arguments(details))
            except assistant.ServiceError as e:
                GLib.idle_add(done, str(e))
            except Exception as e:
                # The buttons come back whatever happens
                GLib.idle_add(done, f"{type(e).__name__}: {e}")
            else:
                GLib.idle_add(done, None)

        self.test_button.set_sensitive(False)
        self.services_group.set_sensitive(False)
        self._show_result(_("Trying…"))
        threading.Thread(target=test, daemon=True).start()

    # Copying and the folder

    def _copy(self, button, text, folder=True):
        # The agent can not start without the folder
        if folder:
            try:
                os.makedirs(self.folder, exist_ok=True)
            except OSError as e:
                self.toasts.add_toast(Adw.Toast(title=_("Can not create the folder: {error}").format(error=e.strerror)))
                return

        self.get_clipboard().set(text)
        button.show_copied()
        self.toasts.add_toast(Adw.Toast(title=_("Copied")))

    def _update_folder(self):
        self.command_label.set_label(state.shell_command(self.folder))
        keep_options_whole(self.command_label)
        self.config_label.set_label(state.host_config(self.folder))
        self.refresh_status()

    def set_folder(self, folder):
        self.folder = folder
        state.save_settings(folder=folder)
        self._update_folder()

    def _show_folder_error(self, text):
        self.folder_error.set_label(text or "")
        self.folder_error.set_visible(bool(text))
        (self.folder_entry.add_css_class if text else self.folder_entry.remove_css_class)("error")

    def _on_folder_apply(self, widget):
        home = os.path.expanduser("~")
        folder = os.path.expanduser(self.folder_entry.get_text().strip())
        if not os.path.isabs(folder):
            self._show_folder_error(_("Write the whole path, such as {folder}").format(folder=state.default_folder()))
            return

        # One in the home folder is created when the command is copied. Others may be out of reach of the sandbox,
        # where creating them seems to work and the agent finds nothing
        folder = os.path.normpath(folder)
        new = not os.path.exists(folder) and os.path.commonpath([home, folder]) == home
        if not new and not os.path.isdir(folder):
            self._show_folder_error(_("There is no such folder here, find it with Choose…"))
            return

        self.set_folder(folder)
        self.folder_button.popdown()

    def _on_choose_clicked(self, button):
        self.folder_button.popdown()
        dialog = Gtk.FileDialog(modal=True, title=_("Folder agents can use"))
        if os.path.isdir(self.folder):
            dialog.set_initial_folder(Gio.File.new_for_path(self.folder))

        def on_done(dialog, result):
            try:
                folder = dialog.select_folder_finish(result)
            except GLib.Error:
                return
            if folder.get_path():
                self.set_folder(folder.get_path())

        dialog.select_folder(self.get_root(), None, on_done)

    # Status

    def _on_enabled_changed(self, switch, pspec):
        state.save_settings(enabled=switch.get_active())
        self.refresh_status()

    def refresh_status(self):
        info = AgentStatus()
        status, text = info.kind, info.text
        if status == "none":
            folder = utils.friendly_homedir(self.folder)
            status, text = "listening", _("Listening on {name} · {folder}").format(name="aakaar-mcp", folder=folder)

        self.status_pill.set_css_classes(["status-pill", status])
        if text != self.status_label.get_label():
            self.status_label.set_label(text)
            self.status_pill.set_tooltip_text(text)
        self.body.set_opacity(0.56 if status == "paused" else 1)
        self._update_activity(info.servers[-1] if info.servers else {})

    def _update_activity(self, server):
        steps = [describe(step) for step in reversed(server.get("recent") or [])][:STEPS]
        project = server.get("project")
        if (steps, project) == (self._steps, self._project):
            return

        self._steps, self._project = steps, project
        for row in self._step_rows:
            self.activity_row.remove(row)
        self._step_rows = [Adw.ActionRow(title=step, use_markup=False) for step in steps]
        for row in self._step_rows:
            self.activity_row.add_row(row)

        self.activity_group.set_visible(bool(steps))
        self.activity_row.set_subtitle(steps[0] if steps else "")
        self.show_button.set_visible(bool(project and os.path.isfile(project)))
        if project:
            self.show_button.set_label(_("Show {name}").format(name=os.path.basename(project)))

    def _on_show_clicked(self, button):
        window = self.get_root()
        self.close()
        window.activate_action("win.open_recent", GLib.Variant("s", self._project))

    def _on_timeout(self):
        self.refresh_status()
        return GLib.SOURCE_CONTINUE

    def _on_map(self, widget):
        assistant.check_service(10)
        self._find_local()
        if self._timeout is None:
            self._timeout = GLib.timeout_add_seconds(1, self._on_timeout)

    def _on_unmap(self, widget):
        if self._timeout is not None:
            GLib.source_remove(self._timeout)
            self._timeout = None
