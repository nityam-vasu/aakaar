#
# AakaarView - Aakaar View
#
# Copyright (C) 2021-2026  Juan Pablo Ugarte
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
import json
import time
import atexit
import socket

import gi

gi.require_version('Casilda', '1.0')

from . import config
from .aakaar_ui import AakaarUI
from .aakaar_long_texts import make_texts_longer
from .aakaar_object import AakaarObject
from .aakaar_context_menu import AakaarContextMenu
from .aakaar_links import get_preview_data

from gi.repository import GObject, GLib, Gdk, Gtk, Casilda

from aakaar import getLogger, _, ngettext
from aakaar.aakaar_blueprint import aakaar_blueprint_decompile
from mrg_command import MrgCommand


logger = getLogger(__name__)

# What people with weak eyes choose in the settings of their system
LARGE_TEXT = 1.5

basedir = os.path.dirname(__file__) or "."

# The first code of X11, which no key has
NO_KEYCODE = 8

# Where a sandbox shows the data of the system it runs on, when it is allowed to
HOST_DATA_DIR = "/run/host/usr/share"


def get_desktop_theme_env(environ, host_data_dir=HOST_DATA_DIR):
    """What the preview needs to draw libadapta with the theme of the desktop"""
    if not os.path.isdir(os.path.join(host_data_dir, "themes")):
        return {}

    # Searched last, what comes with the application goes first
    data_dirs = environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    retval = {"XDG_DATA_DIRS": f"{data_dirs}:{host_data_dir}"}

    # libadwaita hides the name from the settings of the editor, the display still has it
    display = Gdk.Display.get_default()
    value = GObject.Value(str)
    if "ADAP_DEBUG_THEME_NAME" not in environ and display and display.get_setting("gtk-theme-name", value):
        # The only way libadapta takes a name. The preview has no desktop to ask
        retval["ADAP_DEBUG_THEME_NAME"] = value.get_string()

    return retval


GObject.type_ensure(Casilda.Compositor.__gtype__)


class AakaarMerengueProcess(GObject.Object, MrgCommand):
    __gsignals__ = {
        "handle-command": (GObject.SignalFlags.RUN_LAST, None, (str,)),
        "exit": (GObject.SignalFlags.RUN_LAST, None, ()),
    }

    gtk_version = GObject.Property(type=str, flags=GObject.ParamFlags.READWRITE)
    compositor = GObject.Property(type=GObject.Object, flags=GObject.ParamFlags.READWRITE)
    gresource_overlays = GObject.Property(type=str, flags=GObject.ParamFlags.READWRITE)

    def __init__(self, **kwargs):
        self.__file = os.path.join(config.merenguedir, "merengue", "merengue")
        self.__pid = 0

        self.init_command()

        super().__init__(**kwargs)

    @GObject.Property(type=int)
    def pid(self):
        return self.__pid

    def cleanup(self):
        self.stop()

    def handle_command(self, line):
        self.emit("handle-command", line)

    def start(self):
        if self.__file is None or self.__pid > 0:
            return

        # Create socketpair for commands comunication
        client, server = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)

        # The connection closes it. Python doing it too could close what uses the same number by then
        self.init_connection(server.detach())

        # Get a socket already connected to the compositor
        wayland_socket = self.compositor.get_client_socket_fd()

        # Create Merengue environment, dont include variables that interfere with backend choice
        ignore_vars = {"GDK_BACKEND", "WAYLAND_SOCKET", "WAYLAND_DISPLAY"}

        environ = dict(os.environ)
        environ.update(get_desktop_theme_env(environ))
        envp = [f"{var}={val}" for var, val in environ.items() if var not in ignore_vars]

        # Force Gdk backend to wayland
        envp.append("GDK_BACKEND=wayland")

        # This is used for merengue to map resource files without compiling and loading a gresource bundle
        if self.gresource_overlays:
            envp.append(f"G_RESOURCE_OVERLAYS={self.gresource_overlays}")

        # Use WAYLAND_SOCKET instead of WAYLAND_DISPLAY
        envp.append(f"WAYLAND_SOCKET={wayland_socket}")

        if "MERENGUE_FORCE_SOFTWARE" in os.environ:
            envp.append("CASILDA_FORCE_SOFTWARE=1")
            envp.append("GSK_RENDERER=cairo")

        # Spawn merengue with wayland_socket and client file descriptors
        # TODO: send stdout and error to some place useful for the user
        valid, pid, stdin, stdout, stderr = GLib.spawn_async_with_pipes_and_fds(
            None,
            [self.__file, self.gtk_version, str(client.fileno())],
            envp,
            GLib.SpawnFlags.DO_NOT_REAP_CHILD |
            GLib.SpawnFlags.CHILD_INHERITS_STDIN |
            GLib.SpawnFlags.CHILD_INHERITS_STDERR |
            GLib.SpawnFlags.CHILD_INHERITS_STDOUT,
            None, None,
            -1, -1, -1,
            [wayland_socket, client.fileno()],
            [wayland_socket, client.fileno()]
        )

        # Close file descriptors passed to the client.
        # If we do not close wayland_socket then the client wont be destroyed if its process is killed.
        os.close(wayland_socket)
        client.close()

        if valid:
            self.__pid = pid
            GLib.child_watch_add(GLib.PRIORITY_DEFAULT_IDLE, pid, self.__on_exit, None)

    def stop(self):
        self.close_connection()

        if self.__pid:
            try:
                GLib.spawn_close_pid(self.__pid)
                os.kill(self.__pid, 9)
            except Exception as e:
                logger.warning(f"Error stopping {self.__file} {e}")
            finally:
                self.__pid = 0

    def __on_exit(self, pid, status, data):
        # Another one took its place since it was stopped, this is not about it
        if self.__pid and self.__pid != pid:
            return

        logger.warning("Merengue process exited")
        self.close_connection()
        self.__pid = 0
        self.emit("exit")


@Gtk.Template(resource_path="/io/github/nityam_vasu/Aakaar/aakaar_view.ui")
class AakaarView(Gtk.Box):
    __gtype_name__ = "AakaarView"

    __gsignals__ = {
        "placeholder-selected": (GObject.SignalFlags.RUN_LAST, None, (int, int, object, int, str)),
        "placeholder-activated": (GObject.SignalFlags.RUN_LAST, None, (int, int, object, int, str)),
        # UI id and a list of windows with a picture and the place of every object
        "picture": (GObject.SignalFlags.RUN_LAST, None, (int, object)),
        # The close button of the first window was used in the preview
        "exit-preview": (GObject.SignalFlags.RUN_LAST, None, ()),
        # Object id and title of a window minimized in the preview, an empty title when it is back
        "window-minimized": (GObject.SignalFlags.RUN_LAST, None, (int, str)),
        # An element was dragged onto the canvas: key of the AakaarElement, UI id, object id and the place in it for
        # add_object(), which is None if it was not dropped on an empty place
        "element-dropped": (GObject.SignalFlags.RUN_LAST, None, (str, int, int, object)),
        # Elements were dragged somewhere else: UI id, list of object ids, the object they were dropped on, "before", "after"
        # or "into" and the place in it like for element-dropped
        "elements-moved": (GObject.SignalFlags.RUN_LAST, None, (int, object, int, str, object)),
        # An edge was dragged: UI id, object id and what is different as width, height, halign and valign
        "element-resized": (GObject.SignalFlags.RUN_LAST, None, (int, int, object)),
        # Double click: UI id, object id and the area of the element in compositor_box
        "element-activated": (GObject.SignalFlags.RUN_LAST, None, (int, int, Gdk.Rectangle)),
        # On a screen with another size: UI id and a list of windows with the smallest width they can have
        "screen-measured": (GObject.SignalFlags.RUN_LAST, None, (int, object)),
    }

    show_merengue = GObject.Property(type=bool, default=False, flags=GObject.ParamFlags.READWRITE)
    preview = GObject.Property(type=bool, default=False, flags=GObject.ParamFlags.READWRITE)
    # Make links work, instead of selecting what is clicked
    run_links = GObject.Property(type=bool, default=False, flags=GObject.ParamFlags.READWRITE)
    show_selection = GObject.Property(type=bool, default=True, flags=GObject.ParamFlags.READWRITE)
    zoom = GObject.Property(type=float, default=1.0, flags=GObject.ParamFlags.READWRITE)
    # Lines with the space around what is selected
    show_distances = GObject.Property(type=bool, default=True, flags=GObject.ParamFlags.READWRITE)
    # To try the windows as they are for others. The size of the screen is like 360x720, or empty for their own size
    screen_size = GObject.Property(type=str, default="", flags=GObject.ParamFlags.READWRITE)
    large_text = GObject.Property(type=bool, default=False, flags=GObject.ParamFlags.READWRITE)
    long_texts = GObject.Property(type=bool, default=False, flags=GObject.ParamFlags.READWRITE)
    right_to_left = GObject.Property(type=bool, default=False, flags=GObject.ParamFlags.READWRITE)

    stack = Gtk.Template.Child()
    compositor = Gtk.Template.Child()
    compositor_offload = Gtk.Template.Child()
    compositor_box = Gtk.Template.Child()
    zoom_box = Gtk.Template.Child()
    error_box = Gtk.Template.Child()
    error_message = Gtk.Template.Child()
    text_view = Gtk.Template.Child()
    db_inspector = Gtk.Template.Child()

    def __init__(self, **kwargs):
        self.__project = None
        self.__ui = None
        self.__last_ui = None
        self.__theme = None
        self.__css_update_timeout = {}
        self.__picture_requested = False
        # The screen to draw again when everything which is being done is done, and the source which does it
        self.__pending_ui_id = None
        self.__pending_source = 0
        self.__color_scheme = "auto"

        super().__init__(**kwargs)

        self.menu = self.__create_context_menu()

        self.__click_gesture = Gtk.GestureClick(propagation_phase=Gtk.PropagationPhase.CAPTURE, button=3)
        self.__click_gesture.connect("released", self.__on_click_gesture_released)
        self.compositor_box.add_controller(self.__click_gesture)

        # Where something was clicked, the canvas only knows it in its windows
        self.__press = (0, 0)
        press = Gtk.GestureClick(propagation_phase=Gtk.PropagationPhase.CAPTURE, button=1)
        press.connect("pressed", self.__on_pressed)
        self.compositor_box.add_controller(press)

        self.__modifiers_handler = None
        self.compositor.connect("realize", self.__on_compositor_realize)
        self.compositor.connect("unrealize", self.__on_compositor_unrealize)

        self.__merengue = AakaarMerengueProcess(compositor=self.compositor)
        self.__merengue.connect("exit", self.__on_process_exit)
        self.__merengue_last_exit = None
        self.__merengue_started = None
        self.__restart_merenge_timeout_source = None
        # It stopped twice in a row, trying again makes sense when something changes
        self.__is_waiting = False

        self.bind_property("zoom", self.zoom_box, "zoom", GObject.BindingFlags.SYNC_CREATE)
        self.connect("notify::preview", self.__on_preview_notify)
        self.connect("notify::run-links", self.__on_run_links_notify)
        self.connect("notify::show-distances", lambda o, p: self.__send_show_distances())
        for prop in ["screen-size", "large-text", "right-to-left"]:
            self.connect(f"notify::{prop}", self.__on_screen_notify)
        self.connect("notify::long-texts", lambda o, p: self.__draw_again())
        self.connect("notify::show-selection", lambda o, p: self.__send_selection())

        # Ensure we delete all socket files when exiting
        atexit.register(self.__atexit)

    @Gtk.Template.Callback("on_restart_button_clicked")
    def __on_restart_button_clicked(self, button):
        self.restart_workspace()

    def __on_compositor_realize(self, compositor):
        # On Wayland the modifiers are known before the key
        if compositor.get_display().__gtype__.name == "GdkX11Display":
            keyboard = compositor.get_display().get_default_seat().get_keyboard()
            self.__modifiers_handler = (keyboard, keyboard.connect("notify::modifier-state", self.__on_modifiers_notify))

    def __on_compositor_unrealize(self, compositor):
        if self.__modifiers_handler:
            keyboard, handler = self.__modifiers_handler
            keyboard.disconnect(handler)
            self.__modifiers_handler = None

    def __on_modifiers_notify(self, keyboard, pspec):
        """
        Casilda 1.6 only looks at Shift, Ctrl and so on after sending a key. X11 changes them after the event
        of their own key, so "Buy" was "bUy". Releasing a key which does not exist makes it look now.
        """
        controllers = self.compositor.observe_controllers()
        for i in range(controllers.get_n_items()):
            controller = controllers.get_item(i)
            if isinstance(controller, Gtk.EventControllerKey):
                controller.emit("key-released", 0, NO_KEYCODE, keyboard.get_modifier_state())

    def __atexit(self):
        self.__merengue_command("quit")
        self.__merengue.cleanup()

    def __merengue_command(self, command, args=None):
        if not self.__merengue_started:
            return

        # What comes next is about the new version
        self.__update_pending_ui()
        self.__merengue.write_command(command, args)

    def __update_pending_ui(self):
        if self.__pending_source:
            GLib.source_remove(self.__pending_source)
            self.__pending_source = 0
        if (ui_id := self.__pending_ui_id) is not None:
            self.__pending_ui_id = None
            # It can be gone by now
            if self.__project and self.__project.get_object_by_id(ui_id):
                self.__merengue_update_ui(ui_id)

    def __on_pending_idle(self):
        self.__pending_source = 0
        self.__update_pending_ui()
        return GLib.SOURCE_REMOVE

    def __queue_update_ui(self, ui_id):
        """
        Most changes have many steps, and GTK can not draw all of the states in between. They are seen together when the
        last one is done.
        """
        if self.__pending_ui_id not in [None, ui_id]:
            self.__update_pending_ui()
        self.__pending_ui_id = ui_id
        if not self.__pending_source:
            self.__pending_source = GLib.idle_add(self.__on_pending_idle, priority=GLib.PRIORITY_HIGH_IDLE)

    def __get_ui_xml(self, ui_id, merengue=False):
        if self.show_merengue:
            merengue = True

        return self.__project.db.tostring(ui_id, merengue=merengue)

    def __update_view(self):
        if self.__project and self.__ui:
            if self.stack.props.visible_child_name == "ui_xml":
                ui_source = self.__get_ui_xml(self.__ui.ui_id)

                if self.__ui.filename and self.__ui.filename.endswith(".blp"):
                    try:
                        ui_source = aakaar_blueprint_decompile(ui_source)
                        self.text_view.lang = "blueprint"
                    except Exception as e:
                        ui_source = _("Error exporting project")
                        ui_source += "\n"
                        ui_source += ngettext(
                            "blueprintcompiler found the following error:",
                            "blueprintcompiler found the following errors:",
                            len(e.errors)
                        )
                        ui_source += "\n"
                        ui_source += str(e)
                        self.text_view.lang = ""
                        # TODO: forward error to parent to show to user
                else:
                    self.text_view.lang = "xml"

                self.text_view.buffer.set_text(ui_source)
            return

        self.text_view.buffer.set_text("")
        self.__ui = None

    def __get_ui_dirname(self, ui_id):
        dirname = GLib.get_home_dir()

        # Use project dir as default base directory
        if self.__project.filename:
            dirname = os.path.dirname(self.__project.filename)
        else:
            dirname = os.getcwd()

        # Use UI directory
        ui = self.__project.get_object_by_id(ui_id)
        if ui and ui.filename:
            dirname = os.path.join(dirname, os.path.dirname(ui.filename))

        return dirname

    def __merengue_update_ui(self, ui_id):
        if ui_id == self.__pending_ui_id:
            # This is the one it was waiting for
            self.__pending_ui_id = None

        ui = self.__get_ui_xml(ui_id, merengue=True) if ui_id else None
        if ui and self.long_texts:
            ui = make_texts_longer(ui)
        toplevels = self.__project.db.get_toplevels(ui_id)
        selection = self.__project.get_selection()
        objects = self.__get_selection_objects(selection, ui_id)

        self.__merengue_command(
            "update_ui",
            args={
                "ui_id": ui_id,
                "dirname": self.__get_ui_dirname(ui_id),
                "toplevels": toplevels,
                "selection": objects,
                "xml": ui,
                "hidden": self.__project.get_hidden_ids(ui_id),
            },
        )

        if self.run_links and ui_id:
            self.__send_links(ui_id)

    def __send_links(self, ui_id):
        self.__merengue_command("run_links", args={"ui_id": ui_id, **get_preview_data(self.__project, ui_id)})

    def __on_run_links_notify(self, obj, pspec):
        if self.__ui is None:
            return

        if self.run_links:
            self.__send_links(self.__ui.ui_id)
        else:
            # Everything goes back to how it was designed
            self.__merengue_update_ui(self.__ui.ui_id)

    @GObject.Property(type=str, default="auto")
    def color_scheme(self):
        """How the windows are drawn: light, dark, or auto to do as the system"""
        return self.__color_scheme

    @color_scheme.setter
    def _set_color_scheme(self, scheme):
        self.__color_scheme = scheme
        self.__merengue_command("set_color_scheme", args={"scheme": scheme})

    def restore_window(self, object_id):
        self.__merengue_command("restore_window", args={"object_id": object_id})

    def request_picture(self):
        """Ask for a picture of the current UI, it comes in the picture signal"""
        # The process could be starting, or start again before it answers
        self.__picture_requested = True
        if self.__ui:
            self.__merengue_command("get_picture", args={"ui_id": self.__ui.ui_id})

    def __send_selection(self):
        if self.__ui:
            objects = self.__get_selection_objects(self.__project.get_selection(), self.__ui.ui_id)
            self.__merengue_command("selection_changed", args={"ui_id": self.__ui.ui_id, "selection": objects})

    def __restart_merenge_timeout(self, data):
        self.restart_workspace()
        self.__restart_merenge_timeout_source = 0
        return GLib.SOURCE_REMOVE

    def __on_notify(self, project, pspec):
        if pspec.name == "gresource-overlays":
            self.__merengue.gresource_overlays = project.gresource_overlays
            # Limit restart to 4 seconds
            if self.__restart_merenge_timeout_source:
                GLib.source_remove(self.__restart_merenge_timeout_source)

            self.__restart_merenge_timeout_source = GLib.timeout_add_seconds(4, self.__restart_merenge_timeout, None)

    def __on_changed(self, project):
        self.__update_view()
        if self.__is_waiting:
            self.restart_workspace()

    def __on_ui_changed(self, project, ui, field):
        if field in ["custom-fragment", "filename", "code"]:
            self.__queue_update_ui(ui.ui_id)

    def __on_object_added(self, project, obj):
        self.__queue_update_ui(obj.ui_id)

    def __on_object_removed(self, project, obj):
        self.__queue_update_ui(obj.ui_id)

    def __on_object_changed(self, project, obj, field):
        if field in ["type", "position", "custom-fragment", "parent-id"]:
            self.__queue_update_ui(obj.ui_id)

    def __on_object_property_changed(self, project, obj, prop, field):
        if field != "value":
            return

        info = prop.info

        # FIXME: implement new merengue command for updating a11y props
        if info.is_a11y or obj.ui_id == self.__pending_ui_id:
            return

        if obj.info.workspace_type is None and info.construct_only or self.long_texts and info.translatable:
            self.__queue_update_ui(obj.ui_id)
            return

        self.__merengue_command(
            "object_property_changed",
            args={
                "ui_id": obj.ui_id,
                "object_id": obj.object_id,
                "property_id": prop.property_id,
                "is_object": prop.info.is_object,
                "value": prop.value,
            },
        )

    def __on_object_layout_property_changed(self, project, obj, child, prop):
        if obj.ui_id == self.__pending_ui_id:
            return

        self.__merengue_command(
            "object_layout_property_changed",
            args={
                "ui_id": obj.ui_id,
                "object_id": obj.object_id,
                "child_id": child.object_id,
                "property_id": prop.property_id,
                "value": prop.value,
            },
        )

    def __on_object_property_binding_changed(self, project, obj, prop):
        self.__queue_update_ui(obj.ui_id)

    def __get_selection_objects(self, selection, ui_id):
        objects = []

        if not self.show_selection:
            return objects

        for obj in selection:
            if type(obj) is AakaarObject and obj.ui_id == ui_id:
                objects.append(obj.object_id)

        return objects

    def __get_last_ui(self):
        """The one on screen before, or any if it is not there anymore"""
        ui_list = self.__project.get_ui_list()
        if self.__last_ui in ui_list:
            return self.__last_ui
        return ui_list[0] if ui_list else None

    def __on_project_selection_changed(self, project):
        selection = project.get_selection()

        if len(selection) > 0:
            obj = selection[0]

            if isinstance(obj, AakaarUI):
                ui = obj
            elif isinstance(obj, AakaarObject):
                ui = obj.ui
            else:
                # Styles and bundles are edited next to a screen
                ui = self.__ui or self.__get_last_ui()
                if ui is None:
                    return

            ui_id = ui.ui_id

            if self.__ui != ui:
                self.__ui = self.__last_ui = ui
                self.__merengue_update_ui(ui.ui_id)

            objects = self.__get_selection_objects(selection, ui.ui_id)
            self.__merengue_command("selection_changed", args={"ui_id": ui_id, "selection": objects})
        else:
            self.__ui = None
            self.__merengue_update_ui(0)

        self.__update_view()

    def __on_css_added(self, project, obj):
        self.__merengue_command(
            "add_css_provider",
            args={
                "css_id": obj.css_id,
                "css": obj.css,
                "priority": obj.priority,
                "is_global": obj.is_global,
                "provider_for": obj.provider_for,
            },
        )

    def __on_css_removed(self, project, obj):
        self.__merengue_command("remove_css_provider", args={"css_id": obj.css_id})

    def __update_css_timeout(self, data):
        self.__merengue_command("update_css_provider", args=data)
        self.__css_update_timeout.pop(data["css_id"])
        return GLib.SOURCE_REMOVE

    def __on_css_changed(self, project, obj, field):
        data = {
            "css_id": obj.css_id,
            "field": field,
            "value": obj.get_property(field)
        }

        # Limit rate to 1 seconds
        if field == "css":
            last_timeout = self.__css_update_timeout.get(obj.css_id, None)

            # Remove old timeout for this CSS
            if last_timeout is not None:
                GLib.source_remove(last_timeout)

            # Queue CSS update
            self.__css_update_timeout[obj.css_id] = GLib.timeout_add_seconds(1, self.__update_css_timeout, data)
        else:
            self.__merengue_command("update_css_provider", args=data)

    def __on_library_info_changed(self, project, info, field):
        if field != "enabled":
            return

        if info.enabled:
            self.__merengue_command(
                "load_namespace",
                args={
                    "namespace": info.namespace,
                    "version": info.version,
                    "object_types": info.object_types,
                },
            )
        else:
            # Restart workspace so unused namespaces are unloaded
            self.restart_workspace()

    def __on_object_data_changed(self, project, data):
        self.__queue_update_ui(data.ui_id)

    def __on_object_data_removed(self, project, obj, data):
        self.__queue_update_ui(data.ui_id)

    def __on_object_data_data_removed(self, project, parent, data):
        self.__queue_update_ui(data.ui_id)

    def __on_object_data_arg_changed(self, project, data, value):
        self.__queue_update_ui(data.ui_id)

    def __on_object_child_reordered(self, project, obj, child, old_position, new_position):
        self.__queue_update_ui(obj.ui_id)

    def __set_error_message(self, message):
        if message:
            self.error_message.props.label = message
            self.compositor_offload.set_visible(False)
            self.error_box.set_visible(True)
        else:
            self.error_message.props.label = ""
            self.compositor_offload.set_visible(True)
            self.error_box.set_visible(False)

    @GObject.Property(type=GObject.GObject)
    def project(self):
        return self.__project

    @project.setter
    def _set_project(self, project):
        if self.__project:
            self.__project.disconnect_by_func(self.__on_notify)
            self.__project.disconnect_by_func(self.__on_changed)
            self.__project.disconnect_by_func(self.__on_ui_changed)
            self.__project.disconnect_by_func(self.__on_object_added)
            self.__project.disconnect_by_func(self.__on_object_removed)
            self.__project.disconnect_by_func(self.__on_object_changed)
            self.__project.disconnect_by_func(self.__on_object_property_changed)
            self.__project.disconnect_by_func(self.__on_object_layout_property_changed)
            self.__project.disconnect_by_func(self.__on_object_property_binding_changed)
            self.__project.disconnect_by_func(self.__on_object_data_changed)
            self.__project.disconnect_by_func(self.__on_object_data_removed)
            self.__project.disconnect_by_func(self.__on_object_data_data_removed)
            self.__project.disconnect_by_func(self.__on_object_data_arg_changed)
            self.__project.disconnect_by_func(self.__on_object_child_reordered)
            self.__project.disconnect_by_func(self.__on_project_selection_changed)
            self.__project.disconnect_by_func(self.__on_hidden_changed)
            self.__project.disconnect_by_func(self.__on_css_added)
            self.__project.disconnect_by_func(self.__on_css_removed)
            self.__project.disconnect_by_func(self.__on_css_changed)
            self.__project.disconnect_by_func(self.__on_library_info_changed)
            self.__project.icontheme_search_paths.disconnect_by_func(self.__set_icontheme_search_paths)
            self.__merengue.disconnect_by_func(self.__on_merengue_handle_command)

            # It was for this project, not for the one which comes next
            if self.__restart_merenge_timeout_source:
                GLib.source_remove(self.__restart_merenge_timeout_source)
                self.__restart_merenge_timeout_source = 0

            self.__pending_ui_id = None
            self.__merengue.stop()
            self.__merengue_started = None
            self.__ui = self.__last_ui = None

        self.__project = project
        self.db_inspector.project = project

        if project:
            project.connect("notify", self.__on_notify)
            project.connect("changed", self.__on_changed)
            project.connect("ui-changed", self.__on_ui_changed)
            project.connect("object-added", self.__on_object_added)
            project.connect("object-removed", self.__on_object_removed)
            project.connect("object-changed", self.__on_object_changed)
            project.connect("object-property-changed", self.__on_object_property_changed)
            project.connect("object-layout-property-changed", self.__on_object_layout_property_changed)
            project.connect("hidden-changed", self.__on_hidden_changed)
            project.connect("object-property-binding-changed", self.__on_object_property_binding_changed)
            project.connect("object-data-changed", self.__on_object_data_changed)
            project.connect("object-data-removed", self.__on_object_data_removed)
            project.connect("object-data-data-removed", self.__on_object_data_data_removed)
            project.connect("object-data-arg-changed", self.__on_object_data_arg_changed)
            project.connect("object-child-reordered", self.__on_object_child_reordered)
            project.connect("selection-changed", self.__on_project_selection_changed)
            project.connect("css-added", self.__on_css_added)
            project.connect("css-removed", self.__on_css_removed)
            project.connect("css-changed", self.__on_css_changed)
            project.connect("library-info-changed", self.__on_library_info_changed)
            project.icontheme_search_paths.connect("items-changed", self.__set_icontheme_search_paths)
            self.__merengue.connect("handle-command", self.__on_merengue_handle_command)

            # Run view process
            if project.target_tk == "gtk+-3.0":
                self.__merengue.gtk_version = "3.0"
            elif project.target_tk == "gtk-4.0":
                self.__merengue.gtk_version = "4.0"

            # Sync GResource overlays
            self.__merengue.gresource_overlays = project.gresource_overlays

            # Clear any error
            self.__is_waiting = False
            self.__set_error_message(None)
            self.__merengue.start()

            # Update css themes
            self.menu.target_tk = project.target_tk

        self.__update_view()

    @GObject.Property(type=str)
    def gtk_theme(self):
        return self.__theme

    @gtk_theme.setter
    def _set_theme(self, theme):
        self.__theme = theme
        self.__merengue_command("gtk_settings_set", args={"property": "gtk-theme-name", "value": theme})

    def __on_click_gesture_released(self, gesture, n_press, x, y):
        if n_press == 1 and gesture.get_current_button() == 3 and \
         x >= 0 and x <= self.compositor_box.get_width() and y >= 0 and y <= self.compositor_box.get_height():
            self.menu.popup_at(x, y)

    def inspect(self):
        self.stack.props.visible_child_name = "ui_xml"
        self.__update_view()

    def set_interactive_debugging(self, enable):
        self.__merengue_command("set_interactive_debugging", args={"enable": enable})

    def restart_workspace(self):
        # Clear last exit timestamp
        self.__merengue_last_exit = None
        self.__merengue_started = None
        self.__is_waiting = False

        if self.__merengue.pid:
            # Let __on_process_exit() restart Merengue
            self.__merengue.stop()
        else:
            self.__set_error_message(None)
            self.__merengue.start()

    def __create_context_menu(self):
        retval = AakaarContextMenu(enable_theme=True)
        retval.set_parent(self)

        retval.main_section.append(_("Restart the canvas"), "win.workspace_restart")
        retval.main_section.append(_("Show the code"), "win.inspect")
        retval.main_section.append(_("GTK Inspector"), "win.open_inspector")

        return retval

    def __on_process_exit(self, process):
        self.__merengue_started = None

        if self.__merengue_last_exit is None:
            self.__merengue_last_exit = time.monotonic()
        else:
            # Stop auto restart if Merengue exited less than 2 seconds ago
            if (time.monotonic() - self.__merengue_last_exit) < 2:
                self.__set_error_message(
                    _("The canvas stopped, GTK can not draw something in this screen.\nIt starts again after your next change.")
                )
                self.__merengue_last_exit = None
                self.__is_waiting = True
                return

        self.__ui = None
        self.__set_error_message(None)

        if self.__project:
            self.__merengue.start()

    def __on_pressed(self, gesture, n_press, x, y):
        self.__press = (x, y)

    def __on_hidden_changed(self, project):
        if self.__ui:
            args = {"ui_id": self.__ui.ui_id, "hidden": project.get_hidden_ids(self.__ui.ui_id)}
            self.__merengue_command("set_hidden", args=args)

    def __draw_again(self):
        if self.__ui:
            self.__merengue_update_ui(self.__ui.ui_id)

    def __on_screen_notify(self, obj, pspec):
        self.__send_screen()
        if pspec.name == "screen-size" and not self.screen_size:
            # Back to the size of the design
            self.__draw_again()

    def __send_screen(self):
        width, _x, height = (self.screen_size or "0x0").partition("x")
        self.__merengue_command("try_screen", args={
            "width": int(width), "height": int(height), "text_size": LARGE_TEXT if self.large_text else 1.0,
            "right_to_left": self.right_to_left
        })

    def __send_show_distances(self):
        args = {"property": "show_distances", "value": self.show_distances}
        self.__merengue_command("set_app_property", args=args)

    def __is_adding(self):
        """With Ctrl or Shift the others stay selected"""
        keyboard = self.get_display().get_default_seat().get_keyboard()
        state = keyboard.get_modifier_state() if keyboard else 0
        return bool(state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK))

    def __command_selection_changed(self, selection, add=False, only=False):
        """add is if it is about one more, or one less. only is if it never is"""
        objects = [obj for obj in map(self.__project.get_object_by_key, selection) if obj]

        if not only and (add or self.__is_adding()):
            selected = [o for o in self.__project.get_selection() if isinstance(o, AakaarObject) and o.ui is self.__ui]
            rest = [obj for obj in selected if obj not in objects]
            # The last one stays, there is always something to edit
            objects = rest + [obj for obj in objects if obj not in selected] or objects

        if objects == self.__project.get_selection():
            # The canvas marked more than that
            self.__send_selection()
        else:
            self.__project.set_selection(objects)

    def __command_element_activated(self, ui_id, object_id, area):
        """From the pointer in the element to the place on the canvas"""
        x, y, width, height = (value * self.zoom for value in area)
        rectangle = Gdk.Rectangle()
        rectangle.x, rectangle.y = round(self.__press[0] - x), round(self.__press[1] - y)
        rectangle.width, rectangle.height = round(width), round(height)
        self.emit("element-activated", ui_id, object_id, rectangle)

    def __load_namespaces(self):
        if self.project is None:
            return

        for id, info in self.project.library_info.items():
            # Only load 3rd party libraries, Gtk ones are already loaded
            if not info.third_party or not info.enabled:
                continue

            self.__merengue_command(
                "load_namespace",
                args={
                    "namespace": info.namespace,
                    "version": info.version,
                    "object_types": info.object_types,
                },
            )

    def __set_icontheme_search_paths(self, *args):
        if self.project is None or self.project.filename is None:
            return

        dirname = os.path.dirname(self.project.filename)

        self.__merengue_command(
            "set_icontheme_search_paths",
            args={
                "paths": [os.path.join(dirname, path) for path in self.project.get_icon_folders()],
                "resources": self.project.get_icon_resources(),
            }
        )

    def __on_preview_notify(self, obj, pspec):
        self.__merengue_command("set_app_property", args={"property": "preview", "value": self.preview})

    def __load_css_providers(self):
        providers = self.project.get_css_providers()

        for css in providers:
            self.__on_css_added(self.project, css)

    def __on_merengue_handle_command(self, merengue, payload):
        try:
            cmd = json.loads(payload)
            command = cmd.get("command", None)
            args = cmd.get("args", {})
        except Exception as e:
            logger.warning(f"Merengue command error: {e}")
            self.__merengue.stop()
            return

        if command == "selection_changed":
            self.__command_selection_changed(**args)
        elif command == "started":
            self.__merengue_started = True
            # Everything is drawn below, once the libraries it needs are there
            self.__pending_ui_id = None
            self.__merengue_command("gtk_settings_get", args={"property": "gtk-theme-name"})

            self.__set_icontheme_search_paths()

            self.__load_namespaces()

            self.__load_css_providers()

            if not self.show_distances:
                self.__send_show_distances()

            if self.screen_size or self.large_text or self.right_to_left:
                self.__send_screen()

            if self.__color_scheme != "auto":
                self.__merengue_command("set_color_scheme", args={"scheme": self.__color_scheme})

            self.__ui = None
            self.__on_project_selection_changed(self.__project)

            if self.__picture_requested:
                self.request_picture()
        elif command == "placeholder_selected":
            self.emit(
                "placeholder-selected",
                args["ui_id"],
                args["object_id"],
                args["layout"],
                args["position"],
                args["child_type"],
            )
        elif command == "placeholder_activated":
            self.emit(
                "placeholder-activated",
                args["ui_id"],
                args["object_id"],
                args["layout"],
                args["position"],
                args["child_type"],
            )
        elif command == "gtk_settings_get":
            if args["property"] == "gtk-theme-name":
                self.__theme = args["value"]
                self.notify("gtk_theme")
        elif command == "update_ui_error":
            self.__set_error_message(args["error"])
        elif command == "picture":
            self.__picture_requested = False
            self.emit("picture", args["ui_id"], args["windows"])
        elif command == "exit_preview":
            self.emit("exit-preview")
        elif command == "window_minimized":
            self.emit("window-minimized", args["object_id"], args["title"])
        elif command == "window_restored":
            self.emit("window-minimized", args["object_id"], "")
        elif command == "element_dropped":
            self.emit("element-dropped", args["element"], args["ui_id"], args["object_id"], args.get("place", None))
        elif command == "elements_moved":
            self.emit("elements-moved", *[args.get(name, None) for name in ["ui_id", "objects", "target", "side", "place"]])
        elif command == "element_resized":
            self.emit("element-resized", args["ui_id"], args["object_id"], args["size"])
        elif command == "element_activated":
            self.__command_element_activated(**args)
        elif command == "screen_measured":
            self.emit("screen-measured", args["ui_id"], args["windows"])
        elif command == "css_parsing_status":
            css = self.project.get_css_by_id(args["css_id"])
            if css:
                css._emit_parsing_status(args["error_count"], args["error"], args["start"], args["end"])

    def __add_remove_placeholder(self, command, modifier):
        if self.project is None:
            return

        selection = self.project.get_selection()
        obj = selection[0] if selection else None
        # A screen or a file has no places
        if not isinstance(obj, AakaarObject):
            return

        self.__merengue_command(command, args={"ui_id": obj.ui_id, "object_id": obj.object_id, "modifier": modifier})

    def add_placeholder(self, modifier=False):
        self.__add_remove_placeholder("add_placeholder", modifier)

    def remove_placeholder(self, modifier=False):
        self.__add_remove_placeholder("remove_placeholder", modifier)


Gtk.WidgetClass.set_css_name(AakaarView, "AakaarView")


