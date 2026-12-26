#
# Links mode, arrows between the elements of a screen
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

from gi.repository import Adw, Gdk, GLib, GObject, Graphene, Gsk, Gtk

from aakaar import AakaarObject, _
from aakaar.aakaar_boards import AakaarBoards
from aakaar.aakaar_links import (
    add_link,
    get_link_problem,
    get_links,
    get_title,
    get_triggers,
    get_window,
    remove_link,
    resolve_target,
)

MARGIN = 32
# Room for a label between two windows
SPACING = 200
# Many changes can come together
UPDATE_DELAY = 150
# Moving the pointer less than this is still a click
DRAG_THRESHOLD = 8


def _get_radii(texture):
    """
    How round the corners of a window are: top left, top right, bottom right and bottom left.
    Its picture has what the theme draws around it there, such as arcs of its shadow
    """
    downloader = Gdk.TextureDownloader.new(texture)
    downloader.set_format(Gdk.MemoryFormat.R8G8B8A8)
    data, stride = downloader.download_bytes()
    data = data.get_data()
    width, height = texture.get_width(), texture.get_height()
    longest = min(width, height, 24) // 2

    def radius(x, y, dx, dy):
        # Along the diagonal of the corner the window starts where the picture is opaque
        for i in range(longest):
            if data[(y + i * dy) * stride + (x + i * dx) * 4 + 3] == 255:
                # A circle of radius r leaves r * (1 - 1 / √2) of the diagonal outside
                return i / 0.293
        return 0

    right, bottom = width - 1, height - 1
    return [radius(0, 0, 1, 1), radius(right, 0, -1, 1), radius(right, bottom, -1, -1), radius(0, bottom, 1, -1)]


def _get_shape(area, radii):
    shape = Gsk.RoundedRect()
    sizes = [Graphene.Size().init(radius, radius) for radius in radii]
    shape.init(_to_rect(area), *sizes)
    return shape


def _contains(area, other):
    return area[0] <= other[0] < area[0] + area[2] and area[1] <= other[1] < area[1] + area[3]


def _to_rect(area):
    return Graphene.Rect().init(*area)


def _closes_own_window(link):
    obj = link.source
    while obj.parent:
        obj = obj.parent
    return link.action == "close" and link.target == obj


class AakaarLinkLabel(Gtk.Box):
    """When clicked → Show, in the middle of its arrow"""

    __gtype_name__ = "AakaarLinkLabel"

    def __init__(self, link, text=None, **kwargs):
        self.link = link
        super().__init__(spacing=2, css_classes=["osd"], **kwargs)

        self.button = Gtk.Button(label=text or link.short_title, tooltip_text=link.title, css_classes=["flat", "caption"])
        self.remove_button = Gtk.Button(
            icon_name="window-close-symbolic", tooltip_text=_("Remove link"), css_classes=["flat", "circular"]
        )
        self.remove_button.update_property(
            [Gtk.AccessibleProperty.LABEL], [_("Remove link: {title}").format(title=link.title)]
        )
        self.append(self.button)
        self.append(self.remove_button)


Gtk.WidgetClass.set_css_name(AakaarLinkLabel, "AakaarLinkLabel")


class AakaarLinksCanvas(Gtk.Fixed):
    """Pictures of every window with arrows on top"""

    __gtype_name__ = "AakaarLinksCanvas"

    __gsignals__ = {
        "object-clicked": (GObject.SignalFlags.RUN_LAST, None, (int,)),
    }

    def __init__(self, **kwargs):
        self.windows = []
        # Where each window is by object id
        self.places = {}
        # Area of everything visible by object id
        self.bounds = {}
        # Corners of the windows by object id
        self.radii = {}
        self.arrows = []
        # Areas of what closes its own window
        self.closers = []
        self.selected_id = None
        self.hover_id = None

        super().__init__(**kwargs)
        self.set_accessible_role(Gtk.AccessibleRole.GROUP)

        click = Gtk.GestureClick()
        click.connect("released", self.__on_click_released)
        self.add_controller(click)
        motion = Gtk.EventControllerMotion()
        motion.connect("motion", lambda controller, x, y: self.__set_hover(self.find_object(x, y)))
        motion.connect("leave", lambda controller: self.__set_hover(None))
        self.add_controller(motion)

    def set_windows(self, windows, max_width=0, positions=None):
        """
        Place the windows one next to the other, in as many rows as needed to fit in max_width.
        The ones with a position go there, and then the others go below all of them.
        """
        self.windows = []
        self.places = {}
        self.bounds = {}
        self.radii = {}
        placed = [(positions[w["object_id"]], w) for w in windows if positions and w["object_id"] in positions]
        x, y, right = MARGIN, MARGIN, 0
        bottom = int(max([place[1] + w["height"] for place, w in placed], default=0))
        if placed:
            y = bottom + SPACING

        for window in windows:
            # They are drawn again and again while one is dragged
            if "texture" not in window:
                window["texture"] = Gdk.Texture.new_from_bytes(GLib.Bytes.new(base64.b64decode(window["png"])))
                window["radii"] = _get_radii(window["texture"])
            texture, radii = window["texture"], window["radii"]
            width, height = window["width"], window["height"]

            free_x, free_y = x, y
            if positions and window["object_id"] in positions:
                x, y = positions[window["object_id"]]
            elif x > MARGIN and x + width + MARGIN > max_width:
                x, y = MARGIN, bottom + SPACING
                free_x, free_y = x, y

            self.windows.append((texture, (x, y, width, height), radii))
            self.places[window["object_id"]] = (x, y)
            self.radii[window["object_id"]] = radii

            for object_id, (ox, oy, owidth, oheight) in window["objects"].items():
                # What is scrolled out of its window can not be seen
                left, top = max(ox, 0), max(oy, 0)
                owidth, oheight = min(ox + owidth, width) - left, min(oy + oheight, height) - top
                if owidth > 0 and oheight > 0:
                    self.bounds[int(object_id)] = (x + left, y + top, owidth, oheight)

            right, bottom = max(right, x + width), max(bottom, y + height)
            if positions and window["object_id"] in positions:
                x, y = free_x, free_y
            else:
                x += width + SPACING

        self.set_size_request(int(right + MARGIN) if windows else -1, int(bottom + MARGIN) if windows else -1)
        self.queue_draw()

    def find_window(self, x, y):
        """The one on top at that place"""
        found = [i for i in self.places if _contains(self.bounds[i], (x, y))]
        return found[-1] if found else None

    def find_object(self, x, y):
        """The smallest one at that place"""
        found = [
            (width * height, -object_id)
            for object_id, (left, top, width, height) in self.bounds.items()
            if left <= x < left + width and top <= y < top + height
        ]
        return -min(found)[1] if found else None

    def __on_click_released(self, gesture, n_press, x, y):
        object_id = self.find_object(x, y)
        if object_id is not None:
            self.emit("object-clicked", object_id)

    def __set_hover(self, object_id):
        if object_id != self.hover_id:
            self.hover_id = object_id
            self.queue_draw()

    def __find_visible(self, obj):
        """Area of the object, or of what it is in if it can not be seen, such as another page"""
        while obj:
            if obj.object_id in self.bounds:
                return self.bounds[obj.object_id]
            obj = obj.parent
        return None

    def __get_curve(self, start, end):
        """Points of a curve from the side of an area to the closest one of another"""
        start_x, start_y, start_width, start_height = start
        end_x, end_y, end_width, end_height = end
        sx, sy = start_x + start_width / 2, start_y + start_height / 2
        ex, ey = end_x + end_width / 2, end_y + end_height / 2
        gap_x = max(end_x - start_x - start_width, start_x - end_x - end_width)
        gap_y = max(end_y - start_y - start_height, start_y - end_y - end_height)

        if gap_x < 0 and gap_y < 0:
            # From something to what it is in, such as the window it closes
            middle = (start_y + end_y) / 2
            return (sx, start_y), (sx, middle), (sx, middle), (sx, end_y)

        if gap_x >= gap_y:
            sign = 1 if ex >= sx else -1
            sx += sign * start_width / 2
            ex -= sign * end_width / 2
            bend = max(abs(ex - sx) / 2, 24) * sign
            return (sx, sy), (sx + bend, sy), (ex - bend, ey), (ex, ey)

        sign = 1 if ey >= sy else -1
        sy += sign * start_height / 2
        ey -= sign * end_height / 2
        bend = max(abs(ey - sy) / 2, 24) * sign
        return (sx, sy), (sx, sy + bend), (ex, ey - bend), (ex, ey)

    def set_links(self, links):
        """Returns the label of every link, in the same order"""
        child = self.get_first_child()
        while child:
            self.remove(child)
            child = self.get_first_child()

        self.arrows = []
        self.closers = []
        labels = []
        used = []

        for link in links:
            start, end = self.__find_visible(link.source), self.__find_visible(link.target)
            start = start or end
            if start is None:
                continue

            text = None
            if _closes_own_window(link):
                # An arrow to the window it is in looks like half a link. It is marked, and said below the window
                self.closers.append(start)
                window = next((area for t, area, r in self.windows if _contains(area, start)), end or start)
                x, y = window[0] + window[2] / 2, window[1] + window[3] + 22
                name = link.source.properties_dict.get("label", None)
                name = (name.value if name else None) or link.source.name or _("Button")
                text = _("✕ “{name}” closes this window").format(name=name)
            elif end is None or start == end:
                x, y = start[0] + start[2] / 2, start[1] + start[3]
            else:
                a, b, c, d = curve = self.__get_curve(start, end)
                self.arrows.append(curve)
                x, y = [(a[i] + 3 * b[i] + 3 * c[i] + d[i]) / 8 for i in (0, 1)]

            label = AakaarLinkLabel(link, text)
            self.put(label, 0, 0)
            size = label.get_preferred_size()[1]
            x, y = max(x - size.width / 2, 0), max(y - size.height / 2, 0)
            # Labels are useless on top of each other. Going down in order there is always a free place
            for ox, oy, width, height in sorted(used, key=lambda area: area[1]):
                if x < ox + width and ox < x + size.width and y < oy + height and oy < y + size.height:
                    y = oy + height + 2
            used.append((x, y, size.width, size.height))
            self.move(label, x, y)
            labels.append(label)

        # The ones below the last row need room too
        width, height = self.get_size_request()
        if used:
            self.set_size_request(width, max(height, int(max(y + h for x, y, w, h in used) + MARGIN)))

        self.queue_draw()
        return labels

    def __append_outline(self, snapshot, object_id, color, width):
        if area := self.bounds.get(object_id, None):
            outline = _get_shape(area, self.radii.get(object_id, [4] * 4))
            snapshot.append_border(outline, [width] * 4, [color] * 4)

    def do_snapshot(self, snapshot):
        manager = Adw.StyleManager.get_default()
        color = manager.get_accent_color().to_standalone_rgba(manager.get_dark())

        shadow, edge = Gdk.RGBA(0, 0, 0, 0.18), Gdk.RGBA(0, 0, 0, 0.12)
        for texture, area, radii in self.windows:
            shape = _get_shape(area, radii)
            snapshot.append_outset_shadow(shape, shadow, 0, 3, 0, 14)
            snapshot.push_rounded_clip(shape)
            snapshot.append_texture(texture, _to_rect(area))
            snapshot.pop()
            snapshot.append_border(shape, [1] * 4, [edge] * 4)

        if self.hover_id != self.selected_id:
            self.__append_outline(snapshot, self.hover_id, color, 1)
        self.__append_outline(snapshot, self.selected_id, color, 2)

        for a, b, c, d in self.arrows:
            builder = Gsk.PathBuilder()
            builder.move_to(*a)
            builder.cubic_to(*b, *c, *d)
            snapshot.append_stroke(builder.to_path(), Gsk.Stroke.new(2), color)

            # The head points where the curve goes
            dx, dy = d[0] - c[0], d[1] - c[1]
            length = (dx * dx + dy * dy) ** 0.5 or 1
            dx, dy = dx / length * 9, dy / length * 9
            head = Gsk.PathBuilder()
            head.move_to(*d)
            head.line_to(d[0] - dx - dy / 2, d[1] - dy + dx / 2)
            head.line_to(d[0] - dx + dy / 2, d[1] - dy - dx / 2)
            head.close()
            snapshot.append_fill(head.to_path(), Gsk.FillRule.WINDING, color)

        # A cross on the corner of what closes its window
        for x, y, width, height in self.closers:
            cx, cy = x + width - 2, y + 2
            circle = Gsk.PathBuilder()
            circle.add_circle(Graphene.Point().init(cx, cy), 9)
            snapshot.append_fill(circle.to_path(), Gsk.FillRule.WINDING, color)
            cross = Gsk.PathBuilder()
            for dx, dy in [(-3.5, -3.5), (-3.5, 3.5)]:
                cross.move_to(cx + dx, cy + dy)
                cross.line_to(cx - dx, cy - dy)
            white = Gdk.RGBA(1, 1, 1, 1)
            snapshot.append_stroke(cross.to_path(), Gsk.Stroke.new(2), white)

        # Labels go on top
        Gtk.Fixed.do_snapshot(self, snapshot)


class AakaarBoardsPanel(Gtk.Box):
    """The boards of a screen, and which windows are on the current one"""

    __gtype_name__ = "AakaarBoardsPanel"

    __gsignals__ = {
        "board-selected": (GObject.SignalFlags.RUN_LAST, None, (object,)),
        "board-added": (GObject.SignalFlags.RUN_LAST, None, ()),
        "board-removed": (GObject.SignalFlags.RUN_LAST, None, (object,)),
        # Something in the current one
        "changed": (GObject.SignalFlags.RUN_LAST, None, ()),
    }

    def __init__(self, **kwargs):
        self.board = None
        self.checks = {}
        self.__updating = False

        super().__init__(
            orientation=Gtk.Orientation.VERTICAL, spacing=6, width_request=200, css_classes=["boards"], **kwargs
        )

        # What is in it asks for all the room there is
        self.set_hexpand(False)

        title = Gtk.Box(margin_start=12, margin_end=6, margin_top=6)
        title.append(Gtk.Label(label=_("Boards"), xalign=0, hexpand=True, css_classes=["heading"]))
        self.add_button = Gtk.Button(
            icon_name="list-add-symbolic", tooltip_text=_("New board with the selected window and its links"),
            css_classes=["flat"]
        )
        self.add_button.update_property([Gtk.AccessibleProperty.LABEL], [_("New board")])
        self.add_button.connect("clicked", lambda button: self.emit("board-added"))
        title.append(self.add_button)
        self.append(title)

        self.list = Gtk.ListBox(css_classes=["navigation-sidebar"])
        self.list.connect("row-selected", self.__on_row_selected)
        self.append(self.list)

        # Only for the ones somebody made
        self.edit_box = Gtk.Box(spacing=6, margin_start=6, margin_end=6)
        self.name_entry = Gtk.Entry(hexpand=True, width_chars=8)
        self.name_entry.update_property([Gtk.AccessibleProperty.LABEL], [_("Name of the board")])
        self.name_entry.connect("changed", self.__on_name_changed)
        self.edit_box.append(self.name_entry)
        self.remove_button = Gtk.Button(icon_name="user-trash-symbolic", tooltip_text=_("Remove board"), css_classes=["flat"])
        self.remove_button.update_property([Gtk.AccessibleProperty.LABEL], [_("Remove board")])
        self.remove_button.connect("clicked", lambda button: self.emit("board-removed", self.board))
        self.edit_box.append(self.remove_button)
        self.append(self.edit_box)

        self.append(Gtk.Label(label=_("Windows"), xalign=0, margin_start=12, margin_top=6, css_classes=["heading"]))
        self.hint = Gtk.Label(
            label=_("Make a board with + to show only some of them"), xalign=0, wrap=True, max_width_chars=22,
            margin_start=12, margin_end=12,
            css_classes=["dim-label", "caption"]
        )
        self.append(self.hint)
        self.windows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin_start=12, margin_end=12)
        self.append(Gtk.ScrolledWindow(child=self.windows, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER))

        self.arrange_button = Gtk.Button(
            label=_("Arrange again"), tooltip_text=_("Forget where the windows were moved to"), css_classes=["flat"],
            margin_start=6, margin_end=6, margin_bottom=6
        )
        self.arrange_button.connect("clicked", self.__on_arrange_clicked)
        self.append(self.arrange_button)

    def update(self, board, boards, windows):
        """Windows are (object id, title)"""
        self.__updating = True
        self.board = board
        self.add_button.set_sensitive(bool(windows))

        self.list.remove_all()
        for item in boards:
            row = Gtk.ListBoxRow(child=Gtk.Label(label=item.name, xalign=0, ellipsize="end"))
            row.board = item
            self.list.append(row)
            if item is board:
                self.list.select_row(row)

        custom = board is not None and board.windows is not None
        self.edit_box.set_visible(custom)
        if custom and self.name_entry.get_text() != board.name:
            self.name_entry.set_text(board.name)
        self.hint.set_visible(not custom)

        while child := self.windows.get_first_child():
            self.windows.remove(child)
        self.checks = {}
        for object_id, title in windows:
            if not custom:
                self.windows.append(Gtk.Label(label=title, xalign=0, ellipsize="end", margin_top=4, margin_bottom=4))
                continue
            label = Gtk.Label(label=title, xalign=0, ellipsize="end")
            check = self.checks[object_id] = Gtk.CheckButton(child=label, active=board.has(object_id))
            check.connect("toggled", self.__on_check_toggled, object_id)
            self.windows.append(check)

        self.__updating = False
        self.update_buttons()

    def update_buttons(self):
        self.arrange_button.set_visible(self.board is not None and bool(self.board.positions))

    def __on_row_selected(self, listbox, row):
        if row and not self.__updating and row.board is not self.board:
            # The list is filled again, not while it is telling everybody about this
            GLib.idle_add(self.__select, row.board)

    def __select(self, board):
        if board is not self.board:
            self.emit("board-selected", board)
        return GLib.SOURCE_REMOVE

    def __on_name_changed(self, entry):
        name = entry.get_text().strip()
        if self.__updating or not name or self.board is None:
            return
        self.board.name = name
        self.list.get_selected_row().get_child().set_label(name)
        self.emit("changed")

    def __on_check_toggled(self, check, object_id):
        self.board.set_visible(object_id, check.get_active())
        self.emit("changed")

    def __on_arrange_clicked(self, button):
        self.board.positions = {}
        self.emit("changed")


class AakaarLinksView(Gtk.Box):
    __gtype_name__ = "AakaarLinksView"

    __gsignals__ = {
        # Explain something to the user
        "message": (GObject.SignalFlags.RUN_LAST, None, (str,)),
        "link-added": (GObject.SignalFlags.RUN_LAST, None, (object,)),
        "link-removed": (GObject.SignalFlags.RUN_LAST, None, (str, int)),
    }

    def __init__(self, **kwargs):
        self.__view = None
        self.__project = None
        self.__handlers = []
        self.__update_source = 0
        self.__linking = None
        self.__drag = None
        # What the preview sent last, and of which screen
        self.__windows = []
        self.__ui_id = None
        self.boards = None
        self.labels = []

        super().__init__(**kwargs)
        self.add_css_class("view")

        self.panel = AakaarBoardsPanel()
        self.panel.connect("board-selected", self.__on_board_selected)
        self.panel.connect("board-added", lambda panel: self.add_board())
        self.panel.connect("board-removed", self.__on_board_removed)
        self.panel.connect("changed", lambda panel: self.__on_board_changed())
        self.append(self.panel)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.append(content)

        self.canvas = AakaarLinksCanvas(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self.canvas.connect("object-clicked", self.__on_object_clicked)
        self.scrolled = Gtk.ScrolledWindow(child=self.canvas, vexpand=True, hexpand=True)
        content.append(self.scrolled)

        # Not in the canvas, which changes its own size and place while something is dragged in it
        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", self.__on_drag_begin)
        drag.connect("drag-update", self.__on_drag_update)
        drag.connect("drag-end", self.__on_drag_end)
        self.scrolled.add_controller(drag)

        bar = Gtk.Box(spacing=12, halign=Gtk.Align.CENTER, margin_top=12, margin_bottom=12, margin_start=12, margin_end=12)
        self.hint = Gtk.Label(wrap=True, natural_wrap_mode=Gtk.NaturalWrapMode.NONE, accessible_role=Gtk.AccessibleRole.STATUS)
        bar.append(self.hint)
        self.link_button = Gtk.Button(label=_("Link to another element"), css_classes=["suggested-action"])
        self.link_button.connect("clicked", lambda button: self.start_linking())
        bar.append(self.link_button)
        self.cancel_button = Gtk.Button(label=_("Cancel"), tooltip_text=_("Esc"))
        self.cancel_button.connect("clicked", lambda button: self.stop_linking())
        bar.append(self.cancel_button)
        content.append(bar)

        self.connect("map", lambda widget: self.queue_update())

    @GObject.Property(type=GObject.Object)
    def view(self):
        """The AakaarView with the windows to draw"""
        return self.__view

    @view.setter
    def _set_view(self, view):
        self.__view = view
        view.connect("picture", self.__on_picture)

    @GObject.Property(type=GObject.Object)
    def project(self):
        return self.__project

    @project.setter
    def _set_project(self, project):
        for handler in self.__handlers:
            self.__project.disconnect(handler)

        if self.boards:
            self.boards.save()

        self.__linking = None
        self.__project = project
        self.__handlers = []
        self.__windows = []
        self.__ui_id = None
        self.boards = AakaarBoards(project) if project else None
        self.panel.update(None, [], [])
        self.canvas.set_windows([])
        self.canvas.set_links([])

        if project:
            self.__handlers = [
                project.connect("changed", lambda project: self.queue_update()),
                project.connect("selection-changed", self.__on_selection_changed),
                # It can have a file now, or other names
                project.connect("saved", lambda project: self.boards.save()),
            ]
        self.__update_selection()

    def __get_selected(self):
        selection = self.__project.get_selection() if self.__project else []
        obj = selection[0] if selection else None
        return obj if isinstance(obj, AakaarObject) else None

    # Picture

    def queue_update(self):
        if self.get_mapped() and not self.__update_source:
            self.__update_source = GLib.timeout_add(UPDATE_DELAY, self.__on_update_timeout)

    def __on_update_timeout(self):
        self.__update_source = 0
        if self.get_mapped() and self.__project:
            self.__view.request_picture()
        return GLib.SOURCE_REMOVE

    def __on_picture(self, view, ui_id, windows):
        if self.__project is None or not self.get_mapped():
            return

        self.__windows = windows
        self.__ui_id = ui_id
        self.__update_canvas()
        self.__update_panel()

    # Boards

    @property
    def board(self):
        return self.boards.get_current(self.__ui_id) if self.boards and self.__ui_id else None

    def __update_canvas(self):
        board = self.board
        windows = [window for window in self.__windows if board.has(window["object_id"])]
        shown = [window["object_id"] for window in windows]

        # In the middle until somebody moves something, it would go back there otherwise
        align = Gtk.Align.START if board.positions else Gtk.Align.CENTER
        self.canvas.set_halign(align)
        self.canvas.set_valign(align)
        self.canvas.set_windows(windows, self.scrolled.get_width(), board.positions)

        # Half a link means nothing
        links = [
            link for link in get_links(self.__project, self.__ui_id)
            if get_window(link.source).object_id in shown and get_window(link.target).object_id in shown
        ]
        self.labels = self.canvas.set_links(links)
        for label in self.labels:
            label.button.connect("clicked", lambda button, link: self.__project.set_selection([link.source]), label.link)
            label.remove_button.connect("clicked", self.__on_remove_button_clicked, label.link)
        self.__update_selection()

    def __update_panel(self):
        windows = []
        for window in self.__windows:
            if obj := self.__project.get_object_by_id(self.__ui_id, window["object_id"]):
                windows.append((obj.object_id, get_title(obj)))
        self.panel.update(self.board, self.boards.get_boards(self.__ui_id), windows)

    def add_board(self):
        """A board with the window of what is selected and the ones it has links with, everybody can add more"""
        if self.board is None:
            return None

        ids = [window["object_id"] for window in self.__windows]
        selected = self.__get_selected()
        if selected and get_window(selected).object_id in ids:
            first = get_window(selected).object_id
            related = {first}
            for link in get_links(self.__project, self.__ui_id):
                ends = {get_window(link.source).object_id, get_window(link.target).object_id}
                if first in ends:
                    related |= ends
            ids = [object_id for object_id in ids if object_id in related]

        board = self.boards.add(self.__ui_id, ids)
        self.__update_canvas()
        self.__update_panel()
        return board

    def __on_board_selected(self, panel, board):
        self.boards.set_current(self.__ui_id, board)
        self.__update_canvas()
        self.__update_panel()

    def __on_board_removed(self, panel, board):
        self.boards.remove(self.__ui_id, board)
        self.__update_canvas()
        self.__update_panel()

    def __on_board_changed(self):
        self.boards.save()
        self.__update_canvas()
        self.panel.update_buttons()

    # Moving the windows

    def move_window(self, object_id, x, y):
        """Put a window in some place of the current board"""
        board = self.board
        if not board.positions:
            # The others stay where they are on screen
            valid, origin = self.canvas.compute_point(self.scrolled, Graphene.Point().init(0, 0))
            left = origin.x + self.scrolled.get_hadjustment().get_value() if valid else 0
            top = origin.y + self.scrolled.get_vadjustment().get_value() if valid else 0
            board.positions = {i: (px + left, py + top) for i, (px, py) in self.canvas.places.items()}
            x, y = x + left, y + top
            if self.__drag:
                self.__drag["start"] = (self.__drag["start"][0] + left, self.__drag["start"][1] + top)

        board.positions[object_id] = (round(max(x, 0)), round(max(y, 0)))
        self.__update_canvas()

    def __on_drag_begin(self, gesture, x, y):
        self.__drag = None
        valid, point = self.scrolled.compute_point(self.canvas, Graphene.Point().init(x, y))
        object_id = self.canvas.find_window(point.x, point.y) if valid else None
        if object_id is not None:
            self.__drag = {"object_id": object_id, "start": self.canvas.places[object_id], "moving": False}

    def __on_drag_update(self, gesture, dx, dy):
        drag = self.__drag
        if drag is None or (not drag["moving"] and abs(dx) + abs(dy) < DRAG_THRESHOLD):
            return

        if not drag["moving"]:
            drag["moving"] = True
            # It is not a click anymore
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
        x, y = drag["start"]
        self.move_window(drag["object_id"], x + dx, y + dy)

    def __on_drag_end(self, gesture, dx, dy):
        if self.__drag and self.__drag["moving"]:
            self.boards.save()
            self.panel.update_buttons()
        self.__drag = None

    # Linking

    @GObject.Property(type=AakaarObject)
    def linking(self):
        """Where the link the user is making starts"""
        return self.__linking

    def start_linking(self):
        source = self.__get_selected()
        if source and get_triggers(source):
            self.__linking = source
            self.__update_selection()

    def stop_linking(self):
        self.__linking = None
        self.__update_selection()

    def __on_object_clicked(self, canvas, object_id):
        ui = self.__get_ui()
        obj = self.__project.get_object_by_id(ui.ui_id, object_id) if ui else None
        if obj is None:
            return

        if self.__linking:
            self.link_to(obj)
        else:
            self.__project.set_selection([obj])

    def __get_ui(self):
        selection = self.__project.get_selection() if self.__project else []
        return getattr(selection[0], "ui", selection[0]) if selection else None

    def link_to(self, target):
        source = self.__linking
        target = resolve_target(target)

        # They can still choose something else
        if problem := get_link_problem(source, target):
            self.emit("message", problem)
            return

        self.__linking = None
        link = add_link(source, target)
        self.__project.set_selection([source])
        self.__update_selection()
        self.emit("link-added", link)

    def __on_remove_button_clicked(self, button, link):
        index = self.__project.history_index
        remove_link(link)
        self.emit("link-removed", _("Link removed"), index)

    def __on_selection_changed(self, project):
        obj = self.__get_selected()

        if self.__linking and obj is not self.__linking:
            if obj:
                # Chosen in the layers. The selection can not change again until everybody knows about this one
                GLib.idle_add(self.__link_to_selected, self.__linking, obj)
            else:
                self.__linking = None

        self.queue_update()
        self.__update_selection()

    def __link_to_selected(self, source, target):
        if self.__linking is source and self.__get_selected() is target:
            self.link_to(target)
            # Not possible, go back to where it starts
            if self.__linking:
                self.__project.set_selection([source])
        return GLib.SOURCE_REMOVE

    def __update_selection(self):
        obj = self.__get_selected()
        can_link = bool(obj) and bool(get_triggers(obj))

        if self.__linking:
            text = _("Click the element {name} links to · Esc cancels").format(name=get_title(self.__linking))
        elif can_link:
            text = get_title(obj)
        elif obj and obj.info.is_a("GtkNotebook"):
            text = _("Tabs switch their pages by themselves. To open a page from somewhere else, choose a button first.")
        elif obj:
            text = _("{name} can not start a link. Choose a button, a switch or a field.").format(name=get_title(obj))
        elif self.__windows and not self.canvas.windows:
            text = _("This board is empty. Choose what to show on the left.")
        else:
            text = _("Click a button, a switch or a field to start a link. Drag a window to move it.")

        self.hint.set_label(text)
        self.link_button.set_visible(can_link and not self.__linking)
        self.cancel_button.set_visible(bool(self.__linking))
        self.canvas.selected_id = self.__linking.object_id if self.__linking else obj.object_id if obj else None
        self.canvas.set_cursor_from_name("crosshair" if self.__linking else None)
        self.canvas.queue_draw()


Gtk.WidgetClass.set_css_name(AakaarLinksView, "AakaarLinksView")
