#
# AakaarLiveWatch - what an agent does in the open project before it is saved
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

import os
import time

from gi.repository import GLib, GObject, Gio

from . import aakaar_mcp_state as state
from .utils import get_place
from aakaar import getLogger

logger = getLogger(__name__)


class AakaarLiveWatch(GObject.Object):
    """Says when an agent did something, see AakaarAgentSession.get_draft() for what there is to know about it"""

    __gtype_name__ = "AakaarLiveWatch"

    __gsignals__ = {
        "changed": (GObject.SignalFlags.RUN_FIRST, None, ()),
    }

    # Agents can do many steps in a second, all of them would only be work
    WAIT_MS = 120
    # A large screen takes a while to show. The user has this many times as long before the next steps are
    REST = 3

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.__place = None
        self.__monitor = None
        self.__timeout = None
        self.__free_at = 0

    def watch(self, filename):
        """filename is the open project, None if there is none"""
        self.__place = get_place(filename) if filename else None

        if self.__place is None:
            if self.__monitor:
                self.__monitor.cancel()
                self.__monitor = None
            if self.__timeout:
                GLib.source_remove(self.__timeout)
                self.__timeout = None
            return

        if self.__monitor is None:
            directory = state.get_live_directory()
            try:
                os.makedirs(directory, mode=0o700, exist_ok=True)
                self.__monitor = Gio.File.new_for_path(directory).monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES, None)
            except (OSError, GLib.Error) as e:
                logger.warning(f"Can not see what agents do: {e}")
                return
            self.__monitor.connect("changed", lambda *args: self.__wait())
        # An agent could be in the middle of something
        self.__wait()

    def get_draft(self):
        return state.get_draft(self.__place) if self.__place else None

    def __wait(self):
        # Not later with every step, there has to be something to see in between
        if self.__timeout is None:
            rest = int((self.__free_at - time.monotonic()) * 1000)
            self.__timeout = GLib.timeout_add(max(self.WAIT_MS, rest), self.__on_timeout)

    def __on_timeout(self):
        self.__timeout = None
        start = time.monotonic()
        self.emit("changed")
        now = time.monotonic()
        self.__free_at = now + self.REST * (now - start)
        return GLib.SOURCE_REMOVE
