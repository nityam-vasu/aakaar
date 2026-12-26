#
# Aakaar - Bring an open project to another version of it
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

from .aakaar_compare import get_notes
from .aakaar_css import AakaarCSS
from .aakaar_gresource import AakaarGResource
from .aakaar_project import AakaarCodeError
from .aakaar_ui import AakaarUI
from .utils import bool_from_string
from aakaar import getLogger

logger = getLogger(__name__)


class _NotPossible(Exception):
    """It has to be loaded again instead"""


def get_items(project):
    """The screens, styles and bundles of the project, with the keys of AakaarContents.get_parts()"""
    rows = project.db.execute("SELECT gresource_id FROM gresource WHERE resource_type='gresources' ORDER BY gresource_id;")
    bundles = [project.get_gresource_by_id(row[0]) for row in rows.fetchall()]
    items = {}

    for tag, group in (
        ("ui", [(ui, ui.filename) for ui in project.get_ui_list()]),
        ("css", sorted(((css, css.filename) for css in project.get_css_providers()), key=lambda item: item[0].css_id)),
        ("gresources", [(bundle, bundle.gresources_filename) for bundle in bundles]),
    ):
        unnamed = 0
        for item, filename in group:
            items[tag, filename or unnamed] = item
            unnamed += 0 if filename else 1
    return items


def _add_item(project, key):
    tag, name = key
    filename = project.get_abs_path(name)[0] if isinstance(name, str) else None
    if tag == "ui":
        return project.add_ui(filename)
    elif tag == "css":
        return project.add_css(filename)
    return project.add_gresource("gresources", gresources_filename=name if filename else None)


def _remove_item(project, item):
    if isinstance(item, AakaarUI):
        project.remove_ui(item)
    elif isinstance(item, AakaarCSS):
        project.remove_css(item)
    elif isinstance(item, AakaarGResource):
        project.remove_gresource(item)


def _get_class_members(node):
    """Properties and signals of a reusable part, which the project file has"""
    return sorted((child.tag, *sorted(child.attrib.items())) for child in node if child.tag in ("property", "signal"))


def _set_providers(project, ui, node):
    names = {provider.text for provider in node.findall("css-provider")}
    for css in project.get_css_providers():
        wanted, there = css.filename in names, ui.ui_id in css.provider_for
        if wanted and not there:
            css.add_ui(ui)
        elif there and not wanted:
            css.remove_ui(ui)


def _set_item(project, item, node, data, old_node, old_data):
    """Only what is different, the rest keeps its place on the canvas"""
    if isinstance(item, AakaarCSS):
        text, priority, is_global = data.decode(), int(node.get("priority") or 0), bool_from_string(node.get("is_global"))
        if (item.css or "") != text:
            item.css = text
        if item.priority != priority:
            item.priority = priority
        if bool(item.is_global) != is_global:
            item.is_global = is_global
    elif isinstance(item, AakaarGResource):
        if data != old_data:
            project.set_gresource_code(item, data.decode())
    else:
        if _get_class_members(node) != (_get_class_members(old_node) if old_node is not None else []):
            raise _NotPossible("The properties or signals of a reusable part changed")

        links = node.findall("link")
        old_links = old_node.findall("link") if old_node is not None else []
        if data != old_data or [dict(link.attrib) for link in links] != [dict(link.attrib) for link in old_links]:
            project.set_ui_code(item, data.decode(), links, node.findall("note"))
        elif get_notes(node) != get_notes(old_node):
            project.db.execute("DELETE FROM object_note WHERE ui_id=?;", (item.ui_id,))
            project.db.import_notes(item.ui_id, node.findall("note"))
            project.emit("notes-changed")
        _set_providers(project, item, node)


def _update(project, contents):
    before, after = project.get_contents().get_parts(), contents.get_parts()
    items = get_items(project)

    for library_id in contents.get_libraries():
        if library_id not in project.library_info:
            raise _NotPossible(f"Unknown library {library_id}")
        project.library_info[library_id].enabled = True

    if (paths := contents.get_icon_paths()) != [path.props.string for path in project.icontheme_search_paths]:
        project.icontheme_search_paths.splice(0, len(project.icontheme_search_paths), paths)

    # Numbers are only good as long as nothing is taken out before them
    for key in reversed([key for key in items if key not in after]):
        _remove_item(project, items.pop(key))

    for key in after:
        if key not in items and (item := _add_item(project, key)):
            items[key] = item

    # Styles and bundles first, screens can use them. A screen can also use a part another one has
    order = {"css": 0, "gresources": 1, "ui": 2}
    waiting = sorted(after, key=lambda key: order[key[0]])
    while waiting:
        failed = []
        for key in waiting:
            try:
                _set_item(project, items[key], *after[key], *before.get(key, (None, None)))
            except AakaarCodeError as e:
                failed.append((key, e))
        if len(failed) == len(waiting):
            raise _NotPossible(f"{failed[0][0]}: {failed[0][1]}")
        waiting = [key for key, _error in failed]


def update_project(project, contents, message):
    """
    Make the open project the same as contents, an AakaarContents, as one undo step. What did not change stays as it
    is, also what is selected. Returns False if it is not possible, then the project is as it was.
    """
    if project.target_tk != contents.target_tk:
        return False

    if project.get_contents().is_same_design(contents):
        return True

    start = project.history_index
    project.history_push(message)
    project.db.commit()
    is_done = False

    try:
        _update(project, contents)
    except _NotPossible as e:
        logger.info(f"The project has to be loaded again: {e}")
    except Exception:
        logger.warning("Could not update the project", exc_info=True)
    else:
        is_done = True
    finally:
        project.history_pop()

    if is_done and project.get_contents().is_same_design(contents):
        return True

    if is_done:
        logger.info("The project has to be loaded again, it is not the same after the update")
    while project.history_index > start:
        project.undo()
    return False
