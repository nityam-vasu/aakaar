#
# Errors in words anybody understands, with the details on request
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

import errno
import zipfile

from gi.repository import Adw, Gtk, Pango

from aakaar import _
from aakaar.aakaar_blueprint import AakaarBlueprintError


def get_error_text(error):
    """What went wrong and what to do about it, and the details if there is something else to know"""
    details = f"{type(error).__name__}: {error}"

    if isinstance(error, PermissionError):
        return _("You are not allowed to use that file. Try another folder."), details
    elif isinstance(error, FileNotFoundError):
        return _("The file or its folder is not there anymore."), details
    elif isinstance(error, IsADirectoryError):
        return _("That is a folder, choose a file."), details
    elif isinstance(error, OSError) and error.errno in [errno.ENOSPC, errno.EDQUOT]:
        return _("There is no space left on the disk."), details
    elif isinstance(error, OSError) and error.errno == errno.EROFS:
        return _("The disk can only be read. Try another folder."), details
    elif isinstance(error, UnicodeDecodeError):
        return _("The file is not text, it could be damaged or of another kind."), details
    elif isinstance(error, zipfile.BadZipFile):
        return _("The file is damaged, or it is not a zip file."), details
    elif isinstance(error, SyntaxError):
        # What the XML parser raises
        if line := getattr(error, "lineno", None):
            return _("There is a mistake in the code of the file, near line {line}.").format(line=line), details
        return _("There is a mistake in the code of the file."), details
    elif isinstance(error, AakaarBlueprintError):
        return _("There is a mistake in the code of the file."), details
    elif type(error) is Exception and str(error):
        # These are written for the user
        return str(error), None

    return _("Something unexpected happened. What you have open is still here."), details


def _get_plain_text(text):
    """Messages can have markup, or something that only looks like it"""
    try:
        return Pango.parse_markup(text, -1, "\0")[2]
    except Exception:
        return text


class AakaarErrorDialog(Adw.AlertDialog):
    __gtype_name__ = "AakaarErrorDialog"

    def __init__(self, heading, body=None, details=None, **kwargs):
        super().__init__(heading=_get_plain_text(heading), body=_get_plain_text(body or ""), **kwargs)

        self.add_response("close", _("Close"))
        self.set_default_response("close")
        self.details = _get_plain_text(details) if details else None
        self.expander = None

        if not self.details:
            return

        label = Gtk.Label(
            label=self.details,
            selectable=True,
            wrap=True,
            wrap_mode=Pango.WrapMode.WORD_CHAR,
            xalign=0,
            yalign=0,
            css_classes=["caption"],
        )
        scrolled = Gtk.ScrolledWindow(
            child=label, hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True, max_content_height=240
        )
        copy = Gtk.Button(label=_("Copy details"), halign=Gtk.Align.START)
        copy.connect("clicked", self.__on_copy_clicked)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_top=6)
        box.append(scrolled)
        box.append(copy)
        self.expander = Gtk.Expander(label=_("Show details"), child=box)
        self.set_extra_child(self.expander)

    def __on_copy_clicked(self, button):
        text = "\n".join(filter(None, [self.get_heading(), self.get_body(), self.details]))
        button.get_clipboard().set(text)
        button.set_label(_("Copied"))
