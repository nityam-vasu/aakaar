#
# AakaarElementsPanel - Elements to add to a screen, by their plain name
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

from gi.repository import Adw, Gdk, GObject, Gtk

from aakaar import AakaarProject, _, utils
from aakaar import aakaar_own_templates as own
from aakaar.aakaar_placement import get_add_problem, get_add_target, unchanged
from aakaar.aakaar_plain_names import OFTEN_USED, get_elements, get_object_name
from aakaar.aakaar_type_info import AakaarTypeInfo

from .aakaar_template_dialogs import ask_to_remove, create_remove_button

PICTURES = "/io/github/nityam_vasu/Aakaar/app/images/elements"
# The canvas is another process, this is how it knows what is dragged onto it. See mrg_selection.py
DRAG_PREFIX = "aakaar-element:"
# Milliseconds without changes before looking at what can be added
STATE_DELAY = 60


@Gtk.Template(resource_path="/io/github/nityam_vasu/Aakaar/app/aakaar_elements_panel.ui")
class AakaarElementsPanel(Gtk.Box):
    __gtype_name__ = "AakaarElementsPanel"

    __gsignals__ = {
        # The second one is an AakaarElement, or None if it came from the complete list
        "element-selected": (GObject.SignalFlags.RUN_LAST, None, (AakaarTypeInfo, object)),
        # An AakaarPart, something they saved themselves
        "part-selected": (GObject.SignalFlags.RUN_LAST, None, (object,)),
    }

    # Pictures of the elements, or only their names in a list
    show_cards = GObject.Property(type=bool, default=True)
    # Keys of what was added, the last one first
    recent_elements = GObject.Property(type=GObject.TYPE_STRV)

    searchentry = Gtk.Template.Child()
    stack = Gtk.Template.Child()
    listbox = Gtk.Template.Child()
    all_types = Gtk.Template.Child()
    all_button = Gtk.Template.Child()

    def __init__(self, **kwargs):
        self.__project = None
        # The groups which show their elements
        self.__often = _("Often used")
        self.__parts = _("My parts")
        self.__open = {self.__often, self.__parts, get_elements()[0].category}
        # What every element adds to this project
        self.__infos = []
        # Keys in the first group, in the order they are shown
        self.__shown = []
        # One FlowBox and its title for every group
        self.__groups = []

        super().__init__(**kwargs)

        # One change can be many of them for the project
        shown = utils.WhenShown(self, self.__update_state)
        self.__state_later = utils.Later(shown.queue, STATE_DELAY)

        search = Gtk.Box(spacing=6, margin_start=6, margin_end=6, margin_top=6)
        self.insert_child_after(search, None)
        self.remove(self.searchentry)
        self.searchentry.props.hexpand = True
        search.append(self.searchentry)
        self.view_toggle = Adw.ToggleGroup(valign=Gtk.Align.CENTER, css_classes=["flat"])
        for name, icon, text in [
            ("cards", "view-grid-symbolic", _("Card view")),
            ("list", "view-list-symbolic", _("List view")),
        ]:
            self.view_toggle.add(Adw.Toggle(name=name, icon_name=icon, tooltip=text))
        search.append(self.view_toggle)

        # Where a click would put it, so that nobody has to guess how things go into each other
        self.target_label = Gtk.Label(
            xalign=0, wrap=True, margin_start=12, margin_end=6, css_classes=["dim-label", "caption"]
        )
        self.insert_child_after(self.target_label, search)

        self.cards = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin_start=6, margin_end=6, margin_bottom=6)
        self.stack.add_named(Gtk.ScrolledWindow(child=self.cards, hscrollbar_policy=Gtk.PolicyType.NEVER), "cards")
        self.bind_property(
            "show-cards", self.view_toggle, "active-name",
            GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE,
            lambda binding, cards: "cards" if cards else "list", lambda binding, name: name != "list",
        )
        self.connect("notify::show-cards", self.__on_show_cards_notify)
        self.connect("notify::recent-elements", lambda o, p: self.__update_often())

        # One search field is enough
        self.all_types.searchentry.set_visible(False)
        self.all_types.connect("type-selected", lambda o, info: self.emit("element-selected", info, None))
        self.all_button.connect("notify::active", lambda o, p: self.__update_page())

        self.listbox.set_filter_func(self.__filter_func)

    @GObject.Property(type=AakaarProject)
    def project(self):
        return self.__project

    @project.setter
    def _set_project(self, project):
        for handler in getattr(self, "_AakaarElementsPanel__handlers", []):
            self.__project.disconnect(handler)

        self.__project = project
        self.all_types.project = project
        self.__handlers = []

        if project:
            # A library was enabled or disabled
            for signal in ["type-info-added", "type-info-removed"]:
                self.__handlers.append(project.connect(signal, lambda p, info: self.__update_elements(info)))
            for signal in ["selection-changed", "changed"]:
                self.__handlers.append(project.connect(signal, lambda p: self.__state_later.queue()))

        self.__update_elements()

    def __update_elements(self, info=None):
        elements = get_elements()

        # Templates come and go often and are only in the complete list
        if info and not any(info.type_id in element.types for element in elements):
            return

        # Some are there before their library is on, adding one of them changes nothing in the list
        infos = [element.get_info(self.__project) for element in elements] if self.__project else []
        if info and infos == self.__infos:
            return
        self.__infos = infos

        self.listbox.remove_all()
        self.__clear_cards()
        self.__shown = [element.key for element in self.__get_often()]
        for category, elements in self.__get_groups():
            self.listbox.append(self.__new_group_row(category))
            for element in elements:
                self.listbox.append(self.__new_row(element, category))

        if self.show_cards:
            self.__add_cards()
        self.__update_state()
        self.__update_page()

    def __get_groups(self):
        """The name and the elements of every group which has something for this project"""
        if self.__project is None:
            return []

        elements = [element for element in get_elements() if element.get_info(self.__project)]
        by_key = {element.key: element for element in elements}
        groups = {
            self.__often: [by_key[key] for key in self.__shown if key in by_key],
            self.__parts: own.get_parts(self.__project.target_tk),
        }
        for element in elements:
            groups.setdefault(element.category, []).append(element)
        return [(category, elements) for category, elements in groups.items() if elements]

    def update_parts(self):
        """Something was saved or deleted"""
        self.__open.add(self.__parts)
        self.__update_elements()

    def __ask_to_remove(self, part):
        def remove():
            own.remove(own.PARTS, part.target_tk, part.name)
            self.update_parts()

        ask_to_remove(self.get_root(), part.name, _("Where it was added it stays as it is."), remove)

    # What is used often

    def __get_often(self):
        """The last ones used, and what everybody needs until there are enough of them"""
        if self.__project is None:
            return []
        elements = {element.key: element for element in get_elements() if element.get_info(self.__project)}
        keys = [key for key in dict.fromkeys([*(self.recent_elements or []), *OFTEN_USED]) if key in elements]
        return [elements[key] for key in keys[:len(OFTEN_USED)]]

    def mark_used(self, element):
        keys = [element.key, *[key for key in self.recent_elements or [] if key != element.key]]
        self.recent_elements = keys[:len(OFTEN_USED)]

    def __update_often(self):
        # The others stay where they are, things that move are hard to click
        often = {element.key: element for element in self.__get_often()}
        added = [element for key, element in often.items() if key not in self.__shown]
        removed = [key for key in self.__shown if key not in often]

        for key, element in zip(removed, added):
            i = self.__shown.index(key)
            self.__shown[i] = element.key
            row = self.listbox.get_row_at_index(i + 1)
            self.listbox.remove(row)
            self.listbox.insert(self.__new_row(element, self.__often), i + 1)
            if self.__groups:
                flow = self.__groups[0]
                flow.remove(flow.get_child_at_index(i))
                flow.insert(self.__new_card(element, self.__often), i)

        if added:
            self.__update_state()

    def __new_row(self, element, category):
        label = Gtk.Label(label=element.name, xalign=0, ellipsize="end", margin_start=22)
        row = Gtk.ListBoxRow(child=label)
        if isinstance(element, own.AakaarPart):
            label.set_hexpand(True)
            row.set_child(None)
            box = Gtk.Box()
            box.append(label)
            box.append(create_remove_button(element.name, lambda: self.__ask_to_remove(element)))
            row.set_child(box)
        self.__set_up(row, element, category)
        return row

    def __set_up(self, item, element, category):
        item.element = element
        item.category = category
        item.info = element.get_info(self.__project)
        item.type_id = item.info.type_id if item.info else element.get_type_id(self.__project)
        item.tip = f"{element.purpose}\n{item.type_id}"
        item.set_tooltip_text(item.tip)
        item.add_controller(self.__new_drag_source(element))

    # Cards

    def __on_show_cards_notify(self, obj, pspec):
        # The pictures are only loaded if somebody wants to see them
        self.__clear_cards()
        if self.show_cards:
            self.__add_cards()
        self.__update_state()
        self.__update_page()

    def __clear_cards(self):
        self.__groups = []
        while child := self.cards.get_first_child():
            self.cards.remove(child)

    def __add_cards(self):
        for category, elements in self.__get_groups():
            title = Gtk.Box(spacing=6)
            icon = Gtk.Image()
            title.append(icon)
            title.append(Gtk.Label(label=category, xalign=0, ellipsize="end", css_classes=["heading"]))
            button = Gtk.Button(child=title, css_classes=["flat", "group"])
            button.connect("clicked", self.__on_group_clicked, category)
            self.cards.append(button)

            flow = Gtk.FlowBox(
                homogeneous=True, min_children_per_line=2, max_children_per_line=4, selection_mode=Gtk.SelectionMode.NONE,
                row_spacing=6, column_spacing=6
            )
            flow.category = category
            flow.button, flow.icon = button, icon
            flow.set_filter_func(self.__filter_func)
            flow.connect("child-activated", lambda flow, card: self.__on_listbox_row_activated(None, card))
            for element in elements:
                flow.append(self.__new_card(element, category))
            self.cards.append(flow)
            self.__groups.append(flow)

    def __new_card(self, element, category):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        picture = Gtk.Picture.new_for_resource(f"{PICTURES}/{self.__get_picture_name(element)}.svg")
        picture.set_size_request(72, 42)
        box.append(picture)
        box.append(Gtk.Label(label=element.name, ellipsize="end", css_classes=["caption"]))
        child = box
        if isinstance(element, own.AakaarPart):
            child = Gtk.Overlay(child=box)
            child.add_overlay(create_remove_button(element.name, lambda: self.__ask_to_remove(element)))
        card = Gtk.FlowBoxChild(child=child, css_classes=["element-card"])
        card.update_property([Gtk.AccessibleProperty.LABEL], [element.name])
        self.__set_up(card, element, category)
        return card

    def __get_picture_name(self, element):
        """An own part looks like the element it is made with"""
        if not isinstance(element, own.AakaarPart):
            return element.key
        type_id, node = element.types[0], element.item.node
        if type_id == "GtkBox":
            values = {child.get("name"): child.text for child in node.findall("property")}
            return "column" if values.get("orientation") == "vertical" else "row"
        return next((known.key for known in get_elements() if type_id in known.types), "column")

    def __get_cards(self):
        for flow in self.__groups:
            i = 0
            while card := flow.get_child_at_index(i):
                yield card
                i += 1

    def __on_group_clicked(self, button, category):
        self.__toggle_group(category)

    def __toggle_group(self, category):
        self.__open ^= {category}
        i = 0
        while row := self.listbox.get_row_at_index(i):
            i += 1
            if row.element is None:
                row.icon.props.icon_name = self.__group_icon(row.category)
        self.listbox.invalidate_filter()
        self.__update_page()

    def __new_drag_source(self, element):
        source = Gtk.DragSource(actions=Gdk.DragAction.COPY)
        source.connect("prepare", self.__on_drag_prepare, element)
        source.connect("drag-begin", self.__on_drag_begin, element)
        return source

    def __on_drag_prepare(self, source, x, y, element):
        return Gdk.ContentProvider.new_for_value(DRAG_PREFIX + element.key)

    def __on_drag_begin(self, source, drag, element):
        label = Gtk.Label(label=element.name, css_classes=["element-drag"])
        Gtk.DragIcon.get_for_drag(drag).set_child(label)

    def __update_state(self):
        """Grey out what can not be added where the selection is"""
        project = self.__project
        self.target_label.set_visible(project is not None)
        if project is None:
            return

        items = list(self.__get_cards())
        i = 0
        while row := self.listbox.get_row_at_index(i):
            i += 1
            if row.element:
                items.append(row)

        with unchanged():
            self.__update_items(project, items)
            self.target_label.set_label(self.__get_target_text(project))

    def __update_items(self, project, items):
        # Many of the elements are there twice, or have the same type
        problems = {}
        for item in items:
            if item.type_id not in problems:
                # An own part can be made with something the project does not have
                problems[item.type_id] = get_add_problem(project, item.info) if item.info else None
            problem = item.element.get_problem(project) or problems[item.type_id]
            tip = problem or item.tip
            if item.get_sensitive() != (problem is None):
                item.set_sensitive(problem is None)
            if item.get_tooltip_text() != tip:
                item.set_tooltip_text(tip)

    def __get_target_text(self, project):
        button = project.type_info["GtkButton"]
        if get_add_problem(project, button):
            return _("Select another element to add more")
        if target := get_add_target(project, button):
            return _("Goes into: {name}").format(name=get_object_name(target))
        if any(ui.get_n_items() for ui in project.get_ui_list()):
            return _("Goes into a new column")
        return _("Goes into a new window")

    def __new_group_row(self, category):
        box = Gtk.Box(spacing=6)
        icon = Gtk.Image(icon_name=self.__group_icon(category))
        box.append(icon)
        box.append(Gtk.Label(label=category, xalign=0, ellipsize="end", css_classes=["heading"]))

        row = Gtk.ListBoxRow(child=box, css_classes=["group"])
        row.element = None
        row.category = category
        row.icon = icon
        return row

    def __group_icon(self, category):
        return "pan-down-symbolic" if category in self.__open else "pan-end-symbolic"

    def __filter_func(self, row):
        text = self.searchentry.props.text
        if row.element is None:
            return not text
        # Searching looks everywhere, and finds everything once
        if text:
            return row.category != self.__often and row.element.matches(text, row.type_id)
        return row.category in self.__open

    def __update_page(self):
        text = self.searchentry.props.text
        rows = []
        while row := self.listbox.get_row_at_index(len(rows)):
            rows.append(row)

        # Nobody should have to know where something is to find it
        found = not text or any(self.__filter_func(row) for row in rows)
        for flow in self.__groups:
            flow.invalidate_filter()
            flow.button.set_visible(not text)
            flow.icon.props.icon_name = self.__group_icon(flow.category)
            flow.set_visible(flow.category != self.__often if text else flow.category in self.__open)

        common = "cards" if self.show_cards else "common"
        self.stack.set_visible_child_name(common if found and not self.all_button.props.active else "all")
        self.all_types.searchentry.props.text = text

    @Gtk.Template.Callback("on_searchentry_search_changed")
    def __on_searchentry_search_changed(self, entry):
        self.listbox.invalidate_filter()
        self.__update_page()

    @Gtk.Template.Callback("on_searchentry_activate")
    def __on_searchentry_activate(self, entry):
        """Enter adds the first result"""
        if self.stack.get_visible_child_name() == "all" or not entry.props.text:
            return

        i = 0
        while row := self.listbox.get_row_at_index(i):
            if row.element and row.get_sensitive() and self.__filter_func(row):
                self.__on_listbox_row_activated(self.listbox, row)
                return
            i += 1

    @Gtk.Template.Callback("on_listbox_row_activated")
    def __on_listbox_row_activated(self, listbox, row):
        if row.element is None:
            self.__toggle_group(row.category)
            return

        if isinstance(row.element, own.AakaarPart):
            self.emit("part-selected", row.element)
        else:
            self.emit("element-selected", row.info, row.element)


Gtk.WidgetClass.set_css_name(AakaarElementsPanel, "AakaarElementsPanel")
