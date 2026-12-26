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


def _get_children(obj):
    """Children in the main area, without title bars, actions and controllers"""
    children = [obj.get_item(i) for i in range(obj.get_n_items())]
    return [
        child
        for child in children
        if isinstance(child, AakaarObject)
        and child.info.is_a("GtkWidget")
        and not child.type
        and child.inline_property_id in [None, "child", "content", "start-child", "end-child"]
    ]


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
    """One undo step for everything done inside"""
    project.history_push(message)
    try:
        yield
    finally:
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


def duplicate_elements(project):
    """Add a copy of what is selected right after it. Returns the new objects"""
    originals = [obj for obj in project.get_selected_objects() if not obj.internal]
    items = [project.db.copy_object(obj.ui_id, obj.object_id) for obj in originals]

    def find(item, info):
        obj = originals[items.index(item)]
        return _find_place_beside(obj, item, info) if obj.parent else (None, {}, obj)

    return _add_copies(project, items, find, _("Duplicate"))
