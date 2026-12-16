#
# CmbSignalRow - Cambalache Signal Editor
#
# Copyright (C) 2026  Matthieu Lorier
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
#   Matthieu Lorier <loriermatthieu@gmail.com>
#
# SPDX-License-Identifier: LGPL-2.1-only
#

from gi.repository import Gtk, Adw, GObject

from .cmb_base_objects import CmbSignalInfo
from . import utils


@Gtk.Template(resource_path="/ar/xjuan/Cambalache/cmb_signal_row.ui")
class CmbSignalRow(Adw.ActionRow):
    __gtype_name__ = "CmbSignalRow"

    select_button_revealer = Gtk.Template.Child()
    select_button = Gtk.Template.Child()
    warning_button = Gtk.Template.Child()
    warning_popover = Gtk.Template.Child()
    warning_label = Gtk.Template.Child()

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_title(self.__signal_info.signal_id)
        self.__setup_warning_message()

    def __setup_warning_message(self):
        warning_message = self.__get_version_warning()
        if warning_message:
            self.warning_label.set_label(warning_message)
            self.warning_button.set_popover(self.warning_popover)
            self.warning_button.set_visible(True)

    def __get_version_warning(self):
        return None

    @GObject.Property(type=CmbSignalInfo, flags=GObject.ParamFlags.READWRITE | GObject.ParamFlags.CONSTRUCT_ONLY)
    def signal_info(self):
        return self.__signal_info

    @signal_info.setter
    def _set_signal_info(self, signal_info):
        self.__signal_info = signal_info

    @GObject.Property(type=str, flags=GObject.ParamFlags.READWRITE | GObject.ParamFlags.CONSTRUCT_ONLY)
    def type_id(self):
        return self.__type_id

    @type_id.setter
    def _set_type_id(self, type_id):
        self.__type_id = type_id

    @GObject.Property(type=bool, default=False)
    def is_select_button_revealed(self):
        return self.select_button_revealer.get_child_revealed()

    @is_select_button_revealed.setter
    def is_select_button_revealed(self, state):
        self.select_button_revealer.set_reveal_child(state)

    @GObject.Property(type=bool, default=False)
    def is_signal_selected(self):
        return self.select_button.get_active()

    @is_signal_selected.setter
    def is_signal_selected(self, state):
        self.select_button.set_active(state)
