#!/usr/bin/pytest
#
# Tests of the Design page: margins, search, what is changed, copying a look and several elements
#
# SPDX-License-Identifier: LGPL-2.1-only
#
import pytest

from gi.repository import Gtk

from aakaar import AakaarProject
from aakaar.aakaar_design_editor import AakaarDesignEditor, find_properties
from aakaar.aakaar_look import (
    add_style_class, get_look, get_shared_looks, get_shared_properties, get_shared_value, get_style_classes, give_look,
    remove_style_class, set_look, set_values, take_look,
)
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
    from gi.repository import GLib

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


def get(project, *names):
    objects = [project.get_object_by_name(1, name) for name in names]
    return objects[0] if len(objects) == 1 else objects


def value(obj, name):
    return obj.properties_dict[name].value


def code(project):
    return project.db.tostring(1)


def find(widget, kind):
    found = [widget] if isinstance(widget, kind) else []
    child = widget.get_first_child()
    while child:
        found += find(child, kind)
        child = child.get_next_sibling()
    return found


def show(project):
    window.project = project
    window.stack.set_visible_child_name("workspace")


# Margins


def test_margins_are_one_control(project):
    obj = get(project, "one")
    before = code(project)
    editor = AakaarDesignEditor(object=obj)
    margins = editor.margin_editor
    names = [label.props.label for label in find(editor, Gtk.Label)]
    assert margins and names.count("Space around") == 1 and "Margin top" not in names
    assert not margins.sides_button.props.active

    start = project.history_index
    for n in range(1, 13):
        margins.all.set_value(n)
    margins.close()
    assert [value(obj, f"margin-{side}") for side in ["top", "bottom", "start", "end"]] == ["12"] * 4
    assert project.get_undo_redo_msg()[0] == "Change the space around"

    margins.sides["margin-start"].set_value(24)
    margins.close()
    assert value(obj, "margin-start") == "24" and value(obj, "margin-end") == "12"
    assert margins.all.get_text() == "Different"
    # Looking at it does not write anything
    again = AakaarDesignEditor(object=obj).margin_editor
    assert again.sides_button.props.active and again.all.get_text() == "Different" and value(obj, "margin-end") == "12"

    project.undo()
    project.undo()
    assert project.history_index == start and code(project) == before
    process(0.1)


# Search


def test_find_properties(project):
    obj = get(project, "one")

    def names(*args):
        return [prop.property_id for prop in find_properties(obj, *args)]

    assert names("tooltip")[0].startswith("tooltip")
    assert names("transparent") == ["opacity"]
    assert set(names("fill width")) >= {"hexpand"}
    # The name in GTK works too, with or without lines
    assert names("width-request")[0] == names("width request")[0] == "width-request"
    assert set(names("padding")) >= {"margin-top", "margin-end"}
    assert names("nothing like this") == []
    # How it is placed in its container
    grid = project.add_object(1, "GtkGrid", None, get(project, "box").object_id)
    child = project.add_object(1, "GtkLabel", None, grid.object_id)
    ids = [prop.property_id for prop in find_properties(child, "column")]
    assert "column" in ids if project.target_tk == "gtk-4.0" else "column" not in ids


def test_only_changed(project):
    obj = get(project, "one")
    start = [prop.property_id for prop in find_properties(obj, only_changed=True)]
    obj.properties_dict["opacity"].value = "0.5"
    obj.properties_dict["tooltip-text"].value = "Help"
    found = [prop.property_id for prop in find_properties(obj, only_changed=True)]
    assert set(found) - set(start) == {"opacity", "tooltip-text"}
    assert [prop.property_id for prop in find_properties(obj, "tool", True)] == ["tooltip-text"]


def test_search_and_reset_on_the_page(project):
    show(project)
    obj = get(project, "one")
    project.set_selection([obj])
    process()
    page = bench.design_editor
    assert page.tools.props.visible and bench.more_properties.props.visible

    page.search.set_text("opacity")
    process()
    assert page.filtering and not bench.more_properties.props.visible
    spins = find(page.content, Gtk.SpinButton)
    assert len(spins) == 1
    spins[0].set_value(0.5)
    process()
    assert value(obj, "opacity") == "0.5"

    page.search.set_text("")
    page.changed_button.set_active(True)
    process()
    resets = [button for button in find(page.content, Gtk.Button) if button.props.icon_name == "edit-undo-symbolic"]
    n = len(resets)
    assert n >= 1
    # All of them back to how it started
    for i in range(n):
        [b for b in find(page.content, Gtk.Button) if b.props.icon_name == "edit-undo-symbolic"][0].emit("clicked")
        process(0.1)
    assert find_properties(obj, only_changed=True) == []
    assert any("Nothing is changed" in label.props.label for label in find(page.content, Gtk.Label))

    page.changed_button.set_active(False)
    process()
    assert not page.filtering and bench.more_properties.props.visible


# Looks


def test_copy_the_look(project):
    one, two, text = get(project, "one", "two", "text")
    set_look(one, "suggested-action")
    add_style_class(one, "my-style")
    add_style_class(two, "old")
    one.properties_dict["margin-top"].value = "12"
    one.properties_dict["halign"].value = "center"
    one.properties_dict["label"].value = "Save"
    two.properties_dict["opacity"].value = "0.5"
    before = code(project)

    assert give_look(take_look(one), [two, text]) == 2
    assert set(get_style_classes(two)) == {"suggested-action", "my-style"}
    # A text can not be highlighted the way a button is
    assert get_style_classes(text) == ["my-style"]
    assert value(two, "margin-top") == value(text, "margin-top") == "12" and value(text, "halign") == "center"
    assert value(two, "opacity") == value(one, "opacity") and not value(two, "label")
    after = code(project)
    project.undo()
    assert code(project) == before
    project.redo()
    assert code(project) == after


def test_styles_in_the_property(project):
    """Agents and other .ui files can have them there instead of in <style>"""
    if project.target_tk == "gtk+-3.0":
        pytest.skip("GTK 3 has no such property")
    one, two = get(project, "one", "two")
    prop = one.properties_dict["css-classes"]
    prop.value = "suggested-action\nmy-style"
    add_style_class(one, "more")
    assert get_style_classes(one) == ["suggested-action", "my-style", "more"] and get_look(one) == "suggested-action"
    give_look(take_look(one), [two])
    assert set(get_style_classes(two)) == {"suggested-action", "my-style", "more"}

    # Another look replaces the one there
    set_look(one, "destructive-action")
    assert prop.value == "my-style" and get_look(one) == "destructive-action"
    project.undo()
    assert prop.value == "suggested-action\nmy-style" and get_look(one) == "suggested-action"
    set_look(one, None)
    remove_style_class(one, "my-style")
    assert get_style_classes(one) == ["more"] and not prop.has_value()
    assert "css-classes" not in code(project)


def test_copy_the_look_with_actions(project):
    show(project)
    one, two, text = get(project, "one", "two", "text")
    one.properties_dict["opacity"].value = "0.25"
    window.copied_look = None
    project.set_selection([one])
    process(0.1)
    assert not window.actions["paste_look"].get_enabled()
    window.actions["copy_look"].activate(None)
    project.set_selection([two, text])
    process(0.1)
    assert window.actions["paste_look"].get_enabled()
    window.actions["paste_look"].activate(None)
    assert value(two, "opacity") == value(text, "opacity") == "0.25"
    project.set_selection([project.get_ui_list()[0]])
    process(0.1)
    assert not window.actions["copy_look"].get_enabled() and not window.actions["paste_look"].get_enabled()


# Several


def test_shared_properties(project):
    one, two, text = get(project, "one", "two", "text")
    shared = [name for _title, properties in get_shared_properties([one, text]) for name, _plain in properties]
    assert "opacity" in shared and "halign" in shared and "label" not in shared and "spacing" not in shared
    assert get_shared_value([one, two], "opacity")[1]
    one.properties_dict["opacity"].value = "0.5"
    assert get_shared_value([one, two], "opacity") == ("0.5", False)
    assert [name for name, _title in get_shared_looks([one, two])] and get_shared_looks([one, text]) == []

    start = project.history_index
    before = code(project)
    assert set_values([one, two, text], {"opacity": "0.5", "hexpand": "True"})
    assert not set_values([one, two, text], {"opacity": "0.5"})
    assert [value(obj, "opacity") for obj in [one, two, text]] == ["0.5"] * 3
    assert project.get_undo_redo_msg()[0] == "Change 3 elements"
    project.undo()
    assert code(project) == before and project.history_index == start


def test_page_for_several(project):
    show(project)
    one, two, text = get(project, "one", "two", "text")
    project.set_selection([one])
    process(0.1)
    signals = window.object_editor.signals_page
    assert signals.props.visible

    two.properties_dict["opacity"].value = "0.5"
    project.set_selection([one, two])
    process()
    page = bench.design_editor
    assert page.objects == [one, two] and bench.inspector_title.get_title() == "2 elements"
    assert not signals.props.visible and not bench.more_properties.props.visible and not page.tools.props.visible

    # Opening the page changes nothing, one is still different
    assert value(two, "opacity") == "0.5"
    differs = [button for button in find(page.content, Gtk.Button) if button.props.label == "Differs"]
    assert len(differs) == 1
    differs[0].emit("clicked")
    assert value(two, "opacity") == value(one, "opacity")

    # Leaving at once does not lose the last change, and the next ones do not get it
    page.margin_editor.all.set_value(18)
    project.set_selection([text])
    process()
    assert value(one, "margin-top") == value(two, "margin-end") == "18" and value(text, "margin-top") in [None, "0"]
    assert signals.props.visible and page.objects == [text] and page.tools.props.visible

    before, start = code(project), project.history_index
    project.set_selection([one, two])
    process(0.1)
    window.remove_selection()
    process(0.1)
    assert get(project, "one", "two") == [None, None] and get(project, "text")
    # All of them are one step to undo
    assert project.get_undo_redo_msg()[0] == "Remove 2 elements"
    project.undo()
    assert code(project) == before and project.history_index == start
    # What is in another one goes with it
    project.set_selection([get(project, "box"), get(project, "text")])
    window.remove_selection()
    assert get(project, "box", "text") == [None, None]
    project.undo()
    assert code(project) == before
