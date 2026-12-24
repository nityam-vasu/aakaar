#
# AakaarPropertyChooser
#
# Copyright (C) 2023-2024  Juan Pablo Ugarte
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

from gi.repository import GObject, Gtk

from ..aakaar_object import AakaarObject
from ..aakaar_property_info import AakaarPropertyInfo
from ..aakaar_value_links import get_compatible_properties


class AakaarPropertyChooser(Gtk.ComboBoxText):
    __gtype_name__ = "AakaarPropertyChooser"

    object = GObject.Property(type=AakaarObject, flags=GObject.ParamFlags.READWRITE)
    target_info = GObject.Property(type=AakaarPropertyInfo, flags=GObject.ParamFlags.READWRITE)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        self.__populate()
        self.connect("notify", self.__on_notify)

    def __on_notify(self, obj, pspec):
        if pspec.name in ["object", "target-info"]:
            self.__populate()

    def __populate(self):
        self.remove_all()

        if self.object is None or self.target_info is None:
            return

        for prop, sure in get_compatible_properties(self.object, self.target_info):
            self.append(prop.property_id, prop.property_id if sure else prop.property_id + "*")
