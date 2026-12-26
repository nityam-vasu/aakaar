#
# Aakaar - One control for the space around elements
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

from gi.repository import GObject, Gtk

from .aakaar_form import name_controls
from .aakaar_look import MARGINS, set_values
from .utils import Later
from aakaar import _


def can_have_margins(objects):
    return all(
        name in obj.properties_dict and not obj.properties_dict[name].info.disabled for obj in objects for name in MARGINS
    )


class AakaarMarginEditor(Gtk.Box):
    """The same space on all sides, or each side on its own"""

    # Between the name of the row and the control
    label = GObject.Property(type=str, default=_("Space around"))

    def __init__(self, objects):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.objects = objects
        self.__is_changing = False
        self.__changed = {}
        self.__later = Later(self.__apply, 300)

        self.all = self.__create_spin(_("Space on all sides"), MARGINS)
        self.all.props.numeric = False
        # Room for the word
        self.all.props.width_chars = 9
        self.all.props.update_policy = Gtk.SpinButtonUpdatePolicy.IF_VALID
        self.all.connect("output", self.__on_output)
        self.sides_button = Gtk.ToggleButton(
            icon_name="pan-down-symbolic", tooltip_text=_("Each side on its own"), css_classes=["flat"]
        )
        self.sides_button.update_property([Gtk.AccessibleProperty.LABEL], [_("Each side on its own")])
        row = Gtk.Box(spacing=4)
        row.append(self.all)
        row.append(self.sides_button)
        self.append(row)

        grid = Gtk.Grid(row_spacing=4, column_spacing=6)
        self.sides = {}
        for i, (name, title, full) in enumerate([
            ("margin-top", _("Top"), _("Space at the top")), ("margin-bottom", _("Bottom"), _("Space at the bottom")),
            ("margin-start", _("Left"), _("Space on the left")), ("margin-end", _("Right"), _("Space on the right")),
        ]):
            spin = self.sides[name] = self.__create_spin(full, [name])
            grid.attach(Gtk.Label(label=title, xalign=0), 0, i, 1, 1)
            grid.attach(spin, 1, i, 1, 1)
        self.revealer = Gtk.Revealer(child=grid)
        self.sides_button.bind_property("active", self.revealer, "reveal-child", GObject.BindingFlags.SYNC_CREATE)
        self.append(self.revealer)

        self.refresh()
        # There is something to see in it
        self.sides_button.props.active = self.__is_different()

    def __create_spin(self, title, names):
        adjustment = Gtk.Adjustment(lower=0, upper=32767, step_increment=1, page_increment=6)
        spin = Gtk.SpinButton(adjustment=adjustment, numeric=True, width_chars=5, halign=Gtk.Align.START)
        name_controls(spin, title)
        spin.connect("value-changed", self.__on_value_changed, names)
        return spin

    def __get_values(self, name):
        return [int(float(obj.properties_dict[name].value or 0)) for obj in self.objects]

    def __is_different(self):
        return len({value for name in MARGINS for value in self.__get_values(name)}) > 1

    def __on_output(self, spin):
        if self.__is_changing or not self.__is_different() or self.__later.is_waiting:
            return False
        spin.set_text(_("Different"))
        return True

    def __on_value_changed(self, spin, names):
        if self.__is_changing:
            return
        for name in names:
            self.__changed[name] = str(spin.get_value_as_int())
        # Holding the button is one step to undo
        self.__later.queue()

    def __apply(self):
        values, self.__changed = self.__changed, {}
        set_values(self.objects, values, _("Change the space around"))
        self.refresh()

    def refresh(self):
        if self.__later.is_waiting:
            return
        self.__is_changing = True
        for name, spin in self.sides.items():
            spin.set_value(self.__get_values(name)[0])
        self.all.set_value(max(value for name in MARGINS for value in self.__get_values(name)))
        self.__is_changing = False
        self.all.update()
        if self.__is_different():
            self.all.set_text(_("Different"))
        else:
            self.all.set_text(str(self.all.get_value_as_int()))

    def close(self):
        self.__later.flush()
