#
# Plain names for what can happen to an element, for people who do not know GTK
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

import re

from functools import cache

from . import utils
from .aakaar_plain_names import get_type_name
from aakaar import _


@cache
def _get_all_events():
    """(type, signal, title) of what people usually react to, the most useful of each type first"""
    return [
        ("GtkLinkButton", "activate-link", _("When clicked")),
        ("GtkToggleButton", "toggled", _("When turned on or off")),
        ("GtkCheckButton", "toggled", _("When turned on or off")),
        ("GtkCheckMenuItem", "toggled", _("When turned on or off")),
        ("GtkToggleToolButton", "toggled", _("When turned on or off")),
        ("GtkColorButton", "color-set", _("When a color is chosen")),
        ("GtkFontButton", "font-set", _("When a font is chosen")),
        ("GtkFileChooserButton", "file-set", _("When a file is chosen")),
        ("GtkColorDialogButton", "notify::rgba", _("When a color is chosen")),
        ("GtkButton", "clicked", _("When clicked")),
        ("GtkToolButton", "clicked", _("When clicked")),
        ("GtkMenuItem", "activate", _("When chosen")),
        ("GtkMenuButton", "notify::active", _("When its menu opens or closes")),
        ("AdwSplitButton", "clicked", _("When clicked")),
        ("AdwButtonRow", "activated", _("When clicked")),
        ("AdwSwitchRow", "notify::active", _("When turned on or off")),
        ("AdwComboRow", "notify::selected", _("When another option is chosen")),
        ("AdwSpinRow", "notify::value", _("When the number changes")),
        ("AdwExpanderRow", "notify::expanded", _("When opened or closed")),
        ("AdwEntryRow", "apply", _("When the new text is confirmed")),
        ("AdwEntryRow", "entry-activated", _("When Enter is pressed")),
        ("AdwActionRow", "activated", _("When clicked")),
        ("HdyExpanderRow", "notify::expanded", _("When opened or closed")),
        ("HdyComboRow", "notify::selected-index", _("When another option is chosen")),
        ("HdyActionRow", "activated", _("When clicked")),
        ("GtkSwitch", "notify::active", _("When turned on or off")),
        ("GtkSpinButton", "value-changed", _("When the number changes")),
        ("GtkScaleButton", "value-changed", _("When the value changes")),
        ("GtkRange", "value-changed", _("When the value changes")),
        ("GtkAdjustment", "value-changed", _("When the value changes")),
        ("GtkSearchEntry", "search-changed", _("When the search text changes")),
        ("GtkSearchEntry", "stop-search", _("When Escape is pressed")),
        ("GtkEditable", "changed", _("When the text changes")),
        ("GtkEntry", "activate", _("When Enter is pressed")),
        ("GtkPasswordEntry", "activate", _("When Enter is pressed")),
        ("GtkSearchEntry", "activate", _("When Enter is pressed")),
        ("GtkSpinButton", "activate", _("When Enter is pressed")),
        ("GtkText", "activate", _("When Enter is pressed")),
        ("GtkTextBuffer", "changed", _("When the text changes")),
        ("GtkDropDown", "notify::selected", _("When another option is chosen")),
        ("GtkComboBox", "changed", _("When another option is chosen")),
        ("AdwToggleGroup", "notify::active", _("When another option is chosen")),
        ("GtkListBox", "row-activated", _("When a row is clicked")),
        ("GtkListBox", "selected-rows-changed", _("When other rows are selected")),
        ("GtkFlowBox", "child-activated", _("When an item is clicked")),
        ("GtkFlowBox", "selected-children-changed", _("When other items are selected")),
        ("GtkListView", "activate", _("When an item is opened")),
        ("GtkGridView", "activate", _("When an item is opened")),
        ("GtkColumnView", "activate", _("When a row is opened")),
        ("GtkTreeView", "row-activated", _("When a row is opened")),
        ("GtkTreeSelection", "changed", _("When other rows are selected")),
        ("GtkIconView", "item-activated", _("When an item is opened")),
        ("GtkIconView", "selection-changed", _("When other items are selected")),
        ("GtkSelectionModel", "selection-changed", _("When other items are selected")),
        ("AdwAlertDialog", "response", _("When an answer is chosen")),
        ("GtkDialog", "response", _("When an answer is chosen")),
        ("GtkInfoBar", "response", _("When an answer is chosen")),
        ("AdwBanner", "button-clicked", _("When its button is clicked")),
        ("AdwDialog", "closed", _("When closed")),
        ("GtkPopover", "closed", _("When closed")),
        ("GtkWindow", "close-request", _("When the user closes it")),
        ("GtkWindow", "delete-event", _("When the user closes it")),
        ("GtkNotebook", "switch-page", _("When another page is shown")),
        ("GtkStack", "notify::visible-child", _("When another page is shown")),
        ("AdwViewStack", "notify::visible-child", _("When another page is shown")),
        ("AdwCarousel", "page-changed", _("When another page is shown")),
        ("HdyCarousel", "page-changed", _("When another page is shown")),
        ("AdwNavigationView", "pushed", _("When a page is opened")),
        ("AdwNavigationView", "popped", _("When going back a page")),
        ("AdwTabView", "notify::selected-page", _("When another tab is shown")),
        ("AdwTabView", "close-page", _("When the user closes a tab")),
        ("GtkExpander", "notify::expanded", _("When opened or closed")),
        ("GtkCalendar", "day-selected", _("When a day is chosen")),
        ("GtkLabel", "activate-link", _("When a link in it is clicked")),
        ("GtkScrolledWindow", "edge-reached", _("When scrolled to an edge")),
        ("GtkGestureClick", "pressed", _("When pressed")),
        ("GtkGestureClick", "released", _("When released")),
        ("GtkEventControllerKey", "key-pressed", _("When a key is pressed")),
        ("GtkEventControllerKey", "key-released", _("When a key is released")),
        ("GtkEventControllerMotion", "enter", _("When the pointer enters")),
        ("GtkEventControllerMotion", "motion", _("When the pointer moves")),
        ("GtkEventControllerMotion", "leave", _("When the pointer leaves")),
        ("GtkEventControllerFocus", "enter", _("When it gets the keyboard")),
        ("GtkEventControllerFocus", "leave", _("When it loses the keyboard")),
        ("GtkWidget", "show", _("When shown")),
        ("GtkWidget", "hide", _("When hidden")),
    ]


class AakaarEvent:
    """Something which can happen to an element"""

    def __init__(self, owner_id, signal_id, detail, title):
        self.owner_id = owner_id
        self.signal_id = signal_id
        self.detail = detail
        self.title = title


def _find_member(obj, attribute, name):
    """Property or signal of the element, its own or inherited. None if the target version does not have it"""
    for type_id in [obj.info.type_id] + list(obj.info.hierarchy):
        info = obj.project.type_info.get(type_id, None)
        member = getattr(info, attribute).get(name, None) if info else None
        if member:
            target = obj.ui.get_target(info.library_id)
            return None if utils.get_version_warning(target, member.version, None, name) else member

    return None


def get_events(obj):
    """What people usually react to in this element"""
    retval = []
    seen = set()

    for type_id, signal, title in _get_all_events():
        if signal in seen or not obj.info.is_a(type_id):
            continue

        signal_id, _sep, detail = signal.partition("::")
        info = _find_member(obj, "signals", signal_id)
        if info is None or (signal_id == "notify" and not _find_member(obj, "properties", detail)):
            continue

        seen.add(signal)
        retval.append(AakaarEvent(info.owner_id, signal_id, detail or None, title))

    return retval


def get_signal_name(signal_id, detail):
    return f"{signal_id}::{detail}" if detail else signal_id


def get_event_title(obj, signal):
    """Title of an existing action, what is not in the usual list keeps its name"""
    for type_id, name, title in _get_all_events():
        if name == get_signal_name(signal.signal_id, signal.detail) and obj.info.is_a(type_id):
            return title

    if signal.signal_id == "notify" and signal.detail:
        return _("When “{name}” changes").format(name=signal.detail)

    return _("On “{name}”").format(name=signal.signal_id)


def get_handler_name(obj, event):
    """Name for the function of a new action, not used yet in the same file"""
    name = obj.name or get_type_name(obj.type_id)
    name = re.sub("(?<=[a-z0-9])(?=[A-Z])", "_", name)
    what = f"{event.detail}_changed" if event.signal_id == "notify" and event.detail else event.signal_id
    base = re.sub(r"[^A-Za-z0-9]+", "_", f"on_{name}_{what}").lower()

    c = obj.project.db.execute("SELECT handler FROM object_signal WHERE ui_id=?;", (obj.ui_id,))
    used = {row[0] for row in c.fetchall()}
    handler, n = base, 2
    while handler in used:
        handler, n = f"{base}_{n}", n + 1

    return handler
