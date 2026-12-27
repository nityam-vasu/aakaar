#
# Aakaar - A whole project in memory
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

import copy
import hashlib
import re

from lxml import etree


def get_node_text(node):
    """What is in a node, whatever the order of the ones in it"""
    parts = sorted(etree.tostring(child, with_tail=False) for child in node if isinstance(child.tag, str))
    return node.tag, sorted(node.attrib.items()), (node.text or "").strip(), parts


class AakaarContents:
    """
    What would be in the files of a project if it was saved now: the project file, and the others by the name the
    project has for them. Screens are always XML, also the ones which are saved as Blueprint.
    """

    def __init__(self, project, files):
        self.project = project
        self.files = files

    @property
    def target_tk(self):
        return etree.fromstring(self.project).get("target_tk")

    def __normalize(self, data):
        # The version which wrote it does not matter
        return re.sub(rb"<!-- Created with \S+ [^>]*-->\s*", b"", data, count=1)

    def get_parts(self):
        """
        Screens, styles and bundles as {(tag, name): (node of the project file, contents)}. The ones without a file
        have their number as the name.
        """
        parts, unnamed = {}, {}
        for node in etree.fromstring(self.project):
            if node.tag not in ("ui", "css", "gresources"):
                continue

            name = node.get("filename")
            if name is None:
                name = unnamed.get(node.tag, 0)
                unnamed[node.tag] = name + 1
                data = (node.findtext("content") or "").encode()
            else:
                data = self.files.get(name, b"")
            parts[node.tag, name] = node, self.__normalize(data)
        return parts

    def get_icon_paths(self):
        return [node.text for node in etree.fromstring(self.project).findall("icontheme-search-path")]

    def get_libraries(self):
        """Ids of the ones which are not in every project"""
        depends = etree.fromstring(self.project).get("depends")
        return {name.split("-")[0] for name in depends.split(",")} if depends else set()

    def is_same_design(self, other):
        """Like ==, for projects whose files were added in another order"""
        mine, theirs = self.get_parts(), other.get_parts()
        return (
            self.target_tk == other.target_tk
            and self.get_icon_paths() == other.get_icon_paths()
            and mine.keys() == theirs.keys()
            and all(
                data == theirs[key][1] and self.__get_settings(node) == self.__get_settings(theirs[key][0])
                for key, (node, data) in mine.items()
            )
        )

    def __get_settings(self, node):
        """Everything of the node but the contents, which are compared without the version which wrote them"""
        node = copy.deepcopy(node)
        for content in node.findall("content"):
            node.remove(content)
        return get_node_text(node)

    def get_fingerprint(self):
        """A short text which is the same for two of them if is_same_design() says so"""
        parts = [(tag, str(name), self.__get_settings(node), data) for (tag, name), (node, data) in self.get_parts().items()]
        everything = self.target_tk, self.get_icon_paths(), sorted(parts, key=lambda part: part[:2])
        return hashlib.sha256(repr(everything).encode()).hexdigest()[:32]

    def __eq__(self, other):
        if not isinstance(other, AakaarContents) or self.files.keys() != other.files.keys():
            return False

        pairs = [(self.project, other.project)] + [(self.files[name], other.files[name]) for name in self.files]
        return all(self.__normalize(a) == self.__normalize(b) for a, b in pairs)

    __hash__ = None

    def to_dict(self):
        """For a JSON file"""
        return {"project": self.project.decode(), "files": {name: data.decode() for name, data in self.files.items()}}

    @classmethod
    def from_dict(cls, data):
        return cls(data["project"].encode(), {name: text.encode() for name, text in data["files"].items()})
