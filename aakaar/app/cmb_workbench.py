#
# CmbWorkbench - Simplified layout for the project window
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

from aakaar import CmbCSS, CmbGResource, CmbObject, CmbUI, _
from aakaar.cmb_actions_editor import CmbActionsEditor
from aakaar.cmb_design_editor import CmbDesignEditor
from aakaar.cmb_placement import add_element
from aakaar.cmb_plain_names import get_object_name, get_type_name, has_plain_name
from aakaar.control import CmbEntry
from .cmb_code_editor import CmbCodeEditor  # noqa: F401 used in the template
from .cmb_elements_panel import CmbElementsPanel  # noqa: F401 used in the template

SHORTCUTS = {
    Gdk.KEY_1: ("panel", "elements"),
    Gdk.KEY_2: ("panel", "layers"),
    Gdk.KEY_3: ("panel", "files"),
    Gdk.KEY_c: ("mode", "code"),
    Gdk.KEY_p: ("preview", True),
}


@Gtk.Template(resource_path="/io/github/nityam_vasu/Aakaar/app/cmb_workbench.ui")
class CmbWorkbench(Gtk.Box):
    """
    Side panel, canvas and inspector around the widgets of CmbWindow, which keeps doing
    all the work. Used when CMB_UI_SHELL is "workbench".
    """

    __gtype_name__ = "CmbWorkbench"

    # "elements", "layers" or "files"
    panel = GObject.Property(type=str, default="elements")
    # "design" or "code"
    mode = GObject.Property(type=str, default="design")
    # Only the user interface being designed, nothing around it
    preview = GObject.Property(type=bool, default=False)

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
    code_editor = Gtk.Template.Child()
    exit_preview_button = Gtk.Template.Child()
    inspector = Gtk.Template.Child()
    inspector_title = Gtk.Template.Child()

    def __init__(self, **kwargs):
        self.__project = None
        self.__handlers = []

        super().__init__(**kwargs)

        flags = GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE
        self.bind_property("panel", self.side_stack, "visible-child-name", flags)
        self.bind_property("mode", self.mode_stack, "visible-child-name", flags)

        self.__buttons = {"elements": self.elements_button, "layers": self.layers_button, "files": self.files_button}
        for name, button in self.__buttons.items():
            button.connect("toggled", self.__on_panel_button_toggled, name)

        self.connect("notify::panel", lambda o, p: self.__buttons[self.panel].set_active(True))
        self.connect("notify::mode", self.__on_mode_notify)
        self.connect("notify::preview", self.__on_preview_notify)

        self.files.set_header_func(self.__files_header_func)

    def adopt(self, window):
        """Take the widgets of the classic layout"""
        self.window = window
        self.elements.connect("element-selected", self.__on_element_selected)
        window.list_view.plain_names = True

        tree = window.list_view.get_ancestor(Gtk.ScrolledWindow)
        tree.get_parent().remove(tree)
        tree.set_vexpand(True)
        self.layers.set_child(tree)

        inner = window.workspace_stack.get_parent()
        outer = window.editor_stack.get_parent()
        inner.set_end_child(None)
        outer.set_end_child(None)
        self.canvas.set_child(window.workspace_stack)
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
        self.__add_header_widgets(window)
        self.bind_property("preview", window.view, "preview", GObject.BindingFlags.DEFAULT)

        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self.__on_key_pressed)
        window.add_controller(keys)

        # The preview widget takes every key, so Escape has to be caught before it
        escape = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        escape.connect("key-pressed", self.__on_capture_key_pressed)
        window.add_controller(escape)

        search = Gtk.ShortcutController(scope=Gtk.ShortcutScope.MANAGED)
        search.add_shortcut(
            Gtk.Shortcut(
                trigger=Gtk.ShortcutTrigger.parse_string("<Primary>k"),
                action=Gtk.CallbackAction.new(self.__on_search),
            )
        )
        window.add_controller(search)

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

        self.design_editor = CmbDesignEditor(margin_start=6, margin_end=6)
        editor.bind_property("object", self.design_editor, "object", GObject.BindingFlags.SYNC_CREATE)
        self.more_properties = Gtk.Expander(label=_("More properties"), child=everything, margin_top=12, margin_start=6)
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

        self.actions_editor = CmbActionsEditor(margin_start=6, margin_end=6)
        editor.bind_property("object", self.actions_editor, "object", GObject.BindingFlags.SYNC_CREATE)
        self.all_signals = Gtk.Expander(label=_("All events and options"), child=table, margin_top=12, margin_start=6)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(self.actions_editor)
        box.append(self.all_signals)
        editor.signal_editor.append(Gtk.ScrolledWindow(child=box, hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True))

    def __on_editor_object_notify(self, editor, pspec):
        if editor.object and not self.design_editor.get_first_child():
            self.more_properties.set_expanded(True)

    def __add_advanced_rows(self, editor, scrolled):
        box = self.__get_page_box(scrolled)

        self.name_entry = CmbEntry(hexpand=True)
        self.__name_binding = None
        name = Gtk.Box(spacing=6, margin_start=6, margin_end=6, margin_bottom=6)
        name.append(Gtk.Label(label=_("Name in code")))
        name.append(self.name_entry)
        box.prepend(name)

        remove = Gtk.Button(
            label=_("Remove element"), action_name="win.delete", halign=Gtk.Align.START, margin_top=12, margin_start=6
        )
        remove.add_css_class("destructive-action")
        box.append(remove)

    def __add_header_widgets(self, window):
        modes = Adw.ToggleGroup()
        modes.add(Adw.Toggle(name="design", label=_("Design")))
        modes.add(Adw.Toggle(name="code", label=_("Code"), tooltip=_("Show the code (C)")))
        self.bind_property(
            "mode", modes, "active-name", GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE
        )
        preview = Gtk.Button(icon_name="media-playback-start-symbolic", tooltip_text=_("Preview (P)"))
        preview.connect("clicked", lambda b: self.set_property("preview", True))
        save = Gtk.Button(icon_name="document-save-symbolic", tooltip_text=_("Save"), action_name="win.save")

        window.headerbar.pack_start(modes)
        window.headerbar.pack_end(save)
        window.headerbar.pack_end(preview)

        # Meaningless without a project
        for widget in (modes, preview, save):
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

        # Whoever closes the project already asked what to do with it
        self.code_editor.show_item(None)
        self.__project = project
        self.__handlers = []
        self.elements.project = project
        self.preview = False
        self.mode = "design"

        if project:
            for signal in ["ui-added", "ui-removed", "css-added", "css-removed", "gresource-added", "gresource-removed"]:
                self.__handlers.append(project.connect(signal, lambda *args: self.__update_files()))
            for signal in ["ui-changed", "css-changed", "gresource-changed"]:
                self.__handlers.append(project.connect(signal, self.__on_file_changed))
            self.__handlers.append(project.connect("changed", lambda p: self.__update_code()))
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
        self.files.remove_all()

        for item in self.__get_files():
            label = Gtk.Label(label=item.display_name, use_markup=True, xalign=0, ellipsize="middle")
            row = Gtk.ListBoxRow(child=label)
            row.item = item
            self.files.append(row)

        self.__select_file()

    def __on_file_changed(self, project, item, field):
        if field in ["filename", "gresources_filename", "template_id"]:
            self.__update_files()

    def __files_header_func(self, row, before):
        titles = {CmbUI: _("Screens"), CmbCSS: _("Styles"), CmbGResource: _("Resource bundles")}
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

        if isinstance(item, CmbObject):
            return item.ui
        elif isinstance(item, CmbGResource):
            return item.gresources_bundle
        elif isinstance(item, (CmbUI, CmbCSS)):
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
        else:
            # Let them choose the place, if there is one
            self.window.choose_place(info)

    # Selection

    def __on_selection_changed(self, project):
        self.__update_selection()

    def __update_selection(self):
        selection = self.__project.get_selection() if self.__project else []
        item = selection[0] if selection else None

        self.inspector_title.set_visible(isinstance(item, CmbObject))
        if isinstance(item, CmbObject):
            self.inspector_title.set_title(get_object_name(item) if has_plain_name(item) else item.type_id)
            self.inspector_title.set_subtitle(item.name or "")
            self.inspector_title.set_tooltip_text(item.type_id)

        if self.__name_binding:
            self.__name_binding.unbind()
            self.__name_binding = None

        if isinstance(item, CmbObject):
            self.__name_binding = item.bind_property(
                "name", self.name_entry, "cmb-value", GObject.BindingFlags.SYNC_CREATE | GObject.BindingFlags.BIDIRECTIONAL
            )

        self.__select_file()
        self.__update_code()

    # Code

    def __is_in_project(self, item):
        if isinstance(item, CmbUI):
            return self.__project.get_object_by_id(item.ui_id) is item
        elif isinstance(item, CmbCSS):
            return self.__project.get_css_by_id(item.css_id) is item

        return self.__project.get_gresource_by_id(item.gresource_id) is item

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

        self.__update_code()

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

        for widget in [self.rail, self.rail_separator, self.side_stack, self.inspector, self.window.headerbar]:
            widget.set_visible(not preview)

        self.exit_preview_button.set_visible(preview)

    @Gtk.Template.Callback("on_exit_preview_button_clicked")
    def __on_exit_preview_button_clicked(self, button):
        self.preview = False

    # Keyboard

    def __on_search(self, widget, args):
        if self.__project is None or self.preview:
            return False

        self.panel = "elements"
        self.elements.searchentry.grab_focus()
        return True

    def __on_capture_key_pressed(self, controller, keyval, keycode, state):
        if keyval != Gdk.KEY_Escape:
            return False

        if self.preview:
            self.preview = False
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

        prop, value = SHORTCUTS.get(Gdk.keyval_to_lower(keyval), (None, None))
        if prop is None:
            return False

        # The same key goes back from code to design
        self.set_property(prop, "design" if prop == "mode" and self.mode == value else value)
        return True


Gtk.WidgetClass.set_css_name(CmbWorkbench, "CmbWorkbench")
