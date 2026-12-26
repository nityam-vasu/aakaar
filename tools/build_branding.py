#!/usr/bin/env python3
#
# Build Aakaar's brand artwork: the wordmarks, the README banner and the app,
# MIME and symbolic icons.
#
# Lettering is stored as paths so regenerating the artwork needs no fonts.
#
# SPDX-License-Identifier: LGPL-2.1-only
#

import math
import os

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
ICONS = "data/icons/hicolor"
APP_ID = "io.github.nityam_vasu.Aakaar"

INK = "#3d3846"
INK_DARK = "#f6f5f4"
ACCENT = "#3584e4"

def svg(width, height, body):
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}">\n'
            f'  <title>Aakaar</title>\n{body}\n</svg>\n')


# ----------------------------------------------------------------------------
# README banner (slate hero: compass mark + name + subtitle).
# ----------------------------------------------------------------------------

BANNER_TEXT = {
        "name": {
            "bbox": (0.00, -76.00, 385.50, 77.00),
            "d": "m 152.7,200 -5.2,-17 h -26 l -5.2,17 H 100 l 25.2,-71.7 h 18.5 L 169,200 Z m -14,-46.3 q -0.5,-1.7 -1.3,-4.3 -0.8,-2.6 -1.6,-5.3 -0.8,-2.7 -1.3,-4.7 -0.5,2 -1.4,5 -0.8,2.9 -1.6,5.6 -0.7,2.6 -1.1,3.7 l -5.1,16.6 h 18.6 z m 66.50005,-9.4 q 11,0 16.8,4.8 5.9,4.7 5.9,14.5 V 200 h -10.4 l -2.9,-7.4 h -0.4 q -3.5,4.4 -7.4,6.4 -3.9,2 -10.7,2 -7.3,0 -12.1,-4.2 -4.8,-4.3 -4.8,-13.1 0,-8.7 6.1,-12.8 6.1,-4.2 18.3,-4.6 l 9.5,-0.3 v -2.4 q 0,-4.3 -2.3,-6.3 -2.2,-2 -6.2,-2 -4,0 -7.8,1.2 -3.8,1.1 -7.6,2.8 l -4.9,-10.1 q 4.4,-2.3 9.7,-3.6 5.4,-1.3 11.2,-1.3 z m 2.1,30.6 q -7.2,0.2 -10,2.6 -2.8,2.4 -2.8,6.3 0,3.4 2,4.9 2,1.4 5.2,1.4 4.8,0 8.1,-2.8 3.3,-2.9 3.3,-8.1 v -4.5 z m 56.8,-16.9 q 0,3.1 -0.3,6.2 -0.2,3 -0.5,6.1 h 0.2 q 1.5,-2.1 3.1,-4.2 1.6,-2.2 3.4,-4.1 l 15.3,-16.6 h 16.8 l -21.7,23.7 23,30.9 h -17.2 l -15.7,-22.1 -6.4,5.1 v 17 h -14.9 v -76 h 14.9 z m 75.5001,-13.7 q 11,0 16.8,4.8 5.9,4.7 5.9,14.5 V 200 h -10.4 l -2.9,-7.4 h -0.4 q -3.5,4.4 -7.4,6.4 -3.9,2 -10.7,2 -7.3,0 -12.1,-4.2 -4.8,-4.3 -4.8,-13.1 0,-8.7 6.1,-12.8 6.1,-4.2 18.3,-4.6 l 9.5,-0.3 v -2.4 q 0,-4.3 -2.3,-6.3 -2.2,-2 -6.2,-2 -4,0 -7.8,1.2 -3.8,1.1 -7.6,2.8 l -4.9,-10.1 q 4.4,-2.3 9.7,-3.6 5.4,-1.3 11.2,-1.3 z m 2.1,30.6 q -7.2,0.2 -10,2.6 -2.8,2.4 -2.8,6.3 0,3.4 2,4.9 2,1.4 5.2,1.4 4.8,0 8.1,-2.8 3.3,-2.9 3.3,-8.1 v -4.5 z m 64.30002,-30.6 q 11,0 16.8,4.8 5.9,4.7 5.9,14.5 V 200 h -10.4 l -2.9,-7.4 h -0.4 q -3.5,4.4 -7.4,6.4 -3.9,2 -10.7,2 -7.3,0 -12.1,-4.2 -4.8,-4.3 -4.8,-13.1 0,-8.7 6.1,-12.8 6.1,-4.2 18.3,-4.6 l 9.5,-0.3 v -2.4 q 0,-4.3 -2.3,-6.3 -2.2,-2 -6.2,-2 -4,0 -7.8,1.2 -3.8,1.1 -7.6,2.8 l -4.9,-10.1 q 4.4,-2.3 9.7,-3.6 5.4,-1.3 11.2,-1.3 z m 2.1,30.6 q -7.2,0.2 -10,2.6 -2.8,2.4 -2.8,6.3 0,3.4 2,4.9 2,1.4 5.2,1.4 4.8,0 8.1,-2.8 3.3,-2.9 3.3,-8.1 v -4.5 z m 72.39999,-30.5 q 1.1,0 2.6,0.1 1.5,0.1 2.4,0.3 l -1.1,14 q -0.7,-0.2 -2.1,-0.3 -1.3,-0.2 -2.3,-0.2 -3.8,0 -7.3,1.4 -3.5,1.3 -5.7,4.3 -2.1,3 -2.1,8.2 V 200 h -14.9 v -54.6 h 11.3 l 2.2,9.2 h 0.7 q 2.4,-4.2 6.6,-7.2 4.2,-3 9.7,-3 z",
        },
        "sub": {
            "bbox": (0.00, -76.50, 1777.90, 77.50),
            "d": "m 154.5,200 -8.6,-22.1 H 117.6 L 109.1,200 H 100 l 27.9,-71.7 h 8.1 l 27.8,71.7 z m -19.3,-51.7 q -0.3,-0.8 -1,-2.9 -0.7,-2.1 -1.4,-4.3 -0.6,-2.3 -1,-3.5 -0.7,3.1 -1.6,6.1 -0.9,2.9 -1.5,4.6 l -8.1,21.6 h 22.6 z m 79.00002,51.7 -20.3,-53.6 h 9.4 l 11.4,31.6 q 0.8,2.2 1.7,4.9 0.9,2.7 1.6,5.2 0.7,2.4 1,4.1 h 0.4 q 0.4,-1.7 1.1,-4.2 0.8,-2.5 1.7,-5.2 1,-2.7 1.7,-4.8 l 11.4,-31.6 h 9.4 l -20.4,53.6 z m 45.49993,-73.7 q 2,0 3.5,1.4 1.6,1.3 1.6,4.2 0,2.8 -1.6,4.2 -1.5,1.4 -3.5,1.4 -2.2,0 -3.7,-1.4 -1.5,-1.4 -1.5,-4.2 0,-2.9 1.5,-4.2 1.5,-1.4 3.7,-1.4 z m 4.3,20.1 V 200 h -8.8 v -53.6 z m 53.89996,38.8 q 0,7.8 -5.8,11.8 -5.8,4 -15.6,4 -5.6,0 -9.7,-0.9 -4,-0.9 -7.1,-2.5 v -8 q 3.2,1.6 7.7,3 4.6,1.3 9.3,1.3 6.7,0 9.7,-2.1 3,-2.2 3,-5.8 0,-2 -1.1,-3.6 -1.1,-1.6 -4,-3.2 -2.8,-1.6 -8.1,-3.6 -5.2,-2 -8.9,-4 -3.7,-2 -5.7,-4.8 -2,-2.8 -2,-7.2 0,-6.8 5.5,-10.5 5.6,-3.7 14.6,-3.7 4.9,0 9.1,1 4.3,0.9 8,2.6 l -3,7 q -3.4,-1.4 -7.1,-2.4 -3.7,-1 -7.6,-1 -5.4,0 -8.3,1.8 -2.8,1.7 -2.8,4.7 0,2.2 1.3,3.8 1.3,1.5 4.3,3 3.1,1.4 8.2,3.4 5.1,1.9 8.7,3.9 3.6,2 5.5,4.9 1.9,2.8 1.9,7.1 z M 377.6999,146.4 V 200 h -7.2 l -1.3,-7.1 h -0.4 q -2.6,4.2 -7.2,6.2 -4.6,1.9 -9.8,1.9 -9.7,0 -14.6,-4.6 -4.9,-4.7 -4.9,-14.9 v -35.1 h 8.9 v 34.5 q 0,12.8 11.9,12.8 8.9,0 12.3,-5 3.5,-5 3.5,-14.4 v -27.9 z m 39.30002,-0.9 q 9.8,0 14.5,4.3 4.7,4.3 4.7,13.7 V 200 h -6.4 l -1.7,-7.6 h -0.4 q -3.5,4.4 -7.4,6.5 -3.8,2.1 -10.6,2.1 -7.3,0 -12.1,-3.8 -4.8,-3.9 -4.8,-12.1 0,-8 6.3,-12.3 6.3,-4.4 19.4,-4.8 l 9.1,-0.3 v -3.2 q 0,-6.7 -2.9,-9.3 -2.9,-2.6 -8.2,-2.6 -4.2,0 -8,1.3 -3.8,1.2 -7.1,2.8 l -2.7,-6.6 q 3.5,-1.9 8.3,-3.2 4.8,-1.4 10,-1.4 z m 2.6,28.6 q -10,0.4 -13.9,3.2 -3.8,2.8 -3.8,7.9 0,4.5 2.7,6.6 2.8,2.1 7.1,2.1 6.8,0 11.3,-3.7 4.5,-3.8 4.5,-11.6 v -4.8 z m 44.00007,25.9 h -8.8 v -76 h 8.8 z m 102.49999,-25.2 q 0,7.4 -3,13.4 -3,5.9 -9.2,9.4 -6.1,3.4 -15.6,3.4 -13.3,0 -20.3,-7.2 -6.9,-7.3 -6.9,-19.2 v -46 h 9 v 46.3 q 0,8.7 4.6,13.5 4.7,4.8 14.1,4.8 9.7,0 14,-5.1 4.4,-5.2 4.4,-13.3 v -46.2 h 8.9 z m 40.90006,25.2 h -25.8 v -5.2 l 8.4,-1.9 v -57.1 l -8.4,-2 v -5.2 h 25.8 v 5.2 l -8.4,2 v 57.1 l 8.4,1.9 z m 51.40012,-57.5 q 0,3.4 -0.2,6.4 -0.1,2.9 -0.3,4.6 h 0.5 q 2.3,-3.4 6.3,-5.7 4,-2.3 10.3,-2.3 10,0 16,7 6.1,6.9 6.1,20.7 0,13.8 -6.1,20.8 -6.1,7 -16,7 -6.3,0 -10.3,-2.3 -4,-2.3 -6.3,-5.5 h -0.7 l -1.8,6.8 h -6.3 v -76 h 8.8 z m 15.1,10.3 q -8.5,0 -11.8,4.9 -3.3,4.9 -3.3,15.2 v 0.4 q 0,9.9 3.2,15.2 3.3,5.2 12.1,5.2 7.2,0 10.7,-5.3 3.6,-5.3 3.6,-15.3 0,-20.3 -14.5,-20.3 z m 84.39994,-6.4 V 200 h -7.2 l -1.3,-7.1 h -0.4 q -2.6,4.2 -7.2,6.2 -4.6,1.9 -9.8,1.9 -9.7,0 -14.6,-4.6 -4.9,-4.7 -4.9,-14.9 v -35.1 h 8.9 v 34.5 q 0,12.8 11.9,12.8 8.9,0 12.3,-5 3.5,-5 3.5,-14.4 v -27.9 z m 23.50005,-20.1 q 2,0 3.5,1.4 1.6,1.3 1.6,4.2 0,2.8 -1.6,4.2 -1.5,1.4 -3.5,1.4 -2.2,0 -3.7,-1.4 -1.5,-1.4 -1.5,-4.2 0,-2.9 1.5,-4.2 1.5,-1.4 3.7,-1.4 z m 4.3,20.1 V 200 h -8.8 v -53.6 z m 27.79992,53.6 h -8.8 v -76 h 8.8 z M 851.5,201 q -10,0 -16,-6.9 -6,-7 -6,-20.8 0,-13.8 6,-20.8 6.1,-7.1 16.1,-7.1 6.2,0 10.1,2.3 4,2.3 6.5,5.6 h 0.6 q -0.1,-1.3 -0.4,-3.8 -0.2,-2.6 -0.2,-4.1 V 124 h 8.8 v 76 h -7.1 l -1.3,-7.2 h -0.4 q -2.4,3.4 -6.4,5.8 -4,2.4 -10.3,2.4 z m 1.4,-7.3 q 8.5,0 11.9,-4.6 3.5,-4.7 3.5,-14.1 v -1.6 q 0,-10 -3.3,-15.3 -3.3,-5.4 -12.2,-5.4 -7.1,0 -10.7,5.7 -3.5,5.6 -3.5,15.1 0,9.6 3.5,14.9 3.6,5.3 10.8,5.3 z m 63.8,-48.3 q 6.9,0 11.8,3 5,3 7.6,8.5 2.7,5.4 2.7,12.7 v 5.3 h -36.7 q 0.2,9.1 4.6,13.9 4.5,4.7 12.5,4.7 5.1,0 9,-0.9 4,-1 8.2,-2.8 v 7.7 q -4.1,1.8 -8.1,2.6 -4,0.9 -9.5,0.9 -7.6,0 -13.5,-3.1 -5.8,-3.1 -9.1,-9.2 -3.2,-6.2 -3.2,-15.1 0,-8.8 2.9,-15.1 3,-6.3 8.3,-9.7 5.4,-3.4 12.5,-3.4 z m -0.1,7.2 q -6.3,0 -10,4.1 -3.6,4 -4.3,11.2 h 27.3 q -0.1,-6.8 -3.2,-11 -3.1,-4.3 -9.8,-4.3 z m 62.7999,-7.2 q 1.5,0 3.2,0.2 1.8,0.1 3.1,0.4 l -1.1,8.1 q -1.3,-0.3 -2.9,-0.5 -1.5,-0.2 -2.9,-0.2 -4.1,0 -7.7,2.3 -3.6,2.2 -5.8,6.3 -2.1,4 -2.1,9.4 V 200 h -8.8 v -53.6 h 7.2 l 1,9.8 h 0.4 q 2.6,-4.4 6.7,-7.6 4.1,-3.2 9.7,-3.2 z m 71.0001,7.8 h -13.5 V 200 h -8.8 v -46.8 h -9.4 v -4.1 l 9.4,-3 V 143 q 0,-10.4 4.6,-14.9 4.6,-4.6 12.8,-4.6 3.2,0 5.8,0.6 2.7,0.5 4.6,1.2 l -2.3,6.9 q -1.6,-0.5 -3.7,-1 -2.1,-0.5 -4.3,-0.5 -4.4,0 -6.6,3 -2.1,2.9 -2.1,9.2 v 3.5 h 13.5 z m 58.2999,19.9 q 0,13.3 -6.8,20.6 -6.7,7.3 -18.2,7.3 -7.1,0 -12.7,-3.2 -5.5,-3.3 -8.7,-9.5 -3.2,-6.3 -3.2,-15.2 0,-13.3 6.7,-20.5 6.7,-7.2 18.2,-7.2 7.3,0 12.8,3.3 5.6,3.2 8.7,9.4 3.2,6.1 3.2,15 z m -40.5,0 q 0,9.5 3.7,15.1 3.8,5.5 12,5.5 8.1,0 11.9,-5.5 3.8,-5.6 3.8,-15.1 0,-9.5 -3.8,-14.9 -3.8,-5.4 -12,-5.4 -8.2,0 -11.9,5.4 -3.7,5.4 -3.7,14.9 z m 81.4,-27.7 q 1.5,0 3.2,0.2 1.8,0.1 3.1,0.4 l -1.1,8.1 q -1.3,-0.3 -2.9,-0.5 -1.5,-0.2 -2.9,-0.2 -4.1,0 -7.7,2.3 -3.6,2.2 -5.8,6.3 -2.1,4 -2.1,9.4 V 200 h -8.8 v -53.6 h 7.2 l 1,9.8 h 0.4 q 2.6,-4.4 6.7,-7.6 4.1,-3.2 9.7,-3.2 z m 78.5,16.9 h 24.7 v 35 q -5.8,1.9 -11.7,2.8 -5.9,0.9 -13.4,0.9 -11.1,0 -18.7,-4.4 -7.6,-4.5 -11.6,-12.7 -3.9,-8.3 -3.9,-19.6 0,-11.2 4.4,-19.4 4.4,-8.2 12.6,-12.7 8.3,-4.6 20,-4.6 6,0 11.3,1.1 5.4,1.1 10,3.1 l -3.4,7.8 q -3.8,-1.7 -8.6,-2.9 -4.7,-1.2 -9.8,-1.2 -12.8,0 -20,7.7 -7.1,7.7 -7.1,21.1 0,8.5 2.7,15.1 2.8,6.5 8.7,10.2 5.9,3.6 15.5,3.6 4.7,0 8,-0.5 3.3,-0.5 6,-1.2 v -21.2 h -15.7 z M 1294.5,200 h -9 v -63.5 h -22.3 v -7.9 h 53.5 v 7.9 h -22.2 z m 87.1999,0 h -10.6 l -25.3,-34.1 -7.3,6.4 V 200 h -9 v -71.4 h 9 v 35.2 q 3,-3.4 6.1,-6.8 3.1,-3.4 6.2,-6.8 l 19.3,-21.6 h 10.5 l -28.3,31.1 z M 1466.9,183.8 h -10.4 V 200 h -8.5 v -16.2 h -34.2 v -7.5 l 33.6,-48.1 h 9.1 v 47.7 h 10.4 z M 1448,153.4 q 0,-5.2 0.2,-8.8 0.2,-3.7 0.3,-7 h -0.4 q -0.8,1.9 -2,4.1 -1.2,2.2 -2.3,3.7 l -21.4,30.5 h 25.6 z m 81.3,-25.9 q 8,0 12.6,4.1 4.7,4 4.7,11.3 0,6.3 -4.1,10.7 -4,4.4 -10.2,8 l 19.3,18.6 q 2.6,-3.1 4.2,-7.1 1.7,-4.1 2.8,-8.8 h 8.9 q -1.6,6.4 -4,11.9 -2.4,5.5 -6.2,9.6 l 14.6,14.2 H 1560 l -8.7,-8.4 q -4.7,4.2 -10.5,6.8 -5.8,2.6 -14.1,2.6 -10.3,0 -16.4,-5.1 -6.1,-5.1 -6.1,-14.5 0,-7.7 4.1,-12.3 4.2,-4.7 11.3,-8.7 -3.2,-3.6 -6,-7.7 -2.7,-4.1 -2.7,-9.6 0,-7.4 4.9,-11.5 5,-4.1 13.5,-4.1 z m -0.3,7.2 q -4.2,0 -6.9,2.2 -2.6,2.2 -2.6,6.1 0,3.6 1.9,6.7 1.9,3 5.5,6.7 5.9,-3.4 8.4,-6.4 2.6,-3.1 2.6,-7.1 0,-3.6 -2.4,-5.9 -2.4,-2.3 -6.5,-2.3 z m -4.1,31.2 q -5.4,3.2 -8.5,6.5 -3,3.3 -3,8.7 0,5.5 3.7,8.8 3.7,3.3 9.9,3.3 6.4,0 11,-2.1 4.6,-2.1 7.7,-5 z m 117.9001,-3.6 h 24.7 v 35 q -5.8,1.9 -11.7,2.8 -5.9,0.9 -13.4,0.9 -11.1,0 -18.7,-4.4 -7.6,-4.5 -11.6,-12.7 -3.9,-8.3 -3.9,-19.6 0,-11.2 4.4,-19.4 4.4,-8.2 12.6,-12.7 8.3,-4.6 20,-4.6 6,0 11.3,1.1 5.4,1.1 10,3.1 l -3.4,7.8 q -3.8,-1.7 -8.6,-2.9 -4.7,-1.2 -9.8,-1.2 -12.8,0 -20,7.7 -7.1,7.7 -7.1,21.1 0,8.5 2.7,15.1 2.8,6.5 8.7,10.2 5.9,3.6 15.5,3.6 4.7,0 8,-0.5 3.3,-0.5 6,-1.2 v -21.2 h -15.7 z m 66.4,37.7 h -9 v -63.5 h -22.3 v -7.9 h 53.5 v 7.9 h -22.2 z m 87.2,0 h -10.6 l -25.3,-34.1 -7.3,6.4 V 200 h -9 v -71.4 h 9 v 35.2 q 3,-3.4 6.1,-6.8 3.1,-3.4 6.2,-6.8 l 19.3,-21.6 h 10.5 l -28.3,31.1 z M 1875.7,145.3 q 0,7.2 -4,11.5 -4,4.2 -10.8,5.6 v 0.4 q 8.6,1 12.8,5.4 4.2,4.4 4.2,11.5 0,6.2 -2.9,11.1 -2.9,4.8 -9,7.5 -6,2.7 -15.5,2.7 -5.6,0 -10.4,-0.9 -4.8,-0.8 -9.2,-3 v -8.2 q 4.5,2.2 9.7,3.5 5.2,1.2 10,1.2 9.6,0 13.8,-3.7 4.3,-3.8 4.3,-10.4 0,-6.7 -5.3,-9.6 -5.2,-3 -14.7,-3 h -6.9 v -7.5 h 7 q 8.8,0 13.3,-3.7 4.6,-3.7 4.6,-9.8 0,-5.2 -3.5,-8 -3.5,-2.9 -9.5,-2.9 -5.8,0 -9.9,1.7 -4.1,1.7 -8.1,4.3 l -4.4,-6 q 3.8,-3 9.4,-5.2 5.7,-2.2 12.9,-2.2 11.2,0 16.6,5 5.5,5 5.5,12.7 z",
        },
    }


def _banner_place(g, x, y, h, fill, opacity=1.0):
    s = h / g["bbox"][3]
    tx = x - (100 + g["bbox"][0]) * s
    ty = y - (200 + g["bbox"][1]) * s
    op = ' opacity="%s"' % opacity if opacity != 1.0 else ''
    return ('    <g transform="translate(%.2f %.2f) scale(%.5f)" fill="%s"%s>'
            '<path d="%s"/></g>') % (tx, ty, s, fill, op, g["d"])


def banner():
    W, H = 1280, 400
    return '''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="%(W)d" height="%(H)d" viewBox="0 0 %(W)d %(H)d">
  <title>Aakaar - a visual UI builder for GTK 4 &amp; GTK 3</title>
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#46434f"/><stop offset="1" stop-color="#262230"/>
    </linearGradient>
  </defs>
  <rect width="%(W)d" height="%(H)d" fill="url(#bg)"/>
  <g fill="none" stroke="#ffffff" opacity="0.05">
    <circle cx="325" cy="200" r="150" stroke-width="2"/>
    <circle cx="325" cy="200" r="210" stroke-width="2"/>
    <circle cx="325" cy="200" r="270" stroke-width="2"/>
  </g>
  <path d="M244 272 L244 194 L322 272 Z" fill="#ffffff" opacity="0.14"/>
  <g stroke="#f6f5f4" stroke-width="15" stroke-linecap="round" fill="none">
    <path d="M325 170 L272 256"/>
    <path d="M325 170 L378 256"/>
    <path d="M272 234 Q325 272 378 234" stroke-width="7.5"/>
  </g>
  <circle cx="325" cy="150" r="20" fill="#f6f5f4"/>
  <rect x="438" y="120" width="2" height="160" fill="#ffffff" opacity="0.12"/>
%(name)s
%(sub)s
</svg>
''' % {
        "W": W, "H": H,
        "name": _banner_place(BANNER_TEXT["name"], 486, 150, 72, "#f6f5f4"),
        "sub": _banner_place(BANNER_TEXT["sub"], 488, 248, 25, "#b7b5ba"),
    }


# ----------------------------------------------------------------------------
# Animated README banner: the compass opens and draws the circles, the name appears, and the circles grow out of sight.
# ----------------------------------------------------------------------------

FRAME_MS = 40
# 4 seconds together
HOLD_MS = 800
PLAY_MS = 3200
# The times in the functions below are parts of this one, which is played in PLAY_MS
ANIMATION_S = 4.6


def _step(t, start, end):
    """0 before start, 1 after end, and slow at both of them"""
    x = min(max((t - start) / (end - start), 0), 1)
    return x * x * (3 - 2 * x)


def _open(t, start, end):
    """Like _step, but goes a little too far and comes back"""
    x = min(max((t - start) / (end - start), 0), 1) - 1
    return 1 + 2.4 * x ** 3 + 1.4 * x ** 2


def _moving_compass(t):
    # The legs of the finished one go from 325, 170 to 53 beside and 86 below it
    grown, wide = _step(t, 0.45, 0.85), 0.22 + 0.78 * _open(t, 0.8, 1.4)
    length, full = math.hypot(53, 86), math.atan2(53, 86)
    x, y = math.sin(full * wide) * length, math.cos(full * wide) * length
    arc = _step(t, 0.85, 1.3)
    head = f'  <circle cx="325" cy="150" r="{20 * _step(t, 0.3, 0.55):.2f}" fill="#f6f5f4"/>'
    if not grown:
        # Lines without a length would still be dots
        return head
    return f'''  <g stroke="#f6f5f4" stroke-width="15" stroke-linecap="round" fill="none">
    <path d="M325 170 L{325 - x * grown:.2f} {170 + y * grown:.2f}"/>
    <path d="M325 170 L{325 + x * grown:.2f} {170 + y * grown:.2f}"/>
    <path d="M{325 - x:.2f} {170 + y * 64 / 86:.2f} Q325 {170 + y * 102 / 86:.2f} {325 + x:.2f} {170 + y * 64 / 86:.2f}"
      stroke-width="7.5" opacity="{arc:.3f}"/>
  </g>
{head}'''


def _moving_circles(t):
    out = []
    for i, r in enumerate((150, 210, 270)):
        # Every one grows as soon as it is complete, always faster, and never gets to the one before it
        complete = 1.95 + i * 0.15
        drawn, growing = _step(t, complete - 0.9, complete), max(t - complete, 0)
        size = r * math.exp(0.36 * growing ** 2)
        # Farther away than the corners on the right
        if not drawn or size > 980:
            continue
        light = 0.12 + 0.23 * (1 - _step(growing, 0.2, 1.6))
        around = 2 * math.pi * size
        dash = f' stroke-dasharray="{around * drawn:.2f} {around:.2f}"' if drawn < 1 else ""
        # Starts below the right leg
        out.append(f'  <g transform="rotate(58 325 200)" opacity="{light:.3f}">'
                   f'<circle cx="325" cy="200" r="{size:.2f}" fill="none" stroke="#ffffff" stroke-width="2"{dash}/></g>')
        if drawn < 1:
            angle = math.radians(58 + 360 * drawn)
            out.append(f'  <circle cx="{325 + r * math.cos(angle):.2f}" cy="{200 + r * math.sin(angle):.2f}" r="4.5" '
                       f'fill="#ffffff" opacity="{0.8 * min(1, drawn * 8, (1 - drawn) * 8):.3f}"/>')
    return "\n".join(out)


def banner_frame(t):
    """The banner at a time of the animation, at 0 and at the end it is the finished one without the circles"""
    start, rest = banner().split('  <g fill="none" stroke="#ffffff"')
    rest = rest.split("</g>\n", 1)[1]
    if t <= 0 or t >= ANIMATION_S:
        return start + rest

    gone = _step(t, 0, 0.3)
    if gone < 1:
        return f'{start}  <g opacity="{1 - gone:.3f}">\n{rest.rsplit("</svg>", 1)[0]}  </g>\n</svg>\n'

    square, line, name, sub = _step(t, 1.35, 1.85), _step(t, 1.5, 1.95), _step(t, 1.55, 2.45), _step(t, 2.2, 2.8)
    edge = 460 + 500 * name
    return start + f'''  <defs>
    <linearGradient id="edge" gradientUnits="userSpaceOnUse" x1="{edge - 90:.2f}" y1="0" x2="{edge:.2f}" y2="0">
      <stop offset="0" stop-color="#ffffff"/><stop offset="1" stop-color="#000000"/>
    </linearGradient>
    <mask id="appear" maskUnits="userSpaceOnUse" x="0" y="0" width="1280" height="400">
      <rect width="1280" height="400" fill="url(#edge)"/>
    </mask>
  </defs>
{_moving_circles(t)}
  <path d="M244 272 L244 194 L322 272 Z" fill="#ffffff" opacity="{0.14 * square:.3f}"
    transform="translate({-36 * (1 - square):.2f} 0)"/>
{_moving_compass(t)}
  <rect x="438" y="{200 - 80 * line:.2f}" width="2" height="{160 * line:.2f}" fill="#ffffff" opacity="0.12"/>
  <g mask="url(#appear)">
{_banner_place(BANNER_TEXT["name"], 486 - 14 * (1 - name), 150, 72, "#f6f5f4")}
  </g>
{_banner_place(BANNER_TEXT["sub"], 488, 248 + 10 * (1 - sub), 25, "#b7b5ba", round(sub, 3) if sub < 1 else 1.0)}
</svg>
'''


def banner_gif(path):
    """Needs Inkscape and Pillow"""
    import subprocess
    import tempfile
    from PIL import Image

    count = PLAY_MS // FRAME_MS + 1
    with tempfile.TemporaryDirectory() as folder:
        files = []
        for i in range(count):
            files.append(os.path.join(folder, f"{i:03}.svg"))
            with open(files[-1], "w") as fd:
                fd.write(banner_frame(ANIMATION_S * i / count))
        # All at once, starting Inkscape takes longer than a frame
        subprocess.run(["inkscape", "--export-type=png", *files], check=True, capture_output=True)
        frames = [Image.open(f.removesuffix(".svg") + ".png").convert("RGB") for f in files]

    # One palette for all, without dithering, so that what stands still is not stored again. One color stays free for that
    sheet = Image.new("RGB", (1280, 400 * len(frames[::6])))
    for i, frame in enumerate(frames[::6]):
        sheet.paste(frame, (0, 400 * i))
    palette = sheet.quantize(255, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    frames = [frame.quantize(palette=palette, dither=Image.Dither.NONE) for frame in frames]
    frames[0].save(path, save_all=True, append_images=frames[1:], loop=0, optimize=True, disposal=1,
                   duration=[HOLD_MS] + [FRAME_MS] * (count - 1))


# ----------------------------------------------------------------------------
# Wordmarks: the compass of the icon with the lettering of the banner.
# ----------------------------------------------------------------------------

def compass(x, y, scale, color):
    """The mark is 121 x 134, its top left corner goes to x, y"""
    return (f'  <g transform="translate({x - 264.5 * scale:.2f} {y - 130 * scale:.2f}) scale({scale:.5f})">\n'
            f'    <g stroke="{color}" stroke-width="15" stroke-linecap="round" fill="none">\n'
            f'      <path d="M325 170 L272 256"/>\n'
            f'      <path d="M325 170 L378 256"/>\n'
            f'      <path d="M272 234 Q325 272 378 234" stroke-width="7.5"/>\n'
            f'    </g>\n'
            f'    <circle cx="325" cy="150" r="20" fill="{color}"/>\n'
            f'  </g>')


def _text_width(text, height):
    _x, _y, w, h = BANNER_TEXT[text]["bbox"]
    return w * height / h


def stacked_wordmark(color):
    width, height = 484, 274
    name_h, sub_h = 56, 19
    return svg(width, height, "\n".join([
        compass((width - 121) / 2, 16, 1, color),
        _banner_place(BANNER_TEXT["name"], (width - _text_width("name", name_h)) / 2, 172, name_h, color),
        _banner_place(BANNER_TEXT["sub"], (width - _text_width("sub", sub_h)) / 2, 242, sub_h, color, 0.75),
    ]))


def horizontal_wordmark(color):
    name_h, sub_h, x = 56, 19, 151
    return svg(round(x + _text_width("sub", sub_h) + 16), 142, "\n".join([
        compass(16, 16, 0.82, color),
        _banner_place(BANNER_TEXT["name"], x, 27, name_h, color),
        _banner_place(BANNER_TEXT["sub"], x, 97, sub_h, color, 0.75),
    ]))


# ----------------------------------------------------------------------------
# Linux app icon set (slate window + compass + set-square).
# ----------------------------------------------------------------------------

APP_ICON = '''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128">
  <title>Aakaar</title>
  <defs>
    <linearGradient id="tile" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#6f6d78"/><stop offset="1" stop-color="#3d3846"/></linearGradient>
    <linearGradient id="sq" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#a5a3a8"/><stop offset="1" stop-color="#74727a"/></linearGradient>
    <linearGradient id="sheen" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffffff" stop-opacity="0.30"/><stop offset="1" stop-color="#ffffff" stop-opacity="0"/></linearGradient>
    <filter id="b4" x="-40%" y="-40%" width="180%" height="180%"><feGaussianBlur stdDeviation="4"/></filter>
    <filter id="b2" x="-40%" y="-40%" width="180%" height="180%"><feGaussianBlur stdDeviation="2"/></filter>
  </defs>
  <rect x="8" y="13" width="112" height="112" rx="28" fill="#000" opacity="0.16" filter="url(#b4)"/>
  <rect x="8" y="8" width="112" height="112" rx="28" fill="#241f31"/>
  <rect x="8" y="8" width="112" height="106" rx="28" fill="url(#tile)"/>
  <rect x="8" y="8" width="112" height="52" rx="28" fill="url(#sheen)"/>
  <rect x="22" y="23" width="84" height="70" rx="12" fill="#000" opacity="0.20" filter="url(#b2)"/>
  <rect x="22" y="20" width="84" height="70" rx="12" fill="#ffffff"/>
  <rect x="22" y="82" width="84" height="8" rx="4" fill="#deddda"/>
  <g stroke="#3d3846" stroke-width="6" stroke-linecap="round" fill="none">
    <path d="M 64.0 46.0 L 43.0 76.0"/>
    <path d="M 64.0 46.0 L 85.0 76.0"/>
    <path d="M 43.0 68.0 Q 64.0 86.0 85.0 68.0" stroke-width="3.0" stroke-linecap="round"/>
  </g>
  <circle cx="64.0" cy="40.0" r="8.0" fill="#3d3846"/>
  <path d="M16 104 L16 64 L56 104 Z" fill="#000" opacity="0.20" filter="url(#b2)"/>
  <path d="M16 102 L16 62 L56 102 Z" fill="url(#sq)"/>
  <path d="M16 96 L48 96 L56 102 L16 102 Z" fill="#74727a"/>
</svg>
'''

# Symbolic: bold compass silhouette, single fill (GTK recolors it).
SYMBOLIC = '''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">
  <title>Aakaar</title>
  <g fill="#222222">
    <circle cx="8" cy="3.3" r="2.7"/>
    <path d="M6.2 4.9 L7.9 4.9 L3.1 13.6 L2.2 13.6 Z"/>
    <path d="M8.1 4.9 L9.8 4.9 L13.8 13.6 L12.9 13.6 Z"/>
  </g>
</svg>
'''

# MIME icon: project-file document carrying the compass mark.
MIME = '''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128">
  <title>Aakaar project file</title>
  <defs>
    <linearGradient id="tile" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#6f6d78"/><stop offset="1" stop-color="#3d3846"/></linearGradient>
    <linearGradient id="sheen" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffffff" stop-opacity="0.30"/><stop offset="1" stop-color="#ffffff" stop-opacity="0"/></linearGradient>
    <filter id="b4" x="-40%" y="-40%" width="180%" height="180%"><feGaussianBlur stdDeviation="4"/></filter>
    <filter id="b2" x="-40%" y="-40%" width="180%" height="180%"><feGaussianBlur stdDeviation="2"/></filter>
  </defs>
  <rect x="8" y="13" width="112" height="112" rx="28" fill="#000" opacity="0.16" filter="url(#b4)"/>
  <rect x="8" y="8" width="112" height="112" rx="28" fill="#241f31"/>
  <rect x="8" y="8" width="112" height="106" rx="28" fill="url(#tile)"/>
  <rect x="8" y="8" width="112" height="52" rx="28" fill="url(#sheen)"/>
  <path d="M46 23 h28 l20 20 v44 a7 7 0 0 1 -7 7 h-41 a7 7 0 0 1 -7 -7 v-57 a7 7 0 0 1 7 -7 z" fill="#000" opacity="0.20" filter="url(#b2)"/>
  <path d="M46 20 h28 l20 20 v44 a7 7 0 0 1 -7 7 h-41 a7 7 0 0 1 -7 -7 v-57 a7 7 0 0 1 7 -7 z" fill="#ffffff"/>
  <path d="M74 20 l20 20 h-14 a6 6 0 0 1 -6 -6 z" fill="#deddda"/>
  <g stroke="#3d3846" stroke-width="5" stroke-linecap="round" fill="none">
    <path d="M 64 58 L 49 84"/>
    <path d="M 64 58 L 79 84"/>
    <path d="M 52 77 Q 64 90 76 77" stroke-width="2.5" stroke-linecap="round"/>
  </g>
  <circle cx="64" cy="52" r="7" fill="#3d3846"/>
</svg>
'''

ICON_SIZES = (16, 24, 32, 48, 64, 128, 256, 512)


def rasterize(svg_file, png_file, width, height=None):
    import subprocess, shutil
    height = height or width
    for cmd in (
        ["inkscape", svg_file, "--export-filename=" + png_file,
         "--export-width=%d" % width, "--export-height=%d" % height],
        ["rsvg-convert", "-w", str(width), "-h", str(height), "-o", png_file, svg_file],
        ["magick", "-background", "none", svg_file, "-resize", "%dx%d" % (width, height), png_file],
    ):
        if shutil.which(cmd[0]):
            subprocess.run(cmd, check=True, capture_output=True)
            return True
    return False


def main():
    # In-app wordmarks
    files = {
        "aakaar/app/images/banner.svg": banner(),
        "aakaar/app/images/logo.svg": stacked_wordmark(INK),
        "aakaar/app/images/logo-dark.svg": stacked_wordmark(INK_DARK),
        "aakaar/app/images/logo-horizontal.svg": horizontal_wordmark(ACCENT),
    }
    for path, content in files.items():
        with open(os.path.join(ROOT, path), "w") as fd:
            fd.write(content)
        print(path)

    # Linux icon set: apps + symbolic + mimetypes (SVG)
    svg_icons = {
        f"{ICONS}/scalable/apps/{APP_ID}.svg": APP_ICON,
        f"{ICONS}/symbolic/apps/{APP_ID}-symbolic.svg": SYMBOLIC,
        f"{ICONS}/scalable/mimetypes/{APP_ID}.mime.svg": MIME,
    }
    for path, content in svg_icons.items():
        with open(os.path.join(ROOT, path), "w") as fd:
            fd.write(content)
        print(path)

    # README banner PNG
    banner_svg = os.path.join(ROOT, "aakaar/app/images/banner.svg")
    banner_png = os.path.join(ROOT, "aakaar/app/images/banner.png")
    if rasterize(banner_svg, banner_png, 1280, 400):
        print(os.path.relpath(banner_png, ROOT))

    # The animated one of the README
    banner_gif(os.path.join(ROOT, "aakaar/app/images/banner.gif"))
    print("aakaar/app/images/banner.gif")

    # Raster sizes for apps + mimetypes
    for size in ICON_SIZES:
        for sub, base, src in (
            ("apps", APP_ID, f"{ICONS}/scalable/apps/{APP_ID}.svg"),
            ("mimetypes", f"{APP_ID}.mime", f"{ICONS}/scalable/mimetypes/{APP_ID}.mime.svg"),
        ):
            out_dir = os.path.join(ROOT, ICONS, "%dx%d" % (size, size), sub)
            os.makedirs(out_dir, exist_ok=True)
            png = os.path.join(out_dir, base + ".png")
            if rasterize(os.path.join(ROOT, src), png, size):
                print(os.path.relpath(png, ROOT))
            else:
                print("WARN: no rasterizer available, skipped", png)


if __name__ == "__main__":
    main()
