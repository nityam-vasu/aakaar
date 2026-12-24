# Aakaar Property Controls
#
# Copyright (C) 2021-2023  Juan Pablo Ugarte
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
# Authors:
#   Juan Pablo Ugarte <juanpablougarte@gmail.com>
#
# SPDX-License-Identifier: LGPL-2.1-only
#

import os
import math

from gi.repository import GLib, Gtk
from .aakaar_boolean_undefined import AakaarBooleanUndefined
from .aakaar_entry import AakaarEntry
from .aakaar_file_entry import AakaarFileEntry
from .aakaar_icon_name_entry import AakaarIconNameEntry
from .aakaar_pixbuf_entry import AakaarPixbufEntry
from .aakaar_spin_button import AakaarSpinButton
from .aakaar_color_entry import AakaarColorEntry
from .aakaar_enum_combo_box import AakaarEnumComboBox
from .aakaar_flags_entry import AakaarFlagsEntry
from .aakaar_object_chooser import AakaarObjectChooser
from .aakaar_object_list_editor import AakaarObjectListEditor
from .aakaar_switch import AakaarSwitch
from .aakaar_text_view import AakaarTextView
from .aakaar_suggestion_entry import AakaarSuggestionEntry
from .aakaar_translatable_popover import AakaarTranslatablePopover


def aakaar_create_editor(project, type_id, prop=None, data=None, parent=None):
    def get_min_max_for_type(type_id):
        if type_id == "gchar":
            return (GLib.MININT8, GLib.MAXINT8)
        elif type_id == "guchar":
            return (0, GLib.MAXUINT8)
        elif type_id == "gint":
            return (GLib.MININT, GLib.MAXINT)
        elif type_id == "guint":
            return (0, GLib.MAXUINT)
        elif type_id == "glong":
            return (GLib.MINLONG, GLib.MAXLONG)
        elif type_id == "gulong":
            return (0, GLib.MAXULONG)
        elif type_id == "gint64":
            return (GLib.MININT64, GLib.MAXINT64)
        elif type_id == "guint64":
            return (0, GLib.MAXUINT64)
        elif type_id == "gfloat":
            return (-GLib.MAXFLOAT, GLib.MAXFLOAT)
        elif type_id == "gdouble":
            return (-GLib.MAXDOUBLE, GLib.MAXDOUBLE)

    def get_dirname():
        if project.filename:
            return os.path.dirname(project.filename)
        else:
            return os.getcwd()

    def on_translatable_edit_clicked(widget, target):
        popover = AakaarTranslatablePopover()
        popover.set_parent(widget)
        popover.bind_properties(target)
        popover.popup()
        popover = None

    editor = None
    info = project.type_info.get(type_id, None)

    if prop:
        translatable = prop.info.translatable
    elif data:
        translatable = data.info.translatable
    else:
        translatable = False

    if type_id == "gboolean":
        editor = AakaarSwitch()
    if type_id == "gunichar":
        editor = AakaarEntry(hexpand=True, max_length=1, placeholder_text=f"<{type_id}>")
    elif (
        type_id == "gchar"
        or type_id == "guchar"
        or type_id == "gint"
        or type_id == "guint"
        or type_id == "glong"
        or type_id == "gulong"
        or type_id == "gint64"
        or type_id == "guint64"
        or type_id == "gfloat"
        or type_id == "gdouble"
    ):
        digits = 0
        step_increment = 1
        minimum, maximum = get_min_max_for_type(type_id)

        pinfo = prop.info if prop else None

        # FIXME: is there a better way to handle inf -inf values other
        # than casting to str?
        if pinfo and pinfo.minimum is not None:
            value = float(minimum)
            minimum = value if value != -math.inf else -GLib.MAXDOUBLE
        if pinfo and pinfo.maximum is not None:
            value = float(maximum)
            maximum = value if value != math.inf else GLib.MAXDOUBLE

        if type_id == "gfloat" or type_id == "gdouble":
            digits = 4
            step_increment = 0.1

        adjustment = Gtk.Adjustment(lower=minimum, upper=maximum, step_increment=step_increment, page_increment=10)

        editor = AakaarSpinButton(digits=digits, adjustment=adjustment)
    elif type_id == "GBytes":
        editor = AakaarTextView(hexpand=True)
    elif type_id in ["GStrv", "AakaarText"]:
        editor = AakaarTextView(hexpand=True, translatable=translatable)
        editor.connect("edit-translatable", on_translatable_edit_clicked, prop or data)
    elif type_id == "GdkRGBA":
        editor = AakaarColorEntry()
    elif type_id == "GdkColor":
        editor = AakaarColorEntry(use_color=True)
    elif type_id == "GdkPixbuf":
        editor = AakaarPixbufEntry(hexpand=True, dirname=get_dirname())
    elif type_id == "GFile":
        editor = AakaarFileEntry(hexpand=True, dirname=get_dirname())
    elif type_id == "AakaarIconName":
        editor = AakaarIconNameEntry(hexpand=True, placeholder_text="<Icon Name>")
    elif type_id in ["GtkShortcutTrigger", "GtkShortcutAction"]:
        editor = AakaarEntry(hexpand=True, placeholder_text=f"<{type_id}>")
    elif type_id == "AakaarBooleanUndefined":
        editor = AakaarBooleanUndefined()
    elif type_id == "AakaarAccessibleList":
        editor = AakaarObjectListEditor(
            parent=prop.object if prop else parent,
            type_id="GtkAccessible",
        )
    elif type_id == "gtype":
        editor = AakaarSuggestionEntry()
        editor.set_suggestions(project._get_types())
    elif info:
        if info.is_object or info.parent_id == "interface" or type_id == "GtkExpression":
            if prop is None:
                editor = AakaarObjectChooser(
                    parent=parent,
                    type_id=type_id,
                )
            else:
                editor = AakaarObjectChooser(
                    parent=prop.object,
                    is_inline=project.target_tk == "gtk-4.0" and not prop.info.disable_inline_object,
                    inline_object_id=prop.inline_object_id,
                    inline_property_id=prop.property_id,
                    type_id=type_id,
                )
        elif info.parent_id == "enum":
            editor = AakaarEnumComboBox(info=info)
        elif info.parent_id == "flags":
            editor = AakaarFlagsEntry(info=info)

    if editor is None:
        editor = AakaarEntry(hexpand=True, placeholder_text=f"<{type_id}>", translatable=translatable)
        editor.connect("edit-translatable", on_translatable_edit_clicked, prop or data)

    editor.show()

    return editor
