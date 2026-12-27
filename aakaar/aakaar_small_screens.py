#
# Aakaar - What is different in small windows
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

import re

from gi.repository import Adw
from lxml import etree

from . import _
from .aakaar_placement import history_group
from .aakaar_plain_names import get_object_name

# Windows and dialogs which can have rules, everything else needs something around its contents
HOLDERS = ["AdwWindow", "AdwApplicationWindow", "AdwDialog", "AdwBreakpointBin"]
# These show one of two sides then
SPLIT_VIEWS = ["AdwNavigationSplitView", "AdwOverlaySplitView"]
RULE = "AdwBreakpoint"

DEFAULT_WIDTH = 500
WIDTHS = (200, 1600)
# Without a smallest size the rules do not work
SMALLEST = {"width-request": "320", "height-request": "200"}

# What an element can do, as the property which changes and its value
CHANGES = {"hide": ("visible", "False"), "below": ("orientation", "vertical"), "one": ("collapsed", "True")}

CONDITION = re.compile(r"^\s*max-width:\s*([\d.]+)\s*(?:sp|px|pt)?\s*$")


def get_change_names():
    return {
        None: _("Same as always"),
        "hide": _("Hide it"),
        "below": _("Put what is in it below each other"),
        "one": _("Show one side at a time"),
    }


# The rules in the XML of an AdwBreakpoint

def _parse(fragment):
    try:
        parser = etree.XMLParser(remove_blank_text=True, resolve_entities=False)
        return etree.fromstring(f"<root>{fragment or ''}</root>", parser=parser)
    except etree.XMLSyntaxError:
        return None


def _to_string(root):
    return "\n".join(etree.tostring(child, encoding="unicode").strip() for child in root) or None


def _get_width(root):
    match = CONDITION.match(root.findtext("condition") or "") if root is not None else None
    return round(float(match[1])) if match else None


def _is_same(setter, name, property_id=None):
    return setter.get("object") == name and property_id in [None, setter.get("property")]


# Elements

def _get_root(obj):
    while obj.parent:
        obj = obj.parent
    return obj


def _is_holder(obj):
    return any(obj.info.is_a(name) for name in HOLDERS)


def _get_children(obj):
    return [obj.get_item(i) for i in range(obj.get_n_items())]


def _find_holder(obj):
    """What has the rules for an element, None if there is nothing yet"""
    root = _get_root(obj)
    if _is_holder(root):
        return root
    parent = obj.parent
    while parent:
        if _is_holder(parent):
            return parent
        parent = parent.parent
    return next((child for child in _get_children(root) if _is_holder(child)), None)


def _find_rule(obj):
    """The AdwBreakpoint for small screens of the window an element is in, with its XML"""
    holder = _find_holder(obj)
    for child in _get_children(holder) if holder else []:
        if child.type_id == RULE:
            root = _parse(child.custom_fragment)
            if _get_width(root) is not None:
                return child, root
    return None, None


def get_missing(obj):
    """Why an element can not have rules: "gtk4", "libadwaita" or "window". None if it can"""
    project = obj.project
    if project.target_tk == "gtk+-3.0":
        return "gtk4"
    library = project.library_info.get("libadwaita", None)
    if library is None:
        return "gtk4"
    if not library.enabled or RULE not in project.type_info:
        return "libadwaita"
    root = _get_root(obj)
    return None if _is_holder(root) or root.info.is_a("GtkWindow") else "window"


def get_changes(obj):
    """What can be different for an element in a small window"""
    if not obj.info.is_a("GtkWidget") or obj.parent is None or _is_holder(obj):
        return []
    changes = ["hide"]
    if any(obj.info.is_a(name) for name in SPLIT_VIEWS):
        changes.insert(0, "one")
    orientation = obj.properties_dict.get("orientation", None)
    if orientation and obj.get_n_items() and (orientation.value or orientation.info.default_value) == "horizontal":
        changes.insert(0, "below")
    current = get_change(obj)
    return changes if current is None or current in changes else [current, *changes]


def get_change(obj):
    """The one it has, None if it is the same as always"""
    _rule, root = _find_rule(obj)
    if root is None or not obj.name:
        return None
    for change, (property_id, value) in CHANGES.items():
        if any(_is_same(s, obj.name, property_id) and (s.text or "").strip().lower() in [value.lower(), "1"]
               or _is_same(s, obj.name, property_id) and value == "False" and (s.text or "").strip().lower() == "0"
               for s in root.iter("setter")):
            return change
    return None


def get_width(obj):
    """Windows which are narrower than this are small"""
    _rule, root = _find_rule(obj)
    return _get_width(root) or DEFAULT_WIDTH


def _create_holder(obj):
    """A window of GTK gets something around its contents, it is the same for the eye"""
    root = _get_root(obj)
    project = obj.project
    content = next(
        child for child in _get_children(root)
        if child.info.is_a("GtkWidget") and child.type != "titlebar" and child.internal is None
    )
    project.add_parent("AdwBreakpointBin", content)
    return content.parent


def _set_smallest_size(holder):
    for name, value in SMALLEST.items():
        prop = holder.properties_dict.get(name, None)
        if prop and prop.value in [None, "", "-1", "0"]:
            prop.value = value


def _create_rule(obj, width):
    holder = _find_holder(obj) or _create_holder(obj)
    _set_smallest_size(holder)
    project = obj.project
    rule = project.add_object(obj.ui_id, RULE, None, holder.object_id)
    rule.custom_fragment = f"<condition>max-width: {width}sp</condition>"
    return rule, _parse(rule.custom_fragment)


def _get_new_name(obj):
    """Rules find elements by their name in code"""
    base = re.sub(r"^(Gtk|Adw)", "", obj.type_id)
    base = re.sub(r"(?<=[a-z])(?=[A-Z])", "_", base).lower()
    n = 1
    while obj.project.get_object_by_name(obj.ui_id, f"{base}{n}"):
        n += 1
    return f"{base}{n}"


def set_change(obj, change):
    """change is one of get_changes(), or None. It is one step to undo"""
    if change == get_change(obj):
        return False

    project = obj.project
    # The first rule moves what is in the window, and the tree selects something else then
    selection = list(project.get_selection())
    with history_group(project, _("Change {name} on small screens").format(name=get_object_name(obj))):
        rule, root = _find_rule(obj)
        if rule is None:
            rule, root = _create_rule(obj, DEFAULT_WIDTH)
        if not obj.name:
            obj.name = _get_new_name(obj)

        for setter in list(root.iter("setter")):
            if any(_is_same(setter, obj.name, property_id) for property_id, _value in CHANGES.values()):
                root.remove(setter)
        if change:
            property_id, value = CHANGES[change]
            setter = etree.SubElement(root, "setter", object=obj.name, property=property_id)
            setter.text = value

        if root.find("setter") is None:
            project.remove_object(rule)
        else:
            rule.custom_fragment = _to_string(root)
    if list(project.get_selection()) != selection:
        project.set_selection(selection)
    return True


def set_width(obj, width):
    rule, root = _find_rule(obj)
    if rule is None or _get_width(root) == width:
        return False
    with history_group(obj.project, _("Change what a small screen is")):
        root.find("condition").text = f"max-width: {width}sp"
        rule.custom_fragment = _to_string(root)
    return True


# Any rule, for agents

def describe_rule(rule):
    """When an AdwBreakpoint is active and what is different then"""
    root = _parse(rule.custom_fragment)
    if root is None:
        return {}
    return {
        "condition": (root.findtext("condition") or "").strip(),
        "setters": [
            {"object": s.get("object"), "property": s.get("property"), "value": s.text or ""} for s in root.iter("setter")
        ],
    }


def is_condition(text):
    """If Libadwaita understands it. It takes some for nothing, which would never be true"""
    condition = Adw.BreakpointCondition.parse(text) if text.strip() else None
    return condition is not None and bool(condition.to_string())


def can_have_rules(obj):
    """If obj is a window or something else rules are for. One of GTK needs contents"""
    return _is_holder(obj) or obj.info.is_a("GtkWindow") and any(
        child.info.is_a("GtkWidget") and child.type != "titlebar" for child in _get_children(obj)
    )


def set_rule(obj, condition, setters):
    """
    obj is an AdwBreakpoint to change, or a window which gets a new one. setters are (object, property name, value).
    The caller makes it one step to undo. Returns the AdwBreakpoint.
    """
    project = obj.project
    root = etree.Element("root")
    etree.SubElement(root, "condition").text = condition
    for target, property_id, value in setters:
        if not target.name:
            target.name = _get_new_name(target)
        etree.SubElement(root, "setter", object=target.name, property=property_id).text = value

    if obj.type_id != RULE:
        holder = obj if _is_holder(obj) else _find_holder(obj) or _create_holder(obj)
        _set_smallest_size(holder)
        obj = project.add_object(obj.ui_id, RULE, None, holder.object_id)
    obj.custom_fragment = _to_string(root)
    return obj


# Names

def _get_rules(project, ui_id):
    rows = project.db.execute(
        "SELECT object_id FROM object WHERE ui_id=? AND type_id=? AND custom_fragment IS NOT NULL;", (ui_id, RULE)
    ).fetchall()
    return [rule for row in rows if (rule := project.get_object_by_id(ui_id, row[0]))]


def has_rules_about(project, ui_id, names):
    names = [name for name in names if name]
    if not names:
        return False
    fragments = [_parse(rule.custom_fragment) for rule in _get_rules(project, ui_id)]
    return any(setter.get("object") in names for root in fragments if root is not None for setter in root.iter("setter"))


def rename_in_rules(project, ui_id, old, new):
    """Rules which are about an element with another name now"""
    if not old:
        return
    for rule in _get_rules(project, ui_id):
        root = _parse(rule.custom_fragment)
        setters = [s for s in root.iter("setter") if _is_same(s, old)] if root is not None else []
        for setter in setters:
            if new:
                setter.set("object", new)
            else:
                root.remove(setter)
        if setters:
            rule.custom_fragment = _to_string(root)


def translate_rules(fragment, get_object_id):
    """The nodes for the canvas, where every element has another name. Without the ones about nothing"""
    root = _parse(fragment)
    if root is None:
        return []
    nodes = []
    for node in root:
        if node.tag == "setter":
            if (object_id := get_object_id(node.get("object"))) is None:
                continue
            node.set("object", object_id)
        nodes.append(node)
    return nodes
