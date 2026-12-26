#!/usr/bin/pytest
#
# Tests of what keeps Aakaar fast. They count what is done instead of measuring the time, which every computer has its own of
#
# SPDX-License-Identifier: LGPL-2.1-only
#
import pytest

from gi.repository import GLib

from aakaar import AakaarProject
from aakaar.aakaar_placement import find_place, get_add_problem, unchanged
from aakaar.app import aakaar_elements_panel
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


def process(seconds=0.5):
    utils.process_all_pending_gtk_events()
    loop = GLib.MainLoop()
    GLib.timeout_add(int(seconds * 1000), loop.quit)
    loop.run()


@pytest.fixture(params=["gtk-4.0", "gtk+-3.0"])
def project(request, tmp_path):
    project = AakaarProject(target_tk=request.param, filename=str(tmp_path / "app.aakaar"))
    ui = project.add_ui("app.ui")
    win = project.add_object(ui.ui_id, "GtkWindow", "window")
    box = project.add_object(ui.ui_id, "GtkBox", "box", win.object_id)
    for type_id, name in [("GtkButton", "one"), ("GtkButton", "two"), ("GtkLabel", "text")]:
        project.add_object(ui.ui_id, type_id, name, box.object_id)
    yield project
    window.project = None
    utils.process_all_pending_gtk_events()


def get(project, name):
    return project.get_object_by_name(1, name)


def get_controls(widget):
    """Everything in widget which edits a value"""
    found = [widget] if widget.find_property("aakaar-value") else []
    child = widget.get_first_child()
    while child:
        found += get_controls(child)
        child = child.get_next_sibling()
    return found


def show(project):
    window.project = project
    window.stack.set_visible_child_name("workspace")


def test_controls_nobody_sees_are_not_made(project):
    show(project)
    page = window.object_editor
    editors = [(page.property_editor, bench.more_properties), (page.accessible_editor, bench.accessibility)]

    for (editor, expander), stack_page in zip(editors, ["properties", "accessible"]):
        page.stack.set_visible_child_name(stack_page)
        expander.set_expanded(False)
        project.set_selection([get(project, "one")])
        process()
        n = len(list(utils.find_all(editor, "AakaarPropertyLabel")))
        assert n == 0

        # They are there as soon as somebody looks
        expander.set_expanded(True)
        process()
        labels = list(utils.find_all(editor, "AakaarPropertyLabel"))
        assert labels and all(label.prop.object is get(project, "one") for label in labels)

        # And about what is selected
        project.set_selection([get(project, "text")])
        process()
        labels = list(utils.find_all(editor, "AakaarPropertyLabel"))
        assert labels and all(label.prop.object is get(project, "text") for label in labels)

        # Closing keeps nothing of the one before
        expander.set_expanded(False)
        process()
        project.set_selection([get(project, "two")])
        process()
        assert not list(utils.find_all(editor, "AakaarPropertyLabel"))

    page.stack.set_visible_child_name("properties")


def test_controls_made_later_work(project):
    show(project)
    window.object_editor.stack.set_visible_child_name("properties")
    bench.more_properties.set_expanded(False)
    one = get(project, "one")
    one.properties_dict["label"].value = "Before"
    project.set_selection([one])
    process()
    bench.more_properties.set_expanded(True)
    process()
    editor = window.object_editor.property_editor
    control = next(control for control in get_controls(editor) if control.get_property("aakaar-value") == "Before")
    control.set_property("aakaar-value", "After")
    process(0.7)
    assert one.properties_dict["label"].value == "After"
    bench.more_properties.set_expanded(False)


def test_what_can_be_added_is_looked_at_once(project, monkeypatch):
    show(project)
    bench.panel = "elements"
    project.set_selection([get(project, "one")])
    process()

    asked = []

    def count(project, info):
        asked.append(info.type_id)
        return get_add_problem(project, info)

    monkeypatch.setattr(aakaar_elements_panel, "get_add_problem", count)
    for i in range(20):
        get(project, "one").properties_dict["label"].value = str(i)
    assert not asked
    process()
    # The place for the next one is found with a button
    assert asked and len(asked) <= len(set(asked)) + 1

    # Nobody sees it while there is something else
    bench.panel = "layers"
    process()
    asked.clear()
    project.set_selection([get(project, "text")])
    process()
    assert not asked
    bench.panel = "elements"
    process()
    assert asked


def test_unchanged_is_only_for_the_moment(project):
    button = project.type_info["GtkButton"]
    win, box = get(project, "window"), get(project, "box")
    with unchanged():
        assert find_place(win, button)[0] is box
    for name in ["one", "two", "text"]:
        project.remove_object(get(project, name))
    project.remove_object(box)
    # It is not remembered longer than that
    assert find_place(win, button)[0] is win


def test_answers_are_remembered_until_a_change(project):
    db, asked = project.db, []

    def count():
        asked.append(True)
        return db.execute("SELECT count(*) FROM object;").fetchone()[0]

    n = db.remember("n", count)
    assert db.remember("n", count) == n and len(asked) == 1
    obj = project.add_object(1, "GtkLabel", "more", get(project, "box").object_id)
    assert db.remember("n", count) == n + 1 and len(asked) == 2
    project.remove_object(obj)
    assert db.remember("n", count) == n
    project.undo()
    assert db.remember("n", count) == n + 1


def test_versions_follow_what_is_used(tmp_path):
    project = AakaarProject(target_tk="gtk-4.0", filename=str(tmp_path / "app.aakaar"))
    ui = project.add_ui("app.ui")
    win = project.add_object(1, "GtkWindow", "window")
    before = ui.get_target("gtk")
    # Newer than the others
    box = project.add_object(1, "GtkBox", None, win.object_id)
    project.add_object(1, "GtkGraphicsOffload", "video", box.object_id)
    assert ui.get_target("gtk") == "4.14" != before
    assert '<requires lib="gtk" version="4.14"/>' in project.db.tostring(1)
    project.undo()
    assert ui.get_target("gtk") == before
