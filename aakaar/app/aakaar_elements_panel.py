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

from gi.repository import Gdk, GObject, Gtk

from aakaar import AakaarProject, _
from aakaar.aakaar_placement import get_add_problem, get_add_target
from aakaar.aakaar_plain_names import get_elements, get_object_name
from aakaar.aakaar_type_info import AakaarTypeInfo

PICTURES = "/io/github/nityam_vasu/Aakaar/app/images/elements"
# The canvas is another process, this is how it knows what is dragged onto it. See mrg_selection.py
DRAG_PREFIX = "aakaar-element:"


@Gtk.Template(resource_path="/io/github/nityam_vasu/Aakaar/app/aakaar_elements_panel.ui")
class AakaarElementsPanel(Gtk.Box):
    __gtype_name__ = "AakaarElementsPanel"

    __gsignals__ = {
        # The second one is an AakaarElement, or None if it came from the complete list
        "element-selected": (GObject.SignalFlags.RUN_LAST, None, (AakaarTypeInfo, object)),
    }

    # Pictures of the elements instead of their names in a list
    show_cards = GObject.Property(type=bool, default=False)

    searchentry = Gtk.Template.Child()
    stack = Gtk.Template.Child()
    listbox = Gtk.Template.Child()
    all_types = Gtk.Template.Child()
    all_button = Gtk.Template.Child()

    def __init__(self, **kwargs):
        self.__project = None
        # The groups which show their elements
        self.__open = {e.category for e in get_elements() if {"GtkBox", "GtkButton"} & set(e.types)}
        # One FlowBox and its title for every group
        self.__groups = []

        super().__init__(**kwargs)

        # Where a click would put it, so that nobody has to guess how things go into each other
        self.target_label = Gtk.Label(
            xalign=0, wrap=True, hexpand=True, margin_start=12, margin_end=6, css_classes=["dim-label", "caption"]
        )
        bar = Gtk.Box(margin_end=6)
        bar.append(self.target_label)
        self.cards_button = Gtk.ToggleButton(
            icon_name="view-grid-symbolic", tooltip_text=_("Show pictures"), css_classes=["flat"], valign=Gtk.Align.CENTER
        )
        self.cards_button.update_property([Gtk.AccessibleProperty.LABEL], [_("Show pictures")])
        bar.append(self.cards_button)
        self.insert_child_after(bar, self.searchentry)

        self.cards = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin_start=6, margin_end=6, margin_bottom=6)
        self.stack.add_named(Gtk.ScrolledWindow(child=self.cards, hscrollbar_policy=Gtk.PolicyType.NEVER), "cards")
        self.bind_property(
            "show-cards", self.cards_button, "active", GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE
        )
        self.connect("notify::show-cards", self.__on_show_cards_notify)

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
                self.__handlers.append(project.connect(signal, lambda p: self.__update_state()))

        self.__update_elements()

    def __update_elements(self, info=None):
        elements = get_elements()

        # Templates come and go often and are only in the complete list
        if info and not any(info.type_id in element.types for element in elements):
            return

        self.listbox.remove_all()
        self.__clear_cards()
        category = None
        for element in elements if self.__project else []:
            type_id = element.get_type_id(self.__project)
            if type_id is None:
                continue

            if element.category != category:
                category = element.category
                self.listbox.append(self.__new_group_row(category))

            label = Gtk.Label(label=element.name, xalign=0, ellipsize="end", margin_start=22)
            row = Gtk.ListBoxRow(child=label, tooltip_text=f"{element.purpose}\n{type_id}")
            row.element = element
            row.type_id = type_id
            row.tip = row.get_tooltip_text()
            row.add_controller(self.__new_drag_source(element))
            self.listbox.append(row)

        if self.show_cards:
            self.__add_cards()
        self.__update_state()
        self.__update_page()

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
        flow = None
        for element in get_elements() if self.__project else []:
            type_id = element.get_type_id(self.__project)
            if type_id is None:
                continue

            if flow is None or flow.category != element.category:
                title = Gtk.Box(spacing=6)
                icon = Gtk.Image()
                title.append(icon)
                title.append(Gtk.Label(label=element.category, xalign=0, ellipsize="end", css_classes=["heading"]))
                button = Gtk.Button(child=title, css_classes=["flat", "group"])
                button.connect("clicked", self.__on_group_clicked, element.category)
                self.cards.append(button)

                flow = Gtk.FlowBox(
                    homogeneous=True, min_children_per_line=2, max_children_per_line=4, selection_mode=Gtk.SelectionMode.NONE,
                    row_spacing=6, column_spacing=6
                )
                flow.category = element.category
                flow.button, flow.icon = button, icon
                flow.set_filter_func(self.__filter_func)
                flow.connect("child-activated", lambda flow, card: self.__on_listbox_row_activated(None, card))
                self.cards.append(flow)
                self.__groups.append(flow)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            picture = Gtk.Picture.new_for_resource(f"{PICTURES}/{element.key}.svg")
            picture.set_size_request(72, 42)
            box.append(picture)
            box.append(Gtk.Label(label=element.name, ellipsize="end", css_classes=["caption"]))
            card = Gtk.FlowBoxChild(child=box, css_classes=["element-card"], tooltip_text=f"{element.purpose}\n{type_id}")
            card.update_property([Gtk.AccessibleProperty.LABEL], [element.name])
            card.element = element
            card.type_id = type_id
            card.tip = card.get_tooltip_text()
            card.add_controller(self.__new_drag_source(element))
            flow.append(card)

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

        for item in items:
            problem = get_add_problem(project, project.type_info[item.type_id])
            item.set_sensitive(problem is None)
            item.set_tooltip_text(problem or item.tip)

        button = project.type_info["GtkButton"]
        if get_add_problem(project, button):
            text = _("Select another element to add more")
        else:
            target = get_add_target(project, button)
            if target:
                text = _("Goes into: {name}").format(name=get_object_name(target))
            elif any(True for ui in project.get_ui_list() if ui.get_n_items()):
                text = _("Goes into a new column")
            else:
                text = _("Goes into a new window")
        self.target_label.set_label(text)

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
        # Searching looks everywhere
        if text:
            return row.element.matches(text, row.type_id)
        return row.element.category in self.__open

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
            flow.set_visible(bool(text) or flow.category in self.__open)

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

        self.emit("element-selected", self.__project.type_info[row.type_id], row.element)


Gtk.WidgetClass.set_css_name(AakaarElementsPanel, "AakaarElementsPanel")
