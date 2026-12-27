#!/usr/bin/pytest
# SPDX-FileCopyrightText: Aakaar developers
# SPDX-License-Identifier: LGPL-2.1-only
#
# Tests for the MCP server (no display needed)
#

import base64
import io
import os
import sys
import json
import subprocess

import pytest
from lxml import etree

from aakaar import config
from aakaar.aakaar_db import AakaarDB
from aakaar.aakaar_mcp_server import McpServer
from aakaar.aakaar_mcp_tools import TOOLS, AakaarAgentSession, ToolError

basedir = os.path.dirname(__file__)


@pytest.fixture(autouse=True)
def config_home(tmp_path_factory, monkeypatch):
    # Server settings and status must not touch the real user configuration
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path_factory.mktemp("config")))


@pytest.fixture
def session(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    session = AakaarAgentSession(str(root))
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

    other = AakaarAgentSession(session.root)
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
    # What is special about it comes first, and in full
    assert info["signals"][:2] == ["activate", "clicked"] and "destroy" in info["signals"]
    assert "label" in info["properties"] and all(prop["from"] == "GtkButton" for prop in info["properties"].values())
    assert "halign" in info["inherited_properties"]["GtkWidget"] and "halign" not in info["properties"]
    assert len(json.dumps(info)) < 4000
    info = session.call("type_info", {"type": "GtkButton", "query": "halign"})
    assert "center" in info["properties"]["halign"]["enum"] and "inherited_properties" not in info


def test_menus_are_in_the_list(session):
    menus = ["(item)", "(menu)", "(section)", "(submenu)"]
    types = session.call("type_list", {"query": "menu"})["types"]
    assert [name for name in types if name.startswith("(")] == menus and "GtkMenuButton" in types
    assert [name for name in session.call("type_list", {})["types"] if name.startswith("(")] == menus
    assert not [name for name in session.call("type_list", {"query": "button"})["types"] if name.startswith("(")]
    assert "(item)" in session.call("type_list", {"parent_type": "(menu)"})["types"]

    menu = session.call("object_add", {"type": "(menu)", "name": "menu", "children": [
        {"type": "(section)", "children": [{"type": "(item)", "properties": {"label": "Open"}}]},
        {"type": "(item)", "properties": {"label": "Quit", "action": "app.quit"}},
    ]})
    assert [child["type"] for child in menu["children"]] == ["(section)", "(item)"]
    assert "app.quit" in session.call("export_ui", {})["xml"]


def test_import(session):
    build_window(session)
    path = os.path.join(session.root, "other.ui")
    with open(path, "w") as fd:
        fd.write('<interface><object class="GtkLabel" id="imported"><property name="bogus">1</property>'
                 '<signal name="exploded" handler="h"/></object></interface>')

    result = session.call("import_ui", {"path": "other.ui"})
    assert "exploded" in " ".join(result["warnings"])
    # A file which was not fully understood must not be overwritten on save
    assert result["ui"] == "../other.aakaar.ui"  # relative to the project folder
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
        '<!DOCTYPE aakaar-project SYSTEM "aakaar-project.dtd">\n'
        f'<aakaar-project version="{config.FILE_FORMAT_VERSION}" target_tk="gtk-4.0">\n'
        '  <ui filename="../secret.ui"/>\n'
        "</aakaar-project>\n"
    )
    session = AakaarAgentSession(str(root))
    with pytest.raises(ToolError, match="outside the allowed folder"):
        session.call("project_open", {"path": "bad.cmb"})
    assert session.project is None


def test_protocol(tmp_path):
    server = McpServer(AakaarAgentSession(str(tmp_path)), TOOLS, ToolError, "1")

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
        [sys.executable, os.path.join(basedir, "..", "tools", "aakaar_mcp_server.py"), "--root", str(tmp_path)],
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
    session = AakaarAgentSession(str(tmp_path))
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


def test_custom_data(session):
    build_window(session)
    assert "class" in session.call("type_info", {"type": "GtkButton"})["data"]["style"]["children"]

    style = session.call("data_add", {"object": "save", "key": "style"})["data"]
    added = session.call("data_add", {"object": "save", "key": "class", "parent": style,
                                      "args": {"name": "suggested-action"}})
    assert exported(session).find(".//object[@id='save']/style/class").get("name") == "suggested-action"
    assert session.call("object_info", {"object": "save"})["data"][0]["children"][0]["args"] == {
        "name": "suggested-action"
    }

    # One call is one step, including its arguments
    session.call("undo", {})
    assert exported(session).find(".//object[@id='save']/style/class") is None
    session.call("redo", {})
    assert exported(session).find(".//object[@id='save']/style/class").get("name") == "suggested-action"

    session.call("data_remove", {"object": "save", "data": added["data"]})
    assert exported(session).find(".//object[@id='save']/style/class") is None

    before = session.call("export_ui", {})["xml"]
    for arguments, message in [
        ({"key": "nope"}, "No data key"),
        ({"key": "style", "value": "x"}, "takes no value"),
        ({"key": "class", "parent": style, "args": {"colour": "red"}}, "has no argument"),
    ]:
        with pytest.raises(ToolError, match=message):
            session.call("data_add", {"object": "save", **arguments})
    assert session.call("export_ui", {})["xml"] == before


def test_custom_data_with_values(session):
    build_window(session)
    session.call("object_add", {"type": "GtkStringList", "name": "choices"})
    items = session.call("data_add", {"object": "choices", "key": "items"})["data"]
    for value in ("One", "Two"):
        session.call("data_add", {"object": "choices", "key": "item", "parent": items, "value": value})

    found = [item.text for item in exported(session).findall(".//object[@id='choices']/items/item")]
    assert found == ["One", "Two"]


def read(session, name):
    with open(os.path.join(session.root, "app", name)) as fd:
        return fd.read()


def test_template(session):
    build_window(session)
    with pytest.raises(ToolError, match="toplevel"):
        session.call("template_set", {"object": "title"})

    session.call("template_set", {"object": "window"})
    assert exported(session).find("template").get("class") == "window"
    assert session.call("project_tree", {})["uis"][0]["template"] == "window"

    session.call("undo", {})
    assert exported(session).find("template") is None
    session.call("redo", {})
    session.call("template_set", {})
    assert exported(session).find("template") is None


def test_css(session):
    build_window(session)
    session.call("css_add", {"filename": "style.css", "content": "label { color: red; }"})
    session.call("project_save", {})
    assert read(session, "style.css") == "label { color: red; }"

    session.call("css_set", {"css": "style.css", "content": "", "is_global": False, "uis": ["main.ui"]})
    info = session.call("css_info", {"css": "style.css"})
    assert (info["is_global"], info["uis"]) == (False, ["main.ui"])

    session.call("undo", {})
    info = session.call("css_info", {"css": "style.css"})
    assert (info["content"], info["is_global"], info["uis"]) == ("label { color: red; }", True, [])

    # An existing file is loaded, an empty new one can be saved
    with open(os.path.join(session.root, "app", "old.css"), "w") as fd:
        fd.write("box {}")
    session.call("css_add", {"filename": "old.css"})
    assert session.call("css_info", {"css": "old.css"})["content"] == "box {}"
    session.call("css_add", {"filename": "empty.css"})
    session.call("css_remove", {"css": "old.css"})
    session.call("project_save", {})
    assert read(session, "empty.css") == "" and read(session, "old.css") == "box {}"

    other = AakaarAgentSession(session.root)
    other.call("project_open", {"path": "app/app.cmb"})
    assert other.call("project_tree", {})["css"] == ["style.css", "empty.css"]

    for arguments in [{"filename": "../../out.css"}, {"filename": "style.css"}, {"filename": "style.txt"}]:
        with pytest.raises(ToolError):
            session.call("css_add", arguments)


def test_resources(session):
    build_window(session)
    bundle = "app.gresource.xml"
    session.call("resource_add", {"resource": bundle, "prefix": "/org/app", "file": "main.ui"})
    session.call("resource_add", {"resource": bundle, "prefix": "/org/app", "file": "icon.svg", "compressed": True})

    expected = [{"resource": bundle, "prefixes": [{"prefix": "/org/app", "files": ["main.ui", "icon.svg"]}]}]
    assert session.call("project_tree", {})["resources"] == expected

    session.call("project_save", {})
    xml = etree.fromstring(read(session, bundle).encode())
    assert [f.text for f in xml.findall("gresource[@prefix='/org/app']/file")] == ["main.ui", "icon.svg"]

    session.call("resource_remove", {"resource": bundle, "prefix": "/org/app", "file": "icon.svg"})
    assert session.call("project_tree", {})["resources"][0]["prefixes"][0]["files"] == ["main.ui"]
    session.call("undo", {})
    assert session.call("project_tree", {})["resources"] == expected
    session.call("resource_remove", {"resource": bundle})
    assert session.call("project_tree", {})["resources"] == []

    for arguments, message in [
        ({"resource": bundle, "file": "../../etc/passwd"}, "outside"),
        ({"resource": "x.xml", "file": "a"}, "must end in"),
    ]:
        with pytest.raises(ToolError, match=message):
            session.call("resource_add", arguments)


@pytest.mark.parametrize("name", ["Aakaar", "Cambalache"])
def test_file_header_is_not_taken_as_a_comment(session, name):
    with open(os.path.join(session.root, "old.ui"), "w") as fd:
        fd.write(f'<?xml version="1.0"?><!-- Created with {name} 1.0 --><interface></interface>')

    ui = session.call("import_ui", {"path": "old.ui"})["ui"]
    xml = session.call("export_ui", {"ui": ui})["xml"]
    assert xml.count("Created with") == 1 and "Created with Aakaar" in xml


def test_project_written_by_cambalache(session):
    build_window(session)
    session.call("project_save", {})

    old = read(session, "app.cmb").replace("aakaar-project", "cambalache-project")
    with open(os.path.join(session.root, "app", "old.cmb"), "w") as fd:
        fd.write(old)
    assert AakaarDB.get_target_from_file(os.path.join(session.root, "app", "old.cmb")) == "gtk-4.0"

    other = AakaarAgentSession(session.root)
    other.call("project_open", {"path": "app/old.cmb"})
    assert names(other) == ["window", "box", "title", "save"]

    # Cambalache has to be able to open it again
    other.call("project_save", {})
    assert "<cambalache-project" in read(session, "old.cmb")
    assert "aakaar-project" not in read(session, "old.cmb")

    # The own format
    session.call("project_create", {"path": "app/new.aakaar"})
    assert "<aakaar-project" in read(session, "new.aakaar")
    other.call("project_open", {"path": "app/new.aakaar"})


# Templates, links and values which follow others

@pytest.mark.parametrize("target", ["gtk4", "gtk3"])
def test_templates(session, target):
    session.call("project_create", {"path": f"{target}.aakaar", "target": target})
    for template in ["app-window", "settings", "list-detail", "dialog"]:
        result = session.call("ui_add", {"filename": f"{template}.ui", "start_from": template})
        assert result["objects"][0]["type"] == "GtkWindow"
    session.call("undo", {})
    assert len(session.call("project_tree", {})["uis"]) == 3

    with pytest.raises(ToolError, match="must be one of blank, app-window"):
        session.call("ui_add", {"filename": "x.ui", "start_from": "notes"})
    assert session.call("ui_add", {"filename": "empty.ui"})["objects"] == []


def test_links(session):
    build_window(session)
    session.call("object_add", {"type": "GtkWindow", "name": "about"})

    link = session.call("link_add", {"source": "save", "target": "about"})
    assert (link["action"], link["event"], link["handler"]) == ("open", "clicked", "on_save_clicked")
    assert session.call("project_tree", {})["uis"][0]["links"] == [link]
    assert session.call("object_info", {"object": "save"})["links"] == [link]
    toggle = session.call("link_add", {"source": "save", "target": "title", "action": "hide"})
    assert toggle["action"] == "hide" and toggle["link_id"] != link["link_id"]

    for arguments, message in [
        ({"source": "title", "target": "about"}, "can not start a link"),
        ({"source": "save", "target": "save"}, "it can to: .*about"),
        ({"source": "save", "target": "title", "action": "open"}, "must be one of toggle, show, hide"),
        ({"source": "save", "target": "title", "event": "destroy"}, "must be one of clicked"),
        ({"source": "save", "target": "nobody"}, "not found"),
    ]:
        with pytest.raises(ToolError, match=message):
            session.call("link_add", arguments)

    session.call("project_save", {})
    assert "on_save_clicked" in read(session, "main.ui")
    other = AakaarAgentSession(session.root)
    other.call("project_open", {"path": "app/app.cmb"})
    assert len(other.call("project_tree", {})["uis"][0]["links"]) == 2

    session.call("link_remove", {"link_id": toggle["link_id"]})
    session.call("link_remove", {"link_id": link["link_id"]})
    assert "links" not in session.call("project_tree", {})["uis"][0]
    assert "handler" not in session.call("export_ui", {})["xml"]
    session.call("undo", {})
    assert session.call("project_tree", {})["uis"][0]["links"] == [link]
    with pytest.raises(ToolError, match="No link 99"):
        session.call("link_remove", {"link_id": 99})


def test_value_follow(session):
    build_window(session)
    session.call("object_add", {"type": "GtkEntry", "name": "field", "parent": "box"})
    arguments = {"object": "title", "property": "label", "source": "field", "source_property": "text"}
    expected = {"source": "field", "source_property": "text", "both_ways": False}
    assert session.call("value_follow", arguments) == expected
    assert session.call("object_info", {"object": "title"})["follows"] == {"label": expected}
    prop = exported(session).find(".//object[@id='title']/property[@name='label']")
    assert prop.get("bind-source") == "field" and prop.get("bind-property") == "text"

    with pytest.raises(ToolError, match="usable: .*text"):
        session.call("value_follow", {**arguments, "source_property": "layout-manager"})

    session.call("property_unset", {"object": "title", "property": "label"})
    assert "follows" not in session.call("object_info", {"object": "title"})
    session.call("undo", {})
    assert session.call("object_info", {"object": "title"})["follows"]


def test_agents_do_not_need_the_editors(tmp_path):
    """They would be slow to load and may need a display"""
    code = """
import sys
from tools.aakaar_init_dev import aakaar_init_dev
aakaar_init_dev()
import aakaar.aakaar_mcp_tools
assert not [name for name in sys.modules if name.startswith("aakaar.control") or name.startswith("aakaar.app")]
"""
    env = {key: value for key, value in os.environ.items() if key not in ["DISPLAY", "WAYLAND_DISPLAY"]}
    subprocess.run([sys.executable, "-c", code], check=True, env=env, cwd=os.path.join(basedir, ".."))


def test_a_ui_is_not_added_twice(tmp_path):
    session = AakaarAgentSession(str(tmp_path))
    session.call("project_create", {"path": "a.aakaar"})
    session.call("ui_add", {"filename": "main.ui"})
    with pytest.raises(ToolError, match="already part of the project"):
        session.call("ui_add", {"filename": "main.ui"})

    (tmp_path / "other.ui").write_text('<interface><object class="GtkWindow" id="w"/></interface>')
    session.call("import_ui", {"path": "other.ui"})
    with pytest.raises(ToolError, match="already part of the project"):
        session.call("import_ui", {"path": "other.ui"})


def test_templates_come_from_files(tmp_path, monkeypatch):
    from aakaar import aakaar_starters as starters

    (tmp_path / "gtk4").mkdir()
    code = '<interface><!-- interface-description Name &amp; password --><object class="GtkWindow" id="w"/></interface>'
    (tmp_path / "gtk4" / "login-screen.ui").write_text(code)
    monkeypatch.setattr(starters, "get_templates_dir", lambda: str(tmp_path))

    blank, login = starters.get_starters()
    assert (login.name, login.description, login.targets) == ("Login screen", "Name & password", {"gtk-4.0"})
    assert starters.get_starter_code("login-screen", "gtk-4.0") == code


def test_saving_does_not_overwrite_the_user(session):
    from aakaar import AakaarProject

    build_window(session)
    session.call("project_save", {})
    # Again is fine, nobody else changed it
    session.call("project_save", {})

    path = os.path.join(session.root, "app", "app.cmb")
    user = AakaarProject(filename=path)
    user.add_object(1, "GtkWindow", "mine")
    assert user.save()

    session.call("object_rename", {"object": "save", "name": "store"})
    with pytest.raises(ToolError, match="Not saved, the user changed .*main.ui"):
        session.call("project_save", {})
    ui_path = os.path.join(session.root, "app", "main.ui")
    with open(ui_path) as fd:
        assert "mine" in fd.read()

    # The way out it tells about
    session.call("project_open", {"path": "app/app.cmb"})
    assert "mine" in names(session)
    session.call("object_rename", {"object": "save", "name": "store"})
    session.call("project_save", {})
    with open(ui_path) as fd:
        text = fd.read()
    assert "mine" in text and "store" in text

    # Or on purpose
    user = AakaarProject(filename=path)
    user.add_object(1, "GtkWindow", "other")
    user.save()
    session.call("project_save", {"overwrite": True})
    with open(ui_path) as fd:
        assert "other" not in fd.read()


def test_position_of_new_elements(session):
    build_window(session)
    session.call("object_add", {"type": "GtkEntry", "name": "first", "parent": "box", "position": 0})
    session.call("object_add", {"type": "GtkEntry", "name": "middle", "parent": "box", "position": 2})
    session.call("object_add", {"type": "GtkEntry", "name": "last", "parent": "box", "position": 4})
    assert names(session)[2:] == ["first", "title", "middle", "save", "last"]
    session.call("undo", {})
    session.call("undo", {})
    assert names(session)[2:] == ["first", "title", "save"]

    for arguments in [{"parent": "box", "position": 9}, {"parent": "box", "position": -1}, {"position": 0}]:
        with pytest.raises(ToolError, match="position"):
            session.call("object_add", {"type": "GtkEntry", **arguments})


def test_numbers(session):
    build_window(session)
    call = session.call
    assert call("property_set", {"object": "window", "property": "default-width", "value": 400.0})["value"] == "400"
    for value in [float("nan"), float("inf"), "nan", 400.5]:
        with pytest.raises(ToolError, match="needs a number"):
            call("property_set", {"object": "window", "property": "default-width", "value": value})
    with pytest.raises(ToolError, match="needs a number"):
        call("property_set", {"object": "window", "property": "opacity", "value": float("nan")})


def test_removed_elements_are_gone(session):
    build_window(session)
    object_id = session.call("object_info", {"object": "save"})["object_id"]
    session.call("object_remove", {"object": "box"})
    with pytest.raises(ToolError, match="not found"):
        session.call("object_info", {"object": object_id})


def test_missing_resource_is_mentioned(session):
    result = session.call("resource_add", {"resource": "app.gresource.xml", "file": "missing.png"})
    assert "does not exist yet" in result["warning"]


@pytest.mark.parametrize("target", ["gtk4", "gtk3"])
def test_screen_picture(session, target):
    session.call("project_create", {"path": f"{target}.aakaar", "target": target})
    session.call("ui_add", {"filename": "main.ui"})
    with pytest.raises(ToolError, match="no window"):
        session.call("screen_picture", {})

    build_window(session)
    session.call("property_set", {"object": "window", "property": "default-width", "value": 300})
    session.call("object_add", {"type": "GtkWindow", "name": "other"})
    session.call("object_add", {"type": "GtkLabel", "name": "words", "parent": "other"})
    if target == "gtk3":
        for name in ["window", "box", "title", "save", "other", "words"]:
            session.call("property_set", {"object": name, "property": "visible", "value": True})

    parts = session.call("screen_picture", {}).parts
    assert [part["type"] for part in parts] == ["text", "image"] * 2
    assert parts[0]["text"].startswith("GtkWindow window, 300 ×")
    images = [base64.b64decode(part["data"]) for part in parts if part["type"] == "image"]
    assert all(image.startswith(b"\x89PNG") for image in images)

    dark = session.call("screen_picture", {"object": "window", "dark": True}).parts
    assert len(dark) == 2 and base64.b64decode(dark[1]["data"]) != images[0]
    with pytest.raises(ToolError, match="without a parent"):
        session.call("screen_picture", {"object": "save"})


def test_starter_code(session):
    session.call("project_create", {"path": "code.aakaar", "target": "gtk4"})
    session.call("ui_add", {"filename": "main.ui"})
    build_window(session)
    session.call("object_add", {"type": "GtkWindow", "name": "other"})
    session.call("link_add", {"source": "save", "target": "other"})
    code = session.call("starter_code", {})["python"]
    compile(code, "main.py", "exec")
    assert 'self.builder.get_object("other").present()' in code


def test_bad_requests_do_not_end_the_server(session):
    server = McpServer(session, TOOLS, ToolError, "1.0")
    lines = [
        '{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": [1]}',
        '{"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": ["a"], "arguments": [1]}}',
        '{"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "type_info", "arguments": {"type": [1]}}}',
        "[]",
        "nonsense",
        '{"jsonrpc": "2.0", "id": 4, "method": "ping"}',
    ]
    output = io.StringIO()
    server.run(io.StringIO("\n".join(lines)), output)
    answers = [json.loads(line) for line in output.getvalue().splitlines()]
    assert len(answers) == len(lines)
    assert answers[0]["error"]["code"] == -32602
    assert answers[1]["result"]["isError"] and answers[2]["result"]["isError"]
    assert answers[-1]["result"] == {}


def test_missing_folder(tmp_path, monkeypatch):
    from aakaar.aakaar_mcp_server import prepare_root

    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    folder = tmp_path / "home" / "Aakaar"
    assert prepare_root("~/Aakaar") == str(folder) and folder.is_dir()
    # Anywhere else it is a mistake
    prepare_root(str(tmp_path / "elsewhere"))
    assert not (tmp_path / "elsewhere").exists()


def test_accessible_names_are_kept(session):
    session.call("object_add", {"type": "GtkWindow", "name": "window"})
    session.call("object_add", {"type": "GtkTextView", "name": "text", "parent": "window"})
    values = {"aakaar-a11y-property-label": "Synopsis", "aakaar-a11y-property-description": "What the book is about",
              "aakaar-a11y-property-help-text": "At most a page"}
    for name, value in values.items():
        session.call("property_set", {"object": "text", "property": name, "value": value})
    # Only a slider has one
    session.call("property_set", {"object": "text", "property": "aakaar-a11y-property-value-now", "value": 5})
    session.call("project_save", {})
    session.call("project_open", {"path": "app/app.cmb"})

    found = {node.get("name"): node.text for node in exported(session).iterfind(".//accessibility/property")}
    assert found == {"label": "Synopsis", "description": "What the book is about", "help-text": "At most a page"}
    problems = session.call("check_screen", {})["problems"]
    assert [problem for problem in problems if "no name" in problem["problem"]] == []


def test_saving_after_a_file_was_read_again(session):
    build_window(session)
    session.call("css_add", {"filename": "style.css", "content": "label { color: red; }"})
    session.call("project_save", {})
    folder = os.path.join(session.root, "app")

    def write(name, old, new):
        with open(os.path.join(folder, name)) as fd:
            text = fd.read()
        assert old in text
        with open(os.path.join(folder, name), "w") as fd:
            fd.write(text.replace(old, new))

    write("main.ui", '"title"', '"heading"')
    write("style.css", "red", "blue")
    session.call("ui_remove", {"ui": "main.ui"})
    session.call("import_ui", {"path": "app/main.ui"})
    # The other one is still the one of the user
    with pytest.raises(ToolError, match="the user changed .*style.css"):
        session.call("project_save", {})
    session.call("css_remove", {"css": "style.css"})
    session.call("css_add", {"filename": "style.css"})
    session.call("project_save", {})
    assert "heading" in names(session) and "blue" in session.call("css_info", {"css": "style.css"})["content"]

    # In one step, and without losing what was not saved yet
    session.call("object_rename", {"object": "heading", "name": "headline"})
    write("style.css", "blue", "green")
    with pytest.raises(ToolError, match="Use css_set with reload to get that version, what you changed in other files stays"):
        session.call("project_save", {})
    with pytest.raises(ToolError, match="content or reload"):
        session.call("css_set", {"css": "style.css", "content": "", "reload": True})
    session.call("css_set", {"css": "style.css", "reload": True})
    assert "green" in session.call("css_info", {"css": "style.css"})["content"] and "headline" in names(session)
    session.call("project_save", {})
    session.call("object_rename", {"object": "headline", "name": "heading"})
    session.call("project_save", {})

    # Taken out and brought back by undo is not reading it
    session.call("ui_remove", {"ui": "main.ui"})
    write("main.ui", '"heading"', '"mine"')
    session.call("undo", {})
    with pytest.raises(ToolError, match="the user changed .*main.ui"):
        session.call("project_save", {})


def test_place_of_a_child(session):
    session.project.library_info["libadwaita"].enabled = True
    session.call("object_add", {"type": "AdwWindow", "name": "window"})
    session.call("object_add", {"type": "AdwToolbarView", "name": "view", "parent": "window"})
    assert session.call("type_info", {"type": "AdwToolbarView", "query": "reveal"})["child_types"] == ["bottom", "top"]
    assert "child_types" not in session.call("type_info", {"type": "GtkBox", "query": "spacing"})

    # A title bar has a usual place, others can be told
    assert session.call("object_add", {"type": "AdwHeaderBar", "name": "bar", "parent": "view"})["child_type"] == "top"
    search = session.call("object_add", {"type": "GtkSearchBar", "name": "search", "parent": "view", "child_type": "top"})
    assert search["child_type"] == "top"
    assert "child_type" not in session.call("object_add", {"type": "GtkBox", "name": "box", "parent": "view"})
    session.call("object_add", {"type": "GtkButton", "name": "menu", "parent": "bar", "child_type": "end"})
    assert session.call("object_info", {"object": "menu"})["child_type"] == "end"
    for arguments, message in [
        ({"parent": "view", "child_type": "left"}, "it can be bottom, top"),
        ({"parent": "box", "child_type": "top"}, "it has none"),
        ({"child_type": "top"}, "needs a parent"),
    ]:
        with pytest.raises(ToolError, match=message):
            session.call("object_add", {"type": "GtkButton", **arguments})

    def places():
        return {child.find("object").get("id"): child.get("type") for child in exported(session).iter("child")}

    assert places() == {"view": None, "bar": "top", "search": "top", "box": None, "menu": "end"}

    # To another place, and to a parent without places
    assert session.call("object_reparent", {"object": "search", "parent": "view", "child_type": "bottom"}) == {
        **search, "child_type": "bottom"
    }
    session.call("object_reparent", {"object": "menu", "parent": "box"})
    assert places() == {"view": None, "bar": "top", "search": "bottom", "box": None, "menu": None}
    session.call("undo", {})
    session.call("undo", {})
    assert places() == {"view": None, "bar": "top", "search": "top", "box": None, "menu": "end"}

    # There is only one of some
    session.call("object_add", {"type": "GtkCenterBox", "name": "center", "parent": "box"})
    session.call("object_add", {"type": "GtkLabel", "name": "left", "parent": "center", "child_type": "start"})
    with pytest.raises(ToolError, match="already has left as start"):
        session.call("object_add", {"type": "GtkLabel", "parent": "center", "child_type": "start"})


def test_element_as_the_value_of_a_property(session):
    session.project.library_info["libadwaita"].enabled = True
    session.call("object_add", {"type": "GtkWindow", "name": "window"})
    session.call("object_add", {"type": "GtkBox", "name": "box", "parent": "window"})
    session.call("object_add", {"type": "AdwComboRow", "name": "row", "parent": "box"})
    entries = session.call("object_add", {"type": "GtkStringList", "name": "entries", "parent": "row"})
    assert entries["property"] == "model"
    assert exported(session).find('.//object[@id="row"]/property[@name="model"]/object').get("id") == "entries"
    with pytest.raises(ToolError, match="model of row already has a value"):
        session.call("object_add", {"type": "GtkStringList", "parent": "row"})

    # It can be told, and has to be if there are several
    session.call("object_add", {"type": "GtkScrolledWindow", "name": "scrolled", "parent": "box"})
    with pytest.raises(ToolError, match="hadjustment, vadjustment"):
        session.call("object_add", {"type": "GtkAdjustment", "parent": "scrolled"})
    assert session.call("object_add", {"type": "GtkAdjustment", "parent": "scrolled", "property": "vadjustment"})["property"]
    popover = session.call("object_add", {"type": "GtkMenuButton", "name": "more", "parent": "box"})
    assert "property" not in popover
    with pytest.raises(ToolError, match="needs a GListModel"):
        session.call("object_add", {"type": "GtkLabel", "parent": "row", "property": "model"})
    # These are children
    assert "property" not in session.call("object_add", {"type": "GtkGestureClick", "parent": "box"})


def get_colors(png):
    from gi.repository import GdkPixbuf

    loader = GdkPixbuf.PixbufLoader()
    loader.write(base64.b64decode(png))
    loader.close()
    pixbuf = loader.get_pixbuf()
    data, step = pixbuf.get_pixels(), pixbuf.get_n_channels()
    rows = range(0, pixbuf.get_height() * pixbuf.get_rowstride() - step, pixbuf.get_rowstride())
    return {tuple(data[row + x * step:row + x * step + 3]) for row in rows for x in range(pixbuf.get_width())}


def test_picture_of_a_popover(session):
    session.call("object_add", {"type": "GtkPopover", "name": "popover"})
    session.call("object_add", {"type": "GtkBox", "name": "box", "parent": "popover"})
    session.call("css_add", {"filename": "style.css", "content": "box.red { background: #ff0000; }", "is_global": True})
    style = session.call("data_add", {"object": "box", "key": "style"})["data"]
    session.call("data_add", {"object": "box", "key": "class", "parent": style, "args": {"name": "red"}})
    for name, value in [("width-request", 80), ("height-request", 50)]:
        session.call("property_set", {"object": "box", "property": name, "value": value})
    text, image = session.call("screen_picture", {}).parts
    assert text["text"].startswith("GtkPopover popover, ") and (255, 0, 0) in get_colors(image["data"])


def test_picture_of_a_popover_in_a_window(session):
    build_window(session)
    session.call("css_add", {"filename": "style.css", "content": "label { background: #ff0000; }", "is_global": True})
    session.call("object_add", {"type": "GtkMenuButton", "name": "more", "parent": "box", "children": [
        {"type": "GtkPopover", "name": "popover", "property": "popover", "children": [
            {"type": "GtkLabel", "name": "inside", "properties": {"label": "Inside", "width-request": 90}},
        ]},
    ]})
    text, image = session.call("screen_picture", {"object": "popover"}).parts
    assert text["text"].startswith("GtkPopover popover, ") and (255, 0, 0) in get_colors(image["data"])
    # The others stay in their window
    with pytest.raises(ToolError, match="Only a window, a popover"):
        session.call("screen_picture", {"object": "box"})
    assert [part["type"] for part in session.call("screen_picture", {}).parts] == ["text", "image"]


# A desktop which says while the windows are drawn that none of them is the active one
DESKTOP = """#!{python}
import sys
sys.path.insert(1, {merenguedir!r})
import gi
gi.require_version("Gdk", sys.argv[1])
gi.require_version("Gtk", sys.argv[1])
from gi.repository import Gtk
from merengue import mrg_picture

settle, times = mrg_picture._settle, []


def settle_and_leave():
    settle()
    times.append(1)
    if len(times) < 9:
        for window in list(Gtk.Window.get_toplevels() if mrg_picture.GTK4 else Gtk.Window.list_toplevels()):
            window.set_state_flags(Gtk.StateFlags.BACKDROP, False)
        settle()


mrg_picture._settle = settle_and_leave
mrg_picture.main()
"""


@pytest.mark.parametrize("kind", ["AdwDialog", "AdwWindow"])
def test_bars_of_a_window_which_is_not_active(session, tmp_path, monkeypatch, kind):
    bar = {"type": "GtkBox", "child_type": "bottom", "children": [
        {"type": "GtkLabel", "name": "note", "properties": {"label": "The file is not locked", "hexpand": True}},
        {"type": "GtkButton", "name": "export", "properties": {"label": "Export"}},
    ]}
    session.call("object_add", {"type": kind, "name": "window", "children": [
        {"type": "AdwToolbarView", "children": [{"type": "GtkLabel", "properties": {"label": "Contents"}}, bar]},
    ]})
    picture = session.call("screen_picture", {}).parts[1]["data"]
    program = tmp_path / "merengue" / "merengue"
    program.parent.mkdir()
    program.write_text(DESKTOP.format(python=sys.executable, merenguedir=config.merenguedir))
    program.chmod(0o755)
    monkeypatch.setattr(config, "merenguedir", str(tmp_path))
    assert session.call("check_screen", {})["problems"] == []
    assert get_colors(session.call("screen_picture", {}).parts[1]["data"]) == get_colors(picture)


def test_dark_part_of_the_styles(session):
    build_window(session)
    session.call("css_add", {"filename": "style.css", "is_global": True, "content":
                             "box { background: #ff0000; }\n"
                             "@media (prefers-color-scheme: dark) { box { background: #0000ff; } }"})
    light, dark = [get_colors(session.call("screen_picture", {"dark": dark}).parts[1]["data"]) for dark in (False, True)]
    assert (255, 0, 0) in light and (0, 0, 255) not in light
    assert (0, 0, 255) in dark and (255, 0, 0) not in dark


def test_picture_files_which_are_not_there(session):
    from gi.repository import GdkPixbuf

    build_window(session)
    session.call("object_add", {"type": "GtkPicture", "name": "photo", "parent": "box",
                                "properties": {"file": "images/photo.png", "alternative-text": "A photo"}})
    problems = {problem["name"]: problem for problem in session.call("check_screen", {})["problems"]}
    assert "shows nothing" in problems["photo"]["problem"] and "images/photo.png" in problems["photo"]["detail"]

    os.makedirs(os.path.join(session.root, "app", "images"))
    pixbuf = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 40, 40)
    pixbuf.fill(0x00ff00ff)
    pixbuf.savev(os.path.join(session.root, "app", "images", "photo.png"), "png", [], [])
    assert "photo" not in [problem["name"] for problem in session.call("check_screen", {})["problems"]]
    assert (0, 255, 0) in get_colors(session.call("screen_picture", {}).parts[1]["data"])


CARD = {"type": "GtkBox", "name": "card", "parent": "box", "properties": {"orientation": "vertical"}, "children": [
    {"type": "GtkLabel", "name": "title", "properties": {"label": "Title"}},
    {"type": "GtkButton", "name": "open", "properties": {"label": "Open"}},
]}


@pytest.fixture
def shelf(session):
    session.call("object_add", {"type": "GtkWindow", "name": "win", "children": [{"type": "GtkBox", "name": "box"}]})
    return session


def test_add_several_at_once(shelf):
    steps = shelf.project.history_index
    card = shelf.call("object_add", CARD)
    assert [child["name"] for child in card["children"]] == ["title", "open"]
    assert names(shelf) == ["win", "box", "card", "title", "open"]
    shelf.call("undo", {})
    assert names(shelf) == ["win", "box"] and shelf.project.history_index == steps


@pytest.mark.parametrize("child, message", [
    ({"type": "GtkLabel", "properties": {"bogus": 1}}, "no property 'bogus'"),
    ({"type": "GtkLabel", "name": "title"}, "title"),
    ({"type": "GtkWindow"}, "can not be a child"),
    ({"type": "GtkLabel", "text": "Hello"}, "Unknown arguments of a GtkLabel in card: text"),
    ({"type": "GtkLabel", "children": "Hello"}, "children an array"),
    ({"name": "nothing"}, "an object with a type"),
    ("GtkLabel", "an object with a type"),
])
def test_all_of_it_or_nothing(shelf, child, message):
    before = shelf.call("export_ui", {})
    # The first ones are fine, and what is wrong is deep inside
    card = {**CARD, "children": [*CARD["children"], {"type": "GtkBox", "children": [child]}]}
    with pytest.raises(ToolError) as error:
        shelf.call("object_add", card)
    if message != "Unknown arguments of a GtkLabel in card: text":
        assert message in str(error.value)
    else:
        assert "Unknown arguments of a GtkLabel in GtkBox: text" in str(error.value)
    assert shelf.call("export_ui", {}) == before


def test_links_to_what_is_added_later(shelf):
    def add_row(target, **more):
        return shelf.call("object_add", {"type": "AdwActionRow", "name": "row", "parent": "box", **more, "properties": {
            "title": "Word", "activatable-widget": target,
        }, "children": [
            {"type": "GtkCheckButton", "name": "first", "child_type": "prefix", "properties": {"group": "second"}},
            {"type": "GtkCheckButton", "name": "second", "child_type": "suffix"},
        ]})

    before, steps = shelf.call("export_ui", {}), shelf.project.history_index
    for target, message in [("nothing", "'nothing' not found"), ("title", "'title' not found")]:
        with pytest.raises(ToolError, match=message):
            add_row(target)
    # The place is in the message if it is inside
    with pytest.raises(ToolError, match="^first in card: .*needs a GtkCheckButton, 'box' is a GtkBox"):
        shelf.call("object_add", {**CARD, "children": [
            {"type": "GtkCheckButton", "name": "first", "properties": {"group": "box"}},
        ]})
    assert shelf.call("export_ui", {}) == before

    add_row("second")
    root = exported(shelf)
    assert root.findtext(".//object[@id='row']/property[@name='activatable-widget']") == "second"
    assert root.findtext(".//object[@id='first']/property[@name='group']") == "second"
    shelf.call("undo", {})
    assert shelf.call("export_ui", {}) == before and shelf.project.history_index == steps


def test_duplicate(shelf):
    shelf.call("object_add", CARD)
    shelf.call("object_add", {"type": "GtkLabel", "name": "last", "parent": "box"})
    steps = shelf.project.history_index
    copies = shelf.call("object_duplicate", {"object": "card", "count": 3})["copies"]
    assert len(copies) == 3 and len({copy["name"] for copy in copies} | {"card"}) == 4
    assert [child["type"] for copy in copies for child in copy["children"]] == ["GtkLabel", "GtkButton"] * 3
    # Right after it, in the order of the answer
    box = shelf.call("project_tree", {})["uis"][0]["objects"][0]["children"][0]
    assert [child["name"] for child in box["children"]] == ["card", *(copy["name"] for copy in copies), "last"]
    shelf.call("property_set", {"object": copies[1]["children"][0]["name"], "property": "label", "value": "Second"})
    assert shelf.call("export_ui", {})["xml"].count(">Title<") == 3

    shelf.call("undo", {})
    shelf.call("undo", {})
    assert shelf.project.history_index == steps and len(names(shelf)) == 6


def test_duplicate_needs_room(shelf):
    before = shelf.call("export_ui", {})
    # A window has only one
    with pytest.raises(ToolError, match="no room next to box"):
        shelf.call("object_duplicate", {"object": "box"})
    for count in (0, 51, True, "2"):
        with pytest.raises(ToolError, match="between 1 and 50"):
            shelf.call("object_duplicate", {"object": "win", "count": count})
    assert shelf.call("export_ui", {}) == before
    assert shelf.call("object_duplicate", {"object": "win"})["copies"][0]["type"] == "GtkWindow"


def test_missing_fonts(shelf):
    css = """/* font-family: "Commented Out"; */
    window { font-family: "No Such Font", sans-serif; } label { font: bold 12px 'Neither This'; }
    button { font-family: Monospace; font: 14px sans; }
    entry { font-family: var(--font); font-size: 12px; font-weight: 700; }"""
    shelf.call("css_add", {"filename": "style.css", "content": css})
    fonts = shelf.call("check_screen", {})["fonts"]
    assert len(fonts) == 2 and "No Such Font of style.css" in fonts[0] and "Neither This of style.css" in fonts[1]
    texts = [part["text"] for part in shelf.call("screen_picture", {}).parts if part["type"] == "text"]
    assert texts[-2:] == fonts
    shelf.call("css_set", {"css": "style.css", "content": "label { font-family: monospace; }"})
    assert "fonts" not in shelf.call("check_screen", {})
