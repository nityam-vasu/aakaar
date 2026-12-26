#
# Aakaar - Save something as a template, and add a screen from one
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

from gi.repository import Adw, GObject, Gtk

from aakaar import _
from aakaar import aakaar_own_templates as own
from aakaar.aakaar_plain_names import get_object_name
from aakaar.aakaar_starters import get_starters


def ask_to_remove(parent, name, text, callback):
    dialog = Adw.AlertDialog(heading=_("Delete the template “{name}”?").format(name=name), body=text)
    dialog.add_response("cancel", _("Cancel"))
    dialog.add_response("accept", _("Delete"))
    dialog.set_response_appearance("accept", Adw.ResponseAppearance.DESTRUCTIVE)
    dialog.connect("response", lambda d, response: callback() if response == "accept" else None)
    dialog.present(parent)
    return dialog


def create_remove_button(name, callback):
    """In the corner of the card of something people saved themselves"""
    button = Gtk.Button(
        icon_name="user-trash-symbolic", tooltip_text=_("Delete this template"), css_classes=["flat", "circular", "corner"],
        halign=Gtk.Align.END, valign=Gtk.Align.START
    )
    button.update_property([Gtk.AccessibleProperty.LABEL], [_("Delete {name}").format(name=name)])
    button.connect("clicked", lambda b: callback())
    return button


def create_starter_card(starter, on_clicked, on_removed):
    """on_removed is called after an own template was deleted"""
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_top=12, margin_bottom=12, width_request=132)
    box.append(Gtk.Image(icon_name=starter.icon_name, pixel_size=32, margin_bottom=6))
    box.append(Gtk.Label(label=starter.name, css_classes=["heading"], ellipsize="end", max_width_chars=16))
    box.append(Gtk.Label(
        label=starter.description, wrap=True, justify=Gtk.Justification.CENTER, max_width_chars=16,
        css_classes=["caption", "dim-label"],
    ))
    button = Gtk.Button(child=box, css_classes=["card"])
    button.starter = starter
    button.update_property([Gtk.AccessibleProperty.LABEL], [f"{starter.name}, {starter.description}"])
    button.connect("clicked", lambda b: on_clicked(starter))
    if not starter.is_own:
        return button

    def remove():
        for target_tk in starter.targets:
            own.remove(own.SCREENS, target_tk, starter.name)
        on_removed()

    overlay = Gtk.Overlay(child=button)
    overlay.starter = starter
    overlay.button = button
    text = _("What was made from it stays as it is.")
    overlay.remove_button = create_remove_button(
        starter.name, lambda: ask_to_remove(overlay.get_root(), starter.name, text, remove)
    )
    overlay.add_overlay(overlay.remove_button)
    return overlay


class AakaarAddScreenDialog(Adw.Dialog):
    """All the templates for this project"""

    __gtype_name__ = "AakaarAddScreenDialog"

    __gsignals__ = {
        "starter-selected": (GObject.SignalFlags.RUN_LAST, None, (str,)),
    }

    def __init__(self, project, **kwargs):
        super().__init__(title=_("Add a screen"), content_width=680, content_height=520, **kwargs)
        self.__project = project
        self.cards = Adw.WrapBox(
            child_spacing=12, line_spacing=12, justify=Adw.JustifyMode.FILL, justify_last_line=True, line_homogeneous=True,
            margin_top=12, margin_bottom=24, margin_start=24, margin_end=24, valign=Gtk.Align.START
        )
        view = Adw.ToolbarView(content=Gtk.ScrolledWindow(child=self.cards, hscrollbar_policy=Gtk.PolicyType.NEVER))
        view.add_top_bar(Adw.HeaderBar())
        self.set_child(view)
        self.__fill()

    def __fill(self):
        self.cards.remove_all()
        for starter in get_starters():
            if self.__project.target_tk in starter.targets:
                self.cards.append(create_starter_card(starter, self.__on_clicked, self.__fill))

    def __on_clicked(self, starter):
        self.close()
        self.emit("starter-selected", starter.id)


class AakaarSaveTemplateDialog(Adw.Dialog):
    """The screen which is shown, or only what is selected in it"""

    __gtype_name__ = "AakaarSaveTemplateDialog"

    __gsignals__ = {
        # own.SCREENS or own.PARTS and the name
        "template-saved": (GObject.SignalFlags.RUN_LAST, None, (str, str)),
    }

    def __init__(self, ui, obj=None, **kwargs):
        super().__init__(title=_("Save as template"), content_width=440, **kwargs)
        self.ui = ui
        self.object = obj

        group = Adw.PreferencesGroup()
        self.name_row = Adw.EntryRow(title=_("Name"), activates_default=True)
        self.name_row.connect("changed", lambda row: self.__update())
        group.add(self.name_row)

        self.what = Adw.PreferencesGroup(title=_("What to save"), visible=obj is not None)
        self.screen_button = Gtk.CheckButton(valign=Gtk.Align.CENTER)
        self.part_button = Gtk.CheckButton(valign=Gtk.Align.CENTER, group=self.screen_button)
        part = _("Only this: {name}").format(name=get_object_name(obj)) if obj else ""
        for button, title, subtitle in [
            (self.part_button, part, _("It is with the elements, under My parts")),
            (self.screen_button, _("The whole screen"), _("New screens and projects can start with it")),
        ]:
            row = Adw.ActionRow(title=title, subtitle=subtitle, use_markup=False, activatable_widget=button)
            row.add_prefix(button)
            self.what.add(row)
        (self.part_button if obj else self.screen_button).set_active(True)
        self.screen_button.connect("toggled", lambda button: self.__update())

        self.hint = Gtk.Label(wrap=True, xalign=0, css_classes=["dim-label", "caption"])
        self.save_button = Gtk.Button(halign=Gtk.Align.END, css_classes=["suggested-action"])
        self.save_button.connect("clicked", lambda button: self.save())

        box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=18, margin_top=6, margin_bottom=24, margin_start=24, margin_end=24
        )
        for widget in [group, self.what, self.hint, self.save_button]:
            box.append(widget)
        view = Adw.ToolbarView(content=box)
        view.add_top_bar(Adw.HeaderBar())
        self.set_child(view)
        self.set_default_widget(self.save_button)
        self.set_focus(self.name_row)
        self.__update()

    @property
    def kind(self):
        return own.SCREENS if self.screen_button.get_active() else own.PARTS

    def __update(self):
        name = self.name_row.get_text()
        problem = own.get_name_problem(name)
        exists = problem is None and own.exists(self.kind, self.ui.project.target_tk, name)
        self.save_button.set_sensitive(problem is None)
        self.save_button.set_label(_("Replace") if exists else _("Save"))
        # An empty field speaks for itself
        if problem and name:
            text = problem
        elif exists:
            text = _("There is a template with this name, it will be replaced.")
        else:
            text = _("Styles are not part of it, they belong to the project.")
        self.hint.set_label(text)

    def save(self):
        name, kind = self.name_row.get_text().strip(), self.kind
        if own.get_name_problem(name):
            return
        try:
            if kind == own.SCREENS:
                own.save_screen(self.ui, name)
            else:
                own.save_part(self.object, name)
        except OSError as e:
            self.hint.set_label(_("It could not be saved: {error}").format(error=e.strerror or e))
            return
        self.close()
        self.emit("template-saved", kind, name)
