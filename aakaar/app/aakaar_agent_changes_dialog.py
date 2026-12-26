#
# Aakaar - What agents did to a project, to take back some of it
#
# This library is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation;
# version 2.1 of the License.
#
# This library is distributed in the hope that it will be useful,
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

from gi.repository import Adw, GLib, Gtk, Pango

from aakaar import _
from aakaar.aakaar_project import AakaarProject
from aakaar.aakaar_take_back import CHANGED, GONE, IMPOSSIBLE, AakaarTakeBack, CanNotTakeBack
from aakaar.aakaar_update import update_project
from aakaar.aakaar_versions import list_versions

from .aakaar_changes_view import AakaarChangesView


def _get_time_text(seconds):
    date, now = GLib.DateTime.new_from_unix_local(int(seconds)), GLib.DateTime.new_now_local()
    if date.get_ymd() == now.get_ymd():
        return _("Today, {time}").format(time=date.format("%H:%M"))
    return date.format("%-d %B, %H:%M")


class _TakeBackButton(Gtk.Stack):
    """At the end of a line: the button, or that it was taken back"""

    def __init__(self, callback):
        super().__init__(valign=Gtk.Align.CENTER, hhomogeneous=False)
        self.button = Gtk.Button(label=_("Take back"), css_classes=["compact"])
        self.button.connect("clicked", lambda button: callback())
        self.add_named(self.button, "button")
        self.add_named(Gtk.Label(label=_("Taken back"), css_classes=["dim-label", "caption"]), "gone")
        self.state = None

    def set_state(self, state, reason):
        self.state = state
        self.set_visible_child_name("gone" if state == GONE else "button")
        self.button.set_sensitive(state != IMPOSSIBLE)
        self.button.set_tooltip_text(reason)


class AakaarAgentChangesDialog(Adw.Dialog):
    """Every time an agent saved, what it changed and how it looked before and after"""

    __gtype_name__ = "AakaarAgentChangesDialog"

    def __init__(self, project, kind="agents", **kwargs):
        """kind is "agents" or "mine", for what the user saved"""
        super().__init__(title=_("Earlier versions"), content_width=1100, content_height=680, **kwargs)
        self.__project = project
        self.__take_back = None
        self.__version = None
        self.toast = None
        self.all_versions = list_versions(project.filename) if project.filename else []
        self.versions = []

        self.kinds = Adw.ToggleGroup()
        for name, label in [("agents", _("Agent changes")), ("mine", _("Saved by you"))]:
            self.kinds.add(Adw.Toggle(name=name, label=label))
        self.kinds.update_property([Gtk.AccessibleProperty.LABEL], [_("Who made them")])
        self.kinds.set_active_name(kind)
        self.kinds.connect("notify::active-name", lambda o, p: self.__fill())

        self.view = AakaarChangesView(self.__create_button)
        self.view.column.set_size_request(400, -1)
        self.list = Gtk.ListBox(css_classes=["navigation-sidebar"])
        self.list.update_property([Gtk.AccessibleProperty.LABEL], [_("Versions")])
        self.list.connect("row-selected", self.__on_version_selected)
        self.view.column.prepend(Gtk.Separator())
        self.view.column.prepend(Gtk.ScrolledWindow(
            child=self.list, hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True, max_content_height=220,
        ))

        note = _("Everything else stays as it is, also what you did afterwards. Save the project to have it in the files.")
        self.all_button = Gtk.Button(label=_("Take back all"))
        self.all_button.connect("clicked", lambda button: self.take_back_all())
        self.go_back_button = Gtk.Button(
            label=_("Go back to this version"), tooltip_text=_("The whole project will be as it was then, as one step to undo")
        )
        self.go_back_button.connect("clicked", lambda button: self.go_back())
        self.footer = Gtk.Box(spacing=12, margin_top=12, margin_bottom=12, margin_start=12, margin_end=12)
        self.footer.append(Gtk.Label(label=note, xalign=0, wrap=True, hexpand=True, css_classes=["dim-label", "caption"]))
        self.footer.append(self.all_button)
        self.footer.append(self.go_back_button)

        self.empty = Adw.StatusPage(icon_name="document-open-recent-symbolic", title=_("Nothing yet"))
        self.stack = Gtk.Stack()
        self.stack.add_named(self.empty, "empty")
        self.stack.add_named(self.view, "versions")
        self.toasts = Adw.ToastOverlay(child=self.stack)
        view = Adw.ToolbarView(content=self.toasts, bottom_bar_style=Adw.ToolbarStyle.RAISED_BORDER)
        view.add_top_bar(Adw.HeaderBar(title_widget=self.kinds))
        view.add_bottom_bar(self.footer)
        self.set_child(view)

        self.connect("closed", lambda dialog: self.view.close())
        self.__fill()

    def __fill(self):
        mine = self.kinds.get_active_name() == "mine"
        self.versions = [version for version in self.all_versions if version.is_mine == mine]
        self.__version = None
        self.list.remove_all()
        for version in self.versions:
            self.list.append(self.__create_version_row(version))
        self.stack.set_visible_child_name("versions" if self.versions else "empty")
        self.footer.set_visible(bool(self.versions))
        if self.versions:
            self.list.select_row(self.list.get_row_at_index(0))
        elif not self.__project.filename:
            self.empty.set_description(_("Save the project first. What changes after that is listed here"))
        elif mine:
            self.empty.set_description(_("Every time you save is listed here, and you can go back to it"))
        else:
            self.empty.set_description(_("What agents change is listed here, and you can take it back"))

    def __create_version_row(self, version):
        n = version.n_changes
        changes = _("1 change") if n == 1 else _("{n} changes").format(n=n)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin_top=4, margin_bottom=4)
        time = _get_time_text(version.time)
        for text, classes in (
            (time if version.is_mine else version.author or _("Another application"), ["heading"]),
            (version.request, []),
            (changes if version.is_mine else f"{time} · {changes}", ["dim-label", "caption"]),
        ):
            if text:
                box.append(Gtk.Label(label=" ".join(text.split()), xalign=0, ellipsize=Pango.EllipsizeMode.END,
                                     css_classes=classes))
        row = Gtk.ListBoxRow(child=box)
        row.version = version
        return row

    def __on_version_selected(self, listbox, row):
        # The same one can be selected again, also while something is taken back
        if row is None or row.version is self.__version:
            return

        try:
            before, after = row.version.before, row.version.after
        except (OSError, EOFError, ValueError, KeyError):
            self.__say(_("This version can not be read"))
            return

        def load(contents):
            return lambda: AakaarProject(filename=self.__project.filename, contents=contents)

        self.__version = row.version
        self.__take_back = AakaarTakeBack(self.__project, before, after)
        self.view.show_changes(load(before), load(after), self.__take_back.changes)
        self.__update()

    def __create_button(self, change):
        return _TakeBackButton(lambda: self.take_back(change))

    def __update(self):
        """What can be taken back is different after each time"""
        for row in self.view.get_rows():
            row.end.set_state(*self.__take_back.get_state(row.change))
        self.go_back_button.set_sensitive(not self.__project.get_contents().is_same_design(self.__version.after))
        self.all_button.set_sensitive(any(row.end.state not in (GONE, IMPOSSIBLE) for row in self.view.get_rows()))

    def __say(self, text):
        # The one before is about something older, its button would not do anything
        if self.toast:
            self.toast.dismiss()
        self.toast = Adw.Toast(title=text, use_markup=False, timeout=5)
        self.toasts.add_toast(self.toast)
        return self.toast

    def take_back(self, change):
        if self.__take_back.get_state(change)[0] != CHANGED:
            self.__do([change])
            return

        dialog = Adw.AlertDialog(
            heading=_("Take it back anyway?"),
            body=_("This was changed again afterwards, and that would be lost too."),
            close_response="cancel",
        )
        dialog.add_response("cancel", _("Cancel"))
        dialog.add_response("accept", _("Take back"))
        dialog.set_response_appearance("accept", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.connect("response", lambda d, response: self.__do([change], True) if response == "accept" else None)
        dialog.present(self)

    def go_back(self):
        """Everything as it was when this was saved"""
        project, start = self.__project, self.__project.history_index
        message = _("Go back to {time}").format(time=_get_time_text(self.__version.time))
        if not update_project(project, self.__version.after, message):
            self.__say(_("The project can not go back to this version"))
            return
        self.__take_back.refresh()
        self.__update()
        toast = self.__say(_("The project is as it was then"))
        toast.set_button_label(_("Undo"))
        toast.connect("button-clicked", self.__on_undo_clicked, start, project.history_index)

    def take_back_all(self):
        """The ones which are still the way the agent left them"""
        self.__do(self.__take_back.changes)

    def __do(self, changes, force=False):
        project, start = self.__project, self.__project.history_index
        try:
            self.__take_back.take_back(changes, force)
        except CanNotTakeBack as e:
            self.__say(str(e))
            return

        self.__update()
        left = sum(row.end.state != GONE for row in self.view.get_rows()) if len(changes) > 1 else 0
        if project.history_index == start:
            self.__say(_("These were changed again afterwards, take them back one by one"))
            return

        toast = self.__say(
            _("Taken back, except for {n} which were changed again").format(n=left) if left else _("Taken back")
        )
        toast.set_button_label(_("Undo"))
        toast.connect("button-clicked", self.__on_undo_clicked, start, project.history_index)

    def __on_undo_clicked(self, toast, start, end):
        project = self.__project
        if project.history_index != end:
            return
        while project.history_index > start:
            project.undo()
        self.__take_back.refresh()
        self.__update()
