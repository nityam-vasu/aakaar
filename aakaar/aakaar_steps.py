#
# Aakaar - What a step of the history did, in plain words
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

import json

from . import _
from .aakaar_plain_names import get_object_name, get_object_text, get_property_name, get_type_name

MAX_LENGTH = 40


def _shorten(value):
    text = " ".join(str(value).split())
    return text if len(text) <= MAX_LENGTH else text[:MAX_LENGTH - 1].rstrip() + "…"


def _describe(obj):
    """Button “Save”, or only Button if it has no text"""
    text = get_object_text(obj)
    return f"{get_object_name(obj)} {text}" if text.startswith("“") else get_object_name(obj)


def _describe_property(project, data, is_unset):
    ui_id, object_id, _owner_id, property_id, value = data[:5]
    obj = project.get_object_by_id(ui_id, object_id)
    if obj is None or property_id.startswith("aakaar-a11y"):
        return None

    prop, name = obj.properties_dict.get(property_id, None), get_property_name(property_id)
    # What it says is what it is about
    is_text = prop is not None and _describe(obj).endswith(f"“{prop.value}”")
    what = get_object_name(obj) if is_text else _describe(obj)
    if is_unset or value is None:
        return _("{name}: {property} is not set anymore").format(name=what, property=name)
    if prop and prop.info.is_object:
        target = project.get_object_by_id(ui_id, int(value)) if str(value).isdigit() else None
        value = _describe(target) if target else value
    elif value in ("True", "False"):
        value = _("on") if value == "True" else _("off")
    elif is_text:
        value = f"“{_shorten(value)}”"
    return _("{name}: {property} is {value}").format(name=what, property=name, value=_shorten(value))


def get_step_text(project, index, message):
    """message is the one for developers, which is used for what is not done often"""
    row = project.db.execute(
        "SELECT command, table_name, columns, message, old_values, new_values FROM history WHERE history_id=?;", (index,)
    ).fetchone()
    if row is None or row[3] is not None:
        return message

    command, table, columns, _message, old_values, new_values = row
    data = json.loads((old_values if command == "DELETE" else new_values) or "null")
    text = None
    if data and table == "object_property" and (json.loads(columns or "null") or ["value"]) == ["value"]:
        text = _describe_property(project, data, command == "DELETE")
    elif data and table == "object" and command in ("INSERT", "DELETE"):
        obj = project.get_object_by_id(data[0], data[1]) if command == "INSERT" else None
        name = _describe(obj) if obj else get_type_name(data[2])
        text = (_("Add {name}") if command == "INSERT" else _("Remove {name}")).format(name=name)
    return text or message


def get_steps(project):
    """Like get_history(), in plain words"""
    return [(index, get_step_text(project, index, message)) for index, message in project.get_history()]


def get_undo_redo_text(project):
    """Like get_undo_redo_msg(), in plain words"""
    index = project.history_index
    return [get_step_text(project, i, message) for i, message in zip([index, index + 1], project.get_undo_redo_msg())]
