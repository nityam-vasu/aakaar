# MrgSelection Selection handling
#
# Copyright (C) 2021  Juan Pablo Ugarte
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

from gi.repository import Gdk, GObject, Gtk

from merengue import utils, MrgPlaceholder
from .mrg_editing import MrgEditing

# What the elements of the editor are when they are dragged, before their type
ELEMENT_PREFIX = "aakaar-element:"


class FindInContainerData:
    def __init__(self, toplevel, x, y):
        self.toplevel = toplevel
        self.x = x
        self.y = y
        self.child = None
        self.level = None


class MrgSelection(GObject.GObject):
    app = GObject.Property(type=GObject.GObject, flags=GObject.ParamFlags.READWRITE)

    def __init__(self, **kwargs):
        self.__selecting = False
        self._container = None
        self.gesture = None
        self.menu_gesture = None
        self.editing = None
        # What was selected already when it was pressed
        self.__again = None

        super().__init__(**kwargs)

    @GObject.property(type=Gtk.Widget)
    def container(self):
        return self._container

    @container.setter
    def _set_container(self, obj):
        self._container = obj
        if self.editing:
            self.editing.close()
            self.editing = None

        if self._container:
            self.gesture = utils.gesture_click_new(self._container, propagation_phase=Gtk.PropagationPhase.CAPTURE)
            self.gesture.connect("pressed", self.__on_gesture_button_pressed)
            self.gesture.connect("released", self.__on_gesture_button_released)
            self.menu_gesture = utils.gesture_click_new(
                self._container, propagation_phase=Gtk.PropagationPhase.CAPTURE, button=3
            )
            self.menu_gesture.connect("pressed", self.__on_menu_button_pressed)
            self.editing = MrgEditing(self, self._container)
            self.__add_drop_target()
        elif self.gesture:
            self.gesture.disconnect_by_func(self.__on_gesture_button_pressed)
            self.gesture.disconnect_by_func(self.__on_gesture_button_released)
            self.gesture = None

    def __add_drop_target(self):
        if Gtk.MAJOR_VERSION == 4:
            target = Gtk.DropTarget.new(GObject.TYPE_STRING, Gdk.DragAction.COPY)
            target.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
            target.connect("drop", lambda target, value, x, y: self.__drop(value, x, y))
            self._container.add_controller(target)
        else:
            self._container.drag_dest_set(Gtk.DestDefaults.ALL, [], Gdk.DragAction.COPY)
            self._container.drag_dest_add_text_targets()
            self._container.connect("drag-data-received", self.__on_drag_data_received)

    def __on_drag_data_received(self, widget, context, x, y, data, info, time):
        self.__drop(data.get_text(), x, y)

    def __drop(self, text, x, y):
        """Tell the editor what is under the pointer, it knows where things can go"""
        if self.app.links.running or not text or not text.startswith(ELEMENT_PREFIX):
            return False

        child = self.get_child_at_position(self._container, x, y)
        args = {"element": text[len(ELEMENT_PREFIX):], "ui_id": self.app.ui_id}
        if isinstance(child, MrgPlaceholder) and child.controller:
            args.update(object_id=child.controller.object_id, place=child.controller.get_place(child))
        else:
            controller = self.app.get_controller_from_object(child) if child else None
            if controller is None:
                return False
            args.update(object_id=controller.object_id)

        self.app.write_command("element_dropped", args=args)
        return True

    def __is_adding(self, gesture):
        """With Ctrl or Shift the others stay selected"""
        if Gtk.MAJOR_VERSION == 4:
            state = gesture.get_current_event_state()
        else:
            _known, state = Gtk.get_current_event_state()
        return bool(state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK))

    def __on_menu_button_pressed(self, gesture, n_press, x, y):
        """The menu is about what is under the pointer"""
        if self.app.links.running:
            return
        controller = self.app.get_controller_from_object(self.get_child_at_position(self._container, x, y))
        if controller and controller.object and not controller.selected:
            object_id = utils.object_get_id(controller.object)
            self.app.write_command("selection_changed", args={"selection": [object_id], "only": True})

    def __on_gesture_button_pressed(self, gesture, n_press, x, y):
        self.__again = None
        # Everything works like in the real application
        if self.app.links.running:
            return

        if self.editing and self.editing.get_edges(x, y):
            # It is about the size of what is selected, whatever is there
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            return

        child = self.get_child_at_position(self._container, x, y)

        if isinstance(child, MrgPlaceholder):
            controller = child.controller

            # Write placeholder selected/activated message
            if n_press == 2:
                child.activated()
            else:
                child.selected()
        else:
            controller = self.app.get_controller_from_object(child)

        if controller is None:
            return

        object_id = utils.object_get_id(controller.object)
        if object_id is None:
            return

        if n_press == 2 and not isinstance(child, MrgPlaceholder) and (box := self.editing.get_box(controller.object)):
            # The editor only knows where the pointer is
            area = [x - box[0], y - box[1], box[2], box[3]]
            args = {"ui_id": self.app.ui_id, "object_id": controller.object_id, "area": area}
            self.app.write_command("element_activated", args=args)
            # On a header bar it would maximize the window
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)

        if controller.selected:
            self.__again = object_id
            # These would take the pointer, and what is typed on the canvas is not in the project anyway
            if isinstance(child, (Gtk.Editable, Gtk.TextView, Gtk.Range)):
                gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            return

        # Select widget on button release only if its preselected
        self.app.write_command("selection_changed", args={"selection": [object_id], "add": self.__is_adding(gesture)})
        self.app.select(controller)

        if not isinstance(child, Gtk.Window) and not isinstance(child, Gtk.HeaderBar):
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            self.__selecting = True

    def __on_gesture_button_released(self, gesture, n_press, x, y):
        if self.__selecting:
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            self.__selecting = False

        again, self.__again = self.__again, None
        if again and not (self.editing and self.editing.was_dragged):
            # Only this one, or not this one anymore
            self.app.write_command("selection_changed", args={"selection": [again], "add": self.__is_adding(gesture)})

    def is_widget_from_ui(self, obj):
        if isinstance(obj, MrgPlaceholder):
            return True

        object_id = utils.object_get_builder_id(obj)
        return object_id is not None and object_id.startswith("__aakaar__")

    def _find_first_child_inside_container(self, widget, data):
        if data.child is not None or not widget.get_mapped():
            return

        x, y = data.toplevel.translate_coordinates(widget, data.x, data.y)

        w = widget.get_allocated_width()
        h = widget.get_allocated_height()

        if x >= 0 and x < w and y >= 0 and y < h:
            from_ui = self.is_widget_from_ui(widget)

            if issubclass(type(widget), Gtk.Container):
                if from_ui:
                    data.child = self.get_child_at_position(widget, x, y)
                else:
                    widget.forall(self._find_first_child_inside_container, data)

            if data.child is None and from_ui:
                data.child = widget

    def get_child_at_position(self, widget, x, y):
        if Gtk.MAJOR_VERSION == 4:
            pick = widget.pick(x, y, Gtk.PickFlags.INSENSITIVE | Gtk.PickFlags.NON_TARGETABLE)
            while pick and not self.is_widget_from_ui(pick):
                pick = pick.props.parent
            return pick

        if not widget.get_mapped():
            return None

        w = widget.get_allocated_width()
        h = widget.get_allocated_height()

        if x >= 0 and x <= w and y >= 0 and y <= h:
            if issubclass(type(widget), Gtk.Container):
                data = FindInContainerData(widget, x, y)

                widget.forall(self._find_first_child_inside_container, data)

                return data.child if data.child is not None else widget
            else:
                return widget

        return None

