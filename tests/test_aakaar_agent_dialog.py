#!/usr/bin/pytest
#
# SPDX-FileCopyrightText: Aakaar developers
# SPDX-License-Identifier: LGPL-2.1-only
import os
import pytest

from aakaar import utils
from aakaar import aakaar_mcp_state as state
from aakaar.app.aakaar_agent_dialog import AakaarAgentDialog


@pytest.fixture(autouse=True)
def config_home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))


def test_ready_without_choosing_a_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    folder = str(tmp_path / "Aakaar")
    dialog = AakaarAgentDialog()
    assert dialog.folder_row.get_subtitle() == utils.friendly_homedir(folder)

    # Looking does not leave anything behind, the agent needs the folder once it is copied
    assert not os.path.exists(folder)
    for row in [dialog.command_row, dialog.config_row]:
        assert folder in row.get_subtitle()
        row.copy_button.emit("clicked")
        assert os.path.isdir(folder)

    # Any agent can use it
    assert dialog.command_row.get_subtitle() == state.shell_command(folder)
    assert AakaarAgentDialog(project_folder="/my/app").folder == "/my/app"


def test_folder_and_toggle_are_saved():
    dialog = AakaarAgentDialog()
    dialog.set_folder("/projects")
    assert "--root /projects" in dialog.command_row.get_subtitle()
    assert AakaarAgentDialog().folder == "/projects"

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
