# Merengue Adapta plugin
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
# SPDX-License-Identifier: LGPL-2.1-only
#

"""
libAdapta has the same widgets as libadwaita under its own type names, so these are
the controllers of mrg_adw. They are not derived from them because importing mrg_adw
also initializes libadwaita, which would then compete for the application style.
"""

import gi

gi.require_version("Adap", "1")
from gi.repository import GObject, Adap, AakaarPrivate

Adap.init()

from merengue import MrgPlaceholder
from merengue.mrg_gtk import MrgGtkBin, MrgGtkBox, MrgGtkStack, MrgGtkStackPage, MrgGtkWidget, MrgGtkWindow, MrgSelection


class MrgAdapWindow(MrgGtkWindow):
    object = GObject.Property(type=Adap.Window, flags=GObject.ParamFlags.READWRITE)

    def get_children(self):
        child = self.object.get_content() if self.object else None
        return [child] if child else []

    def add(self, child):
        if self.object:
            self.object.set_content(child)


class MrgAdapApplicationWindow(MrgAdapWindow):
    object = GObject.Property(type=Adap.ApplicationWindow, flags=GObject.ParamFlags.READWRITE)


class MrgAdapBin(MrgGtkBin):
    object = GObject.Property(type=Adap.Bin, flags=GObject.ParamFlags.READWRITE)


class MrgAdapCarousel(MrgGtkBox):
    object = GObject.Property(type=Adap.Carousel, flags=GObject.ParamFlags.READWRITE)


class MrgAdapDialog(MrgGtkWidget):
    object = GObject.Property(type=Adap.Dialog, flags=GObject.ParamFlags.READWRITE)

    def __init__(self, **kwargs):
        self.__headerbar_height = 0
        super().__init__(**kwargs)

        self.selection = MrgSelection(app=self.app, container=self.object)

    def object_changed(self, old, new):
        if old:
            old.close()

        # Handle widget selection
        if self.selection:
            self.selection.container = self.object

        self.on_selected_changed()

        if self.object is None:
            return

        # Make sure we call adap_dialog_present()
        self.object.present(None)

        self.object.set_title(GObject.type_name(self.object.__gtype__))
        AakaarPrivate.widget_set_application_id(self.object.props.parent, f"Casilda:{self.ui_id}.{self.object_id}")
        self.__update_placeholder()

    def __update_placeholder(self):
        if self.object is None:
            return

        if len(self.get_children()) == 0:
            self.add(MrgPlaceholder(visible=True, controller=self))

    def get_children(self):
        child = self.object.get_child() if self.object else None
        return [child] if child else []

    def add(self, child):
        if self.object:
            self.object.set_child(child)


class MrgAdapViewStack(MrgGtkStack):
    object = GObject.Property(type=Adap.ViewStack, flags=GObject.ParamFlags.READWRITE)

    def add(self, child):
        if self.object:
            self.object.add(child)


class MrgAdapViewStackPage(MrgGtkStackPage):
    object = GObject.Property(type=Adap.ViewStackPage, flags=GObject.ParamFlags.READWRITE)
