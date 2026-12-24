#!/usr/bin/pytest
# SPDX-FileCopyrightText: Fernando Ripoll, Aakaar developers
# SPDX-License-Identifier: LGPL-2.1-only

"""
import .ui files into aakaar and export to compare results
"""
import os
import pytest

from aakaar import AakaarProject, config


@pytest.mark.parametrize("target_tk,filename", [
    ("gtk+-3.0", "accessibility.ui"),
    ("gtk+-3.0", "bindings.ui"),
    ("gtk+-3.0", "children.ui"),
    ("gtk+-3.0", "comboboxtext.ui"),
    ("gtk+-3.0", "custom_fragment.ui"),
    ("gtk+-3.0", "custom_type.ui"),
    ("gtk+-3.0", "dialog.ui"),
    ("gtk+-3.0", "filefilter.ui"),
    ("gtk+-3.0", "label.ui"),
    ("gtk+-3.0", "levelbar.ui"),
    ("gtk+-3.0", "liststore.ui"),
    ("gtk+-3.0", "menu.ui"),
    ("gtk+-3.0", "packing.ui"),
    ("gtk+-3.0", "scale.ui"),
    ("gtk+-3.0", "signals.ui"),
    ("gtk+-3.0", "sizegroup.ui"),
    ("gtk+-3.0", "style.ui"),
    ("gtk+-3.0", "template.ui"),
    ("gtk+-3.0", "treestore.ui"),
    ("gtk+-3.0", "window.ui"),
    ("gtk-4.0", "accessibility.ui"),
    ("gtk-4.0", "adwbreakpoint.ui"),
    ("gtk-4.0", "bindings.ui"),
    ("gtk-4.0", "children.ui"),
    ("gtk-4.0", "comboboxtext.ui"),
    ("gtk-4.0", "custom_fragment.ui"),
    ("gtk-4.0", "custom_type.ui"),
    ("gtk-4.0", "expression.ui"),
    ("gtk-4.0", "filefilter.ui"),
    ("gtk-4.0", "inline_object.ui"),
    ("gtk-4.0", "label.ui"),
    ("gtk-4.0", "layout.ui"),
    ("gtk-4.0", "liststore.ui"),
    ("gtk-4.0", "menu.ui"),
    ("gtk-4.0", "signals.ui"),
    ("gtk-4.0", "stack_page.ui"),
    ("gtk-4.0", "string_list.ui"),
    ("gtk-4.0", "style.ui"),
    ("gtk-4.0", "template.ui"),
    ("gtk-4.0", "treestore.ui"),
    ("gtk-4.0", "ui_comments.ui"),
    ("gtk-4.0", "window.ui"),
])
def test_(target_tk, filename):
    """
    import .ui file and compare it with the exported version
    """
    path = os.path.join(os.path.dirname(__file__), target_tk, filename)
    str_original = open(path, "r").read()

    project = AakaarProject(target_tk=target_tk)
    ui, msgs, detail_msg = project.import_file(path)

    assert (ui)
    assert (msgs is None)
    assert (detail_msg is None)

    str_exported = project.db.tostring(ui.ui_id)

    # Remove "Created with" comment since version will not match
    str_original = "\n".join([ l for l in str_original.splitlines() if not l.startswith(("<!-- Created with Aakaar", "<!-- Created with Cambalache"))])
    str_exported = "\n".join([ l for l in str_exported.splitlines() if not l.startswith(("<!-- Created with Aakaar", "<!-- Created with Cambalache"))])

    assert str_exported == str_original


@pytest.mark.parametrize("library_id,prefix", [("libadwaita", "Adw"), ("libadapta", "Adap")])
@pytest.mark.parametrize("requires", [True, False])
def test_import_enables_library(tmp_path, library_id, prefix, requires):
    """
    Types of a disabled library would be imported as one block that can not be edited
    """
    project = AakaarProject(target_tk="gtk-4.0")
    if library_id not in project.library_info:
        pytest.skip(f"built without {library_id}")

    path = tmp_path / "window.ui"
    lib = f'<requires lib="{library_id}" version="1.4"/>' if requires else ""
    path.write_text(f"""<interface>{lib}
  <template class="MyWindow" parent="{prefix}ApplicationWindow">
    <property name="content">
      <object class="{prefix}ToolbarView">
        <child type="top"><object class="{prefix}HeaderBar"/></child>
        <property name="content"><object class="GtkButton" id="button"/></property>
      </object>
    </property>
  </template>
</interface>""")

    assert not project.library_info[library_id].enabled
    ui, msgs, detail_msg = project.import_file(str(path))

    assert msgs is None
    assert project.library_info[library_id].enabled
    assert project.get_object_by_name(ui.ui_id, "button").type_id == "GtkButton"
    types = [row[0] for row in project.db.execute("SELECT type_id FROM object ORDER BY object_id;")]
    assert types == [f"{prefix}ApplicationWindow", f"{prefix}ToolbarView", f"{prefix}HeaderBar", "GtkButton"]


def test_import_leaves_unused_libraries_disabled():
    project = AakaarProject(target_tk="gtk-4.0")
    project.import_file(os.path.join(os.path.dirname(__file__), "gtk-4.0", "window.ui"))
    assert not any(info.enabled for info in project.library_info.values() if info.third_party)
