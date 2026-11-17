#
# CmbSignalEditor - Cambalache Signal Editor
#
# Copyright (C) 2021-2024  Juan Pablo Ugarte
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
#   Matthieu Lorier <loriermatthieu@gmail.com>
#
# SPDX-License-Identifier: LGPL-2.1-only
#

from gi.repository import Gtk, GObject, Gio

from .cmb_base_objects import CmbSignalInfo
from .cmb_object import CmbObject
from .cmb_signal_row import CmbSignalRow


@Gtk.Template(resource_path="/ar/xjuan/Cambalache/cmb_signal_editor.ui")
class CmbSignalEditor(Gtk.ScrolledWindow):
    __gtype_name__ = "CmbSignalEditor"

    search_entry = Gtk.Template.Child()
    stack = Gtk.Template.Child()
    signal_page = Gtk.Template.Child()

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._object = None
        self.__signal_rows = {}
        self.__last_deleted_callback_id = None

    @GObject.Property(type=CmbObject)
    def object(self):
        return self._object

    @object.setter
    def _set_object(self, obj):
        if self._object:
            self.__clear()
            self._object.disconnect_by_func(self.__on_signal_added)
            self._object.disconnect_by_func(self.__on_signal_removed)
            self._object.disconnect_by_func(self.__on_signal_changed)

        self._object = obj

        if obj:
            self.__populate_signal_list()
            self._object.connect("signal-added", self.__on_signal_added)
            self._object.connect("signal-removed", self.__on_signal_removed)
            self._object.connect("signal-changed", self.__on_signal_changed)

    @Gtk.Template.Callback("on_search_changed")
    def __on_search_changed(self, entry):
        search_text = self.search_entry.get_text().lower()
        total_types_nb = 0
        hidden_types_nb = 0

        for child in list(self.signal_page):
            if isinstance(child, Gtk.SearchEntry):
                continue

            total_types_nb += 1
            has_visible_row = False

            if hasattr(child, "listbox"):
                for signal_row in child.listbox:
                    if search_text in signal_row.signal_info.signal_id.lower():
                        signal_row.set_visible(True)
                        has_visible_row = True
                    else:
                        signal_row.set_visible(False)

            if has_visible_row:
                child.set_visible(True)
            else:
                child.set_visible(False)
                hidden_types_nb += 1

        no_results = (total_types_nb > 0 and total_types_nb == hidden_types_nb)

        if no_results:
            self.stack.set_visible_child_name("no_results_page")
        else:
            self.stack.set_visible_child_name("signal_page")

    def __on_signal_added(self, obj, signal):
        signal_row = self.__signal_rows[signal.signal_id]
        signal_row.add_callback(
            signal=signal,
            get_object_by_name_func=self._object.project.get_object_by_name,
            get_object_by_id_func=self._object.project.get_object_by_id
        )

    def __on_signal_removed(self, obj, signal):
        # Workaround a bug where signal.signal_id is None after being deleted
        signal_row = self.__signal_rows[self.__last_deleted_callback_id]
        signal_row.remove_callback(signal)
        self.__last_deleted_callback_id = None

    def __on_signal_changed(self, obj, signal):
        signal_row = self.__signal_rows[signal.signal_id]
        signal_row.update_callback(signal)

    def __clear(self):
        self.search_entry.set_text("")

        for signal_row in self.__signal_rows.values():
            signal_row.disconnect_by_func(self.__on_callback_added)
            signal_row.disconnect_by_func(self.__on_callback_removed)

        self.__signal_rows = {}
        self.__last_deleted_callback_id = None

        for child in list(self.signal_page):
            if isinstance(child, Gtk.SearchEntry):
                continue
            self.signal_page.remove(child)

    def __populate_signal_list(self):
        # Populate object type signals
        self.__populate_from_type(self._object.info)

        # Populate all hierarchy signals
        for type_id in self._object.info.hierarchy:
            info = self._object.project.type_info.get(type_id, None)
            if info:
                self.__populate_from_type(info)

        # Populate object signals
        for signal in self._object.signals:
            self.__on_signal_added(self._object, signal)

    def __populate_from_type(self, info):
        if len(info.signals) == 0:
            return

        type_listbox = self.__add_listbox_from_type_info(info)
        for signal_info in info.signals.values():
            signal_row = self.__create_signal_row(signal_info)
            type_listbox.append(signal_row)

    def __add_listbox_from_type_info(self, type_info):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        label = Gtk.Label(
            label=type_info.type_id,
            halign=Gtk.Align.START,
            margin_top=30,
            margin_bottom=10,
            css_classes=["heading"]
        )
        listbox = Gtk.ListBox(
            selection_mode=Gtk.SelectionMode.NONE,
            css_classes=["boxed-list"]
        )

        box.append(label)
        box.append(listbox)
        box.listbox = listbox
        self.signal_page.append(box)

        return listbox

    def __create_signal_row(self, signal_info):
        target = self._object.ui.get_target(self._object.info.library_id)

        signal_row = CmbSignalRow(
            target=target,
            signal_info=signal_info
        )
        signal_row.connect("callback-added", self.__on_callback_added)
        signal_row.connect("callback-removed", self.__on_callback_removed)

        self.__signal_rows[signal_info.signal_id] = signal_row

        return signal_row

    def __on_callback_added(self, signal_row, signal_info):
        self._object.add_signal(
            signal_info.owner_id,
            signal_info.signal_id,
            self.__create_callback_name_suggestion(signal_info)
        )

    def __on_callback_removed(self, signal_row, signal):
        self.__last_deleted_callback_id = signal.signal_id
        self._object.remove_signal(signal)

    def __create_callback_name_suggestion(self, signal_info):
        object_id = self._object.name
        if object_id is None:
            object_id = self._object.info.type_id[3:]

        signal_id = signal_info.signal_id

        return f"on_{object_id}_{signal_id}".replace("-", "_").lower()
