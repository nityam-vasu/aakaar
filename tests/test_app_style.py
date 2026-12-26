#!/usr/bin/pytest
#
# Tests of the look of a whole application and of the colors in styles
#
# SPDX-License-Identifier: LGPL-2.1-only
#
import pytest

from gi.repository import Gdk, GLib, Gtk

from aakaar import AakaarProject
from aakaar.aakaar_app_style import (
    AppStyle, create_css, get_app_style, get_contrast, get_ready_looks, get_style_file, get_text_color, parse_color, parse_css,
    replace_color, set_app_style
)
from aakaar.aakaar_css_colors import find_colors, format_color
from . import utils

app = window = bench = None


def setup_module(module):
    global app, window, bench

    app, window = utils.aakaar_create_app("workbench")
    bench = window.workbench


def teardown_module(module):
    global app, window, bench
    utils.aakaar_destroy_app(app, window)
    app = window = bench = None


def process(seconds=0.05):
    loop = GLib.MainLoop()
    GLib.timeout_add(int(seconds * 1000), loop.quit)
    loop.run()


@pytest.fixture(params=["gtk-4.0", "gtk+-3.0"])
def project(request, tmp_path):
    project = AakaarProject(target_tk=request.param, filename=str(tmp_path / "app.aakaar"))
    ui = project.add_ui("app.ui")
    project.add_object(ui.ui_id, "GtkWindow", "window")
    window.project = project
    window.stack.set_visible_child_name("workspace")
    process()
    yield project
    window.project = None
    utils.process_all_pending_gtk_events()


STYLES = [
    AppStyle(), AppStyle(accent="#1a5fb4"), AppStyle(accent="#c64600", header=True), AppStyle(font="Noto Sans Display"),
    AppStyle(size=12.5), AppStyle(corners=0), AppStyle(corners=8),
    AppStyle(accent="#813d9c", header=True, font="Serif", size=14, corners=24), *[look.style for look in get_ready_looks()],
]


@pytest.mark.parametrize("modern", [True, False])
def test_choices_are_read_from_the_styles(modern):
    for style in STYLES:
        css = create_css(style, modern)
        assert parse_css(css) == style, css
        # Around it is something else
        assert parse_css("window { color: red; }\n" + css + "label { color: blue; }") == style
        assert css.count("{") == css.count("}")

        errors = []
        provider = Gtk.CssProvider()
        provider.connect("parsing-error", lambda p, section, error: errors.append(error.message))
        # Names of colors are looked up later
        provider.load_from_string(css)
        assert not errors, css
    assert create_css(AppStyle(), modern) == ""


def test_text_can_be_read():
    white, black = parse_color("#ffffff"), parse_color("#000000")
    assert round(get_contrast(white, black)) == 21 and get_contrast(white, white) == 1
    assert get_text_color("#1a5fb4") == "#ffffff" and get_text_color("#f6d32d") == "#000000"
    for look in get_ready_looks():
        if look.style.accent:
            text = parse_color(get_text_color(look.style.accent))
            assert get_contrast(parse_color(look.style.accent), text) >= 4.5, look.key


def test_change_the_look(project):
    index = project.history_index
    assert get_style_file(project) is None and get_app_style(project) == AppStyle()
    # Nothing to write
    assert set_app_style(project, AppStyle()) is None and project.history_index == index

    css = set_app_style(project, AppStyle(accent="#1a5fb4"))
    assert css.filename == "style.css" and css.is_global and get_app_style(project).accent == "#1a5fb4"
    project.undo()
    assert not project.get_css_providers() and project.history_index == index
    project.redo()

    # What somebody wrote stays where it is, and is stronger
    css = get_style_file(project)
    own = "button { color: red; }\n"
    css.css = f"{css.css}\n{own}"
    set_app_style(project, AppStyle(accent="#c64600", corners=4))
    assert css.css.endswith(own) and css.css.count("Look of the app") == 1 and "#1a5fb4" not in css.css
    set_app_style(project, AppStyle())
    assert css.css.strip() == own.strip()
    set_app_style(project, AppStyle(corners=4))
    assert css.css.endswith(own) and css.css.startswith("/* Look of the app")
    assert len(project.get_css_providers()) == 1


def test_page(project):
    bench.open_app_style()
    process()
    css = project.get_selection()[0]
    editor = bench.app_style_editor
    assert css.filename == "style.css" and editor.css is css and editor.get_mapped()
    assert editor.buttons["system"].get_active() and not editor.resets["accent"].get_sensitive()
    index = project.history_index

    editor.buttons["elegant"].emit("clicked")
    assert get_app_style(project) == next(look.style for look in get_ready_looks() if look.key == "elegant")
    assert editor.buttons["elegant"].get_active() and not editor.buttons["system"].get_active()
    assert editor.corners.get_value() == 8 and editor.font_name.get_label() == "Serif"
    project.undo()
    assert project.history_index == index and editor.buttons["system"].get_active() and not css.css

    # Sliding is one step
    for corners in range(9, 20):
        editor.corners.set_value(corners)
    process(0.4)
    assert get_app_style(project) == AppStyle(corners=19) and not editor.buttons["system"].get_active()
    project.undo()
    assert project.history_index == index and editor.corners.get_value() == 9

    # The bar needs a color
    editor.header.set_active(True)
    process(0.4)
    style = get_app_style(project)
    assert style.header and style.accent
    editor.accent.set_rgba(parse_color("#a51d2d"))
    editor.size.set_value(13)
    process(0.4)
    assert get_app_style(project) == AppStyle(accent="#a51d2d", header=True, size=13)
    editor.resets["accent"].emit("clicked")
    assert get_app_style(project) == AppStyle(size=13) and not editor.header.get_active()

    # Written by hand
    css.css = create_css(AppStyle(font="Monospace"), False)
    assert editor.style == AppStyle(font="Monospace") and editor.resets["font"].get_sensitive()
    # The same styles again, not other ones
    project.set_selection([project.get_ui_list()[0]])
    bench.open_app_style()
    assert project.get_selection() == [css]


CSS = """/* The color is #ffffff; */
@define-color brand #ff0000;
#add button:hover #bad { color: #00f; }
.red { background: linear-gradient(to left, rgba(0, 0, 0, .5), red), url("#fff;"); border-color: @blue; }
label { color: alpha(white, 0.5); transition: color-mix; font-family: Gold-Plated; }
"""


def test_find_colors():
    colors = find_colors(CSS)
    assert [color.text for color in colors] == ["#ff0000", "#00f", "rgba(0, 0, 0, .5)", "red", "white"]
    assert all(CSS[color.start:color.end] == color.text for color in colors)
    assert colors[1].rgba.blue == 1 and colors[2].rgba.alpha == 0.5
    assert find_colors(None) == find_colors("") == find_colors("label { color: ") == []

    assert format_color(parse_color("rgb(255, 0, 16)")) == "#ff0010"
    assert format_color(parse_color("rgba(255, 0, 16, 0.5)")) == "rgba(255, 0, 16, 0.5)"


def test_main_color_in_the_code():
    for modern in [True, False]:
        style = AppStyle(accent="#1a5fb4", header=True, corners=3)
        css = "a { color: #1a5fb4; }\n" + create_css(style, modern)
        inside = [color for color in find_colors(css) if color.text == "#1a5fb4"][1]
        new = replace_color(css, inside.start, inside.end, "#a51d2d")
        assert new == "a { color: #1a5fb4; }\n" + create_css(style.copy(accent="#a51d2d"), modern)
        # The one outside is another one
        assert replace_color(css, 11, 18, "#a51d2d") == css.replace("#1a5fb4", "#a51d2d", 1)


def test_change_a_color(project):
    css = set_app_style(project, AppStyle(corners=3))
    css.css = CSS
    project.set_selection([css])
    process()
    picker, buffer = bench.color_picker, window.css_editor.view.buffer
    assert len(picker.squares.colors) == 5 and picker.squares.get_line_colors(1)[0].text == "#ff0000"

    buffer.place_cursor(buffer.get_iter_at_offset(CSS.index("#ff0000") + 3))
    assert "Change" in picker.button.props.label
    index = project.history_index
    picker.set_color(picker.get_current(), parse_color("#112233"))
    assert css.css == CSS.replace("#ff0000", "#112233") == buffer.props.text
    project.undo()
    assert css.css == CSS and project.history_index == index

    # A new one
    buffer.place_cursor(buffer.get_iter_at_offset(0))
    assert "Insert" in picker.button.props.label
    picker.set_color(None, parse_color("#112233"))
    assert css.css == "#112233" + CSS
    project.undo()

    # On the code page it is like typing
    bench.mode = "code"
    process()
    code = bench.code_editor
    assert code.color_picker.squares.get_visible() and len(code.color_picker.squares.colors) == 5
    code.color_picker.set_color(code.color_picker.squares.colors[0], Gdk.RGBA(red=0, green=0, blue=0, alpha=1))
    assert code.changed and "brand #000000" in code.text and css.css == CSS
    code.discard()
    project.set_selection([project.get_ui_list()[0]])
    process()
    assert not code.color_picker.squares.get_visible()
    bench.mode = "design"
