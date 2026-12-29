#
# Aakaar Library Info wrapper
#
# Copyright (C) 2022-2024  Juan Pablo Ugarte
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
# Authors:
#   Juan Pablo Ugarte <juanpablougarte@gmail.com>
#
# SPDX-License-Identifier: LGPL-2.1-only
#

from gi.repository import GObject
from .aakaar_base_objects import AakaarBaseLibraryInfo
from .aakaar_plain_names import get_type_name
from .aakaar_type_info import AakaarTypeInfo
from aakaar import _, AakaarObject


# Adding one of their elements switches them on. They change nothing else in the project
ON_DEMAND = {"vte", "libshumate"}
# What the canvas shows for elements of a library which is not installed
STAND_IN_ICONS = {"Vte": "utilities-terminal-symbolic", "Shumate": "mark-location-symbolic"}


class AakaarLibraryInfo(AakaarBaseLibraryInfo):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        # Type Information
        self.type_info = {}

        self.object_types = self.__init_object_types()
        self.min_version = self.__init_min_version()

        # Init type_info for this library
        for row in self.project.db.execute(
            "SELECT * FROM type WHERE parent_id IS NOT NULL AND library_id=? ORDER BY type_id;",
            (self.library_id, )
        ):
            type_id = row[0]
            info = AakaarTypeInfo.from_row(self.project, *row)
            self.type_info[type_id] = info

        # Set parent back reference
        for type_id, info in self.type_info.items():
            info.parent = self.type_info.get(info.parent_id, None) or self.project.type_info.get(info.parent_id)

    def __str__(self):
        return f"AakaarLibraryInfo<{self.library_id}-{self.version}>"

    def __init_object_types(self):
        prefix = self.prefix
        prefix_len = len(prefix)
        retval = []

        for row in self.project.db.execute("SELECT type_id FROM type WHERE library_id=?", (self.library_id,)):
            (type_id,) = row
            if type_id.startswith(prefix):
                # Remove Prefix from type name
                retval.append(type_id[prefix_len:])

        return retval

    def __init_min_version(self):
        row = self.project.db.execute(
            "SELECT MIN_VERSION(version) FROM library_version WHERE library_id=?;", (self.library_id,)
        ).fetchone()

        return row[0] if row is not None else None

    @property
    def is_on_demand(self):
        return self.library_id in ON_DEMAND

    def get_stand_ins(self):
        """
        What the canvas needs to show a box for each type if the library is not installed, a type after the one it is
        made from. See mrg_stand_in.py
        """
        types = [info for info in self.type_info.values() if info.is_object]
        return [
            {
                "type_id": info.type_id,
                "parent_id": info.parent_id,
                "is_widget": info.is_a("GtkWidget"),
                "is_scrollable": info.is_a("GtkScrollable"),
                "title": get_type_name(info.type_id),
                "icon_name": STAND_IN_ICONS.get(self.namespace, "application-x-addon-symbolic"),
                "properties": [
                    (prop.property_id, prop.type_id, bool(prop.is_object))
                    for owner in (info, *self.__get_own_interfaces(info)) for prop in owner.properties.values()
                ],
            }
            for info in sorted(types, key=lambda info: len(info.hierarchy))
        ]

    def __get_own_interfaces(self, info):
        """The ones not every widget has"""
        known = self.project.type_info["GtkWidget"].interfaces
        for name in info.interfaces:
            interface = self.type_info.get(name) or self.project.type_info.get(name)
            if name not in known and interface:
                yield interface

    @GObject.Property(type=bool, default=False)
    def enabled(self):
        return self.db_get("SELECT enabled FROM library WHERE (library_id) IS (?);", (self.library_id,))

    @enabled.setter
    def _set_enabled(self, value):
        if self.enabled == value:
            return

        self.db_set("UPDATE library SET enabled=? WHERE (library_id) IS (?);", (self.library_id,), value)

        # Load or Unload type infos from project
        if value:
            self.project.type_info.update(self.type_info)
            for type_id, info in self.type_info.items():
                self.project.emit("type-info-added", info)
        else:
            for type_id in self.type_info.keys():
                info = self.project.type_info.pop(type_id)
                self.project.emit("type-info-removed", info)

        self.project._library_info_changed(self, "enabled")

