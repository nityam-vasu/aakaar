#!/usr/bin/pytest
#
# Tests of moving elements and putting them in a row, column or card
#
# SPDX-License-Identifier: LGPL-2.1-only
#
import pytest

from aakaar import AakaarProject
from aakaar.aakaar_look import get_style_classes
from aakaar.aakaar_placement import is_in_a_row, move_elements, step_elements, wrap_elements


@pytest.fixture(params=["gtk-4.0", "gtk+-3.0"])
def project(request, tmp_path):
    project = AakaarProject(target_tk=request.param, filename=str(tmp_path / "app.aakaar"))
    ui = project.add_ui("app.ui")
    window = project.add_object(ui.ui_id, "GtkWindow", "window")
    box = project.add_object(ui.ui_id, "GtkBox", "box", window.object_id)
    box.properties_dict["orientation"].value = "vertical"
    for name in ["a", "b", "c", "d"]:
        project.add_object(ui.ui_id, "GtkButton", name, box.object_id)
    row = project.add_object(ui.ui_id, "GtkBox", "row", box.object_id)
    project.add_object(ui.ui_id, "GtkLabel", "x", row.object_id)
    return project


def get(project, *names):
    objects = [project.get_object_by_name(1, name) for name in names]
    return objects[0] if len(objects) == 1 else objects


def order(parent):
    children = [parent.get_item(i) for i in range(parent.n_items)]
    # The list and the data have to agree
    assert [child.position for child in children] == list(range(len(children)))
    return " ".join(child.name or child.type_id for child in children)


def code(project):
    return project.db.tostring(1)


class check_undo:
    """What is done in it is one step"""

    def __init__(self, project):
        self.project = project

    def __enter__(self):
        self.before, self.index = code(self.project), self.project.history_index

    def __exit__(self, *error):
        if error[0]:
            return
        after = code(self.project)
        assert after != self.before
        self.project.undo()
        assert code(self.project) == self.before and self.project.history_index == self.index
        self.project.redo()
        assert code(self.project) == after


def test_move_in_the_same_box(project):
    box = get(project, "box")
    for names, target, side, result in [
        ("a", "c", "after", "b c a d row"), ("a", "b", "before", "a b c d row"), ("d", "a", "before", "d a b c row"),
        ("a c", "row", "after", "d b row a c"), ("a c", "d", "before", "a c d b row"), ("a d", "b", "after", "c b a d row"),
    ]:
        with check_undo(project):
            objects = [get(project, name) for name in names.split()]
            assert move_elements(project, objects, get(project, target), side) == objects
        assert order(box) == result, (names, target, side)


def test_move_somewhere_else(project):
    box, row, a, b, x = get(project, "box", "row", "a", "b", "x")
    with check_undo(project):
        assert move_elements(project, [b, a], x, "before") == [a, b]
        assert project.get_selection() == [a, b]
    assert order(row) == "a b x" and order(box) == "c d row"
    with check_undo(project):
        assert move_elements(project, [a], box)
    assert order(box) == "c d row a"

    # Not into itself, and it does not leave an empty step
    index, before = project.history_index, code(project)
    assert move_elements(project, [row], x, "after") == [] and move_elements(project, [row], row) == []
    assert move_elements(project, [get(project, "window")], a, "after") == []
    # What is in another one comes with it
    assert project.history_index == index and code(project) == before
    with check_undo(project):
        assert move_elements(project, [x, row], get(project, "c"), "before") == [row]
    assert order(row) == "b x" and order(box) == "row c d a"

    # Nothing changes, there is nothing to undo
    index = project.history_index
    move_elements(project, [row], get(project, "c"), "before")
    assert project.history_index == index


def test_make_room(project):
    """A frame only has room for one"""
    box, a, b = get(project, "box", "a", "b")
    frame = project.add_object(1, "GtkFrame", "frame", box.object_id)
    with check_undo(project):
        assert move_elements(project, [a], frame) == [a]
    assert a.parent is frame
    with check_undo(project):
        assert move_elements(project, [b], a, "after") == [b]
    column = a.parent
    assert column.type_id == "GtkBox" and column.parent is frame and order(column) == "a b"
    assert column.properties_dict["orientation"].value == "vertical"


def test_move_out_of_a_property(project):
    if project.target_tk != "gtk-4.0":
        pytest.skip("Only GTK 4 has them")
    box, a = get(project, "box", "a")
    frame = project.add_object(1, "GtkFrame", "frame", box.object_id)
    label = project.add_object(1, "GtkLabel", "inside", frame.object_id, inline_property="child")
    assert label.inline_property_id == "child"
    with check_undo(project):
        assert move_elements(project, [label], a, "before") == [label]
    # It is only there once, it was also left in the frame
    assert code(project).count('id="inside"') == 1 and label.inline_property_id is None
    assert order(box).startswith("inside a")
    # The same in the list of layers and for agents
    project.undo()
    with check_undo(project):
        label.parent_id = box.object_id
    assert code(project).count('id="inside"') == 1


def test_grid(project):
    box, a, b, c = get(project, "box", "a", "b", "c")
    grid = project.add_object(1, "GtkGrid", "grid", box.object_id)
    column, row = ("column", "row") if project.target_tk == "gtk-4.0" else ("left-attach", "top-attach")

    def cell(obj):
        return int(obj.layout_dict[column].value or 0), int(obj.layout_dict[row].value or 0)

    with check_undo(project):
        assert move_elements(project, [a], grid, place={"position": 5, "child_type": None, "layout": {column: 2, row: 1}})
    assert a.parent is grid and cell(a) == (2, 1)
    with check_undo(project):
        assert move_elements(project, [b, c], grid) == [b, c]
    assert len({cell(obj) for obj in [a, b, c]}) == 3
    cells = cell(a), cell(b)
    with check_undo(project):
        assert move_elements(project, [a], b, "before")
    assert (cell(b), cell(a)) == cells
    with check_undo(project):
        assert move_elements(project, [a], grid, place={"position": 5, "child_type": None, "layout": {column: 3, row: 3}})
    assert cell(a) == (3, 3)
    # Out of the grid nothing of it is left
    with check_undo(project):
        assert move_elements(project, [a], get(project, "d"), "before")
    assert order(box) == "a d row grid"


def test_rows_stay_in_lists(project):
    box, a = get(project, "box", "a")
    one = project.add_object(1, "GtkListBox", "one", box.object_id)
    two = project.add_object(1, "GtkListBox", "two", box.object_id)
    r1, r2 = [project.add_object(1, "GtkListBoxRow", name, one.object_id) for name in ["r1", "r2"]]
    assert move_elements(project, [r1], a, "after") == [] and move_elements(project, [r1], box) == []
    with check_undo(project):
        assert move_elements(project, [r1], two) == [r1]
    with check_undo(project):
        assert move_elements(project, [r2], r1, "before") == [r2]
    assert order(two) == "r2 r1"


def test_step(project):
    box, a, b, c, d, row = get(project, "box", "a", "b", "c", "d", "row")
    assert not step_elements(project, [a], -1) and not step_elements(project, [row], 1)
    with check_undo(project):
        assert step_elements(project, [a], 1)
    assert order(box) == "b a c d row"
    with check_undo(project):
        assert step_elements(project, [c, d], -1)
    assert order(box) == "b c d a row"
    assert not step_elements(project, [c, get(project, "x")], 1)


def test_direction(project):
    assert not is_in_a_row(get(project, "box")) and is_in_a_row(get(project, "row"))
    assert is_in_a_row(project.add_object(1, "GtkHeaderBar", None, get(project, "window").object_id, child_type="titlebar"))


@pytest.mark.parametrize("kind", ["row", "column", "card"])
def test_wrap(project, kind):
    box, a, b, c, x = get(project, "box", "a", "b", "c", "x")
    with check_undo(project):
        outer = wrap_elements(project, [c, b], kind)
        assert project.get_selection() == [outer] and outer.parent is box
    # Undo and redo make new ones
    inner = b.parent
    outer = inner.parent if kind == "card" else inner
    assert outer.parent is box and order(box).split()[0] == "a"
    assert order(inner) == "b c" and inner.type_id == "GtkBox"
    assert (inner.properties_dict["orientation"].value or "horizontal") == ("horizontal" if kind == "row" else "vertical")
    if kind == "card":
        assert outer.type_id == "GtkFrame" and inner.parent is outer and inner.properties_dict["margin-top"].value == "12"
    else:
        assert inner is outer
    assert wrap_elements(project, [a, x], kind) is None and wrap_elements(project, [get(project, "window")], kind) is None


def test_wrap_in_a_property_and_grid(project):
    box = get(project, "box")
    grid = project.add_object(1, "GtkGrid", "grid", box.object_id)
    first = project.add_object(1, "GtkLabel", "first", grid.object_id)
    second = project.add_object(1, "GtkLabel", "second", grid.object_id)
    name = "column" if project.target_tk == "gtk-4.0" else "left-attach"
    second.layout_dict[name].value = "4"
    with check_undo(project):
        wrap_elements(project, [first, second], "column")
    outer = first.parent
    # The place in the grid is the one of the row, not of what is in it
    assert outer.parent is grid and order(outer) == "first second" and "4" not in code(project).split('id="grid"')[1]

    if project.target_tk == "gtk-4.0":
        frame = project.add_object(1, "GtkFrame", "frame", box.object_id)
        label = project.add_object(1, "GtkLabel", "inside", frame.object_id, inline_property="child")
        with check_undo(project):
            wrap_elements(project, [label], "row")
        outer = label.parent
        assert outer.inline_property_id == "child" and label.parent is outer and code(project).count('id="inside"') == 1


def test_card_with_the_modern_look(tmp_path):
    project = AakaarProject(target_tk="gtk-4.0", filename=str(tmp_path / "app.aakaar"))
    project.use_modern_look()
    ui = project.add_ui("app.ui")
    box = project.add_object(ui.ui_id, "GtkBox", "box")
    label = project.add_object(ui.ui_id, "GtkLabel", "label", box.object_id)
    with check_undo(project):
        wrap_elements(project, [label], "card")
    outer = label.parent.parent
    assert outer.type_id == "GtkBox" and get_style_classes(outer) == ["card"] and outer.parent is get(project, "box")
