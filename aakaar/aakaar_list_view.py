#
# AakaarColumnView
#
# Copyright (C) 2024  Juan Pablo Ugarte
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

from gi.repository import GObject, Gdk, Gtk

from .aakaar_ui import AakaarUI
from .aakaar_object import AakaarObject
from .aakaar_gresource import AakaarGResource
from .aakaar_context_menu import AakaarContextMenu
from .aakaar_path import AakaarPath
from .aakaar_plain_names import get_object_name, get_object_text
from .aakaar_project import AakaarProject
from .aakaar_tree_expander import AakaarTreeExpander
from .aakaar_base_file_monitor import AakaarBaseFileMonitor, FileStatus
from .utils import Later

from aakaar import _


class AakaarListView(Gtk.ListView):
    __gtype_name__ = "AakaarListView"

    # Button instead of GtkButton, set it before the project
    plain_names = GObject.Property(type=bool, default=False)
    # Only show what has this in its name or text, and what it is in
    search = GObject.Property(type=str, default="")

    def __init__(self, **kwargs):
        self.__project = None
        self.__found = set()
        self.__filter = Gtk.CustomFilter.new(self.__filter_func)
        self.__rows = Gtk.FilterListModel(filter=self.__filter)
        self.__search_later = Later(self.__update_search, 200)
        self.__tree_model = None
        self.__in_selection_change = False
        self.selection = Gtk.MultiSelection()

        super().__init__(**kwargs)

        self.props.has_tooltip = True
        self.props.hexpand = True

        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", self._on_factory_setup)
        factory.connect("bind", self._on_factory_bind)
        factory.connect("unbind", self._on_factory_unbind)
        self.props.factory = factory

        self.selection.connect("selection-changed", lambda *args: self.__on_selection_changed())
        self.set_model(self.selection)
        # The rows have to be there before one of them can be selected
        self.selection.connect_after("items-changed", self.__on_items_changed)

        gesture = Gtk.GestureClick(button=Gdk.BUTTON_SECONDARY)
        gesture.connect("pressed", self.__on_button_press)
        self.add_controller(gesture)

        self.connect("activate", self.__on_activate)
        self.connect("notify::search", lambda o, p: self.__update_search())

        self.add_css_class("navigation-sidebar")
        self.add_css_class("aakaar-list-view")

    def __on_button_press(self, gesture, npress, x, y):
        expander = self.__get_tree_expander(x, y)

        if expander is None or npress != 1:
            return False

        # The menu is about the row at x,y, or about all of them if it is selected
        position = expander.get_list_row().get_position()
        if not self.selection.is_selected(position):
            self.selection.select_item(position, True)

        menu = AakaarContextMenu()

        if self.__project:
            menu.target_tk = self.__project.target_tk

        menu.set_parent(self)
        menu.popup_at(x, y)
        return True

    # Search

    def __filter_func(self, row):
        return not self.search or row.get_item() in self.__found

    def __matches(self, item, words):
        texts = [item.display_name or ""]
        if isinstance(item, AakaarObject):
            texts += [item.type_id, item.name or "", get_object_name(item), get_object_text(item)]
        text = " ".join(texts).lower()
        return all(word in text for word in words)

    def __update_search(self):
        """The rows of what is closed do not exist yet, so look in the project"""
        self.__found = set()
        words = self.search.lower().split()

        def look_in(parent):
            found = False
            for i in range(parent.get_n_items()):
                item = parent.get_item(i)
                inside = look_in(item) if self.__tree_model_create_func(item, None) else False
                if inside or not isinstance(item, AakaarPath) and self.__matches(item, words):
                    self.__found.add(item)
                    found = True
            return found

        if self.__project and words:
            look_in(self.__project)
            i = 0
            while row := self.__tree_model.get_row(i):
                item = row.get_item()
                if item in self.__found and any(item is not other and self.__is_in(other, item) for other in self.__found):
                    row.set_expanded(True)
                i += 1
        self.__filter.changed(Gtk.FilterChange.DIFFERENT)
        if self.__project and not words:
            self.__on_project_selection_changed(self.__project)

    def __on_project_changed(self, project):
        # Something can be found now, or not anymore
        if self.search:
            self.__search_later.queue()

    def __is_in(self, item, ancestor):
        while item := self.__get_path_parent(item):
            if item is ancestor:
                return True
        return False

    @property
    def shown_items(self):
        return [self.__rows.get_item(i).get_item() for i in range(self.__rows.get_n_items())]

    def __get_path_parent(self, obj):
        if isinstance(obj, AakaarObject):
            parent = obj.parent
            return parent if parent else obj.ui
        elif isinstance(obj, AakaarGResource):
            return obj.path_parent if obj.resource_type == "gresources" else obj.parent
        elif isinstance(obj, AakaarProject):
            return None

        return obj.path_parent

    def __get_object_ancestors(self, obj):
        ancestors = set()

        parent = self.__get_path_parent(obj)
        while parent:
            ancestors.add(parent)
            parent = self.__get_path_parent(parent)

        return ancestors

    def __object_ancestor_expand(self, obj):
        ancestors = self.__get_object_ancestors(obj)
        i = 0

        # Iterate over tree model
        # NOTE: only visible/expanded rows are returned
        list_row = self.__rows.get_item(i)
        while list_row:
            item = list_row.get_item()

            # Return position if we reached the object row
            if item == obj:
                return i
            elif item in ancestors:
                # Expand row if its part of the hierarchy
                list_row.set_expanded(True)

            i += 1
            list_row = self.__rows.get_item(i)

        return None

    def __on_project_selection_changed(self, p):
        selection = self.__project.get_selection()

        if set(selection) == set(self.__get_selected_items()):
            return

        self.__in_selection_change = True
        # Rows get another position when the ones above are expanded
        found = [self.__object_ancestor_expand(item) for item in selection]
        if len(found) > 1:
            found = [self.__object_ancestor_expand(item) for item in selection]
        positions = Gtk.Bitset.new_empty()
        for position in found:
            if position is not None:
                positions.add(position)
        everything = Gtk.Bitset.new_range(0, self.selection.get_n_items())
        self.selection.set_selection(positions, everything)
        self.__in_selection_change = False
        if found and found[0] is not None:
            self.scroll_to(found[0], Gtk.ListScrollFlags.NONE, None)

    def __on_items_changed(self, model, position, removed, added):
        """Something is selected as long as there is something, it is what the canvas shows"""
        if self.__project is None or self.__in_selection_change:
            return
        # What is selected does not have to be one of what is found
        if self.search:
            return
        if not model.get_n_items() or model.get_selection().get_size():
            return

        selection = self.__project.get_selection()
        if any(self.__object_ancestor_expand(item) is not None for item in selection):
            # It has another row now
            self.__on_project_selection_changed(self.__project)
        else:
            # The one next to what was removed
            model.select_item(min(position, model.get_n_items() - 1), True)

    def __get_selected_rows(self):
        positions = self.selection.get_selection()
        return [self.selection.get_item(positions.get_nth(i)) for i in range(positions.get_size())]

    def __get_selected_items(self):
        return [row.get_item() for row in self.__get_selected_rows()]

    @GObject.Property(type=AakaarProject)
    def project(self):
        return self.__project

    @project.setter
    def _set_project(self, project):
        if self.__project:
            self.__project.disconnect_by_func(self.__on_project_selection_changed)
            self.__project.disconnect_by_func(self.__on_project_changed)

        self.__project = project

        if project:
            self.__tree_model = Gtk.TreeListModel.new(
                project,
                False,
                False,
                self.__tree_model_create_func,
                None
            )
            self.__rows.set_model(self.__tree_model)
            self.selection.props.model = self.__rows
            self.__project.connect("selection-changed", self.__on_project_selection_changed)
            self.__project.connect("changed", self.__on_project_changed)
        else:
            self.selection.props.model = None
            self.__rows.set_model(None)

    def __tree_model_create_func(self, item, data):
        if isinstance(item, AakaarObject):
            return item
        elif isinstance(item, AakaarUI):
            return item
        elif isinstance(item, AakaarGResource):
            return item
        elif isinstance(item, AakaarPath):
            return item

        return None

    def __on_selection_changed(self):
        if self.__in_selection_change or self.__project is None:
            return

        rows = self.__get_selected_rows()
        if len(rows) == 1 and not rows[0].get_expanded():
            rows[0].set_expanded(True)

        items = [row.get_item() for row in rows if not isinstance(row.get_item(), AakaarPath)]
        if len(items) > 1:
            # Only elements of one screen are edited together
            elements = [item for item in items if isinstance(item, AakaarObject)]
            items = [item for item in elements if item.ui is elements[0].ui] or items[:1]
        self.__project.set_selection(items)

    def _on_factory_setup(self, factory, list_item):
        expander = AakaarTreeExpander()
        list_item.set_child(expander)

    def _on_factory_bind(self, factory, list_item):
        row = list_item.get_item()
        expander = list_item.get_child()
        expander.plain_names = self.plain_names
        expander.set_list_row(row)
        expander.update_bind()

    def _on_factory_unbind(self, factory, list_item):
        expander = list_item.get_child()
        expander.clear_bind()

    def __get_tree_expander(self, x, y):
        pick = self.pick(x, y, Gtk.PickFlags.DEFAULT)

        if pick is None:
            return None

        if isinstance(pick, Gtk.TreeExpander):
            return pick

        child = pick.get_first_child()

        if child and isinstance(child, Gtk.TreeExpander):
            return child

        parent = pick.props.parent
        if parent and isinstance(parent, Gtk.TreeExpander):
            return parent

        return None

    def __on_activate(self, column_view, position):
        item = self.__rows.get_item(position)
        item.set_expanded(not item.get_expanded())

    def do_query_tooltip(self, x, y, keyboard_mode, tooltip):
        expander = self.__get_tree_expander(x, y)

        if expander is None:
            return False

        obj = expander.get_item()

        msg = None
        if isinstance(obj, AakaarObject):
            msg = obj.version_warning or (obj.type_id if self.plain_names else None)
        elif isinstance(obj, AakaarBaseFileMonitor):
            status = obj.file_status

            if status == FileStatus.CHANGED:
                msg = _("File Has Changed on Disk")
            elif status == FileStatus.NOT_FOUND:
                msg = _("File Not Found")
            elif status == FileStatus.DELETED:
                msg = _("File Deleted")
            elif status == FileStatus.RENAMED:
                msg = _("File renamed to {new_filename}").format(new_filename=obj.new_filename)

        if msg:
            tooltip.set_text(msg)
            return True

        return False
