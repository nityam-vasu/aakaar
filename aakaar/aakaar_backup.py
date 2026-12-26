#
# Aakaar - Copies of what is not saved yet, for when Aakaar can not ask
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

import fcntl
import json
import os
import time
import uuid

from gi.repository import GLib

from . import utils
from .aakaar_contents import AakaarContents
from aakaar import getLogger

logger = getLogger(__name__)

# Seconds between a change and its copy
DELAY = 5


def _get_directory():
    return os.path.join(GLib.get_user_data_dir(), "aakaar", "backups")


class AakaarBackup:
    """
    Keeps a copy of a project while it has changes which are not saved. It is gone once they are saved or given up,
    so one that is left is from an application which was stopped. The lock says that somebody still uses it.
    """

    def __init__(self, is_changed):
        self.__is_changed = is_changed
        self.__project = None
        self.__handlers = []
        self.__timeout = 0
        self.__delay = DELAY
        self.__lock = None
        self.path = None

    def watch(self, project):
        """The copy of the project before is not needed anymore"""
        for handler in self.__handlers:
            self.__project.disconnect(handler)
        self.clear()

        self.__project = project
        self.__handlers = []
        if project:
            self.__handlers = [
                project.connect("changed", self.__on_changed), project.connect("saved", lambda project: self.clear())
            ]

    def __on_changed(self, project):
        # Not later with every change, or there would be no copy in the middle of the work
        if not self.__timeout:
            self.__timeout = GLib.timeout_add(int(self.__delay * 1000), self.__on_timeout)

    def __on_timeout(self):
        self.__timeout = 0
        try:
            self.save()
        except Exception:
            # The work goes on without it
            logger.warning("Could not write the backup", exc_info=True)
        return GLib.SOURCE_REMOVE

    def save(self):
        """Write it now"""
        if self.__project is None:
            return
        if not self.__is_changed():
            self.clear()
            return

        start = time.monotonic()
        contents = self.__project.get_contents()
        data = json.dumps({"filename": self.__project.filename, "time": time.time(), **contents.to_dict()})

        if self.path is None:
            path = os.path.join(_get_directory(), f"{uuid.uuid4().hex}.json")
            os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
            self.__lock = open(f"{path}.lock", "w")
            fcntl.flock(self.__lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.path = path
        utils.write_files({self.path: data.encode()})
        # Big projects take longer, nobody should notice it
        self.__delay = max(DELAY, (time.monotonic() - start) * 50)

    def clear(self):
        if self.__timeout:
            GLib.source_remove(self.__timeout)
            self.__timeout = 0

        if self.path:
            _remove(self.path)
            self.__lock.close()
            self.path = self.__lock = None


def _remove(path):
    for name in (path, f"{path}.lock"):
        try:
            os.unlink(name)
        except FileNotFoundError:
            pass


class AakaarLostWork:
    """A copy whose application is not there anymore"""

    def __init__(self, path, data):
        self.path = path
        # None if it never had a name
        self.filename = data["filename"]
        self.time = data["time"]
        self.contents = AakaarContents.from_dict(data)

    def remove(self):
        _remove(self.path)


def _is_used(path):
    try:
        with open(f"{path}.lock", "w") as fd:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    return False


def list_lost_work(filename=None):
    """Every AakaarLostWork, or only the ones of a project file. The newest first"""
    directory, found = _get_directory(), []
    try:
        names = [name for name in os.listdir(directory) if name.endswith(".json")]
    except OSError:
        return []

    for name in names:
        path = os.path.join(directory, name)
        try:
            if _is_used(path):
                continue
            with open(path) as fd:
                work = AakaarLostWork(path, json.load(fd))
        except (OSError, ValueError, KeyError, AttributeError, TypeError):
            logger.warning(f"Can not read the backup {path}")
            continue
        if filename is None or work.filename == filename:
            found.append(work)
    return sorted(found, key=lambda work: work.time, reverse=True)
