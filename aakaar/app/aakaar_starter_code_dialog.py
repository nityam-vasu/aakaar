#
# Aakaar - The Python code to start an application from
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

from gi.repository import Adw, Gtk

from aakaar import _
from aakaar.control import AakaarSourceView

from .aakaar_agent_dialog import CopyButton


class AakaarStarterCodeDialog(Adw.Dialog):
    __gtype_name__ = "AakaarStarterCodeDialog"

    def __init__(self, code, **kwargs):
        super().__init__(title=_("Python code for your app"), content_width=760, content_height=620, **kwargs)

        self.view = AakaarSourceView(
            lang="python3", editable=False, monospace=True, left_margin=12, right_margin=12, top_margin=12, bottom_margin=12
        )
        self.view.update_property([Gtk.AccessibleProperty.LABEL], [_("Python code")])
        self.view.text = code

        hint = Gtk.Label(
            label=_("Save it as main.py next to the .ui file and run it with python3 main.py. Links work, what your own "
                    "functions do is up to you."),
            xalign=0, wrap=True, hexpand=True, css_classes=["dim-label", "caption"],
        )
        self.copy_button = CopyButton(_("Copy code"), css_classes=["suggested-action"])
        self.copy_button.connect("clicked", self.__on_copy_clicked)
        footer = Gtk.Box(spacing=12, margin_top=12, margin_bottom=12, margin_start=12, margin_end=12)
        footer.append(hint)
        footer.append(self.copy_button)

        view = Adw.ToolbarView(
            content=Gtk.ScrolledWindow(child=self.view, vexpand=True), bottom_bar_style=Adw.ToolbarStyle.RAISED_BORDER,
            top_bar_style=Adw.ToolbarStyle.RAISED_BORDER,
        )
        view.add_top_bar(Adw.HeaderBar())
        view.add_bottom_bar(footer)
        self.set_child(view)
        self.set_focus(self.copy_button)

    def __on_copy_clicked(self, button):
        self.get_clipboard().set(self.view.text)
        button.show_copied()
