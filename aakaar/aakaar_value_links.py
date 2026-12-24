#
# Properties which follow the ones of other elements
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

from gi.repository import GObject

from .aakaar_placement import history_group
from .aakaar_plain_names import get_property_name, get_property_names, has_plain_name
from aakaar import _

# What the user changes in an element, most likely what somebody wants to follow
MAIN_VALUES = ["text", "active", "value", "selected", "label", "title"]

# Types only the editors know about
VALUE_TYPES = {"AakaarText": "gchararray", "AakaarIconName": "gchararray"}


def get_compatible_properties(obj, target_info):
    """
    Properties of obj which can be the source of a binding for a property with target_info, as (property, sure).
    It is not sure when the types are not available here to check.
    """
    type_info = obj.project.type_info
    target_type = VALUE_TYPES.get(target_info.type_id, target_info.type_id)
    target_type_info = type_info.get(target_type, None)
    target_is_object = target_info.is_object
    target_is_iface = target_type_info.parent_id == "interface" if target_type_info else False

    for prop in sorted(obj.properties, key=lambda p: p.property_id):
        info = prop.info

        if info.is_a11y:
            continue

        # Ignore construct only properties
        if info.construct_only:
            continue

        source_type = VALUE_TYPES.get(info.type_id, info.type_id)
        source_type_info = type_info.get(source_type, None)
        source_is_object = info.is_object
        source_is_iface = source_type_info.parent_id == "interface" if source_type_info else False

        if target_is_object or target_is_iface:
            # Ignore non object properties
            if not source_is_object and not source_is_iface:
                continue

            # Ignore object properties of a different type
            if source_type_info and not source_type_info.is_a(target_info.type_id):
                continue
        elif source_is_object or source_is_iface:
            continue

        # Enums and Flags has to be the same type
        if target_type_info and target_type_info.parent_id in ["flags", "enum"] and source_type != target_type:
            continue

        if source_type_info and source_type_info.parent_id in ["flags", "enum"] and source_type != target_type:
            continue

        compatible = source_type == target_type

        if not compatible:
            try:
                gtype_id = GObject.type_from_name(source_type)
                gtarget_id = GObject.type_from_name(target_type)
                if gtype_id and gtarget_id:
                    compatible = GObject.Value.type_compatible(gtype_id, gtarget_id)
                    if not compatible:
                        compatible = GObject.Value.type_transformable(gtype_id, gtarget_id)
            except Exception as e:  # noqa F841
                yield prop, False
                continue

        if compatible:
            yield prop, True


def get_linked_properties(obj):
    """Properties which follow something else"""
    rows = obj.project.db.execute(
        """
        SELECT property_id FROM object_property
        WHERE ui_id=? AND object_id=? AND (bind_property_id IS NOT NULL OR binding_expression_id IS NOT NULL)
        ORDER BY property_id;
        """,
        (obj.ui_id, obj.object_id),
    ).fetchall()
    return [prop for prop in (obj.properties_dict.get(row[0], None) for row in rows) if prop]


def get_target_properties(obj):
    """Properties which can follow something else, the common ones first"""
    names = list(get_property_names())
    props = [
        p for p in obj.properties if p.info and not (p.info.disabled or p.info.construct_only or p.info.is_a11y)
    ]
    return sorted(props, key=lambda p: (names.index(p.property_id) if p.property_id in names else len(names), p.property_id))


def get_sources(prop):
    """Elements with something prop can follow, as (object, properties)"""
    obj = prop.object
    # Elements of the same type have the same properties
    usable = {}
    retval = []

    rows = obj.project.db.execute("SELECT object_id FROM object WHERE ui_id=? ORDER BY object_id;", (obj.ui_id,)).fetchall()
    for row in rows:
        source = obj.project.get_object_by_id(obj.ui_id, row[0])
        if source is None or source is obj or source.info.is_builtin or not has_plain_name(source):
            continue

        if source.type_id not in usable:
            ids = [p.property_id for p, sure in get_compatible_properties(source, prop.info) if sure]
            usable[source.type_id] = sorted(
                ids, key=lambda i: (MAIN_VALUES.index(i) if i in MAIN_VALUES else len(MAIN_VALUES), i)
            )

        if usable[source.type_id]:
            retval.append((source, [source.properties_dict[i] for i in usable[source.type_id]]))

    return retval


def link_value(prop, source_prop, both_ways=False):
    """Make prop have always the value of source_prop"""
    names = {"name": get_property_name(prop.property_id), "source": get_property_name(source_prop.property_id)}

    with history_group(prop.project, _("Link {name} to {source}").format(**names)):
        # It can not follow two things
        prop.clear_binding()
        source_prop.object.ensure_name()
        prop.bind_property = source_prop
        prop.bind_flags = "bidirectional | sync-create" if both_ways else "sync-create"
