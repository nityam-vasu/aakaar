#!/usr/bin/pytest
#
# SPDX-FileCopyrightText: Aakaar developers
# SPDX-License-Identifier: LGPL-2.1-only
import pytest

from aakaar import aakaar_mcp_state as state
from aakaar.app.aakaar_agent_dialog import AakaarAgentDialog


@pytest.fixture(autouse=True)
def config_home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))


def test_folder_and_toggle_are_saved():
    dialog = AakaarAgentDialog()
    assert not dialog.claude_button.get_sensitive()

    dialog.set_folder("/projects")
    assert dialog.claude_button.get_sensitive()
    assert "--root /projects" in dialog.claude_row.get_subtitle()

    dialog.enabled_row.set_active(False)
    assert state.load_settings() == {"enabled": False, "folder": "/projects"}
    assert AakaarAgentDialog().enabled_row.get_active() is False


def test_status_follows_the_server():
    dialog = AakaarAgentDialog()

    def titles():
        return [row.get_title() for row in dialog._status_rows]

    assert titles() == ["No agent connected"]

    status = state.ServerStatus("/projects")
    status.update(client="Tester")
    dialog.refresh_status()
    assert titles() == ["Tester connected"]

    dialog.enabled_row.set_active(False)
    assert titles() == ["Tester connected, blocked"]

    status.close()
    dialog.refresh_status()
    assert titles() == ["No agent connected"]
