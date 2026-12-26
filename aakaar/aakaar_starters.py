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
import re
import html

from gi.repository import Gio, GLib

from aakaar import _, config
from aakaar import aakaar_own_templates as own
from aakaar.aakaar_links import add_link

PREFIX = "/io/github/nityam_vasu/Aakaar/app/starters"
# Toolkit and the folder its templates are in
DIRS = {"gtk-4.0": "gtk4", "gtk+-3.0": "gtk3"}
ICON = "document-new-symbolic"
OWN_ICON = "user-bookmarks-symbolic"
# Before the name of what people saved themselves
OWN_PREFIX = "own:"
DESCRIPTION_RE = re.compile(r"<!--\s*interface-description\s+(.*?)\s*-->", re.DOTALL)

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
    def __init__(self, id, name, description, icon_name, targets=tuple(DIRS), is_own=False):
        self.id = id
        self.name = name
        self.description = description
        self.icon_name = icon_name
        # The toolkits it exists for
        self.targets = set(targets)
        self.is_own = is_own


def get_templates_dir():
    """The installed templates, or the ones of the sources when running from them"""
    installed = os.path.join(config.pkgdatadir, "templates")
    if os.path.isdir(installed):
        return installed
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "templates")


def _find_templates():
    """Every .ui file in the templates folders, {id: {toolkit: path}}"""
    found = {}
    for target, folder in DIRS.items():
        directory = os.path.join(get_templates_dir(), folder)
        try:
            names = os.listdir(directory)
        except OSError:
            continue
        for name in names:
            if name.endswith(".ui"):
                found.setdefault(name.removesuffix(".ui"), {})[target] = os.path.join(directory, name)
    return found


def _describe(paths):
    """What "About this file" says in Aakaar"""
    for path in paths:
        with open(path, errors="replace") as fd:
            if match := DESCRIPTION_RE.search(fd.read()):
                return " ".join(html.unescape(match.group(1)).split())
    return ""


def get_starters():
    # The ones Aakaar comes with, translated and in this order
    known = [
        ("app-window", _("App window"), _("A window with a title bar and a button"), "window-new-symbolic"),
        ("settings", _("Settings screen"), _("Switches and fields with their names"), "emblem-system-symbolic"),
        ("list-detail", _("List and detail"), _("A list on the side, what is chosen next to it"), "view-dual-symbolic"),
        ("dialog", _("Dialog"), _("A small window which asks something"), "dialog-question-symbolic"),
        ("login", _("Login"), _("Name and password with a button"), "dialog-password-symbolic"),
        ("chat", _("Chat"), _("Messages and a field to write one"), "mail-unread-symbolic"),
        ("music-player", _("Music player"), _("A cover, the song and its buttons"), "audio-x-generic-symbolic"),
        ("dashboard", _("Dashboard"), _("The important numbers at a glance"), "view-grid-symbolic"),
        ("first-start", _("First start"), _("Welcomes people and shows what the app does"), "starred-symbolic"),
    ]
    found = _find_templates()
    starters = [AakaarStarter("blank", _("Blank"), _("An empty screen"), ICON)]

    for id, name, description, icon_name in known:
        if paths := found.pop(id, None):
            starters.append(AakaarStarter(id, name, description, icon_name, paths))

    # Any other file is a template too, named after it
    for id, paths in sorted(found.items()):
        name = id.replace("-", " ").replace("_", " ").capitalize()
        starters.append(AakaarStarter(id, name, _describe(paths.values()), ICON, paths))

    # And what they saved themselves
    saved = {}
    for target in DIRS:
        for name in own.list_names(own.SCREENS, target):
            saved.setdefault(name, []).append(target)
    for name, targets in sorted(saved.items()):
        starters.append(AakaarStarter(OWN_PREFIX + name, name, _("Saved by you"), OWN_ICON, targets, is_own=True))

    return starters


def get_starter_code(starter_id, target_tk):
    if starter_id != DEMO:
        with open(os.path.join(get_templates_dir(), DIRS[target_tk], f"{starter_id}.ui")) as fd:
            return fd.read()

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
    if starter_id.startswith(OWN_PREFIX):
        code, links = own.load_screen(project.target_tk, starter_id.removeprefix(OWN_PREFIX))
        project.set_ui_code(ui, code)
        project.db.import_links(ui.ui_id, links)
        project.db.commit()
        return

    project.set_ui_code(ui, get_starter_code(starter_id, project.target_tk))

    if starter_id == DEMO:
        for names in DEMO_LINKS:
            add_link(*[project.get_object_by_name(ui.ui_id, name) for name in names])
