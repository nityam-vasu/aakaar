#
# AakaarStyleTags, AakaarTemplateRow and AakaarCodeSnippet - For the Advanced page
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

import re

from gi.repository import Adw, GObject, Gtk

from .aakaar_design_editor import add_style_class, get_style_classes, remove_style_class
from .aakaar_form import name_controls
from .aakaar_object import AakaarObject
from .aakaar_placement import history_group
from .control import AakaarSourceView
from . import utils
from aakaar import _


class AakaarAdvancedBox(Gtk.Box):
    """Base of what shows something about an element and has to follow the project"""

    __gtype_name__ = "AakaarAdvancedBox"

    def __init__(self, **kwargs):
        self.__object = None
        super().__init__(**kwargs)
        # Nobody is looking in the other pages
        self.connect("map", lambda o: self.update_view())

    @GObject.Property(type=AakaarObject)
    def object(self):
        return self.__object

    @object.setter
    def _set_object(self, obj):
        if obj == self.__object:
            return

        if self.__object:
            self.__object.project.disconnect_by_func(self.__on_project_changed)

        self.__object = obj
        if obj:
            obj.project.connect("changed", self.__on_project_changed)

        self.update_view()

    def __on_project_changed(self, project):
        # Something being removed is not selected anymore
        if self.get_mapped() and self.__object in project.get_selection():
            self.update_view()

    def update_view(self):
        pass


class AakaarStyleTags(AakaarAdvancedBox):
    """Style classes, for the styles of GTK or the ones in a CSS file"""

    __gtype_name__ = "AakaarStyleTags"

    def __init__(self, **kwargs):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6, **kwargs)

        self.append(Gtk.Label(label=_("Style tags"), xalign=0, css_classes=["heading"]))
        self.tags = Adw.WrapBox(child_spacing=6, line_spacing=6)
        self.append(self.tags)
        self.entry = Gtk.Entry(
            placeholder_text=_("Add a tag"),
            tooltip_text=_("Style class to use in a styles file, or one of GTK such as pill"),
        )
        name_controls(self.entry, _("Add a tag"))
        self.entry.connect("activate", self.__on_entry_activate)
        self.entry.connect("changed", lambda entry: entry.remove_css_class("error"))
        self.append(self.entry)

    def get_buttons(self):
        return utils.widget_get_children(self.tags)

    def __on_entry_activate(self, entry):
        names = [name.lstrip(".") for name in entry.props.text.split()]
        if not names or not all(re.fullmatch(r"-?[A-Za-z_][\w-]*", name) for name in names):
            entry.add_css_class("error")
            return

        for name in names:
            add_style_class(self.object, name)
        entry.props.text = ""

    def update_view(self):
        obj = self.object
        self.set_visible(bool(obj) and obj.info.is_a("GtkWidget"))
        names = get_style_classes(obj) if self.get_visible() else []

        if names == [button.name for button in self.get_buttons()]:
            return

        for button in self.get_buttons():
            self.tags.remove(button)

        for name in names:
            button = Gtk.Button(
                child=Adw.ButtonContent(label=name, icon_name="window-close-symbolic"),
                tooltip_text=_("Remove {name}").format(name=name),
            )
            button.name = name
            button.connect("clicked", lambda b: remove_style_class(self.object, b.name))
            self.tags.append(button)


class AakaarTemplateRow(AakaarAdvancedBox):
    """Make the whole screen something which can be used in others"""

    __gtype_name__ = "AakaarTemplateRow"

    def __init__(self, **kwargs):
        self.__updating = False
        super().__init__(spacing=6, **kwargs)

        labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
        labels.append(Gtk.Label(label=_("Reusable part"), xalign=0))
        labels.append(
            Gtk.Label(
                label=_("Use it in other screens by its name in code"),
                xalign=0,
                wrap=True,
                css_classes=["caption", "dim-label"],
            )
        )
        self.append(labels)
        self.switch = Gtk.Switch(valign=Gtk.Align.CENTER, tooltip_text=_("Template"))
        self.switch.update_property([Gtk.AccessibleProperty.LABEL], [_("Reusable part")])
        self.switch.connect("notify::active", self.__on_active_notify)
        self.append(self.switch)

    def update_view(self):
        obj = self.object
        # Only the outermost element of a screen can be one
        self.set_visible(bool(obj) and not obj.info.is_builtin and obj.parent_id == 0 and obj.info.derivable)
        self.__updating = True
        self.switch.set_active(self.get_visible() and obj.ui.template_id == obj.object_id)
        self.__updating = False

    def __on_active_notify(self, switch, pspec):
        if self.__updating:
            return

        obj = self.object
        if not switch.props.active:
            obj.ui.template_id = 0
            return

        with history_group(obj.project, _("Make {name} reusable").format(name=obj.name or obj.type_id)):
            if not obj.name:
                # Others know it by this name
                base = "My" + re.sub("^(Gtk|Adw|Adap|Hdy)", "", obj.type_id)
                name, n = base, 2
                while name in obj.project.type_info:
                    name, n = f"{base}{n}", n + 1
                obj.name = name
            obj.ui.template_id = obj.object_id


class AakaarCodeSnippet(AakaarAdvancedBox):
    """The code of the element, to have a look at it"""

    __gtype_name__ = "AakaarCodeSnippet"

    __gsignals__ = {
        "open-code": (GObject.SignalFlags.RUN_LAST, None, ()),
    }

    def __init__(self, **kwargs):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6, **kwargs)

        self.append(Gtk.Label(label=_("Code snippet"), xalign=0, css_classes=["heading"]))
        self.view = AakaarSourceView(lang="xml", editable=False, monospace=True, cursor_visible=False)
        self.view.update_property([Gtk.AccessibleProperty.LABEL], [_("Code snippet")])
        self.append(
            Gtk.ScrolledWindow(
                child=self.view, propagate_natural_height=True, max_content_height=240, css_classes=["card"],
                # The corners of the code are square
                overflow=Gtk.Overflow.HIDDEN,
            )
        )
        button = Gtk.Button(label=_("Open full code"), halign=Gtk.Align.START)
        button.connect("clicked", lambda b: self.emit("open-code"))
        self.append(button)

    def update_view(self):
        if self.object is None:
            self.view.text = ""
        elif self.get_mapped():
            text = self.object.project.db.object_tostring(self.object.ui_id, self.object.object_id)
            if text != self.view.text:
                self.view.text = text
