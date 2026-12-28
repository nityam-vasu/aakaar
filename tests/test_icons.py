# SPDX-FileCopyrightText: Aakaar developers
# SPDX-License-Identifier: LGPL-2.1-only
"""Icons of the application itself, from folders of the project and from resource bundles"""
import base64
import io
import zipfile

import pytest

from aakaar import AakaarProject, utils as aakaar_utils
from aakaar.aakaar_export import export_zip
from aakaar.aakaar_mcp_tools import AakaarAgentSession, ToolError
from aakaar.aakaar_starter_code import get_starter_code
from gi.repository import GdkPixbuf

from . import utils

# Symbolic icons get the color of the text, this one is always the same
RED = '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16"><rect width="16" height="16" fill="#ff0000"/></svg>'


def write(folder, *names):
    for name in names:
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(RED)


@pytest.fixture(params=["gtk4", "gtk3"])
def session(request, tmp_path):
    session = AakaarAgentSession(str(tmp_path))
    session.call("project_create", {"path": "app.aakaar", "target": request.param})
    session.call("ui_add", {"filename": "main.ui"})
    shown = {"visible": True} if request.param == "gtk3" else {}
    session.call("object_add", {
        "type": "GtkWindow", "name": "win", "properties": {"default-width": 200, "default-height": 100}, "children": [
            {"type": "GtkBox", "name": "box", "properties": shown, "children": [
                {"type": "GtkImage", "name": "own", "properties": {"icon-name": "app-red", "pixel-size": 48, **shown}},
                {"type": "GtkImage", "name": "known", "properties": {"icon-name": "document-save-symbolic", **shown}},
            ]},
        ],
    })
    return session


def look(session, **arguments):
    """If the icon is in the picture, and what is said about it"""
    parts = session.call("screen_picture", arguments).parts
    loader = GdkPixbuf.PixbufLoader()
    loader.write(base64.b64decode(next(part["data"] for part in parts if part["type"] == "image")))
    loader.close()
    pixbuf = loader.get_pixbuf()
    data, step = pixbuf.get_pixels(), pixbuf.get_n_channels()
    red = sum(
        tuple(data[start:start + 3]) == (255, 0, 0)
        for y in range(pixbuf.get_height())
        for start in range(y * pixbuf.get_rowstride(), y * pixbuf.get_rowstride() + pixbuf.get_width() * step, step)
    )
    return red > 1000, [part["text"] for part in parts if "icon" in part.get("text", "")]


def get_problems(session):
    problems = session.call("check_screen", {})["problems"]
    return [(p["name"], p["problem"], p["detail"]) for p in problems if "icon" in p["problem"]]


def test_icon_folder(session, tmp_path):
    drawn, texts = look(session)
    assert not drawn and len(texts) == 1 and "app-red" in texts[0]
    (name, problem, detail), = get_problems(session)
    assert name == "own" and "app-red" in problem and "no icon with this name" in detail

    write(tmp_path / "icons", "app-red.svg")
    drawn, texts = look(session)
    assert not drawn and "folder icons" in texts[0] and "icons_add" in texts[0]
    assert "folder icons" in get_problems(session)[0][2]

    assert session.call("icons_add", {"folder": "icons"}) == {"icon_folder": "icons", "icons": ["app-red"]}
    assert look(session) == (True, []) and get_problems(session) == []
    assert session.call("project_tree", {})["icon_folders"] == ["icons"]
    session.call("project_save", {})
    assert AakaarProject(filename=str(tmp_path / "app.aakaar")).get_icon_folders() == ["icons"]

    session.call("icons_remove", {"folder": "icons"})
    assert look(session)[0] is False and "icon_folders" not in session.call("project_tree", {})
    assert (tmp_path / "icons" / "app-red.svg").exists()


def test_icons_of_a_theme(session, tmp_path):
    write(tmp_path / "art", "hicolor/scalable/apps/app-red.svg", "drafts/other.svg")
    assert "folder art" in look(session)[1][0]
    assert session.call("icons_add", {"folder": "art"})["icons"] == ["app-red"]
    assert look(session) == (True, [])


def test_icons_in_a_bundle(session, tmp_path):
    write(tmp_path / "icons", "app-red.svg")
    bundle = {"resource": "app.gresource.xml", "file": "icons/app-red.svg"}
    session.call("resource_add", {**bundle, "prefix": "/org/example/App/icons"})
    # The file is below the folder an application looks in: .../icons/icons/app-red.svg
    assert look(session)[0] is False
    session.call("resource_add", {**bundle, "prefix": "/org/example/App"})
    assert look(session) == (True, []) and get_problems(session) == []


def test_only_what_is_in_the_picture(session, tmp_path):
    session.call("object_add", {"type": "GtkWindow", "name": "other", "children": [
        {"type": "GtkLabel", "properties": {"label": "Nothing", "visible": True}}]})
    assert look(session, object="win")[1] and look(session, object="other")[1] == []


def test_fallback_names_and_windows(session):
    session.call("property_set", {"object": "own", "property": "icon-name", "value": "document-save-app-symbolic"})
    assert len(get_problems(session)) == 1
    session.call("property_set", {"object": "own", "property": "use-fallback", "value": True})
    session.call("property_set", {"object": "win", "property": "icon-name", "value": "org.example.NotInstalled"})
    assert get_problems(session) == []


def test_folders_which_can_not_be_used(session, tmp_path):
    write(tmp_path / "empty", "deep/app-red.svg")
    write(tmp_path / "icons", "app-red.svg")
    session.call("icons_add", {"folder": "icons"})
    for folder, message in [("nothing", "There is no folder"), ("../..", "outside"), ("empty", "There are no icons"),
                            ("./icons/", "already")]:
        with pytest.raises(ToolError, match=message):
            session.call("icons_add", {"folder": folder})
    with pytest.raises(ToolError, match="not one of the icon folders: icons"):
        session.call("icons_remove", {"folder": "empty"})


def test_starter_code_and_export(session, tmp_path):
    write(tmp_path / "icons", "app-red.svg", "hicolor/scalable/apps/two.svg", "drafts/three.svg", "notes.txt")
    project = session.project
    assert "icons" not in get_starter_code(project, project.get_ui_list()[0])
    session.call("icons_add", {"folder": "icons"})
    code = get_starter_code(project, project.get_ui_list()[0])
    compile(code, "main.py", "exec")
    assert '_search_path(os.path.join(FOLDER, "icons"))' in code and "from gi.repository import Gdk, Gtk" in code
    project.icontheme_search_paths.append('a "b" \\ c')
    compile(get_starter_code(project, project.get_ui_list()[0]), "main.py", "exec")
    project.icontheme_search_paths.remove(1)

    project.icontheme_search_paths.append("../outside")
    data, _n, missing = export_zip(project, "app")
    names = [name for name in zipfile.ZipFile(io.BytesIO(data)).namelist() if name.endswith((".svg", ".txt"))]
    assert sorted(names) == ["app/DEPENDENCIES.txt", "app/icons/app-red.svg", "app/icons/hicolor/scalable/apps/two.svg"]
    assert missing == ["../outside"]


def test_names_of_files():
    names = ["a.svg", "a-symbolic.svg", "a.symbolic.png", "a.png", "a.txt", "index.theme"]
    assert list(map(aakaar_utils.get_icon_name, names)) == ["a", "a-symbolic", "a", "a", None, None]


def test_a_folder_is_a_change(tmp_path):
    write(tmp_path / "icons", "app-red.svg")
    app, window = utils.aakaar_create_app()
    try:
        project = AakaarProject(filename=str(tmp_path / "app.aakaar"), target_tk="gtk-4.0")
        project.add_ui("app.ui")
        project.save()
        window.open_project(project.filename, None)
        save = window.actions["save"]
        assert not save.get_enabled()
        window.project.icontheme_search_paths.append("icons")
        assert save.get_enabled() and window.title.props.title.startswith("*")
        window.save_project()
        assert not save.get_enabled() and not window.title.props.title.startswith("*")
        assert AakaarProject(filename=window.project.filename).get_icon_folders() == ["icons"]
        window.project.icontheme_search_paths.remove(0)
        assert save.get_enabled()
        window.save_project()
    finally:
        window.project = None
        utils.aakaar_destroy_app(app, window)


@pytest.mark.parametrize("line", [
    '<aakaar-project version="1.0.0" target_tk="gtk-4.0"><ui filename="main.ui"/></aakaar-project>',
    '<aakaar-project\n  version="1.0.0"\n  target_tk="gtk-4.0"\n>\n  <ui filename="main.ui"/>\n</aakaar-project>',
    '<!-- Mine --><aakaar-project version="1.0.0" target_tk="gtk-4.0">\n<ui filename="main.ui"/></aakaar-project>',
])
def test_project_file_in_another_layout(tmp_path, line):
    (tmp_path / "app.aakaar").write_text(f"<?xml version='1.0' encoding='UTF-8'?>\n{line}\n")
    (tmp_path / "main.ui").write_text('<interface><object class="GtkWindow" id="win"/></interface>')
    project = AakaarProject(filename=str(tmp_path / "app.aakaar"))
    assert project.target_tk == "gtk-4.0" and [ui.filename for ui in project.get_ui_list()] == ["main.ui"]
