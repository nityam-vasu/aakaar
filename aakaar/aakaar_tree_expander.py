#
# AakaarTreeExpander
#
# Copyright (C) 2024  Juan Pablo Ugarte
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

from gi.repository import GLib, GObject, Gdk, Graphene, Gtk

from .aakaar_ui import AakaarUI
from .aakaar_object import AakaarObject
from .aakaar_css import AakaarCSS
from .aakaar_notes import get_notes_of
from .aakaar_path import AakaarPath
from .aakaar_placement import move_elements
from .aakaar_plain_names import get_object_name, get_object_text, has_plain_name
from aakaar import _


class AakaarTreeExpander(Gtk.TreeExpander):
    __gtype_name__ = "AakaarTreeExpander"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.__project = None
        self.__drop_before = None
        # Button instead of GtkButton
        self.plain_names = False

        self.label = Gtk.Inscription(
            hexpand=True, valign=Gtk.Align.CENTER, text_overflow=Gtk.InscriptionOverflow.ELLIPSIZE_END
        )
        # The keyboard has the context menu and the search for it
        self.eye = Gtk.Button(
            icon_name="view-reveal-symbolic", css_classes=["flat", "layer-eye"], valign=Gtk.Align.CENTER, visible=False,
            focusable=False
        )
        self.eye.connect("clicked", self.__on_eye_clicked)
        self.note = Gtk.Image(icon_name="document-edit-symbolic", css_classes=["layer-note"], visible=False)
        box = Gtk.Box()
        box.append(self.label)
        box.append(self.note)
        box.append(self.eye)
        self.set_child(box)
        self.__hidden_handler = None
        self.__notes_handler = None

        self.__parent = None
        self.__drag_source = None
        self.__drop_target = None

    def update_bind(self):
        item = self.props.item

        self.__parent = self.props.parent
        # Drag source
        self.__drag_source = Gtk.DragSource()
        self.__drag_source.connect("prepare", self.__on_drag_prepare)
        self.__drag_source.connect("drag-begin", self.__on_drag_begin)
        self.__parent.add_controller(self.__drag_source)

        # Drop target
        self.__drop_target = Gtk.DropTarget.new(type=GObject.TYPE_NONE, actions=Gdk.DragAction.COPY)
        self.__drop_target.set_gtypes([AakaarObject, AakaarUI])
        self.__drop_target.connect("accept", self.__on_drop_accept)
        self.__drop_target.connect("motion", self.__on_drop_motion)
        self.__drop_target.connect("drop", self.__on_drop_drop)
        self.__parent.add_controller(self.__drop_target)

        # Handle label
        self.__update_label(item)
        item.connect("notify::display-name", self.__on_item_display_name_notify)
        self.__property_handler = None
        if self.plain_names and isinstance(item, AakaarObject):
            self.__property_handler = item.connect("property-changed", lambda *args: self.__update_label(item))

        self.__project = item.project
        if self.plain_names and isinstance(item, AakaarObject) and item.info.is_a("GtkWidget"):
            self.eye.set_visible(True)
            self.__hidden_handler = self.__project.connect("hidden-changed", lambda project: self.__update_eye())
            self.__update_eye()
        if self.plain_names and isinstance(item, AakaarObject):
            self.__notes_handler = self.__project.connect("notes-changed", lambda project: self.__update_note())
            self.__update_note()

        if isinstance(item, AakaarCSS):
            self.props.hide_expander = True
            return
        elif isinstance(item, AakaarPath):
            self.props.hide_expander = False
            self.add_css_class("aakaar-path" if item.path else "aakaar-unsaved-path")
            return

        self.props.hide_expander = item.props.n_items == 0
        item.connect("notify::n-items", self.__on_item_n_items_notify)

    def clear_bind(self):
        item = self.props.item

        if self.__parent:
            self.__parent.remove_controller(self.__drag_source)
            self.__parent.remove_controller(self.__drop_target)
            self.__parent = None
            self.__drag_source = None
            self.__drop_target = None

        self.eye.set_visible(False)
        self.remove_css_class("hidden-layer")
        if self.__hidden_handler:
            self.__project.disconnect(self.__hidden_handler)
            self.__hidden_handler = None
        self.note.set_visible(False)
        if self.__notes_handler:
            self.__project.disconnect(self.__notes_handler)
            self.__notes_handler = None

        self.remove_css_class("aakaar-path")
        self.remove_css_class("aakaar-unsaved-path")

        item.disconnect_by_func(self.__on_item_display_name_notify)
        if self.__property_handler:
            item.disconnect(self.__property_handler)
            self.__property_handler = None

        if isinstance(item, AakaarCSS) or isinstance(item, AakaarPath):
            return

        item.disconnect_by_func(self.__on_item_n_items_notify)

    def __update_eye(self):
        hidden = self.__project.is_hidden(self.props.item)
        self.eye.set_icon_name("view-conceal-symbolic" if hidden else "view-reveal-symbolic")
        text = _("Show it on the canvas again") if hidden else _("Hide it on the canvas. It stays in the design")
        self.eye.set_tooltip_text(text)
        if hidden:
            self.add_css_class("hidden-layer")
        else:
            self.remove_css_class("hidden-layer")

    def __update_note(self):
        texts = [note.text for note in get_notes_of(self.props.item)]
        self.note.set_visible(bool(texts))
        self.note.set_tooltip_text("\n".join(texts))

    def __on_eye_clicked(self, button):
        item = self.props.item
        self.__project.set_hidden([item], not self.__project.is_hidden(item))

    def __on_item_n_items_notify(self, item, pspec):
        self.props.hide_expander = item.props.n_items == 0

    def __on_item_display_name_notify(self, item, pspec):
        self.__update_label(item)

    def __update_label(self, item):
        if self.plain_names and isinstance(item, AakaarObject) and has_plain_name(item):
            text = GLib.markup_escape_text(get_object_text(item))
            self.label.set_markup(f"{GLib.markup_escape_text(get_object_name(item))} <i>{text}</i>")
            return

        self.label.set_markup(item.props.display_name or "")

    # Drop target callbacks
    def __get_drop_before(self, widget, x, y):
        h = widget.get_height()

        if y < h/4:
            return True

        if y > h * 0.8:
            return False

        return None

    def __on_object_drop_accept(self, drop, item):
        origin_item = drop.get_drag()._item

        if origin_item == item:
            return None

        if not isinstance(item, AakaarObject):
            return None

        # Ignore if its the same parent
        if origin_item.parent_id == item.object_id:
            return None

        return origin_item

    def __on_drop_accept(self, target, drop):
        item = self.props.item
        origin_item = drop.get_drag()._item

        if isinstance(item, AakaarObject):
            origin_item = self.__on_object_drop_accept(drop, item)

            self.__drop_before = None

            if origin_item is None or item.parent is None:
                return False

            return self.__project._check_can_add(origin_item.type_id, item.parent.type_id)
        elif isinstance(item, AakaarUI):
            if origin_item == item:
                return False

            # Ignore if its the same UI and item is already a toplevel
            if origin_item.ui_id == item.ui_id and origin_item.parent_id is None:
                return False

            return True

    def __on_drop_motion(self, target, x, y):
        item = self.props.item

        if isinstance(item, AakaarObject):
            row_widget = target.get_widget()

            drop_before = self.__get_drop_before(row_widget, x, y)

            if self.__drop_before == drop_before:
                return Gdk.DragAction.COPY

            row_widget.remove_css_class("drop-before")
            row_widget.remove_css_class("drop-after")

            self.__drop_before = drop_before

            if drop_before is not None:
                row_widget.add_css_class("drop-before" if drop_before else "drop-after")

        return Gdk.DragAction.COPY

    def __on_drop_drop(self, target, origin_item, x, y):
        row_widget = target.get_widget()
        item = self.props.item

        if isinstance(item, AakaarObject):
            drop_before = self.__get_drop_before(row_widget, x, y)

            # The others which are selected come with it
            selection = self.__project.get_selection()
            if len(selection) > 1 and origin_item in selection:
                side = "into" if drop_before is None else "before" if drop_before else "after"
                move_elements(self.__project, selection, item, side)
                return

            if drop_before is None:
                # TODO: handle dragging from one UI to another
                if origin_item.ui_id != item.ui_id:
                    return

                if origin_item.parent_id != item.object_id:
                    self.__project.history_push(
                        _("Move {name} to {target}").format(name=origin_item.display_name, target=item.display_name)
                    )
                    origin_item.parent_id = item.object_id
                    self.__project.history_pop()

                return

            if origin_item.parent_id != item.parent_id:
                if drop_before:
                    msg = _("Move {name} before {target}").format(name=origin_item.display_name, target=item.display_name)
                else:
                    msg = _("Move {name} after {target}").format(name=origin_item.display_name, target=item.display_name)

                self.__project.history_push(msg)

                origin_item.parent_id = item.parent_id
            else:
                msg = None

            parent = item.parent

            origin_position = origin_item.position
            target_position = item.position

            if origin_position > target_position:
                if drop_before:
                    position = item.position
                else:
                    position = item.position + 1
            else:
                if drop_before:
                    position = item.position - 1
                else:
                    position = item.position

            parent.reorder_child(origin_item, position)

            if msg:
                self.__project.history_pop()

            self.__project.set_selection([origin_item])
        elif isinstance(item, AakaarUI):
            if origin_item.ui_id == item.ui_id:
                self.__project.history_push(_("Move {name} as toplevel").format(name=origin_item.display_name))
                origin_item.parent_id = 0
                self.__project.history_pop()
            else:
                # TODO: Use copy/paste to move across UI files
                pass

    # Drag Source callbacks
    def __on_drag_prepare(self, drag_source, x, y):
        item = self.props.item

        # Only AakaarObject start a drag
        if not isinstance(item, AakaarObject):
            return None

        self.__drag_point = Graphene.Point()
        self.__drag_point.x = x
        self.__drag_point.y = y
        return Gdk.ContentProvider.new_for_value(self.props.item)

    def __on_drag_begin(self, drag_source, drag):
        drag._item = self.props.item
        valid, p = self.__parent.compute_point(self.label, self.__drag_point)
        if valid:
            drag_source.set_icon(Gtk.WidgetPaintable.new(self.label), p.x, p.y)
