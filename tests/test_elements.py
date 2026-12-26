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

from aakaar import AakaarProject
from aakaar.aakaar_placement import add_element, get_add_problem
from aakaar.aakaar_plain_events import _get_all_events, get_event_title, get_events, get_handler_name
from aakaar.aakaar_plain_names import get_element_names, get_elements, get_object_name, get_object_text, get_type_name


@pytest.fixture(params=["gtk-4.0", "gtk+-3.0"])
def project(request):
    return AakaarProject(target_tk=request.param)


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
        if element.name == "List row":
            add(project, "GtkListBox")
        obj = add_element(project, project.type_info[type_id], element.properties, element.name)
        assert obj, element.name
        for property_id, value in element.properties.items():
            prop = obj.properties_dict.get(property_id, None)
            if prop and value in project.type_info:
                assert project.get_object_by_id(obj.ui_id, prop.inline_object_id or prop.value).type_id == value
            elif prop:
                assert prop.value == value


def test_all_elements_of_libadwaita():
    names = set()
    for element in get_elements():
        project = AakaarProject(target_tk="gtk-4.0")
        project.use_modern_look()
        type_id = element.get_type_id(project)
        if type_id is None:
            continue
        info = project.type_info[type_id]
        if get_add_problem(project, info) or info.is_a("GtkListBoxRow"):
            add(project, "AdwPreferencesGroup")
        obj = add_element(project, info, element.properties, element.name)
        assert obj and obj.type_id == type_id, element.name
        project.db.tostring(1)
        names.add(element.name)
        assert element.key.isalpha()
    assert {"File chooser", "Color chooser", "Question", "Settings page", "Fold-out row"} <= names
    assert len({element.key for element in get_elements()}) == len(get_elements())


def test_chooser_buttons_work():
    project = AakaarProject(target_tk="gtk-4.0")
    element = next(e for e in get_elements() if e.key == "colordialogbutton")
    obj = add_element(project, project.type_info["GtkColorDialogButton"], element.properties, element.name)
    # Without a dialog nothing can be chosen
    assert "GtkColorDialog" in project.db.tostring(1)
    project.undo()
    assert project.get_ui_list() == [] and obj.name is None


def test_rows_in_a_row():
    project = AakaarProject(target_tk="gtk-4.0")
    project.use_modern_look()
    group = add(project, "AdwPreferencesGroup")
    row = add(project, "AdwExpanderRow")
    assert row.parent is group
    inside = add(project, "AdwSwitchRow")
    assert inside.parent is row
    # The next one goes to the same place
    assert add(project, "AdwSwitchRow").parent is row
    assert add(project, "AdwSwitchRow", group).parent is group
    # And nothing else goes in it
    assert add(project, "GtkButton", row).parent is not row


def test_bottom_bar():
    project = AakaarProject(target_tk="gtk-4.0")
    project.use_modern_look()
    view = add(project, "AdwToolbarView")
    bar = add(project, "GtkActionBar")
    assert (bar.parent, bar.type) == (view, "bottom")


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


def test_names_of_everything(project):
    """The quick way for the search says the same as asking each element"""
    for element in get_elements():
        if element.get_type_id(project):
            add_element(project, project.type_info[element.get_type_id(project)], element.properties, element.name)
    # The last one is a window of its own
    window = add(project, "GtkWindow")
    add(project, "GtkLabel", window).properties_dict["label"].value = "Two\nlines"
    add(project, "GtkBox").properties_dict["orientation"].value = "vertical"
    add(project, "GtkEntry").properties_dict["placeholder-text"].value = "Type"

    names = get_element_names(project)
    assert len(names) > 25
    # Texts which are only the ones GTK has by itself
    assert not any("null" in title for _ui_id, _object_id, title, _words in names)
    for ui_id, object_id, title, words in names:
        obj = project.get_object_by_id(ui_id, object_id)
        assert title == f"{get_object_name(obj)} {get_object_text(obj)}".strip()
        assert obj.type_id in words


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
    project = AakaarProject(target_tk="gtk-4.0")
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
        path = str(tmp_path / f"{target_tk}.aakaar")
        project = AakaarProject(target_tk=target_tk, filename=path)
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
        again = AakaarProject(target_tk=target_tk, filename=path)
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


def test_events_exist():
    """Every event has to be offered for its type in one of the toolkits"""
    missing = {(type_id, signal) for type_id, signal, title in _get_all_events()}
    for target, library in [("gtk-4.0", "libadwaita"), ("gtk+-3.0", "libhandy")]:
        project = AakaarProject(target_tk=target)
        project.library_info[library].enabled = True
        ui = project.add_ui()
        for type_id, signal in list(missing):
            # Abstract types and interfaces are used through the ones which have them
            types = [i for i in project.type_info.values() if i.instantiable and i.is_a(type_id)]
            for info in sorted(types, key=lambda i: i.type_id != type_id)[:3]:
                obj = project.add_object(ui.ui_id, info.type_id)
                if obj and signal in [f"{e.signal_id}::{e.detail}" if e.detail else e.signal_id for e in get_events(obj)]:
                    missing.discard((type_id, signal))
                    break
    assert not missing


def test_events(project):
    button = add(project, "GtkButton")
    events = get_events(button)
    assert events[0].title == "When clicked"
    assert get_handler_name(button, events[0]) == "on_button_clicked"
    signal = button.add_signal(events[0].owner_id, "clicked", "on_button_clicked")
    assert get_event_title(button, signal) == "When clicked"
    # Two buttons without a name do not share the function by accident
    other = add(project, "GtkButton", button.parent)
    assert get_handler_name(other, events[0]) == "on_button_clicked_2"

    switch = add(project, "GtkSwitch", button.parent)
    switch.name = "darkMode"
    event = get_events(switch)[0]
    assert (event.signal_id, event.detail) == ("notify", "active")
    assert get_handler_name(switch, event) == "on_dark_mode_active_changed"
    signal = switch.add_signal(event.owner_id, event.signal_id, "toggle_dark", detail=event.detail)
    assert get_event_title(switch, signal) == "When turned on or off"
    signal = switch.add_signal(event.owner_id, "notify", "other", detail="css-name")
    assert get_event_title(switch, signal) == "When “css-name” changes"
    assert '<signal name="notify::active" handler="toggle_dark"/>' in project.db.tostring(switch.ui_id)


def test_link_values(project):
    from aakaar.aakaar_linked_values import get_linked_properties, get_sources, link_value

    label = add(project, "GtkLabel")
    entry = add(project, "GtkEntry", label.parent)
    switch = add(project, "GtkSwitch", label.parent)
    prop = label.properties_dict["label"]
    assert get_linked_properties(label) == []

    sources = dict(get_sources(prop))
    assert label not in sources
    assert sources[entry][0].property_id == "text"
    link_value(prop, sources[entry][0])
    assert get_linked_properties(label) == [prop]
    # It needs a name to be found
    assert entry.name == "entry"
    code = project.db.tostring(label.ui_id)
    assert 'bind-source="entry" bind-property="text" bind-flags="sync-create"' in code

    # One step, name included
    project.undo()
    assert entry.name is None and not get_linked_properties(label)
    project.redo()

    link_value(prop, dict(get_sources(prop))[switch][0], both_ways=True)
    assert prop.bind_property.object is switch
    assert "bidirectional" in prop.bind_flags
    prop.clear_binding()
    assert "bind-" not in project.db.tostring(label.ui_id)


def test_object_code(project):
    button = add(project, "GtkButton")
    button.name = "save"
    code = project.db.object_tostring(button.ui_id, button.object_id)
    assert code.startswith('<object class="GtkButton" id="save"')
    button.parent.name = "MyWindow"
    button.ui.template_id = button.parent.object_id
    assert '<template class="MyWindow" parent="GtkWindow">' in project.db.object_tostring(button.ui_id, 1)


@pytest.mark.parametrize("target_tk", ["gtk-4.0", "gtk+-3.0"])
def test_what_can_not_be_placed(tmp_path, target_tk):
    project = AakaarProject(target_tk=target_tk, filename=str(tmp_path / "a.aakaar"))
    info = project.type_info.__getitem__

    # A window and columns are made when needed, rows need their list
    assert get_add_problem(project, info("GtkButton")) is None
    assert get_add_problem(project, info("GtkListBoxRow"))

    button = add_element(project, info("GtkButton"))
    assert get_add_problem(project, info("GtkListBoxRow"))
    assert add_element(project, info("GtkListBoxRow")) is None

    listbox = add_element(project, info("GtkListBox"))
    project.set_selection([button])
    assert get_add_problem(project, info("GtkListBoxRow")) is None
    # Into the list, even if something else is selected
    assert add_element(project, info("GtkListBoxRow")).parent == listbox

    project.set_selection([button])
    assert add_element(project, info("GtkHeaderBar"))
    assert get_add_problem(project, info("GtkHeaderBar"))


def test_the_form_of_the_guide(project):
    """docs/how-elements-fit.md says what these clicks give"""
    grid = add(project, "GtkGrid")
    assert grid.parent.type_id == "GtkWindow"
    entry = "GtkEntry"
    added = [add(project, type_id) for type_id in ["GtkLabel", entry, "GtkLabel", entry, "GtkButton"]]
    assert all(obj.parent == grid for obj in added)
    gtk3 = project.target_tk == "gtk+-3.0"
    names = ["left-attach", "top-attach"] if gtk3 else ["column", "row"]
    cells = [tuple(int(obj.layout_dict[name].value or 0) for name in names) for obj in added]
    assert cells == [(0, 0), (1, 0), (0, 1), (1, 1), (0, 2)]
