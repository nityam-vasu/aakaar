#
# AakaarTranslatablePopover - Aakaar Translatable Popover
#
# Copyright (C) 2021  Philipp Unger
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
#   Philipp Unger <philipp.unger.1988@gmail.com>
#
# SPDX-License-Identifier: LGPL-2.1-only
#

from gi.repository import Gtk

from .aakaar_translatable_widget import AakaarTranslatableWidget
from aakaar import _


class AakaarTranslatablePopover(Gtk.Popover):
    __gtype_name__ = "AakaarTranslatablePopover"

    def __init__(self, **kwargs):
        self._object = None
        super().__init__(**kwargs)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(Gtk.Label(label=_("<b>Translation</b>"), use_markup=True))
        box.append(Gtk.Separator())

        self._translation = AakaarTranslatableWidget()
        box.append(self._translation)

        self.set_child(box)

    def bind_properties(self, target):
        self._translation.bind_properties(target)
