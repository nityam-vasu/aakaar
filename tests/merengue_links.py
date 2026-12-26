#!/usr/bin/env python3
# SPDX-FileCopyrightText: Aakaar developers
# SPDX-License-Identifier: LGPL-2.1-only
#
# Runs links with real widgets. It has its own process because each one can only use a GTK version,
# see test_links.py:
#   python3 tests/merengue_links.py 3.0

import base64
import importlib.util
import os
import runpy
import sys
import time

import gi

sys.path.append(os.path.join(os.path.dirname(__file__), ".."))
# The sources, or where it is installed
package = importlib.util.find_spec("aakaar").submodule_search_locations[0]

# Installed, the private library is in a directory of its own
config = os.path.join(package, "config.py")
if os.path.exists(config):
    gi.require_version("GIRepository", "3.0")
    from gi.repository import GIRepository

    path = runpy.run_path(config)["privateaakaardir"]
    repository = GIRepository.Repository.dup_default()
    repository.prepend_search_path(path)
    repository.prepend_library_path(path)

version = sys.argv[1]
gi.require_version("Gdk", version)
gi.require_version("Gtk", version)
gi.require_version("AakaarPrivate", version)

from gi.repository import GLib, Gtk

sys.modules["merengue"] = type(sys)("merengue")
sys.modules["merengue"].getLogger = lambda name: __import__("logging").getLogger(name)
sys.path[:0] = [os.path.join(package, "merengue"), os.path.join(package, "priv", "merengue")]

from mrg_links import MrgLinks

WINDOW, BUTTON, LABEL, STACK, PAGE1, PAGE2, DIALOG, SWITCH, NOTEBOOK, TAB1, TAB2 = range(1, 12)


class Controller:
    ui_id = 1

    def __init__(self, object_id, obj, toplevel):
        self.object_id = object_id
        self.object = obj
        self.toplevel = toplevel


class App:
    ui_id = 1
    preview = True

    def __init__(self):
        self.controllers = {}
        self.sent = []

    def add(self, object_id, obj, toplevel=False):
        obj.set_visible(True)
        self.controllers[f"1.{object_id}"] = Controller(object_id, obj, toplevel)
        return obj

    def get_controller(self, ui_id, object_id):
        return self.controllers.get(f"{ui_id}.{object_id}", None)

    def write_command(self, command, args):
        self.sent.append((command, args))


def add(parent, child):
    parent.append(child) if version == "4.0" else parent.add(child)


def add_page(parent, child):
    parent.add_child(child) if version == "4.0" else parent.add(child)


if version == "3.0":
    Gtk.init([])
else:
    Gtk.init()

app = App()
links = MrgLinks(app)

window = app.add(WINDOW, Gtk.Window(), True)
box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, visible=True)
window.set_child(box) if version == "4.0" else window.add(box)
button, label, switch = Gtk.Button(label="Click"), Gtk.Label(label="Text"), Gtk.Switch()
stack, page1, page2 = Gtk.Stack(), Gtk.Label(label="1"), Gtk.Label(label="2")
notebook, tab1, tab2 = Gtk.Notebook(), Gtk.Label(label="1"), Gtk.Label(label="2")

for object_id, widget in [(BUTTON, button), (LABEL, label), (SWITCH, switch), (STACK, stack), (NOTEBOOK, notebook)]:
    add(box, app.add(object_id, widget))
for object_id, widget in [(PAGE1, page1), (PAGE2, page2)]:
    add_page(stack, app.add(object_id, widget))
for object_id, widget in [(TAB1, tab1), (TAB2, tab2)]:
    notebook.append_page(app.add(object_id, widget), None)
# The buttons do not depend on the desktop
header = Gtk.HeaderBar(decoration_layout=":minimize,close", visible=True)
if version == "3.0":
    header.set_show_close_button(True)
window.set_titlebar(header)
dialog = app.add(DIALOG, Gtk.Window(), True)
dialog.set_default_size(100, 100)
window.present()
dialog.present()


def link(action, target, source=BUTTON, signal="clicked"):
    return {"source": source, "target": target, "signal": signal, "action": action}


def run(*args, hidden=[]):
    links.run(1, list(args), hidden)
    assert links.running


def click():
    button.emit("clicked")


# A picture has every window and the place of what can be seen
links.get_picture(1)
end = time.monotonic() + 10
while not app.sent and time.monotonic() < end:
    GLib.MainContext.default().iteration(False)
command, args = app.sent[0]
assert command == "picture"
assert [w["object_id"] for w in args["windows"]] == [WINDOW, DIALOG]
picture = args["windows"][0]
assert base64.b64decode(picture["png"]).startswith(b"\x89PNG")
assert {WINDOW, BUTTON, LABEL, PAGE1} <= set(picture["objects"])
assert PAGE2 not in picture["objects"]
x, y, width, height = picture["objects"][LABEL]
assert y >= picture["objects"][BUTTON][3] and width > 1 and height > 1

run(link("toggle", LABEL), hidden=[LABEL, DIALOG])
assert not label.get_visible() and not dialog.get_visible()
click()
assert label.get_visible()
click()
assert not label.get_visible()

run(link("show", LABEL), link("open", DIALOG))
click()
assert label.get_visible() and dialog.get_visible()

run(link("hide", LABEL), link("close", DIALOG))
click()
assert not label.get_visible() and not dialog.get_visible()

run(link("page", PAGE2), link("page", TAB2))
click()
assert stack.get_visible_child() is page2
assert notebook.get_current_page() == 1

run(link("show", LABEL, SWITCH, "notify::active"), link("show", LABEL, BUTTON, "unknown"), link("future", LABEL))
click()
assert not label.get_visible()
switch.set_active(True)
assert label.get_visible()

# Nothing after leaving the preview
links.stop()
label.set_visible(False)
switch.set_active(False)
assert not links.running and not label.get_visible()

# Buttons of the windows in the preview


def find_minimize(widget):
    context = widget if version == "4.0" else widget.get_style_context()
    has_class = context.has_css_class if version == "4.0" else context.has_class
    if isinstance(widget, Gtk.Button) and has_class("minimize"):
        return widget
    children = []
    if version == "4.0":
        child = widget.get_first_child()
        while child:
            children.append(child)
            child = child.get_next_sibling()
    elif isinstance(widget, Gtk.Container):
        widget.forall(children.append)
    return next((found for found in map(find_minimize, children) if found), None)


def wait_until(func):
    end = time.monotonic() + 10
    while not func() and time.monotonic() < end:
        GLib.MainContext.default().iteration(False)
    assert func()


window.set_title("Main")
app.sent.clear()
run(link("open", DIALOG), hidden=[DIALOG])


def minimize():
    if not app.sent and (found := find_minimize(window)) and found.get_sensitive():
        found.emit("clicked")
    return app.sent


# It takes a moment until the windows are in the middle
wait_until(minimize)
assert app.sent == [("window_minimized", {"object_id": WINDOW, "title": "Main"})]
assert not window.get_visible()
links.restore_window(WINDOW)
assert window.get_visible()

# A link which shows a window takes it out of the dock
app.sent.clear()
click()
assert dialog.get_visible()
assert app.sent == [("window_restored", {"object_id": DIALOG})]

# Closing the first window is the end, the others only close
app.sent.clear()
links.close_window(dialog)
assert not dialog.get_visible() and app.sent == []
links.close_window(window)
assert app.sent == [("exit_preview", {})]
links.stop()

print("LINKS-OK")
