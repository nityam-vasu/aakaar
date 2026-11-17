#
# CmbCallbackRow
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

from gi.repository import Gtk, GObject, Adw

from .cmb_base_objects import CmbSignal
from .cmb_object import CmbObject
from cambalache import _


@Gtk.Template(resource_path="/ar/xjuan/Cambalache/cmb_callback_row.ui")
class CmbCallbackRow(Adw.ExpanderRow):
    __gtype_name__ = "CmbCallbackRow"

    __gsignals__ = {
        "callback-removed": (GObject.SignalFlags.ACTION, None, (CmbSignal, ))
    }

    detail_button = Gtk.Template.Child()
    handler_entry = Gtk.Template.Child()
    user_data_entry = Gtk.Template.Child()
    swap_toggle = Gtk.Template.Child()
    after_toggle = Gtk.Template.Child()
    edit_detail_popover = Gtk.Template.Child()
    detail_entry = Gtk.Template.Child()

    def __init__(self, get_object_by_name_func, get_object_by_id_func, **kwargs):
        super().__init__(**kwargs)
        self._get_object_by_name_func = get_object_by_name_func
        self._get_object_by_id_func = get_object_by_id_func

        if "notify" in self._signal.signal_id:
            self.detail_button.set_popover(self.edit_detail_popover)
            self.detail_button.set_visible(True)

        self.__setup_bindings()
        self.__setup_user_data()

    @GObject.Property(type=CmbSignal, flags=GObject.ParamFlags.READWRITE | GObject.ParamFlags.CONSTRUCT_ONLY)
    def signal(self):
        return self._signal

    @signal.setter
    def _set_signal(self, signal):
        self._signal = signal

    @Gtk.Template.Callback("on_remove_callback_clicked")
    def __on_remove_callback_clicked(self, button):
        self.emit("callback-removed", self._signal)

    @Gtk.Template.Callback("on_user_data_edited")
    def __on_user_data_edited(self, row, param):
        user_data = self.user_data_entry.get_text()

        if user_data == "":
            self.user_data_entry.remove_css_class("warning")
            self._signal.user_data = 0
            return

        data_object = self._get_object_by_name_func(self._signal.ui_id, user_data)
        if data_object:
            self.swap_toggle.set_sensitive(True)
            self.user_data_entry.remove_css_class("warning")
            self._signal.user_data = data_object.object_id
        else:
            self.swap_toggle.set_sensitive(False)
            self.user_data_entry.add_css_class("warning")
            self._signal.user_data = 0

    def __setup_bindings(self):
        # Handler
        GObject.Object.bind_property(
            self._signal,
            "handler",
            self.handler_entry,
            "text",
            GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE
        )
        GObject.Object.bind_property(
            self.handler_entry,
            "text",
            self,
            "title",
            GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE
        )

        # Swap
        GObject.Object.bind_property(
            self._signal,
            "swap",
            self.swap_toggle,
            "active",
            GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE
        )

        # After
        GObject.Object.bind_property(
            self._signal,
            "after",
            self.after_toggle,
            "active",
            GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE
        )

        # Detail
        GObject.Object.bind_property(
            self._signal,
            "detail",
            self.detail_entry,
            "text",
            GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE
        )

    def __setup_user_data(self):
        user_data = self._signal.user_data

        if user_data == 0:
            self.user_data_entry.set_text("")
        else:
            data_object = self._get_object_by_id_func(self._signal.ui_id, user_data)
            self.user_data_entry.set_text(data_object.name)
