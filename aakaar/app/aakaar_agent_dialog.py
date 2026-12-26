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

from gi.repository import GLib, GObject, Gio, Gtk, Adw, Pango

from aakaar import _, utils
from aakaar import aakaar_assistant as assistant
from aakaar import aakaar_mcp_state as state

from .aakaar_agent_common import EXAMPLE, AgentStatus, describe, setup_message

WIDTH = 540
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

        self.toasts = Adw.ToastOverlay()
        view = Adw.ToolbarView(content=self.toasts)
        view.add_top_bar(self._build_header())
        view.add_bottom_bar(self._build_footer(settings["enabled"]))
        self.set_child(view)

        self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14,
                            margin_top=12, margin_bottom=18, margin_start=20, margin_end=20)
        self.toasts.set_child(Gtk.ScrolledWindow(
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

        keep_text = _("Keep their changes without asking")
        self.keep_switch = Gtk.Switch(
            valign=Gtk.Align.CENTER,
            tooltip_text=_("You can still look at them and undo them. Aakaar asks if you have changes which are not saved"),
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
        settings = assistant.load_settings()
        page = self._add_page("api", _("Custom API"), _("Any OpenAI-compatible service, hosted or local"))

        self.url_row = Adw.EntryRow(title=_("Base URL"), text=settings["url"], input_purpose=Gtk.InputPurpose.URL)
        self.model_row = Adw.EntryRow(title=_("Model"), text=settings["model"])
        self.key_row = Adw.PasswordEntryRow(title=_("API Key (optional for local servers)"))
        if settings["url"]:
            self.key_row.set_text(assistant.load_key(settings["url"]))
        group = Adw.PreferencesGroup()
        for row in [self.url_row, self.model_row, self.key_row]:
            row.connect("changed", lambda row: row.remove_css_class("error"))
            group.add(row)
        page.append(group)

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

        self.remove_button = Gtk.Button(label=_("Remove"), visible=assistant.is_configured(),
                                        css_classes=["destructive-action"])
        self.remove_button.connect("clicked", self._on_remove_clicked)
        self.test_button = Gtk.Button(label=_("Test & Save"), css_classes=["suggested-action"])
        self.test_button.connect("clicked", self._on_test_clicked)
        buttons = Gtk.Box(spacing=8)
        for widget in [self.keyring, self.remove_button, self.test_button]:
            buttons.append(widget)
        page.append(buttons)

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

    def _on_test_clicked(self, button):
        url = self.url_row.get_text().strip().rstrip("/")
        model = self.model_row.get_text().strip()
        key = self.key_row.get_text().strip()

        for row, text in [(self.url_row, url), (self.model_row, model)]:
            (row.remove_css_class if text else row.add_css_class)("error")
        if not url:
            self._show_result(_("Enter the base URL, such as http://localhost:11434/v1"), "error")
            return
        if not model:
            self._show_result(_("Name the model to use"), "error")
            return

        def done(error):
            kept = True
            if error is None:
                try:
                    kept = assistant.save_settings(url, model, key)
                except (OSError, assistant.ServiceError) as e:
                    error = str(e)

            self.test_button.set_sensitive(True)
            self.remove_button.set_sensitive(True)
            if error is None:
                self.remove_button.set_visible(True)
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
                assistant.chat(url, key, model, [{"role": "user", "content": "Reply with OK."}], timeout=60)
            except assistant.ServiceError as e:
                GLib.idle_add(done, str(e))
            except Exception as e:
                # The buttons come back whatever happens
                GLib.idle_add(done, f"{type(e).__name__}: {e}")
            else:
                GLib.idle_add(done, None)

        self.test_button.set_sensitive(False)
        self.remove_button.set_sensitive(False)
        self._show_result(_("Trying…"))
        threading.Thread(target=test, daemon=True).start()

    def _on_remove_clicked(self, button):
        assistant.forget_settings()
        for row in [self.url_row, self.model_row, self.key_row]:
            row.set_text("")
        button.set_visible(False)
        self._show_result("")
        self.refresh_status()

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
        if self._timeout is None:
            self._timeout = GLib.timeout_add_seconds(1, self._on_timeout)

    def _on_unmap(self, widget):
        if self._timeout is not None:
            GLib.source_remove(self._timeout)
            self._timeout = None
