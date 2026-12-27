#!/usr/bin/pytest
#
# Tests of how screens are for others: small windows, large text, other languages and screen readers
#
# SPDX-License-Identifier: LGPL-2.1-only
#
import time

import pytest

from gi.repository import GLib

from aakaar import AakaarProject
from aakaar import aakaar_small_screens as small
from aakaar.aakaar_checks import find_problems, guess_name
from aakaar.aakaar_long_texts import make_longer, make_texts_longer
from aakaar.aakaar_picture import prepare_measurements
from . import utils

app = window = bench = None


def setup_module(module):
    global app, window, bench

    app, window = utils.aakaar_create_app("workbench")
    bench = window.workbench


def teardown_module(module):
    global app, window, bench
    utils.aakaar_destroy_app(app, window)
    app = window = bench = None


def process(seconds=0.05):
    loop = GLib.MainLoop()
    GLib.timeout_add(int(seconds * 1000), loop.quit)
    loop.run()


def wait_for(condition, seconds=15):
    end = time.monotonic() + seconds
    while not condition() and time.monotonic() < end:
        process(0.05)
    assert condition()


def create(tmp_path, target_tk="gtk-4.0", window_type="GtkWindow", libadwaita=True):
    project = AakaarProject(target_tk=target_tk, filename=str(tmp_path / "app.aakaar"))
    if target_tk == "gtk-4.0" and libadwaita:
        project.library_info["libadwaita"].enabled = True
    ui = project.add_ui("app.ui")
    win = project.add_object(ui.ui_id, window_type, "win")
    box = project.add_object(ui.ui_id, "GtkBox", None, win.object_id)
    for type_id, name, label in [("GtkLabel", "text", "Text"), ("GtkButton", None, "Save")]:
        obj = project.add_object(ui.ui_id, type_id, name, box.object_id)
        obj.properties_dict["label"].value = label
        obj.properties_dict["label"].translatable = True
    for name, value in [("default-width", "600"), ("default-height", "300")]:
        win.properties_dict[name].value = value
    return project, box, box.get_item(0), box.get_item(1)


@pytest.fixture
def shown(tmp_path):
    created = create(tmp_path)
    window.project = created[0]
    window.stack.set_visible_child_name("workspace")
    process()
    yield created
    bench.screen_button.reset()
    window.project = None
    utils.process_all_pending_gtk_events()


# Small screens


@pytest.mark.parametrize("window_type", ["GtkWindow", "AdwWindow", "AdwDialog"])
def test_rules(tmp_path, window_type):
    if window_type == "AdwDialog":
        project = AakaarProject(target_tk="gtk-4.0", filename=str(tmp_path / "app.aakaar"))
        project.library_info["libadwaita"].enabled = True
        ui = project.add_ui("app.ui")
        win = project.add_object(ui.ui_id, "AdwDialog", "win")
        box = project.add_object(ui.ui_id, "GtkBox", None, win.object_id)
        text = project.add_object(ui.ui_id, "GtkLabel", "text", box.object_id)
        button = project.add_object(ui.ui_id, "GtkButton", None, box.object_id)
    else:
        project, box, text, button = create(tmp_path, window_type=window_type)
    before, index = project.db.tostring(1), project.history_index

    assert small.get_missing(text) is None and small.get_change(text) is None
    assert small.get_changes(box) == ["below", "hide"] and small.get_changes(text) == ["hide"]

    assert small.set_change(text, "hide") and not small.set_change(text, "hide")
    xml = project.db.tostring(1)
    assert '<setter object="text" property="visible">False</setter>' in xml and "max-width: 500sp" in xml
    assert small.get_change(text) == "hide" and small.get_change(box) is None
    # One step, with everything it needs
    project.undo()
    assert project.db.tostring(1) == before and project.history_index == index
    project.redo()

    text = project.get_object_by_name(1, "text")
    box, button = text.parent, text.parent.get_item(1)
    # Without a name in code there could not be a rule
    small.set_change(box, "below")
    small.set_change(button, "hide")
    assert box.name == "box1" and button.name == "button1"
    assert small.get_change(box) == "below" and small.get_change(button) == "hide"
    assert project.db.tostring(1).count("<condition>") == 1
    # One width for the window
    assert small.set_width(box, 640) and small.get_width(text) == 640 and small.get_change(text) == "hide"

    # They follow another name
    text.name = "greeting"
    assert 'object="greeting"' in project.db.tostring(1) and 'object="text"' not in project.db.tostring(1)
    project.undo()
    assert text.name == "text" and small.get_change(text) == "hide"

    # And what is not there anymore has none
    project.remove_object(button)
    assert "button1" not in project.db.tostring(1)
    project.undo()
    assert 'object="button1"' in project.db.tostring(1)

    # The last one takes the rule with it
    for name in ["text", "box1", "button1"]:
        small.set_change(project.get_object_by_name(1, name), None)
    assert "AdwBreakpoint\"" not in project.db.tostring(1)


def test_rules_of_somebody_else(tmp_path):
    project, box, text, button = create(tmp_path, window_type="AdwWindow")
    rule = project.add_object(1, "AdwBreakpoint", None, box.parent.object_id)
    # This one is about something else
    rule.custom_fragment = '<condition>min-aspect-ratio: 4/3</condition><setter object="text" property="visible">0</setter>'
    assert small.get_change(text) is None
    small.set_change(text, "hide")
    assert project.db.tostring(1).count("<condition>") == 2 and "min-aspect-ratio" in project.db.tostring(1)
    # Not XML
    rule.custom_fragment = "<condition>"
    assert small.get_change(text) == "hide"
    text.name = "other"
    assert small.get_change(text) == "hide"


def test_where_rules_are_possible(tmp_path):
    _project, _box, text, _button = create(tmp_path, target_tk="gtk+-3.0")
    assert small.get_missing(text) == "gtk4"
    (tmp_path / "two").mkdir()
    project, _box, text, _button = create(tmp_path / "two", libadwaita=False)
    assert small.get_missing(text) == "libadwaita"
    project.library_info["libadwaita"].enabled = True
    assert small.get_missing(text) is None
    alone = project.add_ui("alone.ui")
    box = project.add_object(alone.ui_id, "GtkBox")
    label = project.add_object(alone.ui_id, "GtkLabel", None, box.object_id)
    assert small.get_missing(label) == "window"


def test_small_screens_on_the_page(shown):
    project, box, text, button = shown
    project.set_selection([box])
    editor = bench.design_editor.small_screen_editor
    assert not editor.width_field.get_visible() and editor.changes == [None, "below", "hide"]
    editor.dropdown.set_selected(1)
    # The window got something around its content, but it is still about the same element
    assert project.get_selection() == [box]
    editor = bench.design_editor.small_screen_editor
    assert small.get_change(box) == "below" and editor.width_field.get_visible() and editor.get_expanded()
    editor.width.set_value(700)
    process(0.6)
    assert small.get_width(box) == 700
    project.undo()
    assert editor.width.get_value() == 500
    project.undo()
    assert project.get_selection() == [box]
    assert bench.design_editor.small_screen_editor.dropdown.get_selected() == 0


# Other screens


def get_windows():
    pictures = []
    handler = window.view.connect("picture", lambda view, ui_id, windows: pictures.append(windows))
    window.view.request_picture()
    wait_for(lambda: pictures)
    window.view.disconnect(handler)
    assert pictures[-1], "The canvas has no window to draw"
    return pictures[-1][0]


def test_try_other_screens(shown):
    project, box, text, button = shown
    small.set_change(text, "hide")
    text = project.get_object_by_name(1, "text")
    project.set_selection([text])
    first = get_windows()
    assert abs(first["width"] - 600) <= 2 and str(text.object_id) in first["objects"]

    screen = bench.screen_button
    zoom = bench.zoom
    screen.buttons["phone"].set_active(True)
    assert window.view.screen_size == "360x720" and screen.get_label() == "Phone" and bench.zoom < 1
    wait_for(lambda: abs((phone := get_windows())["width"] - 360) <= 2 and str(text.object_id) not in phone["objects"])
    # The design is as before, and so is the canvas afterwards
    assert text.properties_dict["visible"].value != "False"
    screen.screen = "own"
    assert bench.zoom == zoom
    wait_for(lambda: abs((own := get_windows())["width"] - 600) <= 2 and str(text.object_id) in own["objects"])

    # Something is too wide for it
    button = project.get_object_by_name(1, "text").parent.get_item(1)
    button.properties_dict["width-request"].value = "450"
    small.set_change(text, None)
    screen.screen = "phone"
    wait_for(bench.screen_note.get_visible)
    assert "360" in bench.screen_note.get_label()
    screen.reset()
    assert not bench.screen_note.get_visible() and screen.get_label() == "Screen"


def test_for_other_people(shown):
    project, box, text, button = shown
    screen = bench.screen_button

    def get_size(obj):
        return get_windows()["objects"][str(obj.object_id)]

    project.set_selection([text])
    normal, normal_button = get_size(text), get_size(button)
    screen.large_text = True
    wait_for(lambda: get_size(text)[2] > normal[2] * 1.3)
    screen.large_text = False
    wait_for(lambda: abs(get_size(text)[2] - normal[2]) <= 1)

    screen.long_texts = True
    wait_for(lambda: get_size(text)[2] > normal[2] * 1.5)
    # Also what is written now
    button.properties_dict["label"].value = "Continue"
    wait_for(lambda: get_size(button)[2] > normal_button[2] * 1.8)
    assert button.properties_dict["label"].value == "Continue" and "continue" not in project.db.tostring(1)
    screen.long_texts = False

    # The first one is on the other side
    assert get_size(text)[0] < get_size(button)[0]
    screen.right_to_left = True
    wait_for(lambda: get_size(text)[0] > get_size(button)[0])
    screen.reset()
    wait_for(lambda: get_size(text)[0] < get_size(button)[0])


def test_long_texts():
    assert make_longer("Save") == "Save save"
    assert make_longer("_Open a file").startswith("_Open a file open") and make_longer("  ") == "  "
    long = "This is a whole sentence which explains something to people in many words"
    assert len(long) * 1.2 < len(make_longer(long)) < len(long) * 1.5
    # Tags stay in pairs
    assert make_longer("<b>Bold</b> &amp; more") == "<b>Bold</b> &amp; more bold more"

    xml = make_texts_longer(
        '<?xml version="1.0" encoding="UTF-8"?><interface><object class="GtkLabel"><property name="label" translatable="yes">'
        'Größe</property><property name="name">Name</property></object></interface>'
    )
    assert "Größe größe" in xml and ">Name<" in xml


# Checks


@pytest.mark.parametrize("target_tk", ["gtk-4.0", "gtk+-3.0"])
def test_check_names(tmp_path, target_tk):
    project, box, text, button = create(tmp_path, target_tk=target_tk)
    ui = box.ui
    assert find_problems(ui) == []

    def add(type_id, parent=box, **properties):
        obj = project.add_object(1, type_id, None, parent.object_id)
        for name, value in properties.items():
            obj.properties_dict[name.replace("_", "-")].value = value
        return obj

    icon = add("GtkButton")
    add("GtkImage", icon, icon_name="document-save-symbolic")
    row = add("GtkBox")
    label = add("GtkLabel", row, label="Your name")
    entry = add("GtkEntry", row)
    switch = add("GtkSwitch", row)
    named = add("GtkSwitch", row, tooltip_text="Wi-Fi")
    add("GtkEntry", row, placeholder_text="Search")

    problems = {problem.object: problem for problem in find_problems(ui)}
    assert set(problems) == {icon, entry, switch} and named not in problems
    # A name which is only for screen readers is one too
    name = "aakaar-a11y-property-label" if target_tk == "gtk-4.0" else "aakaar-a11y-property-name"
    switch.properties_dict[name].value = "Bluetooth"
    assert switch not in [problem.object for problem in find_problems(ui)]
    switch.properties_dict[name].value = None
    assert problems[switch].fix is None and "Save" in problems[icon].fix_title and "Your name" in problems[entry].fix_title
    index = project.history_index
    problems[icon].fix()
    problems[entry].fix()
    assert icon.properties_dict["tooltip-text"].value == "Save"
    assert label.properties_dict["mnemonic-widget"].value == str(entry.object_id)
    assert [problem.object for problem in find_problems(ui)] == [switch]
    project.undo()
    project.undo()
    assert project.history_index == index


def test_guess_names():
    assert guess_name("document-save-symbolic") == "Save" and guess_name("list-add-symbolic") == "Add"
    assert guess_name("media-playback-start") == "Start" and guess_name("go-next-symbolic-rtl") == "Next"
    assert guess_name(None) is None and guess_name("starred-symbolic") == "Starred"


@pytest.mark.parametrize("target_tk", ["gtk-4.0", "gtk+-3.0"])
@pytest.mark.parametrize("libadwaita", [True, False])
def test_check_what_is_drawn(tmp_path, target_tk, libadwaita):
    if target_tk == "gtk+-3.0" and libadwaita:
        pytest.skip("libadwaita is for GTK 4")
    project, box, text, button = create(tmp_path, target_tk=target_tk, libadwaita=libadwaita)
    if target_tk == "gtk+-3.0":
        for obj in [box, text, button]:
            obj.properties_dict["visible"].value = "True"
    ui = box.ui

    def check():
        return find_problems(ui, [(scheme, prepare_measurements(project, ui, scheme)()) for scheme in ["light", "dark"]])

    # What GTK does by itself is good enough
    from aakaar.aakaar_look import add_style_class
    add_style_class(button, "suggested-action")
    for type_id in ["GtkCheckButton", "GtkSwitch", "GtkEntry"]:
        obj = project.add_object(1, type_id, None, box.object_id)
        obj.properties_dict["tooltip-text"].value = "Name"
        if target_tk == "gtk+-3.0":
            obj.properties_dict["visible"].value = "True"
    assert [(p.kind, p.object.type_id, p.detail) for p in check()] == []

    css = project.add_css()
    css.css = (
        "label { color: #999999; } window { background: #aaaaaa; } button { min-height: 4px; min-width: 4px; padding: 0; }"
    )
    button.properties_dict["label"].value = "x"
    button.properties_dict["valign"].value = "center"
    problems = check()
    kinds = {(problem.kind, problem.object.object_id) for problem in problems}
    assert ("contrast", text.object_id) in kinds and ("size", button.object_id) in kinds
    size = next(problem for problem in problems if problem.kind == "size" and problem.object is button)
    size.fix()
    assert ("size", button.object_id) not in {(p.kind, p.object.object_id) for p in check()}


def test_same_answer_for_the_same_look(shown):
    """Whatever the letters are, and however wide the text is"""
    project, box, text, button = shown
    ui = box.ui
    labels = []
    for value in ["i", "Il", "W", "Late", "The quick brown fox jumps over the lazy dog", "...", "x"]:
        label = project.add_object(1, "GtkLabel", None, box.object_id)
        label.properties_dict["label"].value = value
        labels.append(label)
    css = project.add_css()

    def get_bad(color):
        css.css = f"label {{ color: {color}; }} window {{ background: #ffffff; }}"
        drawings = [("light", prepare_measurements(project, ui, "light")())]
        problems = find_problems(ui, drawings)
        return {p.object.object_id: p.detail for p in problems if p.kind == "contrast" and p.object in labels}

    # 4.5 is enough
    assert get_bad("#707070") == {}
    bad = get_bad("#949494")
    assert len(bad) == len(labels) and len(set(bad.values())) == 1 and "contrast is 3." in bad[labels[0].object_id]

    # Another color of only one of them is still seen
    labels[2].properties_dict["use-markup"].value = "True"
    labels[2].properties_dict["label"].value = '<span color="#bbbbbb">Pale</span>'
    assert list(get_bad("#606060")) == [labels[2].object_id]


def test_checks_dialog(shown):
    project, box, text, button = shown
    icon = project.add_object(1, "GtkButton", None, box.object_id)
    icon.properties_dict["icon-name"].value = "list-add-symbolic"
    project.set_selection([box])
    bench.check_screen()
    dialog = bench.checks_dialog
    wait_for(lambda: dialog.problems is not None)
    assert [problem.object for problem in dialog.problems] == [icon] and dialog.stack.get_visible_child_name() == "list"
    dialog.rows[0].fix_button.emit("clicked")
    assert icon.properties_dict["tooltip-text"].value == "Add"
    dialog.rows[0].show_button.emit("clicked")
    assert project.get_selection() == [icon]
    process(0.4)

    bench.check_screen()
    wait_for(lambda: bench.checks_dialog.problems is not None)
    assert bench.checks_dialog.stack.get_visible_child_name() == "nothing"
    bench.checks_dialog.force_close()
