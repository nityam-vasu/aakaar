#
# utils - Aakaar utilities
#
# Copyright (C) 2023-2024  Juan Pablo Ugarte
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
# Authors:
#   Juan Pablo Ugarte <juanpablougarte@gmail.com>
#
# SPDX-License-Identifier: LGPL-2.1-only
#

import os
import uuid
import errno
import shutil
import hashlib
import datetime

from lxml import etree
from gi.repository import GLib, Gdk, Gio

from . import constants


class Later:
    """Runs callback when nothing was changed for a moment, so that typing a word is one step to undo"""

    def __init__(self, callback, time=400):
        self.__callback = callback
        self.__time = time
        self.__source = 0

    @property
    def is_waiting(self):
        return self.__source != 0

    def queue(self):
        self.cancel()
        self.__source = GLib.timeout_add(self.__time, self.__on_timeout)

    def cancel(self):
        if self.__source:
            GLib.source_remove(self.__source)
            self.__source = 0

    def flush(self):
        """Do it now if there is something to do"""
        if self.__source:
            self.cancel()
            self.__callback()

    def __on_timeout(self):
        self.__source = 0
        self.__callback()
        return GLib.SOURCE_REMOVE


class WhenShown:
    """Does something for a widget only while it can be seen, or else when it is shown the next time"""

    def __init__(self, widget, callback):
        self.__widget = widget
        self.__callback = callback
        self.__is_waiting = False
        widget.connect("map", lambda widget: self.__on_map())

    def queue(self):
        self.__is_waiting = not self.__widget.get_mapped()
        if not self.__is_waiting:
            self.__callback()

    def __on_map(self):
        if self.__is_waiting:
            self.__is_waiting = False
            self.__callback()


def parse_version(version):
    return tuple([int(x) for x in version.split(".")])


def version_cmp(a, b):
    an = len(a)
    bn = len(b)

    for i in range(0, max(an, bn)):
        val_a = a[i] if i < an else 0
        val_b = b[i] if i < bn else 0
        retval = val_a - val_b

        if retval != 0:
            return retval

    return 0


def version_cmp_str(a, b):
    return version_cmp(parse_version(a), parse_version(b))


def get_version_warning(target, version, deprecated_version, this):
    if not target:
        return None

    if version and version_cmp_str(target, version) < 0:
        return f"UI targets {target} but {this} was introduced in {version}"
    elif deprecated_version and version_cmp_str(target, deprecated_version) >= 0:
        return f"UI targets {target} but {this} was deprecated in {deprecated_version}"

    return None


def widget_get_children(widget):
    retval = []

    child = widget.get_first_child()
    while child is not None:
        retval.append(child)
        child = child.get_next_sibling()

    return retval


def get_pointer(widget):
    root = widget.get_root()
    pointer = widget.get_display().get_default_seat().get_pointer()
    valid, x, y, mask = root.get_surface().get_device_position(pointer)

    if not valid:
        return (None, None)

    sx, sy = root.get_surface_transform()
    return root.translate_coordinates(widget, x - sx, y - sy)


def get_pointing_to(widget):
    r = Gdk.Rectangle()
    r.x, r.y = get_pointer(widget)
    r.width = r.height = 0
    return r


def content_type_guess(path):
    # The system may not know the extension yet
    if path.endswith(constants.PROJECT_EXTENSIONS):
        return constants.PROJECT_MIME_TYPES[0]

    content_type, uncertain = Gio.content_type_guess(path, None)
    if uncertain:
        with open(path, "rb") as fd:
            data = fd.read(1024)
        content_type, uncertain = Gio.content_type_guess(path, data)

    return content_type


def utcnow():
    return int(datetime.datetime.now(datetime.UTC).timestamp())


def friendly_homedir(path):
    home = GLib.get_home_dir()
    return "~" + path.removeprefix(home) if path == home or path.startswith(home + os.sep) else path


# Files
def file_digest(path):
    """None if there is no such file"""
    try:
        with open(path, "rb") as fd:
            return hashlib.file_digest(fd, "sha256").hexdigest()
    except OSError:
        return None


def is_in_shared_folder(path):
    """If the path is one of those a sandbox gets for a file or folder it can not see otherwise"""
    path = os.path.abspath(path)
    return path.startswith((f"/run/user/{os.getuid()}/doc/", "/run/flatpak/doc/"))


def get_place(path):
    """Where a file really is. In a sandbox a shared one has another path, which only that sandbox knows"""
    path = os.path.realpath(path)
    if is_in_shared_folder(path):
        try:
            return os.getxattr(path, "user.document-portal.host-path").rstrip(b"\0").decode()
        except (OSError, AttributeError, ValueError):
            # An older system does not tell
            pass
    return path


def _write_next_to(path, data):
    """Write data in a temporary file which can take the place of path, None if there can not be one"""
    dirname, basename = os.path.split(path)
    temporary = os.path.join(dirname, f".{basename}.{uuid.uuid4().hex[:8]}.tmp")
    exists = os.path.exists(path)

    if exists:
        # Replacing it would work, but it is protected for a reason
        if not os.access(path, os.W_OK):
            raise PermissionError(errno.EACCES, os.strerror(errno.EACCES), path)

        # It would belong to somebody else, or not be the same file as its other names anymore
        info = os.stat(path)
        if info.st_uid != os.geteuid() or info.st_nlink > 1:
            return None

    try:
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
    except PermissionError:
        # The file can be written but not its folder
        if exists:
            return None
        raise

    try:
        with open(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if exists:
            shutil.copymode(path, temporary)
    except BaseException:
        os.unlink(temporary)
        raise

    return temporary


def write_files(files):
    """
    Write {path: content}, all of it or nothing. Files are replaced once all the new ones are complete, so that a full
    disk or a crash leaves what was there before.
    """
    pending = []

    try:
        for path, data in files.items():
            # A link stays a link
            path = os.path.realpath(path)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            pending.append((path, data, _write_next_to(path, data)))

        while pending:
            path, data, temporary = pending[0]
            if temporary:
                os.replace(temporary, path)
            else:
                with open(path, "wb") as fd:
                    fd.write(data)
            pending.pop(0)
    finally:
        for path, data, temporary in pending:
            if temporary and os.path.exists(temporary):
                os.unlink(temporary)


# XML utilities
def bool_from_string(value):
    if isinstance(value, str):
        return value.lower() in {"1", "t", "y", "true", "yes"} if value else False
    return bool(value)


def xml_node_get(node, *args, errors=None):
    keys = node.keys()
    knowns = []
    retval = []

    def get_key_val(node, attr):
        tokens = attr.split(":")
        key = tokens[0]
        val = node.get(key, None)

        if len(tokens) > 1:
            t = tokens[1]
            if t == "bool":
                return (key, bool_from_string(val))
            elif t == "int":
                return (key, int(val))

        return (key, val)

    for attr in args:
        if isinstance(attr, list):
            for opt in attr:
                key, val = get_key_val(node, opt)
                retval.append(val)
                knowns.append(key)
        elif attr in keys:
            key, val = get_key_val(node, attr)
            retval.append(val)
            knowns.append(key)
        elif errors is not None:
            errors.append(("missing-attr", node, attr))

    if errors is not None:
        unknown = list(set(keys) - set(knowns))
        for attr in unknown:
            errors.append(("unknown-attr", node, attr))

    return retval


def xml_node_get_comment(node):
    prev = node.getprevious()
    if prev is not None and prev.tag is etree.Comment:
        return prev.text if not prev.text.strip().startswith("interface-") else None
    return None


def xml_node_set(node, attr, val):
    if val is not None:
        node.set(attr, str(val))


def get_icon_name(filename):
    """The name an application uses for the icon in this file, None if it is no icon"""
    return next((filename[:-len(end)] for end in (".symbolic.png", ".png", ".svg") if filename.endswith(end)), None)


def find_icon_files(folder):
    """The files in an icon folder GTK looks at: the ones right in it, and the ones in a theme such as hicolor"""
    for path, folders, files in os.walk(folder):
        if path == folder:
            folders[:] = [
                name for name in folders if name == "hicolor" or os.path.isfile(os.path.join(folder, name, "index.theme"))
            ]
        folders.sort()
        yield from (os.path.join(path, name) for name in sorted(files) if get_icon_name(name) or name == "index.theme")
