#
# Aakaar - See the windows as they are on other screens and for other people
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

from aakaar import _

OWN = "own"
# Width and height of a window which fills the screen
SCREENS = {OWN: "", "phone": "360x720", "tablet": "768x1024", "desktop": "1280x720"}


def get_screen_names():
    return {OWN: _("Its own size"), "phone": _("Phone"), "tablet": _("Tablet"), "desktop": _("Desktop")}


class AakaarScreenButton(Gtk.MenuButton):
    """Nothing of it changes the design, only how the canvas shows it"""

    __gtype_name__ = "AakaarScreenButton"

    screen = GObject.Property(type=str, default=OWN)
    large_text = GObject.Property(type=bool, default=False)
    long_texts = GObject.Property(type=bool, default=False)
    right_to_left = GObject.Property(type=bool, default=False)

    def __init__(self, **kwargs):
        super().__init__(direction=Gtk.ArrowType.UP, css_classes=["flat"], **kwargs)
        self.__tooltip = _("See it on another screen, with large text or in another language")
        box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_top=6, margin_bottom=6, margin_start=6, margin_end=6
        )
        box.append(Gtk.Label(label=_("Size of the window"), xalign=0, css_classes=["heading"]))
        self.buttons = {}
        for name, title in get_screen_names().items():
            size = SCREENS[name].replace("x", " × ")
            button = Gtk.CheckButton(label=f"{title}  {size}" if size else title, group=self.buttons.get(OWN, None))
            button.connect("toggled", self.__on_toggled, name)
            self.buttons[name] = button
            box.append(button)

        box.append(Gtk.Label(label=_("For other people"), xalign=0, css_classes=["heading"], margin_top=6))
        for prop, title, tooltip in [
            ("large-text", _("Large text"), _("What people choose who do not see well")),
            ("long-texts", _("Long translations"), _("In many languages texts are longer. It shows what is translated")),
            ("right-to-left", _("Right to left"), _("As in Arabic and Hebrew, where everything is the other way around")),
        ]:
            button = Gtk.CheckButton(label=title, tooltip_text=tooltip)
            self.bind_property(prop, button, "active", GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE)
            self.buttons[prop] = button
            box.append(button)

        self.set_popover(Gtk.Popover(child=box))
        for prop in ["screen", "large-text", "long-texts", "right-to-left"]:
            self.connect(f"notify::{prop}", lambda o, p: self.__update())
        self.__update()

    def __on_toggled(self, button, name):
        if button.get_active():
            self.screen = name

    @property
    def is_changed(self):
        return self.screen != OWN or self.large_text or self.long_texts or self.right_to_left

    def __update(self):
        self.buttons[self.screen].set_active(True)
        names = [get_screen_names()[self.screen]] if self.screen != OWN else []
        for prop in ["large-text", "long-texts", "right-to-left"]:
            if self.get_property(prop):
                names.append(self.buttons[prop].get_label())
        # Nobody should wonder why it looks like this. There is only room for one of them
        label = names[0] if names else _("Screen")
        self.set_label(f"{label} +{len(names) - 1}" if len(names) > 1 else label)
        self.set_tooltip_text(", ".join(names) if names else self.__tooltip)
        if names:
            self.add_css_class("changed")
        else:
            self.remove_css_class("changed")

    def reset(self):
        self.screen = OWN
        for prop in ["large-text", "long-texts", "right-to-left"]:
            self.set_property(prop, False)
