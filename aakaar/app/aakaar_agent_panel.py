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
from aakaar.aakaar_object import AakaarObject
from aakaar.aakaar_project import AakaarProject

from .aakaar_agent_common import Activity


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
        # history_index before the last request, after it, and the version of the history then
        self.__request = None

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
        self.undo_button = Gtk.Button(label=_("Undo request"), visible=False)
        self.undo_button.connect("clicked", lambda b: self.undo_request())
        for button in [self.send_button, self.stop_button, self.undo_button]:
            buttons.append(button)
        self.append(buttons)

        self.hint = Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label", "caption"])
        self.append(self.hint)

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

    def __servers(self):
        return state.list_servers()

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

    def __mode(self):
        if assistant.is_configured():
            return "service"
        return "agent" if self.__servers() else "none"

    def update(self):
        mode = self.__mode()
        servers = self.__servers()

        if mode == "service":
            self.title.set_label(assistant.load_settings()["model"])
        elif mode == "agent":
            name = servers[-1].get("client") or _("Unknown agent")
            self.title.set_label(_("{name} is connected").format(name=name))
        else:
            self.title.set_label(_("No agent connected"))

        # What an agent of its own did, when there is no request here
        if mode == "agent" and not self.assistant:
            self.activity.set_steps(servers[-1].get("recent") or [], limit=12)
        else:
            self.activity.set_steps(self.steps, limit=12)

        obj = self.__selected()
        if obj:
            name = obj.name or obj.type_id.removeprefix("Gtk").removeprefix("Adw")
            self.about.set_label(_("About: {name}").format(name=name))
        else:
            self.about.set_label(_("About: the whole project"))

        self.send_button.set_label(
            {"service": _("Do it"), "agent": _("Copy for my agent"), "none": _("Connect…")}[mode]
        )
        self.hint.set_label({
            "service": _("The request and parts of the design are sent to your service."),
            "agent": _("Paste it into your agent. Save your own changes first."),
            "none": _("Connect an agent, or add an AI service with its key."),
        }[mode])
        self.__update_buttons()

    def __update_buttons(self):
        running = self.assistant is not None
        self.stop_button.set_visible(running)
        self.send_button.set_visible(not running)
        self.send_button.set_sensitive(self.__mode() == "none" or bool(self.__get_text()))

        project, request = self.__project, self.__request
        self.undo_button.set_visible(bool(
            not running and project and request and request[1] > request[0]
            and (project.history_index, project.history_index_version) == request[1:]
        ))

    def __show_answer(self, text):
        self.answer.set_label(text)
        self.answer.set_visible(bool(text))

    def send(self):
        mode = self.__mode()
        if mode == "none":
            self.activate_action("win.agent_connection", None)
            return

        text = self.__get_text()
        if not text:
            return

        if not self.__project.filename:
            self.__show_answer(_("Save the project first."))
        elif mode == "agent":
            self.get_clipboard().set(self.get_agent_message())
            self.__show_answer(_("Copied, now paste it into your agent."))
        else:
            self.__start(text)

    def __start(self, text):
        project = self.__project
        before = project.history_index

        def on_step(name, arguments):
            if running is self.assistant and (step := state.summarize(name, arguments)):
                self.steps.append(step)
                self.update()

        def on_done(answer, error):
            if running is not self.assistant:
                return
            self.assistant = None
            self.__request = (before, project.history_index, project.history_index_version)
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
        self.__show_answer(_("Working…"))
        self.update()
        running.start()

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
        before = running.history_start
        self.__request = (before, self.__project.history_index, self.__project.history_index_version)
        self.__show_answer(_("Stopped."))
        self.update()

    def undo_request(self):
        if not self.__request:
            return
        before = self.__request[0]
        while self.__project.history_index > before:
            index = self.__project.history_index
            self.__project.undo()
            if self.__project.history_index == index:
                break
        self.__request = None
        self.steps = []
        self.__show_answer(_("Undone."))
        self.update()

    def __on_timeout(self):
        self.update()
        return GLib.SOURCE_CONTINUE

    def __on_map(self, widget):
        self.update()
        if self.__timeout is None:
            self.__timeout = GLib.timeout_add_seconds(1, self.__on_timeout)

    def __on_unmap(self, widget):
        if self.__timeout is not None:
            GLib.source_remove(self.__timeout)
            self.__timeout = None
