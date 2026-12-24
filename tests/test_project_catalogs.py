#!/usr/bin/pytest
# SPDX-FileCopyrightText: Juan Pablo Ugarte, Aakaar developers
# SPDX-License-Identifier: LGPL-2.1-only

"""
Test Project Catalogs API
"""

import pytest

from aakaar import AakaarProject


def aakaar_catalog_data_test(target_tk):
    # Create new project
    project = AakaarProject(target_tk=target_tk)

    # Check for a known iface
    row = project.db.execute("SELECT parent_id FROM type WHERE type_id='GtkOrientable';").fetchall()
    assert row is not None
    assert len(row) == 1
    assert row[0][0] == "interface"

    # Check a know iface property
    row = project.db.execute(
        "SELECT property_id FROM property WHERE owner_id='GtkOrientable' AND property_id='orientation';"
    ).fetchall()
    assert row is not None
    assert len(row) == 1

    # Check a type has the iface
    row = project.db.execute("SELECT iface_id FROM type_iface WHERE type_id='GtkBox' AND iface_id='GtkOrientable';").fetchall()
    assert row is not None
    assert len(row) == 1


def test_gtk3_project_catalogs_data():
    aakaar_catalog_data_test("gtk+-3.0")


def test_gtk4_project_catalogs_data():
    aakaar_catalog_data_test("gtk-4.0")


@pytest.mark.parametrize("name, prefix", [("aakaar", "Aakaar"), ("cambalache", "Cmb")])
def test_catalog_types(tmp_path, name, prefix):
    """Catalogs made for Cambalache use its names for the types that every catalog can use"""
    catalog = tmp_path / "test-1.0.xml"
    none = ",None" * 13
    catalog.write_text(f"""<?xml version='1.0' encoding='UTF-8' standalone='no'?>
<!DOCTYPE {name}-catalog SYSTEM "{name}-catalog.dtd">
<{name}-catalog name="test" namespace="Test" prefix="Test" version="1.0" targets="1.0" depends="gtk-4.0">
  <type>("TestBox","GtkWidget","test",None,None,None,None,None,None,None)</type>
  <property>
    ("TestBox","icon","{prefix}IconName",None,None{none}),
    ("TestBox","note","{prefix}Text",None,None{none})
  </property>
</{name}-catalog>
""")
    project = AakaarProject(target_tk="gtk-4.0")
    project.db.load_catalog("test-1.0", path=str(catalog), third_party=True)

    rows = project.db.execute("SELECT property_id, type_id FROM property WHERE owner_id='TestBox' ORDER BY property_id;")
    assert rows.fetchall() == [("icon", "AakaarIconName"), ("note", "AakaarText")]
