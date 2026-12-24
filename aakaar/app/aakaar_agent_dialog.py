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
import time

from gi.repository import GLib, Gio, Gtk, Adw

from aakaar import _, utils
from aakaar import aakaar_mcp_state as state


class AakaarAgentDialog(Adw.PreferencesDialog):
    __gtype_name__ = "AakaarAgentDialog"

    def __init__(self, project_folder=None, **kwargs):
        super().__init__(title=_("Agent Connection"), content_width=640, content_height=740, **kwargs)

        settings = state.load_settings()
        self.folder = project_folder or settings["folder"] or state.default_folder()
        self._status_rows = []
        self._servers = None
        self._timeout = None

        page = Adw.PreferencesPage()
        self.add(page)

        # Access
        group = Adw.PreferencesGroup(description=_("Let an AI agent build user interfaces for you"))
        page.add(group)

        self.enabled_row = Adw.SwitchRow(
            title=_("Allow agents"),
            subtitle=_("When off, connected agents can not read or change anything"),
            active=settings["enabled"],
        )
        self.enabled_row.connect("notify::active", self._on_enabled_changed)
        group.add(self.enabled_row)

        # Connection instructions
        group = Adw.PreferencesGroup(
            title=_("Connect an agent"),
            description=_("Add one of these to your agent once, as an MCP server. It starts Aakaar's part when needed."),
        )
        page.add(group)

        self.command_row = self._copy_row(group, _("Command, for agents in the terminal"), state.shell_command)
        self.config_row = self._copy_row(group, _("Settings (JSON), for other apps and editors"), state.host_config)

        # Scope
        group = Adw.PreferencesGroup(
            title=_("Where agents work"),
            description=_(
                "Through Aakaar, agents only open and save files in this folder. Copy the command or the settings "
                "again after changing it."
            ),
        )
        page.add(group)

        self.folder_row = Adw.ActionRow(title=_("Projects folder"), use_markup=False, subtitle_selectable=True)
        button = Gtk.Button(label=_("Change…"), valign=Gtk.Align.CENTER)
        button.connect("clicked", self._on_choose_clicked)
        self.folder_row.add_suffix(button)
        group.add(self.folder_row)

        # Status
        self.status_group = Adw.PreferencesGroup(title=_("Status"))
        page.add(self.status_group)

        self._update_folder()
        self.refresh_status()

        self.connect("map", self._on_map)
        self.connect("unmap", self._on_unmap)

    def _copy_row(self, group, title, get_text):
        row = Adw.ActionRow(title=title, use_markup=False, subtitle_lines=3, css_classes=["property"])
        button = Gtk.Button(
            icon_name="edit-copy-symbolic", tooltip_text=_("Copy"), valign=Gtk.Align.CENTER, css_classes=["flat"]
        )

        def on_clicked(_button):
            # The agent can not start without it
            try:
                os.makedirs(self.folder, exist_ok=True)
            except OSError as e:
                self.add_toast(Adw.Toast(title=_("Can not create the folder: {error}").format(error=e.strerror)))
                return

            self.get_clipboard().set(get_text(self.folder))
            self.add_toast(Adw.Toast(title=_("Copied")))

        button.connect("clicked", on_clicked)
        row.add_suffix(button)
        row.copy_button = button
        group.add(row)
        return row

    def _update_folder(self):
        self.folder_row.set_subtitle(utils.friendly_homedir(self.folder))
        self.command_row.set_subtitle(state.shell_command(self.folder))
        self.config_row.set_subtitle(" ".join(state.host_config(self.folder).split()))

    def set_folder(self, folder):
        self.folder = folder
        state.save_settings(folder=folder)
        self._update_folder()

    def _on_choose_clicked(self, button):
        dialog = Gtk.FileDialog(modal=True, title=_("Projects folder"))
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

    def _describe(self, server):
        if server.get("last_tool"):
            when = time.strftime("%H:%M:%S", time.localtime(server["last_time"]))
            activity = _("Last request: {tool} at {time}").format(tool=server["last_tool"], time=when)
        else:
            activity = _("No requests yet")
        return f"{server.get('folder')}\n{activity}"

    def refresh_status(self):
        servers = state.list_servers()
        enabled = self.enabled_row.get_active()
        if (servers, enabled) == self._servers:
            return
        self._servers = (servers, enabled)

        for row in self._status_rows:
            self.status_group.remove(row)
        self._status_rows = []

        if servers:
            for server in servers:
                name = server.get("client") or _("Unknown agent")
                title = _("{name} connected") if enabled else _("{name} connected, blocked")
                row = Adw.ActionRow(title=title.format(name=name), subtitle=self._describe(server), use_markup=False)
                self._status_rows.append(row)
        else:
            self._status_rows.append(Adw.ActionRow(title=_("No agent connected")))

        for row in self._status_rows:
            self.status_group.add(row)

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
