# SPDX-FileCopyrightText: Aakaar developers
# SPDX-License-Identifier: LGPL-2.1-only
"""What an application needs, and projects as one zip file"""

import io
import os
import re
import stat
import zipfile

import pytest

from aakaar import AakaarProject
from aakaar.aakaar_dependencies import get_dependencies, get_dependencies_text, get_installed_version
from aakaar.aakaar_export import export_zip, import_zip
from aakaar.aakaar_plain_names import get_elements


def add(project, ui, type_id, name=None, parent=None, **properties):
    obj = project.add_object(ui.ui_id, type_id, name, parent.object_id if parent else None)
    for property_id, value in properties.items():
        obj.properties_dict[property_id.replace("_", "-")].value = value
    return obj


def requires(project, i=0):
    code = project.db.tostring(project.get_ui_list()[i].ui_id)
    return dict(re.findall(r'<requires lib="(.+?)" version="(.+?)"/>', code))


@pytest.fixture
def project(tmp_path):
    os.mkdir(tmp_path / "shop")
    project = AakaarProject(filename=str(tmp_path / "shop" / "shop.aakaar"), target_tk="gtk-4.0")
    ui = project.add_ui("home.ui")
    add(project, ui, "GtkBox", "box", add(project, ui, "GtkWindow", "home", title="Home"), halign="center")
    return project


# Versions

def test_only_what_is_used_counts(project):
    # GtkWindow and GtkWidget have newer properties, nobody uses them here
    assert requires(project) == {"gtk": "4.0"}
    ui = project.get_ui_list()[0]
    box = project.get_object_by_name(ui.ui_id, "box")
    video = add(project, ui, "GtkGraphicsOffload", "video", box)
    assert requires(project) == {"gtk": "4.14"}
    project.remove_object(video)
    assert requires(project) == {"gtk": "4.0"}


def test_versions_follow_after_opening(project):
    project.save()
    project = AakaarProject(filename=project.filename)
    ui = project.get_ui_list()[0]
    add(project, ui, "GtkGraphicsOffload", "video", project.get_object_by_name(ui.ui_id, "box"))
    assert requires(project) == {"gtk": "4.14"}


@pytest.mark.parametrize("creator, version, expected", [
    # What 0.5 wrote for the same screen
    ("Aakaar 0.5", "4.20", "4.0"),
    ("Aakaar 0.4 Dev", "4.20", "4.0"),
    # Somebody chose these
    ("Aakaar 0.5", "4.10", "4.10"),
    ("Aakaar 0.6", "4.20", "4.20"),
    ("Cambalache 1.0.0", "4.20", "4.20"),
])
def test_versions_of_older_files(project, creator, version, expected):
    project.save()
    path = os.path.join(project.dirname, "home.ui")
    code = open(path).read()
    with open(path, "w") as fd:
        code = re.sub("Created with .* -->", f"Created with {creator} -->", code)
        fd.write(code.replace('lib="gtk" version="4.0"', f'lib="gtk" version="{version}"'))
    project = AakaarProject(filename=project.filename)
    assert requires(project) == {"gtk": expected} and get_dependencies(project) == {"gtk4": expected}


def test_comments_of_versions_stay(tmp_path):
    path = tmp_path / "app.ui"
    path.write_text("""<interface>
  <!-- Our oldest system has this one -->
  <requires lib="gtk" version="4.0"/>
  <object class="GtkWindow" id="window"/>
</interface>""")
    project = AakaarProject(target_tk="gtk-4.0")
    ui = project.import_file(str(path))[0]
    code = project.db.tostring(ui.ui_id)
    assert re.search(r'<!-- Our oldest system has this one -->\s*<requires lib="gtk" version="4.0"/>', code)

    # Typed by somebody, whatever is at the top of it
    code = code.replace('version="4.0"', 'version="4.20"')
    code = re.sub("Created with .* -->", "Created with Aakaar 0.5 -->", code.replace("Our oldest system has this one", "x"))
    project.set_ui_code(ui, code.replace("<!-- x -->", ""))
    assert requires(project) == {"gtk": "4.20"}


def test_taken_over_properties_have_the_version_of_their_library(project):
    project.library_info["libadwaita"].enabled = True
    ui = project.add_ui("other.ui")
    window = add(project, ui, "AdwApplicationWindow", "other")
    project.db.execute(
        "INSERT INTO object_property (ui_id, object_id, owner_id, property_id, value) "
        "VALUES (?, ?, 'AdwApplicationWindow', 'titlebar', '');", (ui.ui_id, window.object_id)
    )
    # It is one of GTK since 4.6
    assert project.db.get_needed_versions(ui.ui_id) == {"gtk": "4.6", "libadwaita": "1.0"}


def test_dependencies(project):
    for library_id in ("libadwaita", "gtksourceview"):
        project.library_info[library_id].enabled = True
    # Only switched on
    assert get_dependencies_text(project) == "gtk4 >= 4.0\n"

    ui = project.add_ui("code.ui")
    add(project, ui, "GtkSourceView", "code", add(project, ui, "AdwDialog", "dialog"))
    # The newest one of all screens, whatever 4.9 looks like next to 4.10
    project.get_ui_list()[0].set_library("gtk", "4.10")
    ui.set_library("gtk", "4.8")
    assert get_dependencies_text(project) == "gtk4 >= 4.10\ngtksourceview >= 5.0\nlibadwaita >= 1.5\n"
    assert get_dependencies(AakaarProject(target_tk="gtk+-3.0")) == {"gtk3": "3.0"}


def test_code_editor(project):
    element = next(element for element in get_elements() if element.key == "sourceview")
    assert element.get_type_id(project) is None
    project.library_info["gtksourceview"].enabled = True
    assert element.get_type_id(project) == "GtkSourceView"
    editor = add(project, project.get_ui_list()[0], "GtkSourceView", "editor")
    assert set(element.properties) <= set(editor.properties_dict)
    assert re.fullmatch(r"5\.\d+\.\d+", get_installed_version(project.library_info["gtksourceview"]))
    assert re.fullmatch(r"1\.\d+\.\d+", get_installed_version(project.library_info["libadwaita"]))
    project.library_info["gtksourceview"].namespace = "Nothing"
    assert get_installed_version(project.library_info["gtksourceview"]) is None


# Zip files

def names(data):
    return set(zipfile.ZipFile(io.BytesIO(data)).namelist())


def test_zip_can_be_opened_again(project, tmp_path):
    os.mkdir(tmp_path / "shop" / "images")
    (tmp_path / "shop" / "images" / "cat.png").write_bytes(b"cat")
    home = project.get_ui_list()[0]
    add(project, home, "GtkImage", "cat", project.get_object_by_name(home.ui_id, "box"), file="images/cat.png")
    # Neither of them has a file yet
    settings = project.add_ui()
    add(project, settings, "GtkWindow", "settings", title="Settings")
    css = project.add_css("style.css")
    css.css = "window { color: red; }"
    css.add_ui(home)

    data, n, missing = export_zip(project, "shop")
    assert n == 6 and not missing
    assert names(data) == {f"shop/{name}" for name in (
        "shop.aakaar", "home.ui", "screen.ui", "style.css", "images/cat.png", "DEPENDENCIES.txt")}
    archive = zipfile.ZipFile(io.BytesIO(data))
    assert archive.read("shop/DEPENDENCIES.txt") == b"gtk4 >= 4.0\n"
    # Every screen has a file of its own
    assert b"<content>" not in archive.read("shop/shop.aakaar")

    path = tmp_path / "shop.zip"
    path.write_bytes(data)
    before = (tmp_path / "shop" / "images" / "cat.png").stat()
    opened = import_zip(str(path), str(tmp_path))
    # What is there stays
    assert opened == str(tmp_path / "shop 2" / "shop.aakaar")
    assert (tmp_path / "shop" / "images" / "cat.png").stat() == before
    assert import_zip(str(path), str(tmp_path)) == str(tmp_path / "shop 3" / "shop.aakaar")

    again = AakaarProject(filename=opened)
    assert again.is_complete and [ui.filename for ui in again.get_ui_list()] == ["home.ui", "screen.ui"]
    # They know the name of their file now
    old, new = [[re.sub("  <!-- interface-name .* -->\n", "", p.db.tostring(ui.ui_id)) for ui in p.get_ui_list()]
                for p in (project, again)]
    assert old == new
    assert again.get_css_providers()[0].provider_for == [again.get_ui_list()[0].ui_id]
    assert (tmp_path / "shop 2" / "images" / "cat.png").read_bytes() == b"cat"
    assert not [name for name in os.listdir(tmp_path) if name.startswith(".")]


def make_zip(path, files):
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return str(path)


def link(name):
    info = zipfile.ZipInfo(name)
    info.external_attr = (stat.S_IFLNK | 0o777) << 16
    return info


@pytest.mark.parametrize("name", [
    "../evil.aakaar", "shop/../../evil", "/tmp/evil", "shop//evil", "shop/./evil", "shop\\evil", link("shop/evil"),
])
def test_nothing_ends_outside(tmp_path, name):
    folder = tmp_path / "folder"
    folder.mkdir()
    path = make_zip(tmp_path / "evil.zip", {"shop/shop.aakaar": "<aakaar-project/>", name: "/etc/passwd"})
    with pytest.raises(Exception, match="can not be used"):
        import_zip(path, str(folder))
    assert os.listdir(folder) == [] and sorted(os.listdir(tmp_path)) == ["evil.zip", "folder"]


def test_other_zip_files(tmp_path, monkeypatch):
    folder = tmp_path / "folder"
    folder.mkdir()
    with pytest.raises(Exception, match="no Aakaar project"):
        import_zip(make_zip(tmp_path / "a.zip", {"notes.txt": "x"}), str(folder))
    (tmp_path / "b.zip").write_bytes(b"not a zip file")
    with pytest.raises(zipfile.BadZipFile):
        import_zip(str(tmp_path / "b.zip"), str(folder))
    # Damaged in the middle of it
    data = bytearray(open(make_zip(tmp_path / "c.zip", {"shop.aakaar": "<a/>", "x": "y" * 100}), "rb").read())
    data[data.index(b"y" * 100)] = 0
    (tmp_path / "c.zip").write_bytes(data)
    with pytest.raises(zipfile.BadZipFile):
        import_zip(str(tmp_path / "c.zip"), str(folder))
    assert os.listdir(folder) == []

    # Without a folder in it, as somebody could pack it
    path = make_zip(tmp_path / "d.zip", {"app.aakaar": "<a/>", "ui/main.ui": "<b/>"})
    assert import_zip(path, str(folder)) == str(folder / "app" / "app.aakaar")
    assert (folder / "app" / "ui" / "main.ui").read_text() == "<b/>"

    monkeypatch.setattr("aakaar.aakaar_export.MAX_SIZE", 3)
    with pytest.raises(Exception, match="too large"):
        import_zip(path, str(folder))
