# SPDX-FileCopyrightText: Aakaar developers
# SPDX-License-Identifier: LGPL-2.1-only
"""Pictures of dialogs and in any size, answers, breakpoints and large projects for agents"""
import base64
import json
import re

import pytest

from aakaar.aakaar_mcp_tools import AakaarAgentSession, ToolError
from gi.repository import GdkPixbuf

from . import utils


def start(tmp_path, target="gtk4"):
    session = AakaarAgentSession(str(tmp_path))
    session.call("project_create", {"path": "app.aakaar", "target": target})
    session.call("ui_add", {"filename": "main.ui"})
    return session


@pytest.fixture
def session(tmp_path):
    return start(tmp_path)


def get_picture(session, **arguments):
    text, image = session.call("screen_picture", arguments).parts[:2]
    loader = GdkPixbuf.PixbufLoader()
    loader.write(base64.b64decode(image["data"]))
    loader.close()
    pixbuf = loader.get_pixbuf()
    size = tuple(map(int, re.search(r"(\d+) × (\d+) pixels", text["text"]).groups()))
    assert size == (pixbuf.get_width(), pixbuf.get_height())
    return size, pixbuf, text["text"]


def count_color(pixbuf, color):
    data, step = pixbuf.get_pixels(), pixbuf.get_n_channels()
    rows = range(0, pixbuf.get_rowstride() * pixbuf.get_height(), pixbuf.get_rowstride())
    return sum(tuple(data[row + x * step:row + x * step + 3]) == color for row in rows for x in range(pixbuf.get_width()))


ANSWERS = [{"id": "no", "label": "Cancel"}, {"id": "yes", "label": "Save", "appearance": "suggested", "enabled": True}]


@pytest.mark.parametrize("kind", ["AdwAlertDialog", "AdwMessageDialog"])
def test_question(session, kind):
    session.call("object_add", {"type": kind, "name": "ask", "properties": {"heading": "Save changes?"}})
    (width, height), before, _text = get_picture(session)
    assert width >= 250 and height >= 60

    assert "answers_set" in session.call("type_info", {"type": kind})["note"]
    assert session.call("answers_set", {"object": "ask", "answers": ANSWERS})["answers"] == ANSWERS
    code = session.call("export_ui", {})["xml"]
    assert '<response id="no" translatable="yes">Cancel</response>' in code
    assert re.search(r'<response (?=[^>]*id="yes")(?=[^>]*appearance="suggested")[^>]*>Save</response>', code)
    size, after, _text = get_picture(session)
    assert size[1] > height
    # The main button of the system is blue
    blue = (0x35, 0x84, 0xe4)
    assert count_color(before, blue) == 0 and count_color(after, blue) > 500

    # They are replaced, and it is one step
    session.call("answers_set", {"object": "ask", "answers": [{"id": "ok", "label": "Fine"}], "translatable": False})
    code = session.call("export_ui", {})["xml"]
    assert '<response id="ok">Fine</response>' in code and "Cancel" not in code
    session.call("undo", {})
    assert "Cancel" in session.call("export_ui", {})["xml"]

    for answers, message in [
        ([{"id": "a", "label": "A"}, {"id": "a", "label": "B"}], "id of its own"), ([{"id": "a"}], "needs label"),
        ([{"id": "a", "label": "A", "appearance": "red"}], "accepts default"),
        ([{"id": "a", "label": "A", "x": 1}], "Unknown"),
        ("yes", "array"), (["yes"], "object with"),
    ]:
        with pytest.raises(ToolError, match=message):
            session.call("answers_set", {"object": "ask", "answers": answers})
    assert "Cancel" in session.call("export_ui", {})["xml"]
    session.call("object_add", {"type": "GtkLabel", "name": "words"})
    with pytest.raises(ToolError, match="no answers"):
        session.call("answers_set", {"object": "words", "answers": ANSWERS})


@pytest.mark.parametrize("kind", ["AdwDialog", "AdwPreferencesDialog", "AdwAboutDialog"])
def test_picture_of_a_dialog(session, kind):
    session.call("object_add", {"type": kind, "name": "dialog", "properties": {"content-width": 420, "content-height": 300}})
    if kind == "AdwDialog":
        with pytest.raises(ToolError, match="nothing in"):
            session.call("screen_picture", {})
        session.call("object_add", {"type": "GtkButton", "name": "go", "parent": "dialog", "properties": {"label": "Go"}})
    assert get_picture(session)[0] == (420, 300)
    # In a narrow window it is at the bottom and as wide as there is room
    width, height = get_picture(session, width=360, height=640)[0]
    assert 340 <= width <= 360 and height >= 300
    assert get_picture(session, dark=True)[0] == (420, 300)


def test_question_is_checked_and_read(session, tmp_path):
    (tmp_path / "ask.ui").write_text("""<interface>
  <requires lib="libadwaita" version="1.5"/>
  <object class="AdwAlertDialog" id="ask">
    <property name="heading" translatable="yes">Leave?</property>
    <property name="extra-child"><object class="GtkEntry" id="reason"/></property>
    <!-- Custom object fragments -->
    <responses>
      <response id="stay" translatable="yes">_Stay</response>
      <response id="go" appearance="destructive" enabled="false">_Leave</response>
    </responses>
  </object>
</interface>""")
    assert session.call("import_ui", {"path": "ask.ui"})["warnings"] == []
    data = session.call("object_info", {"ui": "ask.ui", "object": "ask"})["data"][0]
    assert [child["value"] for child in data["children"]] == ["_Stay", "_Leave"]
    code = session.call("export_ui", {"ui": "ask.ui"})["xml"]
    assert 'name="heading" translatable="yes"' in code and "fragments" not in code
    assert '<response id="go" appearance="destructive" enabled="false">_Leave</response>' in code
    # What is in a dialog is looked at, too
    problems = session.call("check_screen", {"ui": "ask.ui"})["problems"]
    assert "reason" in [problem["name"] for problem in problems]


def test_answer_added_by_the_user(session):
    session.call("object_add", {"type": "AdwAlertDialog", "name": "ask"})
    from aakaar.aakaar_object_data_editor import AakaarObjectDataEditor

    ask = session.project.get_object_by_name(1, "ask")
    editor = AakaarObjectDataEditor(object=ask, info=ask.info.get_data_info("responses"))
    for _i in range(2):
        editor.add_only_child.emit("clicked")
    utils.process_all_pending_gtk_events()
    answers = ask.data[0].children
    assert [answer.get_arg("id") for answer in answers] == ["answer1", "answer2"]
    get_picture(session)
    # One without is not drawn, GTK would refuse the whole screen
    answers[0].set_arg("id", None)
    get_picture(session)


WINDOW = {"type": "AdwWindow", "name": "win", "properties": {"default-width": 700, "default-height": 300}, "children": [
    {"type": "GtkBox", "name": "box", "property": "content", "children": [
        {"type": "GtkLabel", "name": "one", "properties": {"label": "One", "hexpand": True}},
        {"type": "GtkLabel", "name": "two", "properties": {"label": "Two", "hexpand": True}},
    ]},
]}
RED = {"filename": "style.css", "is_global": True, "content": "box.vertical { background: #ff0000; }"}


def test_breakpoint(session):
    session.call("object_add", WINDOW)
    session.call("css_add", RED)
    below = {"object": "win", "condition": "max-width: 500sp", "setters": [
        {"object": "box", "property": "orientation", "value": "vertical"},
        {"object": "two", "property": "visible", "value": False},
    ]}
    rule = session.call("breakpoint_set", below)
    assert rule["type"] == "AdwBreakpoint" and rule["condition"] == "max-width: 500sp" and len(rule["setters"]) == 2
    code = session.call("export_ui", {})["xml"]
    assert "<condition>max-width: 500sp</condition>" in code
    assert '<setter object="box" property="orientation">vertical</setter>' in code

    # The picture is what the user would see
    size, wide, _text = get_picture(session)
    assert size == (700, 300) and count_color(wide, (255, 0, 0)) == 0
    size, narrow, _text = get_picture(session, width=360)
    assert size == (360, 300) and count_color(narrow, (255, 0, 0)) > 10000

    # The same one changes, and the design page knows it
    changed = session.call("breakpoint_set", {
        **below, "object": rule["object_id"], "condition": "max-width: 600px and max-height: 400px", "setters": []
    })
    assert changed["object_id"] == rule["object_id"] and changed["setters"] == []
    assert session.call("object_info", {"object": rule["object_id"]})["condition"].endswith("400px")
    session.call("object_remove", {"object": rule["object_id"]})
    assert "AdwBreakpoint" not in session.call("export_ui", {})["xml"]

    for arguments, message in [
        ({"condition": "narrow"}, "not a condition"), ({"condition": ""}, "not a condition"),
        ({"object": "box"}, "window or dialog"),
        ({"setters": [{"object": "box", "property": "nothing", "value": 1}]}, "no property"),
        ({"setters": [{"object": "box", "property": "visible", "value": "maybe"}]}, "true or false"),
        ({"setters": [{"object": "box", "property": "visible"}]}, "needs value"),
    ]:
        with pytest.raises(ToolError, match=message):
            session.call("breakpoint_set", {**below, **arguments})
    assert "AdwBreakpoint" not in session.call("export_ui", {})["xml"]


def test_breakpoint_in_a_dialog_and_a_gtk_window(session):
    for name, kind in [("dialog", "AdwDialog"), ("window", "GtkWindow")]:
        session.call("object_add", {"type": kind, "name": name, "children": [{"type": "GtkBox", "name": f"{name}-box"}]})
        session.call("breakpoint_set", {"object": name, "condition": "max-width: 400sp", "setters": [
            {"object": f"{name}-box", "property": "spacing", "value": 6}]})
    code = session.call("export_ui", {})["xml"]
    assert code.count("<object class=\"AdwBreakpoint\"") == 2 and code.count("AdwBreakpointBin") == 1
    assert len(session.call("screen_picture", {"width": 360}).parts) >= 4

    session.call("object_add", {"type": "GtkWindow", "name": "empty"})
    with pytest.raises(ToolError, match="something in it"):
        session.call("breakpoint_set", {"object": "empty", "condition": "max-width: 400sp", "setters": []})


def test_breakpoint_needs_gtk4(tmp_path):
    session = start(tmp_path, "gtk3")
    session.call("object_add", {"type": "GtkWindow", "name": "win"})
    with pytest.raises(ToolError, match="GTK 4"):
        session.call("breakpoint_set", {"object": "win", "condition": "max-width: 400sp", "setters": []})


@pytest.mark.parametrize("target", ["gtk4", "gtk3"])
def test_picture_of_what_scrolls(tmp_path, target):
    session = start(tmp_path, target)
    show = {"visible": True} if target == "gtk3" else {}
    session.call("object_add", {"type": "GtkScrolledWindow", "name": "scroll", "properties": show})
    session.call("object_add", {"type": "GtkBox", "name": "box", "parent": "scroll",
                                "properties": {"orientation": "vertical", **show}})
    (width, height), _pixbuf, _text = get_picture(session)
    assert (width, height) == (320, 240)

    session.call("object_add", {"type": "GtkLabel", "name": "line", "parent": "box",
                                "properties": {"label": "A line of text", "width-request": 500, **show}})
    session.call("object_duplicate", {"object": "line", "count": 49})
    (width, height), _pixbuf, _text = get_picture(session)
    assert 500 <= width <= 800 and height == 600
    assert get_picture(session, width=900, height=300)[0] == (900, 300)


def test_size_of_a_picture(session):
    session.call("object_add", {**WINDOW, "properties": {**WINDOW["properties"], "width-request": 400}})
    size, _pixbuf, text = get_picture(session, width=300)
    assert size[0] == 400 and "can not be smaller" in text
    assert "can not be smaller" not in get_picture(session, width=500)[2]
    for value in [0, 99, 5000, True, "wide"]:
        with pytest.raises(ToolError, match="width must be between"):
            session.call("screen_picture", {"width": value})


def test_names_for_screen_readers(session):
    label = {"aakaar-a11y-property-label": "Search"}
    session.call("object_add", {"type": "GtkEntry", "name": "field", "properties": {**label, "max-length": 5}})
    session.call("object_add", {"type": "GtkBox", "name": "box", "children": [
        {"type": "GtkEntry", "name": "other", "properties": label}]})
    code = session.call("export_ui", {})["xml"]
    assert code.count('<property name="label">Search</property>') == 2
    assert session.call("check_screen", {})["problems"] == []

    info = session.call("type_info", {"type": "GtkEntry"})
    assert "aakaar-a11y-property-label" in info["for_screen_readers"]
    assert not [name for name in info["properties"] if "a11y" in name]
    found = session.call("type_info", {"type": "GtkEntry", "query": "a11y-property-label"})["properties"]
    assert "aakaar-a11y-property-label" in found
    assert "for_screen_readers" not in session.call("type_info", {"type": "GtkStringList"})
    with pytest.raises(ToolError, match="no property"):
        session.call("object_add", {"type": "GtkEntry", "properties": {"aakaar-a11y-property-nothing": "x"}})


def test_read_a_file_again(session, tmp_path):
    session.call("object_add", {"type": "GtkWindow", "name": "win", "children": [{"type": "GtkButton", "name": "go"}]})
    session.call("object_add", {"type": "GtkWindow", "name": "other"})
    session.call("link_add", {"source": "go", "target": "other"})
    session.call("ui_add", {"filename": "second.ui"})
    session.call("project_save", {})

    session.call("object_add", {"type": "GtkLabel", "name": "unsaved", "ui": "second.ui"})
    path = tmp_path / "main.ui"
    path.write_text(path.read_text().replace('id="win">', 'id="win">\n    <property name="title">By hand</property>'))
    with pytest.raises(ToolError, match="use reload"):
        session.call("import_ui", {"path": "main.ui"})
    assert session.call("import_ui", {"path": "main.ui", "reload": True}) == {"ui": "main.ui", "elements": 3}
    assert session.call("object_info", {"ui": "main.ui", "object": "win"})["properties"]["title"] == "By hand"
    # Nothing else is lost, and saving is not refused
    assert session.call("object_info", {"ui": "second.ui", "object": "unsaved"})["name"] == "unsaved"
    assert len(session.call("project_tree", {"ui": "main.ui"})["links"]) == 1
    session.call("project_save", {})
    assert "By hand" in path.read_text() and "unsaved" in (tmp_path / "second.ui").read_text()

    before = session.call("export_ui", {"ui": "main.ui"})["xml"]
    path.write_text("<interface><object")
    with pytest.raises(ToolError, match="Could not"):
        session.call("import_ui", {"path": "main.ui", "reload": True})
    path.write_text('<interface><object class="GtkBox" id="a"/><object class="GtkBox" id="a"/></interface>')
    with pytest.raises(ToolError, match="Could not"):
        session.call("import_ui", {"path": "main.ui", "reload": True})
    assert session.call("export_ui", {"ui": "main.ui"})["xml"] == before


def test_overview_of_a_large_project(session):
    session.call("object_add", {"type": "GtkWindow", "name": "win", "children": [{"type": "GtkBox", "name": "box"}]})
    session.call("ui_add", {"filename": "second.ui"})
    small = session.call("project_tree", {})
    assert small["uis"][0]["objects"][0]["children"][0]["name"] == "box" and "more" not in small

    lines = [{"type": "GtkLabel", "name": f"line{i}"} for i in range(200)]
    session.call("object_add", {"type": "GtkBox", "name": "lines", "parent": "box", "ui": "main.ui", "children": lines})
    session.call("project_save", {})
    for large in [session.call("project_tree", {}), session.call("project_open", {"path": "app.aakaar"})]:
        assert len(json.dumps(large)) < 1500 and "project_tree" in large["more"]
        main = large["uis"][0]
        assert main["elements"] == 203 and [obj["name"] for obj in main["at_the_top"]] == ["win"] and "objects" not in main
    assert "line199" in json.dumps(session.call("project_tree", {"ui": "main.ui"}))
    with pytest.raises(ToolError, match="not found"):
        session.call("project_tree", {"ui": "nothing.ui"})


def test_element_of_a_library_which_is_off(session, tmp_path):
    session.call("object_add", {"type": "GtkWindow", "name": "win"})
    found = session.call("type_list", {"query": "sourceview"})
    assert found == {"types": [], "in_other_libraries": {"gtksourceview": ["GtkSourceView"]}}
    info = session.call("type_info", {"type": "GtkSourceView"})
    assert "show-line-numbers" in info["properties"] and "GtkTextView" in info["parents"]
    assert "GtkTextView" in info["inherited_properties"]
    libraries = session.project.library_info
    assert not libraries["gtksourceview"].enabled

    # What can not be added needs no library
    for arguments in [{"properties": {"nothing": 1}}, {"parent": "nobody"}, {"children": [{"type": "GtkWindow"}]}]:
        with pytest.raises(ToolError):
            session.call("object_add", {"type": "GtkSourceView", "parent": "win", **arguments})
        assert not libraries["gtksourceview"].enabled and libraries["libadwaita"].enabled

    added = session.call("object_add", {"type": "GtkScrolledWindow", "parent": "win", "children": [
        {"type": "GtkSourceView", "name": "editor", "properties": {"show-line-numbers": True}}]})
    assert "gtksourceview" in added["new_library"]
    assert session.call("type_list", {"query": "sourceview"}) == {"types": ["GtkSourceView"]}
    get_picture(session)
    session.call("project_save", {})
    assert '<requires lib="gtksourceview" version="5.' in (tmp_path / "main.ui").read_text()
    session.call("project_open", {"path": "app.aakaar"})
    assert "new_library" not in session.call("object_add", {"type": "GtkSourceView", "name": "second"})


def test_two_looks_do_not_mix(session):
    if "libadapta" not in session.project.library_info:
        pytest.skip("Needs libadapta")
    session.call("object_add", {"type": "AdwWindow", "name": "win"})
    with pytest.raises(ToolError, match="can not be in one project"):
        session.call("object_add", {"type": "AdapWindow", "name": "other"})
    libraries = session.project.library_info
    assert libraries["libadwaita"].enabled and not libraries["libadapta"].enabled


def test_many_properties_at_once(session):
    session.call("object_add", {"type": "GtkBox", "name": "box", "children": [
        {"type": "GtkLabel", "name": name, "properties": {"label": name}} for name in ["one", "two", "three"]]})
    hide = [{"object": name, "property": "visible", "value": False} for name in ["one", "two"]]
    name = {"object": "three", "property": "aakaar-a11y-property-label", "value": "Third"}
    text = {"object": "three", "property": "label", "value": "3", "translatable": True}
    assert session.call("property_set", {"changes": [*hide, name, text]}) == {"changed": 4}
    after = session.call("export_ui", {})["xml"]
    assert after.count('<property name="visible">False</property>') == 2 and ">Third<" in after
    assert '<property name="label" translatable="yes">3</property>' in after

    # One step, and nothing at all if one is wrong
    session.call("undo", {})
    assert "False" not in (before := session.call("export_ui", {})["xml"]) and "Third" not in before
    for wrong, message in [
        ({"object": "two", "property": "visible", "value": "maybe"}, "visible of two: .*true or false"),
        ({"object": "nobody", "property": "visible", "value": True}, "of nobody"),
        ({"object": "two", "property": "visible"}, "needs value"), ({**text, "more": 1}, "Unknown"),
    ]:
        with pytest.raises(ToolError, match=message):
            session.call("property_set", {"changes": [*hide, wrong]})
        assert session.call("export_ui", {})["xml"] == before
    for arguments, message in [
        ({"changes": hide, "object": "one"}, "changes alone"), ({"changes": []}, "empty"),
        ({"object": "one", "property": "visible"}, "Missing arguments: value"), ({}, "Missing arguments: object, property"),
    ]:
        with pytest.raises(ToolError, match=message):
            session.call("property_set", arguments)

    from aakaar import aakaar_mcp_state as state
    from aakaar.app.aakaar_agent_common import describe
    assert "2" in describe(state.summarize("property_set", {"changes": hide}))


def test_message_says_which_element_is_wrong(session):
    def add(*rows):
        session.call("object_add", {"type": "AdwPreferencesGroup", "name": "group", "children": [
            {"type": "AdwActionRow", "name": "fine"}, *rows]})

    with pytest.raises(ToolError) as error:
        add({"type": "AdwActionRow", "properties": {"activatable-widget": ""}})
    message = str(error.value)
    assert message.startswith("AdwActionRow, number 2 in group: ") and "activatable-widget" in message
    with pytest.raises(ToolError, match="^bad in row: .*no property 'x'"):
        add({"type": "AdwActionRow", "name": "row", "children": [{"type": "GtkLabel", "name": "bad", "properties": {"x": 1}}]})
    assert "group" not in session.call("export_ui", {})["xml"]
    with pytest.raises(ToolError, match="^The property child .*not found"):
        session.call("object_add", {"type": "GtkFrame", "properties": {"child": "nobody"}})


def test_texts_which_are_pale_on_purpose(session):
    """It does not matter how they got the style, and the check says that there are some"""
    session.call("object_add", {"type": "GtkWindow", "name": "win", "children": [{"type": "GtkBox", "name": "box", "children": [
        {"type": "GtkLabel", "name": "one", "properties": {"label": "Late", "css-classes": "dim-label"}},
        {"type": "GtkLabel", "name": "two", "properties": {"label": "Late"}},
        {"type": "GtkMenuButton", "name": "more", "properties": {"label": "More"}},
    ]}]})
    assert session.call("check_screen", {})["about_contrast"][0].startswith("1 text has the style dimmed")
    style = session.call("data_add", {"object": "two", "key": "style"})["data"]
    session.call("data_add", {"object": "two", "key": "class", "parent": style, "args": {"name": "dim-label"}})
    session.call("object_add", {"type": "GtkPopover", "name": "menu", "parent": "more", "children": [
        {"type": "GtkLabel", "name": "inside", "properties": {"label": "Closed"}}]})
    result = session.call("check_screen", {})
    assert [p for p in result["problems"] if p["type"] == "GtkLabel"] == []
    pale, hidden = result["about_contrast"]
    assert pale.startswith("2 texts have the style dimmed") and hidden.startswith("1 text can not be seen")


@pytest.mark.parametrize("target", ["gtk4", "gtk3"])
def test_texts_which_are_shown_under_the_pointer(tmp_path, target):
    """What has an opacity of 0 has no contrast, and hides no real problem in the list"""
    session = start(tmp_path, target)
    session.call("object_add", {"type": "GtkWindow", "name": "win", "children": [{"type": "GtkBox", "name": "box", "children": [
        {"type": "GtkLabel", "name": "words", "properties": {"label": "Details"}},
        {"type": "GtkLabel", "name": "pale", "properties": {"label": "Ready"}},
        {"type": "GtkLabel", "name": "same", "properties": {"label": "Lost"}},
        {"type": "GtkBox", "name": "row", "children": [{"type": "GtkLabel", "name": "inside", "properties": {"label": "More"}}]},
    ]}]})
    css = session.project.add_css(str(tmp_path / "style.css"))
    css.css = """window { background: #ffffff; } #words, #row { opacity: 0; } #words:hover { opacity: 1; }
                 #pale { color: #aaaaaa; } #same { color: #ffffff; }"""
    for name in ["words", "pale", "same", "row"]:
        session.call("property_set", {"object": name, "property": "name", "value": name})
    for name in ["box", "words", "pale", "same", "row", "inside"]:
        session.call("property_set", {"object": name, "property": "visible", "value": True})
    result = session.call("check_screen", {})
    # A text in the color of its background is still one which nobody can read
    assert {p["name"] for p in result["problems"] if "hard to read" in p["problem"]} == {"pale", "same"}, result
    assert result["about_contrast"][-1].startswith("2 texts can not be seen")


def test_check_says_what_it_did_not_do(session, monkeypatch):
    session.call("object_add", {"type": "GtkWindow", "name": "win", "children": [{"type": "GtkEntry", "name": "field"}]})
    assert "not_checked" not in session.call("check_screen", {})

    from aakaar import aakaar_checks, aakaar_picture

    def fail(*args, **kwargs):
        raise aakaar_picture.PictureError("GTK stopped working")

    monkeypatch.setattr(aakaar_checks, "prepare_measurements", lambda *args: fail)
    result = session.call("check_screen", {})
    assert "GTK stopped working" in result["not_checked"] and result["problems"][0]["name"] == "field"

    from aakaar.app.aakaar_checks_dialog import AakaarChecksDialog
    dialog = AakaarChecksDialog(session.project.get_ui_list()[0])
    for _i in range(100):
        utils.process_all_pending_gtk_events()
        if dialog.problems is not None:
            break
    assert dialog.stack.get_visible_child_name() == "list"
    assert dialog.list.get_row_at_index(1).get_subtitle() == "GTK stopped working"
    assert "could not" in dialog.nothing_page.get_title()
