#
# Aakaar - A page of a dialog with a long list to choose from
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
from typing import Any, NamedTuple

from gi.repository import Adw, Gtk, Pango


class Choice(NamedTuple):
    title: str
    subtitle: str = ""
    value: Any = None
    # The heading it is below
    section: str = ""


class _Row(Gtk.ListBoxRow):
    def __init__(self, choice):
        super().__init__()
        self.choice = choice
        self.title = self.__create_label()
        self.subtitle = self.__create_label(css_classes=["caption", "dim-label"])
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2,
                      margin_top=8, margin_bottom=8, margin_start=6, margin_end=6)
        box.append(self.title)
        box.append(self.subtitle)
        self.set_child(box)
        self.show_choice(choice)

    def __create_label(self, **kwargs):
        return Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.MIDDLE, **kwargs)

    def show_choice(self, choice):
        self.choice = choice
        self.title.set_label(choice.title)
        self.subtitle.set_label(choice.subtitle)
        self.subtitle.set_visible(bool(choice.subtitle) and choice.subtitle != choice.title)
        self.words = f"{choice.title} {choice.subtitle}".casefold()


class AakaarChoicePage(Adw.NavigationPage):
    """Search on top, the list below. on_chosen gets the value of what was chosen"""

    __gtype_name__ = "AakaarChoicePage"

    def __init__(self, title, search_text, on_chosen, get_own=None):
        """get_own makes one more Choice of what was typed. It is the last one, or the first one of the whole list"""
        super().__init__(title=title)
        self.__on_chosen = on_chosen
        self.__get_own = get_own

        self.search = Gtk.SearchEntry(placeholder_text=search_text, hexpand=True)
        self.search.update_property([Gtk.AccessibleProperty.LABEL], [search_text])
        self.search.connect("changed", lambda entry: self.__update())
        self.search.connect("activate", self.__on_search_activate)
        # The first one goes back to the whole list, the next one to the page before
        self.search.connect("stop-search", self.__on_stop_search)

        self.spinner = Adw.Spinner(height_request=32)
        self.message = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER, css_classes=["dim-label"])
        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["navigation-sidebar"])
        self.list.connect("row-activated", lambda box, row: self.__on_chosen(row.choice.value))
        self.list.set_filter_func(self.__is_visible)
        self.list.set_header_func(self.__update_header)
        self.own_row = _Row(Choice(""))
        self.own_row.set_visible(False)
        self.own_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["navigation-sidebar"])
        self.own_list.connect("row-activated", lambda box, row: self.__on_chosen(row.choice.value))
        self.own_list.append(self.own_row)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        for widget in [self.spinner, self.message]:
            widget.set_margin_top(24)
            widget.set_margin_bottom(12)
            widget.set_margin_start(24)
            widget.set_margin_end(24)
        for widget in [self.spinner, self.message, self.list, self.own_list]:
            box.append(widget)
        self.scrolled = Gtk.ScrolledWindow(child=box, hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)

        header = Adw.HeaderBar()
        view = Adw.ToolbarView(content=self.scrolled)
        view.add_top_bar(header)
        self.search_bar = Gtk.Box(margin_start=12, margin_end=12, margin_top=2, margin_bottom=8)
        self.search_bar.append(self.search)
        view.add_top_bar(self.search_bar)
        self.set_child(view)
        self.connect("shown", lambda page: self.search.grab_focus())
        self.show_message("")

    def show_loading(self, text):
        self.list.remove_all()
        self.spinner.set_visible(True)
        self.__show_text(text)

    def show_message(self, text):
        """In place of the list. What was typed can still be chosen"""
        self.list.remove_all()
        self.spinner.set_visible(False)
        self.__show_text(text)

    def __show_text(self, text):
        self.__text = text
        self.__update()

    def show_choices(self, choices):
        """What was typed in the search stays"""
        self.show_message("")
        for choice in choices:
            self.list.append(_Row(choice))
        self.__update()

    def get_rows(self):
        """The ones which can be seen, the own one at the end"""
        rows, i = [], 0
        while row := self.list.get_row_at_index(i):
            if row.get_child_visible():
                rows.append(row)
            i += 1
        return rows + ([self.own_row] if self.own_row.get_visible() else [])

    def __is_visible(self, row):
        return all(word in row.words for word in self.search.get_text().casefold().split())

    def __update_header(self, row, before):
        section = row.choice.section
        if not section or (before and before.choice.section == section):
            row.set_header(None)
        elif row.get_header() is None:
            row.set_header(Gtk.Label(label=section, xalign=0, css_classes=["heading"],
                                     margin_top=12, margin_bottom=4, margin_start=18, margin_end=12))

    def __update(self):
        self.list.invalidate_filter()
        self.list.invalidate_headers()
        text = self.search.get_text().strip()
        own = self.__get_own(text) if self.__get_own else None
        if own:
            self.own_row.show_choice(own)
        self.own_row.set_visible(own is not None)
        self.own_list.set_visible(own is not None)
        # Nobody would find it below hundreds of others
        self.own_list.get_parent().reorder_child_after(self.own_list, self.list if text else self.message)
        self.message.set_label(self.__text)
        self.message.set_visible(bool(self.__text))
        self.scrolled.get_vadjustment().set_value(0)

    def __on_search_activate(self, entry):
        if rows := self.get_rows():
            self.__on_chosen(rows[0].choice.value)

    def __on_stop_search(self, entry):
        if entry.get_text():
            entry.set_text("")
        elif isinstance(view := self.get_ancestor(Adw.NavigationView), Adw.NavigationView):
            view.pop()
