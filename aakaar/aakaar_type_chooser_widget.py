#
# AakaarTypeChooserWidget - Aakaar Type Chooser Widget
#
# Copyright (C) 2021-2024  Juan Pablo Ugarte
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

from gi.repository import GLib, GObject, Gio, Gtk

from .aakaar_project import AakaarProject
from .aakaar_type_info import AakaarTypeInfo
from .aakaar_plain_names import get_type_name
from . import constants
from aakaar import getLogger, _

logger = getLogger(__name__)

SHORT_LIST = 30


@Gtk.Template(resource_path="/io/github/nityam_vasu/Aakaar/aakaar_type_chooser_widget.ui")
class AakaarTypeChooserWidget(Gtk.Box):
    __gtype_name__ = "AakaarTypeChooserWidget"

    __gsignals__ = {
        "type-selected": (GObject.SignalFlags.RUN_LAST, None, (AakaarTypeInfo,)),
    }

    category = GObject.Property(type=str, flags=GObject.ParamFlags.READWRITE)
    uncategorized_only = GObject.Property(type=bool, flags=GObject.ParamFlags.READWRITE, default=False)
    show_categories = GObject.Property(type=bool, flags=GObject.ParamFlags.READWRITE, default=False)
    parent_type_id = GObject.Property(type=str, flags=GObject.ParamFlags.READWRITE)
    derived_type_id = GObject.Property(type=str, flags=GObject.ParamFlags.READWRITE)

    searchentry = Gtk.Template.Child()
    scrolledwindow = Gtk.Template.Child()
    listview = Gtk.Template.Child()

    def __init__(self, **kwargs):
        self.__project = None
        self._search_text = ""
        self.__model = None
        # The groups which show their elements
        self.__open = set()
        # The arrows of their titles, for the ones on screen
        self.__arrows = {}
        self.__update_id = 0

        super().__init__(**kwargs)

        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", self.__on_factory_setup)
        factory.connect("bind", self.__on_factory_bind)
        self.listview.set_factory(factory)
        self.connect("map", self.__on_map)

    def __on_map(self, widget):
        root = widget.get_root()

        if root is not None:
            height = root.get_allocated_height() - 100
            if height > 460:
                height = height * 0.7

            self.scrolledwindow.set_max_content_height(height)
        return False

    # Rows

    def __on_factory_setup(self, factory, item):
        box = Gtk.Box(spacing=6)
        box.icon = Gtk.Image()
        box.title = Gtk.Label(xalign=0, ellipsize="end")
        # What it is called in code
        box.technical = Gtk.Label(xalign=1, hexpand=True, ellipsize="end", css_classes=["dim-label", "caption"])
        for child in [box.icon, box.title, box.technical]:
            box.append(child)
        item.set_child(box)

    def __on_factory_bind(self, factory, item):
        info, box = item.get_item(), item.get_child()
        is_group = info.project is None
        named = self.show_categories and not is_group
        box.icon.set_visible(is_group)
        if is_group:
            self.__arrows[info.type_id] = box.icon
            self.__update_arrow(info.type_id)
        box.title.set_label(get_type_name(info.type_id) if named else info.type_id)
        box.title.set_margin_start(22 if named else 0)
        box.title.set_css_classes(["heading"] if is_group else [])
        box.technical.set_label(info.type_id if named else "")

    def __update_arrow(self, title):
        self.__arrows[title].set_from_icon_name("pan-down-symbolic" if title in self.__open else "pan-end-symbolic")

    def __get_group(self, info):
        """Where to look for it. What applications should not use anymore comes last"""
        if info.type_id in [constants.EXTERNAL_TYPE, constants.CUSTOM_TYPE]:
            return 6
        if info.library_id is None:
            return 0
        if info.deprecated_version:
            return 7
        if info.category in ["toplevel", "layout", "control", "display"]:
            return ["toplevel", "layout", "control", "display"].index(info.category) + 1
        return 5 if info.is_a("GtkWidget") else 6

    def __type_info_should_append(self, info):
        retval = False

        # Special case GtkExpression they are not instantiable but can be created as part of
        # a GtkExpression property as an inline object that Aakaar will serialize as a builder expression
        if self.derived_type_id == "GtkExpression" and info.parent_id == "GtkExpression":
            return True

        if not info.instantiable or info.layout not in [None, "container"]:
            return False

        if info.category == "hidden":
            return False

        if self.parent_type_id != "":
            retval = self.project._check_can_add(info.type_id, self.parent_type_id)
        else:
            retval = (
                info.category is None
                if self.uncategorized_only
                else (self.category != "" and info.category == self.category) or self.category == ""
            )

        if retval and self.derived_type_id != "":
            retval = info.is_a(self.derived_type_id)

        return retval

    def __model_from_project(self, project):
        if project is None:
            return None

        store = Gio.ListStore()

        custom_filter = Gtk.CustomFilter()
        custom_filter.set_filter_func(self.__custom_filter_func, None)
        filter_model = Gtk.FilterListModel(model=store, filter=custom_filter)

        infos = []

        for key in project.type_info:
            # Ignore types with no name, just in case
            if key:
                infos.append(project.type_info[key])
            else:
                logger.warning("Tried to create a TypeInfo without a name")

        infos = sorted((info for info in infos if self.__type_info_should_append(info)), key=lambda i: i.type_id)

        # Special case External object type
        if self.show_categories or self.uncategorized_only:
            infos += [project.type_info[constants.EXTERNAL_TYPE], project.type_info[constants.CUSTOM_TYPE]]

        if not self.show_categories:
            for info in infos:
                store.append(info)
            return filter_model

        titles = [
            _("Your reusable parts"), _("Windows"), _("Layout"), _("Input"), _("Display"), _("More parts"),
            _("Data and code"), _("Outdated"),
        ]
        groups = {}
        for info in infos:
            groups.setdefault(self.__get_group(info), []).append(info)

        # Nobody has to look for something in a short list
        if len(infos) <= SHORT_LIST:
            self.__open.update(titles)

        for i in sorted(groups):
            # A type without a project is the title of a group
            store.append(AakaarTypeInfo(type_id=titles[i]))
            for info in sorted(groups[i], key=lambda i: (get_type_name(i.type_id).lower(), i.type_id)):
                info.group = titles[i]
                store.append(info)

        return filter_model

    @GObject.Property(type=AakaarProject)
    def project(self):
        return self.__project

    @project.setter
    def _set_project(self, project):
        if self.__project:
            self.__project.disconnect_by_func(self.__on_type_info_added)
            self.__project.disconnect_by_func(self.__on_type_info_removed)

        self.__project = project

        self.__model = self.__model_from_project(project)
        self.listview.set_model(Gtk.NoSelection(model=self.__model))

        if project:
            project.connect("type-info-added", self.__on_type_info_added)
            project.connect("type-info-removed", self.__on_type_info_removed)

    @Gtk.Template.Callback("on_searchentry_activate")
    def __on_searchentry_activate(self, entry):
        search_text = entry.props.text

        info = self.project.type_info.get(search_text, None)
        if info:
            self.emit("type-selected", info)

    @Gtk.Template.Callback("on_searchentry_search_changed")
    def __on_searchentry_search_changed(self, entry):
        self._search_text = entry.props.text.lower()
        self.__model.props.filter.changed(Gtk.FilterChange.DIFFERENT)

    @Gtk.Template.Callback("on_listview_activate")
    def __on_listview_activate(self, listview, position):
        info = self.__model.get_item(position)

        if info is None:
            return

        if info.project:
            self.emit("type-selected", info)
            return

        # The title of a group opens and closes it
        self.__open ^= {info.type_id}
        self.__update_arrow(info.type_id)
        self.__model.props.filter.changed(Gtk.FilterChange.DIFFERENT)

    def __custom_filter_func(self, info, data):
        text = self._search_text
        if not self.show_categories:
            return text in info.type_id.lower()
        if info.project is None:
            return not text
        if text:
            return text in f"{info.type_id} {get_type_name(info.type_id)}".lower()
        return info.group in self.__open

    def __update_model(self):
        self.__update_id = 0
        self.__model = self.__model_from_project(self.__project)
        self.listview.set_model(Gtk.NoSelection(model=self.__model))
        return GLib.SOURCE_REMOVE

    def __on_type_info_added(self, project, info):
        if self.__model is None:
            return

        if self.show_categories:
            # A library has hundreds of them
            self.__update_id = self.__update_id or GLib.idle_add(self.__update_model)
            return

        # Append new type info
        if self.__type_info_should_append(info):
            self.__model.props.model.insert_sorted(info, lambda a, b, d: GLib.strcmp0(a.type_id, b.type_id), None)

    def __on_type_info_removed(self, project, info):
        if self.__model is None:
            return

        if self.show_categories:
            self.__update_id = self.__update_id or GLib.idle_add(self.__update_model)
            return

        # Find info and remove it from model
        found, position = self.__model.props.model.find(info)
        if found:
            self.__model.props.model.remove(position)


Gtk.WidgetClass.set_css_name(AakaarTypeChooserWidget, "AakaarTypeChooserWidget")
