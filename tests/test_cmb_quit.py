#!/usr/bin/pytest
#
# SPDX-FileCopyrightText: Aakaar developers
# SPDX-License-Identifier: LGPL-2.1-only
from unittest import mock

from gi.repository import Gtk

from aakaar.app.cmb_application import CmbApplication, untitled_project_path


def test_untitled_project_path(tmp_path):
    home = str(tmp_path)
    assert untitled_project_path("Untitled 1.cmb", home) == f"{home}/Untitled 1.cmb"
    assert untitled_project_path("notes", home) == f"{home}/notes.cmb"
    assert untitled_project_path("  ", home) == f"{home}/Untitled.cmb"
    assert untitled_project_path("/elsewhere/app.cmb", home) == "/elsewhere/app.cmb"

    # Existing files are not overwritten
    (tmp_path / "notes.cmb").write_text("")
    assert untitled_project_path("notes", home) == f"{home}/notes 2.cmb"


def fake_window(filename, saves=True):
    window = mock.MagicMock()
    window.project.filename = filename
    window.actions["save"].get_enabled.return_value = True

    def save_project():
        window.actions["save"].get_enabled.return_value = not saves
        return False

    window.save_project.side_effect = save_project
    return window


def save_all_and_quit(windows):
    """Press Save in the quit dialog and return the application"""
    dialog = mock.MagicMock()
    for window in windows:
        window._close_project_dialog_new.return_value = dialog

    app = mock.MagicMock()
    app._CmbApplication__get_windows.return_value = windows
    CmbApplication.check_can_quit(app)

    callback = dialog.connect.call_args.args[1]
    callback(dialog, Gtk.ResponseType.ACCEPT, None)
    return app


def test_quit_keeps_every_filename(tmp_path, monkeypatch):
    monkeypatch.setattr("aakaar.app.cmb_application.GLib.get_home_dir", lambda: str(tmp_path))

    # A saved project before and after an untitled one
    windows = [fake_window("/a/first.cmb"), fake_window(None), fake_window("/a/last.cmb")]
    app = save_all_and_quit(windows)

    assert [w.project.filename for w in windows] == ["/a/first.cmb", f"{tmp_path}/Untitled 1.cmb", "/a/last.cmb"]
    app.quit.assert_called_once()


def test_quit_is_cancelled_when_saving_fails():
    windows = [fake_window("/a/first.cmb", saves=False), fake_window("/a/last.cmb")]
    app = save_all_and_quit(windows)

    app.quit.assert_not_called()
    windows[0].present.assert_called_once()
