#
# AakaarWorkbench - Simplified layout for the project window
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

import re

from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk

from aakaar import AakaarCSS, AakaarGResource, AakaarObject, AakaarUI, _
from aakaar.aakaar_actions_editor import AakaarActionsEditor
from aakaar.aakaar_advanced_editor import AakaarCodeSnippet, AakaarStyleTags, AakaarTemplateRow
from aakaar.aakaar_base_file_monitor import FileStatus
from aakaar.aakaar_bundle_editor import AakaarBundleEditor
from aakaar.aakaar_design_editor import AakaarDesignEditor
from aakaar.aakaar_form import create_field, create_hint, create_section, create_switch_row, name_controls
from aakaar.aakaar_linked_values import AakaarLinkedValuesEditor
from aakaar.aakaar_links import get_triggers
from aakaar.aakaar_links_editor import AakaarLinksEditor
from aakaar.aakaar_app_style import get_style_file, replace_color
from aakaar.aakaar_app_style_editor import AakaarAppStyleEditor
from aakaar.aakaar_css_colors import AakaarColorPicker
from aakaar.aakaar_placement import (
    add_element, add_part, drop_element, get_add_problem, history_group, move_elements, resize_element
)
from aakaar.aakaar_plain_names import (
    get_element_names, get_elements, get_file_name, get_object_name, get_text_property, get_type_name, has_plain_name
)
from aakaar.aakaar_own_templates import AakaarPart, get_parts
from aakaar.aakaar_starter_code import get_starter_code
from aakaar.aakaar_text_popover import edit_text
from aakaar.aakaar_view import AakaarView
from aakaar.aakaar_zoom import ZOOM_LEVELS, get_next_zoom
from aakaar.control import AakaarEntry
from .aakaar_agent_panel import AakaarAgentPanel
from .aakaar_code_editor import AakaarCodeEditor  # noqa: F401 used in the template
from .aakaar_elements_panel import DRAG_PREFIX, AakaarElementsPanel  # noqa: F401 used in the template
from .aakaar_links_view import AakaarLinksView  # noqa: F401 used in the template
from .aakaar_checks_dialog import AakaarChecksDialog
from .aakaar_palette import AakaarCommand, AakaarPalette
from .aakaar_screen_button import OWN, SCREENS, AakaarScreenButton, get_screen_names
from .aakaar_start_page import AakaarStartPage
from .aakaar_starter_code_dialog import AakaarStarterCodeDialog

# Seconds, how long the last thing an agent did can be read
LIVE_TIME = 5

SHORTCUTS = {
    Gdk.KEY_1: ("panel", "elements"),
    Gdk.KEY_2: ("panel", "layers"),
    Gdk.KEY_3: ("panel", "files"),
    Gdk.KEY_l: ("mode", "links"),
    Gdk.KEY_c: ("mode", "code"),
    Gdk.KEY_p: ("preview", True),
}

# The next larger or smaller zoom, or the real size
ZOOM_KEYS = {
    Gdk.KEY_plus: "in",
    Gdk.KEY_equal: "in",
    Gdk.KEY_KP_Add: "in",
    Gdk.KEY_minus: "out",
    Gdk.KEY_KP_Subtract: "out",
    Gdk.KEY_0: "reset",
    Gdk.KEY_KP_0: "reset",
}


def name_icon_buttons(widget):
    """Screen readers read the tooltip of the buttons without text, except for the key in it"""
    if isinstance(widget, (Gtk.Button, Gtk.MenuButton)) and widget.props.icon_name and widget.props.tooltip_text:
        name = re.sub(r" \([^)]*\)$", "", widget.props.tooltip_text)
        widget.update_property([Gtk.AccessibleProperty.LABEL], [name])

    child = widget.get_first_child()
    while child:
        name_icon_buttons(child)
        child = child.get_next_sibling()


@Gtk.Template(resource_path="/io/github/nityam_vasu/Aakaar/app/aakaar_workbench.ui")
class AakaarWorkbench(Gtk.Box):
    """
    Side panel, canvas and inspector around the widgets of AakaarWindow, which keeps doing
    all the work. Not used when AAKAAR_UI_SHELL is "classic".
    """

    __gtype_name__ = "AakaarWorkbench"

    # "elements", "layers" or "files"
    panel = GObject.Property(type=str, default="elements")
    # "design", "links" or "code"
    mode = GObject.Property(type=str, default="design")
    # Only the user interface being designed, nothing around it
    preview = GObject.Property(type=bool, default=False)
    # How the canvas is drawn: "auto", "light", "dark" or "both", one next to the other
    color_scheme = GObject.Property(type=str, default="auto")
    # Of the canvas, the preview always has the real size
    zoom = GObject.Property(type=float, default=1.0)
    # The first steps were closed, there is no need to see them again
    completed_steps = GObject.Property(type=bool, default=False)
    # Lines on the canvas with the space around what is selected
    show_distances = GObject.Property(type=bool, default=True)

    rail = Gtk.Template.Child()
    rail_separator = Gtk.Template.Child()
    elements_button = Gtk.Template.Child()
    layers_button = Gtk.Template.Child()
    files_button = Gtk.Template.Child()
    side_stack = Gtk.Template.Child()
    elements = Gtk.Template.Child()
    layers = Gtk.Template.Child()
    files = Gtk.Template.Child()
    mode_stack = Gtk.Template.Child()
    canvas = Gtk.Template.Child()
    links_view = Gtk.Template.Child()
    code_editor = Gtk.Template.Child()
    exit_preview_button = Gtk.Template.Child()
    live_revealer = Gtk.Template.Child()
    live_label = Gtk.Template.Child()
    toasts = Gtk.Template.Child()
    inspector = Gtk.Template.Child()
    inspector_title = Gtk.Template.Child()
    steps = Gtk.Template.Child()
    steps_label = Gtk.Template.Child()
    steps_buttons = Gtk.Template.Child()

    def __init__(self, **kwargs):
        self.__project = None
        self.__handlers = []
        self.__status_handlers = []
        self.__undo_toast = None
        self.__live_timeout = None
        self.__action_toast = None
        # Another canvas with the same project, to see it light and dark at the same time
        self.dark_view = None
        self.screen_button = AakaarScreenButton()
        self.__zoom_before = None
        self.palette = None

        super().__init__(**kwargs)

        flags = GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE
        self.bind_property("panel", self.side_stack, "visible-child-name", flags)

        self.__buttons = {"elements": self.elements_button, "layers": self.layers_button, "files": self.files_button}
        for name, button in self.__buttons.items():
            button.connect("toggled", self.__on_panel_button_toggled, name)

        self.connect("notify::panel", lambda o, p: self.__buttons[self.panel].set_active(True))
        self.connect("notify::mode", self.__on_mode_notify)
        self.connect("notify::preview", self.__on_preview_notify)
        for prop in ["mode", "preview", "completed-steps"]:
            self.connect(f"notify::{prop}", lambda o, p: self.__update_steps())

        self.files.set_header_func(self.__files_header_func)

    def adopt(self, window):
        """Take the widgets of the classic layout"""
        self.window = window
        self.elements.connect("element-selected", self.__on_element_selected)
        self.elements.connect("part-selected", self.__on_part_selected)
        window.list_view.plain_names = True

        tree = window.list_view.get_ancestor(Gtk.ScrolledWindow)
        tree.get_parent().remove(tree)
        tree.set_vexpand(True)
        self.layers_search = Gtk.SearchEntry(
            placeholder_text=_("Search the layers"), margin_top=6, margin_start=6, margin_end=6, margin_bottom=3
        )
        self.layers_search.connect("search-changed", lambda entry: window.list_view.set_property("search", entry.get_text()))
        self.layers_search.connect("stop-search", lambda entry: entry.set_text(""))
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(self.layers_search)
        box.append(tree)
        self.layers.set_child(box)

        inner = window.workspace_stack.get_parent()
        outer = window.editor_stack.get_parent()
        inner.set_end_child(None)
        outer.set_end_child(None)
        self.canvases = Gtk.Box(homogeneous=True, spacing=1)
        self.canvases.append(window.workspace_stack)
        self.canvas.set_child(self.canvases)
        self.__add_canvas_widgets(window)
        self.inspector.append(window.editor_stack)

        window.stack.remove(window.stack.get_child_by_name("workspace"))
        window.stack.add_named(self, "workspace")

        # The elements panel does this
        window.type_chooser.set_visible(False)

        window.editor_stack.remove(window.editor_stack.get_child_by_name("empty"))
        window.editor_stack.add_named(
            Adw.StatusPage(
                title=_("Nothing selected"),
                description=_("Click an element to edit it here, or add one from the left"),
                css_classes=["compact"],
                vexpand=True,
            ),
            "empty",
        )
        self.__group_editors(window.object_editor)
        self.__arrange_screen_editor(window.ui_editor)
        self.__arrange_styles_editor(window.css_editor)
        self.__add_bundle_editor(window)
        self.__add_start_page(window)
        for prop in ["completed-steps", "show-distances"]:
            window.settings.bind(prop, self, prop, Gio.SettingsBindFlags.DEFAULT)
        for prop in ["show-cards", "recent-elements"]:
            window.settings.bind(prop, self.elements, prop, Gio.SettingsBindFlags.DEFAULT)
        self.__add_header_widgets(window)
        self.__connect_view(window.view)
        self.links_view.view = window.view
        self.links_view.connect("message", lambda view, text: self.show_toast(text))
        self.links_view.connect("link-added", self.__on_link_added)
        self.links_view.connect("link-removed", lambda view, text, index: self.show_toast(text, index))

        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self.__on_key_pressed)
        window.add_controller(keys)

        # The preview widget takes every key, so Escape has to be caught before it
        escape = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        escape.connect("key-pressed", self.__on_capture_key_pressed)
        window.add_controller(escape)

        # The same goes for the canvas
        search = Gtk.ShortcutController(scope=Gtk.ShortcutScope.MANAGED, propagation_phase=Gtk.PropagationPhase.CAPTURE)
        search.add_shortcut(
            Gtk.Shortcut(
                trigger=Gtk.ShortcutTrigger.parse_string("<Primary>k"),
                action=Gtk.CallbackAction.new(self.__on_search),
            )
        )
        window.add_controller(search)

        for widget in (window.headerbar, self):
            name_icon_buttons(widget)

    def __group_editors(self, editor):
        """Five pages into three: Design, Actions and Advanced"""
        stack = editor.stack

        def move(page, target_page, widget, title):
            source = page.props.child
            stack.remove(source)
            if widget is not source:
                source.set_child(None)

            target = target_page.props.child
            child = target.get_child()
            if isinstance(child, Gtk.Viewport):
                child = child.get_child()

            target.set_child(None)
            # Make room for the widest field instead of cutting it off
            target.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            box.append(child)
            label = Gtk.Label(label=title, xalign=0, css_classes=["heading"], margin_start=6, margin_top=12)
            box.append(label)
            box.append(widget)
            target.set_child(box)

            # The editor hides the page of what does not apply to the selection
            for item in (label, widget):
                page.bind_property("visible", item, "visible", GObject.BindingFlags.SYNC_CREATE)

        editor.fragment_editor.set_size_request(-1, 240)
        design_page = stack.get_page(stack.get_child_by_name("properties"))
        move(editor.layout_page, design_page, editor.layout_editor, _("In its container"))
        self.__add_design_editor(editor, design_page.props.child)
        move(editor.fragment_page, editor.accessible_page, editor.fragment_editor, _("Extra code"))

        self.__add_actions_editor(editor)
        self.__add_advanced_rows(editor, editor.accessible_page.props.child)

        design_page.props.title = _("Design")
        editor.signals_page.props.title = _("Actions")
        editor.accessible_page.props.title = _("Advanced")

    def __get_page_box(self, scrolled):
        child = scrolled.get_child()
        return child.get_child() if isinstance(child, Gtk.Viewport) else child

    def __add_design_editor(self, editor, scrolled):
        """The common properties first, the complete list on request"""
        everything = self.__get_page_box(scrolled)
        scrolled.set_child(None)

        self.design_editor = AakaarDesignEditor(margin_start=6, margin_end=6)
        editor.bind_property("object", self.design_editor, "object", GObject.BindingFlags.SYNC_CREATE)
        self.more_properties = Gtk.Expander(label=_("More properties"), child=everything, margin_top=12, margin_start=6)
        # What is searched for is shown wherever it is
        self.design_editor.connect("notify::filtering", lambda o, p: self.__update_more_properties())
        # There is nothing above it for menus, models and the like
        editor.connect("notify::object", self.__on_editor_object_notify)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(self.design_editor)
        box.append(self.more_properties)
        scrolled.set_child(box)

    def __add_actions_editor(self, editor):
        """The usual actions first, the table with every signal and its options on request"""
        table = editor.signal_editor.get_first_child()
        editor.signal_editor.remove(table)
        table.set_size_request(-1, 320)

        self.actions_editor = AakaarActionsEditor(margin_start=6, margin_end=6)
        editor.bind_property("object", self.actions_editor, "object", GObject.BindingFlags.SYNC_CREATE)
        self.all_signals = Gtk.Expander(label=_("All events and options"), child=table, margin_top=12, margin_start=6)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(self.actions_editor)
        self.links_editor = AakaarLinksEditor(margin_start=6, margin_end=6)
        self.links_editor.connect("link-requested", lambda links_editor: self.start_linking())
        self.links_editor.connect("starter-code-requested", lambda links_editor: self.show_starter_code())
        editor.bind_property("object", self.links_editor, "object", GObject.BindingFlags.SYNC_CREATE)
        box.append(self.links_editor)
        self.linked_values = AakaarLinkedValuesEditor(margin_start=6, margin_end=6)
        editor.bind_property("object", self.linked_values, "object", GObject.BindingFlags.SYNC_CREATE)
        box.append(self.linked_values)
        box.append(self.all_signals)
        editor.signal_editor.append(Gtk.ScrolledWindow(child=box, hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True))

    def __on_editor_object_notify(self, editor, pspec):
        # It shows all of its pages for the first element
        self.__update_several(self.__project.get_selection() if self.__project else [])
        if editor.object and self.design_editor.is_empty:
            self.more_properties.set_expanded(True)

    def __update_more_properties(self):
        several = len(self.design_editor.objects) > 1
        self.more_properties.set_visible(not self.design_editor.filtering and not several)

    def __update_several(self, selection):
        """What is only about one element is not there for more of them"""
        objects = [obj for obj in selection if isinstance(obj, AakaarObject)]
        self.design_editor.show_several(objects)
        self.__update_more_properties()
        editor = self.window.object_editor
        editor.switcher.set_visible(len(objects) < 2)
        if len(objects) < 2:
            return False

        # There is only one page left
        editor.stack.set_visible_child_name("properties")
        for page in [editor.signals_page, editor.accessible_page]:
            page.props.visible = False
        self.inspector_title.set_title(_("{n} elements").format(n=len(objects)))
        names = list(dict.fromkeys(get_object_name(obj) for obj in objects))
        self.inspector_title.set_subtitle(", ".join(names))
        return True

    def __add_advanced_rows(self, editor, scrolled):
        box = self.__get_page_box(scrolled)

        self.name_entry = AakaarEntry(hexpand=True)
        name_controls(self.name_entry, _("Name in code"))
        self.__name_binding = None
        name = Gtk.Box(spacing=6, margin_start=6, margin_end=6, margin_bottom=6)
        name.append(Gtk.Label(label=_("Name in code")))
        name.append(self.name_entry)
        box.prepend(name)

        margins = {"margin_start": 6, "margin_end": 6, "margin_bottom": 12}
        self.template_row = AakaarTemplateRow(**margins)
        self.style_tags = AakaarStyleTags(**margins)
        self.code_snippet = AakaarCodeSnippet(**margins)
        self.code_snippet.connect("open-code", self.__on_open_code)
        for widget in (self.template_row, self.style_tags, self.code_snippet):
            editor.bind_property("object", widget, "object", GObject.BindingFlags.SYNC_CREATE)

        box.insert_child_after(self.template_row, name)
        box.insert_child_after(self.style_tags, self.template_row)
        # Long and seldom needed
        box.remove(editor.fragment_editor.get_prev_sibling())
        self.accessibility = self.__fold(box, editor.accessible_editor, _("Screen reader"))
        self.extra_code = self.__fold(box, editor.fragment_editor, _("Extra code"))
        editor.fragment_page.bind_property("visible", self.extra_code, "visible", GObject.BindingFlags.SYNC_CREATE)
        box.append(self.code_snippet)

        remove = Gtk.Button(
            label=_("Remove element"), halign=Gtk.Align.START, margin_top=12, margin_start=6
        )
        # The action is for the Delete key, which belongs to the text entries while they have the focus
        remove.connect("clicked", lambda button: self.window.remove_selection())
        self.remove_button = remove
        remove.add_css_class("destructive-action")
        box.append(remove)

    def __fold(self, box, widget, title):
        """Hide widget until asked for"""
        before = widget.get_prev_sibling()
        box.remove(widget)
        expander = Gtk.Expander(label=title, child=widget, margin_start=6, margin_bottom=12)
        box.insert_child_after(expander, before)
        return expander

    def __take(self, grid, column, row):
        widget = grid.get_child_at(column, row)
        grid.remove(widget)
        return widget

    def __replace_contents(self, editor, widgets):
        """Only what is in widgets is left"""
        while child := editor.get_first_child():
            editor.remove(child)

        box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=18, margin_start=6, margin_end=6, margin_top=6, margin_bottom=12
        )
        for widget in widgets:
            box.append(widget)
        editor.append(Gtk.ScrolledWindow(child=box, hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True))

    def __arrange_screen_editor(self, editor):
        """What every screen needs first, in one page instead of three"""
        grid = editor.property_editor
        controls = [self.__take(grid, 1, row) for row in range(8)]
        filename, screen_format, template, description, copyright, authors, domain, comment = controls
        for widget in (filename, screen_format, template, domain):
            widget.set_halign(Gtk.Align.FILL)

        format_field = create_field(
            _("Format"), screen_format, _("Your application loads a .ui file, Blueprint has to be compiled")
        )
        screen_format.bind_property("visible", format_field, "visible", GObject.BindingFlags.SYNC_CREATE)

        for widget in (editor.requires_editor, editor.fragment_editor):
            widget.get_parent().remove(widget)
        editor.requires_editor.set_column_spacing(12)
        editor.fragment_editor.set_size_request(-1, 240)

        self.about_screen = create_section(
            _("About this file"),
            create_field(_("Description"), description),
            create_field(_("Authors"), authors),
            create_field(_("Copyright"), copyright),
            create_field(_("Comment"), comment),
            create_field(_("Translation domain"), domain, _("Only if its texts are translated apart from your application")),
        )
        self.libraries = create_section(
            _("Library versions"),
            create_hint(_("The oldest version your screen has to work with. Leave it empty to use what the elements need.")),
            editor.requires_editor,
        )
        look = Gtk.Button(
            label=_("Look of the app"), tooltip_text=_("Colors, font and round corners of every screen"), halign=Gtk.Align.START
        )
        look.connect("clicked", lambda button: self.open_app_style())
        check = Gtk.Button(
            label=_("Check this screen"), tooltip_text=_("Names for screen readers, contrast and size of buttons"),
            halign=Gtk.Align.START
        )
        check.connect("clicked", lambda button: self.check_screen())
        self.__replace_contents(
            editor,
            [
                create_field(_("File name"), filename),
                look,
                check,
                format_field,
                create_field(_("Reusable part"), template, _("Other screens can use this element by its name in code")),
                self.about_screen,
                self.libraries,
                create_section(_("Extra code"), editor.fragment_editor),
                self.__create_remove_file_button(_("Remove screen")),
            ],
        )

    def __arrange_styles_editor(self, editor):
        status, grid = editor.get_first_child(), editor.get_last_child()
        filename, priority, is_global, provider_for = [self.__take(grid, 1, row) for row in range(4)]
        source = self.__take(grid, 0, 4)
        source.set_size_request(-1, 240)
        provider_for.set_halign(Gtk.Align.FILL)

        screens = create_field(_("Used in"), provider_for)
        is_global.bind_property(
            "active", screens, "visible", GObject.BindingFlags.SYNC_CREATE | GObject.BindingFlags.INVERT_BOOLEAN
        )
        code = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        code.append(create_field(_("Styles"), source, _("The screen changes while you type")))
        editor.view.update_property([Gtk.AccessibleProperty.LABEL], [_("Styles")])
        full = Gtk.Button(label=_("Open full code"), halign=Gtk.Align.START)
        full.connect("clicked", lambda button: self.set_property("mode", "code"))
        self.color_picker = AakaarColorPicker(editor.view, self.__change_color)
        buttons = Gtk.Box(spacing=6)
        buttons.append(self.color_picker.button)
        buttons.append(full)
        code.append(buttons)

        self.app_style_editor = AakaarAppStyleEditor()
        editor.bind_property("object", self.app_style_editor, "css", GObject.BindingFlags.SYNC_CREATE)
        look = create_section(_("Look of the app"), self.app_style_editor, expanded=True)
        # The others are for some of the screens only
        is_global.bind_property("active", look, "visible", GObject.BindingFlags.SYNC_CREATE)

        self.__replace_contents(
            editor,
            [
                status,
                look,
                code,
                create_field(_("File name"), filename),
                create_switch_row(_("Use in every screen"), is_global),
                screens,
                create_section(
                    _("Priority"),
                    create_field(_("When two styles disagree"), priority, _("The one with the higher number wins")),
                ),
                create_hint(_("Your application has to load this file when it starts.")),
                self.__create_remove_file_button(_("Remove styles")),
            ],
        )

    def __change_color(self, start, end, text):
        """In the styles at once, taking out the old color would be a step of its own"""
        css = self.window.css_editor.object
        with history_group(css.project, _("Change a color")):
            css.css = replace_color(css.css or "", start, end, text)

    def open_app_style(self):
        """The colors, font and corners of everything. They are written in styles, there have to be some"""
        if css := get_style_file(self.__project):
            self.__project.set_selection([css])
        else:
            self.window.add_styles()

    def __add_bundle_editor(self, window):
        """Everything in the bundle at once, instead of a page for each part"""
        self.bundle_editor = AakaarBundleEditor()
        window.gresource_editor.bind_property("object", self.bundle_editor, "object", GObject.BindingFlags.SYNC_CREATE)

        editor = window.gresource_editor
        self.__replace_contents(editor, [self.bundle_editor, self.__create_remove_file_button(_("Remove bundle"))])

    def __connect_view(self, view):
        self.bind_property("preview", view, "preview", GObject.BindingFlags.SYNC_CREATE)
        self.bind_property("preview", view, "run-links", GObject.BindingFlags.SYNC_CREATE)
        view.connect("exit-preview", lambda view: self.set_property("preview", False))
        view.connect("window-minimized", self.__on_window_minimized)
        view.connect("element-dropped", self.__on_element_dropped)
        view.connect("elements-moved", self.__on_elements_moved)
        view.connect("element-resized", self.__on_element_resized)
        view.connect("element-activated", self.__on_element_activated)
        self.bind_property("show-distances", view, "show-distances", GObject.BindingFlags.SYNC_CREATE)
        for prop in ["large-text", "long-texts", "right-to-left"]:
            self.screen_button.bind_property(prop, view, prop, GObject.BindingFlags.SYNC_CREATE)
        self.screen_button.bind_property(
            "screen", view, "screen-size", GObject.BindingFlags.SYNC_CREATE, lambda binding, name: SCREENS[name]
        )
        view.connect("screen-measured", self.__on_screen_measured)

    def __add_canvas_widgets(self, window):
        overlay = self.canvas.get_parent()

        self.scheme_group = Adw.ToggleGroup(
            # Windows start at the top, with their buttons there
            halign=Gtk.Align.END, valign=Gtk.Align.END, margin_bottom=12, margin_end=12, css_classes=["osd", "canvas-scheme"]
        )
        self.scheme_group.update_property([Gtk.AccessibleProperty.LABEL], [_("Colors of the canvas")])
        for name, label, tooltip in [
            ("auto", _("Auto"), _("Colors of the system")),
            ("light", _("Light"), _("Light colors")),
            ("dark", _("Dark"), _("Dark colors")),
            ("both", _("Both"), _("Light and dark next to each other")),
        ]:
            self.scheme_group.add(Adw.Toggle(name=name, label=label, tooltip=tooltip))
        self.bind_property(
            "color-scheme", self.scheme_group, "active-name",
            GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE
        )
        self.connect("notify::color-scheme", self.__on_color_scheme_notify)
        overlay.add_overlay(self.scheme_group)
        self.__add_zoom_widgets(overlay)

        # Windows minimized in the preview
        self.dock = Gtk.Box(
            spacing=6, halign=Gtk.Align.CENTER, valign=Gtk.Align.END, margin_bottom=88, visible=False,
            css_classes=["osd", "toolbar"]
        )
        self.dock.update_property([Gtk.AccessibleProperty.LABEL], [_("Minimized windows")])
        self.exit_preview_button.get_parent().add_overlay(self.dock)

        # Dropping something needs a window, the canvas takes care of it as soon as there is one
        target = Gtk.DropTarget.new(GObject.TYPE_STRING, Gdk.DragAction.COPY)
        target.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        target.connect("accept", lambda target, drop: self.__is_canvas_empty())
        target.connect("drop", lambda target, value, x, y: self.__drop_on_nothing(value))
        self.canvas.add_controller(target)

    def __add_zoom_widgets(self, overlay):
        self.zoom_group = Gtk.Box(
            halign=Gtk.Align.START, valign=Gtk.Align.END, margin_bottom=12, margin_start=12, css_classes=["osd", "canvas-zoom"]
        )
        self.zoom_out_button = Gtk.Button(icon_name="zoom-out-symbolic", tooltip_text=_("Smaller (-)"), css_classes=["flat"])
        self.zoom_reset_button = Gtk.Button(tooltip_text=_("Real size (0)"), css_classes=["flat", "numeric"])
        self.zoom_in_button = Gtk.Button(icon_name="zoom-in-symbolic", tooltip_text=_("Larger (+)"), css_classes=["flat"])
        for button, step in [
            (self.zoom_out_button, "out"), (self.zoom_reset_button, "reset"), (self.zoom_in_button, "in")
        ]:
            button.connect("clicked", lambda button, step: self.change_zoom(step), step)
            self.zoom_group.append(button)
        self.distances_button = Gtk.ToggleButton(
            icon_name="aakaar-distances-symbolic", css_classes=["flat"],
            tooltip_text=_("Show the space around what is selected"),
        )
        self.bind_property(
            "show-distances", self.distances_button, "active",
            GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE
        )
        self.zoom_group.append(self.distances_button)
        self.screen_button.connect("notify::screen", self.__on_screen_notify)
        self.zoom_group.append(self.screen_button)
        overlay.add_overlay(self.zoom_group)
        # Why it is not as narrow as the screen
        self.screen_note = Gtk.Label(
            halign=Gtk.Align.START, valign=Gtk.Align.END, margin_bottom=60, margin_start=12, visible=False, wrap=True,
            max_width_chars=50, xalign=0, css_classes=["osd", "canvas-note"]
        )
        overlay.add_overlay(self.screen_note)

        # The canvas would take it as scrolling
        scroll = Gtk.EventControllerScroll(
            flags=Gtk.EventControllerScrollFlags.VERTICAL | Gtk.EventControllerScrollFlags.DISCRETE,
            propagation_phase=Gtk.PropagationPhase.CAPTURE,
        )
        scroll.connect("scroll", self.__on_canvas_scroll)
        self.canvas.add_controller(scroll)
        for prop in ["zoom", "preview", "mode"]:
            self.connect(f"notify::{prop}", lambda o, p: self.__update_zoom())
        self.__update_zoom()

    def __on_canvas_scroll(self, controller, dx, dy):
        if self.preview or not dy or not controller.get_current_event_state() & Gdk.ModifierType.CONTROL_MASK:
            return Gdk.EVENT_PROPAGATE
        self.change_zoom("in" if dy < 0 else "out")
        return Gdk.EVENT_STOP

    def __on_screen_notify(self, button, pspec):
        """All of the screen is visible, and after it the canvas is as it was before"""
        self.screen_note.set_visible(False)
        if button.screen == OWN:
            self.zoom, self.__zoom_before = self.__zoom_before or self.zoom, None
            return

        self.__zoom_before = self.__zoom_before or self.zoom
        width, height = map(int, SCREENS[button.screen].split("x"))
        room = self.canvas.get_width() / (2 if self.color_scheme == "both" else 1)
        # The window has some space around it
        largest = min((room - 72) / width, (self.canvas.get_height() - 120) / height, 1)
        self.zoom = max([level for level in ZOOM_LEVELS if level <= largest], default=ZOOM_LEVELS[0])

    def __on_screen_measured(self, view, ui_id, windows):
        name = self.screen_button.screen
        if name == OWN:
            return
        width = int(SCREENS[name].split("x")[0])
        needed = max([window["width"] for window in windows], default=0)
        self.screen_note.set_visible(needed > width)
        self.screen_note.set_label(
            _("It needs {needed} pixels, but the window has {width} on this screen. Let long texts wrap, or choose what is "
              "different on small screens on the right.").format(needed=round(needed), width=width)
        )

    def check_screen(self):
        """What makes the screen hard to use for some people"""
        if ui := self.__get_screen():
            self.checks_dialog = AakaarChecksDialog(ui)
            self.checks_dialog.present(self.window)

    def __get_screen(self):
        """The one on the canvas"""
        selection = self.__project.get_selection() if self.__project else []
        item = selection[0] if selection else None
        if isinstance(item, AakaarObject):
            return item.ui
        ui_list = self.__project.get_ui_list() if self.__project else []
        return item if isinstance(item, AakaarUI) else ui_list[0] if ui_list else None

    def change_zoom(self, step):
        self.zoom = 1.0 if step == "reset" else get_next_zoom(self.zoom, step == "in")

    def __update_zoom(self):
        # The preview is what users see
        zoom = 1.0 if self.preview else self.zoom
        for view in filter(None, [self.window.view, self.dark_view]):
            view.zoom = zoom

        self.zoom_group.set_visible(not self.preview and self.mode == "design")
        self.zoom_reset_button.set_label(_("{percent} %").format(percent=round(self.zoom * 100)))
        self.zoom_out_button.set_sensitive(self.zoom > ZOOM_LEVELS[0])
        self.zoom_in_button.set_sensitive(self.zoom < ZOOM_LEVELS[-1])

    def __create_remove_file_button(self, title):
        button = Gtk.Button(label=title, halign=Gtk.Align.START, css_classes=["destructive-action"])
        button.connect("clicked", self.__on_remove_file_clicked)
        return button

    def __on_remove_file_clicked(self, button):
        # A part of a bundle can be selected too
        self.__project.set_selection([self.__get_current_file()])
        self.window.remove_selection()

    def __add_start_page(self, window):
        page = self.start_page = AakaarStartPage()
        page.adopt(window.logo, window.version_label)
        # It has the notifications over it
        window.stack.get_child_by_name("aakaar").set_child(page)

        page.connect("starter-selected", lambda page, starter: window.new_project(starter))
        page.connect("demo-selected", lambda page: window.open_demo())
        page.connect("import-selected", lambda page: window.import_screen())
        page.connect("convert-selected", lambda page: window.convert_project())
        page.connect("lost-work-selected", lambda page, work: window.recover_project(work))
        page.connect("lost-work-removed", lambda page, work: window.remove_lost_work(work))
        page.connect("project-selected", lambda page, path: window.actions["open_recent"].activate(GLib.Variant("s", path)))

    def __add_header_widgets(self, window):
        modes = Adw.ToggleGroup()
        modes.add(Adw.Toggle(name="design", label=_("Design")))
        modes.add(Adw.Toggle(name="links", label=_("Links"), tooltip=_("Show what opens or shows what (L)")))
        modes.add(Adw.Toggle(name="code", label=_("Code"), tooltip=_("Show the code (C)")))
        self.bind_property(
            "mode", modes, "active-name", GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE
        )
        preview = Gtk.Button(icon_name="media-playback-start-symbolic", tooltip_text=_("Preview (P)"))
        preview.connect("clicked", lambda b: self.set_property("preview", True))
        save = Gtk.Button(icon_name="document-save-symbolic", tooltip_text=_("Save"), action_name="win.save")

        window.history_button.set_visible(True)
        window.headerbar.pack_start(window.history_button)
        window.headerbar.pack_start(modes)
        window.headerbar.pack_end(save)
        window.headerbar.pack_end(preview)
        search = Gtk.Button(icon_name="edit-find-symbolic", tooltip_text=_("Search (Ctrl+K)"))
        search.connect("clicked", lambda b: self.open_palette())
        window.headerbar.pack_end(search)

        self.agent_panel = AakaarAgentPanel()
        self.agent_panel.connect("suggestions-ready", self.__on_suggestions_ready)
        revealer = self.agent_revealer = Gtk.Revealer(
            # Long texts would make it as wide as the canvas
            child=Adw.Clamp(child=self.agent_panel, maximum_size=330, tightening_threshold=330),
            transition_type=Gtk.RevealerTransitionType.SLIDE_LEFT
        )
        self.append(revealer)
        agent = self.agent_button = Gtk.ToggleButton(label=_("Agent"), tooltip_text=_("Ask an agent for changes"))
        agent.bind_property("active", revealer, "reveal-child", GObject.BindingFlags.SYNC_CREATE)
        # Without it the closed panel would still be reached with the keyboard
        agent.bind_property("active", self.agent_panel, "visible", GObject.BindingFlags.SYNC_CREATE)
        agent.connect("notify::active", lambda b, p: self.__show_right_panel(self.preview))
        window.headerbar.pack_end(agent)
        for name in ["notify::mode", "notify::panel"]:
            self.connect(name, lambda *args: self.__show_right_panel(self.preview))

        # Meaningless without a project
        for widget in (modes, search, preview, save, agent):
            window.bind_property(
                "project", widget, "visible", GObject.BindingFlags.SYNC_CREATE, lambda b, project: project is not None
            )

        # The files panel and the menu have these. The introduction explains the classic layout
        window.add_button.set_visible(False)
        window.settings_button.set_visible(False)

    @GObject.Property(type=GObject.Object)
    def project(self):
        return self.__project

    @project.setter
    def _set_project(self, project):
        for handler in self.__handlers:
            self.__project.disconnect(handler)

        # Everything in it is about the project
        if self.palette:
            self.palette.force_close()

        # Whoever closes the project already asked what to do with it
        self.code_editor.show_item(None)
        self.__project = project
        self.__handlers = []
        self.bundle_editor.object = None
        self.elements.project = project
        self.agent_panel.project = project
        self.links_view.project = project
        self.__update_dark_view()
        self.preview = False
        self.mode = "design"

        if project:
            for signal in ["ui-added", "ui-removed", "css-added", "css-removed", "gresource-added", "gresource-removed"]:
                self.__handlers.append(project.connect(signal, lambda *args: self.__update_files()))
            for signal in ["ui-changed", "css-changed", "gresource-changed"]:
                self.__handlers.append(project.connect(signal, self.__on_file_changed))
            self.__handlers.append(project.connect("changed", self.__on_project_changed))
            self.__handlers.append(project.connect("selection-changed", self.__on_selection_changed))

        self.__update_files()
        self.__update_selection()

    # Files

    def __get_files(self):
        if self.__project is None:
            return []

        rows = self.__project.db.execute("SELECT gresource_id FROM gresource WHERE resource_type='gresources';").fetchall()
        bundles = [self.__project.get_gresource_by_id(row[0]) for row in rows]
        # Something being removed is still in the database but not in the project, or the other way around
        return [*self.__project.get_ui_list(), *self.__project.get_css_providers(), *filter(None, bundles)]

    def __update_files(self):
        for item, handler in self.__status_handlers:
            item.disconnect(handler)
        self.__status_handlers = []
        self.files.remove_all()

        for item in self.__get_files():
            box = Gtk.Box(spacing=6)
            box.append(Gtk.Label(label=get_file_name(item), xalign=0, ellipsize="middle", hexpand=True))
            row = Gtk.ListBoxRow(child=box)
            row.item = item
            row.warning = Gtk.Image(icon_name="dialog-warning-symbolic", css_classes=["warning"])
            box.append(row.warning)
            self.files.append(row)

            self.__update_file_status(row)
            handler = item.connect("notify::file-status", lambda item, pspec, row=row: self.__update_file_status(row))
            self.__status_handlers.append((item, handler))

        self.__select_file()

    def __update_file_status(self, row):
        """Tell what happened to the file, the bar over the canvas offers what to do about it"""
        item = row.item
        text = {
            FileStatus.DELETED: _("The file was deleted"),
            FileStatus.CHANGED: _("Another application changed the file"),
            FileStatus.NOT_FOUND: _("The file is missing"),
            FileStatus.RENAMED: _("The file has another name"),
        }.get(item.file_status, None)
        filename = item.gresources_filename if isinstance(item, AakaarGResource) else item.filename

        row.warning.set_visible(text is not None)
        row.set_tooltip_text(text or filename or _("Give it a file name to use it in your application"))
        row.update_property([Gtk.AccessibleProperty.DESCRIPTION], [text or ""])

    def __on_file_changed(self, project, item, field):
        if field in ["filename", "gresources_filename", "template_id"]:
            self.__update_files()

    def __files_header_func(self, row, before):
        titles = {AakaarUI: _("Screens"), AakaarCSS: _("Styles"), AakaarGResource: _("Resource bundles")}
        kind = type(row.item)

        if before is None or type(before.item) is not kind:
            row.set_header(Gtk.Label(label=titles[kind], xalign=0, css_classes=["heading"], margin_top=6, margin_bottom=3))
        else:
            row.set_header(None)

    @Gtk.Template.Callback("on_files_row_activated")
    def __on_files_row_activated(self, listbox, row):
        self.__project.set_selection([row.item])

    def __get_current_file(self):
        selection = self.__project.get_selection() if self.__project else []
        item = selection[0] if selection else None

        if isinstance(item, AakaarObject):
            return item.ui
        elif isinstance(item, AakaarGResource):
            return item.gresources_bundle
        elif isinstance(item, (AakaarUI, AakaarCSS)):
            return item

        return None

    def __select_file(self):
        current = self.__get_current_file()
        row = self.files.get_first_child()

        while row and (not isinstance(row, Gtk.ListBoxRow) or row.item is not current):
            row = row.get_next_sibling()

        self.files.select_row(row)

    # Elements

    def __on_element_selected(self, panel, info, element):
        name = element.name if element else get_type_name(info.type_id)

        if add_element(self.__project, info, element.properties if element else None, name):
            self.window._show_message(None)
            if element:
                self.elements.mark_used(element)
        else:
            # Let them choose the place, if there is one
            self.window.choose_place(info)

    def __on_part_selected(self, panel, part, target=None, place=None):
        if add_part(self.__project, part.item, part.name, target, place):
            self.window._show_message(None)
        else:
            self.show_toast(part.get_problem(self.__project) or _("{name} can not be added here").format(name=part.name))

    def __find_part(self, key):
        if not key.startswith(AakaarPart.PREFIX):
            return None
        return next((part for part in get_parts(self.__project.target_tk) if part.key == key), None)

    def __is_canvas_empty(self):
        selection = self.__project.get_selection() if self.__project else []
        ui = getattr(selection[0], "ui", selection[0]) if selection else None
        return isinstance(ui, AakaarUI) and ui.get_n_items() == 0

    def __find_element(self, key):
        element = next((element for element in get_elements() if element.key == key), None)
        type_id = element.get_type_id(self.__project) if element else None
        return element, self.__project.type_info[type_id] if type_id else None

    def __drop_on_nothing(self, value):
        if part := self.__find_part(value.removeprefix(DRAG_PREFIX)):
            self.__on_part_selected(None, part)
            return True
        element, info = self.__find_element(value.removeprefix(DRAG_PREFIX))
        if info is None:
            return False
        self.__on_element_selected(None, info, element)
        return True

    def __on_element_dropped(self, view, key, ui_id, object_id, place):
        element, info = self.__find_element(key)
        target = self.__project.get_object_by_id(ui_id, object_id)
        if target and (part := self.__find_part(key)):
            self.__on_part_selected(None, part, target, place)
            return
        if info is None or target is None:
            return

        if drop_element(self.__project, info, element.properties, element.name, target, place) is None:
            message = get_add_problem(self.__project, info)
            self.show_toast(message or _("{name} can not be added here").format(name=element.name))
        else:
            self.elements.mark_used(element)

    def __on_elements_moved(self, view, ui_id, objects, target_id, side, place):
        objects = [self.__project.get_object_by_id(ui_id, object_id) for object_id in objects]
        target = self.__project.get_object_by_id(ui_id, target_id)
        if target is None or not all(objects):
            return
        if not move_elements(self.__project, objects, target, side, place):
            name = get_object_name(objects[0]) if len(objects) == 1 else _("{n} elements").format(n=len(objects))
            self.show_toast(_("{name} can not go there").format(name=name))

    def __on_element_resized(self, view, ui_id, object_id, size):
        if obj := self.__project.get_object_by_id(ui_id, object_id):
            resize_element(obj, size)

    def __on_element_activated(self, view, ui_id, object_id, area):
        """Double click: change the text there, or what else is in it on the right"""
        obj = self.__project.get_object_by_id(ui_id, object_id)
        if obj is None:
            return
        if prop := get_text_property(obj):
            self.text_popover = edit_text(prop, view.compositor_box, area)
        elif self.design_editor.object is obj and self.design_editor.fill_editor:
            self.design_editor.fill_editor.child_focus(Gtk.DirectionType.TAB_FORWARD)

    # Selection

    def __on_selection_changed(self, project):
        self.__update_selection()

    def __update_selection(self):
        selection = self.__project.get_selection() if self.__project else []
        item = selection[0] if selection else None

        self.inspector_title.set_visible(item is not None)
        self.inspector_title.set_tooltip_text(None)
        if current := self.__get_current_file():
            kinds = {AakaarUI: _("Screen"), AakaarCSS: _("Styles"), AakaarGResource: _("Resource bundle")}
            self.inspector_title.set_title(kinds[type(current)])
            self.inspector_title.set_subtitle(get_file_name(current))
        if isinstance(item, AakaarObject):
            self.inspector_title.set_title(get_object_name(item) if has_plain_name(item) else item.type_id)
            self.inspector_title.set_subtitle(item.name or "")
            self.inspector_title.set_tooltip_text(item.type_id)
        self.__update_several(selection)

        if self.__name_binding:
            self.__name_binding.unbind()
            self.__name_binding = None

        if isinstance(item, AakaarObject):
            self.__name_binding = item.bind_property(
                "name", self.name_entry, "aakaar-value", GObject.BindingFlags.SYNC_CREATE | GObject.BindingFlags.BIDIRECTIONAL
            )

        self.__select_file()
        self.__update_steps()
        self.__update_code()

    # First steps

    def __update_steps(self):
        """What to do next, over the canvas"""
        current = self.__get_current_file()
        empty = isinstance(current, AakaarUI) and current.n_items == 0
        steps = not self.completed_steps

        self.steps.set_visible(
            self.mode == "design" and not self.preview and isinstance(current, AakaarUI) and (empty or steps)
        )
        self.steps_buttons.set_visible(steps)
        self.steps_label.set_label(
            _("This screen is empty. Click an element on the left to add it.")
            if empty
            else _("Select anything to change its text and look on the right.")
        )

    @Gtk.Template.Callback("on_add_step_clicked")
    def __on_add_step_clicked(self, button):
        self.panel = "elements"
        self.elements.searchentry.grab_focus()

    @Gtk.Template.Callback("on_edit_step_clicked")
    def __on_edit_step_clicked(self, button):
        """Show what there is to edit with the first thing in the window"""
        current = self.__get_current_file()
        if not isinstance(self.__project.get_selection()[0], AakaarObject) and current.n_items:
            self.__project.set_selection([current.get_item(0)])
        self.window.object_editor.stack.set_visible_child_name("properties")

    @Gtk.Template.Callback("on_preview_step_clicked")
    def __on_preview_step_clicked(self, button):
        self.preview = True

    @Gtk.Template.Callback("on_close_steps_clicked")
    def __on_close_steps_clicked(self, button):
        self.completed_steps = True

    # Code

    def __is_in_project(self, item):
        if isinstance(item, AakaarUI):
            return self.__project.get_object_by_id(item.ui_id) is item
        elif isinstance(item, AakaarCSS):
            return self.__project.get_css_by_id(item.css_id) is item

        return self.__project.get_gresource_by_id(item.gresource_id) is item

    def __on_project_changed(self, project):
        # It would undo something else now
        if self.__undo_toast and project.history_index != self.__undo_toast.index:
            self.__undo_toast.dismiss()

        self.__update_steps()
        self.__update_code()

    def __on_open_code(self, snippet):
        name = snippet.object.name
        self.mode = "code"
        if name:
            self.code_editor.go_to(name)

    def __update_code(self):
        if self.mode != "code" or self.__project is None:
            return

        editor = self.code_editor
        if editor.applying:
            return

        if editor.changed and not self.__is_in_project(editor.item):
            editor.discard()

        current = self.__get_current_file()
        if editor.changed and current is not editor.item:
            # Going to another file, or nowhere
            if current is None or not editor.apply():
                self.__project.set_selection([editor.item])
                return

        editor.show_item(current)

    def __on_mode_notify(self, obj, pspec):
        # Stay if there is an error to fix or discard
        if self.mode != "code" and not self.code_editor.apply():
            self.mode = "code"
            return

        self.mode_stack.set_visible_child_name("code" if self.mode == "code" else "design")
        # The windows have to be on screen to get their picture, so it goes over them
        links = self.mode == "links"
        if links:
            self.window.view.stack.set_visible_child_name("ui_view")
        else:
            self.links_view.stop_linking()
        self.links_view.set_visible(links)
        # Above the line of text of the links
        self.scheme_group.set_margin_bottom(52 if links else 12)
        self.canvas.set_can_focus(not links)
        self.window.view.show_selection = not links

        self.__update_code()

    # Links

    def start_linking(self):
        """Let the user choose what the selection links to"""
        self.mode = "links"
        if self.mode == "links":
            self.links_view.start_linking()

    def show_starter_code(self):
        """For the current screen, or the first one"""
        current = self.__get_current_file()
        ui = current if isinstance(current, AakaarUI) else next(iter(self.__project.get_ui_list()), None)
        if ui is None:
            return None
        dialog = AakaarStarterCodeDialog(get_starter_code(self.__project, ui))
        dialog.present(self.window)
        return dialog

    def __on_link_added(self, view, link):
        # The last step is the only one to undo
        self.show_toast(_("Linked: {title}").format(title=link.title))
        self.window.object_editor.stack.set_visible_child_name("signals")

    def __can_undo_code(self, undo):
        if self.mode != "code":
            return False

        buffer = self.code_editor.view.buffer
        return buffer.props.can_undo if undo else buffer.props.can_redo

    def undo_code(self, undo):
        """Undo or redo what was typed first, False if there is nothing left"""
        if not self.__can_undo_code(undo):
            return False

        buffer = self.code_editor.view.buffer
        buffer.undo() if undo else buffer.redo()
        return True

    can_undo_code = property(lambda self: self.__can_undo_code(True))
    can_redo_code = property(lambda self: self.__can_undo_code(False))

    # Messages

    def __on_suggestions_ready(self, panel, n):
        text = _("An agent made a suggestion") if n == 1 else _("An agent made {n} suggestions").format(n=n)
        self.show_toast(text, action=(_("Show"), panel.show_suggestions))

    def show_live(self, text):
        """What an agent is doing, until it did nothing for a while"""
        self.live_label.set_label(text)
        self.live_revealer.set_reveal_child(True)
        if self.__live_timeout:
            GLib.source_remove(self.__live_timeout)
        self.__live_timeout = GLib.timeout_add_seconds(LIVE_TIME, self.__on_live_timeout)

    def __on_live_timeout(self):
        self.__live_timeout = None
        self.live_revealer.set_reveal_child(False)
        return GLib.SOURCE_REMOVE

    def show_toast(self, title, undo_index=None, action=None):
        """
        Short message, with a button to go back to undo_index in the history if there is one,
        or for action, the text of the button and what it does
        """
        toast = Adw.Toast(title=title, use_markup=False, timeout=3 if undo_index is None and action is None else 6)

        if action:
            # Only the last one is right
            if self.__action_toast:
                self.__action_toast.dismiss()
            label, func = action
            self.__action_toast = toast
            toast.set_button_label(label)
            toast.connect("button-clicked", lambda toast: func())
            toast.connect("dismissed", self.__on_action_toast_dismissed)

        if undo_index is not None:
            project = self.__project
            toast.index = project.history_index
            toast.set_button_label(_("Undo"))
            toast.connect("button-clicked", self.__on_undo_toast_clicked, project, undo_index)
            toast.connect("dismissed", self.__on_undo_toast_dismissed)
            self.__undo_toast = toast

        self.toasts.add_toast(toast)
        return toast

    def __on_action_toast_dismissed(self, toast):
        if self.__action_toast is toast:
            self.__action_toast = None

    def __on_undo_toast_dismissed(self, toast):
        if self.__undo_toast is toast:
            self.__undo_toast = None

    def __on_undo_toast_clicked(self, toast, project, undo_index):
        self.__undo_toast = None
        if project.history_index != toast.index:
            return

        while project is self.__project and project.history_index > undo_index:
            project.undo()

    # Search

    def __get_commands(self):
        window = self.window
        category = _("Commands")
        commands = []

        def add(title, words, callback, shortcut=None, hidden=False):
            commands.append(AakaarCommand(category, title, callback, words, shortcut, hidden))

        def add_action(title, words, name, shortcut=None, hidden=False):
            action = window.actions[name]
            if action.get_enabled():
                add(title, words, lambda: action.activate(None), shortcut, hidden)

        def show(prop, value):
            return lambda: self.set_property(prop, value)

        add(_("Try preview"), _("run test play"), show("preview", True), "P")
        if self.mode != "links":
            add(_("Show the links"), _("arrows connect prototype"), show("mode", "links"), "L")
        if self.mode != "design":
            add(_("Show the design"), _("canvas"), show("mode", "design"), "C" if self.mode == "code" else "L")
        if self.mode != "code":
            add(_("Show the code"), _("xml source css"), show("mode", "code"), "C")
        add_action(_("Undo"), _("back revert"), "undo", "Ctrl+Z")
        add_action(_("Redo"), _("again"), "redo", "Ctrl+Shift+Z")
        add_action(_("Save"), _("export write"), "save", "Ctrl+S")
        if selection := self.__project.get_selection():
            title = _("Remove element") if isinstance(selection[0], AakaarObject) else _("Remove file")
            add(title, _("delete"), window.remove_selection, _("Delete"))
            if isinstance(selection[0], AakaarObject) and get_triggers(selection[0]):
                add(_("Link to another element"), _("connect show hide open page"), self.start_linking)
        add_action(_("Add a screen"), _("new file ui window"), "add_ui")
        add_action(_("Add a screen from a template"), _("new login chat dashboard settings"), "add_from_template", hidden=True)
        add_action(_("Save as template"), _("own part reuse screen again"), "save_template", hidden=True)
        add_action(_("Add a note"), _("comment todo agent what should change"), "add_note", hidden=True)
        add_action(_("Add styles"), _("new file css colors"), "add_css")
        words = _("colors font accent theme style round corners brand")
        add(_("Look of the app"), words, self.open_app_style)

        add(_("Show the elements"), _("panel add widgets"), show("panel", "elements"), "1", True)
        add(_("Show the layers"), _("panel tree"), show("panel", "layers"), "2", True)
        add(_("Show the files"), _("panel screens"), show("panel", "files"), "3", True)
        add_action(_("Add a resource bundle"), _("new file gresource images"), "add_gresource", hidden=True)
        add_action(_("Copy"), "", "copy", "Ctrl+C", True)
        add_action(_("Cut"), "", "cut", "Ctrl+X", True)
        add_action(_("Paste"), "", "paste", "Ctrl+V", True)
        add_action(_("Duplicate"), _("copy again"), "duplicate", "Ctrl+D", True)
        add_action(_("Copy look"), _("style format painter same"), "copy_look", "Ctrl+Alt+C", True)
        add_action(_("Paste look"), _("style format painter same"), "paste_look", "Ctrl+Alt+V", True)
        add_action(_("Move before the one next to it"), _("order up left earlier"), "move_earlier", "Alt+Up", True)
        add_action(_("Move after the one next to it"), _("order down right later"), "move_later", "Alt+Down", True)
        if window.actions["put_in"].get_enabled():
            for title, words, kind in [
                (_("Put in a row"), _("wrap group horizontal"), "row"),
                (_("Put in a column"), _("wrap group vertical"), "column"),
                (_("Put in a card"), _("wrap group frame box"), "card"),
            ]:
                add(title, words, lambda kind=kind: window.activate_action("win.put_in", GLib.Variant("s", kind)), hidden=True)
        if self.__get_screen():
            add(_("Check this screen"), _("accessibility contrast screen reader names mistakes size"), self.check_screen)
        for name, title in get_screen_names().items():
            if name != self.screen_button.screen:
                title = _("Show the window in its own size") if name == OWN else _("Show as on: {screen}").format(screen=title)
                words = _("phone tablet desktop mobile responsive small size")
                add(title, words, lambda name=name: self.screen_button.set_property("screen", name), hidden=True)
        title = _("Hide the space around elements") if self.show_distances else _("Show the space around elements")
        add(title, _("distances lines numbers measure"), show("show-distances", not self.show_distances), hidden=True)
        add_action(_("Import a file"), _("open ui glade blueprint"), "import", "Ctrl+I", True)
        add_action(_("New project"), _("create"), "create_new", "Ctrl+N", True)
        add_action(_("Open a project"), _("load"), "open", "Ctrl+O", True)
        add_action(_("Save as"), _("copy name"), "save_as", "Ctrl+Shift+S", True)
        add_action(_("Export UI"), _("zip code download copy"), "export_ui", hidden=True)
        if self.__project.get_ui_list():
            add(_("Python code for your app"), _("starter main.py functions links"), self.show_starter_code, hidden=True)
        add_action(_("Save as picture"), _("export image png screenshot share"), "export_picture", hidden=True)
        add_action(_("Hide or show on the canvas"), _("layer eye visible"), "toggle_hidden", hidden=True)
        if self.__project.has_hidden():
            add(_("Show everything on the canvas"), _("hidden layers eye"), lambda: self.__project.set_hidden(None, False))
        if self.__project.history_index_max:
            add(_("What you did"), _("history undo steps list"), window.history_button.popup, hidden=True)
        add_action(_("Close project"), "", "close", "Ctrl+W", True)
        add_action(_("Project settings"), _("preferences libraries libadwaita"), "settings", hidden=True)
        add_action(_("Earlier versions"), _("history saved go back restore my"), "my_versions", hidden=True)
        add_action(_("Agent changes"), _("history versions take back revert"), "agent_changes", hidden=True)
        add_action(_("Connect your agent"), _("mcp ai assistant custom api"), "agent_connection", hidden=True)
        add_action(_("Restart the canvas"), _("reload workspace"), "workspace_restart", hidden=True)
        for title, words, step, key in [
            (_("Make the canvas larger"), _("zoom in"), "in", "+"),
            (_("Make the canvas smaller"), _("zoom out"), "out", "-"),
            (_("Show the canvas in its real size"), _("zoom reset 100"), "reset", "0"),
        ]:
            add(title, words, lambda step=step: self.change_zoom(step), key, hidden=True)
        add(_("Inspect the project data"), _("data model database tables"), self.show_data_model, hidden=True)
        shortcuts = _("Keyboard shortcuts")
        add(shortcuts, _("keys help"), lambda: window.activate_action("win.show-help-overlay"), "Ctrl+?", True)
        add(_("Help"), _("manual documentation"), lambda: window.activate_action("app.help"), hidden=True)
        add(_("New to GTK?"), _("guide start learn words"), lambda: window.activate_action("app.guide"), hidden=True)
        add_action(_("Import a folder"), _("open directory ui css"), "import_directory", hidden=True)

        category = _("Add an element")
        for element in get_elements():
            if type_id := element.get_type_id(self.__project):
                info = self.__project.type_info[type_id]
                add(
                    _("Add {name}").format(name=element.name),
                    f"{element.words} {type_id}",
                    lambda info=info, element=element: self.__on_element_selected(None, info, element),
                    hidden=True,
                )

        category = _("Go to")
        for item in self.__get_files():
            add(get_file_name(item), "", lambda item=item: self.__project.set_selection([item]), hidden=True)

        def select(ui_id, object_id):
            if obj := self.__project.get_object_by_id(ui_id, object_id):
                self.__project.set_selection([obj])

        for ui_id, object_id, title, words in get_element_names(self.__project):
            add(title, words, lambda ui_id=ui_id, object_id=object_id: select(ui_id, object_id), hidden=True)

        return commands

    def open_palette(self):
        if self.palette:
            return

        self.palette = AakaarPalette(self.__get_commands())
        self.palette.connect("closed", self.__on_palette_closed)
        self.palette.present(self.window)

    def __on_palette_closed(self, palette):
        self.palette = None

    def show_data_model(self):
        """For the curious, there is a switcher in it to go back"""
        self.mode = "design"
        if self.mode == "design":
            self.window.view.stack.set_visible_child_name("data_model")

    # Panels and modes

    def __on_panel_button_toggled(self, button, name):
        if button.props.active:
            self.panel = name

    def __on_preview_notify(self, obj, pspec):
        preview = self.preview

        if preview:
            self.mode = "design"
            if self.mode != "design":
                self.preview = False
                return

        for widget in [self.rail, self.rail_separator, self.window.headerbar]:
            widget.set_visible(not preview)
        self.__show_right_panel(preview)

        self.exit_preview_button.set_visible(preview)
        self.__clear_dock()
        self.__fade_in(self.canvas)

    # Colors of the canvas

    def __on_color_scheme_notify(self, obj, pspec):
        scheme = self.color_scheme
        self.window.view.color_scheme = "light" if scheme == "both" else scheme
        self.__update_dark_view()
        # The links are drawn on pictures of the canvas
        self.links_view.queue_update()

    def __update_dark_view(self):
        """It is another process, only there while somebody looks at it"""
        both = self.color_scheme == "both"

        if both and self.dark_view is None:
            self.dark_view = AakaarView()
            self.dark_view.color_scheme = "dark"
            self.__connect_view(self.dark_view)
            for name in ["placeholder-selected", "placeholder-activated"]:
                self.dark_view.connect(name, lambda view, *args: self.window.view.emit(args[-1], *args[:-1]), name)
            self.canvases.append(self.dark_view)
            self.dark_view.zoom = self.window.view.zoom

        if self.dark_view:
            self.dark_view.set_visible(both)
            self.dark_view.project = self.__project if both else None

    # Windows minimized in the preview

    def __clear_dock(self):
        while child := self.dock.get_first_child():
            self.dock.remove(child)
        self.dock.set_visible(False)

    def __on_window_minimized(self, view, object_id, title):
        child = self.dock.get_first_child()
        while child:
            following = child.get_next_sibling()
            if child.window == (view, object_id):
                self.dock.remove(child)
            child = following

        # Without a title it is on screen again
        if title and self.preview:
            button = Gtk.Button(label=title, tooltip_text=_("Show the window again"))
            button.window = (view, object_id)
            button.connect("clicked", self.__on_dock_button_clicked)
            self.dock.append(button)
        self.dock.set_visible(self.dock.get_first_child() is not None)

    def __on_dock_button_clicked(self, button):
        view, object_id = button.window
        view.restore_window(object_id)
        self.__on_window_minimized(view, object_id, "")

    def __show_right_panel(self, preview):
        """The agent panel takes the place of the properties, there is no room for both"""
        agent = self.agent_button.props.active
        design = self.mode == "design"
        self.inspector.set_visible(not preview and not agent and design)
        self.side_stack.set_visible(not preview and (design or self.panel != "elements"))
        self.agent_revealer.set_visible(not preview)

    def __fade_in(self, widget):
        """Soften a sudden change. It is skipped when animations are turned off in the system"""
        self.__animation = Adw.TimedAnimation(
            widget=widget,
            value_from=0.3,
            value_to=1,
            duration=200,
            target=Adw.PropertyAnimationTarget.new(widget, "opacity"),
        )
        self.__animation.play()

    @Gtk.Template.Callback("on_exit_preview_button_clicked")
    def __on_exit_preview_button_clicked(self, button):
        self.preview = False

    # Keyboard

    def __on_search(self, widget, args):
        if self.__project is None or self.preview:
            return False

        self.open_palette()
        return True

    def move_focus(self, forward=True):
        """Go to the next part of the window, nothing else gets the keyboard out of the canvas"""
        areas = [self.window.headerbar, self.rail, self.side_stack, self.mode_stack, self.inspector, self.agent_panel]
        focus = self.window.get_focus()
        current = next((i for i, area in enumerate(areas) if focus and focus.is_ancestor(area)), -1 if forward else 0)
        step = 1 if forward else -1

        for n in range(1, len(areas) + 1):
            area = areas[(current + n * step) % len(areas)]
            if area.get_mapped() and area.child_focus(Gtk.DirectionType.TAB_FORWARD):
                return True
        return False

    def __on_capture_key_pressed(self, controller, keyval, keycode, state):
        if keyval == Gdk.KEY_F6 and self.__project and not self.preview:
            return self.move_focus(not state & Gdk.ModifierType.SHIFT_MASK)

        if keyval != Gdk.KEY_Escape:
            # The canvas takes these too. Nothing typed there is part of the design, only the preview needs it
            canvases = [view.compositor for view in (self.window.view, self.dark_view) if view]
            on_canvas = self.window.get_focus() in canvases
            return on_canvas and self.__on_key_pressed(controller, keyval, keycode, state)

        if self.preview:
            self.preview = False
            return True

        # Changed their mind about linking
        if self.links_view.linking:
            self.links_view.stop_linking()
            return True

        # Changed their mind about adding an element
        if self.window.type_chooser.selected_type:
            self.window.type_chooser.selected_type = None
            return True

        return False

    def __on_key_pressed(self, controller, keyval, keycode, state):
        # Text entries and the preview use the key first, it only gets here when nothing did
        modifiers = Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.ALT_MASK | Gdk.ModifierType.SUPER_MASK
        if self.__project is None or self.preview or state & modifiers:
            return False

        if isinstance(self.window.get_focus(), (Gtk.Text, Gtk.TextView)):
            return False

        if self.mode == "design" and keyval in ZOOM_KEYS:
            self.change_zoom(ZOOM_KEYS[keyval])
            return True

        prop, value = SHORTCUTS.get(Gdk.keyval_to_lower(keyval), (None, None))
        if prop is None:
            return False

        # The same key goes back to design
        self.set_property(prop, "design" if prop == "mode" and self.mode == value else value)
        return True


Gtk.WidgetClass.set_css_name(AakaarWorkbench, "AakaarWorkbench")
