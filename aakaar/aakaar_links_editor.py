#
# Links of an element in the Actions page
#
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
# SPDX-License-Identifier: LGPL-2.1-only
#

from gi.repository import GLib, GObject, Gtk, Pango

from .aakaar_links import (
    change_link,
    get_action_title,
    get_actions,
    get_links,
    get_targets,
    get_title,
    get_triggers,
    is_hidden_at_start,
    remove_link,
)
from .aakaar_object import AakaarObject
from .aakaar_placement import history_group
from .aakaar_plain_events import get_signal_name
from . import utils
from aakaar import _


class AakaarLinkRow(Gtk.Grid):
    """When [clicked] Do [Show] Target [Image “preview”]"""

    __gtype_name__ = "AakaarLinkRow"

    def __init__(self, link, **kwargs):
        self.link = link
        super().__init__(row_spacing=6, column_spacing=6, **kwargs)

        self.title = Gtk.Label(label=link.title, xalign=0, hexpand=True, wrap=True)
        self.attach(self.title, 0, 0, 2, 1)
        self.remove_button = Gtk.Button(
            icon_name="edit-delete-symbolic", tooltip_text=_("Remove link"), valign=Gtk.Align.START, css_classes=["flat"]
        )
        self.remove_button.update_property(
            [Gtk.AccessibleProperty.LABEL], [_("Remove link: {title}").format(title=link.title)]
        )
        self.remove_button.connect("clicked", lambda button: remove_link(self.link))
        self.attach(self.remove_button, 2, 0, 1, 1)

        self.triggers = [(get_signal_name(e.signal_id, e.detail), e.title) for e in get_triggers(link.source)]
        self.actions = [(action, get_action_title(action)) for action in get_actions(link.source, link.target)]
        self.targets = [(obj, get_title(obj)) for obj in get_targets(link.source)]

        self.trigger = self.__add_dropdown(1, _("When"), self.triggers, link.trigger, "trigger")
        # Most elements only have one, which is in the title
        for column in (0, 1):
            self.get_child_at(column, 1).set_visible(len(self.triggers) > 1)
        self.action = self.__add_dropdown(2, _("Do"), self.actions, link.action, "action")
        self.target = self.__add_dropdown(3, _("Target"), self.targets, link.target, "target")

        name = Gtk.Label(
            label=_("Your app runs {name}").format(name=link.signal.handler),
            xalign=0,
            ellipsize=Pango.EllipsizeMode.END,
            tooltip_text=link.signal.handler,
            css_classes=["caption", "dim-label"],
        )
        self.attach(name, 0, 4, 3, 1)

        # Nothing would seem to happen
        self.hide_button = None
        if link.action == "show" and "visible" in link.target.properties_dict and not is_hidden_at_start(link.target):
            hint = Gtk.Label(label=_("It is already shown when the app starts."), xalign=0, wrap=True, hexpand=True)
            self.hide_button = Gtk.Button(label=_("Hide at start"), valign=Gtk.Align.CENTER)
            self.hide_button.connect("clicked", self.__on_hide_button_clicked)
            box = Gtk.Box(spacing=6)
            box.append(hint)
            box.append(self.hide_button)
            self.attach(box, 0, 5, 3, 1)

    def __add_dropdown(self, row, title, options, current, field):
        self.attach(Gtk.Label(label=title, xalign=0, css_classes=["dim-label"]), 0, row, 1, 1)
        dropdown = Gtk.DropDown(
            hexpand=True,
            model=Gtk.StringList.new([name for value, name in options]),
            enable_search=field == "target",
            search_match_mode=Gtk.StringFilterMatchMode.SUBSTRING,
            expression=Gtk.PropertyExpression.new(Gtk.StringObject, None, "string"),
        )
        dropdown.update_property([Gtk.AccessibleProperty.LABEL], [title])
        values = [value for value, name in options]
        dropdown.props.selected = values.index(current) if current in values else Gtk.INVALID_LIST_POSITION
        dropdown.connect("notify::selected", self.__on_selected_notify, values, field)
        self.attach(dropdown, 1, row, 2, 1)
        return dropdown

    def __on_selected_notify(self, dropdown, pspec, values, field):
        if dropdown.props.selected < len(values):
            # This row is replaced, let the list close first
            GLib.idle_add(self.__change_link, {field: values[dropdown.props.selected]})

    def __change_link(self, changes):
        if self.get_parent():
            change_link(self.link, **changes)
        return GLib.SOURCE_REMOVE

    def __on_hide_button_clicked(self, button):
        target = self.link.target
        with history_group(target.project, _("Hide {name} at start").format(name=get_title(target))):
            target.properties_dict["visible"].value = "False"


class AakaarLinksEditor(Gtk.Box):
    __gtype_name__ = "AakaarLinksEditor"

    __gsignals__ = {
        # The user wants to choose the target of a new link
        "link-requested": (GObject.SignalFlags.RUN_LAST, None, ()),
        # And here how an application starts
        "starter-code-requested": (GObject.SignalFlags.RUN_LAST, None, ()),
    }

    def __init__(self, **kwargs):
        self.__object = None
        self.__state = None

        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6, **kwargs)

        self.append(Gtk.Label(label=_("Links to other elements"), xalign=0, css_classes=["heading"], margin_top=18))
        self.hint = Gtk.Label(
            label=_("Show, hide or open another element. It works in the preview, your app runs the function."),
            xalign=0,
            wrap=True,
            css_classes=["dim-label"],
        )
        self.append(self.hint)
        self.rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        self.append(self.rows)

        self.add_button = Gtk.Button(label=_("Link to another element"), halign=Gtk.Align.START, margin_top=6)
        self.add_button.connect("clicked", lambda button: self.emit("link-requested"))
        self.code_button = Gtk.Button(
            label=_("Python code for your app"), halign=Gtk.Align.START,
            tooltip_text=_("A program which shows this screen and does what the links say"),
        )
        self.code_button.connect("clicked", lambda button: self.emit("starter-code-requested"))
        self.append(self.add_button)
        self.append(self.code_button)

    @GObject.Property(type=AakaarObject)
    def object(self):
        return self.__object

    @object.setter
    def _set_object(self, obj):
        if obj == self.__object:
            return

        if self.__object:
            self.__object.project.disconnect_by_func(self.__on_project_changed)

        self.__object = obj
        self.__state = None

        if obj:
            obj.project.connect("changed", self.__on_project_changed)

        self.__update_view()

    def get_rows(self):
        return utils.widget_get_children(self.rows)

    def __on_project_changed(self, project):
        # It could have been removed
        if self.__object in project.get_selection():
            self.__update_view()

    def __get_state(self, links):
        """What the rows show, any change in the project can be about it"""
        targets = [(target.object_id, get_title(target)) for target in get_targets(self.__object)] if links else []
        return targets, [
            (link.link_id, link.title, link.trigger, link.signal.handler, is_hidden_at_start(link.target)) for link in links
        ]

    def __update_view(self):
        obj = self.__object
        links = get_links(obj.project, obj.ui_id, obj) if obj else []
        can_link = bool(obj) and bool(get_triggers(obj))
        self.set_visible(can_link or bool(links))
        self.add_button.set_visible(can_link)

        state = self.__get_state(links)
        if state == self.__state:
            return
        self.__state = state

        # Changing something in a row makes it again, the keyboard should not notice
        focus = None
        for i, row in enumerate(self.get_rows()):
            for name in ["trigger", "action", "target"]:
                if getattr(row, name).get_focus_child() or getattr(row, name).is_focus():
                    focus = i, name
            self.rows.remove(row)

        rows = [AakaarLinkRow(link) for link in links]
        for row in rows:
            self.rows.append(row)
        self.hint.set_visible(not rows)

        if focus and focus[0] < len(rows):
            getattr(rows[focus[0]], focus[1]).grab_focus()


Gtk.WidgetClass.set_css_name(AakaarLinksEditor, "AakaarLinksEditor")
