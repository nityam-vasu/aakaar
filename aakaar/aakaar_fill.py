#
# Aakaar - The options, menu entries, pictures and rows elements show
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
import re
import shutil

from gi.repository import Gdk

from .aakaar_placement import history_group
from aakaar import _

# Properties with a file to show, and the ones which would show something else instead
PICTURE_TYPES = {
    "GtkImage": ("file", ["icon-name", "resource", "gicon", "paintable", "pixbuf", "icon-set", "stock"]),
    "GtkPicture": ("file", ["resource", "paintable"]),
    "GtkVideo": ("file", ["media-stream"]),
}
# The folder for the ones which come from somewhere else
PICTURE_FOLDER = "images"

SECTION, SUBMENU, ITEM = "(section)", "(submenu)", "(item)"

# How a list draws each of its texts, GTK needs to be told
FACTORY = """<?xml version="1.0" encoding="UTF-8"?>
<interface>
  <template class="GtkListItem">
    <property name="child">
      <object class="GtkLabel">
        <property name="margin-top">{margin}</property>
        <property name="margin-bottom">{margin}</property>
        <property name="margin-start">{margin}</property>
        <property name="margin-end">{margin}</property>
        <property name="xalign">{xalign}</property>
        <binding name="label">
          <lookup name="string" type="GtkStringObject">
            <lookup name="item">GtkListItem</lookup>
          </lookup>
        </binding>
      </object>
    </property>
  </template>
</interface>
"""


def _get_children(obj, type_id=None):
    children = [obj.get_item(i) for i in range(obj.get_n_items())]
    return [child for child in children if type_id is None or child.type_id == type_id]


def _get_referred(obj, property_id):
    """The object a property has, in it or somewhere else in the screen"""
    prop = obj.properties_dict.get(property_id, None)
    if prop is None:
        return None
    value = prop.inline_object_id or prop.value
    return obj.project.get_object_by_id(obj.ui_id, int(value)) if value and str(value).isnumeric() else None


def _add_data(owner, key, value=None):
    data = owner.add_data(key, value)
    # The listed one is the one which keeps track of what is in it
    listed = getattr(owner, "data_dict", {})
    return listed.get(data.get_id_string(), data) if data else None


# Options


def _get_option_holder(obj):
    """What has the options, None if there is nothing yet and False if they come from somewhere else"""
    if obj.info.is_a("GtkComboBoxText"):
        return obj
    model = _get_referred(obj, "model")
    if model is None:
        return None
    return model if model.type_id == "GtkStringList" else False


def has_options(obj):
    if obj.info.is_a("GtkComboBoxText"):
        return True
    is_choice = obj.info.is_a("GtkDropDown") or obj.info.is_a("AdwComboRow")
    return is_choice and "GtkStringList" in obj.project.type_info and _get_option_holder(obj) is not False


def _get_items(holder):
    # The order in the file, an undo lists them in the one they came back
    items = [item for data in holder.data if data.info.key == "items" for item in data.children]
    return sorted(items, key=lambda item: item.id)


def _get_strings(holder):
    # The other way to write them in the file
    prop = holder.properties_dict.get("strings", None)
    return [line for line in (prop.value or "").splitlines() if line] if prop else []


def get_options(obj):
    holder = _get_option_holder(obj)
    if not holder:
        return []
    return _get_strings(holder) + [item.value or "" for item in _get_items(holder)]


def set_options(obj, texts):
    """The ones which stay keep what translators wrote about them"""
    texts = [text.strip() for text in texts if text.strip()]
    if texts == get_options(obj):
        return False

    with history_group(obj.project, _("Change options")):
        holder = _get_option_holder(obj)
        if holder is None:
            holder = obj.project.add_object(
                obj.ui_id, "GtkStringList", None, obj.object_id, inline_property="model"
            )
        if strings := _get_strings(holder):
            texts_before = strings + [item.value or "" for item in _get_items(holder)]
            holder.properties_dict["strings"].reset()
            _replace_items(holder, texts_before)
        _replace_items(holder, texts)
    return True


def _replace_items(holder, texts):
    items = _get_items(holder)
    old = [(item.value or "", item.translatable, item.translation_context, item.translation_comments) for item in items]
    # What each of the new ones was before
    origins = [None] * len(texts)
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, [item[0] for item in old], texts, False).get_opcodes():
        if tag != "delete":
            for i, j in zip(range(i1, i2), range(j1, j2)):
                origins[j] = old[i]

    wrapper = next((data for data in holder.data if data.info.key == "items"), None) or _add_data(holder, "items")
    for item in reversed(items[len(texts):]):
        wrapper.remove_data(item)

    for i, text in enumerate(texts):
        item = items[i] if i < len(items) else _add_data(wrapper, "item", text)
        _value, translatable, context, comments = origins[i] or (None, True, None, None)
        for name, value in [
            ("value", text), ("translatable", translatable), ("translation_context", context),
            ("translation_comments", comments),
        ]:
            if getattr(item, name) != value:
                setattr(item, name, value)


# Menus


def can_have_menu(obj):
    prop = obj.properties_dict.get("menu-model", None)
    return prop is not None and prop.info.type_id == "GMenuModel" and not prop.info.disabled


def get_menu(obj):
    menu = _get_referred(obj, "menu-model") if can_have_menu(obj) else None
    return menu if menu and menu.type_id == "(menu)" else None


class AakaarMenuLine:
    """The line before the entries of a section"""

    def __init__(self, section):
        self.section = section


def get_menu_entries(menu):
    """What is seen in the menu from top to bottom: elements for the entries, and lines between them"""
    retval = []
    for child in _get_children(menu) if menu else []:
        if child.type_id == SECTION:
            if retval:
                retval.append(AakaarMenuLine(child))
            retval += _get_children(child)
        else:
            retval.append(child)
    return retval


def _get_new_name(project, ui_id, name):
    n = 1
    while project.get_object_by_name(ui_id, f"{name}{n if n > 1 else ''}"):
        n += 1
    return f"{name}{n if n > 1 else ''}"


def _ensure_menu(obj):
    if menu := get_menu(obj):
        return menu
    menu = obj.project.add_object(obj.ui_id, "(menu)", _get_new_name(obj.project, obj.ui_id, "menu"))
    obj.properties_dict["menu-model"].value = menu.object_id
    return menu


def get_action_name(label):
    """app.save_as for “Save as…”"""
    name = re.sub(r"[^a-z0-9]+", "-", (label or "").lower()).strip("-")
    return f"app.{name}" if name else None


def set_entry_label(entry, label):
    """The name of its action follows it, until somebody gives it another one"""
    text, action = entry.properties_dict["label"], entry.properties_dict.get("action", None)
    if (text.value or "") == label:
        return
    follows = action is not None and action.value in [None, "", get_action_name(text.value)]
    with history_group(entry.project, _("Change {name}").format(name=text.value or label)):
        text.value = label or None
        text.translatable = True
        if follows:
            action.value = get_action_name(label)


def _get_last_place(menu):
    sections = _get_children(menu, SECTION)
    return sections[-1] if sections else menu


def add_menu_entry(obj, label, is_submenu=False):
    """obj is what has the menu, or a submenu"""
    kind = SUBMENU if is_submenu else ITEM
    project = obj.project
    with history_group(project, _("Add {name}").format(name=label)):
        menu = obj if obj.type_id == SUBMENU else _ensure_menu(obj)
        entry = project.add_object(obj.ui_id, kind, None, _get_last_place(menu).object_id)
        set_entry_label(entry, label)
        if is_submenu:
            add_menu_entry(entry, _("Entry"))
    return entry


def add_menu_line(obj):
    """What is added after it is below a line"""
    project = obj.project
    with history_group(project, _("Add a line")):
        menu = obj if obj.type_id == SUBMENU else _ensure_menu(obj)
        loose = [child for child in _get_children(menu) if child.type_id != SECTION]
        if loose:
            section = project.add_object(obj.ui_id, SECTION, None, menu.object_id)
            for child in loose:
                child.parent_id = section.object_id
        return project.add_object(obj.ui_id, SECTION, None, menu.object_id)


def remove_menu_line(line):
    """What was below it goes to what is above"""
    section = line.section
    menu, project = section.parent, section.project
    sections = _get_children(menu)
    above = sections[sections.index(section) - 1]
    with history_group(project, _("Remove a line")):
        for child in _get_children(section):
            child.parent_id = above.object_id if above.type_id == SECTION else menu.object_id
        project.remove_object(section)


def remove_menu_entry(entry):
    entry.project.remove_object(entry)


def can_move_menu_entry(entry, step):
    return _get_new_menu_place(entry, step) is not None


def _get_new_menu_place(entry, step):
    parent = entry.parent
    siblings = _get_children(parent)
    position = siblings.index(entry) + step
    if 0 <= position < len(siblings) and siblings[position].type_id != SECTION:
        return parent, position

    # Over the line
    if parent.type_id == SECTION:
        sections = _get_children(parent.parent)
        i = sections.index(parent) + step
        if 0 <= i < len(sections) and sections[i].type_id == SECTION:
            return sections[i], len(_get_children(sections[i])) if step < 0 else 0
    return None


def move_menu_entry(entry, step):
    if (place := _get_new_menu_place(entry, step)) is None:
        return False
    parent, position = place
    label = entry.properties_dict["label"].value or ""
    with history_group(entry.project, _("Move {name}").format(name=label)):
        if entry.parent is not parent:
            entry.parent_id = parent.object_id
        parent.reorder_child(entry, position)
    return True


def _find_attribute(entry, name, create=False):
    for data in entry.data:
        if data.info.key == "attributes":
            for attribute in data.children:
                if attribute.get_arg("name") == name:
                    return data, attribute
    if not create:
        return None, None
    data = next((data for data in entry.data if data.info.key == "attributes"), None) or _add_data(entry, "attributes")
    attribute = _add_data(data, "attribute")
    attribute.set_arg("name", name)
    return data, attribute


def get_entry_shortcut(entry):
    _data, attribute = _find_attribute(entry, "accel")
    return (attribute.value if attribute else None) or ""


def set_entry_shortcut(entry, accelerator):
    """accelerator is the way GTK writes it, <Control>n"""
    if get_entry_shortcut(entry) == (accelerator or ""):
        return
    with history_group(entry.project, _("Change shortcut")):
        data, attribute = _find_attribute(entry, "accel", bool(accelerator))
        if accelerator:
            attribute.value = accelerator
        elif attribute:
            data.remove_data(attribute)
            if not data.children:
                entry.remove_data(data)


def parse_shortcut(text):
    """<Control><Shift>s for “Ctrl+Shift+S”"""
    if not text or "<" in text:
        return text
    *modifiers, key = [part.strip() for part in re.split(r"\+(?=.)", text.strip())]
    names = {"ctrl": "Control", "control": "Control", "shift": "Shift", "alt": "Alt", "super": "Super"}
    if any(name.lower() not in names for name in modifiers):
        return None
    if len(key) == 1:
        # GTK wants the name of the key, comma and not ,
        key = Gdk.keyval_name(Gdk.unicode_to_keyval(ord(key.lower()))) or key
    return "".join(f"<{names[name.lower()]}>" for name in modifiers) + key


def get_menu_actions(project, ui_id):
    """(name of the action, text of the entry) for everything the menus of a screen run"""
    rows = project.db.execute(
        """
        SELECT o.object_id FROM object AS o WHERE o.ui_id=? AND o.type_id='(item)' ORDER BY o.object_id;
        """,
        (ui_id,),
    ).fetchall()
    actions = {}
    for (object_id,) in rows:
        entry = project.get_object_by_id(ui_id, object_id)
        action = entry.properties_dict["action"].value
        if action and "." in action:
            actions.setdefault(action, entry.properties_dict["label"].value or "")
    return list(actions.items())


# Pictures


def get_picture_property(obj):
    for type_id, (property_id, _others) in PICTURE_TYPES.items():
        if obj.info.is_a(type_id):
            return obj.properties_dict.get(property_id, None)
    return None


def _get_ui_folder(obj):
    """GTK looks for the files from the folder of the screen"""
    return os.path.join(obj.project.dirname, os.path.dirname(obj.ui.filename or ""))


def _is_same_file(a, b):
    with open(a, "rb") as fd_a, open(b, "rb") as fd_b:
        return fd_a.read() == fd_b.read()


def take_picture_file(obj, path):
    """
    The name to use for a file. It is copied to the project if it is from somewhere else, the application would not find
    it on another computer.
    """
    path = os.path.realpath(path)
    if not obj.project.filename:
        return path

    folder = os.path.realpath(_get_ui_folder(obj))
    project_folder = os.path.realpath(obj.project.dirname)
    if os.path.commonpath([project_folder, path]) == project_folder:
        return os.path.relpath(path, folder)

    os.makedirs(os.path.join(folder, PICTURE_FOLDER), exist_ok=True)
    base, extension = os.path.splitext(os.path.basename(path))
    n = 1
    while True:
        name = os.path.join(PICTURE_FOLDER, f"{base}{n if n > 1 else ''}{extension}")
        target = os.path.join(folder, name)
        if not os.path.exists(target):
            shutil.copyfile(path, target)
            return name
        if _is_same_file(path, target):
            return name
        n += 1


def set_picture(obj, filename):
    """filename is from take_picture_file(), None to show nothing"""
    prop = get_picture_property(obj)
    others = next(others for type_id, (_name, others) in PICTURE_TYPES.items() if obj.info.is_a(type_id))
    if prop.value == filename:
        return
    with history_group(obj.project, _("Change picture")):
        if filename:
            for name in others:
                other = obj.properties_dict.get(name, None)
                if other and other.has_value() and not other.inline_object_id:
                    other.reset()
            prop.value = filename
        else:
            prop.reset()


def get_picture_files(project, ui_id):
    """The files the images of a screen show, the way they are written in it"""
    rows = project.db.execute(
        """
        SELECT DISTINCT value FROM object_property
        WHERE ui_id=? AND property_id='file' AND owner_id IN ('GtkImage', 'GtkPicture', 'GtkVideo') AND value IS NOT NULL
        ORDER BY value;
        """,
        (ui_id,),
    )
    return [row[0] for row in rows if "://" not in row[0]]


# Examples


def _set(obj, **values):
    for name, value in values.items():
        prop = obj.properties_dict.get(name.replace("_", "-"), None)
        if prop:
            prop.value = value
            if prop.info.translatable:
                prop.translatable = True


def _fill_rows(obj):
    project = obj.project
    row = next((t for t in ("AdwActionRow", "HdyActionRow") if t in project.type_info), None)
    for n in range(1, 4):
        title = _("Item {n}").format(n=n)
        if row:
            _set(project.add_object(obj.ui_id, row, None, obj.object_id), title=title, subtitle=_("More about it"))
            continue
        child = project.add_object(obj.ui_id, "GtkListBoxRow", None, obj.object_id)
        label = project.add_object(obj.ui_id, "GtkLabel", None, child.object_id)
        _set(label, label=title, xalign="0", margin_top="12", margin_bottom="12", margin_start="12", margin_end="12")


def _fill_tiles(obj):
    project = obj.project
    for n in range(1, 7):
        frame = project.add_object(obj.ui_id, "GtkFrame", None, obj.object_id)
        label = project.add_object(obj.ui_id, "GtkLabel", None, frame.object_id)
        _set(label, label=_("Item {n}").format(n=n), width_request="96", height_request="96")


def _add_example_model(obj, count):
    project = obj.project
    selection = project.add_object(obj.ui_id, "GtkSingleSelection", None, obj.object_id, inline_property="model")
    strings = project.add_object(obj.ui_id, "GtkStringList", None, selection.object_id, inline_property="model")
    _replace_items(strings, [_("Item {n}").format(n=n) for n in range(1, count + 1)])


def _add_factory(owner, margin, xalign):
    factory = owner.project.add_object(
        owner.ui_id, "GtkBuilderListItemFactory", None, owner.object_id, inline_property="factory"
    )
    factory.properties_dict["bytes"].value = FACTORY.format(margin=margin, xalign=xalign)


def _fill_view(obj):
    grid = obj.info.is_a("GtkGridView")
    _add_example_model(obj, 12 if grid else 8)
    _add_factory(obj, 24 if grid else 12, "0.5" if grid else "0")


def _fill_table(obj):
    _add_example_model(obj, 8)
    for n in range(1, 3):
        column = obj.project.add_object(obj.ui_id, "GtkColumnViewColumn", None, obj.object_id)
        _set(column, title=_("Column {n}").format(n=n), expand="True")
        _add_factory(column, 6, "0")


_FILLERS = {
    "GtkListBox": _fill_rows,
    "AdwPreferencesGroup": _fill_rows,
    "HdyPreferencesGroup": _fill_rows,
    "GtkFlowBox": _fill_tiles,
    "GtkListView": _fill_view,
    "GtkGridView": _fill_view,
    "GtkColumnView": _fill_table,
}


def _get_filler(obj):
    return next((_FILLERS[name] for name in [obj.type_id, *obj.info.hierarchy] if name in _FILLERS), None)


def can_fill(obj):
    """It is a list, and there is nothing in it"""
    if _get_filler(obj) is None or _get_children(obj):
        return False
    return _get_referred(obj, "model") is None


def fill_with_examples(obj):
    """Something to see while designing, they are ordinary elements to change or remove"""
    if not can_fill(obj):
        return False
    with history_group(obj.project, _("Fill with examples")):
        _get_filler(obj)(obj)
    obj.project.set_selection([obj])
    return True


def add_first_content(obj):
    """So that a new drop-down or menu is not empty"""
    if has_options(obj) and not get_options(obj):
        set_options(obj, [_("Option {n}").format(n=n) for n in range(1, 4)])
    elif obj.type_id in ["GtkMenuButton", "AdwSplitButton"] and get_menu(obj) is None:
        for label in [_("Settings"), _("About")]:
            add_menu_entry(obj, label)
