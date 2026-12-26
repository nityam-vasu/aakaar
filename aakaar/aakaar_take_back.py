#
# Aakaar - Take back some of the changes between two versions, and keep everything else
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
A change is found between two versions of the project, before and after an agent saved. The project can be different by
now, so each change is looked for in what is there today, and only that is put back.
"""

import copy
import difflib

from lxml import etree
from lxml.builder import E

from .aakaar_compare import (
    Screen, get_changes, get_links, get_moved, get_notes, get_rest, is_rest, match, parse_screen
)
from .aakaar_contents import AakaarContents
from .aakaar_placement import has_room_for_one
from .aakaar_project import AakaarProject
from .aakaar_update import update_project
from aakaar import _, getLogger

logger = getLogger(__name__)

# The change can be taken back
THERE = "there"
# Somebody changed the same thing afterwards, which gets lost too
CHANGED = "changed"
# It is not in the project, because it was taken back or because of something else
GONE = "gone"
# There is no way to do it
IMPOSSIBLE = "impossible"


class CanNotTakeBack(Exception):
    """The text says why, for the user"""


def _get_wrapper(node):
    """The <child> or <property> an object is in, or the object if it is not in another one"""
    parent = node.getparent()
    return parent if parent is not None and parent.tag in ("child", "property") else node


def _detach(node):
    wrapper = _get_wrapper(node)
    wrapper.getparent().remove(wrapper)


def _get_text(node):
    """To compare nodes whatever the space in them"""
    node = copy.deepcopy(node)
    for child in node.iter():
        child.tail = None
        if len(child):
            child.text = None
    return etree.tostring(node, method="c14n")


def _is_in(node, container):
    while node is not None:
        if node is container:
            return True
        node = node.getparent()
    return False


def _get_topmost(element, condition):
    """The elements inside of this one which fulfil condition, but not the ones inside of them"""
    found = []
    for child in element.children:
        found += [child] if condition(child) else _get_topmost(child, condition)
    return found


def merge_lines(base, mine, theirs):
    """mine with the changes from base to theirs, None if both changed the same lines"""
    base, mine, theirs = [data.splitlines(keepends=True) for data in (base, mine, theirs)]

    def get_edits(other):
        matcher = difflib.SequenceMatcher(None, base, other, autojunk=False)
        return [(i1, i2, other[j1:j2]) for tag, i1, i2, j1, j2 in matcher.get_opcodes() if tag != "equal"]

    edits = get_edits(mine)
    for start, end, lines in get_edits(theirs):
        if (start, end, lines) in edits:
            continue
        if any(start == i1 or (start < i2 and i1 < end) for i1, i2, _lines in edits):
            return None
        edits.append((start, end, lines))

    for start, end, lines in sorted(edits, key=lambda edit: edit[:2], reverse=True):
        base[start:end] = lines
    return b"".join(base)


class _Now:
    """Which elements of a screen today are the ones of both versions"""

    def __init__(self, comparison, root):
        self.comparison = comparison
        self.root = root
        self.screen = Screen(root)
        self.from_after = match(comparison.after, self.screen)
        self.from_before = match(comparison.before, self.screen)
        self.to_after = {now: new for new, now in self.from_after.items()}
        self.__moved = None

    def find(self, old):
        """An element of the version before"""
        if new := self.comparison.pairs.get(old):
            return self.from_after.get(new)

        # It was removed, but it can be back
        now = self.from_before.get(old)
        if now and now not in self.to_after and (now.name or now.signature == old.signature):
            return now
        return None

    def is_moved(self, now):
        """It is not where it was before the version"""
        if self.__moved is None:
            self.__moved = get_moved(self.comparison.before, self.screen, self.from_before)
        return now in self.__moved

    def get_original(self, now):
        return self.comparison.originals.get(self.to_after.get(now))

    def is_added(self, now):
        """The version added it"""
        return now in self.to_after and self.get_original(now) is None


class _Draft:
    """The project while it is being changed"""

    def __init__(self, contents):
        self.files = dict(contents.files)
        parts = contents.get_parts()
        self.nodes = {key: node for key, (node, _data) in parts.items()}
        self.root = next((node.getparent() for node in self.nodes.values()), None)
        if self.root is None:
            self.root = etree.fromstring(contents.project)
        self.data = {key: data for key, (_node, data) in parts.items()}
        # The ones which were looked into, and the ones to write
        self.screens = {}
        self.changed = set()
        self.__now = {}

    def copy(self):
        other = copy.copy(self)
        other.root = copy.deepcopy(self.root)
        twins = dict(zip(self.root.iter(), other.root.iter()))
        other.nodes = {key: twins[node] for key, node in self.nodes.items()}
        other.files, other.data, other.changed = dict(self.files), dict(self.data), set(self.changed)
        other.screens = {key: copy.deepcopy(root) for key, root in self.screens.items()}
        other.__now = {}
        return other

    def get_screen(self, key):
        if key not in self.screens:
            self.screens[key] = parse_screen(self.data[key])
        return self.screens[key]

    def get_now(self, change):
        found = self.__now.get(change.key)
        if found is None or found.comparison is not change.comparison:
            found = self.__now[change.key] = _Now(change.comparison, self.get_screen(change.key))
        return found

    def touch(self, key):
        """The screen is different now"""
        self.changed.add(key)
        self.__now.pop(key, None)

    def set_data(self, key, data):
        self.data[key] = data
        self.screens.pop(key, None)
        self.__now.pop(key, None)
        if isinstance(key[1], str):
            self.files[key[1]] = data
        else:
            content = self.nodes[key].find("content")
            if content is None:
                content = etree.SubElement(self.nodes[key], "content")
            content.text = etree.CDATA(data.decode())

    def add(self, key, node, data):
        self.nodes[key] = copy.deepcopy(node)
        self.root.append(self.nodes[key])
        self.set_data(key, data)

    def remove(self, key):
        self.root.remove(self.nodes.pop(key))
        self.data.pop(key)
        self.screens.pop(key, None)
        self.changed.discard(key)
        self.files.pop(key[1], None)

    def get_contents(self):
        for key in list(self.changed):
            self.set_data(key, etree.tostring(self.get_screen(key), encoding="UTF-8", xml_declaration=True))
        self.changed.clear()
        return AakaarContents(etree.tostring(self.root, encoding="UTF-8", xml_declaration=True), self.files)


# What has to be there for the others is first
ORDER = [
    ("file", "removed"), ("element", "removed"), ("element", "moved"), ("value", None), ("layout", None), ("style", None),
    ("signal", None), ("other", None), ("rest", None), ("data", None), ("link", None), ("note", None),
    ("element", "added"),
    ("file", "added"),
]


def _get_order(change):
    return next(i for i, (what, kind) in enumerate(ORDER) if change.what == what and kind in (None, change.kind))


class AakaarTakeBack:
    """The changes between two versions and what can be done about them in the open project"""

    def __init__(self, project, before, after):
        self.__project = project
        self.__before = before.get_parts()
        self.__after = after.get_parts()
        self.changes = get_changes(before, after)
        self.refresh()

    def refresh(self):
        """The project is different now"""
        self.__draft = _Draft(self.__project.get_contents())

    def get_state(self, change):
        """One of the states above, and the reason if it is not possible"""
        return self.__get_state(self.__draft, change)

    def take_back(self, changes, force=False, message=None):
        """
        One undo step for all of them. The ones which are not there are left out, and without force the ones somebody
        changed again too. Returns how many it were, the only one raises CanNotTakeBack if it is not possible.
        """
        draft, done = _Draft(self.__project.get_contents()), []
        # Taking back one of them can change what another one is about, that was not somebody else
        untouched = [change for change in changes if self.__get_state(draft, change)[0] == THERE]

        for change in sorted(changes, key=_get_order):
            state, reason = self.__get_state(draft, change)
            if state == CHANGED and change in untouched:
                state = THERE
            try:
                if state == IMPOSSIBLE:
                    raise CanNotTakeBack(reason)
                if state == THERE or state == CHANGED and force:
                    attempt = draft.copy()
                    self.__apply(attempt, change)
                    draft = attempt
                    done.append(change)
            except CanNotTakeBack:
                if len(changes) == 1:
                    raise

        if done:
            n = len(done)
            text = _("Take back {n} changes").format(n=n) if n > 1 else _("Take back: {change}").format(change=done[0].text)
            self.__update(draft.get_contents(), message or text)
            self.refresh()
        return len(done)

    def __update(self, contents, message):
        reason = _("It can not be taken back by itself")
        try:
            # The way Aakaar writes it, or it would not be the same after the update
            fresh = AakaarProject(filename=self.__project.filename, contents=contents)
        except Exception as e:
            logger.warning("What is left can not be loaded", exc_info=True)
            raise CanNotTakeBack(reason) from e

        if not fresh.is_complete or not update_project(self.__project, fresh.get_contents(), message):
            raise CanNotTakeBack(reason)

    # What is there

    def __get_state(self, draft, change):
        key = change.key
        if change.what == "file":
            return self.__get_file_state(draft, change)
        if key not in draft.nodes:
            return GONE, None
        if change.what == "data":
            return self.__get_data_state(draft, key)
        if change.what == "rest":
            return self.__get_value_state(get_rest(draft.nodes[key]), get_rest(self.__before[key][0]),
                                          get_rest(self.__after[key][0]))

        if change.what == "link":
            return self.__get_link_state(draft, change)
        if change.what == "note":
            is_there = change.detail in get_notes(draft.nodes[key])
            return (THERE if is_there == (change.kind == "added") else GONE), None
        now = draft.get_now(change)
        if change.what == "element":
            return getattr(self, f"_get_{change.kind}_state")(now, change)

        if (element := now.from_after.get(change.new)) is None:
            return GONE, None
        return self.__get_value_state(
            *(self.__get_value(e, change) for e in (element, change.old, change.new))
        )

    def __get_value(self, element, change):
        if change.what == "style":
            return change.detail in element.styles
        if change.what == "signal":
            return element.signals.get(change.detail)
        if change.what == "other":
            return sorted(element.other)
        return (element.values if change.what == "value" else element.layout).get(change.detail)

    def __get_value_state(self, now, old, new):
        if now == new:
            return THERE, None
        return (GONE if now == old else CHANGED), None

    def __get_file_state(self, draft, change):
        key = change.key
        if (key in draft.nodes) != (change.kind == "added"):
            return GONE, None
        if not isinstance(key[1], str):
            return IMPOSSIBLE, _("It does not have a file name")
        if change.kind == "removed":
            return THERE, None

        node, data = self.__after[key]
        same = draft.data[key] == data and get_rest(draft.nodes[key]) == get_rest(node)
        return (THERE if same else CHANGED), None

    def __get_data_state(self, draft, key):
        now, old, new = draft.data[key], self.__before[key][1], self.__after[key][1]
        merged = merge_lines(new, now, old)
        if merged is None:
            return IMPOSSIBLE, _("The same lines were changed again since then")
        return (GONE if merged == now else THERE), None

    def __get_link_state(self, draft, change):
        link = change.detail
        ends = link.get("source"), link.get("target")
        is_there = (*ends, link.get("action")) in get_links(draft.nodes[change.key])
        if is_there != (change.kind == "added"):
            return GONE, None

        names = Screen(draft.get_screen(change.key)).names
        if change.kind == "removed" and not all(name in names for name in ends):
            return IMPOSSIBLE, _("One of the elements of the link is not there anymore")
        return THERE, None

    def _get_added_state(self, now, change):
        if (element := now.from_after.get(change.new)) is None:
            return GONE, None
        return (THERE if _get_text(element.node) == _get_text(change.new.node) else CHANGED), None

    def _get_removed_state(self, now, change):
        old = change.old
        if now.find(old):
            return GONE, None
        inside = [now.find(e) for e in self.__get_moved_out(now, old)]
        return self.__check_place(now, old, inside) or (THERE, None)

    def _get_moved_state(self, now, change):
        element = now.from_after.get(change.new)
        if element is None or not now.is_moved(element):
            return GONE, None
        if problem := self.__check_place(now, change.old, [element]):
            return problem

        parent = change.new.parent and now.from_after.get(change.new.parent)
        return (THERE if element.parent is parent and element.place == change.new.place else CHANGED), None

    def __check_place(self, now, old, ignored):
        """The state if old can not go where it was"""
        parent = old.parent and now.find(old.parent)
        if old.parent and parent is None:
            return IMPOSSIBLE, _("The place it was in is not there anymore")
        if parent and any(_is_in(parent.node, element.node) for element in ignored):
            return IMPOSSIBLE, _("The place it was in is inside of it now")
        for element in self.__get_occupants(now, old, parent):
            if element not in ignored and not now.is_added(element):
                return IMPOSSIBLE, _("{name} is in its place now").format(name=element.title)
        return None

    def __get_occupants(self, now, old, parent):
        """The elements which can not be there together with old"""
        found = [now.screen.names[old.name]] if old.name in now.screen.names else []
        wrapper = _get_wrapper(old.node)
        if parent is None:
            return found

        info = self.__project.type_info.get(parent.type_id, None)
        for element in parent.children:
            other = _get_wrapper(element.node)
            if other.getparent() is not parent.node or other.tag != wrapper.tag or element.place != old.place:
                continue
            if wrapper.tag == "property" or not old.place and info and has_room_for_one(info):
                found.append(element)
        return found

    def __get_moved_out(self, now, old):
        """
        The elements which were in old, a removed one, and are somewhere else because of the version. They belong in it
        """
        found = []
        for element in _get_topmost(old, lambda element: now.find(element)):
            new = now.comparison.pairs.get(element)
            current = now.find(element)
            if new and (new.parent and now.from_after.get(new.parent)) is current.parent:
                found.append(element)
        return found

    # Taking back

    def __apply(self, draft, change):
        key = change.key
        if change.what == "file":
            if change.kind == "added":
                draft.remove(key)
            else:
                draft.add(key, *self.__before[key])
            self.__remove_lost_providers(draft)
        elif change.what == "data":
            draft.set_data(key, merge_lines(self.__after[key][1], draft.data[key], self.__before[key][1]))
        elif change.what == "rest":
            self.__set_rest(draft.nodes[key], self.__before[key][0])
            self.__remove_lost_providers(draft)
        else:
            root = draft.get_screen(key)
            names = set(Screen(root).names)
            if change.what == "link":
                self.__apply_link(draft, change)
            elif change.what == "note":
                self.__apply_note(draft.nodes[key], change)
            elif change.what == "element":
                getattr(self, f"_apply_{change.kind}")(draft, draft.get_now(change), change)
            else:
                now = draft.get_now(change)
                getattr(self, f"_apply_{change.what}")(now, now.from_after[change.new], change)
            self.__remove_lost_references(draft, key, names)
            draft.touch(key)

    def __set_rest(self, node, old):
        for child in [child for child in node if is_rest(child)]:
            node.remove(child)
        node.attrib.clear()
        node.attrib.update(old.attrib)
        for i, child in enumerate(child for child in old if is_rest(child)):
            node.insert(i, copy.deepcopy(child))

    def _apply_added(self, draft, now, change):
        self.__take_out(now, now.from_after[change.new])

    def __take_out(self, now, element):
        """Remove something the version added. What it moved in there goes back to its place"""
        rescued = [child for child in _get_topmost(element, now.get_original) if _is_in(child.node, element.node)]
        for child in rescued:
            _detach(child.node)
        _detach(element.node)
        for child in rescued:
            self.__put(now, now.get_original(child), child.node)

    def _apply_moved(self, draft, now, change):
        element = now.from_after[change.new]
        _detach(element.node)
        self.__put(now, change.old, element.node)

    def __put(self, now, old, node):
        """Put node, which is old now, where it was"""
        wrapper = old_wrapper = _get_wrapper(old.node)
        if old_wrapper is old.node:
            wrapper = node
        else:
            wrapper = etree.Element(old_wrapper.tag, old_wrapper.attrib)
            wrapper.append(node)
            wrapper.extend(copy.deepcopy(child) for child in old_wrapper if child.tag == "packing")

        # It is about the parent
        for child in node.findall("layout"):
            node.remove(child)
        node.extend(copy.deepcopy(child) for child in old.node.findall("layout"))
        self.__insert(now, old, wrapper)

    def _apply_removed(self, draft, now, change):
        old = change.old
        wrapper = copy.deepcopy(_get_wrapper(old.node))
        twins = dict(zip(_get_wrapper(old.node).iter(), wrapper.iter()))
        inside = self.__get_moved_out(now, old)

        for element in _get_topmost(old, lambda element: now.find(element)):
            twin, node = twins[element.node], now.find(element).node
            if element in inside:
                _detach(node)
                twin.getparent().replace(twin, node)
            else:
                # Somebody moved it again, it stays there
                _detach(twin)
        self.__insert(now, old, wrapper)

        # The links it had
        names = {element.name for element in old.walk() if element.name}
        for ends, link in get_links(self.__before[change.key][0]).items():
            if names & set(ends[:2]) and ends not in get_links(draft.nodes[change.key]):
                self.__add_link(draft, change.key, link)

    def __insert(self, now, old, wrapper):
        parent = old.parent and now.find(old.parent)
        if old.parent and parent is None:
            raise CanNotTakeBack(_("The place it was in is not there anymore"))

        container = parent.node if parent else now.root
        self.__make_room(now, old, parent, wrapper)
        if wrapper.tag == "property":
            for child in [c for c in container if c.tag == "property" and c.get("name") == wrapper.get("name")]:
                container.remove(child)
            container.insert(0, wrapper)
            return

        siblings = old.parent.children if old.parent else now.comparison.before.toplevels
        index = siblings.index(old)

        def find(element):
            found = now.find(element)
            node = _get_wrapper(found.node) if found else None
            return node if node is not None and node.getparent() is container and node.tag == wrapper.tag else None

        for element in reversed(siblings[:index]):
            if (node := find(element)) is not None:
                node.addnext(wrapper)
                return
        for element in siblings[index + 1:]:
            if (node := find(element)) is not None:
                node.addprevious(wrapper)
                return
        container.append(wrapper)

    def __make_room(self, now, old, parent, wrapper):
        for element in self.__get_occupants(now, old, parent):
            node = element.node
            if not _is_in(node, now.root) or _is_in(node, wrapper):
                # It is the one, or it was taken out already
                continue
            if not now.is_added(element):
                raise CanNotTakeBack(_("{name} is in its place now").format(name=element.title))
            self.__take_out(now, element)

    def _apply_value(self, now, element, change):
        node, name = element.node, change.detail
        for child in [child for child in element.children if child.place == name]:
            if _get_wrapper(child.node).tag == "property":
                if not now.is_added(child):
                    raise CanNotTakeBack(_("{name} is in its place now").format(name=child.title))
                self.__take_out(now, child)
        self.__replace(node, change.old.node, "property", name)

    def __replace(self, node, old, tag, name):
        """The child of node with this name is the one of old, or there is none"""
        found = [child for child in node if child.tag == tag and child.get("name") == name]
        index = node.index(found[0]) if found else 0
        for child in found:
            node.remove(child)
        for child in old if old is not None else []:
            if child.tag == tag and child.get("name") == name:
                node.insert(index, copy.deepcopy(child))

    def _apply_layout(self, now, element, change):
        def find(element):
            wrapper = _get_wrapper(element.node)
            return (wrapper, "packing") if wrapper.find("packing") is not None else (element.node, "layout")

        (parent, tag), (old_parent, old_tag) = find(element), find(change.old)
        if parent.find(tag) is None:
            if old_tag == "packing":
                parent, tag = _get_wrapper(element.node), old_tag
            etree.SubElement(parent, tag)
        self.__replace(parent.find(tag), old_parent.find(old_tag), "property", change.detail)
        if not len(parent.find(tag)):
            parent.remove(parent.find(tag))

    def _apply_style(self, now, element, change):
        style = element.node.find("style")
        if change.detail in change.old.styles:
            if style is None:
                style = etree.SubElement(element.node, "style")
            etree.SubElement(style, "class", name=change.detail)
            return

        for child in [child for child in style if child.get("name") == change.detail]:
            style.remove(child)
        if not len(style):
            element.node.remove(style)

    def _apply_signal(self, now, element, change):
        self.__remove_signal(element.node, change.detail)
        self.__add_signal(element.node, change.old.node, change.detail)

    def __remove_signal(self, node, signal):
        for child in node.findall("signal"):
            if (child.get("name"), child.get("handler")) == signal:
                node.remove(child)

    def __add_signal(self, node, old, signal):
        for child in old.findall("signal"):
            if (child.get("name"), child.get("handler")) == signal:
                node.append(copy.deepcopy(child))

    def _apply_other(self, now, element, change):
        for child in element.other_nodes:
            element.node.remove(child)
        element.node.extend(copy.deepcopy(child) for child in change.old.other_nodes)

    def __apply_note(self, node, change):
        name, text = change.detail
        if change.kind == "removed":
            node.append(E.note(text, object=name))
            return
        for note in [note for note in node.findall("note") if (note.get("object"), note.text) == change.detail]:
            node.remove(note)

    def __apply_link(self, draft, change):
        link = change.detail
        if change.kind == "removed":
            self.__add_link(draft, change.key, link)
            return

        node = draft.nodes[change.key]
        node.remove(get_links(node)[link.get("source"), link.get("target"), link.get("action")])

        # What runs the link was made for it
        signal = link.get("trigger"), link.get("handler")
        source = Screen(draft.get_screen(change.key)).names.get(link.get("source"))
        old = Screen(parse_screen(self.__before[change.key][1])).names.get(link.get("source"))
        used = any((other.get("source"), other.get("trigger"), other.get("handler")) == (link.get("source"), *signal)
                   for other in node.findall("link"))
        if source and not used and not (old and signal in old.signals):
            self.__remove_signal(source.node, signal)

    def __add_link(self, draft, key, link):
        names = Screen(draft.get_screen(key)).names
        source = names.get(link.get("source"))
        if source is None or link.get("target") not in names:
            return

        signal = link.get("trigger"), link.get("handler")
        if signal not in source.signals:
            old = Screen(parse_screen(self.__before[key][1])).names[link.get("source")]
            self.__add_signal(source.node, old.node, signal)
        draft.nodes[key].append(copy.deepcopy(link))

    # What is about something which is not there anymore

    def __remove_lost_providers(self, draft):
        names = {name for tag, name in draft.nodes if tag == "css"}
        for node in draft.nodes.values():
            for child in node.findall("css-provider"):
                if child.text not in names:
                    node.remove(child)

    def __remove_lost_references(self, draft, key, names):
        root, node = draft.get_screen(key), draft.nodes[key]
        elements = Screen(root).names

        for link in node.findall("link"):
            source = elements.get(link.get("source"))
            signal = link.get("trigger"), link.get("handler")
            if source and signal in source.signals and link.get("target") in elements:
                continue
            node.remove(link)
            # Nothing runs without the link
            if source and not any(other.get("source") == source.name and other.get("handler") == signal[1]
                                  for other in node.findall("link")):
                self.__remove_signal(source.node, signal)

        for note in [note for note in node.findall("note") if note.get("object") not in elements]:
            node.remove(note)

        lost = names - set(elements)
        if not lost:
            return

        for child in list(root.iter("property", "relation", "action-widget", "widget", "signal")):
            text = child.get("name") if child.tag == "widget" else (child.text or "").strip()
            if child.tag == "signal":
                if child.get("object") in lost:
                    del child.attrib["object"]
            elif child.get("bind-source") in lost or not len(child) and text in lost and self.__is_reference(child):
                child.getparent().remove(child)

    def __is_reference(self, node):
        """A property which has the name of an element, and not just the same text"""
        if node.tag != "property":
            return True
        parent = node.getparent()
        info = self.__project.type_info.get(parent.get("parent") or parent.get("class"), None)
        for type_id in [info.type_id, *info.hierarchy] if info else []:
            owner = self.__project.type_info.get(type_id, None)
            if prop := owner and owner.properties.get(node.get("name")):
                return prop.is_object
        return False
