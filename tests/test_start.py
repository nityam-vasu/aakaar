#!/usr/bin/pytest
#
# SPDX-License-Identifier: LGPL-2.1-only
#
# Start page, templates, file settings and imports of the workbench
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

import os
import shutil
import subprocess
import sys
import time

import pytest

from gi.repository import Adw, Gio, Gtk

from aakaar import AakaarProject
from aakaar.aakaar_checks import find_problems
from aakaar.aakaar_links import get_links
from aakaar.aakaar_starters import fill_screen, get_starters
from aakaar.aakaar_plain_names import get_elements, get_file_name, get_new_file_name
from . import utils

TOOLKITS = ["gtk-4.0", "gtk+-3.0"]

app = None
window = None
bench = None


def setup_module(module):
    global app, window, bench

    app, window = utils.aakaar_create_app("workbench")
    bench = window.workbench


def teardown_module(module):
    global app, window, bench
    utils.aakaar_destroy_app(app, window)
    app = window = bench = None


@pytest.fixture(autouse=True)
def close_project():
    bench.completed_steps = False
    yield
    if getattr(window, "error_dialog", None):
        window.error_dialog.force_close()
        window.error_dialog = None
    if window.new_project_dialog:
        window.new_project_dialog.force_close()
        window.new_project_dialog = None
    window.project = None
    window.stack.set_visible_child_name("aakaar")
    utils.process_all_pending_gtk_events()


def pump(seconds, condition=None):
    from gi.repository import GLib

    end = time.monotonic() + seconds
    while time.monotonic() < end and not (condition and condition()):
        GLib.MainContext.default().iteration(False)
    return condition() if condition else None


def create(tmp_path, target_tk="gtk-4.0", starter="blank"):
    window.create_project(target_tk, str(tmp_path / "app.aakaar"), str(tmp_path / "app.ui"), starter)
    utils.process_all_pending_gtk_events()
    return window.project


def get_children(widget):
    from aakaar.utils import widget_get_children

    return list(widget_get_children(widget))


def get_error():
    dialog = window.error_dialog
    window.error_dialog = None
    text = (dialog.get_heading(), dialog.get_body(), dialog.details)
    dialog.force_close()
    return text


# Start page

def test_start_page():
    assert bench.start_page.get_mapped()
    assert bench.start_page.logo_bin.get_child() is window.logo
    buttons = get_children(bench.start_page.starters)
    assert [b.starter.id for b in buttons] == [
        "blank", "app-window", "settings", "list-detail", "dialog", "login", "chat", "music-player", "dashboard", "first-start"
    ]

    buttons[2].emit("clicked")
    utils.process_all_pending_gtk_events()
    assert window.new_project_dialog.starter == "settings"


def test_recent_projects():
    from gi.repository import GLib

    now = GLib.DateTime.new_now_local()
    opened = []
    page = bench.start_page
    handler = page.connect("project-selected", lambda page, path: opened.append(path) or page.stop_emission_by_name("project-selected"))
    page.set_recent([("/tmp/a & b/notes.cmb", now), ("/tmp/old.aakaar", now.add_days(-1))])
    assert page.recent_box.get_visible()
    row = page.recent.get_row_at_index(0)
    dates = [page.recent.get_row_at_index(i).get_child().get_last_child().get_label() for i in range(2)]
    assert dates == ["Today", "Yesterday"]
    assert row.path == "/tmp/a & b/notes.cmb"
    page.disconnect(handler)

    page.set_recent([])
    assert not page.recent_box.get_visible()


def test_new_project_dialog(tmp_path):
    window.new_project("app-window")
    dialog = window.new_project_dialog
    dialog.location = str(tmp_path)
    assert not dialog.create_button.get_sensitive()

    (tmp_path / "taken.aakaar").write_text("")
    (tmp_path / "screen.ui").write_text("")

    def problem(name):
        dialog.name_entry.set_text(name)
        return dialog.problem_label.get_visible(), dialog.create_button.get_sensitive()

    assert problem("taken") == (True, False)
    assert dialog.name_entry.has_css_class("error")
    # The .ui would be replaced when saving
    assert problem("screen") == (True, False)
    assert dialog.ui_filename_entry.has_css_class("error")
    assert problem("a/b") == (True, False)
    assert problem("  ") == (False, False)
    assert problem("mine") == (False, True)
    assert dialog.ui_filename_entry.get_text() == "mine.ui"

    # Another folder could have it
    (tmp_path / "other").mkdir()
    (tmp_path / "other" / "mine.aakaar").write_text("")
    dialog.location = str(tmp_path / "other")
    assert not dialog.create_button.get_sensitive()
    dialog.location = str(tmp_path)

    dialog.create_button.emit("clicked")
    utils.process_all_pending_gtk_events()
    project = window.project
    assert project.filename == str(tmp_path / "mine.aakaar")
    ui = project.get_ui_list()[0]
    assert ui.filename == "mine.ui"
    assert project.get_object_by_name(ui.ui_id, "start_button")
    assert bench.get_mapped()


@pytest.mark.parametrize("name", [starter.id for starter in get_starters() if starter.id != "blank"])
def test_templates_fit_on_a_phone(name):
    project = AakaarProject(target_tk="gtk-4.0")
    ui = project.add_ui("start.ui")
    fill_screen(ui, name)
    builder = Gtk.Builder.new_from_string(project.db.tostring(ui.ui_id), -1)
    shown = builder.get_object(ui.get_item(0).name)
    assert shown.measure(Gtk.Orientation.HORIZONTAL, -1).minimum <= 360


@pytest.mark.parametrize("target_tk", TOOLKITS)
@pytest.mark.parametrize("starter", [
    "app-window", "settings", "list-detail", "dialog", "login", "chat", "music-player", "dashboard", "first-start"
])
def test_starters(tmp_path, target_tk, starter):
    project = create(tmp_path, target_tk, starter)
    ui = project.get_ui_list()[0]
    assert [ui.get_item(i).info.is_a("GtkWindow") for i in range(ui.n_items)].count(True) == 1
    # Nobody should learn mistakes from them
    assert [problem.title for problem in find_problems(ui)] == []
    # Nothing to undo, but it has to be saved
    assert not window.actions["undo"].get_enabled()
    assert window.actions["save"].get_enabled()

    window.save_project()
    assert not window.actions["save"].get_enabled()

    # What GTK thinks about it
    code = """if 1:
        import sys, gi
        gi.require_version("Gtk", sys.argv[2])
        from gi.repository import Gtk
        Gtk.init() if sys.argv[2] == "4.0" else Gtk.init([])
        builder = Gtk.Builder()
        builder.add_from_file(sys.argv[1])
        windows = [o for o in builder.get_objects() if isinstance(o, Gtk.Window)]
        print("windows", len(windows), windows[0].get_title())
    """
    version = "4.0" if target_tk == "gtk-4.0" else "3.0"
    result = subprocess.run(
        [sys.executable, "-c", code, str(tmp_path / "app.ui"), version], capture_output=True, text=True, timeout=30
    )
    assert result.stdout.startswith("windows 1 "), result.stderr
    # Complaints about the file and not about the desktop
    assert "app.ui" not in result.stderr


def test_blank(tmp_path):
    project = create(tmp_path)
    assert project.get_ui_list()[0].n_items == 0
    assert window.actions["save"].get_enabled()


def test_demo(tmp_path):
    window.open_demo()
    utils.process_all_pending_gtk_events()
    project = window.project
    ui = project.get_ui_list()[0]

    assert project.filename is None
    assert get_file_name(ui) == "notes.ui"
    actions = {link.source.name: link.action for link in get_links(project, ui.ui_id)}
    assert actions == {
        "new_note": "open", "cancel": "close", "save": "close",
        "all_notes": "page", "favorites": "page", "show_count": "toggle",
    }
    # It can be closed without questions
    assert not window.actions["save"].get_enabled()
    assert not window.actions["undo"].get_enabled()

    # Or kept
    project.filename = str(tmp_path / "demo.aakaar")
    project.save()
    assert "on_new_note_clicked" in (tmp_path / "notes.ui").read_text()


# First steps

def test_steps(tmp_path):
    project = create(tmp_path)
    assert bench.steps.get_visible() and "empty" in bench.steps_label.get_label()

    bench.elements.emit("element-selected", project.type_info["GtkButton"], None)
    assert bench.steps.get_visible() and "empty" not in bench.steps_label.get_label()

    bench.mode = "links"
    assert not bench.steps.get_visible()
    bench.mode = "design"
    bench.preview = True
    assert not bench.steps.get_visible()
    bench.preview = False
    assert bench.steps.get_visible()

    # Closed for good, except to explain an empty screen
    bench.completed_steps = True
    assert not bench.steps.get_visible()
    window.actions["add_ui"].activate(None)
    assert bench.steps.get_visible() and not bench.steps_buttons.get_visible()
    assert window.settings.get_boolean("completed-steps")


# Files

def test_new_files_have_names(tmp_path):
    (tmp_path / "style.css").write_text("/* not mine */")
    project = create(tmp_path)

    for action, name in [
        ("add_ui", "screen.ui"), ("add_ui", "screen2.ui"), ("add_css", "style2.css"), ("add_gresource", "app.gresource.xml")
    ]:
        window.actions[action].activate(None)
        utils.process_all_pending_gtk_events()
        assert get_file_name(project.get_selection()[0]) == name
        assert bench.inspector_title.get_subtitle() == name
        assert bench.files.get_selected_row().item is project.get_selection()[0]

    # One step each
    for n in [2, 1, 1, 0]:
        project.undo()
    assert len(project.get_ui_list()) == 1 and not project.get_css_providers()
    for i in range(4):
        project.redo()
    assert [ui.filename for ui in project.get_ui_list()] == ["app.ui", "screen.ui", "screen2.ui"]

    project.save()
    assert (tmp_path / "screen2.ui").exists() and (tmp_path / "app.gresource.xml").exists()
    assert (tmp_path / "style.css").read_text() == "/* not mine */"
    assert get_new_file_name(project, "app", ".ui") == "app2.ui"


def test_file_status(tmp_path):
    project = create(tmp_path, starter="app-window")
    window.save_project()
    ui = project.get_ui_list()[0]
    row = bench.files.get_row_at_index(0)
    assert not row.warning.get_visible()

    os.remove(tmp_path / "app.ui")
    # Told late about the last time it was saved
    new = Gio.File.new_for_path(str(tmp_path / ".app.ui.tmp"))
    ui._AakaarBaseFileMonitor__on_file_changed(None, new, ui.gfile, Gio.FileMonitorEvent.RENAMED)
    assert not row.warning.get_visible()
    assert pump(5, row.warning.get_visible)
    assert "deleted" in row.get_tooltip_text()

    # Saving anything brings it back
    project.add_css(str(tmp_path / "style.css"))
    project.save()
    assert "start_button" in (tmp_path / "app.ui").read_text()

    # The missing ones are known since the beginning
    window.project = None
    os.remove(tmp_path / "style.css")
    window.open_project(str(tmp_path / "app.aakaar"), None)
    rows = [bench.files.get_row_at_index(i) for i in range(2)]
    assert [row.warning.get_visible() for row in rows] == [False, True]


@pytest.mark.parametrize("target_tk", TOOLKITS)
def test_screen_settings(tmp_path, target_tk):
    project = create(tmp_path, target_tk, "app-window")
    ui = project.get_ui_list()[0]
    editor = window.ui_editor.property_editor
    assert window.editor_stack.get_visible_child_name() == "ui"
    assert bench.inspector_title.get_title() == "Screen"

    assert editor.filename.get_mapped() and editor.filename.aakaar_value == "app.ui"
    # Only GTK 4 has another format
    assert editor.format.get_mapped() == (target_tk == "gtk-4.0")
    assert not bench.about_screen.get_expanded()

    bench.about_screen.set_expanded(True)
    editor.authors.set_text("Mira")
    assert ui.authors == "Mira"
    editor.translation_domain.set_text("my-app")
    assert ui.translation_domain == "my-app"
    bench.about_screen.set_expanded(False)

    library = "gtk" if target_tk == "gtk-4.0" else "gtk+"
    ui.set_library(library, None)
    assert window.ui_editor.requires_editor.object is ui
    assert window.ui_editor.requires_editor.is_ancestor(bench.libraries.get_child())


def test_styles(tmp_path):
    from gi.repository import Gtk

    project = create(tmp_path, starter="app-window")
    view = window.view
    window.actions["add_css"].activate(None)
    utils.process_all_pending_gtk_events()
    css = project.get_selection()[0]

    # The screen is next to it
    assert view._AakaarView__ui is project.get_ui_list()[0]
    editor = window.css_editor
    assert editor.get_mapped() and editor.view.get_mapped()
    editor.view.buffer.set_text("button { color: red; }")
    assert css.css == "button { color: red; }"

    css.is_global = True
    assert not editor.ui_menu_button.get_mapped()
    css.is_global = False
    utils.process_all_pending_gtk_events()
    assert editor.ui_menu_button.get_mapped()
    editor.ui_box.get_first_child().set_active(True)
    assert css.provider_for == [project.get_ui_list()[0].ui_id]

    buttons = []

    def find(widget):
        for child in get_children(widget):
            if isinstance(child, Gtk.Button) and child.get_label() == "Open full code":
                buttons.append(child)
            find(child)

    find(editor)
    buttons[0].emit("clicked")
    assert bench.mode == "code" and bench.code_editor.item is css


def test_bundle(tmp_path):
    project = create(tmp_path)
    (tmp_path / "icons").mkdir()
    window.actions["add_gresource"].activate(None)
    utils.process_all_pending_gtk_events()
    bundle = project.get_selection()[0]
    editor = bench.bundle_editor
    assert editor.get_mapped() and editor.object is bundle

    group = get_children(editor.groups)[0]
    assert group.prefix.props.text == "/org/example/app"
    group.prefix.props.text = "/org/test"
    assert group.item.gresource_prefix == "/org/test"
    # It is still the same field, with the cursor in it
    assert get_children(editor.groups)[0] is group

    index = project.history_index
    editor.add_files(group.item, [str(tmp_path / "icons" / "a.svg"), str(tmp_path / "b.css")])
    rows = get_children(get_children(editor.groups)[0].files)
    assert [row.filename.aakaar_value for row in rows] == ["icons/a.svg", "b.css"]
    rows[0].compressed.set_active(True)
    rows[0].alias.props.text = "logo.svg"
    rows[0].preprocess.props.text = "xml-stripblanks"
    xml = project.db.gresource_tostring(bundle.gresource_id)
    assert '<file compressed="true" preprocess="xml-stripblanks" alias="logo.svg">icons/a.svg</file>' in xml or all(
        text in xml for text in ['compressed="', 'preprocess="xml-stripblanks"', 'alias="logo.svg"', ">icons/a.svg<"]
    )

    rows[1].remove_button.emit("clicked")
    assert len(get_children(get_children(editor.groups)[0].files)) == 1
    editor.add_group_button.emit("clicked")
    prefixes = [group.prefix.props.text for group in get_children(editor.groups)]
    assert prefixes == ["/org/test", "/org/example/app"]
    get_children(editor.groups)[1].remove_button.emit("clicked")
    assert len(get_children(editor.groups)) == 1

    while project.history_index > index:
        project.undo()
    assert not get_children(get_children(editor.groups)[0].files)

    # Selecting a part of it shows all of it
    project.set_selection([bundle.get_item(0)])
    assert editor.object is bundle

    # It is for the preview process, which wants full paths
    assert project.gresource_overlays == f"/org/test={tmp_path}"
    bundle.gresources_filename = None
    assert not project.gresource_overlays

    project.remove_gresource(bundle)
    assert not get_children(editor.groups)


# Canvas

def test_replaced_project_is_shown(tmp_path):
    """The old connection was closing the one of the new preview process"""
    view = window.view
    create(tmp_path, starter="app-window")
    process = view._AakaarView__merengue
    assert pump(20, lambda: view._AakaarView__merengue_started)

    for i in range(2):
        pid = process.pid
        window.project = None
        directory = tmp_path / str(i)
        directory.mkdir()
        create(directory, starter="app-window")
        assert process.pid not in [0, pid]
        assert pump(20, lambda: view._AakaarView__merengue_started)


def test_late_restart_is_not_for_the_next_project(tmp_path):
    """Changing a resource bundle restarts the canvas a few seconds later"""
    process = window.view._AakaarView__merengue
    project = create(tmp_path, starter="app-window")
    project.notify("gresource-overlays")
    window.project = None
    pump(4.5, lambda: process.pid)
    assert process.pid == 0


def test_modifiers_reach_the_canvas_before_the_next_key(tmp_path):
    """Capital letters were one letter late on X11"""
    from gi.repository import Gtk

    create(tmp_path)
    compositor = window.view.compositor
    assert pump(5, compositor.get_realized)
    display = compositor.get_display()
    if display.get_default_seat() is None:
        pytest.skip("no keyboard here")
    keyboard = display.get_default_seat().get_keyboard()
    controllers = compositor.observe_controllers()
    controllers = [controllers.get_item(i) for i in range(controllers.get_n_items())]
    controller, = [controller for controller in controllers if isinstance(controller, Gtk.EventControllerKey)]

    sent = []
    handler = controller.connect("key-released", lambda c, keyval, keycode, state: sent.append((keyval, keycode)))
    keyboard.notify("modifier-state")
    controller.disconnect(handler)

    # Wayland has the right order by itself
    assert sent == ([(0, 8)] if display.__gtype__.name == "GdkX11Display" else [])


# Import and export

UI = """<interface><requires lib="gtk" version="4.0"/>
<object class="GtkWindow" id="{name}"><child><object class="GtkLabel"/></child></object></interface>"""


def test_import_files(tmp_path):
    project = create(tmp_path)
    (tmp_path / "other.ui").write_text(UI.format(name="other"))
    (tmp_path / "look.css").write_text("label { color: red; }")
    (tmp_path / "data.gresource.xml").write_text(
        '<gresources><gresource prefix="/org/test"><file>look.css</file></gresource></gresources>'
    )

    for name in ["other.ui", "look.css", "data.gresource.xml"]:
        assert window.import_file(str(tmp_path / name)) == (None, None)
        assert get_file_name(project.get_selection()[0]) == name

    # Again is only going there
    window.import_file(str(tmp_path / "look.css"))
    assert len(project.get_css_providers()) == 1

    (tmp_path / "bad.ui").write_text("<interface><object></interface>")
    window.import_file(str(tmp_path / "bad.ui"))
    heading, body, details = get_error()
    assert "bad.ui" in heading and "mistake" in body and details

    (tmp_path / "bad.gresource.xml").write_text("<gresources>")
    window.import_file(str(tmp_path / "bad.gresource.xml"))
    assert "bad.gresource.xml" in get_error()[0]

    (tmp_path / "notes.txt").write_text("Hello")
    window.import_file(str(tmp_path / "notes.txt"))
    assert ".gresource.xml" in get_error()[1]

    project.save()
    assert 'id="other"' in (tmp_path / "other.ui").read_text()


def test_import_folder(tmp_path):
    folder = tmp_path / "src"
    (folder / "more").mkdir(parents=True)
    for i in range(3):
        (folder / "more" / f"screen{i}.ui").write_text(UI.format(name=f"window{i}"))
    (folder / "style.css").write_text("")

    project = create(tmp_path)
    index = project.history_index
    titles = []
    show_toast, bench.show_toast = bench.show_toast, lambda title, *args: titles.append(title)
    try:
        window.import_folder(str(folder))
        assert titles == ["4 files imported"]
        assert len(project.get_ui_list()) == 4 and len(project.get_css_providers()) == 1
        # In one step
        project.undo()
        assert project.history_index == index and len(project.get_ui_list()) == 1

        (tmp_path / "empty").mkdir()
        window.import_folder(str(tmp_path / "empty"))
        assert "no screens" in titles[1]
        assert project.history_index == index
    finally:
        del bench.show_toast

    window.import_folder(str(tmp_path / "missing"))
    heading, body, details = get_error()
    assert "missing" in heading and "not there" in body
    # The window with the progress is gone too
    assert not [w for w in app.get_windows() if w is not window and w.get_visible()]
    assert project.history_index == index


def test_start_from_a_screen(tmp_path):
    (tmp_path / "old.ui").write_text(UI.format(name="old"))
    window.open_project(str(tmp_path / "old.ui"), None)
    utils.process_all_pending_gtk_events()
    assert window.project.filename == str(tmp_path / "old.aakaar")
    assert window.project.target_tk == "gtk-4.0"
    assert bench.get_mapped()


def test_saving_somewhere_else(tmp_path):
    class Dialog:
        def save_finish(self, res):
            return Gio.File.new_for_path(res)

    asked = []
    ask, window._AakaarWindow__ask = window._AakaarWindow__ask, lambda *args: asked.append(args)
    try:
        create(tmp_path, starter="app-window")
        window.save_project()
        other = tmp_path / "other"
        other.mkdir()
        (other / "app.ui").write_text("not mine")
        save = window._AakaarWindow__save_dialog_callback

        save(Dialog(), str(other / "app.aakaar"))
        assert "app.ui" in asked[0][1]
        assert (other / "app.ui").read_text() == "not mine"
        assert window.project.filename == str(tmp_path / "app.aakaar")
        asked[0][3]()
        assert "start_button" in (other / "app.ui").read_text()

        # Nothing to ask in the same folder or in an empty one
        save(Dialog(), str(other / "copy.aakaar"))
        (tmp_path / "empty").mkdir()
        save(Dialog(), str(tmp_path / "empty" / "app.aakaar"))
        assert len(asked) == 1
        assert (tmp_path / "empty" / "app.ui").exists()
    finally:
        del window._AakaarWindow__ask


# Project files


@pytest.fixture
def old_project(tmp_path):
    """Open one made by Cambalache, with a change to save"""
    path = tmp_path / "old.cmb"
    project = AakaarProject(target_tk="gtk-4.0", filename=str(path))
    ui = project.add_ui(str(tmp_path / "old.ui"))
    project.add_object(ui.ui_id, "GtkWindow", "win")
    project.save()
    assert "<cambalache-project" in path.read_text()

    window.project = None
    window.open_project(str(path), None)
    assert window.project.filename == str(path)
    window.project.add_object(ui.ui_id, "GtkButton", "button", None, 1)
    assert window.actions["save"].get_enabled()
    yield tmp_path
    if dialog := window.get_visible_dialog():
        dialog.force_close()


def answer(response):
    dialog = window.get_visible_dialog()
    assert isinstance(dialog, Adw.AlertDialog)
    dialog.emit("response", response)
    dialog.force_close()
    utils.process_all_pending_gtk_events()


def test_switch_format(old_project):
    before = (old_project / "old.cmb").read_text()
    assert window.save_project()
    dialog = window.get_visible_dialog()
    assert dialog.get_default_response() == "switch"
    assert dialog.get_close_response() == "cancel"

    answer("switch")
    assert window.project.filename == str(old_project / "old.aakaar")
    assert "<aakaar-project" in (old_project / "old.aakaar").read_text()
    assert (old_project / "old.cmb").read_text() == before
    assert "button" in (old_project / "old.ui").read_text()
    assert not window.actions["save"].get_enabled()

    # It is what the project is from now on
    assert not window.save_project()
    window.project = None
    window.open_project(str(old_project / "old.aakaar"), None)
    assert window.project.get_object_by_name(1, "button")


def test_keep_format(old_project):
    window.save_project()
    answer("cancel")
    assert window.actions["save"].get_enabled()
    assert "button" not in (old_project / "old.ui").read_text()

    window.save_project()
    answer("keep")
    assert window.project.filename == str(old_project / "old.cmb")
    assert "<cambalache-project" in (old_project / "old.cmb").read_text()
    assert not (old_project / "old.aakaar").exists()
    assert not window.actions["save"].get_enabled()

    # Asked only once
    assert not window.save_project()


def test_switch_format_does_not_replace(old_project):
    (old_project / "old.aakaar").write_text("mine")
    window.save_project()
    answer("switch")
    assert "old.aakaar" in window.get_visible_dialog().get_body()
    answer("cancel")
    assert (old_project / "old.aakaar").read_text() == "mine"
    assert window.project.filename == str(old_project / "old.cmb")

    window.save_project()
    answer("switch")
    answer("accept")
    assert "<aakaar-project" in (old_project / "old.aakaar").read_text()


def test_switch_format_when_closing(old_project):
    done = []
    window.save_project(lambda: done.append(window.project.filename))
    assert not done
    answer("switch")
    assert done == [str(old_project / "old.aakaar")]


def test_name_without_extension(tmp_path):
    class Dialog:
        def save_finish(self, res):
            return Gio.File.new_for_path(res)

    create(tmp_path, starter="app-window")
    window.save_project()
    save = window._AakaarWindow__save_dialog_callback
    save(Dialog(), str(tmp_path / "copy"))
    assert window.project.filename == str(tmp_path / "copy.aakaar")

    # The file dialog did not know about this one
    (tmp_path / "taken.aakaar").write_text("mine")
    save(Dialog(), str(tmp_path / "taken"))
    assert "taken.aakaar" in window.get_visible_dialog().get_body()
    answer("cancel")
    assert (tmp_path / "taken.aakaar").read_text() == "mine"

    # Whoever writes it wants it
    save(Dialog(), str(tmp_path / "other.cmb"))
    assert "<cambalache-project" in (tmp_path / "other.cmb").read_text()
    assert not window.save_project()


# Help and words

def test_guide(tmp_path):
    app.activate_action("guide")
    utils.process_all_pending_gtk_events()
    from aakaar.app.aakaar_help_window import AakaarHelpWindow

    help_window = next(w for w in app.get_windows() if isinstance(w, AakaarHelpWindow))
    assert help_window.content_stack.get_visible_child_name() == "start"
    help_window.close()

    # What it says to do works with the template it says to use
    project = create(tmp_path, starter="app-window")
    ui = project.get_ui_list()[0]
    button = project.get_object_by_name(ui.ui_id, "start_button")
    button.add_signal("GtkButton", "clicked", "on_start_button_clicked")
    project.save()
    shutil.copy(tmp_path / "app.ui", tmp_path / "main.ui")

    builder = os.path.join(os.path.dirname(__file__), "..", "aakaar", "app", "aakaar_help_window.ui")
    if not os.path.exists(builder):
        return
    from lxml import etree

    code = etree.parse(builder).xpath("//object[@id='guide_code']/property[@name='label']")[0].text
    # Click and leave
    code = code.replace("window.present()", 'window.present(); builder.get_object("start_button").emit("clicked"); app.quit()')
    result = subprocess.run([sys.executable, "-c", code], cwd=tmp_path, capture_output=True, text=True, timeout=30)
    assert "Clicked" in result.stdout, result.stderr


def test_elements_have_a_purpose(tmp_path):
    for element in get_elements():
        assert element.purpose and not any(word in element.purpose for word in ["Gtk", "Adw", "widget", "container"])

    create(tmp_path)
    # Which one is at the top depends on what was used before
    rows = [row for row in get_children(bench.elements.listbox) if getattr(row, "element", None)]
    row = next(row for row in rows if row.element.key == "column")
    assert row.get_tooltip_text() == "Puts things below each other\nGtkBox"


def test_open_with_missing_name(tmp_path):
    project = AakaarProject(target_tk="gtk-4.0", filename=str(tmp_path / "a.cmb"))
    ui = project.add_ui()
    assert get_file_name(ui) == "Screen 1, not named yet"
    assert get_file_name(project.add_css()) == "Styles 1, not named yet"
    assert get_file_name(project.add_gresource("gresources")) == "Bundle 1, not named yet"


def test_one_style_library(tmp_path):
    project = AakaarProject(target_tk="gtk-4.0", filename=str(tmp_path / "a.aakaar"))
    project.use_modern_look()
    adwaita, adapta = project.library_info.get("libadwaita"), project.library_info.get("libadapta")
    if not adwaita or not adapta:
        pytest.skip("Needs both libraries")

    adapta.enabled = True
    assert adapta.enabled and not adwaita.enabled

    # What is in use is not switched off
    ui = project.add_ui(str(tmp_path / "a.ui"))
    project.add_object(ui.ui_id, "AdapBin")
    adwaita.enabled = True
    assert adwaita.enabled and adapta.enabled


def test_desktop_theme_for_preview(tmp_path):
    from aakaar.aakaar_view import get_desktop_theme_env

    # Without access nothing changes
    assert get_desktop_theme_env({}, str(tmp_path)) == {}

    (tmp_path / "themes").mkdir()
    env = get_desktop_theme_env({"XDG_DATA_DIRS": "/app/share", "ADAP_DEBUG_THEME_NAME": "Mine"}, str(tmp_path))
    assert env == {"XDG_DATA_DIRS": f"/app/share:{tmp_path}"}


def test_convert_cambalache_project(tmp_path):
    old = str(tmp_path / "old.cmb")
    project = AakaarProject(target_tk="gtk-4.0", filename=old)
    project.add_ui(str(tmp_path / "main.ui"))
    project.add_object(1, "GtkWindow", "window")
    project.save()
    before = {name: (tmp_path / name).read_bytes() for name in ["old.cmb", "main.ui"]}

    window.project = None
    # The manual being in front must not matter
    app.activate_action("guide", None)
    pump(0.5)
    window.convert_file(old)
    opened = next(w for w in app.get_windows() if getattr(w, "project", None) and w.project.filename.endswith("old.aakaar"))

    assert opened.project.filename == str(tmp_path / "old.aakaar")
    assert (tmp_path / "old.aakaar").exists()
    assert {name: (tmp_path / name).read_bytes() for name in before} == before
