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

import os
import re

from .aakaar_css import AakaarCSS
from .aakaar_gresource import AakaarGResource
from .aakaar_ui import AakaarUI
from .constants import CUSTOM_TYPE, EXTERNAL_TYPE
from aakaar import _

# What can be read in an element
TEXT_PROPERTIES = ["label", "title", "placeholder-text"]
TEXT_TYPES = ["gchararray", "AakaarText"]


class AakaarElement:
    """Something which can be added to a screen"""

    def __init__(self, category, name, purpose, types, words="", properties=None):
        self.category = category
        self.name = name
        # What it is for, in a few words
        self.purpose = purpose
        # The first one available in the project is used
        self.types = types
        # What people may search for
        self.words = words
        # Values to start with, so it is not empty
        self.properties = properties or {}

    @property
    def key(self):
        """What it is called in files and between processes, it does not depend on the language"""
        if self.types[0] == "GtkBox":
            return "column" if "orientation" in self.properties else "row"
        return re.sub("^(Gtk|Adw)", "", self.types[0]).lower()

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
        AakaarElement(
            layout, _("Column"), _("Puts things below each other"), ["GtkBox"], _("box stack vertical container"), column
        ),
        AakaarElement(
            layout, _("Row"), _("Puts things next to each other"), ["GtkBox"], _("box horizontal container"),
            {"spacing": "12"}
        ),
        AakaarElement(
            layout, _("Grid"), _("Lines things up in rows and columns"), ["GtkGrid"], _("table columns rows"),
            {"row-spacing": "12", "column-spacing": "12"}
        ),
        AakaarElement(
            layout, _("Split view"), _("Two areas with a line to drag between them"), ["GtkPaned"],
            _("sidebar panes resize")
        ),
        AakaarElement(
            layout, _("Scroll area"), _("Scrolls when the content does not fit"), ["GtkScrolledWindow"],
            _("scrollbar long"), {"vexpand": "True"}
        ),
        AakaarElement(
            layout, _("Pages"), _("Several pages in the same place, one at a time"), ["GtkStack"],
            _("stack screens switch tabs")
        ),
        AakaarElement(layout, _("Tabs"), _("Several pages with a tab for each one"), ["GtkNotebook"], _("notebook pages")),
        AakaarElement(
            layout, _("Centered content"), _("Keeps the content readable in wide windows"), ["AdwClamp", "HdyClamp"],
            _("clamp width")
        ),
        AakaarElement(
            display, _("Text"), _("Words to read, such as a title or an explanation"), ["GtkLabel"],
            _("label title heading paragraph"), {"label": _("Text")}
        ),
        AakaarElement(
            display, _("Image"), _("An icon or a small picture"), ["GtkImage"], _("icon picture"),
            {"icon-name": "image-x-generic", "pixel-size": "48"}
        ),
        AakaarElement(display, _("List"), _("Rows below each other, one can be chosen"), ["GtkListBox"], _("rows items")),
        AakaarElement(
            display, _("List row"), _("A row of a list"), ["AdwActionRow", "HdyActionRow", "GtkListBoxRow"], _("item"),
            {"title": _("Title")}
        ),
        AakaarElement(
            display, _("Progress bar"), _("Shows how much is done"), ["GtkProgressBar"], _("loading percent"),
            {"fraction": "0.5"}
        ),
        AakaarElement(display, _("Line"), _("A thin line between two parts"), ["GtkSeparator"], _("separator divider")),
        AakaarElement(
            controls, _("Button"), _("Does something when it is clicked"), ["GtkButton"], _("click press"),
            {"label": _("Button")}
        ),
        AakaarElement(
            controls, _("Text field"), _("One line to type in"), ["GtkEntry"], _("entry input type write"),
            {"placeholder-text": _("Type here")}
        ),
        AakaarElement(
            controls, _("Search field"), _("A field to look for something"), ["GtkSearchEntry"], _("entry input find"),
            {"placeholder-text": _("Search")}
        ),
        AakaarElement(
            controls, _("Password field"), _("Hides what is typed in it"), ["GtkPasswordEntry"], _("entry secret login")
        ),
        AakaarElement(
            controls, _("Text area"), _("Several lines to type in"), ["GtkTextView"], _("paragraph lines editor write"),
            {"height-request": "96"}
        ),
        AakaarElement(
            controls, _("On / off switch"), _("Turns something on or off"), ["GtkSwitch"], _("toggle"),
            {"halign": "start", "valign": "center"}
        ),
        AakaarElement(
            controls, _("Check box"), _("Picks an option, or several of them"), ["GtkCheckButton"], _("tick option"),
            {"label": _("Option")}
        ),
        AakaarElement(
            controls, _("Number field"), _("A number to type or change in steps"), ["GtkSpinButton"], _("spin count")
        ),
        AakaarElement(
            controls, _("Slider"), _("Picks a value by dragging"), ["GtkScale"], _("scale range volume"),
            {"hexpand": "True"}
        ),
        AakaarElement(
            controls, _("Drop-down"), _("Picks one option from a list"), ["GtkDropDown", "GtkComboBoxText"],
            _("select choose combo menu")
        ),
        AakaarElement(
            ready, _("Window"), _("Everything else goes in one"), ["GtkWindow"], _("screen app"),
            {"default-width": "480", "default-height": "360"}
        ),
        AakaarElement(ready, _("Dialog"), _("A small window which asks something"), ["AdwDialog", "GtkDialog"], _("popup")),
        AakaarElement(
            ready, _("Header bar"), _("The bar at the top with the title and buttons"), ["AdwHeaderBar", "GtkHeaderBar"],
            _("title top toolbar")
        ),
        AakaarElement(
            ready, _("Settings group"), _("A titled group of rows for settings"),
            ["AdwPreferencesGroup", "HdyPreferencesGroup"], _("preferences card"), {"title": _("Settings")}
        ),
        AakaarElement(
            ready, _("Empty page"), _("Explains why there is nothing to see yet"), ["AdwStatusPage", "HdyStatusPage"],
            _("status message welcome"), {"title": _("Nothing here yet")}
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


def get_element_names(project):
    """
    What get_object_name() and get_object_text() return for every element, as (ui_id, object_id, title, words).
    Asks for everything at once, the properties of each object take long to load in big projects
    """
    values = {}
    for ui_id, object_id, owner_id, property_id, value in project.db.execute(
        """
        SELECT ui_id, object_id, owner_id, property_id, value FROM object_property
        WHERE property_id IN ('label', 'title', 'placeholder-text', 'orientation') AND value IS NOT NULL;
        """
    ):
        values.setdefault((ui_id, object_id), {})[property_id] = (owner_id, value)

    retval = []
    for ui_id, object_id, type_id, name in project.db.execute(
        "SELECT ui_id, object_id, type_id, name FROM object ORDER BY ui_id, object_id;"
    ):
        info = project.type_info.get(type_id, None)
        if info is None or not _has_plain_name(info, type_id):
            continue

        props = values.get((ui_id, object_id), {})
        if type_id == "GtkBox":
            title = _("Column") if props.get("orientation", (None, None))[1] == "vertical" else _("Row")
        else:
            title = get_type_name(type_id)

        text = name or ""
        for property_id in TEXT_PROPERTIES:
            owner_id, value = props.get(property_id, (None, None))
            if value and project.type_info[owner_id].properties[property_id].type_id in TEXT_TYPES:
                text = f"“{value.splitlines()[0]}”"
                break

        retval.append((ui_id, object_id, f"{title} {text}".strip(), f"{name or ''} {type_id}"))
    return retval


def get_object_name(obj):
    if obj.type_id == "GtkBox":
        prop = obj.properties_dict.get("orientation", None)
        return _("Column") if prop and prop.value == "vertical" else _("Row")

    return get_type_name(obj.type_id)


def get_object_text(obj):
    """What can be read in the element, or its name in code"""
    for property_id in TEXT_PROPERTIES:
        prop = obj.properties_dict.get(property_id, None)
        if prop and prop.info.type_id in TEXT_TYPES and prop.value:
            return f"“{prop.value.splitlines()[0]}”"

    return obj.name or ""


def has_plain_name(obj):
    """Menus, expressions and objects from somewhere else explain themselves better"""
    return _has_plain_name(obj.info, obj.type_id)


def _has_plain_name(info, type_id):
    special = info.is_menu_builtin or type_id in [CUSTOM_TYPE, EXTERNAL_TYPE]
    return not special and not info.is_a("GtkExpression")


def get_file_name(item):
    """Name of a screen, styles or resource bundle to show in lists"""
    filename = item.gresources_filename if isinstance(item, AakaarGResource) else item.filename
    if filename:
        return os.path.basename(filename)

    if isinstance(item, AakaarUI):
        template = item.project.get_object_by_id(item.ui_id, item.template_id) if item.template_id else None
        return template.name if template and template.name else _("Screen {n}, not named yet").format(n=item.ui_id)
    elif isinstance(item, AakaarCSS):
        return _("Styles {n}, not named yet").format(n=item.css_id)

    return _("Bundle {n}, not named yet").format(n=item.gresource_id)


def get_new_file_name(project, name, extension):
    """A name nobody uses, main.ui or main2.ui"""
    used = [ui.filename for ui in project.get_ui_list()] + [css.filename for css in project.get_css_providers()]
    used += [row[0] for row in project.db.execute("SELECT gresources_filename FROM gresource;")]
    n = 1
    while True:
        filename = f"{name}{n if n > 1 else ''}{extension}"
        if filename not in used and not os.path.exists(os.path.join(project.dirname, filename)):
            return filename
        n += 1


def get_property_groups():
    return [
        (
            _("Text"),
            [
                ("label", _("Text on screen")),
                ("title", _("Title")),
                ("subtitle", _("Subtitle")),
                ("description", _("Description")),
                ("text", _("Text")),
                ("placeholder-text", _("Hint text")),
                ("tooltip-text", _("Tooltip")),
                ("icon-name", _("Icon")),
            ],
        ),
        (
            _("Style"),
            [
                ("opacity", _("Opacity")),
                ("visible", _("Visible")),
                ("sensitive", _("Can be used")),
            ],
        ),
        (
            _("Layout"),
            [
                ("orientation", _("Direction")),
                ("spacing", _("Space between")),
                ("row-spacing", _("Space between rows")),
                ("column-spacing", _("Space between columns")),
                ("halign", _("Align left / right")),
                ("valign", _("Align top / bottom")),
                ("hexpand", _("Fill width")),
                ("vexpand", _("Fill height")),
                ("default-width", _("Window width")),
                ("default-height", _("Window height")),
                ("width-request", _("Minimum width")),
                ("height-request", _("Minimum height")),
                ("margin-top", _("Margin top")),
                ("margin-bottom", _("Margin bottom")),
                ("margin-start", _("Margin start")),
                ("margin-end", _("Margin end")),
            ],
        ),
    ]


def get_property_names():
    """Plain names by property id, in the order people look for them"""
    names = {"active": _("On"), "value": _("Value"), "selected": _("Chosen option")}
    for group, properties in get_property_groups():
        names.update(properties)
    return names


def get_property_name(property_id):
    return get_property_names().get(property_id, None) or property_id.replace("-", " ").capitalize()
