#
# Rows of a form with plain names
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

from gi.repository import Gtk


def name_controls(widget, name):
    """
    Tell screen readers what widget is for. The label next to it is not enough, and
    the keyboard goes to the controls inside of the ones made of more parts
    """
    controls = (Gtk.Entry, Gtk.SearchEntry, Gtk.SpinButton, Gtk.Switch, Gtk.DropDown, Gtk.ComboBox, Gtk.TextView)
    if isinstance(widget, controls):
        widget.update_property([Gtk.AccessibleProperty.LABEL], [name])
        if not isinstance(widget, Gtk.ComboBox):
            return
    elif isinstance(widget, Gtk.ColorDialogButton):
        # The keyboard goes to the button in it
        widget.get_first_child().update_property([Gtk.AccessibleProperty.LABEL], [name])
        return
    elif isinstance(widget, Gtk.ToggleButton) and widget.get_ancestor(Gtk.ComboBox):
        # What has the focus in it
        widget.update_property([Gtk.AccessibleProperty.LABEL], [name])
        return

    child = widget.get_first_child()
    while child:
        name_controls(child, name)
        child = child.get_next_sibling()


def create_hint(text):
    return Gtk.Label(label=text, xalign=0, wrap=True, css_classes=["caption", "dim-label"])


def create_field(title, widget, hint=None):
    """The name above the control, and what it is for below"""
    label = Gtk.Label(label=title, xalign=0, mnemonic_widget=widget)
    widget.update_property([Gtk.AccessibleProperty.LABEL], [title])
    name_controls(widget, title)

    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
    box.append(label)
    box.append(widget)
    if hint:
        box.append(create_hint(hint))
    return box


def create_switch_row(title, switch, hint=None):
    """The name and what it is for next to the switch"""
    switch.props.valign = Gtk.Align.CENTER
    switch.props.halign = Gtk.Align.END
    switch.update_property([Gtk.AccessibleProperty.LABEL], [title])

    labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
    labels.append(Gtk.Label(label=title, xalign=0, wrap=True))
    if hint:
        labels.append(create_hint(hint))

    box = Gtk.Box(spacing=6)
    box.append(labels)
    box.append(switch)
    return box


def create_section(title, *widgets, **kwargs):
    """Things that are seldom needed, closed until asked for"""
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=6)
    for widget in widgets:
        box.append(widget)
    return Gtk.Expander(label=title, child=box, **kwargs)
