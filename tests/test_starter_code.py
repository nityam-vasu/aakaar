#!/usr/bin/pytest
#
# Tests of the Python code to start an application from. The programs are really run
#
# SPDX-License-Identifier: LGPL-2.1-only
#
import os
import subprocess
import sys

import pytest

from aakaar import AakaarProject
from aakaar.aakaar_links import add_link
from aakaar.aakaar_dependencies import is_installed
from aakaar.aakaar_starter_code import get_starter_code

# Runs the program, uses the elements by name and says what happened
DRIVER = """
import sys, runpy
import gi
VERSION = sys.argv[1]
gi.require_version("Gtk", VERSION)
from gi.repository import GLib, Gtk, Gio
windows = lambda: [w for w in (Gtk.Window.get_toplevels() if VERSION == "4.0" else Gtk.Window.list_toplevels())]
found = {{}}

def walk(widget):
    if name := Gtk.Buildable.get_buildable_id(widget) if VERSION == "4.0" else Gtk.Buildable.get_name(widget):
        found[name] = widget
    if VERSION == "4.0":
        child = widget.get_first_child()
        while child:
            walk(child)
            child = child.get_next_sibling()
    elif isinstance(widget, Gtk.Container):
        widget.forall(walk)

def check():
    try:
        for window in windows():
            walk(window)
        {steps}
        print("OK")
    except BaseException as e:
        print("FAILED", type(e).__name__, e, sorted(found))
    sys.stdout.flush()
    import os
    os._exit(0)

GLib.timeout_add(700, check)
sys.argv = [sys.argv[2]]
runpy.run_path(sys.argv[0], run_name="__main__")
"""


def run(project, steps):
    """Save the project and its program, run it and do steps in it"""
    code = get_starter_code(project, project.get_ui_list()[0])
    compile(code, "main.py", "exec")
    project.save()
    program = os.path.join(project.dirname, "main.py")
    with open(program, "w") as fd:
        fd.write(code)
    driver = os.path.join(project.dirname, "driver.py")
    with open(driver, "w") as fd:
        fd.write(DRIVER.format(steps="\n        ".join(steps)))
    version = "4.0" if project.target_tk == "gtk-4.0" else "3.0"
    process = subprocess.run(
        [sys.executable, "-W", "ignore", driver, version, program], capture_output=True, text=True, timeout=40,
        env={**os.environ, "GTK_A11Y": "none", "GSETTINGS_BACKEND": "memory"},
    )
    assert process.stdout.strip().endswith("OK"), process.stdout + process.stderr + code
    return code, process.stdout


def new_project(tmp_path, target, *libraries):
    project = AakaarProject(target_tk=target, filename=str(tmp_path / "app.aakaar"))
    for name in libraries:
        project.library_info[name].enabled = True
    return project, project.add_ui(str(tmp_path / "main.ui"))


@pytest.mark.parametrize("target", ["gtk-4.0", "gtk+-3.0"])
def test_links_run(tmp_path, target):
    project, ui = new_project(tmp_path, target)

    def add(type_id, name, parent=None, **properties):
        obj = project.add_object(ui.ui_id, type_id, name, parent.object_id if parent else None)
        for key, value in properties.items():
            obj.properties_dict[key].value = value
        if target != "gtk-4.0" and type_id != "GtkWindow":
            obj.properties_dict["visible"].value = "True"
        return obj

    window = add("GtkApplicationWindow", "window")
    box = add("GtkBox", "box", window)
    toggle, leave, more = add("GtkButton", "toggle", box), add("GtkButton", "leave", box), add("GtkButton", "more", box)
    next_page, own = add("GtkButton", "next-page", box), add("GtkButton", "own", box)
    label = add("GtkLabel", "label", box)
    book = add("GtkNotebook", "book", box)
    first, second = add("GtkLabel", "first", book), add("GtkLabel", "second", book)
    assert first and second
    about = add("GtkWindow", "about")
    for source, goal, action in [
        (toggle, label, "toggle"), (more, about, "open"), (next_page, second, "page"), (leave, window, "close"),
    ]:
        add_link(source, goal, action)
    own.add_signal("GtkButton", "clicked", "do_something")

    find = "about = next(w for w in windows() if w is not found['window'] and w.get_visible())"
    code, output = run(project, [
        "found['toggle'].emit('clicked'); assert not found['label'].get_visible()",
        "found['toggle'].emit('clicked'); assert found['label'].get_visible()",
        "found['next-page'].emit('clicked'); assert found['book'].get_current_page() == 1",
        f"found['more'].emit('clicked'); {find}",
        "about.close()",
        "[GLib.MainContext.default().iteration(False) for _i in range(50)]; assert not about.get_visible()",
        f"found['more'].emit('clicked'); {find}",
        "found['own'].emit('clicked')",
    ])
    assert "do_something" in output
    assert "# Open about" in code


def test_libadwaita_dialog_and_styles(tmp_path):
    project, ui = new_project(tmp_path, "gtk-4.0", "libadwaita")
    window = project.add_object(ui.ui_id, "AdwApplicationWindow", "window")
    button = project.add_object(ui.ui_id, "GtkButton", "button", window.object_id)
    dialog = project.add_object(ui.ui_id, "AdwDialog", "dialog")
    add_link(button, dialog, "open")
    css = project.add_css(str(tmp_path / "style.css"))
    css.css = "button { color: red; }"

    code, _output = run(project, [
        "found['button'].emit('clicked')",
        "assert found['window'].get_visible_dialog() is not None",
    ])
    assert "Adw.Application(" in code and "style.css" in code


@pytest.mark.parametrize("target, library, type_id", [
    ("gtk-4.0", "gtksourceview", "GtkSourceView"), ("gtk-4.0", "vte", "VteTerminal"),
    ("gtk-4.0", "libshumate", "ShumateSimpleMap"), ("gtk+-3.0", "libhandy", "HdyAvatar"),
])
def test_elements_of_other_libraries(tmp_path, target, library, type_id):
    """GTK does not find them in the file until Python used them"""
    project, ui = new_project(tmp_path, target, library)
    window = project.add_object(ui.ui_id, "GtkWindow", "window")
    project.add_object(ui.ui_id, type_id, "thing", window.object_id)
    info = project.library_info[library]
    line = f"GObject.type_ensure({info.namespace}.{type_id.removeprefix(info.prefix)})\n"
    if is_installed(info):
        code, _output = run(project, [f"assert type(found['thing']).__gtype__.name == '{type_id}'"])
    else:
        code = get_starter_code(project, ui)
    assert line in code and code.count("type_ensure") == 1


def test_reusable_part(tmp_path):
    """A class instead of a builder"""
    project, ui = new_project(tmp_path, "gtk-4.0")
    window = project.add_object(ui.ui_id, "GtkApplicationWindow", "MyWindow")
    ui.template_id = window.object_id
    box = project.add_object(ui.ui_id, "GtkBox", "box", window.object_id)
    button = project.add_object(ui.ui_id, "GtkButton", "button", box.object_id)
    label = project.add_object(ui.ui_id, "GtkLabel", "my-label", box.object_id)
    add_link(button, label, "hide")

    code, _output = run(project, ["found['button'].emit('clicked'); assert not found['my-label'].get_visible()"])
    assert "class MyWindow(Gtk.ApplicationWindow)" in code
    assert 'Gtk.Template.Child("my-label")' in code


def test_screen_without_window_or_functions(tmp_path):
    project, ui = new_project(tmp_path, "gtk-4.0")
    assert "no window in the screen" in get_starter_code(project, ui)
    project.add_object(ui.ui_id, "GtkBox", "box")
    code, _output = run(project, ["assert 'box' in found"])
    assert "class " not in code


def test_dark_part_of_the_styles(tmp_path):
    project, ui = new_project(tmp_path, "gtk-4.0")
    window = project.add_object(ui.ui_id, "GtkWindow", "window")
    project.add_object(ui.ui_id, "GtkLabel", "label", window.object_id)
    css = project.add_css(str(tmp_path / "style.css"))
    css.is_global = True
    css.css = "label { color: rgb(1, 1, 1); } @media (prefers-color-scheme: dark) { label { color: rgb(200, 0, 0); } }"
    code, _output = run(project, [
        "assert found['label'].get_color().to_string() == 'rgb(1,1,1)'",
        "Gtk.Settings.get_default().props.gtk_application_prefer_dark_theme = True",
        "found['label'].get_color()",
        "context = GLib.MainContext.default()",
        "[context.iteration(False) for _i in range(50)]",
        "assert found['label'].get_color().to_string() == 'rgb(200,0,0)'",
    ])
    assert "prefers-color-scheme" in code

    css.css = "label { color: red; }"
    assert "prefers-color-scheme" not in get_starter_code(project, ui)
