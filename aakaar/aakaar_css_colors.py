#
# Aakaar - Find and change the colors in styles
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

import re

from gi.repository import Gdk, GObject, Graphene, Gtk, GtkSource

from . import _
from .control.named_colors import named_colors

COMMENT_OR_TEXT = re.compile(r"/\*.*?(?:\*/|\Z)|\"[^\"\n]*\"|'[^'\n]*'", re.S)
# What is after the name of a property, or the color which gets a name. A selector can have ":" and "#", too
VALUES = re.compile(r":(?P<value>[^;{}]*)(?=[;}])|@define-color\s+[\w-]+\s(?P<named>[^;{}]*)(?=;|\Z)")
COLOR = re.compile(r"#[0-9a-fA-F]{3,8}\b|\b(?:rgb|hsl)a?\([^()]*\)|(?<![\w@.-])[a-zA-Z]+\d*(?![\w(-])")
WIDTH = 14


class CssColor:
    def __init__(self, start, end, text, rgba):
        self.start = start
        self.end = end
        self.text = text
        self.rgba = rgba


def _parse(text):
    if text[0].isalpha() and "(" not in text and text.lower() not in named_colors and text.lower() != "transparent":
        return None
    rgba = Gdk.RGBA()
    return rgba if rgba.parse(text) else None


def find_colors(css):
    """Every color in styles, in their order"""
    css = css or ""
    # As long as before, positions stay the same
    masked = COMMENT_OR_TEXT.sub(lambda match: re.sub(r"[^\n]", " ", match[0]), css)
    colors = []
    for value in VALUES.finditer(masked):
        name = "value" if value["value"] is not None else "named"
        for match in COLOR.finditer(masked, value.start(name), value.end(name)):
            if rgba := _parse(match[0]):
                colors.append(CssColor(match.start(), match.end(), match[0], rgba))
    return colors


def format_color(rgba):
    """Short to read, and with the opacity only if there is one"""
    channels = [round(value * 255) for value in (rgba.red, rgba.green, rgba.blue)]
    if rgba.alpha >= 0.995:
        return "#" + "".join(f"{value:02x}" for value in channels)
    return f"rgba({channels[0]}, {channels[1]}, {channels[2]}, {rgba.alpha:.2g})"


class AakaarColorSquares(GtkSource.GutterRenderer):
    """The colors of a line next to it, a click changes them"""

    __gtype_name__ = "AakaarColorSquares"

    __gsignals__ = {"color-activated": (GObject.SignalFlags.RUN_LAST, None, (object,))}

    def __init__(self, buffer):
        super().__init__(width_request=WIDTH + 4, tooltip_text=_("Change this color"))
        self.buffer = buffer
        self.colors = []
        self.__lines = {}
        buffer.connect("changed", lambda buffer: self.update())
        self.update()

    def update(self):
        start, end = self.buffer.get_bounds()
        self.colors = find_colors(self.buffer.get_text(start, end, True))
        self.__lines = {}
        for color in self.colors:
            line = self.buffer.get_iter_at_offset(color.start).get_line()
            self.__lines.setdefault(line, []).append(color)
        self.queue_draw()

    def get_line_colors(self, line):
        return self.__lines.get(line, [])

    def do_snapshot_line(self, snapshot, lines, line):
        if not (colors := self.get_line_colors(line)):
            return
        y, height = lines.get_line_yrange(line, GtkSource.GutterRendererAlignmentMode.FIRST)
        size = min(WIDTH, height - 2)
        top, width = y + (height - size) / 2, size / len(colors)
        border = Gdk.RGBA(red=0.5, green=0.5, blue=0.5, alpha=0.8)
        snapshot.append_color(border, Graphene.Rect().init(2, top, size, size))
        for i, color in enumerate(colors):
            snapshot.append_color(color.rgba, Graphene.Rect().init(3 + i * (size - 2) / len(colors), top + 1,
                                                                   max(width - 2 / len(colors), 1), size - 2))

    def do_query_activatable(self, position, area):
        return bool(self.get_line_colors(position.get_line()))

    def do_activate(self, position, area, button, state, n_presses):
        colors = self.get_line_colors(position.get_line())
        if colors and button in [0, 1]:
            self.emit("color-activated", colors[0])


class AakaarColorPicker:
    """Squares next to a view with styles, and a button for the color at the cursor or a new one"""

    def __init__(self, view, change):
        # Called with the start, the end and the new text
        self.__change = change
        self.view = view
        self.squares = AakaarColorSquares(view.props.buffer)
        self.squares.connect("color-activated", lambda squares, color: self.choose(color))
        view.get_gutter(Gtk.TextWindowType.LEFT).insert(self.squares, -10)

        self.button = Gtk.Button(halign=Gtk.Align.START)
        self.button.connect("clicked", lambda button: self.choose(self.get_current()))
        view.props.buffer.connect("notify::cursor-position", lambda buffer, pspec: self.__update())
        view.props.buffer.connect_after("changed", lambda buffer: self.__update())
        self.__update()

    def get_current(self):
        """The color at the cursor"""
        position = self.view.props.buffer.props.cursor_position
        return next((color for color in self.squares.colors if color.start <= position <= color.end), None)

    def __update(self):
        self.button.props.label = _("Change this color…") if self.get_current() else _("Insert a color…")

    def choose(self, color):
        """color is None for a new one"""
        dialog = Gtk.ColorDialog(title=_("Choose a color"))
        dialog.choose_rgba(self.view.get_root(), color.rgba if color else None, None, self.__on_chosen, color)

    def __on_chosen(self, dialog, result, color):
        try:
            rgba = dialog.choose_rgba_finish(result)
        except Exception:
            # Closed without choosing
            return
        self.set_color(color, rgba)

    def set_color(self, color, rgba):
        position = self.view.props.buffer.props.cursor_position
        start, end = (color.start, color.end) if color else (position, position)
        text = format_color(rgba)
        self.__change(start, end, text)
        buffer = self.view.props.buffer
        buffer.place_cursor(buffer.get_iter_at_offset(start + len(text)))
