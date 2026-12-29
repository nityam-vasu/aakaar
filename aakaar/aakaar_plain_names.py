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
        # Values to start with, so it is not empty. The value is a type for the ones which are an object
        self.properties = properties or {}

    @property
    def key(self):
        """What it is called in files and between processes, it does not depend on the language"""
        if self.types[0] == "GtkBox":
            return "column" if "orientation" in self.properties else "row"
        return re.sub("^(Gtk|Adw)", "", self.types[0]).lower()

    def get_type_id(self, project):
        return next((t for t in self.types if t in project.type_info), None)

    def get_info(self, project):
        """What would be added, also if adding it switches its library on. None if the project can not have it"""
        return next((info for info in map(project.find_type, self.types) if info), None)

    def get_problem(self, project):
        """Why it can not be added anywhere in the project"""
        return None

    def matches(self, text, type_id):
        haystack = f"{self.name} {self.words} {type_id}".lower()
        return all(word in haystack for word in text.lower().split())


def get_elements():
    """What most applications need. Everything else is in the complete list"""
    layout, display, controls = _("Layout"), _("Display"), _("Input")
    actions, settings, bars = _("Actions"), _("Settings"), _("Windows and bars")
    column = {"orientation": "vertical", "spacing": "12"}

    return [
        AakaarElement(
            layout, _("Column"), _("Puts things below each other"), ["GtkBox"],
            _("box stack vertical container"), column
        ),
        AakaarElement(
            layout, _("Row"), _("Puts things next to each other"), ["GtkBox"],
            _("box horizontal container"), {"spacing": "12"}
        ),
        AakaarElement(
            layout, _("Grid"), _("Lines things up in rows and columns"), ["GtkGrid"],
            _("table columns rows"), {"row-spacing": "12", "column-spacing": "12"}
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
        AakaarElement(
            layout, _("Tabs"), _("Several pages with a tab for each one"), ["GtkNotebook"],
            _("notebook pages")
        ),
        AakaarElement(
            layout, _("Swipe pages"), _("Pages to go through by swiping"), ["AdwCarousel", "HdyCarousel"],
            _("carousel slides gallery")
        ),
        AakaarElement(
            layout, _("Centered content"), _("Keeps the content readable in wide windows"), ["AdwClamp", "HdyClamp"],
            _("clamp width")
        ),
        AakaarElement(
            layout, _("Frame"), _("A border around something"), ["GtkFrame"],
            _("box group border"), {"label": _("Title")}
        ),
        AakaarElement(
            layout, _("Fold-out part"), _("Hides what is in it until it is clicked"), ["GtkExpander"],
            _("expander collapse accordion details more"), {"label": _("More"), "expanded": "True"}
        ),
        AakaarElement(
            layout, _("Tiles"), _("Things next to each other that continue in the next line"), ["GtkFlowBox"],
            _("flow wrap gallery cards")
        ),
        AakaarElement(
            display, _("Text"), _("Words to read, such as a title or an explanation"), ["GtkLabel"],
            _("label title heading paragraph"), {"label": _("Text")}
        ),
        AakaarElement(
            display, _("Image"), _("An icon or a small picture"), ["GtkImage"],
            _("icon picture"), {"icon-name": "image-x-generic", "pixel-size": "48"}
        ),
        AakaarElement(
            display, _("Photo"), _("A big picture from a file"), ["GtkPicture"],
            _("image picture"), {"width-request": "160", "height-request": "120"}
        ),
        AakaarElement(
            display, _("Video"), _("Plays a video file"), ["GtkVideo"],
            _("movie player media"), {"width-request": "240", "height-request": "160"}
        ),
        AakaarElement(
            display, _("Map"), _("A map to move around in. Your app loads it, here it is a box"),
            ["ShumateSimpleMap", "ShumateMap"],
            _("location place world street shumate"), {"hexpand": "True", "vexpand": "True"}
        ),
        AakaarElement(
            display, _("Person"), _("A round picture of somebody, or the first letters of the name"),
            ["AdwAvatar", "HdyAvatar"],
            _("avatar user profile contact"), {"size": "48", "text": _("Ada Lovelace"), "show-initials": "True"}
        ),
        AakaarElement(
            display, _("List"), _("Rows below each other, one can be chosen"), ["GtkListBox"],
            _("rows items")
        ),
        AakaarElement(
            display, _("List row"), _("A row of a list"), ["AdwActionRow", "HdyActionRow", "GtkListBoxRow"],
            _("item"), {"title": _("Title")}
        ),
        AakaarElement(
            display, _("Progress bar"), _("Shows how much is done"), ["GtkProgressBar"],
            _("loading percent"), {"fraction": "0.5"}
        ),
        AakaarElement(
            display, _("Level"), _("Shows how full something is, such as a battery"), ["GtkLevelBar"],
            _("level bar meter strength percent"), {"value": "0.6"}
        ),
        AakaarElement(
            display, _("Loading"), _("Turns while people have to wait"), ["AdwSpinner", "GtkSpinner"],
            _("spinner busy wait"), {"spinning": "True", "active": "True"}
        ),
        AakaarElement(
            display, _("Line"), _("A thin line between two parts"), ["GtkSeparator"],
            _("separator divider")
        ),
        AakaarElement(
            display, _("Empty page"), _("Explains why there is nothing to see yet"),
            ["AdwStatusPage", "HdyStatusPage"],
            _("status message welcome"), {"title": _("Nothing here yet")}
        ),
        AakaarElement(
            controls, _("Text field"), _("One line to type in"), ["GtkEntry"],
            _("entry input type write"), {"placeholder-text": _("Type here")}
        ),
        AakaarElement(
            controls, _("Search field"), _("A field to look for something"), ["GtkSearchEntry"],
            _("entry input find"), {"placeholder-text": _("Search")}
        ),
        AakaarElement(
            controls, _("Password field"), _("Hides what is typed in it"), ["GtkPasswordEntry"],
            _("entry secret login")
        ),
        AakaarElement(
            controls, _("Text area"), _("Several lines to type in"), ["GtkTextView"],
            _("paragraph lines editor write"), {"height-request": "96"}
        ),
        AakaarElement(
            controls, _("Code editor"), _("Several lines of code, with line numbers"), ["GtkSourceView"],
            _("source program text syntax gtksourceview"),
            {"height-request": "96", "monospace": "True", "show-line-numbers": "True"}
        ),
        AakaarElement(
            controls, _("Terminal"), _("Runs commands. Your app fills it, here it is a box"), ["VteTerminal"],
            _("console shell command line vte"), {"hexpand": "True", "vexpand": "True"}
        ),
        AakaarElement(
            controls, _("On / off switch"), _("Turns something on or off"), ["GtkSwitch"],
            _("toggle"), {"halign": "start", "valign": "center"}
        ),
        AakaarElement(
            controls, _("Check box"), _("Picks an option, or several of them"), ["GtkCheckButton"],
            _("tick option"), {"label": _("Option")}
        ),
        AakaarElement(
            controls, _("Number field"), _("A number to type or change in steps"), ["GtkSpinButton"],
            _("spin count")
        ),
        AakaarElement(
            controls, _("Slider"), _("Picks a value by dragging"), ["GtkScale"],
            _("scale range volume"), {"hexpand": "True"}
        ),
        AakaarElement(
            controls, _("Drop-down"), _("Picks one option from a list"), ["GtkDropDown", "GtkComboBoxText"],
            _("select choose combo menu")
        ),
        AakaarElement(
            controls, _("Calendar"), _("Picks a day"), ["GtkCalendar"],
            _("date month year")
        ),
        AakaarElement(
            actions, _("Button"), _("Does something when it is clicked"), ["GtkButton"],
            _("click press"), {"label": _("Button")}
        ),
        AakaarElement(
            actions, _("Toggle button"), _("A button which stays pressed"), ["GtkToggleButton"],
            _("on off press"), {"label": _("Option")}
        ),
        AakaarElement(
            actions, _("Menu button"), _("Opens a menu"), ["GtkMenuButton"],
            _("hamburger more options popover"), {"icon-name": "open-menu-symbolic"}
        ),
        AakaarElement(
            actions, _("Button with menu"), _("A button with more choices next to it"), ["AdwSplitButton"],
            _("split more options"), {"label": _("Button")}
        ),
        AakaarElement(
            actions, _("Link"), _("Opens a website"), ["GtkLinkButton"],
            _("url address web page"), {"label": _("Website"), "uri": "https://www.gtk.org"}
        ),
        AakaarElement(
            actions, _("File chooser"), _("Asks which file to open or save"),
            ["GtkFileChooserButton", "GtkFileChooserDialog"],
            _("open save folder document browse upload"), {"title": _("Open a file")}
        ),
        AakaarElement(
            actions, _("Color chooser"), _("Asks for a color"), ["GtkColorDialogButton", "GtkColorButton"],
            _("picker paint"), {"dialog": "GtkColorDialog"}
        ),
        AakaarElement(
            actions, _("Font chooser"), _("Asks for a font"), ["GtkFontDialogButton", "GtkFontButton"],
            _("picker letters text"), {"dialog": "GtkFontDialog"}
        ),
        AakaarElement(
            settings, _("Settings group"), _("A titled group of rows for settings"),
            ["AdwPreferencesGroup", "HdyPreferencesGroup"],
            _("preferences card"), {"title": _("Settings")}
        ),
        AakaarElement(
            settings, _("Switch row"), _("A setting to turn on or off"), ["AdwSwitchRow"],
            _("toggle option"), {"title": _("Setting")}
        ),
        AakaarElement(
            settings, _("Choice row"), _("A setting with one option from a list"), ["AdwComboRow", "HdyComboRow"],
            _("combo drop-down select"), {"title": _("Setting")}
        ),
        AakaarElement(
            settings, _("Text row"), _("A setting to type in"), ["AdwEntryRow"],
            _("entry field input"), {"title": _("Name")}
        ),
        AakaarElement(
            settings, _("Password row"), _("A setting which hides what is typed"), ["AdwPasswordEntryRow"],
            _("entry secret login"), {"title": _("Password")}
        ),
        AakaarElement(
            settings, _("Number row"), _("A setting with a number"), ["AdwSpinRow"],
            _("spin count"), {"title": _("Setting")}
        ),
        AakaarElement(
            settings, _("Fold-out row"), _("A setting with more rows in it"), ["AdwExpanderRow", "HdyExpanderRow"],
            _("expander collapse more details"), {"title": _("More settings")}
        ),
        AakaarElement(
            settings, _("Button row"), _("Does something when it is clicked"), ["AdwButtonRow"],
            _("click press"), {"title": _("Button")}
        ),
        AakaarElement(
            settings, _("Settings page"), _("Several groups of settings that scroll"),
            ["AdwPreferencesPage", "HdyPreferencesPage"],
            _("preferences"), {"title": _("Settings")}
        ),
        AakaarElement(
            settings, _("Settings window"), _("A window with pages of settings"),
            ["AdwPreferencesDialog", "HdyPreferencesWindow"],
            _("preferences dialog"), {"title": _("Settings")}
        ),
        AakaarElement(
            bars, _("Window"), _("Everything else goes in one"), ["GtkWindow"],
            _("screen app"), {"default-width": "480", "default-height": "360"}
        ),
        AakaarElement(
            bars, _("Dialog"), _("A small window which asks something"), ["AdwDialog", "GtkDialog"],
            _("popup")
        ),
        AakaarElement(
            bars, _("Question"), _("Asks something before going on"), ["AdwAlertDialog", "GtkMessageDialog"],
            _("alert message confirm warning popup"),
            {
                "heading": _("Are you sure?"),
                "body": _("This can not be undone."),
                "text": _("Are you sure?"),
                "secondary-text": _("This can not be undone."),
                "buttons": "ok-cancel",
            },
        ),
        AakaarElement(
            bars, _("About window"), _("Tells who made the app"), ["AdwAboutDialog", "GtkAboutDialog"],
            _("credits version license"),
            {
                "application-name": _("My app"),
                "program-name": _("My app"),
                "version": "1.0",
            },
        ),
        AakaarElement(
            bars, _("Header bar"), _("The bar at the top with the title and buttons"),
            ["AdwHeaderBar", "GtkHeaderBar"],
            _("title top toolbar")
        ),
        AakaarElement(
            bars, _("Bottom bar"), _("A bar at the bottom with buttons"), ["GtkActionBar"],
            _("action toolbar footer")
        ),
        AakaarElement(
            bars, _("Message bar"), _("Tells something important at the top"), ["AdwBanner", "GtkInfoBar"],
            _("banner notice warning"), {"title": _("You are offline"), "revealed": "True"}
        ),
        AakaarElement(
            bars, _("Bars and content"), _("Keeps bars at the top and the bottom of the content"), ["AdwToolbarView"],
            _("toolbar view header")
        ),
    ]


# What to show before anybody has used something, by key
OFTEN_USED = ["column", "row", "label", "button", "entry", "image"]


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
            ShumateMarker=_("Map marker"),
            ShumateScale=_("Map scale"),
            ShumateLicense=_("Map license"),
            ShumateCompass=_("Map compass"),
            GtkFileChooserButton=_("File button"),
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
            prop_info = project.type_info[owner_id].properties[property_id] if value else None
            if prop_info and prop_info.type_id in TEXT_TYPES and value != prop_info.default_value:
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
        # GTK has texts of its own, such as "About (null)", which nobody typed
        if prop and prop.info.type_id in TEXT_TYPES and prop.value and prop.value != prop.info.default_value:
            return f"“{prop.value.splitlines()[0]}”"

    return obj.name or ""


def get_text_property(obj):
    """What to change in an element to have another text in it, None if there is no text"""
    if any(obj.info.is_a(name) for name in ["GtkHeaderBar", "AdwHeaderBar"]):
        while obj.parent:
            obj = obj.parent

    texts = [obj.properties_dict.get(name, None) for name in TEXT_PROPERTIES]
    texts = [prop for prop in texts if prop and prop.info.type_id in TEXT_TYPES and not prop.info.disabled]
    if found := next((prop for prop in texts if prop.value and prop.value != prop.info.default_value), None):
        return found

    # An icon would go away
    icon = obj.properties_dict.get("icon-name", None)
    if icon and icon.value:
        return None
    # The hint is what is seen in an empty field
    return next((prop for prop in texts if prop.property_id == "placeholder-text"), texts[0] if texts else None)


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


def get_property_words(property_id):
    """Other words people look for a property with"""
    about = {
        "halign": _("position center middle"), "valign": _("position center middle"), "xalign": _("position center"),
        "hexpand": _("size stretch wide grow"), "vexpand": _("size stretch tall grow"),
        "width-request": _("size wide"), "height-request": _("size tall"),
        "default-width": _("size wide"), "default-height": _("size tall"),
        "spacing": _("gap distance"), "row-spacing": _("gap distance"), "column-spacing": _("gap distance"),
        "opacity": _("transparent see through"), "visible": _("hide show"), "sensitive": _("disable enable gray"),
        "attributes": _("font bold size color"), "wrap": _("lines long text"), "ellipsize": _("cut long text dots"),
        "justify": _("center lines"), "placeholder-text": _("example"), "tooltip-text": _("help hover"),
        "icon-name": _("picture symbol"), "file": _("picture"), "orientation": _("vertical horizontal"),
        "label": _("name title"), "homogeneous": _("same size equal"),
    }
    if property_id.startswith("margin"):
        return _("space around padding gap distance")
    return about.get(property_id, "")


def get_property_name(property_id):
    return get_property_names().get(property_id, None) or property_id.replace("-", " ").capitalize()
