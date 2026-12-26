#
# Aakaar - What makes a screen hard to use, and how to change it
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

import threading

from gi.repository import Adw, GLib, Gtk

from aakaar import _
from aakaar.aakaar_checks import find_problems
from aakaar.aakaar_picture import PictureError, prepare_measurements

ICONS = {
    "name": "preferences-desktop-accessibility-symbolic", "picture": "image-x-generic-symbolic",
    "contrast": "weather-clear-night-symbolic", "size": "zoom-in-symbolic",
}


class AakaarChecksDialog(Adw.Dialog):
    """Draws the screen in light and dark colors, this takes a moment"""

    __gtype_name__ = "AakaarChecksDialog"

    def __init__(self, ui, **kwargs):
        super().__init__(title=_("Check this screen"), content_width=620, content_height=560, **kwargs)
        self.ui = ui
        self.problems = None
        self.rows = []
        self.__closed = False

        self.stack = Gtk.Stack()
        waiting = Adw.StatusPage(title=_("Looking at the screen…"))
        waiting.set_paintable(Adw.SpinnerPaintable(widget=waiting))
        self.stack.add_named(waiting, "waiting")
        self.stack.add_named(Adw.StatusPage(
            icon_name="emblem-ok-symbolic", title=_("Nothing found"),
            description=_("Everything has a name, can be read and is large enough. People can still find more than this."),
        ), "nothing")
        self.list = Gtk.ListBox(
            selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"], valign=Gtk.Align.START,
            margin_top=12, margin_bottom=24, margin_start=12, margin_end=12
        )
        self.list.update_property([Gtk.AccessibleProperty.LABEL], [_("What was found")])
        self.stack.add_named(Gtk.ScrolledWindow(child=self.list, hscrollbar_policy=Gtk.PolicyType.NEVER), "list")

        view = Adw.ToolbarView(content=self.stack)
        view.add_top_bar(Adw.HeaderBar())
        self.set_child(view)
        self.connect("closed", self.__on_closed)
        self.__start()

    def __on_closed(self, dialog):
        self.__closed = True

    def __start(self):
        measurements = []
        for scheme in ["light", "dark"]:
            try:
                measurements.append((scheme, prepare_measurements(self.ui.project, self.ui, scheme)))
            except PictureError:
                # Without a window there are still names
                pass

        def measure():
            results = {}

            def draw(scheme, function):
                try:
                    results[scheme] = function()
                except PictureError:
                    pass

            threads = [threading.Thread(target=draw, args=item) for item in measurements]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            GLib.idle_add(self.__show, [(scheme, results[scheme]) for scheme, _f in measurements if scheme in results])

        threading.Thread(target=measure, daemon=True).start()

    def __show(self, drawings):
        if self.__closed:
            return GLib.SOURCE_REMOVE
        self.problems = find_problems(self.ui, drawings)
        for problem in self.problems:
            row = self.__create_row(problem)
            self.rows.append(row)
            self.list.append(row)
        self.stack.set_visible_child_name("list" if self.problems else "nothing")
        return GLib.SOURCE_REMOVE

    def __create_row(self, problem):
        row = Adw.ActionRow(title=problem.title, subtitle=problem.detail, use_markup=False)
        row.add_prefix(Gtk.Image(icon_name=ICONS[problem.kind]))
        if problem.fix:
            row.fix_button = Gtk.Button(label=problem.fix_title, valign=Gtk.Align.CENTER)
            row.fix_button.connect("clicked", self.__on_fix_clicked, row, problem)
            row.add_suffix(row.fix_button)
        row.show_button = Gtk.Button(
            icon_name="go-next-symbolic", tooltip_text=_("Go to it"), valign=Gtk.Align.CENTER, css_classes=["flat"]
        )
        row.show_button.connect("clicked", self.__on_show_clicked, problem)
        row.add_suffix(row.show_button)
        row.set_activatable_widget(row.show_button)
        return row

    def __on_fix_clicked(self, button, row, problem):
        problem.fix()
        button.set_label(_("Done"))
        button.set_sensitive(False)
        row.set_subtitle(_("Undo takes it back"))

    def __on_show_clicked(self, button, problem):
        self.ui.project.set_selection([problem.object])
        self.close()
