#!/usr/bin/pytest
#
# Tests of own templates and parts, earlier versions, the list of steps, pictures and layers
#
# SPDX-License-Identifier: LGPL-2.1-only
#
import os
import time

import pytest

from gi.repository import Gio, GLib

from aakaar import AakaarProject
from aakaar import aakaar_own_templates as own
from aakaar.aakaar_links import add_link, get_links
from aakaar.aakaar_placement import add_element, add_part
from aakaar.aakaar_starters import fill_screen, get_starters
from aakaar.aakaar_steps import get_steps, get_undo_redo_text
from aakaar.aakaar_versions import MAX_VERSIONS, add_version, list_versions
from . import utils

TOOLKITS = ["gtk-4.0", "gtk+-3.0"]
app = window = bench = None


def setup_module(module):
    global app, window, bench

    app, window = utils.aakaar_create_app("workbench")
    bench = window.workbench


def teardown_module(module):
    global app, window, bench
    utils.aakaar_destroy_app(app, window)
    app = window = bench = None


@pytest.fixture(autouse=True)
def own_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))


def process(seconds=0.05):
    loop = GLib.MainLoop()
    GLib.timeout_add(int(seconds * 1000), loop.quit)
    loop.run()


def wait_for(condition, seconds=15):
    end = time.monotonic() + seconds
    while not condition() and time.monotonic() < end:
        process(0.05)
    assert condition()


def create(tmp_path, target_tk="gtk-4.0"):
    project = AakaarProject(target_tk=target_tk, filename=str(tmp_path / "app.aakaar"))
    ui = project.add_ui("app.ui")
    win = project.add_object(ui.ui_id, "GtkWindow", "win")
    win.properties_dict["title"].value = "Shop"
    box = project.add_object(ui.ui_id, "GtkBox", "row", win.object_id)
    for type_id, name, label in [("GtkLabel", "text", "Your order"), ("GtkButton", "save", "Save")]:
        obj = project.add_object(ui.ui_id, type_id, name, box.object_id)
        obj.properties_dict["label"].value = label
        if target_tk == "gtk+-3.0":
            obj.properties_dict["visible"].value = "True"
    if target_tk == "gtk+-3.0":
        box.properties_dict["visible"].value = "True"
    return project, win, box, box.get_item(0), box.get_item(1)


@pytest.fixture
def shown(tmp_path):
    created = create(tmp_path)
    window.project = created[0]
    # The actions are for a project which is shown
    window._AakaarWindow__set_page("workspace")
    process()
    yield created
    window.project = None
    utils.process_all_pending_gtk_events()


# Templates


@pytest.mark.parametrize("target_tk", TOOLKITS)
def test_own_screens(tmp_path, target_tk):
    project, win, box, text, button = create(tmp_path, target_tk)
    add_link(button, text)
    n_known = len(get_starters())
    own.save_screen(win.ui, " My shop ")
    starter = get_starters()[-1]
    assert len(get_starters()) == n_known + 1
    assert (starter.id, starter.name, starter.is_own, starter.targets) == ("own:My shop", "My shop", True, {target_tk})

    other = AakaarProject(target_tk=target_tk, filename=str(tmp_path / "other.aakaar"))
    ui = other.add_ui("other.ui")
    fill_screen(ui, starter.id)
    assert ui.get_item(0).properties_dict["title"].value == "Shop"
    # What opens what is a part of it
    assert [(link.source.name, link.target.name) for link in get_links(other, ui.ui_id)] == [("save", "text")]

    own.remove(own.SCREENS, target_tk, "My shop")
    assert len(get_starters()) == n_known and own.list_names(own.SCREENS, target_tk) == []


def test_names_of_templates():
    assert own.get_name_problem("Größe 2") is None and own.list_names(own.PARTS, "gtk-4.0") == []
    assert all(own.get_name_problem(name) for name in ["", "  ", "a/b", ".hidden", "x" * 80])


@pytest.mark.parametrize("target_tk", TOOLKITS)
def test_own_parts(tmp_path, target_tk):
    project, win, box, text, button = create(tmp_path, target_tk)
    own.save_part(box, "Order")
    # Somebody else put something there
    with open(own.get_path(own.PARTS, target_tk, "Broken"), "w") as fd:
        fd.write("<part>")
    part, = own.get_parts(target_tk)
    assert (part.name, part.key, part.get_type_id(project), part.get_problem(project)) == ("Order", "own:Order", "GtkBox", None)

    project.set_selection([button])
    before, index = project.db.tostring(1), project.history_index
    added = add_part(project, part.item, part.name)
    assert added.type_id == "GtkBox" and added.n_items == 2 and added.parent is box and project.get_selection() == [added]
    # Names stay unique
    assert added.get_item(0).name == "text_2" and added.get_item(0).properties_dict["label"].value == "Your order"
    assert project.get_undo_redo_msg()[0] == "Add Order"
    project.undo()
    assert project.db.tostring(1) == before and project.history_index == index

    # In another project, which has nothing
    other = AakaarProject(target_tk=target_tk, filename=str(tmp_path / "other.aakaar"))
    assert add_part(other, own.get_parts(target_tk)[0].item, "Order").get_item(1).name == "save"


def test_parts_which_need_something(tmp_path):
    project = create(tmp_path)[0]
    project.library_info["libadwaita"].enabled = True
    row = project.add_object(1, "AdwActionRow", None, project.get_object_by_name(1, "row").object_id)
    own.save_part(row, "Row")
    part, = own.get_parts("gtk-4.0")
    assert part.get_problem(project) is None
    other = AakaarProject(target_tk="gtk-4.0")
    assert "libadwaita" in part.get_problem(other)
    assert part.get_problem(AakaarProject(target_tk="gtk+-3.0"))


def get_cards():
    flows = [child for child in utils.find_all(bench.elements.cards, "GtkFlowBox") if child.category == "My parts"]
    return [flows[0].get_child_at_index(i) for i in range(100) if flows[0].get_child_at_index(i)] if flows else []


def test_save_and_use_a_part(shown):
    project, win, box, text, button = shown
    project.set_selection([box])
    window.actions["save_template"].activate(None)
    dialog = window.template_dialog
    assert dialog.kind == own.PARTS and not dialog.save_button.get_sensitive()
    dialog.name_row.set_text("a/b")
    assert not dialog.save_button.get_sensitive() and "slash" in dialog.hint.get_label()
    dialog.name_row.set_text("Order")
    dialog.save_button.emit("clicked")
    card, = get_cards()
    assert card.element.name == "Order"

    project.set_selection([button])
    card.activate()
    assert box.n_items == 3 and box.get_item(2).type_id == "GtkBox"
    # Dropped on the canvas
    window.view.emit("element-dropped", "own:Order", 1, text.object_id, None)
    assert box.n_items == 4
    # The same name again
    project.set_selection([box])
    window.actions["save_template"].activate(None)
    window.template_dialog.name_row.set_text("Order")
    assert window.template_dialog.save_button.get_label() == "Replace"
    window.template_dialog.force_close()

    # A window is a screen
    project.set_selection([win])
    window.actions["save_template"].activate(None)
    assert window.template_dialog.kind == own.SCREENS and not window.template_dialog.what.get_visible()
    window.template_dialog.name_row.set_text("Shop")
    window.template_dialog.save()
    assert own.list_names(own.SCREENS, "gtk-4.0") == ["Shop"]

    own.remove(own.PARTS, "gtk-4.0", "Order")
    bench.elements.update_parts()
    assert get_cards() == []


def test_add_a_screen_from_a_template(shown):
    project, win, box, text, button = shown
    own.save_screen(win.ui, "Shop")
    index = project.history_index
    window.actions["add_from_template"].activate(None)
    dialog = window.template_dialog
    cards = list(utils.children(dialog.cards))
    assert [card.starter.id for card in cards][-2:] == ["first-start", "own:Shop"]
    cards[-1].button.emit("clicked")
    assert len(project.get_ui_list()) == 2 and project.get_selection()[0].name == "win"
    assert project.get_ui_list()[1].filename
    project.undo()
    assert len(project.get_ui_list()) == 1 and project.history_index == index
    window.add_screen("login")
    assert project.get_selection()[0].name == "login_window"


# Earlier versions


def test_versions_of_the_user(tmp_path):
    project, win, box, text, button = create(tmp_path)
    contents = [project.get_contents()]
    for i in range(MAX_VERSIONS + 5):
        text.properties_dict["label"].value = f"Text {i}"
        contents.append(project.get_contents())
        # Those of agents are not pushed out by them
        assert add_version(project.filename, contents[-2], contents[-1], author=None if i else "Agent", is_mine=bool(i))
    versions = list_versions(project.filename)
    assert len(versions) == MAX_VERSIONS + 1
    assert [version.is_mine for version in versions] == [True] * MAX_VERSIONS + [False]


def test_go_back_to_a_version(tmp_path):
    project = create(tmp_path)[0]
    project.save()
    window.open_project(project.filename, None)
    project = window.project
    process()
    text = project.get_object_by_name(1, "text")
    for label in ["One", "Two", "Three"]:
        text.properties_dict["label"].value = label
        window.save_project()
    # Nothing is different, there is nothing to remember
    window.save_project()

    window.actions["my_versions"].activate(None)
    dialog = window.review_dialog
    assert dialog.kinds.get_active_name() == "mine" and len(dialog.versions) == 3
    assert not dialog.go_back_button.get_sensitive()
    index = project.history_index
    dialog.list.select_row(dialog.list.get_row_at_index(2))
    dialog.go_back_button.emit("clicked")
    assert project.get_object_by_name(1, "text").properties_dict["label"].value == "One"
    assert project.history_index != index and not dialog.go_back_button.get_sensitive()
    dialog.toast.emit("button-clicked")
    assert project.get_object_by_name(1, "text").properties_dict["label"].value == "Three"
    assert project.history_index == index

    dialog.kinds.set_active_name("agents")
    assert dialog.versions == [] and dialog.stack.get_visible_child_name() == "empty"
    dialog.force_close()
    process(0.3)
    window.project = None


# Steps


def test_list_of_steps(shown):
    project, win, box, text, button = shown
    start = project.history_index
    codes = [project.db.tostring(1)]
    for obj, value in [(text, "One"), (button, "Two")]:
        obj.properties_dict["label"].value = value
        codes.append(project.db.tostring(1))
    project.history_push("Several things")
    project.history_push("Something in it")
    text.properties_dict["xalign"].value = "0"
    project.history_pop()
    text.properties_dict["wrap"].value = "True"
    project.history_pop()
    codes.append(project.db.tostring(1))

    steps = [step for step in project.get_history() if step[0] > start]
    assert len(steps) == 3 and steps[-1] == (project.history_index, "Several things")
    # The same as one after the other
    indexes = [start, *[index for index, message in steps]]
    for i in [0, 3, 1, 2, 0, 3]:
        project.go_to_step(indexes[i])
        assert project.history_index == indexes[i] and project.db.tostring(1) == codes[i]
    assert [step for step in project.get_history() if step[0] > start] == steps

    texts = dict(get_steps(project))
    assert texts[indexes[1]] == "Text: Text on screen is “One”" and texts[indexes[3]] == "Several things"
    assert get_undo_redo_text(project) == ["Several things", None]

    menu = window.history_button
    assert menu.get_sensitive()
    menu.popup()
    process()
    assert [row.index for row in menu.rows][:4] == [indexes[3], indexes[2], indexes[1], indexes[0]]
    assert menu.list.get_selected_row() is menu.rows[0] and menu.rows[-1].index == 0
    menu.list.emit("row-activated", menu.rows[2])
    assert project.history_index == indexes[1] and project.db.tostring(1) == codes[1]
    menu.popup()
    process()
    assert menu.list.get_selected_row().index == indexes[1] and menu.rows[0].has_css_class("dim-label")
    menu.popdown()


def test_steps_in_plain_words(tmp_path):
    project, win, box, text, button = create(tmp_path)

    def last():
        return get_undo_redo_text(project)[0]

    text.properties_dict["wrap"].value = "True"
    assert last() == "Text “Your order”: Wrap is on"
    text.properties_dict["mnemonic-widget"].value = str(button.object_id)
    assert last().endswith("is Button “Save”")
    button.properties_dict["label"].value = "A label which is much longer than what fits in one line of a list"
    assert last().startswith("Button: Text on screen is “A label") and "…" in last()
    project.set_selection([button])
    add_element(project, project.type_info["GtkSwitch"], name="Switch")
    assert last() == "Add Switch"
    # Nobody does this often, the text for developers is fine
    text.custom_fragment = "<x/>"
    assert last()


# Pictures


def test_save_as_picture(shown, tmp_path):
    project, win, box, text, button = shown
    window.actions["export_picture"].activate(None)
    dialog = window.picture_dialog
    wait_for(lambda: dialog.stack.get_visible_child_name() == "picture")
    dialog.schemes.set_active_name("light")
    wait_for(lambda: dialog.stack.get_visible_child_name() == "picture")
    assert dialog.get_file_name() == "app.png" and not dialog.windows.get_visible()
    assert dialog.save(Gio.File.new_for_path(str(tmp_path / "app.png")))
    light = (tmp_path / "app.png").read_bytes()
    assert light.startswith(b"\x89PNG")
    dialog.schemes.set_active_name("dark")
    wait_for(lambda: "dark" in dialog.pictures)
    assert dialog.png != light and dialog.get_file_name() == "app-dark.png"
    assert not dialog.save(Gio.File.new_for_path(str(tmp_path / "nowhere" / "app.png")))
    dialog.force_close()

    # Without a window there is nothing to see
    ui = project.add_ui("empty.ui")
    project.set_selection([ui])
    window.actions["export_picture"].activate(None)
    wait_for(lambda: window.picture_dialog.stack.get_visible_child_name() == "problem")
    assert not window.picture_dialog.save_button.get_sensitive()
    window.picture_dialog.force_close()


# Layers


def test_search_the_layers(shown):
    project, win, box, text, button = shown
    layers = window.list_view
    project.set_selection([button])
    bench.layers_search.set_text("your ORDER")
    wait_for(lambda: layers.search)
    items = layers.shown_items
    assert text in items and button not in items and win in items and items.index(win) < items.index(text)
    # What is selected stays selected, also when it is not found
    assert project.get_selection() == [button]
    layers.selection.select_item(items.index(text), True)
    assert project.get_selection() == [text]
    for words, found in [("GtkButton", button), ("save", button), ("row", box)]:
        layers.search = words
        assert found in layers.shown_items
    layers.search = "nothing like this"
    assert layers.shown_items == [] and project.get_selection() == [text]
    layers.search = ""
    items = layers.shown_items
    assert button in items and layers.selection.is_selected(items.index(text))

    # While something else changes
    layers.search = "added"
    label = project.add_object(1, "GtkLabel", "added", box.object_id)
    wait_for(lambda: label in layers.shown_items, 3)
    layers.search = ""


def get_objects():
    pictures = []
    handler = window.view.connect("picture", lambda view, ui_id, windows: pictures.append(windows))
    window.view.request_picture()
    wait_for(lambda: pictures)
    window.view.disconnect(handler)
    return {int(object_id) for item in pictures[-1] for object_id in item["objects"]}


@pytest.mark.parametrize("target_tk", TOOLKITS)
def test_hide_on_the_canvas(tmp_path, target_tk):
    project, win, box, text, button = create(tmp_path, target_tk)
    window.project = project
    window._AakaarWindow__set_page("workspace")
    project.set_selection([text])
    code, index = project.db.tostring(1), project.history_index
    wait_for(lambda: text.object_id in get_objects())

    window.actions["toggle_hidden"].activate(None)
    wait_for(lambda: text.object_id not in get_objects())
    assert button.object_id in get_objects() and project.is_hidden(text)
    # It is about the canvas, and not the design
    assert project.db.tostring(1) == code and project.history_index == index
    # Also after everything was drawn again
    button.custom_fragment = " "
    wait_for(lambda: text.object_id not in get_objects())
    # Not in the preview
    bench.preview = True
    wait_for(lambda: text.object_id in get_objects())
    bench.preview = False
    wait_for(lambda: text.object_id not in get_objects())

    project.set_hidden(None, False)
    wait_for(lambda: text.object_id in get_objects())

    # Something else can get its id
    project.set_hidden([text], True)
    project.remove_object(text)
    assert not project.has_hidden()
    assert os.path.exists(tmp_path)
    window.project = None
