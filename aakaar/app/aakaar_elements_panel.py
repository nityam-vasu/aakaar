#
# AakaarElementsPanel - Elements to add to a screen, by their plain name
#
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

from gi.repository import GObject, Gtk

from aakaar import AakaarProject
from aakaar.aakaar_plain_names import get_elements
from aakaar.aakaar_type_info import AakaarTypeInfo


@Gtk.Template(resource_path="/io/github/nityam_vasu/Aakaar/app/aakaar_elements_panel.ui")
class AakaarElementsPanel(Gtk.Box):
    __gtype_name__ = "AakaarElementsPanel"

    __gsignals__ = {
        # The second one is an AakaarElement, or None if it came from the complete list
        "element-selected": (GObject.SignalFlags.RUN_LAST, None, (AakaarTypeInfo, object)),
    }

    searchentry = Gtk.Template.Child()
    stack = Gtk.Template.Child()
    listbox = Gtk.Template.Child()
    all_types = Gtk.Template.Child()
    all_button = Gtk.Template.Child()

    def __init__(self, **kwargs):
        self.__project = None

        super().__init__(**kwargs)

        # One search field is enough
        self.all_types.searchentry.set_visible(False)
        self.all_types.connect("type-selected", lambda o, info: self.emit("element-selected", info, None))
        self.all_button.connect("notify::active", lambda o, p: self.__update_page())

        self.listbox.set_filter_func(self.__filter_func)
        self.listbox.set_header_func(self.__header_func)

    @GObject.Property(type=AakaarProject)
    def project(self):
        return self.__project

    @project.setter
    def _set_project(self, project):
        for handler in getattr(self, "_AakaarElementsPanel__handlers", []):
            self.__project.disconnect(handler)

        self.__project = project
        self.all_types.project = project
        self.__handlers = []

        if project:
            # A library was enabled or disabled
            for signal in ["type-info-added", "type-info-removed"]:
                self.__handlers.append(project.connect(signal, lambda p, info: self.__update_elements(info)))

        self.__update_elements()

    def __update_elements(self, info=None):
        elements = get_elements()

        # Templates come and go often and are only in the complete list
        if info and not any(info.type_id in element.types for element in elements):
            return

        self.listbox.remove_all()
        for element in elements if self.__project else []:
            type_id = element.get_type_id(self.__project)
            if type_id is None:
                continue

            label = Gtk.Label(label=element.name, xalign=0, ellipsize="end")
            row = Gtk.ListBoxRow(child=label, tooltip_text=f"{element.purpose}\n{type_id}")
            row.element = element
            row.type_id = type_id
            self.listbox.append(row)

        self.__update_page()

    def __filter_func(self, row):
        return row.element.matches(self.searchentry.props.text, row.type_id)

    def __header_func(self, row, before):
        category = row.element.category

        if before is None or before.element.category != category:
            row.set_header(Gtk.Label(label=category, xalign=0, css_classes=["heading"], margin_top=6, margin_bottom=3))
        else:
            row.set_header(None)

    def __update_page(self):
        text = self.searchentry.props.text
        rows = []
        while row := self.listbox.get_row_at_index(len(rows)):
            rows.append(row)

        # Nobody should have to know where something is to find it
        found = any(self.__filter_func(row) for row in rows)
        self.stack.set_visible_child_name("common" if found and not self.all_button.props.active else "all")
        self.all_types.searchentry.props.text = text

    @Gtk.Template.Callback("on_searchentry_search_changed")
    def __on_searchentry_search_changed(self, entry):
        self.listbox.invalidate_filter()
        self.__update_page()

    @Gtk.Template.Callback("on_searchentry_activate")
    def __on_searchentry_activate(self, entry):
        """Enter adds the first result"""
        if self.stack.get_visible_child_name() != "common" or not entry.props.text:
            return

        i = 0
        while row := self.listbox.get_row_at_index(i):
            if self.__filter_func(row):
                self.__on_listbox_row_activated(self.listbox, row)
                return
            i += 1

    @Gtk.Template.Callback("on_listbox_row_activated")
    def __on_listbox_row_activated(self, listbox, row):
        self.emit("element-selected", self.__project.type_info[row.type_id], row.element)


Gtk.WidgetClass.set_css_name(AakaarElementsPanel, "AakaarElementsPanel")
