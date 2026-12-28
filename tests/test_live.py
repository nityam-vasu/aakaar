# SPDX-FileCopyrightText: Aakaar developers
# SPDX-License-Identifier: LGPL-2.1-only
"""What an agent does is shown in the open project while it works"""

import json
import os
import time

import pytest
from gi.repository import GLib

from aakaar import AakaarLiveWatch, AakaarProject
from aakaar import aakaar_mcp_state as state
from aakaar import aakaar_project_watch
from aakaar.aakaar_mcp_server import McpServer
from aakaar.aakaar_mcp_tools import TOOLS, AakaarAgentSession, ToolError
from aakaar.aakaar_versions import list_versions
from . import utils

app = None
window = None
# What the agent did when the window looked last
looked_at = None


def setup_module(module):
    global app, window
    app, window = utils.aakaar_create_app(layout="simple")
    window._AakaarWindow__live.connect("changed", on_looked)


def on_looked(watch):
    global looked_at
    looked_at = watch.get_draft()


def teardown_module(module):
    global app, window
    utils.aakaar_destroy_app(app, window)
    app = window = None


class Agent:
    """Like one which is connected, with the same files in between"""

    def __init__(self, path):
        self.path = path
        self.status = state.ServerStatus(os.path.dirname(path))
        self.session = AakaarAgentSession(os.path.dirname(path))
        self.session.client = "Tester"
        self.server = McpServer(self.session, TOOLS, ToolError, "1", self.status)

    def __call__(self, tool, **arguments):
        message = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": arguments}}
        result = self.server.handle(message)["result"]
        text = result["content"][0]["text"]
        if result["isError"]:
            raise ToolError(text)
        return json.loads(text)

    def add(self, name, **arguments):
        return self("object_add", type="GtkWindow", name=name, **arguments)


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    # A new folder for each test
    window.project = None
    os.makedirs(tmp_path / "app")
    path = str(tmp_path / "app" / "app.aakaar")
    project = AakaarProject(filename=path, target_tk="gtk-4.0")
    project.add_ui("app.ui")
    project.save()
    window.open_project(path, None)
    yield path
    window.project = None


@pytest.fixture
def agent(project):
    agent = Agent(project)
    agent("project_open", path=project)
    yield agent
    agent.status.close()


def objects():
    return [obj.name for obj in window.project.get_ui_list()[0]]


def show():
    """
    Until the window looked at the last thing the agent did, however long that takes: the system tells about files up to
    0.1 s later when others were written just before. Saved files are read again later than that
    """
    watch = window._AakaarWindow__live
    end = time.monotonic() + 20
    while (looked_at != watch.get_draft() or watch._AakaarLiveWatch__timeout) and time.monotonic() < end:
        utils.process_all_pending_gtk_events(1)
    utils.process_all_pending_gtk_events(1)


def settle():
    utils.process_all_pending_gtk_events(15)


def banner():
    return window.disk_banner.get_revealed()


def text():
    return window.workbench.live_label.get_label()


def test_steps_are_shown_before_they_are_saved(project, agent):
    old = window.project
    agent.add("one")
    show()
    assert window.project is old and objects() == ["one"]
    assert text() == "Tester: Added Window one" and window.workbench.live_revealer.get_reveal_child()
    assert "one" not in open(os.path.join(agent.session.root, "app.ui")).read()

    agent("object_add", type="GtkBox", name="box", parent="one")
    agent("object_add", type="GtkButton", name="go", parent="box", properties={"label": "Go"})
    show()
    ui = old.get_ui_list()[0]
    button = old.get_object_by_name(ui.ui_id, "go")
    assert button.parent.name == "box" and button.properties_dict["label"].value == "Go"

    # A click on Undo takes back what came at once
    old.undo()
    assert old.get_object_by_name(ui.ui_id, "go") is None and objects() == ["one"]


def test_links_are_shown(project, agent):
    agent.add("one")
    agent.add("two")
    agent("object_add", type="GtkButton", name="go", parent="one")
    agent("link_add", source="go", action="open", target="two")
    show()
    ui = window.project.get_ui_list()[0]
    from aakaar.aakaar_links import get_links
    assert [(link.source.name, link.target.name) for link in get_links(window.project, ui.ui_id)] == [("go", "two")]
    assert text() == "Tester: Linked go"


def test_new_screens_and_styles_are_shown(project, agent):
    agent("ui_add", filename="second.ui", start_from="settings")
    agent("css_add", filename="style.css")
    agent("css_set", css="style.css", content="window { color: red; }")
    show()
    assert [ui.filename for ui in window.project.get_ui_list()] == ["app.ui", "second.ui"]
    assert [css.css for css in window.project.get_css_providers()] == ["window { color: red; }"]
    assert not os.path.exists(os.path.join(agent.session.root, "second.ui"))
    agent("project_save")
    settle()
    assert not banner() and not window.actions["save"].get_enabled()


def test_the_agent_saves_what_is_shown(project, agent):
    agent.add("one")
    agent.add("two")
    show()
    assert window.actions["save"].get_enabled()
    agent("project_save")
    settle()
    # Nothing to ask, and nothing left to save
    assert objects() == ["one", "two"] and not banner() and not window.actions["save"].get_enabled()
    assert window.workbench._AakaarWorkbench__action_toast.get_title() == "2 new changes"
    assert [(version.author, version.n_changes) for version in list_versions(project)] == [("Tester", 2)]

    agent.add("three")
    show()
    assert objects() == ["one", "two", "three"]


def test_saving_does_not_go_back(project, agent):
    """The agent is further than its last save once the files are read"""
    agent.add("one")
    show()
    agent("project_save")
    agent.add("two")
    show()
    assert objects() == ["one", "two"]
    index = window.project.history_index
    settle()
    assert objects() == ["one", "two"] and window.project.history_index == index and not banner()
    assert window.actions["save"].get_enabled()
    agent("project_save")
    settle()
    assert not window.actions["save"].get_enabled() and not banner()


def test_own_changes_stay(project, agent):
    agent.add("one")
    show()
    window.project.add_object(window.project.get_ui_list()[0].ui_id, "GtkWindow", "mine")
    agent.add("two")
    show()
    assert objects() == ["one", "mine"]
    assert "You changed something too" in text()

    agent("project_save")
    settle()
    assert objects() == ["one", "mine"] and banner()

    # Without them it goes on
    window.project.undo()
    window.review_project()
    window.review_dialog.keep_button.emit("clicked")
    assert objects() == ["one", "two"] and not banner()
    agent.add("three")
    show()
    assert objects() == ["one", "two", "three"]


def test_what_was_undone_does_not_come_back(project, agent):
    agent.add("one")
    show()
    window.project.undo()
    agent.add("two")
    show()
    assert objects() == []
    window.project.redo()
    agent.add("three")
    show()
    assert objects() == ["one", "two", "three"]


def test_the_user_saves_what_is_shown(project, agent):
    agent.add("one")
    show()
    window.save_project()
    agent.add("two")
    show()
    assert objects() == ["one", "two"]
    # It has everything the user saved
    agent("project_save")
    settle()
    assert objects() == ["one", "two"] and not banner()

    # But not this
    window.project.add_object(window.project.get_ui_list()[0].ui_id, "GtkWindow", "mine")
    window.save_project()
    agent.add("three")
    show()
    assert objects() == ["one", "two", "mine"]
    with pytest.raises(ToolError, match="the user changed"):
        agent("project_save")
    agent("project_open", path=project)
    agent.add("three")
    show()
    assert objects() == ["one", "two", "mine", "three"]


def test_nothing_changes_during_the_preview(project, agent):
    window.workbench.preview = True
    agent.add("one")
    show()
    assert objects() == []
    window.workbench.preview = False
    assert objects() == ["one"]


def test_opening_the_project_later(project, agent):
    window.project = None
    agent.add("one")
    show()
    window.open_project(project, None)
    show()
    assert objects() == ["one"]


def test_only_if_it_is_wanted(project, agent):
    window.settings.set_boolean("keep-changes", False)
    try:
        agent.add("one")
        show()
        assert objects() == []
        window.settings.set_boolean("keep-changes", True)
        assert objects() == ["one"]
    finally:
        window.settings.reset("keep-changes")


def test_another_project_is_left_alone(project, tmp_path):
    other = Agent(str(tmp_path / "app" / "other.aakaar"))
    other("project_create", path="other.aakaar")
    other("ui_add", filename="other.ui")
    other.add("one")
    show()
    assert objects() == [] and len(window.project.get_ui_list()) == 1
    other.status.close()


def test_selection_follows_the_agent(project, agent):
    def selected():
        return [obj.name for obj in window.project.get_selection()]

    agent.add("one")
    show()
    assert selected() == ["one"]
    agent("object_add", type="GtkButton", name="go", parent="one")
    show()
    assert selected() == ["go"]
    agent("property_set", object="one", property="title", value="Hello")
    show()
    assert selected() == ["one"]

    # Until the user is interested in something else
    ui = window.project.get_ui_list()[0]
    window.project.set_selection([window.project.get_object_by_name(ui.ui_id, "go")])
    agent.add("two")
    show()
    assert selected() == ["go"]


def test_drafts_are_private_and_do_not_stay(project):
    agent = Agent(project)
    agent("project_open", path=project)
    agent.add("one")
    folder = state.get_live_directory()
    (name,) = os.listdir(folder)
    assert os.stat(os.path.join(folder, name)).st_mode & 0o777 == 0o600 and os.stat(folder).st_mode & 0o777 == 0o700
    agent.status.close()
    assert os.listdir(folder) == []

    # Also of one which was killed
    agent = Agent(project)
    agent("project_open", path=project)
    agent.status.fd.close()
    assert len(os.listdir(folder)) == 1
    assert state.get_draft(project) is None and os.listdir(folder) == []


def test_a_draft_which_can_not_be_read(project, agent):
    path = os.path.join(state.get_live_directory(), os.path.basename(agent.status.path))
    for broken in ("{", '{"place": "%s", "time": 1e12}' % project, '{"place": "%s", "time": "x"}' % project):
        with open(path, "w") as fd:
            fd.write(broken)
        show()
        assert objects() == []


def test_there_is_time_left_for_the_user():
    """However long it takes to show a step"""
    times = []

    def on_changed(watch):
        start = time.monotonic()
        while time.monotonic() < start + 0.2:
            pass
        times.append((start, time.monotonic()))
        if len(times) < 3:
            # The agent did another step meanwhile
            GLib.idle_add(watch._AakaarLiveWatch__wait)

    watch = AakaarLiveWatch()
    watch.connect("changed", on_changed)
    watch._AakaarLiveWatch__wait()
    end = time.monotonic() + 20
    while len(times) < 3 and time.monotonic() < end:
        utils.process_all_pending_gtk_events(1)
    assert len(times) == 3
    assert all(after[0] - before[1] > 0.55 for before, after in zip(times, times[1:]))


def test_shared_folders_have_one_name(tmp_path, monkeypatch):
    from aakaar import utils as aakaar_utils
    path = str(tmp_path / "a.aakaar")
    assert aakaar_utils.get_place(path) == os.path.realpath(path)
    monkeypatch.setattr(aakaar_utils, "is_in_shared_folder", lambda path: True)
    monkeypatch.setattr(os, "getxattr", lambda path, name: b"/home/me/a.aakaar\0")
    assert aakaar_utils.get_place(path) == "/home/me/a.aakaar"


def test_watch_in_a_shared_folder_waits_for_the_agent(project, agent, monkeypatch):
    monkeypatch.setattr(aakaar_project_watch, "is_in_shared_folder", lambda path: True)
    monkeypatch.setattr(aakaar_project_watch.AakaarProjectWatch, "LOOK_MS", 100)
    window.project = None
    window.open_project(project, None)
    agent.add("one")
    agent("project_save")
    settle()
    assert objects() == ["one"] and not banner() and not window.actions["save"].get_enabled()
