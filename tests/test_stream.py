# SPDX-FileCopyrightText: Aakaar developers
# SPDX-License-Identifier: LGPL-2.1-only
"""Answers which are read while the model still writes them"""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from gi.repository import GLib, Gtk

from aakaar import AakaarProject
from aakaar import aakaar_assistant as assistant
from aakaar import aakaar_messages as messages
from aakaar import aakaar_stream as stream
from aakaar.aakaar_starters import fill_screen

from . import utils

app = window = None


class Service(BaseHTTPRequestHandler):
    """server.answers has a function for each request, which gets this and writes the answer"""

    def do_GET(self):
        self.start("application/json")
        self.wfile.write(b"{}")

    def do_POST(self):
        self.server.requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.server.answers.pop(0)(self)

    def start(self, content_type="text/event-stream", code=200):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.end_headers()

    def send(self, *events):
        for event in events:
            self.wfile.write(f"data: {event if isinstance(event, str) else json.dumps(event)}\n\n".encode())
        self.wfile.flush()

    def log_message(self, *args):
        pass


@pytest.fixture(autouse=True)
def folders(tmp_path, monkeypatch):
    for name in ["CONFIG", "DATA", "CACHE"]:
        monkeypatch.setenv(f"XDG_{name}_HOME", str(tmp_path / name.lower()))
    monkeypatch.setattr(assistant, "Secret", None)
    assistant._without_stream.clear()


@pytest.fixture
def service():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Service)
    server.answers, server.requests = [], []
    server.url = f"http://127.0.0.1:{server.server_address[1]}/v1"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    assistant.save_settings(server.url, "some-model", "")
    yield server
    server.shutdown()


def delta(finish_reason=None, **values):
    return {"choices": [{"index": 0, "delta": values, "finish_reason": finish_reason}]}


def call(index, call_id=None, name=None, arguments=""):
    function = {"arguments": arguments, **({"name": name} if name else {})}
    return {"index": index, "function": function, **({"id": call_id, "type": "function"} if call_id else {})}


def read_chat(*events):
    parts = []
    lines = [f"data: {event if isinstance(event, str) else json.dumps(event)}\n".encode() for event in events]
    lines = [line for event in lines for line in (event, b"\r\n")]
    message = stream.read_chat(stream.read_events(lines), lambda *part: parts.append(part))
    return message, parts


def wait(condition, seconds=20):
    end = time.time() + seconds
    while not condition():
        assert time.time() < end
        GLib.MainContext.default().iteration(False)
        time.sleep(0.001)


# Putting it together


def test_an_answer_in_parts():
    message, parts = read_chat(
        {"choices": [], "prompt_filter_results": []},
        delta(role="assistant", content="", refusal=None),
        delta(reasoning_content="A but"), delta(reasoning_content="ton."), delta(content="I "), delta(content="look."),
        delta(tool_calls=[call(0, "a", "object_add", '{"type')]), delta(tool_calls=[call(0, arguments='": 1}')]),
        delta(tool_calls=[call(1, "b", "project_tree")]), delta("tool_calls"), {"choices": [], "usage": {}}, "[DONE]",
    )
    assert message == {
        "role": "assistant", "content": "I look.", "reasoning_content": "A button.",
        "tool_calls": [
            {"id": "a", "type": "function", "function": {"name": "object_add", "arguments": '{"type": 1}'}},
            {"id": "b", "type": "function", "function": {"name": "project_tree", "arguments": "{}"}},
        ],
    }
    assert parts == [("thinking", "A but"), ("thinking", "ton."), ("text", "I "), ("text", "look."),
                     ("call", "object_add"), ("call", ""), ("call", "project_tree")]
    assert assistant.get_thinking(message) == "A button."


def test_services_do_it_in_different_ways():
    # The name and id again in each part, and the same place for all calls
    message, _parts = read_chat(
        delta(tool_calls=[call(0, "a", "one", "{")]), delta(tool_calls=[call(0, "a", "one", "}")]),
        delta("stop", tool_calls=[call(0, "b", "two", "{}")]),
    )
    calls = [(item["id"], item["function"]["name"], item["function"]["arguments"]) for item in message["tool_calls"]]
    assert calls == [("a", "one", "{}"), ("b", "two", "{}")]

    # What nobody here knows is still sent back, some do not go on without it
    signed = {**call(0, "a", "one", "{}"), "extra_content": {"google": {"thought_signature": "s"}}}
    message, _parts = read_chat(
        delta(reasoning="Hm", reasoning_details=[{"type": "reasoning.text", "index": 0, "text": "H"}]),
        delta(reasoning="m", reasoning_details=[{"type": "reasoning.text", "index": 0, "text": "m"}]),
        delta(reasoning_details=[{"type": "reasoning.text", "index": 0, "signature": "x"}]),
        delta(reasoning_details=[{"type": "reasoning.encrypted", "index": 1, "data": "y"}]),
        delta("tool_calls", tool_calls=[signed]),
    )
    assert message["reasoning_details"] == [
        {"type": "reasoning.text", "index": 0, "text": "Hm", "signature": "x"},
        {"type": "reasoning.encrypted", "index": 1, "data": "y"},
    ]
    assert message["tool_calls"][0]["extra_content"] == {"google": {"thought_signature": "s"}}

    # A list with both kinds
    def think(text):
        return [{"type": "thinking", "thinking": [{"type": "text", "text": text}]}]

    message, parts = read_chat(delta(content=think("A")), delta(content=think("b")), delta("stop", content="Done"))
    assert message["content"] == [*think("Ab"), {"type": "text", "text": "Done"}]
    assert parts == [("thinking", "A"), ("thinking", "b"), ("text", "Done")]
    assert stream.split_content(message["content"]) == ("Ab", "Done")


def test_thoughts_between_marks():
    assert stream.split_content("<think>Hm") == ("Hm", "")
    assert stream.split_content("<think>\nHm\n</think>\n\nDone") == ("\nHm\n", "Done")
    assert stream.split_content("Use <think> here") == ("", "Use <think> here")
    assert stream.split_content(None) == ("", "")
    assert assistant.get_thinking({"content": "<think>Hm</think>Done"}) == "Hm"


def test_answers_which_go_wrong():
    with pytest.raises(stream.IncompleteError):
        read_chat(delta(content="I "))
    with pytest.raises(stream.StreamError, match="Too many") as error:
        read_chat(delta(content="I "), {"error": {"message": "Too many", "code": 429}})
    assert error.value.code == 429
    with pytest.raises(stream.StreamError, match="No memory"):
        read_chat({"error": "No memory"})
    with pytest.raises(ValueError):
        read_chat("<html>")


def test_the_messages_interface_in_parts():
    def event(kind, **values):
        return {"type": kind, **values}

    def part(index, kind, **values):
        return event("content_block_delta", index=index, delta={"type": kind, **values})

    events = [
        event("message_start", message={"content": []}),
        event("content_block_start", index=0, content_block={"type": "thinking", "thinking": "", "signature": ""}),
        part(0, "thinking_delta", thinking="A "), event("ping"), part(0, "thinking_delta", thinking="window"),
        part(0, "signature_delta", signature="s"), event("content_block_stop", index=0),
        event("content_block_start", index=1, content_block={"type": "text", "text": ""}),
        event("content_block_stop", index=1),
        event("content_block_start", index=2, content_block={"type": "tool_use", "id": "1", "name": "ui_add", "input": {}}),
        part(2, "input_json_delta", partial_json=""), part(2, "input_json_delta", partial_json='{"filename": '),
        part(2, "input_json_delta", partial_json='"a.ui"}'), event("something_new"),
        event("message_delta", delta={"stop_reason": "tool_use"}), event("message_stop"),
    ]
    parts = []
    message = messages.read_stream(events, lambda *part: parts.append(part))
    blocks = [{"type": "thinking", "thinking": "A window", "signature": "s"},
              {"type": "tool_use", "id": "1", "name": "ui_add", "input": {"filename": "a.ui"}}]
    # The same as when all of it comes at once
    assert message == messages.read_answer(json.dumps({"content": blocks, "stop_reason": "tool_use"}))
    assert ("thinking", "window") in parts and ("call", "ui_add") in parts

    with pytest.raises(stream.IncompleteError):
        messages.read_stream(events[:-2], lambda *part: None)
    # The call is not complete
    cut = [*events[:-4], event("message_delta", delta={"stop_reason": "max_tokens"}), event("message_stop")]
    assert messages.read_stream(cut, lambda *part: None)["is_cut"]


# With a service


def test_it_does_not_wait_for_the_end(service):
    is_read = threading.Event()

    def answer(handler):
        handler.start()
        handler.wfile.write(b": still here\n\n")
        handler.send(delta(content="One "))
        # The rest is only written once somebody has read the first part
        handler.send(delta("stop", content="two" if is_read.wait(10) else "late"), "[DONE]")

    service.answers.append(answer)
    message = assistant.chat(service.url, "", "m", [], timeout=20, on_part=lambda kind, text: is_read.set())
    assert message["content"] == "One two" and service.requests[0]["stream"] is True


def test_the_service_stops_too(service):
    is_reading, is_closed, is_stopped = threading.Event(), threading.Event(), threading.Event()

    def answer(handler):
        handler.start()
        try:
            for _i in range(2000):
                handler.send(delta(content="more "))
                time.sleep(0.005)
        except OSError:
            is_closed.set()

    service.answers.append(answer)

    def ask():
        with pytest.raises(assistant._Stopped):
            assistant.chat(service.url, "", "m", [], on_part=lambda *part: is_reading.set(), is_stopped=is_stopped.is_set)

    thread = threading.Thread(target=ask)
    thread.start()
    assert is_reading.wait(10) and not is_closed.is_set()
    is_stopped.set()
    assert is_closed.wait(5)
    thread.join(5)
    assert not thread.is_alive()


def test_services_which_only_answer_at_once(service):
    def at_once(handler):
        handler.start("application/json")
        handler.wfile.write(json.dumps({"choices": [{"message": {"content": "Hello"}}]}, indent=1).encode())

    def refuse(handler):
        handler.start("application/json", 400)
        handler.wfile.write(b'{"error": {"message": "You must be verified to stream this model", "param": "stream"}}')

    # It does not care that it was asked for something else
    service.answers.append(at_once)
    assert assistant.chat(service.url, "", "m", [], on_part=print)["content"] == "Hello"
    # It says no. The next time it is not asked again
    service.answers += [refuse, at_once, at_once]
    for _i in range(2):
        assert assistant.chat(service.url, "", "m", [], on_part=print)["content"] == "Hello"
    assert ["stream" in request for request in service.requests] == [True, True, False, False]
    assert assistant.is_reached()

    # Another reason is told
    service.answers.append(lambda handler: handler.start("application/json", 400))
    with pytest.raises(assistant.ServiceError, match="400"):
        assistant.chat(service.url, "", "other", [], on_part=print)


def test_an_error_in_the_middle(service):
    def fail(handler):
        handler.start()
        handler.send(delta(content="I "), {"error": {"message": "Overloaded", "type": "overloaded_error"}})

    def end(handler):
        handler.start()
        handler.send(delta(content="I "))

    service.answers += [fail, end]
    with pytest.raises(assistant.ServiceError, match="overloaded_error: Overloaded"):
        assistant.chat(service.url, "", "m", [], on_part=lambda *part: None)
    with pytest.raises(assistant.ServiceError, match="before the answer was complete"):
        assistant.chat(service.url, "", "m", [], on_part=lambda *part: None)


# In the panel


@pytest.fixture(scope="module")
def main_window():
    global app, window
    app, window = utils.aakaar_create_app("workbench")
    yield window
    utils.aakaar_destroy_app(app, window)


@pytest.fixture
def panel(main_window, service, tmp_path):
    path = tmp_path / "work" / "app.aakaar"
    path.parent.mkdir()
    project = AakaarProject(target_tk="gtk-4.0", filename=str(path))
    fill_screen(project.add_ui(str(path.parent / "app.ui")), "login")
    project.save()
    main_window.open_project(str(path), None)
    main_window.workbench.agent_button.set_active(True)
    yield main_window.workbench.agent_panel
    main_window.workbench.agent_button.set_active(False)
    main_window.project = None


def ask(panel, text="Change it"):
    panel.text.get_buffer().set_text(text)
    panel.send()


def test_the_panel_shows_it_live(service, panel):
    go_on = [threading.Event() for _i in range(3)]

    def first(handler):
        handler.start()
        handler.send(delta(reasoning_content="I look at "), delta(reasoning_content="the project."))
        go_on[0].wait(20)
        handler.send(delta(content="Let me see."), delta("tool_calls", tool_calls=[call(0, "a", "project_tree", "{}")]))

    def second(handler):
        handler.start()
        go_on[1].wait(20)
        handler.send(delta(content="All "))
        go_on[2].wait(20)
        handler.send(delta("stop", content="done."), "[DONE]")

    service.answers += [first, second]
    ask(panel)
    assert panel.status_row.get_visible() and panel.status.get_label() == "Working…"
    wait(lambda: panel.thinking.label.get_label() == "I look at the project.")
    assert panel.status.get_label() == "Thinking…" and panel.thinking.get_expanded() and panel.thinking.get_visible()
    assert not panel.answer.get_visible()

    # What it says between two steps is not lost
    go_on[0].set()
    wait(lambda: panel.thinking.label.get_label() == "I look at the project.\n\nLet me see.")
    assert panel.status.get_label() == "Working…"
    # Somebody does not want to see it
    panel.thinking.set_expanded(False)
    go_on[1].set()
    wait(lambda: panel.answer.get_label() == "All")
    assert panel.status.get_label() == "Writing…" and panel.answer.get_visible() and not panel.thinking.get_expanded()

    go_on[2].set()
    wait(lambda: panel.assistant is None)
    assert panel.answer.get_label() == "All done." and not panel.status_row.get_visible()
    assert panel.thinking.get_visible() and not panel.thinking.get_expanded()
    assert panel.exchanges[0].thinking == "I look at the project.\n\nLet me see."

    # The next time it stays closed, and the thoughts of before are still there
    service.answers.append(first)
    ask(panel)
    wait(lambda: panel.thinking.get_visible())
    assert not panel.thinking.get_expanded()
    before = panel.conversation.get_first_child()
    assert "All done." in [label.get_label() for label in utils.find_all(before, "GtkLabel")]
    thoughts = next(child for child in before.observe_children() if isinstance(child, Gtk.Expander))
    assert thoughts.label.get_label() == "I look at the project.\n\nLet me see." and not thoughts.get_expanded()
    panel.stop()


def test_stopping_keeps_what_was_said(service, panel):
    is_over = threading.Event()

    def answer(handler):
        handler.start()
        handler.send(delta(reasoning_content="Hm"), delta(content="I will"))
        is_over.wait(20)

    service.answers.append(answer)
    ask(panel)
    wait(lambda: panel.answer.get_label() == "I will")
    panel.stop()
    is_over.set()
    assert panel.answer.get_label() == "I will\n\nStopped." and panel.thinking.label.get_label() == "Hm"
    assert not panel.status_row.get_visible() and panel.assistant is None


def test_the_end_stays_in_view(service, panel):
    go_on = [threading.Event() for _i in range(2)]

    def answer(handler):
        handler.start()
        handler.send(delta(content="A line\n" * 150))
        go_on[0].wait(20)
        handler.send(delta(content="A line\n" * 150))
        go_on[1].wait(20)
        handler.send(delta("stop", content="End"), "[DONE]")

    def get_distance():
        adjustment = panel.scrolled.get_vadjustment()
        return adjustment.get_upper() - adjustment.get_page_size() - adjustment.get_value()

    adjustment = panel.scrolled.get_vadjustment()
    service.answers.append(answer)
    ask(panel)
    wait(lambda: adjustment.get_upper() > 1500 and get_distance() < 1)
    # Unless something else is read
    adjustment.set_value(100)
    upper = adjustment.get_upper()
    go_on[0].set()
    wait(lambda: adjustment.get_upper() > upper + 1000)
    end = time.time() + 0.3
    wait(lambda: time.time() > end)
    assert adjustment.get_value() == 100
    adjustment.set_value(adjustment.get_upper())
    go_on[1].set()
    wait(lambda: panel.assistant is None)
    wait(lambda: get_distance() < 1)
    assert panel.answer.get_label().endswith("End")
