#
# Links between elements: running them, and a picture to draw them on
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

import base64
import io

from gi.repository import GLib, GObject, Gtk

from merengue import getLogger

logger = getLogger(__name__)

# Time for new windows to get their size, and how many times to wait for it
PICTURE_DELAY = 50
PICTURE_TRIES = 40


class MrgLinks:
    def __init__(self, app):
        self.app = app
        self.running = False
        self.__handlers = []
        self.__picture_source = 0

    def __get_window(self, object_id):
        """Window with the object, which can be one made only to show it"""
        controller = self.app.get_controller(self.app.ui_id, object_id)
        obj = controller.object if controller else None

        if not isinstance(obj, Gtk.Widget):
            return None

        toplevel = obj.get_root() if Gtk.MAJOR_VERSION == 4 else obj.get_toplevel()
        return toplevel if isinstance(toplevel, Gtk.Window) else None

    def __get_object(self, object_id):
        controller = self.app.get_controller(self.app.ui_id, object_id)
        return controller.object if controller else None

    def __is_toplevel(self, object_id):
        controller = self.app.get_controller(self.app.ui_id, object_id)
        return controller is not None and controller.toplevel

    # Running

    def stop(self):
        """What was shown or hidden stays that way until the UI is updated"""
        for obj, handler in self.__handlers:
            obj.disconnect(handler)
        self.__handlers = []
        self.running = False

    def run(self, ui_id, links, hidden):
        if ui_id != self.app.ui_id:
            return

        self.stop()
        self.running = True

        for object_id in hidden:
            self.__set_visible(object_id, False)

        for link in links:
            source = self.__get_object(link["source"])
            if source is None:
                continue

            try:
                self.__handlers.append((source, source.connect(link["signal"], self.__on_trigger, link)))
            except TypeError as e:
                logger.warning(f"Can not run link: {e}")

    def __set_visible(self, object_id, visible):
        if self.__is_toplevel(object_id):
            window = self.__get_window(object_id)
            if window:
                window.set_visible(visible)
                if visible:
                    window.present()
            return

        obj = self.__get_object(object_id)
        if isinstance(obj, Gtk.Widget):
            obj.set_visible(visible)

    def __on_trigger(self, source, *args):
        link = args[-1]
        target_id, action = link["target"], link["action"]
        target = self.__get_object(target_id)

        if not isinstance(target, Gtk.Widget):
            return

        if action in ["show", "open"]:
            self.__set_visible(target_id, True)
        elif action in ["hide", "close"]:
            self.__set_visible(target_id, False)
        elif action == "toggle":
            self.__set_visible(target_id, not target.get_visible())
        elif action == "page":
            self.__go_to_page(target)
        else:
            logger.warning(f"Unknown action {action}")

    def __go_to_page(self, page):
        page.set_visible(True)

        parent = page.get_parent()
        # A notebook has its pages in a stack of its own since GTK 4
        if parent and isinstance(parent.get_parent(), Gtk.Notebook):
            parent = parent.get_parent()

        while parent:
            if isinstance(parent, Gtk.Notebook):
                parent.set_current_page(parent.page_num(page))
                return
            elif isinstance(parent, Gtk.Stack) or GObject.type_name(parent.__gtype__) == "AdwViewStack":
                parent.set_visible_child(page)
                return
            parent = parent.get_parent()

    # Picture

    def get_picture(self, ui_id):
        """Send what every window looks like and where everything is in it, once it has a size"""
        if self.__picture_source:
            GLib.source_remove(self.__picture_source)

        self.__picture_source = GLib.timeout_add(PICTURE_DELAY, self.__on_picture_timeout, ui_id, [PICTURE_TRIES])

    def __on_picture_timeout(self, ui_id, tries):
        if ui_id != self.app.ui_id:
            self.__picture_source = 0
            return GLib.SOURCE_REMOVE

        toplevels = [c for c in self.app.controllers.values() if c.object and c.toplevel and c.ui_id == ui_id]
        toplevels = sorted(toplevels, key=lambda c: c.object_id)
        windows = {c.object_id: self.__get_window(c.object_id) for c in toplevels}
        windows = {object_id: window for object_id, window in windows.items() if window}

        tries[0] -= 1
        if tries[0] > 0 and not all(self.__is_ready(window) for window in windows.values()):
            return GLib.SOURCE_CONTINUE

        self.__picture_source = 0
        retval = []
        for object_id, window in windows.items():
            if not self.__is_ready(window):
                continue
            try:
                retval.append(self.__get_window_picture(ui_id, object_id, window))
            except Exception as e:
                logger.warning(f"Error getting a picture of {object_id}: {e}")

        self.app.write_command("picture", args={"ui_id": ui_id, "windows": retval})
        return GLib.SOURCE_REMOVE

    def __is_ready(self, window):
        return window.get_mapped() and window.get_allocated_width() > 1 and window.get_allocated_height() > 1

    def __get_window_picture(self, ui_id, object_id, window):
        objects = {}
        for controller in self.app.controllers.values():
            obj = controller.object
            if controller.ui_id != ui_id or not isinstance(obj, Gtk.Widget) or not obj.get_mapped():
                continue
            if controller.object_id == object_id:
                objects[object_id] = [0, 0, window.get_allocated_width(), window.get_allocated_height()]
            elif self.__get_window(controller.object_id) is window:
                if bounds := self.__get_bounds(obj, window):
                    objects[controller.object_id] = bounds

        return {
            "object_id": object_id,
            "width": window.get_allocated_width(),
            "height": window.get_allocated_height(),
            "png": base64.b64encode(self.__render(window)).decode(),
            "objects": objects,
        }

    def __get_bounds(self, obj, window):
        if Gtk.MAJOR_VERSION == 4:
            valid, rect = obj.compute_bounds(window)
            return [rect.origin.x, rect.origin.y, rect.size.width, rect.size.height] if valid else None

        position = obj.translate_coordinates(window, 0, 0)
        return [*position, obj.get_allocated_width(), obj.get_allocated_height()] if position else None

    def __render(self, window):
        """PNG of the window"""
        width, height = window.get_allocated_width(), window.get_allocated_height()

        if Gtk.MAJOR_VERSION == 4:
            from gi.repository import Graphene

            snapshot = Gtk.Snapshot()
            paintable = Gtk.WidgetPaintable(widget=window)
            paintable.snapshot(snapshot, width, height)
            node = snapshot.to_node()
            if node is None:
                raise Exception("nothing to draw")
            area = Graphene.Rect().init(0, 0, width, height)
            return window.get_renderer().render_texture(node, area).save_to_png_bytes().get_data()

        import cairo

        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
        window.draw(cairo.Context(surface))
        buffer = io.BytesIO()
        surface.write_to_png(buffer)
        return buffer.getvalue()
