#
# Aakaar - The list of changes between two versions, and how the screens look in both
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

import base64
import threading

from gi.repository import Adw, Gdk, GLib, Gtk

from aakaar import _
from aakaar.aakaar_picture import PictureError, prepare_pictures
from aakaar.aakaar_update import get_items

# Nobody reads more than this, they look at the pictures
MAX_LINES = 200

ICONS = {
    "added": "list-add-symbolic", "removed": "list-remove-symbolic",
    "moved": "object-flip-vertical-symbolic", "changed": "document-edit-symbolic",
}


class PicturesSide(Gtk.Box):
    """The windows of a screen in one of the versions"""

    def __init__(self, title):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6, hexpand=True)
        self.append(Gtk.Label(label=title, css_classes=["heading"]))
        self.pictures = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, valign=Gtk.Align.CENTER, vexpand=True)
        self.message = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER, css_classes=["dim-label"], margin_start=12,
                                 margin_end=12)
        self.stack = Gtk.Stack(vexpand=True, css_classes=["review-side"], overflow=Gtk.Overflow.HIDDEN)
        self.stack.add_named(Adw.Spinner(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER, width_request=32), "waiting")
        self.stack.add_named(self.message, "message")
        self.stack.add_named(
            Gtk.ScrolledWindow(child=self.pictures, hscrollbar_policy=Gtk.PolicyType.NEVER), "pictures"
        )
        self.append(self.stack)
        self.title = title

    def show_message(self, text):
        self.message.set_label(text)
        self.stack.set_visible_child_name("message")

    def show_pictures(self, pictures):
        while child := self.pictures.get_first_child():
            self.pictures.remove(child)
        for name, data in pictures:
            texture = Gdk.Texture.new_from_bytes(GLib.Bytes.new(base64.b64decode(data)))
            picture = Gtk.Picture(
                paintable=texture, content_fit=Gtk.ContentFit.SCALE_DOWN, can_shrink=True,
                alternative_text=f"{self.title}, {name}",
            )
            self.pictures.append(picture)
        self.stack.set_visible_child_name("pictures")


class AakaarChangesView(Gtk.Box):
    """The changes on the left, before and after on the right"""

    __gtype_name__ = "AakaarChangesView"

    def __init__(self, create_end=None, **kwargs):
        """create_end makes the widget at the end of the line of a change"""
        super().__init__(**kwargs)
        self.__create_end = create_end
        # They are only loaded for the pictures
        self.__projects = {}
        # What get_pictures() returned or why it could not, by side and file
        self.__pictures = {}
        self.__key = None
        self.__is_closed = False

        self.list = Gtk.ListBox(css_classes=["navigation-sidebar"])
        self.list.update_property([Gtk.AccessibleProperty.LABEL], [_("Changes")])
        self.list.set_header_func(self.__header_func)
        self.more = Gtk.Label(css_classes=["dim-label"], margin_bottom=12, visible=False)
        lines = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        lines.append(self.list)
        lines.append(self.more)

        self.sides = {"before": PicturesSide(_("Before")), "after": PicturesSide(_("After"))}
        sides = Gtk.Box(spacing=12, homogeneous=True, margin_start=12, margin_end=12, margin_bottom=12, margin_top=6)
        for side in self.sides.values():
            sides.append(side)

        # There can be something above the list
        self.column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, width_request=340)
        self.column.append(Gtk.ScrolledWindow(child=lines, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER))
        self.append(self.column)
        self.append(Gtk.Separator())
        self.append(sides)
        self.list.connect("row-selected", self.__on_row_selected)

    def show_changes(self, before, after, changes):
        """before and after are projects, or functions which return them. changes is what is different in them"""
        self.__projects = {"before": before, "after": after}
        self.__pictures = {}
        self.__key = None

        self.list.remove_all()
        for change in changes[:MAX_LINES]:
            self.list.append(self.__create_row(change))
        self.more.set_visible(len(changes) > MAX_LINES)
        self.more.set_label(_("and {n} more").format(n=len(changes) - MAX_LINES))
        self.list.select_row(self.list.get_row_at_index(0))

    def get_rows(self):
        return [row for row in self.list if isinstance(row, Gtk.ListBoxRow)]

    def close(self):
        """Nobody waits for the pictures anymore"""
        self.__is_closed = True

    def __get_project(self, projects, name):
        if callable(projects[name]):
            projects[name] = projects[name]()
        return projects[name]

    def __create_row(self, change):
        box = Gtk.Box(spacing=9, margin_top=3, margin_bottom=3)
        box.append(Gtk.Image(icon_name=ICONS[change.kind], valign=Gtk.Align.START, css_classes=[f"review-{change.kind}"]))
        box.append(Gtk.Label(label=change.text, xalign=0, wrap=True, wrap_mode=2, hexpand=True))
        row = Gtk.ListBoxRow(child=box)
        row.change = change
        row.end = self.__create_end(change) if self.__create_end else None
        if row.end:
            box.append(row.end)
        return row

    def __header_func(self, row, before):
        if before is None or before.change.key != row.change.key:
            row.set_header(Gtk.Label(
                label=row.change.file_title, xalign=0, ellipsize=3, css_classes=["heading"], margin_top=12, margin_bottom=3,
                margin_start=12, margin_end=12,
            ))
        else:
            row.set_header(None)

    # Pictures

    def __on_row_selected(self, listbox, row):
        if row is None:
            return

        key = row.change.key
        if key[0] != "ui":
            # Styles and pictures can be seen in a screen
            screens = [name for name in get_items(self.__get_project(self.__projects, "before")) if name[0] == "ui"]
            others = get_items(self.__get_project(self.__projects, "after"))
            key = self.__key or next((name for name in screens if name in others), None)
        if key == self.__key and key is not None:
            return

        self.__key = key
        for side in self.sides.values():
            side.stack.set_visible_child_name("waiting")
        # The list is there first, it takes a moment to load a project
        GLib.idle_add(self.__load_both, self.__projects, key)

    def __load_both(self, projects, key):
        pictures = self.__pictures
        if not self.__is_closed and projects is self.__projects and key == self.__key:
            # Something else can be selected while a project is loaded
            missing = [name for name in self.sides if (name, key) not in pictures]
            pictures.update({(name, key): None for name in missing})
            for name in missing:
                self.__load(projects, pictures, name, key)
            self.__update()
        return GLib.SOURCE_REMOVE

    def __load(self, projects, pictures, name, key):
        project = self.__get_project(projects, name)
        ui = get_items(project).get(key)
        if ui is None:
            text = _("This screen is new") if name == "before" else _("This screen was removed")
            pictures[name, key] = _("There is no screen to show") if key is None else text
            return

        titles = {obj.object_id: obj.name or str(i) for i, obj in enumerate(ui.get_item(i) for i in range(ui.get_n_items()))}
        try:
            draw = prepare_pictures(project, ui)
        except PictureError:
            pictures[name, key] = _("There is nothing in this screen")
            return

        def run():
            try:
                result = [(titles[object_id], data) for object_id, _width, _height, data in draw()]
            except PictureError as e:
                result = _("There is no picture of it") + f"\n{e}"
            GLib.idle_add(on_done, result)

        def on_done(result):
            # Another version can be shown by now
            if not self.__is_closed and pictures is self.__pictures:
                pictures[name, key] = result
                self.__update()
            return GLib.SOURCE_REMOVE

        threading.Thread(target=run, daemon=True).start()

    def __update(self):
        found = {name: self.__pictures.get((name, self.__key)) for name in self.sides}
        same = []
        if all(isinstance(result, list) for result in found.values()):
            same = [picture for picture in found["before"] if picture in found["after"]]
            if len(same) == len(found["before"]) == len(found["after"]):
                # Not something that can be seen
                same = []

        for name, side in self.sides.items():
            result = found[name]
            if result is None or None in found.values() and isinstance(result, list):
                # Both at the same time, it is about the difference
                side.stack.set_visible_child_name("waiting")
            elif isinstance(result, str):
                side.show_message(result)
            else:
                pictures = [picture for picture in result if picture not in same]
                if pictures:
                    side.show_pictures(pictures)
                else:
                    side.show_message(_("This window is new") if name == "before" else _("This window was removed"))
