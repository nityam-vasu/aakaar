#
# CmbSignalRow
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

from .cmb_base_objects import CmbSignalInfo, CmbSignal
from .cmb_callback_row import CmbCallbackRow
from cambalache import _
from . import utils


@Gtk.Template(resource_path="/ar/xjuan/Cambalache/cmb_signal_row.ui")
class CmbSignalRow(Adw.ExpanderRow):
    __gtype_name__ = "CmbSignalRow"

    __gsignals__ = {
        "callback-removed": (GObject.SignalFlags.ACTION, None, (CmbSignal, )),
        "callback-added": (GObject.SignalFlags.ACTION, None, (CmbSignalInfo, ))
    }

    warning_button = Gtk.Template.Child()
    warning_popover = Gtk.Template.Child()
    warning_label = Gtk.Template.Child()

    def __init__(self, target, **kwargs):
        self.__callback_rows = {}
        super().__init__(**kwargs)

        self.set_title(self._signal_info.signal_id)
        self.__setup_warning_button(target)

    @GObject.Property(type=CmbSignalInfo, flags=GObject.ParamFlags.READWRITE | GObject.ParamFlags.CONSTRUCT_ONLY)
    def signal_info(self):
        return self._signal_info

    @signal_info.setter
    def _set_signal_info(self, signal):
        self._signal_info = signal

    @Gtk.Template.Callback("on_add_callback_clicked")
    def __on_add_callback_clicked(self, button):
        self.emit("callback-added", self._signal_info)

    @Gtk.Template.Callback("on_row_expanded")
    def __on_row_expanded(self, row=None, param=None):
        callbacks_nb = len(self.__callback_rows)

        if not self.get_expanded() and callbacks_nb == 0:
            self.set_subtitle("")
        elif self.get_expanded() and callbacks_nb == 0:
            self.set_subtitle(_("No Connected Callbacks"))
        elif callbacks_nb == 1:
            self.set_subtitle(_("1 Connected Callback"))
        else:
            self.set_subtitle(_("{callbacks_nb} Connected Callbacks").format(callbacks_nb=callbacks_nb))

    def __setup_warning_button(self, target):
        warning_message = self.__get_version_warning(target)
        if warning_message:
            self.warning_label.set_label(warning_message)
            self.warning_button.set_popover(self.warning_popover)
            self.warning_button.set_visible(True)

    def __get_version_warning(self, target):
        return utils.get_version_warning(
            target,
            self._signal_info.version,
            self._signal_info.deprecated_version,
            self._signal_info.signal_id
        )

    def add_callback(self, signal, get_object_by_name_func, get_object_by_id_func):
        callback_row = CmbCallbackRow(
            signal=signal,
            get_object_by_name_func=get_object_by_name_func,
            get_object_by_id_func=get_object_by_id_func
        )
        callback_row.connect("callback-removed", self.__on_callback_removed)

        self.__callback_rows[signal] = callback_row
        self.add_row(callback_row)
        self.set_expanded(True)
        self.set_enable_expansion(True)

        # Update the subtitle
        self.__on_row_expanded()

    def remove_callback(self, signal):
        callback_row = self.__callback_rows[signal]

        callback_row.disconnect_by_func(self.__on_callback_removed)
        self.remove(callback_row)
        del self.__callback_rows[signal]

        if len(self.__callback_rows) == 0:
            self.set_expanded(False)
            self.set_enable_expansion(False)

        # Update the subtitle
        self.__on_row_expanded()

    def update_callback(self, signal):
        callback_row = self.__callback_rows[signal]

    def __on_callback_removed(self, callback_row, signal):
        self.emit("callback-removed", signal)
