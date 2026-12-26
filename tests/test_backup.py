#!/usr/bin/pytest
#
# Tests of the copies of what is not saved
#
# SPDX-License-Identifier: LGPL-2.1-only
#
import os
import subprocess
import sys

import pytest

from aakaar import AakaarProject
from aakaar import aakaar_backup as backup


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    path = str(tmp_path / "backups")
    monkeypatch.setattr(backup, "_get_directory", lambda: path)
    return path


@pytest.fixture
def project(tmp_path):
    project = AakaarProject(target_tk="gtk-4.0", filename=str(tmp_path / "app.aakaar"))
    project.add_ui(str(tmp_path / "main.ui"))
    project.save()
    return project


def watch(project):
    saved = [project.history_index]
    copy = backup.AakaarBackup(lambda: project.history_index != saved[0])
    copy.watch(project)
    project.connect("saved", lambda project: saved.__setitem__(0, project.history_index))
    return copy


def test_copy_is_there_until_it_is_saved(project, folder):
    copy = watch(project)
    copy.save()
    assert copy.path is None

    project.add_object(1, "GtkWindow", "window")
    copy.save()
    assert os.path.exists(copy.path)
    # Nobody else can read what is in the design
    assert os.stat(folder).st_mode & 0o077 == 0
    # Its application is still there
    assert backup.list_lost_work() == []

    project.save()
    assert os.listdir(folder) == []

    project.add_object(1, "GtkWindow", "other")
    copy.save()
    copy.watch(None)
    assert os.listdir(folder) == []


def test_work_of_a_stopped_application(project, folder, tmp_path):
    """Another process, which ends without a chance to do anything"""
    root = os.path.dirname(os.path.dirname(backup.__file__))
    script = f"""
import os, sys
sys.path.insert(0, {root!r})
from tools.aakaar_init_dev import aakaar_init_dev
aakaar_init_dev()
from aakaar import AakaarProject
from aakaar import aakaar_backup as backup
backup._get_directory = lambda: {folder!r}
project = AakaarProject(filename={project.filename!r})
copy = backup.AakaarBackup(lambda: True)
copy.watch(project)
project.add_object(1, "GtkWindow", "lost")
copy.save()
os._exit(9)
"""
    process = subprocess.run([sys.executable, "-W", "ignore", "-c", script], capture_output=True, text=True, timeout=50)
    assert process.returncode == 9, process.stderr

    assert backup.list_lost_work("/another.aakaar") == []
    work, = backup.list_lost_work(project.filename)
    assert work.filename == project.filename
    recovered = AakaarProject(filename=work.filename, contents=work.contents)
    assert [obj.name for obj in recovered.get_ui_list()[0]] == ["lost"]
    # The file is as it was saved
    assert AakaarProject(filename=project.filename).get_ui_list()[0].get_n_items() == 0

    work.remove()
    assert backup.list_lost_work() == [] and os.listdir(folder) == []


def test_damaged_copy_is_left_alone(folder):
    os.makedirs(folder)
    with open(os.path.join(folder, "bad.json"), "w") as fd:
        fd.write("{")
    assert backup.list_lost_work() == []


def test_copy_is_written_by_itself(project, monkeypatch):
    from gi.repository import GLib
    monkeypatch.setattr(backup, "DELAY", 0.05)
    copy = watch(project)
    project.add_object(1, "GtkWindow", "window")
    loop = GLib.MainLoop()
    GLib.timeout_add(400, loop.quit)
    loop.run()
    assert copy.path
    copy.clear()
