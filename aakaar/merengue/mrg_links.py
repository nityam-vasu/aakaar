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

from gi.repository import GLib, GObject, Gtk, AakaarPrivate

from merengue import getLogger

logger = getLogger(__name__)

# Time for new windows to get their size, and how many times to wait for it
PICTURE_DELAY = 50
PICTURE_TRIES = 40
# As long as there is no window at all, which takes some seconds on a busy computer
FIRST_PICTURE_TRIES = 200
# Time for the canvas to get its new size when the preview starts
CENTER_DELAY = 250


class NothingToDraw(Exception):
    """The window was just shown"""


class MrgLinks:
    def __init__(self, app):
        self.app = app
        self.running = False
        self.__handlers = []
        self.__picture_source = 0
        self.__center_source = 0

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
        if self.__center_source:
            GLib.source_remove(self.__center_source)
            self.__center_source = 0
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

        self.__center_source = GLib.timeout_add(CENTER_DELAY, self.__on_center_timeout, ui_id)

    # Windows of the preview

    def __get_toplevels(self):
        """Object id and window of every screen"""
        controllers = [c for c in self.app.controllers.values() if c.object and c.toplevel and c.ui_id == self.app.ui_id]
        windows = [(c.object_id, self.__get_window(c.object_id)) for c in sorted(controllers, key=lambda c: c.object_id)]
        return [(object_id, window) for object_id, window in windows if window]

    def __on_center_timeout(self, ui_id):
        """
        Show the windows again as new ones, the canvas puts those in the middle. It keeps the place of the
        ones whose id starts with "Casilda:", which is how they stay where they were left while designing.
        """
        self.__center_source = 0
        if ui_id != self.app.ui_id or not self.app.preview:
            return GLib.SOURCE_REMOVE

        for object_id, window in self.__get_toplevels():
            visible = window.get_visible()
            window.hide()
            if Gtk.MAJOR_VERSION == 3:
                # It only takes another id when it is made
                window.unrealize()
                window.realize()
            AakaarPrivate.widget_set_application_id(window, f"AakaarPreview.{ui_id}.{object_id}")
            if visible:
                window.show()
            self.__take_over_minimize(window, object_id)

        return GLib.SOURCE_REMOVE

    def __take_over_minimize(self, widget, object_id):
        """The canvas can not minimize, the editor keeps a dock for what is"""
        if isinstance(widget, Gtk.Button):
            if Gtk.MAJOR_VERSION == 4:
                is_minimize = widget.has_css_class("minimize")
            else:
                is_minimize = widget.get_style_context().has_class("minimize")

            if is_minimize:
                widget.set_action_name(None)
                # The action was not possible on the canvas
                widget.set_sensitive(True)
                self.__handlers.append((widget, widget.connect("clicked", self.__on_minimize_clicked, object_id)))
            return

        if Gtk.MAJOR_VERSION == 4:
            child = widget.get_first_child()
            while child:
                self.__take_over_minimize(child, object_id)
                child = child.get_next_sibling()
        elif isinstance(widget, Gtk.Container):
            # The buttons of a header bar are not children anybody else sees
            widget.forall(self.__take_over_minimize, object_id)

    def __on_minimize_clicked(self, button, object_id):
        if window := self.__get_window(object_id):
            window.hide()
            title = window.get_title() or "Window"
            self.app.write_command("window_minimized", args={"object_id": object_id, "title": title})

    def restore_window(self, object_id):
        if window := self.__get_window(object_id):
            window.show()
            window.present()

    def close_window(self, window):
        """The close button in the preview: the first window ends it, the others only close"""
        visible = [(object_id, other) for object_id, other in self.__get_toplevels() if other.get_visible()]
        if visible and visible[0][1] is window:
            self.app.write_command("exit_preview", args={})
        else:
            window.hide()

    def __set_visible(self, object_id, visible):
        if self.__is_toplevel(object_id):
            window = self.__get_window(object_id)
            if window:
                window.set_visible(visible)
                if visible:
                    window.present()
                    # A link brought it back, it has no place in the dock anymore
                    self.app.write_command("window_restored", args={"object_id": object_id})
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

        self.__picture_source = GLib.timeout_add(PICTURE_DELAY, self.__on_picture_timeout, ui_id, [0])

    def __on_picture_timeout(self, ui_id, tries):
        if ui_id != self.app.ui_id:
            self.__picture_source = 0
            return GLib.SOURCE_REMOVE

        toplevels = [c for c in self.app.controllers.values() if c.object and c.toplevel and c.ui_id == ui_id]
        toplevels = sorted(toplevels, key=lambda c: c.object_id)
        windows = {c.object_id: self.__get_window(c.object_id) for c in toplevels}
        windows = {object_id: window for object_id, window in windows.items() if window}

        # A dialog which is not open in the preview has no window to wait for
        tries[0] += 1
        ready = list(map(self.__is_ready, windows.values()))
        can_wait = tries[0] < (PICTURE_TRIES if any(ready) else FIRST_PICTURE_TRIES)
        if can_wait and not (all(ready) and self.__is_laid_out(ui_id)):
            return GLib.SOURCE_CONTINUE

        retval = []
        for object_id, window in windows.items():
            if not self.__is_ready(window):
                continue
            try:
                retval.append(self.__get_window_picture(ui_id, object_id, window))
            except NothingToDraw:
                if can_wait or not retval and tries[0] < FIRST_PICTURE_TRIES:
                    return GLib.SOURCE_CONTINUE
            except Exception as e:
                logger.warning(f"Error getting a picture of {object_id}: {e}")

        self.__picture_source = 0
        self.app.write_command("picture", args={"ui_id": ui_id, "windows": retval})
        return GLib.SOURCE_REMOVE

    def __is_ready(self, window):
        return window.get_mapped() and window.get_allocated_width() > 1 and window.get_allocated_height() > 1

    def __is_laid_out(self, ui_id):
        """GTK 3 shows a window before everything in it has a place, until then it is one pixel out of the window"""
        if Gtk.MAJOR_VERSION == 4:
            return True

        for controller in self.app.controllers.values():
            obj = controller.object
            if controller.ui_id == ui_id and isinstance(obj, Gtk.Widget) and obj.get_mapped():
                area = obj.get_allocation()
                if (area.x, area.y, area.width, area.height) == (-1, -1, 1, 1):
                    return False
        return True

    def __get_content_area(self, window):
        """A GTK 3 window is bigger than what people call the window, its shadow is part of it"""
        whole = [0, 0, window.get_allocated_width(), window.get_allocated_height()]
        if Gtk.MAJOR_VERSION == 4:
            return whole

        areas = []
        window.forall(lambda child: areas.append(child.get_allocation()) if child.get_mapped() else None)
        if not areas:
            return whole
        left, top = min(a.x for a in areas), min(a.y for a in areas)
        return [left, top, max(a.x + a.width for a in areas) - left, max(a.y + a.height for a in areas) - top]

    def __get_window_picture(self, ui_id, object_id, window):
        objects = {}
        left, top, width, height = area = self.__get_content_area(window)
        for controller in self.app.controllers.values():
            obj = controller.object
            if controller.ui_id != ui_id or not isinstance(obj, Gtk.Widget) or not obj.get_mapped():
                continue
            if controller.object_id == object_id:
                objects[object_id] = [0, 0, width, height]
            elif self.__get_window(controller.object_id) is window:
                if bounds := self.__get_bounds(obj, window):
                    objects[controller.object_id] = [bounds[0] - left, bounds[1] - top, *bounds[2:]]

        return {
            "object_id": object_id,
            "width": width,
            "height": height,
            "png": base64.b64encode(self.__render(window, area)).decode(),
            "objects": objects,
        }

    def __get_bounds(self, obj, window):
        if Gtk.MAJOR_VERSION == 4:
            valid, rect = obj.compute_bounds(window)
            return [rect.origin.x, rect.origin.y, rect.size.width, rect.size.height] if valid else None

        position = obj.translate_coordinates(window, 0, 0)
        return [*position, obj.get_allocated_width(), obj.get_allocated_height()] if position else None

    def __render(self, window, area):
        """PNG of an area of the window"""
        left, top, width, height = area

        if Gtk.MAJOR_VERSION == 4:
            from gi.repository import Graphene

            snapshot = Gtk.Snapshot()
            paintable = Gtk.WidgetPaintable(widget=window)
            paintable.snapshot(snapshot, width, height)
            node = snapshot.to_node()
            if node is None:
                raise NothingToDraw()
            area = Graphene.Rect().init(0, 0, width, height)
            return window.get_renderer().render_texture(node, area).save_to_png_bytes().get_data()

        import cairo

        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
        context = cairo.Context(surface)
        context.translate(-left, -top)
        window.draw(context)
        buffer = io.BytesIO()
        surface.write_to_png(buffer)
        return buffer.getvalue()
