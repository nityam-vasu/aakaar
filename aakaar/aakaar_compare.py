#
# Aakaar - What is different between two versions of a project, in plain words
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

import difflib
import os

from lxml import etree

from .aakaar_links import get_action_title
from .aakaar_plain_names import TEXT_PROPERTIES, get_property_name, get_type_name
from aakaar import _

# More of a text would not fit in a line
MAX_LENGTH = 40


class AakaarChange:
    """One line about what is different. name is the element in a version which has it, if it has a name"""

    def __init__(self, text, key, name=None, kind="changed"):
        self.text = text
        # Which file, see AakaarContents.get_parts()
        self.key = key
        self.name = name
        # "added", "removed", "moved" or "changed"
        self.kind = kind

    def __repr__(self):
        return f"AakaarChange<{self.file_title}: {self.text}>"

    @property
    def file_title(self):
        tag, name = self.key
        if isinstance(name, str):
            return os.path.basename(name)
        return {
            "ui": _("Screen {n}, not named yet"),
            "css": _("Styles {n}, not named yet"),
            "gresources": _("Bundle {n}, not named yet"),
        }[tag].format(n=name + 1)


def _shorten(text):
    text = " ".join((text or "").split())
    return text if len(text) <= MAX_LENGTH else text[: MAX_LENGTH - 1].rstrip() + "…"


def _quote(text):
    return f"“{_shorten(text)}”"


class _Element:
    """An object of a UI file with what is not another object in it"""

    def __init__(self, node, parent=None, place=""):
        self.parent = parent
        # The property it is the value of, or the kind of child it is
        self.place = place
        self.name = node.get("id")
        self.type_id = node.get("parent") or node.get("class") or node.get("type") or node.tag
        if node.tag == "template":
            self.name = node.get("class")

        self.values, self.layout, self.signals, self.other = {}, {}, {}, []
        self.styles = []
        self.children = []

        for child in node:
            if not isinstance(child.tag, str):
                continue
            if child.tag == "property":
                self.__read_property(child)
            elif child.tag == "child":
                for grandchild in child:
                    if grandchild.tag in ("object", "template"):
                        kind = child.get("type") or child.get("internal-child") or ""
                        self.children.append(_Element(grandchild, self, kind))
                    elif grandchild.tag == "packing":
                        self.children[-1].layout = self.__read_values(grandchild) if self.children else {}
            elif child.tag == "signal":
                name = child.get("name")
                self.signals[name, child.get("handler")] = dict(child.attrib)
            elif child.tag == "style":
                self.styles = sorted(style.get("name") or "" for style in child.findall("class"))
            elif child.tag == "layout":
                self.layout = self.__read_values(child)
            else:
                self.other.append(self.__get_text(child))

    def __get_text(self, node):
        return etree.tostring(node, with_tail=False).decode()

    def __read_values(self, node):
        return {child.get("name"): (child.text or "").strip() for child in node.findall("property")}

    def __read_property(self, node):
        name = node.get("name")
        objects = [child for child in node if child.tag == "object"]
        if objects:
            self.children += [_Element(child, self, name) for child in objects]
        elif node.get("bind-source"):
            self.values[name] = _("the value of {name}").format(name=node.get("bind-source"))
        elif len(node):
            self.other.append(self.__get_text(node))
        else:
            self.values[name] = (node.text or "").strip()

    @property
    def text(self):
        return next((self.values[name] for name in TEXT_PROPERTIES if self.values.get(name)), None)

    @property
    def title(self):
        """Button “Save”, or its name in code"""
        if self.type_id == "GtkBox":
            title = _("Column") if self.values.get("orientation") == "vertical" else _("Row")
        else:
            title = get_type_name(self.type_id)
        return " ".join(filter(None, [title, _quote(self.text) if self.text else self.name]))

    @property
    def signature(self):
        """What to find an element without a name by"""
        return self.type_id, self.place, self.text

    def walk(self):
        yield self
        for child in self.children:
            yield from child.walk()


class _Screen:
    def __init__(self, data):
        root = etree.fromstring(data) if data.strip() else []
        nodes = [node for node in root if node.tag in ("object", "template", "menu")]
        self.toplevels = [_Element(node) for node in nodes]
        self.elements = [element for toplevel in self.toplevels for element in toplevel.walk()]
        self.names = {element.name: element for element in self.elements if element.name}


def _match_unnamed(before, after, pairs):
    """Pair the ones without a name of two lists, first the ones which look the same, then the ones of the same type"""
    for get_key in (lambda element: element.signature, lambda element: (element.type_id, element.place)):
        old = [element for element in before if not element.name and element not in pairs]
        new = [element for element in after if not element.name and element not in pairs.values()]
        matcher = difflib.SequenceMatcher(None, [get_key(e) for e in old], [get_key(e) for e in new], autojunk=False)
        for a, b, size in matcher.get_matching_blocks():
            for i in range(size):
                pairs[old[a + i]] = new[b + i]


def _match(before, after):
    """{element before: the same one after}"""
    pairs = {element: after.names[name] for name, element in before.names.items() if name in after.names}
    pairs = {old: new for old, new in pairs.items() if old.type_id == new.type_id}

    _match_unnamed(before.toplevels, after.toplevels, pairs)
    for element in before.elements:
        # Parents come before their children
        if element in pairs:
            _match_unnamed(element.children, pairs[element].children, pairs)
    return pairs


def _is_inside(element, elements):
    while element := element.parent:
        if element in elements:
            return True
    return False


def _get_parent_title(element):
    return element.parent.title if element.parent else None


def _compare_values(before, after, add):
    # What the user knows it by
    title = before.title

    for values, other, get_text in (
        (before.values, after.values, lambda name: get_property_name(name)),
        (before.layout, after.layout, lambda name: _("Place, {property}").format(property=get_property_name(name).lower())),
    ):
        for name in list(dict.fromkeys([*values, *other])):
            old, new = values.get(name), other.get(name)
            if old == new:
                continue
            words = {"name": title, "property": get_text(name), "old": _quote(old), "new": _quote(new)}
            if old is None:
                add(_("{name}: {property} is {new}").format(**words))
            elif new is None:
                add(_("{name}: {property} is not set anymore, it was {old}").format(**words))
            else:
                add(_("{name}: {property} is {new}, it was {old}").format(**words))

    for style in after.styles:
        if style not in before.styles:
            add(_("{name}: has the style {style}").format(name=title, style=style))
    for style in before.styles:
        if style not in after.styles:
            add(_("{name}: does not have the style {style} anymore").format(name=title, style=style))

    for key, signal in after.signals.items():
        if key not in before.signals:
            add(_("{name}: runs {handler} for {signal}").format(name=title, handler=key[1], signal=key[0]))
        elif signal != before.signals[key]:
            add(_("{name}: the options of {signal} changed").format(name=title, signal=key[0]))
    for key in before.signals:
        if key not in after.signals:
            add(_("{name}: does not run {handler} for {signal} anymore").format(name=title, handler=key[1], signal=key[0]))

    if sorted(before.other) != sorted(after.other):
        add(_("{name}: details changed").format(name=title))


def _get_moved(before, after, pairs):
    """The elements which are in another place, not the ones which moved because of them"""
    moved = set()

    for old, new in pairs.items():
        old_parent, new_parent = old.parent, new.parent
        if (old_parent is None) != (new_parent is None) or old.place != new.place:
            moved.add(new)
        elif old_parent and pairs.get(old_parent) is not new_parent:
            moved.add(new)

    for old_parent, new_parent in [(None, None), *pairs.items()]:
        old_children = old_parent.children if old_parent else before.toplevels
        new_children = new_parent.children if new_parent else after.toplevels
        old = [pairs[child] for child in old_children if child in pairs and pairs[child] in new_children]
        new = [child for child in new_children if child in old]
        if old != new:
            kept = {id(old[a + i]) for a, b, size in difflib.SequenceMatcher(None, old, new, autojunk=False)
                    .get_matching_blocks() for i in range(size)}
            moved |= {child for child in new if id(child) not in kept}
    return moved


def _compare_screen(key, before, after):
    changes = []
    before, after = _Screen(before), _Screen(after)
    pairs = _match(before, after)
    matched = set(pairs.values())
    added = {element for element in after.elements if element not in matched}
    removed = {element for element in before.elements if element not in pairs}
    moved = _get_moved(before, after, pairs)

    def add(text, element, kind="changed"):
        changes.append(AakaarChange(text, key, element.name, kind))

    originals = {new: old for old, new in pairs.items()}
    for element in after.elements:
        parent = _get_parent_title(element)
        if element in added:
            # What is in it comes with it
            if _is_inside(element, added):
                continue
            text = _("{name} was added to {parent}") if parent else _("{name} was added")
            add(text.format(name=element.title, parent=parent), element, "added")
            continue

        if element in moved:
            text = _("{name} was moved in {parent}") if parent else _("{name} was moved")
            add(text.format(name=element.title, parent=parent), element, "moved")
        _compare_values(originals[element], element, lambda text, element=element: add(text, element))

    for element in before.elements:
        if element in removed and not _is_inside(element, removed):
            parent = _get_parent_title(element)
            text = _("{name} was removed from {parent}") if parent else _("{name} was removed")
            add(text.format(name=element.title, parent=parent), element, "removed")

    return changes


def _compare_links(key, before, after):
    def get_links(node):
        return {(link.get("source"), link.get("target"), link.get("action")): link for link in node.findall("link")}

    before, after = get_links(before), get_links(after)
    changes = []
    for links, other, kind, text in (
        (after, before, "added", _("New link: {source} → {action} {target}")),
        (before, after, "removed", _("The link {source} → {action} {target} was removed")),
    ):
        for source, target, action in [link for link in links if link not in other]:
            line = text.format(source=source, action=get_action_title(action).lower(), target=target)
            changes.append(AakaarChange(line, key, source, kind))
    return changes


def _compare_lines(key, before, after):
    lines = [line for line in difflib.ndiff(before.decode().splitlines(), after.decode().splitlines())]
    added, removed = sum(line.startswith("+ ") for line in lines), sum(line.startswith("- ") for line in lines)
    if not added and not removed:
        return []
    text = _("{added} lines were added and {removed} removed").format(added=added, removed=removed)
    return [AakaarChange(text, key)]


def get_changes(before, after):
    """List of AakaarChange between two AakaarContents, in the order of the files"""
    old_parts, new_parts = before.get_parts(), after.get_parts()
    changes = []

    for key in list(dict.fromkeys([*new_parts, *old_parts])):
        if key not in old_parts:
            texts = {"ui": _("New screen"), "css": _("New styles"), "gresources": _("New resource bundle")}
            changes.append(AakaarChange(texts[key[0]], key, kind="added"))
            continue
        if key not in new_parts:
            changes.append(AakaarChange(_("Not in the project anymore"), key, kind="removed"))
            continue

        (old_node, old_data), (new_node, new_data) = old_parts[key], new_parts[key]
        found = []
        if old_data != new_data:
            found = (_compare_screen if key[0] == "ui" else _compare_lines)(key, old_data, new_data)
        if key[0] == "ui":
            found += _compare_links(key, old_node, new_node)

        def get_rest(node):
            """Priority of styles, the styles of a screen and the like"""
            return sorted(node.attrib.items()), sorted(
                etree.tostring(child, with_tail=False) for child in node if child.tag not in ("content", "link")
            )

        if get_rest(old_node) != get_rest(new_node) or (old_data != new_data and not found):
            found.append(AakaarChange(_("The settings of the file changed"), key))
        changes += found

    return changes
