#
# What to do when there is no project open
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

import os

from gi.repository import Adw, GLib, GObject, Gtk, Pango

from aakaar import _, constants, utils
from aakaar.aakaar_starters import get_starters


def get_date_text(date):
    """Today, Yesterday or 12 December"""
    now = GLib.DateTime.new_now_local()
    date = date.to_local()
    for name, day in [(_("Today"), now), (_("Yesterday"), now.add_days(-1))]:
        if date.get_ymd() == day.get_ymd():
            return name
    # Translators: day and month, see the documentation of strftime()
    return date.format(_("%-d %B"))


@Gtk.Template(resource_path="/io/github/nityam_vasu/Aakaar/app/aakaar_start_page.ui")
class AakaarStartPage(Adw.Bin):
    __gtype_name__ = "AakaarStartPage"

    __gsignals__ = {
        "starter-selected": (GObject.SignalFlags.RUN_LAST, None, (str,)),
        "demo-selected": (GObject.SignalFlags.RUN_LAST, None, ()),
        "import-selected": (GObject.SignalFlags.RUN_LAST, None, ()),
        "convert-selected": (GObject.SignalFlags.RUN_LAST, None, ()),
        "project-selected": (GObject.SignalFlags.RUN_LAST, None, (str,)),
        # An AakaarLostWork to bring back or to delete
        "lost-work-selected": (GObject.SignalFlags.RUN_LAST, None, (object,)),
        "lost-work-removed": (GObject.SignalFlags.RUN_LAST, None, (object,)),
    }

    logo_bin = Gtk.Template.Child()
    version_bin = Gtk.Template.Child()
    lost_box = Gtk.Template.Child()
    lost = Gtk.Template.Child()
    starters = Gtk.Template.Child()
    recent_box = Gtk.Template.Child()
    recent = Gtk.Template.Child()

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        for starter in get_starters():
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_top=12, margin_bottom=12, width_request=132)
            box.append(Gtk.Image(icon_name=starter.icon_name, pixel_size=32, margin_bottom=6))
            box.append(Gtk.Label(label=starter.name, css_classes=["heading"]))
            box.append(
                Gtk.Label(
                    label=starter.description,
                    wrap=True,
                    justify=Gtk.Justification.CENTER,
                    max_width_chars=16,
                    css_classes=["caption", "dim-label"],
                )
            )
            button = Gtk.Button(child=box, css_classes=["card"])
            button.starter = starter
            button.update_property([Gtk.AccessibleProperty.LABEL], [f"{starter.name}, {starter.description}"])
            button.connect("clicked", lambda b: self.emit("starter-selected", b.starter.id))
            self.starters.append(button)

    def adopt(self, logo, version_label):
        """Take them from the classic page"""
        for widget, target in [(logo, self.logo_bin), (version_label, self.version_bin)]:
            widget.get_parent().remove(widget)
            target.set_child(widget)

    def set_lost_work(self, items):
        """Changes which were not saved when the application stopped"""
        self.lost.remove_all()

        for work in items:
            name = os.path.basename(work.filename or "").removesuffix(constants.PROJECT_EXTENSION) or _("Without a name")
            date = GLib.DateTime.new_from_unix_local(int(work.time))
            row = Adw.ActionRow(
                title=name, subtitle=f"{get_date_text(date)}, {date.format('%H:%M')}", use_markup=False,
                tooltip_text=work.filename or "",
            )
            row.work = work
            recover = Gtk.Button(label=_("Bring Back"), valign=Gtk.Align.CENTER)
            recover.connect("clicked", lambda button, work: self.emit("lost-work-selected", work), work)
            remove = Gtk.Button(
                icon_name="user-trash-symbolic", tooltip_text=_("Delete"), valign=Gtk.Align.CENTER, css_classes=["flat"]
            )
            remove.update_property([Gtk.AccessibleProperty.LABEL], [_("Delete {name}").format(name=name)])
            remove.connect("clicked", lambda button, work: self.emit("lost-work-removed", work), work)
            row.add_suffix(recover)
            row.add_suffix(remove)
            self.lost.append(row)

        self.lost_box.set_visible(bool(items))

    def set_recent(self, items):
        """List of (path, GLib.DateTime)"""
        self.recent.remove_all()

        for path, date in items:
            folder = Gtk.Label(
                label=utils.friendly_homedir(os.path.dirname(path)),
                xalign=0,
                ellipsize=Pango.EllipsizeMode.MIDDLE,
                css_classes=["caption", "dim-label"],
            )
            labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True, spacing=3)
            # The old one can still be next to a project which was switched
            name = os.path.basename(path).removesuffix(constants.PROJECT_EXTENSION)
            labels.append(Gtk.Label(label=name, xalign=0, ellipsize=Pango.EllipsizeMode.MIDDLE))
            labels.append(folder)
            box = Gtk.Box(spacing=12, margin_top=9, margin_bottom=9, margin_start=12, margin_end=12)
            box.append(labels)
            box.append(Gtk.Label(label=get_date_text(date), css_classes=["dim-label"]))
            row = Gtk.ListBoxRow(child=box, tooltip_text=path)
            row.path = path
            self.recent.append(row)

        self.recent_box.set_visible(bool(items))

    @Gtk.Template.Callback("on_import_button_clicked")
    def __on_import_button_clicked(self, button):
        self.emit("import-selected")

    @Gtk.Template.Callback("on_convert_button_clicked")
    def __on_convert_button_clicked(self, button):
        self.emit("convert-selected")

    @Gtk.Template.Callback("on_demo_button_clicked")
    def __on_demo_button_clicked(self, button):
        self.emit("demo-selected")

    @Gtk.Template.Callback("on_recent_row_activated")
    def __on_recent_row_activated(self, listbox, row):
        self.emit("project-selected", row.path)
