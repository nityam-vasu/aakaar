#
# AakaarCodeEditor - Edit the code of a whole file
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

from gi.repository import GLib, GObject, Gtk
from lxml import etree

from aakaar import AakaarCSS, AakaarGResource, AakaarUI, _
from aakaar.aakaar_blueprint import AakaarBlueprintError, aakaar_blueprint_compile, aakaar_blueprint_decompile
from aakaar.aakaar_css_colors import AakaarColorPicker
from aakaar.aakaar_project import AakaarCodeError

# Wait for a pause in typing to complain about the code
CHECK_DELAY = 600


@Gtk.Template(resource_path="/io/github/nityam_vasu/Aakaar/app/aakaar_code_editor.ui")
class AakaarCodeEditor(Gtk.Box):
    """
    Shows the code of an AakaarUI, AakaarCSS or AakaarGResource. What the user types is kept here until
    apply() makes it part of the project.
    """

    __gtype_name__ = "AakaarCodeEditor"

    # There is something to apply
    changed = GObject.Property(type=bool, default=False)

    view = Gtk.Template.Child()
    bar = Gtk.Template.Child()
    status = Gtk.Template.Child()

    def __init__(self, **kwargs):
        self.item = None
        # The project is being updated with the code
        self.applying = False
        self.__original = ""
        self.__loading = False
        self.__check_id = 0

        super().__init__(**kwargs)

        self.bind_property("changed", self.bar, "visible", GObject.BindingFlags.SYNC_CREATE)
        self.__error_tag = self.view.buffer.create_tag("code-error", underline="error")
        self.view.connect("notify::text", self.__on_text_notify)
        self.view.update_property([Gtk.AccessibleProperty.LABEL], [_("Code")])

        self.color_picker = AakaarColorPicker(self.view, self.__change_color)

        # The text takes Enter first, also with Ctrl
        keys = Gtk.ShortcutController(scope=Gtk.ShortcutScope.LOCAL, propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.add_shortcut(
            Gtk.Shortcut(
                trigger=Gtk.ShortcutTrigger.parse_string("<Primary>Return"),
                action=Gtk.CallbackAction.new(lambda w, args: self.apply() or True),
            )
        )
        self.add_controller(keys)

    @GObject.Property(type=str)
    def text(self):
        return self.view.text or ""

    @text.setter
    def _set_text(self, value):
        self.view.text = value

    # Project to code

    def __export(self, item):
        """Language and text for item"""
        if isinstance(item, AakaarUI):
            text = item.project.db.tostring(item.ui_id)

            if item.filename and item.filename.endswith(".blp"):
                try:
                    return "blueprint", aakaar_blueprint_decompile(text)
                except AakaarBlueprintError:
                    pass

            return "xml", text
        elif isinstance(item, AakaarCSS):
            return "css", item.css
        elif isinstance(item, AakaarGResource):
            return "xml", item.project.db.gresource_tostring(item.gresource_id)

        return "xml", None

    def show_item(self, item):
        """Show the current code of item, unless the user is changing it"""
        if self.changed and item is self.item:
            if (self.__export(item)[1] or "") != self.__original:
                self.__set_status(_("The design changed too. Apply replaces it with this code."))
            return

        same_item = item is self.item
        self.item = item
        self.__language, text = self.__export(item)
        text = text or ""

        self.view.set_editable(item is not None)
        self.view.lang = self.__language
        self.color_picker.squares.set_visible(self.__language == "css")
        self.__original = text

        if self.text != text:
            buffer = self.view.buffer
            position = buffer.props.cursor_position if same_item else 0

            # Undo of something shown before would be a change of the user
            self.__loading = True
            buffer.begin_irreversible_action()
            buffer.set_text(text)
            buffer.end_irreversible_action()
            self.__loading = False
            buffer.place_cursor(buffer.get_iter_at_offset(position))

        self.__reset()

    def __change_color(self, start, end, text):
        """Like typing it, it is applied with the rest"""
        buffer = self.view.buffer
        buffer.begin_user_action()
        buffer.delete(buffer.get_iter_at_offset(start), buffer.get_iter_at_offset(end))
        buffer.insert(buffer.get_iter_at_offset(start), text)
        buffer.end_user_action()

    def go_to(self, name):
        """Move to the element or template with this name"""
        for i, line in enumerate(self.text.splitlines()):
            if re.search(rf'''<(object|menu)\b.*\bid=["\']{re.escape(name)}["\']|<template\b.*\bclass=["\']{re.escape(name)}["\']''', line):
                buffer = self.view.buffer
                buffer.place_cursor(buffer.get_iter_at_line(i)[1])
                self.view.scroll_to_mark(buffer.get_insert(), 0.1, True, 0, 0.3)
                self.view.grab_focus()
                return True

        return False

    def __reset(self):
        if self.__check_id:
            GLib.source_remove(self.__check_id)
            self.__check_id = 0

        self.__clear_error()
        self.changed = False

    def discard(self):
        """Forget what the user typed"""
        self.__reset()
        self.show_item(self.item)

    # Code to project

    def __compile(self):
        if self.__language != "blueprint":
            return self.text

        try:
            return aakaar_blueprint_compile(self.text).decode()
        except Exception as e:
            raise AakaarCodeError(str(e))

    def apply(self):
        """Returns False if the code has errors, the project is not modified in that case"""
        if not self.changed or self.applying:
            return True

        item = self.item
        project = item.project

        self.applying = True
        try:
            if isinstance(item, AakaarUI):
                project.set_ui_code(item, self.__compile())
            elif isinstance(item, AakaarGResource):
                project.set_gresource_code(item, self.text)
            else:
                item.css = self.text
        except AakaarCodeError as e:
            self.__show_error(e)
            return False
        finally:
            self.applying = False

        self.discard()
        return True

    def __on_text_notify(self, view, pspec):
        if self.__loading:
            return

        self.__clear_error()
        self.changed = self.text != self.__original

        if self.__check_id:
            GLib.source_remove(self.__check_id)
        self.__check_id = GLib.timeout_add(CHECK_DELAY, self.__on_check_timeout) if self.changed else 0

    def __on_check_timeout(self):
        self.__check_id = 0

        if self.__language == "xml":
            try:
                etree.fromstring(self.text.encode())
            except etree.XMLSyntaxError as e:
                self.__show_error(AakaarCodeError(e.msg.rsplit(", line ", 1)[0], e.lineno), scroll=False)

        return GLib.SOURCE_REMOVE

    # Status

    def __set_status(self, text, error=False):
        self.status.set_label(text)
        if error:
            self.status.add_css_class("error")
        else:
            self.status.remove_css_class("error")

    def __clear_error(self):
        buffer = self.view.buffer
        buffer.remove_tag(self.__error_tag, *buffer.get_bounds())
        self.__set_status(_("Not part of the design yet"))

    def __show_error(self, error, scroll=True):
        self.__clear_error()
        self.__set_status(str(error), True)

        if not error.line:
            return

        buffer = self.view.buffer
        found, start = buffer.get_iter_at_line(error.line - 1)
        if not found:
            return

        end = start.copy()
        if not end.ends_line():
            end.forward_to_line_end()
        buffer.apply_tag(self.__error_tag, start, end)

        if scroll:
            buffer.place_cursor(start)
            self.view.scroll_to_mark(buffer.get_insert(), 0.1, False, 0, 0)
            self.view.grab_focus()

    @Gtk.Template.Callback("on_apply_button_clicked")
    def __on_apply_button_clicked(self, button):
        self.apply()

    @Gtk.Template.Callback("on_discard_button_clicked")
    def __on_discard_button_clicked(self, button):
        self.discard()


Gtk.WidgetClass.set_css_name(AakaarCodeEditor, "AakaarCodeEditor")
