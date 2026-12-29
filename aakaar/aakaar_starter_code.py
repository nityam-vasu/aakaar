#
# Aakaar - An application in Python which runs a screen and its links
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

import json
import keyword
import os
import re

from .aakaar_fill import get_menu_actions, get_picture_files
from .aakaar_links import get_links, is_window
from .aakaar_plain_events import get_signal_name

INDENT = "    "


def _get_path(name):
    """The code for a file or folder next to the program, whatever is in its name"""
    return f"os.path.join(FOLDER, {json.dumps(name, ensure_ascii=False)})"


class _Code:
    """Collects the code of one screen"""

    def __init__(self, project, ui):
        self.project = project
        self.ui = ui
        self.gtk4 = project.target_tk == "gtk-4.0"
        self.template = project.get_object_by_id(ui.ui_id, ui.template_id) if ui.template_id else None
        self.links = {}
        for link in get_links(project, ui.ui_id):
            self.links.setdefault(link.signal.handler, []).append(link)

        rows = project.db.execute("SELECT object_id FROM object WHERE ui_id=? ORDER BY object_id;", (ui.ui_id,)).fetchall()
        self.objects = list(filter(None, (project.get_object_by_id(ui.ui_id, row[0]) for row in rows)))
        self.toplevels = [obj for obj in self.objects if obj.parent is None and obj.info.is_a("GtkWidget")]
        self.window = self.template or next(
            (obj for obj in self.toplevels if obj.info.is_a("GtkWindow")), next(iter(self.toplevels), None)
        )
        # Elements a class has as attributes
        self.children = {}

    # Names

    def __get_filename(self):
        filename = self.ui.filename or "window.ui"
        # GTK loads what the Blueprint compiler makes of it
        return re.sub(r"\.blp$", ".ui", filename)

    def __get_class(self, type_id):
        """Gtk.Window for GtkWindow"""
        for info in self.project.library_info.values():
            prefix = info.prefix or ""
            if prefix and type_id.startswith(prefix) and type_id in info.type_info:
                return f"{info.namespace}.{type_id.removeprefix(prefix)}"
        return type_id

    def __get_attribute(self, name):
        attribute = re.sub(r"\W", "_", name)
        return f"{attribute}_" if keyword.iskeyword(attribute) or not attribute.isidentifier() else attribute

    def __get_element(self, obj):
        """How to get an element of the screen inside of a function"""
        if self.template is None:
            return f'self.builder.get_object("{obj.name}")'
        if obj is self.template:
            return "self"
        self.children[obj.name] = self.__get_attribute(obj.name)
        return f"self.{self.children[obj.name]}"

    # Parts

    def __get_link_lines(self, link):
        target, element = link.target, self.__get_element(link.target)
        title = f"# {link.short_title.split(' → ')[-1]} {target.name}"

        if link.action == "open":
            # Dialogs of libadwaita belong to a window
            return [title, f"{element}.present({'' if target.info.is_a('GtkWindow') else 'element'})"]
        elif link.action == "close":
            return [title, f"{element}.close()"]
        elif link.action in ["show", "hide"]:
            return [title, f"{element}.set_visible({link.action == 'show'})"]
        elif link.action == "toggle":
            return [title, f"target = {element}", "target.set_visible(not target.get_visible())"]
        elif link.action == "page":
            container = target.parent
            while container and not any(container.info.is_a(name) for name in ("GtkStack", "AdwViewStack", "GtkNotebook")):
                container = container.parent
            if container is None:
                return [title, "pass"]
            for name in ("GtkNotebook", "GtkStack", "AdwViewStack"):
                if container.info.is_a(name):
                    break
            lines = [title, f"page = {element}", f"pages = page.get_ancestor({self.__get_class(name)})"]
            if name == "GtkNotebook":
                return lines + ["pages.set_current_page(pages.page_num(page))"]
            return lines + ["pages.set_visible_child(page)"]
        return [title, "pass"]

    def __get_functions(self):
        """One for each name the screen has, in the order of the elements"""
        users = {}
        for obj in self.objects:
            for signal in obj.signals:
                users.setdefault(signal.handler, []).append((obj, signal))

        lines = []
        for handler, signals in users.items():
            if not handler.isidentifier() or keyword.iskeyword(handler):
                lines += ["", f"# Python can not have a function named {handler}, give it another name in Aakaar"]
                continue

            obj, signal = signals[0]
            lines.append("")
            if self.template:
                lines.append("@Gtk.Template.Callback()")
            lines.append(f"def {handler}(self, element, *args):")
            body = []
            for link in self.links.get(handler, []):
                body += self.__get_link_lines(link)
            if not body:
                name = f" of {obj.name}" if obj.name else ""
                body = [f"# {get_signal_name(signal.signal_id, signal.detail)}{name}", f'print("{handler}")']
            lines += [INDENT + line for line in body]
        return lines

    def __get_menu_functions(self):
        """(name of the action, name of the function, text of the entry) for the menus"""
        functions, used = [], set()
        for action, label in get_menu_actions(self.project, self.ui.ui_id):
            name = base = re.sub(r"\W", "_", f"on_{action.split('.', 1)[1]}")
            n = 2
            while name in used:
                name, n = f"{base}_{n}", n + 1
            used.add(name)
            functions.append((action, name, label))
        return functions

    def __get_menu_lines(self, functions):
        """An entry can only be chosen if there is an action with its name"""
        lines, groups = ["", "# What the entries of the menus run"], {}
        for action, function, _label in functions:
            prefix, name = action.split(".", 1)
            groups.setdefault(prefix, []).append((name, function))
        for prefix, actions in groups.items():
            lines.append("actions = Gio.SimpleActionGroup()")
            for name, function in actions:
                lines.append(f'action = Gio.SimpleAction.new("{name}", None)')
                lines.append(f'action.connect("activate", {function})')
                lines.append("actions.add_action(action)")
            lines.append(f'window.insert_action_group("{prefix}", actions)')
        return lines

    def __get_windows_to_keep(self):
        """The ones a link opens, which should be there a second time"""
        targets = [link.target for links in self.links.values() for link in links if link.action == "open"]
        return list(dict.fromkeys(obj for obj in targets if obj is not self.window and obj.info.is_a("GtkWindow")))

    def __get_keep_line(self, element):
        if self.gtk4:
            return f"{element}.set_hide_on_close(True)"
        return f'{element}.connect("delete-event", lambda window, event: window.hide_on_delete())'

    def __get_styles(self):
        return [
            css.filename for css in self.project.get_css_providers()
            if css.filename and (css.is_global or self.ui.ui_id in css.provider_for)
        ]

    def __has_dark_part(self, filename):
        return any(
            css.filename == filename and "prefers-color-scheme" in (css.css or "") for css in self.project.get_css_providers()
        )

    def __get_libraries(self):
        """(namespace, version) of what the screen needs besides GTK"""
        used = {obj.info.library_id for obj in self.objects} | set(self.ui.list_libraries())
        return sorted(
            (info.namespace, info.version) for info in self.project.library_info.values()
            if info.third_party and info.library_id in used
        )

    def __get_types_to_register(self, application):
        """
        GTK only finds the elements of a library in a .ui file after Python used them. The libraries which come with an
        application of their own do it when it starts.
        """
        types = {
            self.__get_class(obj.type_id) for obj in self.objects
            if obj.info.library_id and self.project.library_info[obj.info.library_id].third_party
        }
        return sorted(name for name in types if not name.startswith(f"{application}."))

    def get(self):
        functions = self.__get_functions()
        keep = [(obj, self.__get_element(obj)) for obj in self.__get_windows_to_keep()]
        styles, libraries = self.__get_styles(), self.__get_libraries()
        menus = self.__get_menu_functions()
        gtk_version = "4.0" if self.gtk4 else "3.0"
        # The library has to be ready before the file is loaded
        namespaces = [name for name, _version in libraries]
        application = next((name for name in ("Adw", "Adap") if name in namespaces), "Gtk")
        filename = os.path.basename(self.__get_filename())

        lines = [f"# Runs {filename}, made with Aakaar. Save it as main.py next to that file"]
        if (self.ui.filename or "").endswith(".blp"):
            source = os.path.basename(self.ui.filename)
            lines.append(f"# Compile it first: blueprint-compiler compile --output {filename} {source}")
        lines += ["import os", "", "import gi", "", f'gi.require_version("Gtk", "{gtk_version}")']
        lines += [f'gi.require_version("{name}", "{version}")' for name, version in libraries]
        dark = ["GObject"] if self.gtk4 and any(self.__has_dark_part(style) for style in styles) else []
        gdk = ["Gdk"] if styles or self.project.get_icon_folders() else []
        types = self.__get_types_to_register(application)
        names = sorted({"Gtk", *namespaces, *gdk, *(["Gio"] if menus else []), *dark, *(["GObject"] if types else [])})
        lines += [f"from gi.repository import {', '.join(names)}", "", "FOLDER = os.path.dirname(os.path.abspath(__file__))"]
        if types:
            lines += ["", "# So that GTK finds them in the .ui file"]
            lines += [f"GObject.type_ensure({name})" for name in types]
        lines += ["", ""]

        if self.template:
            name = self.template.name
            lines += [f"@Gtk.Template(filename={_get_path(filename)})"]
            lines += [f"class {name}({self.__get_class(self.template.type_id)}):", f'{INDENT}__gtype_name__ = "{name}"']
            for child, attribute in self.children.items():
                argument = "" if attribute == child else f'"{child}"'
                lines.append(f"{INDENT}{attribute} = Gtk.Template.Child({argument})")
            if keep:
                lines += ["", f"{INDENT}def __init__(self, **kwargs):", f"{INDENT * 2}super().__init__(**kwargs)"]
                lines += [INDENT * 2 + self.__get_keep_line(element) for _obj, element in keep]
            lines += [f"{INDENT}{line}" if line else "" for line in functions]
        elif functions:
            lines += ["class Functions:", f'{INDENT}"""What the elements of the screen run"""']
            lines += [f"{INDENT}{line}" if line else "" for line in functions]

        for action, function, label in menus:
            lines += ["", "", f"def {function}(action, value):", f"{INDENT}# {' '.join(label.split())}"]
            lines.append(f'{INDENT}print("{action}")')

        activate = self.__get_activate_lines(filename, bool(functions), keep, styles)
        if menus and self.window is not None:
            activate += self.__get_menu_lines(menus)
        if any(not os.path.isabs(name) for name in get_picture_files(self.project, self.ui.ui_id)):
            activate = ["# The pictures are found from here", "os.chdir(FOLDER)", *activate]
        lines += ["", "", "def on_activate(app):"]
        lines += [INDENT + line if line else "" for line in activate]
        lines += ["", "", f'app = {application}.Application(application_id="org.example.App")']
        lines += ['app.connect("activate", on_activate)', "app.run()", ""]
        return re.sub(r"\n{4,}", "\n\n\n", "\n".join(lines))

    def __get_activate_lines(self, filename, has_functions, keep, styles):
        lines = []
        if folders := self.project.get_icon_folders():
            place = "display(Gdk.Display" if self.gtk4 else "screen(Gdk.Screen"
            lines = [f"icons = Gtk.IconTheme.get_for_{place}.get_default())"]
            lines += [
                f"icons.{'add' if self.gtk4 else 'append'}_search_path({_get_path(folder)})" for folder in folders
            ]
        for style in styles:
            lines += ["styles = Gtk.CssProvider()", f"styles.load_from_path({_get_path(style)})"]
            if self.gtk4 and self.__has_dark_part(style):
                lines += [
                    'if styles.find_property("prefers-color-scheme"):',
                    f"{INDENT}# Use what is for dark colors in it when the system is dark",
                    f"{INDENT}settings = Gtk.Settings.get_default()",
                    f'{INDENT}settings.bind_property("gtk-interface-color-scheme", styles, "prefers-color-scheme",',
                    f"{INDENT}                       GObject.BindingFlags.SYNC_CREATE)",
                ]
            target = "display(Gdk.Display.get_default()" if self.gtk4 else "screen(Gdk.Screen.get_default()"
            lines.append(
                f"Gtk.StyleContext.add_provider_for_{target}, styles, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)"
            )

        is_real_window = self.window is not None and self.window.info.is_a("GtkWindow")
        if self.template:
            content = f"{self.template.name}()"
        else:
            scope = "functions" if has_functions and self.gtk4 else ""
            if has_functions:
                lines.append("functions = Functions()")
            lines += [f"builder = Gtk.Builder({scope})", f"builder.add_from_file({_get_path(filename)})"]
            if has_functions:
                lines.append("functions.builder = builder")
                if not self.gtk4:
                    lines.append("builder.connect_signals(functions)")
            for obj, _element in keep:
                element = f'builder.get_object("{obj.name}")'
                lines += ["# It can be opened again after closing it", self.__get_keep_line(element)]
            if self.window is None:
                return lines + ["# There is no window in the screen yet"]
            if self.window.name:
                content = f'builder.get_object("{self.window.name}")'
            else:
                kind = self.__get_class(self.window.type_id)
                lines.append("# Give it a name in Aakaar to get it with builder.get_object()")
                content = f"next(obj for obj in builder.get_objects() if isinstance(obj, {kind}))"

        if is_real_window:
            return lines + [f"window = {content}", "window.set_application(app)", "window.present()"]

        if self.window is not None and is_window(self.window):
            return lines + [
                "window = Gtk.ApplicationWindow(application=app)", "window.present()", f"{content}.present(window)"
            ]
        lines += ["# The screen has no window of its own", "window = Gtk.ApplicationWindow(application=app)"]
        lines.append(f"window.{'set_child' if self.gtk4 else 'add'}({content})")
        return lines + ["window.present()"]


def get_starter_code(project, ui):
    """A complete program for the screen, what its links do is in the functions"""
    return _Code(project, ui).get()
