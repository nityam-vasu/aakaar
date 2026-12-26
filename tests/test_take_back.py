#!/usr/bin/pytest
#
# Tests of remembering what agents did, and taking back some of it
#
# SPDX-License-Identifier: LGPL-2.1-only
#
import os
import random

import pytest

from aakaar import AakaarProject, aakaar_versions
from aakaar.aakaar_compare import get_changes
from aakaar.aakaar_links import add_link, get_links
from aakaar.aakaar_mcp_tools import AakaarAgentSession
from aakaar.aakaar_take_back import CHANGED, GONE, IMPOSSIBLE, THERE, AakaarTakeBack, CanNotTakeBack, merge_lines
from aakaar.aakaar_versions import add_version, list_versions

WINDOW = """<interface>
  <requires lib="gtk" version="4.0"/>
  <object class="GtkWindow" id="window">
    <property name="title">Notes</property>
    <property name="child">
      <object class="GtkBox" id="box">
        <child>
          <object class="GtkLabel" id="label">
            <property name="label" translatable="yes">Hello</property>
            <style><class name="title-1"/></style>
          </object>
        </child>
        <child><object class="GtkStackSwitcher" id="switcher"><property name="stack">stack</property></object></child>
        <child><object class="GtkStack" id="stack"/></child>
        <child><object class="GtkButton" id="button"><property name="label">Open</property></object></child>
        <child><object class="GtkLabel"><property name="label">No name</property></object></child>
      </object>
    </property>
  </object>
  <object class="GtkWindow" id="other">
    <property name="child"><object class="GtkLabel" id="alone"/></property>
  </object>
</interface>
"""


@pytest.fixture
def project(tmp_path):
    (tmp_path / "window.ui").write_text(WINDOW)
    (tmp_path / "style.css").write_text("label { color: red; }\n\nbutton { color: red; }\n\nentry { color: red; }\n")
    project = AakaarProject(target_tk="gtk-4.0", filename=str(tmp_path / "app.aakaar"))
    project.import_file("window.ui")
    project.add_css(str(tmp_path / "style.css"))
    add_link(get(project, "button"), get(project, "other"))
    project.save()
    return project


def get(project, name):
    found = (project.get_object_by_name(ui.ui_id, name) for ui in project.get_ui_list())
    return next((obj for obj in found if obj), None)


def replace(ui_file, *pairs):
    """An agent which writes the file by itself"""
    with open(ui_file) as fd:
        text = fd.read()
    for old, new in pairs:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    with open(ui_file, "w") as fd:
        fd.write(text)


def agent(project, change):
    """Let an agent change the files, and take it over. Returns what can be taken back"""
    project.save()
    before = project.get_contents()
    if callable(change):
        other = AakaarProject(filename=project.filename)
        change(other)
        other.save()
    else:
        replace(os.path.join(project.dirname, "window.ui"), *change)
    after = AakaarProject(filename=project.filename).get_contents()

    from aakaar.aakaar_update import update_project
    assert update_project(project, after, "Agent")
    return AakaarTakeBack(project, before, after)


def find(taker, text):
    found = [change for change in taker.changes if text in change.text]
    assert len(found) == 1, [change.text for change in taker.changes]
    return found[0]


def get_names(obj):
    return [child.name for child in obj]


def set_value(project, name, property_id, value):
    get(project, name).properties_dict[property_id].value = value


# One change at a time


def test_only_one_of_the_changes(project):
    def change(other):
        set_value(other, "label", "label", "Good morning")
        set_value(other, "window", "title", "My notes")
        set_value(other, "button", "tooltip-text", "Opens it")

    taker = agent(project, change)
    assert len(taker.changes) == 3
    set_value(project, "button", "label", "Mine")
    start = project.history_index
    taker.refresh()

    label = find(taker, "Good morning")
    assert taker.get_state(label) == (THERE, None)
    assert taker.take_back([label]) == 1
    prop = get(project, "label").properties_dict["label"]
    assert prop.value == "Hello" and prop.translatable
    # The rest of the agent and of the user stays
    assert get(project, "window").properties_dict["title"].value == "My notes"
    assert get(project, "button").properties_dict["label"].value == "Mine"
    assert taker.get_state(label)[0] == GONE

    # Something which was not set before
    assert taker.take_back([find(taker, "Opens it")]) == 1
    assert get(project, "button").properties_dict["tooltip-text"].value is None

    # One step each
    assert project.history_index > start and "Take back: " in project.get_undo_redo_msg()[0]
    project.undo()
    project.undo()
    assert project.history_index == start
    assert get(project, "label").properties_dict["label"].value == "Good morning"


def test_changed_again_afterwards(project):
    taker = agent(project, lambda other: set_value(other, "label", "label", "Good morning"))
    set_value(project, "label", "label", "Mine")
    taker.refresh()
    change = taker.changes[0]
    assert taker.get_state(change)[0] == CHANGED

    # Only if somebody says so
    assert taker.take_back([change]) == 0
    assert get(project, "label").properties_dict["label"].value == "Mine"
    assert taker.take_back([change], force=True) == 1
    assert get(project, "label").properties_dict["label"].value == "Hello"


def test_added_and_removed(project):
    def change(other):
        box = get(other, "box")
        new = other.add_object(1, "GtkBox", "new", box.object_id)
        other.add_object(1, "GtkEntry", "entry", new.object_id)
        other.remove_object(get(other, "label"))

    taker = agent(project, change)
    assert taker.take_back([find(taker, "was removed")]) == 1
    assert get_names(get(project, "box")) == ["label", "switcher", "stack", "button", None, "new"]
    assert get(project, "label").properties_dict["label"].value == "Hello"

    # What the user put in it goes too, but not without asking
    project.add_object(1, "GtkButton", "mine", get(project, "new").object_id)
    taker.refresh()
    added = find(taker, "was added")
    assert taker.get_state(added)[0] == CHANGED
    assert taker.take_back([added], force=True) == 1
    assert get_names(get(project, "box")) == ["label", "switcher", "stack", "button", None]
    assert get(project, "entry") is None and get(project, "mine") is None


def test_removed_with_its_links_and_references(project):
    def change(other):
        other.remove_object(get(other, "button"))
        other.remove_object(get(other, "stack"))

    taker = agent(project, change)
    assert not get_links(project, 1)
    assert taker.take_back([find(taker, "Button “Open” was removed")]) == 1
    assert [(link.source.name, link.target.name) for link in get_links(project, 1)] == [("button", "other")]
    assert get_names(get(project, "box")) == ["label", "switcher", "button", None]


def test_nothing_refers_to_what_was_added(project):
    def change(other):
        new = other.add_object(1, "GtkStack", "pages", get(other, "box").object_id)
        set_value(other, "switcher", "stack", str(new.object_id))
        add_link(get(other, "button"), new, "hide")

    taker = agent(project, change)
    assert taker.take_back([find(taker, "was added")]) == 1
    code = project.db.tostring(1)
    assert "pages" not in code and code.count("<signal") == 1
    assert len(get_links(project, 1)) == 1


# An element in another place


WRAPPED = [
    ('<property name="child">\n      <object class="GtkLabel" id="alone"/>\n    </property>',
     '<property name="child"><object class="GtkBox" id="wrap"><child><object class="GtkLabel" id="alone"/></child>'
     '<child><object class="GtkButton" id="extra"/></child></object></property>'),
]


@pytest.mark.parametrize("text", ["was added", "was moved"])
def test_put_in_a_box(project, text):
    taker = agent(project, WRAPPED)
    assert get_names(get(project, "other")) == ["wrap"]
    # Taking back the box does not take away what was there before, and there is only room for one of them
    assert taker.take_back([find(taker, text)]) == 1
    assert get_names(get(project, "other")) == ["alone"]
    assert get(project, "wrap") is None and get(project, "extra") is None
    assert all(taker.get_state(change)[0] == GONE for change in taker.changes)


@pytest.mark.parametrize("text", ["was removed", "was moved"])
def test_taken_out_of_a_box(project, text):
    agent(project, WRAPPED)

    def change(other):
        code = other.db.tostring(1)
        start = code.index('<object class="GtkBox" id="wrap">')
        end = code.index("</object>", code.index('id="extra"')) + len("</object>")
        other.set_ui_code(other.get_ui_list()[0], code[:start] + '<object class="GtkLabel" id="alone"/>' + code[end:])

    taker = agent(project, change)
    assert get_names(get(project, "other")) == ["alone"]
    change = find(taker, text)
    if text == "was moved":
        # The box has to be there first
        assert taker.get_state(change)[0] == IMPOSSIBLE
        with pytest.raises(CanNotTakeBack):
            taker.take_back([change])
        assert taker.take_back(taker.changes) >= 1
    else:
        assert taker.take_back([change]) == 1
    assert get_names(get(project, "other")) == ["wrap"]
    assert get_names(get(project, "wrap")) == ["alone", "extra"]


def test_another_order(project):
    label = '<child>\n          <object class="GtkStack" id="stack"/>\n        </child>'
    taker = agent(project, [(label, ""), (
        '<child>\n          <object class="GtkLabel">', label + '<child>\n          <object class="GtkLabel">')])
    assert get_names(get(project, "box")) == ["label", "switcher", "button", "stack", None]
    assert taker.take_back(taker.changes) == 1
    assert get_names(get(project, "box")) == ["label", "switcher", "stack", "button", None]


def test_place_which_is_gone(project):
    taker = agent(project, lambda other: other.remove_object(get(other, "label")))
    project.remove_object(get(project, "box"))
    taker.refresh()
    state, reason = taker.get_state(taker.changes[0])
    assert state == IMPOSSIBLE and "not there anymore" in reason
    with pytest.raises(CanNotTakeBack):
        taker.take_back(taker.changes)


# The rest


def test_styles_signals_and_links(project):
    def change(other):
        from aakaar.aakaar_design_editor import add_style_class

        add_style_class(get(other, "button"), "suggested-action")
        add_link(get(other, "button"), get(other, "label"), "hide")

    taker = agent(project, change)
    assert taker.take_back([find(taker, "has the style")]) == 1
    assert "suggested-action" not in project.db.tostring(1)

    # The function of a link goes with it
    assert taker.take_back([find(taker, "New link")]) == 1
    assert len(get_links(project, 1)) == 1 and project.db.tostring(1).count("<signal") == 1
    assert all(taker.get_state(change)[0] == GONE for change in taker.changes)

    # And comes back with it
    from aakaar.aakaar_links import remove_link

    taker = agent(project, lambda other: remove_link(get_links(other, 1)[0]))
    assert not get_links(project, 1)
    assert taker.take_back([find(taker, "The link")]) == 1
    assert len(get_links(project, 1)) == 1


def test_style_class_which_was_removed(project):
    taker = agent(project, [('<class name="title-1"/>', '<class name="title-2"/>')])
    assert len(taker.changes) == 2
    assert taker.take_back(taker.changes) == 2
    code = project.db.tostring(1)
    assert "title-1" in code and "title-2" not in code


def test_lines_of_styles(project):
    css = project.get_css_providers()[0]

    def change(other):
        provider = other.get_css_providers()[0]
        provider.css = provider.css.replace("button { color: red; }", "button { color: blue; }")

    taker = agent(project, change)
    css.css = css.css.replace("entry { color: red; }", "entry { color: green; }")
    taker.refresh()
    assert taker.get_state(taker.changes[0])[0] == THERE
    assert taker.take_back(taker.changes) == 1
    assert css.css == "label { color: red; }\n\nbutton { color: red; }\n\nentry { color: green; }\n"
    assert taker.get_state(taker.changes[0])[0] == GONE

    project.undo()
    css.css = css.css.replace("color: blue", "color: pink")
    taker.refresh()
    assert taker.get_state(taker.changes[0])[0] == IMPOSSIBLE


def test_whole_files(project):
    def change(other):
        new = other.add_ui(os.path.join(other.dirname, "dialog.ui"))
        other.add_object(new.ui_id, "GtkWindow", "dialog")
        other.remove_css(other.get_css_providers()[0])

    taker = agent(project, change)
    assert taker.take_back([find(taker, "New screen")]) == 1
    assert [ui.filename for ui in project.get_ui_list()] == ["window.ui"]
    assert taker.take_back([find(taker, "Not in the project")]) == 1
    assert "label { color: red; }" in project.get_css_providers()[0].css

    project.undo()
    project.undo()
    get(project, "dialog").properties_dict["title"].value = "Mine"
    taker.refresh()
    assert taker.get_state(find(taker, "New screen"))[0] == CHANGED


def test_merge_lines():
    base = b"a\nb\nc\nd\n"
    assert merge_lines(base, base, b"a\nX\nc\nd\n") == b"a\nX\nc\nd\n"
    assert merge_lines(base, b"a\nb\nc\nd\ne\n", b"b\nc\nd\n") == b"b\nc\nd\ne\n"
    assert merge_lines(base, b"a\nX\nc\nd\n", b"a\nX\nc\nd\n") == b"a\nX\nc\nd\n"
    assert merge_lines(base, b"a\nX\nc\nd\n", b"a\nY\nc\nd\n") is None
    assert merge_lines(base, b"a\nb\n", b"a\nb\nX\nd\n") is None


def change_something(chance, project):
    names = [row[0] for row in project.db.execute("SELECT name FROM object WHERE ui_id=1 AND name IS NOT NULL;")]
    boxes = [row[0] for row in project.db.execute("SELECT name FROM object WHERE ui_id=1 AND type_id='GtkBox';")]
    kind = chance.choice(["add", "add", "text", "text", "remove", "box", "link", "css"])

    if kind == "add" and boxes:
        parent = get(project, chance.choice(boxes))
        project.add_object(1, chance.choice(["GtkButton", "GtkBox", "GtkLabel"]), f"n{chance.randrange(10**6)}",
                           parent.object_id)
    elif kind == "text":
        obj = get(project, chance.choice(names))
        obj.properties_dict["tooltip-text"].value = f"text {chance.randrange(5)}"
    elif kind == "remove":
        obj = get(project, chance.choice(names))
        if obj.parent and obj.parent.type_id == "GtkBox":
            project.remove_object(obj)
    elif kind == "link":
        buttons = [name for name in names if get(project, name).type_id == "GtkButton"]
        target = get(project, "other")
        if buttons and target:
            add_link(get(project, chance.choice(buttons)), target)
    elif kind == "css":
        css = project.get_css_providers()[0]
        css.css += f"x{chance.randrange(100)} {{ }}\n"


@pytest.mark.parametrize("seed", range(12))
def test_taking_back_everything_is_the_version_before(project, seed):
    """Whatever it was, and one by one the same as all at once"""
    chance = random.Random(seed)

    def change(other):
        for _i in range(chance.randrange(1, 8)):
            change_something(chance, other)

    before = project.get_contents()
    taker = agent(project, change)
    start = project.history_index
    if not taker.changes:
        return

    taker.take_back(taker.changes)
    left = get_changes(before, project.get_contents())
    assert not left, (left, taker.changes)

    while project.history_index > start:
        project.undo()
    taker.refresh()
    for _round in range(3):
        for change in chance.sample(taker.changes, len(taker.changes)):
            if taker.get_state(change)[0] in (THERE, CHANGED):
                taker.take_back([change], force=True)
    left = get_changes(before, project.get_contents())
    assert not left, (left, taker.changes)


# Remembering


def test_agents_write_down_what_they_save(project):
    session = AakaarAgentSession(project.dirname)
    session.client = "Tester"
    session.call("project_open", {"path": project.filename})
    session.call("project_save", {})
    assert list_versions(project.filename) == []

    session.call("property_set", {"object": "label", "property": "label", "value": "One"})
    session.call("project_save", {})
    session.call("property_set", {"object": "label", "property": "label", "value": "Two"})
    session.call("object_add", {"type": "GtkButton", "parent": "box"})
    session.call("project_save", {})

    versions = list_versions(project.filename)
    assert [(version.author, version.n_changes) for version in versions] == [("Tester", 2), ("Tester", 1)]
    assert "One" in versions[0].before.files["window.ui"].decode()
    assert versions[1].before.is_same_design(project.get_contents())
    assert versions[0].before.is_same_design(versions[1].after)
    # Only for the user
    assert os.stat(os.path.dirname(versions[0].path)).st_mode & 0o077 == 0


def test_what_an_agent_replaced_is_kept(project):
    session = AakaarAgentSession(project.dirname)
    session.call("project_open", {"path": project.filename})
    set_value(project, "label", "label", "Mine")
    project.save()
    session.call("property_set", {"object": "button", "property": "label", "value": "Theirs"})
    session.call("project_save", {"overwrite": True})

    version = list_versions(project.filename)[0]
    taker = AakaarTakeBack(AakaarProject(filename=project.filename), version.before, version.after)
    assert "it was “Mine”" in find(taker, "Hello").text


def test_versions_are_not_kept_forever(project, monkeypatch):
    monkeypatch.setattr(aakaar_versions, "MAX_VERSIONS", 3)
    contents = [project.get_contents()]
    for i in range(5):
        set_value(project, "label", "label", str(i))
        contents.append(project.get_contents())
        assert add_version(project.filename, contents[-2], contents[-1], request=f"Say {i}")
    assert [version.request for version in list_versions(project.filename)] == ["Say 4", "Say 3", "Say 2"]

    # The application does not repeat what the server of the agent wrote
    assert not add_version(project.filename, contents[0], contents[-1], only_unknown=True)
    assert not add_version(project.filename, contents[-1], contents[-1])

    # A broken one does not matter
    with open(list_versions(project.filename)[0].path, "wb") as fd:
        fd.write(b"nothing")
    assert [version.request for version in list_versions(project.filename)] == ["Say 3", "Say 2"]


def test_saving_goes_on_without_them(project, monkeypatch):
    monkeypatch.setattr(aakaar_versions, "_get_directory", lambda: "/proc/nowhere")
    before = project.get_contents()
    set_value(project, "label", "label", "One")
    assert not add_version(project.filename, before, project.get_contents())
    # Nor with a project which has no name yet
    assert not add_version(None, before, project.get_contents())
