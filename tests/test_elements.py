#!/usr/bin/pytest
#
# Tests of plain names and finding a place for new elements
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

import pytest

from aakaar import CmbProject
from aakaar.cmb_placement import add_element
from aakaar.cmb_plain_names import get_elements, get_object_name, get_object_text, get_type_name


@pytest.fixture(params=["gtk-4.0", "gtk+-3.0"])
def project(request):
    return CmbProject(target_tk=request.param)


def add(project, type_id, select=None):
    if select:
        project.set_selection([select])
    return add_element(project, project.type_info[type_id])


def test_names():
    assert get_type_name("GtkButton") == "Button"
    assert get_type_name("AdwApplicationWindow") == "Window"
    assert get_type_name("GtkCellRendererText") == "Cell Renderer Text"
    assert get_type_name("GListStore") == "List Store"
    assert get_type_name("MyWidget") == "My Widget"


def test_all_elements_can_be_added(project):
    for element in get_elements():
        type_id = element.get_type_id(project)
        if type_id is None:
            continue
        project.add_ui()
        project.set_selection([project.get_ui_list()[-1]])
        obj = add_element(project, project.type_info[type_id], element.properties, element.name)
        assert obj, element.name
        for property_id, value in element.properties.items():
            if prop := obj.properties_dict.get(property_id, None):
                assert prop.value == value


def test_first_element_gets_a_window(project):
    button = add(project, "GtkButton")
    assert button.parent.type_id == "GtkWindow"
    project.undo()
    assert not project.get_ui_list()


def test_box_names(project):
    box = add(project, "GtkBox")
    assert get_object_name(box) == "Row"
    box.properties_dict["orientation"].value = "vertical"
    assert get_object_name(box) == "Column"
    label = add(project, "GtkLabel")
    label.properties_dict["label"].value = "Hi"
    assert get_object_text(label) == "“Hi”"


def test_next_to_the_selection(project):
    box = add(project, "GtkBox")
    first = add(project, "GtkButton")
    second = add(project, "GtkButton")
    assert first.parent is box and second.parent is box
    inner = add(project, "GtkBox", box)
    assert inner.parent is box
    # Selecting the window finds the box in it
    assert add(project, "GtkLabel", box.parent).parent is box


def test_grid_cells(project):
    names = ["column", "row"] if project.target_tk == "gtk-4.0" else ["left-attach", "top-attach"]
    grid = add(project, "GtkGrid")
    cells = []
    for i in range(3):
        button = add(project, "GtkButton", grid)
        cells.append(tuple(int(button.layout_dict[name].value) for name in names))
    assert cells == [(0, 0), (1, 0), (0, 1)]


def test_title_bar(project):
    window = add(project, "GtkWindow")
    bar = add(project, "GtkHeaderBar")
    assert bar.parent is window and bar.type == "titlebar"
    # The main area is still empty
    button = add(project, "GtkButton", window)
    assert button.parent is window


def test_libadwaita():
    project = CmbProject(target_tk="gtk-4.0")
    project.library_info["libadwaita"].enabled = True
    window = add(project, "AdwApplicationWindow")
    view = add(project, "AdwToolbarView", window)
    bar = add(project, "AdwHeaderBar", view)
    assert (bar.parent, bar.type) == (view, "top")
    page = add(project, "AdwPreferencesPage", view)
    assert page.parent is view
    # A page only takes groups
    group = add(project, "AdwPreferencesGroup", page)
    assert group.parent is page
    row = add(project, "AdwActionRow", page)
    assert row.parent is group


def test_first_screen(tmp_path):
    """What somebody new does: add, change, save and open it again"""
    for target_tk in ["gtk-4.0", "gtk+-3.0"]:
        path = str(tmp_path / f"{target_tk}.cmb")
        project = CmbProject(target_tk=target_tk, filename=path)
        ui = project.add_ui(str(tmp_path / f"{target_tk}.ui"))

        elements = {element.name: element for element in get_elements()}
        for name in ["Window", "Text", "Button"]:
            element = elements[name]
            info = project.type_info[element.get_type_id(project)]
            obj = add_element(project, info, element.properties, element.name)
        obj.properties_dict["label"].value = "Save"
        project.save()

        saved = project.db.tostring(ui.ui_id)
        assert "Save" in saved
        again = CmbProject(target_tk=target_tk, filename=path)
        assert again.db.tostring(again.get_ui_list()[0].ui_id) == saved


def test_redo_reorder_after_wrap(project):
    """The position of the wrapped element was missing in the history"""
    add(project, "GtkButton")
    column = add(project, "GtkLabel").parent
    column.reorder_child(column.get_item(1), 0)
    ui_id = column.ui_id
    states = [project.db.tostring(ui_id)]

    for i in range(2):
        project.undo()
        states.append(project.db.tostring(ui_id))
    for i in reversed(range(2)):
        project.redo()
        assert project.db.tostring(ui_id) == states[i]


def test_undo_tells_what_changed(project):
    """A list which follows the signals has to end up with the same children"""
    window = add(project, "GtkButton").parent
    ui = window.ui
    lists = {}

    def follow(parent):
        children = [parent.get_item(i) for i in range(parent.get_n_items())]
        lists[parent] = children

        def on_items_changed(model, position, removed, added):
            assert position + removed <= len(children)
            children[position:position + removed] = [model.get_item(position + i) for i in range(added)]

        parent.connect("items-changed", on_items_changed)

    follow(ui)
    follow(window)

    def check():
        for parent, children in lists.items():
            assert children == [parent.get_item(i) for i in range(parent.get_n_items())]

    # Wraps the button
    column = add(project, "GtkLabel").parent
    follow(column)
    column.reorder_child(column.get_item(1), 0)
    check()
    names = [child.type_id for child in lists[column]]
    assert names == ["GtkLabel", "GtkButton"]

    project.undo()
    check()
    assert [child.type_id for child in lists[column]] == ["GtkButton", "GtkLabel"]
    project.undo()
    del lists[column]
    check()
    assert [child.type_id for child in lists[window]] == ["GtkButton"]

    project.redo()
    check()
    assert [child.type_id for child in lists[window]] == ["GtkBox"]
    project.redo()
    check()
    box = lists[window][0]
    assert [box.get_item(i).type_id for i in range(2)] == ["GtkLabel", "GtkButton"]
