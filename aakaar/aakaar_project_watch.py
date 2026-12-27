#
# AakaarProjectWatch - Notice when another application changes the open project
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


import os

from gi.repository import GLib, GObject, Gio

from .utils import file_digest, is_in_shared_folder


class AakaarProjectWatch(GObject.Object):
    """
    Compares the project files with what was last read or written, so that our
    own saves are never reported.
    """

    __gtype_name__ = "AakaarProjectWatch"

    __gsignals__ = {
        "changed": (GObject.SignalFlags.RUN_FIRST, None, (bool,)),
    }

    # An agent saving a project writes several files in a row
    SETTLE_MS = 500
    # How often to look at files whose changes are not always reported
    LOOK_MS = 1500

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.__digests = {}
        self.__monitors = []
        self.__timeout = None
        self.__stamps = {}
        self.__look = None

    def watch(self, paths):
        """Take the current content of paths as the known one, [] stops watching"""
        for monitor in self.__monitors:
            monitor.cancel()

        if self.__timeout:
            GLib.source_remove(self.__timeout)
            self.__timeout = None

        self.__digests = {path: file_digest(path) for path in paths}
        self.__monitors = []

        for path in paths:
            monitor = Gio.File.new_for_path(path).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, None)
            monitor.connect("changed", self.__on_file_changed)
            self.__monitors.append(monitor)

        # Nothing says when a file in a folder the system shares with the sandbox was written from outside of it
        shared = [path for path in paths if is_in_shared_folder(path)]
        self.__stamps = {path: self.__get_stamp(path) for path in shared}
        if self.__look:
            GLib.source_remove(self.__look)
        self.__look = GLib.timeout_add(self.LOOK_MS, self.__on_look) if shared else None

        self.emit("changed", False)

    def is_changed(self):
        return any(file_digest(path) != digest for path, digest in self.__digests.items())

    def __get_stamp(self, path):
        try:
            info = os.stat(path)
        except OSError:
            return None
        return info.st_mtime_ns, info.st_size

    def __on_look(self):
        stamps = {path: self.__get_stamp(path) for path in self.__stamps}
        if stamps != self.__stamps:
            self.__stamps = stamps
            self.__wait()
        return GLib.SOURCE_CONTINUE

    def __on_file_changed(self, monitor, file, other_file, event_type):
        self.__wait()

    def __wait(self):
        if self.__timeout:
            GLib.source_remove(self.__timeout)

        self.__timeout = GLib.timeout_add(self.SETTLE_MS, self.__on_timeout)

    def __on_timeout(self):
        self.__timeout = None
        self.emit("changed", self.is_changed())
        return GLib.SOURCE_REMOVE
