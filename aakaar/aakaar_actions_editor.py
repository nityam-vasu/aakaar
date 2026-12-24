#
# AakaarActionsEditor - What happens when the user does something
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

from gi.repository import GLib, GObject, Gtk, Pango

from .aakaar_links import get_linked_signals
from .aakaar_form import name_controls
from .aakaar_object import AakaarObject
from .aakaar_plain_events import get_event_title, get_events, get_handler_name, get_signal_name
from . import utils
from aakaar import _


class AakaarActionRow(Gtk.Box):
    """When clicked → run on_button_clicked"""

    __gtype_name__ = "AakaarActionRow"

    def __init__(self, obj, signal, **kwargs):
        self.object = obj
        self.signal = signal
        self.__updating = False

        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4, **kwargs)

        self.title = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
        self.name = Gtk.Label(
            xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END, css_classes=["caption", "dim-label"]
        )
        self.remove_button = Gtk.Button(
            icon_name="edit-delete-symbolic", tooltip_text=_("Remove action"), valign=Gtk.Align.CENTER, css_classes=["flat"]
        )
        self.remove_button.update_property([Gtk.AccessibleProperty.LABEL], [_("Remove action")])
        self.remove_button.connect("clicked", lambda button: self.object.remove_signal(self.signal))

        top = Gtk.Box(spacing=6)
        for child in (self.title, self.name, self.remove_button):
            top.append(child)
        self.append(top)

        self.entry = Gtk.Entry(hexpand=True, tooltip_text=_("Name of the function in your code"))
        name_controls(self.entry, _("Name of the function in your code"))
        self.entry.connect("notify::text", self.__on_text_notify)
        # Leaving a name which can not be used brings back the last good one
        focus = Gtk.EventControllerFocus()
        focus.connect("leave", lambda controller: self.update())
        self.entry.add_controller(focus)

        label = Gtk.Label(label=_("Run"), css_classes=["dim-label"])
        bottom = Gtk.Box(spacing=6)
        bottom.append(label)
        bottom.append(self.entry)
        self.append(bottom)

        self.update()

    def update(self):
        signal = self.signal
        title = get_event_title(self.object, signal)

        self.title.set_label(title)
        self.name.set_label(get_signal_name(signal.signal_id, signal.detail))
        self.entry.update_property([Gtk.AccessibleProperty.LABEL], [f"{title}, {_('Run')}"])

        self.__updating = True
        if self.entry.props.text != signal.handler:
            self.entry.props.text = signal.handler or ""
        self.entry.remove_css_class("error")
        self.__updating = False

    def __on_text_notify(self, entry, pspec):
        if self.__updating:
            return

        text = entry.props.text.strip()
        if not text or len(text.split()) > 1:
            entry.add_css_class("error")
            return

        entry.remove_css_class("error")
        if text != self.signal.handler:
            self.signal.handler = text


class AakaarActionsEditor(Gtk.Box):
    __gtype_name__ = "AakaarActionsEditor"

    def __init__(self, **kwargs):
        self.__object = None
        self.__new_row = None

        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6, **kwargs)

        self.append(Gtk.Label(label=_("When the user does something"), xalign=0, css_classes=["heading"], margin_top=6))
        self.hint = Gtk.Label(
            label=_("Nothing happens yet. Add an action to run a function of your code."),
            xalign=0,
            wrap=True,
            css_classes=["dim-label"],
        )
        self.append(self.hint)

        self.rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.append(self.rows)

        self.events = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.events.connect("row-activated", self.__on_event_activated)
        scrolled = Gtk.ScrolledWindow(
            child=self.events,
            hscrollbar_policy=Gtk.PolicyType.NEVER,
            propagate_natural_height=True,
            propagate_natural_width=True,
            max_content_height=320,
        )
        popover = Gtk.Popover(child=scrolled)
        popover.connect("closed", self.__on_popover_closed)
        self.add_button = Gtk.MenuButton(
            label=_("Add action"), popover=popover, halign=Gtk.Align.START, margin_top=6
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
            self.__object.disconnect_by_func(self.__on_signal_added)
            self.__object.disconnect_by_func(self.__on_signal_removed)
            self.__object.disconnect_by_func(self.__on_signal_changed)

        self.add_button.popdown()
        self.__new_row = None
        for row in self.get_rows():
            self.rows.remove(row)

        self.__object = obj
        self.events.remove_all()

        # Menus and the like do not have signals
        if obj and not obj.info.is_builtin:
            for signal in obj.signals:
                self.rows.append(AakaarActionRow(obj, signal))
            self.__populate_events()

        if obj:
            obj.project.connect("changed", self.__on_project_changed)
            obj.connect("signal-added", self.__on_signal_added)
            obj.connect("signal-removed", self.__on_signal_removed)
            obj.connect("signal-changed", self.__on_signal_changed)

        self.__update_view()

    def get_rows(self):
        return utils.widget_get_children(self.rows)

    def __populate_events(self):
        for event in get_events(self.__object):
            box = Gtk.Box(spacing=12, margin_top=6, margin_bottom=6)
            box.append(Gtk.Label(label=event.title, xalign=0, hexpand=True))
            name = get_signal_name(event.signal_id, event.detail)
            box.append(Gtk.Label(label=name, css_classes=["caption", "dim-label"]))
            row = Gtk.ListBoxRow(child=box)
            row.event = event
            self.events.append(row)

    def __on_project_changed(self, project):
        if self.__object in project.get_selection():
            self.__update_view()

    def __update_view(self):
        # The ones of a link are shown with it
        linked = get_linked_signals(self.__object) if self.__object else set()
        for row in self.get_rows():
            row.set_visible(row.signal.signal_pk not in linked)

        self.hint.set_visible(not self.get_rows())
        self.add_button.set_visible(self.events.get_row_at_index(0) is not None)

    def __find_row(self, signal):
        return next((row for row in self.get_rows() if row.signal == signal), None)

    def __on_signal_added(self, obj, signal):
        self.rows.append(AakaarActionRow(obj, signal))
        self.__update_view()

    def __on_signal_removed(self, obj, signal):
        row = self.__find_row(signal)
        if row is None:
            return

        # Keep the keyboard close to where it was
        focus = row.get_focus_child() is not None
        if row == self.__new_row:
            self.__new_row = None
        self.rows.remove(row)
        self.__update_view()
        if focus:
            self.add_button.grab_focus()

    def __on_signal_changed(self, obj, signal):
        if row := self.__find_row(signal):
            row.update()

    def __on_event_activated(self, listbox, row):
        self.add_action(row.event)
        self.add_button.popdown()

    def add_action(self, event):
        obj = self.__object
        signal = obj.add_signal(event.owner_id, event.signal_id, get_handler_name(obj, event), detail=event.detail)
        self.__new_row = self.__find_row(signal) if signal else None
        return signal

    def __on_popover_closed(self, popover):
        # The name is what most people want to change next, after the popover gives the focus back
        if self.__new_row:
            GLib.idle_add(self.__focus_new_row)

    def __focus_new_row(self):
        if self.__new_row:
            self.__new_row.entry.grab_focus()
            self.__new_row = None
        return GLib.SOURCE_REMOVE


Gtk.WidgetClass.set_css_name(AakaarActionsEditor, "AakaarActionsEditor")
