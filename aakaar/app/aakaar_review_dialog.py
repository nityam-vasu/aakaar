#
# Aakaar - See what somebody else changed before taking it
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

from gi.repository import Adw, GObject, Gtk

from aakaar import _

from .aakaar_changes_view import AakaarChangesView


class AakaarReviewDialog(Adw.Dialog):
    """The list of changes and how the screens look with and without them. Closing it decides nothing"""

    __gtype_name__ = "AakaarReviewDialog"

    __gsignals__ = {
        # True to keep the changes, False to reject them
        "decided": (GObject.SignalFlags.RUN_LAST, None, (bool,)),
    }

    def __init__(self, before, after, changes, note="", can_stop_asking=False, filename=None, **kwargs):
        """before, after, changes and filename are the ones of AakaarChangesView.show_changes()"""
        super().__init__(title=_("Review changes"), content_width=1040, content_height=640, **kwargs)
        self.view = AakaarChangesView()
        self.list = self.view.list

        self.reject_button = Gtk.Button(label=_("Reject changes"))
        self.reject_button.connect("clicked", lambda button: self.__decide(False))
        self.keep_button = Gtk.Button(label=_("Keep changes"), css_classes=["suggested-action"])
        self.keep_button.connect("clicked", lambda button: self.__decide(True))
        self.note = Gtk.Label(label=note, xalign=0, wrap=True, hexpand=True, css_classes=["dim-label", "caption"])
        self.always_button = Gtk.CheckButton(
            label=_("Keep without asking from now on"), visible=can_stop_asking,
            tooltip_text=_("“Connect your agent” in the main menu changes it again"),
        )
        footer = Gtk.Box(spacing=12, margin_top=12, margin_bottom=12, margin_start=12, margin_end=12)
        for widget in (self.note, self.always_button, self.reject_button, self.keep_button):
            footer.append(widget)

        view = Adw.ToolbarView(content=self.view, bottom_bar_style=Adw.ToolbarStyle.RAISED_BORDER)
        view.add_top_bar(Adw.HeaderBar())
        view.add_bottom_bar(footer)
        self.set_child(view)
        self.set_default_widget(self.keep_button)

        self.connect("closed", lambda dialog: self.view.close())
        self.view.show_changes(before, after, changes, filename)

    def __decide(self, keep):
        self.close()
        self.emit("decided", keep)
