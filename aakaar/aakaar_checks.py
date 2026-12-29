#
# Aakaar - Find what makes a screen hard to use for some people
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

import base64
import itertools
import os
import re
import sys
import threading

from collections import Counter
from gi.repository import GdkPixbuf, PangoCairo

from . import _
from .aakaar_app_style import get_contrast, parse_color
from .aakaar_placement import history_group
from .aakaar_look import get_style_classes
from .aakaar_picture import PictureError, prepare_measurements
from .aakaar_plain_names import get_object_name, get_object_text
from .utils import get_icon_name

# The guidelines for accessible content (WCAG 2.2)
TEXT_CONTRAST = 4.5
LARGE_TEXT_CONTRAST = 3
LARGE_TEXT, LARGE_BOLD_TEXT = 24, 18.6
SMALLEST_TARGET = 24
# What a fix makes of it, easy to hit with a finger
GOOD_TARGET = 32
# Every system has something for them, or they are not a font
GENERIC_FONTS = {
    "sans", "sans-serif", "serif", "monospace", "mono", "system-ui", "cursive", "fantasy", "inherit", "initial", "unset",
}

BUTTONS = ["GtkButton", "GtkMenuButton"]
# GTK 3 has it as a button. The box is small everywhere, its text is a part of it
CHECK = "GtkCheckButton"
PALE = {"dim-label", "dimmed"}
# They have no text of their own
FIELDS = [
    "GtkEntry", "GtkSpinButton", "GtkSwitch", "GtkScale", "GtkDropDown", "GtkComboBox", "GtkTextView", "GtkSearchEntry", CHECK
]
TARGETS = [*BUTTONS, "GtkEntry", "GtkSpinButton", "GtkSwitch", "GtkDropDown", "GtkComboBox"]
PICTURES = ["GtkImage", "GtkPicture", "GtkVideo"]
# How many folders are looked at for icons
MAX_FOLDERS = 200
TEXTS = ["GtkLabel", "GtkButton", "GtkMenuButton", "GtkCheckButton"]
NAMES = ["tooltip-text", "tooltip-markup", "aakaar-a11y-property-label", "aakaar-a11y-property-name",
         "aakaar-a11y-relation-labelled-by"]
ICON_CATEGORIES = [
    "document", "edit", "list", "go", "view", "window", "media-playback", "media", "mail", "folder", "dialog", "object",
    "system", "user", "application", "format", "insert", "open", "x-office", "face", "network", "preferences"
]


class Problem:
    """kind is "name", "picture", "file", "contrast" or "size". fix is None if only a person can decide it"""

    def __init__(self, kind, obj, title, detail, fix=None, fix_title=None):
        self.kind = kind
        self.object = obj
        self.title = title
        self.detail = detail
        self.fix = fix
        self.fix_title = fix_title


def _is_kind(obj, names):
    return any(obj.info.is_a(name) for name in names)


def _get(obj, property_id):
    prop = obj.properties_dict.get(property_id, None)
    return prop.value if prop else None


def _get_widgets(parent):
    for i in range(parent.get_n_items()):
        obj = parent.get_item(i)
        yield obj
        yield from _get_widgets(obj)


# Names for screen readers

def _has_text(obj):
    if _get(obj, "label") or _get(obj, "title") or _get(obj, "text"):
        return True
    return any(_has_text(child) for child in _get_widgets(obj) if child.info.is_a("GtkWidget"))


def _is_labelled(obj, widgets):
    if any(_get(obj, name) for name in NAMES) or _get(obj, "placeholder-text"):
        return True
    if any(_get(other, "mnemonic-widget") == str(obj.object_id) for other in widgets if other.info.is_a("GtkLabel")):
        return True
    # The title of a row is the name of what is in it
    parent = obj.parent
    while parent:
        if parent.info.is_a("AdwPreferencesRow") or parent.info.is_a("HdyPreferencesRow"):
            return True
        parent = parent.parent
    return False


def guess_name(icon_name):
    """“Save” for document-save-symbolic"""
    name = re.sub(r"-(symbolic|rtl|ltr)\b", "", icon_name or "")
    category = next((c for c in sorted(ICON_CATEGORIES, key=len, reverse=True) if name.startswith(f"{c}-")), None)
    name = name[len(category) + 1:] if category else name
    return name.replace("-", " ").strip().capitalize() or None


def _get_icon(obj):
    for item in [obj, *_get_widgets(obj)]:
        if icon := _get(item, "icon-name"):
            return icon
    return None


def _create_setter(obj, title, values):
    def fix():
        with history_group(obj.project, title):
            for target, property_id, value in values:
                prop = target.properties_dict[property_id]
                prop.value = value
                if prop.info.translatable:
                    prop.translatable = True

    return fix


def _find_label_before(obj):
    """The text next to a field, which is its name for everybody who can see it"""
    parent = obj.parent
    if parent is None:
        return None
    before = None
    for i in range(parent.get_n_items()):
        child = parent.get_item(i)
        if child is obj:
            break
        before = child
    if before is None or not before.info.is_a("GtkLabel"):
        return None
    return before if _get(before, "label") and not _get(before, "mnemonic-widget") else None


def _check_names(widgets):
    for obj in widgets:
        name = get_object_name(obj)
        if _is_kind(obj, BUTTONS) and not obj.info.is_a(CHECK):
            if _has_text(obj) or any(_get(obj, prop) for prop in NAMES) or obj.internal:
                continue
            guess = guess_name(_get_icon(obj))
            fix = _create_setter(obj, _("Give a button a name"), [(obj, "tooltip-text", guess)]) if guess else None
            yield Problem(
                "name", obj, _("{name} has no name").format(name=name),
                _("Screen readers can only say “button”. A tooltip is its name for everybody."),
                fix, _("Name it “{name}”").format(name=guess) if guess else None
            )
        elif _is_kind(obj, FIELDS):
            if _is_labelled(obj, widgets) or obj.internal or obj.info.is_a(CHECK) and _has_text(obj):
                continue
            label = _find_label_before(obj)
            fix = _create_setter(
                obj, _("Connect a text to its field"), [(label, "mnemonic-widget", str(obj.object_id))]
            ) if label else None
            text = _get(label, "label") if label else None
            yield Problem(
                "name", obj, _("{name} has no name").format(name=name),
                _("Screen readers can not say what it is for. It needs a text which belongs to it, or a tooltip."),
                fix, _("Use the text “{text}”").format(text=text) if label else None
            )
        elif obj.info.is_a("GtkPicture") and not _get(obj, "alternative-text"):
            yield Problem(
                "picture", obj, _("{name} has no description").format(name=name),
                _("Write what can be seen in it as the alternative text, for people who can not see it.")
            )


def _check_files(widgets):
    for obj in widgets:
        filename = _get(obj, "file") if _is_kind(obj, PICTURES) else None
        # An address can be anywhere
        if not filename or "://" in filename or not obj.project.filename:
            continue
        # The same place they are drawn from, next to the file of the screen
        if not os.path.exists(os.path.join(obj.project.dirname, os.path.dirname(obj.ui.filename or ""), filename)):
            yield Problem(
                "file", obj, _("{name} shows nothing").format(name=get_object_name(obj)),
                _("The file {filename} is not there. Choose another one, or put it in the folder of the project.").format(
                    filename=filename)
            )


def find_icon_folders(project, icons):
    """For the names of icons, the folder in the one of the project which has to be an icon folder to find it"""
    wanted, found = set(icons), {}
    if not project.filename:
        return found

    known = {os.path.normpath(folder) for folder in project.get_icon_folders()}
    # The project can be in a folder with everything the user has
    for path, folders, files in itertools.islice(os.walk(project.dirname), MAX_FOLDERS):
        folders[:] = sorted(name for name in folders if not name.startswith("."))
        parts = os.path.relpath(path, project.dirname).split(os.sep)
        # A complete theme has a folder for each size in there
        if "hicolor" in parts:
            parts = parts[:parts.index("hicolor")] or ["."]
        here = wanted.intersection(map(get_icon_name, files))
        if (folder := os.path.join(*parts)) not in known:
            found.update(dict.fromkeys(here, folder))
        wanted -= here
        if not wanted:
            break
    return found


def _check_icons(objects, missing):
    """missing has the names of icons by the id of the element"""
    missing = {objects[object_id]: list(dict.fromkeys(icons)) for object_id, icons in missing.items() if object_id in objects}
    if not missing:
        return

    folders = find_icon_folders(next(iter(missing)).project, itertools.chain(*missing.values()))
    for obj, icons in missing.items():
        for icon in icons:
            if folder := folders.get(icon):
                detail = _("It is in the folder {folder}. Add this folder to the icon folders in the project settings.")
            else:
                detail = _("There is no icon with this name here. Choose another one, or add the folder with your own icons to "
                           "the icon folders in the project settings.")
            yield Problem("file", obj, _("The icon {icon} is missing").format(icon=icon), detail.format(folder=folder))


def get_missing_fonts(project):
    """(font, file with the styles) of the fonts which are wanted most but are not installed here"""
    installed, missing = None, {}
    for css in project.get_css_providers():
        text = re.sub(r"/\*.*?\*/", "", css.css or "", flags=re.S)
        for prop, value in re.findall(r"(?<![\w-])(font-family|font)\s*:\s*([^;}]+)", text):
            name = value.split(",")[0].strip()
            if prop == "font":
                # It is after the size
                found = re.search(r"(?:^|\s)[\d.]+(?:px|pt|em|rem|%)\s+(.+)$", name)
                name = found[1] if found else ""
            name = name.strip("\"' ")
            if not name or name.lower() in GENERIC_FONTS or "(" in name or name.startswith("@"):
                continue
            if installed is None:
                installed = {family.get_name().lower() for family in PangoCairo.FontMap.get_default().list_families()}
            if name.lower() not in installed:
                missing.setdefault(name, css.filename)
    return list(missing.items())


# What can only be seen when it is drawn

def _get_colors(pixbuf, area, scale):
    """The background of an area and the color which is the furthest from it"""
    x, y, width, height = [round(value * scale) for value in area]
    # Without the border
    border = 4 if width > 24 and height > 16 else 0
    left, top = max(x + border, 0), max(y + border, 0)
    right = min(x + width - border, pixbuf.get_width())
    bottom = min(y + height - border, pixbuf.get_height())
    if right <= left or bottom <= top:
        return None, None

    # Letters are thin and only few pixels have all of their color, so none is left out. pixbuf has four bytes for each
    pixels, stride = memoryview(pixbuf.get_pixels()), pixbuf.get_rowstride()
    counts = Counter()
    for row in range(top, bottom):
        counts.update(pixels[row * stride + left * 4:row * stride + right * 4].cast("I"))

    def to_rgba(color):
        red, green, blue = color.to_bytes(4, sys.byteorder)[:3]
        return parse_color(f"rgb({red}, {green}, {blue})")

    background = to_rgba(max(counts, key=counts.get))
    text = max(map(to_rgba, counts), key=lambda rgba: get_contrast(rgba, background))
    return background, text


def _get_look(obj, element, background):
    """The same for texts which look the same, None if this one can have colors of its own"""
    if _get(obj, "use-markup") == "True" or _get(obj, "attributes"):
        return None
    around, parent = [], obj
    while parent:
        around.append((parent.type_id, tuple(sorted(get_style_classes(parent)))))
        parent = parent.parent
    return tuple(around), element.get("color"), element["size"], element["bold"], background.to_string()


def _check_contrast(objects, window, scheme, pale):
    """Texts which are pale on purpose are added to pale, with their contrast"""
    loader = GdkPixbuf.PixbufLoader()
    loader.write(base64.b64decode(window["png"]))
    loader.close()
    pixbuf = loader.get_pixbuf()
    if not pixbuf.get_has_alpha():
        pixbuf = pixbuf.add_alpha(False, 0, 0, 0)
    texts, best = [], {}
    scale = pixbuf.get_width() / max(window["width"], 1)

    for object_id, element in window["elements"].items():
        obj = objects.get(int(object_id), None)
        # What can not be used is pale on purpose
        if obj is None or not _is_kind(obj, TEXTS) or not _has_text(obj) or not element["sensitive"]:
            continue
        # Nobody reads it now, it can be shown when the pointer is there
        if element["transparent"]:
            continue
        if not obj.info.is_a("GtkLabel") and obj.get_n_items():
            # The text in it is looked at itself
            continue
        background, text = _get_colors(pixbuf, element["area"], scale)
        if background is None:
            continue
        contrast = get_contrast(background, text)
        look = _get_look(obj, element, background) or object_id
        texts.append((obj, element, look))
        # Which letters there are decides how much of the color can be seen, so ask all which look the same
        best[look] = max(best.get(look, 0), contrast)

    for obj, element, look in texts:
        contrast = best[look]
        is_large = element["size"] >= (LARGE_BOLD_TEXT if element["bold"] else LARGE_TEXT)
        # The main buttons of the system have white on blue, which is a bit less than what text needs
        # and its style for less important text is pale on purpose
        is_pale = not PALE.isdisjoint(get_style_classes(obj))
        is_from_system = is_pale or _is_kind(obj, BUTTONS)
        needed = LARGE_TEXT_CONTRAST if is_large or is_from_system else TEXT_CONTRAST
        # Pixels on the edge of a letter are a bit paler than its color
        if contrast < needed * 0.95:
            text = get_object_text(obj) or get_object_name(obj)
            title = _("{text} is hard to read in dark colors") if scheme == "dark" else _("{text} is hard to read in light colors")
            yield Problem(
                "contrast", obj, title.format(text=text),
                _("Its contrast is {contrast} to 1 and should be {needed} to 1. Choose a darker or a lighter color for one of "
                  "the two.").format(contrast=f"{contrast:.1f}", needed=f"{needed:g}")
            )
        elif is_pale and not is_large and contrast < TEXT_CONTRAST * 0.95:
            pale[obj.object_id] = min(contrast, pale.get(obj.object_id, contrast))


def _check_sizes(objects, window):
    for object_id, element in window["elements"].items():
        obj = objects.get(int(object_id), None)
        if obj is None or obj.internal or not _is_kind(obj, TARGETS) or obj.info.is_a(CHECK):
            continue
        width, height = element["area"][2:]
        if min(width, height) >= SMALLEST_TARGET or min(width, height) <= 1:
            continue
        values = [
            (obj, name, str(GOOD_TARGET)) for name, size in [("width-request", width), ("height-request", height)]
            if size < SMALLEST_TARGET
        ]
        title = _("Make {name} larger").format(name=get_object_name(obj))
        yield Problem(
            "size", obj, _("{name} is very small").format(name=get_object_name(obj)),
            _("It is {width} × {height} pixels. With a finger or a shaking hand it needs at least {size} × {size}.").format(
                width=round(width), height=round(height), size=SMALLEST_TARGET),
            _create_setter(obj, title, values), _("Make it larger")
        )


def prepare_drawings(ui, errors=None):
    """
    A function which returns the drawings for find_problems(). It takes a moment and can be called in a thread.
    Why something could not be drawn, and so not be checked, is added to the list errors.
    """
    prepared = []
    errors = [] if errors is None else errors

    def add_error(error):
        # Light and dark have the same one
        if str(error) not in errors:
            errors.append(str(error))

    for scheme in ["light", "dark"]:
        try:
            prepared.append((scheme, prepare_measurements(ui.project, ui, scheme)))
        except PictureError as e:
            # Without a window there are still names
            add_error(e)

    def draw_all():
        results = {}

        def draw(scheme, function):
            try:
                results[scheme] = function()
            except PictureError as e:
                add_error(e)

        threads = [threading.Thread(target=draw, args=item) for item in prepared]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        return [(scheme, results[scheme]) for scheme, _function in prepared if scheme in results]

    return draw_all


def find_problems(ui, drawings=(), about=None):
    """
    Everything there is to say about a screen. drawings are (scheme, windows) with what prepare_measurements() returns,
    without them it is only about names. The dictionary about gets what is no problem but good to know: "pale", the
    contrast of texts which are pale on purpose by their id, and "hidden", the texts which can not be seen in the drawings.
    """
    widgets = [obj for obj in _get_widgets(ui) if obj.info.is_a("GtkWidget")]
    objects = {obj.object_id: obj for obj in widgets}
    problems = [*_check_names(widgets), *_check_files(widgets)]
    seen, pale, measured = set(), {}, set()
    for _scheme, windows in drawings[:1]:
        problems += _check_icons({obj.object_id: obj for obj in _get_widgets(ui)}, windows[0]["missing_icons"])
    for i, (scheme, windows) in enumerate(drawings):
        for window in windows:
            measured.update(int(name) for name, element in window["elements"].items() if not element["transparent"])
            found = list(_check_contrast(objects, window, scheme, pale))
            if i == 0:
                found += _check_sizes(objects, window)
            for problem in found:
                key = problem.kind, problem.object.object_id
                # Once is enough, also if it is hard to read in both
                if key not in seen:
                    seen.add(key)
                    problems.append(problem)
    if about is not None and drawings:
        hidden = [obj for obj in widgets if obj.object_id not in measured and _is_kind(obj, TEXTS) and _has_text(obj)]
        about.update(pale=pale, hidden=hidden)
    return problems
