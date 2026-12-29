#!/usr/bin/env python3
# SPDX-FileCopyrightText: Aakaar developers
# SPDX-License-Identifier: LGPL-2.1-only
#
# A box for an element of a library which is not there, on the real canvas. See test_stand_ins.py

import importlib.util
import json
import os
import socket
import sys

import gi

package = importlib.util.find_spec("aakaar").submodule_search_locations[0]
gi.require_version("Gdk", "4.0")
gi.require_version("Gtk", "4.0")
sys.path[:0] = [package, os.path.join(package, "priv")]

from gi.repository import GLib, Gtk
from merengue import MrgApplication
from merengue.mrg_gtk import MrgGtkBox, MrgGtkWidget

data = json.load(sys.stdin)
ours, theirs = socket.socketpair()
app = MrgApplication(command_socket=theirs.detach())
app.register()
app.load_namespace(data["namespace"], data["version"], data["object_types"], data["stand_ins"])
# The canvas asks for it again when it starts over
app.load_namespace(data["namespace"], data["version"], data["object_types"], data["stand_ins"])

errors = []
app.write_command = lambda command, args=None, **kwargs: errors.append(args) if command == "update_ui_error" else None


def show():
    app.update_ui(1, xml=data["xml"], toplevels=[1])
    while GLib.MainContext.default().iteration(False):
        pass
    return app.get_controller(1, data["id"])


controller = show()
assert not errors, errors
box = controller.object
assert type(box).__name__ == data["namespace"] + "Terminal" and box.title == "Terminal"
# Boxes get places to drop something in, this only looks like one
assert isinstance(controller, MrgGtkWidget) and not isinstance(controller, MrgGtkBox)
assert box.get_first_child() is box.note and box.note.get_next_sibling() is None
assert box.compute_expand(Gtk.Orientation.VERTICAL)

for name, value in {"scrollback-lines": "42", "cursor-shape": "ibeam", "audible-bell": "False", "margin-top": "7",
                    "hexpand": "False", "vexpand": "False"}.items():
    app.object_property_changed(1, data["id"], name, False, value)
values = [box.get_property(name) for name in ("scrollback-lines", "cursor-shape", "audible-bell", "margin-top")]
assert values == [42, "ibeam", False, 7], values
# What is in the box does not ask for room, only the design does
assert not box.compute_expand(Gtk.Orientation.VERTICAL) and not box.compute_expand(Gtk.Orientation.HORIZONTAL)

controller.selected = True
assert box.has_css_class("merengue_selected")
assert show().object is not box and not errors
os._exit(0)
