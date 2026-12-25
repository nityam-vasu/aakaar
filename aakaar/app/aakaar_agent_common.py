#
# Aakaar - What the agent screen and the agent panel both say
#
# SPDX-License-Identifier: LGPL-2.1-only
#

from gi.repository import Gtk

from aakaar import _
from aakaar import aakaar_mcp_state as state


def describe(step):
    """One change in plain words, from the summary of a tool call"""
    tool = step.get("tool", "")
    name = step.get("name") or step.get("object") or ""
    kind = (step.get("type") or "").removeprefix("Gtk").removeprefix("Adw")

    text = {
        "object_add": _("Added {kind} {name}").format(kind=kind, name=name),
        "object_remove": _("Removed {name}").format(name=name),
        "object_rename": _("Renamed {name}").format(name=name),
        "object_reparent": _("Moved {name}").format(name=name),
        "object_reorder": _("Reordered {name}").format(name=name),
        "property_set": _("Changed {property} of {name}").format(property=step.get("property", ""), name=name),
        "property_unset": _("Reset {property} of {name}").format(property=step.get("property", ""), name=name),
        "layout_property_set": _("Changed the placement of {name}").format(name=name),
        "ui_add": _("Added the screen {name}").format(name=step.get("filename", "")),
        "css_add": _("Added styles"),
        "css_set": _("Changed styles"),
        "data_add": _("Added a detail to {name}").format(name=name),
        "signal_add": _("Connected an event of {name}").format(name=name),
        "link_add": _("Linked {name}").format(name=name),
        "value_follow": _("Made {name} show a value").format(name=name),
        "project_create": _("Created the project {name}").format(name=step.get("path", "")),
        "project_open": _("Opened {name}").format(name=step.get("path", "")),
        "project_save": _("Saved the project"),
    }.get(tool)

    return " ".join((text or tool.replace("_", " ").capitalize()).split())


def setup_message(folder):
    """One message which lets an agent add Aakaar by itself"""
    return (
        f"Add an MCP server named aakaar which runs this command:\n\n{state.shell_command(folder)}\n\n"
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
