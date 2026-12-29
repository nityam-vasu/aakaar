#
# Find where a new element goes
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

from contextlib import contextmanager

from .aakaar_object import AakaarObject
from .aakaar_plain_names import get_object_name
from aakaar import _

# Containers with room for one child, or None for any number of them. Subclasses count too
ROOM = {
    "GtkBox": None,
    "GtkGrid": None,
    "GtkFlowBox": None,
    "GtkFixed": None,
    "GtkListBox": None,
    "GtkStack": None,
    "GtkNotebook": None,
    "GtkHeaderBar": None,
    "GtkActionBar": None,
    "GtkPaned": 2,
    "GtkWindow": 1,
    "GtkScrolledWindow": 1,
    "GtkViewport": 1,
    "GtkFrame": 1,
    "GtkRevealer": 1,
    "GtkExpander": 1,
    "GtkPopover": 1,
    "GtkOverlay": 1,
    "AdwHeaderBar": None,
    "AdwPreferencesGroup": None,
    "AdwPreferencesPage": None,
    "AdwPreferencesDialog": None,
    "AdwPreferencesWindow": None,
    "AdwCarousel": None,
    "AdwExpanderRow": None,
    "AdwWrapBox": None,
    "AdwViewStack": None,
    "AdwBin": 1,
    "AdwClamp": 1,
    "AdwDialog": 1,
    "AdwStatusPage": 1,
    "AdwToastOverlay": 1,
    "AdwToolbarView": 1,
    "HdyCarousel": None,
    "HdyClamp": 1,
    "HdyExpanderRow": None,
    "HdyPreferencesGroup": None,
    "HdyPreferencesPage": None,
    "HdyPreferencesWindow": None,
}

# These take nothing else
ONLY = {
    "AdwPreferencesPage": "AdwPreferencesGroup",
    "AdwPreferencesDialog": "AdwPreferencesPage",
    "AdwPreferencesWindow": "AdwPreferencesPage",
    "HdyPreferencesPage": "HdyPreferencesGroup",
    "HdyPreferencesWindow": "HdyPreferencesPage",
    "AdwExpanderRow": "GtkListBoxRow",
    "HdyExpanderRow": "GtkListBoxRow",
}

# Containers in theory, but what is inside is theirs
CLOSED = [
    "GtkPopoverMenu",
    "GtkAboutDialog",
    "GtkAssistant",
    "GtkMessageDialog",
    "GtkFileChooserDialog",
    "GtkShortcutsWindow",
    "AdwAboutDialog",
    "AdwAboutWindow",
    "AdwAlertDialog",
    "AdwMessageDialog",
    "AdwPreferencesRow",
    "HdyPreferencesRow",
]
# Rows with rows in them
OPEN_ROWS = ["AdwExpanderRow", "HdyExpanderRow"]

HEADER_BARS = ["GtkHeaderBar", "AdwHeaderBar"]


def _is_closed(info):
    return _get_kind(info, CLOSED) is not None and _get_kind(info, OPEN_ROWS) is None


def is_toplevel(info):
    return info.is_a("GtkWindow") or info.is_a("AdwDialog") or not info.is_a("GtkWidget")


# What _get_children() found, while nothing changes
_known_children = None


@contextmanager
def unchanged():
    """To ask many things about a project which stays the same meanwhile, what is in it is only read once"""
    global _known_children
    before, _known_children = _known_children, {}
    try:
        yield
    finally:
        _known_children = before


def _get_children(obj):
    """Children in the main area, without title bars, actions and controllers"""
    if _known_children is None:
        return _read_children(obj)
    if obj not in _known_children:
        _known_children[obj] = _read_children(obj)
    return _known_children[obj]


def _read_children(obj):
    rows = obj.project.db.execute(
        """
        SELECT o.object_id, o.type, (
            SELECT p.property_id FROM object_property p
            WHERE p.ui_id=o.ui_id AND p.object_id=o.parent_id AND p.inline_object_id=o.object_id
        )
        FROM object o WHERE o.ui_id=? AND o.parent_id=? ORDER BY o.position;
        """,
        (obj.ui_id, obj.object_id)
    ).fetchall()
    children = [
        obj.project.get_object_by_id(obj.ui_id, object_id)
        for object_id, child_type, inline_property_id in rows
        if not child_type and inline_property_id in [None, "child", "content", "start-child", "end-child"]
    ]
    return [child for child in children if isinstance(child, AakaarObject) and child.info.is_a("GtkWidget")]


def _get_kind(info, types):
    # From the most specific class to the most generic
    return next((name for name in [info.type_id, *info.hierarchy] if name in types), None)


def has_room_for_one(info):
    """A container which can not have a second child"""
    kind = _get_kind(info, ROOM)
    return kind is not None and ROOM[kind] == 1


def _get_grid_cell(obj, children):
    """Next free cell, from left to right in at least two columns"""
    gtk3 = obj.project.target_tk == "gtk+-3.0"
    names = ["left-attach", "top-attach", "width", "height"] if gtk3 else ["column", "row", "column-span", "row-span"]
    used = set()

    for child in children:
        props = [child.layout_dict.get(name, None) for name in names]
        x, y, w, h = [int(p.value or 0) if p else 0 for p in props]
        used.update((i, j) for i in range(x, x + max(w, 1)) for j in range(y, y + max(h, 1)))

    n_columns = max([x + 1 for x, y in used] + [2])
    i = 0
    while (i % n_columns, i // n_columns) in used:
        i += 1

    return {names[0]: i % n_columns, names[1]: i // n_columns}


def get_room(obj, info):
    """Extra arguments for AakaarProject.add_object(), None if there is no room for it"""
    if not obj.project._check_can_add(info.type_id, obj.type_id) or _is_closed(obj.info):
        return None

    header_bar = _get_kind(info, HEADER_BARS)

    if header_bar and obj.info.is_a("AdwToolbarView"):
        return {"child_type": "top"}
    if info.is_a("GtkActionBar") and obj.info.is_a("AdwToolbarView"):
        return {"child_type": "bottom"}

    # Libadwaita windows have no place for a title bar
    if header_bar and obj.info.is_a("GtkWindow") and _get_kind(obj.info, ["AdwWindow", "AdwApplicationWindow"]) is None:
        children = [obj.get_item(i) for i in range(obj.get_n_items())]
        return None if any(getattr(c, "type", None) == "titlebar" for c in children) else {"child_type": "titlebar"}

    children = _get_children(obj)

    if obj.type_id == "GtkCenterBox":
        types = [obj.get_item(i).type for i in range(obj.get_n_items())]
        return next(({"child_type": t} for t in ["start", "center", "end"] if t not in types), None)

    kind = _get_kind(obj.info, ROOM)
    if kind is None:
        return None

    only = _get_kind(obj.info, ONLY)
    if only and not info.is_a(ONLY[only]):
        return None

    if ROOM[kind] is not None and len(children) >= ROOM[kind]:
        return None

    return {"layout": _get_grid_cell(obj, children)} if kind == "GtkGrid" else {}


def find_place(obj, info):
    """
    Where to add info when obj is selected: in it, in something inside it or in what it is in.
    Returns the parent and the arguments for add_object()
    """

    def look_inside(parent):
        room = get_room(parent, info)
        if room is not None:
            return parent, room

        for child in reversed(_get_children(parent)):
            place = look_inside(child)
            if place:
                return place

        return None

    place = look_inside(obj)
    parent = obj.parent

    while place is None and parent:
        room = get_room(parent, info)
        if room is not None:
            place = parent, room
        parent = parent.parent

    return place


# Rows look and work right only inside these
ROW_TYPES = ["GtkListBoxRow", "AdwPreferencesRow", "HdyPreferencesRow"]
ROW_PARENTS = ["GtkListBox", "AdwPreferencesGroup", "HdyPreferencesGroup", *OPEN_ROWS]


def find_row_place(obj, info, others=()):
    """The list or group for a row: around obj, inside it, or else anywhere in the others"""

    def take(parent):
        if _get_kind(parent.info, ROW_PARENTS):
            room = get_room(parent, info)
            if room is not None:
                return parent, room
        return None

    def look_inside(parent):
        if place := take(parent):
            return place
        for child in reversed(_get_children(parent)):
            if place := look_inside(child):
                return place
        return None

    parent = obj
    while parent:
        if place := take(parent):
            return place
        parent = parent.parent

    return next((place for root in [obj, *others] if (place := look_inside(root))), None)


def _get_top(obj):
    while obj.parent:
        obj = obj.parent
    return obj


def _has_title_bar(obj):
    obj = _get_top(obj)
    return any(getattr(obj.get_item(i), "type", None) == "titlebar" for i in range(obj.get_n_items()))


def _get_start(project):
    """What elements are added next to: the selection, or the first thing of its screen"""
    selection = project.get_selection()
    selected = selection[0] if selection else None
    uis = project.get_ui_list()
    ui = getattr(selected, "ui", selected)

    if ui not in uis:
        ui = uis[0] if uis else None

    roots = [ui.get_item(i) for i in range(ui.get_n_items())] if ui else []
    roots = [root for root in roots if root.info.is_a("GtkWidget")]

    if not isinstance(selected, AakaarObject):
        selected = roots[0] if roots else None

    return ui, selected, roots


def get_add_problem(project, info):
    """Why info can not be added now, None if it can"""
    if is_toplevel(info):
        return None

    ui, selected, roots = _get_start(project)

    if _get_kind(info, ROW_TYPES):
        if selected and find_row_place(selected, info, roots):
            return None
        return _("Add a List or a Settings group first, rows go in one")

    if selected is None:
        return None

    if _get_kind(info, HEADER_BARS) and _has_title_bar(selected):
        return _("This window already has a header bar")

    if find_place(selected, info) is None and find_wrappable(selected, info) is None:
        return _("There is no room for it here, select another element")

    return None


def get_add_target(project, info):
    """
    The element info would be added into, None if a window or a column is made for it first.
    Only meaningful if get_add_problem() finds nothing
    """
    ui, selected, roots = _get_start(project)
    place = find_place(selected, info) if selected else None
    return place[0] if place else None


def find_wrappable(obj, info):
    """The only child of a full container, a column around it makes room for more"""
    while obj:
        if not _is_closed(obj.info) and _get_kind(obj.info, ONLY) is None:
            children = _get_children(obj)
            kind = _get_kind(obj.info, ROOM)

            if kind and ROOM[kind] == 1 and len(children) == 1 and not children[0].internal:
                if obj.project._check_can_add("GtkBox", obj.type_id) and info.is_a("GtkWidget"):
                    return children[0]
        obj = obj.parent

    return None


@contextmanager
def history_group(project, message):
    """One undo step for everything done inside, and none if that is nothing"""
    project.history_push(message)
    start = project.history_index_max
    try:
        yield
    finally:
        if project.history_enabled and project.history_index_max == start:
            project.db.execute("DELETE FROM history WHERE history_id=?;", (start,))
        else:
            project.history_pop()


def _set_properties(obj, properties):
    for property_id, value in properties.items():
        prop = obj.properties_dict.get(property_id, None)
        if prop and value in obj.project.type_info:
            obj.project.add_object(obj.ui_id, value, None, obj.object_id, inline_property=property_id)
        elif prop:
            prop.value = value
            if prop.info.translatable:
                prop.translatable = True


def _add_first_content(obj, properties):
    # Without properties it is not one of the simple elements, but of the complete list
    if properties is not None:
        from .aakaar_fill import add_first_content

        add_first_content(obj)


def add_element(project, info, properties=None, name=None):
    """
    Add an element next to what is selected, making room for it if needed.
    Returns None if there is no obvious place.
    """
    if get_add_problem(project, info):
        return None

    ui, selected, roots = _get_start(project)

    with history_group(project, _("Add {name}").format(name=name or info.type_id)):
        if ui is None:
            ui = project.add_ui()

        if is_toplevel(info):
            obj = project.add_object(ui.ui_id, info.type_id)
        else:
            if selected is None:
                # A window to put it in
                selected = project.add_object(ui.ui_id, "GtkWindow")
                _set_properties(selected, {"default-width": "480", "default-height": "360"})

            row = _get_kind(info, ROW_TYPES)
            place = find_row_place(selected, info, roots) if row else find_place(selected, info)

            # A title bar belongs at the top of its window, whatever is selected in it
            if _get_kind(info, HEADER_BARS):
                top = _get_top(selected)
                room = get_room(top, info)
                if room and "child_type" in room:
                    place = top, room

            if place is None:
                child = find_wrappable(selected, info)
                if child is None:
                    return None

                project.add_parent("GtkBox", child)
                column = project.get_selection()[0]
                _set_properties(column, {"orientation": "vertical", "spacing": "12"})
                place = column, {}

            parent, args = place
            obj = project.add_object(ui.ui_id, info.type_id, None, parent.object_id, **args)

        if obj:
            _set_properties(obj, properties or {})
            _add_first_content(obj, properties)

    if obj:
        project.set_selection([obj])

    return obj


# Children of these are drawn in the order they have
ORDERED = ["GtkBox", "GtkListBox", "AdwPreferencesGroup", "AdwPreferencesPage", "HdyPreferencesGroup"]


def drop_element(project, info, properties, name, target, place=None):
    """
    Add an element where it was dropped: in an empty place, or else in target or right after it.
    Place has the arguments for add_object(). Returns None if it can not go there.
    """
    particular = is_toplevel(info) or _get_kind(info, ROW_TYPES) or _get_kind(info, HEADER_BARS)

    # These have a place of their own, wherever they are dropped
    if place and not particular and project._check_can_add(info.type_id, target.type_id):
        with history_group(project, _("Add {name}").format(name=name or info.type_id)):
            obj = project.add_object(target.ui_id, info.type_id, None, target.object_id, **place)
            if obj:
                _set_properties(obj, properties or {})
                _add_first_content(obj, properties)
        if obj:
            project.set_selection([obj])
        return obj

    project.set_selection([target])
    if get_add_problem(project, info):
        return None

    with history_group(project, _("Add {name}").format(name=name or info.type_id)):
        obj = add_element(project, info, properties, name)
        if obj and obj.parent and obj.parent is target.parent and _get_kind(obj.parent.info, ORDERED):
            obj.parent.reorder_child(obj, target.position + 1)
    return obj


# Moving

# What is next to what in these is from left to right
ROW_LIKE = [*HEADER_BARS, "GtkActionBar", "GtkFlowBox"]


def is_in_a_row(parent):
    """If the children of parent are next to each other, and not below"""
    orientation = parent.properties_dict.get("orientation", None)
    if _get_kind(parent.info, ROW_LIKE):
        return True
    return orientation is not None and (orientation.value or "horizontal") == "horizontal"


def _is_inside(obj, others):
    while obj:
        if obj in others:
            return True
        obj = obj.parent
    return False


def _get_movable(objects):
    """In the order they have on screen, without what comes along with another one"""
    objects = [
        obj for obj in objects
        if isinstance(obj, AakaarObject) and not obj.internal and obj.info.is_a("GtkWidget") and not is_toplevel(obj.info)
        and not (obj.parent and _is_inside(obj.parent, objects))
    ]

    def get_place(obj):
        place = []
        while obj:
            place.insert(0, obj.position)
            obj = obj.parent
        return place

    return sorted(objects, key=get_place)


def _get_room_for(parent, obj):
    """Like get_room() for something which can be in parent already"""
    if _get_kind(obj.info, ROW_TYPES) and not _get_kind(parent.info, ROW_PARENTS):
        return None
    return {} if obj.parent is parent else get_room(parent, obj.info)


def _swap_cells(one, other):
    values = [{name: prop.value for name, prop in obj.layout_dict.items()} for obj in [one, other]]
    for obj, new in zip([one, other], reversed(values)):
        for name in new:
            if obj.layout_dict[name].value != new[name]:
                obj.layout_dict[name].value = new[name]


def _put(obj, parent, room, after=None, before=None):
    """Into parent, next to one of its children or at the end"""
    in_same_parent = obj.parent is parent
    if not in_same_parent:
        obj.parent_id = parent.object_id
        if (obj.type or None) != room.get("child_type", None):
            obj.type = room.get("child_type", None)
        for name, value in (room.get("layout", None) or {}).items():
            if name in obj.layout_dict:
                obj.layout_dict[name].value = str(value)

    if _get_kind(parent.info, ROOM) == "GtkGrid":
        if in_same_parent and (other := after or before):
            _swap_cells(obj, other)
        return

    other = after or before
    if other and other.parent is parent and other is not obj:
        position = other.position + (1 if after else 0)
        # It leaves a place behind
        position -= 1 if obj.position < position else 0
        if obj.position != position:
            parent.reorder_child(obj, position)


def move_elements(project, objects, target, side="into", place=None):
    """
    Move elements before or after target, or into it. Place has the arguments for add_object() when it is an empty place
    in target. Returns the ones which were moved, none if they can not go there.
    """
    objects = _get_movable(objects)
    if not objects or _is_inside(target, objects) or any(obj.ui_id != target.ui_id for obj in objects):
        return []

    if place:
        # The first one takes the place, the others go after it
        if get_room(target, objects[0].info) is None and objects[0].parent is not target:
            return []
        if not project._check_can_add(objects[0].type_id, target.type_id) or _get_room_for(target, objects[0]) is None:
            return []
    parent = target if side == "into" or place or target.parent is None else target.parent
    beside = target if parent is not target else None

    name = get_object_name(objects[0]) if len(objects) == 1 else _("{n} elements").format(n=len(objects))
    moved = []

    def is_possible(obj):
        if place or _get_room_for(parent, obj) is not None:
            return True
        child = find_wrappable(parent, obj.info) if not _get_kind(obj.info, ROW_TYPES) else None
        return child is not None and child.parent is parent and not _is_inside(child, objects)

    if not any(is_possible(obj) for obj in objects):
        return []

    with history_group(project, _("Move {name}").format(name=name)):
        for obj in objects:
            info = obj.info
            room = _get_room_for(parent, obj)

            if place and not moved:
                # Boxes of GTK 3 tell the position there, too
                is_grid = _get_kind(parent.info, ROOM) == "GtkGrid"
                room = {"child_type": place.get("child_type", None), "layout": place.get("layout", None) if is_grid else None}
                if obj.parent is parent:
                    # The cell of a grid
                    for name_, value in (room["layout"] or {}).items():
                        if name_ in obj.layout_dict:
                            obj.layout_dict[name_].value = str(value)
                    if _get_kind(parent.info, ORDERED):
                        last = min(place.get("position", 0) or 0, parent.n_items - 1)
                        parent.reorder_child(obj, max(last, 0))
                else:
                    _put(obj, parent, room)
                    position = place.get("position", None)
                    if _get_kind(parent.info, ORDERED) and position is not None and 0 <= position < obj.position:
                        parent.reorder_child(obj, position)
                moved.append(obj)
                continue

            if room is None:
                # Something with room for one becomes something with a column
                child = find_wrappable(parent, info) if not _get_kind(info, ROW_TYPES) else None
                if child is None or _is_inside(child, objects) or child.parent is not parent:
                    continue
                project.add_parent("GtkBox", child)
                parent = child.parent
                _set_properties(parent, {"orientation": "vertical", "spacing": "12"})
                beside, room = child, {}

            if moved:
                _put(obj, parent, room, after=moved[-1])
            elif beside and side == "before":
                _put(obj, parent, room, before=beside)
            else:
                _put(obj, parent, room, after=beside)
            moved.append(obj)

    if moved:
        project.set_selection(moved)
    return moved


def step_elements(project, objects, step):
    """Move elements one place to the front or the back in what they are in"""
    objects = _get_movable(objects)
    if not objects or any(obj.parent is not objects[0].parent for obj in objects) or objects[0].parent is None:
        return False
    parent = objects[0].parent
    siblings = [child for child in _get_children(parent) if child not in objects]
    edge = objects[0] if step < 0 else objects[-1]
    beyond = [child for child in siblings if (child.position < edge.position) == (step < 0) and child.type == edge.type]
    if not beyond:
        return False
    other = beyond[-1] if step < 0 else beyond[0]
    return bool(move_elements(project, objects, other, "before" if step < 0 else "after"))


def resize_element(obj, size):
    """size has width, height, halign and valign, only what is different"""
    names = {"width": "width-request", "height": "height-request"}
    if obj.info.is_a("GtkWindow"):
        names = {"width": "default-width", "height": "default-height"}
    elif obj.info.is_a("AdwDialog"):
        names = {"width": "content-width", "height": "content-height"}

    values = {names.get(name, name): str(value) for name, value in size.items() if value}
    changes = {
        name: value for name, value in values.items()
        if name in obj.properties_dict and obj.properties_dict[name].value != value
    }
    if not changes:
        return False
    with history_group(obj.project, _("Resize {name}").format(name=get_object_name(obj))):
        for name, value in changes.items():
            obj.properties_dict[name].value = value
    return True


# What several elements can be put in at once
WRAPS = ["row", "column", "card"]


def can_wrap(project, objects):
    objects = _get_movable(objects)
    if not objects or any(obj.parent is not objects[0].parent for obj in objects):
        return False
    # Rows only work in lists, title bars only in their place
    if any(_get_kind(obj.info, ROW_TYPES) or _get_kind(obj.info, HEADER_BARS) for obj in objects):
        return False
    parent = objects[0].parent
    return parent is None or project._check_can_add("GtkBox", parent.type_id) and _get_kind(parent.info, ONLY) is None


def wrap_elements(project, objects, kind):
    """Put elements which are in the same place in a row, a column or a card. Returns what they are in now"""
    if not can_wrap(project, objects):
        return None

    objects = _get_movable(objects)
    names = {"row": _("Put in a row"), "column": _("Put in a column"), "card": _("Put in a card")}
    has_cards = "AdwBin" in project.type_info

    def add_parent(type_id, obj, **properties):
        project.add_parent(type_id, obj)
        parent = obj.parent
        _set_properties(parent, {name.replace("_", "-"): value for name, value in properties.items()})
        return parent

    with history_group(project, names[kind]):
        first = objects[0]
        margins = {f"margin_{side}": "12" for side in ["top", "bottom", "start", "end"]} if kind == "card" else {}
        box = outer = add_parent(
            "GtkBox", first, orientation="horizontal" if kind == "row" else "vertical", spacing="12", **margins
        )
        for obj in objects[1:]:
            _put(obj, box, {})
        if kind == "card":
            if has_cards:
                from .aakaar_look import add_style_class

                outer = add_parent("GtkBox", box, orientation="vertical")
                add_style_class(outer, "card")
            else:
                outer = add_parent("GtkFrame", box)

    project.set_selection([outer])
    return outer


# Copies

# These can have any number of children, the others only one
SLOTS = ["start", "end", "top", "bottom", "overlay", "action", "prefix", "suffix"]


def _find_place_beside(obj, item, info, same_kind=True):
    """
    Like find_place() but as near to obj as possible and never in it. It has to go right after the third value.
    same_kind is when obj is what was copied, so it can go wherever obj is.
    """
    parent = obj.parent
    if parent is None:
        return None

    if not info.is_a("GtkWidget"):
        return (parent, {}, obj) if obj.project.can_paste(item, parent) else None

    if same_kind and obj.type in SLOTS and parent.type_id != "GtkCenterBox":
        return parent, {"child_type": obj.type}, obj

    room = get_room(parent, info)
    if room is not None:
        return parent, room, obj

    # Something with room for one becomes something with a column
    kind = _get_kind(parent.info, ROOM)
    if kind and ROOM[kind] == 1 and find_wrappable(parent, info) is obj:
        return obj, None, obj

    return _find_place_beside(parent, item, info, False)


def _find_copy_place(project, item, info):
    """
    Where a copy goes: the parent, which is None for the screen itself, the arguments for the place in it and what
    to put it after. Without arguments the parent has to be put in a column first.
    """
    ui, selected, roots = _get_start(project)
    is_window = info.is_a("GtkWindow") or info.is_a("AdwDialog")

    if ui is None or is_window or item.parent_type_id is None and (selected is None or not info.is_a("GtkWidget")):
        return None, {}, None

    if selected is None:
        return None, {}, None

    # Next to the original or to another copy, not inside
    if (selected.ui_id, selected.object_id) in item.places:
        if selected.parent is None:
            return None, {}, None
        return _find_place_beside(selected, item, info)

    if not info.is_a("GtkWidget"):
        parents = []
        parent = selected
        while parent:
            parents.append(parent)
            parent = parent.parent
        parents = [parent for parent in parents if project.can_paste(item, parent)]
        same = [parent for parent in parents if parent.type_id == item.parent_type_id]
        return next(((parent, {}, None) for parent in same + parents), None)

    if _get_kind(info, ROW_TYPES):
        place = find_row_place(selected, info, roots)
        return (*place, None) if place else None

    if _get_kind(info, HEADER_BARS) and (room := get_room(top := _get_top(selected), info)) and "child_type" in room:
        return top, room, None

    if place := find_place(selected, info):
        return *place, None

    child = find_wrappable(selected, info)
    return (child, None, child) if child else None


def _add_copies(project, items, find, message):
    """Returns the new objects, all of them are one undo step"""
    ui = _get_start(project)[0]
    objects = []

    for item in items:
        # From another project, or saved as a part
        for node in item.node.getroottree().iter("object"):
            project.switch_on_library_of(node.get("class"))

        info = project.type_info.get(item.type_id, None)
        place = find(item, info) if info else None
        if place is None:
            continue

        if ui is None:
            ui = project.add_ui()
        if not objects:
            project.history_push(message)

        parent, args, after = place
        if args is None:
            project.add_parent("GtkBox", parent)
            parent, args = project.get_selection()[0], {}
            _set_properties(parent, {"orientation": "vertical", "spacing": "12"})

        ui_id = parent.ui_id if parent else ui.ui_id
        if obj := project.paste_object(item, ui_id, parent.object_id if parent else None, **args):
            objects.append(obj)
            if after and parent and after.parent is parent and _get_kind(parent.info, ROOM) != "GtkGrid":
                parent.reorder_child(obj, after.position + 1)
        elif not objects:
            project.history_pop()

    if objects:
        project.history_pop()
        project.set_selection(objects)

    return objects


def paste_elements(project):
    """Add what was copied next to what is selected, making room for it if needed. Returns the new objects"""
    return _add_copies(
        project, project.clipboard, lambda item, info: _find_copy_place(project, item, info), _("Paste")
    )


def add_part(project, item, name, target=None, place=None):
    """
    Add something which was saved, item is what copy_object() returns. It goes where it was dropped, see drop_element(),
    or else next to what is selected. Returns None if there is no place for it.
    """
    args = {key: value for key, value in (place or {}).items() if key in ("layout", "child_type")}
    if target:
        project.set_selection([target])

    def find(item, info):
        if target and place and project.can_paste(item, target):
            return target, args, None
        return _find_copy_place(project, item, info)

    # It is not next to another one of them
    item.places.clear()
    objects = _add_copies(project, [item], find, _("Add {name}").format(name=name))
    return objects[0] if objects else None


def duplicate_object(obj, count=1):
    """
    Add copies of obj right after it, in the same parent. Returns them, or None if there is no room for that many, the
    caller has to undo what was added until then.
    """
    project, parent, last, copies = obj.project, obj.parent, obj, []
    item = project.db.copy_object(obj.ui_id, obj.object_id)

    for _i in range(count):
        args = {}
        if parent:
            place = _find_place_beside(last, item, obj.info)
            if place is None or place[0] is not parent or place[1] is None:
                return None
            args = place[1]
        copy = project.paste_object(item, obj.ui_id, parent.object_id if parent else None, **args)
        if copy is None:
            return None
        if parent and _get_kind(parent.info, ROOM) != "GtkGrid":
            parent.reorder_child(copy, last.position + 1)
        copies.append(copy)
        last = copy
    return copies


def duplicate_elements(project):
    """Add a copy of what is selected right after it. Returns the new objects"""
    originals = [obj for obj in project.get_selected_objects() if not obj.internal]
    items = [project.db.copy_object(obj.ui_id, obj.object_id) for obj in originals]

    def find(item, info):
        obj = originals[items.index(item)]
        return _find_place_beside(obj, item, info) if obj.parent else (None, {}, obj)

    return _add_copies(project, items, find, _("Duplicate"))
