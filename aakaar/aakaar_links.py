#
# Links between elements, what happens to one when another one is used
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

from .aakaar_placement import history_group
from .aakaar_plain_events import get_event_title, get_events, get_handler_name, get_signal_name
from .aakaar_plain_names import get_object_name, get_object_text, has_plain_name
from aakaar import _

# What people do on purpose. Anything else would surprise in the preview
TRIGGERS = [
    "clicked",
    "toggled",
    "activated",
    "activate",
    "apply",
    "entry-activated",
    "button-clicked",
    "row-activated",
    "notify::active",
]

PAGE_CONTAINERS = ["GtkStack", "AdwViewStack", "GtkNotebook"]
PAGES = ["GtkStackPage", "AdwViewStackPage", "GtkNotebookPage"]


def get_action_title(action):
    titles = {
        "show": _("Show"),
        "hide": _("Hide"),
        "toggle": _("Show or hide"),
        "page": _("Go to page"),
        "open": _("Open"),
        "close": _("Close"),
    }
    # Something from a newer version
    return titles.get(action, action)


class AakaarLink:
    """A signal of source which does action to target, when the row was read"""

    def __init__(self, link_id, source, target, signal, action):
        self.link_id = link_id
        self.source = source
        self.target = target
        self.signal = signal
        self.action = action

    @property
    def trigger(self):
        return get_signal_name(self.signal.signal_id, self.signal.detail)

    @property
    def trigger_title(self):
        return get_event_title(self.source, self.signal)

    @property
    def short_title(self):
        """When clicked → Show"""
        return f"{self.trigger_title} → {get_action_title(self.action)}"

    @property
    def title(self):
        """When clicked → Show Image “preview”"""
        return f"{self.short_title} {get_title(self.target)}"


def get_title(obj):
    return f"{get_object_name(obj)} {get_object_text(obj)}".strip()


def get_links(project, ui_id, source=None):
    """Links of a UI in the order they were made, or only the ones that start in source"""
    rows = project.db.execute(
        """
        SELECT l.link_id, s.object_id, l.target_id, l.signal_pk, l.action
        FROM object_link AS l, object_signal AS s
        WHERE l.ui_id=? AND l.signal_pk = s.signal_pk AND (? IS NULL OR s.object_id=?)
        ORDER BY l.link_id;
        """,
        (ui_id, source.object_id if source else None, source.object_id if source else None),
    ).fetchall()

    retval = []
    for link_id, source_id, target_id, signal_pk, action in rows:
        obj, target = project.get_object_by_id(ui_id, source_id), project.get_object_by_id(ui_id, target_id)
        signal = obj.signals_dict.get(signal_pk, None) if obj else None
        # It is not complete in the middle of an undo
        if signal and target:
            retval.append(AakaarLink(link_id, obj, target, signal, action))

    return retval


def get_linked_signals(obj):
    """Ids of the signals that belong to a link"""
    rows = obj.project.db.execute("SELECT signal_pk FROM object_link WHERE ui_id=?;", (obj.ui_id,)).fetchall()
    return {row[0] for row in rows}


def get_triggers(obj):
    """Events of the element which can start a link"""
    if obj.info.is_builtin:
        return []
    return [event for event in get_events(obj) if get_signal_name(event.signal_id, event.detail) in TRIGGERS]


def is_window(obj):
    return obj.info.is_a("GtkWindow") or obj.info.is_a("AdwDialog")


def get_window(obj):
    """Window or dialog the element is in, or its outermost container"""
    while obj.parent:
        obj = obj.parent
    return obj


def _is_page(obj):
    parent = obj.parent
    if parent and parent.type_id in PAGES:
        parent = parent.parent
    return parent is not None and any(parent.info.is_a(name) for name in PAGE_CONTAINERS)


def resolve_target(obj):
    """The content of a page instead of the page, which is not something on screen"""
    if obj.type_id in PAGES and obj.get_n_items():
        return obj.get_item(0)
    return obj


def get_actions(source, target):
    """What source can do to target, the most likely first"""
    if target is source or target.ui_id != source.ui_id or not has_plain_name(target) or target.info.is_builtin:
        return []

    if is_window(target):
        # Its own window is already open
        return ["close"] if get_window(source) is target else ["open", "close"]

    if not target.info.is_a("GtkWidget") or target.info.is_a("GtkPopover") or target.internal:
        return []

    retval = ["toggle", "show", "hide"]
    return ["page"] + retval if _is_page(target) else retval


def get_targets(source):
    """Every element of the same file source can do something to"""
    project = source.project
    rows = project.db.execute("SELECT object_id FROM object WHERE ui_id=? ORDER BY object_id;", (source.ui_id,)).fetchall()
    objects = [project.get_object_by_id(source.ui_id, row[0]) for row in rows]
    return [obj for obj in objects if obj and get_actions(source, obj)]


def get_link_problem(source, target):
    """Why they can not be linked, None if they can"""
    if target is source:
        return _("Pick a different element to link to.")
    if target.ui_id != source.ui_id:
        return _("Pick an element of the same screen file.")
    if not get_actions(source, target):
        return _("{name} can not be shown, hidden or opened.").format(name=get_title(target))
    if not get_triggers(source):
        return _("{name} can not be clicked. Start from a button, a switch or a field.").format(name=get_title(source))
    return None


def add_link(source, target, action=None, trigger=None):
    """Link source to target with the first action and trigger that make sense, or the ones given"""
    target = resolve_target(target)
    if problem := get_link_problem(source, target):
        raise ValueError(problem)

    actions, triggers = get_actions(source, target), get_triggers(source)
    action = action or actions[0]
    event = next((e for e in triggers if trigger in [None, get_signal_name(e.signal_id, e.detail)]), None)
    if action not in actions or event is None:
        raise ValueError(f"Can not link {source.type_id} {trigger} to {target.type_id} {action}")

    project = source.project
    with history_group(project, _("Link {source} to {target}").format(source=get_title(source), target=get_title(target))):
        # They are saved by name
        source.ensure_name()
        target.ensure_name()
        signal = source.add_signal(event.owner_id, event.signal_id, get_handler_name(source, event), detail=event.detail)
        c = project.db.execute(
            "INSERT INTO object_link (ui_id, signal_pk, target_id, action) VALUES (?, ?, ?, ?);",
            (source.ui_id, signal.signal_pk, target.object_id, action),
        )
        link_id = c.lastrowid
    project.db.commit()

    return AakaarLink(link_id, source, target, signal, action)


def remove_link(link):
    link.source.remove_signal(link.signal)


def change_link(link, target=None, action=None, trigger=None):
    """Change parts of a link. The action is replaced if the new target does not have it"""
    target = resolve_target(target or link.target)
    if problem := get_link_problem(link.source, target):
        raise ValueError(problem)

    actions = get_actions(link.source, target)
    action = action or link.action
    action = action if action in actions else actions[0]
    project = link.source.project

    if target is link.target and action == link.action and trigger in [None, link.trigger]:
        return link

    with history_group(project, _("Change link of {source}").format(source=get_title(link.source))):
        if trigger and trigger != link.trigger:
            # The name of the function is about the trigger too
            link.source.remove_signal(link.signal)
            link = add_link(link.source, target, action, trigger)
        else:
            target.ensure_name()
            project.db.execute(
                "UPDATE object_link SET target_id=?, action=? WHERE link_id=?;", (target.object_id, action, link.link_id)
            )
    project.db.commit()

    return AakaarLink(link.link_id, link.source, target, link.signal, action)


def is_hidden_at_start(obj):
    prop = obj.properties_dict.get("visible", None)
    return prop is not None and str(prop.value).lower() in ["false", "0", "no"]


def get_preview_data(project, ui_id):
    """What the preview needs to behave like the real application"""
    links = get_links(project, ui_id)
    toplevels = project.db.get_toplevels(ui_id)
    hidden = []

    rows = project.db.execute(
        """
        SELECT object_id FROM object_property
        WHERE ui_id=? AND property_id='visible' AND lower(value) IN ('false', '0', 'no');
        """,
        (ui_id,),
    ).fetchall()
    # Applications show their first window by themselves
    hidden += [row[0] for row in rows if row[0] not in toplevels]

    for link in links:
        # Not visible is the default in GTK 3, it is only meant for what a link shows
        if link.action in ["show", "toggle"] and is_hidden_at_start(link.target):
            hidden.append(link.target.object_id)
        # These wait for somebody to open them
        elif link.action == "open" and link.target.object_id != get_window(link.source).object_id:
            hidden.append(link.target.object_id)

    # There has to be something to click
    if toplevels and all(object_id in hidden for object_id in toplevels):
        hidden = [object_id for object_id in hidden if object_id != toplevels[0]]

    return {
        "links": [
            {
                "source": link.source.object_id,
                "target": link.target.object_id,
                "signal": link.trigger,
                "action": link.action,
            }
            for link in links
        ],
        "hidden": sorted(set(hidden)),
    }
