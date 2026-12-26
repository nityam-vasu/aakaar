#!/usr/bin/pytest
#
# SPDX-License-Identifier: LGPL-2.1-only
#
# Working with an agent: what it remembers, pictures, suggestions, ideas and notes

import base64
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from gi.repository import Gdk, GdkPixbuf, Gio, GLib

from aakaar import AakaarProject
from aakaar import aakaar_assistant as assistant
from aakaar import aakaar_attachment as attachment
from aakaar import aakaar_mcp_state as state
from aakaar.aakaar_compare import get_changes
from aakaar.aakaar_mcp_tools import AakaarAgentSession, ToolError
from aakaar.aakaar_notes import add_note, get_notes, get_notes_of, remove_note, set_note
from aakaar.aakaar_starters import fill_screen
from aakaar.aakaar_suggestions import AakaarSuggestion, add_suggestion, count_suggestions, list_suggestions
from aakaar.aakaar_take_back import AakaarTakeBack
from aakaar.aakaar_update import update_project

from . import utils

app = window = None
# What the service answers: a list of messages, or a function which gets the request
answers, requests = [], []


class Service(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"{}")

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        requests.append(body)
        answer = answers[0](body) if callable(answers[0]) else answers.pop(0)
        data = json.dumps({"choices": [{"message": answer}]}).encode()
        self.send_response(200)
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


def setup_module(module):
    global app, window
    app, window = utils.aakaar_create_app("workbench")


def teardown_module(module):
    utils.aakaar_destroy_app(app, window)


@pytest.fixture(autouse=True)
def folders(tmp_path, monkeypatch):
    for name in ["CONFIG", "DATA", "CACHE"]:
        monkeypatch.setenv(f"XDG_{name}_HOME", str(tmp_path / name.lower()))
    monkeypatch.setattr(assistant, "Secret", None)
    answers.clear()
    requests.clear()


@pytest.fixture
def service():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Service)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    assistant.save_settings(f"http://127.0.0.1:{server.server_address[1]}/v1", "some-model", "")
    yield
    server.shutdown()


@pytest.fixture
def project(tmp_path):
    path = tmp_path / "work" / "app.aakaar"
    path.parent.mkdir()
    created = AakaarProject(target_tk="gtk-4.0", filename=str(path))
    ui = created.add_ui(str(path.parent / "app.ui"))
    fill_screen(ui, "login")
    created.save()
    window.open_project(str(path), None)
    yield window.project
    if dialog := window.get_visible_dialog():
        dialog.force_close()
    window.project = None


@pytest.fixture
def panel(project):
    window.workbench.agent_button.set_active(True)
    yield window.workbench.agent_panel
    window.workbench.agent_button.set_active(False)


def wait(condition, seconds=20):
    end = time.time() + seconds
    while not condition():
        assert time.time() < end
        GLib.MainContext.default().iteration(False)


def tool_call(tool, **arguments):
    return {"id": tool, "type": "function", "function": {"name": tool, "arguments": json.dumps(arguments)}}


def say(text):
    return {"role": "assistant", "content": text}


def call(*calls):
    return {"role": "assistant", "tool_calls": list(calls)}


def ask(panel, text=None):
    if text is not None:
        panel.text.get_buffer().set_text(text)
    panel.send()
    wait(lambda: panel.assistant is None)


def get_labels(widget):
    return [label.get_label() for label in utils.find_all(widget, "GtkLabel")]


def get_named(project, name):
    return project.get_object_by_name(project.get_ui_list()[0].ui_id, name)


def get_named_button(project):
    """Any button, with a name"""
    ui = project.get_ui_list()[0]
    row = project.db.execute("SELECT object_id FROM object WHERE ui_id=? AND type_id='GtkButton';", (ui.ui_id,)).fetchone()
    button = project.get_object_by_id(ui.ui_id, row[0])
    button.ensure_name()
    return button


def create_picture(width=2000, height=1000):
    pixbuf = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, width, height)
    pixbuf.fill(0x3366ccff)
    return pixbuf.save_to_bufferv("jpeg", [], [])[1]


# It remembers


def test_the_next_request_is_about_the_last_one(service, project, panel):
    button = get_named_button(project)
    answers.extend([
        call(tool_call("property_set", object=button.name, property="label", value="Go")), say("The button says Go."),
        say("It is bigger."), say("Hello."),
    ])
    ask(panel, "Call the button Go")
    assert not panel.forget_button.get_visible() or panel.exchanges
    ask(panel, "Make it bigger")

    messages = requests[-1]["messages"]
    assert [message["role"] for message in messages] == ["system", "user", "assistant", "user"]
    assert "Call the button Go" in messages[1]["content"]
    assert "The button says Go." in messages[2]["content"] and button.name in messages[2]["content"]
    assert "Make it bigger" in messages[3]["content"]
    # Both can be read in the panel
    labels = get_labels(panel.conversation)
    assert labels == ["Call the button Go", "The button says Go.", "Make it bigger"]
    assert panel.answer.get_label() == "It is bigger."

    # Until something else begins
    panel.forget_button.emit("clicked")
    assert not panel.exchanges and not panel.forget_button.get_visible() and not panel.answer.get_visible()
    ask(panel, "Hi")
    assert len(requests[-1]["messages"]) == 2


def test_it_knows_what_was_undone(service, project, panel):
    button = get_named_button(project)
    answers.extend([call(tool_call("object_rename", object=button.name, name="other")), say("Renamed."), say("Fine.")])
    ask(panel, "Rename it")
    panel.undo_request()
    ask(panel, "Try again")
    assert "undid" in requests[-1]["messages"][2]["content"]
    assert "Undone." in get_labels(panel.conversation)


def test_memory_does_not_grow_forever():
    exchanges = []
    for i in range(20):
        exchange = assistant.Exchange(str(i), assistant.get_content(str(i), "", b"png"))
        exchange.answer = "Done"
        exchanges.append(exchange)
    messages = assistant.get_memory(exchanges)
    assert len(messages) == 2 * assistant.MAX_REMEMBERED
    # Only the last picture is sent again
    assert [isinstance(message["content"], list) for message in messages[::2]] == [False] * 7 + [True]


# Pictures


def test_a_picture_goes_with_the_request(service, project, panel, tmp_path):
    path = tmp_path / "sketch.jpg"
    path.write_bytes(create_picture())
    assert panel._AakaarAgentPanel__take_picture(Gio.File.new_for_path(str(path)))
    assert panel.picture_row.get_visible() and not panel.add_picture_button.get_visible()
    # A picture says enough
    assert panel.send_button.get_sensitive()

    answers.append(say("Built."))
    ask(panel)
    text, image = requests[0]["messages"][-1]["content"]
    assert "Build what is in the picture" in text["text"] and "sketch" in text["text"]
    kind, data = image["image_url"]["url"].split(",")
    assert kind == "data:image/png;base64"
    size = Gdk.Texture.new_from_bytes(GLib.Bytes.new(base64.b64decode(data)))
    assert (size.get_width(), size.get_height()) == (1568, 784)
    assert panel.picture is None and not panel.picture_row.get_visible()


def test_a_service_without_pictures(service, project, panel):
    # Something else than a message is an error
    answers.extend(["I can not see pictures", say("Hello.")])
    panel.set_picture(create_picture(20, 20))
    ask(panel, "Build this")
    assert panel.exchanges[-1].is_failed
    # It is there to try again
    assert panel.picture is not None and panel._AakaarAgentPanel__get_text() == "Build this"

    # The next one is not about something which never happened, and is not refused as well
    panel.set_picture(None)
    ask(panel, "Hi")
    assert [message["role"] for message in requests[-1]["messages"]] == ["system", "user"]
    assert panel.answer.get_label() == "Hello."


def test_only_pictures_are_taken(project, panel):
    assert not panel.set_picture(b"This is a text")
    assert panel.picture is None and panel.answer.get_visible()
    assert panel.set_picture(create_picture(20, 20))
    panel.set_picture(None)
    assert panel.add_picture_button.get_visible()


def test_an_agent_can_look_at_the_picture(project, panel, tmp_path):
    panel.set_picture(create_picture(20, 10))
    message = panel.get_agent_message("Build this")
    name = message.split("with the id ")[1][:12]

    session = AakaarAgentSession(str(tmp_path))
    part = session.call("attached_picture", {"id": name}).parts[0]
    assert base64.b64decode(part["data"]) == bytes(panel.picture)
    for wrong in ["../../etc/passwd", "0123456789ab", ""]:
        with pytest.raises(ToolError):
            session.call("attached_picture", {"id": wrong})


def test_the_picture_of_the_clipboard_can_be_used(project, panel):
    texture = Gdk.Texture.new_from_bytes(GLib.Bytes.new(attachment.read_picture(create_picture(30, 20))))
    assert panel._AakaarAgentPanel__take_picture(texture)
    assert panel.picture is not None


# Suggestions


def suggest(body):
    """Each one gives the button another text"""
    messages = body["messages"]
    i = next(i for i in range(1, 4) if f"suggestion {i} of 3" in messages[0]["content"])
    if messages[-1]["role"] == "tool":
        return say(f"**Way {i}**\n\nThe button is different.")
    return call(tool_call("property_set", object="go", property="label", value=f"Go {i}"))


def test_choose_one_of_three(service, project, panel):
    button = get_named_button(project)
    button.name = "go"
    before = project.history_index
    answers.append(suggest)
    panel.suggestions_check.set_active(True)
    ask(panel, "Another text for the button")

    # Nothing is different until one is chosen
    assert project.history_index == before
    dialog = panel.suggestions_dialog
    assert [suggestion.title for suggestion in dialog.suggestions] == ["Way 1", "Way 2", "Way 3"]
    wait(lambda: all(side.stack.get_visible_child_name() == "pictures" for side in dialog.sides), 60)
    dialog.buttons[1].emit("clicked")
    assert get_named(project, "go").properties_dict["label"].value == "Go 2"
    assert "Way 2" in panel.answer.get_label() and not panel.suggestions_button.get_visible()
    assert panel.done_buttons.get_visible()

    # It is one step
    project.undo()
    assert project.history_index == before


def test_no_suggestion_is_fine_too(service, project, panel):
    get_named_button(project).name = "go"
    before = project.history_index
    answers.append(suggest)
    panel.suggestions_check.set_active(True)
    ask(panel, "Another text for the button")
    # Closing the dialog decides nothing
    panel.suggestions_dialog.force_close()
    assert panel.suggestions_button.get_visible() and "3" in panel.suggestions_button.get_label()
    panel.show_suggestions().none_button.emit("clicked")
    assert project.history_index == before and not panel.suggestions


def test_a_suggestion_keeps_what_the_user_did(project):
    get_named_button(project).name = "go"
    base = project.get_contents()
    copy = AakaarProject(filename=project.filename, contents=base)
    get_named(copy, "go").properties_dict["label"].value = "Go"
    suggestion = AakaarSuggestion("Short", base, copy.get_contents())

    window_object = project.get_ui_list()[0].get_item(0)
    window_object.properties_dict["title"].value = "Mine"
    before = project.history_index
    assert suggestion.choose(project)
    assert get_named(project, "go").properties_dict["label"].value == "Go"
    assert project.get_ui_list()[0].get_item(0).properties_dict["title"].value == "Mine"
    project.undo()
    assert project.history_index == before


def test_suggestions_of_an_agent_in_another_application(project, panel, tmp_path):
    get_named_button(project).name = "go"
    window.save_project()
    ready = []
    panel.connect("suggestions-ready", lambda panel, n: ready.append(n))

    session = AakaarAgentSession(str(tmp_path))
    session.client = "Some agent"
    session.call("project_open", {"path": project.filename})
    with pytest.raises(ToolError, match="Nothing is different"):
        session.call("suggestion_add", {"title": "The same"})
    for title in ["Short", "Friendly"]:
        session.call("property_set", {"object": "go", "property": "label", "value": title})
        session.call("suggestion_add", {"title": title})
        # It starts again from what is on disk
        assert get_named(session.project, "go").properties_dict["label"].value != title

    wait(lambda: ready and ready[-1] == 2)
    assert panel.suggestions_button.get_visible() and not window.disk_banner.get_revealed()
    asked_here = assistant.Exchange("Something else", "Something else")
    panel.exchanges.append(asked_here)
    dialog = panel.show_suggestions()
    dialog.buttons[0].emit("clicked")
    assert get_named(project, "go").properties_dict["label"].value == "Short"
    assert count_suggestions(project.filename) == 0
    # Taking it back is not about what was asked here
    panel.undo_request()
    assert get_named(project, "go").properties_dict["label"].value != "Short"
    assert not asked_here.is_undone


def test_only_the_last_suggestions_are_kept(project):
    base = project.get_contents()
    for i in range(5):
        add_suggestion(project.filename, AakaarSuggestion(str(i), base, base))
    assert [suggestion.title for suggestion in list_suggestions(project.filename)] == ["2", "3", "4"]


# Ideas


def test_ideas_are_requests(service, project, panel):
    ideas = list(utils.find_all(panel.ideas, "GtkButton"))
    assert [button.get_label() for button in ideas] == ["Make it nicer", "Check for mistakes", "Fill with examples"]
    panel.text.get_buffer().set_text("Not sent")
    answers.append(say("Nicer."))
    project.set_selection([get_named_button(project)])
    ideas[0].emit("clicked")
    wait(lambda: panel.assistant is None)
    assert "the selected element" in requests[0]["messages"][-1]["content"]
    assert get_labels(panel.conversation) == ["Make it nicer"]
    # What the user is writing stays
    assert panel._AakaarAgentPanel__get_text() == "Not sent"


def test_an_agent_can_check_a_screen(service, project, panel, tmp_path):
    ui = project.get_ui_list()[0]
    button = project.add_object(ui.ui_id, "GtkButton", "nameless", get_named_button(project).parent_id)
    button.properties_dict["icon-name"].value = "edit-delete-symbolic"
    answers.extend([call(tool_call("check_screen")), say("One button has no name.")])
    ask(panel, "Check it")
    found = json.loads(requests[-1]["messages"][-1]["content"])["problems"]
    assert "nameless" in [problem["name"] for problem in found]
    # It only looked
    assert panel.steps == []

    window.save_project()
    session = AakaarAgentSession(str(tmp_path))
    session.call("project_open", {"path": project.filename})
    assert "nameless" in [problem["name"] for problem in session.call("check_screen", {})["problems"]]


def test_without_an_api_the_request_is_copied(project, panel, monkeypatch):
    status = state.ServerStatus("/tmp")
    status.update(client="Some agent")
    try:
        panel.update()
        list(utils.find_all(panel.ideas, "GtkButton"))[2].emit("clicked")
        message = panel.get_agent_message("Fill it")
        assert "Copied" in panel.answer.get_label() and message.endswith("save it.")
        panel.suggestions_check.set_active(True)
        assert "suggestion_add" in panel.get_agent_message("Fill it")
    finally:
        status.close()


# Notes


def test_notes_are_in_the_project(project, tmp_path):
    button = get_named_button(project)
    button.name = None
    add_note(button, " Larger, please ")
    assert button.name and [note.text for note in get_notes(project)] == ["Larger, please"]
    project.undo()
    assert not get_notes(project)
    project.redo()
    note = get_notes_of(button)[0]
    set_note(project, note.note_id, "Smaller")
    assert get_notes_of(button)[0].text == "Smaller"
    window.save_project()

    loaded = AakaarProject(filename=project.filename)
    assert [(note.object.name, note.text) for note in get_notes(loaded)] == [(button.name, "Smaller")]
    # Nothing of it is in the screen
    assert "Smaller" not in (tmp_path / "work" / "app.ui").read_text()

    # They go away with the element, and come back with it
    project.remove_object(button)
    assert not get_notes(project)
    project.undo()
    assert [note.text for note in get_notes(project)] == ["Smaller"]


def test_notes_survive_the_code_and_updates(project):
    ui = project.get_ui_list()[0]
    button = get_named_button(project)
    add_note(button, "One")
    project.set_ui_code(ui, project.db.tostring(ui.ui_id).replace("GTK", "GTK"))
    assert [note.text for note in get_notes(project)] == ["One"]

    before = project.get_contents()
    other = AakaarProject(filename=project.filename, contents=before)
    remove_note(other, get_notes(other)[0].note_id)
    after = other.get_contents()
    changes = get_changes(before, after)
    assert [change.text for change in changes] == ["Note done: One"]

    assert update_project(project, after, "Update")
    assert not get_notes(project)
    back = AakaarTakeBack(project, before, after)
    assert back.take_back(back.changes) == 1
    assert [note.text for note in get_notes(project)] == ["One"]


def test_the_panel_works_through_the_notes(service, project, panel):
    button = get_named_button(project)
    add_note(button, "Call it Enter")
    add_note(project.get_ui_list()[0].get_item(0), "Call it Welcome")
    wait(lambda: len(panel.notes) == 2)
    assert panel.notes_box.get_visible()
    rows = [row for row in panel.notes_list]
    assert [row.get_title() for row in rows] == ["Call it Enter", "Call it Welcome"]

    # The service has a thread of its own
    note, name = get_notes(project)[0], button.name

    def work(body):
        if body["messages"][-1]["role"] == "tool":
            return say("One is done.")
        return call(tool_call("property_set", object=name, property="label", value="Enter"),
                    tool_call("note_done", note_id=note.note_id))

    answers.append(work)
    panel.notes_button.emit("clicked")
    wait(lambda: panel.assistant is None)
    wait(lambda: len(panel.notes) == 1)
    assert button.properties_dict["label"].value == "Enter"
    assert get_labels(panel.conversation) == ["Work on the notes"]

    # What the agent did is taken back with the note
    panel.undo_request()
    wait(lambda: len(panel.notes) == 2)
    panel.notes_list.get_row_at_index(1).remove_button.emit("clicked")
    wait(lambda: len(panel.notes) == 1)


def test_write_a_note(project, panel):
    button = get_named_button(project)
    project.set_selection([button])
    wait(lambda: window.actions["add_note"].get_enabled())
    window.actions["add_note"].activate(None)
    dialog = window.note_dialog
    assert not dialog.get_response_enabled("add")
    dialog.entry.set_text("Move it to the left")
    dialog.emit("response", "add")
    assert [note.text for note in get_notes_of(button)] == ["Move it to the left"]
    dialog.force_close()

    # It can be seen in the layers
    window.present()
    window.workbench.panel = "layers"
    wait(lambda: any(
        image.get_visible() and image.get_tooltip_text() == "Move it to the left"
        for image in utils.find_all(window.workbench, "GtkImage") if image.has_css_class("layer-note")
    ))

    wait(lambda: panel.notes)
    panel.notes_list.get_row_at_index(0).emit("activated")
    panel.note_dialog.entry.set_text("Move it to the right")
    panel.note_dialog.emit("response", "add")
    assert [note.text for note in get_notes_of(button)] == ["Move it to the right"]


def test_agents_see_the_notes(project, tmp_path):
    button = get_named_button(project)
    add_note(button, "Larger")
    window.save_project()
    session = AakaarAgentSession(str(tmp_path))
    session.call("project_open", {"path": project.filename})
    notes = session.call("project_tree", {})["uis"][0]["notes_of_the_user"]
    assert [(note["object"], note["text"]) for note in notes] == [(button.name, "Larger")]
    assert session.call("note_done", {"note_id": notes[0]["note_id"]}) == {"done": "Larger"}
    with pytest.raises(ToolError):
        session.call("note_done", {"note_id": 99})
    session.call("project_save", {})
    assert not get_notes(AakaarProject(filename=project.filename))
