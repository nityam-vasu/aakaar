#
# Aakaar - Several suggestions next to each other, to choose one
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

from gi.repository import Adw, GLib, GObject, Gtk

from aakaar import _
from aakaar.aakaar_picture import PictureError, prepare_pictures
from aakaar.aakaar_project import AakaarProject
from aakaar.aakaar_update import get_items

from .aakaar_changes_view import PicturesSide


class AakaarSuggestionsDialog(Adw.Dialog):
    """Closing it decides nothing"""

    __gtype_name__ = "AakaarSuggestionsDialog"

    __gsignals__ = {
        # The AakaarSuggestion, or None if the user wants none of them
        "decided": (GObject.SignalFlags.RUN_LAST, None, (object,)),
    }

    def __init__(self, project, suggestions, **kwargs):
        super().__init__(title=_("Choose a suggestion"), content_width=1080, content_height=680, **kwargs)
        self.suggestions = suggestions
        self.sides = []
        self.buttons = []
        self.__filename = project.filename
        self.__is_closed = False

        box = Gtk.Box(spacing=12, homogeneous=True, margin_start=12, margin_end=12, margin_bottom=12)
        for suggestion in suggestions:
            box.append(self.__create_column(suggestion))

        self.none_button = Gtk.Button(label=_("None of them"))
        self.none_button.connect("clicked", lambda button: self.__decide(None))
        note = Gtk.Label(
            label=_("The one you choose is one step, undo takes it back."), xalign=0, wrap=True, hexpand=True,
            css_classes=["dim-label", "caption"],
        )
        footer = Gtk.Box(spacing=12, margin_top=12, margin_bottom=12, margin_start=12, margin_end=12)
        footer.append(note)
        footer.append(self.none_button)

        view = Adw.ToolbarView(content=box, bottom_bar_style=Adw.ToolbarStyle.RAISED_BORDER)
        view.add_top_bar(Adw.HeaderBar())
        view.add_bottom_bar(footer)
        self.set_child(view)
        self.connect("closed", self.__on_closed)
        for i in range(len(suggestions)):
            # The dialog is there first, it takes a moment to load a project
            GLib.idle_add(self.__load, i)

    def __on_closed(self, dialog):
        self.__is_closed = True

    def __create_column(self, suggestion):
        side = PicturesSide(suggestion.title)
        self.sides.append(side)
        n = len(suggestion.get_changes())
        button = Gtk.Button(label=_("Choose"), css_classes=["suggested-action"], halign=Gtk.Align.CENTER)
        button.update_property([Gtk.AccessibleProperty.LABEL], [_("Choose {title}").format(title=suggestion.title)])
        button.connect("clicked", lambda button: self.__decide(suggestion))
        self.buttons.append(button)
        side.append(Gtk.Label(
            label=_("1 change") if n == 1 else _("{n} changes").format(n=n), css_classes=["dim-label", "caption"]
        ))
        side.append(button)
        return side

    def __decide(self, suggestion):
        self.close()
        self.emit("decided", suggestion)

    def __load(self, i):
        if self.__is_closed:
            return GLib.SOURCE_REMOVE

        side, suggestion = self.sides[i], self.suggestions[i]
        # Screens which are the same in all of them say nothing
        keys = {change.key for other in self.suggestions for change in other.get_changes()}
        try:
            project = AakaarProject(filename=self.__filename, contents=suggestion.after)
        except Exception as e:
            side.show_message(_("There is no picture of it") + f"\n{e}")
            self.buttons[i].set_sensitive(False)
            return GLib.SOURCE_REMOVE

        items = {key: item for key, item in get_items(project).items() if key[0] == "ui"}
        # Styles can be seen in every screen
        screens = [item for key, item in items.items() if key in keys] or list(items.values())[:1]
        draws = []
        for ui in screens:
            try:
                draws.append((ui.display_name, prepare_pictures(project, ui)))
            except PictureError:
                # Nothing in it yet
                pass

        def run():
            pictures, problem = [], ""
            for name, draw in draws:
                try:
                    pictures += [(name, data) for _object_id, _width, _height, data in draw()]
                except PictureError as e:
                    problem = f"\n{e}"
            GLib.idle_add(on_done, pictures, problem)

        def on_done(pictures, problem):
            if self.__is_closed:
                return GLib.SOURCE_REMOVE
            if pictures:
                side.show_pictures(pictures)
            else:
                side.show_message(_("There is no picture of it") + problem)
            return GLib.SOURCE_REMOVE

        threading.Thread(target=run, daemon=True).start()
        return GLib.SOURCE_REMOVE
