#
# CmbConnectedSignalRow - Cambalache Signal Editor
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

from .cmb_base_objects import CmbSignal
from .cmb_object import CmbObject
from cambalache import _
from . import utils


@Gtk.Template(resource_path="/ar/xjuan/Cambalache/cmb_connected_signal_row.ui")
class CmbConnectedSignalRow(Adw.ExpanderRow):
    __gtype_name__ = "CmbConnectedSignalRow"

    __gsignals__ = {
        "delete-signal": (GObject.SignalFlags.ACTION, None, (CmbSignal,)),
        "add-new-callback": (GObject.SignalFlags.ACTION, None, (CmbSignal,)),
    }

    detail_button = Gtk.Template.Child()
    warning_button = Gtk.Template.Child()
    handler_entry = Gtk.Template.Child()
    user_data_entry = Gtk.Template.Child()
    swap_toggle = Gtk.Template.Child()
    after_toggle = Gtk.Template.Child()
    edit_detail_popover = Gtk.Template.Child()
    detail_entry = Gtk.Template.Child()
    warning_popover = Gtk.Template.Child()
    warning_label = Gtk.Template.Child()

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_title(f"{self.__signal.owner_id}::{self.__signal.signal_id}")

        self.__setup_detail_button()
        self.__setup_warning_message()

    def __setup_detail_button(self):
        if "notify" in self.__signal.signal_id:
            self.detail_button.set_popover(self.edit_detail_popover)
            self.detail_button.set_visible(True)

    def __setup_warning_message(self):
        warning_message = self.__get_version_warning()
        if warning_message:
            self.warning_label.set_label(warning_message)
            self.warning_button.set_popover(self.warning_popover)
            self.warning_button.set_visible(True)

    def __get_version_warning(self):
        return None

    def __setup_signal_data(self):
        handler_text = self.__signal.handler
        self.handler_entry.set_text(handler_text)
        self.set_subtitle(handler_text)

        user_data = self.__signal.user_data
        self.__set_user_data_text(user_data)

        swap_state = self.__signal.swap
        self.swap_toggle.set_active(swap_state)

        detail_text = self.__signal.detail
        self.__set_detail_text(detail_text)

        after_state = self.__signal.after
        self.after_toggle.set_active(after_state)

    @GObject.Property(type=CmbSignal, flags=GObject.ParamFlags.READWRITE | GObject.ParamFlags.CONSTRUCT_ONLY)
    def signal(self):
        return self.__signal

    @signal.setter
    def _set_signal(self, signal):
        self.__signal = signal

    @GObject.Property(type=CmbObject, flags=GObject.ParamFlags.READWRITE | GObject.ParamFlags.CONSTRUCT_ONLY)
    def object(self):
        return self.__object

    @object.setter
    def _set_object(self, object):
        self.__object = object

    @GObject.Property(type=str)
    def handler(self):
        return self.handler_entry.get_text()

    @handler.setter
    def _set_handler(self, handler):
        self.handler_entry.set_text(handler)

    @GObject.Property(type=int)
    def user_data(self):
        user_data_text = self.user_data_entry.get_text()
        data_obj = self.__object.project.get_object_by_name(self.__signal.ui_id, user_data_text)
        if data_obj:
            return data_obj.name
        else:
            return None

    @user_data.setter
    def _set_user_data(self, user_data):
        self.__set_user_data_text(user_data)

    @GObject.Property(type=bool, default=False)
    def swap(self):
        return self.swap_toggle.get_active()

    @swap.setter
    def _set_swap(self, swap):
        self.swap_toggle.set_active(swap)

    @GObject.Property(type=bool, default=False)
    def after(self):
        return self.after_toggle.get_active()

    @after.setter
    def _set_after(self, after):
        self.after_toggle.set_active(after)

    @Gtk.Template.Callback("on_delete_signal_clicked")
    def __on_delete_signal_clicked(self, button):
        self.emit("delete-signal", self.__signal)

    @Gtk.Template.Callback("on_add_new_callback_clicked")
    def __on_add_new_callback_clicked(self, button):
        self.emit("add-new-callback", self.__signal)

    @Gtk.Template.Callback("on_handler_edited")
    def __on_handler_edited(self, entry, param):
        handler_text = self.handler_entry.get_text()

        if handler_text == "":
            self.handler_entry.add_css_class("warning")
        else:
            self.handler_entry.remove_css_class("warning")

        self.__signal.handler = handler_text
        self.set_subtitle(handler_text)

    @Gtk.Template.Callback("on_user_data_edited")
    def __on_user_data_edited(self, entry, param):
        user_data_text = self.user_data_entry.get_text()

        if len(user_data_text) > 0:
            data_obj = self.__object.project.get_object_by_name(self.__signal.ui_id, user_data_text)

            if data_obj:
                self.user_data_entry.remove_css_class("warning")
                self.user_data_entry.set_tooltip_text(None)

                self.__signal.user_data = data_obj.object_id
                self.swap_toggle.set_sensitive(True)
            else:
                self.user_data_entry.add_css_class("warning")
                self.user_data_entry.set_tooltip_text(_("Unknown object"))

                self.__signal.user_data = 0
                self.swap_toggle.set_sensitive(False)
                self.__signal.swap = False
        else:
            self.user_data_entry.remove_css_class("warning")
            self.user_data_entry.set_tooltip_text(None)
            self.__signal.user_data = 0
            self.swap_toggle.set_sensitive(False)
            self.__signal.swap = False

    @Gtk.Template.Callback("on_swap_toggled")
    def __on_swap_toggled(self, row, state):
        swap_state = self.swap_toggle.get_active()
        self.__signal.swap = swap_state

    @Gtk.Template.Callback("on_after_toggled")
    def __on_after_toggled(self, row, state):
        after_state = self.after_toggle.get_active()
        self.__signal.after = after_state

    @Gtk.Template.Callback("on_detail_edited")
    def __on_detail_edited(self, row, param):
        detail_text = self.detail_entry.get_text()

        if len(detail_text) > 0:
            tokens = detail_text.split("::")
            if len(tokens) == 2 and len(tokens[1]) > 0:
                self.__signal.detail = tokens[1]
            else:
                self.__signal.detail = None
        else:
            self.__signal.detail = None

        self.set_title(f"{self.__signal.owner_id}::{detail_text}")

    def __set_user_data_text(self, user_data):
        if user_data:
            data_obj = self.__object.project.get_object_by_id(self.__signal.ui_id, user_data)

            if data_obj:
                self.user_data_entry.set_text(data_obj.name)
                self.swap_toggle.set_sensitive(True)
            else:
                self.user_data_entry.set_text("")
                self.swap_toggle.set_sensitive(False)
                self.__signal.swap = False
        else:
            self.user_data_entry.set_text("")
            self.swap_toggle.set_sensitive(False)
            self.__signal.swap = False

    def __set_detail_text(self, detail_text):
        if detail_text:
            self.detail_entry.set_text(f"notify::{detail_text}")

