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

from types import SimpleNamespace

from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk

from aakaar import _
from aakaar import aakaar_assistant as assistant
from aakaar import aakaar_attachment as attachment
from aakaar import aakaar_mcp_state as state
from aakaar.aakaar_compare import get_changes
from aakaar.aakaar_notes import get_notes, remove_note
from aakaar.aakaar_object import AakaarObject
from aakaar.aakaar_project import AakaarProject
from aakaar.aakaar_suggestions import MAX_SUGGESTIONS, clear_suggestions, get_directory, list_suggestions
from aakaar.aakaar_ui import AakaarUI
from aakaar.aakaar_versions import add_version
from aakaar.utils import Later

from .aakaar_agent_common import Activity, AgentStatus
from .aakaar_note_dialog import AakaarNoteDialog, get_title
from .aakaar_review_dialog import AakaarReviewDialog
from .aakaar_service_button import AakaarServiceButton
from .aakaar_suggestions_dialog import AakaarSuggestionsDialog

WORK_ON_NOTES = (
    "Work through the notes of the user, project_tree lists them. One after the other, do what the note says about its "
    "element and call note_done for it. If one is not clear, leave it and say why."
)
ASK_FOR_SUGGESTIONS = (
    f"Do not change the project itself, make {MAX_SUGGESTIONS} suggestions to choose from: open the project, make the "
    "change in one way, call suggestion_add, and do the same for the next one in a clearly different way. Do not save. "
    "Then tell me to look at them in Aakaar."
)


def get_ideas():
    """What the button says, what it is for, and what the agent is asked. {it} is what is selected"""
    return (
        (_("Make it nicer"), _("Spacing, alignment, text sizes and which button stands out"),
         "Make {it} look nicer: spacing, alignment, text styles, and which button stands out. Keep what it does, and all "
         "texts, names, links and events."),
        (_("Check for mistakes"), _("What is hard to read, misspelled or missing"),
         "Look for mistakes in {it} and fix them. Call check_screen first, then look at spelling, missing labels, and "
         "elements which do nothing or do not fit together. Say what you fixed, and what the user has to decide."),
        (_("Fill with examples"), _("Rows, options and texts, so that it looks like in use"),
         "Fill {it} with realistic examples, so that it looks like it is in use: rows in lists, options, and texts. "
         "Do not add anything else."),
    )


def get_states():
    """What the user reads while the model works, see AakaarAssistant.get_live()"""
    return {
        "waiting": _("Working…"),
        "thinking": _("Thinking…"),
        "text": _("Writing…"),
        "call": _("Preparing the next step…"),
    }


def _get_thumbnail(png):
    return Gdk.Texture.new_from_bytes(GLib.Bytes.new(attachment.read_picture(png, 110)))


class _End:
    """Keeps the end of what is in a scrolled window in view, unless the user looks at something before it"""

    def __init__(self, scrolled):
        self.is_followed = True
        self.__adjustment = scrolled.get_vadjustment()
        self.__later = Later(self.__scroll, 50)
        self.__adjustment.connect("changed", lambda a: self.is_followed and self.__later.queue())
        self.__adjustment.connect("value-changed", self.__on_value_changed)

    def __get_end(self):
        return self.__adjustment.get_upper() - self.__adjustment.get_page_size()

    def __scroll(self):
        if self.is_followed:
            self.__adjustment.set_value(self.__get_end())

    def __on_value_changed(self, adjustment):
        self.is_followed = adjustment.get_value() >= self.__get_end() - 30

    def follow(self):
        self.is_followed = True
        self.__later.queue()


class _Thinking(Gtk.Expander):
    """What the model thought. It is open while it thinks, unless the user closed it, and closed after that"""

    # More of it would take long to draw again and again
    MAX_LIVE = 3000
    LIVE_HEIGHT = 160

    def __init__(self, on_opened, text=""):
        """on_opened is for when the user opens or closes it after that"""
        super().__init__(label=_("What it thought"))
        # The bar to scroll is above what is in there
        self.label = Gtk.Label(xalign=0, wrap=True, wrap_mode=2, selectable=True, margin_end=10, css_classes=["dim-label"])
        self.scrolled = Gtk.ScrolledWindow(child=self.label, hscrollbar_policy=Gtk.PolicyType.NEVER, margin_top=6,
                                           propagate_natural_height=True)
        self.set_child(self.scrolled)
        self.end = _End(self.scrolled)
        self.is_live = False
        self.__on_opened = on_opened
        self.__is_wanted = True
        self.__handler = self.connect("notify::expanded", self.__on_expanded)
        self.set_text(text)

    def __on_expanded(self, expander, pspec):
        if self.is_live:
            self.__is_wanted = self.get_expanded()
        else:
            self.__on_opened()

    def set_text(self, text, is_live=False):
        has_changed = is_live != self.is_live or bool(text) != self.get_visible()
        self.is_live = is_live
        if is_live and len(text) > self.MAX_LIVE:
            text = "…" + text[-self.MAX_LIVE:].partition(" ")[2]
        self.label.set_label(text)
        self.set_visible(bool(text))
        # All of it is in the conversation when it is done, which scrolls too
        self.scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC if is_live else Gtk.PolicyType.NEVER)
        self.scrolled.set_max_content_height(self.LIVE_HEIGHT if is_live else -1)
        if has_changed:
            with self.handler_block(self.__handler):
                self.set_expanded(is_live and self.__is_wanted)
            self.end.is_followed = True


class _Bubble(Gtk.Box):
    """A request of the user, and what the answer was if it is not the last one"""

    def __init__(self, exchange, on_opened, with_answer=False):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        request = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, css_classes=["request"], halign=Gtk.Align.END)
        if exchange.picture:
            request.append(Gtk.Picture(
                paintable=_get_thumbnail(exchange.picture), content_fit=Gtk.ContentFit.CONTAIN, halign=Gtk.Align.START,
                alternative_text=_("The picture of the request"),
            ))
        request.append(Gtk.Label(label=exchange.title, xalign=0, wrap=True, wrap_mode=2, selectable=True))
        self.append(request)
        if with_answer:
            if exchange.thinking:
                self.append(_Thinking(on_opened, exchange.thinking))
            answer = _("Undone.") if exchange.is_undone else exchange.answer
            self.append(Gtk.Label(label=answer, xalign=0, wrap=True, wrap_mode=2, selectable=True, visible=bool(answer),
                                  css_classes=["dim-label"]))


class AakaarAgentPanel(Gtk.Box):
    """Say what should change and see what was done"""

    __gtype_name__ = "AakaarAgentPanel"

    __gsignals__ = {
        # An agent in another application made some
        "suggestions-ready": (GObject.SignalFlags.RUN_LAST, None, (int,)),
    }

    def __init__(self, **kwargs):
        super().__init__(
            orientation=Gtk.Orientation.VERTICAL, spacing=10, width_request=300, hexpand=False,
            css_classes=["agent-panel"], **kwargs
        )
        self.__project = None
        self.__handlers = []
        self.__timeout = None
        self.assistant = None
        self.steps = []
        # The request that was done last, as long as it can be taken back
        self.__request = None
        # The project when the last request was made, to compare with
        self.__before = None
        # What was asked for since the project was opened, so that the next request can be about it
        self.exchanges = []
        # PNG of what goes with the next request
        self.picture = None
        self.suggestions = []
        self.suggestions_dialog = None
        self.note_dialog = None
        self.__monitor = None
        self.__notes_later = Later(self.__update_notes, 50)
        self.__suggestions_later = Later(self.__on_suggestions_changed, 700)

        self.title = Gtk.Label(xalign=0, wrap=True, css_classes=["heading"], hexpand=True)
        self.forget_button = Gtk.Button(
            icon_name="edit-clear-all-symbolic", css_classes=["flat"], valign=Gtk.Align.START, visible=False,
            tooltip_text=_("Start a new conversation. The design stays as it is"),
        )
        self.forget_button.connect("clicked", lambda b: self.forget())
        top = Gtk.Box(spacing=6)
        top.append(self.title)
        top.append(self.forget_button)
        self.append(top)

        self.activity = Activity()
        self.answer = Gtk.Label(xalign=0, wrap=True, wrap_mode=2, selectable=True, visible=False)
        # Not every service tells it
        self.thinking = _Thinking(self.__stay)
        # What the model does right now
        self.status = Gtk.Label(xalign=0, css_classes=["dim-label"])
        self.status_row = Gtk.Box(spacing=8, visible=False)
        self.status_row.append(Adw.Spinner())
        self.status_row.append(self.status)
        self.conversation = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        history = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, valign=Gtk.Align.START)
        history.append(self.conversation)
        history.append(self.activity)
        history.append(self.thinking)
        history.append(self.answer)
        history.append(self.status_row)
        self.suggestions_button = Gtk.Button(css_classes=["suggested-action"], visible=False)
        self.suggestions_button.connect("clicked", lambda b: self.show_suggestions())
        history.append(self.suggestions_button)
        # It reaches the sides of the panel, or it would cut the shadows of what is in it
        history.add_css_class("conversation")
        self.scrolled = Gtk.ScrolledWindow(child=history, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        # The end is what is new
        self.end = _End(self.scrolled)
        self.append(self.scrolled)

        self.append(self.__create_notes())

        self.service_button = AakaarServiceButton()
        self.service_button.connect("changed", self.__on_service_changed)
        heading = Gtk.Box(spacing=6)
        heading.append(Gtk.Label(label=_("What should change?"), xalign=0, hexpand=True, css_classes=["heading"]))
        heading.append(self.service_button)
        self.append(heading)
        self.about = Gtk.Label(xalign=0, ellipsize=3, css_classes=["dim-label", "caption"])
        self.append(self.about)
        self.ideas = Adw.WrapBox(child_spacing=6, line_spacing=6, natural_line_length=276)
        for title, tooltip, text in get_ideas():
            button = Gtk.Button(label=title, tooltip_text=tooltip, css_classes=["idea"])
            button.connect("clicked", lambda b, title, text: self.ask(text.format(it=self.__get_it()), title), title, text)
            self.ideas.append(button)
        self.append(self.ideas)
        self.text = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, top_margin=8, bottom_margin=8,
                                 left_margin=8, right_margin=8, height_request=80)
        self.text.update_property([Gtk.AccessibleProperty.LABEL], [_("What should change?")])
        self.text.get_buffer().connect("changed", lambda b: self.__update_buttons())
        frame = Gtk.ScrolledWindow(child=self.text, css_classes=["card"], hscrollbar_policy=Gtk.PolicyType.NEVER,
                                   # The corners of the text are square
                                   overflow=Gtk.Overflow.HIDDEN)
        self.append(frame)
        self.append(self.__create_picture_row())
        self.suggestions_check = Gtk.CheckButton(
            label=_("Make {n} to choose from").format(n=MAX_SUGGESTIONS), hexpand=True,
            tooltip_text=_("Nothing changes until you choose one"),
        )
        options = Gtk.Box(spacing=6)
        options.append(self.suggestions_check)
        options.append(self.add_picture_button)
        self.append(options)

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

        self.changes_button = Gtk.Button(label=_("Agent changes"), action_name="win.agent_changes",
                                         css_classes=["flat", "idea"],
                                         tooltip_text=_("What agents did to this project, to take back some of it"))
        settings = Gtk.Button(label=_("Connection"), css_classes=["flat", "idea"], tooltip_text=_("Connection settings"))
        settings.connect("clicked", lambda b: self.activate_action("win.agent_connection", None))
        more = Gtk.Box(spacing=6, homogeneous=True)
        more.append(self.changes_button)
        more.append(settings)
        self.append(more)

        paste = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        paste.connect("key-pressed", self.__on_key_pressed)
        self.text.add_controller(paste)
        drop = Gtk.DropTarget.new(Gio.File, Gdk.DragAction.COPY)
        drop.set_gtypes([Gio.File, Gdk.Texture])
        drop.connect("drop", lambda target, value, x, y: self.__take_picture(value))
        # Before the text, which would take the address of the file
        drop.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        self.add_controller(drop)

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
        for handler in self.__handlers:
            self.__project.disconnect(handler)
        self.__handlers = []

        self.__project = project
        self.__watch_suggestions()
        self.forget()
        self.set_picture(None)
        self.suggestions_check.set_active(False)
        self.text.get_buffer().set_text("")
        if project:
            self.__handlers = [
                project.connect("selection-changed", lambda p: self.update()),
                project.connect("notes-changed", lambda p: self.__notes_later.queue()),
                project.connect("changed", lambda p: self.__notes_later.queue()),
                project.connect("notify::filename", lambda p, pspec: self.__watch_suggestions()),
            ]
        self.__update_notes()
        self.update()

    def forget(self):
        """The next request has nothing to do with the ones before"""
        if self.assistant:
            return
        self.exchanges = []
        self.__request = None
        self.steps = []
        self.__show_answer("")
        self.__update_conversation()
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

    def __get_it(self):
        """What a request without words of the user is about"""
        selection = self.__project.get_selection() if self.__project else []
        item = selection[0] if selection else None
        if self.__selected():
            return "the selected element and what is in it"
        return f"the screen {item.filename}" if isinstance(item, AakaarUI) and item.filename else "the whole project"

    def get_agent_message(self, text=None):
        """What to say to an agent in another application"""
        parts = [f"In Aakaar: {self.get_context()}", text or self.__get_request_text()]
        if self.picture:
            parts.append(f"Look at my picture first, call attached_picture with the id {attachment.store(self.picture)}. "
                         f"{assistant.ABOUT_PICTURE}")
        parts.append(
            ASK_FOR_SUGGESTIONS if self.suggestions_check.get_active() else "Open the project, make the change and save it."
        )
        return "\n\n".join(parts)

    def __get_request_text(self):
        return self.__get_text() or (_("Build what is in the picture") if self.picture else "")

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
        self.service_button.update()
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
        running, has_text = self.assistant is not None, bool(self.__get_request_text())
        self.stop_button.set_visible(running)
        self.status_row.set_visible(running)
        self.send_button.set_visible(not running)
        mode = mode or self.__mode()
        self.send_button.set_sensitive(has_text or mode in ["none", "paused"])
        self.copy_button.set_sensitive(has_text)
        for widget in [self.ideas, self.notes_button, self.suggestions_check, self.service_button]:
            widget.set_sensitive(not running)
        self.forget_button.set_visible(bool(self.exchanges) and not running)

        project, request = self.__project, self.__request
        self.done_buttons.set_visible(bool(
            not running and project and request and request.history_end[0] > request.history_start[0]
            and (project.history_index, project.history_index_version) == request.history_end
        ))
        self.undo_button.set_tooltip_text(
            _("Goes back to your last change") if request and request.interrupted else _("Goes back to before the request")
        )

    def __on_service_changed(self, button):
        assistant.check_service(10)
        self.update()

    def __show_answer(self, text, thinking=""):
        self.answer.set_label(text)
        self.answer.set_visible(bool(text))
        self.thinking.set_text(thinking)
        self.end.follow()

    def __stay(self):
        """The user looks at something in the conversation, its end must not take that away"""
        self.end.is_followed = False

    def __show_live(self, running):
        """What the model thinks and says until now"""
        state, thinking, text = running.get_live()
        self.status.set_label(get_states()[state])
        self.thinking.set_text(thinking, is_live=True)
        self.answer.set_label(text)
        self.answer.set_visible(bool(text))

    def send(self):
        self.ask(self.__get_request_text())

    def ask(self, text, title=None):
        """title is what the user reads instead of text, for a request which is not in their words"""
        mode = self.__mode()
        if mode in ["none", "paused"]:
            self.activate_action("win.agent_connection", None)
        elif self.assistant or not self.__check_request(text):
            return
        elif mode == "agent":
            self.copy_request(text)
        else:
            self.__start(text, title)

    def __check_request(self, text):
        if not text:
            return False
        if not self.__project.filename:
            self.__show_answer(_("Save the project first."))
            return False
        return True

    def copy_request(self, text=None):
        if self.__check_request(text or self.__get_request_text()):
            self.get_clipboard().set(self.get_agent_message(text))
            self.__show_answer(_("Copied, now paste it into your agent."))

    def __start(self, text, title=None):
        project = self.__project
        exchange = assistant.Exchange(text, assistant.get_content(text, self.get_context(), self.picture), title)
        exchange.picture = self.picture
        own_words = title is None

        def on_step(name, arguments):
            if running is self.assistant and (step := state.summarize(name, arguments)):
                self.steps.append(step)
                name = step.get("name") or step.get("object")
                if name and name not in exchange.names:
                    exchange.names.append(name)
                self.update()

        def on_live():
            if running is self.assistant:
                self.__show_live(running)

        def finish(error):
            self.assistant = None
            exchange.is_failed = error is not None
            if error is None and own_words:
                self.text.get_buffer().set_text("")
            if error is None:
                self.set_picture(None)

        def on_done(answer, error):
            if running is not self.assistant:
                return
            finish(error)
            exchange.answer = error or answer
            exchange.thinking = running.get_live()[1]
            self.__finish(running, exchange)
            self.__show_answer(exchange.answer, exchange.thinking)
            self.update()

        def on_suggestion_step(name, arguments):
            # They are about copies, nothing changed yet
            if running is self.assistant:
                self.status.set_label(
                    _("Making {n} suggestions, {done} are done…").format(n=MAX_SUGGESTIONS, done=running.n_done)
                )

        def on_suggestions(suggestions, error):
            if running is not self.assistant:
                return
            finish(error)
            self.suggestions = suggestions
            for suggestion in suggestions:
                suggestion.exchange = exchange
            exchange.answer = error or _("Made {n} suggestions.").format(n=len(suggestions))
            self.__show_answer(exchange.answer)
            self.__update_suggestions()
            self.update()
            self.show_suggestions()

        try:
            if self.suggestions_check.get_active():
                running = assistant.AakaarSuggestionRun(
                    project, exchange.content, on_suggestion_step, on_suggestions, self.exchanges
                )
            else:
                running = assistant.AakaarAssistant(
                    project, exchange.content, on_step, on_done, self.exchanges, on_live=on_live
                )
        except Exception as e:
            self.__show_answer(str(e))
            return

        self.assistant = running
        self.steps = []
        self.__request = None
        self.__before = project.get_contents()
        exchange.conversation = running.conversation
        self.exchanges.append(exchange)
        self.__update_conversation()
        self.__show_answer("")
        self.status.set_label(get_states()["waiting"])
        self.update()
        running.start()

    def __update_conversation(self):
        while child := self.conversation.get_first_child():
            self.conversation.remove(child)
        for exchange in self.exchanges:
            self.conversation.append(_Bubble(exchange, self.__stay, with_answer=exchange is not self.exchanges[-1]))

    def __finish(self, running, exchange):
        """running is what did it, with where it is in the history"""
        self.__request = running
        running.exchange = exchange
        add_version(
            self.__project.filename, self.__before, self.__project.get_contents(), running.settings["model"], exchange.title
        )

    # Suggestions

    def __watch_suggestions(self):
        """Agents in other applications make them too"""
        if self.__monitor:
            self.__monitor.cancel()
            self.__monitor = None
        self.__suggestions_later.cancel()
        self.suggestions = []
        if self.__project and self.__project.filename:
            directory = Gio.File.new_for_path(get_directory(self.__project.filename))
            try:
                self.__monitor = directory.monitor_directory(Gio.FileMonitorFlags.NONE, None)
                self.__monitor.connect("changed", lambda *args: self.__suggestions_later.queue())
            except GLib.Error:
                # They are still found when the project is opened again
                pass
            self.suggestions = list_suggestions(self.__project.filename)
        self.__update_suggestions()

    def __on_suggestions_changed(self):
        if not self.__project or not self.__project.filename:
            return
        # The ones of the custom API are only here
        mine = [suggestion for suggestion in self.suggestions if suggestion.path is None]
        known = {suggestion.path for suggestion in self.suggestions}
        found = list_suggestions(self.__project.filename)
        self.suggestions = found or mine
        self.__update_suggestions()
        if any(suggestion.path not in known for suggestion in found):
            self.emit("suggestions-ready", len(found))

    def __update_suggestions(self):
        n = len(self.suggestions)
        self.suggestions_button.set_visible(n > 0)
        self.suggestions_button.set_label(
            _("Look at the suggestion") if n == 1 else _("Choose one of {n} suggestions").format(n=n)
        )

    def show_suggestions(self):
        if not self.suggestions:
            return None
        project = self.__project
        self.suggestions_dialog = AakaarSuggestionsDialog(project, self.suggestions)
        self.suggestions_dialog.connect("decided", self.__on_suggestion_decided, project)
        self.suggestions_dialog.present(self.get_root())
        return self.suggestions_dialog

    def __on_suggestion_decided(self, dialog, suggestion, project):
        if project is not self.__project:
            return

        exchange = getattr(suggestion or self.suggestions[0], "exchange", None)
        if suggestion:
            start = project.history_index, project.history_index_version
            before = project.get_contents()
            if not suggestion.choose(project):
                self.__show_answer(_("The design is too different now, ask for new ones."))
                return

            self.__before = before
            done = SimpleNamespace(
                history_start=start, history_end=(project.history_index, project.history_index_version),
                interrupted=False, settings={"model": suggestion.author},
            )
            answer = _("You chose “{title}”.").format(title=suggestion.title)
            if exchange is None:
                exchange = assistant.Exchange(answer, answer)
            exchange.answer = answer
            self.__finish(done, exchange)
        else:
            answer = _("You chose none of them.")
            if exchange:
                exchange.answer = answer

        clear_suggestions(project.filename)
        self.suggestions = []
        self.__update_suggestions()
        self.__show_answer(answer)
        self.update()

    # Pictures

    def __create_picture_row(self):
        self.add_picture_button = Gtk.Button(
            child=Adw.ButtonContent(icon_name="image-x-generic-symbolic", label=_("Picture")), css_classes=["idea"],
            tooltip_text=_("Add a sketch or screenshot of what you want. You can also paste it into the text, or drop it here"),
            valign=Gtk.Align.CENTER,
        )
        self.add_picture_button.connect("clicked", lambda b: self.choose_picture())
        self.preview = Gtk.Picture(
            content_fit=Gtk.ContentFit.CONTAIN, halign=Gtk.Align.START,
            alternative_text=_("The picture of the request"),
        )
        remove = Gtk.Button(icon_name="user-trash-symbolic", tooltip_text=_("Remove the picture"), css_classes=["flat"],
                            valign=Gtk.Align.CENTER)
        remove.connect("clicked", lambda b: self.set_picture(None))
        self.picture_row = Gtk.Box(spacing=6, visible=False)
        self.picture_row.append(self.preview)
        self.picture_row.append(remove)
        return self.picture_row

    def set_picture(self, data):
        """data is what is in a file with a picture, or None"""
        if data is not None:
            try:
                data = attachment.read_picture(data)
            except attachment.AttachmentError:
                self.__show_answer(_("This is not a picture which can be used."))
                return False
        self.picture = data
        self.preview.set_paintable(_get_thumbnail(data) if data else None)
        self.picture_row.set_visible(data is not None)
        self.add_picture_button.set_visible(data is None)
        self.__update_buttons()
        return True

    def __take_picture(self, value):
        if isinstance(value, Gdk.Texture):
            return self.set_picture(value.save_to_png_bytes().get_data())
        try:
            return self.set_picture(value.load_contents(None)[1])
        except GLib.Error as e:
            self.__show_answer(e.message)
            return False

    def choose_picture(self):
        pictures = Gtk.FileFilter(name=_("Pictures"))
        pictures.add_pixbuf_formats()
        dialog = Gtk.FileDialog(title=_("Add a sketch or screenshot"), default_filter=pictures)

        def on_open(dialog, result):
            try:
                file = dialog.open_finish(result)
            except GLib.Error:
                # The user changed their mind
                return
            self.__take_picture(file)

        dialog.open(self.get_root(), None, on_open)

    def __on_key_pressed(self, controller, keyval, keycode, modifiers):
        is_paste = keyval in (Gdk.KEY_v, Gdk.KEY_V) and modifiers & Gdk.ModifierType.CONTROL_MASK
        clipboard = self.get_clipboard()
        formats = clipboard.get_formats()
        if not is_paste or not formats.contain_gtype(Gdk.Texture) or formats.contain_gtype(str):
            return False

        def on_read(clipboard, result):
            try:
                self.__take_picture(clipboard.read_texture_finish(result))
            except GLib.Error as e:
                self.__show_answer(e.message)

        clipboard.read_texture_async(None, on_read)
        return True

    # Notes

    def __create_notes(self):
        self.notes_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
        self.notes_list.update_property([Gtk.AccessibleProperty.LABEL], [_("Notes")])
        self.notes_button = Gtk.Button(label=_("Work on the notes"), css_classes=["idea"], valign=Gtk.Align.CENTER)
        self.notes_button.connect("clicked", lambda b: self.ask(WORK_ON_NOTES, _("Work on the notes")))
        top = Gtk.Box(spacing=6)
        top.append(Gtk.Label(label=_("Notes"), xalign=0, hexpand=True, css_classes=["heading"]))
        top.append(self.notes_button)
        self.notes_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, visible=False)
        self.notes_box.append(top)
        self.notes_box.append(Gtk.ScrolledWindow(
            child=self.notes_list, hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True,
            max_content_height=116,
        ))
        self.notes = []
        return self.notes_box

    def __update_notes(self):
        notes = get_notes(self.__project) if self.__project else []
        lines = [(note.note_id, get_title(note.object), note.text) for note in notes if note.object]
        if lines == self.notes:
            return

        self.notes = lines
        self.notes_list.remove_all()
        for note, (note_id, title, text) in zip([note for note in notes if note.object], lines):
            row = Adw.ActionRow(title=text, subtitle=title, use_markup=False, activatable=True,
                                tooltip_text=_("Change the note"))
            row.connect("activated", self.__on_note_activated, note)
            row.remove_button = Gtk.Button(icon_name="user-trash-symbolic", tooltip_text=_("Remove the note"),
                                           css_classes=["flat"], valign=Gtk.Align.CENTER)
            row.remove_button.connect("clicked", lambda b, note_id: remove_note(self.__project, note_id), note_id)
            row.add_suffix(row.remove_button)
            self.notes_list.append(row)
        self.notes_box.set_visible(bool(lines))

    def __on_note_activated(self, row, note):
        self.__project.set_selection([note.object])
        self.note_dialog = AakaarNoteDialog(note.object, note)
        self.note_dialog.present(self.get_root())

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
        exchange = self.exchanges[-1]
        exchange.answer = _("Stopped.")
        if isinstance(running, assistant.AakaarAssistant):
            _state, exchange.thinking, text = running.get_live()
            exchange.answer = f"{text}\n\n{exchange.answer}".strip()
            # What was done until now can be taken back
            self.__finish(running, exchange)
        self.__show_answer(exchange.answer, exchange.thinking)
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

        note = _("Rejecting them goes back to before the request.")
        dialog = AakaarReviewDialog(self.__before, project, changes, note, filename=project.filename)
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
        self.__request.exchange.is_undone = True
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
