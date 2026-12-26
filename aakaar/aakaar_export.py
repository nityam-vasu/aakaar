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
import zipfile

from lxml import etree

from .aakaar_blueprint import aakaar_blueprint_decompile
from .aakaar_fill import get_picture_files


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


def get_exported_files(project):
    """
    Everything an application needs from the project, as it is on screen and not as it was last saved.
    Returns the content by name, and the names of the pictures and files in resource bundles which were not found.
    """
    files = {}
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
        name = _get_name(filename, "screen.ui", files)
        if name.endswith(".blp"):
            files[name] = aakaar_blueprint_decompile(etree.tostring(tree.getroot(), encoding="UTF-8").decode()).encode()
        else:
            files[name] = _to_xml(tree)

        for path in get_picture_files(project, ui_id):
            inside = os.path.normpath(os.path.join(os.path.dirname(name), path))
            if inside not in files:
                add_file(inside, os.path.join(project.dirname, os.path.dirname(filename or ""), path), path)

    for filename, css in project.db.execute("SELECT filename, css FROM css ORDER BY css_id;").fetchall():
        files[_get_name(filename, "style.css", files)] = (css or "").encode()

    bundles = "SELECT gresource_id, gresources_filename FROM gresource WHERE resource_type='gresources' ORDER BY gresource_id;"
    for gresource_id, filename in project.db.execute(bundles).fetchall():
        name = _get_name(filename, "resources.gresource.xml", files)
        files[name] = _to_xml(project.db.export_gresource(gresource_id))

        # Images and such are only files, they go next to the bundle as it expects
        query = """
            SELECT f.file_filename FROM gresource AS f, gresource AS g
            WHERE f.resource_type='file' AND f.parent_id=g.gresource_id AND g.parent_id=? AND f.file_filename IS NOT NULL
            ORDER BY f.gresource_id;
        """
        for (path,) in project.db.execute(query, (gresource_id,)).fetchall():
            inside = os.path.normpath(os.path.join(os.path.dirname(name), path))
            if inside in files:
                continue

            add_file(inside, os.path.join(project.dirname, os.path.dirname(filename or ""), path), path)

    return files, missing


def export_zip(project, folder):
    """Content of a zip file with everything in a folder. Returns it, how many files it has and what is missing"""
    files, missing = get_exported_files(project)
    data = io.BytesIO()

    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(f"{folder}/{name}", content)

    return data.getvalue(), len(files), missing
