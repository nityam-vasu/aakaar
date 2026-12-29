#
# Merengue: Aakaar view process
#
# Copyright (C) 2021-2024  Juan Pablo Ugarte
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

import sys
import gi
import json
import importlib

from gi.repository import GLib, GObject, Gio, Gdk, Gtk, AakaarPrivate

from .mrg_controller_registry import MrgControllerRegistry
from .mrg_css_provider import MrgCssProvider
from .mrg_links import MrgLinks
from .mrg_placeholder import MrgPlaceholder
from .mrg_stand_in import add_stand_ins
from . import utils

from merengue import getLogger
from mrg_command import MrgCommand

logger = getLogger(__name__)


class MrgApplication(Gtk.Application, MrgCommand):
    command_socket = GObject.Property(type=int, flags=GObject.ParamFlags.READWRITE | GObject.ParamFlags.CONSTRUCT_ONLY)

    preview = GObject.Property(type=bool, default=False, flags=GObject.ParamFlags.READWRITE)

    # Lines with the space around what is selected
    show_distances = GObject.Property(type=bool, default=True, flags=GObject.ParamFlags.READWRITE)

    dirname = GObject.Property(type=str, flags=GObject.ParamFlags.READWRITE)

    def __init__(self, **kwargs):
        GLib.set_application_name("io.github.nityam_vasu.Aakaar.Merengue")
        super().__init__(application_id="io.github.nityam_vasu.Aakaar.Merengue", flags=Gio.ApplicationFlags.NON_UNIQUE, **kwargs)

        self.init_command(self.command_socket)

        # List of available controller classes for objects
        self.registry = MrgControllerRegistry()

        # Dict of controllers
        self.controllers = {}
        # The ones which are selected. Moving the pointer asks for them all the time
        self.selected = []

        # Dict of CSS providers
        self.css_providers = {}
        # Where icons are without the ones of the project
        self.icon_paths = None

        # Current UI ID
        self.ui_id = None

        # What clicking on something does in the preview
        self.links = MrgLinks(self)

        self.settings = Gtk.Settings.get_default()
        # "auto", "light" or "dark"
        self.color_scheme = "auto"

        # The size of the screen to try the windows on, None to have the size they are made with
        self.screen_size = None
        self.__measure_source = 0
        self.__direction = Gtk.Widget.get_default_direction()

        # Keep a reference to the default seat to easily ungrab the pointer
        default_seat = Gdk.Display.get_default().get_default_seat()
        self.default_seat_pointer = default_seat.get_pointer() if default_seat else None

        self.connect("notify::dirname", self.__on_dirname_notify)
        self.connect("notify::show-distances", lambda o, p: self.__draw_guides())
        # Ids of what should not be in the way while designing, with the value they have in the design
        self.__hidden = {}
        self.__hidden_ids = []

        self.connect("notify::preview", lambda o, p: self.__update_double_click())
        self.connect("notify::preview", lambda o, p: self.__update_hidden())
        self.__update_double_click()

    def handle_command(self, line):
        try:
            # Command is a Json string with a command and args fields
            cmd = json.loads(line)
        except Exception as e:
            logger.warning(f"Error parsing command {e} [{line}]")
            return GLib.SOURCE_CONTINUE
        else:
            command = cmd.get("command", None)
            args = cmd.get("args", {})

            # Run command
            self.run_command(command, args)

    def __on_dirname_notify(self, obj, pspec):
        # Change CWD for builder to pick relative paths
        utils.change_directory(self.dirname)

    def get_controller(self, ui_id, object_id):
        return self.controllers.get(f"{ui_id}.{object_id}", None)

    def get_controller_from_object(self, obj):
        object_id = utils.object_get_id(obj)
        return self.controllers.get(object_id, None)

    def clear_all(self):
        self.ui_id = None
        self.links.stop()

        # Unset controllers objects
        for key in self.controllers:
            controller = self.controllers[key]
            controller.object = None
            controller.selected = False
        self.selected = []

    def set_hidden(self, ui_id, hidden):
        if ui_id == self.ui_id:
            self.__hidden_ids = hidden
            self.__update_hidden()

    def __update_hidden(self):
        """In the preview everything is there"""
        wanted = [] if self.preview else self.__hidden_ids
        for object_id in [object_id for object_id in self.__hidden if object_id not in wanted]:
            visible = self.__hidden.pop(object_id)
            if controller := self.get_controller(self.ui_id, object_id):
                controller.object.set_visible(visible)
        for object_id in wanted:
            controller = self.get_controller(self.ui_id, object_id)
            if controller and isinstance(controller.object, Gtk.Widget) and object_id not in self.__hidden:
                self.__hidden[object_id] = controller.object.get_visible()
                controller.object.set_visible(False)
        self.__draw_guides()

    def update_ui(self, ui_id, dirname=None, toplevels=[], selection=[], xml=None, hidden=[]):
        self.clear_all()
        self.__hidden, self.__hidden_ids = {}, hidden

        if xml is None:
            return

        self.ui_id = ui_id

        # Update app dirname
        self.dirname = dirname

        # Build everything
        builder = Gtk.Builder()

        try:
            builder.add_from_string(xml)
        except Exception as e:
            logger.info(f"Error updating UI {ui_id}: {e}")
            self.write_command("update_ui_error", args={"ui_id": ui_id, "error": str(e)})

        objects = builder.get_objects()
        placeholders = []

        # Keep dict of all object controllers by id
        for obj in objects:
            if isinstance(obj, MrgPlaceholder):
                placeholders.append(obj)

            object_id = utils.object_get_id(obj)

            if object_id is None:
                continue

            if issubclass(type(obj), Gtk.Expander):
                obj.props.expanded = True

            controller = self.controllers.get(object_id, None)
            pspec = controller.find_property("object") if controller else None

            # FIXME: object_id could be reused for a different object type
            # if you undo the creation of a widget and create a different type
            # As a workaround if the types do not match we create a new controller
            # This could be fixed if we always auto increment object_id but then
            # we would have to clean up unused controllers
            if pspec is None or pspec.value_type != obj.__gtype__:
                controller = self.registry.new_controller_for_type(obj.__gtype__, self)

            _uiid, obj_id = object_id.split(".")
            controller.toplevel = int(obj_id) in toplevels
            controller.object = obj

            self.controllers[object_id] = controller

        # Set controller for placeholders created by Builder
        for obj in placeholders:
            parent_id = utils.object_get_id(obj.props.parent)
            obj.controller = self.controllers.get(parent_id, None)

        self.__add_menu_actions(objects)
        self.set_selection(ui_id, selection)

        self.__update_css_providers()
        self.__update_hidden()
        self.__apply_screen_size()

    def try_screen(self, width=0, height=0, text_size=1.0, right_to_left=False):
        """How it is for somebody with another screen, larger text or another language"""
        self.settings.reset_property("gtk-xft-dpi")
        if text_size != 1:
            dpi = self.settings.get_property("gtk-xft-dpi")
            self.settings.set_property("gtk-xft-dpi", round((dpi if dpi > 0 else 96 * 1024) * text_size))
        Gtk.Widget.set_default_direction(Gtk.TextDirection.RTL if right_to_left else self.__direction)

        self.screen_size = (width, height) if width and height else None
        self.__apply_screen_size()

    def __get_windows(self):
        return [c for c in self.controllers.values() if c.toplevel and isinstance(c.object, Gtk.Window)]

    def __apply_screen_size(self):
        if self.screen_size is None:
            return
        for controller in self.__get_windows():
            if Gtk.MAJOR_VERSION == 4:
                controller.object.set_default_size(*self.screen_size)
            else:
                controller.object.resize(*self.screen_size)
        # Everything has to be in its place first
        if not self.__measure_source:
            self.__measure_source = GLib.timeout_add(200, self.__send_smallest_sizes)

    def __send_smallest_sizes(self):
        self.__measure_source = 0
        windows = []
        for controller in self.__get_windows():
            window = controller.object
            if Gtk.MAJOR_VERSION == 4:
                width = window.measure(Gtk.Orientation.HORIZONTAL, -1)[0]
            else:
                # The shadow is not part of what has to have room
                parts = [part for part in [window.get_titlebar(), window.get_child()] if part and part.get_visible()]
                width = max([part.get_preferred_width()[0] for part in parts], default=0)
            windows.append({"object_id": controller.object_id, "width": width})
        self.write_command("screen_measured", args={"ui_id": self.ui_id, "windows": windows})
        return GLib.SOURCE_REMOVE

    def __add_menu_actions(self, objects):
        """Entries of a menu are greyed out without an action, which only the application has"""
        groups = {}

        def look_in(menu):
            for i in range(menu.get_n_items()):
                value = menu.get_item_attribute_value(i, "action", None)
                prefix, _dot, name = value.unpack().partition(".") if value else ("", "", "")
                if prefix and name:
                    group = groups.setdefault(prefix, Gio.SimpleActionGroup())
                    group.add_action(Gio.SimpleAction.new(name, None))
                for link in ["section", "submenu"]:
                    if child := menu.get_item_link(i, link):
                        look_in(child)

        for obj in objects:
            if isinstance(obj, Gio.MenuModel):
                look_in(obj)

        for obj in objects if groups else []:
            controller = self.get_controller_from_object(obj)
            if isinstance(obj, Gtk.Widget) and controller and controller.toplevel:
                for prefix, group in groups.items():
                    obj.insert_action_group(prefix, group)

    def object_property_changed(self, ui_id, object_id, property_id, is_object, value):
        controller = self.get_controller(ui_id, object_id)

        if controller is None:
            return

        if is_object:
            target = self.get_controller(ui_id, value)
            controller.set_object_property(property_id, target.object if target else None)

            return

        controller.set_object_property(property_id, value)

    def object_layout_property_changed(self, ui_id, object_id, child_id, property_id, value):
        controller = self.get_controller(ui_id, object_id)
        child = self.get_controller(ui_id, child_id)

        if controller is None or child is None:
            return

        controller.set_object_child_property(child.object, property_id, value)

    def set_selection(self, ui_id, selection):
        # Gtk 3: Ungrab pointer everytime we switch selection just in case
        # there is a broken grab (Fix issue #101)
        if Gtk.MAJOR_VERSION == 3 and self.default_seat_pointer:
            self.default_seat_pointer.ungrab(Gdk.CURRENT_TIME)

        # Add class to selected objects
        for object_id in selection:
            controller = self.get_controller(ui_id, object_id)
            if controller is None:
                continue

            obj = controller.object

            if obj:
                self.select(controller)
        self.__draw_guides()

    def select(self, controller):
        controller.selected = True
        if controller not in self.selected:
            self.selected.append(controller)

    def __update_double_click(self):
        """A double click on the title changes the text there. Only in the preview it does what it does in the application"""
        if self.preview:
            self.settings.reset_property("gtk-titlebar-double-click")
        else:
            self.settings.set_property("gtk-titlebar-double-click", "none")

    def __draw_guides(self):
        """What is drawn over the windows is about the selection"""
        for controller in self.controllers.values():
            selection = getattr(controller, "selection", None)
            if selection and selection.editing:
                selection.editing.queue_draw()

    def selection_changed(self, ui_id, selection):
        # Clear objects
        # What stays selected does not have to be drawn again
        wanted = [self.get_controller(ui_id, object_id) for object_id in selection]
        for controller in [controller for controller in self.selected if controller not in wanted]:
            controller.selected = False
            self.selected.remove(controller)

        self.set_selection(ui_id, selection)

    def gtk_settings_set(self, property, value):
        self.settings.set_property(property, value)

    def gtk_settings_get(self, property):
        self.write_command("gtk_settings_get", args={"property": property, "value": self.settings.get_property(property)})

    def set_color_scheme(self, scheme):
        """Draw the windows light or dark, or as the system does"""
        self.color_scheme = scheme
        managed = False

        # Libadwaita and libadapta decide this themselves
        for name in ["Adw", "Adap"]:
            if library := sys.modules.get(f"gi.repository.{name}"):
                library.init()
                styles = library.ColorScheme
                values = {"light": styles.FORCE_LIGHT, "dark": styles.FORCE_DARK}
                library.StyleManager.get_default().set_color_scheme(values.get(scheme, styles.DEFAULT))
                managed = True

        if not managed:
            if scheme == "auto":
                self.settings.reset_property("gtk-application-prefer-dark-theme")
            else:
                self.settings.set_property("gtk-application-prefer-dark-theme", scheme == "dark")

    def add_placeholder(self, ui_id, object_id, modifier):
        controller = self.get_controller(ui_id, object_id)
        if controller:
            controller.add_placeholder(modifier)

    def remove_placeholder(self, ui_id, object_id, modifier):
        controller = self.get_controller(ui_id, object_id)
        if controller:
            controller.remove_placeholder(modifier)

    def load_namespace(self, namespace, version, object_types, stand_ins=()):
        """stand_ins are for a library which is not installed"""
        if stand_ins:
            for kind in add_stand_ins(stand_ins):
                self.registry.registry.setdefault(kind.__gtype__, self.registry.registry[Gtk.Widget.__gtype__])
            return

        try:
            if version:
                gi.require_version(namespace, version)

            mod = importlib.import_module(f"gi.repository.{namespace}")
        except Exception as e:
            logger.warning(e)
            return

        # Load merengue plugin if any
        try:
            plugin = importlib.import_module(f"merengue.mrg_{namespace.lower()}")
            self.registry.load_module(namespace, plugin)
        except ImportError:
            pass
        except Exception as e:
            logger.warning(e)

        for type in object_types:
            if hasattr(mod, type):
                GObject.type_ensure(getattr(mod, type).__gtype__)

        # A library which was just loaded does not know it yet
        if self.color_scheme != "auto":
            self.set_color_scheme(self.color_scheme)

    def set_app_property(self, property, value):
        self.set_property(property, value)

    def add_css_provider(self, css_id, css, priority, is_global, provider_for):
        css = MrgCssProvider(
            app=self,
            css_id=css_id,
            css=css,
            priority=priority,
            is_global=is_global,
            provider_for=provider_for,
            ui_id=self.ui_id if self.ui_id else 0
        )

        self.css_providers[css_id] = css

    def remove_css_provider(self, css_id):
        css = self.css_providers.get(css_id, None)

        if css:
            css.remove()
            self.css_providers.pop(css_id)

    def __update_css_providers(self):
        for css_id in self.css_providers:
            provider = self.css_providers[css_id]
            provider.ui_id = self.ui_id

    def update_css_provider(self, css_id, field, value):
        css = self.css_providers.get(css_id, None)

        if css:
            css.set_property(field, value)

    def set_icontheme_search_paths(self, paths, resources):
        if Gtk.MAJOR_VERSION == 4:
            theme = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
        else:
            theme = Gtk.IconTheme.get_for_screen(Gdk.Screen.get_default())

        # A folder can be taken out again
        if self.icon_paths is None:
            self.icon_paths = theme.get_search_path()
        theme.set_search_path([*self.icon_paths, *paths])
        for path in resources:
            theme.add_resource_path(path)

    def set_interactive_debugging(self, enable):
        Gtk.Window.set_interactive_debugging(enable)

    def run_command(self, command, args):
        logger.debug(f"{command} {args.keys()}")

        if command == "clear_all":
            self.clear_all()
        elif command == "update_ui":
            self.update_ui(**args)
        elif command == "selection_changed":
            self.selection_changed(**args)
        elif command == "object_property_changed":
            self.object_property_changed(**args)
        elif command == "object_layout_property_changed":
            self.object_layout_property_changed(**args)
        elif command == "set_hidden":
            self.set_hidden(**args)
        elif command == "try_screen":
            self.try_screen(**args)
        elif command == "gtk_settings_set":
            self.gtk_settings_set(**args)
        elif command == "gtk_settings_get":
            self.gtk_settings_get(**args)
        elif command == "add_placeholder":
            self.add_placeholder(**args)
        elif command == "remove_placeholder":
            self.remove_placeholder(**args)
        elif command == "load_namespace":
            self.load_namespace(**args)
        elif command == "set_app_property":
            self.set_app_property(**args)
        elif command == "add_css_provider":
            self.add_css_provider(**args)
        elif command == "remove_css_provider":
            self.remove_css_provider(**args)
        elif command == "update_css_provider":
            self.update_css_provider(**args)
        elif command == "set_icontheme_search_paths":
            self.set_icontheme_search_paths(**args)
        elif command == "set_interactive_debugging":
            self.set_interactive_debugging(**args)
        elif command == "run_links":
            self.links.run(**args)
        elif command == "get_picture":
            self.links.get_picture(**args)
        elif command == "set_color_scheme":
            self.set_color_scheme(**args)
        elif command == "restore_window":
            self.links.restore_window(**args)
        elif command == "quit":
            self.quit()
        else:
            logger.warning(f"Unknown command {command}")

    def do_startup(self):
        Gtk.Application.do_startup(self)

        from merengue import mrg_gtk

        self.registry.load_module("Gtk", mrg_gtk)

        provider = Gtk.CssProvider()
        provider.load_from_resource("/io/github/nityam_vasu/Aakaar/Merengue/merengue.css")

        if Gtk.MAJOR_VERSION == 4:
            Gtk.StyleContext.add_provider_for_display(
                Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )
        elif Gtk.MAJOR_VERSION == 3:
            Gtk.StyleContext.add_provider_for_screen(
                Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )

        # We need to add at least a window for the app not to exit!
        self.add_window(Gtk.Window())

    def do_activate(self):
        self.write_command("started")
