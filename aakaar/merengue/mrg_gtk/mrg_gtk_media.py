#
# MrgGtkImage, MrgGtkPicture, MrgGtkVideo - Make empty media widgets visible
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

from gi.repository import GObject, Gtk

from .mrg_gtk_widget import MrgGtkWidget


class _EmptyMedia:
    """
    Show a "no image" icon while there is nothing to display. Only a style class
    is changed, so none of this can end up in the exported file.
    """

    SOURCE_PROPERTIES = ()

    def object_changed(self, old, new):
        super().object_changed(old, new)

        # GTK 3 disconnects everything of what it destroys
        for handler in getattr(self, "_media_handlers", []):
            if old is not None and old.handler_is_connected(handler):
                old.disconnect(handler)
        self._media_handlers = []

        if new is not None:
            for name in self.SOURCE_PROPERTIES:
                self._media_handlers.append(new.connect(f"notify::{name}", self._update_empty))
            self._update_empty()

    def _update_empty(self, *args):
        context = self.object.get_style_context()

        if self.is_empty():
            context.add_class("merengue_empty_media")
        else:
            context.remove_class("merengue_empty_media")


class MrgGtkImage(_EmptyMedia, MrgGtkWidget):
    object = GObject.Property(type=Gtk.Image, flags=GObject.ParamFlags.READWRITE)

    SOURCE_PROPERTIES = ("storage-type",)

    def is_empty(self):
        return self.object.get_storage_type() == Gtk.ImageType.EMPTY


if Gtk.MAJOR_VERSION == 4:

    class MrgGtkPicture(_EmptyMedia, MrgGtkWidget):
        object = GObject.Property(type=Gtk.Picture, flags=GObject.ParamFlags.READWRITE)

        SOURCE_PROPERTIES = ("paintable",)

        def is_empty(self):
            return self.object.get_paintable() is None

    class MrgGtkVideo(_EmptyMedia, MrgGtkWidget):
        object = GObject.Property(type=Gtk.Video, flags=GObject.ParamFlags.READWRITE)

        SOURCE_PROPERTIES = ("file", "media-stream")

        def is_empty(self):
            return self.object.get_file() is None and self.object.get_media_stream() is None
