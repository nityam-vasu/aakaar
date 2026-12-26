#!/usr/bin/pytest
#
# SPDX-FileCopyrightText: Aakaar developers
# SPDX-License-Identifier: LGPL-2.1-only
import io
import os
import json
import shlex
import subprocess
import sys
import pytest

from aakaar import aakaar_mcp_state as state
from aakaar.aakaar_mcp_server import McpServer
from aakaar.aakaar_mcp_tools import TOOLS, AakaarAgentSession, ToolError


@pytest.fixture(autouse=True)
def config_home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))


def call(server, method, **params):
    request = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    output = io.StringIO()
    server.run(io.StringIO(json.dumps(request) + "\n"), output)
    return json.loads(output.getvalue())["result"]


def test_settings():
    assert state.load_settings() == {"enabled": True, "folder": ""}
    state.save_settings(folder="/somewhere")
    state.save_settings(enabled=False)
    assert state.load_settings() == {"enabled": False, "folder": "/somewhere"}


def test_status_lasts_as_long_as_the_server():
    status = state.ServerStatus("/project")
    status.update(client="Tester")
    assert [(s["folder"], s["client"]) for s in state.list_servers()] == [("/project", "Tester")]
    status.close()
    assert state.list_servers() == []


def test_status_of_a_dead_server_is_removed():
    status = state.ServerStatus("/project")
    # The lock goes away with the process, the file is left behind
    status.fd.close()
    assert state.list_servers() == []
    assert not os.path.exists(status.path)


def test_a_status_which_is_not_ready_is_left_alone(tmp_path):
    status = state.ServerStatus("/project")
    folder = os.path.dirname(status.path)
    assert os.listdir(folder) == [os.path.basename(status.path)]
    # Another server which is just starting
    with open(os.path.join(folder, "other.new"), "w"):
        pass
    assert len(state.list_servers()) == 1
    assert os.path.exists(os.path.join(folder, "other.new"))
    status.close()


def test_turning_off_blocks_a_running_server(tmp_path):
    status = state.ServerStatus(str(tmp_path))
    server = McpServer(AakaarAgentSession(str(tmp_path)), TOOLS, ToolError, "1.0", status)

    call(server, "initialize", clientInfo={"name": "Tester"})
    state.save_settings(enabled=False)
    result = call(server, "tools/call", name="project_create", arguments={"path": "a.cmb"})
    assert result["isError"] and "turned agents off" in result["content"][0]["text"]
    assert not os.path.exists(tmp_path / "a.cmb")

    state.save_settings(enabled=True)
    assert not call(server, "tools/call", name="project_create", arguments={"path": "a.cmb"})["isError"]
    assert state.list_servers()[0]["client"] == "Tester"
    assert state.list_servers()[0]["last_tool"] == "project_create"
    status.close()


def test_host_configuration():
    config = json.loads(state.host_config("/my projects"))["mcpServers"]["aakaar"]
    assert config["args"][-2:] == ["--root", "/my projects"]
    command = state.shell_command("/my projects")
    assert command.endswith("--root '/my projects'")
    assert shlex.split(command) == [config["command"], *config["args"]]


def test_no_notification_server_by_default(monkeypatch):
    from aakaar.aakaar_notification import AakaarNotificationCenter

    monkeypatch.delenv("AAKAAR_NOTIFICATION_URL")
    center = AakaarNotificationCenter()
    assert center.connection is None


def test_channels_have_their_own_id():
    def get_id(flatpak_id):
        code = "from aakaar import aakaar_mcp_state as s; print('ID', s.APP_ID, s.RELEASE_ID)"
        env = {**os.environ, "FLATPAK_ID": flatpak_id}
        result = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=60)
        return next(line for line in result.stdout.splitlines() if line.startswith("ID ")).split()[1]

    release = "io.github.nityam_vasu.Aakaar"
    assert get_id(f"{release}.Nightly") == f"{release}.Nightly"
    assert get_id(release) == release
    # Not in a Flatpak, or in the one of an editor
    assert get_id("") == release
    assert get_id("com.example.Editor") == release
