#
# AakaarWindow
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
import locale
import tempfile

from gi.repository import GLib, GObject, Gio, Gdk, Gtk, Pango, Adw, GtkSource
from .aakaar_tutor import AakaarTutor, AakaarTutorState
from .aakaar_agent_common import describe
from .aakaar_agent_dialog import AakaarAgentDialog
from .aakaar_agent_changes_dialog import AakaarAgentChangesDialog
from .aakaar_note_dialog import AakaarNoteDialog
from .aakaar_export_picture_dialog import AakaarExportPictureDialog
from .aakaar_history_button import AakaarHistoryButton
from .aakaar_template_dialogs import AakaarAddScreenDialog, AakaarSaveTemplateDialog
from .aakaar_review_dialog import AakaarReviewDialog
from .aakaar_error_dialog import AakaarErrorDialog, get_error_text
from .aakaar_np_dialog import AakaarNewProjectDialog
from aakaar.aakaar_contents import AakaarContents
from aakaar.aakaar_own_templates import PARTS
from aakaar.aakaar_starters import DEMO, fill_screen
from aakaar.aakaar_steps import get_undo_redo_text
from .aakaar_workbench import AakaarWorkbench
from . import aakaar_tutorial

from aakaar import (
    AakaarBaseFileMonitor,
    AakaarCSS,
    AakaarGResource,
    AakaarLiveWatch,
    AakaarObject,
    AakaarProject,
    AakaarProjectWatch,
    AakaarUI,
    _,
    config,
    constants,
    getLogger,
    ngettext,
    utils,
)
from aakaar.app import (
    AakaarGResourceEditor,
    AakaarProjectSettings,
    AakaarTypeChooserPopover,
    notification_center,
)

from aakaar.aakaar_backup import AakaarBackup, list_lost_work
from aakaar.aakaar_blueprint import AakaarBlueprintError
from aakaar.aakaar_compare import get_changes
from aakaar.aakaar_export import export_zip, import_zip
from aakaar.aakaar_look import can_take_look, give_look, take_look
from aakaar.aakaar_mcp_state import APP_ID, RELEASE_ID
from aakaar.aakaar_placement import (
    can_wrap, duplicate_elements, history_group, paste_elements, step_elements, wrap_elements
)
from aakaar.aakaar_plain_names import get_file_name, get_new_file_name, get_object_name, get_type_name
from aakaar.aakaar_update import update_project
from aakaar.aakaar_versions import add_version

logger = getLogger(__name__)

GObject.type_ensure(AakaarGResourceEditor.__gtype__)


@Gtk.Template(resource_path="/io/github/nityam_vasu/Aakaar/app/aakaar_window.ui")
class AakaarWindow(Adw.ApplicationWindow):
    __gtype_name__ = "AakaarWindow"

    __gsignals__ = {
        "project-closed": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "project-saved": (GObject.SignalFlags.RUN_FIRST, None, (AakaarProject,)),
    }

    open_filter = Gtk.Template.Child()
    gtk4_filter = Gtk.Template.Child()
    gtk3_filter = Gtk.Template.Child()
    gtk_builder_filter = Gtk.Template.Child()
    blueprint_filter = Gtk.Template.Child()
    glade_filter = Gtk.Template.Child()
    css_filter = Gtk.Template.Child()
    gresource_filter = Gtk.Template.Child()

    headerbar = Gtk.Template.Child()
    disk_banner = Gtk.Template.Child()
    title = Gtk.Template.Child()
    recent_menu = Gtk.Template.Child()
    open_button = Gtk.Template.Child()
    add_button = Gtk.Template.Child()
    settings_button = Gtk.Template.Child()
    undo_button = Gtk.Template.Child()
    redo_button = Gtk.Template.Child()
    stack = Gtk.Template.Child()

    # Start screen
    logo = Gtk.Template.Child()
    version_label = Gtk.Template.Child()
    front_notification_list_view = Gtk.Template.Child()

    # Notification
    notification_button = Gtk.Template.Child()
    notification_list_view = Gtk.Template.Child()

    # Window message
    message_revealer = Gtk.Template.Child()
    message_label = Gtk.Template.Child()

    # Workspace
    workspace_stack = Gtk.Template.Child()
    view = Gtk.Template.Child()
    source_view = Gtk.Template.Child()
    list_view = Gtk.Template.Child()
    type_chooser = Gtk.Template.Child()
    editor_stack = Gtk.Template.Child()
    ui_editor = Gtk.Template.Child()
    object_editor = Gtk.Template.Child()
    css_editor = Gtk.Template.Child()
    gresource_editor = Gtk.Template.Child()

    # Tutor widgets
    intro_button = Gtk.Template.Child()
    menu_button = Gtk.Template.Child()

    # Properties
    current_file_object = GObject.Property(type=AakaarBaseFileMonitor, flags=GObject.ParamFlags.READWRITE)
    source_style = GObject.Property(type=GtkSource.StyleScheme, flags=GObject.ParamFlags.READWRITE)

    # Settings
    completed_intro = GObject.Property(type=bool, default=False, flags=GObject.ParamFlags.READWRITE)

    MAXIMIZED = 1 << 2
    FULLSCREEN = 1 << 4

    __portal_access_msg = _(
        "Aakaar will not have access to the file for save because it is outside of your home directory. "
        "Consider using Flatseal or flatpak to give permissions to the host directory."
    )

    def __init__(self, **kwargs):
        self.__project = None
        self.__last_saved_index = None
        self.__last_saved_index_version = None
        self.workbench = None

        super().__init__(**kwargs)

        self.history_button = AakaarHistoryButton(visible=False)
        self.history_button.connect("step-selected", lambda button, index: self.go_to_step(index))

        # What is there if the application stops without asking to save
        self.__backup = AakaarBackup(self.__needs_saving)
        self.__watch = AakaarProjectWatch()
        self.__watch.connect("changed", self.__on_disk_changed)
        # What an agent does is shown while it works. Where in the history the last of it is, None if all of it is saved
        self.__live = AakaarLiveWatch()
        self.__live.connect("changed", self.__show_live)
        self.__live_position = None
        self.__live_time = 0
        self.__live_known = []
        self.__live_selection = None
        self.review_dialog = None

        self.gtk4_import_filters = Gio.ListStore()

        for filter in [
            self.gtk4_filter,
            self.gtk_builder_filter,
            self.blueprint_filter,
            self.css_filter,
            self.gresource_filter
        ]:
            self.gtk4_import_filters.append(filter)

        self.gtk3_import_filters = Gio.ListStore()
        for filter in [self.gtk3_filter, self.gtk_builder_filter, self.glade_filter, self.css_filter, self.gresource_filter]:
            self.gtk3_import_filters.append(filter)

        self.__recent_manager = self.__get_recent_manager()

        self.actions = {}

        for action in [
            "about",
            "agent_changes",
            "add_from_template",
            "agent_connection",
            "add_css",
            "add_gresource",
            "add_object",
            "add_object_toplevel",
            "add_placeholder",
            "add_placeholder_row",
            "add_ui",
            "clear",
            "close",
            "contact",
            "copy_look",
            "paste_look",
            "move_earlier",
            "move_later",
            "copy",
            "create_new",
            "cut",
            "debug",
            "delete",
            "duplicate",
            "import",
            "import_directory",
            "inspect",
            "intro",
            "open",
            "open_inspector",
            "paste",
            "redo",
            "remove_parent",
            "remove_placeholder",
            "remove_placeholder_row",
            "save",
            "export_picture",
            "export_ui",
            "my_versions",
            "save_as",
            "save_template",
            "add_note",
            "settings",
            "show_workspace",
            "toggle_hidden",
            "undo",
            "workspace_restart",
        ]:
            gaction = Gio.SimpleAction.new(action, None)
            gaction.connect("activate", getattr(self, f"_on_{action}_activate"))
            self.actions[action] = gaction
            self.add_action(gaction)

        # Actions with parameters and state
        for action, parameter_type, state_type, state in [
            ("add_parent", "s", None, None),
            ("put_in", "s", None, None),
            ("open_recent", "s", None, None),
            ("workspace_theme", "s", "s", ""),
        ]:
            if state_type is None:
                gaction = Gio.SimpleAction.new(action, GLib.VariantType.new(parameter_type))
            else:
                gaction = Gio.SimpleAction.new_stateful(
                    action, GLib.VariantType.new(parameter_type), GLib.Variant(state_type, state)
                )
            gaction.connect("activate", getattr(self, f"_on_{action}_activate"))
            self.actions[action] = gaction
            self.add_action(gaction)

        # Add global accelerators
        action_map = [
            ("win.save", ["<Primary>s"]),
            ("win.save_as", ["<Shift><Primary>s"]),
            ("win.import", ["<Primary>i"]),
            ("win.close", ["<Primary>w"]),
            ("win.undo", ["<Primary>z"]),
            ("win.redo", ["<Primary><shift>z"]),
            ("win.copy", ["<Primary>c"]),
            ("win.paste", ["<Primary>v"]),
            ("win.cut", ["<Primary>x"]),
            ("win.duplicate", ["<Primary>d"]),
            ("win.copy_look", ["<Primary><Alt>c"]),
            ("win.paste_look", ["<Primary><Alt>v"]),
            ("win.move_earlier", ["<Alt>Up"]),
            ("win.move_later", ["<Alt>Down"]),
            ("win.delete", ["Delete"]),
            ("win.create_new", ["<Primary>n"]),
            ("win.open", ["<Primary>o"]),
            ("win.add_placeholder", ["<Primary>Insert", "<Primary>KP_Insert", "<Primary>KP_Add", "<Primary>plus"]),
            (
                "win.remove_placeholder",
                ["<Primary>Delete", "<Primary>KP_Delete", "<Primary>KP_Subtract", "<Primary>minus"],
            ),
            (
                "win.add_placeholder_row",
                [
                    "<Primary><shift>Insert",
                    "<Primary><shift>KP_Insert",
                    "<Primary><shift>KP_Add",
                    "<Primary><shift>plus",
                ],
            ),
            (
                "win.remove_placeholder_row",
                [
                    "<Primary><shift>Delete",
                    "<Primary><shift>KP_Delete",
                    "<Primary><shift>KP_Subtract",
                    "<Primary><shift>minus",
                ],
            ),
            ("win.show-help-overlay", ["<Primary>question"]),
            ("win.debug", ["<Shift><Primary>d"]),
        ]

        app = self.props.application
        for action, accelerators in action_map:
            app.set_accels_for_action(action, accelerators)

        # Set shortcuts window
        builder = Gtk.Builder()
        builder.add_from_resource("/io/github/nityam_vasu/Aakaar/app/aakaar_shortcuts.ui")
        self.shortcut_window = builder.get_object("shortcuts")
        self.set_help_overlay(self.shortcut_window)

        # New project dialog
        self.new_project_dialog = None
        # The .cmb file which stays like that
        self.__cambalache_filename = None

        self.version_label.props.label = f"version {config.VERSION}"
        if APP_ID != RELEASE_ID:
            # Stripes in the title bar, to know it from the released one
            self.add_css_class("devel")

        # Their tooltips say what will be undone, and nothing when there is nothing to undo
        for button, name in [(self.undo_button, _("Undo")), (self.redo_button, _("Redo"))]:
            button.update_property([Gtk.AccessibleProperty.LABEL], [name])
        self.menu_button.update_property([Gtk.AccessibleProperty.LABEL], [_("Main menu")])

        self.tutor = None
        self.tutor_waiting_for_user_action = False

        self.__clipboard_enabled = True
        # From one element for others, also in another project
        self.copied_look = None
        self.__message_timeout_id = None

        # Create settings object
        self.settings = Gio.Settings(schema_id="io.github.nityam_vasu.Aakaar")
        self.window_settings = Gio.Settings(schema_id="io.github.nityam_vasu.Aakaar.state.window")

        # Settings list
        settings = ["completed-intro"]

        # Bind settings
        for prop in settings:
            self.settings.bind(prop, self, prop.replace("-", "_"), Gio.SettingsBindFlags.DEFAULT)
        self.settings.connect("changed::keep-changes", self.__check_disk)

        # The first time there is nothing to load. GTK makes it smaller if it does not fit in the screen
        self.set_default_size(1280, 800)
        self.__load_window_state()
        self.__update_actions()

        app.props.style_manager.connect("notify::dark", lambda o, p: self.__update_dark_mode())

        # Bind preview
        hide_placeholders_button = Gtk.ToggleButton(tooltip_text=_("Hide placeholders"), icon_name="view-conceal-symbolic")
        self.type_chooser.content.append(hide_placeholders_button)

        GObject.Object.bind_property(
            hide_placeholders_button,
            "active",
            self.view,
            "preview",
            GObject.BindingFlags.SYNC_CREATE | GObject.BindingFlags.BIDIRECTIONAL,
        )

        # The previous layout is still there for who needs it
        if os.environ.get("AAKAAR_UI_SHELL") != "classic":
            self.workbench = AakaarWorkbench()
            self.workbench.adopt(self)
            builder.get_object("workbench_shortcuts").set_visible(True)
            self.workbench.connect("notify::preview", self.__check_disk)
            self.workbench.code_editor.connect("notify::changed", self.__on_code_changed_notify)
            for prop in ["can-undo", "can-redo"]:
                self.workbench.code_editor.view.buffer.connect(f"notify::{prop}", self.__on_code_changed_notify)
            self.type_chooser.connect("notify::selected-type", self.__on_selected_type_notify)
            self.actions["intro"].set_enabled(False)
            self.__update_action_intro()

        self.view.connect("notify::gtk-theme", self.__on_view_gtk_theme_notify)
        self.connect("notify::focus-widget", self.__on_focus_widget_notify)
        self.connect("close-request", self.__on_close_request)
        self.connect("map", lambda o: self.__update_dark_mode())

        self.__recent_manager.connect("changed", lambda rm: self.__update_recent_menu())
        self.__update_recent_menu()

        self.notification_list_view.notification_center = notification_center
        self.front_notification_list_view.notification_center = notification_center
        notification_center.store.connect("items-changed", self.__on_notification_center_store_items_changed)
        self.__update_notification_status()

    def __get_recent_manager(self):
        # Load the user host recently used file
        if os.environ.get("container", None) == "flatpak":
            recently_used = os.path.join(GLib.get_home_dir(), ".local", "share", "recently-used.xbel")
            if os.path.exists(recently_used):
                return Gtk.RecentManager(filename=recently_used)

        # Fallback to default
        return Gtk.RecentManager.get_default()

    def __on_view_gtk_theme_notify(self, obj, pspec):
        self.actions["workspace_theme"].set_state(GLib.Variant("s", obj.props.gtk_theme))

    @GObject.Property(type=AakaarProject)
    def project(self):
        return self.__project

    @project.setter
    def _set_project(self, project):
        if self.__project:
            self.__project.disconnect_by_func(self.__on_project_filename_notify)
            self.__project.disconnect_by_func(self.__on_project_saved)
            self.__project.disconnect_by_func(self.__on_project_selection_changed)
            self.__project.disconnect_by_func(self.__on_project_gresource_changed)
            self.__project.disconnect_by_func(self.__on_project_changed)

        self.__project = project
        self.view.project = project
        self.type_chooser.project = project
        self.list_view.project = project
        self.__saved_contents = None
        if self.workbench:
            self.workbench.project = project
            self.history_button.project = project
            if project:
                self.__remember_version()

        # Clear Editors
        self.ui_editor.object = None
        self.object_editor.object = None

        if project:
            self.__project.connect("notify::filename", self.__on_project_filename_notify)
            self.__project.connect("saved", self.__on_project_saved)
            self.__project.connect("selection-changed", self.__on_project_selection_changed)
            self.__project.connect("gresource-changed", self.__on_project_gresource_changed)
            self.__project.connect("changed", self.__on_project_changed)
            self.__on_project_selection_changed(project)

        self.__live_position = self.__live_selection = None
        self.__live_time = 0
        self.__watch.watch(project.get_files() if project else [])
        self.__live.watch(project.filename if project else None)
        self.__backup.watch(project)
        self.__update_window_title()
        self.__update_actions()

    def forget_backup(self):
        """The user said what to do with the changes"""
        self.__backup.clear()

    def __on_project_saved(self, project):
        self.__live_position = None
        self.__watch.watch(project.get_files())

    @Gtk.Template.Callback("on_disk_banner_button_clicked")
    def __on_disk_banner_button_clicked(self, banner):
        self.review_project()

    def __on_disk_changed(self, watch, changed):
        self.disk_banner.set_revealed(changed and not self.__keep_changes())
        if changed:
            self.__show_live()

    def __check_disk(self, *args):
        """Something which decides whether to ask is different now"""
        if self.disk_banner.get_revealed() and self.__keep_changes():
            self.disk_banner.set_revealed(False)
        self.__show_live()

    def __get_position(self):
        return self.project.history_index, self.project.history_index_version

    def __has_own_changes(self):
        """If the user did something which is not saved. What an agent did and is shown already is not theirs"""
        if self.__live_position is None or self.workbench and self.workbench.code_editor.changed:
            return self.__needs_saving()
        return self.__get_position() != self.__live_position

    def __is_reading(self):
        """The user tries the windows or reads what changed, nothing should change meanwhile"""
        return bool(self.workbench and self.workbench.preview or self.review_dialog and self.review_dialog.get_mapped())

    def __show_live(self, *args):
        """
        Show what an agent did and did not save yet, each time as one step which can be undone. Only if it goes on from
        what is open here, otherwise the user decides once it is saved.
        """
        if self.project is None or not self.settings.get_boolean("keep-changes") or self.__is_reading():
            return
        if (draft := self.__live.get_draft()) is None or draft.get("time", 0) <= self.__live_time:
            return

        try:
            contents, known, step = AakaarContents.from_dict(draft["contents"]), draft["known"], draft["step"]
            current = self.project.get_contents()
            if current.is_same_design(contents):
                self.__live_time = draft["time"]
                return
            agent = draft.get("client") or _("The agent")
            if self.__has_own_changes():
                self.__show_live_text(_("You changed something too. You see what {agent} does once it is saved").format(agent=agent))
                return
            if current.get_fingerprint() not in known:
                # It started with something else, or it was saved and is about to be read from there
                return

            objects = self.__get_object_keys()
            text = describe(step)
            if not update_project(self.project, contents, text):
                self.__show_live_text(_("You see what {agent} does once it is saved").format(agent=agent))
                return
        except Exception:
            # It could be from another version
            logger.warning("Could not show what an agent does", exc_info=True)
            self.__live_time = draft["time"]
            return

        self.__live_time, self.__live_known = draft["time"], known
        self.__live_position = self.__get_position()
        self.__update_actions()
        self.__follow(step, objects)
        self.__show_live_text(f"{agent}: {text}")

    def __show_live_text(self, text):
        if self.workbench:
            self.workbench.show_live(text)
        else:
            self._show_message(text)

    def __get_object_keys(self):
        return set(self.project.db.execute("SELECT ui_id, object_id FROM object;").fetchall())

    def __get_selection_keys(self):
        return [(type(item), getattr(item, "ui_id", None), getattr(item, "object_id", None)) for item in self.project.get_selection()]

    def __follow(self, step, before):
        """Select what the agent works on, unless the user selected something else"""
        project = self.project
        if any(isinstance(item, AakaarObject) for item in project.get_selection()):
            if self.__get_selection_keys() != self.__live_selection:
                return

        new = [project.get_object_by_id(*key) for key in sorted(self.__get_object_keys() - before)]
        # The outermost one of what is new
        found = next((obj for obj in new if obj and (obj.ui_id, obj.parent_id) not in
                      {(other.ui_id, other.object_id) for other in new if other}), None)
        if found is None and (name := step.get("name") or step.get("object") or step.get("source")):
            uis = [ui for ui in project.get_ui_list() if step.get("ui") in (None, ui.filename)]
            found = next((obj for ui in uis if (obj := project.get_object_by_name(ui.ui_id, name))), None)
        if found is None and (filename := step.get("filename")):
            found = next((ui for ui in project.get_ui_list() if ui.filename == filename), None)
        if found:
            project.set_selection([found])
            self.__live_selection = self.__get_selection_keys()

    def __keep_changes(self):
        """
        Take what another application changed without asking. Returns False if the user has to decide: it was not
        turned on, it would replace something of theirs, or it could not be undone
        """
        if not self.settings.get_boolean("keep-changes") or self.project is None or self.__has_own_changes():
            return False
        if self.__is_reading():
            return False
        if (loaded := self.__load_again(quiet=True)) is None:
            return False

        fresh, digests = loaded
        if any(utils.file_digest(path) != digest for path, digest in digests.items()):
            # Still being written
            return False

        current, contents = self.project.get_contents(), fresh.get_contents()
        changes = get_changes(self.__saved_contents if self.__live_position and self.__saved_contents else current, contents)
        if self.__live_position and contents.get_fingerprint() in self.__live_known and not contents.is_same_design(current):
            # The agent saved it and went on already, that is what is shown
            self.project.take_file_state(fresh)
            self.__saved_contents = contents
            self.__last_saved_index = -1
            self.__watch.watch(self.project.get_files())
        elif not self.__update_in_place(fresh):
            return False

        if n := len(changes):
            text = _("1 new change") if n == 1 else _("{n} new changes").format(n=n)
            if self.workbench:
                self.workbench.show_toast(text, action=(_("Show"), self.show_agent_changes))
            else:
                self._show_message(text)
        return True

    def __load_again(self, quiet=False):
        """The project as it is on disk and the digests of its files, None if it can not be loaded"""
        filename = self.project.filename
        try:
            # Before they are read, so that a change in the meantime is not missed
            digests = {path: utils.file_digest(path) for path in self.project.get_files()}
            return AakaarProject(filename=filename, target_tk=self.project.target_tk), digests
        except Exception as e:
            logger.warning(f"Error reloading {filename}", exc_info=not quiet)
            if quiet:
                return None
            self.present_error_to_user(_("Error loading {filename}").format(filename=os.path.basename(filename)), e)
            return None

    def review_project(self):
        """Show what another application changed, to keep or reject it"""
        if (loaded := self.__load_again()) is None:
            return

        fresh, digests = loaded
        if self.workbench:
            self.workbench.code_editor.apply()
        changes = get_changes(self.project.get_contents(), fresh.get_contents())
        if not changes:
            self.__take_version(fresh)
            return

        note = _("Rejecting them writes your version back to the files.")
        if self.__needs_saving():
            note = _("You have changes which are not saved. Keeping these replaces yours, Undo brings yours back.")

        def on_decided(dialog, keep):
            if self.project is not project:
                return
            if any(utils.file_digest(path) != digest for path, digest in digests.items()):
                # It is about something else now
                self.review_project()
            elif keep:
                self.__take_version(fresh)
                if dialog.always_button.get_active():
                    self.settings.set_boolean("keep-changes", True)
            else:
                self.__save()

        project = self.project
        self.review_dialog = AakaarReviewDialog(project, fresh, changes, note, can_stop_asking=True)
        self.review_dialog.connect("decided", on_decided)
        self.review_dialog.present(self)

    def __ask(self, heading, body, label, action):
        dialog = Adw.AlertDialog(heading=heading, body=body)
        dialog.add_response("cancel", _("Cancel"))
        dialog.add_response("accept", label)
        dialog.set_response_appearance("accept", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.connect("response", lambda d, response: action() if response == "accept" else None)
        dialog.present(self)

    def reload_project(self):
        """Take what is on disk"""
        if (loaded := self.__load_again()) is not None:
            self.__take_version(loaded[0])

    def __take_version(self, fresh):
        """fresh is the same project, loaded again. The open one keeps its place and its history if it can"""
        if self.workbench:
            self.workbench.code_editor.discard()

        if not self.__update_in_place(fresh):
            before, after = self.project.get_contents(), fresh.get_contents()
            self.__replace_project(fresh)
            add_version(fresh.filename, before, after, only_unknown=True)
            self.__on_files_taken()

    def __update_in_place(self, fresh):
        """As one step which can be undone. Returns False and changes nothing if that is not possible"""
        message = _("Take the changes of the files")
        before, after = self.project.get_contents(), fresh.get_contents()
        if not fresh.is_complete or not update_project(self.project, after, message):
            return False

        self.project.take_file_state(fresh)
        # Agents can also write the files by themselves
        add_version(self.project.filename, before, after, only_unknown=True)
        self.__saved_contents = after
        self.__on_files_taken()
        self.__watch.watch(self.project.get_files())
        return True

    def __on_files_taken(self):
        self.__live_position = None
        self.__last_saved_index = self.project.history_index
        self.__last_saved_index_version = self.project.history_index_version
        self.forget_backup()
        self.__update_actions()

    def __replace_project(self, project):
        """Show project instead, with the same things selected"""
        selection = [
            (getattr(item, "ui", item).filename, getattr(item, "name", None))
            for item in self.project.get_selection() if isinstance(item, (AakaarUI, AakaarObject))
        ]
        mode = self.workbench.mode if self.workbench else None

        self.current_file_object = None
        self.project = project

        found = []
        for ui in project.get_ui_list():
            names = [name for filename, name in selection if filename and filename == ui.filename]
            objects = [project.get_object_by_name(ui.ui_id, name) for name in names if name]
            found += [obj for obj in objects if obj] or ([ui] if names else [])
        if found:
            project.set_selection(found)
        if mode:
            self.workbench.mode = mode

    # What was not saved when the application stopped

    def __offer_lost_work(self, filename):
        """A project was opened which had changes that were not saved"""
        if not (found := list_lost_work(filename)):
            return

        work = found[0]
        date = GLib.DateTime.new_from_unix_local(int(work.time))
        dialog = Adw.AlertDialog(
            heading=_("Bring back your last changes?"),
            body=_("Aakaar stopped on {date} before they were saved. You can undo it.").format(date=date.format("%-d %B, %H:%M")),
            default_response="recover",
            close_response="later",
        )
        dialog.add_response("discard", _("Delete Them"))
        dialog.add_response("recover", _("Bring Back"))
        dialog.set_response_appearance("discard", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_response_appearance("recover", Adw.ResponseAppearance.SUGGESTED)

        def on_response(dialog, response):
            if response == "discard":
                for work in found:
                    work.remove()
            elif response == "recover" and self.project and self.project.filename == filename:
                self.__recover(found[0])

        dialog.connect("response", on_response)
        dialog.present(self)

    def __recover(self, work):
        """Bring work back into the open project, or into a new one if there is none"""
        try:
            if self.project is None or not update_project(self.project, work.contents, _("Bring back changes")):
                self.project = AakaarProject(filename=work.filename, contents=work.contents)
                self.__last_saved_index = -1
                if ui := next(iter(self.project.get_ui_list()), None):
                    self.project.set_selection([ui])
        except Exception as e:
            logger.warning("Error recovering a project", exc_info=True)
            self.present_error_to_user(_("The changes can not be brought back"), e)
            return

        self.__set_page("workspace")
        self.__update_actions()
        # There is always one copy of them
        self.__backup.save()
        work.remove()

    def recover_project(self, work):
        """From the start page"""
        if work.filename and os.path.exists(work.filename):
            self.open_project(work.filename, None, offer_lost_work=False)
            if self.project is None:
                return
        self.__recover(work)

    def remove_lost_work(self, work):
        self.__ask(
            _("Delete these changes?"),
            _("They were never saved, there is no other copy of them."),
            _("Delete"),
            lambda: (work.remove(), self.update_lost_work()),
        )

    def update_lost_work(self):
        if self.workbench:
            self.workbench.start_page.set_lost_work(list_lost_work())

    def __on_project_filename_notify(self, obj, pspec):
        self.__update_window_title()

    def __update_window_title(self):
        if self.project is None:
            self.title.props.title = "Aakaar"
            self.title.props.subtitle = ""
            return

        if self.project.filename:
            path = utils.friendly_homedir(self.project.filename)
        else:
            path = _("Untitled")

        prefix = "*" if self.__needs_saving() else ""

        self.title.props.title = prefix + os.path.basename(path)
        self.title.props.subtitle = os.path.dirname(path)

    @Gtk.Template.Callback("on_type_chooser_type_selected")
    def __on_type_chooser_type_selected(self, popover, info):
        selection = self.project.get_selection()
        obj = selection[0] if len(selection) else None

        if obj and not isinstance(obj, AakaarObject) and not isinstance(obj, AakaarUI):
            return

        device = self.get_display().get_default_seat().get_keyboard()

        # If alt is pressed, force adding object to selection
        if device and bool(device.props.modifier_state & Gdk.ModifierType.ALT_MASK):
            if obj:
                parent_id = obj.object_id if isinstance(obj, AakaarObject) else None
                self._add_object(obj.ui_id, info.type_id, None, parent_id)
                return

        # Windows and non widgets do not need a parent
        if info.is_a("GtkWidget") and not info.is_a("GtkWindow") and info.category != "toplevel":
            # Select type and let user choose which placeholder to use
            self.type_chooser.props.selected_type = info
            self.__update_action_add_object()
        elif obj:
            # Create toplevel object/window
            self._add_object(obj.ui_id, info.type_id)

    def choose_place(self, info):
        self.type_chooser.props.selected_type = info
        self.__update_action_add_object()

    def __on_selected_type_notify(self, chooser, pspec):
        info = chooser.selected_type
        message = _("Click an empty place on the canvas to add {type}").format(type=get_type_name(info.type_id)) if info else None
        self._show_message(message)

    @Gtk.Template.Callback("on_type_chooser_chooser_popup")
    def __on_type_chooser_chooser_popup(self, chooser, popup):
        self._show_message(_("Hold Alt to choose the place"))

    @Gtk.Template.Callback("on_type_chooser_chooser_popdown")
    def __on_type_chooser_chooser_popdown(self, chooser, popup):
        self._show_message(None)

    @Gtk.Template.Callback("on_view_placeholder_selected")
    def __on_view_placeholder_selected(self, view, ui_id, object_id, layout, position, child_type):
        info = self.type_chooser.selected_type

        if info is not None:
            self._add_object(ui_id, info.type_id, None, object_id, layout, position, child_type)

        self.type_chooser.selected_type = None

    @Gtk.Template.Callback("on_view_placeholder_activated")
    def __on_view_placeholder_activated(self, view, ui_id, object_id, layout, position, child_type):
        obj = self.project.get_object_by_id(ui_id, object_id)
        popover = AakaarTypeChooserPopover(pointing_to=utils.get_pointing_to(self.view), parent_type_id=obj.type_id)
        popover.set_parent(self.view)

        popover.project = self.project

        popover.connect(
            "type-selected",
            lambda o, info: self._add_object(ui_id, info.type_id, None, object_id, layout, position, child_type),
        )
        popover.popup()

    def __on_focus_widget_notify(self, obj, pspec):
        widget = self.props.focus_widget

        types = [Gtk.Text, Gtk.TextView]
        focused_widget_needs = True

        for type in types:
            if isinstance(widget, type):
                focused_widget_needs = False
                break

        self.__clipboard_enabled = focused_widget_needs
        self.__update_action_clipboard()

    def __update_dark_mode(self):
        if self.props.application.props.style_manager.props.dark:
            self.source_style = GtkSource.StyleSchemeManager.get_default().get_scheme("Adwaita-dark")
            paintable = Gtk.Svg(resource="/io/github/nityam_vasu/Aakaar/app/images/logo-dark.svg")
            self.add_css_class("dark")
        else:
            paintable = Gtk.Svg(resource="/io/github/nityam_vasu/Aakaar/app/images/logo.svg")
            self.remove_css_class("dark")
            self.source_style = GtkSource.StyleSchemeManager.get_default().get_scheme("tango")

        self.logo.props.paintable = paintable

    def __is_project_visible(self):
        page = self.stack.get_visible_child_name()
        return self.project and page == "workspace"

    def __set_page(self, page):
        self.stack.set_visible_child_name(page)
        self.__update_actions()
        if page == "aakaar":
            self.update_lost_work()

    def __update_action_undo_redo(self):
        if self.__is_project_visible():
            undo_msg, redo_msg = get_undo_redo_text(self.project) if self.workbench else self.project.get_undo_redo_msg()
            undo_text = _("Undo: {action}").format(action=undo_msg) if undo_msg is not None else None
            redo_text = _("Redo: {action}").format(action=redo_msg) if redo_msg is not None else None
            self.undo_button.set_tooltip_text(undo_text)
            self.redo_button.set_tooltip_text(redo_text)

            history_index = self.project.history_index
            history_index_max = self.project.history_index_max
            bench = self.workbench
            self.actions["undo"].set_enabled(history_index > 0 or bool(bench and bench.can_undo_code))
            self.actions["redo"].set_enabled(history_index < history_index_max or bool(bench and bench.can_redo_code))
            self.history_button.set_sensitive(history_index_max > 0)
        else:
            self.history_button.set_sensitive(False)
            self.actions["undo"].set_enabled(False)
            self.actions["redo"].set_enabled(False)

    def __update_action_clipboard(self):
        has_selection = False

        if self.__clipboard_enabled and self.__is_project_visible():
            sel = self.project.get_selection()
            if sel:
                # We can delete a UI too
                self.actions["delete"].set_enabled(True)

                for obj in sel:
                    if isinstance(obj, AakaarObject):
                        has_selection = True
                        break

            # FIXME: Should we enable copy for AakaarUI?
            for action in ["copy", "cut", "duplicate"]:
                self.actions[action].set_enabled(has_selection)
        else:
            for action in ["copy", "cut", "duplicate", "delete"]:
                self.actions[action].set_enabled(False)

        looks = [obj for obj in self.project.get_selection() if can_take_look(obj)] if self.__is_project_visible() else []
        for action in ["copy_look", "move_earlier", "move_later"]:
            self.actions[action].set_enabled(bool(looks))
        self.actions["put_in"].set_enabled(bool(looks) and can_wrap(self.project, looks))
        self.actions["paste_look"].set_enabled(bool(looks) and self.copied_look is not None)

        self.__update_action_clipboard_paste()

    def __update_action_clipboard_paste(self):
        if self.__clipboard_enabled and self.__is_project_visible():
            self.actions["paste"].set_enabled(self.project.clipboard_count() > 0)
        else:
            self.actions["paste"].set_enabled(False)

    def __on_project_changed(self, project):
        self.__update_action_undo_redo()
        self.__update_action_save()

    def __update_gresource_view(self):
        if self.workspace_stack.get_visible_child_name() != "gresource":
            return

        sel = self.project.get_selection()
        if len(sel) < 1:
            return

        obj = sel[0]

        if isinstance(obj, AakaarGResource):
            gresource_id = obj.gresources_bundle.gresource_id
            resource_xml = self.project.db.gresource_tostring(gresource_id)
        else:
            resource_xml = ""

        self.source_view.buffer.set_text(resource_xml)

    def __on_project_gresource_changed(self, project, gresource, field):
        self.__update_gresource_view()

    def __on_project_selection_changed(self, project):
        selection = project.get_selection()
        self.__update_action_clipboard()

        obj = selection[0] if selection else None

        if isinstance(obj, AakaarUI):
            self.ui_editor.object = obj
            self.current_file_object = obj
            self.workspace_stack.set_visible_child_name("ui")
            self.editor_stack.set_visible_child_name("ui")
            obj = None
        elif isinstance(obj, AakaarObject):
            self.current_file_object = obj.ui
            self.workspace_stack.set_visible_child_name("ui")
            self.editor_stack.set_visible_child_name("object")
            if obj:
                self.__user_message_by_type(obj.info)
        elif isinstance(obj, AakaarCSS):
            self.current_file_object = None
            self.css_editor.object = obj
            if self.workbench:
                self.workspace_stack.set_visible_child_name("ui")
            self.editor_stack.set_visible_child_name("css")
            obj = None
        elif isinstance(obj, AakaarGResource):
            self.current_file_object = obj
            self.gresource_editor.object = obj
            self.workspace_stack.set_visible_child_name("gresource")
            self.editor_stack.set_visible_child_name("gresource")
            self.__update_gresource_view()
            obj = None

        self.object_editor.object = obj

        self.actions["add_parent"].set_enabled(obj is not None)

        self.__update_action_add_object()
        self.__update_action_remove_parent()

        if not selection:
            self.workspace_stack.set_visible_child_name("ui")
            self.editor_stack.set_visible_child_name("empty")

    def __update_action_intro(self):
        enabled = False

        # The introduction points at widgets of the classic layout
        if not self.completed_intro and self.workbench is None:
            enabled = True
            self.intro_button.props.tooltip_text = _("Start interactive introduction")

        self.intro_button.set_visible(enabled)

    def __update_action_add_object(self):
        object_selected = False

        if self.project:
            selection = self.project.get_selection()
            has_project = self.__is_project_visible()
            has_selection = len(selection) > 0
            has_info = self.type_chooser.props.selected_type is not None
            enabled = has_project and has_selection and has_info
            object_selected = has_selection and isinstance(selection[0], AakaarObject)
        else:
            enabled = False

        for action in ["add_object", "add_object_toplevel"]:
            self.actions[action].set_enabled(enabled)

    def __update_action_remove_parent(self):
        if self.project is None:
            self.actions["remove_parent"].set_enabled(False)
            return

        selection = self.project.get_selection()
        obj = selection[0] if len(selection) else None

        if obj and isinstance(obj, AakaarObject) and obj.parent_id and obj.parent.n_items == 1:
            self.actions["remove_parent"].set_enabled(True)
            return

        self.actions["remove_parent"].set_enabled(False)

    def __needs_saving(self):
        if self.project is None:
            return False

        if self.workbench and self.workbench.code_editor.changed:
            return True

        return self.__is_project_visible() and (
            self.project.history_index != self.__last_saved_index or
            self.project.history_index_version != self.__last_saved_index_version
        )

    def __update_action_save(self):
        changed = self.__needs_saving()

        self.__update_window_title()

        self.actions["save"].set_enabled(changed)
        if changed:
            self.title.add_css_class("changed")
        else:
            self.title.remove_css_class("changed")

    def __update_actions(self):
        has_project = self.__is_project_visible()

        for action in [
            "add_css",
            "add_from_template",
            "add_gresource",
            "add_ui",
            "close",
            "debug",
            "delete",
            "export_picture",
            "export_ui",
            "my_versions",
            "save_template",
            "add_note",
            "import",
            "import_directory",
            "agent_changes",
            "save_as",
            "settings",
        ]:
            self.actions[action].set_enabled(has_project)

        self.__update_action_save()
        self.__update_action_intro()
        self.__update_action_clipboard()
        self.__update_action_undo_redo()
        self.__update_action_add_object()
        self.__update_action_remove_parent()

    def __file_open_dialog_new(self, title, filter_obj=None, accept_label=None, use_project_dir=False, filters=None):
        dialog = Gtk.FileDialog(
            modal=True,
            title=title,
            default_filter=filter_obj,
            filters=filters,
            accept_label=accept_label,
        )

        if use_project_dir and self.project and self.project.filename:
            dialog.set_initial_folder(Gio.File.new_for_path(os.path.dirname(self.project.filename)))

        return dialog

    def present_error_to_user(self, message, error):
        """Explain an exception"""
        if self.workbench:
            text, details = get_error_text(error)
            self.present_message_to_user(message, secondary_text=text, details=[details] if details else None)
        else:
            self.present_message_to_user(message, secondary_text=str(error))

    def present_message_to_user(self, message, secondary_text=None, details=None):
        if self.workbench:
            self.error_dialog = AakaarErrorDialog(message, secondary_text, "\n".join(details) if details else None)
            self.error_dialog.present(self)
            return

        # TODO: replace with custom widget

        dialog = Gtk.MessageDialog(
            transient_for=self,
            text=message,
            secondary_text=secondary_text,
            modal=True,
            use_markup=True,
            secondary_use_markup=True,
        )

        dialog.add_button(_("Copy to clipboard"), 1)
        dialog.add_button(_("Close"), Gtk.ResponseType.CLOSE)

        if details:
            sw = Gtk.ScrolledWindow(
                vexpand=True,
                propagate_natural_width=True,
                propagate_natural_height=True,
                max_content_width=800,
                max_content_height=480,
            )
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            sw.set_child(box)

            for detail in details:
                box.append(
                    Gtk.Label(
                        label=detail,
                        use_markup=True,
                        halign=Gtk.Align.START,
                        xalign=0.0,
                        max_width_chars=120,
                        wrap_mode=Pango.WrapMode.WORD,
                    )
                )
            dialog.props.message_area.append(sw)

        def on_response(dialog, response):
            if response == 1:
                clip = self.get_clipboard()
                details_string = '\n'.join(details or [])
                clip.set(f"{message}\n{secondary_text}\n{details_string}")
            else:
                dialog.destroy()

        dialog.connect("response", on_response)
        dialog.present()

    def __check_if_filename_is_in_portal(self, filename):
        if os.environ.get("FLATPAK_ID", None) != APP_ID:
            return False

        return filename.startswith(f"/run/user/{os.getuid()}/doc/")

    def import_ui(self, filename, target_tk=None, autoselect=True, present_errors=True):
        if self.project is None:
            dirname = os.path.dirname(filename)
            basename = os.path.basename(filename)
            name, ext = os.path.splitext(basename)

            if not target_tk:
                target_tk = AakaarProject.get_target_from_ui_file(filename)

            if not target_tk:
                self.ask_gtk_version(filename)
                return (None, None)

            self.project = AakaarProject(
                filename=os.path.join(dirname, name + constants.PROJECT_EXTENSION), target_tk=target_tk
            )
            self.__set_page("workspace")
            self.__update_actions()

        # Check if its already imported
        ui = self.project.get_ui_by_filename(filename)

        if ui:
            if autoselect:
                self.project.set_selection([ui])
            return (None, None)

        try:
            if self.__check_if_filename_is_in_portal(filename):
                raise Exception(self.__portal_access_msg)

            ui, msg, detail = self.project.import_file(filename)

            if autoselect:
                self.project.set_selection([ui])

            if msg:
                details = "\n".join(detail)
                logger.warning(f"Error parsing {filename}\n{details}")

                filename = os.path.basename(filename)
                name, ext = os.path.splitext(filename)
                title = _("Error importing {filename}").format(filename=os.path.basename(filename))

                if len(msg) > 1:
                    # Translators: This is used to create a unordered list of unsupported features to show the user
                    list = [_("    • {message}").format(message=message) for message in msg]

                    # Translators: This will be the heading of a list of unsupported features
                    first_msg = _("Some things in the file are not supported:")

                    # Translators: this is the last message after the list of unsupported features
                    last_msg = _("Your file will be saved as '{name}.aakaar.ui' to avoid data loss.").format(name=name)

                    unsupported_features_list = [first_msg] + list + [last_msg]
                    if present_errors:
                        self.present_message_to_user(title, details=unsupported_features_list)

                    return (title, "\n".join(unsupported_features_list))
                else:
                    unsupported_feature = msg[0]
                    text = _(
                        "Aakaar found {unsupported_feature}\n"
                        "Your file will be saved as '{name}.aakaar.ui' to avoid data loss."
                    ).format(unsupported_feature=unsupported_feature, name=name)

                    if present_errors:
                        self.present_message_to_user(title, secondary_text=text)

                    return (title, text)

            # All good!
            return (None, None)
        except Exception as e:
            filename = os.path.basename(filename)
            logger.warning(f"Error loading {filename}", exc_info=True)

            title = _("Error importing {filename}").format(filename=filename)
            msg = str(e)

            if present_errors:
                self.present_error_to_user(title, e)

            return (title, msg)

    def ask_gtk_version(self, filename):
        basename = os.path.basename(filename)

        # Closing the dialog is the same as Cancel
        dialog = Adw.AlertDialog(
            heading=_("Is {filename} for GTK 3 or GTK 4?").format(filename=basename),
            body=_("The file does not say it. New applications use GTK 4."),
            default_response="gtk-4.0",
            close_response="cancel",
        )
        dialog.add_response("cancel", _("Cancel"))
        dialog.add_response("gtk+-3.0", "GTK 3")
        dialog.add_response("gtk-4.0", "GTK 4")

        def on_response(dialog, response):
            if response != "cancel":
                self.import_ui(filename, target_tk=response)

        dialog.connect("response", on_response)
        dialog.present(self)

    def create_project(self, target_tk, filename, uipath, starter="blank"):
        if self.project:
            return

        project = AakaarProject(filename=filename, target_tk=target_tk)
        project.use_modern_look()
        # Not saved yet
        self.__last_saved_index = project.history_index
        self.__last_saved_index_version = project.history_index_version

        # Create UI and select it
        ui = project.add_ui(uipath)
        if starter != "blank":
            fill_screen(ui, starter)
            # Nobody wants to go back to an empty screen, or to half of it
            project.clear_history()
            self.__last_saved_index = -1

        if starter == DEMO:
            # Closing it without changes should not ask anything
            ui.filename = "notes.ui"
            project.clear_history()
            self.__last_saved_index = project.history_index
            self.__last_saved_index_version = project.history_index_version

        self.project = project
        project.set_selection([ui])

        self.__set_page("workspace")
        self.__update_actions()

    def open_project(self, filename, target_tk, offer_lost_work=True):
        try:
            if filename is not None:
                content_type = utils.content_type_guess(filename)

                if content_type in ["application/x-gtk-builder", "application/x-glade"]:
                    if target_tk is None:
                        target_tk = AakaarProject.get_target_from_ui_file(filename)

                    if target_tk is None and filename is not None:
                        self.ask_gtk_version(filename)
                        return

                    self.import_ui(filename, target_tk=target_tk)
                elif content_type not in constants.PROJECT_MIME_TYPES:
                    raise Exception(_("Unknown file type {content_type}").format(content_type=content_type))

            if self.project is None:
                self.project = AakaarProject(filename=filename, target_tk=target_tk)

            self.__last_saved_index = self.project.history_index
            self.__last_saved_index_version = self.project.history_index_version
            self.__set_page("workspace")
            self.__update_actions()
            if offer_lost_work and filename and self.project.filename == filename:
                self.__offer_lost_work(filename)
        except Exception as e:
            filename = os.path.basename(filename)
            logger.warning(f"Error loading {filename}", exc_info=True)
            self.present_error_to_user(_("Error loading {filename}").format(filename=filename), e)

    def __app_activate_open(self, filename, target_tk=None):
        if self.__check_if_filename_is_in_portal(filename):
            self.present_message_to_user(
                _("Error opening {filename}").format(filename=os.path.basename(filename)),
                secondary_text=self.__portal_access_msg
            )
            return

        if filename.lower().endswith(".zip"):
            self.__choose_folder_for_zip(filename)
            return

        self.props.application.activate_action("open", GLib.Variant("(ss)", (filename, target_tk or "")))

    def __choose_folder_for_zip(self, filename):
        def dialog_callback(dialog, res):
            try:
                folder = dialog.select_folder_finish(res)
            except GLib.Error:
                # They changed their mind
                return
            self.open_zip(filename, folder.get_path())

        dialog = self.__file_open_dialog_new(_("Choose where to put the project"), accept_label=_("Put it here"))
        dialog.set_initial_folder(Gio.File.new_for_path(os.path.dirname(filename)))
        dialog.select_folder(self, None, dialog_callback)

    def open_zip(self, filename, folder):
        """Unpack an exported project into folder and open it"""
        try:
            path = import_zip(filename, folder)
        except Exception as e:
            logger.warning(f"Error opening {filename}", exc_info=True)
            self.present_error_to_user(_("Error opening {filename}").format(filename=os.path.basename(filename)), e)
            return
        self.__app_activate_open(path)

    def _on_open_activate(self, action, data):
        def dialog_callback(dialog, res):
            try:
                file = dialog.open_finish(res)
                self.__app_activate_open(file.get_path())
            except Exception as e:
                logger.warning(f"Error {e}")

        dialog = self.__file_open_dialog_new(_("Choose project to open"), filter_obj=self.open_filter)
        dialog.open(self, None, dialog_callback)

    def _on_create_new_activate(self, action, data):
        self.new_project()

    def open_demo(self):
        self.props.application.activate_action("new", GLib.Variant("(ssss)", ("gtk-4.0", "", "", DEMO)))

    def import_screen(self):
        """Start a project from a screen made somewhere else"""

        def dialog_callback(dialog, res):
            try:
                file = dialog.open_finish(res)
            except Exception as e:
                # Closed without choosing one
                logger.debug(e)
                return
            self.__app_activate_open(file.get_path())

        file_filter = Gtk.FileFilter(name=_("Screens (.ui, .glade)"), patterns=["*.ui", "*.glade"])
        dialog = self.__file_open_dialog_new(_("Choose a screen"), filter_obj=file_filter, accept_label=_("Import"))
        dialog.open(self, None, dialog_callback)

    def convert_project(self):
        """Choose a Cambalache project and make an Aakaar one out of it"""

        def dialog_callback(dialog, res):
            try:
                file = dialog.open_finish(res)
            except Exception as e:
                # Closed without choosing one
                logger.debug(e)
                return
            self.convert_file(file.get_path())

        file_filter = Gtk.FileFilter(name=_("Cambalache projects (.cmb)"), patterns=["*.cmb"])
        dialog = self.__file_open_dialog_new(_("Choose a project to convert"), filter_obj=file_filter, accept_label=_("Convert"))
        dialog.open(self, None, dialog_callback)

    def convert_file(self, filename):
        """Open a .cmb project and save it as .aakaar next to it, the .cmb stays as it is"""
        self.__app_activate_open(filename)

        # It can have opened in another window, or not at all
        for window in self.props.application.get_windows():
            project = getattr(window, "project", None)
            if project and project.filename and os.path.abspath(project.filename) == os.path.abspath(filename):
                window.switch_format()
                return

    def switch_format(self, on_saved=None):
        """Save a .cmb project in the format of Aakaar from now on, asking before replacing anything"""
        filename = self.project.filename
        new_filename = filename.removesuffix(constants.CAMBALACHE_EXTENSION) + constants.PROJECT_EXTENSION

        def switch():
            self.__save_over(lambda: self.__save_with_name(new_filename, on_saved))

        if os.path.exists(new_filename):
            self.__ask(
                _("Replace the file?"),
                _("There is already a {name} in the folder.").format(name=os.path.basename(new_filename)),
                _("Replace"),
                switch,
            )
        else:
            switch()

    def new_project(self, starter=None):
        self.new_project_dialog = AakaarNewProjectDialog()
        if starter:
            self.new_project_dialog.starter = starter
        self.new_project_dialog.connect("create-new-project", self.__on_create_new_project)
        self.new_project_dialog.present(self)

    def __on_create_new_project(self, dialog, target_tk, filename, uipath, starter):
        # Close dialog
        self.new_project_dialog.close()
        self.new_project_dialog = None

        # Emit application new action
        self.props.application.activate_action("new", GLib.Variant("(ssss)", (target_tk, filename, uipath, starter)))

        # Switch to workspace page if project was created
        self.__set_page("workspace" if self.project else "aakaar")

    def __on_undo_redo_activate(self, undo):
        if self.project is None:
            return
        if self.workbench and self.workbench.undo_code(undo):
            return
        try:
            if undo:
                self.project.undo()
            else:
                self.project.redo()
        except Exception as e:
            logger.warning("Undo/Redo error", exc_info=True)
            if self.workbench:
                self.present_error_to_user(_("Undo did not work") if undo else _("Redo did not work"), e)
                self.__update_action_undo_redo()
                return
            self.present_message_to_user(
                _("Undo/Redo stack got corrupted"),
                secondary_text=_("Please try to reproduce and file an issue\n Error: {msg}").format(msg=str(e))
            )
        self.__update_action_undo_redo()

    def _on_undo_activate(self, action, data):
        self.__on_undo_redo_activate(True)

    def _on_redo_activate(self, action, data):
        self.__on_undo_redo_activate(False)

    def _on_save_activate(self, action, data):
        self.save_project()

    def __get_files_to_replace(self, filename):
        """The files of the project go next to it, somebody else could be using the names there"""
        project, dirname = self.project, os.path.dirname(filename)
        if project.filename and os.path.dirname(project.filename) == dirname:
            return []

        names = [ui.filename for ui in project.get_ui_list()] + [css.filename for css in project.get_css_providers()]
        names += [row[0] for row in project.db.execute("SELECT gresources_filename FROM gresource;")]
        return [name for name in names if name and not os.path.isabs(name) and os.path.exists(os.path.join(dirname, name))]

    def __save_dialog_callback(self, dialog, res, on_saved=None):
        filename = None
        try:
            file = dialog.save_finish(res)
            filename = file.get_path()
        except Exception:
            return

        if not filename:
            return

        try:
            if self.__check_if_filename_is_in_portal(filename):
                raise Exception(self.__portal_access_msg)

            chosen = filename
            if not filename.endswith(constants.PROJECT_EXTENSIONS):
                filename += constants.PROJECT_EXTENSION

            def save():
                self.__save_with_name(filename, on_saved)

            existing = self.__get_files_to_replace(filename)
            # The file dialog asked about the name without extension
            if filename != chosen and filename != self.project.filename and os.path.exists(filename):
                existing.insert(0, os.path.basename(filename))

            if existing:
                self.__ask(
                    _("Replace files in the folder?"),
                    _("It already has {names}. Saving here replaces what is in them.").format(names=", ".join(existing)),
                    _("Replace"),
                    save,
                )
            else:
                save()
        except Exception as e:
            filename = os.path.basename(filename) if filename else filename
            logger.warning(f"Error saving {filename}", exc_info=True)
            self.present_error_to_user(_("Error saving {filename}").format(filename=filename), e)

    def _on_save_as_activate(self, action, data):
        if self.project is None:
            return

        self.__choose_file_to_save()

    def _on_export_ui_activate(self, action, data):
        # It shows what is wrong with the code
        if self.project is None or (self.workbench and not self.workbench.code_editor.apply()):
            return

        dialog = self.__file_open_dialog_new(_("Export the code"), accept_label=_("Export"))
        dialog.set_initial_name(f"{self.__get_export_name()}.zip")
        dialog.save(self, None, self.__on_export_dialog_done)

    def __get_export_name(self):
        name = os.path.basename(self.project.filename) if self.project.filename else _("Untitled")
        return os.path.splitext(name)[0]

    def __on_export_dialog_done(self, dialog, res):
        try:
            file = dialog.save_finish(res)
        except GLib.Error:
            # They changed their mind
            return
        self.export_ui(file)

    def export_ui(self, file):
        """Write a zip file with the code of the project. Returns True if it worked"""
        try:
            content, n_files, missing = export_zip(self.project, self.__get_export_name())
            file.replace_contents(content, None, False, Gio.FileCreateFlags.NONE, None)
        except AakaarBlueprintError as e:
            self.present_message_to_user(
                _("Error exporting the code"),
                secondary_text=ngettext("blueprintcompiler found the following error:", "blueprintcompiler found the following errors:", len(e.errors)),
                details=[str(e)]
            )
            return False
        except Exception as e:
            logger.warning("Error exporting the code", exc_info=True)
            self.present_error_to_user(_("Error exporting the code"), e)
            return False

        if missing:
            self.present_message_to_user(
                _("Some files are not in the zip file"),
                secondary_text=_("The resource bundles have files which are not in the folder of the project."),
                details=missing,
            )
            return True

        message = ngettext("Exported {n} file", "Exported {n} files", n_files).format(n=n_files)
        if self.workbench:
            self.workbench.show_toast(message)
        else:
            self._show_message(message)
        return True

    def __choose_file_to_save(self, on_saved=None):
        name = os.path.basename(self.project.filename) if self.project.filename else _("Untitled")
        dialog = self.__file_open_dialog_new(_("Choose a file to save the project"))
        dialog.set_initial_name(os.path.splitext(name)[0] + constants.PROJECT_EXTENSION)
        dialog.save(self, None, lambda dialog, res: self.__save_dialog_callback(dialog, res, on_saved))

    def __add_file(self, title, add, field, name, extension):
        """Without a name it would be kept in the project file only, where no application finds it"""
        if self.workbench is None:
            return add()

        with history_group(self.project, title):
            filename = get_new_file_name(self.project, name, extension)
            item = add()
            setattr(item, field, filename)
        return item

    def _on_add_ui_activate(self, action, data):
        if self.project is None:
            return

        ui = self.__add_file(_("Add a screen"), self.project.add_ui, "filename", "screen", ".ui")
        self.project.set_selection([ui])

    def add_screen(self, starter):
        """With what is in a template, as one step"""
        def add():
            ui = self.project.add_ui()
            fill_screen(ui, starter)
            return ui

        ui = self.__add_file(_("Add a screen"), add, "filename", "screen", ".ui")
        # What is in it was made again when it was filled
        self.project.set_selection([ui.get_item(0) if ui.get_n_items() else ui])
        return ui

    def _on_add_from_template_activate(self, action, data):
        self.template_dialog = AakaarAddScreenDialog(self.project)
        self.template_dialog.connect("starter-selected", lambda dialog, starter: self.add_screen(starter))
        self.template_dialog.present(self)

    def __get_screen(self):
        """The one which is shown, and what is selected in it"""
        selection = self.project.get_selection()
        item = selection[0] if selection else None
        if isinstance(item, AakaarObject):
            return item.ui, item
        ui_list = self.project.get_ui_list()
        return item if isinstance(item, AakaarUI) else ui_list[0] if ui_list else None, None

    def _on_save_template_activate(self, action, data):
        ui, obj = self.__get_screen()
        if ui is None:
            return
        # A window is the whole screen
        is_part = obj is not None and obj.info.is_a("GtkWidget") and obj.parent is not None and not obj.internal
        self.template_dialog = AakaarSaveTemplateDialog(ui, obj if is_part else None)
        self.template_dialog.connect("template-saved", self.__on_template_saved)
        self.template_dialog.present(self)

    def _on_add_note_activate(self, action, data):
        if objects := self.project.get_selected_objects():
            self.note_dialog = AakaarNoteDialog(objects[0])
            self.note_dialog.present(self)

    def __on_template_saved(self, dialog, kind, name):
        if self.workbench:
            if kind == PARTS:
                self.workbench.elements.update_parts()
                text = _("“{name}” is with the elements now, under My parts")
            else:
                text = _("“{name}” is with the templates now")
            self.workbench.show_toast(text.format(name=name))

    def _on_export_picture_activate(self, action, data):
        ui, _obj = self.__get_screen()
        if ui:
            self.picture_dialog = AakaarExportPictureDialog(ui)
            self.picture_dialog.present(self)

    def _on_toggle_hidden_activate(self, action, data):
        objects = [obj for obj in self.project.get_selected_objects() if obj.info.is_a("GtkWidget")]
        if objects:
            self.project.set_hidden(objects, not self.project.is_hidden(objects[0]))

    def _on_add_css_activate(self, action, data):
        if self.project:
            self.add_styles()

    def add_styles(self):
        css = self.__add_file(_("Add styles"), self.project.add_css, "filename", "style", ".css")
        self.project.set_selection([css])

    def __remove_object_with_confirmation(self, obj):
        def remove():
            if isinstance(obj, AakaarUI):
                self.project.remove_ui(obj)
            elif isinstance(obj, AakaarCSS):
                self.project.remove_css(obj)
            elif isinstance(obj, AakaarGResource):
                self.project.remove_gresource(obj)

        self.__ask(
            _("Remove {name} from the project?").format(name=get_file_name(obj)),
            _("The file stays in its folder."),
            _("Remove"),
            remove,
        )

    def _on_copy_activate(self, action, data):
        if self.project:
            self.project.copy()
            self.__update_action_clipboard_paste()

    def _on_paste_activate(self, action, data):
        if self.project:
            if not paste_elements(self.project):
                self._show_message(_("There is no room for it here, select another element"))
            self.__update_action_clipboard_paste()

    def _on_duplicate_activate(self, action, data):
        if self.project and not duplicate_elements(self.project):
            self._show_message(_("There is no room for another one here"))

    def _on_copy_look_activate(self, action, data):
        obj = next(obj for obj in self.project.get_selection() if can_take_look(obj))
        self.copied_look = take_look(obj)
        self.__update_action_clipboard()
        self._show_message(_("Copied the look of {name}. Select others and paste it").format(name=get_object_name(obj)))

    def _on_paste_look_activate(self, action, data):
        give_look(self.copied_look, self.project.get_selection())

    def _on_put_in_activate(self, action, data):
        wrap_elements(self.project, self.project.get_selection(), data.get_string())

    def _on_move_earlier_activate(self, action, data):
        step_elements(self.project, self.project.get_selection(), -1)

    def _on_move_later_activate(self, action, data):
        step_elements(self.project, self.project.get_selection(), 1)

    def _on_cut_activate(self, action, data):
        if self.project:
            self.project.cut()
            self.__update_action_clipboard_paste()

    def _on_delete_activate(self, action, data):
        self.remove_selection()

    def remove_selection(self):
        if self.project is None:
            return

        # Removing something takes it out of the selection
        elements = self.project.get_selected_objects()
        others = [obj for obj in self.project.get_selection() if not isinstance(obj, AakaarObject)]
        name = get_object_name(elements[0]) if len(elements) == 1 else None
        index = self.project.history_index

        if len(elements) > 1:
            self.project.history_push(_("Remove {n} elements").format(n=len(elements)))
        for obj in elements + others:
            try:
                if isinstance(obj, AakaarObject):
                    self.project.remove_object(obj)
                elif isinstance(obj, AakaarGResource):
                    if obj.resource_type == "gresources":
                        self.__remove_object_with_confirmation(obj)
                    else:
                        self.project.remove_gresource(obj)
                else:
                    self.__remove_object_with_confirmation(obj)
            except Exception as e:
                self.present_error_to_user(_("Error deleting {name}").format(name=obj.display_name), e)
        if len(elements) > 1:
            self.project.history_pop()

        if self.workbench and elements and self.project.history_index > index:
            self.workbench.show_toast(_("{name} removed").format(name=name) if name else _("Elements removed"), index)

    def _on_add_object_activate(self, action, data):
        info = self.type_chooser.props.selected_type
        if self.project is None or info is None:
            return

        selection = self.project.get_selection()
        if len(selection) > 0:
            obj = selection[0]
            parent_id = obj.object_id if isinstance(obj, AakaarObject) else None
            self._add_object(obj.ui_id, info.type_id, None, parent_id)
            return

    def _on_add_object_toplevel_activate(self, action, data):
        info = self.type_chooser.props.selected_type
        if self.project is None or info is None:
            return

        selection = self.project.get_selection()
        if len(selection) > 0:
            obj = selection[0]
            self._add_object(obj.ui_id, info.type_id)
            return

    def _on_clear_activate(self, action, data):
        selection = self.project.get_selection()
        if len(selection) > 0:
            for obj in selection:
                if isinstance(obj, AakaarObject):
                    obj.clear_properties()

    def import_file(self, path, autoselect=True, present_errors=True):
        content_type = utils.content_type_guess(path)

        if content_type in ["application/x-gtk-builder", "application/x-glade", "text/x-blueprint"]:
            return self.import_ui(path, autoselect=autoselect, present_errors=present_errors)

        title = _("Error importing {filename}").format(filename=os.path.basename(path))
        try:
            if content_type == "text/css":
                fullpath, relpath = self.project.get_abs_path(path)
                item = next((css for css in self.project.get_css_providers() if css.filename == relpath), None)
                item = item or self.project.add_css(path)
            elif path.endswith("gresource.xml"):
                item = self.project.import_gresource(path)
            else:
                raise Exception(_("Only screens (.ui), styles (.css) and resource bundles (.gresource.xml) can be imported."))
        except Exception as e:
            logger.warning(f"Error importing {path}", exc_info=True)
            if present_errors:
                self.present_error_to_user(title, e)
            return (title, str(e))

        if autoselect and item:
            self.project.set_selection([item])

        return (None, None)

    def _on_import_activate(self, action, data):
        if self.project is None:
            return

        def dialog_callback(dialog, res):
            try:
                files = dialog.open_multiple_finish(res)
            except Exception as e:
                # Closed without choosing one
                logger.debug(e)
                return

            for file in files:
                self.import_file(file.get_path())

        if self.project.target_tk == "gtk-4.0":
            import_filters = self.gtk4_import_filters
        else:
            import_filters = self.gtk3_import_filters

        dialog = self.__file_open_dialog_new(
            _("Choose file to import"),
            filters=import_filters,
            accept_label=_("Import"),
            use_project_dir=True
        )
        dialog.open_multiple(self, None, dialog_callback)

    def __progress_dialog_new(self):
        dialog = Gtk.Window(title=_("Importing folder"), transient_for=self, default_width=640, modal=True)
        progressbar = Gtk.ProgressBar(
            text=_("Looking for files"),
            ellipsize=Pango.EllipsizeMode.START,
            show_text=True,
            vexpand=True,
            margin_top=32,
            margin_bottom=32,
            margin_start=16,
            margin_end=16,
        )
        dialog.set_child(progressbar)
        dialog.present()

        return dialog, progressbar

    def import_folder(self, dirpath):
        """Import every screen, styles and resource bundle in dirpath"""
        main_loop = GLib.MainContext.default()
        project = self.project
        name = os.path.basename(dirpath)
        errors = []

        def iterate():
            while main_loop.pending():
                main_loop.iteration(False)

        def pulse():
            progressbar.pulse()
            iterate()

        progress, progressbar = self.__progress_dialog_new()
        try:
            files = project._list_supported_files(dirpath, pulse)

            if files:
                with history_group(project, _("Import {n} files from {name}").format(n=len(files), name=name)):
                    for i, path in enumerate(files):
                        progressbar.set_text(os.path.relpath(path, dirpath))
                        progressbar.set_fraction(i / len(files))
                        iterate()
                        error, details = self.import_file(path, autoselect=False, present_errors=False) or (None, None)
                        if error:
                            errors.append(f"{error}\n{details}")
        except Exception as e:
            logger.warning(f"Error importing {dirpath}", exc_info=True)
            self.present_error_to_user(_("Error importing {name}").format(name=name), e)
            return
        finally:
            progress.close()

        if errors:
            self.present_message_to_user(
                _("Some files of {name} could not be imported completely").format(name=name),
                secondary_text=_("{errors} of {n} files had problems.").format(errors=len(errors), n=len(files)),
                details=errors,
            )
            return

        if files:
            message = ngettext("{n} file imported", "{n} files imported", len(files)).format(n=len(files))
        else:
            message = _("There are no screens, styles or resource bundles in the folder")

        if self.workbench:
            self.workbench.show_toast(message)
        else:
            self._show_message(message)

    def _on_import_directory_activate(self, action, data):
        if self.project is None:
            return

        def dialog_callback(dialog, res):
            try:
                dirpath = dialog.select_folder_finish(res).get_path()
            except Exception as e:
                # Closed without choosing one
                logger.debug(e)
                return
            self.import_folder(dirpath)

        dialog = self.__file_open_dialog_new(
            _("Choose a folder to import"),
            accept_label=_("Import folder"),
            use_project_dir=True
        )
        dialog.select_folder(self, None, dialog_callback)

    def _on_add_gresource_activate(self, action, data):
        if self.project is None:
            return

        def add():
            bundle = self.project.add_gresource("gresources")
            if self.workbench:
                self.workbench.bundle_editor.object = bundle
                self.workbench.bundle_editor.add_group()
            return bundle

        gresource = self.__add_file(_("Add a resource bundle"), add, "gresources_filename", "app", ".gresource.xml")
        self.project.set_selection([gresource])

    def __on_code_changed_notify(self, obj, pspec):
        self.__update_action_undo_redo()
        self.__update_action_save()

    def __save_with_name(self, filename, on_saved=None):
        """Save the project in another file, which was already asked about"""
        previous = self.project.filename
        self.project.filename = filename
        # Whoever writes .cmb wants it
        self.__cambalache_filename = filename

        if not self.__save(on_saved) and previous:
            self.project.filename = previous

    def __save(self, on_saved=None):
        """on_saved is called when it worked"""
        retval = False

        # It shows what is wrong with the code
        if self.workbench and not self.workbench.code_editor.apply():
            return False

        try :
            retval = self.project.save()
        except AakaarBlueprintError as e:
            self.present_message_to_user(
                _("Error saving project"),
                secondary_text=ngettext("blueprintcompiler found the following error:", "blueprintcompiler found the following errors:", len(e.errors)),
                details=[str(e)]
            )
        except Exception as e:
            logger.warning("Error saving project", exc_info=True)
            self.present_error_to_user(_("Error saving project"), e)
        finally:
            if retval:
                self.__remember_version()
                self.__last_saved_index = self.project.history_index
                self.__last_saved_index_version = self.project.history_index_version
                self.__update_action_save()
                self.emit("project-saved", self.project)
                if self.workbench:
                    self.workbench.show_toast(_("Saved"))

        if retval and on_saved:
            on_saved()

        return bool(retval)

    def __remember_version(self):
        """What was saved, to go back to it"""
        try:
            before, self.__saved_contents = self.__saved_contents, self.project.get_contents()
        except Exception:
            logger.warning("Could not remember this version", exc_info=True)
            return
        if before:
            add_version(self.project.filename, before, self.__saved_contents, is_mine=True)

    def save_project(self, on_saved=None):
        """Returns True if there is something to answer first. on_saved is called once it is saved"""
        if self.project is None:
            return False

        filename = self.project.filename

        if filename is None:
            self.__choose_file_to_save(on_saved)
            return True

        # Once for each project is enough
        if filename.endswith(constants.CAMBALACHE_EXTENSION) and filename != self.__cambalache_filename:
            self.__ask_format(on_saved)
            return True

        return self.__save_over(lambda: self.__save(on_saved))

    def __save_over(self, save):
        # Do not silently replace what another application saved
        if self.__watch.is_changed():
            self.__ask(
                _("Overwrite changes on disk?"),
                _("Another application changed the project since you opened it."),
                _("Overwrite"),
                save,
            )
            return True

        save()
        return False

    def __ask_format(self, on_saved):
        """The project comes from Cambalache or from an old version"""
        filename = self.project.filename

        def on_response(dialog, response):
            if response == "keep":
                self.__cambalache_filename = filename
                self.save_project(on_saved)
            elif response == "switch":
                self.switch_format(on_saved)

        dialog = Adw.AlertDialog(
            heading=_("Switch to the .aakaar format?"),
            body=_(
                "This project is a .cmb file, the format of Cambalache. The modern .aakaar format is made for what "
                "Aakaar adds, such as links between elements and AI agents that build with you (MCP).\n\n"
                "Keep .cmb if you also open the project in Cambalache, which removes the links when it saves. "
                "Your .cmb file is not deleted if you switch."
            ),
            default_response="switch",
            close_response="cancel",
        )
        dialog.add_response("cancel", _("Cancel"))
        dialog.add_response("keep", _("Keep .cmb"))
        dialog.add_response("switch", _("Save as .aakaar"))
        dialog.set_response_appearance("switch", Adw.ResponseAppearance.SUGGESTED)
        dialog.connect("response", on_response)
        dialog.present(self)

    def _close_project_dialog_new(self):
        # Closing the dialog is the same as Cancel, nothing is lost
        dialog = Adw.AlertDialog(
            heading=_("Save changes before closing?"),
            body=_("Your changes are lost if you do not save them."),
            default_response="save",
            close_response="cancel",
            prefer_wide_layout=True,
        )
        dialog.add_response("cancel", _("Cancel"))
        dialog.add_response("discard", _("Close without Saving"))
        dialog.add_response("save", _("Save"))
        dialog.set_response_appearance("discard", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_response_appearance("save", Adw.ResponseAppearance.SUGGESTED)
        return dialog

    def _on_close_activate(self, action, data):
        def close_project():
            self.project = None
            self.__set_page("aakaar")
            self.emit("project-closed")

        if self.actions["save"].get_enabled():
            dialog = self._close_project_dialog_new()

            def callback(dialog, response):
                if response == "save":
                    self.save_project(close_project)
                elif response == "discard":
                    close_project()

            dialog.connect("response", callback)
            dialog.present(self)
        else:
            close_project()

    def _on_settings_activate(self, action, data):
        if self.project is None:
            return

        settings = AakaarProjectSettings(project=self.project)
        settings.present(self)

    def _on_debug_activate(self, action, data):
        if self.project.filename:
            filename = self.project.filename + ".db"
        else:
            fd, filename = tempfile.mkstemp(".db", "aakaar")

        self.project.db_move_to_fs(filename)
        Gtk.show_uri(self, f"file://{filename}", Gdk.CURRENT_TIME)

    def __update_translators(self, about):
        lang_country, encoding = locale.getlocale()
        lang = lang_country.split("_")[0]

        translators = {
            "cs": ["Daniel Rusek", "Vojtěch Perník"],
            "de": ["PhilProg", "Philipp Unger"],
            "es": ["Juan Pablo Ugarte"],
            "fi": ["Erwinjitsu", "Ilmari Lauhakangas"],
            "fr": ["rene-coty"],
            "it": ["Lorenzo Capalbo"],
            "nl": ["Gert"],
            "pt_BR": ["John peter sa"],
            "ro": ["Vlad"],
            "sv": ["Anders Jonsson"],
            "uk": ["Volodymyr M. Lisivka"],
            "zh_CN": ["xu-haozhe"],
        }

        translator_list = translators.get(lang, None)

        if translator_list:
            about.props.translator_credits = "\n".join(translator_list)

    def go_to_step(self, index):
        """Several steps back or forth"""
        try:
            self.project.go_to_step(index)
        except Exception as e:
            logger.warning("Undo/Redo error", exc_info=True)
            self.present_error_to_user(_("Undo did not work"), e)
        self.__update_action_undo_redo()

    def _on_my_versions_activate(self, action, data):
        self.show_agent_changes("mine")

    def show_agent_changes(self, kind="agents"):
        """What agents did to the project, to take back some of it. kind is "mine" for what the user saved"""
        if self.workbench:
            self.workbench.code_editor.apply()
        self.review_dialog = AakaarAgentChangesDialog(self.project, kind)
        self.review_dialog.connect("closed", lambda dialog: GLib.idle_add(self.__check_disk))
        self.review_dialog.present(self)

    def _on_agent_changes_activate(self, action, data):
        self.show_agent_changes()

    def _on_agent_connection_activate(self, action, data):
        folder = None
        if self.project and self.project.filename:
            folder = os.path.dirname(self.project.filename)
        AakaarAgentDialog(project_folder=folder).present(self)

    def _on_about_activate(self, action, data):
        about = Adw.AboutDialog.new_from_appdata("/io/github/nityam_vasu/Aakaar/app/metainfo.xml", config.VERSION.split()[0])
        about.props.version = config.VERSION

        about.props.copyright = "© 2026 Aakaar developers\nBased on Cambalache, © 2020-2026 Juan Pablo Ugarte"
        about.props.license_type = Gtk.License.LGPL_2_1_ONLY

        self.__update_translators(about)

        about.present(self)

    def _on_add_parent_activate(self, action, data):
        obj = self.project.get_selection()[0]
        self.project.add_parent(data.get_string(), obj)

    def _on_contact_activate(self, action, data):
        Gtk.show_uri(self, "https://github.com/nityam-vasu/aakaar/issues", Gdk.CURRENT_TIME)

    def _on_add_placeholder_activate(self, action, data):
        self.view.add_placeholder()

    def _on_remove_placeholder_activate(self, action, data):
        self.view.remove_placeholder()

    def _on_add_placeholder_row_activate(self, action, data):
        self.view.add_placeholder(modifier=True)

    def _on_remove_placeholder_row_activate(self, action, data):
        self.view.remove_placeholder(modifier=True)

    def _on_remove_parent_activate(self, action, data):
        selection = self.project.get_selection()
        if selection is None or len(selection) == 0:
            return

        self.project.remove_parent(selection[0])

    def _on_show_workspace_activate(self, action, data):
        self.__set_page("workspace" if self.project else "aakaar")

    def __clear_tutor(self):
        try:
            self.disconnect_by_func(self.__on_project_notify)
            self.project.disconnect_by_func(self.__on_ui_added)
            self.project.disconnect_by_func(self.__on_object_added)
        except Exception:
            pass
        self.tutor = None

    def __on_project_notify(self, obj, pspec):
        if self.project:
            self.tutor_waiting_for_user_action = False
            self.tutor.play()
            self.disconnect_by_func(self.__on_project_notify)

    def __on_object_added(self, project, obj, data):
        if obj.info.is_a(data):
            project.disconnect_by_func(self.__on_object_added)
            self.tutor_waiting_for_user_action = False
            self.tutor.play()

    def __on_ui_added(self, project, ui):
        self.tutor_waiting_for_user_action = False
        project.disconnect_by_func(self.__on_ui_added)
        self.tutor.play()

    def __on_tutor_show_node(self, tutor, node, widget):
        if node == "add-project":
            if self.project is None:
                self.connect("notify::project", self.__on_project_notify)
        elif node == "add-ui":
            self.project.connect("ui-added", self.__on_ui_added)
        elif node == "add-window":
            self.project.connect("object-added", self.__on_object_added, "GtkWindow")
        elif node == "add-grid":
            self.project.connect("object-added", self.__on_object_added, "GtkGrid")
        elif node == "add-button":
            self.project.connect("object-added", self.__on_object_added, "GtkButton")
        elif node == "show-type-popover":
            widget.props.popover.popup()
        elif node == "show-type-popover-gtk":
            child = utils.widget_get_children(widget)[0]
            child.props.popover.popup()

    def __on_tutor_hide_node(self, tutor, node, widget):
        if node == "intro-end":
            self.completed_intro = True
            self.__clear_tutor()
        elif node == "add-project":
            if self.__project is None:
                self.tutor_waiting_for_user_action = True
                self.tutor.pause()
        elif node in ["add-ui", "add-window", "add-grid", "add-button"]:
            self.tutor_waiting_for_user_action = True
            self.tutor.pause()
        elif node == "show-type-popover":
            widget.props.popover.popdown()
        elif node == "show-type-popover-gtk":
            child = utils.widget_get_children(widget)[0]
            child.props.popover.popdown()

        self.__update_actions()

    def _on_intro_activate(self, action, data):
        if self.tutor_waiting_for_user_action:
            return

        if self.tutor:
            if self.tutor.state == AakaarTutorState.PLAYING:
                self.tutor.pause()
            else:
                self.tutor.play()
            return

        # Ensure button is visible and reset config flag since we are playing
        # the tutorial from start
        self.intro_button.set_visible(True)
        self.completed_intro = False

        self.tutor = AakaarTutor(script=aakaar_tutorial.intro, window=self)
        self.tutor.connect("show-node", self.__on_tutor_show_node)
        self.tutor.connect("hide-node", self.__on_tutor_hide_node)
        self.tutor.play()

    def _on_workspace_restart_activate(self, action, data):
        self.view.restart_workspace()
        if self.workbench and (view := self.workbench.dark_view) and view.project:
            view.restart_workspace()

    def _on_workspace_theme_activate(self, action, data):
        self.view.props.gtk_theme = data.get_string()
        action.set_state(data)

    def _on_inspect_activate(self, action, data):
        self.view.inspect()

    def _on_open_inspector_activate(self, action, data):
        self.view.set_interactive_debugging(True)

    def _on_open_recent_activate(self, action, data):
        self.__app_activate_open(data.get_string(), "")

    def __update_recent_menu(self):
        mime_types = constants.PROJECT_MIME_TYPES

        self.recent_menu.remove_all()
        projects = []

        for recent in self.__recent_manager.get_items():
            if recent.get_mime_type() not in mime_types and not recent.get_uri().endswith(constants.PROJECT_EXTENSIONS):
                continue

            if not recent.exists() or recent.get_age() > 7:
                continue

            filename, host = GLib.filename_from_uri(recent.get_uri())

            item = Gio.MenuItem()
            item.set_label(recent.get_display_name().replace("_", "__"))
            item.set_action_and_target_value("win.open_recent", GLib.Variant("s", filename))
            self.recent_menu.append_item(item)
            projects.append((filename, recent.get_modified()))

        if self.workbench:
            self.workbench.start_page.set_recent(projects[:5])
            self.update_lost_work()

        # set menu if there is anything
        self.open_button.props.menu_model = self.recent_menu if self.recent_menu.get_n_items() else None

    def __load_window_state(self):
        state = self.window_settings.get_uint("state")

        # Also when it is maximized, this is the size it goes back to
        w, h = self.window_settings.get_value("size").unpack()
        if w and h:
            self.set_default_size(w, h)

        if state & self.MAXIMIZED:
            self.maximize()
        elif state & self.FULLSCREEN:
            self.fullscreen()

    def save_window_state(self):
        fullscreen = self.props.fullscreened
        maximized = self.props.maximized
        state = 0

        if fullscreen:
            state = state | self.FULLSCREEN

        if maximized:
            state = state | self.MAXIMIZED

        # Maintain compatibility with Gtk 3 state
        self.window_settings.set_uint("state", state)

        # GTK does not change these while the window is maximized or fullscreen
        size = (self.props.default_width, self.props.default_height)

        self.window_settings.set_value("size", GLib.Variant("(ii)", size))

    def __on_close_request(self, window):
        self.save_window_state()
        return False

    def __user_message_by_type(self, info):
        msg = None

        # TODO: Move this strings to the database, so it can be defined in 3rd party plugins too
        if info.is_a("GtkBox"):
            msg = _("<Ctrl>+Ins/Del to add/remove placeholders")
        elif info.is_a("GtkGrid"):
            msg = _("<Ctrl>+Ins/Del to add/remove columns\n<Shift>+<Ctrl>+Ins/Del to add/remove rows")
        elif info.is_a("GtkAssistant") or info.is_a("GtkStack"):
            msg = _("<Ctrl>+Ins/Del to add/remove pages")

        self._show_message(msg)

    def __on_message_timeout(self, data):
        self.__message_timeout_id = None
        self.message_revealer.props.reveal_child = False
        return GLib.SOURCE_REMOVE

    def _add_object(self, ui_id, type_id, *args):
        obj = self.project.add_object(ui_id, type_id, *args)
        if obj is None:
            self._show_message(_("{type} can not be added here").format(type=type_id))
        return obj

    def _show_message(self, msg):
        if self.__message_timeout_id:
            GLib.source_remove(self.__message_timeout_id)
            self.__message_timeout_id = None

        if msg:
            self.message_label.props.label = msg
            self.message_revealer.props.reveal_child = True
            self.__message_timeout_id = GLib.timeout_add(len(msg) * 100, self.__on_message_timeout, None)
        else:
            self.message_revealer.props.reveal_child = False

    @Gtk.Template.Callback("on_notification_close_button")
    def __on_notification_close_button(self, button):
        self.notification_button.props.popover.props.autohide = True
        self.notification_button.popdown()

    def __on_notification_popover_timeout(self, data):
        self.notification_button.props.popover.props.autohide = True
        self.notification_button.popdown()
        return GLib.SOURCE_REMOVE

    def __on_notification_center_store_items_changed(self, store, position, removed, added):
        self.__update_notification_status()

        if added and self.stack.get_visible_child_name() != "aakaar":
            # Set autohide to false, otherwise popover is immediately closed and input does not work anymore
            self.notification_button.props.popover.props.autohide = False
            self.notification_button.popup()
            GLib.timeout_add_seconds(60, self.__on_notification_popover_timeout, None)

    def __update_notification_status(self):
        enabled = bool(notification_center.store.props.n_items > 0)

        if enabled:
            self.notification_button.remove_css_class("hidden")
            self.notification_button.set_visible(True)
            self.notification_button.set_sensitive(True)
        else:
            self.notification_button.add_css_class("hidden")
            self.notification_button.set_sensitive(False)
            self.notification_button.popdown()


