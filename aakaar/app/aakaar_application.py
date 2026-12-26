#
# Aakaar Application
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

import os
import sys

from gi.repository import GLib, Gdk, Gtk, Gio, Adw, AakaarPrivate

from .aakaar_window import AakaarWindow
from .aakaar_help_window import AakaarHelpWindow
from aakaar import utils, config, constants, _, getLogger
from aakaar.aakaar_mcp_state import APP_ID


basedir = os.path.dirname(__file__) or "."
logger = getLogger(__name__)


def untitled_project_path(name, directory):
    """Full path to save a project which has no filename yet, never an existing one"""
    path = os.path.expanduser(name.strip() or "Untitled")

    if not path.endswith(constants.PROJECT_EXTENSIONS):
        path += constants.PROJECT_EXTENSION

    path = os.path.join(directory, path)
    stem, extension = os.path.splitext(path)
    number = 1

    while os.path.exists(path):
        number += 1
        path = f"{stem} {number}{extension}"

    return path


class AakaarApplication(Adw.Application):
    def __init__(self):
        flags = Gio.ApplicationFlags.HANDLES_OPEN

        if "AAKAAR_APPLICATION_NON_UNIQUE" in os.environ:
            flags |= Gio.ApplicationFlags.NON_UNIQUE

        # The resources are the same whatever the id is
        super().__init__(application_id=APP_ID, resource_base_path="/io/github/nityam_vasu/Aakaar", flags=flags)

        self.add_main_option("version", b"v", GLib.OptionFlags.NONE, GLib.OptionArg.NONE, _("Print version"), None)

        self.add_main_option(
            "export-all", b"E", GLib.OptionFlags.NONE, GLib.OptionArg.FILENAME, _("Deprecated: Export project"), None
        )

        self.__help_window = None
        self.__dmabuf_dialog = None

        # Dmabuf plane fd support was fixed in 4.23
        # FIXME: remove this when we depend on a fixed gtk version
        if Gtk.MINOR_VERSION <= 22:
            GLib.log_set_writer_func(self.__log_writer_handler)

    def __log_writer_handler(self, level, field_list, data):

        fields = {f.key: AakaarPrivate.log_field_get_string(f) for f in field_list if f.length < 0}

        if fields.get("GLIB_DOMAIN") == "Gdk" and fields.get("MESSAGE") == "dmabuf plane 1 has no file descriptor":
            message = "There is a bug in Gtk < 4.23 dmabuf handling, the application will crash!"
            workaround = "Run with GSK_RENDERER=gl or CASILDA_FORCE_SOFTWARE=1 as a workaround."

            if self.__dmabuf_dialog is None:
                self.__dmabuf_dialog = Gtk.AlertDialog(
                    message="Vulkan renderer bug detected",
                    detail=f"{message}\n{workaround}"
                )
                self.__dmabuf_dialog.show(self.props.active_window)

            logger.warning(message)
            logger.warning(message)

        return GLib.log_writer_default(level, field_list, data)

    def add_new_window(self):
        window = AakaarWindow(application=self)
        window.connect("close-request", self.__on_window_close_request)
        window.connect("project-closed", self.__on_window_project_closed)
        self.add_window(window)
        return window

    def open_project(self, path, target_tk=None):
        window = None

        for win in self.get_windows():
            if win.project and win.project.filename == path:
                window = win

        if window is None:
            window = self.add_new_window()
            if path is not None:
                window.open_project(path, target_tk=target_tk)

        window.present()

    def import_file(self, path):
        window = self.__get_active_project_window() or self.add_new_window()
        window.import_file(path)
        window.present()

    def check_can_quit(self, window=None):
        windows = self.__get_windows() if window is None else [window]
        unsaved_windows = []
        windows2save = []

        def do_quit():
            for win in windows:
                win.forget_backup()
            if window is None:
                # Nobody asks the windows to close, the first one is the last which was used
                if windows:
                    windows[0].save_window_state()
                self.quit()
            else:
                self.remove_window(window)
                window.destroy()

        # Gather projects that needs saving
        for win in windows:
            if win.project is None:
                continue

            if win.actions["save"].get_enabled():
                unsaved_windows.append(win)

        unsaved_windows_len = len(unsaved_windows)
        if unsaved_windows_len == 0:
            do_quit()
            return

        # Create Dialog, "window" has to stay None when quitting the whole application
        parent = unsaved_windows[0]
        dialog = parent._close_project_dialog_new()

        if unsaved_windows_len > 1 or unsaved_windows[0].project.filename is None:
            files = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
            home = GLib.get_home_dir()
            untitled = 0

            for win in unsaved_windows:
                if win.project.filename is None:
                    untitled += 1

                    # Find Unique name
                    while os.path.exists(os.path.join(home, f"Untitled {untitled}{constants.PROJECT_EXTENSION}")):
                        untitled += 1

                    row = entry = Adw.EntryRow(
                        title=_("File name, in your home folder"),
                        text=f"Untitled {untitled}{constants.PROJECT_EXTENSION}",
                        tooltip_text=_("Saved in your home folder unless a full path is given"),
                        activates_default=True,
                    )
                else:
                    path = win.project.filename.replace(home, "~")
                    row = Adw.ActionRow(use_markup=False, title=path)
                    entry = None

                # With only one there is nothing to choose
                check = None
                if unsaved_windows_len > 1:
                    check = Gtk.CheckButton(active=True, valign=Gtk.Align.CENTER, tooltip_text=_("Save this project"))
                    row.add_prefix(check)

                files.append(row)
                windows2save.append((win, check, entry))

            dialog.set_extra_child(files)
        else:
            windows2save.append((unsaved_windows[0], None, None))

        def callback(dialog, response):
            if response == "save":
                save_next([(win, entry) for win, check, entry in windows2save if check is None or check.props.active])
            elif response == "discard":
                do_quit()

        def save_next(windows):
            if not windows:
                do_quit()
                return

            win, entry = windows[0]
            if entry is not None and win.project.filename is None:
                win.project.filename = untitled_project_path(entry.props.text, GLib.get_home_dir())

            saved = []

            def on_saved():
                saved.append(win)
                save_next(windows[1:])

            win.save_project(on_saved)
            # It is asking something or the save failed, do not lose the changes
            if not saved:
                win.present()

        dialog.connect("response", callback)
        parent.present()
        dialog.present(parent)

    def __get_windows(self):
        retval = []

        for win in self.get_windows():
            if isinstance(win, AakaarWindow) and win.props.application is not None:
                retval.append(win)

        return retval

    def __get_active_project_window(self):
        """The active window could be the manual, which holds no project"""
        window = self.props.active_window
        return window if isinstance(window, AakaarWindow) else next(iter(self.__get_windows()), None)

    def __on_window_close_request(self, window):
        self.check_can_quit(window)
        return True

    def __on_window_project_closed(self, window):
        windows = self.__get_windows()

        if len(windows) > 1:
            self.remove_window(window)
            window.destroy()

    # Action handlers
    def _on_quit_activate(self, action, data):
        self.check_can_quit()

    def _on_open_activate(self, action, data):
        filename, target_tk = data.unpack()

        # FIXME: use nullable parameter
        target_tk = target_tk if target_tk else None
        filename = filename if filename else None

        window = self.__get_active_project_window()

        if window and window.project is None:
            window.open_project(filename, target_tk)
        else:
            self.open_project(filename, target_tk)

    def _on_new_activate(self, action, data):
        target_tk, filename, uipath, starter = data.unpack()

        # FIXME: use nullable parameter
        target_tk = target_tk if target_tk else None
        filename = filename if filename else None
        uipath = uipath if uipath else None

        window = self.__get_active_project_window()

        if window is None or window.project is not None:
            window = self.add_new_window()

        window.create_project(target_tk, filename, uipath, starter)
        window.present()

    def _on_help_activate(self, action, data):
        self.__show_help("introduction")

    def _on_guide_activate(self, action, data):
        self.__show_help("start")

    def __show_help(self, page):
        if self.__help_window is None:
            self.__help_window = AakaarHelpWindow(application=self)

        self.__help_window.show_page(page)
        self.__help_window.present()

    # GApplication interface
    def do_open(self, files, nfiles, hint):
        for file in files:
            path = file.get_path()
            content_type = utils.content_type_guess(path)

            if content_type in constants.PROJECT_MIME_TYPES:
                self.open_project(path)
            elif content_type in ["application/x-gtk-builder", "application/x-glade"]:
                self.import_file(path)

    def do_startup(self):
        Adw.Application.do_startup(self)

        for action, accelerators, parameter_type in [
            ("quit", ["<Primary>q"], None),
            ("open", None, "(ss)"),
            ("new", None, "(ssss)"),
            ("help", ["F1"], None),
            ("guide", None, None),
        ]:
            gaction = Gio.SimpleAction.new(action, GLib.VariantType.new(parameter_type) if parameter_type else None)
            gaction.connect("activate", getattr(self, f"_on_{action}_activate"))
            self.add_action(gaction)
            if accelerators:
                self.set_accels_for_action(f"app.{action}", accelerators)

        provider = Gtk.CssProvider()
        provider.load_from_resource("/io/github/nityam_vasu/Aakaar/app/aakaar.css")
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def do_activate(self):
        if self.props.active_window is None:
            self.open_project(None)

    def do_window_removed(self, window):
        windows = self.__get_windows()

        if len(windows) == 0:
            self.activate_action("quit")

    def do_handle_local_options(self, options):
        if options.contains("version"):
            print(config.VERSION)
            return 0

        if options.contains("export-all"):
            print("Export has been deprecated and does nothing. Every UI file is updated on project save.")
            return 0

        return -1


if __name__ == "__main__":
    app = AakaarApplication()
    app.run(sys.argv)
