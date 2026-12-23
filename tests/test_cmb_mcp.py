#!/usr/bin/pytest
#
# Tests for the MCP server (no display needed)
#

import os
import sys
import json
import subprocess

import pytest
from lxml import etree

from cambalache import config
from cambalache.cmb_mcp_server import McpServer
from cambalache.cmb_mcp_tools import TOOLS, CmbAgentSession, ToolError

basedir = os.path.dirname(__file__)


@pytest.fixture
def session(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    session = CmbAgentSession(str(root))
    session.call("project_create", {"path": "app/app.cmb"})
    session.call("ui_add", {"filename": "main.ui"})
    return session


def build_window(session):
    session.call("object_add", {"type": "GtkWindow", "name": "window"})
    session.call("object_add", {"type": "GtkBox", "name": "box", "parent": "window",
                                "properties": {"orientation": "vertical", "spacing": 6}})
    session.call("object_add", {"type": "GtkLabel", "name": "title", "parent": "box"})
    session.call("object_add", {"type": "GtkButton", "name": "save", "parent": "box"})


def names(session):
    def walk(nodes):
        for node in nodes:
            yield node["name"]
            yield from walk(node.get("children", []))

    return list(walk(session.call("project_tree", {})["uis"][0]["objects"]))


def exported(session):
    return etree.fromstring(session.call("export_ui", {})["xml"].encode())


def test_build_save_and_reload(session):
    build_window(session)
    session.call("property_set", {"object": "title", "property": "label", "value": "Hello", "translatable": True})
    session.call("property_set", {"object": "save", "property": "halign", "value": "center"})
    session.call("signal_add", {"object": "save", "signal": "clicked", "handler": "on_save_clicked"})
    session.call("project_save", {})

    path = os.path.join(session.root, "app", "main.ui")
    root = etree.parse(path).getroot()
    assert root.find(".//object[@id='title']/property[@name='label']").text == "Hello"
    assert root.find(".//object[@id='title']/property[@name='label']").get("translatable") == "yes"
    assert root.find(".//object[@id='save']/signal").get("handler") == "on_save_clicked"
    assert root.find(".//object[@id='box']/property[@name='orientation']").text == "vertical"

    other = CmbAgentSession(session.root)
    other.call("project_open", {"path": "app/app.cmb"})
    assert names(other) == ["window", "box", "title", "save"]


@pytest.mark.parametrize("name, arguments, message", [
    ("property_set", {"object": "box", "property": "spacing", "value": "wide"}, "needs a number"),
    ("property_set", {"object": "box", "property": "orientation", "value": "diagonal"}, "accepts"),
    ("property_set", {"object": "title", "property": "wrap", "value": "maybe"}, "true or false"),
    ("property_set", {"object": "title", "property": "nope", "value": "1"}, "has no property"),
    ("object_add", {"type": "GtkNope"}, "Unknown type"),
    ("object_add", {"type": "GtkWindow", "parent": "box"}, "can not be a child"),
    ("object_add", {"type": "GtkLabel", "name": "title"}, "already used"),
    ("object_add", {"type": "GtkLabel", "name": "other", "properties": {"xalign": "left"}}, "needs a number"),
    ("object_reparent", {"object": "window", "parent": "box"}, "can not be a child"),
    ("object_reparent", {"object": "box", "parent": "box"}, "inside itself"),
    ("signal_add", {"object": "save", "signal": "exploded", "handler": "x"}, "has no signal"),
    ("ui_add", {"filename": "../../escape.ui"}, "outside the allowed folder"),
    ("project_open", {"path": "/etc/passwd"}, "outside the allowed folder"),
    ("object_add", {}, "Missing arguments"),
])
def test_errors_change_nothing(session, name, arguments, message):
    build_window(session)
    before = session.call("export_ui", {})["xml"]
    index = session.project.history_index

    with pytest.raises(ToolError, match=message):
        session.call(name, arguments)

    assert session.call("export_ui", {})["xml"] == before
    assert session.project.history_index == index


def test_failure_in_the_middle_of_a_step_is_rolled_back(session, monkeypatch):
    build_window(session)
    before = names(session)

    def fail(*args):
        raise RuntimeError("boom")

    monkeypatch.setattr(session, "_property", fail)
    with pytest.raises(RuntimeError):
        session.call("object_add", {"type": "GtkLabel", "name": "extra", "parent": "box",
                                    "properties": {"label": "x"}})

    assert names(session) == before


def test_one_call_is_one_undo_step(session):
    build_window(session)
    session.call("object_add", {"type": "GtkLabel", "name": "extra", "parent": "box",
                                "properties": {"label": "x", "wrap": True}})
    session.call("undo", {})
    assert names(session) == ["window", "box", "title", "save"]
    session.call("redo", {})
    assert exported(session).find(".//object[@id='extra']/property[@name='label']").text == "x"


def test_move_and_remove(session):
    build_window(session)
    session.call("object_reorder", {"object": "save", "position": 0})
    assert names(session) == ["window", "box", "save", "title"]

    session.call("object_add", {"type": "GtkBox", "name": "inner", "parent": "box"})
    session.call("object_reparent", {"object": "title", "parent": "inner"})
    assert names(session) == ["window", "box", "save", "inner", "title"]

    session.call("object_remove", {"object": "inner"})
    assert names(session) == ["window", "box", "save"]
    session.call("undo", {})
    assert names(session) == ["window", "box", "save", "inner", "title"]


def test_discovery(session):
    assert "GtkButton" in session.call("type_list", {"query": "button"})["types"]
    assert "GtkWindow" not in session.call("type_list", {"parent_type": "GtkBox"})["types"]
    info = session.call("type_info", {"type": "GtkButton"})
    assert "clicked" in info["signals"]
    assert "center" in info["properties"]["halign"]["enum"]


def test_import(session):
    build_window(session)
    path = os.path.join(session.root, "other.ui")
    with open(path, "w") as fd:
        fd.write('<interface><object class="GtkLabel" id="imported"><property name="bogus">1</property>'
                 '<signal name="exploded" handler="h"/></object></interface>')

    result = session.call("import_ui", {"path": "other.ui"})
    assert "exploded" in " ".join(result["warnings"])
    # A file which was not fully understood must not be overwritten on save
    assert result["ui"] == "../other.cmb.ui"  # relative to the project folder
    # Unknown properties are kept as they are
    assert "bogus" in session.call("export_ui", {"ui": result["ui"]})["xml"]

    with open(os.path.join(session.root, "broken.ui"), "w") as fd:
        fd.write("<interface><object")
    with pytest.raises(ToolError, match="Could not parse"):
        session.call("import_ui", {"path": "broken.ui"})


def test_project_can_not_reference_files_outside_root(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    (tmp_path / "secret.ui").write_text("<interface/>")
    (root / "bad.cmb").write_text(
        '<?xml version="1.0" encoding="UTF-8" standalone="no"?>\n'
        '<!DOCTYPE cambalache-project SYSTEM "cambalache-project.dtd">\n'
        f'<cambalache-project version="{config.FILE_FORMAT_VERSION}" target_tk="gtk-4.0">\n'
        '  <ui filename="../secret.ui"/>\n'
        "</cambalache-project>\n"
    )
    session = CmbAgentSession(str(root))
    with pytest.raises(ToolError, match="outside the allowed folder"):
        session.call("project_open", {"path": "bad.cmb"})
    assert session.project is None


def test_protocol(tmp_path):
    server = McpServer(CmbAgentSession(str(tmp_path)), TOOLS, ToolError, "1")

    def request(method, params=None):
        return server.handle({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})

    assert request("initialize", {"protocolVersion": "2025-03-26"})["result"]["protocolVersion"] == "2025-03-26"
    assert server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    assert len(request("tools/list")["result"]["tools"]) == len(TOOLS)
    assert request("tools/call", {"name": "project_tree"})["result"]["isError"]
    assert request("nope")["error"]["code"] == -32601


def test_stdio_process(tmp_path):
    messages = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
         "params": {"name": "project_create", "arguments": {"path": "app.cmb"}}},
    ]
    result = subprocess.run(
        [sys.executable, os.path.join(basedir, "..", "tools", "cmb_mcp_server.py"), "--root", str(tmp_path)],
        input="".join(json.dumps(m) + "\n" for m in messages),
        capture_output=True,
        text=True,
        timeout=50,
    )

    # Nothing but protocol messages may reach stdout
    responses = [json.loads(line) for line in result.stdout.splitlines()]
    assert [r["id"] for r in responses] == [1, 2], result.stderr
    assert not responses[1]["result"]["isError"]
    assert os.path.exists(tmp_path / "app.cmb")


def test_blueprint_is_gtk4_only(tmp_path):
    session = CmbAgentSession(str(tmp_path))
    session.call("project_create", {"path": "old.cmb", "target": "gtk3"})
    session.call("ui_add", {"filename": "main.ui"})

    for name, arguments in [("export_ui", {"format": "blueprint"}), ("ui_add", {"filename": "other.blp"})]:
        with pytest.raises(ToolError, match="only supports GTK 4"):
            session.call(name, arguments)


def test_remaining_tools(session):
    build_window(session)

    session.call("property_set", {"object": "title", "property": "label", "value": "Hello"})
    session.call("property_unset", {"object": "title", "property": "label"})
    assert "label" not in session.call("object_info", {"object": "title"})["properties"]

    assert "row-span" not in session.call("object_info", {"object": "title"})["layout_properties_available"]
    session.call("object_add", {"type": "GtkGrid", "name": "grid", "parent": "box"})
    session.call("object_add", {"type": "GtkLabel", "name": "cell", "parent": "grid"})
    session.call("layout_property_set", {"object": "cell", "property": "column", "value": 1})
    assert session.call("object_info", {"object": "cell"})["layout"] == {"column": "1"}
    assert exported(session).find(".//object[@id='cell']/layout/property[@name='column']").text == "1"

    signal = session.call("signal_add", {"object": "save", "signal": "clicked", "handler": "on_save"})
    assert len(session.call("object_info", {"object": "save"})["signals"]) == 1
    session.call("signal_remove", {"object": "save", "signal_pk": signal["signal_pk"]})
    assert session.call("object_info", {"object": "save"})["signals"] == []
    session.call("undo", {})
    assert len(session.call("object_info", {"object": "save"})["signals"]) == 1

    session.call("object_rename", {"object": "title", "name": "heading"})
    assert "heading" in names(session)

    session.call("ui_add", {"filename": "second.ui"})
    session.call("ui_remove", {"ui": "second.ui"})
    assert [u["ui"] for u in session.call("project_tree", {})["uis"]] == ["main.ui"]
    session.call("undo", {})
    assert len(session.call("project_tree", {})["uis"]) == 2


def test_blueprint_round_trip(session):
    build_window(session)
    blueprint = session.call("export_ui", {"format": "blueprint"})["blueprint"]
    with open(os.path.join(session.root, "copy.blp"), "w") as fd:
        fd.write(blueprint.replace("Window window", "Window copy"))

    result = session.call("import_ui", {"path": "copy.blp"})
    xml = session.call("export_ui", {"ui": result["ui"]})["xml"]
    assert 'id="copy"' in xml and 'id="title"' in xml
