#!/usr/bin/pytest
#
# SPDX-License-Identifier: LGPL-2.1-only
#
# Requests in plain words, done by an AI service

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

    assert panel.undo_button.get_visible()
    panel.undo_request()
    assert project.history_index == before and not project.get_ui_list()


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
