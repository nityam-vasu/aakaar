#
# Aakaar - How elements look: style classes, copying a look, and changing several elements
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

from .aakaar_object import AakaarObject
from .aakaar_placement import history_group
from .aakaar_plain_names import get_object_name, get_property_groups
from aakaar import _

# What makes an element look the way it does, besides its style classes
LOOK_PROPERTIES = [
    "opacity", "halign", "valign", "hexpand", "vexpand", "width-request", "height-request", "margin-top", "margin-bottom",
    "margin-start", "margin-end", "spacing", "row-spacing", "column-spacing", "homogeneous", "wrap", "justify", "xalign",
    "yalign", "ellipsize", "pixel-size", "icon-size", "has-frame", "relief", "attributes",
]
MARGINS = ["margin-top", "margin-bottom", "margin-start", "margin-end"]


def get_looks(obj):
    """Style classes GTK and libadwaita have, from the first type which matches"""
    gtk4 = obj.project.target_tk == "gtk-4.0"
    adwaita = "AdwBin" in obj.project.type_info
    # Only the ones which exclude each other
    looks = []

    if obj.info.is_a("GtkButton"):
        looks = [("suggested-action", _("Highlighted")), ("destructive-action", _("Dangerous")), ("flat", _("Flat"))]
    elif obj.info.is_a("GtkLabel") and gtk4:
        looks = [
            ("title-1", _("Very large title")),
            ("title-2", _("Large title")),
            ("title-4", _("Small title")),
            ("heading", _("Heading")),
            ("caption", _("Small text")),
            ("dim-label", _("Dimmed")),
        ]
    elif obj.info.is_a("GtkBox") and adwaita:
        looks = [("card", _("Card"))]
    elif obj.info.is_a("GtkListBox") and adwaita:
        looks = [("boxed-list", _("Card")), ("navigation-sidebar", _("Sidebar"))]

    return looks


def _find_classes(obj):
    """All the style classes, as (container, class) data"""
    return [
        (style, child)
        for style in obj.data
        if style.info.key == "style"
        for child in style.children
        if child.info.key == "class"
    ]


def _get_property_classes(obj):
    """The ones in a property, which is the other way to have them. Agents use it, and some .ui files"""
    prop = obj.properties_dict.get("css-classes", None)
    return [name for name in (prop.value or "").split("\n") if name] if prop and prop.has_value() else []


def _remove_classes(obj, names):
    for style, child in _find_classes(obj):
        if child.get_arg("name") in names:
            style.remove_data(child)

    before = _get_property_classes(obj)
    after = [name for name in before if name not in names]
    if after != before:
        prop = obj.properties_dict["css-classes"]
        if after:
            prop.value = "\n".join(after)
        else:
            prop.reset()


def _remove_empty_styles(obj):
    for style in [data for data in obj.data if data.info.key == "style"]:
        if not style.children:
            obj.remove_data(style)


def get_look(obj):
    known = [name for name, title in get_looks(obj)]
    return next((name for name in get_style_classes(obj) if name in known), None)


def set_look(obj, name):
    """Replace the look, other style classes are left alone"""
    known = [look for look, title in get_looks(obj)]

    if get_look(obj) == name:
        return

    with history_group(obj.project, _("Change look")):
        _remove_classes(obj, known)
        if name:
            _add_class(obj, name)
        else:
            _remove_empty_styles(obj)


def get_style_classes(obj):
    names = [child.get_arg("name") for style, child in _find_classes(obj) if child.get_arg("name")]
    return list(dict.fromkeys([*_get_property_classes(obj), *names]))


def _add_class(obj, name):
    styles = [data for data in obj.data if data.info.key == "style"]

    if not styles:
        data = obj.add_data("style")
        # The listed wrapper is the one which keeps track of children
        styles = [obj.data_dict.get(data.get_id_string(), data)]

    styles[0].add_data("class").set_arg("name", name)


def add_style_class(obj, name):
    if name in get_style_classes(obj):
        return

    with history_group(obj.project, _("Add style {name}").format(name=name)):
        _add_class(obj, name)


def remove_style_class(obj, name):
    with history_group(obj.project, _("Remove style {name}").format(name=name)):
        _remove_classes(obj, [name])
        _remove_empty_styles(obj)


# Copying a look


def can_take_look(obj):
    return isinstance(obj, AakaarObject) and not obj.info.is_builtin and obj.info.is_a("GtkWidget")


def take_look(obj):
    """What give_look() needs, it does not change when the element does"""
    values = {}
    for name in LOOK_PROPERTIES:
        prop = obj.properties_dict.get(name, None)
        if prop and not prop.info.disabled:
            values[name] = (prop.info.type_id, prop.value if prop.has_value() else None)
    return {
        "classes": get_style_classes(obj),
        # Only for the same kind of element, a text is not dangerous like a button
        "looks": [name for name, _title in get_looks(obj)],
        "values": values,
        "is_window": obj.info.is_a("GtkWindow"),
    }


def give_look(look, objects):
    """Returns how many elements have it now"""
    objects = [obj for obj in objects if can_take_look(obj)]
    if not objects:
        return 0

    with history_group(objects[0].project, _("Paste look")):
        for obj in objects:
            own = [name for name, _title in get_looks(obj)]
            wanted = [name for name in look["classes"] if name in own or name not in look["looks"]]
            for name in get_style_classes(obj):
                if name not in wanted:
                    remove_style_class(obj, name)
            for name in wanted:
                add_style_class(obj, name)

            # Where a window is and how large belongs to it
            if look["is_window"] or obj.info.is_a("GtkWindow"):
                continue
            for name, (type_id, value) in look["values"].items():
                prop = obj.properties_dict.get(name, None)
                if prop is None or prop.info.disabled or prop.info.type_id != type_id:
                    continue
                if value is None:
                    if prop.has_value():
                        prop.reset()
                elif prop.value != value:
                    prop.value = value
    return len(objects)


# Several elements


def get_shared_properties(objects):
    """The style and layout properties all of them have, as (title, [(id, plain name)])"""
    retval = []
    for title, properties in get_property_groups():
        if title == _("Text"):
            continue
        shared = []
        for property_id, name in properties:
            props = [obj.properties_dict.get(property_id, None) for obj in objects]
            if all(prop and not prop.info.disabled for prop in props) and len({prop.info.type_id for prop in props}) == 1:
                shared.append((property_id, name))
        if shared:
            retval.append((title, shared))
    return retval


def get_shared_value(objects, property_id):
    """(value of the first one, if all have it)"""
    values = [obj.properties_dict[property_id].value for obj in objects]
    return values[0], len(set(values)) == 1


def set_values(objects, values, message=None):
    """values by property id, for all of the objects in one step"""
    changes = [
        (obj.properties_dict[property_id], value) for obj in objects for property_id, value in values.items()
        if property_id in obj.properties_dict and obj.properties_dict[property_id].value != value
    ]
    if not changes:
        return False

    if message is None:
        message = _("Change {n} elements").format(n=len(objects)) if len(objects) > 1 else \
            _("Change {name}").format(name=get_object_name(objects[0]))
    with history_group(objects[0].project, message):
        for prop, value in changes:
            prop.value = value
    return True


def get_shared_looks(objects):
    looks = get_looks(objects[0])
    return looks if all(get_looks(obj) == looks for obj in objects) else []


def set_shared_look(objects, name):
    with history_group(objects[0].project, _("Change look")):
        for obj in objects:
            set_look(obj, name)
