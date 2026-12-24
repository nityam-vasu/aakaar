#
# AakaarLinkedValues - Values which follow the one of another element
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

from gi.repository import GObject, Gtk, Pango

from .aakaar_object import AakaarObject
from .aakaar_plain_names import get_object_name, get_object_text, get_property_name
from .aakaar_value_links import get_linked_properties, get_sources, get_target_properties, link_value
from . import utils
from aakaar import _


def _get_title(obj):
    return f"{get_object_name(obj)} {get_object_text(obj)}".strip()


class AakaarLinkedValueRow(Gtk.Box):
    """Text on screen, follows Text field “Search” · Text"""

    __gtype_name__ = "AakaarLinkedValueRow"

    def __init__(self, prop, **kwargs):
        self.prop = prop
        super().__init__(spacing=6, **kwargs)

        source = prop.bind_property
        if source:
            both = "bidirectional" in (prop.bind_flags or "").lower()
            text = _("Same as {element} · {name}") if both else _("Follows {element} · {name}")
            text = text.format(element=_get_title(source.object), name=get_property_name(source.property_id))
        else:
            text = _("Follows an expression")

        labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
        labels.append(
            Gtk.Label(label=get_property_name(prop.property_id), xalign=0, tooltip_text=prop.property_id)
        )
        self.description = Gtk.Label(
            label=text, xalign=0, ellipsize=Pango.EllipsizeMode.END, tooltip_text=text, css_classes=["caption", "dim-label"]
        )
        labels.append(self.description)
        self.append(labels)

        self.remove_button = Gtk.Button(
            icon_name="edit-delete-symbolic", tooltip_text=_("Remove link"), valign=Gtk.Align.CENTER, css_classes=["flat"]
        )
        self.remove_button.update_property([Gtk.AccessibleProperty.LABEL], [_("Remove link")])
        self.remove_button.connect("clicked", lambda button: self.prop.clear_binding())
        self.append(self.remove_button)


class AakaarLinkValueForm(Gtk.Grid):
    """Choose what follows what"""

    __gtype_name__ = "AakaarLinkValueForm"

    __gsignals__ = {
        "linked": (GObject.SignalFlags.RUN_LAST, None, ()),
    }

    def __init__(self, obj, **kwargs):
        self.object = obj
        self.sources = []
        super().__init__(row_spacing=6, column_spacing=6, **kwargs)

        self.targets = get_target_properties(obj)
        self.target = self.__add_dropdown(0, _("This value"))
        self.source = self.__add_dropdown(1, _("follows"))
        self.source_value = self.__add_dropdown(2, _("and its"))

        self.both_ways = Gtk.CheckButton(label=_("Also the other way around"))
        self.attach(self.both_ways, 0, 3, 2, 1)
        self.empty = Gtk.Label(label=_("No other element has a value for it"), css_classes=["dim-label"], visible=False)
        self.attach(self.empty, 0, 4, 2, 1)
        self.button = Gtk.Button(label=_("Link"), halign=Gtk.Align.END, css_classes=["suggested-action"])
        self.button.connect("clicked", self.__on_button_clicked)
        self.attach(self.button, 0, 5, 2, 1)

        self.__set_options(self.target, [get_property_name(p.property_id) for p in self.targets])
        self.target.connect("notify::selected", lambda o, p: self.__update_sources())
        self.source.connect("notify::selected", lambda o, p: self.__update_source_values())
        self.__update_sources()

    def __add_dropdown(self, row, title):
        self.attach(Gtk.Label(label=title, xalign=0), 0, row, 1, 1)
        dropdown = Gtk.DropDown(
            hexpand=True,
            enable_search=True,
            search_match_mode=Gtk.StringFilterMatchMode.SUBSTRING,
            expression=Gtk.PropertyExpression.new(Gtk.StringObject, None, "string"),
        )
        dropdown.update_property([Gtk.AccessibleProperty.LABEL], [title])
        self.attach(dropdown, 1, row, 1, 1)
        return dropdown

    def __set_options(self, dropdown, options):
        dropdown.props.model = Gtk.StringList.new(options)

    def __get_source(self):
        i = self.source.props.selected
        return self.sources[i] if i < len(self.sources) else (None, [])

    def __update_sources(self):
        i = self.target.props.selected
        self.sources = get_sources(self.targets[i]) if i < len(self.targets) else []
        self.__set_options(self.source, [_get_title(source) for source, props in self.sources])
        self.__update_source_values()

    def __update_source_values(self):
        source, props = self.__get_source()
        self.__set_options(self.source_value, [get_property_name(p.property_id) for p in props])
        self.empty.set_visible(not props)
        self.button.set_sensitive(bool(props))

    def __on_button_clicked(self, button):
        source, props = self.__get_source()
        prop = self.targets[self.target.props.selected]
        link_value(prop, props[self.source_value.props.selected], self.both_ways.props.active)
        self.emit("linked")


class AakaarLinkedValuesEditor(Gtk.Box):
    __gtype_name__ = "AakaarLinkedValuesEditor"

    def __init__(self, **kwargs):
        self.__object = None
        self.__state = None

        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6, **kwargs)

        self.append(Gtk.Label(label=_("Linked values"), xalign=0, css_classes=["heading"], margin_top=18))
        self.hint = Gtk.Label(
            label=_("A value can follow the one of another element, without code."),
            xalign=0,
            wrap=True,
            css_classes=["dim-label"],
        )
        self.append(self.hint)
        self.rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.append(self.rows)

        self.form = None
        self.popover = Gtk.Popover()
        self.popover.connect("show", self.__on_popover_show)
        self.add_button = Gtk.MenuButton(
            label=_("Link a value"), popover=self.popover, halign=Gtk.Align.START, margin_top=6
        )
        self.append(self.add_button)

    @GObject.Property(type=AakaarObject)
    def object(self):
        return self.__object

    @object.setter
    def _set_object(self, obj):
        if obj == self.__object:
            return

        if self.__object:
            self.__object.project.disconnect_by_func(self.__on_project_changed)
            self.__object.disconnect_by_func(self.__on_property_changed)

        self.add_button.popdown()
        self.__object = obj
        self.__state = None

        if obj:
            obj.project.connect("changed", self.__on_project_changed)
            obj.connect("property-changed", self.__on_property_changed)

        self.set_visible(bool(obj) and not obj.info.is_builtin)
        self.__update_view()

    def get_rows(self):
        return utils.widget_get_children(self.rows)

    def __on_project_changed(self, project):
        # Anything can change what is followed or its name
        if self.__object in project.get_selection():
            self.__update_view()

    def __on_property_changed(self, obj, prop, field):
        if field.startswith("bind"):
            self.__update_view()

    def __update_view(self):
        props = get_linked_properties(self.__object) if self.__object else []
        rows = [AakaarLinkedValueRow(prop) for prop in props]
        state = [(row.prop, row.description.get_label()) for row in rows]

        if state == self.__state:
            return

        self.__state = state
        for row in self.get_rows():
            self.rows.remove(row)
        for row in rows:
            self.rows.append(row)
        self.hint.set_visible(not rows)

    def __on_popover_show(self, popover):
        self.form = AakaarLinkValueForm(self.__object)
        self.form.connect("linked", lambda form: self.add_button.popdown())
        popover.set_child(self.form)


Gtk.WidgetClass.set_css_name(AakaarLinkedValuesEditor, "AakaarLinkedValuesEditor")
