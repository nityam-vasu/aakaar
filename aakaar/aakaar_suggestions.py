#
# Aakaar - Different ways to do what the user asked for, to choose one of them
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

import glob
import gzip
import json
import os
import time
import uuid

from . import _
from .aakaar_compare import get_changes
from .aakaar_contents import AakaarContents
from .aakaar_take_back import AakaarTakeBack, CanNotTakeBack
from .aakaar_update import update_project
from .aakaar_versions import get_project_directory
from aakaar import getLogger

logger = getLogger(__name__)

# More can not be seen next to each other
MAX_SUGGESTIONS = 3
MAX_TITLE = 60


class AakaarSuggestion:
    """after is what the project would be, made from before. Both are AakaarContents"""

    def __init__(self, title, before, after, author=None, path=None):
        self.title = " ".join(title.split())[:MAX_TITLE]
        self.before = before
        self.after = after
        self.author = author
        # Where it is kept, if an agent in another process made it
        self.path = path

    def get_changes(self):
        return get_changes(self.before, self.after)

    def choose(self, project):
        """
        Make it the design as one undo step. What the user changed since it was made stays, if both are possible.
        Returns False if it is not possible anymore.
        """
        message = _("Suggestion: {title}").format(title=self.title)
        if project.get_contents().is_same_design(self.before):
            return update_project(project, self.after, message)

        # Doing something is the same as taking back that it was not done
        other_way = AakaarTakeBack(project, self.after, self.before)
        try:
            return other_way.take_back(other_way.changes, force=True, message=message) > 0
        except CanNotTakeBack:
            return False


def get_directory(filename):
    return os.path.join(get_project_directory(filename), "suggestions")


def add_suggestion(filename, suggestion):
    """Keep it until the user looks at it"""
    directory = get_directory(filename)
    os.makedirs(directory, exist_ok=True)
    data = {
        "title": suggestion.title, "author": suggestion.author,
        "before": suggestion.before.to_dict(), "after": suggestion.after.to_dict(),
    }
    path = os.path.join(directory, f"{time.time_ns():020d}-{uuid.uuid4().hex[:8]}.json.gz")
    with gzip.open(f"{path}.tmp", "wt", encoding="utf-8") as fd:
        json.dump(data, fd)
    os.replace(f"{path}.tmp", path)
    for old in _get_paths(filename)[:-MAX_SUGGESTIONS]:
        os.unlink(old)
    return path


def _get_paths(filename):
    return sorted(glob.glob(os.path.join(glob.escape(get_directory(filename)), "*.json.gz")))


def count_suggestions(filename):
    return len(_get_paths(filename))


def list_suggestions(filename):
    """The last ones which wait for the user, in the order they were made"""
    suggestions = []
    for path in _get_paths(filename):
        try:
            with gzip.open(path, "rt", encoding="utf-8") as fd:
                data = json.load(fd)
            before, after = AakaarContents.from_dict(data["before"]), AakaarContents.from_dict(data["after"])
            suggestions.append(AakaarSuggestion(data["title"], before, after, data.get("author"), path))
        except (OSError, EOFError, ValueError, KeyError, TypeError, AttributeError):
            logger.warning(f"Can not read the suggestion {path}")
    return suggestions


def clear_suggestions(filename):
    """The user decided"""
    for path in _get_paths(filename):
        os.unlink(path)
