#!/usr/bin/pytest
# SPDX-License-Identifier: LGPL-2.1-only
#
# GUI Unit Tests
#
# Copyright (C) 2023-2024  Juan Pablo Ugarte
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
# Authors:
#   Juan Pablo Ugarte <juanpablougarte@gmail.com>
#

import os
import pytest
import cairo

from aakaar import AakaarProject
from aakaar.aakaar_mcp_tools import AakaarAgentSession
from . import utils

basedir = os.path.dirname(__file__)

# Maximum mean squared error per channel for two screenshots to be considered equal
MAX_MSE = 1e-5


# Global GtkApplication and AakaarWindow
app = None
window = None


def setup_module(module):
    global app, window
    app, window = utils.aakaar_create_app()


def teardown_module(module):
    global app, window
    utils.aakaar_destroy_app(app, window)
    app = None
    window = None


def window_assert_screenshot(original_basename, target=None, ui_basename=None):
    # Ensure Image directory
    if target:
        imagedir = os.path.join(basedir, "images", target)
    else:
        imagedir = os.path.join(basedir, "images")
    os.makedirs(imagedir, exist_ok=True)

    # Import UI file
    if ui_basename and target:
        path = os.path.join(basedir, target, ui_basename)
        app.import_file(path)

        original_path = os.path.join(imagedir, f"{ui_basename}.png")
    else:
        original_path = os.path.join(imagedir, original_basename)

    # The pictures to compare with were made with this version
    window.version_label.props.label = "version 0.4 Dev"

    # Get Screenshot
    screenshot = utils.window_screenshot(window)

    # Get original image to compare
    if os.path.exists(original_path):
        original = cairo.ImageSurface.create_from_png(original_path)
    else:
        # Write window surface as original if file is not found and return
        screenshot.write_to_png(original_path)
        return

    # NOTE: Saving or Loading the image as PNG slightly changes the pixel values (premultiplication, etc)
    # So in order to avoid any difference we always compare data processed in exactly the same way
    screenshot = utils.image_reload_as_png(screenshot)

    # Get MSE
    ignore_color = (0xFF, 0x00, 0xFF)
    r, g, b, total = utils.mean_squared_error(original, screenshot, ignore_color)

    assert r is not None

    # Save difference image if its not the same
    if total != 0:
        screenshot.write_to_png(os.path.splitext(original_path)[0] + ".screenshot.png")

    # Check its the same image, allowing for antialiasing noise between runs
    # (observed up to ~2e-6, a real widget change is orders of magnitude bigger)
    assert max(r, g, b, total) <= MAX_MSE


def window_activate_action(action_name):
    window.activate_action(action_name, None)
    utils.process_all_pending_gtk_events()


def window_toggle_group_set_active(toggle_group, value):
    group = utils.find_by_buildable_id(window, toggle_group)
    assert group

    group.set_active_name(value)

    utils.process_all_pending_gtk_events()
    return group


def window_button_clicked(button_name):
    button = utils.find_by_buildable_id(window, button_name)
    assert button
    button.emit("clicked")
    utils.process_all_pending_gtk_events()
    return button


def window_entry_set_text(entry_name, text):
    entry = utils.find_by_buildable_id(window, entry_name)
    assert entry
    entry.set_text(text)
    utils.process_all_pending_gtk_events()
    return entry


def window_select_editor_page(editor_name, page):
    editor = utils.find_by_buildable_id(window, editor_name)
    assert editor
    assert editor.stack

    editor.stack.set_visible_child_name(page)
    utils.process_all_pending_gtk_events()


def window_widget_grab_focus(widget):
    widget = utils.find_by_buildable_id(window, widget)
    assert widget
    widget.grab_focus()


def window_add_object(type_id, obj_id, parent_id, ui_id=1):
    project = window.project

    obj = project.add_object(ui_id, type_id, None, parent_id)
    utils.process_all_pending_gtk_events()
    project.set_selection([obj])
    utils.process_all_pending_gtk_events()

    return obj


def select_object(obj_id=None, ui_id=1):
    project = window.project
    obj = project.get_object_by_id(ui_id, obj_id)
    project.set_selection([obj])
    utils.process_all_pending_gtk_events()
    return obj


# TESTS
def _test_new_project(target):
    # New project view
    window_activate_action("win.create_new")
    window_entry_set_text("name_entry", "test_project")

    window_toggle_group_set_active("toolkit_chooser", target)
    # window_widget_grab_focus(toggle)

    window_assert_screenshot("aakaar_new_project.png", target)


def _test_np_create_button(target):
    window_button_clicked("create_button")
    window_assert_screenshot("aakaar_np_create_button.png", target)


def _test_aakaar_window_ui_stack_fragment(target):
    ui = window.project.get_object_by_id(1)

    ui.custom_fragment = """<menu id="menubar">
  <submenu>
    <attribute name="label">File</attribute>
  </submenu>
  <submenu>
    <attribute name="label">Edit</attribute>
  </submenu>
  <submenu>
    <attribute name="label">Help</attribute>
  </submenu>
</menu>"""

    window_select_editor_page("ui_editor", "fragment")
    window_assert_screenshot("aakaar_ui_stack_fragment.png", target)


def _test_aakaar_window_ui_stack_requires(target):
    ui = window.project.get_object_by_id(1)

    if target == "gtk+-3.0":
        ui.set_library("gtk+", "3.8")
    else:
        ui.set_library("gtk", "4.2")

    select_object(ui_id=1)
    utils.process_all_pending_gtk_events()

    window_select_editor_page("ui_editor", "requires")
    window_assert_screenshot("aakaar_ui_stack_requires.png", target)


def _test_aakaar_window_add_window(target):
    window_add_object("GtkWindow", 1, None)
    window_assert_screenshot("aakaar_add_window.png", target)


def _test_aakaar_window_object_stack_layout(target):
    window_add_object("GtkGrid", 2, 1)
    window_add_object("GtkButton", 3, 2)
    window_select_editor_page("object_editor", "layout")
    window_assert_screenshot("aakaar_object_stack_layout.png", target)


def _test_aakaar_window_object_stack_signals(target):
    button = window.project.get_object_by_id(1, 3)

    button.add_signal("GtkButton", "clicked", "on_button_clicked")

    window_select_editor_page("object_editor", "signals")
    window_assert_screenshot("aakaar_object_stack_signals.png", target)


def _test_aakaar_window_object_stack_accessible(target):
    window_select_editor_page("object_editor", "accessible")
    window_assert_screenshot("aakaar_object_stack_accessible.png", target)


def _test_aakaar_window_object_stack_fragment(target):
    button = window.project.get_object_by_id(1, 3)
    button.custom_fragment = '<styles><style name="acustomstyle"></styles>'

    window_select_editor_page("object_editor", "fragment")
    window_assert_screenshot("aakaar_object_stack_fragment.png", target)


# Common Tests
def test_aakaar_window():
    window_assert_screenshot("aakaar.png")


# Gtk 3
def test_gtk3_new_project():
    _test_new_project("gtk+-3.0")


def test_gtk3_np_create_button():
    _test_np_create_button("gtk+-3.0")


def test_gtk3_aakaar_window_add_window():
    _test_aakaar_window_add_window("gtk+-3.0")


def test_gtk3_aakaar_window_object_stack_layout():
    _test_aakaar_window_object_stack_layout("gtk+-3.0")


def test_gtk3_aakaar_window_object_stack_signals():
    _test_aakaar_window_object_stack_signals("gtk+-3.0")


def test_gtk3_aakaar_window_object_stack_accessible():
    _test_aakaar_window_object_stack_accessible("gtk+-3.0")


def test_gtk3_aakaar_window_object_stack_fragment():
    _test_aakaar_window_object_stack_fragment("gtk+-3.0")


def test_gtk3_aakaar_window_ui_stack_requires():
    _test_aakaar_window_ui_stack_requires("gtk+-3.0")


def test_gtk3_aakaar_window_ui_stack_fragment():
    _test_aakaar_window_ui_stack_fragment("gtk+-3.0")


# Reset UI to start with the same tests for Gtk 4
def test_menu_actions():
    for action in ["donate", "liberapay", "patreon"]:
        assert window.lookup_action(action) is None
    assert window.lookup_action("agent_connection") is not None

    # About is built from the metainfo and the credits list
    window._on_about_activate(None, None)
    window.get_visible_dialog().force_close()
    window._on_agent_connection_activate(None, None)
    window.get_visible_dialog().force_close()


def test_adding_where_not_allowed_is_reported():
    ui = window.project.add_ui()
    box = window.project.add_object(ui.ui_id, "GtkBox")

    assert window._add_object(ui.ui_id, "GtkWindow", None, box.object_id) is None
    assert window.message_label.props.label == "GtkWindow can not be added here"


def test_aakaar_window_close():
    global window

    window_activate_action("win.close")
    window.destroy()
    app.open_project(None)

    windows = app.get_windows()
    assert len(windows)

    window = windows[0]

    window_assert_screenshot("aakaar.png")


# Gtk 4
def test_gtk4_new_project():
    _test_new_project("gtk-4.0")


def test_gtk4_np_create_button():
    _test_np_create_button("gtk-4.0")


def test_gtk4_aakaar_window_add_window():
    _test_aakaar_window_add_window("gtk-4.0")


def test_gtk4_aakaar_window_object_stack_layout():
    _test_aakaar_window_object_stack_layout("gtk-4.0")


def test_gtk4_aakaar_window_object_stack_signals():
    _test_aakaar_window_object_stack_signals("gtk-4.0")


def test_gtk4_aakaar_window_object_stack_accessible():
    _test_aakaar_window_object_stack_accessible("gtk-4.0")


def test_gtk4_aakaar_window_object_stack_fragment():
    _test_aakaar_window_object_stack_fragment("gtk-4.0")


def test_gtk4_aakaar_window_ui_stack_requires():
    _test_aakaar_window_ui_stack_requires("gtk-4.0")


def test_gtk4_aakaar_window_ui_stack_fragment():
    _test_aakaar_window_ui_stack_fragment("gtk-4.0")


# Reload of a project saved by an agent


@pytest.fixture
def project(tmp_path):
    path = str(tmp_path / "app.aakaar")
    window.project = AakaarProject(filename=path, target_tk="gtk-4.0")
    window.project.add_ui("app.ui")
    window.project.save()
    # Most of these are about the question
    window.settings.set_boolean("keep-changes", False)
    yield path
    window.settings.reset("keep-changes")
    window.project = None


def agent_adds_a_window(path):
    agent = AakaarAgentSession(path.rsplit("/", 1)[0])
    agent.call("project_open", {"path": path})
    ui = agent.call("project_tree", {})["uis"][0]["ui"]
    agent.call("object_add", {"ui": ui, "type": "GtkWindow", "name": "from_agent"})
    agent.call("project_save", {})


def settle():
    # Longer than the time the watch waits for more changes
    utils.process_all_pending_gtk_events(15)


def objects():
    return [obj.name for obj in window.project.get_ui_list()[0]]


def test_own_save_is_not_reported(project):
    window.project.add_object(window.project.get_ui_list()[0].ui_id, "GtkBox")
    assert window.save_project() is False
    settle()
    assert not window.disk_banner.get_revealed()


def test_agent_save_is_offered_and_reloaded(project):
    agent_adds_a_window(project)
    settle()
    assert window.disk_banner.get_revealed()

    window.reload_project()
    assert objects() == ["from_agent"]
    assert not window.disk_banner.get_revealed()
    assert not window.actions["save"].get_enabled()


def test_saving_over_an_agent_asks_first(project):
    window.project.add_object(window.project.get_ui_list()[0].ui_id, "GtkBox")
    agent_adds_a_window(project)
    with open(project, "rb") as fd:
        saved_by_agent = fd.read()

    assert window.save_project() is True
    assert window.get_visible_dialog().get_heading() == "Overwrite changes on disk?"
    with open(project, "rb") as fd:
        assert fd.read() == saved_by_agent
    window.get_visible_dialog().force_close()


def test_reload_keeps_the_project_when_the_file_is_broken(project):
    old = window.project
    with open(project, "w") as fd:
        fd.write("not a project")

    window.reload_project()
    assert window.project is old


def review(project):
    agent_adds_a_window(project)
    settle()
    window.review_project()
    return window.review_dialog


def test_review_keeps_the_changes(project):
    old = window.project
    dialog = review(project)
    assert [change.change.text for change in dialog.list if hasattr(change, "change")] == ["Window from_agent was added"]
    # Nothing happens until it is decided
    assert objects() == []

    dialog.keep_button.emit("clicked")
    assert window.project is old
    assert objects() == ["from_agent"]
    assert not window.actions["save"].get_enabled() and not window.disk_banner.get_revealed()

    window.project.undo()
    assert objects() == []
    assert window.actions["save"].get_enabled()


def test_review_rejects_the_changes(project):
    window.project.add_object(window.project.get_ui_list()[0].ui_id, "GtkWindow", "mine")
    dialog = review(project)
    assert "not saved" in dialog.note.get_label()

    dialog.reject_button.emit("clicked")
    settle()
    assert objects() == ["mine"]
    assert not window.disk_banner.get_revealed() and not window.actions["save"].get_enabled()
    ui = AakaarProject(filename=project).get_ui_list()[0]
    assert [obj.name for obj in ui] == ["mine"]


def test_review_can_wait(project):
    dialog = review(project)
    dialog.force_close()
    settle()
    assert window.disk_banner.get_revealed()
    assert objects() == []


def test_review_is_about_what_is_there_now(project):
    dialog = review(project)
    other = AakaarProject(filename=project)
    other.add_object(other.get_ui_list()[0].ui_id, "GtkWindow", "later")
    other.save()

    dialog.keep_button.emit("clicked")
    # It changed again while somebody was reading
    assert objects() == [] and window.review_dialog is not dialog
    window.review_dialog.keep_button.emit("clicked")
    assert objects() == ["from_agent", "later"]


@pytest.fixture
def without_asking(project):
    # Nothing of the user is waiting to be saved
    window.save_project()
    window.settings.set_boolean("keep-changes", True)
    yield project


def test_changes_are_kept_without_asking(without_asking):
    old = window.project
    agent_adds_a_window(without_asking)
    settle()
    assert window.project is old and objects() == ["from_agent"]
    assert not window.disk_banner.get_revealed() and not window.actions["save"].get_enabled()

    # It is one step like any other
    window.project.undo()
    assert objects() == []


def test_changes_in_a_shared_folder(without_asking, monkeypatch):
    """Where nothing is reported when somebody else writes a file"""
    from gi.repository import Gio
    from aakaar import aakaar_project_watch, utils as aakaar_utils

    shared = aakaar_utils.is_in_shared_folder
    assert shared(f"/run/user/{os.getuid()}/doc/1234/app/app.aakaar") and shared("/run/flatpak/doc/1234/app.aakaar")
    assert not shared(without_asking)

    monkeypatch.setattr(aakaar_project_watch, "is_in_shared_folder", lambda path: True)
    monkeypatch.setattr(aakaar_project_watch.AakaarProjectWatch, "LOOK_MS", 100)
    monkeypatch.setattr(Gio.FileMonitor, "connect", lambda *args: 0, raising=False)
    window.project = AakaarProject(filename=without_asking)
    window.save_project()
    agent_adds_a_window(without_asking)
    settle()
    assert objects() == ["from_agent"] and not window.disk_banner.get_revealed()


def get_changes_of(dialog):
    return {row.change.text: row.end for row in dialog.view.get_rows()}


def test_take_back_what_an_agent_did(without_asking):
    agent_adds_a_window(without_asking)
    settle()
    other = AakaarProject(filename=without_asking)
    other.add_object(other.get_ui_list()[0].ui_id, "GtkWindow", "later")
    other.add_object(other.get_ui_list()[0].ui_id, "GtkWindow", "last")
    other.save()
    settle()
    window.project.add_object(window.project.get_ui_list()[0].ui_id, "GtkWindow", "mine")
    assert objects() == ["from_agent", "later", "last", "mine"]

    # Everything there is, the agent wrote the first one down and the application the second
    window.actions["agent_changes"].activate(None)
    dialog = window.review_dialog
    assert [version.n_changes for version in dialog.versions] == [2, 1]
    lines = get_changes_of(dialog)
    assert list(lines) == ["Window later was added", "Window last was added"]

    # Only one of them
    lines["Window later was added"].button.emit("clicked")
    assert objects() == ["from_agent", "last", "mine"]
    assert lines["Window later was added"].get_visible_child_name() == "gone"
    assert lines["Window last was added"].get_visible_child_name() == "button"
    assert window.actions["save"].get_enabled()

    # An older version, whatever happened after it
    dialog.list.select_row(dialog.list.get_row_at_index(1))
    lines = get_changes_of(dialog)
    assert list(lines) == ["Window from_agent was added"]
    window.project.get_object_by_name(1, "from_agent").properties_dict["title"].value = "Mine"
    dialog.list.select_row(dialog.list.get_row_at_index(0))
    dialog.list.select_row(dialog.list.get_row_at_index(1))
    get_changes_of(dialog)["Window from_agent was added"].button.emit("clicked")
    assert "from_agent" in objects()
    question = window.get_visible_dialog()
    assert question.get_heading() == "Take it back anyway?"
    question.emit("response", "accept")
    question.force_close()
    assert objects() == ["last", "mine"]
    assert not dialog.all_button.get_sensitive()

    dialog.force_close()
    for names in (["from_agent", "last", "mine"], ["from_agent", "last", "mine"], ["from_agent", "later", "last", "mine"]):
        window.project.undo()
        assert objects() == names


def test_take_back_all(project):
    agent_adds_a_window(project)
    window.reload_project()
    window.show_agent_changes()
    dialog = window.review_dialog
    assert dialog.all_button.get_sensitive()
    dialog.all_button.emit("clicked")
    assert objects() == [] and not dialog.all_button.get_sensitive()

    # The message has a way back
    dialog.toast.emit("button-clicked")
    assert objects() == ["from_agent"] and dialog.all_button.get_sensitive()
    dialog.force_close()


def test_undo_is_for_the_last_one_taken_back(project):
    other = AakaarProject(filename=project)
    for name in ("one", "two"):
        other.add_object(other.get_ui_list()[0].ui_id, "GtkWindow", name)
    other.save()
    window.reload_project()
    window.show_agent_changes()
    dialog = window.review_dialog

    dismissed, lines = [], get_changes_of(dialog)
    lines["Window one was added"].button.emit("clicked")
    dialog.toast.connect("dismissed", lambda toast: dismissed.append(toast))
    lines["Window two was added"].button.emit("clicked")
    assert objects() == [] and len(dismissed) == 1
    dialog.toast.emit("button-clicked")
    assert objects() == ["two"]
    assert lines["Window one was added"].get_visible_child_name() == "gone"
    assert lines["Window two was added"].get_visible_child_name() == "button"
    dialog.force_close()


def test_no_agent_changes(project):
    window.show_agent_changes()
    assert window.review_dialog.versions == []
    window.review_dialog.force_close()


def test_own_changes_are_not_replaced_without_asking(without_asking):
    window.project.add_object(window.project.get_ui_list()[0].ui_id, "GtkWindow", "mine")
    agent_adds_a_window(without_asking)
    settle()
    assert objects() == ["mine"] and window.disk_banner.get_revealed()


def test_only_what_can_be_undone_is_kept_without_asking(without_asking):
    # A broken file, and no message about it
    with open(os.path.join(os.path.dirname(without_asking), "app.ui"), "w") as fd:
        fd.write("<interface>")
    settle()
    assert window.disk_banner.get_revealed() and window.get_visible_dialog() is None
    assert objects() == []


def test_stop_asking(project):
    dialog = review(project)
    dialog.always_button.set_active(True)
    dialog.reject_button.emit("clicked")
    assert not window.settings.get_boolean("keep-changes")

    dialog = review(project)
    dialog.force_close()
    settle()
    assert window.disk_banner.get_revealed()
    # Also for what is waiting
    window.settings.set_boolean("keep-changes", True)
    assert objects() == ["from_agent"] and not window.disk_banner.get_revealed()
    window.settings.set_boolean("keep-changes", False)

    window.project.undo()
    window.save_project()
    dialog = review(project)
    dialog.always_button.set_active(True)
    dialog.keep_button.emit("clicked")
    assert window.settings.get_boolean("keep-changes") and objects() == ["from_agent"]
    window.settings.set_boolean("keep-changes", False)


def test_reload_keeps_the_place(project):
    ui = window.project.get_ui_list()[0]
    obj = window.project.add_object(ui.ui_id, "GtkWindow", "mine")
    window.save_project()
    window.project.set_selection([obj])
    old = window.project

    # A project which can not be updated in place is loaded again
    other = AakaarProject(filename=project)
    other.icontheme_search_paths.append("icons")
    other.add_ui(os.path.join(other.dirname, "gone.ui"))
    other.save()
    os.unlink(os.path.join(other.dirname, "gone.ui"))
    window.reload_project()
    assert window.project is not old
    assert [obj.name for obj in window.project.get_selection()] == ["mine"]


def test_lost_work_is_offered_and_brought_back(project):
    window.project.add_object(window.project.get_ui_list()[0].ui_id, "GtkWindow", "mine")
    path = utils.stop_without_saving(window)

    window.open_project(project, None)
    assert objects() == []
    dialog = window.get_visible_dialog()
    assert "Bring back" in dialog.get_heading()
    dialog.emit("response", "recover")
    dialog.force_close()
    assert objects() == ["mine"] and window.actions["save"].get_enabled()
    assert not os.path.exists(path)

    window.project.undo()
    assert objects() == []
    window.project.redo()
    window.save_project()
    # There is nothing to bring back anymore
    window.project = None
    window.open_project(project, None)
    assert window.get_visible_dialog() is None
    assert objects() == ["mine"]


def test_gtk_version_question_can_be_cancelled(tmp_path):
    path = tmp_path / "plain.ui"
    path.write_text('<interface><object class="GtkWindow" id="w"/></interface>')
    window.project = None

    window.ask_gtk_version(str(path))
    dialog = window.get_visible_dialog()
    assert dialog.get_close_response() == "cancel"
    dialog.close()
    assert window.project is None

    window.ask_gtk_version(str(path))
    window.get_visible_dialog().emit("response", "gtk+-3.0")
    window.get_visible_dialog().force_close()
    assert window.project.target_tk == "gtk+-3.0"
    window.project = None


def test_removing_a_file_asks_first(project):
    ui = window.project.get_ui_list()[0]
    window.project.set_selection([ui])
    window.remove_selection()
    dialog = window.get_visible_dialog()
    assert ui.filename in dialog.get_heading()
    dialog.emit("response", "cancel")
    dialog.force_close()
    assert window.project.get_ui_list() == [ui]

    window.remove_selection()
    window.get_visible_dialog().emit("response", "accept")
    window.get_visible_dialog().force_close()
    assert window.project.get_ui_list() == []
