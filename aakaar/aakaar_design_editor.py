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

from gi.repository import GLib, GObject, Gtk

from .aakaar_fill_editor import create_fill_editor
from .aakaar_form import create_hint, name_controls
from .aakaar_look import (
    MARGINS, get_look, get_looks, get_shared_looks, get_shared_properties, get_shared_value, set_look, set_shared_look,
    set_values,
)
from .aakaar_margin_editor import AakaarMarginEditor, can_have_margins
from .aakaar_object import AakaarObject
from .aakaar_plain_names import get_property_groups, get_property_name, get_property_names, get_property_words
from .aakaar_property import AakaarProperty
from .aakaar_property_label import AakaarPropertyLabel
from .aakaar_small_screen_editor import create_small_screen_editor
from .control import aakaar_create_editor
from .control.aakaar_enum_combo_box import AakaarEnumComboBox
from .utils import Later
from . import utils
from aakaar import _


# More than that nobody reads, another word helps
MAX_RESULTS = 40

# Zero or less leaves the size to GTK
SIZES = ("width-request", "height-request", "default-width", "default-height")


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


def _get_title(prop):
    """Plain name if there is one"""
    if isinstance(prop, AakaarProperty) and prop.info.is_a11y:
        return _("{name} (screen reader)").format(name=get_property_name(prop.info.a11y_property_id))
    return get_property_name(prop.property_id)


def _is_changed(prop):
    if isinstance(prop, AakaarProperty):
        return prop.has_value()
    return prop.value != prop.info.default_value


def find_properties(obj, text="", only_changed=False):
    """What somebody could mean with text, by plain name, name in GTK or what it is about"""
    words = text.lower().split()
    known = list(get_property_names())
    found = []

    for prop in [*obj.properties_dict.values(), *obj.layout_dict.values()]:
        if prop.info is None or prop.info.disabled or only_changed and not _is_changed(prop):
            continue
        title = _get_title(prop)
        name = f"{title} {prop.property_id} {prop.property_id.replace('-', ' ')}".lower()
        about = f"{name} {get_property_words(prop.property_id)}".lower()
        if not all(word in about for word in words):
            continue
        found.append((
            # What it is called counts more than what it is about, the common ones come first
            prop.info.is_a11y,
            not all(word in name for word in words),
            known.index(prop.property_id) if prop.property_id in known else len(known),
            title,
            prop,
        ))
    return [prop for *_order, prop in sorted(found, key=lambda item: item[:-1])]


class AakaarDesignEditor(Gtk.Box):
    __gtype_name__ = "AakaarDesignEditor"

    # Only some of the properties are shown, wherever they are usually
    filtering = GObject.Property(type=bool, default=False)

    def __init__(self, **kwargs):
        self.__object = None
        # More than one to edit together, or nothing
        self.__several = []
        self.__bindings = []
        self.__look = None
        self.__looks = []
        self.__results = []
        # What was changed for several elements by property id
        self.__pending = {}
        self.__later = Later(self.__apply_pending, 300)
        # Options, a menu, a picture or example rows
        self.fill_editor = None
        self.margin_editor = None
        self.small_screen_editor = None

        # There has to be a page for it first
        obj = kwargs.pop("object", None)
        super().__init__(orientation=Gtk.Orientation.VERTICAL, **kwargs)

        self.search = Gtk.SearchEntry(hexpand=True, placeholder_text=_("Search properties"), width_chars=8)
        name_controls(self.search, _("Search properties"))
        self.search.connect("search-changed", lambda entry: self.__update_view())
        self.changed_button = Gtk.ToggleButton(
            label=_("Changed"), tooltip_text=_("Show only what is different from how it starts")
        )
        self.changed_button.connect("toggled", lambda button: self.__update_view())
        self.tools = Gtk.Box(spacing=6, margin_top=6, visible=False)
        self.tools.append(self.search)
        self.tools.append(self.changed_button)
        self.append(self.tools)
        self.content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.append(self.content)
        self.object = obj

    @GObject.Property(type=AakaarObject)
    def object(self):
        return self.__object

    @object.setter
    def _set_object(self, obj):
        if obj == self.__object:
            return

        self.__finish_editing()
        if self.__object:
            self.__object.project.disconnect_by_func(self.__on_project_changed)

        self.__object = obj
        if obj:
            obj.project.connect("changed", self.__on_project_changed)

        self.__update_view()

    @property
    def objects(self):
        """The ones which are edited"""
        return self.__several or ([self.__object] if self.__object else [])

    def show_several(self, objects):
        """Edit what all of the objects have, instead of the one which is the first"""
        objects = objects if len(objects) > 1 else []
        if objects != self.__several:
            self.__finish_editing()
            self.__several = objects
            self.__update_view()

    @property
    def is_empty(self):
        return self.content.get_first_child() is None

    def __finish_editing(self):
        """For the objects it was about"""
        self.__later.flush()
        self.__clear()

    def __clear(self):
        for binding in self.__bindings:
            binding.unbind()
        self.__bindings = []
        self.__results = []
        self.__look = None
        for editor in [self.fill_editor, self.margin_editor, self.small_screen_editor]:
            if editor:
                editor.close()
        self.fill_editor = self.margin_editor = self.small_screen_editor = None
        for child in utils.widget_get_children(self.content):
            self.content.remove(child)

    def __on_project_changed(self, project):
        if self.__object and self.__object in project.get_selection():
            self.__update_look()
            if self.margin_editor:
                self.margin_editor.refresh()
            if self.small_screen_editor:
                self.small_screen_editor.refresh()
            for prop, button in self.__results:
                button.set_sensitive(_is_changed(prop))

    def __update_look(self):
        if self.__look is None:
            return

        look = get_look(self.__object)
        selected = self.__looks.index(look) if look in self.__looks else 0
        if self.__look.props.selected != selected:
            self.__look.props.selected = selected

    def __on_look_selected(self, dropdown, pspec):
        name = self.__looks[dropdown.props.selected]
        # Also comes from __update_look(), after an undo
        if name != get_look(self.__object):
            set_shared_look(self.objects, name) if self.__several else set_look(self.__object, name)

    def __create_look_editor(self, looks):
        self.__looks = [None] + [name for name, title in looks]
        self.__look = Gtk.DropDown(model=Gtk.StringList.new([_("Normal")] + [title for name, title in looks]))
        self.__update_look()
        self.__look.connect("notify::selected", self.__on_look_selected)
        return self.__look

    def __update_view(self):
        self.__later.flush()
        self.__clear()

        obj = self.__object
        is_widget = obj is not None and not obj.info.is_builtin and obj.info.is_a("GtkWidget")
        self.tools.set_visible(is_widget and not self.__several)
        self.filtering = is_widget and not self.__several and bool(
            self.search.props.text.strip() or self.changed_button.props.active
        )

        if not is_widget:
            return
        if self.__several:
            self.__show_several()
        elif self.filtering:
            self.__show_results()
        else:
            self.__show_usual()

    def __append_group(self, title, grid):
        self.content.append(Gtk.Label(label=title, xalign=0, css_classes=["heading"], margin_top=6, margin_bottom=6))
        self.content.append(grid)

    def __create_editor(self, prop, name):
        """The control for a property without being connected to it"""
        editor = aakaar_create_editor(prop.project, prop.info.type_id, prop=prop)
        if editor is None:
            return None

        # Type names like <gchararray> mean nothing here
        if editor.find_property("placeholder-text"):
            editor.set_property("placeholder-text", "")

        # Before it is connected, changing how it shows a value must not write one
        _show_plainly(prop.property_id, editor)
        name_controls(editor, name)
        return editor

    def __connect(self, prop, editor):
        flags = GObject.BindingFlags.SYNC_CREATE | GObject.BindingFlags.BIDIRECTIONAL
        self.__bindings.append(GObject.Object.bind_property(prop, "value", editor, "aakaar-value", flags))

    def __attach_name(self, grid, i, name, size_group):
        # As far in as the names with room for the binding icon
        label = Gtk.Label(label=name, xalign=0, margin_start=20)
        size_group.add_widget(label)
        grid.attach(label, 0, i, 1, 1)
        return label

    def __attach_margins(self, grid, i, size_group):
        self.margin_editor = AakaarMarginEditor(self.objects)
        self.__attach_name(grid, i, self.margin_editor.label, size_group).set_valign(Gtk.Align.START)
        grid.get_child_at(0, i).set_margin_top(8)
        grid.attach(self.margin_editor, 1, i, 1, 1)

    def __show_usual(self):
        obj = self.__object
        if editor := create_fill_editor(obj):
            self.fill_editor = editor
            title = Gtk.Label(label=editor.title, xalign=0, css_classes=["heading"], margin_top=6, margin_bottom=6)
            editor.bind_property("visible", title, "visible", GObject.BindingFlags.SYNC_CREATE)
            self.content.append(title)
            self.content.append(editor)

        looks = get_looks(obj)
        toplevel = obj.info.is_a("GtkWindow")
        size_group = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)

        for title, properties in get_property_groups():
            grid = Gtk.Grid(hexpand=True, row_spacing=4, column_spacing=4)
            i = 0

            if title == _("Style") and looks:
                self.__attach_name(grid, i, _("Look"), size_group)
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

                if property_id in MARGINS and can_have_margins([obj]):
                    if self.margin_editor is None:
                        self.__attach_margins(grid, i, size_group)
                        i += 1
                    continue

                editor = self.__create_editor(prop, name)
                if editor is None:
                    continue

                self.__connect(prop, editor)
                label = AakaarPropertyLabel(prop=prop, title=name)
                size_group.add_widget(label)
                grid.attach(label, 0, i, 1, 1)
                grid.attach(editor, 1, i, 1, 1)
                i += 1

            if i:
                self.__append_group(title, grid)

        self.small_screen_editor = create_small_screen_editor(obj)
        if self.small_screen_editor:
            self.content.append(self.small_screen_editor)

    # Search and what is changed

    def __show_results(self):
        text = self.search.props.text.strip()
        only_changed = self.changed_button.props.active
        found = find_properties(self.__object, text, only_changed)
        grid = Gtk.Grid(hexpand=True, row_spacing=4, column_spacing=4, margin_top=6)
        i = 0

        for prop in found[:MAX_RESULTS]:
            name = _get_title(prop)
            editor = self.__create_editor(prop, name)
            if editor is None:
                continue
            self.__connect(prop, editor)
            is_property = isinstance(prop, AakaarProperty)
            label = AakaarPropertyLabel(title=name, **{"prop" if is_property else "layout_prop": prop})
            reset = Gtk.Button(icon_name="edit-undo-symbolic", css_classes=["flat"], valign=Gtk.Align.CENTER)
            title = _("Back to how it starts")
            reset.set_tooltip_text(title)
            reset.update_property([Gtk.AccessibleProperty.LABEL], [f"{name}: {title}"])
            reset.set_sensitive(_is_changed(prop))
            reset.connect("clicked", self.__on_reset_clicked, prop)
            self.__results.append((prop, reset))
            for column, widget in enumerate([label, editor, reset]):
                grid.attach(widget, column, i, 1, 1)
            i += 1

        if i:
            self.content.append(grid)
        elif text:
            self.content.append(create_hint(_("Nothing is called “{text}” here").format(text=text)))
        else:
            self.content.append(create_hint(_("Nothing is changed")))
        for child in utils.widget_get_children(self.content):
            child.set_margin_top(12)

    def __on_reset_clicked(self, button, prop):
        if isinstance(prop, AakaarProperty):
            prop.reset()
        else:
            prop.value = None
        if self.changed_button.props.active:
            # The button is gone with its row
            GLib.idle_add(self.__update_view)

    # Several elements

    def __show_several(self):
        objects = self.__several
        size_group = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)
        looks = get_shared_looks(objects)
        groups = get_shared_properties(objects)
        self.content.append(create_hint(_("What you change here is changed in all of them")))
        self.content.get_first_child().set_margin_top(6)

        for title, properties in groups:
            grid = Gtk.Grid(hexpand=True, row_spacing=4, column_spacing=4)
            i = 0
            if title == _("Style") and looks:
                self.__attach_name(grid, i, _("Look"), size_group)
                look = self.__create_look_editor(looks)
                name_controls(look, _("Look"))
                grid.attach(look, 1, i, 1, 1)
                i += 1

            for property_id, name in properties:
                if property_id in MARGINS and can_have_margins(objects):
                    if self.margin_editor is None:
                        self.__attach_margins(grid, i, size_group)
                        i += 1
                    continue

                editor = self.__create_editor(objects[0].properties_dict[property_id], name)
                if editor is None:
                    continue
                value, is_same = get_shared_value(objects, property_id)
                editor.set_property("aakaar-value", value)
                self.__attach_name(grid, i, name, size_group)
                grid.attach(editor, 1, i, 1, 1)
                button = None
                if not is_same:
                    button = Gtk.Button(
                        label=_("Differs"), css_classes=["compact", "flat"], valign=Gtk.Align.CENTER,
                        tooltip_text=_("They are not the same. Click to use this for all of them"),
                    )
                    button.connect("clicked", self.__on_same_clicked, editor, property_id)
                    grid.attach(button, 2, i, 1, 1)
                editor.connect("notify::aakaar-value", self.__on_shared_value, property_id, button)
                i += 1
            if i:
                self.__append_group(title, grid)

    def __on_same_clicked(self, button, editor, property_id):
        self.__on_shared_value(editor, None, property_id, button)
        self.__later.flush()

    def __on_shared_value(self, editor, pspec, property_id, button):
        self.__pending[property_id] = editor.get_property("aakaar-value")
        if button:
            button.set_visible(False)
        self.__later.queue()

    def __apply_pending(self):
        values, self.__pending = self.__pending, {}
        # Some can be gone since then
        objects = [obj for obj in self.objects if obj.project.get_object_by_id(obj.ui_id, obj.object_id) is obj]
        if objects:
            set_values(objects, values)


Gtk.WidgetClass.set_css_name(AakaarDesignEditor, "AakaarDesignEditor")
