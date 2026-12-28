# SPDX-FileCopyrightText: Aakaar developers
# SPDX-License-Identifier: LGPL-2.1-only
"""Before and after of a change: nothing may flash on the desktop, and the window must not stand still"""

import ctypes
import threading
import time

import pytest
from gi.repository import Gdk

from aakaar import AakaarProject
from aakaar.aakaar_compare import get_changes
from aakaar.aakaar_contents import AakaarContents
from aakaar.aakaar_picture import PictureError, get_pictures, prepare_pictures
from aakaar.aakaar_update import get_items
from aakaar.aakaar_version_picture import get_version_pictures
from aakaar.app import aakaar_changes_view
from aakaar.app.aakaar_changes_view import AakaarChangesView

from . import utils

DESIGNS = {
    "window": '<object class="GtkWindow" id="w"><property name="child"><object class="GtkLabel"><property name="label">{}'
              '</property></object></property></object>',
    "library": '<object class="AdwWindow" id="w"><property name="content"><object class="AdwToolbarView"><child type="top">'
               '<object class="AdwHeaderBar"/></child><property name="content"><object class="GtkLabel"><property name="label">'
               '{}</property></object></property></object></property></object>',
    "dialog": '<object class="AdwAlertDialog" id="w"><property name="heading">{}</property></object>',
}


class Attributes(ctypes.Structure):
    """XWindowAttributes"""

    _fields_ = [
        *[(name, ctypes.c_int) for name in ["x", "y", "width", "height", "border_width", "depth"]],
        ("visual", ctypes.c_void_p), ("root", ctypes.c_ulong), ("window_class", ctypes.c_int),
        *[(name, ctypes.c_int) for name in ["bit_gravity", "win_gravity", "backing_store"]],
        ("backing_planes", ctypes.c_ulong), ("backing_pixel", ctypes.c_ulong), ("save_under", ctypes.c_int),
        ("colormap", ctypes.c_ulong), ("map_installed", ctypes.c_int), ("map_state", ctypes.c_int),
        *[(name, ctypes.c_long) for name in ["all_event_masks", "your_event_mask", "do_not_propagate_mask"]],
        ("override_redirect", ctypes.c_int), ("screen", ctypes.c_void_p),
    ]


class Desktop:
    """Which windows can be seen"""

    def __init__(self):
        self.x11 = x11 = ctypes.CDLL("libX11.so.6")
        x11.XOpenDisplay.restype = ctypes.c_void_p
        x11.XDefaultRootWindow.restype = ctypes.c_ulong
        # A window can be gone before it is looked at
        self.handler = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)(lambda display, event: 0)
        x11.XSetErrorHandler(self.handler)
        self.display = ctypes.c_void_p(x11.XOpenDisplay(None))

    def get_visible(self):
        x11, found = self.x11, set()
        root, parent, n = ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_uint()
        windows = ctypes.POINTER(ctypes.c_ulong)()
        x11.XQueryTree(self.display, ctypes.c_ulong(x11.XDefaultRootWindow(self.display)), ctypes.byref(root),
                       ctypes.byref(parent), ctypes.byref(windows), ctypes.byref(n))
        for i in range(n.value):
            attributes = Attributes()
            if x11.XGetWindowAttributes(self.display, ctypes.c_ulong(windows[i]), ctypes.byref(attributes)):
                # IsViewable, and more than the tiny ones for messages between applications
                if attributes.map_state == 2 and attributes.width > 1:
                    found.add(windows[i])
        if n.value:
            x11.XFree(windows)
        return found


def create_project(path, kind="window", text="One"):
    filename = path / "app.aakaar"
    project = AakaarProject(target_tk="gtk-4.0", filename=str(filename))
    if kind != "window":
        project.library_info["libadwaita"].enabled = True
    ui_file = path / "main.ui"
    ui_file.write_text(f'<interface>{DESIGNS[kind].format(text)}</interface>')
    project.import_file(str(ui_file))
    project.save()
    return project


@pytest.mark.parametrize("kind", DESIGNS)
def test_nothing_flashes_on_the_desktop(tmp_path, kind):
    if not Gdk.Display.get_default().__gtype__.name.startswith("GdkX11"):
        pytest.skip("Only X11 can say which windows there are")
    project = create_project(tmp_path, kind)
    desktop, result = Desktop(), []
    before, seen = desktop.get_visible(), set()
    draw = prepare_pictures(project, project.get_ui_list()[0])
    thread = threading.Thread(target=lambda: result.append(draw()))
    thread.start()
    while thread.is_alive():
        seen |= desktop.get_visible()
        time.sleep(0.001)
    assert result and result[0][0][1] > 20
    assert seen <= before


def change_text(project, text):
    ui = project.get_ui_list()[0]
    for row in project.db.execute("SELECT object_id FROM object WHERE type_id='GtkLabel';").fetchall():
        project.get_object_by_id(ui.ui_id, row[0]).properties_dict["label"].value = text


def wait_for(condition, seconds=20):
    """Returns how long the main loop stood still at most"""
    end, longest = time.monotonic() + seconds, 0
    while not condition():
        assert time.monotonic() < end
        start = time.monotonic()
        utils.process_all_pending_gtk_events()
        longest = max(longest, time.monotonic() - start)
        time.sleep(0.002)
    return longest


def test_pictures_of_a_version(tmp_path):
    project = create_project(tmp_path)
    before = project.get_contents()
    change_text(project, "Something much longer than before")
    after = project.get_contents()
    key = ("ui", "main.ui")
    pictures = [get_version_pictures(project.filename, contents, key) for contents in [before, after]]
    assert [name for name, _data in pictures[0]] == ["w"] and pictures[0] != pictures[1]

    # The same as from the open project
    assert pictures[1][0][1] == get_pictures(project, project.get_ui_list()[0])[0][3]
    with pytest.raises(PictureError, match="KeyError"):
        get_version_pictures(project.filename, before, ("ui", "other.ui"))
    with pytest.raises(PictureError):
        get_version_pictures(project.filename, AakaarContents(b"nothing", {}), key)


def test_view_loads_in_the_background(tmp_path, monkeypatch):
    project = create_project(tmp_path)
    before = project.get_contents()
    change_text(project, "Two")
    after = project.get_contents()
    asked, go_on = [], threading.Event()

    def draw(filename, contents, key):
        asked.append((contents is before, key))
        assert threading.current_thread() is not threading.main_thread()
        go_on.wait(10)
        return get_version_pictures(filename, contents, key)

    monkeypatch.setattr(aakaar_changes_view, "get_version_pictures", draw)
    view = AakaarChangesView()
    changes = get_changes(before, after)
    view.show_changes(before, after, changes, project.filename)
    pages = [side.stack for side in view.sides.values()]
    wait_for(lambda: len(asked) == 2)
    assert [page.get_visible_child_name() for page in pages] == ["waiting"] * 2
    go_on.set()
    wait_for(lambda: [page.get_visible_child_name() for page in pages] == ["pictures"] * 2)

    # What was loaded is there at once
    view.list.unselect_all()
    view.list.select_row(view.list.get_row_at_index(0))
    assert [page.get_visible_child_name() for page in pages] == ["pictures"] * 2 and len(asked) == 2
    view.close()


def test_only_the_selected_one_is_loaded(tmp_path, monkeypatch):
    """Going through a long list with the arrow keys"""
    project = create_project(tmp_path)
    before = project.get_contents()
    for i in range(6):
        ui = project.add_ui(str(tmp_path / f"screen{i}.ui"))
        project.add_object(ui.ui_id, "GtkWindow", f"win{i}")
    middle = project.get_contents()
    for ui in project.get_ui_list()[1:]:
        project.get_object_by_name(ui.ui_id, ui.get_item(0).name).properties_dict["title"].value = "New"
    after = project.get_contents()
    assert before.get_parts().keys() < after.get_parts().keys()

    asked, go_on = [], threading.Event()

    def draw(filename, contents, key):
        asked.append(key[1])
        go_on.wait(10)
        raise PictureError(key[1])

    monkeypatch.setattr(aakaar_changes_view, "get_version_pictures", draw)
    view = AakaarChangesView()
    view.show_changes(middle, after, get_changes(middle, after),
                      project.filename)
    wait_for(lambda: len(asked) == 2)
    rows = view.get_rows()
    assert len(rows) == 6
    for row in rows[1:]:
        view.list.select_row(row)
    go_on.set()
    side = view.sides["after"]
    wait_for(lambda: side.stack.get_visible_child_name() == "message" and rows[-1].change.key[1] in side.message.get_label())
    assert set(asked) == {rows[0].change.key[1], rows[-1].change.key[1]} and len(asked) == 4

    # One which was left out is loaded once somebody stays on it
    view.list.select_row(rows[3])
    wait_for(lambda: rows[3].change.key[1] in side.message.get_label())
    view.close()


def test_references_after_loading(tmp_path):
    """What a file says by name are elements afterwards: owners of bindings, models and other data"""
    (tmp_path / "main.ui").write_text('''<interface>
  <object class="GtkBox" id="box">
    <child><object class="GtkToggleButton" id="button"/></child>
    <child><object class="GtkLabel" id="label">
      <property name="visible" bind-source="button" bind-property="active" bind-flags="sync-create"/>
      <property name="sensitive" bind-source="button" bind-property="visible"/>
    </object></child>
  </object>
  <object class="GtkSizeGroup" id="group"><widgets><widget name="button"/><widget name="label"/></widgets></object>
</interface>''')
    project = AakaarProject(target_tk="gtk-4.0", filename=str(tmp_path / "app.aakaar"))
    ui = project.import_file(str(tmp_path / "main.ui"))[0]
    rows = project.db.execute(
        "SELECT property_id, bind_source_id, bind_owner_id, bind_property_id FROM object_property "
        "WHERE bind_property_id IS NOT NULL ORDER BY property_id;"
    ).fetchall()
    button = project.get_object_by_name(ui.ui_id, "button").object_id
    assert [tuple(row) for row in rows] == [
        ("sensitive", button, "GtkWidget", "visible"), ("visible", button, "GtkToggleButton", "active")
    ]
    text = project.db.tostring(ui.ui_id)
    text = text if isinstance(text, str) else text.decode()
    assert text.count('bind-source="button"') == 2 and '<widget name="button"/>' in text and '<widget name="label"/>' in text
    assert get_items(project)
