#!/usr/bin/env python3
# SPDX-FileCopyrightText: Aakaar developers
# SPDX-License-Identifier: LGPL-2.1-only
#
# Drags and resizes real widgets on the canvas. It has its own process because each one can only use a GTK version,
# see test_canvas_editing.py:
#   python3 tests/merengue_editing.py 3.0

import importlib.util
import os
import socket
import sys
import time

import gi

sys.path.append(os.path.join(os.path.dirname(__file__), ".."))
# The sources, or where it is installed
package = importlib.util.find_spec("aakaar").submodule_search_locations[0]

version = sys.argv[1]
gi.require_version("Gdk", version)
gi.require_version("Gtk", version)
sys.path[:0] = [package, os.path.join(package, "priv")]

from gi.repository import GLib, Gtk
from merengue import MrgApplication
from merengue.mrg_gtk.mrg_editing import get_distances

GTK4 = Gtk.MAJOR_VERSION == 4
WINDOW, BOX, ONE, TWO, ROW, LABEL, ENTRY = range(1, 8)


def widget(type_id, object_id, content="", **properties):
    props = "".join(f'<property name="{name.replace("_", "-")}">{value}</property>' for name, value in properties.items())
    return f'<object class="{type_id}" id="__aakaar__1.{object_id}">{props}{content}</object>'


def children(*items):
    return "".join(f"<child>{item}</child>" for item in items)


XML = "<interface>" + widget(
    "GtkWindow", WINDOW, children(widget(
        "GtkBox", BOX, children(
            widget("GtkButton", ONE, label="One", margin_start=24, margin_top=12),
            widget("GtkButton", TWO, label="Two"),
            widget("GtkBox", ROW, children(
                widget("GtkLabel", LABEL, label="Text", halign="center", hexpand=True), widget("GtkEntry", ENTRY)
            ), height_request=60),
        ), orientation="vertical", spacing=6
    )), default_width=400, default_height=300
) + "</interface>"


def pump(condition, seconds=5):
    end = time.monotonic() + seconds
    context = GLib.MainContext.default()
    while time.monotonic() < end:
        while context.pending():
            context.iteration(False)
        if condition():
            return True
        time.sleep(0.005)
    return False


def main():
    # The space around: the edges of the container, and what is closer
    assert get_distances((10, 10, 20, 20), (0, 0, 100, 100), []) == [
        (0, 20, 10, 20, 10), (30, 20, 100, 20, 70), (20, 0, 20, 10, 10), (20, 30, 20, 100, 70)
    ]
    lines = get_distances((10, 10, 20, 20), (0, 0, 100, 100), [(36, 0, 10, 100), (0, 60, 100, 10), (0, 0, 5, 5)])
    assert [line[-1] for line in lines] == [10, 6, 10, 30]
    # Without space there is no line
    assert get_distances((0, 0, 100, 100), (0, 0, 100, 100), []) == []

    ours, theirs = socket.socketpair()
    app = MrgApplication(command_socket=theirs.fileno())
    sent = []
    app.write_command = lambda command, args=None: sent.append((command, args))
    app.register(None)
    app.update_ui(1, toplevels=[WINDOW], xml=XML)

    def get(object_id):
        return app.get_controller(1, object_id).object

    window = get(WINDOW)
    assert pump(lambda: window.get_mapped() and get(ENTRY).get_mapped() and get(ENTRY).get_allocated_width() > 1)
    pump(lambda: False, 0.3)
    editing = app.get_controller(1, WINDOW).selection.editing
    assert editing.layer

    def select(*objects):
        app.selection_changed(1, list(objects))

    def middle(object_id, x=0.5, y=0.5):
        box = editing.get_box(get(object_id))
        return box[0] + box[2] * x, box[1] + box[3] * y

    def drag(start, *points):
        """Returns what the editor was told"""
        sent.clear()
        editing.begin(*start)
        for x, y in points:
            editing.update(x - start[0], y - start[1])
            pump(lambda: True)
        spot = editing.spot
        editing.end()
        pump(lambda: True)
        return spot, dict(sent)

    # A click with a shaking hand is not dragging
    select(ONE)
    x, y = middle(ONE)
    assert drag((x, y), (x + 3, y + 2))[1] == {} and not editing.was_dragged

    # Next to another one, in the direction of the box
    spot, commands = drag(middle(ONE), middle(LABEL), middle(TWO, y=0.8))
    assert commands == {"elements_moved": {"ui_id": 1, "objects": [ONE], "target": TWO, "side": "after", "place": None}}
    assert editing.was_dragged and get(ONE).get_opacity() == 1
    assert drag(middle(TWO), middle(ONE, y=0.2))[1]["elements_moved"]["side"] == "before"
    assert drag(middle(ONE), middle(ENTRY, x=0.9))[1]["elements_moved"]["target"] == ENTRY
    spot, commands = drag(middle(ONE), middle(LABEL, x=0.1))
    assert commands["elements_moved"]["side"] == "before" and commands["elements_moved"]["target"] == LABEL
    # The line is where it goes
    box = editing.get_box(get(LABEL))
    assert spot["line"] and abs(spot["box"][0] - box[0]) <= 2 and spot["box"][3] == box[3]

    # In the space between, before the closest one and not somewhere in the container
    x, y = middle(ROW)
    label = editing.get_box(get(LABEL))
    free = label[0] - 12, y
    assert drag(middle(ONE), free)[1]["elements_moved"] == {
        "ui_id": 1, "objects": [ONE], "target": LABEL, "side": "before", "place": None
    }
    one, two = editing.get_box(get(ONE)), editing.get_box(get(TWO))
    moved = drag(middle(LABEL), (two[0] + 5, one[1] + one[3] + 2))[1]["elements_moved"]
    assert (moved["target"], moved["side"]) in [(ONE, "after"), (TWO, "before")]
    # Next to a container at its edge
    row = editing.get_box(get(ROW))
    assert drag(middle(ONE), (label[0] - 12, row[1] + 2))[1]["elements_moved"]["side"] == "before"

    # Not in itself, the window stays where it is
    assert drag(middle(ROW, x=0.02), middle(LABEL))[1] == {}
    select(WINDOW)
    assert "elements_moved" not in drag((2, row[1] + row[3] + 20), middle(ONE))[1]

    # All of the selected ones
    select(ONE, LABEL)
    # In any order, the editor puts them in the one they have on screen
    assert sorted(drag(middle(LABEL), middle(TWO, y=0.1))[1]["elements_moved"]["objects"]) == [ONE, LABEL]
    # Something else is moved alone
    assert drag(middle(TWO), middle(ONE, y=0.1))[1]["elements_moved"]["objects"] == [TWO]

    # Size, only with one selected
    select(ONE, LABEL)
    left, top, width, height = editing.get_box(get(ONE))
    assert editing.get_edges(left + width - 1, top + height / 2) is None
    select(ONE)
    controller, right, bottom = editing.get_edges(left + width - 1, top + height / 2)
    assert controller.object_id == ONE and right and not bottom
    assert editing.get_edges(left + width / 2, top + height)[1:] == (False, True)
    assert editing.get_edges(left + width, top + height)[1:] == (True, True)
    assert editing.get_edges(left + width / 2, top + height / 2) is None

    # Smaller than all of the room, then it can not fill it
    edge = left + width - 1, top + height / 2
    commands = drag(edge, (edge[0] - 50, edge[1]), (edge[0] - 100, edge[1] + 30))[1]
    size = commands["element_resized"]["size"]
    assert commands["element_resized"]["object_id"] == ONE and "elements_moved" not in commands
    assert abs(size["width"] - (width - 100)) <= 1 and size["halign"] == "start" and "height" not in size
    pump(lambda: False, 0.2)
    assert abs(editing.get_box(get(ONE))[2] - (width - 100)) <= 1
    # Never smaller than its text
    left, top, width, height = editing.get_box(get(ONE))
    edge = left + width - 1, top + height / 2
    assert drag(edge, (edge[0] - 1000, edge[1]))[1]["element_resized"]["size"]["width"] >= 12

    # What is in the middle grows on both sides
    select(LABEL)
    left, top, width, height = editing.get_box(get(LABEL))
    edge = left + width - 1, top + height / 2
    size = drag(edge, (edge[0] + 10, edge[1]))[1]["element_resized"]["size"]
    assert abs(size["width"] - (width + 20)) <= 1 and "halign" not in size

    # The window
    select(WINDOW)
    width, height = editing.get_box(window)[2:]
    size = drag((width - 1, height - 1), (width + 59, height + 39))[1]["element_resized"]["size"]
    assert abs(size["width"] - width - 60) <= 1 and abs(size["height"] - height - 40) <= 1

    # In the preview nothing of it is there
    select(ONE)
    app.links.running = True
    assert drag(middle(ONE), middle(TWO))[1] == {} and editing.get_edges(*edge) is None
    app.links.running = False

    # A double click on the title is about its text, and what it always is in the preview
    assert app.settings.get_property("gtk-titlebar-double-click") == "none"
    app.preview = True
    assert app.settings.get_property("gtk-titlebar-double-click") != "none"
    app.preview = False
    assert app.settings.get_property("gtk-titlebar-double-click") == "none"

    # Another version of the screen
    for _i in range(3):
        app.update_ui(1, toplevels=[WINDOW], xml=XML, selection=[TWO])
        pump(lambda: False, 0.1)
    editing = app.get_controller(1, WINDOW).selection.editing
    assert pump(lambda: get(WINDOW).get_mapped() and editing.layer)
    app.set_app_property("show_distances", False)
    app.clear_all()
    pump(lambda: False, 0.1)

    print("EDITING-OK")


main()
