#!/usr/bin/pytest
#
# Tests of the options, menu entries, pictures and example rows
#
# SPDX-License-Identifier: LGPL-2.1-only
#
import io
import os
import zipfile

import pytest

from aakaar import AakaarProject
from aakaar.aakaar_export import export_zip
from aakaar.aakaar_fill import (
    add_menu_entry, add_menu_line, can_fill, fill_with_examples, get_entry_shortcut, get_menu, get_menu_entries, get_options,
    has_options, move_menu_entry, parse_shortcut, remove_menu_entry, remove_menu_line, set_entry_label, set_entry_shortcut,
    set_options, set_picture, take_picture_file, AakaarMenuLine,
)
from aakaar.aakaar_placement import add_element
from aakaar.aakaar_plain_names import get_elements
from aakaar.aakaar_starter_code import get_starter_code


def create(tmp_path, target="gtk-4.0", modern=False):
    project = AakaarProject(target_tk=target, filename=str(tmp_path / "app.aakaar"))
    if modern:
        project.use_modern_look()
    ui = project.add_ui("app.ui")
    window = project.add_object(ui.ui_id, "GtkWindow", "window")
    project.add_object(ui.ui_id, "GtkBox", "box", window.object_id)
    return project


@pytest.fixture(params=["gtk-4.0", "gtk+-3.0"])
def project(request, tmp_path):
    return create(tmp_path, request.param)


@pytest.fixture
def modern(tmp_path):
    return create(tmp_path, modern=True)


def add(project, type_id, name=None):
    return project.add_object(1, type_id, name, project.get_object_by_name(1, "box").object_id)


def get_code(project):
    return project.db.tostring(1)


def reload(project):
    """The same as it is in the files"""
    assert project.save()
    other = AakaarProject(filename=project.filename)
    assert other.db.tostring(1) == get_code(project)
    return other


# Options


def add_choice(project):
    return add(project, "GtkDropDown" if "GtkDropDown" in project.type_info else "GtkComboBoxText", "choice")


def test_options(project):
    obj = add_choice(project)
    before = get_code(project)
    assert has_options(obj) and get_options(obj) == []

    start = project.history_index
    assert set_options(obj, ["Small", " Medium ", "", "Large"])
    assert get_options(obj) == ["Small", "Medium", "Large"]
    assert get_code(project).count('<item translatable="yes">') == 3
    assert get_options(reload(project).get_object_by_name(1, "choice")) == ["Small", "Medium", "Large"]
    assert not set_options(obj, ["Small", "Medium", "Large"])

    set_options(obj, ["Large"])
    assert get_options(obj) == ["Large"]
    project.undo()
    assert get_options(obj) == ["Small", "Medium", "Large"]
    project.undo()
    assert project.history_index == start and get_code(project) == before and get_options(obj) == []
    project.redo()
    assert get_options(obj) == ["Small", "Medium", "Large"]


def test_options_keep_what_translators_need(project):
    obj = add_choice(project)
    set_options(obj, ["One", "Two", "Three"])
    holder = project.get_object_by_id(1, obj.properties_dict["model"].inline_object_id) if "GtkDropDown" == obj.type_id else obj
    items = [item for data in holder.data for item in data.children]
    items[1].translation_comments = "The number"
    set_options(obj, ["Zero", "Two", "Three", "Four"])
    code = get_code(project)
    assert code.count("The number") == 1 and 'comments="The number"' in code.split("Two")[0].splitlines()[-1]


def test_options_of_somewhere_else(modern):
    obj = add_choice(modern)
    modern.add_object(1, "GtkSingleSelection", None, obj.object_id, inline_property="model")
    assert not has_options(obj) and get_options(obj) == []

    row = add(modern, "AdwComboRow")
    strings = modern.add_object(1, "GtkStringList", None, row.object_id, inline_property="model")
    strings.properties_dict["strings"].value = "One\nTwo"
    assert get_options(row) == ["One", "Two"]
    set_options(row, ["One", "Three"])
    assert get_options(row) == ["One", "Three"] and "strings" not in get_code(modern)


# Menus


def get_texts(menu):
    return ["-" if isinstance(entry, AakaarMenuLine) else entry.properties_dict["label"].value
            for entry in get_menu_entries(menu)]


def test_menu(project):
    obj = add(project, "GtkMenuButton", "button")
    before, start = get_code(project), project.history_index
    save = add_menu_entry(obj, "Save as…")
    menu = get_menu(obj)
    assert menu.name == "menu" and save.properties_dict["action"].value == "app.save-as"
    quit_ = add_menu_entry(obj, "Quit")
    assert get_texts(menu) == ["Save as…", "Quit"]

    # The action follows the name until it has one of its own
    set_entry_label(quit_, "Close")
    assert quit_.properties_dict["action"].value == "app.close"
    quit_.properties_dict["action"].value = "win.close"
    set_entry_label(quit_, "Close it")
    assert quit_.properties_dict["action"].value == "win.close"

    add_menu_line(obj)
    about = add_menu_entry(obj, "About")
    more = add_menu_entry(obj, "More", True)
    add_menu_entry(more, "Help")
    assert get_texts(menu) == ["Save as…", "Close it", "-", "About", "More"]
    assert get_texts(more) == ["Entry", "Help"]

    # Also over the line
    assert move_menu_entry(about, -1)
    assert get_texts(menu) == ["Save as…", "Close it", "About", "-", "More"]
    assert move_menu_entry(about, -1) and move_menu_entry(about, -1) and not move_menu_entry(about, -1)
    assert get_texts(menu) == ["About", "Save as…", "Close it", "-", "More"]
    assert move_menu_entry(quit_, 1)
    assert get_texts(menu) == ["About", "Save as…", "-", "Close it", "More"]

    set_entry_shortcut(save, "<Control>s")
    assert get_entry_shortcut(save) == "<Control>s"
    other = reload(project)
    assert get_texts(get_menu(other.get_object_by_name(1, "button"))) == ["About", "Save as…", "-", "Close it", "More"]
    set_entry_shortcut(save, None)
    assert "accel" not in get_code(project)

    remove_menu_line(next(entry for entry in get_menu_entries(menu) if isinstance(entry, AakaarMenuLine)))
    assert get_texts(menu) == ["About", "Save as…", "Close it", "More"]
    remove_menu_entry(more)
    assert get_texts(menu) == ["About", "Save as…", "Close it"]
    reload(project)

    while project.history_index > start:
        project.undo()
    assert get_code(project) == before


def test_shortcuts():
    assert parse_shortcut("Ctrl+Shift+S") == "<Control><Shift>s"
    assert parse_shortcut("ctrl++") == "<Control>plus" and parse_shortcut("Ctrl+,") == "<Control>comma"
    assert parse_shortcut("F1") == "F1"
    assert parse_shortcut("<Alt>x") == "<Alt>x"
    assert parse_shortcut("Meh+S") is None and parse_shortcut("") == ""


def test_menu_in_the_starter_code(project):
    obj = add(project, "GtkMenuButton")
    add_menu_entry(obj, "Save as…")
    entry = add_menu_entry(obj, "Close")
    entry.properties_dict["action"].value = "win.save-as"
    code = get_starter_code(project, project.get_ui_list()[0])
    compile(code, "main.py", "exec")
    assert "def on_save_as(action, value):\n    # Save as…" in code and "def on_save_as_2(action, value):" in code
    assert 'window.insert_action_group("app", actions)' in code and 'window.insert_action_group("win", actions)' in code
    assert "Gio, Gtk" in code


# Pictures


def test_picture(project, tmp_path):
    obj = add(project, "GtkImage", "image")
    obj.properties_dict["icon-name"].value = "go-home"
    (tmp_path / "photos").mkdir()
    (tmp_path / "photos" / "cat.png").write_bytes(b"cat")
    set_picture(obj, take_picture_file(obj, str(tmp_path / "photos" / "cat.png")))
    assert obj.properties_dict["file"].value == "photos/cat.png"
    assert obj.properties_dict["icon-name"].value is None
    project.undo()
    assert obj.properties_dict["icon-name"].value == "go-home" and obj.properties_dict["file"].value is None
    project.redo()

    # Nothing outside of the project is found on another computer
    elsewhere = tmp_path.parent / f"{tmp_path.name}-elsewhere"
    elsewhere.mkdir()
    (elsewhere / "cat.png").write_bytes(b"another cat")
    assert take_picture_file(obj, str(elsewhere / "cat.png")) == "images/cat.png"
    assert take_picture_file(obj, str(elsewhere / "cat.png")) == "images/cat.png"
    (elsewhere / "cat.png").write_bytes(b"dog")
    assert take_picture_file(obj, str(elsewhere / "cat.png")) == "images/cat2.png"
    assert (tmp_path / "images" / "cat.png").read_bytes() == b"another cat"

    data, _n, missing = export_zip(project, "app")
    assert "app/photos/cat.png" in zipfile.ZipFile(io.BytesIO(data)).namelist() and not missing
    assert "os.chdir(FOLDER)" in get_starter_code(project, project.get_ui_list()[0])
    os.unlink(tmp_path / "photos" / "cat.png")
    assert export_zip(project, "app")[2] == ["photos/cat.png"]


def test_picture_of_a_screen_in_a_folder(project, tmp_path):
    project.get_ui_list()[0].filename = "ui/app.ui"
    (tmp_path / "cat.png").write_bytes(b"cat")
    obj = add(project, "GtkImage")
    assert take_picture_file(obj, str(tmp_path / "cat.png")) == "../cat.png"
    set_picture(obj, "../cat.png")
    assert "app/cat.png" in zipfile.ZipFile(io.BytesIO(export_zip(project, "app")[0])).namelist()


# Examples


@pytest.mark.parametrize("is_modern", [False, True])
@pytest.mark.parametrize("target, type_id, count", [
    ("gtk-4.0", "GtkListBox", 3), ("gtk-4.0", "GtkFlowBox", 6), ("gtk-4.0", "GtkListView", 1), ("gtk-4.0", "GtkGridView", 1),
    ("gtk-4.0", "GtkColumnView", 1), ("gtk+-3.0", "GtkListBox", 3), ("gtk+-3.0", "GtkFlowBox", 6),
])
def test_examples(tmp_path, is_modern, target, type_id, count):
    project = create(tmp_path, target, is_modern and target == "gtk-4.0")
    obj = add(project, type_id, "list")
    before, start = get_code(project), project.history_index
    assert can_fill(obj) and fill_with_examples(obj)
    assert not can_fill(obj) and not fill_with_examples(obj)
    assert project.history_index_max > start and project.get_selection() == [obj]
    if count > 1:
        assert obj.n_items == count
    reload(project)
    project.undo()
    assert get_code(project) == before and project.history_index == start


def test_new_elements_are_not_empty(modern):
    modern.set_selection([modern.get_object_by_name(1, "box")])
    for name in ["Drop-down", "Menu button", "Choice row"]:
        element = next(element for element in get_elements() if element.name == name)
        obj = add_element(modern, modern.type_info[element.get_type_id(modern)], element.properties, name) \
            if name != "Choice row" else None
        if name == "Choice row":
            add(modern, "AdwPreferencesGroup")
            obj = add_element(modern, modern.type_info["AdwComboRow"], element.properties, name)
        assert get_options(obj) == ["Option 1", "Option 2", "Option 3"] or get_texts(get_menu(obj)) == ["Settings", "About"]
    # The complete list is for those who know what they want
    assert get_options(add_element(modern, modern.type_info["GtkDropDown"])) == []
