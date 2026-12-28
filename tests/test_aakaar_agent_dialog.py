#!/usr/bin/pytest
#
# SPDX-FileCopyrightText: Aakaar developers
# SPDX-License-Identifier: LGPL-2.1-only
import os
import pytest
import time

from gi.repository import Gio, GLib

from aakaar import utils
from aakaar import aakaar_assistant as assistant
from aakaar import aakaar_mcp_state as state
from aakaar.app.aakaar_agent_common import setup_message
from aakaar.aakaar_providers import AakaarModel
from aakaar.app.aakaar_agent_dialog import CUSTOM, AakaarAgentDialog


@pytest.fixture(autouse=True)
def config_home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(assistant, "Secret", None)
    monkeypatch.setattr(assistant, "_session_keys", {})


def get_status(dialog):
    return dialog.status_pill.get_css_classes()[-1], dialog.status_label.get_label()


def wait_for(condition, seconds=5):
    end = time.monotonic() + seconds
    while time.monotonic() < end and not condition():
        GLib.MainContext.default().iteration(False)
    assert condition()


def test_ready_without_choosing_a_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    folder = str(tmp_path / "Aakaar")
    dialog = AakaarAgentDialog()
    assert get_status(dialog) == ("listening", f"Listening on aakaar-mcp · {utils.friendly_homedir(folder)}")

    # Looking does not leave anything behind, the agent needs the folder once it is copied
    assert not os.path.exists(folder)
    for label in [dialog.command_label, dialog.config_label]:
        assert folder in label.get_label()
        label.copy_button.emit("clicked")
        assert os.path.isdir(folder)
        os.rmdir(folder)

    # Any agent can use it
    assert dialog.command_label.get_label() == state.shell_command(folder)
    assert AakaarAgentDialog(project_folder="/my/app").folder == "/my/app"


def test_keep_changes_without_asking():
    dialog = AakaarAgentDialog()
    settings = Gio.Settings(schema_id="io.github.nityam_vasu.Aakaar")
    assert dialog.keep_switch.get_active() and dialog.keep_switch.get_sensitive()
    dialog.keep_switch.set_active(False)
    assert not settings.get_boolean("keep-changes")
    settings.reset("keep-changes")
    assert dialog.keep_switch.get_active()

    # It is about agents which can change something
    dialog.enabled_switch.set_active(False)
    assert not dialog.keep_switch.get_sensitive()
    dialog.enabled_switch.set_active(True)


def test_copying_is_confirmed():
    dialog = AakaarAgentDialog()
    button = dialog.message_button
    button.emit("clicked")
    assert button.get_label() == "✓ Copied" and button.has_css_class("copied")

    # Once more starts the time again
    button.emit("clicked")
    wait_for(lambda: button.get_label() == "Copy prompt")
    assert not button.has_css_class("copied")


def test_message_is_one_line():
    message = setup_message("/my/app")
    assert "\n" not in message and state.shell_command("/my/app") in message


def test_folder_and_toggle_are_saved():
    dialog = AakaarAgentDialog()
    dialog.set_folder("/projects")
    assert "--root /projects" in dialog.command_label.get_label()
    assert get_status(dialog)[1].endswith(" · /projects")
    assert AakaarAgentDialog().folder == "/projects"

    dialog.enabled_switch.set_active(False)
    assert get_status(dialog) == ("paused", "Agents paused")
    assert dialog.body.get_opacity() < 0.6
    assert state.load_settings() == {"enabled": False, "folder": "/projects"}
    assert AakaarAgentDialog().enabled_switch.get_active() is False

    dialog.enabled_switch.set_active(True)
    assert get_status(dialog)[0] == "listening" and dialog.body.get_opacity() == 1


def test_folder_is_checked(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    (home / "file").touch()
    (tmp_path / "other").mkdir()
    monkeypatch.setenv("HOME", str(home))
    dialog = AakaarAgentDialog()

    def apply(text):
        dialog.folder_entry.set_text(text)
        dialog.folder_apply.emit("clicked")
        return not dialog.folder_error.get_visible()

    before = dialog.folder
    for wrong in ["", "Aakaar", "~/file", str(tmp_path / "missing"), "~/../missing"]:
        assert not apply(wrong), wrong
        assert dialog.folder == before

    # A new one is only made inside the home folder, when something is copied
    assert apply("~/New/")
    assert dialog.folder == str(home / "New") and not (home / "New").exists()
    assert str(home / "New") in dialog.config_label.get_label()
    assert apply(str(tmp_path / "other"))
    assert state.load_settings()["folder"] == str(tmp_path / "other")


def test_status_follows_the_server():
    dialog = AakaarAgentDialog()
    assert not dialog.activity_group.get_visible()

    status = state.ServerStatus("/projects")
    status.update(client="Tester")
    dialog.refresh_status()
    assert get_status(dialog) == ("connected", "Connected to Tester")
    assert not dialog.activity_group.get_visible()

    status.add_activity("object_add", {"type": "GtkButton", "name": "save"}, "/projects/a.aakaar")
    dialog.refresh_status()
    assert dialog.activity_group.get_visible()
    assert dialog.activity_row.get_subtitle() == "Added Button save"

    status.add_activity("object_rename", {"name": "store"}, "/projects/a.aakaar")
    dialog.refresh_status()
    assert dialog.activity_row.get_subtitle() == "Renamed store"
    assert [row.get_title() for row in dialog._step_rows] == ["Renamed store", "Added Button save"]

    # The same agent twice is still one
    second = state.ServerStatus("/projects")
    second.update(client="Tester")
    dialog.refresh_status()
    assert get_status(dialog)[1] == "Connected to Tester"
    second.close()

    dialog.enabled_switch.set_active(False)
    assert get_status(dialog) == ("paused", "Agents paused")
    dialog.enabled_switch.set_active(True)

    status.close()
    dialog.refresh_status()
    assert get_status(dialog)[0] == "listening"
    assert not dialog.activity_group.get_visible()


def test_custom_api(monkeypatch):
    calls = []

    def chat(url, key, model, messages, **kwargs):
        calls.append((url, key, model))
        if model == "broken":
            raise assistant.ServiceError("No such model")
        if model == "crash":
            raise RuntimeError("Something else")
        assistant._set_reached(url, True)

    monkeypatch.setattr(assistant, "chat", chat)
    dialog = AakaarAgentDialog()
    assert dialog.stack.get_visible_child_name() == "terminal"
    assert not dialog.services_group.get_visible()

    # Nothing is sent before both are filled in
    dialog.test_button.emit("clicked")
    assert dialog.provider_row.has_css_class("error")
    dialog._on_provider_chosen(CUSTOM)
    dialog.test_button.emit("clicked")
    assert dialog.url_row.has_css_class("error")
    dialog.url_row.set_text("http://localhost:1/v1/")
    assert not dialog.url_row.has_css_class("error")
    dialog.test_button.emit("clicked")
    assert dialog.model_row.has_css_class("error") and dialog.result.has_css_class("error") and not calls

    dialog._on_model_chosen(AakaarModel("broken", "broken"))
    dialog.test_button.emit("clicked")
    assert dialog.result_spinner.get_visible() and not dialog.test_button.get_sensitive()
    wait_for(lambda: dialog.result.has_css_class("error"))
    assert dialog.result_label.get_label() == "No such model"
    assert not assistant.is_configured() and not dialog.services_group.get_visible()

    # Whatever happens, it can be tried again
    dialog._on_model_chosen(AakaarModel("crash", "crash"))
    dialog.test_button.emit("clicked")
    wait_for(lambda: "Something else" in dialog.result_label.get_label())
    assert dialog.test_button.get_sensitive()

    dialog._on_model_chosen(AakaarModel("small", "small"))
    dialog.test_button.emit("clicked")
    wait_for(lambda: dialog.result.has_css_class("success"))
    assert calls[-1] == ("http://localhost:1/v1", "", "small")
    # The tests have no password store
    assert dialog.keyring_label.get_label() == "Kept until Aakaar is closed"
    assert get_status(dialog) == ("connected", "Connected to small")
    assert dialog.services_group.get_visible() and dialog.test_button.get_sensitive()
    assert AakaarAgentDialog().stack.get_visible_child_name() == "api"

    dialog._service_rows[0].remove.emit("clicked")
    assert not assistant.is_configured() and not dialog.services_group.get_visible()
    assert not dialog.url_row.get_text() and not dialog.model and dialog.provider is None
    assert get_status(dialog)[0] == "listening"
