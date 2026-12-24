#!/usr/bin/pytest
#
# Replace the contents of files with edited code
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

import glob
import os
import pytest

from aakaar import AakaarProject
from aakaar.aakaar_project import AakaarCodeError

HERE = os.path.dirname(__file__)
FILES = [
    os.path.relpath(path, HERE)
    for tk in ["gtk+-3.0", "gtk-4.0"]
    for path in sorted(glob.glob(os.path.join(HERE, tk, "*.ui")))
]

CODE = """<interface>
  <requires lib="gtk" version="4.0"/>
  <object class="GtkWindow" id="win">
    <child>
      <object class="GtkButton" id="button">
        <property name="label">One</property>
        <signal name="clicked" handler="on_click"/>
      </object>
    </child>
  </object>
</interface>"""

TEMPLATE = """<interface>
  <template class="{name}" parent="{parent}">
    <property name="visible">True</property>
  </template>
</interface>"""


def dump(project):
    """Every row of the project"""
    tables = ["ui", "ui_library", "css_ui", "object", "object_property", "object_layout_property",
              "object_data", "object_data_arg", "gresource"]
    retval = {table: sorted(project.db.execute(f"SELECT * FROM {table};").fetchall(), key=repr) for table in tables}
    return retval


def walk(parent):
    """What the tree of elements shows"""
    return [(obj.object_id, obj.type_id, walk(obj)) for obj in [parent.get_item(i) for i in range(parent.get_n_items())]]


@pytest.fixture
def ui():
    project = AakaarProject(target_tk="gtk-4.0")
    ui = project.add_ui()
    project.set_ui_code(ui, CODE)
    project._keep = ui
    yield ui


@pytest.fixture(scope="module")
def shared():
    """Creating a project is slow, use one for each toolkit"""
    projects = {}
    yield lambda tk: projects.get(tk) or projects.setdefault(tk, AakaarProject(target_tk=tk))


@pytest.mark.parametrize("filename", FILES)
def test_same_code(shared, filename):
    project = shared(os.path.dirname(filename))
    ui, msgs, details = project.import_file(os.path.join(HERE, filename))
    code = project.db.tostring(ui.ui_id)
    before, tree = dump(project), walk(ui)
    broken = project.db.execute("PRAGMA foreign_key_check;").fetchall()

    project.set_ui_code(ui, code)
    assert project.db.tostring(ui.ui_id) == code
    after = dump(project)

    project.undo()
    assert project.db.tostring(ui.ui_id) == code
    assert dump(project) == before
    assert walk(ui) == tree
    project.redo()
    assert dump(project) == after
    assert project.db.execute("PRAGMA foreign_key_check;").fetchall() == broken

    project.remove_ui(ui)
    project.clear_history()


def test_replace(ui):
    project = ui.project
    css = project.add_css()
    css.add_ui(ui)
    button = project.get_object_by_name(ui.ui_id, "button")
    project.set_selection([button])
    index = project.history_index

    changes = []
    ui.connect("items-changed", lambda *args: changes.append(args[1:]))
    project.set_ui_code(ui, CODE.replace("One", "Two"))

    new = project.get_object_by_name(ui.ui_id, "button")
    assert new is not button
    assert new.properties_dict["label"].value == "Two"
    assert [s.handler for s in new.signals] == ["on_click"]
    assert project.get_selection() == [new]
    assert css.provider_for == [ui.ui_id]
    assert changes == [(0, 1, 1)]

    project.undo()
    assert project.history_index == index
    old = project.get_object_by_name(ui.ui_id, "button")
    assert old.properties_dict["label"].value == "One"
    assert [s.handler for s in old.signals] == ["on_click"]
    assert project.get_selection() == [old]


@pytest.mark.parametrize("code, message", [
    ("<interface>\n<object>", "Line 2: "),
    ("", ""),
    ("<nope/>", "nope"),
    (CODE.replace("clicked", "clicker"), "clicker"),
    (CODE.replace('id="win"', 'id="button"'), "Line 5: "),
    (CODE.replace('name="label"', ""), "name"),
    ('<interface><requires lib="gtk+" version="3.0"/></interface>', "gtk+"),
])
def test_errors(ui, code, message):
    project = ui.project
    project.undo()
    project.redo()
    project.add_object(ui.ui_id, "GtkBox")
    project.undo()
    before = dump(project), project.history_index, project.history_index_max
    button = project.get_object_by_name(ui.ui_id, "button")

    with pytest.raises(AakaarCodeError) as error:
        project.set_ui_code(ui, code)
    assert message in str(error.value)

    # Even redo still works
    assert (dump(project), project.history_index, project.history_index_max) == before
    assert project.get_object_by_name(ui.ui_id, "button") is button
    project.redo()
    assert ui.n_items == 2


def test_unknown_class_is_kept(ui):
    project = ui.project
    project.set_ui_code(ui, CODE.replace("GtkButton", "MyButton").replace("</requires>", ""))
    assert 'class="MyButton"' in project.db.tostring(ui.ui_id)


def test_library_is_enabled(ui):
    ui.project.set_ui_code(ui, CODE.replace("GtkWindow", "AdwBin"))
    assert ui.project.library_info["libadwaita"].enabled
    assert ui.project.get_object_by_name(ui.ui_id, "win").type_id == "AdwBin"


def test_template(ui):
    project = ui.project
    project.set_ui_code(ui, TEMPLATE.format(name="MyBox", parent="GtkBox"))
    assert project.type_info["MyBox"].parent_id == "GtkBox"

    # Same class, another parent
    project.set_ui_code(ui, TEMPLATE.format(name="MyBox", parent="GtkGrid"))
    assert project.type_info["MyBox"].parent_id == "GtkGrid"

    project.set_ui_code(ui, TEMPLATE.format(name="MyGrid", parent="GtkGrid"))
    assert "MyBox" not in project.type_info
    project.undo()
    assert "MyGrid" not in project.type_info
    assert "MyBox" in project.type_info
    project.redo()
    assert "MyGrid" in project.type_info

    # Used somewhere else
    other = project.add_ui()
    instance = project.add_object(other.ui_id, "MyGrid")
    with pytest.raises(AakaarCodeError):
        project.set_ui_code(ui, CODE)
    project.set_ui_code(ui, TEMPLATE.format(name="MyGrid", parent="GtkGrid").replace("True", "False"))
    assert project.get_object_by_id(other.ui_id, instance.object_id) is instance

    project.remove_ui(other)
    project.set_ui_code(ui, CODE)
    assert "MyGrid" not in project.type_info


def test_gresource():
    project = AakaarProject(target_tk="gtk-4.0")
    bundle = project.add_gresource("gresources", gresources_filename="app.gresource.xml")
    code = '<gresources><gresource prefix="/{0}"><file>a.png</file><file alias="c">b.png</file></gresource></gresources>'
    project.set_gresource_code(bundle, code.format("one"))
    file = bundle.get_item(0).get_item(1)
    assert file.file_filename == "b.png"
    before = dump(project)

    project.set_selection([file])
    project.set_gresource_code(bundle, code.format("two").replace('<file alias="c">b.png</file>', ""))
    assert project.get_selection() == [bundle]
    assert bundle.get_item(0).gresource_prefix == "/two"
    assert bundle.get_item(0).n_items == 1
    project.undo()
    assert dump(project) == before
    assert bundle.get_item(0).get_item(1).file_alias == "c"

    with pytest.raises(AakaarCodeError):
        project.set_gresource_code(bundle, "<gresources><oops/></gresources>")
    assert dump(project) == before
