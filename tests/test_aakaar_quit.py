#!/usr/bin/pytest
#
# SPDX-FileCopyrightText: Aakaar developers
# SPDX-License-Identifier: LGPL-2.1-only
from unittest import mock

from aakaar.app.aakaar_application import AakaarApplication, untitled_project_path


def test_untitled_project_path(tmp_path):
    home = str(tmp_path)
    assert untitled_project_path("Untitled 1.aakaar", home) == f"{home}/Untitled 1.aakaar"
    assert untitled_project_path("notes", home) == f"{home}/notes.aakaar"
    assert untitled_project_path("  ", home) == f"{home}/Untitled.aakaar"
    assert untitled_project_path("/elsewhere/app.aakaar", home) == "/elsewhere/app.aakaar"
    assert untitled_project_path("/elsewhere/app.cmb", home) == "/elsewhere/app.cmb"

    # Existing files are not overwritten
    (tmp_path / "notes.aakaar").write_text("")
    assert untitled_project_path("notes", home) == f"{home}/notes 2.aakaar"


def fake_window(filename, saves=True):
    window = mock.MagicMock()
    window.project.filename = filename
    window.actions["save"].get_enabled.return_value = True

    def save_project(on_saved):
        window.actions["save"].get_enabled.return_value = not saves
        if saves:
            on_saved()
        return False

    window.save_project.side_effect = save_project
    return window


def save_all_and_quit(windows):
    """Press Save in the quit dialog and return the application"""
    dialog = mock.MagicMock()
    for window in windows:
        window._close_project_dialog_new.return_value = dialog

    app = mock.MagicMock()
    app._AakaarApplication__get_windows.return_value = windows
    AakaarApplication.check_can_quit(app)

    # The first window comes to the front to ask, the tests are about what happens after the answer
    windows[0].present.assert_called_once()
    windows[0].present.reset_mock()

    callback = dialog.connect.call_args.args[1]
    callback(dialog, "save")
    return app


def test_quit_keeps_every_filename(tmp_path, monkeypatch):
    monkeypatch.setattr("aakaar.app.aakaar_application.GLib.get_home_dir", lambda: str(tmp_path))

    # A saved project before and after an untitled one
    windows = [fake_window("/a/first.cmb"), fake_window(None), fake_window("/a/last.cmb")]
    app = save_all_and_quit(windows)

    assert [w.project.filename for w in windows] == ["/a/first.cmb", f"{tmp_path}/Untitled 1.aakaar", "/a/last.cmb"]
    app.quit.assert_called_once()


def test_quit_remembers_window_size():
    windows = [fake_window("/a/first.aakaar"), fake_window("/a/last.aakaar")]
    save_all_and_quit(windows)
    windows[0].save_window_state.assert_called_once()
    windows[1].save_window_state.assert_not_called()

    # Nothing to save
    app = mock.MagicMock()
    app._AakaarApplication__get_windows.return_value = [windows[0]]
    AakaarApplication.check_can_quit(app)
    assert windows[0].save_window_state.call_count == 2
    app.quit.assert_called_once()

    app._AakaarApplication__get_windows.return_value = []
    AakaarApplication.check_can_quit(app)
    assert app.quit.call_count == 2


def test_quit_waits_for_answers():
    """Such as which format to use, the application quits when all of them are saved"""
    windows = [fake_window("/a/first.cmb"), fake_window("/a/last.aakaar")]
    answers = []
    windows[0].save_project.side_effect = lambda on_saved: answers.append(on_saved) or True
    app = save_all_and_quit(windows)

    app.quit.assert_not_called()
    windows[0].present.assert_called_once()
    windows[1].save_project.assert_not_called()

    answers[0]()
    windows[1].save_project.assert_called_once()
    app.quit.assert_called_once()


def test_quit_is_cancelled_when_saving_fails():
    windows = [fake_window("/a/first.cmb", saves=False), fake_window("/a/last.cmb")]
    app = save_all_and_quit(windows)

    app.quit.assert_not_called()
    windows[0].present.assert_called_once()
