#!/usr/bin/pytest
#
# Tests of comparing two versions of a project, and going from one to the other
#
# SPDX-License-Identifier: LGPL-2.1-only
#
import json
import os
import random

import pytest

from aakaar import AakaarProject
from aakaar.aakaar_compare import get_changes
from aakaar.aakaar_contents import AakaarContents
from aakaar.aakaar_design_editor import add_style_class
from aakaar.aakaar_links import add_link, get_links
from aakaar.aakaar_update import update_project

WINDOW = """<interface>
  <requires lib="gtk" version="4.0"/>
  <object class="GtkWindow" id="window">
    <property name="title">Notes</property>
    <property name="child">
      <object class="GtkBox" id="box">
        <child><object class="GtkLabel" id="label"><property name="label">Hello</property></object></child>
        <child><object class="GtkButton" id="button"><property name="label">Open</property></object></child>
      </object>
    </property>
  </object>
  <object class="GtkWindow" id="other"/>
</interface>
"""


@pytest.fixture
def project(tmp_path):
    (tmp_path / "window.ui").write_text(WINDOW)
    (tmp_path / "style.css").write_text("label { color: red; }\n")
    project = AakaarProject(target_tk="gtk-4.0", filename=str(tmp_path / "app.aakaar"))
    project.import_file("window.ui")
    project.add_css(str(tmp_path / "style.css"))
    ui = project.get_ui_list()[0]
    add_link(project.get_object_by_name(ui.ui_id, "button"), project.get_object_by_name(ui.ui_id, "other"))
    project.save()
    return project


def change_on_disk(project, change):
    """What an agent does, with a project of its own"""
    other = AakaarProject(filename=project.filename)
    change(other, other.get_ui_list()[0])
    other.save()
    fresh = AakaarProject(filename=project.filename)
    assert fresh.is_complete
    return fresh


def get(project, name):
    return next(obj for ui in project.get_ui_list() if (obj := project.get_object_by_name(ui.ui_id, name)))


def add_button(project, ui):
    box = get(project, "box")
    button = project.add_object(ui.ui_id, "GtkButton", f"added{box.get_n_items()}", box.object_id)
    button.properties_dict["label"].value = "New"


def add_screen(project, ui):
    new = project.add_ui(os.path.join(project.dirname, "dialog.ui"))
    project.add_object(new.ui_id, "GtkWindow", "dialog")


def remove_screen(project, ui):
    project.remove_ui(ui)


def change_styles(project, ui):
    css = project.get_css_providers()[0]
    css.css = "label { color: blue; }\n"
    css.priority = 300
    css.is_global = False
    css.add_ui(ui)
    new = project.add_css(os.path.join(project.dirname, "more.css"))
    new.css = "button { color: green; }\n"


def remove_styles(project, ui):
    project.remove_css(project.get_css_providers()[0])


def change_links(project, ui):
    source = get(project, "button")
    add_link(source, get(project, "label"), "hide")


def add_bundle(project, ui):
    bundle = project.add_gresource("gresources", gresources_filename="app.gresource.xml")
    prefix = project.add_gresource("gresource", parent_id=bundle.gresource_id, gresource_prefix="/app")
    project.add_gresource("file", parent_id=prefix.gresource_id, file_filename="picture.png")


def add_unnamed_screen(project, ui):
    new = project.add_ui()
    project.add_object(new.ui_id, "GtkLabel", "nowhere")


CHANGES = [
    add_button, add_screen, remove_screen, change_styles, remove_styles, change_links, add_bundle, add_unnamed_screen
]


@pytest.mark.parametrize("change", CHANGES, ids=lambda change: change.__name__)
def test_update_is_one_step(project, change):
    before = project.get_contents()
    fresh = change_on_disk(project, change)
    start = project.history_index

    assert update_project(project, fresh.get_contents(), "Reload")
    assert project.get_contents().is_same_design(fresh.get_contents())
    assert "Reload" in project.get_undo_redo_msg()[0]

    project.undo()
    assert project.history_index == start
    assert project.get_contents().is_same_design(before)
    project.redo()
    assert project.get_contents().is_same_design(fresh.get_contents())


def test_update_keeps_the_rest(project):
    label = get(project, "label")
    project.set_selection([label])

    def change(other, ui):
        add_screen(other, ui)
        change_styles(other, ui)

    fresh = change_on_disk(project, change)
    assert update_project(project, fresh.get_contents(), "Reload")
    # The very same object, the screen did not change
    assert project.get_selection() == [label]

    fresh = change_on_disk(project, add_button)
    assert update_project(project, fresh.get_contents(), "Reload")
    # A new one in its place
    assert [obj.name for obj in project.get_selection()] == ["label"]
    assert len(get_links(project, label.ui_id)) == 1


def test_update_with_the_same_does_nothing(project):
    start = project.history_index
    assert update_project(project, AakaarProject(filename=project.filename).get_contents(), "Reload")
    assert project.history_index == start


def test_update_replaces_what_is_not_saved(project):
    get(project, "label").properties_dict["label"].value = "Mine"
    mine = project.get_contents()
    fresh = change_on_disk(project, add_button)

    assert update_project(project, fresh.get_contents(), "Reload")
    assert get(project, "label").properties_dict["label"].value == "Hello"
    project.undo()
    assert project.get_contents().is_same_design(mine)


def test_update_which_is_not_possible_changes_nothing(project):
    before = project.get_contents()
    data = before.to_dict()
    data["files"]["window.ui"] = data["files"]["window.ui"].replace('id="label"', 'id="button"')
    data["files"]["style.css"] = "window { }\n"
    start = project.history_index

    assert not update_project(project, AakaarContents.from_dict(data), "Reload")
    assert project.history_index == start
    assert project.get_contents() == before
    assert not update_project(project, AakaarProject(target_tk="gtk+-3.0").get_contents(), "Reload")


def test_update_with_reusable_parts(project):
    """A screen with a class, and another one which uses it. Whatever order they are in"""

    def change(other, ui):
        new = other.add_ui(os.path.join(other.dirname, "part.ui"))
        part = other.add_object(new.ui_id, "GtkBox", "MyPart")
        new.template_id = part.object_id
        other.add_object(ui.ui_id, "MyPart", "part", get(other, "box").object_id)

    before = project.get_contents()
    fresh = change_on_disk(project, change)
    if update_project(project, fresh.get_contents(), "Reload"):
        assert project.get_contents().is_same_design(fresh.get_contents())
        project.undo()
    assert project.get_contents().is_same_design(before)


@pytest.mark.parametrize("seed", range(6))
def test_update_between_random_versions(project, seed):
    chance = random.Random(seed)
    contents = [project.get_contents()]

    for _step in range(4):
        change = chance.choice([add_button, change_links, change_styles, add_unnamed_screen])

        def change_once(other, ui):
            try:
                change(other, ui)
            except Exception:
                add_unnamed_screen(other, ui)

        contents.append(change_on_disk(project, change_once).get_contents())

    for _step in range(8):
        wanted = AakaarContents.from_dict(json.loads(json.dumps(chance.choice(contents).to_dict())))
        assert update_project(project, wanted, "Reload")
        assert project.get_contents().is_same_design(wanted)

    while project.history_index:
        project.undo()
    assert not project.get_ui_list() or project.get_contents()


def describe(project, change):
    before = project.get_contents()
    return [f"{c.file_title}: {c.text}" for c in get_changes(before, change_on_disk(project, change).get_contents())]


@pytest.mark.parametrize("change, expected", [
    (add_button, ["window.ui: Button “New” was added to Row box"]),
    (add_screen, ["dialog.ui: New screen"]),
    (remove_screen, ["window.ui: Not in the project anymore"]),
    (change_links, [
        "window.ui: Button “Open”: runs on_button_clicked_2 for clicked",
        "window.ui: New link: button → hide label",
    ]),
    (remove_styles, ["style.css: Not in the project anymore"]),
    (add_bundle, ["app.gresource.xml: New resource bundle"]),
], ids=lambda value: getattr(value, "__name__", ""))
def test_changes_in_plain_words(project, change, expected):
    found = describe(project, change)
    assert found == expected


def test_changes_of_elements(project):
    def change(other, ui):
        button, label, box = get(other, "button"), get(other, "label"), get(other, "box")
        button.properties_dict["label"].value = "Save " + "a very long text " * 5
        button.add_signal("GtkButton", "clicked", "save_it")
        add_style_class(button, "suggested-action")
        box.properties_dict["orientation"].value = "vertical"
        box.properties_dict["spacing"].value = 6
        label.properties_dict["label"].translatable = True

    found = describe(project, change)
    assert "window.ui: Row box: Direction is “vertical”" in found
    assert "window.ui: Row box: Space between is “6”" in found
    assert any("it was “Open”" in line and "…" in line for line in found)
    assert any("runs save_it for clicked" in line for line in found)
    assert any("has the style suggested-action" in line for line in found)


def test_changes_of_places(project):
    def change(other, ui):
        box = get(other, "box")
        inner = other.add_object(ui.ui_id, "GtkBox", "inner", box.object_id)
        other.add_object(ui.ui_id, "GtkImage", None, inner.object_id)
        other.remove_object(get(other, "label"))

    # Only the outer ones of what comes and goes together
    assert describe(project, change) == [
        "window.ui: Row inner was added to Row box",
        "window.ui: Text “Hello” was removed from Row box",
    ]

    def move(other, ui):
        other.db.execute("UPDATE object SET position=9 WHERE name='button';")
        other.db.execute("UPDATE object SET position=0 WHERE name='inner';")
        other.db.execute("UPDATE object SET position=1 WHERE name='button';")

    project = AakaarProject(filename=project.filename)
    found = describe(project, move)
    assert len(found) == 1 and "was moved in Row box" in found[0]


def test_same_versions_have_no_changes(project):
    assert describe(project, lambda other, ui: None) == []
