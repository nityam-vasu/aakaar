#
# Aakaar - Remember what agents did to a project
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
"""
Every time an agent saves a project, how it was before and after goes in a file of the user data folder. The project and
its folder do not get anything, so it does not matter if they use version control. The server of the agent writes them
too, also while the application is not running.
"""

import glob
import gzip
import hashlib
import json
import os
import time
import uuid

from .aakaar_compare import get_changes
from .aakaar_contents import AakaarContents
from aakaar import getLogger

logger = getLogger(__name__)

# For each project, of agents and of the user
MAX_VERSIONS = 50
# At the end of the name of what the user saved
MINE = ".mine.json.gz"
MAX_DAYS = 90


def _get_directory():
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "aakaar", "versions")


def _get_project_directory(filename):
    name = hashlib.sha256(os.path.realpath(filename).encode()).hexdigest()[:32]
    return os.path.join(_get_directory(), name)


class AakaarVersion:
    """What was done in one go. The contents are only read when somebody looks at them"""

    def __init__(self, path, data):
        self.path = path
        self.time = data["time"]
        # The name the agent has for itself, None if it was another application
        self.author = data.get("author")
        # Saved by the user in Aakaar
        self.is_mine = path.endswith(MINE)
        # What the user asked for, if it was asked in Aakaar
        self.request = data.get("request")
        self.n_changes = data["changes"]
        self.__contents = None

    def __load(self):
        if self.__contents is None:
            with gzip.open(self.path, "rt", encoding="utf-8") as fd:
                fd.readline()
                data = json.loads(fd.readline())
            self.__contents = AakaarContents.from_dict(data["before"]), AakaarContents.from_dict(data["after"])
        return self.__contents

    @property
    def before(self):
        return self.__load()[0]

    @property
    def after(self):
        return self.__load()[1]


def _get_paths(filename):
    """The newest first"""
    return sorted(glob.glob(os.path.join(glob.escape(_get_project_directory(filename)), "*.json.gz")), reverse=True)


def list_versions(filename):
    versions = []
    for path in _get_paths(filename):
        try:
            with gzip.open(path, "rt", encoding="utf-8") as fd:
                versions.append(AakaarVersion(path, json.loads(fd.readline())))
        except (OSError, EOFError, ValueError, KeyError, TypeError):
            logger.warning(f"Can not read the version {path}")
    return versions


def _clean_up(filename):
    oldest = time.time() - MAX_DAYS * 24 * 60 * 60
    paths = _get_paths(filename)
    mine = [path for path in paths if path.endswith(MINE)]
    agents = [path for path in paths if not path.endswith(MINE)]
    # Projects nobody works on anymore too
    others = glob.glob(os.path.join(glob.escape(_get_directory()), "*", "*.json.gz"))
    for path in {*mine[MAX_VERSIONS:], *agents[MAX_VERSIONS:], *(path for path in others if os.path.getmtime(path) < oldest)}:
        os.unlink(path)
        try:
            os.rmdir(os.path.dirname(path))
        except OSError:
            # There are others in it
            pass


def _is_known(filename, after):
    """The application also notices what the server of an agent already wrote down"""
    versions = list_versions(filename)
    return bool(versions) and versions[0].after.is_same_design(after)


def add_version(filename, before, after, author=None, request=None, only_unknown=False, is_mine=False):
    """
    Remember that somebody made after, an AakaarContents, from before. is_mine if it was the user and not an agent.
    Not being able to is no reason to stop what is being done. Returns True if there is something new to look at.
    """
    if not filename:
        # It was never saved, there is no name to find it again
        return False

    try:
        if only_unknown and _is_known(filename, after):
            return False
        if not (changes := get_changes(before, after)):
            return False

        directory = _get_project_directory(filename)
        os.makedirs(directory, mode=0o700, exist_ok=True)
        os.chmod(_get_directory(), 0o700)
        head = {"time": time.time(), "author": author, "request": request, "changes": len(changes)}
        data = "\n".join(json.dumps(part) for part in (head, {"before": before.to_dict(), "after": after.to_dict()}))

        # The name puts them in order
        extension = MINE if is_mine else ".json.gz"
        path = os.path.join(directory, f"{time.time_ns():020d}-{uuid.uuid4().hex[:8]}{extension}")
        temporary = f"{path}.tmp"
        with open(temporary, "wb") as fd:
            fd.write(gzip.compress(data.encode(), 6))
        os.rename(temporary, path)
        _clean_up(filename)
    except Exception:
        logger.warning("Could not remember what changed", exc_info=True)
        return False
    return True
