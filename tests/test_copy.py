#!/usr/bin/pytest
# SPDX-FileCopyrightText: Aakaar developers
# SPDX-License-Identifier: LGPL-2.1-only

"""
Copy, paste and duplicate
"""

import pytest

from aakaar import AakaarProject
from aakaar.aakaar_links import add_link, get_links
from aakaar.aakaar_placement import duplicate_elements, paste_elements


@pytest.fixture(params=["gtk-4.0", "gtk+-3.0"])
def project(request):
    project = AakaarProject(target_tk=request.param)
    project.add_ui()
    return project


def add(project, type_id, name, parent=None, **kwargs):
    return project.add_object(1, type_id, name, parent.object_id if parent else None, **kwargs)


def get_names(parent):
    return [parent.get_item(i).name for i in range(parent.get_n_items())]


def copy(project, *objects):
    project.set_selection(list(objects))
    project.copy()


def paste(project, *objects):
    if objects:
        project.set_selection(list(objects))
    return [obj.name for obj in paste_elements(project)]


def test_window_is_never_pasted_in_a_window(project):
    ui = project.get_ui_list()[0]
    window = add(project, "GtkWindow", "window")
    add(project, "GtkBox", "box", window)

    copy(project, window)
    assert paste(project) == ["window_2"]
    assert get_names(ui) == ["window", "window_2"]
    assert project.get_object_by_name(1, "window_2").parent is None
    assert project.get_object_by_name(1, "box_2").parent.name == "window_2"

    # Not even by asking for it
    assert project.paste_object(project.clipboard[0], 1, window.object_id) is None
    assert get_names(window) == ["box"]

    project.undo()
    assert get_names(ui) == ["window"]
    project.redo()
    assert get_names(ui) == ["window", "window_2"]


def test_paste_goes_next_to_the_original(project):
    window = add(project, "GtkWindow", "window")
    box = add(project, "GtkBox", "box", window)
    first = add(project, "GtkButton", "first", box)
    add(project, "GtkButton", "last", box)

    copy(project, first)
    assert paste(project) == ["first_2"]
    # The copy is selected, the next one goes after it
    assert paste(project) == ["first_3"]
    assert get_names(box) == ["first", "first_2", "first_3", "last"]

    inner = add(project, "GtkBox", "inner", box)
    assert paste(project, inner) == ["first_4"]
    assert get_names(inner) == ["first_4"]


def test_paste_makes_room(project):
    window = add(project, "GtkWindow", "window")
    button = add(project, "GtkButton", "button", window)

    copy(project, button)
    steps = project.history_index
    assert paste(project) == ["button_2"]
    column = button.parent
    assert column.type_id == "GtkBox" and column.parent is window
    assert get_names(column) == ["button", "button_2"]

    project.undo()
    assert project.history_index == steps
    assert button.parent is window and get_names(window) == ["button"]


def test_paste_a_container_next_to_itself(project):
    window = add(project, "GtkWindow", "window")
    box = add(project, "GtkBox", "box", window)
    add(project, "GtkLabel", "label", box)

    copy(project, box)
    assert paste(project) == ["box_2"]
    assert get_names(box.parent) == ["box", "box_2"]
    assert get_names(project.get_object_by_name(1, "box_2")) == ["label_2"]


def test_paste_in_a_grid_uses_a_free_cell(project):
    window = add(project, "GtkWindow", "window")
    grid = add(project, "GtkGrid", "grid", window)
    button = add(project, "GtkButton", "button", grid)

    copy(project, button)
    paste(project, grid)
    paste(project, grid)
    names = ["left-attach", "top-attach"] if project.target_tk == "gtk+-3.0" else ["column", "row"]
    cells = [
        tuple(int(grid.get_item(i).layout_dict[name].value or 0) for name in names) for i in range(grid.get_n_items())
    ]
    assert len(set(cells)) == 3


def test_cut_and_paste_somewhere_else(project):
    window = add(project, "GtkWindow", "window")
    box = add(project, "GtkBox", "box", window)
    button = add(project, "GtkButton", "button", box)
    other = add(project, "GtkBox", "other", box)

    project.set_selection([button])
    project.cut()
    assert get_names(box) == ["other"]
    # Something else can have the same id now
    add(project, "GtkLabel", "label", other)
    assert paste(project, other) == ["button"]
    assert get_names(other) == ["label", "button"]


def test_names_are_never_used_twice(project):
    window = add(project, "GtkWindow", "window")
    box = add(project, "GtkBox", "box", window)
    for name in ["item_1", "item_2", "item"]:
        add(project, "GtkLabel", name, box)

    project.set_selection([box])
    duplicate_elements(project)
    names = [row[0] for row in project.db.execute("SELECT name FROM object WHERE name IS NOT NULL;")]
    assert len(names) == len(set(names)) == 9


def test_duplicate(project):
    ui = project.get_ui_list()[0]
    window = add(project, "GtkWindow", "window")
    box = add(project, "GtkBox", "box", window)
    first = add(project, "GtkButton", "first", box)
    first.properties_dict["label"].value = "Hello"
    add(project, "GtkButton", "last", box)
    project.clipboard = []

    project.set_selection([first])
    steps = project.history_index
    copies = duplicate_elements(project)
    assert get_names(box) == ["first", "first_2", "last"]
    assert copies[0].properties_dict["label"].value == "Hello"
    assert project.get_selection() == copies
    # What was copied before is still there
    assert project.clipboard_count() == 0
    project.undo()
    assert project.history_index == steps
    assert get_names(box) == ["first", "last"]

    # What is inside of something selected comes with it
    project.set_selection([window, first])
    assert len(duplicate_elements(project)) == 1
    assert get_names(ui) == ["window", "window_2"]


def test_duplicate_keeps_the_place_in_a_header_bar(project):
    window = add(project, "GtkWindow", "window")
    bar = add(project, "GtkHeaderBar", "bar", window, child_type="titlebar")
    button = add(project, "GtkButton", "button", bar, child_type="end")

    project.set_selection([button])
    assert duplicate_elements(project)[0].type == "end"

    # There is no place for another one
    steps = project.history_index
    project.set_selection([bar])
    assert duplicate_elements(project) == []
    assert project.history_index == steps


def test_duplicate_menu_items(project):
    menu = add(project, "(menu)", "menu")
    item = add(project, "(item)", "item", menu)
    project.set_selection([item])
    assert duplicate_elements(project)[0].parent is menu


def test_links_are_copied(project):
    window = add(project, "GtkWindow", "window")
    box = add(project, "GtkBox", "box", window)
    button = add(project, "GtkButton", "button", box)
    dialog = add(project, "GtkWindow", "dialog")
    add_link(button, dialog)

    project.set_selection([button])
    copy = duplicate_elements(project)[0]
    links = get_links(project, 1, copy)
    assert [(link.source.name, link.target.name) for link in links] == [("button_2", "dialog")]


def test_nothing_to_paste(project):
    steps = project.history_index
    assert paste(project) == []
    project.set_selection([project.get_ui_list()[0]])
    assert duplicate_elements(project) == []
    assert project.history_index == steps
