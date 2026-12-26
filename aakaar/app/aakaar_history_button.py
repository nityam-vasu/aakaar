#
# Aakaar - What was done, to go back several steps at once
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

from gi.repository import GLib, GObject, Gtk, Pango

from aakaar import _
from aakaar.aakaar_steps import get_steps

# Nobody goes back further by looking at a list
MAX_STEPS = 200


class AakaarHistoryButton(Gtk.MenuButton):
    __gtype_name__ = "AakaarHistoryButton"

    __gsignals__ = {
        # The history index to go to
        "step-selected": (GObject.SignalFlags.RUN_LAST, None, (int,)),
    }

    project = GObject.Property(type=GObject.Object)

    def __init__(self, **kwargs):
        super().__init__(
            icon_name="pan-down-symbolic", tooltip_text=_("What you did, to go back several steps"),
            css_classes=["flat", "history"], **kwargs
        )
        self.list = Gtk.ListBox(css_classes=["navigation-sidebar"], activate_on_single_click=True)
        self.list.update_property([Gtk.AccessibleProperty.LABEL], [_("Steps, the last one first")])
        self.list.connect("row-activated", self.__on_row_activated)
        self.scrolled = Gtk.ScrolledWindow(
            child=self.list, hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True, max_content_height=420,
            width_request=320
        )
        self.set_popover(Gtk.Popover(child=self.scrolled))
        self.set_create_popup_func(lambda button: self.__fill())

    def __create_row(self, index, text, icon, is_done):
        box = Gtk.Box(spacing=6)
        box.append(Gtk.Image(icon_name=icon, opacity=1 if icon else 0))
        box.append(Gtk.Label(label=text, xalign=0, ellipsize=Pango.EllipsizeMode.END, max_width_chars=48))
        row = Gtk.ListBoxRow(child=box, tooltip_text=text)
        row.index = index
        if not is_done:
            row.add_css_class("dim-label")
        return row

    def __fill(self):
        self.list.remove_all()
        self.rows = []
        if self.project is None:
            return

        current, steps = self.project.history_index, get_steps(self.project)
        first = max(0, len(steps) - MAX_STEPS)
        for index, message in reversed(steps[first:]):
            text = " ".join((message or _("A change")).split())
            self.rows.append(self.__create_row(index, text, "object-select-symbolic" if index == current else None,
                                               index <= current))
        if not first:
            icon = "object-select-symbolic" if current == 0 else None
            self.rows.append(self.__create_row(0, _("As it was opened"), icon, True))
        for row in self.rows:
            self.list.append(row)
        selected = next((row for row in self.rows if row.index == current), None)
        if selected:
            self.list.select_row(selected)
            GLib.idle_add(lambda: selected.grab_focus() and False)

    def __on_row_activated(self, listbox, row):
        self.popdown()
        self.emit("step-selected", row.index)
