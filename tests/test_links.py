#!/usr/bin/pytest
#
# Tests of links between elements
#
# Copyright (C) 2026  Aakaar developers
#
# This library is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation;
# version 2.1 of the License.
#
# library is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
# Lesser General Public License for more details.
#
# You should have received a copy of the GNU Lesser General Public
# License along with this library; if not, write to the Free Software
# Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston, MA  02110-1301  USA
#
# SPDX-License-Identifier: LGPL-2.1-only
#

import os
import subprocess
import sys

import pytest

from aakaar import AakaarProject
from aakaar.aakaar_links import (
    add_link,
    change_link,
    get_actions,
    get_link_problem,
    get_links,
    get_preview_data,
    get_targets,
    get_triggers,
    remove_link,
)


@pytest.fixture(params=["gtk-4.0", "gtk+-3.0"])
def project(request, tmp_path):
    project = AakaarProject(target_tk=request.param, filename=str(tmp_path / "test.aakaar"))
    ui = project.add_ui(str(tmp_path / "main.ui"))
    win = project.add_object(ui.ui_id, "GtkWindow", "win")
    box = project.add_object(ui.ui_id, "GtkBox", "box", win.object_id)
    project.add_object(ui.ui_id, "GtkButton", "button", box.object_id)
    project.add_object(ui.ui_id, "GtkLabel", None, box.object_id)
    project.add_object(ui.ui_id, "GtkSwitch", "switch", box.object_id)
    stack = project.add_object(ui.ui_id, "GtkStack", "stack", box.object_id)
    project.add_object(ui.ui_id, "GtkImage", "page", stack.object_id)
    project.add_object(ui.ui_id, "GtkWindow", "other")
    return project


def get(project, name):
    ui = project.get_ui_list()[0]
    if name == "label":
        row = project.db.execute("SELECT object_id FROM object WHERE type_id='GtkLabel';").fetchone()
        return project.get_object_by_id(ui.ui_id, row[0])
    return project.get_object_by_name(ui.ui_id, name)


def summary(project):
    links = get_links(project, project.get_ui_list()[0].ui_id)
    return [(link.source.name, link.trigger, link.action, link.target.name, link.signal.handler) for link in links]


CLICK = ("button", "clicked", "toggle", "label", "on_button_clicked")


def test_choices(project):
    button = get(project, "button")
    assert [e.signal_id for e in get_triggers(button)] == ["clicked"]
    assert not get_triggers(get(project, "label"))

    assert get_actions(button, button) == []
    assert get_actions(button, get(project, "label")) == ["toggle", "show", "hide"]
    assert get_actions(button, get(project, "page"))[0] == "page"
    assert get_actions(button, get(project, "other")) == ["open", "close"]
    assert get_actions(button, get(project, "win")) == ["close"]
    assert button not in get_targets(button)

    assert get_link_problem(button, button)
    assert get_link_problem(get(project, "label"), button)
    with pytest.raises(ValueError):
        add_link(button, button)
    with pytest.raises(ValueError):
        add_link(button, get(project, "label"), "page")
    assert summary(project) == []


def test_add_is_one_undo_step(project):
    index = project.history_index
    add_link(get(project, "button"), get(project, "label"))
    assert summary(project) == [CLICK]
    assert len(get(project, "button").signals) == 1

    project.undo()
    assert project.history_index == index
    assert summary(project) == []
    assert get(project, "button").signals == []
    project.redo()
    assert summary(project) == [CLICK]


def test_change_and_remove(project):
    link = add_link(get(project, "switch"), get(project, "label"))
    link = change_link(link, action="hide")
    assert link.action == "hide"

    # The new target can not be hidden
    link = change_link(link, target=get(project, "other"))
    assert summary(project)[0][2:4] == ("open", "other")
    project.undo()
    assert summary(project)[0][2:4] == ("hide", "label")
    project.redo()

    remove_link(get_links(project, link.source.ui_id)[0])
    assert summary(project) == []
    assert link.source.signals == []
    project.undo()
    assert summary(project)[0][2:4] == ("open", "other")


def test_change_trigger(tmp_path):
    project = AakaarProject(target_tk="gtk-4.0", filename=str(tmp_path / "test.aakaar"))
    ui = project.add_ui(str(tmp_path / "main.ui"))
    win = project.add_object(ui.ui_id, "GtkWindow", "win")
    box = project.add_object(ui.ui_id, "GtkBox", "box", win.object_id)
    toggle = project.add_object(ui.ui_id, "GtkToggleButton", "toggle", box.object_id)
    label = project.add_object(ui.ui_id, "GtkLabel", "label", box.object_id)

    link = add_link(toggle, label)
    change_link(link, trigger="clicked")
    assert summary(project) == [("toggle", "clicked", "toggle", "label", "on_toggle_clicked")]
    project.undo()
    assert summary(project) == [("toggle", "toggled", "toggle", "label", "on_toggle_toggled")]


def test_save_and_load(project, tmp_path):
    path = project.filename
    project.save()
    assert "<link" not in (tmp_path / "test.aakaar").read_text()

    add_link(get(project, "button"), get(project, "label"))
    add_link(get(project, "switch"), get(project, "other"))
    # Names are needed to save them
    get(project, "label").name = None
    before = summary(project)
    project.save()

    ui = (tmp_path / "main.ui").read_text()
    assert "<link" not in ui
    assert '<signal name="clicked" handler="on_button_clicked"/>' in ui

    loaded = AakaarProject(filename=path)
    after = summary(loaded)
    assert after[0] == CLICK
    assert after[1] == before[1] == ("switch", "notify::active", "open", "other", "on_switch_active_changed")
    # Nothing twice
    loaded.save()
    assert (tmp_path / "main.ui").read_text() == ui
    assert summary(AakaarProject(filename=path)) == after


def test_ui_file_has_the_last_word(project, tmp_path):
    add_link(get(project, "button"), get(project, "label"))
    add_link(get(project, "switch"), get(project, "label"), "show")
    project.save()

    ui = tmp_path / "main.ui"
    ui.write_text(ui.read_text().replace('<signal name="clicked" handler="on_button_clicked"/>', ""))
    loaded = AakaarProject(filename=project.filename)
    assert [link[0] for link in summary(loaded)] == ["switch"]


def test_remove_elements(project):
    button, label = get(project, "button"), get(project, "label")
    add_link(button, label)
    add_link(button, get(project, "page"))
    assert len(button.signals) == 2

    # Something with the target inside
    project.remove_object(get(project, "stack"))
    assert summary(project) == [CLICK]
    assert len(button.signals) == 1
    project.undo()
    assert len(summary(project)) == 2
    assert len(button.signals) == 2

    # The source
    project.remove_object(button)
    assert summary(project) == []
    project.undo()
    assert len(summary(project)) == 2

    # Everything
    project.remove_ui(project.get_ui_list()[0])
    assert project.db.execute("SELECT count(*) FROM object_link;").fetchone()[0] == 0
    project.undo()
    assert len(summary(project)) == 2


def test_code_edit_keeps_links(project):
    add_link(get(project, "button"), get(project, "label"))
    ui = project.get_ui_list()[0]
    code = project.db.tostring(ui.ui_id)

    project.set_ui_code(ui, code.replace('id="box"', 'id="content"'))
    assert summary(project) == [CLICK]
    project.set_ui_code(ui, code.replace('<signal name="clicked" handler="on_button_clicked"/>', ""))
    assert summary(project) == []
    project.undo()
    assert summary(project) == [CLICK]


def test_reload_keeps_links(project):
    add_link(get(project, "button"), get(project, "label"))
    project.save()
    project.get_ui_list()[0].reload()
    assert summary(project) == [CLICK]


def test_preview_data(project):
    label, other = get(project, "label"), get(project, "other")
    add_link(get(project, "button"), label, "show")
    label.properties_dict["visible"].value = "False"
    add_link(get(project, "switch"), other, "open")
    data = get_preview_data(project, label.ui_id)
    assert data["hidden"] == sorted([label.object_id, other.object_id])
    assert data["links"][0] == {
        "source": get(project, "button").object_id, "target": label.object_id, "signal": "clicked", "action": "show"
    }

    # Something has to be there to start with
    button = project.add_object(label.ui_id, "GtkButton", "back", other.object_id)
    add_link(button, get(project, "win"), "open")
    assert get(project, "win").object_id not in get_preview_data(project, label.ui_id)["hidden"]


@pytest.mark.parametrize("version", ["4.0", "3.0"])
def test_preview_runs_links(version):
    script = os.path.join(os.path.dirname(__file__), "merengue_links.py")
    result = subprocess.run([sys.executable, script, version], capture_output=True, text=True, timeout=30)
    assert "LINKS-OK" in result.stdout, result.stderr
