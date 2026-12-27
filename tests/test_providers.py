# SPDX-FileCopyrightText: Aakaar developers
# SPDX-License-Identifier: LGPL-2.1-only
"""Choosing a service and one of its models"""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from gi.repository import GLib, Gtk

from aakaar import aakaar_assistant as assistant
from aakaar import aakaar_messages as messages
from aakaar import aakaar_providers as providers
from aakaar.aakaar_providers import AakaarProvider, find_provider, get_providers, read_models
from aakaar.app import aakaar_agent_dialog
from aakaar.app.aakaar_agent_dialog import CUSTOM, AakaarAgentDialog
from aakaar.app.aakaar_service_button import AakaarServiceButton


class Service(BaseHTTPRequestHandler):
    """Has two models for whoever has the key"""

    def answer(self, code, data):
        self.send_response(code)
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

    def do_GET(self):
        self.server.requests.append((self.path, dict(self.headers)))
        if not self.path.startswith("/v1/"):
            self.answer(404, {})
        elif self.headers.get("Authorization") != "Bearer secret":
            self.answer(401, {"error": "Who are you?"})
        else:
            self.answer(200, {"data": [{"id": "small"}, {"id": "large", "name": "Large One"}, {"id": "text-embedding-3"}]})

    def do_POST(self):
        self.server.requests.append((self.path, dict(self.headers)))
        self.rfile.read(int(self.headers["Content-Length"]))
        self.answer(200, {"choices": [{"message": {"role": "assistant", "content": "OK"}}]})

    def log_message(self, *args):
        pass


@pytest.fixture(autouse=True)
def no_keyring(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(assistant, "Secret", None)
    monkeypatch.setattr(assistant, "_session_keys", {})


@pytest.fixture
def service():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Service)
    server.requests = []
    server.url = f"http://127.0.0.1:{server.server_address[1]}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()


def wait_for(condition, seconds=10):
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end
        GLib.MainContext.default().iteration(False)
        time.sleep(0.001)


def get_titles(page):
    return [row.choice.title for row in page.get_rows()]


def test_list_of_providers():
    found = get_providers()
    names = [provider.name for provider in found]
    assert names[0] == "OpenCode Go" and {"DeepSeek", "OpenAI", "OpenRouter", "Ollama", "LM Studio"} <= set(names)
    assert len(found) > 200 and len(set(names)) == len(names)
    for provider in found:
        assert provider.url == provider.url.strip().rstrip("/") and provider.host
        assert provider.url.startswith("http://localhost:" if provider.is_local else "https://"), provider
        if provider.blank:
            with pytest.raises(assistant.ServiceError, match=provider.blank):
                assistant.check_url(provider.url, "secret")
        else:
            assistant.check_url(provider.url, "secret")
    assert find_provider("https://api.deepseek.com").name == "DeepSeek" and find_provider("https://example.com") is None


@pytest.mark.parametrize("model, is_shown", [
    ({"id": "a"}, True),
    ({"id": "a", "type": "chat"}, True),
    ({"id": "a", "type": "openai/chat-completions"}, True),
    ({"id": "a", "type": "openai/responses/submit"}, False),
    ({"id": "a", "type": "embedding"}, False),
    ({"id": "text-embedding-3-small"}, False),
    ({"id": "whisper-1"}, False),
    ({"id": "a:batch"}, False),
    ({"id": "a", "api": {"chat-completions": {}}}, True),
    ({"id": "a", "api": {"messages": {}}}, True),
    ({"id": "a", "api": {"responses": {}}}, False),
    ({"id": "a", "supported_endpoints": ["/v1/messages"]}, True),
    ({"id": "a", "supported_endpoints": ["/v1/embeddings"]}, False),
    ({"id": "a", "supported_endpoints": []}, True),
    ({"id": "a", "api": {}}, True),
    ({"id": "a", "capabilities": {"tools": {"supported": False}}}, False),
    ({"id": "a", "capabilities": {"function_calling": False}}, False),
    ({"id": "a", "capabilities": {"function_calling": True}}, True),
    ({"id": "a", "capabilities": ["chat"]}, True),
    ({"id": "a", "supported_parameters": ["temperature"]}, False),
    ({"id": "a", "supported_parameters": ["tools"]}, True),
])
def test_only_models_which_can_be_used(model, is_shown):
    found = read_models(json.dumps({"data": [model, {"id": "other", "type": "chat"}]}))
    assert (model["id"] in [m.id for m in found]) == is_shown


def test_strange_lists_of_models():
    # Without a frame, twice, something else in it, and names which are none
    data = [{"id": "b"}, {"id": "a", "name": "Zed"}, {"id": "b"}, {"name": "x"}, "y", {"id": 3}, {"id": "c", "name": 3}]
    assert [(model.id, model.name) for model in read_models(json.dumps(data))] == [("b", "b"), ("c", "c"), ("a", "Zed")]
    # All rather than none
    assert [model.id for model in read_models('{"data": [{"id": "embed"}]}')] == ["embed"]
    for text in ["", "<html>", "{}", '{"data": 3}', "3"]:
        with pytest.raises(ValueError):
            read_models(text)


@pytest.mark.parametrize("model, efforts", [
    ({}, None),
    ({"capabilities": {"reasoning": {"supported": True, "effort": ["max", "low", "high"]}}}, ("low", "high", "max")),
    ({"capabilities": {"reasoning": {"supported": False}}}, ()),
    ({"reasoning": {"supported_efforts": ["high", "none", "strange"]}}, ("none", "high")),
    ({"reasoning_options": [{"type": "toggle"}, {"type": "effort", "values": ["low", "medium"]}]}, ("low", "medium")),
    ({"reasoning_efforts": ["low"]}, ("low",)),
    ({"reasoning_efforts": None, "reasoning": True, "capabilities": ["reasoning"]}, None),
    ({"supported_parameters": ["tools"]}, ()),
    ({"supported_parameters": ["tools", "reasoning"]}, None),
    ({"capabilities": {"effort": {"supported": True, "low": {"supported": True}, "max": {"supported": False}},
                       "thinking": {"types": {"disabled": {"supported": True}}}}}, ("none", "low")),
    ({"capabilities": {"effort": {"supported": True, "low": {"supported": True}, "xhigh": None},
                       "thinking": {"types": {"disabled": {"supported": False}}}}}, ("low",)),
])
def test_efforts_of_a_model(model, efforts):
    assert read_models(json.dumps({"data": [{"id": "a", **model}]}))[0].efforts == efforts


def test_other_address_of_a_model():
    def get(address):
        data = {"data": [{"id": "a", "api": {"messages": {"base_url": address}}}]}
        return read_models(json.dumps(data), "https://example.com/openai/v1")[0]

    assert get("https://example.com/anthropic/v1/").url == "https://example.com/anthropic/v1"
    assert get("https://example.com/anthropic/v1/").protocol == "messages"
    # The key would go there
    for address in ["https://evil.com/v1", "http://example.com/v1", "https://example.com.evil.com/v1", None, 3]:
        assert get(address).url == ""


TOOLS = [{"type": "function", "function": {"name": "look", "description": "Looks", "parameters": {"type": "object"}}}]


def test_messages_interface():
    thought = {"type": "thinking", "thinking": "Hm", "signature": "x"}
    data = {"stop_reason": "tool_use", "content": [
        thought, {"type": "text", "text": "I look"}, {"type": "tool_use", "id": "1", "name": "look", "input": {"a": 1}},
        {"type": "tool_use", "id": "2", "name": "look", "input": {}},
    ]}
    answer = messages.read_answer(json.dumps(data))
    assert answer["content"] == "I look" and assistant.get_thinking(answer) == "Hm"
    assert [json.loads(call["function"]["arguments"]) for call in answer["tool_calls"]] == [{"a": 1}, {}]

    picture = {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}}
    body = messages.get_body("m", [
        {"role": "system", "content": "Be nice"},
        {"role": "user", "content": "before"},
        {"role": "assistant", "content": "done"},
        {"role": "user", "content": [{"type": "text", "text": "Look"}, picture]},
        answer,
        {"role": "tool", "tool_call_id": "1", "content": "one"},
        {"role": "tool", "tool_call_id": "2", "content": "two"},
    ], TOOLS, "high")
    assert body["system"] == "Be nice" and body["max_tokens"] > 1000 and body["output_config"] == {"effort": "high"}
    assert body["tools"] == [{"name": "look", "description": "Looks", "input_schema": {"type": "object"}}]
    assert [message["role"] for message in body["messages"]] == ["user", "assistant", "user", "assistant", "user"]
    assert body["messages"][2]["content"][1]["source"] == {"type": "base64", "media_type": "image/png", "data": "AAAA"}
    # As it was, with what was thought, and all results in one message
    assert body["messages"][3]["content"] == data["content"]
    assert [block["tool_use_id"] for block in body["messages"][4]["content"]] == ["1", "2"]

    ask = [{"role": "user", "content": "x"}]
    assert not {"thinking", "output_config", "tools", "system"} & set(messages.get_body("m", ask))
    assert messages.get_body("m", ask, effort="none")["thinking"] == {"type": "disabled"}
    assert messages.get_body("m", ask, shows_thinking=True)["thinking"]["display"] == "summarized"
    assert messages.get_body("m", ask, max_tokens=500)["max_tokens"] == 500


def test_headers():
    def get(url, path, key="secret", conversation=None, protocol="chat"):
        return assistant._get_headers(url, key, path, conversation, protocol)

    headers = get("https://api.example.com/v1", "/models")
    assert headers["Authorization"] == "Bearer secret" and headers["User-Agent"].startswith("Aakaar/")
    assert not {"x-opencode-session", "x-api-key"} & set(headers)
    url = find_provider("https://opencode.ai/inference/go/openai/v1").url
    assert get(url, "/chat/completions", conversation="talk")["x-opencode-session"] == "talk"
    assert get(url, "/chat/completions")["x-opencode-session"]
    url = "https://api.anthropic.com/v1"
    for headers in [get(url, "/models"), get(url, "/messages", protocol="messages")]:
        assert headers["x-api-key"] == "secret" and "Authorization" not in headers and headers["anthropic-version"]
    assert get(url, "/chat/completions")["Authorization"] == "Bearer secret"
    assert "Authorization" not in get("http://localhost:1/v1", "/models", key="")


def test_search():
    page = AakaarAgentDialog().provider_page
    titles = get_titles(page)
    assert titles[0] == "OpenCode Go" and titles[-1] == "Custom" and len(titles) == len(get_providers()) + 1
    assert page.list.get_row_at_index(0).get_header().get_label() == "Popular"
    page.search.set_text("deepS")
    assert "DeepSeek" in get_titles(page) and "OpenAI" not in get_titles(page)
    # Any word, also of the address
    page.search.set_text("qwen aliyun")
    assert get_titles(page) == ["Alibaba Cloud (Qwen)", "Custom"]
    # There is always a way
    page.search.set_text("something else")
    assert get_titles(page) == ["Custom"]


def test_choose_provider_key_and_model(service, monkeypatch):
    mine = AakaarProvider("Mine", f"{service.url}/v1", "popular")
    listless = AakaarProvider("Listless", f"{service.url}/other", "more")
    monkeypatch.setattr(aakaar_agent_dialog, "get_providers", lambda: [mine, listless])
    monkeypatch.setattr(aakaar_agent_dialog, "find_provider", lambda url: mine if url == mine.url else None)
    dialog = AakaarAgentDialog()
    assert not dialog.key_row.get_sensitive() and not dialog.model_row.get_sensitive()
    dialog.test_button.emit("clicked")
    assert dialog.provider_row.has_css_class("error") and dialog.result_label.get_label() == "Choose a provider first"

    dialog.provider_row.emit("activated")
    assert dialog.navigation.get_visible_page() is dialog.provider_page
    dialog.provider_page.search.set_text("mine")
    dialog.provider_page.search.emit("activate")
    assert dialog.provider is mine and dialog.provider_row.get_subtitle() == "Mine"
    assert dialog.navigation.get_visible_page() is not dialog.provider_page
    # Its address is known
    assert not dialog.url_row.get_visible() and dialog.key_row.get_sensitive()
    assert not service.requests

    dialog.model_row.emit("activated")
    page = dialog.model_page
    assert dialog.navigation.get_visible_page() is page and page.spinner.get_visible()
    wait_for(lambda: not page.spinner.get_visible())
    assert "Mine needs a key." in page.message.get_label() and "Who are you?" in page.message.get_label()
    dialog.navigation.pop()

    dialog.key_row.set_text("secret")
    dialog.key_row.emit("entry-activated")
    wait_for(lambda: not page.spinner.get_visible())
    assert get_titles(page) == ["Large One", "small"]
    page.search.set_text("larg")
    assert get_titles(page) == ["Large One", "Use “larg”"]
    page.search.emit("activate")
    assert dialog.model.id == "large" and dialog.model_row.get_subtitle() == "large"

    dialog.test_button.emit("clicked")
    wait_for(lambda: dialog.result.has_css_class("success"))
    settings = assistant.load_settings()
    assert (settings["url"], settings["model"], settings["name"]) == (mine.url, "large", "Mine")
    # It is there again the next time
    again = AakaarAgentDialog()
    assert (again.provider, again.model.id, again.key_row.get_text()) == (mine, "large", "secret")

    # The answer is kept, and asked for again with another key
    n = len(service.requests)
    dialog.model_row.emit("activated")
    assert get_titles(page) == ["Large One", "small"] and len(service.requests) == n
    dialog.navigation.pop()

    # The key belongs to the other service
    dialog._on_provider_chosen(listless)
    assert not dialog.key_row.get_text() and not dialog.model
    dialog.model_row.emit("activated")
    wait_for(lambda: not page.spinner.get_visible())
    assert "Listless does not say which models it has" in page.message.get_label()
    assert "Authorization" not in service.requests[-1][1]
    page.search.set_text("my-model")
    page.search.emit("activate")
    assert dialog.model.id == "my-model"


def test_own_address(service):
    dialog = AakaarAgentDialog()
    dialog._on_provider_chosen(CUSTOM)
    assert dialog.provider_row.get_subtitle() == "Custom" and dialog.url_row.get_visible()
    dialog.model_row.emit("activated")
    assert dialog.url_row.has_css_class("error") and dialog.navigation.get_visible_page() is not dialog.model_page
    dialog.url_row.set_text(f"{service.url}/v1/")
    dialog.key_row.set_text("secret")
    dialog.model_row.emit("activated")
    wait_for(lambda: not dialog.model_page.spinner.get_visible())
    assert get_titles(dialog.model_page) == ["Large One", "small"]

    # An address with a part only the user knows
    provider = next(provider for provider in get_providers() if provider.blank)
    dialog._on_provider_chosen(provider)
    assert dialog.url_row.get_visible() and provider.blank in dialog.url_row.get_text()
    dialog.model_row.emit("activated")
    assert provider.blank in dialog.result_label.get_label()


def test_slow_answer_of_another_service(monkeypatch):
    go_on = threading.Event()

    def get_models(url, key, protocol, timeout=30):
        if "deepseek" in url:
            go_on.wait(10)
            return [providers.AakaarModel("late", "late")]
        return [providers.AakaarModel("fast", "fast")]

    monkeypatch.setattr(assistant, "get_models", get_models)
    dialog = AakaarAgentDialog()
    dialog._on_provider_chosen(find_provider("https://api.deepseek.com"))
    dialog.model_row.emit("activated")
    dialog.navigation.pop()
    dialog._on_provider_chosen(find_provider("https://api.openai.com/v1"))
    dialog.model_row.emit("activated")
    wait_for(lambda: get_titles(dialog.model_page) == ["fast"])
    go_on.set()
    wait_for(lambda: len(dialog._models) == 2)
    assert get_titles(dialog.model_page) == ["fast"]


def test_requests_which_belong_together(tmp_path):
    first = assistant.Exchange("a", "a")
    assert first.conversation is None
    first.conversation = "talk"

    class Project:
        filename = str(tmp_path / "app.aakaar")
        history_index = history_index_version = 0

    assert assistant.AakaarAssistant(Project, "b", None, None, [first]).conversation == "talk"
    assert assistant.AakaarAssistant(Project, "b", None, None).conversation not in (None, "talk")


def test_a_request_with_the_messages_interface(tmp_path):
    """Two rounds: a tool is called, then the answer"""
    from aakaar import AakaarProject

    asked = []

    class Messages(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            asked.append((self.path, {name.lower(): value for name, value in self.headers.items()}, body))
            if len(asked) == 1:
                blocks = [{"type": "thinking", "thinking": "A window is needed", "signature": "s"},
                          {"type": "tool_use", "id": "1", "name": "ui_add", "input": {"filename": "main.ui"}}]
            else:
                blocks = [{"type": "text", "text": "Added a screen."}]
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"content": blocks, "stop_reason": "end_turn"}).encode())

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Messages)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}"
    assistant.save_settings(f"{url}/openai/v1", "m", "secret", protocol="messages", effort="low", model_url=f"{url}/other/v1")
    project = AakaarProject(target_tk="gtk-4.0", filename=str(tmp_path / "app.aakaar"))
    project.save()
    project.history_enabled = True
    done = []
    running = assistant.AakaarAssistant(project, "Add a screen", lambda *a: None, lambda *a: done.append(a))
    running.start()
    wait_for(lambda: done)
    server.shutdown()
    assert done == [("Added a screen.", None)] and running.thinking == ["A window is needed"]
    assert len(project.get_ui_list()) == 1
    path, headers, body = asked[1]
    assert path == "/other/v1/messages" and headers["x-api-key"] == "secret"
    assert body["output_config"] == {"effort": "low"} and body["messages"][1]["content"][0]["signature"] == "s"
    assert body["messages"][2]["content"][0]["type"] == "tool_result"
    assert assistant.is_reached()


def test_several_services(tmp_path):
    first, second, third = [("https://a.com/v1", "one"), ("https://b.com/v1", "two"), ("https://b.com/v1", "three")]
    # As older versions wrote it
    path = tmp_path / "config" / "aakaar" / "ai.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"url": first[0], "model": first[1]}))
    assert assistant.load_settings()["model"] == "one" and assistant.load_settings()["protocol"] == "chat"

    assistant.save_settings(*second, "key b", name="B")
    assistant.save_settings(*third, "key b", efforts=("low", "max"))
    assert [service["model"] for service in assistant.list_services()] == ["one", "two", "three"]
    assert assistant.load_settings()["model"] == "three" and json.loads(path.read_text())["model"] == "three"
    assistant.use_service(*second)
    assistant.set_effort("high")
    assert [service["effort"] for service in assistant.list_services()] == ["", "high", ""]
    # The same one is changed and not added
    assistant.save_settings(*second, "key b", name="New")
    assert len(assistant.list_services()) == 3 and assistant.load_settings()["name"] == "New"

    # A key goes with the last one which needs it
    assert assistant.load_key(first[0]) == "" and assistant.load_key(second[0]) == "key b"
    assistant.remove_service(*first)
    assert assistant.load_settings()["model"] == "two"
    assistant.remove_service(*second)
    assert assistant.load_settings()["model"] == "three" and assistant.load_key(third[0]) == "key b"
    assistant.remove_service(*third)
    assert not assistant.is_configured() and assistant.load_key(third[0]) == "" and not path.exists()

    for text in ["[]", "3", "{", '{"services": 3}', '{"services": [3, {"url": 1}], "used": "x"}', '{"services": []}']:
        path.write_text(text)
        assert not assistant.is_configured() and assistant.list_services() == []


def test_change_the_model_in_the_dialog():
    assistant.save_settings("https://api.deepseek.com", "one", "key 1", name="DeepSeek", efforts=["low", "max"])
    assistant.save_settings("https://example.com/v1", "two", "key 2", protocol="messages", efforts=[])
    dialog = AakaarAgentDialog()
    assert [row.get_title() for row in dialog._service_rows] == ["one", "two"]
    assert [row.check.get_active() for row in dialog._service_rows] == [False, True]
    assert dialog.provider is CUSTOM and dialog.protocol_row.get_selected() == 1 and dialog.key_row.get_text() == "key 2"
    # It does not think
    assert not dialog.effort_row.get_visible()

    dialog._service_rows[0].check.set_active(True)
    assert assistant.load_settings()["model"] == "one"
    assert dialog.provider.name == "DeepSeek" and dialog.key_row.get_text() == "key 1" and dialog.effort_row.get_visible()
    assert [item.get_string() for item in dialog.effort_row.get_model()] == ["Default", "Low", "Maximum"]

    # The key of a service which was set up is known, the one of another is not used
    dialog._on_provider_chosen(find_provider("https://api.openai.com/v1"))
    assert dialog.key_row.get_text() == ""
    dialog._on_provider_chosen(find_provider("https://api.deepseek.com"))
    assert dialog.key_row.get_text() == "key 1"

    dialog._service_rows[0].remove.emit("clicked")
    assert [row.get_title() for row in dialog._service_rows] == ["two"] and assistant.load_settings()["model"] == "two"


def test_change_the_model_in_the_chat():
    button = AakaarServiceButton()
    assert not button.get_visible()
    assistant.save_settings("https://a.com/v1", "maker/one", "", name="A")
    assistant.save_settings("https://b.com/v1", "two", "", efforts=["none", "high"])
    window = Gtk.Window(child=button)
    window.present()
    button.update()
    assert button.get_visible() and button.label.get_label() == "two"
    button.popup()
    wait_for(button.services.get_first_child)

    def get_checks(box):
        return list(box.observe_children())

    changed = []
    button.connect("changed", changed.append)
    assert len(get_checks(button.services)) == 2 and len(get_checks(button.efforts)) == 3
    get_checks(button.efforts)[2].set_active(True)
    assert assistant.load_settings()["effort"] == "high" and button.label.get_label() == "two · High"
    get_checks(button.services)[0].set_active(True)
    assert assistant.load_settings()["model"] == "maker/one" and button.label.get_label() == "one"
    # Nobody knows what it can do, so the usual ones are there
    assert len(get_checks(button.efforts)) == 4 and len(changed) == 2
    window.destroy()


def test_servers_on_this_computer(service, monkeypatch):
    there = AakaarProvider("There", f"{service.url}/v1", "local")
    # Something else at the same place
    other = AakaarProvider("Other", f"{service.url}/other", "local")
    away = AakaarProvider("Away", "http://127.0.0.1:9/v1", "local")
    hosted = AakaarProvider("Hosted", "https://example.com/v1", "popular")
    monkeypatch.setattr(aakaar_agent_dialog, "get_providers", lambda: [hosted, there, other, away])
    dialog = AakaarAgentDialog()
    assert get_titles(dialog.provider_page) == ["Hosted", "There", "Other", "Away", "Custom"]
    dialog.provider_row.emit("activated")
    wait_for(lambda: dialog._local)
    # What is there comes first
    assert get_titles(dialog.provider_page) == ["There", "Other", "Away", "Hosted", "Custom"]
    # It wants a key
    assert "Running" in dialog.provider_page.get_rows()[0].choice.subtitle
    monkeypatch.setattr(assistant, "get_models", lambda url, *args, **kwargs: (
        [providers.AakaarModel("a", "a")] * 2 if url == there.url else None
    ))
    dialog._find_local()
    wait_for(lambda: "2 models" in dialog.provider_page.get_rows()[0].choice.subtitle)
    assert set(dialog._local) == {there}
    assert {path for path, _headers in service.requests} == {"/v1/models", "/other/models"}


def test_effort_which_is_not_known(monkeypatch):
    def request(*args, **kwargs):
        error = assistant.ServiceError("Bad request")
        error.code = 400
        raise error

    monkeypatch.setattr(assistant, "_request", request)
    with pytest.raises(assistant.ServiceError, match="effort"):
        assistant.chat("http://localhost:1/v1", "", "m", [], effort="max")
    with pytest.raises(assistant.ServiceError, match="^Bad request$"):
        assistant.chat("http://localhost:1/v1", "", "m", [])
