#
# Aakaar - Save a picture of a screen, or copy it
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
import os
import re
import threading

from gi.repository import Adw, Gdk, Gio, GLib, Gtk

from aakaar import _
from aakaar.aakaar_picture import PictureError, prepare_pictures
from aakaar.aakaar_plain_names import get_object_name, get_object_text


class AakaarExportPictureDialog(Adw.Dialog):
    """How the windows of a screen look, to show it to somebody"""

    __gtype_name__ = "AakaarExportPictureDialog"

    def __init__(self, ui, **kwargs):
        super().__init__(title=_("Save as picture"), content_width=640, content_height=560, **kwargs)
        self.ui = ui
        # The pictures of every window in light and dark colors, once they were asked for
        self.pictures = {}
        self.texture = None
        self.__closed = False

        self.schemes = Adw.ToggleGroup(halign=Gtk.Align.CENTER)
        for name, label in [("light", _("Light")), ("dark", _("Dark"))]:
            self.schemes.add(Adw.Toggle(name=name, label=label))
        self.schemes.update_property([Gtk.AccessibleProperty.LABEL], [_("Colors")])
        self.schemes.set_active_name("dark" if Adw.StyleManager.get_default().get_dark() else "light")
        self.schemes.connect("notify::active-name", lambda o, p: self.__load())
        self.windows = Gtk.DropDown(halign=Gtk.Align.CENTER, visible=False, tooltip_text=_("Window"))
        self.windows.connect("notify::selected", lambda o, p: self.__show())

        self.stack = Gtk.Stack(vexpand=True)
        waiting = Adw.StatusPage()
        waiting.set_paintable(Adw.SpinnerPaintable(widget=waiting))
        self.stack.add_named(waiting, "waiting")
        self.problem = Adw.StatusPage(icon_name="image-missing-symbolic", title=_("There is no picture"))
        self.stack.add_named(self.problem, "problem")
        self.picture = Gtk.Picture(can_shrink=True, content_fit=Gtk.ContentFit.SCALE_DOWN)
        self.stack.add_named(self.picture, "picture")

        self.copy_button = Gtk.Button(label=_("Copy"), tooltip_text=_("To paste it in a message or a document"))
        self.copy_button.connect("clicked", self.__on_copy_clicked)
        self.save_button = Gtk.Button(label=_("Save…"), css_classes=["suggested-action"])
        self.save_button.connect("clicked", self.__on_save_clicked)
        choices = Gtk.Box(spacing=12, halign=Gtk.Align.CENTER)
        choices.append(self.schemes)
        choices.append(self.windows)
        buttons = Gtk.Box(spacing=12, halign=Gtk.Align.END)
        buttons.append(self.copy_button)
        buttons.append(self.save_button)

        box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=6, margin_bottom=18, margin_start=18, margin_end=18
        )
        for widget in [choices, self.stack, buttons]:
            box.append(widget)
        self.toasts = Adw.ToastOverlay(child=box)
        view = Adw.ToolbarView(content=self.toasts)
        view.add_top_bar(Adw.HeaderBar())
        self.set_child(view)
        self.connect("closed", self.__on_closed)
        self.__load()

    def __on_closed(self, dialog):
        self.__closed = True

    @property
    def scheme(self):
        return self.schemes.get_active_name()

    def __load(self):
        """Drawing takes a moment, the window stays usable"""
        scheme = self.scheme
        if scheme in self.pictures:
            self.__show()
            return

        self.__set_texture(None, "waiting")
        try:
            draw = prepare_pictures(self.ui.project, self.ui, scheme=scheme)
        except PictureError as e:
            self.__show_problem(str(e))
            return

        def run():
            try:
                GLib.idle_add(self.__on_drawn, scheme, draw(), None)
            except PictureError as e:
                GLib.idle_add(self.__on_drawn, scheme, [], str(e))

        threading.Thread(target=run, daemon=True).start()

    def __on_drawn(self, scheme, pictures, problem):
        if self.__closed:
            return GLib.SOURCE_REMOVE
        if problem or not pictures:
            if scheme == self.scheme:
                self.__show_problem(problem or _("The screen is empty"))
            return GLib.SOURCE_REMOVE

        self.pictures[scheme] = pictures
        if scheme == self.scheme:
            names = [self.__get_name(object_id) for object_id, *_rest in pictures]
            selected = self.windows.get_selected()
            self.windows.set_model(Gtk.StringList.new(names))
            self.windows.set_selected(selected if selected < len(names) else 0)
            self.windows.set_visible(len(names) > 1)
            self.__show()
        return GLib.SOURCE_REMOVE

    def __get_name(self, object_id):
        obj = self.ui.project.get_object_by_id(self.ui.ui_id, object_id)
        if obj is None:
            return str(object_id)
        return get_object_text(obj).strip("“”") or get_object_name(obj)

    def __set_texture(self, texture, page):
        self.texture = texture
        self.picture.set_paintable(texture)
        self.stack.set_visible_child_name(page)
        for button in [self.copy_button, self.save_button]:
            button.set_sensitive(texture is not None)

    def __show_problem(self, text):
        self.problem.set_description(text)
        self.__set_texture(None, "problem")

    def __show(self):
        pictures = self.pictures.get(self.scheme, [])
        if not pictures:
            return
        object_id, _width, _height, png = pictures[min(self.windows.get_selected(), len(pictures) - 1)]
        self.png = base64.b64decode(png)
        self.__set_texture(Gdk.Texture.new_from_bytes(GLib.Bytes.new(self.png)), "picture")
        self.picture.set_alternative_text(_("Picture of {name}").format(name=self.__get_name(object_id)))

    def __on_copy_clicked(self, button):
        self.get_clipboard().set(self.texture)
        self.toasts.add_toast(Adw.Toast(title=_("Copied")))

    def get_file_name(self):
        name = os.path.splitext(os.path.basename(self.ui.filename or ""))[0] or _("Screen")
        if len(self.pictures[self.scheme]) > 1:
            name = f"{name}-{self.windows.get_selected_item().get_string()}"
        name = re.sub(r"[/\s]+", "-", name)
        return f"{name}-dark.png" if self.scheme == "dark" else f"{name}.png"

    def __on_save_clicked(self, button):
        filters = Gio.ListStore()
        filters.append(Gtk.FileFilter(name=_("Pictures"), suffixes=["png"]))
        dialog = Gtk.FileDialog(title=_("Save as picture"), initial_name=self.get_file_name(), filters=filters, modal=True)
        dialog.save(self.get_root(), None, self.__on_save_done)

    def __on_save_done(self, dialog, result):
        try:
            file = dialog.save_finish(result)
        except GLib.Error:
            # They changed their mind
            return
        self.save(file)

    def save(self, file):
        try:
            file.replace_contents(self.png, None, False, Gio.FileCreateFlags.NONE, None)
        except GLib.Error as e:
            text = _("It could not be saved: {error}").format(error=e.message)
            self.toasts.add_toast(Adw.Toast(title=text, use_markup=False))
            return False
        self.toasts.add_toast(Adw.Toast(title=_("Saved")))
        return True
