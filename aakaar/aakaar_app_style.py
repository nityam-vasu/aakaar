#
# Aakaar - Main color, font and round corners of a whole application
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

from gi.repository import Gdk

from . import _
from .aakaar_placement import history_group
from .aakaar_plain_names import get_new_file_name

# These draw everything with their own names for colors
MODERN_LIBRARIES = ["libadwaita", "libadapta"]

MAX_CORNERS = 24
SIZES = (6, 32)

# What is written in the styles, between the first and the last line. The first one has the choices
START = "/* Look of the app:"
END = "/* End of the look of the app */"
BLOCK = re.compile(re.escape(START) + r"(?P<choices>[^*]*)\*/.*?" + re.escape(END) + r"\n?", re.S)
NOTE = "Change it on the Styles page, what is written up to the end of it is replaced then."


class AppStyle:
    """The choices, None is what the system has"""

    FIELDS = ["accent", "header", "font", "size", "corners"]

    def __init__(self, accent=None, header=False, font=None, size=None, corners=None):
        # "#1a5fb4"
        self.accent = accent
        # The bar on top has the main color
        self.header = header
        self.font = font
        # In points
        self.size = size
        # In pixels, 0 is a sharp corner
        self.corners = corners

    def __eq__(self, other):
        return isinstance(other, AppStyle) and all(getattr(self, name) == getattr(other, name) for name in self.FIELDS)

    def __bool__(self):
        return self != AppStyle()

    def copy(self, **changes):
        return AppStyle(**{name: changes.get(name, getattr(self, name)) for name in self.FIELDS})


class ReadyLook:
    def __init__(self, key, name, purpose, **choices):
        self.key = key
        self.name = name
        self.purpose = purpose
        self.style = AppStyle(**choices)


def get_ready_looks():
    """Only with fonts every system has"""
    return [
        ReadyLook("system", _("As the system"), _("The colors and the font people chose for all of their apps")),
        ReadyLook("fresh", _("Fresh"), _("Green and light"), accent="#2a7f62", corners=10),
        ReadyLook("friendly", _("Friendly"), _("Warm, with very round corners"), accent="#c64600", header=True, corners=18),
        ReadyLook("bold", _("Bold"), _("A strong blue bar on top"), accent="#1a4fa3", header=True, corners=6),
        ReadyLook("elegant", _("Elegant"), _("Purple, with a book font"), accent="#813d9c", font="Serif", corners=8),
        ReadyLook("newspaper", _("Newspaper"), _("Dark red, a book font and sharp corners"), accent="#a51d2d", font="Serif",
                  corners=0),
        ReadyLook("terminal", _("Terminal"), _("Every letter is as wide as the others"), accent="#26734d", font="Monospace",
                  size=10, corners=2),
        ReadyLook("easy", _("Easy to read"), _("Larger text and a dark blue"), accent="#1c4f8f", size=14, corners=12),
    ]


# Colors

def get_luminance(rgba):
    """How bright a color is for the eye, from 0 to 1, as in the guidelines for accessible content"""
    def linear(value):
        return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4

    return 0.2126 * linear(rgba.red) + 0.7152 * linear(rgba.green) + 0.0722 * linear(rgba.blue)


def get_contrast(one, other):
    """From 1, the same, to 21, black on white. Text needs 4.5"""
    light, dark = sorted([get_luminance(one), get_luminance(other)], reverse=True)
    return (light + 0.05) / (dark + 0.05)


def parse_color(text):
    rgba = Gdk.RGBA()
    return rgba if text and rgba.parse(text) else None


def to_hex(rgba):
    return "#" + "".join(f"{round(value * 255):02x}" for value in (rgba.red, rgba.green, rgba.blue))


def get_text_color(background):
    """What can be read on a color"""
    rgba = parse_color(background)
    white, black = parse_color("#ffffff"), parse_color("#000000")
    # White is what people expect on a strong color, also on the blue of the system. It is bold in buttons
    contrast = get_contrast(rgba, white)
    return "#ffffff" if contrast >= 3.5 or contrast >= get_contrast(rgba, black) else "#000000"


# Styles

def _get_color_rules(accent, is_modern):
    text = get_text_color(accent)
    if is_modern:
        return [
            f"@define-color accent_bg_color {accent};",
            f"@define-color accent_fg_color {text};",
            # On the background of a window it has to be darker, or lighter when that is dark
            f"@define-color accent_color mix({accent}, @window_fg_color, 0.25);",
        ]
    return [
        "button.suggested-action, switch:checked, check:checked, radio:checked, progressbar progress,"
        f" scale highlight, row:selected, selection {{\n  background-color: {accent};\n  background-image: none;\n"
        f"  border-color: shade({accent}, 0.8);\n  color: {text};\n}}",
        f"button.suggested-action label {{\n  color: {text};\n}}",
        f"switch:checked slider {{\n  border-color: shade({accent}, 0.8);\n}}",
        f"button.link, link {{\n  color: mix({accent}, @theme_fg_color, 0.25);\n}}",
    ]


def _get_header_rules(accent, is_modern):
    text = get_text_color(accent)
    rules = [f"headerbar {{\n  background: {accent};\n  color: {text};\n}}"]
    if not is_modern:
        rules.append(
            "headerbar button:not(.suggested-action):not(.destructive-action):not(.titlebutton) {\n"
            f"  background: alpha({text}, 0.15);\n  border-color: transparent;\n  box-shadow: none;\n  color: {text};\n"
            "  text-shadow: none;\n  -gtk-icon-shadow: none;\n}"
        )
        # The ones of the window have no edges
        rules.append(
            "headerbar windowcontrols > button:not(.suggested-action):not(.destructive-action):not(.titlebutton),\n"
            f"headerbar button.titlebutton {{\n  background: none;\n  color: {text};\n"
            "  text-shadow: none;\n  -gtk-icon-shadow: none;\n}"
        )
    return rules


def _get_corner_rules(corners, is_modern):
    size = f"{corners}px" if corners else "0"
    # Round on purpose, or a part of something else
    # The rules for linked ones need it, too, the longer one wins
    alone = ":not(.circular):not(.pill):not(.titlebutton):not(.up):not(.down)"
    rules = [
        f"button{alone}, entry, spinbutton, frame > border, .card, .boxed-list {{\n  border-radius: {size};\n}}",
        "windowcontrols > button {\n  border-radius: 100px;\n}",
        f".linked > button{alone}:not(:only-child) {{\n  border-radius: 0;\n}}",
    ]
    if corners:
        rules += [
            f".linked:not(.vertical) > button{alone}:first-child:not(:only-child):dir(ltr),\n"
            f".linked:not(.vertical) > button{alone}:last-child:not(:only-child):dir(rtl) {{\n  border-radius: {size} 0 0 {size};\n}}",
            f".linked:not(.vertical) > button{alone}:last-child:not(:only-child):dir(ltr),\n"
            f".linked:not(.vertical) > button{alone}:first-child:not(:only-child):dir(rtl) {{\n  border-radius: 0 {size} {size} 0;\n}}",
            f".linked.vertical > button{alone}:first-child:not(:only-child) {{\n  border-radius: {size} {size} 0 0;\n}}",
            f".linked.vertical > button{alone}:last-child:not(:only-child) {{\n  border-radius: 0 0 {size} {size};\n}}",
        ]
    if is_modern:
        rules += [
            f".boxed-list > row:first-child {{\n  border-top-left-radius: {size};\n  border-top-right-radius: {size};\n}}",
            f".boxed-list > row:last-child {{\n  border-bottom-left-radius: {size};\n"
            f"  border-bottom-right-radius: {size};\n}}",
        ]
    return rules


def create_css(style, is_modern):
    """The part of the styles for the choices, an empty text if there are none"""
    if not style:
        return ""

    choices, rules = [], []
    if style.accent:
        choices.append(f"color {style.accent}")
        rules += _get_color_rules(style.accent, is_modern)
        if style.header:
            choices.append("bar in this color")
            rules += _get_header_rules(style.accent, is_modern)
    if style.font or style.size:
        lines = []
        if style.font:
            choices.append(f"font {style.font}")
            name = style.font.replace("\\", "").replace('"', "")
            lines.append(f'  font-family: "{name}";\n')
        if style.size:
            choices.append(f"size {style.size:g}")
            lines.append(f"  font-size: {style.size:g}pt;\n")
        rules.append(f"window {{\n{''.join(lines)}}}")
    if style.corners is not None:
        choices.append(f"corners {style.corners}")
        rules += _get_corner_rules(style.corners, is_modern)

    return "\n".join([f"{START} {'; '.join(choices)}.", f"   {NOTE} */", *rules, END]) + "\n"


def parse_css(css):
    """The choices which are written in styles"""
    style = AppStyle()
    match = BLOCK.search(css or "")
    if match is None:
        return style

    def find(pattern):
        found = re.search(pattern, match["choices"])
        return found[1].strip() if found else None

    if (accent := find(r"\bcolor (#[0-9a-fA-F]{6})\b")):
        style.accent = accent.lower()
        style.header = "bar in this color" in match["choices"]
    style.font = find(r"\bfont ([^;\n]+?)(?:;|\.\s*\n)")
    if size := find(r"\bsize ([\d.]+?)(?:;|\.\s*\n)"):
        style.size = float(size)
    if corners := find(r"\bcorners (\d+)"):
        style.corners = min(int(corners), 100)
    return style


def replace_color(css, start, end, text):
    """The styles with another color at a place. The main color is in more places, and in the choices"""
    block = BLOCK.search(css)
    if block and block.start() <= start < block.end():
        style = parse_css(css)
        rgba, old = parse_color(text), parse_color(css[start:end])
        if rgba and old and style.accent and to_hex(old) == style.accent:
            modern = "accent_bg_color" in block[0]
            return css[:block.start()] + create_css(style.copy(accent=to_hex(rgba)), modern) + css[block.end():]
    return css[:start] + text + css[end:]


# Projects

def is_modern(project):
    libraries = [project.library_info.get(name, None) for name in MODERN_LIBRARIES]
    return any(library and library.enabled for library in libraries)


def get_style_file(project):
    """The styles with the look of the app, or the ones it would be written to. None if there are no styles for every screen"""
    providers = project.get_css_providers()
    found = next((css for css in providers if BLOCK.search(css.css or "")), None)
    return found or next((css for css in providers if css.is_global), None)


def get_app_style(project):
    css = get_style_file(project)
    return parse_css(css.css) if css else AppStyle()


def set_app_style(project, style, css=None):
    """Write the choices to css, or to the styles which are used in every screen. Returns the styles, None if nothing changed"""
    css = css or get_style_file(project)
    old = css.css or "" if css else ""
    block = create_css(style, is_modern(project))

    if BLOCK.search(old):
        new = BLOCK.sub(lambda match: block, old, count=1)
    else:
        # Before everything else, what somebody wrote is stronger
        new = f"{block}\n{old}" if block and old.strip() else block or old
    if new == old:
        return None

    with history_group(project, _("Change the look of the app")):
        if css is None:
            filename = get_new_file_name(project, "style", ".css")
            css = project.add_css()
            css.filename = filename
        css.css = new
    return css
