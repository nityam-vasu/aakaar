#
# AakaarNewProjectDialog
#
# Copyright (C) 2026  Matthieu Lorier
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
#   Matthieu Lorier <loriermatthieu@gmail.com>
#
# SPDX-License-Identifier: LGPL-2.1-only
#

import os

from gi.repository import Gtk, Adw, GObject, GLib
from aakaar import constants, getLogger, _, utils
from aakaar.aakaar_starters import get_starters

logger = getLogger(__name__)


@Gtk.Template(resource_path="/io/github/nityam_vasu/Aakaar/app/aakaar_np_dialog.ui")
class AakaarNewProjectDialog(Adw.Dialog):
    __gtype_name__ = "AakaarNewProjectDialog"
    __gsignals__ = {
        "create-new-project": (GObject.SignalFlags.ACTION, None, (str, str, str, str))
    }

    name_entry = Gtk.Template.Child()
    ui_filename_entry = Gtk.Template.Child()
    location_row = Gtk.Template.Child()
    toolkit_chooser = Gtk.Template.Child()
    starter_row = Gtk.Template.Child()
    problem_label = Gtk.Template.Child()
    create_button = Gtk.Template.Child()

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        home = GLib.get_home_dir()
        projects = os.path.join(home, "Projects")
        self.location = projects if os.path.isdir(projects) else home

        self.__all_starters = get_starters()
        self.__starters = []
        self.__filling = False
        self.starter_row.connect("notify::selected", lambda o, p: self.__update_starter())
        self.toolkit_chooser.connect("notify::active-name", lambda o, p: self.__fill_starters())
        self.__fill_starters()

    @GObject.Property(type=str)
    def starter(self):
        """Id of the template to start from"""
        return self.__starters[self.starter_row.props.selected].id

    @starter.setter
    def _set_starter(self, starter_id):
        if starter_id not in [starter.id for starter in self.__starters]:
            # It is only for the other toolkit
            starter = next(s for s in self.__all_starters if s.id == starter_id)
            self.toolkit_chooser.props.active_name = next(iter(starter.targets))
        self.starter_row.props.selected = [starter.id for starter in self.__starters].index(starter_id)

    def __fill_starters(self):
        """Only the templates which exist for the chosen toolkit"""
        chosen = self.starter if self.__starters else "blank"
        target = self.toolkit_chooser.props.active_name
        self.__starters = [s for s in self.__all_starters if target in s.targets]

        self.__filling = True
        self.starter_row.props.model = Gtk.StringList.new([starter.name for starter in self.__starters])
        ids = [starter.id for starter in self.__starters]
        self.starter_row.props.selected = ids.index(chosen) if chosen in ids else 0
        self.__filling = False
        self.__update_starter()

    def __update_starter(self):
        if self.__filling:
            return
        self.starter_row.props.subtitle = self.__starters[self.starter_row.props.selected].description

    @GObject.Property(type=str)
    def location(self):
        return self.__location

    @location.setter
    def location(self, location):
        self.__location = location
        self.location_row.props.subtitle = utils.friendly_homedir(location)
        self.__update_problem()

    def __get_paths(self):
        """Project and screen files"""
        name = os.path.splitext(self.name_entry.props.text.strip())[0]
        uiname = self.ui_filename_entry.props.text.strip() or name + ".ui"
        return os.path.join(self.location, name + constants.PROJECT_EXTENSION), os.path.join(self.location, uiname)

    def __get_problem(self):
        """The entry with something wrong and what to do about it"""
        name = self.name_entry.props.text.strip()
        filename, uipath = self.__get_paths()

        if "/" in name:
            return self.name_entry, _("The name can not have a slash.")
        elif os.path.exists(filename):
            return self.name_entry, _("There is a project with this name in the folder. Try another name.")
        elif os.path.exists(uipath):
            return self.ui_filename_entry, _("There is a file with this name in the folder. Try another name.")

        return None, None

    def __update_problem(self):
        named = bool(self.name_entry.props.text.strip())
        entry, problem = self.__get_problem() if named else (None, None)

        for row in (self.name_entry, self.ui_filename_entry):
            row.remove_css_class("error")
        if entry:
            entry.add_css_class("error")

        self.problem_label.props.label = problem or ""
        self.problem_label.props.visible = problem is not None
        self.create_button.set_sensitive(named and problem is None)

    @Gtk.Template.Callback("on_name_entry_changed")
    def __on_name_entry_changed(self, entry):
        name = os.path.splitext(entry.get_text().strip())[0]

        self.ui_filename_entry.set_text(name + ".ui" if name else "")
        self.ui_filename_entry.set_sensitive(bool(name))
        self.__update_problem()

    @Gtk.Template.Callback("on_ui_filename_entry_changed")
    def __on_ui_filename_entry_changed(self, entry):
        self.__update_problem()

    @Gtk.Template.Callback("on_entry_activated")
    def __on_entry_activated(self, entry):
        if self.create_button.get_sensitive():
            self.create_button.emit("clicked")

    @Gtk.Template.Callback("on_location_button_clicked")
    def __on_location_button_clicked(self, button):
        def dialog_callback(dialog, res):
            try:
                self.location = dialog.select_folder_finish(res).get_path()
            except Exception as e:
                # Closed without choosing one
                logger.debug(e)

        dialog = Gtk.FileDialog(title=_("Choose a folder for the project"), modal=True)
        dialog.select_folder(self.props.root, None, dialog_callback)

    @Gtk.Template.Callback("on_create_button_clicked")
    def __on_create_button_clicked(self, button):
        # Somebody could have made the files in the meantime
        self.__update_problem()
        if not self.create_button.get_sensitive():
            return

        filename, uipath = self.__get_paths()
        self.emit("create-new-project", self.toolkit_chooser.props.active_name, filename, uipath, self.starter)
