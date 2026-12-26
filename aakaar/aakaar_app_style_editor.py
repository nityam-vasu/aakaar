#
# Aakaar - Choose the look of a whole application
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

from gi.repository import Gdk, GObject, Gtk, Pango, PangoCairo

from . import _
from .aakaar_app_style import (
    MAX_CORNERS, SIZES, AppStyle, get_ready_looks, get_text_color, parse_color, parse_css, set_app_style, to_hex
)
from .aakaar_form import create_field, create_hint, create_switch_row
from .utils import Later

# What the controls have before something is chosen
DEFAULT_ACCENT = "#3584e4"
DEFAULT_SIZE = 11
DEFAULT_CORNERS = 9


class AakaarLookPicture(Gtk.DrawingArea):
    """A small window with a ready-made look"""

    __gtype_name__ = "AakaarLookPicture"

    def __init__(self, style):
        super().__init__(content_width=96, content_height=64, accessible_role=Gtk.AccessibleRole.PRESENTATION)
        self.style = style
        self.set_draw_func(self.__draw)

    def __draw(self, area, context, width, height):
        def rounded(x, y, w, h, radius):
            radius = min(radius, w / 2, h / 2)
            context.new_sub_path()
            for i, (cx, cy) in enumerate([(x + w - radius, y + radius), (x + w - radius, y + h - radius),
                                          (x + radius, y + h - radius), (x + radius, y + radius)]):
                context.arc(cx, cy, radius, (i - 1) * math.pi / 2, i * math.pi / 2)
            context.close_path()

        def text(content, x, y, w, h, color, size, weight=Pango.Weight.NORMAL):
            layout = self.create_pango_layout(content)
            font = Pango.FontDescription(self.style.font or "Sans")
            font.set_weight(weight)
            font.set_absolute_size(size * Pango.SCALE)
            layout.set_font_description(font)
            text_width, text_height = layout.get_pixel_size()
            Gdk.cairo_set_source_rgba(context, parse_color(color))
            context.move_to(x + (w - text_width) / 2, y + (h - text_height) / 2)
            PangoCairo.show_layout(context, layout)

        accent = self.style.accent or DEFAULT_ACCENT
        corners = DEFAULT_CORNERS if self.style.corners is None else self.style.corners
        scale = (self.style.size or DEFAULT_SIZE) / DEFAULT_SIZE

        rounded(0.5, 0.5, width - 1, height - 1, 6)
        context.clip_preserve()
        Gdk.cairo_set_source_rgba(context, parse_color("#fafafa"))
        context.fill_preserve()
        Gdk.cairo_set_source_rgba(context, parse_color("#c0bfbc"))
        context.set_line_width(1)
        context.stroke()
        Gdk.cairo_set_source_rgba(context, parse_color(accent if self.style.header else "#ebebeb"))
        context.rectangle(1, 1, width - 2, 13)
        context.fill()
        text("Aa", 0, 15, width, 22, "#241f31", 15 * scale, Pango.Weight.BOLD)
        rounded(width / 2 - 26, 40, 52, 17, corners * 0.7)
        Gdk.cairo_set_source_rgba(context, parse_color(accent))
        context.fill()
        text(_("Save"), width / 2 - 26, 40, 52, 17, get_text_color(accent), 10 * min(scale, 1.1))


class AakaarAppStyleEditor(Gtk.Box):
    """Changes the styles of the project, everything on the canvas shows it at once"""

    __gtype_name__ = "AakaarAppStyleEditor"

    # The styles it is written to
    css = GObject.Property(type=GObject.Object)

    def __init__(self, **kwargs):
        self.style = AppStyle()
        self.__updating = False
        self.__handler = None
        self.__later = Later(self.__apply, 150)
        # Buttons for what the system has
        self.resets = {}

        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12, **kwargs)

        self.looks = Gtk.FlowBox(
            selection_mode=Gtk.SelectionMode.NONE, column_spacing=6, row_spacing=6, max_children_per_line=4,
            min_children_per_line=2, homogeneous=True
        )
        self.buttons = {}
        for look in get_ready_looks():
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            box.append(AakaarLookPicture(look.style))
            box.append(Gtk.Label(label=look.name, css_classes=["caption"], ellipsize=Pango.EllipsizeMode.END))
            button = Gtk.ToggleButton(child=box, tooltip_text=look.purpose, css_classes=["flat", "ready-look"])
            button.update_property([Gtk.AccessibleProperty.LABEL], [look.name])
            button.connect("clicked", self.__on_look_clicked, look)
            self.buttons[look.key] = button
            self.looks.append(button)
        for i in range(len(self.buttons)):
            # The button takes the keyboard
            self.looks.get_child_at_index(i).set_focusable(False)
        self.append(create_field(_("Ready-made looks"), self.looks))

        self.accent = Gtk.ColorDialogButton(dialog=Gtk.ColorDialog(title=_("Main color"), with_alpha=False), hexpand=True)
        self.accent.connect("notify::rgba", lambda b, p: self.__change(accent=to_hex(b.props.rgba)))
        self.append(create_field(
            _("Main color"), self.__with_reset(self.accent, "accent"), _("Important buttons, switches and what is selected")
        ))

        self.header = Gtk.Switch()
        self.header.connect("notify::active", lambda s, p: self.__change(
            header=s.props.active, accent=self.style.accent or (DEFAULT_ACCENT if s.props.active else None)
        ))
        self.append(create_switch_row(_("Bar on top in the main color"), self.header))

        self.font_name = Gtk.Label(ellipsize=Pango.EllipsizeMode.END)
        self.font = Gtk.Button(child=self.font_name, hexpand=True)
        self.font.connect("clicked", self.__on_font_clicked)
        hint = _("It has to be on the computers of others, too")
        self.append(create_field(_("Font"), self.__with_reset(self.font, "font"), hint))

        self.size = Gtk.SpinButton.new_with_range(*SIZES, 1)
        self.size.set_hexpand(True)
        self.size.connect("value-changed", lambda b: self.__change(size=b.get_value()))
        self.append(create_field(_("Text size"), self.__with_reset(self.size, "size")))

        self.corners = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, MAX_CORNERS, 1)
        self.corners.set_draw_value(True)
        self.corners.set_value_pos(Gtk.PositionType.RIGHT)
        self.corners.set_hexpand(True)
        self.corners.connect("value-changed", lambda s: self.__change(corners=round(s.get_value())))
        self.append(create_field(_("Round corners"), self.__with_reset(self.corners, "corners")))

        self.append(create_hint(_("It is written in the styles below, for every screen which uses them.")))
        self.connect("notify::css", lambda o, p: self.__on_css_notify())
        self.connect("unmap", lambda w: self.__later.flush())
        self.__update()

    def __with_reset(self, control, name):
        """The control and a button for what the system has"""
        box = Gtk.Box(spacing=6)
        box.append(control)
        button = Gtk.Button(icon_name="edit-undo-symbolic", tooltip_text=_("As the system"), css_classes=["flat"])
        button.connect("clicked", lambda b: self.__reset(name))
        box.append(button)
        self.resets[name] = button
        return box

    def __reset(self, name):
        changes = {name: None}
        if name == "accent":
            # There is no color for it then
            changes["header"] = False
        self.__change(**changes)
        self.__later.flush()
        self.__update()

    def __on_font_clicked(self, button):
        Gtk.FontDialog(title=_("Choose a font")).choose_family(self.get_root(), None, None, self.__on_font_chosen)

    def __on_font_chosen(self, dialog, result):
        try:
            family = dialog.choose_family_finish(result)
        except Exception:
            # Closed without choosing
            return
        self.__change(font=family.get_name())

    def __on_look_clicked(self, button, look):
        if self.css:
            self.__later.cancel()
            self.style = look.style.copy()
            self.__apply()
        self.__update()

    def __change(self, **changes):
        if self.__updating or self.css is None:
            return
        self.style = self.style.copy(**changes)
        # Sliding is one step
        self.__later.queue()
        self.__update()

    def __apply(self):
        if self.css:
            set_app_style(self.css.project, self.style, self.css)

    def __on_css_notify(self):
        self.__later.flush()
        if self.__handler:
            obj, handler = self.__handler
            obj.disconnect(handler)
            self.__handler = None
        if self.css:
            self.__handler = self.css, self.css.connect("notify::css", lambda o, p: self.__load())
        self.__load()

    def __load(self):
        """From the styles, somebody can also undo or write there"""
        if self.__later.is_waiting:
            return
        self.style = AppStyle()
        if self.css:
            self.style = parse_css(self.css.css)
        self.__update()

    def __update(self):
        self.__updating = True
        style = self.style
        self.accent.set_rgba(parse_color(style.accent or DEFAULT_ACCENT))
        self.header.set_active(style.header)
        self.font_name.set_label(style.font or _("As the system"))
        attributes = Pango.AttrList()
        if style.font:
            attributes.insert(Pango.attr_family_new(style.font))
        self.font_name.set_attributes(attributes)
        name = _("Font: {name}").format(name=self.font_name.get_label())
        self.font.update_property([Gtk.AccessibleProperty.LABEL], [name])
        self.size.set_value(style.size or DEFAULT_SIZE)
        self.corners.set_value(DEFAULT_CORNERS if style.corners is None else style.corners)
        for name, button in self.resets.items():
            button.set_sensitive(getattr(style, name) is not None)
        for look in get_ready_looks():
            self.buttons[look.key].set_active(look.style == style)
        self.__updating = False
