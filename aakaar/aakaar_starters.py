#
# Screens to start from, instead of an empty one
#
# Copyright (C) 2026  Aakaar developers
#
# This library is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation;
# version 2.1 of the License.
#
# library is distributed in the hope that it will be useful,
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

from gi.repository import Gio, GLib

from aakaar import _, config
from aakaar.aakaar_links import add_link

PREFIX = "/io/github/nityam_vasu/Aakaar/app/starters"
DIRS = {"gtk-4.0": "gtk4", "gtk+-3.0": "gtk3"}

# Not in the list, it is something to play with and not something to build on
DEMO = "notes"

DEMO_LINKS = [
    ("new_note", "editor"),
    ("cancel", "editor"),
    ("save", "editor"),
    ("all_notes", "all_page"),
    ("favorites", "favorites_page"),
    ("show_count", "count"),
]


class AakaarStarter:
    def __init__(self, id, name, description, icon_name):
        self.id = id
        self.name = name
        self.description = description
        self.icon_name = icon_name


def get_starters():
    return [
        AakaarStarter("blank", _("Blank"), _("An empty screen"), "document-new-symbolic"),
        AakaarStarter("app-window", _("App window"), _("A window with a title bar and a button"), "window-new-symbolic"),
        AakaarStarter("settings", _("Settings screen"), _("Switches and fields with their names"), "emblem-system-symbolic"),
        AakaarStarter(
            "list-detail", _("List and detail"), _("A list on the side, what is chosen next to it"), "view-dual-symbolic"
        ),
        AakaarStarter("dialog", _("Dialog"), _("A small window which asks something"), "dialog-question-symbolic"),
    ]


def get_starter_code(starter_id, target_tk):
    path = f"{PREFIX}/{DIRS[target_tk]}/{starter_id}.ui"
    try:
        data = Gio.resources_lookup_data(path, Gio.ResourceLookupFlags.NONE)
    except GLib.Error:
        # Agents work without the application, which has them
        resource = Gio.Resource.load(os.path.join(config.pkgdatadir, "app.gresource"))
        data = resource.lookup_data(path, Gio.ResourceLookupFlags.NONE)
    return data.get_data().decode()


def fill_screen(ui, starter_id):
    """Put a starter in an empty screen"""
    if starter_id == "blank":
        return

    project = ui.project
    project.set_ui_code(ui, get_starter_code(starter_id, project.target_tk))

    if starter_id == DEMO:
        for names in DEMO_LINKS:
            add_link(*[project.get_object_by_name(ui.ui_id, name) for name in names])
