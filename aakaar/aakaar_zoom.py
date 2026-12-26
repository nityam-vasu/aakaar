#
# Aakaar - Show a widget larger or smaller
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

from gi.repository import Graphene, GObject, Gsk, Gtk

ZOOM_LEVELS = [0.25, 0.33, 0.5, 0.67, 0.75, 0.9, 1.0, 1.25, 1.5, 2.0, 3.0]


def get_next_zoom(zoom, larger):
    """The closest level which is larger or smaller"""
    if larger:
        return next((level for level in ZOOM_LEVELS if level > zoom + 0.01), ZOOM_LEVELS[-1])
    return next((level for level in reversed(ZOOM_LEVELS) if level < zoom - 0.01), ZOOM_LEVELS[0])


class AakaarZoom(Gtk.Widget, Gtk.Scrollable):
    """The child has the space there would be at 100 %, what happens on it has the right place by itself"""

    __gtype_name__ = "AakaarZoom"

    hadjustment = GObject.Property(type=Gtk.Adjustment)
    vadjustment = GObject.Property(type=Gtk.Adjustment)
    hscroll_policy = GObject.Property(type=Gtk.ScrollablePolicy, default=Gtk.ScrollablePolicy.MINIMUM)
    vscroll_policy = GObject.Property(type=Gtk.ScrollablePolicy, default=Gtk.ScrollablePolicy.MINIMUM)

    def __init__(self, **kwargs):
        self.__child = None
        self.__bindings = []
        self.__zoom = 1.0
        super().__init__(overflow=Gtk.Overflow.HIDDEN, **kwargs)

    @GObject.Property(type=Gtk.Widget)
    def child(self):
        return self.__child

    @child.setter
    def _set_child(self, child):
        for binding in self.__bindings:
            binding.unbind()
        if self.__child:
            self.__child.unparent()

        self.__child, self.__bindings = child, []
        if child is None:
            return

        child.set_parent(self)
        if isinstance(child, Gtk.Scrollable):
            for prop in ["hadjustment", "vadjustment"]:
                self.__bindings.append(self.bind_property(prop, child, prop, GObject.BindingFlags.SYNC_CREATE))

    @GObject.Property(type=float, default=1.0)
    def zoom(self):
        return self.__zoom

    @zoom.setter
    def _set_zoom(self, zoom):
        zoom = min(max(zoom, ZOOM_LEVELS[0]), ZOOM_LEVELS[-1])
        if zoom != self.__zoom:
            self.__zoom = zoom
            self.queue_resize()

    def do_get_request_mode(self):
        return Gtk.SizeRequestMode.CONSTANT_SIZE

    def do_measure(self, orientation, for_size):
        if self.__child is None:
            return 0, 0, -1, -1
        minimum, natural, _minimum_baseline, _natural_baseline = self.__child.measure(orientation, -1)
        return round(minimum * self.__zoom), round(natural * self.__zoom), -1, -1

    def do_size_allocate(self, width, height, baseline):
        if self.__child is None:
            return
        if self.__zoom == 1:
            # Without a transform the desktop can show it directly
            self.__child.allocate(width, height, baseline, None)
            return
        minimum_width, minimum_height = (
            self.__child.measure(orientation, -1)[0] for orientation in (Gtk.Orientation.HORIZONTAL, Gtk.Orientation.VERTICAL)
        )
        self.__child.allocate(
            max(minimum_width, round(width / self.__zoom)),
            max(minimum_height, round(height / self.__zoom)),
            -1,
            Gsk.Transform().scale(self.__zoom, self.__zoom),
        )

    def do_snapshot(self, snapshot):
        if self.__child is None:
            return
        snapshot.push_clip(Graphene.Rect().init(0, 0, self.get_width(), self.get_height()))
        self.snapshot_child(self.__child, snapshot)
        snapshot.pop()

    def do_dispose(self):
        if self.__child:
            self.child = None
        Gtk.Widget.do_dispose(self)


Gtk.WidgetClass.set_css_name(AakaarZoom, "zoom")
