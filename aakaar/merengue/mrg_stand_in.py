#
# Stand-ins for elements of libraries which are not installed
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
"""
Aakaar does not need every library to design with it: a terminal is empty and a map is blank until the application fills
them. A type which has the name and the properties of the real one is enough to load the screen, and shows a box with what
it is.
"""

from gi.repository import GObject, Gdk, Gtk

from merengue import getLogger

logger = getLogger(__name__)

GTK4 = Gtk.MAJOR_VERSION == 4

CSS = """
MrgStandIn {
  background-color: alpha(currentColor, 0.07);
  box-shadow: inset 0 0 0 1px alpha(currentColor, 0.25);
}

MrgStandIn > .stand-in-note {
  padding: 6px;
}
"""

READWRITE = GObject.ParamFlags.READWRITE
BIGGEST = 1.7976931348623157e+308
# Everything else is a text, which takes whatever is in the file
NUMBERS = {
    "gint": (GObject.TYPE_INT, -2**31, 2**31 - 1, 0),
    "guint": (GObject.TYPE_UINT, 0, 2**32 - 1, 0),
    "glong": (GObject.TYPE_INT64, -2**63, 2**63 - 1, 0),
    "gulong": (GObject.TYPE_UINT64, 0, 2**64 - 1, 0),
    "gint64": (GObject.TYPE_INT64, -2**63, 2**63 - 1, 0),
    "guint64": (GObject.TYPE_UINT64, 0, 2**64 - 1, 0),
    "gfloat": (GObject.TYPE_DOUBLE, -BIGGEST, BIGGEST, 0.0),
    "gdouble": (GObject.TYPE_DOUBLE, -BIGGEST, BIGGEST, 0.0),
}

_has_style = False


def _get_property(self, pspec):
    return self.__dict__.get("stand_in_values", {}).get(pspec.name, getattr(pspec, "default_value", None))


def _set_property(self, pspec, value):
    values = self.__dict__.setdefault("stand_in_values", {})
    if pspec.name == "child" and isinstance(self, MrgStandIn):
        self.replace_child(values.get("child"), value)
    values[pspec.name] = value


class MrgStandIn(Gtk.Box):
    __gtype_name__ = "MrgStandIn"

    title = ""
    icon_name = "application-x-addon-symbolic"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # The only child gets all of the room, without asking for more of it as expanding would do
        self.props.orientation = Gtk.Orientation.VERTICAL
        self.props.homogeneous = True

        self.note = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=6, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER, visible=True
        )
        self.note.get_style_context().add_class("stand-in-note")
        label = Gtk.Label(label=self.title, visible=True)
        if GTK4:
            icon = Gtk.Image(icon_name=self.icon_name, pixel_size=32)
            # It can always be smaller than its name
            label.props.ellipsize = 3
        else:
            icon = Gtk.Image(icon_name=self.icon_name, pixel_size=32, visible=True)
        for widget in (icon, label):
            self.note.add(widget) if not GTK4 else self.note.append(widget)
        self.add(self.note) if not GTK4 else self.append(self.note)

    def replace_child(self, old, new):
        if old and old.get_parent() is self:
            self.remove(old)
        if new:
            self.add(new) if not GTK4 else self.append(new)
        self.note.set_visible(new is None)


Gtk.WidgetClass.set_css_name(MrgStandIn, "MrgStandIn")


class MrgStandInScrollable(MrgStandIn, Gtk.Scrollable):
    """Scroll areas put a frame of their own around what can not scroll"""
    __gtype_name__ = "MrgStandInScrollable"

    __gproperties__ = {
        "hadjustment": (Gtk.Adjustment, "hadjustment", "", READWRITE),
        "vadjustment": (Gtk.Adjustment, "vadjustment", "", READWRITE),
        "hscroll-policy": (Gtk.ScrollablePolicy, "hscroll-policy", "", Gtk.ScrollablePolicy.MINIMUM, READWRITE),
        "vscroll-policy": (Gtk.ScrollablePolicy, "vscroll-policy", "", Gtk.ScrollablePolicy.MINIMUM, READWRITE),
    }

    do_get_property = _get_property
    do_set_property = _set_property


def _find_type(name):
    try:
        return GObject.type_from_name(name)
    except RuntimeError:
        return None


def _get_definition(property_id, type_id, is_object):
    """What __gproperties__ wants"""
    start = (property_id, "")
    if is_object:
        gtype = _find_type(type_id)
        if gtype is None or not gtype.is_a(GObject.TYPE_OBJECT):
            gtype = GObject.TYPE_OBJECT
        return (gtype, *start, READWRITE)
    if type_id == "gboolean":
        return (GObject.TYPE_BOOLEAN, *start, False, READWRITE)
    if type_id in NUMBERS:
        gtype, *limits = NUMBERS[type_id]
        return (gtype, *start, *limits, READWRITE)
    return (GObject.TYPE_STRING, *start, None, READWRITE)


def _add_style():
    global _has_style
    if _has_style:
        return
    _has_style = True

    provider = Gtk.CssProvider()
    if GTK4:
        provider.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_FALLBACK)
    else:
        provider.load_from_data(CSS.encode())
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_FALLBACK)


def add_stand_ins(stand_ins):
    """
    Make the types which are not there. stand_ins comes from AakaarLibraryInfo.get_stand_ins(), parents are before the
    types made from them. Returns the ones which can be seen.
    """
    widgets = []
    for data in stand_ins:
        name = data["type_id"]
        # The library is there after all
        if _find_type(name):
            continue

        parent = _find_type(data["parent_id"])
        base = parent.pytype if parent else None
        if data["is_widget"] and (base is None or not issubclass(base, Gtk.Widget) or base is Gtk.Widget):
            base = MrgStandInScrollable if data["is_scrollable"] else MrgStandIn
        elif base is None:
            base = GObject.Object

        known = {pspec.name for pspec in base.list_properties()}
        try:
            kind = type(name, (base,), {
                "__gtype_name__": name,
                "__gproperties__": {
                    property_id: _get_definition(property_id, type_id, is_object)
                    for property_id, type_id, is_object in data["properties"] if property_id not in known
                },
                "do_get_property": _get_property,
                "do_set_property": _set_property,
                "title": data["title"],
                "icon_name": data["icon_name"],
            })
        except Exception as e:
            logger.warning(f"No stand-in for {name}: {e}")
            continue

        if issubclass(kind, Gtk.Widget):
            _add_style()
            widgets.append(kind)
    return widgets
