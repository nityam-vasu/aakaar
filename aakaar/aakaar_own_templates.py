#
# Aakaar - Screens and parts which people saved to use them again
#
# This library is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation;
# version 2.1 of the License.
#
# This library is distributed in the hope that it will be useful,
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
from types import SimpleNamespace

from lxml import etree

from . import _
from .aakaar_plain_names import AakaarElement, get_type_name

FOLDERS = {"gtk-4.0": "gtk4", "gtk+-3.0": "gtk3"}
SCREENS, PARTS = "screens", "parts"
EXTENSIONS = {SCREENS: ".ui", PARTS: ".part"}
LINKS = ".links"
MAX_LENGTH = 60


def _get_folder(kind, target_tk):
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "aakaar", "templates", kind, FOLDERS[target_tk])


def get_path(kind, target_tk, name):
    return os.path.join(_get_folder(kind, target_tk), name + EXTENSIONS[kind])


def list_names(kind, target_tk):
    try:
        names = os.listdir(_get_folder(kind, target_tk))
    except OSError:
        return []
    extension = EXTENSIONS[kind]
    return sorted((name.removesuffix(extension) for name in names if name.endswith(extension)), key=str.casefold)


def get_name_problem(name):
    """What is wrong with a name for a template, None if it is fine"""
    if not name.strip():
        return _("Type a name")
    if "/" in name:
        return _("The name can not have a slash.")
    if name.strip().startswith("."):
        return _("The name can not start with a dot.")
    if len(name.strip()) > MAX_LENGTH:
        return _("Choose a shorter name.")
    return None


def exists(kind, target_tk, name):
    return os.path.exists(get_path(kind, target_tk, name.strip()))


def _write(path, data):
    """All of it or nothing"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temporary = f"{path}.tmp"
    with open(temporary, "wb") as fd:
        fd.write(data)
    os.replace(temporary, path)


def _remove(path):
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass


def _links_to_string(links):
    root = etree.Element("links")
    root.extend(links)
    return etree.tostring(root)


def save_screen(ui, name):
    """To start other screens and projects from it"""
    project = ui.project
    path = get_path(SCREENS, project.target_tk, name.strip())
    links = project.db.export_links(ui.ui_id)
    _write(path, project.db.tostring(ui.ui_id).encode())
    # They are not part of a .ui file
    if links:
        _write(path + LINKS, _links_to_string(links))
    else:
        _remove(path + LINKS)


def load_screen(target_tk, name):
    """The code and the <link> nodes"""
    path = get_path(SCREENS, target_tk, name)
    with open(path, encoding="utf-8") as fd:
        code = fd.read()
    try:
        links = list(etree.parse(path + LINKS).getroot())
    except (OSError, etree.XMLSyntaxError):
        links = []
    return code, links


def save_part(obj, name):
    """To add it to other screens"""
    project = obj.project
    item = project.db.copy_object(obj.ui_id, obj.object_id)
    root = etree.Element("part", type=item.type_id)
    if item.parent_type_id:
        root.set("parent", item.parent_type_id)
    for object_name in item.names:
        etree.SubElement(root, "name").text = object_name
    links = etree.SubElement(root, "links")
    links.extend(item.links)
    etree.SubElement(root, "content").append(item.node)
    _write(get_path(PARTS, project.target_tk, name.strip()), etree.tostring(root, encoding="utf-8", xml_declaration=True))


def _load_part(path):
    """The same as copy_object() returns"""
    root = etree.parse(path).getroot()
    return SimpleNamespace(
        type_id=root.get("type"), parent_type_id=root.get("parent"), node=root.find("content")[0],
        names=[node.text for node in root.findall("name")], links=list(root.find("links")), places=set()
    )


def remove(kind, target_tk, name):
    path = get_path(kind, target_tk, name)
    _remove(path)
    _remove(path + LINKS)


class AakaarPart(AakaarElement):
    """In the list of elements like the ones everybody has"""

    PREFIX = "own:"

    def __init__(self, target_tk, name):
        self.item = _load_part(get_path(PARTS, target_tk, name))
        self.target_tk = target_tk
        type_id = self.item.type_id
        purpose = _("{type} which you saved as a template").format(type=get_type_name(type_id))
        super().__init__(_("My parts"), name, purpose, [type_id], _("own template saved mine"))

    @property
    def key(self):
        return self.PREFIX + self.name

    def get_type_id(self, project):
        return self.types[0]

    def get_problem(self, project):
        """Why it can not be added to the project"""
        if self.target_tk != project.target_tk:
            return _("This is for another version of GTK")
        missing = {
            node.get("class") for node in self.item.node.getroottree().iter("object")
            if node.get("class") and node.get("class") not in project.type_info
        }
        if any(name.startswith("Adw") for name in missing):
            return _("This needs libadwaita. Turn it on in the project settings")
        if missing:
            return _("The project does not know {names}").format(names=", ".join(sorted(missing)))
        return None


def get_parts(target_tk):
    parts = []
    for name in list_names(PARTS, target_tk):
        try:
            parts.append(AakaarPart(target_tk, name))
        except (OSError, etree.XMLSyntaxError, AttributeError, TypeError, IndexError):
            # Somebody else wrote this file
            continue
    return parts
