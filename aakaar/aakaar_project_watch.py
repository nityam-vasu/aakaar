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

import hashlib

from gi.repository import GLib, GObject, Gio


def _digest(path):
    try:
        with open(path, "rb") as fd:
            return hashlib.sha256(fd.read()).digest()
    except OSError:
        return None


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

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.__digests = {}
        self.__monitors = []
        self.__timeout = None

    def watch(self, paths):
        """Take the current content of paths as the known one, [] stops watching"""
        for monitor in self.__monitors:
            monitor.cancel()

        if self.__timeout:
            GLib.source_remove(self.__timeout)
            self.__timeout = None

        self.__digests = {path: _digest(path) for path in paths}
        self.__monitors = []

        for path in paths:
            monitor = Gio.File.new_for_path(path).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, None)
            monitor.connect("changed", self.__on_file_changed)
            self.__monitors.append(monitor)

        self.emit("changed", False)

    def is_changed(self):
        return any(_digest(path) != digest for path, digest in self.__digests.items())

    def __on_file_changed(self, monitor, file, other_file, event_type):
        if self.__timeout:
            GLib.source_remove(self.__timeout)

        self.__timeout = GLib.timeout_add(self.SETTLE_MS, self.__on_timeout)

    def __on_timeout(self):
        self.__timeout = None
        self.emit("changed", self.is_changed())
        return GLib.SOURCE_REMOVE
