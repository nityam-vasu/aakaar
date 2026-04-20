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
from .cmb_connected_signal_row import CmbConnectedSignalRow
from .cmb_object import CmbObject
from .cmb_signal_row import CmbSignalRow
from . import utils


@Gtk.Template(resource_path="/ar/xjuan/Cambalache/cmb_signal_editor.ui")
class CmbSignalEditor(Gtk.Stack):
    __gtype_name__ = "CmbSignalEditor"

    available_signals_page = Gtk.Template.Child()
    connected_signals_listbox = Gtk.Template.Child()
    cancel_action_button = Gtk.Template.Child()
    cancel_selection_button_revealer = Gtk.Template.Child()
    connect_selected_signals_button_revealer = Gtk.Template.Child()
    search_entry = Gtk.Template.Child()
    available_signals_page_stack = Gtk.Template.Child()

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._object = None
        self.__types_groups = []
        self.__types_filtered_models = []
        self.__search_filter = Gtk.CustomFilter.new(self.__filter_available_signals)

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
            self.__populate_available_signals()
            self._object.connect("signal-added", self.__on_signal_added)
            self._object.connect("signal-removed", self.__on_signal_removed)
            self._object.connect("signal-changed", self.__on_signal_changed)

    def __populate_available_signals(self):
        target = self._object.ui.get_target(self._object.info.library_id)

        self.__populate_from_type(self._object.info, target)

        for type_id in self._object.info.hierarchy:
            info = self._object.project.type_info.get(type_id, None)
            if info:
                self.__populate_from_type(info, target)

        for signal in self._object.signals:
            self.__on_signal_added(self._object, signal)

        self.available_signals_page_stack.set_visible_child_name("results_page")

    def __populate_from_type(self, info, target):
        if len(info.signals) == 0:
            return

        signals_liststore = self.__create_liststore_from_dict(info.signals)

        filtered_model = Gtk.FilterListModel(
            model=signals_liststore,
            filter=self.__search_filter
        )
        self.__types_filtered_models.append(filtered_model)

        type_listbox = self.__add_listbox_from_type(info)
        type_listbox.bind_model(filtered_model, self.__create_signal_row, info.type_id, target)

    def __create_liststore_from_dict(self, dict_):
        liststore = Gio.ListStore.new(CmbSignalInfo)

        for signal_info in dict_.values():
            liststore.append(signal_info)

        return liststore

    def __add_listbox_from_type(self, info):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        label = Gtk.Label(
            label=info.type_id,
            halign=Gtk.Align.START,
            margin_top=30,
            margin_bottom=10,
            css_classes=["heading"]
        )
        listbox = Gtk.ListBox(
            selection_mode=Gtk.SelectionMode.NONE,
            css_classes=["boxed-list"]
        )

        controller = Gtk.GestureClick(button=3)
        controller.connect("pressed", self.__on_signals_rows_right_click)
        listbox.add_controller(controller)

        box.append(label)
        box.append(listbox)
        box.listbox = listbox
        self.__types_groups.append(box)
        self.available_signals_page.append(box)

        return listbox

    def __on_signals_rows_right_click(self, gesture, n_press, x, y):
        if self.cancel_selection_button_revealer.get_child_revealed():
            return

        self.cancel_selection_button_revealer.set_reveal_child(True)
        self.connect_selected_signals_button_revealer.set_reveal_child(True)

        for type_group in self.__types_groups:
            for signal_row in type_group.listbox:
                signal_row.disconnect_by_func(self.__on_signal_row_activated)
                signal_row.is_signal_selected = False
                signal_row.is_select_button_revealed = True

    def __create_signal_row(self, signal_info, type_id, target):
        warning_message = self.__get_version_warning(signal_info)

        signal_row = CmbSignalRow(signal_info, type_id, warning_message)
        signal_row.connect("activated", self.__on_signal_row_activated)

        return signal_row

    def __on_signal_row_activated(self, signal_row):
        type_id = signal_row.type_id
        signal_id = signal_row.signal_info.signal_id

        callback_suggestion = self.__create_callback_name_suggestion(signal_id)
        self._object.add_signal(type_id, signal_id, callback_suggestion)
        signal_row.is_select_button_revealed = False

    def __get_version_warning(self, signal_info):
        target = self._object.ui.get_target(self._object.info.library_id)

        warning_message = utils.get_version_warning(
            target,
            signal_info.version,
            signal_info.deprecated_version,
            signal_info.signal_id
        )

        return warning_message

    def __on_signal_added(self, obj, signal):
        type_info = self._object.project.type_info.get(signal.owner_id)
        signal_info = type_info.signals.get(signal.signal_id)
        warning_message = self.__get_version_warning(signal_info)

        signal_row = CmbConnectedSignalRow(signal, self._object, warning_message)
        signal_row.set_expanded(True)
        signal_row.connect("delete-signal", self.__on_connected_signal_row_delete)
        signal_row.connect("add-new-callback", self.__on_connected_signal_row_add_new_callback)

        for connected_signal_row in self.connected_signals_listbox:
            connected_signal_row.set_expanded(False)

        self.connected_signals_listbox.append(signal_row)
        self.set_visible_child_name("connected_signals_page")
        self.search_entry.set_text("")
        self.cancel_action_button.set_visible(True)

    def __on_signal_removed(self, obj, signal):
        for signal_row in self.connected_signals_listbox:
            if signal_row.signal == signal:
                self.connected_signals_listbox.remove(signal_row)

        if not self.connected_signals_listbox.get_row_at_index(0):
            self.set_visible_child_name("available_signals_page")
            self.cancel_action_button.set_visible(False)

    def __on_signal_changed(self, obj, signal):
        for signal_row in self.connected_signals_listbox:
            if signal_row.signal == signal:
                # FIXME: Fix these two infinite loops
                # signal_row.handler = signal.handler
                # signal_row.user_data = signal.user_data
                signal_row.swap = signal.swap
                signal_row.after = signal.after

    def __on_connected_signal_row_delete(self, signal_row, signal):
        self._object.remove_signal(signal)

    def __on_connected_signal_row_add_new_callback(self, signal_row, signal):
        type_info = self._object.project.type_info.get(signal.owner_id)
        signal_info = type_info.signals.get(signal.signal_id)
        type_id = type_info.type_id
        signal_id = signal_info.signal_id

        callback_suggestion = self.__create_callback_name_suggestion(signal_id)
        self._object.add_signal(type_id, signal_id, callback_suggestion)

    def __create_callback_name_suggestion(self, signal_id):
        object_id = self._object.name
        if object_id is None:
            object_id = self._object.info.type_id[3:]

        object_id = object_id.replace("-", "_")
        signal_id = signal_id.replace("-", "_")

        return f"on_{object_id.lower()}_{signal_id.lower()}"

    @Gtk.Template.Callback("on_cancel_selection_clicked")
    def __on_cancel_selection_clicked(self, button, reconnect_rows=True):
        self.cancel_selection_button_revealer.set_reveal_child(False)
        self.connect_selected_signals_button_revealer.set_reveal_child(False)

        for type_group in self.__types_groups:
            for signal_row in type_group.listbox:
                if reconnect_rows:
                    signal_row.connect("activated", self.__on_signal_row_activated)
                signal_row.is_select_button_revealed = False

    @Gtk.Template.Callback("on_connect_selected_signals_clicked")
    def __on_connect_selected_signals_clicked(self, row):
        for type_group in self.__types_groups:
            for signal_row in type_group.listbox:
                if signal_row.is_signal_selected:
                    type_id = signal_row.type_id
                    signal_id = signal_row.signal_info.signal_id

                    callback_suggestion = self.__create_callback_name_suggestion(signal_id)
                    self._object.add_signal(type_id, signal_id, callback_suggestion)

        self.__on_cancel_selection_clicked(row)

    @Gtk.Template.Callback("on_connect_new_signal_activated")
    def __on_connect_new_signal_activated(self, row):
        self.set_visible_child_name("available_signals_page")
        self.cancel_action_button.set_visible(True)

    @Gtk.Template.Callback("on_cancel_action_clicked")
    def on_cancel_action_clicked(self, button):
        self.set_visible_child_name("connected_signals_page")
        self.search_entry.set_text("")
        self.__on_cancel_selection_clicked(button, False)

    @Gtk.Template.Callback("on_search_changed")
    def __on_search_changed(self, entry):
        self.__search_filter.changed(Gtk.FilterChange.DIFFERENT)

        for i, filtered_model in enumerate(self.__types_filtered_models):
            if filtered_model.get_n_items() == 0:
                self.__types_groups[i].set_visible(False)
            else:
                self.__types_groups[i].set_visible(True)

        no_results = all(
            filtered_model.get_n_items() == 0
            for filtered_model in self.__types_filtered_models
        )

        if no_results:
            self.available_signals_page_stack.set_visible_child_name("no_results_page")
        else:
            self.available_signals_page_stack.set_visible_child_name("results_page")

    def __filter_available_signals(self, info):
        search_text = self.search_entry.get_text()
        if search_text.lower() in info.signal_id.lower():
            return True
        else:
            return False

    def __clear(self):
        for type_group in self.__types_groups:
            self.available_signals_page.remove(type_group)

        for signal_row in list(self.connected_signals_listbox):
            self.connected_signals_listbox.remove(signal_row)

        self.__types_groups = []
        self.__types_filtered_models = []
        self.set_visible_child_name("available_signals_page")
        self.search_entry.set_text("")
        self.cancel_action_button.set_visible(False)
