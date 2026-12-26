#
# Aakaar - Write down what should change about an element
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

from gi.repository import Adw, Gtk

from aakaar import _
from aakaar.aakaar_notes import add_note, set_note
from aakaar.aakaar_plain_names import get_object_name, get_object_text


def get_title(obj):
    text = get_object_text(obj)
    return f"{get_object_name(obj)} {text}" if text else get_object_name(obj)


class AakaarNoteDialog(Adw.AlertDialog):
    """A new note about obj, or an AakaarNote to change"""

    __gtype_name__ = "AakaarNoteDialog"

    def __init__(self, obj, note=None, **kwargs):
        super().__init__(
            heading=_("Note about {name}").format(name=get_title(obj)),
            body=_("Say what should change. An agent can work through your notes."),
            close_response="cancel", default_response="add", **kwargs
        )
        self.object = obj
        self.note = note
        self.entry = Gtk.Entry(text=note.text if note else "", activates_default=True, width_chars=36)
        self.entry.update_property([Gtk.AccessibleProperty.LABEL], [_("Note")])
        self.entry.connect("changed", lambda entry: self.__update())
        self.set_extra_child(self.entry)
        self.set_focus(self.entry)

        self.add_response("cancel", _("Cancel"))
        self.add_response("add", _("Change") if note else _("Add"))
        self.set_response_appearance("add", Adw.ResponseAppearance.SUGGESTED)
        self.connect("response", self.__on_response)
        self.__update()

    def __update(self):
        self.set_response_enabled("add", bool(self.entry.get_text().strip()))

    def __on_response(self, dialog, response):
        if response != "add":
            return
        if self.note:
            set_note(self.object.project, self.note.note_id, self.entry.get_text())
        else:
            add_note(self.object, self.entry.get_text())
