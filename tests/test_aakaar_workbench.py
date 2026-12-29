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

import time
import pytest
from unittest import mock

from aakaar import AakaarProject, AakaarCSS, AakaarUI
from . import utils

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


@pytest.fixture(params=["gtk-4.0", "gtk+-3.0"])
def project(request, tmp_path):
    window.project = None
    window.set_focus(None)
    path = str(tmp_path / "test.aakaar")
    project = AakaarProject(target_tk=request.param, filename=path)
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


def press(name, phases=("capture", "bubble")):
    """Send a key to the handlers of the window"""
    from gi.repository import Gdk, Gtk

    controllers = window.observe_controllers()
    for i in range(controllers.get_n_items()):
        controller = controllers.get_item(i)
        if isinstance(controller, Gtk.EventControllerKey) and controller.get_propagation_phase().value_nick in phases:
            if controller.emit("key-pressed", Gdk.keyval_from_name(name), 0, Gdk.ModifierType(0)):
                return True
    return False


def test_classic_layout(monkeypatch):
    from aakaar.app.aakaar_window import AakaarWindow

    monkeypatch.delenv("AAKAAR_UI_SHELL")
    other = AakaarWindow(application=app)
    assert other.workbench
    other.destroy()

    monkeypatch.setenv("AAKAAR_UI_SHELL", "classic")
    other = AakaarWindow(application=app)
    assert other.workbench is None
    assert other.type_chooser.get_visible()
    other.destroy()


def test_window_size():
    from gi.repository import GLib
    from aakaar.app.aakaar_window import AakaarWindow

    settings = window.window_settings

    def get_default_size(state, size):
        settings.set_uint("state", state)
        settings.set_value("size", GLib.Variant("(ii)", size))
        other = AakaarWindow(application=app)
        size = other.get_default_size()
        other.destroy()
        return size.width, size.height

    try:
        # The start page fits the first time
        width, height = get_default_size(0, (0, 0))
        assert width >= 1000 and height >= 700
        assert get_default_size(0, (1100, 700)) == (1100, 700)
        # What it goes back to
        assert get_default_size(AakaarWindow.MAXIMIZED, (1100, 700)) == (1100, 700)

        # There is no window manager here to maximize it
        fake = mock.MagicMock(MAXIMIZED=AakaarWindow.MAXIMIZED, FULLSCREEN=AakaarWindow.FULLSCREEN)
        fake.window_settings = settings
        fake.props = mock.Mock(maximized=True, fullscreened=False, default_width=1200, default_height=750)
        AakaarWindow.save_window_state(fake)
        assert settings.get_uint("state") == AakaarWindow.MAXIMIZED
        assert settings.get_value("size").unpack() == (1200, 750)
    finally:
        settings.reset("state")
        settings.reset("size")


def test_selection(project):
    assert bench.get_mapped()
    project.set_selection([get_button(project)])
    assert window.editor_stack.get_visible_child_name() == "object"
    assert bench.inspector_title.get_title() == "Button"
    assert bench.inspector_title.get_subtitle() == "button"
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
    assert bench.design_editor.is_ancestor(stack.get_child_by_name("properties"))
    # Closed until asked for
    assert not bench.more_properties.get_expanded()
    bench.more_properties.set_expanded(True)
    assert window.object_editor.layout_editor.is_ancestor(stack.get_child_by_name("properties"))
    bench.more_properties.set_expanded(False)
    assert bench.extra_code.is_ancestor(stack.get_child_by_name("accessible"))
    assert bench.extra_code.get_child() is window.object_editor.fragment_editor
    assert not bench.accessibility.get_expanded() and not bench.extra_code.get_expanded()


def test_files(project):
    assert [type(row.item) for row in get_files()] == [AakaarUI, AakaarCSS]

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
    assert 'id="button"' in bench.code_editor.text

    next(p for p in button.properties if p.property_id == "label").value = "Hello"
    assert "Hello" in bench.code_editor.text
    project.undo()
    assert "Hello" not in bench.code_editor.text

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


def test_changes_kept_without_asking(project):
    from aakaar import AakaarProject

    def save_label(text):
        other = AakaarProject(filename=project.filename)
        get_button(other).properties_dict["label"].value = text
        other.save()
        # Longer than the time the watch waits for more changes
        utils.process_all_pending_gtk_events(15)

    window.settings.set_boolean("keep-changes", True)
    try:
        project.set_selection([get_button(project)])
        save_label("First")
        assert window.project is project and get_button(project).properties_dict["label"].value == "First"
        assert project.get_selection() == [get_button(project)]
        toast = bench._AakaarWorkbench__action_toast
        assert toast.get_title() == "1 new change"
        toast.emit("button-clicked")
        assert window.review_dialog.get_mapped()
        assert [version.n_changes for version in window.review_dialog.versions] == [1]
        window.review_dialog.force_close()

        # The preview is not changed under the fingers of who tries it
        assert press("p")
        save_label("Second")
        assert get_button(project).properties_dict["label"].value == "First"
        assert press("Escape")
        assert get_button(project).properties_dict["label"].value == "Second"
        assert not window.disk_banner.get_revealed()
    finally:
        window.settings.reset("keep-changes")


def test_keys_on_canvas(project):
    """The canvas takes every key which gets to it, so the window has to be first"""
    from gi.repository import Gtk

    def get_shortcut_phases(widget):
        controllers = widget.observe_controllers()
        controllers = [controllers.get_item(i) for i in range(controllers.get_n_items())]
        return {
            shortcut.get_trigger().to_string(): controller.get_propagation_phase()
            for controller in controllers if isinstance(controller, Gtk.ShortcutController)
            for shortcut in controller if shortcut.get_trigger()
        }

    window.view.compositor.grab_focus()
    assert window.get_focus() is window.view.compositor
    assert press("l", ["capture"]) and bench.mode == "links"
    assert press("l", ["bubble"]) and bench.mode == "design"
    window.view.compositor.grab_focus()
    assert press("p", ["capture"]) and bench.preview
    # Here they are for what is tried
    assert not press("l", ["capture"]) and bench.mode == "design"
    assert press("Escape", ["capture"]) and not bench.preview

    # Not before a text field, somebody may be writing a word with them
    bench.elements.searchentry.grab_focus()
    assert not press("l", ["capture"]) and bench.mode == "design"

    assert get_shortcut_phases(window)["<Control>k"] == Gtk.PropagationPhase.CAPTURE
    # Otherwise the text gets another line
    assert get_shortcut_phases(bench.code_editor)["<Control>Return"] == Gtk.PropagationPhase.CAPTURE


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


def get_row(name):
    i = 0
    while row := bench.elements.listbox.get_row_at_index(i):
        # The ones used often are there twice
        if row.element and row.element.name == name and row.category == row.element.category:
            return row
        i += 1


def add(name):
    bench.elements.listbox.emit("row-activated", get_row(name))
    return window.project.get_selection()[0]


def test_add_element(project):
    project.set_selection([get_button(project)])
    before = project.db.tostring(get_ui(project).ui_id)
    index = project.history_index

    # The window is full, both end up in a new column
    label = add("Text")
    assert label.type_id == "GtkLabel"
    assert label.parent.type_id == "GtkBox"
    assert label.parent is get_button(project).parent
    assert label.parent.parent.type_id == "GtkWindow"
    assert label.properties_dict["label"].value == "Text"

    entry = add("Text field")
    assert entry.parent is label.parent

    while project.history_index > index:
        project.undo()
    assert project.db.tostring(get_ui(project).ui_id) == before


def test_choose_place(project):
    """The complete list has things which do not say how much fits in them"""
    window.choose_place(project.type_info["GtkLabel"])
    assert "Text" in window.message_label.get_label()
    assert press("Escape")
    assert window.type_chooser.selected_type is None


def test_search_elements(project):
    panel = bench.elements

    def search(text):
        panel.searchentry.props.text = text
        panel.searchentry.emit("search-changed")
        rows = [get_row(name) for name in ["Row", "Button", "Text field"]]
        return [row.element.name for row in rows if row.get_child_visible()], panel.stack.get_visible_child_name()

    assert search("box")[0] == ["Row"]
    assert search("INPUT")[0] == ["Text field"]
    assert search("GtkButton")[0] == ["Button"]
    # Not one of the cards
    assert search("gtkfixed") == ([], "all")
    # The groups which are closed at first
    assert search("") == (["Row"], "cards")


def test_change_look(project):
    from aakaar.aakaar_look import get_look, set_look

    button = get_button(project)
    project.set_selection([button])
    # Not a look, it has to stay
    style = button.data_dict[button.add_data("style").get_id_string()]
    style.add_data("class").set_arg("name", "pill")
    set_look(button, "suggested-action")
    assert '<class name="suggested-action"/>' in project.db.tostring(button.ui_id)
    set_look(button, "destructive-action")
    assert get_look(button) == "destructive-action"
    assert "suggested-action" not in project.db.tostring(button.ui_id)
    project.undo()
    assert get_look(button) == "suggested-action"
    set_look(button, None)
    assert get_look(button) is None
    assert '<class name="pill"/>' in project.db.tostring(button.ui_id)


def test_rename_and_remove(project):
    button = get_button(project)
    project.set_selection([button])
    bench.name_entry.props.text = "save"
    assert button.name == "save"
    assert bench.inspector_title.get_title() == "Button"

    window.set_focus(None)
    window.actions["delete"].activate(None)
    assert project.get_object_by_name(button.ui_id, "save") is None
    project.undo()
    assert project.get_object_by_name(button.ui_id, "save")


def test_close_project(project):
    window.project = None
    assert get_files() == []
    assert not press("p")
    assert not bench.preview


def edit_code(old, new):
    assert old in bench.code_editor.text
    bench.code_editor.text = bench.code_editor.text.replace(old, new)


def test_edit_code(project):
    project.set_selection([get_button(project)])
    bench.mode = "code"
    index = project.history_index

    edit_code('id="button"/>', 'id="button"><property name="label">Hi</property></object>')
    assert bench.code_editor.changed
    assert window.actions["save"].get_enabled()
    # Nothing happens until it is applied
    assert project.history_index == index

    bench.mode = "design"
    button = get_button(project)
    assert button.properties_dict["label"].value == "Hi"
    assert project.get_selection() == [button]
    assert not bench.code_editor.changed

    window.actions["undo"].activate(None)
    assert not get_button(project).properties_dict["label"].value
    window.actions["redo"].activate(None)
    assert get_button(project).properties_dict["label"].value == "Hi"


def test_code_errors(project):
    project.set_selection([get_ui(project)])
    bench.mode = "code"
    edit_code("</interface>", "<oops></interface>")

    # It stays there with the problem, whatever the user tries
    bench.mode = "design"
    assert bench.mode == "code"
    bench.preview = True
    assert not bench.preview and bench.mode == "code"
    assert window.headerbar.get_visible()
    project.set_selection([project.get_css_providers()[0]])
    assert project.get_selection() == [get_ui(project)]
    window.save_project()
    assert window.actions["save"].get_enabled()
    assert "<oops>" in bench.code_editor.text
    assert "Line " in bench.code_editor.status.get_label()

    bench.code_editor.discard()
    assert "<oops>" not in bench.code_editor.text
    assert not bench.code_editor.changed
    bench.mode = "design"
    assert bench.mode == "design"

    # Closing the project does not apply anything
    bench.mode = "code"
    edit_code("</interface>", "<oops></interface>")
    window.project = None
    assert not bench.code_editor.changed


def test_undo_typing_first(project):
    project.set_selection([get_ui(project)])
    bench.mode = "code"
    original = bench.code_editor.text
    index = project.history_index
    bench.code_editor.view.buffer.insert_at_cursor(" ")
    window.actions["undo"].activate(None)
    assert bench.code_editor.text == original
    assert not bench.code_editor.changed
    assert project.history_index == index


def test_code_of_other_files(project, tmp_path):
    css = project.get_css_providers()[0]
    project.set_selection([css])
    bench.mode = "code"
    bench.code_editor.text = "button { color: red; }"

    # Going to another file applies it
    project.set_selection([get_ui(project)])
    assert css.css == "button { color: red; }"
    assert "<interface>" in bench.code_editor.text

    bundle = project.add_gresource("gresources", gresources_filename="app.gresource.xml")
    project.set_selection([bundle])
    edit_code("<gresources/>", '<gresources><gresource prefix="/app"><file>a.png</file></gresource></gresources>')
    assert window.save_project() is False
    assert "a.png" in (tmp_path / "app.gresource.xml").read_text()
    assert "color: red" in (tmp_path / "style.css").read_text()
    assert bundle.get_item(0).get_item(0).file_filename == "a.png"


def test_design_changes_while_editing(project):
    project.set_selection([get_ui(project)])
    bench.mode = "code"
    edit_code('id="button"', 'id="other"')
    get_button(project).properties_dict["label"].value = "Hello"
    assert 'id="other"' in bench.code_editor.text
    assert bench.code_editor.apply()
    assert get_button(project) is None

    # Nothing left to edit
    edit_code('id="other"', 'id="another"')
    project.remove_ui(get_ui(project))
    assert not bench.code_editor.changed


def test_actions(project):
    button = get_button(project)
    editor = bench.actions_editor
    project.set_selection([button])
    window.object_editor.stack.set_visible_child_name("signals")
    assert editor.object is button
    assert editor.hint.get_visible() and not editor.get_rows()
    assert not bench.all_signals.get_expanded()

    first = editor.events.get_row_at_index(0)
    assert first.event.title == "When clicked"
    editor.events.emit("row-activated", first)
    row = editor.get_rows()[0]
    assert row.title.get_label() == "When clicked"
    assert row.entry.props.text == "on_button_clicked"
    assert not editor.hint.get_visible()
    assert '<signal name="clicked" handler="on_button_clicked"/>' in project.db.tostring(button.ui_id)

    # Only usable names get in the design
    row.entry.props.text = ""
    assert row.entry.has_css_class("error")
    row.entry.props.text = "two words"
    assert button.signals[0].handler == "on_button_clicked"
    row.update()
    assert row.entry.props.text == "on_button_clicked"
    row.entry.props.text = "save"
    assert button.signals[0].handler == "save"
    # Adding it and choosing the name is one step
    window.actions["undo"].activate(None)
    assert not editor.get_rows() and editor.hint.get_visible()
    window.actions["redo"].activate(None)
    row = editor.get_rows()[0]
    assert row.entry.props.text == "save"

    row.remove_button.emit("clicked")
    assert not button.signals and not editor.get_rows()
    assert editor.hint.get_visible()
    window.actions["undo"].activate(None)
    assert editor.get_rows()[0].entry.props.text == "save"

    # The table shows the same
    button.signals[0].handler = "changed_there"
    assert editor.get_rows()[0].entry.props.text == "changed_there"
    window.actions["undo"].activate(None)
    assert editor.get_rows()[0].entry.props.text == "save"

    project.set_selection([button.parent])
    assert not editor.get_rows()
    assert editor.events.get_row_at_index(0).event.title == "When the user closes it"
    window.object_editor.stack.set_visible_child_name("properties")


def test_linked_values(project):
    from aakaar.aakaar_linked_values import AakaarLinkValueForm

    button = get_button(project)
    window_object = button.parent
    editor = bench.linked_values
    project.set_selection([window_object])
    index = project.history_index
    assert not editor.get_rows() and editor.hint.get_visible()

    form = AakaarLinkValueForm(window_object)
    form.target.props.selected = [p.property_id for p in form.targets].index("title")
    assert [source for source, props in form.sources] == [button]
    assert form.sources[0][1][0].property_id == "label"
    form.button.emit("clicked")
    assert editor.get_rows()[0].description.get_label() == "Follows Button button · Text on screen"
    code = project.db.tostring(button.ui_id)
    assert 'name="title" bind-source="button" bind-property="label" bind-flags="sync-create"' in code
    assert project.history_index > index

    window.actions["undo"].activate(None)
    assert not editor.get_rows() and "bind-source" not in project.db.tostring(button.ui_id)
    window.actions["redo"].activate(None)
    editor.get_rows()[0].remove_button.emit("clicked")
    assert not editor.get_rows() and "bind-source" not in project.db.tostring(button.ui_id)


def test_advanced(project):
    button = get_button(project)
    stack = window.object_editor.stack
    stack.set_visible_child_name("accessible")
    project.set_selection([button])
    utils.process_all_pending_gtk_events()
    assert bench.code_snippet.view.text.startswith("<object")
    assert not bench.template_row.get_visible()

    tags = bench.style_tags
    tags.entry.props.text = "pill .big"
    tags.entry.emit("activate")
    assert [b.name for b in tags.get_buttons()] == ["pill", "big"]
    assert '<class name="big"/>' in bench.code_snippet.view.text
    tags.entry.props.text = "1 <"
    tags.entry.emit("activate")
    assert tags.entry.has_css_class("error")
    tags.entry.props.text = ""
    tags.get_buttons()[0].emit("clicked")
    assert [b.name for b in tags.get_buttons()] == ["big"]
    window.actions["undo"].activate(None)
    assert sorted(b.name for b in tags.get_buttons()) == ["big", "pill"]

    # The whole screen as a template
    project.set_selection([button.parent])
    assert bench.template_row.get_visible()
    bench.template_row.switch.set_active(True)
    assert '<template class="win" parent="GtkWindow">' in bench.code_snippet.view.text
    window.actions["undo"].activate(None)
    assert not bench.template_row.switch.get_active()

    project.set_selection([button])
    bench.code_snippet.emit("open-code")
    assert bench.mode == "code"
    buffer = bench.code_editor.view.buffer
    line = buffer.get_iter_at_mark(buffer.get_insert()).get_line()
    assert 'id="button"' in bench.code_editor.text.splitlines()[line]
    bench.mode = "design"
    stack.set_visible_child_name("properties")


def search(text):
    bench.open_palette()
    palette = bench.palette
    palette.entry.props.text = text
    palette.entry.emit("search-changed")
    return palette, [row.command.title for row in palette.get_results()]


def test_search_in_a_big_project(project):
    """Not every element gets a row, but all of them can be found"""
    code = "".join(f'<object class="GtkLabel" id="big{i}"/>' for i in range(300))
    ui = project.add_ui("big.ui")
    project.set_ui_code(ui, f"<interface>{code}</interface>")

    palette, titles = search("big")
    assert len(titles) == 60
    palette.force_close()

    palette, titles = search("big299")
    assert len(titles) == 1
    palette.entry.emit("activate")
    assert project.get_selection()[0].name == "big299"


def test_palette(project):
    palette, titles = search("")
    assert "Save" not in titles and "Try preview" in titles
    assert not any(title.startswith("Add Button") for title in titles)
    palette.force_close()
    assert bench.palette is None

    palette, titles = search("add text field")
    assert titles == ["Add Text field"]
    palette.entry.emit("activate")
    assert bench.palette is None
    assert project.get_selection()[0].type_id == "GtkEntry"

    palette, titles = search("button button")
    assert "Button button" in titles
    palette.run(palette.get_results()[titles.index("Button button")].command)
    assert project.get_selection() == [get_button(project)]

    palette, titles = search("style.css")
    assert titles == ["style.css"]
    palette.entry.emit("activate")
    assert isinstance(project.get_selection()[0], AakaarCSS)

    # What can not be done now is not there
    palette, titles = search("remove")
    assert titles == ["Remove file"]
    palette.force_close()
    project.set_selection([])
    assert "Remove file" not in search("remove")[1]
    bench.palette.force_close()

    palette, titles = search("database")
    palette.entry.emit("activate")
    assert window.view.stack.get_visible_child_name() == "data_model"
    window.view.stack.set_visible_child_name("ui_view")

    palette, titles = search("zzz")
    assert titles == []
    palette.entry.emit("activate")
    assert bench.palette
    palette.force_close()


def test_undo_toast(project):
    toasts = []
    bench.toasts.add_toast, original = lambda toast: toasts.append(toast) or original(toast), bench.toasts.add_toast
    try:
        project.set_selection([get_button(project)])
        window.set_focus(None)
        window.actions["delete"].activate(None)
        assert toasts[-1].get_title() == "Button removed"
        assert get_button(project) is None
        toasts[-1].emit("button-clicked")
        assert get_button(project)

        # The button works while writing, when the key is for the text
        project.set_selection([get_button(project)])
        bench.name_entry.grab_focus()
        assert bench.remove_button.get_sensitive()
        bench.remove_button.emit("clicked")
        assert get_button(project) is None
        toasts[-1].emit("button-clicked")
        window.set_focus(None)

        # Too late to undo it from there
        project.set_selection([get_button(project)])
        window.actions["delete"].activate(None)
        project.add_css()
        count = len(project.get_css_providers())
        toasts[-1].emit("button-clicked")
        assert len(project.get_css_providers()) == count

        window.save_project()
        assert toasts[-1].get_title() == "Saved"
    finally:
        del bench.toasts.add_toast


def wait_for(condition, seconds=10):
    from gi.repository import GLib

    end = time.monotonic() + seconds
    while not condition() and time.monotonic() < end:
        GLib.MainContext.default().iteration(False)
    assert condition()


def add_label(project):
    # GTK 3 does not show a window with two children
    win = get_button(project).parent
    project.remove_object(get_button(project))
    box = project.add_object(win.ui_id, "GtkBox", "box", win.object_id)
    button = project.add_object(win.ui_id, "GtkButton", "start", box.object_id)
    return button, project.add_object(button.ui_id, "GtkLabel", "text", box.object_id)


def get_ui_links(project):
    from aakaar.aakaar_links import get_links

    return get_links(project, get_ui(project).ui_id)


def test_links_mode(project):
    button, label = add_label(project)
    view = bench.links_view

    assert press("l")
    assert bench.mode == "links"
    assert view.get_visible()
    assert not window.view.show_selection

    # What is on screen comes from the preview
    project.set_selection([button])
    wait_for(lambda: button.object_id in view.canvas.bounds)
    assert view.link_button.get_visible()

    # Changing one's mind
    view.link_button.emit("clicked")
    assert view.linking is button
    assert press("Escape")
    assert view.linking is None
    assert bench.mode == "links"

    # Itself is not possible, but the next one is
    view.link_button.emit("clicked")
    view.canvas.emit("object-clicked", button.object_id)
    assert view.linking is button
    view.canvas.emit("object-clicked", label.object_id)
    assert view.linking is None
    assert [(link.source, link.target) for link in get_ui_links(project)] == [(button, label)]
    assert project.get_selection() == [button]

    wait_for(lambda: len(view.labels) == 1)
    assert len(view.canvas.arrows) == 1
    view.labels[0].remove_button.emit("clicked")
    assert get_ui_links(project) == []
    assert button.signals == []
    wait_for(lambda: len(view.labels) == 0)

    # An arrow to the window the button is in would look like half a link, it is marked instead
    toplevel = button
    while toplevel.parent:
        toplevel = toplevel.parent
    from aakaar.aakaar_links import add_link

    add_link(button, toplevel, "close")
    wait_for(lambda: len(view.labels) == 1)
    assert not view.canvas.arrows and len(view.canvas.closers) == 1
    assert view.labels[0].button.get_label().endswith("closes this window")
    view.labels[0].remove_button.emit("clicked")
    wait_for(lambda: len(view.labels) == 0)

    assert press("l")
    assert bench.mode == "design"
    assert not view.get_visible()
    assert window.view.show_selection


def test_link_to_layer(project):
    button, label = add_label(project)
    project.set_selection([button])
    bench.links_editor.add_button.emit("clicked")
    assert bench.mode == "links"

    # The tree changes the selection
    project.set_selection([label])
    wait_for(lambda: bench.links_view.linking is None)
    assert get_ui_links(project)[0].target is label
    assert project.get_selection() == [button]


def test_links_editor(project):
    from aakaar.aakaar_links import add_link

    button, label = add_label(project)
    project.set_selection([label])
    assert not bench.links_editor.get_visible()
    project.set_selection([button])
    assert bench.links_editor.get_visible()
    assert bench.links_editor.get_rows() == []

    add_link(button, label)
    row, = bench.links_editor.get_rows()
    assert "Show or hide" in row.title.get_label()
    # It is not shown as two different things
    assert [r.get_visible() for r in bench.actions_editor.get_rows()] == [False]

    row.action.props.selected = [action for action, title in row.actions].index("show")
    wait_for(lambda: get_ui_links(project)[0].action == "show")
    row, = bench.links_editor.get_rows()

    # Nothing would happen in GTK 4, everything starts visible there
    if project.target_tk == "gtk-4.0":
        row.hide_button.emit("clicked")
        assert not label.properties_dict["visible"].value == "True"
        row, = bench.links_editor.get_rows()
    assert row.hide_button is None

    row.remove_button.emit("clicked")
    assert bench.links_editor.get_rows() == []
    assert bench.actions_editor.get_rows() == []


def test_links_in_preview(project):
    from aakaar.aakaar_links import add_link

    button, label = add_label(project)
    label.properties_dict["visible"].value = "False"
    add_link(button, label, "show")
    project.set_selection([button])

    pictures = []
    handler = window.view.connect("picture", lambda view, ui_id, windows: pictures.append(windows))

    def get_visible_ids():
        pictures.clear()
        window.view.request_picture()
        wait_for(lambda: pictures)
        return {object_id for w in pictures[0] for object_id in w["objects"]}

    try:
        wait_for(lambda: str(label.object_id) in get_visible_ids())
        bench.preview = True
        assert window.view.run_links
        assert str(label.object_id) not in get_visible_ids()
        assert str(button.object_id) in get_visible_ids()
        bench.preview = False
        assert str(label.object_id) in get_visible_ids()
    finally:
        window.view.disconnect(handler)


def test_error_dialog(project):
    def get_dialog():
        dialog = window.error_dialog
        dialog.force_close()
        return dialog

    window.present_error_to_user("Error saving a.cmb", PermissionError(13, "Permission denied", "/a.aakaar"))
    dialog = get_dialog()
    assert dialog.get_heading() == "Error saving a.cmb"
    assert "/a.aakaar" not in dialog.get_body()
    assert "PermissionError" in dialog.details
    assert not dialog.expander.get_expanded()

    # Written for the user, there is nothing else to say
    window.present_error_to_user("Error", Exception("File <b> is not supported"))
    dialog = get_dialog()
    assert dialog.get_body() == "File <b> is not supported"
    assert dialog.expander is None

    window.present_message_to_user("Error", details=["<b>One</b>", "Two"])
    assert get_dialog().details == "One\nTwo"


def test_icon_buttons_have_names(project):
    from gi.repository import Gtk

    def find(widget):
        if isinstance(widget, (Gtk.Button, Gtk.MenuButton)) and widget.props.icon_name and widget.get_child_visible():
            yield widget
        # GTK and libadwaita take care of the ones in a number field and a toast
        theirs = isinstance(widget, Gtk.SpinButton) or type(widget).__gtype__.name == "AdwToastWidget"
        child = None if theirs else widget.get_first_child()
        while child:
            yield from find(child)
            child = child.get_next_sibling()

    button, label = add_label(project)
    project.set_selection([button])
    nameless = [
        (type(b).__name__, b.props.icon_name, b.props.tooltip_text, type(b.get_parent()).__name__)
        for area in (window.headerbar, bench)
        for b in find(area)
        if b.get_mapped() and not Gtk.test_accessible_has_property(b, Gtk.AccessibleProperty.LABEL)
    ]
    assert not nameless, "\n".join(map(str, nameless))


def test_f6_goes_around(project):
    project.set_selection([get_button(project)])
    areas = [window.headerbar, bench.rail, bench.side_stack, bench.mode_stack, bench.inspector]
    window.set_focus(None)

    visited = []
    for i in range(len(areas)):
        assert press("F6")
        visited.append(next(i for i, area in enumerate(areas) if window.get_focus().is_ancestor(area)))
    assert visited == [0, 1, 2, 3, 4]


def test_dialog_waits_in_preview(tmp_path):
    from aakaar.aakaar_links import add_link

    window.project = None
    path = str(tmp_path / "test.aakaar")
    project = AakaarProject(target_tk="gtk-4.0", filename=path)
    project.library_info["libadwaita"].enabled = True
    ui = project.add_ui(str(tmp_path / "main.ui"))
    win = project.add_object(ui.ui_id, "GtkWindow", "win")
    button = project.add_object(ui.ui_id, "GtkButton", "button", win.object_id)
    dialog = project.add_object(ui.ui_id, "AdwDialog", "dialog")
    assert add_link(button, dialog).action == "open"
    project.save()

    window.open_project(path, None)
    window.project.set_selection([get_button(window.project)])
    pictures = []
    handler = window.view.connect("picture", lambda view, ui_id, windows: pictures.append(windows))

    def get_windows():
        pictures.clear()
        window.view.request_picture()
        wait_for(lambda: pictures)
        return [w["object_id"] for w in pictures[0]]

    try:
        wait_for(lambda: get_windows() == [win.object_id, dialog.object_id])
        bench.preview = True
        assert get_windows() == [win.object_id]
        bench.preview = False
        wait_for(lambda: get_windows() == [win.object_id, dialog.object_id])
    finally:
        window.view.disconnect(handler)
        window.project = None


def test_picture_after_a_restart(project):
    """The canvas starts again when libraries or resources change, also while it is asked for a picture"""
    window.project = project
    project.set_selection([get_button(project)])
    pictures = []
    handler = window.view.connect("picture", lambda view, ui_id, windows: pictures.append(windows))
    try:
        window.view.request_picture()
        wait_for(lambda: pictures)
        pictures.clear()
        window.view.request_picture()
        window.view.restart_workspace()
        wait_for(lambda: pictures)
        assert pictures[0]
    finally:
        window.view.disconnect(handler)
        window.project = None


def get_canvas_windows():
    """What the canvas shows now, None if it does not answer"""
    pictures = []
    handler = window.view.connect("picture", lambda view, ui_id, windows: pictures.append(windows))
    try:
        window.view.request_picture()
        wait_for(lambda: pictures)
        return [w["object_id"] for w in pictures[0]] if pictures else None
    finally:
        window.view.disconnect(handler)


def test_copies_in_the_canvas(project):
    ui = get_ui(project)
    win = get_button(project).parent
    before = project.db.tostring(ui.ui_id)
    index = project.history_index

    # A window next to the window, not inside of it
    project.set_selection([win])
    assert not window.actions["paste"].get_enabled()
    window.actions["copy"].activate(None)
    window.actions["paste"].activate(None)
    copy = project.get_selection()[0]
    assert copy.parent is None and copy.type_id == win.type_id
    wait_for(lambda: get_canvas_windows() == [win.object_id, copy.object_id])
    assert not window.view.error_box.get_visible()

    window.actions["undo"].activate(None)
    wait_for(lambda: get_canvas_windows() == [win.object_id])
    assert project.db.tostring(ui.ui_id) == before

    # The keys work on the canvas and leave text alone
    project.set_selection([get_button(project)])
    assert app.get_accels_for_action("win.duplicate") == ["<Control>d"]
    window.actions["duplicate"].activate(None)
    assert project.get_selection()[0].type_id == "GtkButton"
    assert project.get_selection()[0].position == get_button(project).position + 1
    while project.history_index > index:
        project.undo()
    project.set_selection([ui])
    assert not window.actions["duplicate"].get_enabled()


def test_places_need_an_element(project):
    """Ctrl+Insert with a screen selected, or with nothing"""
    project.set_selection([get_ui(project)])
    window.actions["add_placeholder"].activate(None)
    project.set_selection([])
    window.actions["remove_placeholder"].activate(None)


def test_canvas_starts_again_after_a_change(project):
    view = window.view
    button = get_button(project)
    wait_for(lambda: get_canvas_windows())
    # As when the process stopped twice in a row
    view._AakaarView__merengue.stop()
    view._AakaarView__is_waiting = True
    view._AakaarView__set_error_message("stopped")
    button.properties_dict["label"].value = "Again"
    assert not view.error_box.get_visible()
    wait_for(lambda: get_canvas_windows())
    project.undo()


def test_elements_which_switch_their_library_on(project):
    if project.target_tk != "gtk-4.0":
        assert get_row("Terminal") is None and get_row("Map") is None
        return

    row = get_row("Terminal")
    assert row.get_sensitive() and get_row("Map") and get_row("Code editor") is None
    assert not project.library_info["vte"].enabled
    project.set_selection([get_button(project)])

    terminal = add("Terminal")
    assert terminal.type_id == "VteTerminal" and project.library_info["vte"].enabled
    # The list stays as it is under the pointer
    assert get_row("Terminal") is row
    utils.process_all_pending_gtk_events(10)
    wait_for(lambda: get_canvas_windows())
    assert not window.view.error_box.get_visible(), window.view.error_message.props.label

    # The others appear when they are switched on in the settings
    project.library_info["gtksourceview"].enabled = True
    assert get_row("Code editor")


def test_element_groups_open_and_close(project):
    listbox = bench.elements.listbox
    bench.elements.searchentry.props.text = ""
    bench.elements.searchentry.emit("search-changed")
    rows = [listbox.get_row_at_index(i) for i in range(20)]
    title = next(row for row in rows if row.element is None and row.category == "Layout")

    listbox.emit("row-activated", title)
    assert not get_row("Row").get_child_visible() and title.get_child_visible()

    # Searching looks in closed groups too
    bench.elements.searchentry.props.text = "box"
    bench.elements.searchentry.emit("search-changed")
    assert get_row("Row").get_child_visible() and not title.get_child_visible()

    bench.elements.searchentry.props.text = ""
    bench.elements.searchentry.emit("search-changed")
    listbox.emit("row-activated", title)
    assert get_row("Row").get_child_visible()


# Colors of the canvas


def test_canvas_colors(project):
    view = window.view
    assert bench.color_scheme == "auto"
    assert bench.dark_view is None or not bench.dark_view.get_visible()

    bench.scheme_group.set_active_name("dark")
    assert view.color_scheme == "dark"

    # The same project twice
    bench.color_scheme = "both"
    assert view.color_scheme == "light"
    assert bench.dark_view.color_scheme == "dark"
    assert bench.dark_view.project is project and bench.dark_view.get_visible()

    # What is clicked in one is selected in both
    button = get_button(project)
    bench.dark_view.emit("element-dropped", "label", button.ui_id, button.object_id, None)
    assert project.get_selection()[0].type_id == "GtkLabel"

    bench.color_scheme = "auto"
    assert bench.dark_view.project is None and not bench.dark_view.get_visible()
    assert view.color_scheme == "auto"


def get_window_picture(name="win"):
    """What the preview draws, as RGB of the middle of the window"""
    from gi.repository import Gdk

    pictures = []
    handler = window.view.connect("picture", lambda view, ui_id, windows: pictures.append(windows))
    window.view.request_picture()
    wait_for(lambda: pictures and pictures[-1])
    window.view.disconnect(handler)
    bench.links_view.canvas.set_windows(pictures[-1])
    texture = pictures[-1][0]["texture"]
    downloader = Gdk.TextureDownloader.new(texture)
    downloader.set_format(Gdk.MemoryFormat.R8G8B8A8)
    data, stride = downloader.download_bytes()
    # Under the title bar and over a button in the middle
    offset = int(texture.get_height() * 0.35) * stride + texture.get_width() // 2 * 4
    return tuple(data.get_data()[offset:offset + 3])


def test_canvas_dark_windows(project):
    project.get_object_by_id(1, 1)
    button = get_button(project)
    for name in ["halign", "valign"]:
        button.properties_dict[name].value = "center"

    bench.color_scheme = "light"
    light = get_window_picture()
    bench.color_scheme = "dark"
    # It takes a moment to change
    end = time.monotonic() + 10
    while sum(dark := get_window_picture()) >= sum(light) and time.monotonic() < end:
        pass
    bench.color_scheme = "auto"
    assert sum(light) > 600 and sum(dark) < 300, (light, dark)


# Windows in the preview


def get_dock():
    buttons = []
    child = bench.dock.get_first_child()
    while child:
        buttons.append(child)
        child = child.get_next_sibling()
    return buttons


def test_preview_windows(project):
    restored = []
    with mock.patch.object(type(window.view), "restore_window", lambda view, object_id: restored.append(object_id)):
        window.view.emit("window-minimized", 1, "Late")
        assert not get_dock()

        bench.preview = True
        assert not bench.dock.get_visible()
        window.view.emit("window-minimized", 1, "Main")
        window.view.emit("window-minimized", 3, "Other")
        assert [button.get_label() for button in get_dock()] == ["Main", "Other"]
        assert bench.dock.get_visible()

        # Clicking it brings the window back
        get_dock()[0].emit("clicked")
        assert restored == [1]
        # And so does a link
        window.view.emit("window-minimized", 3, "")
        assert not get_dock() and not bench.dock.get_visible()

        window.view.emit("window-minimized", 1, "Main")
        # The close button of the window
        window.view.emit("exit-preview")
        assert not bench.preview
        assert not get_dock()


# Cards


def test_element_cards(project):
    from aakaar.aakaar_plain_names import get_elements

    panel = bench.elements
    # Cards are what everybody starts with
    assert window.settings.get_default_value("show-cards").get_boolean()
    assert panel.show_cards and panel.view_toggle.get_active_name() == "cards"
    assert panel.stack.get_visible_child_name() == "cards"

    cards = {card.element.key: card for card in panel._AakaarElementsPanel__get_cards()}
    assert {"column", "row", "button", "window"} <= set(cards)

    # Every one of them has a picture
    from gi.repository import Gio, GLib

    for element in get_elements():
        path = f"/io/github/nityam_vasu/Aakaar/app/images/elements/{element.key}.svg"
        try:
            Gio.resources_get_info(path, Gio.ResourceLookupFlags.NONE)
        except GLib.Error:
            pytest.fail(f"{element.name} has no picture")

    project.set_selection([get_button(project)])
    flow = cards["label"].get_parent()
    flow.emit("child-activated", cards["label"])
    assert project.get_selection()[0].type_id == "GtkLabel"

    # Searching looks in the closed groups too
    display = cards["label"].get_parent()
    assert not display.get_visible()
    panel.searchentry.set_text("text")
    wait_for(lambda: display.get_visible())
    panel.searchentry.set_text("")
    wait_for(lambda: not display.get_visible())
    display.button.emit("clicked")
    assert display.get_visible()
    display.button.emit("clicked")

    # The choice is kept
    panel.view_toggle.set_active_name("list")
    assert panel.stack.get_visible_child_name() == "common"
    assert not window.settings.get_boolean("show-cards")
    assert not list(panel._AakaarElementsPanel__get_cards())

    panel.view_toggle.set_active_name("cards")
    assert panel.stack.get_visible_child_name() == "cards"
    assert window.settings.get_boolean("show-cards")


def test_often_used_elements(project):
    from aakaar.aakaar_plain_names import OFTEN_USED

    panel = bench.elements
    window.settings.reset("recent-elements")

    def get_first_group():
        flow = panel._AakaarElementsPanel__groups[0]
        cards = [flow.get_child_at_index(i).element.key for i in range(len(OFTEN_USED))]
        rows = [panel.listbox.get_row_at_index(i + 1).element.key for i in range(len(OFTEN_USED))]
        assert cards == rows
        return cards

    before = get_first_group()
    cards = {card.element.key: card for card in panel._AakaarElementsPanel__get_cards()}
    project.set_selection([get_button(project)])
    cards["switch"].get_parent().emit("child-activated", cards["switch"])
    assert window.settings.get_strv("recent-elements")[0] == "switch"
    after = get_first_group()
    assert "switch" in after and len(after) == len(before)
    # Only one of them was replaced, and using it again moves nothing
    assert sum(a != b for a, b in zip(before, after)) == 1
    panel.mark_used(next(card.element for card in panel._AakaarElementsPanel__get_cards() if card.element.key == "switch"))
    assert get_first_group() == after
    window.settings.reset("recent-elements")


def test_complete_list(project):
    chooser = bench.elements.all_types
    model = chooser.listview.get_model()

    def get_names():
        return [model.get_item(i).type_id for i in range(model.get_n_items())]

    # Only the titles of the groups
    titles = get_names()
    assert "Layout" in titles and "GtkBox" not in titles
    chooser.listview.emit("activate", titles.index("Layout"))
    assert "GtkBox" in get_names()
    chooser.listview.emit("activate", titles.index("Layout"))
    assert get_names() == titles

    # By the name people know, or by the one in code
    for text in ["progress bar", "gtkprogressbar"]:
        chooser.searchentry.set_text(text)
        wait_for(lambda: "GtkProgressBar" in get_names())
        assert not set(titles) & set(get_names())
    chooser.searchentry.set_text("")
    wait_for(lambda: get_names() == titles)


def test_drop_element(project):
    button = get_button(project)
    win = button.parent
    project.remove_object(button)
    box = project.add_object(win.ui_id, "GtkBox", "box", win.object_id)
    first = project.add_object(win.ui_id, "GtkButton", "first", box.object_id)
    last = project.add_object(win.ui_id, "GtkButton", "last", box.object_id)

    def drop(key, target, place=None):
        window.view.emit("element-dropped", key, target.ui_id, target.object_id, place)
        return project.get_selection()[0]

    # Next to what it is dropped on
    label = drop("label", first)
    assert label.type_id == "GtkLabel" and label.parent is box
    assert label.properties_dict["label"].value
    order = sorted([first, label, last], key=lambda obj: obj.position)
    assert order == [first, label, last]

    # In one step
    project.undo()
    assert box.get_n_items() == 2

    # In an empty place
    grid = drop("row", box, {"position": 5, "child_type": None, "layout": {}})
    assert grid.type_id == "GtkBox" and grid.parent is box
    assert grid.position == 5

    # A second title bar can not be added
    project.set_selection([win])
    drop("headerbar", win)
    count = len(project.db.execute("SELECT * FROM object;").fetchall())
    drop("headerbar", first)
    assert len(project.db.execute("SELECT * FROM object;").fetchall()) == count


# Boards


def test_boards(project):
    from aakaar.aakaar_links import add_link

    view = bench.links_view
    button = get_button(project)
    win = button.parent
    editor = project.add_object(win.ui_id, "GtkWindow", "editor")
    other = project.add_object(win.ui_id, "GtkWindow", "other")
    add_link(button, editor)
    project.set_selection([button])
    bench.mode = "links"
    wait_for(lambda: len(view.canvas.windows) == 3 and len(view.labels) == 1)
    everything = view.board
    assert everything.windows is None

    # Only what has to do with the selection
    board = view.add_board()
    assert board.windows == [win.object_id, editor.object_id]
    assert len(view.canvas.windows) == 2 and len(view.labels) == 1
    assert set(view.panel.checks) == {win.object_id, editor.object_id, other.object_id}

    # Links with something which is not there are not shown
    view.panel.checks[editor.object_id].set_active(False)
    assert len(view.canvas.windows) == 1 and not view.labels
    view.panel.checks[editor.object_id].set_active(True)
    view.panel.checks[other.object_id].set_active(True)
    assert len(view.canvas.windows) == 3

    view.panel.name_entry.set_text("Editing")
    assert board.name == "Editing"

    # Moving one leaves the others alone
    assert not view.panel.arrange_button.get_visible()
    before = dict(view.canvas.places)
    view.move_window(editor.object_id, 700, 300)
    offset = [a - b for a, b in zip(view.canvas.places[win.object_id], before[win.object_id])]
    assert view.canvas.places[editor.object_id] == (700 + offset[0], 300 + offset[1])
    view.move_window(editor.object_id, -50, 40)
    assert view.canvas.places[editor.object_id] == (0, 40)
    # What is in the window goes with it
    assert view.canvas.bounds[editor.object_id][:2] == (0, 40)
    assert everything.positions == {}

    # It is there the next time, with other object ids
    view.boards.save()
    project.save()
    path = project.filename
    window.project = None
    window.open_project(path, None)
    reopened = window.project
    bench.mode = "links"
    ui = get_ui(reopened)
    reopened.set_selection([reopened.get_object_by_name(ui.ui_id, "win")])
    wait_for(lambda: view.board is not None and len(view.canvas.windows) == 3)
    assert view.board.name == "Editing"
    assert view.canvas.places[reopened.get_object_by_name(ui.ui_id, "editor").object_id] == (0, 40)
    # The project file knows nothing about this
    assert "Editing" not in open(path).read()

    view.panel.arrange_button.emit("clicked")
    assert view.board.positions == {}
    view.panel.remove_button.emit("clicked")
    assert view.board.windows is None and len(view.boards.get_boards(ui.ui_id)) == 1
    bench.mode = "design"


def test_boards_file_is_wrong(project, tmp_path):
    from aakaar.aakaar_boards import AakaarBoards

    boards = AakaarBoards(project, str(tmp_path))
    ui_id = get_ui(project).ui_id
    boards.add(ui_id, [1])
    path = next(tmp_path.glob("*.json"))
    assert len(AakaarBoards(project, str(tmp_path)).get_boards(ui_id)) == 2

    for text in ["", "[]", '{"screens": 3}', '{"screens": {"main.ui": {"boards": [{"name": 1}], "current": 0}}}']:
        path.write_text(text)
        assert len(AakaarBoards(project, str(tmp_path)).get_boards(ui_id)) == 1


# Export


def test_export_ui(project, tmp_path):
    import zipfile

    from gi.repository import Gio

    # What is in it is what is on screen, saved or not
    get_button(project).properties_dict["label"].value = "Not saved"
    (tmp_path / "images").mkdir()
    (tmp_path / "images" / "logo.png").write_bytes(b"png")
    bundle = project.add_gresource("gresources", gresources_filename="app.gresource.xml")
    prefix = project.add_gresource("gresource", parent_id=bundle.gresource_id, gresource_prefix="/app")
    for name in ["main.ui", "images/logo.png"]:
        project.add_gresource("file", parent_id=prefix.gresource_id, file_filename=name)

    path = tmp_path / "out.zip"
    assert window.actions["export_ui"].get_enabled()
    assert window.export_ui(Gio.File.new_for_path(str(path)))

    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        assert names == {f"test/{n}" for n in [
            "main.ui", "style.css", "app.gresource.xml", "images/logo.png", "test.aakaar", "DEPENDENCIES.txt"
        ]}
        assert b"Not saved" in archive.read("test/main.ui")
        assert archive.read("test/images/logo.png") == b"png"
    assert "Not saved" not in (tmp_path / "main.ui").read_text()

    # Nothing from outside of the project
    project.add_gresource("file", parent_id=prefix.gresource_id, file_filename="../../secret")
    with mock.patch.object(window, "present_message_to_user") as message:
        assert window.export_ui(Gio.File.new_for_path(str(path)))
    assert message.call_args.kwargs["details"] == ["../../secret"]
    with zipfile.ZipFile(path) as archive:
        assert set(archive.namelist()) == names

    # It is a project again somewhere else
    (tmp_path / "other").mkdir()
    with mock.patch.object(window.props.application, "activate_action") as activate:
        window.open_zip(str(path), str(tmp_path / "other"))
    assert activate.call_args.args[1].unpack() == (str(tmp_path / "other" / "test" / "test.aakaar"), "")

    path.write_bytes(b"something else")
    window.open_zip(str(path), str(tmp_path / "other"))
    assert "not a zip file" in window.error_dialog.get_body()
    window.error_dialog.force_close()


def test_libraries_and_what_the_app_needs(project):
    from aakaar.aakaar_project_settings import AakaarProjectSettings

    dialog = AakaarProjectSettings(project=project)
    dialog.present(window)
    utils.process_all_pending_gtk_events()
    rows = {row.info.library_id: row for row in utils.find_all(dialog, "AakaarLibraryRow")}
    needs = dialog.needs_label.get_text()
    if project.target_tk == "gtk-4.0":
        assert rows["gtksourceview"].label.get_text() == "GtkSourceView, a code editor"
        assert rows["gtksourceview"].description.get_text().startswith("5.")
        assert needs.startswith("gtk4 >= 4.") and "gtksourceview" not in needs

        rows["gtksourceview"].switch.set_active(True)
        project.add_object(project.get_ui_list()[0].ui_id, "GtkSourceView", "code")
        utils.process_all_pending_gtk_events()
        assert "gtksourceview >= 5.0" in dialog.needs_label.get_text()
    else:
        assert "gtksourceview" not in rows and needs.startswith("gtk3 >= 3.")
    dialog.force_close()
    utils.process_all_pending_gtk_events()


def test_zoom(project):
    for step, expected in [("out", 0.9), ("out", 0.75), ("reset", 1.0), ("in", 1.25)]:
        bench.change_zoom(step)
        assert bench.zoom == expected
        assert window.view.zoom_box.zoom == expected
    assert bench.zoom_reset_button.get_label() == "125 %"

    # Users see the real size
    bench.preview = True
    assert window.view.zoom == 1.0 and not bench.zoom_group.get_visible()
    bench.preview = False
    assert window.view.zoom == 1.25

    bench.zoom = 0.5
    utils.process_all_pending_gtk_events()
    box = window.view.zoom_box
    assert abs(window.view.compositor.get_width() - box.get_width() * 2) <= 1
    for _step in range(20):
        bench.change_zoom("out")
    assert not bench.zoom_out_button.get_sensitive()
    bench.change_zoom("reset")


def test_starter_code_dialog(project):
    dialog = bench.show_starter_code()
    assert "gi.require_version" in dialog.view.text
    dialog.copy_button.emit("clicked")
    dialog.force_close()


def test_lost_work_without_a_name():
    window.project = None
    window.create_project("gtk-4.0", None, None, "blank")
    window.project.add_object(window.project.get_ui_list()[0].ui_id, "GtkWindow", "mine")
    utils.stop_without_saving(window)

    window._on_show_workspace_activate(None, None)
    page = bench.start_page
    assert page.lost_box.get_visible()
    row = page.lost.get_row_at_index(0)
    page.emit("lost-work-selected", row.work)
    assert [obj.name for obj in window.project.get_ui_list()[0]] == ["mine"] and window.project.filename is None
    assert window.actions["save"].get_enabled()

    window.forget_backup()
    window.actions["save"].set_enabled(False)
    window.project = None
    window._on_show_workspace_activate(None, None)
    assert not page.lost_box.get_visible()
