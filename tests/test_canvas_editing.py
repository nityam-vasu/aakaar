#!/usr/bin/pytest
#
# Tests of what is done with the pointer on the canvas
#
# SPDX-License-Identifier: LGPL-2.1-only
#
import os
import subprocess
import sys

import pytest

from gi.repository import Gdk, GLib, Gtk

from aakaar import AakaarProject
from aakaar.aakaar_plain_names import get_text_property
from aakaar.aakaar_text_popover import AakaarTextPopover
from . import utils

app = window = bench = None


def setup_module(module):
    global app, window, bench

    app, window = utils.aakaar_create_app("workbench")
    bench = window.workbench


def teardown_module(module):
    global app, window, bench
    utils.aakaar_destroy_app(app, window)
    app = window = bench = None


def process(seconds=0.2):
    loop = GLib.MainLoop()
    GLib.timeout_add(int(seconds * 1000), loop.quit)
    loop.run()


@pytest.mark.parametrize("version", ["4.0", "3.0"])
def test_dragging_and_resizing(version):
    script = os.path.join(os.path.dirname(__file__), "merengue_editing.py")
    result = subprocess.run([sys.executable, script, version], capture_output=True, text=True, timeout=60)
    assert "EDITING-OK" in result.stdout, result.stderr
    # Drawing over a window which does not know about it
    for problem in ["without a current allocation", "children left", "CRITICAL", "Traceback"]:
        assert problem not in result.stderr, result.stderr


@pytest.fixture(params=["gtk-4.0", "gtk+-3.0"])
def project(request, tmp_path):
    project = AakaarProject(target_tk=request.param, filename=str(tmp_path / "app.aakaar"))
    ui = project.add_ui("app.ui")
    win = project.add_object(ui.ui_id, "GtkWindow", "window")
    box = project.add_object(ui.ui_id, "GtkBox", "box", win.object_id)
    for type_id, name in [("GtkButton", "one"), ("GtkButton", "two"), ("GtkLabel", "text"), ("GtkEntry", "entry")]:
        project.add_object(ui.ui_id, type_id, name, box.object_id)
    window.project = project
    window.stack.set_visible_child_name("workspace")
    process()
    yield project
    window.project = None
    utils.process_all_pending_gtk_events()


def get(project, *names):
    objects = [project.get_object_by_name(1, name) for name in names]
    return objects[0] if len(objects) == 1 else objects


def value(obj, name):
    return obj.properties_dict[name].value


def order(parent):
    return " ".join(parent.get_item(i).name for i in range(parent.n_items))


def send(command, **args):
    """What the canvas tells the editor"""
    import json

    window.view._AakaarView__merengue.emit("handle-command", json.dumps({"command": command, "args": args}))


def test_first_screen_is_shown(project):
    assert project.get_selection() == [project.get_ui_list()[0]]
    # Next to what was removed
    project.set_selection([get(project, "two")])
    window.remove_selection()
    assert len(project.get_selection()) == 1 and get(project, "two") is None


def test_elements_moved(project):
    box, one, text = get(project, "box", "one", "text")
    index = project.history_index
    project.set_selection([one])
    send("elements_moved", ui_id=1, objects=[one.object_id], target=text.object_id, side="before", place=None)
    assert order(box) == "two one text entry" and project.get_selection() == [one]
    project.undo()
    send("elements_moved", ui_id=1, objects=[one.object_id], target=text.object_id, side="after", place=None)
    assert order(box) == "two text one entry"
    project.undo()
    assert order(box) == "one two text entry" and project.history_index == index
    # The window can not go in a button
    send("elements_moved", ui_id=1, objects=[get(project, "window").object_id], target=one.object_id, side="into", place=None)
    assert project.history_index == index
    # Gone since then
    send("elements_moved", ui_id=1, objects=[999], target=one.object_id, side="after", place=None)


def test_element_resized(project):
    one, win = get(project, "one", "window")
    index = project.history_index
    send("element_resized", ui_id=1, object_id=one.object_id, size={"width": 120, "halign": "start"})
    assert value(one, "width-request") == "120" and value(one, "halign") == "start"
    project.undo()
    assert project.history_index == index and value(one, "width-request") in [None, "-1"]
    send("element_resized", ui_id=1, object_id=win.object_id, size={"width": 500, "height": 400})
    assert value(win, "default-width") == "500" and value(win, "default-height") == "400"


def test_select_several(project):
    one, two, text = get(project, "one", "two", "text")
    send("selection_changed", selection=[f"1.{one.object_id}"])
    assert project.get_selection() == [one]
    send("selection_changed", selection=[f"1.{two.object_id}"], add=True)
    send("selection_changed", selection=[f"1.{text.object_id}"], add=True)
    assert project.get_selection() == [one, two, text]
    # Again takes it out
    send("selection_changed", selection=[f"1.{two.object_id}"], add=True)
    assert project.get_selection() == [one, text]
    send("selection_changed", selection=[f"1.{one.object_id}"], add=True)
    send("selection_changed", selection=[f"1.{text.object_id}"], add=True)
    assert project.get_selection() == [text]
    send("selection_changed", selection=[f"1.{one.object_id}"], add=False)
    assert project.get_selection() == [one]


def test_layers_have_several(project):
    one, two, box = get(project, "one", "two", "box")
    layers = bench.window.tree_view if hasattr(bench.window, "tree_view") else None
    layers = layers or next(w for w in find(window, Gtk.ListView) if hasattr(w, "selection") and w.plain_names)

    def get_selected():
        return [row.get_item() for row in layers._AakaarListView__get_selected_rows()]

    project.set_selection([one, two])
    process()
    assert set(get_selected()) == {one, two}

    model = layers.selection
    rows = {model.get_item(i).get_item(): i for i in range(model.get_n_items())}
    model.select_item(rows[box], True)
    assert project.get_selection() == [box]
    model.select_item(rows[two], False)
    assert set(project.get_selection()) == {box, two}
    # A screen is not edited together with elements
    model.select_item(rows[box.ui], False)
    assert set(project.get_selection()) == {box, two}


def find(widget, kind):
    found = [widget] if isinstance(widget, kind) else []
    child = widget.get_first_child()
    while child:
        found += find(child, kind)
        child = child.get_next_sibling()
    return found


def test_text_of_elements(project):
    one, entry, win, box = get(project, "one", "entry", "window", "box")
    assert get_text_property(one).property_id == "label" and get_text_property(entry).property_id == "placeholder-text"
    assert get_text_property(win).property_id == "title" and get_text_property(box) is None
    bar = project.add_object(1, "GtkHeaderBar", "bar", win.object_id, child_type="titlebar")
    if project.target_tk == "gtk-4.0":
        assert get_text_property(bar).object is win
        one.properties_dict["icon-name"].value = "go-home"
        assert get_text_property(one) is None


def test_change_text_in_place(project):
    one = get(project, "one")
    index, before = project.history_index, project.db.tostring(1)

    def activate():
        project.set_selection([one])
        send("element_activated", ui_id=1, object_id=one.object_id, area=[10, 5, 80, 30])
        popover = bench.text_popover
        assert isinstance(popover, AakaarTextPopover) and popover.get_parent() is window.view.compositor_box
        return popover

    popover = activate()
    area = popover.get_pointing_to()[1]
    assert (area.width, area.height) == (80, 30)
    for text in ["S", "Sa", "Save"]:
        popover.editor.props.buffer.props.text = text
    assert value(one, "label") == "Save" and 'translatable="yes">Save' in project.db.tostring(1)
    popover.popdown()
    # It fades out first, which takes longer on a busy computer
    for _i in range(20):
        if popover.get_parent() is None:
            break
        process()
    assert popover.get_parent() is None

    # Escape brings the old text back
    popover = activate()
    popover.editor.props.buffer.props.text = "Something else"
    popover._AakaarTextPopover__on_key_pressed(None, Gdk.KEY_Escape, 0, 0)
    assert value(one, "label") == "Save"
    process()

    while project.history_index > index:
        project.undo()
    assert project.db.tostring(1) == before

    # At another zoom it is still over the text
    window.view.zoom = 2.0
    area = activate().get_pointing_to()[1]
    assert (area.width, area.height) == (160, 60)
    bench.text_popover.popdown()
    window.view.zoom = 1.0
    process()

    # Lines of text need more than one line
    one.properties_dict["label"].value = "One\nTwo"
    assert isinstance(activate().editor, Gtk.TextView)
    bench.text_popover.popdown()
    process()


def test_actions(project):
    box, one, two, text = get(project, "box", "one", "two", "text")
    project.set_selection([one])
    window.actions["move_later"].activate(None)
    assert order(box) == "two one text entry"
    window.actions["move_earlier"].activate(None)
    assert order(box) == "one two text entry"
    project.set_selection([one, two])
    assert window.actions["put_in"].get_enabled()
    window.actions["put_in"].activate(GLib.Variant("s", "row"))
    assert one.parent is two.parent is not box and one.parent.parent is box
    project.set_selection([one, text])
    assert not window.actions["put_in"].get_enabled()

    # The choice is remembered
    assert window.view.show_distances and bench.distances_button.props.active
    bench.distances_button.set_active(False)
    assert not window.view.show_distances and not window.settings.get_boolean("show-distances")
    bench.show_distances = True
    assert window.settings.get_boolean("show-distances")
