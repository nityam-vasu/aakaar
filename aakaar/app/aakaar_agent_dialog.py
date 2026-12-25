#
# Aakaar - Agent connection (MCP) screen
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
import threading

from gi.repository import GLib, Gio, Gtk, Adw

from aakaar import _, utils
from aakaar import aakaar_assistant as assistant
from aakaar import aakaar_mcp_state as state

from .aakaar_agent_common import EXAMPLE, Activity, setup_message


def heading(text):
    return Gtk.Label(label=text, xalign=0, wrap=True, css_classes=["heading"])


class AakaarAgentDialog(Adw.Dialog):
    __gtype_name__ = "AakaarAgentDialog"

    def __init__(self, project_folder=None, **kwargs):
        super().__init__(title=_("Connect your agent"), content_width=620, content_height=720, **kwargs)

        settings = state.load_settings()
        self.folder = project_folder or settings["folder"] or state.default_folder()
        self._servers = None
        self._timeout = None

        self.toasts = Adw.ToastOverlay()
        view = Adw.ToolbarView(content=self.toasts)
        view.add_top_bar(Adw.HeaderBar())
        self.set_child(view)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, margin_bottom=24, margin_top=6)
        clamp = Adw.Clamp(child=box, maximum_size=540, margin_start=24, margin_end=24)
        self.toasts.set_child(Gtk.ScrolledWindow(child=clamp, hscrollbar_policy=Gtk.PolicyType.NEVER))

        self._build_connected(box)
        self._build_setup(box)
        self._build_advanced(box, settings)

        self.status_label = Gtk.Label(wrap=True, margin_top=12, margin_bottom=12)
        view.add_bottom_bar(self.status_label)

        self._update_folder()
        self.refresh_status()

        self.connect("map", self._on_map)
        self.connect("unmap", self._on_unmap)

    # Once connected

    def _build_connected(self, box):
        self.connected_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.append(self.connected_box)

        group = Adw.PreferencesGroup()
        self.agent_row = Adw.ActionRow(use_markup=False)
        self.agent_row.add_prefix(Gtk.Image(icon_name="object-select-symbolic", css_classes=["success"]))
        group.add(self.agent_row)
        self.connected_box.append(group)

        self.activity_title = heading(_("What it did"))
        self.connected_box.append(self.activity_title)
        self.activity = Activity()
        self.connected_box.append(self.activity)

        self.show_button = Gtk.Button(halign=Gtk.Align.START, css_classes=["suggested-action"])
        self.show_button.connect("clicked", self._on_show_clicked)
        self.connected_box.append(self.show_button)

        self.another = Gtk.ToggleButton(label=_("Connect another agent"), halign=Gtk.Align.START)
        self.another.connect("toggled", lambda b: self._update_visibility())
        self.connected_box.append(self.another)

    # Setting up

    def _build_setup(self, box):
        self.setup_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.append(self.setup_box)

        self.setup_box.append(Gtk.Label(
            label=_("Your AI builds the screen, you watch and adjust it here. Set this up once."),
            xalign=0, wrap=True, css_classes=["dim-label"],
        ))

        self.setup_box.append(heading(_("1. Where is your AI?")))
        self.choice = Adw.ToggleGroup(homogeneous=True)
        for name, label in [("terminal", _("Terminal")), ("app", _("Editor or app")), ("service", _("Service and key"))]:
            self.choice.add(Adw.Toggle(name=name, label=label))
        self.setup_box.append(self.choice)

        self.stack = Gtk.Stack(vhomogeneous=False)
        self.setup_box.append(self.stack)

        # A terminal
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        page.append(heading(_("2. Add Aakaar with its “add MCP server” command, ending in")))
        self.command_label = self._code(page, state.shell_command)
        message = Gtk.Button(label=_("Or copy one message and let the agent do it"), halign=Gtk.Align.START,
                             css_classes=["flat"])
        message.connect("clicked", lambda b: self._copy(setup_message(self.folder)))
        self.message_button = message
        page.append(message)
        self._add_example(page)
        self.stack.add_named(page, "terminal")

        # An editor or application
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        page.append(heading(_("2. Paste this into its MCP settings")))
        self.config_label = self._code(page, state.host_config)
        self._add_example(page)
        self.stack.add_named(page, "app")

        self._build_service()

        self.choice.connect("notify::active-name", lambda o, p: self._update_visibility())
        self.choice.set_active_name("service" if assistant.is_configured() else "terminal")

    def _code(self, page, get_text):
        label = Gtk.Label(xalign=0, wrap=True, wrap_mode=2, selectable=True, css_classes=["monospace"],
                          margin_top=12, margin_start=12, margin_end=12)
        button = Gtk.Button(label=_("Copy"), halign=Gtk.Align.END, css_classes=["suggested-action"],
                            margin_bottom=12, margin_end=12)
        button.connect("clicked", lambda b: self._copy(get_text(self.folder)))
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, css_classes=["card"])
        card.append(label)
        card.append(button)
        page.append(card)
        label.copy_button = button
        return label

    def _add_example(self, page):
        page.append(heading(_("3. Restart your agent, then ask it")))
        group = Adw.PreferencesGroup()
        row = Adw.ActionRow(title=f"“{EXAMPLE}”", use_markup=False, title_lines=3)
        button = Gtk.Button(icon_name="edit-copy-symbolic", tooltip_text=_("Copy"), valign=Gtk.Align.CENTER,
                            css_classes=["flat"])
        button.connect("clicked", lambda b: self._copy(EXAMPLE, folder=False))
        row.add_suffix(button)
        group.add(row)
        page.append(group)

    def _build_service(self):
        settings = assistant.load_settings()
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        page.append(heading(_("2. Where the service is")))
        page.append(Gtk.Label(
            label=_("Any service with an OpenAI compatible address, hosted or on this computer."),
            xalign=0, wrap=True, css_classes=["dim-label"],
        ))
        group = Adw.PreferencesGroup()
        self.url_row = Adw.EntryRow(title=_("Server address, such as http://localhost:11434/v1"), text=settings["url"])
        self.model_row = Adw.EntryRow(title=_("Model"), text=settings["model"])
        self.key_row = Adw.PasswordEntryRow(title=_("Key, most local servers need none"))
        if settings["url"]:
            self.key_row.set_text(assistant.load_key(settings["url"]))
        for row in [self.url_row, self.model_row, self.key_row]:
            group.add(row)
        page.append(group)
        page.append(Gtk.Label(
            label=_("Your requests and the names, texts and styles of your design are sent to this server, "
                    "which may charge you. The key is kept in the password store of your system."),
            xalign=0, wrap=True, css_classes=["caption"],
        ))

        buttons = Gtk.Box(spacing=8)
        self.test_button = Gtk.Button(label=_("Test and save"), css_classes=["suggested-action"])
        self.test_button.connect("clicked", self._on_test_clicked)
        self.remove_button = Gtk.Button(label=_("Remove"), sensitive=assistant.is_configured())
        self.remove_button.connect("clicked", self._on_remove_clicked)
        buttons.append(self.test_button)
        buttons.append(self.remove_button)
        page.append(buttons)
        self.service_result = Gtk.Label(xalign=0, wrap=True)
        page.append(self.service_result)
        page.append(Gtk.Label(
            label=_("Then open a project and press the agent button at the top to type what you want."),
            xalign=0, wrap=True,
        ))
        self.stack.add_named(page, "service")

    def _on_test_clicked(self, button):
        url = self.url_row.get_text().strip().rstrip("/")
        model = self.model_row.get_text().strip()
        key = self.key_row.get_text().strip()
        if not model:
            self.service_result.set_label(_("Name the model to use"))
            return

        def done(error):
            button.set_sensitive(True)
            if error is None:
                try:
                    kept = assistant.save_settings(url, model, key)
                except (OSError, assistant.ServiceError) as e:
                    error = str(e)
                else:
                    self.remove_button.set_sensitive(True)
                    error = _("It works, saved.") if kept else _(
                        "It works. There is no password store, so the key is forgotten when Aakaar is closed."
                    )
            self.service_result.set_label(error)
            return GLib.SOURCE_REMOVE

        def test():
            try:
                assistant.chat(url, key, model, [{"role": "user", "content": "Reply with OK."}], timeout=60)
            except assistant.ServiceError as e:
                GLib.idle_add(done, str(e))
            else:
                GLib.idle_add(done, None)

        button.set_sensitive(False)
        self.service_result.set_label(_("Trying…"))
        threading.Thread(target=test, daemon=True).start()

    def _on_remove_clicked(self, button):
        assistant.forget_settings()
        for row in [self.url_row, self.model_row, self.key_row]:
            row.set_text("")
        button.set_sensitive(False)
        self.service_result.set_label(_("Removed"))

    # Advanced

    def _build_advanced(self, box, settings):
        group = Adw.PreferencesGroup()
        box.append(group)

        self.enabled_row = Adw.SwitchRow(
            title=_("Allow agents"),
            subtitle=_("When off, connected agents can not read or change anything"),
            active=settings["enabled"],
        )
        self.enabled_row.connect("notify::active", self._on_enabled_changed)
        group.add(self.enabled_row)

        expander = Adw.ExpanderRow(title=_("Advanced"))
        group.add(expander)
        self.folder_row = Adw.ActionRow(title=_("Folder agents can use"), use_markup=False, subtitle_selectable=True)
        button = Gtk.Button(label=_("Change…"), valign=Gtk.Align.CENTER)
        button.connect("clicked", self._on_choose_clicked)
        self.folder_row.add_suffix(button)
        expander.add_row(self.folder_row)

    def _copy(self, text, folder=True):
        # The agent can not start without the folder
        if folder:
            try:
                os.makedirs(self.folder, exist_ok=True)
            except OSError as e:
                self.toasts.add_toast(Adw.Toast(title=_("Can not create the folder: {error}").format(error=e.strerror)))
                return

        self.get_clipboard().set(text)
        self.toasts.add_toast(Adw.Toast(title=_("Copied")))

    def _update_folder(self):
        self.folder_row.set_subtitle(utils.friendly_homedir(self.folder))
        self.command_label.set_label(state.shell_command(self.folder))
        self.config_label.set_label(state.host_config(self.folder))

    def set_folder(self, folder):
        self.folder = folder
        state.save_settings(folder=folder)
        self._update_folder()

    def _on_choose_clicked(self, button):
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

    def _on_enabled_changed(self, row, pspec):
        state.save_settings(enabled=row.get_active())
        self.refresh_status()

    def _update_visibility(self):
        server = self._servers[0][-1] if self._servers and self._servers[0] else None
        self.connected_box.set_visible(server is not None)
        self.set_title(_("Agent") if server else _("Connect your agent"))
        self.setup_box.set_visible(server is None or self.another.get_active())
        self.stack.set_visible_child_name(self.choice.get_active_name() or "terminal")

        if server is None:
            self.status_label.set_label(
                _("Ready, ask from the agent panel of a project") if assistant.is_configured()
                else _("Waiting for your agent… this changes by itself when it connects")
            )
        else:
            self.status_label.set_label("")

    def refresh_status(self):
        servers = state.list_servers()
        enabled = self.enabled_row.get_active()
        if (servers, enabled) != self._servers:
            self._servers = (servers, enabled)
            if servers:
                server = servers[-1]
                name = server.get("client") or _("Unknown agent")
                title = _("{name} is connected") if enabled else _("{name} is connected, blocked")
                self.agent_row.set_title(title.format(name=name))
                folder = utils.friendly_homedir(server.get("folder") or "")
                more = len(servers) - 1
                self.agent_row.set_subtitle(
                    _("{folder}, and {n} more").format(folder=folder, n=more) if more else folder
                )
                self.activity.set_steps(server.get("recent") or [])
                self.activity_title.set_visible(bool(self.activity.steps))
                project = server.get("project")
                self.show_button.set_visible(bool(project and os.path.isfile(project)))
                if project:
                    self.show_button.set_label(_("Show {name}").format(name=os.path.basename(project)))
        self._update_visibility()

    def _on_show_clicked(self, button):
        project = self._servers[0][-1].get("project")
        window = self.get_root()
        self.close()
        window.activate_action("win.open_recent", GLib.Variant("s", project))

    def _on_timeout(self):
        self.refresh_status()
        return GLib.SOURCE_CONTINUE

    def _on_map(self, widget):
        if self._timeout is None:
            self._timeout = GLib.timeout_add_seconds(1, self._on_timeout)

    def _on_unmap(self, widget):
        if self._timeout is not None:
            GLib.source_remove(self._timeout)
            self._timeout = None
