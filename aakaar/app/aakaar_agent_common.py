#
# Aakaar - What the agent screen and the agent panel both say
#
# SPDX-License-Identifier: LGPL-2.1-only
#

from gi.repository import Gtk

from aakaar import _
from aakaar import aakaar_assistant as assistant
from aakaar import aakaar_mcp_state as state
from aakaar.aakaar_plain_names import get_property_name


def describe(step):
    """One change in plain words, from the summary of a tool call"""
    tool = step.get("tool", "")
    name = step.get("name") or step.get("object") or step.get("source") or ""
    kind = (step.get("type") or "").removeprefix("Gtk").removeprefix("Adw")

    property_name = get_property_name(step.get("property", "")).lower()
    text = {
        "object_add": _("Added {kind} {name}").format(kind=kind, name=name),
        "object_duplicate": _("Copied {name}").format(name=name),
        "object_remove": _("Removed {name}").format(name=name),
        "object_rename": _("Renamed {name}").format(name=name),
        "object_reparent": _("Moved {name}").format(name=name),
        "object_reorder": _("Reordered {name}").format(name=name),
        "property_set": _("Changed {property} of {name}").format(property=property_name, name=name),
        "property_unset": _("Reset {property} of {name}").format(property=property_name, name=name),
        "layout_property_set": _("Changed the placement of {name}").format(name=name),
        "ui_add": _("Added the screen {name}").format(name=step.get("filename", "")),
        "css_add": _("Added styles"),
        "css_set": _("Changed styles"),
        "icons_add": _("Added a folder with icons"),
        "icons_remove": _("Removed a folder with icons"),
        "data_add": _("Added a detail to {name}").format(name=name),
        "answers_set": _("Changed the answers of {name}").format(name=name),
        "breakpoint_set": _("Changed {name} on small screens").format(name=name),
        "import_ui": _("Read the file {name}").format(name=step.get("path", "")),
        "signal_add": _("Connected an event of {name}").format(name=name),
        "link_add": _("Linked {name}").format(name=name),
        "value_follow": _("Made {name} show a value").format(name=name),
        "note_done": _("Did what a note says"),
        "suggestion_add": _("Made a suggestion"),
        "project_create": _("Created the project {name}").format(name=step.get("path", "")),
        "project_open": _("Opened {name}").format(name=step.get("path", "")),
        "project_save": _("Saved the project"),
    }.get(tool)
    if tool == "property_set" and step.get("count"):
        text = _("Changed several properties: {count}").format(count=step["count"])

    return " ".join((text or tool.replace("_", " ").capitalize()).split())


def get_effort_name(effort):
    return {
        "none": _("Off"),
        "minimal": _("Minimal"),
        "low": _("Low"),
        "medium": _("Medium"),
        "high": _("High"),
        "xhigh": _("Very high"),
        "max": _("Maximum"),
    }.get(effort) or _("Default")


def get_effort_choices(efforts):
    """What to offer for the efforts of a model, see AakaarModel. Empty if there is nothing to choose"""
    return ["", *(["low", "medium", "high"] if efforts is None else efforts)] if efforts is None or efforts else []


def get_service_name(service):
    return service["name"] or service["url"].split("/")[2]


class AgentStatus:
    """Who can work on a project now. Everything that shows it uses this, so it is the same everywhere"""

    def __init__(self):
        self.servers = state.list_servers()
        # The same agent can have several sessions
        self.agents = list(dict.fromkeys(server.get("client") or _("Unknown agent") for server in self.servers))
        self.model = assistant.load_settings()["model"] if assistant.is_configured() else None

        reached = assistant.is_reached() if self.model else None
        self.names = self.agents + ([self.model] if reached else [])

        if not state.load_settings()["enabled"]:
            self.kind, self.text = "paused", _("Agents paused")
        elif self.names:
            self.kind, self.text = "connected", _("Connected to {name}").format(name=", ".join(self.names))
        elif reached is False:
            self.kind, self.text = "unreachable", _("Can not reach {name}").format(name=self.model)
        elif self.model:
            # Nobody asked it anything until now
            self.kind, self.text = "ready", _("{name} is set up").format(name=self.model)
        else:
            self.kind, self.text = "none", _("No agent connected")

    def get_steps(self, project=None, own=()):
        """What was done in a project or in any of them, the last one at the end. own is what the custom API did"""
        steps = list(own)
        for server in self.servers:
            if project is None or project == server.get("project"):
                steps += server.get("recent") or []
        return sorted(steps, key=lambda step: step.get("time") or 0)


def setup_message(folder):
    """One message which lets an agent add Aakaar by itself"""
    return (
        f"Add an MCP server named aakaar which runs this command: `{state.shell_command(folder)}` "
        "Then tell me if I have to restart you."
    )


EXAMPLE = "Using Aakaar, make a window with a search field and a list, and save it as notes."


class Activity(Gtk.ListBox):
    """The latest changes, the newest first"""

    def __init__(self, **kwargs):
        super().__init__(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"], **kwargs)
        self.steps = []
        self.set_visible(False)

    def set_steps(self, steps, limit=6):
        steps = list(reversed(steps))[:limit]
        if steps == self.steps:
            return
        self.steps = steps
        self.remove_all()
        for step in steps:
            label = Gtk.Label(
                label=describe(step), xalign=0, wrap=True, margin_top=9, margin_bottom=9, margin_start=12, margin_end=12
            )
            self.append(Gtk.ListBoxRow(child=label, activatable=False))
        self.set_visible(bool(steps))
