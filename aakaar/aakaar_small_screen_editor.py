#
# Aakaar - Choose what is different on small screens
#
# This library is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation;
# version 2.1 of the License.
#
# This library is distributed in the hope that it will be useful,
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

from gi.repository import Gtk

from . import _
from .aakaar_form import create_field, create_hint
from .aakaar_small_screens import (
    WIDTHS, get_change, get_change_names, get_changes, get_missing, get_width, set_change, set_width
)
from .utils import Later


class AakaarSmallScreenEditor(Gtk.Expander):
    """For one element, without writing code"""

    __gtype_name__ = "AakaarSmallScreenEditor"

    def __init__(self, obj):
        super().__init__(label=_("Small screens"), margin_top=12, expanded=get_change(obj) is not None)
        self.object = obj
        self.__updating = False
        self.__later = Later(self.__apply_width)
        self.changes = []

        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=6)
        self.set_child(self.box)
        self.__fill()

    def close(self):
        """Something else is shown now"""
        self.__later.flush()

    def __fill(self):
        while child := self.box.get_first_child():
            self.box.remove(child)

        self.dropdown = self.width = None
        if get_missing(self.object) == "libadwaita":
            self.box.append(create_hint(_("This needs libadwaita, the library with the modern GNOME look.")))
            self.enable_button = Gtk.Button(label=_("Use libadwaita"), halign=Gtk.Align.START)
            self.enable_button.connect("clicked", self.__on_enable_clicked)
            self.box.append(self.enable_button)
            return

        self.dropdown = Gtk.DropDown()
        self.dropdown.connect("notify::selected", self.__on_selected)
        self.box.append(create_field(_("When the window is narrow"), self.dropdown))
        self.width = Gtk.SpinButton.new_with_range(*WIDTHS, 10)
        self.width.connect("value-changed", lambda button: None if self.__updating else self.__later.queue())
        hint = _("In pixels, for everything in this window. Choose Phone on the canvas to see it")
        self.width_field = create_field(_("Narrow is less than"), self.width, hint)
        self.box.append(self.width_field)
        self.refresh()

    def __on_enable_clicked(self, button):
        self.object.project.library_info["libadwaita"].enabled = True
        self.__fill()

    def refresh(self):
        """After an undo, or a change of a rule for another element"""
        if self.dropdown is None or self.__later.is_waiting:
            return
        # It could be gone, this is told before anything else
        if self.object.project.get_object_by_id(self.object.ui_id, self.object.object_id) is not self.object:
            return

        self.__updating = True
        changes = [None, *get_changes(self.object)]
        if changes != self.changes:
            self.changes = changes
            names = get_change_names()
            self.dropdown.set_model(Gtk.StringList.new([names[change] for change in changes]))
        change = get_change(self.object)
        self.dropdown.set_selected(changes.index(change) if change in changes else 0)
        self.width.set_value(get_width(self.object))
        self.width_field.set_visible(change is not None)
        self.__updating = False

    def __on_selected(self, dropdown, pspec):
        if not self.__updating and dropdown.get_selected() < len(self.changes):
            set_change(self.object, self.changes[dropdown.get_selected()])
            self.refresh()

    def __apply_width(self):
        set_width(self.object, round(self.width.get_value()))


def create_small_screen_editor(obj):
    """None if there is nothing to choose"""
    if get_missing(obj) in ["gtk4", "window"] or not get_changes(obj):
        return None
    return AakaarSmallScreenEditor(obj)
