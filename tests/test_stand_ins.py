#!/usr/bin/pytest
# SPDX-FileCopyrightText: Aakaar developers
# SPDX-License-Identifier: LGPL-2.1-only

"""
Elements of libraries which Aakaar does not have: they are always offered, and the canvas shows a box for them
"""

import json
import os
import subprocess
import sys

import pytest

from aakaar import AakaarProject
from aakaar import aakaar_own_templates as own
from aakaar.aakaar_dependencies import get_dependencies_text, is_installed
from aakaar.aakaar_library_info import ON_DEMAND
from aakaar.aakaar_library_row import AakaarLibraryRow
from aakaar.aakaar_picture import get_pictures
from aakaar.aakaar_placement import add_element, add_part, drop_element, get_add_problem
from aakaar.aakaar_plain_names import get_elements, get_type_name

from .test_agent_screens import start

KEYS = {"vteterminal": ("vte", "VteTerminal"), "shumatesimplemap": ("libshumate", "ShumateSimpleMap")}


@pytest.fixture
def project(tmp_path):
    project = AakaarProject(target_tk="gtk-4.0")
    project.filename = str(tmp_path / "app.aakaar")
    project.set_selection([project.add_ui(str(tmp_path / "main.ui"))])
    return project


def get_element(key):
    return next(element for element in get_elements() if element.key == key)


def add(project, key):
    element = get_element(key)
    return add_element(project, element.get_info(project), element.properties, element.name)


@pytest.mark.parametrize("key", KEYS)
def test_adding_switches_the_library_on(project, tmp_path, key):
    library_id, type_id = KEYS[key]
    library, element = project.library_info[library_id], get_element(key)

    # It is offered, and nothing of it is in the project before it is used
    assert element.get_info(project).type_id == type_id and not library.enabled
    assert get_add_problem(project, element.get_info(project)) is None
    project.save()
    assert library_id not in (tmp_path / "app.aakaar").read_text()

    obj = add(project, key)
    assert obj.type_id == type_id and library.enabled and obj.parent.type_id == "GtkWindow"
    assert set(element.properties) <= set(obj.properties_dict)
    assert f"\n{library_id} >= " in get_dependencies_text(project)
    project.save()
    assert library_id in (tmp_path / "app.aakaar").read_text()

    # The file has the real one, with nothing of the box
    code = (tmp_path / "main.ui").read_text()
    assert f'<object class="{type_id}"' in code and f'<requires lib="{library_id}"' in code and "StandIn" not in code

    again = AakaarProject(filename=project.filename)
    assert again.library_info[library_id].enabled
    assert type_id in [row[0] for row in again.db.execute("SELECT type_id FROM object;")]


def test_not_in_gtk3():
    project = AakaarProject(target_tk="gtk+-3.0")
    assert not any(get_element(key).get_info(project) for key in KEYS)
    assert not ON_DEMAND & set(project.library_info)


def test_others_have_to_be_switched_on(project):
    assert project.find_type("GtkSourceView") is None and project.find_type("AdwBanner") is None
    ui = project.get_ui_list()[0]
    window = project.add_object(ui.ui_id, "GtkWindow")
    assert project.add_object(ui.ui_id, "AdwBanner", None, window.object_id) is None
    assert not any(info.enabled for info in project.library_info.values() if info.third_party)


def test_versions(project):
    terminal = add(project, "vteterminal")
    assert "vte >= 0.70\n" in get_dependencies_text(project)
    terminal.properties_dict["scrollback-lines"].value = "1000"
    assert "vte >= 0.70\n" in get_dependencies_text(project)
    # New in that version, and not the 3.91 of its interface
    terminal.properties_dict["scroll-on-insert"].value = "True"
    assert "vte >= 0.76\n" in get_dependencies_text(project)


def test_drop(project):
    ui = project.get_ui_list()[0]
    window = project.add_object(ui.ui_id, "GtkWindow")
    area = project.add_object(ui.ui_id, "GtkScrolledWindow", None, window.object_id)
    element = get_element("vteterminal")
    obj = drop_element(project, element.get_info(project), element.properties, element.name, area, {})
    assert obj.parent is area and project.library_info["vte"].enabled
    project.undo()
    assert [row[0] for row in project.db.execute("SELECT type_id FROM object ORDER BY object_id;")] == \
        ["GtkWindow", "GtkScrolledWindow"]


def test_saved_part(project, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    ui = project.get_ui_list()[0]
    box = project.add_object(ui.ui_id, "GtkBox", "box")
    project.add_object(ui.ui_id, "VteTerminal", "terminal", box.object_id)
    own.save_part(box, "Console")

    other = AakaarProject(target_tk="gtk-4.0")
    other.set_selection([other.add_ui("other.ui")])
    part = own.get_parts("gtk-4.0")[0]
    assert part.get_problem(other) is None and not other.library_info["vte"].enabled
    assert add_part(other, part.item, part.name)
    assert other.library_info["vte"].enabled and 'class="VteTerminal"' in other.db.tostring(1)


def test_names():
    assert get_type_name("VteTerminal") == "Terminal"
    assert get_type_name("ShumateSimpleMap") == get_type_name("ShumateMap") == "Map"
    assert get_type_name("ShumateMarker") == "Map marker"


# The box


def test_picture(project):
    window = add(project, "vteterminal").parent
    ui = project.get_ui_list()[0]
    [(_id, *size, picture)] = get_pictures(project, ui)
    assert size == [480, 360] and picture
    project.set_selection([window])
    assert add(project, "shumatesimplemap")
    [(_id, *size, both)] = get_pictures(project, ui)
    assert size == [480, 360] and both != picture


def get_value(prop):
    """Something which is not the default"""
    info = prop.info
    if info.is_object:
        return None
    if info.type_id == "gboolean":
        return "False" if prop.value == "True" else "True"
    if info.type_id in ("gint", "guint", "gdouble", "gfloat"):
        return str(min(float(info.maximum), 3)).removesuffix(".0")
    types = prop.object.project.type_info
    if enum := getattr(types.get(info.type_id), "enum", None):
        return list(enum)[-1][1]
    return "text"


def test_every_property_of_every_element(project):
    """One which the stand-in does not know would stop the whole screen from loading"""
    ui = project.get_ui_list()[0]
    window = project.add_object(ui.ui_id, "GtkWindow")
    box = project.add_object(ui.ui_id, "GtkBox", None, window.object_id)
    n_types, n_properties = 0, 0
    for library_id in ON_DEMAND:
        for info in project.library_info[library_id].type_info.values():
            if not info.is_object:
                continue
            n_types += 1
            obj = project.add_object(ui.ui_id, info.type_id, None, box.object_id)
            assert obj, info.type_id
            own_ones = {"GtkScrollable", info.type_id}
            for prop in obj.properties:
                if prop.info.owner_id in own_ones and (value := get_value(prop)) is not None:
                    prop.value = value
                    n_properties += 1
    assert n_types == 7 and n_properties > 40
    assert get_pictures(project, ui)[0][-1]


def test_child_of_a_marker(project):
    ui = project.get_ui_list()[0]
    window = project.add_object(ui.ui_id, "GtkWindow")
    marker = project.add_object(ui.ui_id, "ShumateMarker", None, window.object_id)
    [before] = get_pictures(project, ui)
    project.add_object(ui.ui_id, "GtkLabel", "text", marker.object_id, inline_property="child")
    assert '<property name="child">' in project.db.tostring(ui.ui_id)
    [after] = get_pictures(project, ui)
    assert after[-1] != before[-1]


def test_canvas(project):
    """What is changed while the window is on the canvas"""
    library = project.library_info["vte"]
    if is_installed(library):
        pytest.skip("Shows the real one here")
    terminal = add(project, "vteterminal")
    data = {
        "namespace": library.namespace, "version": library.version, "object_types": library.object_types,
        "stand_ins": library.get_stand_ins(), "xml": project.db.tostring(1, merengue=True), "id": terminal.object_id,
    }
    script = os.path.join(os.path.dirname(__file__), "merengue_stand_ins.py")
    result = subprocess.run(
        [sys.executable, script], input=json.dumps(data), capture_output=True, text=True, timeout=60,
        env={**os.environ, "PYTHONPATH": os.path.dirname(os.path.dirname(__file__))},
    )
    assert result.returncode == 0, result.stderr
    assert "CRITICAL" not in result.stderr and "stand-in" not in result.stderr, result.stderr


def test_settings(project):
    for library_id, name in {"vte": "VTE, a terminal", "libshumate": "libshumate, maps"}.items():
        library = project.library_info[library_id]
        row = AakaarLibraryRow(info=library)
        assert row.label.get_text() == name
        assert (row.description.get_text() == "Drawn as a box") == (not is_installed(library))


def test_agent(tmp_path):
    session = start(tmp_path)
    assert session.call("type_list", {"query": "terminal"})["in_other_libraries"] == {"vte": ["VteTerminal"]}
    added = session.call("object_add", {"type": "GtkWindow", "name": "win", "children": [
        {"type": "VteTerminal", "name": "shell", "properties": {"scrollback-lines": 5000}}]})
    assert added["new_library"].startswith("The application needs vte now")
    assert ("show a box" in added["new_library"]) == (not is_installed(session.project.library_info["vte"]))
