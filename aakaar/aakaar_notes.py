#
# Aakaar - What the user wants to have changed about an element, for an agent to work through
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

from collections import namedtuple

from . import _
from .aakaar_placement import history_group

AakaarNote = namedtuple("AakaarNote", ["note_id", "object", "text"])


def get_notes(project, ui_id=None):
    """All of the project or of one screen, in the order they were made"""
    rows = project.db.execute(
        "SELECT note_id, ui_id, object_id, text FROM object_note WHERE ? IS NULL OR ui_id=? ORDER BY note_id;",
        (ui_id, ui_id),
    ).fetchall()
    return [AakaarNote(row[0], project.get_object_by_id(row[1], row[2]), row[3]) for row in rows]


def get_notes_of(obj):
    return [note for note in get_notes(obj.project, obj.ui_id) if note.object is obj]


def add_note(obj, text):
    text = text.strip()
    if not text:
        return

    project = obj.project
    with history_group(project, _("Add a note")):
        # Notes are saved by name
        obj.ensure_name()
        project.db.execute(
            "INSERT INTO object_note (ui_id, object_id, text) VALUES (?, ?, ?);", (obj.ui_id, obj.object_id, text)
        )
    project.db.commit()
    project.emit("changed")
    project.emit("notes-changed")


def set_note(project, note_id, text):
    text = text.strip()
    if not text:
        remove_note(project, note_id)
        return

    with history_group(project, _("Change a note")):
        project.db.execute("UPDATE object_note SET text=? WHERE note_id=?;", (text, note_id))
    project.db.commit()
    project.emit("changed")
    project.emit("notes-changed")


def remove_note(project, note_id, message=None):
    """It is done, or not wanted anymore"""
    with history_group(project, message or _("Remove a note")):
        project.db.execute("DELETE FROM object_note WHERE note_id=?;", (note_id,))
    project.db.commit()
    project.emit("changed")
    project.emit("notes-changed")
