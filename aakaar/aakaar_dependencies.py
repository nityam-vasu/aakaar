#
# What an application needs to show the screens of a project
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

from gi._gi import Repository

from . import utils

# What people know the toolkit as. It has the same name with another version in our catalogs
TOOLKITS = {"gtk": "gtk4", "gtk+": "gtk3"}


def get_dependencies(project):
    """
    The oldest version which has everything the screens use by package name, the toolkit first. A library which is
    switched on and not used is not needed.
    """
    versions = {project.target_tk.rsplit("-", 1)[0]: project.target_tk.rsplit("-", 1)[1]}

    for ui in project.get_ui_list():
        chosen = project.db.execute("SELECT library_id, version FROM ui_library WHERE ui_id=?;", (ui.ui_id,)).fetchall()
        for library_id, version in [*project.db.get_needed_versions(ui.ui_id).items(), *chosen]:
            info = project.library_info.get(library_id)
            # The others come with the toolkit
            if library_id not in TOOLKITS and not (info and info.third_party):
                continue
            if utils.parse_version(version) >= utils.parse_version(versions.get(library_id, version)):
                versions[library_id] = version

    names = sorted(versions, key=lambda library_id: (library_id not in TOOLKITS, library_id))
    return {TOOLKITS.get(library_id, library_id): versions[library_id] for library_id in names}


def get_dependencies_text(project):
    """One line for each of them, as in gtk4 >= 4.14"""
    return "".join(f"{name} >= {version}\n" for name, version in get_dependencies(project).items())


def is_installed(info):
    """If Aakaar can draw the elements of a library. The canvas shows a box with their name otherwise"""
    return info.version in Repository.get_default().enumerate_versions(info.namespace)


def get_installed_version(info):
    """Version of a library which Aakaar draws with, None if it is not known. The library is not loaded for it"""
    try:
        repository = Repository.get_default()
        repository.require(info.namespace, info.version, 0)
        parts = [repository.find_by_name(info.namespace, f"{name}_VERSION") for name in ("MAJOR", "MINOR", "MICRO")]
        return ".".join(str(part.get_value()) for part in parts)
    except Exception:
        # Not installed, without a version, or for the other GTK
        return None
