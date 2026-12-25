#!/usr/bin/env python3
#
# Build the pictures of the elements panel, one for every element of get_elements().
#
# They have no text, so they need no fonts and no translations, and only colors which can be
# seen on a light and on a dark background.
#
# SPDX-License-Identifier: LGPL-2.1-only
#

import os

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUT = os.path.join(ROOT, "aakaar", "app", "images", "elements")

WIDTH, HEIGHT = 96, 56
GRAY = "#8d8d96"
ACCENT = "#3584e4"


def box(x, y, w, h, r=4, fill=GRAY, opacity=0.22, stroke=GRAY):
    """An area, with a line around it unless stroke is None"""
    line = f' stroke="{stroke}" stroke-width="1.5"' if stroke else ""
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" fill-opacity="{opacity}"{line}/>'


def full(x, y, w, h, r=4, fill=ACCENT, opacity=1):
    return box(x, y, w, h, r, fill, opacity, None)


def text(x, y, w, h=4, fill=GRAY):
    """A line of text from far away"""
    return full(x, y, w, h, h / 2, fill)


def path(d, stroke=GRAY, width=2, fill="none"):
    return (f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{width}" stroke-linecap="round" '
            f'stroke-linejoin="round"/>')


def circle(x, y, r, fill=GRAY, opacity=1, stroke=None):
    line = f' stroke="{stroke}" stroke-width="1.5"' if stroke else ""
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}" fill-opacity="{opacity}"{line}/>'


def field(*inside):
    return [box(10, 18, 76, 20, 6), *inside]


def window(*inside):
    return [box(16, 6, 64, 44, 6), path("M16 17H80", width=1.5), circle(74, 11.5, 2.2), *inside]


PICTURES = {
    # Layout
    "column": [box(26, 6, 44, 12), box(26, 22, 44, 12), box(26, 38, 44, 12)],
    "row": [box(10, 14, 22, 28), box(37, 14, 22, 28), box(64, 14, 22, 28)],
    "grid": [box(x, y, 22, 20) for y in (7, 30) for x in (10, 37, 64)],
    "paned": [box(10, 8, 26, 40), box(44, 8, 42, 40), path("M40 20V36", ACCENT, 3)],
    "scrolledwindow": [box(18, 6, 60, 44), text(25, 14, 36), text(25, 23, 30), text(25, 32, 36), text(25, 41, 24),
                       full(70, 11, 4, 18, 2)],
    "stack": [box(26, 6, 52, 34), box(20, 11, 52, 34, fill="#9a9aa3", opacity=.35), circle(40, 51, 2),
              circle(48, 51, 2.6, ACCENT), circle(56, 51, 2)],
    "notebook": [box(12, 18, 72, 32), box(12, 7, 24, 11, 3), text(17, 11, 14, fill=ACCENT), text(42, 11, 14),
                 text(64, 11, 14), full(12, 16.5, 24, 2.5, 1)],
    "clamp": [box(8, 8, 80, 40, opacity=.08), box(30, 14, 36, 28), path("M14 28H24M20 24L24 28L20 32", ACCENT),
              path("M82 28H72M76 24L72 28L76 32", ACCENT)],
    # Display
    "label": [text(20, 14, 34, 7), text(20, 28, 56), text(20, 37, 44)],
    "image": [box(24, 8, 48, 40, 6), circle(38, 20, 4.5, ACCENT), path("M27 43L42 30L51 38L60 27L69 37")],
    "listbox": [box(16, 6, 64, 44, 6), full(17, 21, 62, 14, 0), text(23, 12, 30), text(23, 26, 38, fill="#ffffff"),
                text(23, 40, 26)],
    "actionrow": [box(10, 14, 76, 28, 6), text(18, 21, 34), text(18, 31, 24, 3), path("M74 23L79 28L74 33")],
    "progressbar": [text(12, 18, 24), full(12, 30, 72, 7, 3.5, GRAY, .4), full(12, 30, 42, 7, 3.5)],
    "separator": [text(22, 12, 52), path("M10 28H86", ACCENT), text(22, 40, 52)],
    # Input
    "button": [full(18, 15, 60, 26, 8), text(34, 26, 28, fill="#ffffff")],
    "entry": field(text(26, 26, 32), path("M19 23V33", ACCENT)),
    "searchentry": field(circle(22, 27, 4.5, "none", 0, GRAY), path("M25.5 30.5L29 34"), text(36, 26, 32)),
    "passwordentry": field(*[circle(x, 28, 3) for x in (21, 31, 41, 51)], path("M66 28Q72 21 78 28Q72 35 66 28Z", width=1.5),
                           circle(72, 28, 2)),
    "textview": [box(12, 7, 72, 42, 6), text(19, 15, 54), text(19, 24, 48), text(19, 33, 30), path("M53 31V40", ACCENT)],
    "switch": [full(28, 17, 40, 22, 11), circle(57, 28, 8.5, "#ffffff")],
    "checkbutton": [full(18, 19, 18, 18, 5), path("M22.5 28L26 31.5L32 24.5", "#ffffff", 2.5), text(44, 26, 32)],
    "spinbutton": field(text(18, 26, 14), path("M43 18V38M64.5 18V38", width=1.5), path("M49 28H59M70 28H80M75 23V33")),
    "scale": [full(12, 26, 72, 5, 2.5, GRAY, .4), full(12, 26, 40, 5, 2.5), circle(52, 28.5, 9, "#ffffff", 1, GRAY)],
    "dropdown": field(text(18, 26, 34), path("M68 25.5L73 30.5L78 25.5")),
    # Windows and bars
    "window": window(),
    "dialog": [box(8, 5, 80, 46, 6, opacity=.1), box(24, 13, 48, 30, 6, "#9a9aa3", .35), text(31, 19, 34),
               text(34, 25, 28, 3), full(50, 32, 17, 7, 3), box(29, 32, 17, 7, 3, stroke=None, opacity=.6)],
    "headerbar": [box(6, 17, 84, 22, 6), full(11, 22, 15, 12, 4), text(36, 26, 24), circle(72, 28, 3.5), circle(82, 28, 3.5)],
    "preferencesgroup": [text(14, 6, 26, 5), box(14, 16, 68, 34, 6), path("M14 33H82", width=1.5), text(20, 23, 28),
                         text(20, 40, 24), full(64, 20, 13, 8, 4), full(64, 37.5, 13, 8, 4, GRAY, .5)],
    "statuspage": [circle(48, 16, 9, ACCENT, .25, ACCENT), text(30, 31, 36, 5), text(24, 41, 48, 3), text(34, 47, 28, 3)],
}


def main():
    os.makedirs(OUT, exist_ok=True)
    for name, shapes in PICTURES.items():
        with open(os.path.join(OUT, f"{name}.svg"), "w") as fd:
            fd.write(f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
                     f'viewBox="0 0 {WIDTH} {HEIGHT}">\n  ' + "\n  ".join(shapes) + "\n</svg>\n")


if __name__ == "__main__":
    main()
