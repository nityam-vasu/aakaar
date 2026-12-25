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
    for row in [dialog.command_label, dialog.config_label]:
        assert folder in row.get_label()
        row.copy_button.emit("clicked")
        assert os.path.isdir(folder)

    # Any agent can use it
    assert dialog.command_label.get_label() == state.shell_command(folder)
    assert AakaarAgentDialog(project_folder="/my/app").folder == "/my/app"


def test_folder_and_toggle_are_saved():
    dialog = AakaarAgentDialog()
    dialog.set_folder("/projects")
    assert "--root /projects" in dialog.command_label.get_label()
    assert AakaarAgentDialog().folder == "/projects"

    dialog.enabled_row.set_active(False)
    assert state.load_settings() == {"enabled": False, "folder": "/projects"}
    assert AakaarAgentDialog().enabled_row.get_active() is False


def test_status_follows_the_server():
    dialog = AakaarAgentDialog()

    assert not dialog.connected_box.get_visible() and dialog.setup_box.get_visible()

    status = state.ServerStatus("/projects")
    status.update(client="Tester")
    status.add_activity("object_add", {"type": "GtkButton", "name": "save"}, "/projects/a.aakaar")
    dialog.refresh_status()
    assert dialog.agent_row.get_title() == "Tester is connected"
    assert dialog.connected_box.get_visible() and not dialog.setup_box.get_visible()
    assert dialog.activity.get_row_at_index(0).get_child().get_label() == "Added Button save"

    dialog.another.set_active(True)
    assert dialog.setup_box.get_visible()

    dialog.enabled_row.set_active(False)
    assert dialog.agent_row.get_title() == "Tester is connected, blocked"

    status.close()
    dialog.refresh_status()
    assert not dialog.connected_box.get_visible()
