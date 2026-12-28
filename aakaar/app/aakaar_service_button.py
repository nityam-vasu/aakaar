#
# Aakaar - Changing between the models which were set up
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
from gi.repository import Gtk, GObject, Pango

from aakaar import _
from aakaar import aakaar_assistant as assistant

from .aakaar_agent_common import get_effort_choices, get_effort_name, get_service_name


class AakaarServiceButton(Gtk.MenuButton):
    """Says which model does the next request and how much it thinks, and lets the user change both"""

    __gtype_name__ = "AakaarServiceButton"

    __gsignals__ = {
        "changed": (GObject.SignalFlags.RUN_LAST, None, ()),
    }

    def __init__(self, **kwargs):
        super().__init__(css_classes=["flat", "service-button"], valign=Gtk.Align.CENTER,
                         tooltip_text=_("Change the model or how much it thinks"), **kwargs)
        self.label = Gtk.Label(ellipsize=Pango.EllipsizeMode.MIDDLE, max_width_chars=22)
        box = Gtk.Box(spacing=4)
        box.append(self.label)
        box.append(Gtk.Image(icon_name="pan-down-symbolic"))
        self.set_child(box)

        self.services = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.efforts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.effort_title = self.__create_title(_("Thinking"), margin_top=8)
        more = Gtk.Button(label=_("Set up another…"), css_classes=["flat"], margin_top=6)
        more.connect("clicked", self.__on_more_clicked)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, width_request=220,
                          margin_top=6, margin_bottom=6, margin_start=6, margin_end=6)
        for widget in [self.__create_title(_("Model")), self.services, self.effort_title, self.efforts, more]:
            content.append(widget)
        self.set_popover(Gtk.Popover(child=Gtk.ScrolledWindow(
            child=content, hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True, max_content_height=480,
        )))
        self.get_popover().connect("show", lambda popover: self.__update_choices())
        self.update()

    def __create_title(self, text, **kwargs):
        return Gtk.Label(label=text, xalign=0, css_classes=["heading"], **kwargs)

    def update(self):
        service = assistant.load_settings()
        # What is before it says who made it
        text = service["model"].rsplit("/", 1)[-1]
        if service["effort"]:
            text += f" · {get_effort_name(service['effort'])}"
        self.label.set_label(text)
        self.set_visible(bool(service["model"]))

    def __show_choices(self, box, choices, on_chosen):
        """choices are title, subtitle, value, and if it is the chosen one"""
        while child := box.get_first_child():
            box.remove(child)
        # A single one could be turned off without it
        box.group = Gtk.CheckButton()
        for title, subtitle, value, is_active in choices:
            label = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            for text, css_classes in [(title, []), (subtitle, ["caption", "dim-label"])]:
                if text:
                    label.append(Gtk.Label(label=text, xalign=0, ellipsize=Pango.EllipsizeMode.MIDDLE, max_width_chars=34,
                                           css_classes=css_classes))
            check = Gtk.CheckButton(child=label, active=is_active, group=box.group)
            check.connect("toggled", self.__on_toggled, value, on_chosen)
            box.append(check)

    def __update_choices(self):
        used = assistant.load_settings()
        self.__show_choices(self.services, [
            (service["model"], get_service_name(service), (service["url"], service["model"]), service == used)
            for service in assistant.list_services()
        ], lambda value: assistant.use_service(*value))
        efforts = get_effort_choices(used["efforts"])
        self.__show_choices(self.efforts, [
            (get_effort_name(effort), "", effort, effort == used["effort"]) for effort in efforts
        ], assistant.set_effort)
        self.effort_title.set_visible(bool(efforts))

    def __on_toggled(self, check, value, on_chosen):
        if not check.get_active():
            return
        on_chosen(value)
        # Other models think in other ways
        if check.get_parent() is self.services:
            self.__update_choices()
        self.update()
        self.emit("changed")

    def __on_more_clicked(self, button):
        self.popdown()
        self.activate_action("win.agent_connection", None)
