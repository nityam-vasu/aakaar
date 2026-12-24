#
# CmbPalette - Do anything by typing what you want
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

from gi.repository import Adw, Gdk, Gtk, Pango

from aakaar import _


class CmbCommand:
    """Something to do. words are other ways people may call it, it is not listed until searched for if hidden"""

    def __init__(self, category, title, callback, words="", shortcut=None, hidden=False):
        self.category = category
        self.title = title
        self.callback = callback
        self.words = words
        self.shortcut = shortcut
        self.hidden = hidden

    def matches(self, text):
        if not text:
            return not self.hidden

        haystack = f"{self.title} {self.words}".lower()
        return all(word in haystack for word in text.lower().split())


class CmbPalette(Adw.Dialog):
    __gtype_name__ = "CmbPalette"

    def __init__(self, commands, **kwargs):
        super().__init__(title=_("Search"), content_width=480, content_height=420, **kwargs)
        self.commands = commands

        self.entry = Gtk.SearchEntry(
            placeholder_text=_("What do you want to do?"), margin_top=12, margin_bottom=6, margin_start=12, margin_end=12
        )
        self.entry.connect("search-changed", lambda entry: self.__update_view())
        self.entry.connect("activate", self.__on_entry_activate)
        # It clears the text first otherwise
        self.entry.connect("stop-search", lambda entry: self.close())
        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.__on_key_pressed)
        self.entry.add_controller(keys)

        self.listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.BROWSE, css_classes=["navigation-sidebar"])
        self.listbox.set_header_func(self.__header_func)
        self.listbox.set_filter_func(lambda row: row.command.matches(self.__get_text()))
        self.listbox.set_placeholder(
            Gtk.Label(label=_("Nothing found, try another word"), margin_top=24, css_classes=["dim-label"])
        )
        self.listbox.connect("row-activated", lambda listbox, row: self.run(row.command))
        for command in commands:
            self.listbox.append(self.__create_row(command))

        self.scrolled = Gtk.ScrolledWindow(child=self.listbox, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(self.entry)
        box.append(self.scrolled)
        self.set_child(box)
        self.set_focus(self.entry)
        self.__update_view()

    def __create_row(self, command):
        box = Gtk.Box(spacing=12)
        box.append(Gtk.Label(label=command.title, xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END))
        if command.shortcut:
            box.append(Gtk.Label(label=command.shortcut, css_classes=["caption", "dim-label"]))

        row = Gtk.ListBoxRow(child=box)
        row.command = command
        return row

    def __header_func(self, row, before):
        if before is None or before.command.category != row.command.category:
            row.set_header(
                Gtk.Label(label=row.command.category, xalign=0, css_classes=["heading"], margin_top=6, margin_bottom=3)
            )
        else:
            row.set_header(None)

    def __get_text(self):
        return self.entry.props.text.strip()

    def get_results(self):
        """Rows which can be seen"""
        rows = []
        i = 0
        while row := self.listbox.get_row_at_index(i):
            if row.command.matches(self.__get_text()):
                rows.append(row)
            i += 1
        return rows

    def __update_view(self):
        self.listbox.invalidate_filter()
        self.listbox.invalidate_headers()
        rows = self.get_results()
        self.listbox.select_row(rows[0] if rows else None)
        self.scrolled.props.vadjustment.props.value = 0

    def __on_key_pressed(self, controller, keyval, keycode, state):
        step = {Gdk.KEY_Down: 1, Gdk.KEY_Up: -1}.get(keyval, None)
        rows = self.get_results()
        if step is None or not rows:
            return False

        selected = self.listbox.get_selected_row()
        i = (rows.index(selected) + step) % len(rows) if selected in rows else 0
        self.listbox.select_row(rows[i])
        self.__scroll_to(rows[i])
        return True

    def __scroll_to(self, row):
        # The focus stays in the entry, so the list does not do it
        found, rect = row.compute_bounds(self.listbox)
        if found:
            top = 0 if row is self.get_results()[0] else rect.get_y()
            self.scrolled.props.vadjustment.clamp_page(top, rect.get_y() + rect.get_height())

    def __on_entry_activate(self, entry):
        # The text may have changed right before
        if row := self.listbox.get_selected_row():
            if row not in self.get_results():
                self.__update_view()
                row = self.listbox.get_selected_row()
        if row:
            self.run(row.command)

    def run(self, command):
        # What it does may need the focus or open something else
        self.close()
        command.callback()


Gtk.WidgetClass.set_css_name(CmbPalette, "CmbPalette")
