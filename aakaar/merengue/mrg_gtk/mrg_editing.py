#
# Aakaar - Drag, resize and measure elements on the canvas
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

import math

import cairo

from gi.repository import Gdk, GObject, Gtk

from merengue import MrgPlaceholder

GTK4 = Gtk.MAJOR_VERSION == 4

# How far the pointer goes until it is dragging, and how close to an edge it has to be to resize
THRESHOLD = 8
REACH = 6
# The edge of a container, to put something next to it and not in it
EDGE = 8
# There is no smaller element to work with
MINIMUM = 12

# Something dropped on these goes in, on anything else next to it
CONTAINERS = [
    "GtkBox", "GtkGrid", "GtkFlowBox", "GtkListBox", "GtkStack", "GtkNotebook", "GtkHeaderBar", "GtkActionBar", "GtkWindow",
    "GtkScrolledWindow", "GtkViewport", "GtkFrame", "GtkRevealer", "GtkExpander", "GtkOverlay", "GtkCenterBox", "AdwBin",
    "AdwClamp", "AdwHeaderBar", "AdwPreferencesGroup", "AdwPreferencesPage", "AdwExpanderRow", "AdwToolbarView",
    "AdwWrapBox", "AdwCarousel", "AdwDialog", "HdyPreferencesGroup", "HdyPreferencesPage", "HdyExpanderRow", "HdyClamp",
]
# What is in these has an order, there is always a place next to something
ORDERED = [
    "GtkBox", "GtkListBox", "GtkFlowBox", "AdwWrapBox", "AdwPreferencesGroup", "AdwPreferencesPage", "HdyPreferencesGroup",
    "HdyPreferencesPage",
]
HEADER_BARS = ["GtkHeaderBar", "AdwHeaderBar", "AdapHeaderBar", "HdyHeaderBar"]
ROWS = [*HEADER_BARS, "GtkActionBar", "GtkFlowBox"]

DISTANCE_COLOR = (0.85, 0.2, 0.5)
ACCENT_COLOR = (0.21, 0.52, 0.89)


# To know how large a text is before there is something to draw on
_measuring = cairo.Context(cairo.ImageSurface(cairo.Format.A8, 1, 1))


def _set_font(context):
    context.select_font_face("sans-serif")
    context.set_font_size(10)


def is_kind(obj, names):
    """If a widget is one of the types, or made from one"""
    gtype = obj.__gtype__
    return any(GObject.type_is_a(gtype, GObject.type_from_name(name)) for name in names if _is_loaded(name))


def _is_loaded(name):
    try:
        return bool(GObject.type_from_name(name))
    except RuntimeError:
        return False


def get_distances(box, outer, others):
    """
    The space around a box as (x1, y1, x2, y2, size) lines: up to the closest other box on each side, or to what it is in.
    A box is (x, y, width, height).
    """
    x, y, width, height = box
    right, bottom = x + width, y + height
    in_row = [o for o in others if o[1] < bottom and o[1] + o[3] > y]
    in_column = [o for o in others if o[0] < right and o[0] + o[2] > x]
    middle_x, middle_y = x + width / 2, y + height / 2

    left_end = max([o[0] + o[2] for o in in_row if o[0] + o[2] <= x + 1] + [outer[0]])
    right_end = min([o[0] for o in in_row if o[0] >= right - 1] + [outer[0] + outer[2]])
    top_end = max([o[1] + o[3] for o in in_column if o[1] + o[3] <= y + 1] + [outer[1]])
    bottom_end = min([o[1] for o in in_column if o[1] >= bottom - 1] + [outer[1] + outer[3]])
    lines = [
        (left_end, middle_y, x, middle_y, x - left_end),
        (right, middle_y, right_end, middle_y, right_end - right),
        (middle_x, top_end, middle_x, y, y - top_end),
        (middle_x, bottom, middle_x, bottom_end, bottom_end - bottom),
    ]
    return [(*line, round(size)) for *line, size in lines if round(size) >= 1]


if GTK4:
    from gi.repository import Graphene

    class MrgLayer(Gtk.Widget):
        """Over everything in a window, without being in the way of the pointer"""

        __gtype_name__ = "MrgLayer"

        def __init__(self, get_pieces):
            super().__init__(can_target=False, can_focus=False)
            self.get_pieces = get_pieces

        def do_measure(self, orientation, for_size):
            return 0, 0, -1, -1

        def do_contains(self, x, y):
            return False

        def do_snapshot(self, snapshot):
            # Every piece on its own. One picture as large as the window had to be sent to the graphics card again
            # each time anything in the window was drawn
            for (x, y, width, height), draw in self.get_pieces():
                draw(snapshot.append_cairo(Graphene.Rect().init(x, y, width, height)))


class _Layer:
    """
    Draws over a window. get_pieces returns what to draw as a list of areas in the window and functions which draw
    there with a cairo context
    """

    def __init__(self, window, get_pieces):
        self.window = window
        self.widget = None
        self.__surface = None
        self.__handlers = []

        if GTK4:
            self.widget = MrgLayer(get_pieces)
            self.widget.set_parent(window)
            # The window only gives a place to what it knows
            if window.get_realized():
                self.__on_realize(window)
            self.__handlers.append(window.connect("realize", self.__on_realize))
            self.__handlers.append(window.connect("destroy", lambda window: self.close()))
        else:
            def on_draw(window, context):
                for _area, draw in get_pieces():
                    context.save()
                    draw(context)
                    context.restore()
                return False

            self.__handlers.append(window.connect_after("draw", on_draw))
        self.queue_draw()

    def __on_realize(self, window):
        self.__surface = window.get_surface()
        self.__layout_handler = self.__surface.connect_after("layout", lambda surface, width, height: self.__allocate())
        self.__allocate()

    def __allocate(self):
        width, height = self.window.get_width(), self.window.get_height()
        if self.widget and width > 0 and height > 0:
            self.widget.measure(Gtk.Orientation.HORIZONTAL, -1)
            self.widget.allocate(width, height, -1, None)
            # Something in the window can have another size
            self.widget.queue_draw()

    def queue_draw(self):
        (self.widget or self.window).queue_draw()

    def close(self):
        if self.__surface:
            self.__surface.disconnect(self.__layout_handler)
            self.__surface = None
        for handler in self.__handlers:
            if self.window.handler_is_connected(handler):
                self.window.disconnect(handler)
        self.__handlers = []
        if self.widget:
            self.widget.unparent()
            self.widget = None


class MrgEditing:
    """What dragging does in a window. The editor changes the project, here it is only shown until then"""

    def __init__(self, selection, container):
        self.app = selection.app
        self.selection = selection
        self.container = container
        self.layer = None
        # None, "wait" until it is far enough, "move" or "resize"
        self.mode = None
        # It was dragged since the last press
        self.was_dragged = False
        self.spot = None
        self.__moving = []
        self.__resizing = None

        container.connect("map", lambda container: self.__add_layer())
        container.connect("unmap", lambda container: self.__remove_layer())
        if container.get_mapped():
            self.__add_layer()

        arguments = {} if GTK4 else {"widget": container}
        self.gesture = Gtk.GestureDrag(propagation_phase=Gtk.PropagationPhase.CAPTURE, button=1, **arguments)
        self.gesture.connect("drag-begin", lambda gesture, x, y: self.begin(x, y))
        self.gesture.connect("drag-update", lambda gesture, dx, dy: self.update(dx, dy))
        self.gesture.connect("drag-end", lambda gesture, dx, dy: self.end())
        self.gesture.connect("cancel", lambda gesture, sequence: self.cancel())
        self.motion = Gtk.EventControllerMotion(propagation_phase=Gtk.PropagationPhase.CAPTURE, **arguments)
        self.motion.connect("motion", lambda controller, x, y: self.__update_cursor(x, y))
        self.__cursor = None
        if GTK4:
            container.add_controller(self.gesture)
            container.add_controller(self.motion)
        self.gesture.group(selection.gesture)

    def close(self):
        self.cancel()
        self.__remove_layer()

    # Layer

    def __add_layer(self):
        window = self.container.get_root() if GTK4 else self.container.get_toplevel()
        if self.layer is None and isinstance(window, Gtk.Window):
            self.layer = _Layer(window, self.__get_pieces)

    def __remove_layer(self):
        if self.layer:
            self.layer.close()
            self.layer = None

    def queue_draw(self):
        if self.layer:
            self.layer.queue_draw()

    # Where things are

    def get_box(self, widget, other=None):
        """(x, y, width, height) in the container, None if it is not on screen"""
        other = other or self.container
        if not widget.get_mapped():
            return None
        if GTK4:
            valid, rect = widget.compute_bounds(other)
            return (rect.origin.x, rect.origin.y, rect.size.width, rect.size.height) if valid else None
        position = widget.translate_coordinates(other, 0, 0) if widget is not other else (0, 0)
        if position is None:
            return None
        return (*position, widget.get_allocated_width(), widget.get_allocated_height())

    def __get_parent(self, widget):
        """The closest one which is in the design"""
        parent = widget.get_parent()
        while parent and self.app.get_controller_from_object(parent) is None:
            parent = parent.get_parent()
        return parent

    def __get_inside(self, widget):
        """What is directly in a widget of the design and on screen, with the empty places"""
        children = []
        if GTK4:
            child = widget.get_first_child()
            while child:
                children.append(child)
                child = child.get_next_sibling()
        elif isinstance(widget, Gtk.Container):
            widget.forall(children.append)

        retval = []
        for child in children:
            if not child.get_mapped():
                continue
            if isinstance(child, MrgPlaceholder) or self.app.get_controller_from_object(child):
                retval.append(child)
            else:
                # A part of the widget itself
                retval += self.__get_inside(child)
        return retval

    def __get_selected(self):
        """Controllers of what is selected in this window"""
        window = self.container.get_root() if GTK4 else self.container.get_toplevel()
        retval = []
        for controller in self.app.selected:
            obj = controller.object
            if isinstance(obj, Gtk.Widget) and obj.get_mapped():
                if (obj.get_root() if GTK4 else obj.get_toplevel()) is window:
                    retval.append(controller)
        return retval

    def __is_window(self, widget):
        return isinstance(widget, Gtk.Window) or is_kind(widget, ["AdwDialog", "AdapDialog"])

    # Edges

    def get_edges(self, x, y):
        """Edges of the only selected element at a place, as (controller, right, bottom)"""
        selected = self.__get_selected()
        if self.app.links.running or len(selected) != 1:
            return None
        controller = selected[0]
        if (box := self.get_box(controller.object)) is None:
            return None

        left, top, width, height = box
        # Outside of a window is the canvas
        beyond = 0 if self.__is_window(controller.object) else REACH
        inside_x, inside_y = min(REACH, width / 4), min(REACH, height / 4)
        right = left + width - inside_x <= x <= left + width + beyond and top <= y <= top + height + beyond
        bottom = top + height - inside_y <= y <= top + height + beyond and left <= x <= left + width + beyond
        return (controller, right, bottom) if right or bottom else None

    def __update_cursor(self, x, y):
        if self.mode in ["move", "resize"]:
            return
        name = None
        if edges := self.get_edges(x, y):
            _controller, right, bottom = edges
            name = "nwse-resize" if right and bottom else "ew-resize" if right else "ns-resize"
        self.__set_cursor(name)

    def __set_cursor(self, name):
        if name == self.__cursor:
            return
        self.__cursor = name
        if GTK4:
            self.container.set_cursor_from_name(name)
        elif window := self.container.get_window():
            window.set_cursor(Gdk.Cursor.new_from_name(window.get_display(), name) if name else None)

    # Dragging

    def begin(self, x, y):
        self.cancel()
        self.was_dragged = False
        self.start = (x, y)
        if self.app.links.running:
            return

        if edges := self.get_edges(x, y):
            self.__begin_resize(*edges)
            return

        child = self.selection.get_child_at_position(self.container, x, y)
        controller = self.app.get_controller_from_object(child) if child else None
        if controller is None or isinstance(child, MrgPlaceholder) or self.__is_window(child):
            return
        # A header bar moves the window. The others have something of their own to drag where nothing is in them
        if is_kind(child, HEADER_BARS) or isinstance(child, (Gtk.Paned, Gtk.ScrolledWindow)) or controller.toplevel:
            return
        self.mode = "wait"
        self.__pressed = controller

    def update(self, dx, dy):
        x, y = self.start[0] + dx, self.start[1] + dy
        if self.mode == "wait" and math.hypot(dx, dy) > THRESHOLD:
            self.gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            self.__begin_move()

        if self.mode == "move":
            before, self.spot = self.spot, self.find_spot(x, y)
            if self.spot != before:
                self.queue_draw()
        elif self.mode == "resize":
            self.__resize(dx, dy)
            self.queue_draw()

    def end(self):
        mode, self.mode = self.mode, None
        self.__set_cursor(None)
        if mode == "move":
            moving, spot = self.__moving, self.spot
            self.__stop_moving()
            if spot:
                spot = {name: spot[name] for name in ["target", "side", "place"]}
                self.app.write_command(
                    "elements_moved", args={"ui_id": self.app.ui_id, "objects": [c.object_id for c, _o in moving], **spot}
                )
        elif mode == "resize":
            resizing, self.__resizing = self.__resizing, None
            if resizing["result"]:
                self.app.write_command("element_resized", args={
                    "ui_id": self.app.ui_id, "object_id": resizing["controller"].object_id, "size": resizing["result"]
                })
        self.queue_draw()

    def cancel(self):
        self.mode = None
        self.__stop_moving()
        self.__resizing = None
        self.queue_draw()

    # Moving

    def __begin_move(self):
        self.mode = "move"
        self.was_dragged = True
        selected = [c for c in self.__get_selected() if not self.__is_window(c.object)]
        controllers = selected if self.__pressed in selected else [self.__pressed]
        self.__moving = [(controller, controller.object.get_opacity()) for controller in controllers]
        for controller, opacity in self.__moving:
            controller.object.set_opacity(opacity * 0.4)
        self.__set_cursor("grabbing")

    def __stop_moving(self):
        for controller, opacity in self.__moving:
            if controller.object:
                controller.object.set_opacity(opacity)
        self.__moving = []
        self.spot = None

    def __is_moving(self, widget):
        moving = [controller.object for controller, _opacity in self.__moving]
        while widget:
            if widget in moving:
                return True
            widget = widget.get_parent()
        return False

    def is_in_a_row(self, widget):
        """If what is in a widget is next to each other"""
        if is_kind(widget, ROWS):
            return True
        return isinstance(widget, Gtk.Orientable) and widget.get_orientation() == Gtk.Orientation.HORIZONTAL

    def find_spot(self, x, y):
        """What the elements go next to or into when they are dropped, and the box to mark"""
        child = self.selection.get_child_at_position(self.container, x, y)
        if child is None or self.__is_moving(child) or (box := self.get_box(child)) is None:
            return None

        if isinstance(child, MrgPlaceholder):
            controller = child.controller
            if controller is None or self.__is_moving(controller.object):
                return None
            place = controller.get_place(child)
            return {"target": controller.object_id, "side": "into", "place": place, "box": box, "line": False}

        controller = self.app.get_controller_from_object(child)
        if controller is None:
            return None

        parent = None if controller.toplevel else self.__get_parent(child)
        left, top, width, height = box
        in_row = parent is not None and self.is_in_a_row(parent)
        # How far it is from the start, and how long that is
        distance, length = (x - left, width) if in_row else (y - top, height)
        rtl = Gtk.TextDirection.RTL
        if in_row and child.get_direction() == rtl:
            distance = length - distance

        if is_kind(child, CONTAINERS):
            edge = min(EDGE, length / 4)
            side = "before" if distance < edge else "after" if distance > length - edge else "into"
            side = side if parent else "into"
        elif parent is None:
            return None
        else:
            side = "before" if distance < length / 2 else "after"

        if side == "into" and is_kind(child, ORDERED) and (closest := self.__find_closest(child, x, y)):
            # In the space between two of them
            controller, side, box = closest
            left, top, width, height = box
            in_row = self.is_in_a_row(child)

        if side != "into":
            at_start = (side == "before") != (in_row and child.get_direction() == rtl)
            if in_row:
                box = (left - 2 if at_start else left + width - 1, top, 3, height)
            else:
                box = (left, top - 2 if at_start else top + height - 1, width, 3)
        return {"target": controller.object_id, "side": side, "place": None, "box": box, "line": side != "into"}

    def __find_closest(self, parent, x, y):
        """The element in parent which is the closest to a place, and on which side of it that is"""
        children = []
        for obj in self.__get_inside(parent):
            controller = self.app.get_controller_from_object(obj)
            if controller and not self.__is_moving(obj) and (box := self.get_box(obj)):
                children.append((controller, box))
        if not children:
            return None

        def get_distance(child):
            left, top, width, height = child[1]
            return math.hypot(max(left - x, 0, x - left - width), max(top - y, 0, y - top - height))

        controller, box = min(children, key=get_distance)
        if self.is_in_a_row(parent):
            before = (x < box[0] + box[2] / 2) != (parent.get_direction() == Gtk.TextDirection.RTL)
        else:
            before = y < box[1] + box[3] / 2
        return controller, "before" if before else "after", box

    # Resizing

    def __begin_resize(self, controller, right, bottom):
        obj = controller.object
        self.mode = "resize"
        self.gesture.set_state(Gtk.EventSequenceState.CLAIMED)
        width, height = self.get_box(obj)[2:]

        if self.__is_window(obj):
            minimum = (100, 60)
        else:
            request = obj.get_size_request()
            request = request if GTK4 else (request.width, request.height)
            # How small it can be without the size somebody gave it
            obj.set_size_request(-1, -1)
            if GTK4:
                minimum = [obj.measure(o, -1)[0] for o in (Gtk.Orientation.HORIZONTAL, Gtk.Orientation.VERTICAL)]
                minimum[0] -= obj.get_margin_start() + obj.get_margin_end()
                minimum[1] -= obj.get_margin_top() + obj.get_margin_bottom()
            else:
                minimum = obj.get_preferred_width()[0], obj.get_preferred_height()[0]
            obj.set_size_request(*request)

        self.__resizing = {
            "controller": controller, "edges": (right, bottom), "size": (width, height),
            "minimum": [max(size, MINIMUM) for size in minimum], "aligns": (obj.get_halign(), obj.get_valign()),
            "result": {},
        }

    def __resize(self, dx, dy):
        resizing = self.__resizing
        obj = resizing["controller"].object
        if obj is None:
            self.cancel()
            return
        self.was_dragged = True
        result = {}

        for i, (name, moved, align_name) in enumerate([("width", dx, "halign"), ("height", dy, "valign")]):
            if not resizing["edges"][i]:
                continue
            align = resizing["aligns"][i]
            # What is in the middle grows on both sides
            moved = moved * 2 if align == Gtk.Align.CENTER else moved
            size = max(round(resizing["size"][i] + moved), resizing["minimum"][i])
            result[name] = size
            # Filling all of the room and being smaller do not go together
            if align == Gtk.Align.FILL and not self.__is_window(obj):
                smaller = size < resizing["size"][i]
                obj.set_property(align_name, Gtk.Align.START if smaller else align)
                if smaller:
                    result[align_name] = "start"
        resizing["result"] = result

        size = [result.get("width", None), result.get("height", None)]
        if isinstance(obj, Gtk.Window):
            size = [value or round(old) for value, old in zip(size, resizing["size"])]
            obj.set_default_size(*size) if GTK4 else obj.resize(*size)
        elif self.__is_window(obj):
            for name, value in zip(["content-width", "content-height"], size):
                if value:
                    obj.set_property(name, value)
        else:
            request = obj.get_size_request()
            request = request if GTK4 else (request.width, request.height)
            obj.set_size_request(*[value or old for value, old in zip(size, request)])

    # Drawing

    def __get_pieces(self):
        if self.app.links.running or self.layer is None:
            return []

        pieces = []
        if self.mode == "move":
            if self.spot:
                pieces.append(self.__get_spot(self.spot))
        else:
            selected = self.__get_selected()
            if len(selected) == 1 and (box := self.get_box(selected[0].object)):
                obj, is_window = selected[0].object, self.__is_window(selected[0].object)
                if self.app.show_distances and self.mode is None and not is_window:
                    pieces += self.__get_distances(obj, box)
                pieces += self.__get_handles(box, is_window)
                if self.mode == "resize":
                    middle = box[0] + box[2] / 2, box[1] + box[3] / 2
                    pieces.append(self.__get_label(f"{round(box[2])} × {round(box[3])}", *middle, ACCENT_COLOR))

        # A dialog is not at the start of its window
        if pieces and self.container is not self.layer.window and (box := self.get_box(self.container, self.layer.window)):
            pieces = [self.__get_moved(area, draw, box[0], box[1]) for area, draw in pieces]
        return pieces

    def __get_moved(self, area, draw, dx, dy):
        def draw_moved(context):
            context.translate(dx, dy)
            draw(context)

        return (area[0] + dx, area[1] + dy, area[2], area[3]), draw_moved

    def __get_spot(self, spot):
        x, y, width, height = spot["box"]

        def draw(context):
            context.set_source_rgba(*ACCENT_COLOR, 1 if spot["line"] else 0.25)
            context.rectangle(x, y, width, height)
            context.fill()
            if not spot["line"]:
                context.set_source_rgb(*ACCENT_COLOR)
                context.set_line_width(2)
                context.rectangle(x + 1, y + 1, width - 2, height - 2)
                context.stroke()

        return spot["box"], draw

    def __get_handles(self, box, inside):
        x, y, width, height = box
        size, offset = 7, 4 if inside else 0

        def get_handle(hx, hy):
            left, top = round(hx - size / 2), round(hy - size / 2)

            def draw(context):
                context.rectangle(left + 0.5, top + 0.5, size - 1, size - 1)
                context.set_source_rgb(1, 1, 1)
                context.fill_preserve()
                context.set_source_rgb(*ACCENT_COLOR)
                context.set_line_width(1)
                context.stroke()

            return (left, top, size, size), draw

        return [get_handle(*place) for place in [
            (x + width - offset, y + height / 2), (x + width / 2, y + height - offset),
            (x + width - offset, y + height - offset),
        ]]

    def __get_neighbours(self, obj, parent):
        return [box for child in self.__get_inside(parent) if child is not obj and (box := self.get_box(child))]

    def __get_distances(self, obj, box):
        parent = self.__get_parent(obj)
        outer = self.get_box(parent) if parent else None
        if outer is None:
            return []

        pieces = []
        for x1, y1, x2, y2, size in get_distances(box, outer, self.__get_neighbours(obj, parent)):
            across = y1 == y2
            # On whole pixels it is sharp
            if across:
                y1 = y2 = round(y1) + 0.5
            else:
                x1 = x2 = round(x1) + 0.5
            pieces.append(self.__get_line(x1, y1, x2, y2, across))
            middle = (x1 + x2) / 2, (y1 + y2) / 2
            # Next to the line, most of them are shorter than the number
            place = (middle[0], middle[1] - 11) if across else (middle[0] + 14, middle[1])
            pieces.append(self.__get_label(str(size), *place, DISTANCE_COLOR))
        return pieces

    def __get_line(self, x1, y1, x2, y2, across):
        def draw(context):
            context.set_source_rgb(*DISTANCE_COLOR)
            context.set_line_width(1)
            context.move_to(x1, y1)
            context.line_to(x2, y2)
            for x, y in [(x1, y1), (x2, y2)]:
                context.move_to(x, y - 3) if across else context.move_to(x - 3, y)
                context.line_to(x, y + 3) if across else context.line_to(x + 3, y)
            context.stroke()

        left, top = min(x1, x2) - 4, min(y1, y2) - 4
        return (left, top, abs(x2 - x1) + 8, abs(y2 - y1) + 8), draw

    def __get_label(self, text, x, y, color):
        """Centered at a place, but always in the window"""
        _set_font(_measuring)
        extents = _measuring.text_extents(text)
        width, height = extents.width + 8, 14
        window = self.layer.window
        x = min(max(x, width / 2 + 1), window.get_allocated_width() - width / 2 - 1)
        y = min(max(y, height / 2 + 1), window.get_allocated_height() - height / 2 - 1)
        left, top, radius = x - width / 2, y - height / 2, 4

        def draw(context):
            _set_font(context)
            context.new_sub_path()
            context.arc(left + width - radius, top + radius, radius, -math.pi / 2, 0)
            context.arc(left + width - radius, top + height - radius, radius, 0, math.pi / 2)
            context.arc(left + radius, top + height - radius, radius, math.pi / 2, math.pi)
            context.arc(left + radius, top + radius, radius, math.pi, math.pi * 1.5)
            context.close_path()
            context.set_source_rgb(*color)
            context.fill()
            context.set_source_rgb(1, 1, 1)
            context.move_to(left + 4 - extents.x_bearing, y + 3.5)
            context.show_text(text)
            context.new_path()

        return (left - 1, top - 1, width + 2, height + 2), draw
