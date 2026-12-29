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


def setting(*inside, name=26):
    """A row of a settings page"""
    return [box(8, 15, 80, 26, 6), text(15, 26, name), *inside]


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
    "carousel": [box(28, 8, 40, 32), box(-14, 11, 34, 26, opacity=.12), box(76, 11, 34, 26, opacity=.12), circle(40, 49, 2),
                 circle(48, 49, 2.6, ACCENT), circle(56, 49, 2)],
    "frame": [path("M34 12H76Q80 12 80 16V44Q80 48 76 48H20Q16 48 16 44V16Q16 12 20 12H22", width=1.5), text(25, 10, 6),
              text(26, 24, 44), text(26, 33, 32)],
    "expander": [path("M18 12L23 17L28 12", ACCENT, 2.5), text(35, 13, 34), box(18, 25, 60, 24)],
    "flowbox": [box(10, 6, 24, 19), box(38, 6, 18, 19), box(60, 6, 26, 19), box(10, 30, 18, 19), box(32, 30, 28, 19)],
    # Display
    "picture": [box(8, 5, 80, 46, 6), circle(28, 18, 5, ACCENT), path("M11 45L33 27L48 40L64 23L85 42")],
    "video": [box(12, 6, 72, 44, 6), circle(48, 25, 11, ACCENT), path("M45 20L53 25L45 30Z", "#ffffff", 1.5, "#ffffff"),
              full(20, 42, 56, 3, 1.5, GRAY, .4), full(20, 42, 22, 3, 1.5)],
    "shumatesimplemap": [box(12, 6, 72, 44, 6), path("M12 38L34 26L52 34L84 16M34 26L28 6M52 34L58 50", width=1.5),
                         path("M57 31Q47 21 47 16A10 10 0 0 1 67 16Q67 21 57 31Z", ACCENT, 1.5, ACCENT),
                         circle(57, 16, 3.5, "#ffffff")],
    "avatar": [circle(48, 28, 21, GRAY, .22, GRAY), circle(48, 22, 7), path("M34.5 41Q36 32 48 32Q60 32 61.5 41Z", fill=GRAY)],
    "levelbar": [full(x, 22, 13, 12, 3, ACCENT if i < 3 else GRAY, 1 if i < 3 else .4) for i, x in
                 enumerate((11, 27, 43, 59, 75))],
    "spinner": [circle(48, 28, 15, "none", 0, GRAY), path("M48 13A15 15 0 0 1 63 28", ACCENT, 4)],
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
    "sourceview": [box(12, 7, 72, 42, 6), path("M26 7V49", width=1.5), text(17, 15, 4), text(17, 24, 4), text(17, 33, 4),
                   text(32, 15, 16, fill=ACCENT), text(51, 15, 22), text(38, 24, 32), text(38, 33, 12, fill=ACCENT),
                   text(53, 33, 18)],
    "vteterminal": [box(12, 7, 72, 42, 6, opacity=.4), path("M20 17L26 22L20 27", ACCENT, 2.5), text(32, 25, 14),
                    text(20, 35, 30)],
    "switch": [full(28, 17, 40, 22, 11), circle(57, 28, 8.5, "#ffffff")],
    "checkbutton": [full(18, 19, 18, 18, 5), path("M22.5 28L26 31.5L32 24.5", "#ffffff", 2.5), text(44, 26, 32)],
    "spinbutton": field(text(18, 26, 14), path("M43 18V38M64.5 18V38", width=1.5), path("M49 28H59M70 28H80M75 23V33")),
    "scale": [full(12, 26, 72, 5, 2.5, GRAY, .4), full(12, 26, 40, 5, 2.5), circle(52, 28.5, 9, "#ffffff", 1, GRAY)],
    "dropdown": field(text(18, 26, 34), path("M68 25.5L73 30.5L78 25.5")),
    "calendar": [box(20, 7, 56, 43, 6), path("M20 19H76", width=1.5), text(38, 11.5, 20),
                 *[circle(x, y, 2.2) for y in (26, 34, 42) for x in (29, 38.5, 48, 57.5, 67) if (x, y) != (48, 34)],
                 circle(48, 34, 5, ACCENT)],
    # Actions
    "togglebutton": [full(18, 15, 60, 26, 8, opacity=.3), box(18, 15, 60, 26, 8, "none", 0, ACCENT), text(34, 26, 28, fill=ACCENT)],
    "menubutton": [box(34, 4, 28, 18, 5), path("M43 10H53M43 13H53M43 16H53", width=1.5), box(24, 27, 48, 25, 5),
                   text(31, 33, 30, fill=ACCENT), text(31, 42, 24)],
    "splitbutton": [full(12, 15, 72, 26, 8), text(24, 26, 26, fill="#ffffff"), path("M62 18V38", "#ffffff", 1),
                    path("M68.5 26L73 30.5L77.5 26", "#ffffff")],
    "linkbutton": [text(18, 23, 46, 5, ACCENT), full(18, 32, 46, 1.5, 0), path("M72 32L80 24M74 23H81V30", ACCENT)],
    "filechooserbutton": [path("M22 44V13Q22 10 25 10H38L43 15H71Q74 15 74 18V44Q74 47 71 47H25Q22 47 22 44Z", width=1.5),
                          path("M48 41V26M41.5 31.5L48 25L54.5 31.5", ACCENT, 2.5)],
    "colordialogbutton": [box(20, 13, 56, 30, 7), full(25, 18, 46, 20, 4), full(25, 18, 15.3, 20, 4, "#e5a50a"),
                          full(40.3, 18, 15.3, 20, 0, "#33b06f")],
    "fontdialogbutton": [box(14, 13, 68, 30, 7), path("M22 36L29 20L36 36M24.5 31H33.5", ACCENT, 2.5), text(45, 26, 28)],
    # Settings
    "switchrow": setting(full(62, 21.5, 20, 13, 6.5), circle(75.5, 28, 4.8, "#ffffff")),
    "comborow": setting(text(56, 26, 14, fill=ACCENT), path("M75 26L78.5 29.5L82 26"), name=24),
    "entryrow": [box(8, 13, 80, 30, 6), text(15, 19, 18, 3), text(15, 30, 36), path("M56 27V38", ACCENT)],
    "passwordentryrow": [box(8, 13, 80, 30, 6), text(15, 19, 22, 3), *[circle(x, 33, 2.6) for x in (18, 26, 34, 42)],
                         path("M66 28Q72 21 78 28Q72 35 66 28Z", width=1.5), circle(72, 28, 2)],
    "spinrow": setting(path("M56 28H63M74 28H82M78 24V32", ACCENT), text(66, 27, 4, 3), name=28),
    "expanderrow": [box(8, 5, 80, 46, 6), text(15, 12, 32), path("M74 12L78 16L82 12", ACCENT), path("M8 22H88M20 36H88", width=1),
                    text(22, 27, 30), text(22, 42, 24)],
    "buttonrow": [box(8, 15, 80, 26, 6), text(31, 26, 34, fill=ACCENT)],
    "preferencespage": [text(18, 4, 22), box(18, 11, 56, 15, 4), path("M18 18.5H74", width=1), text(18, 31, 28),
                        box(18, 38, 56, 15, 4), path("M18 45.5H74", width=1), full(80, 6, 4, 20, 2)],
    "preferencesdialog": window(text(24, 9.5, 20), box(24, 22, 48, 22, 4), path("M24 33H72", width=1), text(29, 26, 18, 3),
                                text(29, 37, 14, 3), full(59, 24.5, 9, 6, 3), full(59, 35.5, 9, 6, 3, GRAY, .5)),
    # Windows and bars
    "alertdialog": [box(16, 6, 64, 44, 8, "#9a9aa3", .35), text(33, 13, 30, 5), text(27, 23, 42, 3), text(33, 29, 30, 3),
                    path("M16 37H80M48 37V50", width=1), text(25, 42, 14), text(57, 42, 14, fill=ACCENT)],
    "aboutdialog": [box(22, 4, 52, 48, 6), full(40, 10, 16, 16, 5), text(34, 31, 28, 5), text(39, 40, 18, 3), text(42, 46, 12, 3)],
    "actionbar": [box(16, 6, 64, 44, 6), path("M16 38H80", width=1.5), full(21, 41, 12, 6, 2), full(63, 41, 12, 6, 2, GRAY),
                  text(41, 42, 14)],
    "banner": [box(8, 16, 80, 24, 6, ACCENT, .25, ACCENT), text(16, 26, 34, fill=ACCENT), full(66, 22, 15, 12, 4)],
    "toolbarview": [box(16, 5, 64, 46, 6), full(17, 6, 62, 9, 3), full(17, 41, 62, 9, 3), text(28, 23, 40), text(28, 31, 28)],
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
