#
# Edit everything in a resource bundle in one place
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

import os
import re

from gi.repository import Gio, GObject, Gtk

from .aakaar_form import create_field, create_hint, create_section, create_switch_row
from .aakaar_gresource import AakaarGResource
from .aakaar_placement import history_group
from .control import AakaarEntry, AakaarFileButton
from . import utils
from aakaar import _, getLogger

logger = getLogger(__name__)

BINDING_FLAGS = GObject.BindingFlags.SYNC_CREATE | GObject.BindingFlags.BIDIRECTIONAL


def _create_remove_button(title):
    button = Gtk.Button(icon_name="edit-delete-symbolic", tooltip_text=title, valign=Gtk.Align.CENTER, css_classes=["flat"])
    button.update_property([Gtk.AccessibleProperty.LABEL], [title])
    return button


class AakaarBundleFileRow(Gtk.Box):
    """A file of the bundle and its options"""

    __gtype_name__ = "AakaarBundleFileRow"

    def __init__(self, item, dirname, **kwargs):
        self.item = item
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6, **kwargs)

        self.filename = AakaarFileButton(dirname=dirname, use_open=True, hexpand=True, tooltip_text=_("Choose another file"))
        self.remove_button = _create_remove_button(_("Remove file"))
        self.compressed = Gtk.Switch()
        self.alias = AakaarEntry()
        self.preprocess = AakaarEntry(placeholder_text="xml-stripblanks")

        top = Gtk.Box(spacing=6)
        top.append(self.filename)
        top.append(self.remove_button)
        self.append(top)
        self.append(
            create_section(
                _("Options"),
                create_switch_row(_("Compressed"), self.compressed, _("Takes less space, good for text and code")),
                create_field(_("Other name"), self.alias, _("Your code can use this instead of the file name")),
                create_field(_("Prepare first"), self.preprocess, _("xml-stripblanks makes .ui and .svg files smaller")),
            )
        )

        for field, widget, target in [
            ("file_filename", self.filename, "aakaar-value"),
            ("file_compressed", self.compressed, "active"),
            ("file_alias", self.alias, "aakaar-value"),
            ("file_preprocess", self.preprocess, "aakaar-value"),
        ]:
            item.bind_property(field, widget, target, BINDING_FLAGS)


class AakaarBundleGroup(Gtk.Box):
    """Files with the same path in the application"""

    __gtype_name__ = "AakaarBundleGroup"

    def __init__(self, item, **kwargs):
        self.item = item
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12, **kwargs)

        self.prefix = AakaarEntry(hexpand=True, placeholder_text="/org/example/app")
        item.bind_property("gresource_prefix", self.prefix, "aakaar-value", BINDING_FLAGS)
        self.remove_button = _create_remove_button(_("Remove group and its files"))
        top = Gtk.Box(spacing=6)
        top.append(self.prefix)
        top.append(self.remove_button)
        self.append(create_field(_("Path in the application"), top, _("Your code finds the files below it here")))
        self.prefix.update_property([Gtk.AccessibleProperty.LABEL], [_("Path in the application")])

        self.files = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.append(self.files)
        self.add_button = Gtk.Button(label=_("Add files…"), halign=Gtk.Align.START)
        self.append(self.add_button)


class AakaarBundleEditor(Gtk.Box):
    __gtype_name__ = "AakaarBundleEditor"

    def __init__(self, **kwargs):
        self.__object = None
        self.__binding = None
        self.__handlers = []
        self.__shown = None

        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=18, **kwargs)

        self.filename = AakaarFileButton(unnamed_filename="app.gresource.xml")
        self.append(create_field(_("File name"), self.filename))
        self.groups = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)
        self.append(self.groups)
        self.add_group_button = Gtk.Button(
            label=_("Add another path"), tooltip_text=_("For files your code looks for somewhere else"), halign=Gtk.Align.START
        )
        self.add_group_button.connect("clicked", lambda button: self.add_group())
        self.append(self.add_group_button)
        self.append(create_hint(_("A bundle keeps images, styles and screens inside your application. It has to be compiled with it.")))

    @GObject.Property(type=AakaarGResource)
    def object(self):
        """The bundle, any part of it can be set"""
        return self.__object

    @object.setter
    def _set_object(self, obj):
        bundle = obj.gresources_bundle if obj else None
        if bundle is self.__object:
            return

        if self.__binding:
            self.__binding.unbind()
            self.__binding = None
        for handler in self.__handlers:
            self.__object.project.disconnect(handler)
        self.__handlers = []

        self.__object = bundle
        self.__shown = None

        if bundle:
            project = bundle.project
            self.filename.dirname = os.path.abspath(project.dirname)
            self.__binding = bundle.bind_property("gresources_filename", self.filename, "aakaar-value", BINDING_FLAGS)
            # The contents are not complete until the change is
            self.__handlers = [project.connect("changed", lambda p: self.update_view())]

        self.update_view()

    def __get_dirname(self):
        """The names of the files are relative to the bundle"""
        project = self.__object.project
        fullpath, relpath = project.get_abs_path(self.__object.gresources_filename or "")
        return os.path.abspath(os.path.dirname(fullpath) if self.__object.gresources_filename else project.dirname)

    def update_view(self):
        bundle = self.__object
        groups = [bundle.get_item(i) for i in range(bundle.n_items)] if bundle else []
        # Removed, but not selected out of it yet
        if bundle and bundle.project.get_gresource_by_id(bundle.gresource_id) is not bundle:
            groups = []
        groups = [(group, [group.get_item(i) for i in range(group.n_items)]) for group in groups]
        dirname = self.__get_dirname() if bundle else None

        # Do not take away what is being typed in
        if self.__shown == (dirname, groups):
            return
        self.__shown = (dirname, groups)

        for child in utils.widget_get_children(self.groups):
            self.groups.remove(child)

        for group, files in groups:
            widget = AakaarBundleGroup(group)
            widget.remove_button.connect("clicked", lambda button, item=group: item.project.remove_gresource(item))
            widget.add_button.connect("clicked", lambda button, item=group: self.__choose_files(item))
            for item in files:
                row = AakaarBundleFileRow(item, dirname)
                row.remove_button.connect("clicked", lambda button, item=item: item.project.remove_gresource(item))
                widget.files.append(row)
            self.groups.append(widget)

    def add_group(self):
        project = self.__object.project
        name = os.path.splitext(os.path.basename(project.filename or "app"))[0]
        prefix = "/org/example/" + (re.sub(r"\W+", "_", name).strip("_") or "app")
        used = [group.item.gresource_prefix for group in utils.widget_get_children(self.groups)]
        path, n = prefix, 2
        while path in used:
            path, n = f"{prefix}/{n}", n + 1

        return project.add_gresource("gresource", parent_id=self.__object.gresource_id, gresource_prefix=path)

    def add_files(self, group, paths):
        project, dirname = self.__object.project, self.__get_dirname()

        with history_group(project, _("Add files to the bundle")):
            for path in paths:
                project.add_gresource(
                    "file", parent_id=group.gresource_id, file_filename=os.path.relpath(path, dirname)
                )

    def __choose_files(self, group):
        def on_done(dialog, result):
            try:
                files = dialog.open_multiple_finish(result)
            except Exception as e:
                logger.debug(e)
                return
            self.add_files(group, [file.get_path() for file in files])

        dialog = Gtk.FileDialog(title=_("Choose files to add"), accept_label=_("Add"), modal=True)
        dialog.set_initial_folder(Gio.File.new_for_path(self.__get_dirname()))
        dialog.open_multiple(self.get_root(), None, on_done)


Gtk.WidgetClass.set_css_name(AakaarBundleEditor, "AakaarBundleEditor")
