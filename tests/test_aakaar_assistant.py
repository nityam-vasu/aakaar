#!/usr/bin/pytest
#
# SPDX-License-Identifier: LGPL-2.1-only
#
# Requests in plain words, done by a custom API

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from gi.repository import GLib

from aakaar import aakaar_assistant as assistant
from aakaar import aakaar_mcp_state as state

from . import utils

app = window = None
# What the service answers, one message for each request, and what it was asked
answers, requests = [], []


class Service(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200 if self.path == "/v1/models" else 404)
        self.end_headers()
        self.wfile.write(b"{}")

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        requests.append((self.headers.get("Authorization"), body))
        if self.path.startswith("/moved"):
            self.send_response(302)
            self.send_header("Location", "/v1/chat/completions")
            self.end_headers()
            return
        data = json.dumps({"choices": [{"message": answers.pop(0)}]}).encode()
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


@pytest.fixture
def service(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(assistant, "Secret", None)
    answers.clear()
    requests.clear()
    server = ThreadingHTTPServer(("127.0.0.1", 0), Service)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


def wait(condition, seconds=10):
    end = time.time() + seconds
    while not condition():
        assert time.time() < end
        GLib.MainContext.default().iteration(False)


def tool_call(tool, **arguments):
    return {"id": tool, "type": "function", "function": {"name": tool, "arguments": json.dumps(arguments)}}


def test_a_request_changes_the_open_project(service, tmp_path):
    assistant.save_settings(f"{service}/v1", "some-model", "secret")
    path = tmp_path / "notes.aakaar"
    from aakaar import AakaarProject
    AakaarProject(target_tk="gtk-4.0", filename=str(path)).save()
    window.actions["open_recent"].activate(GLib.Variant("s", str(path)))
    wait(lambda: window.project is not None)
    project = window.project

    panel = window.workbench.agent_panel
    window.workbench.agent_button.set_active(True)
    before = project.history_index
    answers.extend([
        {"role": "assistant", "tool_calls": [
            tool_call("ui_add", filename="main.ui"),
            tool_call("object_add", type="GtkWindow", name="from_service"),
            tool_call("project_save"),
        ]},
        {"role": "assistant", "content": "I added a window."},
    ])
    panel.text.get_buffer().set_text("Add a window")
    panel.send()
    wait(lambda: panel.assistant is None)

    assert panel.answer.get_label() == "I added a window."
    assert [step["tool"] for step in panel.steps] == ["ui_add", "object_add"]
    ui = project.get_ui_list()[0]
    assert "from_service" in project.db.tostring(ui.ui_id)
    assert requests[0][0] == "Bearer secret"
    assert "Add a window" in requests[0][1]["messages"][1]["content"]
    # Saving stays with the user
    assert "Unknown tool" in requests[1][1]["messages"][-1]["content"]
    assert not (tmp_path / "main.ui").exists()

    assert panel.done_buttons.get_visible()
    dialog = panel.review_request()
    assert dialog.list.get_row_at_index(0).change.text == "New screen"
    dialog.keep_button.emit("clicked")
    assert project.get_ui_list()
    panel.review_request().reject_button.emit("clicked")
    assert project.history_index == before and not project.get_ui_list()
    assert not panel.done_buttons.get_visible()


def test_undo_keeps_what_the_user_did(service, tmp_path):
    assistant.save_settings(f"{service}/v1", "some-model", "")
    project, panel = window.project, window.workbench.agent_panel
    ui = project.add_ui(f"{project.dirname}/mixed.ui")

    def run(user_change=None):
        answers.extend([
            {"role": "assistant", "tool_calls": [tool_call("object_add", ui="mixed.ui", type="GtkWindow", name=name)]}
            for name in ["first", "second"]
        ])
        answers.append({"role": "assistant", "content": "Done."})
        panel.text.get_buffer().set_text("Add two windows")
        panel.send()
        wait(lambda: panel.steps)
        if user_change:
            user_change()
        wait(lambda: panel.assistant is None)

    def get_names():
        return [ui.get_item(i).name for i in range(ui.get_n_items())]

    # Everything the request did, and only that
    run()
    assert get_names() == ["first", "second"]
    panel.undo_request()
    assert get_names() == []

    # Something of the user in the middle of it stays, with what was done before it
    run(lambda: project.add_object(ui.ui_id, "GtkWindow", "mine"))
    assert get_names() == ["first", "mine", "second"] and panel.done_buttons.get_visible()
    panel.undo_request()
    assert get_names() == ["first", "mine"]
    assert "your last change" in panel.answer.get_label()

    # After it there is nothing to take back without losing it
    project.undo()
    project.undo()
    run()
    project.add_object(ui.ui_id, "GtkWindow", "mine")
    panel.update()
    assert not panel.done_buttons.get_visible()


def test_off_means_off(service):
    assistant.save_settings(f"{service}/v1", "some-model", "")
    panel = window.workbench.agent_panel
    panel.text.get_buffer().set_text("Add a window")
    state.save_settings(enabled=False)
    panel.update()
    assert panel.title.get_label() == "Agents paused" and panel.send_button.get_label() == "Turn on…"

    done = []
    running = assistant.AakaarAssistant(window.project, "Add", "", None, lambda answer, error: done.append(error))
    running.start()
    wait(lambda: done)
    assert done == ["Agents were turned off"] and not requests


def test_status_is_only_connected_when_it_is(service):
    from aakaar.app.aakaar_agent_common import AgentStatus

    # Nobody is there
    assistant.save_settings("http://127.0.0.1:9/v1", "some-model", "")
    assert AgentStatus().kind == "ready"
    assistant.check_service(0)
    wait(lambda: AgentStatus().kind == "unreachable")

    assistant.save_settings(f"{service}/v1", "some-model", "")
    assert AgentStatus().kind == "ready"
    assistant.check_service(0)
    wait(lambda: AgentStatus().kind == "connected")
    assert not requests

    # With an agent too, both are named and both can be used
    server = state.ServerStatus("/tmp")
    server.update(client="Tester")
    server.add_activity("object_add", {"name": "search"}, window.project.filename)
    server.add_activity("object_add", {"name": "other"}, "/tmp/other.aakaar")
    panel = window.workbench.agent_panel
    panel.steps = []
    panel.update()
    assert panel.title.get_label() == "Connected to Tester, some-model"
    assert panel.copy_button.get_visible() and panel.send_button.get_label() == "Do it"
    # The list is about this project only once it is what the agent works on
    assert [step["name"] for step in panel.activity.steps] == []
    server.add_activity("object_add", {"name": "here"}, window.project.filename)
    panel.update()
    assert panel.activity.steps[0]["name"] == "here"
    server.close()


def test_strange_addresses_and_answers(service):
    for url in ["http://[::1/v1", "http://localhost:port/v1", "http://a b/v1", f"{service}/nothing\u00e9"]:
        with pytest.raises(assistant.ServiceError):
            assistant.chat(url, "", "m", [], timeout=2)
    with pytest.raises(assistant.ServiceError, match="characters"):
        assistant.chat(f"{service}/v1", "k\u20acy", "m", [])

    # Something which does not talk HTTP
    import socket
    listener = socket.create_server(("127.0.0.1", 0))

    def answer():
        connection = listener.accept()[0]
        connection.recv(4096)
        connection.sendall(b"220 mail ready\r\n")
        connection.close()

    threading.Thread(target=answer, daemon=True).start()
    with pytest.raises(assistant.ServiceError, match="Can not reach"):
        assistant.chat(f"http://127.0.0.1:{listener.getsockname()[1]}/v1", "", "m", [], timeout=5)
    listener.close()


def test_the_key_is_not_sent_elsewhere(service):
    with pytest.raises(assistant.ServiceError):
        assistant.chat(f"{service}/moved", "secret", "m", [])
    assert len(requests) == 1
    with pytest.raises(assistant.ServiceError):
        assistant.chat("http://example.com/v1", "secret", "m", [])
    with pytest.raises(assistant.ServiceError):
        assistant.check_url("file:///etc/passwd", "")


def test_the_key_is_not_written_to_a_file(service, tmp_path):
    assert not assistant.save_settings(f"{service}/v1", "m", "secret")
    assert "secret" not in (tmp_path / "config" / "aakaar" / "ai.json").read_text()
    assistant.forget_settings()
    assert not assistant.is_configured()


def test_only_changes_are_remembered():
    assert state.summarize("project_tree", {}) is None
    step = state.summarize("property_set", {"object": "save", "property": "label", "value": "private"})
    assert step["object"] == "save" and "value" not in step


def test_the_panel_takes_the_place_of_the_properties(service):
    bench = window.workbench
    bench.agent_button.set_active(True)
    assert not bench.inspector.get_visible()
    bench.preview = True
    bench.preview = False
    assert not bench.inspector.get_visible()
    bench.agent_button.set_active(False)
    assert bench.inspector.get_visible()
