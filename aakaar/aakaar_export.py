#
# Export the code of a project in one file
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

import io
import os
import shutil
import stat
import tempfile
import zipfile

from lxml import etree

from . import constants
from .aakaar_blueprint import aakaar_blueprint_decompile
from .aakaar_dependencies import get_dependencies_text
from .aakaar_fill import get_picture_files
from .utils import find_icon_files
from aakaar import _

DEPENDENCIES = "DEPENDENCIES.txt"
# Nobody designs this much, it would only fill the disk
MAX_SIZE = 1024 ** 3


def _get_name(filename, fallback, used):
    """Name in the zip file. Nothing can end outside of the folder it is extracted in"""
    name = os.path.normpath(filename or fallback).replace("\\", "/")
    if os.path.isabs(name):
        name = os.path.basename(name)
    while name.startswith("../"):
        name = name[3:]

    base, extension = os.path.splitext(name)
    n = 2
    while name in used:
        name = f"{base}{n}{extension}"
        n += 1
    return name


def _to_xml(tree):
    data = io.BytesIO()
    tree.write(data, pretty_print=True, xml_declaration=True, encoding="UTF-8")
    return data.getvalue()


def _get_project_file(project, names):
    """The project file for the names the others have in the zip file, so that it can be opened from there"""
    tree = etree.ElementTree(etree.fromstring(project.get_contents().project))
    styles = {}

    for tag, exported in names.items():
        for node, name in zip(tree.getroot().findall(tag), exported):
            if tag == "css":
                styles[node.get("filename")] = name
            node.set("filename", name)
            # It is in the file now
            if (content := node.find("content")) is not None:
                node.remove(content)

    for node in tree.getroot().iterfind("ui/css-provider"):
        node.text = styles.get(node.text, node.text)
    return _to_xml(tree)


def get_exported_files(project, name=None):
    """
    Everything an application needs from the project, as it is on screen and not as it was last saved.
    Returns the content by name, and the names of the pictures and files in resource bundles which were not found.
    With a name the project itself and a list of what it needs are in it too.
    """
    files = {}
    names = {"ui": [], "css": [], "gresources": []}
    missing = []

    def add_file(inside, source, path):
        source = os.path.normpath(source)
        # The rest of the computer is not part of the project
        if os.path.isabs(path) or inside.startswith("../") or not os.path.isfile(source):
            missing.append(path)
            return
        with open(source, "rb") as fd:
            files[inside] = fd.read()

    for ui_id, filename in project.db.execute("SELECT ui_id, filename FROM ui ORDER BY ui_id;").fetchall():
        tree = project.db.export_ui(ui_id)
        inside_name = _get_name(filename, "screen.ui", files)
        names["ui"].append(inside_name)
        if inside_name.endswith(".blp"):
            code = aakaar_blueprint_decompile(etree.tostring(tree.getroot(), encoding="UTF-8").decode())
            files[inside_name] = code.encode()
        else:
            files[inside_name] = _to_xml(tree)

        for path in get_picture_files(project, ui_id):
            inside = os.path.normpath(os.path.join(os.path.dirname(inside_name), path))
            if inside not in files:
                add_file(inside, os.path.join(project.dirname, os.path.dirname(filename or ""), path), path)

    for filename, css in project.db.execute("SELECT filename, css FROM css ORDER BY css_id;").fetchall():
        names["css"].append(_get_name(filename, "style.css", files))
        files[names["css"][-1]] = (css or "").encode()

    bundles = "SELECT gresource_id, gresources_filename FROM gresource WHERE resource_type='gresources' ORDER BY gresource_id;"
    for gresource_id, filename in project.db.execute(bundles).fetchall():
        inside_name = _get_name(filename, "resources.gresource.xml", files)
        names["gresources"].append(inside_name)
        files[inside_name] = _to_xml(project.db.export_gresource(gresource_id))

        # Images and such are only files, they go next to the bundle as it expects
        query = """
            SELECT f.file_filename FROM gresource AS f, gresource AS g
            WHERE f.resource_type='file' AND f.parent_id=g.gresource_id AND g.parent_id=? AND f.file_filename IS NOT NULL
            ORDER BY f.gresource_id;
        """
        for (path,) in project.db.execute(query, (gresource_id,)).fetchall():
            inside = os.path.normpath(os.path.join(os.path.dirname(inside_name), path))
            if inside in files:
                continue

            add_file(inside, os.path.join(project.dirname, os.path.dirname(filename or ""), path), path)

    # The project looks for them in the same folders
    for folder in project.get_icon_folders():
        inside = os.path.normpath(folder)
        top = os.path.join(project.dirname, inside)
        if os.path.isabs(inside) or inside.split(os.sep)[0] == ".." or not os.path.isdir(top):
            missing.append(folder)
            continue
        for source in find_icon_files(top):
            name_inside = os.path.normpath(os.path.join(inside, os.path.relpath(source, top)))
            if name_inside not in files:
                add_file(name_inside, source, name_inside)

    if name:
        extension = os.path.splitext(project.filename or "")[1]
        if extension not in constants.PROJECT_EXTENSIONS:
            extension = constants.PROJECT_EXTENSION
        files[_get_name(f"{name}{extension}", None, files)] = _get_project_file(project, names)
        files[_get_name(DEPENDENCIES, None, files)] = get_dependencies_text(project).encode()

    return files, missing


def export_zip(project, folder):
    """Content of a zip file with everything in a folder. Returns it, how many files it has and what is missing"""
    files, missing = get_exported_files(project, folder)
    data = io.BytesIO()

    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(f"{folder}/{name}", content)

    return data.getvalue(), len(files), missing


def _get_safe_parts(info):
    """Folders and name of a file in a zip file somebody else can have made"""
    parts = info.filename.split("/")
    is_link = stat.S_ISLNK(info.external_attr >> 16)
    if is_link or info.flag_bits & 1 or "\\" in info.filename or any(part in ("", ".", "..") for part in parts):
        raise Exception(_("{name} in the zip file can not be used").format(name=info.filename))
    return parts


def import_zip(path, folder):
    """
    Put the project of a zip file made by export_zip() in a new folder inside of folder, nothing which is there is
    changed. Returns the path of the project file.
    """
    with zipfile.ZipFile(path) as archive:
        infos = {info: _get_safe_parts(info) for info in archive.infolist() if not info.is_dir()}
        projects = [parts for parts in infos.values() if parts[-1].endswith(constants.PROJECT_EXTENSIONS)]
        if not projects:
            raise Exception(_("There is no Aakaar project in the zip file"))
        if sum(info.file_size for info in infos) > MAX_SIZE:
            raise Exception(_("The zip file is too large"))

        project = min(projects, key=len)
        # The folder everything is in gets its name again below
        is_inside = len(project) > 1 and all(parts[0] == project[0] for parts in infos.values())
        name = project[0] if is_inside else os.path.splitext(project[-1])[0]

        # Nobody finds half of a project if something goes wrong
        temporary = tempfile.mkdtemp(prefix=".aakaar-", dir=folder)
        try:
            for info, parts in infos.items():
                target = os.path.join(temporary, *parts[is_inside:])
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with archive.open(info) as source, open(target, "xb") as fd:
                    shutil.copyfileobj(source, fd)

            os.chmod(temporary, 0o755)
            target, n = os.path.join(folder, name), 2
            while os.path.lexists(target):
                target = os.path.join(folder, f"{name} {n}")
                n += 1
            os.rename(temporary, target)
        except BaseException:
            shutil.rmtree(temporary, ignore_errors=True)
            raise

    return os.path.join(target, *project[is_inside:])
