#
# Aakaar - Agent panel beside the canvas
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

from gi.repository import GLib, GObject, Gtk

from aakaar import _
from aakaar import aakaar_assistant as assistant
from aakaar import aakaar_mcp_state as state
from aakaar.aakaar_compare import get_changes
from aakaar.aakaar_object import AakaarObject
from aakaar.aakaar_project import AakaarProject
from aakaar.aakaar_versions import add_version

from .aakaar_agent_common import Activity, AgentStatus
from .aakaar_review_dialog import AakaarReviewDialog


class AakaarAgentPanel(Gtk.Box):
    """Say what should change and see what was done"""

    __gtype_name__ = "AakaarAgentPanel"

    def __init__(self, **kwargs):
        super().__init__(
            orientation=Gtk.Orientation.VERTICAL, spacing=10, width_request=300, css_classes=["agent-panel"], **kwargs
        )
        self.__project = None
        self.__handler = None
        self.__timeout = None
        self.assistant = None
        self.steps = []
        # The request that was done last, as long as it can be taken back
        self.__request = None
        # The project when the last request was made, to compare with
        self.__before = None

        self.title = Gtk.Label(xalign=0, wrap=True, css_classes=["heading"])
        self.append(self.title)

        self.activity = Activity()
        self.answer = Gtk.Label(xalign=0, wrap=True, selectable=True, visible=False)
        history = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, valign=Gtk.Align.START)
        history.append(self.activity)
        history.append(self.answer)
        # It reaches the sides of the panel, or it would cut the shadows of what is in it
        history.add_css_class("history")
        self.append(Gtk.ScrolledWindow(child=history, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER))

        self.append(Gtk.Label(label=_("What should change?"), xalign=0, css_classes=["heading"]))
        self.about = Gtk.Label(xalign=0, ellipsize=3, css_classes=["dim-label", "caption"])
        self.append(self.about)
        self.text = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, top_margin=8, bottom_margin=8,
                                 left_margin=8, right_margin=8, height_request=80)
        self.text.update_property([Gtk.AccessibleProperty.LABEL], [_("What should change?")])
        self.text.get_buffer().connect("changed", lambda b: self.__update_buttons())
        frame = Gtk.ScrolledWindow(child=self.text, css_classes=["card"], hscrollbar_policy=Gtk.PolicyType.NEVER,
                                   # The corners of the text are square
                                   overflow=Gtk.Overflow.HIDDEN)
        self.append(frame)

        buttons = Gtk.Box(spacing=6)
        self.send_button = Gtk.Button(css_classes=["suggested-action"], hexpand=True)
        self.send_button.connect("clicked", lambda b: self.send())
        self.stop_button = Gtk.Button(label=_("Stop"), hexpand=True, visible=False)
        self.stop_button.connect("clicked", lambda b: self.stop())
        for button in [self.send_button, self.stop_button]:
            buttons.append(button)
        self.append(buttons)

        # What to do with the request which is done
        self.review_button = Gtk.Button(label=_("Show changes"), hexpand=True)
        self.review_button.connect("clicked", lambda b: self.review_request())
        self.undo_button = Gtk.Button(label=_("Undo request"), hexpand=True)
        self.undo_button.connect("clicked", lambda b: self.undo_request())
        self.done_buttons = Gtk.Box(spacing=6, homogeneous=True, visible=False)
        self.done_buttons.append(self.review_button)
        self.done_buttons.append(self.undo_button)
        self.append(self.done_buttons)

        self.copy_button = Gtk.Button(label=_("Copy for my agent"), visible=False)
        self.copy_button.connect("clicked", lambda b: self.copy_request())
        self.append(self.copy_button)

        self.hint = Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label", "caption"])
        self.append(self.hint)

        self.changes_button = Gtk.Button(label=_("Agent changes"), action_name="win.agent_changes", css_classes=["flat"],
                                         tooltip_text=_("What agents did to this project, to take back some of it"))
        self.append(self.changes_button)

        settings = Gtk.Button(label=_("Connection settings"), css_classes=["flat"])
        settings.connect("clicked", lambda b: self.activate_action("win.agent_connection", None))
        self.append(settings)

        self.connect("map", self.__on_map)
        self.connect("unmap", self.__on_unmap)
        self.update()

    @GObject.Property(type=AakaarProject)
    def project(self):
        return self.__project

    @project.setter
    def _set_project(self, project):
        # A request is about the project it was made in
        self.__abandon()
        if self.__handler:
            self.__project.disconnect(self.__handler)
            self.__handler = None

        self.__project = project
        self.__request = None
        self.steps = []
        self.answer.set_visible(False)
        self.text.get_buffer().set_text("")
        if project:
            self.__handler = project.connect("selection-changed", lambda p: self.update())
        self.update()

    def __selected(self):
        selection = self.__project.get_selection() if self.__project else []
        item = selection[0] if selection else None
        return item if isinstance(item, AakaarObject) else None

    def get_context(self):
        """What the request is about, for the one who does it"""
        if not self.__project or not self.__project.filename:
            return ""

        context = f"The project is {self.__project.filename}."
        if obj := self.__selected():
            row = self.__project.db.execute("SELECT filename FROM ui WHERE ui_id=?;", (obj.ui_id,)).fetchone()
            context += f' The selected element is a {obj.type_id} with object_id {obj.object_id}'
            context += f' named "{obj.name}"' if obj.name else ""
            context += f" in {row[0]}." if row and row[0] else "."
        return context

    def get_agent_message(self):
        text = self.__get_text()
        return f"In Aakaar: {self.get_context()}\n\n{text}\n\nOpen the project, make the change and save it."

    def __get_text(self):
        buffer = self.text.get_buffer()
        return buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), False).strip()

    def __mode(self, status=None):
        status = status or AgentStatus()
        if status.kind == "paused":
            return "paused"
        if status.model:
            return "service"
        return "agent" if status.agents else "none"

    def update(self):
        status = AgentStatus()
        mode = self.__mode(status)
        self.title.set_label(status.text)
        self.activity.set_steps(status.get_steps(self.__project and self.__project.filename or "", self.steps), limit=12)

        obj = self.__selected()
        if obj:
            name = obj.name or obj.type_id.removeprefix("Gtk").removeprefix("Adw")
            self.about.set_label(_("About: {name}").format(name=name))
        else:
            self.about.set_label(_("About: the whole project"))

        self.send_button.set_label({
            "service": _("Do it"),
            "agent": _("Copy for my agent"),
            "paused": _("Turn on…"),
            "none": _("Connect your agent"),
        }[mode])
        hint = {
            "service": _("The request and parts of the design are sent to your custom API."),
            "agent": _("Paste it into your agent. Save your own changes first."),
            "paused": _("Agents can not change anything now."),
            "none": _("Use an agent of yours, or a custom API with its key."),
        }[mode]
        self.hint.set_label(hint)
        # With both, the one in here is the first choice
        self.copy_button.set_visible(mode == "service" and bool(status.agents) and self.assistant is None)
        self.__update_buttons(mode)

    def __update_buttons(self, mode=None):
        running, has_text = self.assistant is not None, bool(self.__get_text())
        self.stop_button.set_visible(running)
        self.send_button.set_visible(not running)
        self.send_button.set_sensitive(has_text or (mode or self.__mode()) in ["none", "paused"])
        self.copy_button.set_sensitive(has_text)

        project, request = self.__project, self.__request
        self.done_buttons.set_visible(bool(
            not running and project and request and request.history_end[0] > request.history_start[0]
            and (project.history_index, project.history_index_version) == request.history_end
        ))
        self.undo_button.set_tooltip_text(
            _("Goes back to your last change") if request and request.interrupted else _("Goes back to before the request")
        )

    def __show_answer(self, text):
        self.answer.set_label(text)
        self.answer.set_visible(bool(text))

    def send(self):
        mode = self.__mode()
        if mode in ["none", "paused"]:
            self.activate_action("win.agent_connection", None)
        elif mode == "agent":
            self.copy_request()
        elif self.__check_request():
            self.__start(self.__get_text())

    def __check_request(self):
        if not self.__get_text():
            return False
        if not self.__project.filename:
            self.__show_answer(_("Save the project first."))
            return False
        return True

    def copy_request(self):
        if self.__check_request():
            self.get_clipboard().set(self.get_agent_message())
            self.__show_answer(_("Copied, now paste it into your agent."))

    def __start(self, text):
        project = self.__project

        def on_step(name, arguments):
            if running is self.assistant and (step := state.summarize(name, arguments)):
                self.steps.append(step)
                self.update()

        def on_done(answer, error):
            if running is not self.assistant:
                return
            self.assistant = None
            self.__finish(running, text)
            if error is None:
                self.text.get_buffer().set_text("")
            self.__show_answer(error or answer)
            self.update()

        try:
            running = assistant.AakaarAssistant(project, text, self.get_context(), on_step, on_done)
        except Exception as e:
            self.__show_answer(str(e))
            return

        self.assistant = running
        self.steps = []
        self.__request = None
        self.__before = project.get_contents()
        self.__show_answer(_("Working…"))
        self.update()
        running.start()

    def __finish(self, running, text):
        self.__request = running
        add_version(
            self.__project.filename, self.__before, self.__project.get_contents(), running.settings["model"], text
        )

    def __abandon(self):
        if self.assistant:
            self.assistant.cancel()
            self.assistant = None

    def stop(self):
        running = self.assistant
        if not running:
            return
        running.cancel()
        self.assistant = None
        # What was done until now can be taken back
        self.__finish(running, self.__get_text())
        self.__show_answer(_("Stopped."))
        self.update()

    def review_request(self):
        """What the last request did, next to how it was before"""
        project, request = self.__project, self.__request
        if not request or not self.__before:
            return None

        changes = get_changes(self.__before, project.get_contents())
        if not changes:
            self.__show_answer(_("The design is the same as before."))
            return None

        def on_decided(dialog, keep):
            if not keep and request is self.__request:
                self.undo_request()

        before = AakaarProject(filename=project.filename, contents=self.__before)
        dialog = AakaarReviewDialog(before, project, changes, _("Rejecting them goes back to before the request."))
        dialog.connect("decided", on_decided)
        dialog.present(self)
        return dialog

    def undo_request(self):
        if not self.__request:
            return
        before = self.__request.history_start[0]
        while self.__project.history_index > before:
            index = self.__project.history_index
            self.__project.undo()
            if self.__project.history_index == index:
                break
        text = _("Undone up to your last change.") if self.__request.interrupted else _("Undone.")
        self.__request = None
        self.steps = []
        self.__show_answer(text)
        self.update()

    def __on_timeout(self):
        self.update()
        return GLib.SOURCE_CONTINUE

    def __on_map(self, widget):
        assistant.check_service(10)
        self.update()
        if self.__timeout is None:
            self.__timeout = GLib.timeout_add_seconds(1, self.__on_timeout)

    def __on_unmap(self, widget):
        if self.__timeout is not None:
            GLib.source_remove(self.__timeout)
            self.__timeout = None
