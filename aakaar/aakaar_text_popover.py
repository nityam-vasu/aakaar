#
# Aakaar - Change a text where it is on the canvas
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

from gi.repository import Gdk, GLib, Gtk

from .aakaar_form import name_controls
from .aakaar_plain_names import get_property_name
from aakaar import _

# There has to be room to write
MIN_WIDTH = 160


class AakaarTextPopover(Gtk.Popover):
    """Over the text of an element. It changes while typing, Escape brings the old one back"""

    __gtype_name__ = "AakaarTextPopover"

    def __init__(self, prop, widget, area):
        super().__init__(has_arrow=False, position=Gtk.PositionType.BOTTOM, css_classes=["aakaar-text-popover"])
        self.prop = prop
        self.__old = prop.value
        self.__had_value = prop.has_value()

        width = max(area.width, MIN_WIDTH)
        text = prop.value or ""
        if "\n" in text:
            self.editor = Gtk.TextView(
                wrap_mode=Gtk.WrapMode.WORD_CHAR, accepts_tab=False, top_margin=6, bottom_margin=6, left_margin=6,
                right_margin=6, width_request=width, height_request=max(area.height, 60)
            )
            self.__buffer = self.editor.props.buffer
        else:
            self.editor = Gtk.Entry(width_request=width)
            self.editor.connect("activate", lambda entry: self.popdown())
            self.__buffer = self.editor.props.buffer
        name_controls(self.editor, get_property_name(prop.property_id))
        self.__buffer.props.text = text
        self.__buffer.connect("notify::text", self.__on_text_notify)
        self.set_child(self.editor)

        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.__on_key_pressed)
        self.add_controller(keys)

        self.set_parent(widget)
        self.set_pointing_to(area)
        # Not below the text but over it
        self.set_offset(0, -area.height)
        # Once everybody else is told about it
        self.connect("closed", lambda popover: GLib.idle_add(self.__remove))

    def __remove(self):
        if self.get_parent():
            self.unparent()
        return False

    def edit(self):
        self.popup()
        self.editor.grab_focus()
        if isinstance(self.editor, Gtk.Entry):
            self.editor.select_region(0, -1)
        else:
            self.__buffer.select_range(self.__buffer.get_start_iter(), self.__buffer.get_end_iter())

    def __on_text_notify(self, buffer, pspec):
        text = buffer.props.text
        if text != (self.prop.value or ""):
            self.prop.value = text
            if self.prop.info.translatable and not self.__had_value and not self.prop.translatable:
                self.prop.translatable = True

    def __on_key_pressed(self, controller, keyval, keycode, state):
        if keyval != Gdk.KEY_Escape:
            return Gdk.EVENT_PROPAGATE
        if (self.prop.value or None) != (self.__old or None):
            if self.__had_value:
                self.prop.value = self.__old
            else:
                self.prop.reset()
        self.popdown()
        return Gdk.EVENT_STOP


def edit_text(prop, widget, area):
    """area is where the text is in widget"""
    popover = AakaarTextPopover(prop, widget, area)
    popover.update_property([Gtk.AccessibleProperty.LABEL], [_("Change the text")])
    popover.edit()
    return popover
