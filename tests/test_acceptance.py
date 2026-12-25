#!/usr/bin/pytest
#
# What somebody new does first, only with what can be seen in the window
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
import subprocess
import sys
import time

import pytest

from gi.repository import Gdk, GLib, Gtk

from aakaar.utils import widget_get_children
from . import utils

# Words which only make sense after learning GTK. They may be in tooltips and under Advanced or Code
JARGON = re.compile(r"\b(G(tk|dk|io|Object)[A-Z]\w*|Adw[A-Z]\w*|signals?|bindings?|GResources?|catalogs?|widgets?|toplevels?)\b")

app = None
window = None
bench = None


def setup_module(module):
    global app, window, bench

    app, window = utils.aakaar_create_app("workbench")
    bench = window.workbench


def teardown_module(module):
    global app, window, bench
    utils.aakaar_destroy_app(app, window)
    app = window = bench = None


def pump(seconds, condition=None):
    end = time.monotonic() + seconds
    while time.monotonic() < end and not (condition and condition()):
        GLib.MainContext.default().iteration(False)
    return condition() if condition else None


def find(widget, condition):
    """Everything on screen which meets condition"""
    found = []
    if not widget.get_mapped():
        return found
    if condition(widget):
        found.append(widget)
    for child in widget_get_children(widget):
        found += find(child, condition)
    return found


def check_words(where):
    texts = [label.get_text() for label in find(window, lambda w: isinstance(w, Gtk.Label))]
    assert len(texts) > 5, where
    wrong = [text for text in texts if JARGON.search(text)]
    assert not wrong, f"{where}: {wrong}"


def add(name):
    bench.panel = "elements"
    pump(0.1)
    listbox = bench.elements.listbox
    row = next(r for r in widget_get_children(listbox) if isinstance(r, Gtk.ListBoxRow) and r.element and r.element.name == name)
    listbox.emit("row-activated", row)
    pump(0.1)
    return window.project.get_selection()[0]


def get_field(name):
    """The control next to a name in the Design page"""
    grids = find(bench.design_editor, lambda w: isinstance(w, Gtk.Grid))
    for grid in grids:
        for row in range(20):
            label = grid.get_child_at(0, row)
            if label and find(label, lambda w: isinstance(w, Gtk.Label) and w.get_text() == name):
                return grid.get_child_at(1, row)
    raise AssertionError(name)


@pytest.mark.parametrize("toolkit", ["gtk-4.0", "gtk+-3.0"])
def test_first_screen(tmp_path, toolkit):
    """Window, text and button, with a text and color of their own, tried and saved"""
    window.project = None
    window.stack.set_visible_child_name("aakaar")
    pump(0.2)
    check_words("Start page")

    # Start
    window.new_project()
    dialog = window.new_project_dialog
    dialog.location = str(tmp_path)
    dialog.name_entry.set_text("first")
    if toolkit != "gtk-4.0":
        dialog.toolkit_chooser.set_active_name(toolkit)
    pump(0.3)
    check_words("New project")
    dialog.create_button.emit("clicked")
    assert pump(5, lambda: window.project is not None and bench.get_mapped())
    project = window.project
    assert project.target_tk == toolkit
    pump(0.2)
    check_words("Empty screen")

    # Add. Nobody has to know that a window comes first, or what holds two things
    text = add("Text")
    check_words("Text")
    button = add("Button")
    check_words("Button")
    assert text.parent == button.parent
    assert project.get_object_by_id(text.ui_id, project.get_object_by_id(text.ui_id, text.parent_id).parent_id).type_id == "GtkWindow"

    # Change
    # Looking at an element does not change the file
    saved = project.db.tostring(button.ui_id)
    project.set_selection([text])
    pump(0.2)
    project.set_selection([button])
    pump(0.2)
    assert project.db.tostring(button.ui_id) == saved and "opacity" not in saved

    # An unset size stays unset when the field is left
    size = get_field("Minimum width")
    assert size.get_text() == "Auto"
    size.update()
    assert size.props.value == -1 and size.get_text() == "Auto"

    get_field("Text on screen").aakaar_value = "Say hello"
    looks = get_field("Look")
    names = [looks.get_model().get_string(i) for i in range(looks.get_model().get_n_items())]
    looks.set_selected(names.index("Highlighted"))
    pump(0.1)
    project.set_selection([text])
    pump(0.2)
    get_field("Text on screen").aakaar_value = "Welcome"
    for page in ["signals", "properties"]:
        window.object_editor.stack.set_visible_child_name(page)
        pump(0.1)
        check_words(page)

    # Undo and redo
    window.activate_action("win.undo")
    assert text.properties_dict["label"].value != "Welcome"
    window.activate_action("win.redo")
    assert text.properties_dict["label"].value == "Welcome"

    # Try
    bench.preview = True
    pump(0.3)
    assert not window.headerbar.get_visible() and not bench.inspector.get_visible()
    assert bench.exit_preview_button.get_mapped()
    controllers = window.observe_controllers()
    keys = [c for c in controllers if isinstance(c, Gtk.EventControllerKey)]
    assert any(c.emit("key-pressed", Gdk.KEY_Escape, 0, Gdk.ModifierType(0)) for c in keys)
    assert not bench.preview and window.headerbar.get_visible()

    # Use
    window.activate_action("win.save")
    assert (tmp_path / "first.aakaar").exists()
    code = """
import sys, gi
gi.require_version("Gtk", sys.argv[1])
from gi.repository import Gtk
if sys.argv[1] == "3.0":
    Gtk.init([])
else:
    Gtk.init()
builder = Gtk.Builder.new_from_file(sys.argv[2])
buttons = [o for o in builder.get_objects() if isinstance(o, Gtk.Button)]
assert [b.get_label() for b in buttons] == ["Say hello"]
assert any(isinstance(o, Gtk.Label) and o.get_label() == "Welcome" for o in builder.get_objects())
context = buttons[0].get_style_context()
assert context.has_class("suggested-action")
"""
    version = toolkit.removeprefix("gtk").strip("+-")
    subprocess.run([sys.executable, "-c", code, version, str(tmp_path / "first.ui")], check=True, env=os.environ)

    # And come back to it
    window.project = None
    window.open_project(str(tmp_path / "first.aakaar"), None)
    assert window.project.get_object_by_id(button.ui_id, button.object_id).properties_dict["label"].value == "Say hello"
    window.project = None
