#!/usr/bin/env python3
#
# Write the placeholder logos and icons used until Aakaar has its final artwork.
# Letters are drawn as strokes so no font is needed.
#
# SPDX-License-Identifier: LGPL-2.1-only
#

import os

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
ICONS = "data/icons/hicolor"
APP_ID = "io.github.nityam_vasu.Aakaar"

# Letter shapes on a 100 units high grid: (width, path)
LETTERS = {
    "A": (70, "M0 100 L35 0 L70 100 M14 62 H56"),
    "K": (60, "M0 0 V100 M58 0 L0 62 M22 40 L60 100"),
    "R": (60, "M0 100 V0 H32 C68 0 68 52 32 52 H0 M30 52 L60 100"),
}


def svg(width, height, body):
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}">\n{body}\n</svg>\n')


def wordmark(color, word="AAKAAR", gap=32, margin=12):
    paths, x = [], margin
    for letter in word:
        width, path = LETTERS[letter]
        paths.append(f'    <path transform="translate({x} {margin})" d="{path}"/>')
        x += width + gap
    group = (f'  <g fill="none" stroke="{color}" stroke-width="12" stroke-linecap="round" '
             'stroke-linejoin="round">\n' + "\n".join(paths) + "\n  </g>")
    return svg(x - gap + margin, 100 + 2 * margin, group)


def letter_a(x, y, scale, color, width):
    return (f'  <path transform="translate({x} {y}) scale({scale})" d="{LETTERS["A"][1]}" fill="none" '
            f'stroke="{color}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"/>')


def main():
    files = {
        "cambalache/app/images/logo.svg": wordmark("#242e31"),
        "cambalache/app/images/logo-dark.svg": wordmark("#f6f5f4"),
        "cambalache/app/images/logo-horizontal.svg": wordmark("#3584e4"),
        f"{ICONS}/scalable/apps/{APP_ID}.svg": svg(
            128, 128,
            '  <rect x="8" y="8" width="112" height="112" rx="24" fill="#3584e4"/>\n'
            + letter_a(36.5, 32, 0.787, "#ffffff", 15)
        ),
        f"{ICONS}/scalable/mimetypes/{APP_ID}.mime.svg": svg(
            128, 128,
            '  <path d="M24 8 H80 L108 36 V112 Q108 120 100 120 H28 Q20 120 20 112 V16 Q20 8 28 8 Z" '
            'fill="#ffffff" stroke="#3584e4" stroke-width="6" stroke-linejoin="round"/>\n'
            + letter_a(43, 50, 0.6, "#3584e4", 16)
        ),
        # Symbolic icons are recolored by GTK, use filled shapes only
        f"{ICONS}/symbolic/apps/{APP_ID}-symbolic.svg": svg(
            16, 16,
            '  <path fill="#222222" d="M6.8 1 H9.2 L15 15 H12.6 L11.4 12 H4.6 L3.4 15 H1 Z '
            'M5.4 10 H10.6 L8 3.6 Z" fill-rule="evenodd"/>'
        ),
    }

    for path, content in files.items():
        with open(os.path.join(ROOT, path), "w") as fd:
            fd.write(content)
        print(path)


if __name__ == "__main__":
    main()
