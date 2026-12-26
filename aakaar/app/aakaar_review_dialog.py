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

import base64
import threading

from gi.repository import Adw, Gdk, GLib, GObject, Gtk

from aakaar import _
from aakaar.aakaar_picture import PictureError, prepare_pictures
from aakaar.aakaar_update import get_items

# Nobody reads more than this, they look at the pictures
MAX_LINES = 200

ICONS = {
    "added": "list-add-symbolic", "removed": "list-remove-symbolic",
    "moved": "object-flip-vertical-symbolic", "changed": "document-edit-symbolic",
}


class _Side(Gtk.Box):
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


class AakaarReviewDialog(Adw.Dialog):
    """The list of changes and how the screens look with and without them. Closing it decides nothing"""

    __gtype_name__ = "AakaarReviewDialog"

    __gsignals__ = {
        # True to keep the changes, False to reject them
        "decided": (GObject.SignalFlags.RUN_LAST, None, (bool,)),
    }

    def __init__(self, before, after, changes, note="", can_stop_asking=False, **kwargs):
        """before and after are projects, changes what get_changes() found between them"""
        super().__init__(title=_("Review changes"), content_width=1040, content_height=640, **kwargs)
        self.__projects = {"before": before, "after": after}
        # What get_pictures() returned or why it could not, by side and file
        self.__pictures = {}
        self.__key = None
        self.__is_closed = False

        self.list = Gtk.ListBox(css_classes=["navigation-sidebar"])
        self.list.update_property([Gtk.AccessibleProperty.LABEL], [_("Changes")])
        for change in changes[:MAX_LINES]:
            self.list.append(self.__create_row(change))
        self.list.set_header_func(self.__header_func)
        lines = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        lines.append(self.list)
        if len(changes) > MAX_LINES:
            text = _("and {n} more").format(n=len(changes) - MAX_LINES)
            lines.append(Gtk.Label(label=text, css_classes=["dim-label"], margin_bottom=12))

        self.sides = {"before": _Side(_("Before")), "after": _Side(_("After"))}
        sides = Gtk.Box(spacing=12, homogeneous=True, margin_start=12, margin_end=12, margin_bottom=12, margin_top=6)
        for side in self.sides.values():
            sides.append(side)

        body = Gtk.Box()
        body.append(Gtk.ScrolledWindow(child=lines, width_request=340, hscrollbar_policy=Gtk.PolicyType.NEVER))
        body.append(Gtk.Separator())
        body.append(sides)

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

        view = Adw.ToolbarView(content=body, bottom_bar_style=Adw.ToolbarStyle.RAISED_BORDER)
        view.add_top_bar(Adw.HeaderBar())
        view.add_bottom_bar(footer)
        self.set_child(view)
        self.set_default_widget(self.keep_button)

        self.connect("closed", self.__on_closed)
        self.list.connect("row-selected", self.__on_row_selected)
        self.list.select_row(self.list.get_row_at_index(0))

    def __create_row(self, change):
        box = Gtk.Box(spacing=9, margin_top=3, margin_bottom=3)
        box.append(Gtk.Image(icon_name=ICONS[change.kind], valign=Gtk.Align.START, css_classes=[f"review-{change.kind}"]))
        box.append(Gtk.Label(label=change.text, xalign=0, wrap=True, wrap_mode=2, hexpand=True))
        row = Gtk.ListBoxRow(child=box)
        row.change = change
        return row

    def __header_func(self, row, before):
        if before is None or before.change.key != row.change.key:
            row.set_header(Gtk.Label(
                label=row.change.file_title, xalign=0, ellipsize=3, css_classes=["heading"], margin_top=12, margin_bottom=3,
                margin_start=12, margin_end=12,
            ))
        else:
            row.set_header(None)

    def __on_closed(self, dialog):
        self.__is_closed = True

    def __decide(self, keep):
        self.close()
        self.emit("decided", keep)

    # Pictures

    def __on_row_selected(self, listbox, row):
        if row is None:
            return

        key = row.change.key
        if key[0] != "ui":
            # Styles and pictures can be seen in a screen
            screens = [name for name in get_items(self.__projects["before"]) if name[0] == "ui"]
            others = get_items(self.__projects["after"])
            key = self.__key or next((name for name in screens if name in others), None)
        if key == self.__key and key is not None:
            return

        self.__key = key
        for name in self.sides:
            self.__load(name, key)
        self.__update()

    def __load(self, name, key):
        if (name, key) in self.__pictures:
            return

        ui = get_items(self.__projects[name]).get(key)
        if ui is None:
            text = _("This screen is new") if name == "before" else _("This screen was removed")
            self.__pictures[name, key] = _("There is no screen to show") if key is None else text
            return

        titles = {obj.object_id: obj.name or str(i) for i, obj in enumerate(ui.get_item(i) for i in range(ui.get_n_items()))}
        self.__pictures[name, key] = None
        try:
            draw = prepare_pictures(self.__projects[name], ui)
        except PictureError:
            self.__pictures[name, key] = _("There is nothing in this screen")
            return

        def run():
            try:
                result = [(titles[object_id], data) for object_id, _width, _height, data in draw()]
            except PictureError as e:
                result = _("There is no picture of it") + f"\n{e}"
            GLib.idle_add(on_done, result)

        def on_done(result):
            if not self.__is_closed:
                self.__pictures[name, key] = result
                self.__update()
            return GLib.SOURCE_REMOVE

        threading.Thread(target=run, daemon=True).start()

    def __update(self):
        found = {name: self.__pictures[name, self.__key] for name in self.sides}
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
