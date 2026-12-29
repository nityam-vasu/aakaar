#
# Merengue - Pictures of a user interface without showing it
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

import base64
import ctypes
import importlib
import io
import json
import os
import sys
import time
from xml.etree import ElementTree

import gi
from gi.repository import GLib, GObject, Gdk, Gtk, Pango

from . import utils
from .mrg_placeholder import MrgPlaceholder
from .mrg_stand_in import add_stand_ins

# Pictures are for looking at, more pixels do not say more
MAX_SIZE = 1200
# Steps for the style and size of everything to settle
STEPS = 20

GTK4 = Gtk.MAJOR_VERSION == 4
# A window which only scrolls can be as small as its scrollbars, so it gets the size of what is in it, within these
SCROLLED_SIZES = ((320, 800), (240, 600))
# There is enough room for a dialog in a window like this
ROOM = (1200, 900)
# The hidden versions of windows by name, the ones of libraries are there after loading them
HIDDEN = {}


def _create_hidden(base, name):
    """Everything in such a window works as on screen, but GTK never gets to show it"""
    names = ["do_show", "do_hide", "do_map", "do_unmap"]
    functions = {key: lambda self, key=key: getattr(Gtk.Widget, key)(self) for key in names}
    HIDDEN[name] = type(base)(name, (base,), {"__gtype_name__": name, **functions})


if GTK4:
    _create_hidden(Gtk.Window, "MrgHiddenWindow")


def _show_hidden(window):
    """
    Everything in the window is as on screen after this, but it is not there. GTK shows a window again by itself when its
    size changes, so that nobody sees it has to be made sure of outside of GTK.
    """
    # Before it is visible: it would be on screen for a moment
    window.realize()
    surface = window.get_surface()
    # Without it nothing is drawn in the window, and only what is drawn gets shown on Wayland
    render = GObject.signal_lookup("render", Gdk.Surface)
    GObject.signal_handlers_disconnect_matched(surface, GObject.SignalMatchType.ID, render, 0, None, None, None)
    if surface.__gtype__.name.startswith("GdkX11"):
        _hide_from_x11(surface)
    window.set_visible(True)
    window.map()


def _hide_from_x11(surface):
    """What is in a window which is not shown itself can not be seen either"""
    surface.get_display().sync()
    try:
        x11 = ctypes.CDLL("libX11.so.6")
        x11.XOpenDisplay.restype = ctypes.c_void_p
        x11.XDefaultRootWindow.restype = x11.XCreateSimpleWindow.restype = ctypes.c_ulong
        display = ctypes.c_void_p(x11.XOpenDisplay(None))
        if not display:
            return
        root = ctypes.c_ulong(x11.XDefaultRootWindow(display))
        zero = ctypes.c_ulong(0)
        parent = ctypes.c_ulong(x11.XCreateSimpleWindow(display, root, 0, 0, 1, 1, 0, zero, zero))
        x11.XReparentWindow(display, ctypes.c_ulong(surface.get_xid()), parent, 0, 0)
        # The connection stays open, the window would come back without it
        x11.XSync(display, 0)
    except (OSError, AttributeError) as e:
        # The picture is still right
        print(e, file=sys.stderr)


def _load_libraries(libraries, scheme, types):
    """types are the names of what is used, GTK only finds those of a library which were loaded before"""
    managed = False
    for namespace, version in libraries:
        try:
            gi.require_version(namespace, version)
            library = importlib.import_module(f"gi.repository.{namespace}")
        except (ValueError, ImportError) as e:
            print(e, file=sys.stderr)
            continue

        if namespace in ["Adw", "Adap", "Handy"]:
            library.init()
        for name in types:
            if name.startswith(namespace) and (kind := getattr(library, name.removeprefix(namespace), None)):
                GObject.type_ensure(kind.__gtype__)
        if namespace in ["Adw", "Adap"]:
            styles = library.ColorScheme
            dark = scheme == "dark"
            library.StyleManager.get_default().set_color_scheme(styles.FORCE_DARK if dark else styles.FORCE_LIGHT)
            managed = True
            # They change with their size or look for each other, which only works if they stay in one piece
            for name in ["Window", "ApplicationWindow", "MessageDialog"]:
                _create_hidden(getattr(library, name), f"MrgHidden{namespace}{name}")

    if not managed:
        Gtk.Settings.get_default().props.gtk_application_prefer_dark_theme = scheme == "dark"


def _hide_windows(xml):
    """Windows of libraries become the ones which can be drawn without showing them"""
    root = ElementTree.fromstring(xml)
    for node in root.iterfind("object"):
        name = f"MrgHidden{node.get('class')}"
        if name in HIDDEN:
            node.set("class", name)
    return ElementTree.tostring(root, encoding="unicode")


def _get_icon_theme():
    if GTK4:
        return Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
    return Gtk.IconTheme.get_for_screen(Gdk.Screen.get_default())


def _add_styles(css, icon_paths, icon_resources):
    display = Gdk.Display.get_default()
    screen = None if GTK4 else Gdk.Screen.get_default()

    for text, priority in css:
        provider = Gtk.CssProvider()
        utils.follow_color_scheme(provider)
        try:
            provider.load_from_data(text.encode() if not GTK4 else text, *([-1] if GTK4 else []))
        except (GLib.Error, TypeError) as e:
            print(e, file=sys.stderr)
        if GTK4:
            Gtk.StyleContext.add_provider_for_display(display, provider, priority)
        else:
            Gtk.StyleContext.add_provider_for_screen(screen, provider, priority)

    theme = _get_icon_theme()
    for path in icon_paths:
        theme.add_search_path(path) if GTK4 else theme.append_search_path(path)
    for path in icon_resources:
        theme.add_resource_path(path)


def _has_icon(theme, icon, use_fallback):
    # has_icon() of GTK 3 does not know the ones which are in no theme, but only in a folder
    if theme.has_icon(icon) if GTK4 else theme.lookup_icon(icon, 16, 0):
        return True
    # GTK leaves out the last part of the name then, again and again
    end = "-symbolic" if icon.endswith("-symbolic") else ""
    start = icon.removesuffix(end)
    return use_fallback and "-" in start and _has_icon(theme, start.rsplit("-", 1)[0] + end, True)


def _get_missing_icons(builder, names):
    """The names of icons which are not there, for the names of the elements which have them"""
    theme, missing = _get_icon_theme(), {}
    for name in names:
        obj = builder.get_object(name)
        # The one of a window is the one of the application, which does not have to be installed yet
        if obj is None or isinstance(obj, Gtk.Window):
            continue
        use_fallback = isinstance(obj, Gtk.Image) and obj.props.use_fallback
        for prop in obj.list_properties():
            if not prop.name.endswith("icon-name") or not prop.flags & GObject.ParamFlags.READABLE:
                continue
            icon = obj.get_property(prop.name)
            if icon and not _has_icon(theme, icon, use_fallback):
                missing.setdefault(name, []).append(icon)
    return missing


def _open_popover(obj):
    """One which is closed draws nothing, so what is in it goes into something which looks the same"""
    child = obj.get_child()
    if child is None:
        return None
    if not GTK4:
        obj.remove(child)
        return child

    obj.set_child(None)
    contents = Gtk.Box(css_name="contents", layout_manager=Gtk.BinLayout())
    contents.append(child)
    popover = Gtk.Box(css_name="popover", css_classes=obj.get_css_classes(), layout_manager=Gtk.BinLayout())
    popover.append(contents)
    return popover


def _take_apart(obj):
    """Title bar and contents of a window, taken out of it. A widget alone is the contents"""
    if isinstance(obj, Gtk.Popover):
        return None, _open_popover(obj)

    if not GTK4:
        if not isinstance(obj, Gtk.Window):
            return None, obj
        bar, child = obj.get_titlebar(), obj.get_child()
        for widget in [bar, child]:
            if widget:
                obj.remove(widget)
        return bar, child

    # Windows of Libadwaita and libadapta have the title bar in the contents
    if hasattr(obj, "set_content") and isinstance(obj, Gtk.Window):
        child = obj.get_content()
        obj.set_content(None)
        return None, child

    if not isinstance(obj, Gtk.Window):
        return None, obj

    bar, child = obj.get_titlebar(), obj.get_child()
    obj.set_child(None)
    if bar:
        obj.set_titlebar(None)
    return bar or Gtk.HeaderBar(), child


def _is_dialog(obj):
    """One of Libadwaita or libadapta, which is no window itself"""
    return hasattr(obj, "force_close") and not isinstance(obj, Gtk.Window)


def _get_wanted_size(obj):
    if isinstance(obj, Gtk.Window):
        return obj.get_default_size()
    if hasattr(obj, "get_content_width"):
        return obj.get_content_width(), obj.get_content_height()
    return -1, -1


def _settle():
    context = GLib.MainContext.default()
    for _step in range(STEPS):
        while context.pending():
            context.iteration(False)
        time.sleep(0.005)


def _get_children(widget):
    if not GTK4:
        return widget.get_children() if isinstance(widget, Gtk.Container) else []
    children, child = [], widget.get_first_child()
    while child:
        children.append(child)
        child = child.get_next_sibling()
    return children


def _get_scrolled(widget):
    """What scrolls in a widget, without what is in it"""
    if isinstance(widget, Gtk.ScrolledWindow):
        return [widget]
    return [found for child in _get_children(widget) for found in _get_scrolled(child)]


def _make_active(window):
    """The desktop can say that a window is not the active one, at any time, and then its bars are pale"""
    for _step in range(STEPS):
        if not window.get_state_flags() & Gtk.StateFlags.BACKDROP:
            return
        window.unset_state_flags(Gtk.StateFlags.BACKDROP)
        _settle()


def _allocate(window, width, height):
    # GTK would go back to the size it had before
    window.set_default_size(width, height)
    for _step in range(3):
        window.allocate(width, height, -1, None)
        _settle()


def _get_scrolled_size(obj, get_size):
    """A good size for something which scrolls and is in no window, None if it does not. get_size measures it"""
    scrolled = [] if isinstance(obj, (Gtk.Window, Gtk.Popover)) or _is_dialog(obj) else _get_scrolled(obj)
    if not scrolled:
        return None
    before = [(s, s.get_propagate_natural_width(), s.get_propagate_natural_height()) for s in scrolled]
    for widget, _width, _height in before:
        widget.set_propagate_natural_width(True)
        widget.set_propagate_natural_height(True)
    size = get_size()
    for widget, width, height in before:
        widget.set_propagate_natural_width(width)
        widget.set_propagate_natural_height(height)
    return [min(max(value, smallest), largest) for value, (smallest, largest) in zip(size, SCROLLED_SIZES)]


def _get_size(window, wanted):
    size = []
    for orientation, value in zip([Gtk.Orientation.HORIZONTAL, Gtk.Orientation.VERTICAL], wanted):
        minimum, natural = window.measure(orientation, size[0] if size else -1)[:2]
        size.append(max(value, minimum) if value > 0 else natural)
    return size


def _find_sheet(dialog):
    """The frame around the contents of a dialog, None if it has none"""
    sheet = dialog.get_child()
    while sheet and sheet is not dialog and sheet.get_css_name() != "sheet":
        sheet = sheet.get_parent()
    return None if sheet is dialog else sheet


def _open_dialog(dialog, size):
    """Shows a dialog in a window of a size and returns the window and the area of the dialog in it"""
    if dialog.get_child() is None:
        return None
    name = next(kind.__gtype__.name for kind in type(dialog).__mro__ if kind.__gtype__.name in ["AdwDialog", "AdapDialog"])
    window = HIDDEN[f"MrgHidden{name.replace('Dialog', 'Window')}"](content=Gtk.Box())
    size = [value or room for value, room in zip(size, ROOM)]
    window.set_default_size(*size)
    _show_hidden(window)
    dialog.present(window)

    # Its frame opens when the window is on screen, and is another one in a narrow window
    for _step in range(4):
        _allocate(window, *size)
        sheet = _find_sheet(dialog)
        if sheet is None or sheet.get_parent().get_property("open"):
            break
        sheet.get_parent().set_property("open", True)
    _valid, area = (sheet or dialog).compute_bounds(window)
    return window, [area.origin.x, area.origin.y, area.size.width, area.size.height]


def _draw_gtk4(obj, size):
    if _is_dialog(obj):
        window, area = _open_dialog(obj, size) or (None, None)
        return (*_render(window, area), window, area) if window else None

    wanted = [value or own for own, value in zip(_get_wanted_size(obj), size)]
    if obj.__gtype__.name.startswith("MrgHidden"):
        window = obj
        if hasattr(window, "get_content") and window.get_content() is None:
            return None
    else:
        bar, child = _take_apart(obj)
        if child is None and bar is None:
            return None
        # An invisible one keeps GTK from adding its own
        window = HIDDEN["MrgHiddenWindow"](titlebar=bar or Gtk.Box(visible=False), child=child)
        if isinstance(obj, Gtk.Window):
            window.set_title(obj.get_title() or "")
            for name in obj.get_css_classes():
                window.add_css_class(name)
    _show_hidden(window)
    # A border for desktops which do not draw shadows
    window.remove_css_class("solid-csd")

    if min(wanted) <= 0 and (good := _get_scrolled_size(obj, lambda: _get_size(window, wanted))):
        wanted = [value if value > 0 else good_value for value, good_value in zip(wanted, good)]
    width, height = _get_size(window, wanted)
    _allocate(window, width, height)
    area = [0, 0, width, height]
    return *_render(window, area), window, area


def _render(window, area):
    """The width, height and PNG of an area of a window"""
    from gi.repository import Graphene, Gsk

    _make_active(window)
    x, y, width, height = area
    scale = min(1, MAX_SIZE / max(width, height, 1))
    snapshot = Gtk.Snapshot()
    snapshot.scale(scale, scale)
    snapshot.translate(Graphene.Point().init(-x, -y))
    snapshot.render_background(window.get_style_context(), 0, 0, window.get_width(), window.get_height())
    Gtk.Window.do_snapshot(window, snapshot)

    renderer = Gsk.CairoRenderer()
    renderer.realize_for_display(Gdk.Display.get_default())
    visible = Graphene.Rect().init(0, 0, round(width * scale), round(height * scale))
    texture = renderer.render_texture(snapshot.to_node(), visible)
    renderer.unrealize()
    return round(width), round(height), texture.save_to_png_bytes().get_data()


def _draw_gtk3(obj, size):
    import cairo

    wanted = [value or own for own, value in zip(_get_wanted_size(obj), size)]
    bar, child = _take_apart(obj)
    if child is None and bar is None:
        return None

    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, visible=True)
    if bar:
        box.pack_start(bar, False, False, 0)
    if child:
        box.pack_start(child, True, True, 0)
    window = Gtk.OffscreenWindow()
    window.add(box)
    if min(wanted) <= 0 and (good := _get_scrolled_size(obj, lambda: [
        box.get_preferred_width()[1], box.get_preferred_height()[1]
    ])):
        wanted = [value if value > 0 else good_value for value, good_value in zip(wanted, good)]
    window.set_size_request(*wanted)
    window.show()
    _settle()
    _make_active(window)

    surface = window.get_surface()
    width, height = window.get_allocated_width(), window.get_allocated_height()
    scale = min(1, MAX_SIZE / max(width, height, 1))
    copy = cairo.ImageSurface(cairo.FORMAT_ARGB32, round(width * scale), round(height * scale))
    context = cairo.Context(copy)
    context.scale(scale, scale)
    context.set_source_surface(surface, 0, 0)
    context.paint()
    data = io.BytesIO()
    copy.write_to_png(data)
    return width, height, data.getvalue(), window, [0, 0, width, height]


def _is_transparent(widget, window, known):
    """
    If nothing of it can be seen because it, or something around it, has an opacity of 0. That is how styles hide what
    is only shown under the pointer. known is what was found for others in the same window.
    """
    parent = widget.get_parent()
    if parent is None or widget is window:
        return False
    if widget not in known:
        if GTK4:
            # The one of the styles can not be asked for, but then nothing is drawn
            snapshot = Gtk.Snapshot()
            parent.snapshot_child(widget, snapshot)
            is_transparent = snapshot.to_node() is None
        else:
            opacity = widget.get_style_context().get_property("opacity", widget.get_state_flags())
            is_transparent = opacity * widget.get_opacity() == 0
        known[widget] = is_transparent or _is_transparent(parent, window, known)
    return known[widget]


def _measure(builder, window, picture_area):
    """Where everything is in the picture of a window, and how large its text is"""
    elements, known = {}, {}
    for obj in builder.get_objects():
        name = Gtk.Buildable.get_buildable_id(obj) if GTK4 and isinstance(obj, Gtk.Buildable) else None
        name = name or (Gtk.Buildable.get_name(obj) if not GTK4 and isinstance(obj, Gtk.Buildable) else None)
        if not name or not isinstance(obj, Gtk.Widget) or not obj.get_mapped():
            continue
        if GTK4:
            valid, rect = obj.compute_bounds(window)
            area = [rect.origin.x, rect.origin.y, rect.size.width, rect.size.height] if valid else None
        else:
            position = obj.translate_coordinates(window, 0, 0)
            area = [*position, obj.get_allocated_width(), obj.get_allocated_height()] if position else None
        if area is None:
            continue
        area[0] -= picture_area[0]
        area[1] -= picture_area[1]

        font = obj.get_pango_context().get_font_description()
        size = font.get_size() / Pango.SCALE
        if not font.get_size_is_absolute():
            size = size * 96 / 72
        color = obj.get_color() if GTK4 else obj.get_style_context().get_color(obj.get_state_flags())
        elements[name] = {
            "area": area, "size": size, "bold": int(font.get_weight()) >= 700, "sensitive": obj.is_sensitive(),
            "color": color.to_string(), "transparent": _is_transparent(obj, window, known),
        }
    return elements


def draw(xml, windows, dirname=None, css=(), libraries=(), stand_ins=(), icon_paths=(), icon_resources=(), scheme="light",
         measure=False, size=(None, None)):
    """
    windows are the names in xml of what to draw. Returns a list of pictures, and the icons which are not there. size is
    a width and a height for the windows, None stands for their own.
    """
    utils.change_directory(dirname)

    # Nothing moves in a picture, and dialogs are open at once
    Gtk.Settings.get_default().props.gtk_enable_animations = False
    _load_libraries(libraries, scheme, {node.get("class") or "" for node in ElementTree.fromstring(xml).iter("object")})
    add_stand_ins(stand_ins)
    if GTK4:
        xml = _hide_windows(xml)
    _add_styles(css, icon_paths, icon_resources)

    builder = Gtk.Builder()
    builder.add_from_string(xml)
    # Before the windows are taken apart
    names = [node.get("id") for node in ElementTree.fromstring(xml).iter("object") if node.get("id")]
    missing_icons = _get_missing_icons(builder, names)

    # They are for the designer
    for obj in builder.get_objects():
        if isinstance(obj, MrgPlaceholder):
            obj.set_visible(False)

    pictures = []
    for name in windows:
        obj = builder.get_object(name)
        if not isinstance(obj, Gtk.Widget):
            continue
        picture = _draw_gtk4(obj, size) if GTK4 else _draw_gtk3(obj, size)
        if picture:
            width, height, png, window, area = picture
            pictures.append({"name": name, "width": width, "height": height, "png": base64.b64encode(png).decode()})
            if measure:
                pictures[-1]["elements"] = _measure(builder, window, area)
    return pictures, missing_icons


def main():
    """Reads the arguments of draw() as JSON and writes the pictures the same way"""
    # Libraries can print anything
    output = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)

    if Gdk.Display.get_default() is None:
        result = {"error": "no-display"}
    else:
        try:
            pictures, missing_icons = draw(**json.load(sys.stdin))
            result = {"pictures": pictures, "missing_icons": missing_icons}
        except Exception as e:
            result = {"error": f"{type(e).__name__}: {e}"}

    json.dump(result, output)
    output.flush()
    # The windows are half there, closing them properly has no use
    os._exit(0)
