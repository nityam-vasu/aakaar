#
# Plain names for elements, for people who do not know GTK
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

from .constants import CUSTOM_TYPE, EXTERNAL_TYPE
from aakaar import _


class CmbElement:
    """Something which can be added to a screen"""

    def __init__(self, category, name, types, words="", properties=None):
        self.category = category
        self.name = name
        # The first one available in the project is used
        self.types = types
        # What people may search for
        self.words = words
        # Values to start with, so it is not empty
        self.properties = properties or {}

    def get_type_id(self, project):
        return next((t for t in self.types if t in project.type_info), None)

    def matches(self, text, type_id):
        haystack = f"{self.name} {self.words} {type_id}".lower()
        return all(word in haystack for word in text.lower().split())


def get_elements():
    """The elements most screens need. Everything else is in the complete list"""
    layout, display = _("Layout"), _("Display")
    controls, ready = _("Input"), _("Windows and bars")
    column = {"orientation": "vertical", "spacing": "12"}

    return [
        CmbElement(layout, _("Column"), ["GtkBox"], _("box stack vertical container"), column),
        CmbElement(layout, _("Row"), ["GtkBox"], _("box horizontal container"), {"spacing": "12"}),
        CmbElement(layout, _("Grid"), ["GtkGrid"], _("table columns rows"), {"row-spacing": "12", "column-spacing": "12"}),
        CmbElement(layout, _("Split view"), ["GtkPaned"], _("sidebar panes resize")),
        CmbElement(layout, _("Scroll area"), ["GtkScrolledWindow"], _("scrollbar long"), {"vexpand": "True"}),
        CmbElement(layout, _("Pages"), ["GtkStack"], _("stack screens switch tabs")),
        CmbElement(layout, _("Tabs"), ["GtkNotebook"], _("notebook pages")),
        CmbElement(layout, _("Centered content"), ["AdwClamp", "HdyClamp"], _("clamp width")),
        CmbElement(display, _("Text"), ["GtkLabel"], _("label title heading paragraph"), {"label": _("Text")}),
        CmbElement(display, _("Image"), ["GtkImage"], _("icon picture"), {"icon-name": "image-x-generic", "pixel-size": "48"}),
        CmbElement(display, _("List"), ["GtkListBox"], _("rows items")),
        CmbElement(
            display, _("List row"), ["AdwActionRow", "HdyActionRow", "GtkListBoxRow"], _("item"), {"title": _("Title")}
        ),
        CmbElement(display, _("Progress bar"), ["GtkProgressBar"], _("loading percent"), {"fraction": "0.5"}),
        CmbElement(display, _("Line"), ["GtkSeparator"], _("separator divider")),
        CmbElement(controls, _("Button"), ["GtkButton"], _("click press"), {"label": _("Button")}),
        CmbElement(
            controls, _("Text field"), ["GtkEntry"], _("entry input type write"), {"placeholder-text": _("Type here")}
        ),
        CmbElement(
            controls, _("Search field"), ["GtkSearchEntry"], _("entry input find"), {"placeholder-text": _("Search")}
        ),
        CmbElement(controls, _("Password field"), ["GtkPasswordEntry"], _("entry secret login")),
        CmbElement(controls, _("Text area"), ["GtkTextView"], _("paragraph lines editor write"), {"height-request": "96"}),
        CmbElement(controls, _("On / off switch"), ["GtkSwitch"], _("toggle"), {"halign": "start", "valign": "center"}),
        CmbElement(controls, _("Check box"), ["GtkCheckButton"], _("tick option"), {"label": _("Option")}),
        CmbElement(controls, _("Number field"), ["GtkSpinButton"], _("spin count")),
        CmbElement(controls, _("Slider"), ["GtkScale"], _("scale range volume"), {"hexpand": "True"}),
        CmbElement(controls, _("Drop-down"), ["GtkDropDown", "GtkComboBoxText"], _("select choose combo menu")),
        CmbElement(ready, _("Window"), ["GtkWindow"], _("screen app"), {"default-width": "480", "default-height": "360"}),
        CmbElement(ready, _("Dialog"), ["AdwDialog", "GtkDialog"], _("popup")),
        CmbElement(ready, _("Header bar"), ["AdwHeaderBar", "GtkHeaderBar"], _("title top toolbar")),
        CmbElement(
            ready, _("Settings group"), ["AdwPreferencesGroup", "HdyPreferencesGroup"], _("preferences card"),
            {"title": _("Settings")}
        ),
        CmbElement(
            ready, _("Empty page"), ["AdwStatusPage", "HdyStatusPage"], _("status message welcome"),
            {"title": _("Nothing here yet")}
        ),
    ]


_names = None


def get_type_name(type_id):
    """Button for GtkButton. Types without a plain name get a readable one, Cell Renderer Text"""
    global _names

    if _names is None:
        _names = {}
        for element in get_elements():
            for name in element.types:
                _names.setdefault(name, element.name)
        # Both ended up with the name of something more specific
        _names.update(
            GtkListBoxRow=_("List row"),
            GtkApplicationWindow=_("Window"),
            AdwApplicationWindow=_("Window"),
            AdwWindow=_("Window"),
            AdwToolbarView=_("Bars and content"),
            GtkPicture=_("Image"),
        )

    if type_id in _names:
        return _names[type_id]

    name = re.sub("^(Gtk|Adw|Adap|Hdy|G(?=[A-Z][a-z]))", "", type_id)
    return re.sub("(?<=[a-z])(?=[A-Z])", " ", name) or type_id


def get_object_name(obj):
    if obj.type_id == "GtkBox":
        prop = obj.properties_dict.get("orientation", None)
        return _("Column") if prop and prop.value == "vertical" else _("Row")

    return get_type_name(obj.type_id)


def get_object_text(obj):
    """What can be read in the element, or its name in code"""
    for property_id in ["label", "title", "placeholder-text"]:
        prop = obj.properties_dict.get(property_id, None)
        if prop and prop.info.type_id in ["gchararray", "CmbText"] and prop.value:
            return f"“{prop.value.splitlines()[0]}”"

    return obj.name or ""


def has_plain_name(obj):
    """Menus, expressions and objects from somewhere else explain themselves better"""
    special = obj.info.is_menu_builtin or obj.type_id in [CUSTOM_TYPE, EXTERNAL_TYPE]
    return not special and not obj.info.is_a("GtkExpression")
