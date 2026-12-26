#
# Aakaar - A sketch or a screenshot the user gives with a request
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

import base64
import glob
import os
import re
import time
import uuid

import gi
from gi.repository import GLib

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf  # noqa: E402

# Larger ones only take longer to send
MAX_SIZE = 1568
# How long an agent can still ask for it
MAX_DAYS = 7


class AttachmentError(Exception):
    """An error meant to be read by the user"""


def _get_directory():
    base = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    return os.path.join(base, "aakaar", "attachments")


def read_picture(data, max_size=MAX_SIZE):
    """Return the picture as PNG, no side longer than max_size. data is what is in a file of any kind of picture"""
    loader = GdkPixbuf.PixbufLoader()
    try:
        try:
            loader.write(data)
        finally:
            loader.close()
    except GLib.Error as e:
        raise AttachmentError(e.message)

    pixbuf = loader.get_pixbuf()
    if pixbuf is None:
        raise AttachmentError("There is no picture in it")
    # Phones only write down how they were held
    pixbuf = pixbuf.apply_embedded_orientation() or pixbuf
    width, height = pixbuf.get_width(), pixbuf.get_height()
    if (scale := max_size / max(width, height)) < 1:
        size = [max(1, round(length * scale)) for length in (width, height)]
        pixbuf = pixbuf.scale_simple(*size, GdkPixbuf.InterpType.BILINEAR)
    return pixbuf.save_to_bufferv("png", [], [])[1]


def get_data_url(png):
    return f"data:image/png;base64,{base64.b64encode(png).decode()}"


def store(png):
    """Keep it for an agent in another process. Returns the id it can ask for"""
    directory = _get_directory()
    os.makedirs(directory, mode=0o700, exist_ok=True)
    oldest = time.time() - MAX_DAYS * 24 * 60 * 60
    for path in glob.glob(os.path.join(glob.escape(directory), "*.png")):
        if os.path.getmtime(path) < oldest:
            os.unlink(path)

    name = uuid.uuid4().hex[:12]
    with open(os.path.join(directory, f"{name}.png"), "wb") as fd:
        fd.write(png)
    return name


def load(name):
    """The PNG of store(), None if it is not there anymore"""
    if not re.fullmatch("[0-9a-f]{12}", name):
        return None
    try:
        with open(os.path.join(_get_directory(), f"{name}.png"), "rb") as fd:
            return fd.read()
    except OSError:
        return None
