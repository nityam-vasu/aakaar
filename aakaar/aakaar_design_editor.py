#
# AakaarDesignEditor - What people change most in an element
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

from .aakaar_fill_editor import create_fill_editor
from .aakaar_form import name_controls
from .aakaar_object import AakaarObject
from .aakaar_placement import history_group
from .aakaar_plain_names import get_property_groups
from .aakaar_property_label import AakaarPropertyLabel
from .control import aakaar_create_editor
from .control.aakaar_enum_combo_box import AakaarEnumComboBox
from . import utils
from aakaar import _


# Zero or less leaves the size to GTK
SIZES = ("width-request", "height-request", "default-width", "default-height")


def _get_looks(obj):
    """Style classes GTK and libadwaita have, from the first type which matches"""
    gtk4 = obj.project.target_tk == "gtk-4.0"
    adwaita = "AdwBin" in obj.project.type_info
    # Only the ones which exclude each other
    looks = []

    if obj.info.is_a("GtkButton"):
        looks = [("suggested-action", _("Highlighted")), ("destructive-action", _("Dangerous")), ("flat", _("Flat"))]
    elif obj.info.is_a("GtkLabel") and gtk4:
        looks = [
            ("title-1", _("Very large title")),
            ("title-2", _("Large title")),
            ("title-4", _("Small title")),
            ("heading", _("Heading")),
            ("caption", _("Small text")),
            ("dim-label", _("Dimmed")),
        ]
    elif obj.info.is_a("GtkBox") and adwaita:
        looks = [("card", _("Card"))]
    elif obj.info.is_a("GtkListBox") and adwaita:
        looks = [("boxed-list", _("Card")), ("navigation-sidebar", _("Sidebar"))]

    return looks


def _find_classes(obj):
    """All the style classes, as (container, class) data"""
    return [
        (style, child)
        for style in obj.data
        if style.info.key == "style"
        for child in style.children
        if child.info.key == "class"
    ]


def get_look(obj):
    known = [name for name, title in _get_looks(obj)]
    return next((child.get_arg("name") for style, child in _find_classes(obj) if child.get_arg("name") in known), None)


def set_look(obj, name):
    """Replace the look, other style classes are left alone"""
    known = [look for look, title in _get_looks(obj)]

    if get_look(obj) == name:
        return

    with history_group(obj.project, _("Change look")):
        for style, child in _find_classes(obj):
            if child.get_arg("name") in known:
                style.remove_data(child)

        if name:
            _add_class(obj, name)
        else:
            for style in [data for data in obj.data if data.info.key == "style"]:
                if not style.children:
                    obj.remove_data(style)


def get_style_classes(obj):
    return [child.get_arg("name") for style, child in _find_classes(obj) if child.get_arg("name")]


def _add_class(obj, name):
    styles = [data for data in obj.data if data.info.key == "style"]

    if not styles:
        data = obj.add_data("style")
        # The listed wrapper is the one which keeps track of children
        styles = [obj.data_dict.get(data.get_id_string(), data)]

    styles[0].add_data("class").set_arg("name", name)


def add_style_class(obj, name):
    if name in get_style_classes(obj):
        return

    with history_group(obj.project, _("Add style {name}").format(name=name)):
        _add_class(obj, name)


def remove_style_class(obj, name):
    with history_group(obj.project, _("Remove style {name}").format(name=name)):
        for style, child in _find_classes(obj):
            if child.get_arg("name") == name:
                style.remove_data(child)

        for style in [data for data in obj.data if data.info.key == "style"]:
            if not style.children:
                obj.remove_data(style)


def _show_plainly(property_id, editor):
    if isinstance(editor, AakaarEnumComboBox):
        def set_text(layout, renderer, model, row, *data):
            renderer.set_property("text", model[row][editor.text_column].replace("-", " ").capitalize())

        editor.set_cell_data_func(editor.get_cells()[0], set_text)
    elif property_id == "opacity":
        editor.props.digits = 2
    elif property_id in SIZES:
        def on_output(button):
            if button.props.value > 0:
                return False
            button.set_text(_("Auto"))
            return True

        # Only numbers can be typed, the word could not be shown
        editor.props.numeric = False
        # Leaving the field does not turn the word into a number
        editor.props.update_policy = Gtk.SpinButtonUpdatePolicy.IF_VALID
        editor.connect("output", on_output)
        on_output(editor)


class AakaarDesignEditor(Gtk.Box):
    __gtype_name__ = "AakaarDesignEditor"

    def __init__(self, **kwargs):
        self.__object = None
        self.__bindings = []
        self.__look = None
        self.__looks = []
        # Options, a menu, a picture or example rows
        self.fill_editor = None

        super().__init__(orientation=Gtk.Orientation.VERTICAL, **kwargs)

    @GObject.Property(type=AakaarObject)
    def object(self):
        return self.__object

    @object.setter
    def _set_object(self, obj):
        if obj == self.__object:
            return

        for binding in self.__bindings:
            binding.unbind()
        self.__bindings = []

        if self.__object:
            self.__object.project.disconnect_by_func(self.__on_project_changed)

        self.__object = obj
        if obj:
            obj.project.connect("changed", self.__on_project_changed)

        self.__update_view()

    def __on_project_changed(self, project):
        if self.__object and self.__object in project.get_selection():
            self.__update_look()

    def __update_look(self):
        if self.__look is None:
            return

        look = get_look(self.__object)
        selected = self.__looks.index(look) if look in self.__looks else 0
        if self.__look.props.selected != selected:
            self.__look.props.selected = selected

    def __on_look_selected(self, dropdown, pspec):
        set_look(self.__object, self.__looks[dropdown.props.selected])

    def __create_look_editor(self, looks):
        self.__looks = [None] + [name for name, title in looks]
        self.__look = Gtk.DropDown(model=Gtk.StringList.new([_("Normal")] + [title for name, title in looks]))
        self.__update_look()
        self.__look.connect("notify::selected", self.__on_look_selected)
        return self.__look

    def __update_view(self):
        self.__look = None
        if self.fill_editor:
            self.fill_editor.close()
            self.fill_editor = None
        for child in utils.widget_get_children(self):
            self.remove(child)

        obj = self.__object
        if obj is None or obj.info.is_builtin or not obj.info.is_a("GtkWidget"):
            return

        if editor := create_fill_editor(obj):
            self.fill_editor = editor
            title = Gtk.Label(label=editor.title, xalign=0, css_classes=["heading"], margin_top=6, margin_bottom=6)
            editor.bind_property("visible", title, "visible", GObject.BindingFlags.SYNC_CREATE)
            self.append(title)
            self.append(editor)

        looks = _get_looks(obj)
        toplevel = obj.info.is_a("GtkWindow")
        size_group = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)

        for title, properties in get_property_groups():
            grid = Gtk.Grid(hexpand=True, row_spacing=4, column_spacing=4)
            i = 0

            if title == _("Style") and looks:
                # As far in as the names with room for the binding icon
                label = Gtk.Label(label=_("Look"), xalign=0, margin_start=20)
                size_group.add_widget(label)
                grid.attach(label, 0, i, 1, 1)
                look = self.__create_look_editor(looks)
                name_controls(look, _("Look"))
                grid.attach(look, 1, i, 1, 1)
                i += 1

            for property_id, name in properties:
                prop = obj.properties_dict.get(property_id, None)

                if prop is None or prop.info is None or prop.info.disabled:
                    continue

                # Nothing is around a window, and the visible one of GTK 3 is a trap
                if toplevel and title != _("Text") and not property_id.startswith("default-"):
                    continue

                editor = aakaar_create_editor(prop.project, prop.info.type_id, prop=prop)
                if editor is None:
                    continue

                # Type names like <gchararray> mean nothing here
                if editor.find_property("placeholder-text"):
                    editor.set_property("placeholder-text", "")

                # Before it is connected, changing how it shows a value must not write one
                _show_plainly(property_id, editor)

                self.__bindings.append(
                    GObject.Object.bind_property(
                        prop,
                        "value",
                        editor,
                        "aakaar-value",
                        GObject.BindingFlags.SYNC_CREATE | GObject.BindingFlags.BIDIRECTIONAL,
                    )
                )
                name_controls(editor, name)
                label = AakaarPropertyLabel(prop=prop, title=name)
                size_group.add_widget(label)
                grid.attach(label, 0, i, 1, 1)
                grid.attach(editor, 1, i, 1, 1)
                i += 1

            if i:
                self.append(Gtk.Label(label=title, xalign=0, css_classes=["heading"], margin_top=6, margin_bottom=6))
                self.append(grid)


Gtk.WidgetClass.set_css_name(AakaarDesignEditor, "AakaarDesignEditor")
