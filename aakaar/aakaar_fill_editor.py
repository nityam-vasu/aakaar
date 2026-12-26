#
# Aakaar - Edit the options, menu entries, pictures and rows elements show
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

import os

from gi.repository import Gio, GLib, GObject, Gtk

from .aakaar_fill import (
    AakaarMenuLine, add_menu_entry, add_menu_line, can_fill, can_have_menu, can_move_menu_entry, fill_with_examples,
    get_entry_shortcut, get_menu, get_menu_entries, get_options, get_picture_property, has_options, move_menu_entry,
    parse_shortcut, remove_menu_entry, remove_menu_line, set_entry_label, set_entry_shortcut, set_options, set_picture,
    take_picture_file,
)
from .aakaar_form import create_hint, name_controls
from .control.aakaar_entry import AakaarEntry
from .control.aakaar_icon_name_entry import AakaarIconNameEntry
from aakaar import _

# Typing a word is one step to undo, not one for each letter
TYPING_TIME = 600


def _bind(prop, widget):
    flags = GObject.BindingFlags.SYNC_CREATE | GObject.BindingFlags.BIDIRECTIONAL
    return GObject.Object.bind_property(prop, "value", widget, "aakaar-value", flags)


class _Editor(Gtk.Box):
    """Shows something of the element, also after an undo or when an agent changes it"""

    def __init__(self, obj):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.object = obj
        self.__handler = obj.project.connect("changed", lambda project: self.refresh())

    def refresh(self):
        pass

    def close(self):
        if self.__handler:
            self.object.project.disconnect(self.__handler)
            self.__handler = None

    def _is_there(self):
        obj = self.object
        return obj.project.get_object_by_id(obj.ui_id, obj.object_id) is obj


class AakaarOptionsEditor(_Editor):
    """One option in each line, so that a whole list can be pasted"""

    title = _("Options")

    def __init__(self, obj):
        super().__init__(obj)
        self.__timeout = 0
        self.__is_changing = False
        self.view = Gtk.TextView(
            top_margin=6, bottom_margin=6, left_margin=6, right_margin=6, accepts_tab=False, wrap_mode=Gtk.WrapMode.WORD_CHAR
        )
        self.append(Gtk.ScrolledWindow(
            child=self.view, css_classes=["card"], hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True,
            min_content_height=78, max_content_height=220,
        ))
        self.append(create_hint(_("One in each line")))
        name_controls(self.view, self.title)
        self.refresh()
        self.view.props.buffer.connect("changed", self.__on_typed)
        focus = Gtk.EventControllerFocus()
        focus.connect("leave", lambda controller: self.apply())
        self.view.add_controller(focus)

    def __get_texts(self):
        text = self.view.props.buffer.props.text
        return [line.strip() for line in text.splitlines() if line.strip()]

    def refresh(self):
        if self.__timeout or not self._is_there():
            return
        options = get_options(self.object)
        if options != self.__get_texts():
            self.__is_changing = True
            self.view.props.buffer.props.text = "\n".join(options)
            self.__is_changing = False

    def __on_typed(self, buffer):
        if self.__is_changing:
            return
        if self.__timeout:
            GLib.source_remove(self.__timeout)
        self.__timeout = GLib.timeout_add(TYPING_TIME, self.__on_timeout)

    def __on_timeout(self):
        self.__timeout = 0
        self.apply()
        return GLib.SOURCE_REMOVE

    def apply(self):
        if self.__timeout:
            GLib.source_remove(self.__timeout)
            self.__timeout = 0
        if self._is_there():
            set_options(self.object, self.__get_texts())

    def close(self):
        if self.__timeout:
            self.apply()
        super().close()


class AakaarPictureEditor(_Editor):
    """The file an image, photo or video shows"""

    def __init__(self, obj):
        super().__init__(obj)
        self.is_video = obj.info.is_a("GtkVideo")
        self.title = _("Video") if self.is_video else _("Picture")

        row = Gtk.Box(spacing=6)
        content = Gtk.Box(spacing=6)
        content.append(Gtk.Image(icon_name="document-open-symbolic"))
        self.label = Gtk.Label(ellipsize="middle", xalign=0, hexpand=True)
        content.append(self.label)
        self.button = Gtk.Button(child=content, hexpand=True)
        self.button.connect("clicked", lambda button: self.choose())
        self.clear_button = Gtk.Button(icon_name="edit-clear-symbolic", tooltip_text=_("Show no file"), css_classes=["flat"])
        self.clear_button.update_property([Gtk.AccessibleProperty.LABEL], [_("Show no file")])
        self.clear_button.connect("clicked", lambda button: set_picture(self.object, None))
        row.append(self.button)
        row.append(self.clear_button)
        self.append(row)

        self.description = obj.properties_dict.get("alternative-text", None)
        self.entry = None
        if self.description:
            self.entry = AakaarEntry(placeholder_text=_("What is on it, for people who can not see it"))
            name_controls(self.entry, _("What is on it"))
            self.__binding = _bind(self.description, self.entry)
            self.append(self.entry)
        self.refresh()

    def close(self):
        if self.description:
            self.__binding.unbind()
        super().close()

    def refresh(self):
        if not self._is_there():
            return
        value = get_picture_property(self.object).value
        self.label.set_label(os.path.basename(value) if value else _("Choose a file…"))
        self.button.set_tooltip_text(value)
        self.clear_button.set_visible(bool(value))

    def choose(self):
        images = Gtk.FileFilter(name=self.title)
        for kind in ["video/*"] if self.is_video else ["image/*"]:
            images.add_mime_type(kind)
        dialog = Gtk.FileDialog(modal=True, title=_("Choose a file"), default_filter=images)
        dialog.set_initial_folder(Gio.File.new_for_path(self.object.project.dirname))
        dialog.open(self.get_root(), None, self.__on_chosen)

    def __on_chosen(self, dialog, result):
        try:
            path = dialog.open_finish(result).get_path()
        except GLib.Error:
            return
        if path:
            self.take(path)

    def take(self, path):
        set_picture(self.object, take_picture_file(self.object, path))


class AakaarMenuEditor(_Editor):
    """Every entry with its name, the rest is one click further"""

    title = _("Menu")

    def __init__(self, obj):
        super().__init__(obj)
        # A submenu has its entries in the same place as the menu
        self.__is_submenu = obj.type_id == "(submenu)"
        self.__shown = None
        self.__open = set()
        self.list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        self.append(self.list)

        buttons = Gtk.Box(spacing=6)
        for label, callback in [
            (_("Add entry"), self.add_entry),
            (_("Line"), lambda: add_menu_line(self.object)),
            (_("Submenu"), lambda: self.add_entry(True)),
        ]:
            button = Gtk.Button(label=label, css_classes=["compact"])
            button.connect("clicked", lambda button, callback: callback(), callback)
            buttons.append(button)
        self.append(buttons)
        self.refresh()

    def add_entry(self, is_submenu=False):
        entry = add_menu_entry(self.object, _("More") if is_submenu else _("Entry"), is_submenu)
        self.refresh()
        for row in self.get_rows():
            if row.entry is entry:
                row.label.grab_focus()
        return entry

    def get_rows(self):
        rows, child = [], self.list.get_first_child()
        while child:
            if hasattr(child, "entry"):
                rows.append(child)
            child = child.get_next_sibling()
        return rows

    def __get_state(self):
        menu = self.object if self.__is_submenu else get_menu(self.object)
        return [
            ("line", entry.section) if isinstance(entry, AakaarMenuLine) else ("entry", entry)
            for entry in get_menu_entries(menu)
        ]

    def refresh(self):
        if not self._is_there():
            return
        state = self.__get_state()
        if state == self.__shown:
            for row in self.get_rows():
                row.refresh()
            return

        self.__shown = state
        self.__close_rows()
        for kind, item in state:
            if kind == "line":
                self.list.append(self.__create_line(item))
            else:
                self.list.append(_MenuRow(self, item, item in self.__open))

    def __create_line(self, section):
        box = Gtk.Box(spacing=6)
        box.append(Gtk.Separator(hexpand=True, valign=Gtk.Align.CENTER))
        button = Gtk.Button(icon_name="user-trash-symbolic", tooltip_text=_("Remove the line"), css_classes=["flat"])
        button.update_property([Gtk.AccessibleProperty.LABEL], [_("Remove the line")])
        button.connect("clicked", lambda button: remove_menu_line(AakaarMenuLine(section)))
        box.append(button)
        return box

    def set_open(self, entry, is_open):
        self.__open.add(entry) if is_open else self.__open.discard(entry)

    def __close_rows(self):
        for row in self.get_rows():
            row.close()
        while child := self.list.get_first_child():
            self.list.remove(child)

    def close(self):
        self.__close_rows()
        super().close()


class _MenuRow(Gtk.Box):
    def __init__(self, editor, entry, is_open):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.editor = editor
        self.entry = entry
        self.is_submenu = entry.type_id == "(submenu)"
        self.__bindings = []
        self.__is_changing = False

        row = Gtk.Box(spacing=3)
        self.label = Gtk.Entry(hexpand=True, width_chars=8)
        name_controls(self.label, _("Name of the submenu") if self.is_submenu else _("Name of the entry"))
        self.label.connect("changed", self.__on_label_changed)
        if self.is_submenu:
            self.label.set_icon_from_icon_name(Gtk.EntryIconPosition.SECONDARY, "go-next-symbolic")
        row.append(self.label)
        self.details_button = Gtk.ToggleButton(
            icon_name="view-more-symbolic", tooltip_text=_("What it does"), css_classes=["flat"], active=is_open
        )
        self.details_button.update_property([Gtk.AccessibleProperty.LABEL], [_("What it does")])
        row.append(self.details_button)
        self.append(row)

        details = self.__create_details()
        revealer = Gtk.Revealer(child=details, reveal_child=is_open)
        self.details_button.bind_property("active", revealer, "reveal-child")
        self.details_button.connect("toggled", lambda button: editor.set_open(entry, button.props.active))
        self.append(revealer)
        self.refresh()

    def __create_details(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_start=12, margin_bottom=6)
        self.menu_editor = self.shortcut = None

        if self.is_submenu:
            self.menu_editor = AakaarMenuEditor(self.entry)
            box.append(self.menu_editor)
        else:
            grid = Gtk.Grid(row_spacing=4, column_spacing=6)
            self.action = AakaarEntry(hexpand=True, placeholder_text="app.about", width_chars=8)
            self.__bind("action", self.action)
            self.shortcut = Gtk.Entry(hexpand=True, placeholder_text=_("Ctrl+S"), width_chars=8)
            self.shortcut.connect("activate", lambda entry: self.__take_shortcut())
            focus = Gtk.EventControllerFocus()
            focus.connect("leave", lambda controller: self.__take_shortcut())
            self.shortcut.add_controller(focus)
            self.icon = AakaarIconNameEntry(hexpand=True, placeholder_text="", width_chars=8)
            self.__bind("icon", self.icon)
            for i, (title, widget, hint) in enumerate([
                (_("Runs"), self.action, _("The name of the action in your code")),
                (_("Shortcut"), self.shortcut, None),
                (_("Icon"), self.icon, _("Not every desktop shows icons in menus")),
            ]):
                name_controls(widget, title)
                widget.set_tooltip_text(hint)
                grid.attach(Gtk.Label(label=title, xalign=0), 0, i, 1, 1)
                grid.attach(widget, 1, i, 1, 1)
            box.append(grid)

        buttons = Gtk.Box(spacing=3)
        self.up_button = self.__add_button(buttons, "go-up-symbolic", _("Move up"), lambda: move_menu_entry(self.entry, -1))
        self.down_button = self.__add_button(
            buttons, "go-down-symbolic", _("Move down"), lambda: move_menu_entry(self.entry, 1)
        )
        self.remove_button = self.__add_button(
            buttons, "user-trash-symbolic", _("Remove entry"), lambda: remove_menu_entry(self.entry)
        )
        box.append(buttons)
        return box

    def __add_button(self, box, icon, tooltip, callback):
        button = Gtk.Button(icon_name=icon, tooltip_text=tooltip, css_classes=["flat"])
        button.update_property([Gtk.AccessibleProperty.LABEL], [tooltip])
        button.connect("clicked", lambda button: callback())
        box.append(button)
        return button

    def __bind(self, property_id, widget):
        self.__bindings.append(_bind(self.entry.properties_dict[property_id], widget))

    def __on_label_changed(self, entry):
        if not self.__is_changing:
            set_entry_label(self.entry, entry.props.text)

    def __take_shortcut(self):
        accelerator = parse_shortcut(self.shortcut.props.text.strip())
        valid = not accelerator or Gtk.accelerator_parse(accelerator)[0]
        if accelerator is not None and valid:
            set_entry_shortcut(self.entry, accelerator)
        self.refresh()

    def refresh(self):
        text = self.entry.properties_dict["label"].value or ""
        if text != self.label.props.text:
            self.__is_changing = True
            self.label.props.text = text
            self.__is_changing = False
        self.up_button.set_sensitive(can_move_menu_entry(self.entry, -1))
        self.down_button.set_sensitive(can_move_menu_entry(self.entry, 1))
        if self.shortcut and not self.shortcut.has_focus():
            valid, key, modifiers = Gtk.accelerator_parse(get_entry_shortcut(self.entry))
            self.shortcut.props.text = Gtk.accelerator_get_label(key, modifiers) if valid and key else ""

    def close(self):
        for binding in self.__bindings:
            binding.unbind()
        self.__bindings = []
        if self.menu_editor:
            self.menu_editor.close()


class AakaarExamplesEditor(_Editor):
    """A list with nothing in it can not be judged"""

    title = _("Rows")

    def __init__(self, obj):
        super().__init__(obj)
        self.button = Gtk.Button(label=_("Fill with examples"), halign=Gtk.Align.START)
        self.button.connect("clicked", lambda button: fill_with_examples(self.object))
        self.append(self.button)
        self.append(create_hint(_("Something to see while you design. Change or remove them when you like")))
        self.refresh()

    def refresh(self):
        if self._is_there():
            self.set_visible(can_fill(self.object))


def create_fill_editor(obj):
    """The editor for what obj shows, None if it has nothing of the kind"""
    if has_options(obj):
        return AakaarOptionsEditor(obj)
    if can_have_menu(obj):
        return AakaarMenuEditor(obj)
    if get_picture_property(obj):
        return AakaarPictureEditor(obj)
    if can_fill(obj):
        return AakaarExamplesEditor(obj)
    return None
