#!/usr/bin/pytest
#
# Tests of the simplified window layout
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

import os
import pytest

from aakaar import CmbProject, CmbCSS, CmbUI
from . import utils

app = None
window = None
bench = None


def setup_module(module):
    global app, window, bench

    os.environ["CMB_UI_SHELL"] = "workbench"
    try:
        app, window = utils.cmb_create_app()
    finally:
        del os.environ["CMB_UI_SHELL"]
    bench = window.workbench


def teardown_module(module):
    global app, window, bench
    utils.cmb_destroy_app(app, window)
    app = window = bench = None


@pytest.fixture(params=["gtk-4.0", "gtk+-3.0"])
def project(request, tmp_path):
    window.project = None
    window.set_focus(None)
    path = str(tmp_path / "test.cmb")
    project = CmbProject(target_tk=request.param, filename=path)
    ui = project.add_ui(str(tmp_path / "main.ui"))
    win = project.add_object(ui.ui_id, "GtkWindow", "win")
    project.add_object(ui.ui_id, "GtkButton", "button", win.object_id)
    project.add_css(str(tmp_path / "style.css"))
    project.save()

    window.open_project(path, None)
    utils.process_all_pending_gtk_events()
    yield window.project


def get_files():
    rows = []
    row = bench.files.get_row_at_index(0)
    while row:
        rows.append(row)
        row = bench.files.get_row_at_index(len(rows))
    return rows


def get_ui(project):
    return project.get_ui_list()[0]


def get_button(project):
    return project.get_object_by_name(get_ui(project).ui_id, "button")


def press(name):
    """Send a key to the handlers of the window"""
    from gi.repository import Gdk, Gtk

    controllers = window.observe_controllers()
    for i in range(controllers.get_n_items()):
        controller = controllers.get_item(i)
        if isinstance(controller, Gtk.EventControllerKey):
            if controller.emit("key-pressed", Gdk.keyval_from_name(name), 0, Gdk.ModifierType(0)):
                return True
    return False


def test_classic_layout_is_the_default():
    from aakaar.app.cmb_window import CmbWindow

    other = CmbWindow(application=app)
    assert other.workbench is None
    assert other.type_chooser.get_visible()
    other.destroy()


def test_selection(project):
    assert bench.get_mapped()
    project.set_selection([get_button(project)])
    assert window.editor_stack.get_visible_child_name() == "object"
    assert bench.inspector_title.get_title() == "button"
    assert bench.inspector_title.get_subtitle() == "GtkButton"
    assert bench.files.get_selected_row().item is get_ui(project)

    project.set_selection([])
    assert window.editor_stack.get_visible_child_name() == "empty"
    assert not bench.inspector_title.get_visible()


def test_inspector_pages(project):
    project.set_selection([get_button(project)])
    stack = window.object_editor.stack
    pages = [stack.get_page(child).get_title() for child in (
        stack.get_child_by_name(name) for name in ["properties", "signals", "accessible"]
    )]
    assert pages == ["Design", "Actions", "Advanced"]
    assert stack.get_pages().get_n_items() == 3
    assert window.object_editor.layout_editor.is_ancestor(stack.get_child_by_name("properties"))
    assert window.object_editor.fragment_editor.is_ancestor(stack.get_child_by_name("accessible"))


def test_files(project):
    assert [type(row.item) for row in get_files()] == [CmbUI, CmbCSS]

    css = get_files()[1]
    bench.files.emit("row-activated", css)
    assert project.get_selection() == [css.item]
    assert window.editor_stack.get_visible_child_name() == "css"

    ui = project.add_ui()
    assert len(get_files()) == 3
    project.remove_ui(ui)
    assert len(get_files()) == 2


def test_code_follows_the_design(project):
    button = get_button(project)
    project.set_selection([button])
    bench.mode = "code"
    assert 'id="button"' in bench.code_view.text

    next(p for p in button.properties if p.property_id == "label").value = "Hello"
    assert "Hello" in bench.code_view.text
    project.undo()
    assert "Hello" not in bench.code_view.text

    bench.mode = "design"
    assert bench.mode_stack.get_visible_child_name() == "design"


def test_preview(project):
    assert press("p")
    assert bench.preview and window.view.preview
    for widget in [bench.rail, bench.side_stack, bench.inspector, window.headerbar]:
        assert not widget.get_visible()
    assert bench.exit_preview_button.get_visible()

    # Other keys belong to the preview
    assert not press("2")

    assert press("Escape")
    assert not bench.preview and not window.view.preview
    assert window.headerbar.get_visible() and bench.inspector.get_visible()


def test_keys(project):
    for key, panel in [("2", "layers"), ("3", "files"), ("1", "elements")]:
        assert press(key)
        assert bench.panel == panel
        assert bench.side_stack.get_visible_child_name() == panel
        assert getattr(bench, f"{panel}_button").get_active()

    assert press("c")
    assert bench.mode == "code"
    assert press("c")
    assert bench.mode == "design"

    # They are letters while writing
    bench.elements.searchentry.grab_focus()
    assert not press("2")
    assert bench.panel == "elements"


def test_add_element(project):
    project.set_selection([get_ui(project)])
    info = project.type_info["GtkLabel"]
    bench.elements.emit("type-selected", info)
    assert window.type_chooser.selected_type is info
    assert "GtkLabel" in window.message_label.get_label()

    assert press("Escape")
    assert window.type_chooser.selected_type is None

    bench.elements.emit("type-selected", project.type_info["GtkWindow"])
    types = [row[0] for row in project.db.execute("SELECT type_id FROM object WHERE parent_id IS NULL;")]
    assert types == ["GtkWindow", "GtkWindow"]


def test_close_project(project):
    window.project = None
    assert get_files() == []
    assert not press("p")
    assert not bench.preview
