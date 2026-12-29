#
# AakaarProject - Aakaar Project
#
# Copyright (C) 2020-2024  Juan Pablo Ugarte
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
# Authors:
#   Juan Pablo Ugarte <juanpablougarte@gmail.com>
#
# SPDX-License-Identifier: LGPL-2.1-only
#

import io
import os
import json
import time
import sqlite3
import hashlib

from pathlib import Path
from gi.repository import GObject, Gio, GLib, Gtk
from graphlib import TopologicalSorter, CycleError

from lxml import etree
from lxml.builder import E

from .aakaar_db import AakaarDB
from .aakaar_ui import AakaarUI
from .aakaar_css import AakaarCSS
from .aakaar_small_screens import rename_in_rules
from .aakaar_gresource import AakaarGResource
from .aakaar_base import AakaarBase
from .aakaar_base_file_monitor import FileStatus
from .aakaar_object import AakaarObject
from .aakaar_object_data import AakaarObjectData
from .aakaar_path import AakaarPath
from .aakaar_property import AakaarProperty
from .aakaar_property_info import AakaarPropertyInfo
from .aakaar_layout_property import AakaarLayoutProperty
from .aakaar_library_info import AakaarLibraryInfo
from .aakaar_type_info import AakaarTypeInfo
from .aakaar_base_objects import AakaarSignal
from .aakaar_blueprint import aakaar_blueprint_decompile, aakaar_blueprint_compile
from .aakaar_contents import AakaarContents
from . import constants, utils
from aakaar import config, getLogger, _, ngettext

logger = getLogger(__name__)


class AakaarCodeError(Exception):
    """Code that can not be used, line is where the problem is if it is known"""

    def __init__(self, message, line=None):
        super().__init__(_("Line {line}: {message}").format(line=line, message=message) if line else message)
        self.line = line


class AakaarProject(GObject.Object, Gio.ListModel):
    __gtype_name__ = "AakaarProject"

    __gsignals__ = {
        "changed": (GObject.SignalFlags.RUN_FIRST, None, ()),
        # Something is hidden on the canvas or shown again, the design is the same
        "hidden-changed": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "notes-changed": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "saved": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "ui-added": (GObject.SignalFlags.RUN_FIRST, None, (AakaarUI,)),
        "ui-removed": (GObject.SignalFlags.RUN_FIRST, None, (AakaarUI,)),
        "ui-changed": (GObject.SignalFlags.RUN_FIRST, None, (AakaarUI, str)),
        "ui-library-changed": (GObject.SignalFlags.RUN_FIRST, None, (AakaarUI, str)),
        "css-added": (GObject.SignalFlags.RUN_FIRST, None, (AakaarCSS,)),
        "css-removed": (GObject.SignalFlags.RUN_FIRST, None, (AakaarCSS,)),
        "css-changed": (GObject.SignalFlags.RUN_FIRST, None, (AakaarCSS, str)),
        "gresource-added": (GObject.SignalFlags.RUN_FIRST, None, (AakaarGResource,)),
        "gresource-removed": (GObject.SignalFlags.RUN_FIRST, None, (AakaarGResource,)),
        "gresource-changed": (GObject.SignalFlags.RUN_FIRST, None, (AakaarGResource, str)),
        "object-added": (GObject.SignalFlags.RUN_FIRST, None, (AakaarObject,)),
        "object-removed": (GObject.SignalFlags.RUN_FIRST, None, (AakaarObject,)),
        "object-changed": (GObject.SignalFlags.RUN_FIRST, None, (AakaarObject, str)),
        "object-property-changed": (GObject.SignalFlags.RUN_FIRST, None, (AakaarObject, AakaarProperty, str)),
        "object-layout-property-changed": (
            GObject.SignalFlags.RUN_FIRST,
            None,
            (AakaarObject, AakaarObject, AakaarLayoutProperty),
        ),
        "object-property-binding-changed": (GObject.SignalFlags.RUN_FIRST, None, (AakaarObject, AakaarProperty)),
        "object-signal-added": (GObject.SignalFlags.RUN_FIRST, None, (AakaarObject, AakaarSignal)),
        "object-signal-removed": (GObject.SignalFlags.RUN_FIRST, None, (AakaarObject, AakaarSignal)),
        "object-signal-changed": (GObject.SignalFlags.RUN_FIRST, None, (AakaarObject, AakaarSignal)),
        "object-child-reordered": (GObject.SignalFlags.RUN_FIRST, None, (AakaarObject, AakaarObject, int, int)),
        "object-data-added": (GObject.SignalFlags.RUN_FIRST, None, (AakaarObject, AakaarObjectData)),
        "object-data-removed": (GObject.SignalFlags.RUN_FIRST, None, (AakaarObject, AakaarObjectData)),
        "object-data-changed": (GObject.SignalFlags.RUN_FIRST, None, (AakaarObjectData,)),
        "object-data-data-added": (GObject.SignalFlags.RUN_FIRST, None, (AakaarObjectData, AakaarObjectData)),
        "object-data-data-removed": (GObject.SignalFlags.RUN_FIRST, None, (AakaarObjectData, AakaarObjectData)),
        "object-data-arg-changed": (GObject.SignalFlags.RUN_FIRST, None, (AakaarObjectData, str)),
        "selection-changed": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "type-info-added": (GObject.SignalFlags.RUN_FIRST, None, (AakaarTypeInfo,)),
        "type-info-removed": (GObject.SignalFlags.RUN_FIRST, None, (AakaarTypeInfo,)),
        "type-info-changed": (GObject.SignalFlags.RUN_FIRST, None, (AakaarTypeInfo,)),
        "library-info-changed": (GObject.SignalFlags.RUN_FIRST, None, (AakaarLibraryInfo, str)),
    }

    target_tk = GObject.Property(type=str, flags=GObject.ParamFlags.READWRITE | GObject.ParamFlags.CONSTRUCT)

    undo_msg = GObject.Property(type=str)
    redo_msg = GObject.Property(type=str)

    def __init__(self, target_tk=None, filename=None, contents=None, **kwargs):
        """contents is an AakaarContents to load instead of what is on disk, which is not touched until it is saved"""
        self.__contents = contents

        # Type Information
        self.type_info = {}

        # Library Info
        self.library_info = {}

        # GListModel
        self.__items = []
        self.__path_items = {}
        self.__unsaved_item = None

        # Selection
        self.__selection = []
        self._ignore_selection = False

        # Objects hash tables
        self._object_id = {}
        self.__css_id = {}
        self.__gresource_id = {}

        # Comment with the version which last wrote each file, a new version alone is no reason to write it again
        self._file_state = {}

        self.__template_info = {}

        self.__filename = None

        # What was copied, see AakaarDB.copy_object()
        self.clipboard = []
        # Only on the canvas, to see what is behind it. Not in the files
        self.__hidden = set()

        # Icon theme search paths
        self.icontheme_search_paths = Gtk.StringList()

        super().__init__(**kwargs)

        self.target_tk = target_tk
        self.filename = filename

        # Target from file take precedence over target_tk property
        if contents:
            self.target_tk = contents.target_tk
        elif self.filename and os.path.isfile(self.filename):
            target_tk = AakaarDB.get_target_from_file(self.filename)

            if target_tk is not None:
                self.target_tk = target_tk

        if self.target_tk is None or self.target_tk == "":
            if self.filename and os.path.isfile(self.filename):
                raise Exception(self.__get_file_problem())
            raise Exception(_("Either target_tk or filename are required"))

        # DataModel is only used internally
        self.db = AakaarDB(target_tk=self.target_tk)

        self.__init_library_info()
        self.db.type_info = self.type_info
        self.__load()
        self.icontheme_search_paths.connect("items-changed", lambda *args: self.emit("changed"))

    def __bool__(self):
        # Ensure that AakaarProject objects evaluates to True even if it does not have any ui or css
        return True

    def __str__(self):
        return f"AakaarProject<{self.target_tk}> {self.filename}"

    @GObject.Property(type=bool, default=False)
    def history_enabled(self):
        return bool(self.db.get_data("history_enabled"))

    @history_enabled.setter
    def _set_history_enabled(self, value):
        self.db.set_data("history_enabled", value)

    @GObject.Property(type=int)
    def history_index_max(self):
        c = self.db.execute("SELECT MAX(history_id) FROM history;")
        row = c.fetchone()
        c.close()

        if row is None or row[0] is None:
            return 0

        return int(row[0])

    @GObject.Property(type=int)
    def history_index(self):
        history_index = int(self.db.get_data("history_index"))

        if history_index < 0:
            return self.history_index_max

        return history_index

    @history_index.setter
    def _set_history_index(self, value):
        if value == self.history_index_max:
            value = -1

        self.db.set_data("history_index", value)

    @GObject.Property(type=int)
    def history_index_version(self):
        row = self.db.execute("SELECT version FROM history WHERE history_id=?;", (self.history_index, )).fetchone()
        return row[0] if row else 0

    @GObject.Property(type=str)
    def gresource_overlays(self):
        overlays = []

        # Directories
        for row in self.db.execute(
            """
            SELECT p.gresources_filename, g.gresource_prefix
            FROM gresource AS g,gresource AS p ON g.parent_id=p.gresource_id
            WHERE g.resource_type='gresource' AND g.gresource_prefix IS NOT NULL AND p.gresources_filename IS NOT NULL;
            """
        ).fetchall():
            gresources_filename, gresource_prefix = row
            # GLib ignores relative paths
            fullpath = os.path.abspath(self.get_abs_path(os.path.dirname(gresources_filename))[0])
            overlays.append(f"{gresource_prefix}={fullpath}")

        # Aliases
        for row in self.db.execute(
            """
            SELECT gp.gresources_filename, p.gresource_prefix, g.file_filename, g.file_alias
            FROM gresource AS g,gresource AS p, gresource AS gp ON g.parent_id=p.gresource_id AND p.parent_id=gp.gresource_id
            WHERE g.resource_type='file' AND g.file_alias IS NOT NULL AND gp.gresources_filename IS NOT NULL;
            """
        ).fetchall():
            gresources_filename, gresource_prefix, file_filename, file_alias = row
            # GLib ignores relative paths
            fullpath = os.path.abspath(self.get_abs_path(os.path.dirname(gresources_filename))[0])
            overlays.append(f"{gresource_prefix}/{file_alias}={fullpath}/{file_filename}")

        return chr(GLib.SEARCHPATH_SEPARATOR).join(overlays) if overlays else None

    def get_icon_folders(self):
        """Where the icons of the application are, from the folder of the project"""
        return [path.props.string for path in self.icontheme_search_paths]

    def get_icon_resources(self):
        """Where an application finds icons in its resource bundles by itself"""
        prefixes = [row[0].rstrip("/") for row in self.db.execute(
            "SELECT DISTINCT gresource_prefix FROM gresource WHERE resource_type='gresource' AND gresource_prefix IS NOT NULL;"
        ).fetchall()]
        return [prefix if prefix.endswith("/icons") else f"{prefix}/icons" for prefix in prefixes]

    def _get_table_data(self, table):
        c = self.db.cursor()

        columns = []
        types = []
        pks = []

        for row in c.execute(f"PRAGMA table_info({table});"):
            col = row[1]
            col_type = row[2]
            pk = row[5]

            if col_type == "INTEGER":
                col_type = GObject.TYPE_INT
            elif col_type == "TEXT":
                col_type = GObject.TYPE_STRING
            elif col_type == "BOOLEAN":
                col_type = GObject.TYPE_BOOLEAN
            else:
                logger.warning(f"Unknown column type {col_type}")

            columns.append(col)
            types.append(col_type)

            if pk:
                pks.append(col)

        c.close()

        return {"names": columns, "types": types, "pks": pks}

    def _get_types(self):
        retval = []
        for row in self.db.execute("SELECT type_id FROM type ORDER BY type_id;"):
            retval.append(row[0])
        return retval

    def __init_library_info(self):
        # Init library_info
        for row in self.db.execute("SELECT * FROM library;").fetchall():
            library_id = row[0]
            library_info = AakaarLibraryInfo.from_row(self, *row)
            self.library_info[library_id] = library_info

            # Add library type info to project pool
            if library_info.enabled:
                self.type_info.update(library_info.type_info)

    def get_abs_path(self, filename):
        projectdir = os.path.dirname(self.filename) if self.filename else "."
        if os.path.isabs(filename):
            fullpath = filename
        else:
            fullpath = os.path.join(projectdir, filename)

        relpath = os.path.relpath(fullpath, projectdir)

        return fullpath, relpath

    def __get_file_problem(self):
        """Why the project file does not even say what it is for"""
        try:
            root = etree.parse(self.filename).getroot()
        except etree.XMLSyntaxError as e:
            return _("The project file is damaged, line {line} can not be read").format(line=e.lineno or 1)
        except OSError as e:
            return e.strerror

        if root.tag not in (*constants.PROJECT_TAGS, "project"):
            return _("This is not a project of Aakaar or Cambalache")
        return _("The project file is damaged, it does not say if it is for GTK 3 or GTK 4")

    def __read_file(self, filename):
        if self.__contents:
            try:
                return self.__contents.files[filename]
            except KeyError:
                raise FileNotFoundError(filename)

        with open(self.get_abs_path(filename)[0], "rb") as fd:
            return fd.read()

    def __parse_xml_file(self, filename):
        data = self.__read_file(filename)
        root = etree.parse(io.BytesIO(data)).getroot()
        return root, self.get_abs_path(filename)[1]

    def __parse_blp_file(self, filename):
        data = self.__read_file(filename)
        root = etree.fromstring(aakaar_blueprint_compile(data.decode()))
        return root, self.get_abs_path(filename)[1]

    def __get_version_comment_from_root(self, root):
        comment = root.getprevious()
        if comment is not None and comment.tag is etree.Comment:
            return comment
        return None

    def __load_ui_from_node(self, node):
        filename, = utils.xml_node_get(node, ["filename"])
        if filename:
            try:
                # The contents are always XML
                if filename.endswith(".blp") and not self.__contents:
                    root, relpath = self.__parse_blp_file(filename)
                else:
                    root, relpath = self.__parse_xml_file(filename)
            except FileNotFoundError:
                ui_id = self.db.add_ui(None, filename)
                ui = self.__populate_ui(ui_id)
                ui.file_status = FileStatus.NOT_FOUND
                return

            ui_id = self.db.import_from_node(root, relpath)

            self._file_state[filename] = self.__get_version_comment_from_root(root)
        else:
            content = node.find("content")
            if content is not None:
                root = etree.fromstring(content.text.encode())
                ui_id = self.db.import_from_node(root, None)
            else:
                raise Exception(_("content tag is missing"))

        msgs, detail_msg = self.__get_import_errors()
        self.db.errors = None
        if msgs:
            logger.warning(f"Error loading {filename}: {detail_msg}")

        row = self.db.execute("SELECT template_id FROM ui WHERE ui_id=?;", (ui_id,)).fetchone()
        template_id = row[0] if row else None
        owner_id = None

        if template_id:
            row = self.db.execute("SELECT name FROM object WHERE ui_id=? AND object_id=?;", (ui_id, template_id)).fetchone()

            owner_id = row[0] if row else None

        if owner_id:
            for property in node.findall("property"):
                property_id, type_id = utils.xml_node_get(property, "id", "type-id")

                try :
                    self.db.execute(
                        "INSERT INTO property(owner_id, property_id, type_id) VALUES (?, ?, ?);",
                        (owner_id, property_id, type_id)
                    )
                except sqlite3.IntegrityError as e:
                    logger.warning(f"Error inserting property {owner_id}::{property_id} of type {type_id}: {e}")
                    continue

                for key in [
                    "is_object",
                    "construct_only",
                    "save_always",
                    "default_value",
                    "minimum",
                    "maximum",
                    "translatable",
                    "disable_inline_object",
                    "required",
                    "original_owner_id",
                    "disabled",
                ]:
                    val = property.get(key.replace("_", "-"), None)
                    if val is not None:
                        self.db.execute(
                            f"UPDATE property SET {key}=? WHERE owner_id=? AND property_id=?;",
                            (val, owner_id, property_id)
                        )

            for signal in node.findall("signal"):
                signal_id, detailed = utils.xml_node_get(signal, "id", ["detailed"])
                self.db.execute(
                    "INSERT INTO signal(owner_id, signal_id, detailed) VALUES (?, ?, ?)", (owner_id, signal_id, detailed)
                )

        for provider in node.findall("css-provider"):
            row = self.db.execute("SELECT css_id FROM css WHERE filename=?;", (provider.text,)).fetchone()
            if row:
                (css_id,) = row
                self.db.execute("INSERT INTO css_ui VALUES (?, ?)", (css_id, ui_id))

        self.db.import_links(ui_id, node.findall("link"))
        self.db.import_notes(ui_id, node.findall("note"))

        self.__populate_ui(ui_id)

    def __load_css_from_node(self, node):
        filename, priority, is_global = utils.xml_node_get(node, ["filename", "priority", "is_global"])

        if filename:
            try:
                css_content = self.__read_file(filename).decode()
            except FileNotFoundError:
                css_content = None
        else:
            content = node.find("content")
            if content is not None:
                css_content = content.text
            else:
                raise Exception(_("content tag is missing"))

        css_id = self.db.add_css(filename, priority, is_global, css=css_content)
        css = self.__populate_css(css_id)

        if css_content is None:
            css.file_status = FileStatus.NOT_FOUND

    def __load_gresource_from_node(self, node):
        filename, = utils.xml_node_get(node, ["filename"])

        if filename:
            try:
                root, relpath = self.__parse_xml_file(filename)
            except FileNotFoundError:
                gresource_id = self.db.add_gresource("gresources", gresources_filename=filename)
                gresource = self.__populate_gresource(gresource_id)
                gresource.file_status = FileStatus.NOT_FOUND
                return

            gresource_id = self.db.import_gresource_from_node(root, relpath)

            self._file_state[filename] = self.__get_version_comment_from_root(root)
        else:
            content = node.find("content")
            if content is not None:
                root = etree.fromstring(content.text.encode())
                gresource_id = self.db.import_gresource_from_node(root, None)
            else:
                raise Exception(_("content tag is missing"))

        self.__populate_gresource(gresource_id)

    def __load(self):
        if self.__contents:
            root = etree.fromstring(self.__contents.project)
        elif self.filename is None or not os.path.isfile(self.filename):
            return
        else:
            root = etree.parse(self.filename).getroot()

        self.history_enabled = False

        target_tk = root.get("target_tk", None)

        if target_tk != self.target_tk:
            raise Exception(
                _("Can not load a {target} target in {project_target} project.").format(
                    target=target_tk, project_target=self.target_tk
                )
            )

        version = root.get("version", None)
        version = (0, 0, 0) if version is None else utils.parse_version(version)

        if version > self.db.version:
            version = ".".join(map(str, version))
            raise Exception(
                _("File format {version} is not supported by this release,\n"
                  "please update to a newer version to open this file.").format(version=version)
            )

        if version <= (0, 94, 0):
            raise Exception(
                _("Project format {version} is not supported, "
                  "Open/save with Aakaar 0.96.0 to migrate to the new format.").format(version=version)
            )

        # Dependencies
        if version > (0, 96, 0):
            depends = root.get("depends", None)
            if depends:
                catalogs = depends.split(",")
                unknown_depends = []

                for catalog in catalogs:
                    tokens = catalog.split("-")

                    if len(tokens) != 2:
                        raise Exception(_("Error parsing dependency {library}").format(library=catalog))
                        continue

                    library_id, version = tokens

                    if library_id not in self.library_info:
                        unknown_depends.append(library_id)
                        continue
                    # TODO: check version
                    self.library_info[library_id].enabled = True

                if unknown_depends:
                    raise Exception(_("Unknown dependencies found {depends}").format(depends=unknown_depends))
        else:
            # TODO: remove this after deprecating format 0.96
            # Old project loaded everything by default
            for library_id, info in self.library_info.items():
                if info.third_party:
                    info.enabled = True

        ui_graph = {}
        ui_node_template = {}

        css_list = []
        gresourses_list = []

        for child in root.getchildren():
            if child.tag == "ui":
                # Collect template class <-> node relation
                template = child.get("template-class", None)
                if template:
                    ui_node_template[template] = child

                # Collect node dependencies
                dependencies = []
                for requires in child.findall("requires"):
                    dependencies.append(requires.text)

                ui_graph[child] = dependencies
            elif child.tag == "css":
                css_list.append(child)
            elif child.tag == "gresources":
                gresourses_list.append(child)
            elif child.tag == "icontheme-search-path":
                self.icontheme_search_paths.append(child.text)
            else:
                raise Exception(_("Unknown tag {tag} in project file.").format(tag=child.tag))

        for node in css_list:
            self.__load_css_from_node(node)

        for node in gresourses_list:
            self.__load_gresource_from_node(node)

        # Replace dependencies with nodes
        ui_node_graph = {}
        for node, dependencies in ui_graph.items():
            ui_node_graph[node] = [ui_node_template[key] for key in dependencies]

        try:
            ts = TopologicalSorter(ui_node_graph)
            sorted_ui_nodes = tuple(ts.static_order())
        except CycleError as e:
            logger.warning(f"Dependency cycle detected: {e}")
            raise Exception(_("Could not load project because of dependency cycle"))

        # Load UI in topological order
        for node in sorted_ui_nodes:
            self.__load_ui_from_node(node)

        self.__contents = None
        self.history_enabled = True

    def __populate_ui(self, ui_id):
        row = self.db.execute("SELECT * FROM ui WHERE ui_id=?;", (ui_id,)).fetchone()
        ui = self.__add_ui(True, *row)
        ui.notify("n-items")
        return ui

    def __populate_css(self, css_id):
        row = self.db.execute("SELECT * FROM css WHERE css_id=?;", (css_id,)).fetchone()
        return self.__add_css(True, *row)

    def __populate_gresource(self, gresource_id):
        row = self.db.execute("SELECT * FROM gresource WHERE gresource_id=?;", (gresource_id,)).fetchone()
        gresource = self.__add_gresource(True, *row)
        gresource.notify("n-items")
        return gresource

    @GObject.Property(type=str, flags=GObject.ParamFlags.READWRITE | GObject.ParamFlags.CONSTRUCT)
    def filename(self):
        return self.__filename

    @filename.setter
    def filename(self, value):
        # Ensure extension
        if value and not value.endswith(constants.PROJECT_EXTENSIONS):
            value = value + constants.PROJECT_EXTENSION

        self.__filename = value

    @GObject.Property(type=str, flags=GObject.ParamFlags.READABLE)
    def dirname(self):
        return os.path.dirname(self.__filename) if self.__filename else "."

    def __collect_file(self, files, root, filename):
        """
        Add a file to files as filename: (root, content, digest). The digest is the one which the file would have if
        only our version changed, None if there is no way to know.
        """
        interface = root.getroot()

        def render():
            data = io.BytesIO()
            root.write(data, pretty_print=True, xml_declaration=True, encoding="UTF-8")
            return data.getvalue()

        data = render()
        original_comment = self._file_state.get(filename, None)
        digest = None

        if original_comment is not None:
            comment = self.__get_version_comment_from_root(interface)
            new_comment = comment.text
            comment.text = original_comment.text
            digest = hashlib.sha256(render()).hexdigest()
            comment.text = new_comment

        files[filename] = interface, data, digest

    def __get_blueprint(self, interface):
        xml = etree.tostring(interface, pretty_print=True, encoding="UTF-8").decode("UTF-8")
        return (aakaar_blueprint_decompile(xml) or "").encode()

    def __save_xml_in_node(self, node, root):
        xml_string = etree.tostring(root, pretty_print=True, encoding="UTF-8").decode("UTF-8")
        content = E.content(etree.CDATA(xml_string))
        node.append(content)

    def __save_ui_and_get_node(self, files, ui_id, template_id, filename):
        ui = E.ui()

        # Get a list of types declared in the project used by this UI
        for row in self.db.execute(
            """
            SELECT DISTINCT(o.type_id)
            FROM object AS o, type AS t WHERE o.type_id == t.type_id AND o.ui_id=? AND t.library_id IS NULL;
            """,
            (ui_id,)
        ):
            ui.append(E.requires(row[0]))

        # Save CSS UI relation
        for row in self.db.execute(
            "SELECT css.filename FROM css_ui, css WHERE css_ui.css_id=css.css_id AND css_ui.ui_id=?;", (ui_id, )
        ):
            (css_filename,) = row
            provider = E("css-provider", css_filename)
            ui.append(provider)

        # Save custom properties and signals
        if template_id:
            owner = self.db.execute("SELECT name FROM object WHERE ui_id=? AND object_id=?;", (ui_id, template_id)).fetchone()
            owner_id = owner[0] if owner else None

            if owner_id:
                c = self.db.cursor()
                for row in c.execute("SELECT * FROM property WHERE owner_id=? ORDER BY property_id;", (owner_id,)):
                    property = dict(zip([col[0] for col in c.description], row))
                    node = E.property(id=property["property_id"])

                    for key in [
                        "type_id",
                        "is_object",
                        "construct_only",
                        "save_always",
                        "default_value",
                        "minimum",
                        "maximum",
                        "translatable",
                        "disable_inline_object",
                        "required",
                        "original_owner_id",
                        "disabled",
                    ]:
                        utils.xml_node_set(node, key.replace("_", "-"), property.get(key, None))

                    ui.append(node)
                c.close()

                for row in self.db.execute(
                    "SELECT signal_id, detailed FROM signal WHERE owner_id=? ORDER BY signal_id;", (owner_id,)
                ):
                    signal_id, detailed = row
                    node = E.signal(id=signal_id)
                    utils.xml_node_set(node, "detailed", detailed)
                    ui.append(node)

                utils.xml_node_set(ui, "template-class", owner_id)

        # The UI file only has their signals
        for node in [*self.db.export_links(ui_id), *self.db.export_notes(ui_id)]:
            ui.append(node)

        # Save UI file
        if filename:
            self.__collect_file(files, self.db.export_ui(ui_id), filename)
            utils.xml_node_set(ui, "filename", filename)
        else:
            # Embed UI content in project as CDATA
            root = self.db.export_ui(ui_id)
            self.__save_xml_in_node(ui, root.getroot())

        return ui

    def __save_css_and_get_node(self, files, filename, css_text, priority, is_global):
        css = E.css()

        utils.xml_node_set(css, "priority", priority)
        utils.xml_node_set(css, "is_global", is_global)

        if filename:
            # Load from file
            utils.xml_node_set(css, "filename", filename)
            data = (css_text or "").encode()
            files[filename] = None, data, hashlib.sha256(data).hexdigest()
        else:
            # Load from project
            content = E.content(css_text or "")
            css.append(content)

        return css

    def __save_gresource_and_get_node(self, files, gresource_id, filename):
        gresources = E.gresources()

        if filename:
            self.__collect_file(files, self.db.export_gresource(gresource_id), filename)
            utils.xml_node_set(gresources, "filename", filename)
        else:
            # Embed file contents in project as CDATA
            root = self.db.export_gresource(gresource_id)
            self.__save_xml_in_node(gresources, root.getroot())

        return gresources

    def __name_linked_objects(self):
        """Links and notes are saved by name, somebody could have cleared it"""
        rows = self.db.execute(
            """
            SELECT o.ui_id, o.object_id
            FROM object AS o, object_link AS l, object_signal AS s
            WHERE l.signal_pk = s.signal_pk AND o.ui_id = l.ui_id AND o.object_id IN (l.target_id, s.object_id) AND
                  o.name IS NULL
            UNION
            SELECT o.ui_id, o.object_id FROM object AS o, object_note AS n
            WHERE o.ui_id = n.ui_id AND o.object_id = n.object_id AND o.name IS NULL;
            """
        ).fetchall()
        for ui_id, object_id in rows:
            self.get_object_by_id(ui_id, object_id).ensure_name()

    def __collect(self):
        """The XML of the project file, and every other file as __collect_file() adds them"""
        files = {}
        c = self.db.cursor()

        # Cambalache looks for its own name. It ignores what it does not know, such as links
        is_cambalache = self.filename and self.filename.endswith(constants.CAMBALACHE_EXTENSION)
        name = "cambalache-project" if is_cambalache else "aakaar-project"
        project = E(name, version=config.FILE_FORMAT_VERSION, target_tk=self.target_tk)

        project.addprevious(etree.Comment(f" Created with Aakaar {config.VERSION} "))

        # Save catalog dependencies
        catalogs = [f"{o.library_id}-{o.version}" for o in self.library_info.values() if o.third_party and o.enabled]
        if catalogs:
            project.set("depends", ",".join(catalogs))

        # Save IconTheme search paths
        for path in self.get_icon_folders():
            project.append(E("icontheme-search-path", path))

        # Save GResources
        for row in c.execute("SELECT gresource_id, gresources_filename FROM gresource WHERE resource_type='gresources';"):
            gresource_id, gresources_filename = row
            gresources = self.__save_gresource_and_get_node(files, gresource_id, gresources_filename)
            project.append(gresources)

        # Save CSS files
        for row in c.execute("SELECT css_id, filename, css, priority, is_global FROM css;"):
            css_id, css_filename, css, priority, is_global = row
            css = self.__save_css_and_get_node(files, css_filename, css, priority, is_global)
            project.append(css)

        # Save UI files
        for row in c.execute("SELECT ui_id, template_id, filename FROM ui;"):
            ui_id, template_id, ui_filename = row
            ui = self.__save_ui_and_get_node(files, ui_id, template_id, ui_filename)
            project.append(ui)

        c.close()

        # Dump project xml
        data = io.BytesIO()
        # FIXME: update DTD
        etree.ElementTree(project).write(
            data,
            pretty_print=True,
            xml_declaration=True,
            encoding="UTF-8",
            standalone=False,
            doctype=f'<!DOCTYPE {name} SYSTEM "{name}.dtd">',
        )
        return data.getvalue(), files

    def __get_file_items(self):
        """Screens, styles and bundles with a file, and its name"""
        rows = self.db.execute("SELECT gresource_id FROM gresource WHERE resource_type='gresources';").fetchall()
        items = [(ui, ui.filename) for ui in self.get_ui_list()]
        items += [(css, css.filename) for css in self.get_css_providers()]
        items += [(item, item.gresources_filename) for item in (self.get_gresource_by_id(row[0]) for row in rows)]
        return [(item, filename) for item, filename in items if filename]

    @property
    def is_complete(self):
        """If every file it mentions was there"""
        return not self.__get_missing_files()

    def take_file_state(self, project):
        """The files are now as project, the same one loaded again, has them"""
        self._file_state = dict(project._file_state)
        for item, _filename in self.__get_file_items():
            item.file_status = FileStatus.NONE

    def __get_missing_files(self):
        """Files which were not there when the project was opened, and nobody made anything new for"""
        return {
            filename
            for item, filename in self.__get_file_items()
            if item.file_status in [FileStatus.NOT_FOUND, FileStatus.CHANGED]
            and not (item.css if isinstance(item, AakaarCSS) else item.n_items)
        }

    def get_contents(self):
        """Everything as it is now, saved or not. See the contents argument of the constructor"""
        project, files = self.__collect()
        return AakaarContents(project, {filename: data for filename, (_root, data, _digest) in files.items()})

    def save(self):
        if self.filename is None:
            return False

        self.__name_linked_objects()
        self.db.commit()

        project, files = self.__collect()
        missing = self.__get_missing_files()
        pending, comments = {}, {}

        for filename, (interface, data, digest) in files.items():
            # It can come back, nothing of what was in it is here
            if filename in missing:
                continue

            fullpath = self.get_abs_path(filename)[0]
            is_xml = interface is not None

            # Blueprint does not have the comment with our version
            if is_xml and filename.endswith(".blp"):
                data = self.__get_blueprint(interface)
                digest = hashlib.sha256(data).hexdigest()

            # Somebody could have changed or deleted it
            if digest is None or digest != utils.file_digest(fullpath):
                pending[fullpath] = data
                if is_xml:
                    comments[filename] = self.__get_version_comment_from_root(interface)

        # The project file goes last, what it mentions has to be there
        pending[self.filename] = project
        utils.write_files(pending)

        self._file_state.update(comments)
        for item, filename in self.__get_file_items():
            if filename in files and filename not in missing:
                item.file_status = FileStatus.NONE

        self.emit("saved")

        return True

    def get_files(self):
        """Full path of the project file and every file it references"""
        if self.filename is None:
            return []

        c = self.db.cursor()
        query = (
            "SELECT filename FROM ui UNION SELECT filename FROM css "
            "UNION SELECT gresources_filename FROM gresource WHERE resource_type='gresources';"
        )
        names = [row[0] for row in c.execute(query) if row[0]]
        c.close()

        return [self.filename] + [os.path.join(self.dirname, name) for name in names]

    def __get_import_errors(self):
        errors = self.db.errors

        if not len(errors):
            return (None, None)

        msgs = []
        detail_msg = []

        msgs_strings = {
            "unknown-type": (_("one unknown class '{detail}'"), _("{n} unknown classes ({detail})")),
            "unknown-property": (_("one unknown property '{detail}'"), _("{n} unknown properties ({detail})")),
            "unknown-signal": (_("one unknown signal '{detail}'"), _("{n} unknown signals ({detail})")),
            "unknown-tag": (_("one unknown tag '{detail}'"), _("{n} unknown tags ({detail})")),
            "unknown-attr": (_("one unknown attribute '{detail}'"), _("{n} unknown attributes ({detail})")),
            "missing-attr": (_("one missing attribute '{detail}'"), _("{n} missing attributes ({detail})")),
            "not-inline-object": (_("one wrong inline object '{detail}'"), _("{n} wrong inline object ({detail})")),
            "template-missing-parent": (
                _("a missing parent attribute for template '{detail}'"),
                _("{n} missing parent attributes for the following templates ({detail})")
            ),
        }

        detail_strings = {
            "unknown-type": _("xml:{line} unknown class '{detail}'"),
            "unknown-property": _("xml:{line} unknown property '{detail}'"),
            "unknown-signal": _("xml:{line} unknown signal '{detail}'"),
            "unknown-tag": _("xml:{line} unknown tag '{detail}'"),
            "unknown-attr": _("xml:{line} unknown attribute '{detail}'"),
            "missing-attr": _("xml:{line} missing attribute '{detail}'"),
            "not-inline-object": _("xml:{line} not an inline object '{detail}'"),
            "template-missing-parent": _("xml:{line} missing template parent attribute '{detail}'"),
        }

        detail = []

        # Line by line details
        for error_type in errors:
            error = errors[error_type]

            # Error summary
            n = len(error)
            list = ", ".join(error.keys())
            msgs.append(ngettext(*msgs_strings[error_type], n).format(n=n, detail=list))

            # Error details
            for key in error:
                lines = error[key]
                for line in lines:
                    detail.append((line, error_type, key))

        # Sort errors by line
        detail = sorted(detail, key=lambda x: x[0])

        # Generate errors by line
        for line, error_type, key in detail:
            detail_msg.append(detail_strings[error_type].format(line=line, detail=key))

        return (msgs, detail_msg)

    def __enable_used_libraries(self, root):
        """
        Types from a disabled library are imported as a single custom fragment that can
        not be edited, so enable every library the file needs.
        """
        required = {node.get("lib") for node in root.iterfind("requires")}
        types = {node.get("class") for node in root.iter("object")}
        types |= {node.get("parent") for node in root.iter("template")}

        for library_id, info in self.library_info.items():
            if info.third_party and not info.enabled and (library_id in required or types & info.type_info.keys()):
                logger.info(f"Enabling {library_id}, used by the imported file")
                info.enabled = True

    def import_file(self, filename, overwrite=False):
        start = time.monotonic()

        self.history_push(_('Import file "{filename}"').format(filename=filename))

        self.foreign_keys = False

        # Remove old UI
        old_ui = None
        links, notes = [], []
        if overwrite:
            row = self.db.execute("SELECT ui_id FROM ui WHERE filename=?;", (filename,)).fetchone()
            links, notes = (self.db.export_links(row[0]), self.db.export_notes(row[0])) if row else ([], [])
            row = self.db.execute("DELETE FROM ui WHERE filename=? RETURNING ui_id;", (filename,)).fetchone()
            ui_id, = row if row else (None, )
            old_ui = self.get_object_by_id(ui_id)
            if filename in self._file_state:
                self._file_state.pop(filename)

        # Import file
        if filename.endswith(".blp"):
            root, relpath = self.__parse_blp_file(filename)
        else:
            root, relpath = self.__parse_xml_file(filename)

        self.__enable_used_libraries(root)
        ui_id = self.db.import_from_node(root, relpath)
        self.db.import_links(ui_id, links)
        self.db.import_notes(ui_id, notes)
        self.foreign_keys = True

        import_end = time.monotonic()

        # Populate UI
        if old_ui:
            self.__remove_ui(old_ui)

        self.__populate_ui(ui_id)

        self.history_pop()

        logger.info(f"Import took: {import_end - start}")
        logger.info(f"UI update: {time.monotonic() - import_end}")

        # Get parsing errors
        msgs, detail_msg = self.__get_import_errors()
        self.db.errors = None

        ui = self.get_object_by_id(ui_id)

        return (ui, msgs, detail_msg)

    def __check_code(self, ui, root):
        """What the import accepts but would make a UI that can not be loaded"""
        names = {}
        for node in root.iter("object", "menu", "lookup", "constant", "closure"):
            name = node.get("id")
            if name in names:
                raise AakaarCodeError(_("the name “{name}” is used twice").format(name=name), node.sourceline)
            if name:
                names[name] = node

        # Other files depend on the class
        template = self.get_object_by_id(ui.ui_id, ui.template_id) if ui.template_id else None
        if template and template.name:
            node = root.find("template")
            used = self.db.execute(
                "SELECT count(*) FROM object WHERE type_id=? AND ui_id != ?;", (template.name, ui.ui_id)
            ).fetchone()[0]
            if used and (node is None or node.get("class") != template.name):
                raise AakaarCodeError(_("other files use the class “{name}”, it can not be renamed or removed here").format(
                    name=template.name
                ), node.sourceline if node is not None else None)

    def __parse_code(self, text):
        try:
            # libxml2 refuses a string with an encoding declaration
            return etree.fromstring(text.encode())
        except etree.XMLSyntaxError as e:
            raise AakaarCodeError(e.msg.rsplit(", line ", 1)[0], e.lineno)

    def __replace_from_code(self, message, remove, load):
        """Run remove and load as one undo step. Nothing changes if the code has something unsupported"""
        self.db.foreign_keys = False

        try:
            self.history_push(message)
            remove()
            load()

            msgs, detail_msg = self.__get_import_errors()
            if msgs:
                raise AakaarCodeError("\n".join(detail_msg))

            self.db.execute("INSERT INTO history (history_id, command) VALUES (?, 'POP')", (self.history_index_max + 1,))
            self.db.commit()
        except AakaarCodeError:
            self.db.conn.rollback()
            self.db.forget()
            raise
        except Exception as e:
            self.db.conn.rollback()
            self.db.forget()
            # The import does not always survive a missing attribute, which is reported before
            msgs, detail_msg = self.__get_import_errors() if self.db.errors else (None, None)
            logger.debug("Error loading code", exc_info=True)
            raise AakaarCodeError("\n".join(detail_msg) if msgs else str(e))
        finally:
            self.db.errors = None
            self.db.foreign_keys = True

    def set_ui_code(self, ui, text, links=None, notes=None):
        """
        Replace the contents of ui with a GtkBuilder XML string.
        The file, styles and templates that use it are kept, and the links and notes if there are no others for it.
        """
        root = self.__parse_code(text)
        self.__check_code(ui, root)
        self.__enable_used_libraries(root)

        ui_id = ui.ui_id
        selection = self.__get_selection_keys()
        n_items = ui.n_items
        # Taken before the names they had are gone
        links = self.db.export_links(ui_id) if links is None else links
        notes = self.db.export_notes(ui_id) if notes is None else notes

        def load():
            self.db.import_from_node(root, None, ui_id=ui_id)
            self.db.import_links(ui_id, links)
            self.db.import_notes(ui_id, notes)

        self.__replace_from_code(
            _("Edit the code of {name}").format(name=ui.display_name),
            lambda: self.db.remove_ui_objects(ui_id),
            load,
        )

        # The objects are new even if they have the same id
        prefix = f"{ui_id}."
        for key in [key for key in self._object_id if isinstance(key, str) and key.startswith(prefix)]:
            obj = self._object_id.pop(key)
            self.__selection_forget(obj)
            obj._disconnect_ui(ui)
        kept = self.__selection

        self.__update_replaced_template(ui)
        ui.items_changed(0, n_items, ui.n_items)
        ui.notify("n-items")
        self.emit("ui-changed", ui, "code")
        self.emit("notes-changed")
        # The tree selects something else when its row goes away
        self.set_selection(kept or self.__find_selection(selection))
        self.emit("changed")

    def __update_replaced_template(self, ui):
        type_id, template_id = self.__template_info.get(ui.ui_id, (None, None))
        template = self.get_object_by_id(ui.ui_id, ui.template_id) if ui.template_id else None

        if template is None or template.name != type_id:
            self.__update_template_type_info(ui)
        elif type_id:
            info = self.type_info[type_id]
            info.parent_id = template.type_id
            info.parent = self.type_info.get(template.type_id, None)
            self.__template_info[ui.ui_id] = (type_id, ui.template_id)

    def set_gresource_code(self, gresource, text):
        """Replace the contents of a gresources bundle with an XML string"""
        root = self.__parse_code(text)
        gresource_id = gresource.gresource_id
        n_items = gresource.n_items
        rows = self.db.execute(
            """
            WITH RECURSIVE tree(gresource_id, depth) AS (
              SELECT gresource_id, 0 FROM gresource WHERE parent_id=?
              UNION ALL
              SELECT g.gresource_id, tree.depth + 1 FROM gresource AS g JOIN tree ON g.parent_id = tree.gresource_id
            )
            SELECT gresource_id FROM tree ORDER BY depth DESC, gresource_id DESC;
            """,
            (gresource_id,),
        ).fetchall()

        self.__replace_from_code(
            _("Edit the code of {name}").format(name=gresource.display_name),
            lambda: self.db.executemany("DELETE FROM gresource WHERE gresource_id=?;", rows),
            lambda: self.db.import_gresource_from_node(root, None, gresource_id=gresource_id),
        )

        selection = self.__selection
        for row in rows:
            if old := self.__gresource_id.pop(row[0], None):
                self.__selection_forget(old)
        kept = self.__selection

        gresource.items_changed(0, n_items, gresource.n_items)
        gresource.notify("n-items")
        self.set_selection(kept or ([gresource] if selection else []))
        self.emit("changed")

    def __selection_forget(self, obj):
        """Like __selection_remove() for when something else is going to be selected right after"""
        if obj in self.__selection:
            self.__selection = [o for o in self.__selection if o is not obj]

    def __get_selection_keys(self):
        """What is needed to find the selection again if the objects are replaced"""
        return [
            (obj.ui_id, obj.object_id, obj.name, obj.type_id) for obj in self.__selection if isinstance(obj, AakaarObject)
        ]

    def __find_selection(self, keys):
        """What replaced the selected objects, or at least the same UI"""
        found = []
        for ui_id, object_id, name, type_id in keys:
            obj = self.get_object_by_name(ui_id, name) if name else None
            if obj is None:
                obj = self.get_object_by_id(ui_id, object_id)
                obj = obj if obj and obj.type_id == type_id and (obj.name or None) == (name or None) else None
            if obj:
                found.append(obj)

        ui = self.get_object_by_id(keys[0][0]) if keys else None
        return found or ([ui] if ui else [])

    def _list_supported_files(self, dirpath, step_cb=None):
        def read_dir(path):
            retval = []

            with os.scandir(path) as it:
                for entry in it:
                    root, ext = os.path.splitext(entry.name)
                    if ext in [".ui", ".blp", ".css", ".xml"] and entry.is_file():
                        retval.append(entry.path)
                        if step_cb:
                            step_cb()
                    elif entry.is_dir():
                        retval += read_dir(entry.path)

            return retval
        ui_graph = {}
        ui_node_template = {}

        for filename in read_dir(dirpath):
            try:
                if filename.endswith(".blp"):
                    root, relpath = self.__parse_blp_file(filename)
                elif filename.endswith(".ui"):
                    root, relpath = self.__parse_xml_file(filename)
                elif filename.endswith(".css") or filename.endswith(".gresource.xml"):
                    ui_graph[filename] = []

                    if step_cb:
                        step_cb()
                    continue
                else:
                    continue
            except Exception as e:
                logger.warning(e)
                continue

            template = root.find("template")
            if template is not None:
                ui_node_template[template.get("class")] = filename

            dependencies = set()
            for node in root.iterfind(".//object"):
                klass = node.get("class", None)

                if klass in self.type_info:
                    continue

                dependencies.add(klass)

            ui_graph[filename] = list(dependencies)

            if step_cb:
                step_cb()

        # Replace dependencies with nodes
        ui_node_graph = {}
        for filename, dependencies in ui_graph.items():
            ui_node_graph[filename] = [ui_node_template[key] for key in dependencies if key in ui_node_template]

        try:
            ts = TopologicalSorter(ui_node_graph)
            sorted_ui_nodes = list(ts.static_order())
        except CycleError as e:
            logger.warning(f"Dependency cycle detected: {e}")
            raise Exception(_("Could not load project because of dependency cycle"))

        return sorted_ui_nodes

    def import_gresource(self, filename, overwrite=False):
        self.history_push(_('Import GResource "{filename}"').format(filename=filename))

        # Remove old UI
        old_gresource = None
        if overwrite:
            row = self.db.execute(
                "DELETE FROM gresource WHERE resource_type='gresources' AND gresources_filename=? RETURNING gresource_id;",
                (filename, )
            ).fetchone()
            gresource_id, = row if row else (None, )
            old_gresource = self.get_gresource_by_id(gresource_id)
            if filename in self._file_state:
                self._file_state.pop(filename)

        root, relpath = self.__parse_xml_file(filename)
        gresource_id = self.db.import_gresource_from_node(root, relpath)

        # Populate UI
        if old_gresource:
            self.__remove_gresource(old_gresource)
        self.__populate_gresource(gresource_id)

        self.history_pop()
        return self.get_gresource_by_id(gresource_id)

    def __selection_remove(self, obj):
        if obj not in self.__selection:
            return

        try:
            self.__selection.remove(obj)
        except Exception:
            logger.warning(f"Error removing {obj} from selection", exc_info=True)
        else:
            self.emit("selection-changed")

    def _get_basename_relpath(self, filename):
        if filename is None:
            return (None, None)

        basename = os.path.basename(filename)
        if self.filename:
            dirname = os.path.dirname(self.filename)

            if filename != basename:
                relpath = os.path.relpath(filename, dirname)
            else:
                relpath = basename
        else:
            relpath = None

        return (basename, relpath)

    def __add_ui(
        self,
        emit,
        ui_id,
        template_id=None,
        name=None,
        filename=None,
        description=None,
        copyright=None,
        authors=None,
        license_id=None,
        translation_domain=None,
        comment=None,
        custom_fragment=None,
    ):
        ui = AakaarUI(project=self, ui_id=ui_id)

        self._object_id[ui_id] = ui
        self.__update_template_type_info(ui)

        if emit:
            self.emit("ui-added", ui)

        return ui

    def add_ui(self, filename=None, requirements={}):
        basename, relpath = self._get_basename_relpath(filename)

        try:
            self.history_push(_("Add UI {basename}").format(basename=basename or ""))
            ui_id = self.db.add_ui(basename, relpath, requirements)
            self.db.commit()
            self.history_pop()
        except Exception:
            return None
        else:
            return self.__add_ui(True, ui_id, None, basename, relpath)

    def __remove_ui(self, ui):
        self._object_id.pop(ui.ui_id, None)
        self.__selection_remove(ui)
        self.emit("ui-removed", ui)

    def remove_ui(self, ui):
        try:
            self.history_push(_('Remove UI "{name}"').format(name=ui.display_name))

            # Remove template object first, to properly handle instances removal
            template_id = ui.template_id
            if template_id:
                obj = self.get_object_by_id(ui.ui_id, template_id)
                if obj:
                    self.remove_object(obj)

            self.db.execute("DELETE FROM ui WHERE ui_id=?;", (ui.ui_id,))
            self.history_pop()
            self.db.commit()
        except Exception as e:
            logger.warning(f"Error removing UI {ui}: {e}")
        else:
            self.__remove_ui(ui)

    def get_ui_list(self):
        c = self.db.cursor()

        retval = []
        for row in c.execute("SELECT ui_id FROM ui ORDER BY ui_id;"):
            ui = self.get_object_by_id(row[0])

            if ui:
                retval.append(ui)

        c.close()
        return retval

    def __add_css(self, emit, css_id, filename=None, priority=None, is_global=None, css=None):
        css_object = AakaarCSS(project=self, css_id=css_id)
        self.__css_id[css_id] = css_object
        if emit:
            self.emit("css-added", css_object)

        return css_object

    def add_css(self, filename=None):
        basename, relpath = self._get_basename_relpath(filename)

        try:
            self.history_push(_("Add CSS {basename}").format(basename=basename or ""))
            if filename and os.path.exists(filename):
                with open(filename, "r") as fd:
                    css = fd.read()
            else:
                css = None

            css_id = self.db.add_css(relpath, css=css, priority=600, is_global=True)
            self.db.commit()
            self.history_pop()
        except Exception:
            logger.warning("Tried to add CSS", exc_info=True)
            return None
        else:
            return self.__add_css(True, css_id, relpath)

    def __remove_css(self, css):
        self.__css_id.pop(css.css_id, None)
        self.__selection_remove(css)
        self.emit("css-removed", css)

    def remove_css(self, css):
        try:
            self.history_push(_('Remove CSS "{name}"').format(name=css.display_name))
            self.db.execute("DELETE FROM css WHERE css_id=?;", (css.css_id,))
            self.history_pop()
            self.db.commit()
            self.__remove_css(css)
        except Exception as e:
            logger.warning(e)

    def __add_gresource(
        self,
        emit,
        gresource_id,
        resource_type,
        parent_id=None,
        position=None,
        gresources_filename=None,
        gresource_prefix=None,
        file_filename=None,
        file_compressed=None,
        file_preprocess=None,
        file_alias=None,
    ):
        gresource = AakaarGResource(project=self, gresource_id=gresource_id, resource_type=resource_type)
        self.__gresource_id[gresource_id] = gresource
        if emit:
            self.emit("gresource-added", gresource)

        return gresource

    def add_gresource(
        self,
        resource_type,
        parent_id=None,
        gresources_filename=None,
        gresource_prefix=None,
        file_filename=None,
        file_compressed=None,
        file_preprocess=None,
        file_alias=None,
    ):
        try:
            if resource_type == "gresources":
                basename, relpath = self._get_basename_relpath(gresources_filename)
                self.history_push(_("Add GResource {basename}").format(basename=basename))
            elif resource_type == "gresource":
                self.history_push(_("Add GResource prefix {prefix}").format(prefix=gresource_prefix))
            elif resource_type == "file":
                self.history_push(_("Add GResource file {filename}").format(filename=file_filename))

            gresource_id = self.db.add_gresource(
                resource_type,
                parent_id=parent_id,
                gresources_filename=gresources_filename,
                gresource_prefix=gresource_prefix,
                file_filename=file_filename,
                file_compressed=file_compressed,
                file_preprocess=file_preprocess,
                file_alias=file_alias,
            )
            self.db.commit()
            self.history_pop()
        except Exception:
            logger.warning("Tried to add GResource", exc_info=True)
            return None
        finally:
            gresource = self.__add_gresource(True, gresource_id, resource_type)
            gresource._update_new_parent()

        return gresource

    def __remove_gresource(self, gresource):
        if gresource is None:
            logger.warning("Tried to remove a None GResource", exc_info=True)
            return

        self.__selection_remove(gresource)
        self.__gresource_id.pop(gresource.gresource_id, None)
        self.emit("gresource-removed", gresource)

    def remove_gresource(self, gresource):
        try:
            parent_id = gresource.parent_id

            gresource._save_last_known_parent_and_position()
            self.history_push(_('Remove GResource "{name}"').format(name=gresource.display_name))
            self.db.execute("DELETE FROM gresource WHERE gresource_id=?;", (gresource.gresource_id,))

            # Update position
            if parent_id:
                self.db.update_gresource_children_position(parent_id)

            self.history_pop()
            self.db.commit()
        except Exception as e:
            logger.warning(f"Error removing gresource {e}", exc_info=True)
        finally:
            self.__remove_gresource(gresource)
            gresource._remove_from_old_parent()

    def get_css_providers(self):
        return list(self.__css_id.values())

    def __add_object(
        self,
        emit,
        ui_id,
        object_id,
        obj_type,
        name=None,
        parent_id=None,
        internal=None,
        child_type=None,
        comment=None,
        position=0,
        custom_fragment=None,
        custom_child_fragment=None,
    ):
        obj = AakaarObject(project=self, ui_id=ui_id, object_id=object_id, info=self.type_info.get(obj_type))
        self._object_id[f"{ui_id}.{object_id}"] = obj

        if emit:
            self.emit("object-added", obj)

        return obj

    def find_type(self, type_id):
        """Also in a library which is switched on by adding one of its elements"""
        if info := self.type_info.get(type_id, None):
            return info
        libraries = [library for library in self.library_info.values() if library.is_on_demand]
        return next((library.type_info[type_id] for library in libraries if type_id in library.type_info), None)

    def switch_on_library_of(self, type_id):
        """If there is one for it which is not on yet"""
        if type_id not in self.type_info and (info := self.find_type(type_id)):
            self.library_info[info.library_id].enabled = True

    def _check_can_add(self, obj_type, parent_type):
        if constants.EXTERNAL_TYPE in [obj_type, parent_type] or constants.CUSTOM_TYPE in [obj_type, parent_type]:
            return False

        obj_info = self.find_type(obj_type)
        parent_info = self.type_info.get(parent_type, None)

        if obj_info is None or parent_info is None:
            return False

        if parent_info.is_a("GtkWidget"):
            # In Gtk 3 only GtkWidget can be a child
            # on Gtk 4 on the other hand there are types that can have GObjects as children
            if self.target_tk == "gtk+-3.0" and not obj_info.is_a("GtkWidget"):
                return False

            # GtkWindow can not be a child
            if obj_info.is_a("GtkWindow"):
                return False

            return parent_info.layout == "container"
        else:
            return True

    def add_object(
        self,
        ui_id,
        obj_type,
        name=None,
        parent_id=None,
        layout=None,
        position=None,
        child_type=None,
        inline_property=None,
        internal=None,
        inline_binding_expression=False,
    ):
        if parent_id:
            parent = self.get_object_by_id(ui_id, parent_id)
            if parent is None:
                return None

            if not self._check_can_add(obj_type, parent.type_id):
                return None

        obj_name = name if name is not None else obj_type
        self.switch_on_library_of(obj_type)

        # Half an object is worse than none
        self.db.execute("SAVEPOINT add_object;")

        try:
            self.history_push(_("Add object {name}").format(name=obj_name))
            object_id = self.db.add_object(
                ui_id,
                obj_type,
                name,
                parent_id,
                layout=layout,
                position=position,
                inline_property=inline_property,
                child_type=child_type,
                internal=internal,
                inline_binding_expression=inline_binding_expression,
            )
            self.history_pop()
        except Exception as e:
            self.db.execute("ROLLBACK TO add_object;")
            self.db.forget()
            self.db.execute("RELEASE add_object;")
            logger.warning(f"Error adding object {obj_name}: {e}")
            return None

        self.db.execute("RELEASE add_object;")
        self.db.commit()

        obj = self.__add_object(True, ui_id, object_id, obj_type, name, parent_id, position=position)
        obj._update_new_parent()

        return obj

    def __remove_object(self, obj, template_ui=None, template_instances=None, inline_properties=None):
        ui_id = obj.ui_id
        object_id = obj.object_id

        if template_ui is not None:
            self.__update_template_type_info(template_ui)

        # Remove all object of this template class
        if template_instances is not None:
            for tmpl_obj in template_instances:
                self.__remove_object(tmpl_obj)

        # Clear references to this object
        if inline_properties is not None:
            for prop in inline_properties:
                prop.inline_object_id = 0

        self.__selection_remove(obj)

        self._object_id.pop(f"{ui_id}.{object_id}", None)

        self.emit("object-removed", obj)

    def __get_descendant_keys(self, obj):
        rows = self.db.execute(
            """
            WITH RECURSIVE tree(object_id) AS (
              SELECT object_id FROM object WHERE ui_id=? AND parent_id=?
              UNION
              SELECT o.object_id FROM object AS o JOIN tree ON o.parent_id = tree.object_id WHERE o.ui_id=?
            )
            SELECT object_id FROM tree;
            """,
            (obj.ui_id, obj.object_id, obj.ui_id),
        ).fetchall()
        return [f"{obj.ui_id}.{row[0]}" for row in rows]

    def remove_object(self, obj, allow_internal_removal=False):
        if not allow_internal_removal and obj.internal:
            raise Exception(_("Internal objects can not be removed"))

        # They go away with it
        children = [self._object_id[key] for key in self.__get_descendant_keys(obj) if key in self._object_id]

        try:
            was_selected = obj in self.__selection or any(child in self.__selection for child in children)
            parent = obj.parent

            template_ui = None
            template_instances = None

            ui_id = obj.ui_id
            object_id = obj.object_id
            parent_id = obj.parent_id

            # We need to call this before removing an object from the DB to know where is was in the GListModel
            obj._save_last_known_parent_and_position()

            if obj.ui.template_id == obj.object_id:
                template_ui = obj.ui
                template_instances = []

                for row in self.db.execute("SELECT ui_id, object_id FROM object WHERE type_id=?;", (obj.name,)):
                    obj_ui_id, obj_object_id = row
                    tmpl_obj = self.get_object_by_id(obj_ui_id, obj_object_id)
                    if tmpl_obj:
                        tmpl_obj._save_last_known_parent_and_position()
                        template_instances.append(tmpl_obj)

            name = obj.name if obj.name is not None else obj.type_id
            inline_properties = []
            self.history_push(_("Remove object {name}").format(name=name))

            # What was linked to it has nothing to do anymore
            for source_id, signal_pk in self.db.get_signals_linked_to(ui_id, object_id):
                source = self.get_object_by_id(ui_id, source_id)
                source.remove_signal(source.signals_dict[signal_pk])

            # Something else can get the same id
            self.set_hidden([obj, *children], False)

            # Nor what is different about it on small screens
            for gone in [obj, *children]:
                rename_in_rules(self, ui_id, gone.name, None)

            # Clear inline references to this object if any
            for row in self.db.execute(
                "SELECT object_id, property_id FROM object_property WHERE ui_id=? AND inline_object_id=?;",
                (ui_id, object_id)
            ):
                inline_object_id, inline_property_id = row
                inline_obj = self.get_object_by_id(ui_id, inline_object_id)
                inline_properties.append(inline_obj.properties_dict[inline_property_id])

            self.db.execute(
                "DELETE FROM object_property WHERE ui_id=? AND inline_object_id=?;",
                (ui_id, object_id)
            )

            if template_instances is not None and len(template_instances):
                self.db.execute("DELETE FROM object WHERE type_id=?;", (obj.name,))

            self.db.execute("DELETE FROM object WHERE ui_id=? AND object_id=?;", (ui_id, object_id))

            # Update position
            self.db.update_children_position(ui_id, parent_id)

            self.history_pop()
            self.db.commit()
        except Exception as e:
            logger.warning(f"Error removing object {obj}: {e}")
        finally:
            for child in children:
                self.__selection_forget(child)
                self._object_id.pop(f"{child.ui_id}.{child.object_id}", None)
            self.__remove_object(obj, template_ui, template_instances, inline_properties)
            obj._remove_from_old_parent()

            # Select parent if removed object was selected
            if was_selected and parent:
                self.set_selection([parent])

    def remove_library_objects(self, info):
        self.history_push(_("Remove objects from {library}").format(library=info.library_id))

        to_remove = set()

        for row in self.db.execute(
            "SELECT ui_id, object_id FROM object AS o, type AS t WHERE o.type_id=t.type_id AND t.library_id=?;",
            (info.library_id,)
        ).fetchall():
            ui_id, object_id = row
            obj = self.get_object_by_id(ui_id, object_id)
            to_remove.add((obj, str(obj)))

        for obj, name in to_remove:
            if self.db.execute(
                "SELECT COUNT(object_id) FROM object WHERE ui_id=? AND object_id=?;", (obj.ui_id, obj.object_id)
            ).fetchone()[0] == 1:
                self.remove_object(obj)

        self.history_pop()

    def get_selection(self):
        return self.__selection

    def set_selection(self, selection):
        if self._ignore_selection or not isinstance(selection, list) or self.__selection == selection:
            return

        for obj in selection:
            if isinstance(obj, AakaarUI):
                pass
            elif isinstance(obj, AakaarObject):
                pass
            elif isinstance(obj, AakaarCSS):
                pass
            elif isinstance(obj, AakaarGResource):
                pass
            else:
                logger.warning(f"Unknown object type {obj}")
                return

        self.__selection = selection
        self.emit("selection-changed")

    def get_object_by_key(self, key):
        if type(key) is int:
            return self._object_id.get(key, None)

        if type(key) is not str:
            logger.warning(f"Wrong key type {type(key)} {key}", exc_info=True)

        obj = self._object_id.get(key, None)

        if obj:
            return obj

        tokens = key.split(".")

        # Check all tokens are numeric
        for token in tokens:
            if not token.isnumeric():
                logger.warning(f"Error in object key {key}", exc_info=True)
                return None

        ui_id, object_id = [int(x) for x in tokens]

        row = self.db.execute("SELECT * FROM object WHERE ui_id=? AND object_id=?;", (ui_id, object_id)).fetchone()
        if row:
            return self.__add_object(False, *row)

        # FIXME: return dummy object?
        return None

    def get_object_by_id(self, ui_id, object_id=None):
        if object_id is None:
            return self.get_object_by_key(ui_id)

        return self.get_object_by_key(f"{ui_id}.{object_id}")

    def get_object_by_name(self, ui_id, name):
        c = self.db.execute("SELECT object_id FROM object WHERE ui_id=? AND name=?;", (ui_id, name))
        row = c.fetchone()
        return self.get_object_by_key(f"{ui_id}.{row[0]}") if row else None

    def get_ui_by_filename(self, filename):
        relpath = filename

        if self.filename:
            dirname = os.path.dirname(self.filename)
            relpath = os.path.relpath(filename, dirname)

        c = self.db.execute("SELECT ui_id FROM ui WHERE filename=?;", (relpath,))
        row = c.fetchone()
        return self.get_object_by_key(row[0]) if row else None

    def get_css_by_id(self, css_id):
        return self.__css_id.get(css_id, None)

    def get_gresource_by_id(self, key):
        obj = self.__gresource_id.get(key, None)

        if obj:
            return obj

        row = self.db.execute("SELECT * FROM gresource WHERE gresource_id=?;", (key,)).fetchone()
        return self.__add_gresource(False, *row) if row else None

    def __undo_redo_property_notify(self, obj, layout, prop, owner_id, property_id):
        properties = obj.layout_dict if layout else obj.properties_dict
        p = properties.get(property_id, None)

        if p and p.owner_id == owner_id and p.property_id == property_id:
            p.notify(prop)

    def __undo_redo_do(self, undo):
        c = self.db.cursor()

        # Get last command
        command, range_id, table, columns, table_pk, old_values, new_values = c.execute(
            "SELECT command, range_id, table_name, columns, table_pk, old_values, new_values FROM history WHERE history_id=?",
            (self.history_index,),
        ).fetchone()

        columns = json.loads(columns) if columns else None
        table_pk = json.loads(table_pk) if table_pk else None
        old_values = json.loads(old_values) if old_values else None
        new_values = json.loads(new_values) if new_values else None

        # Undo or Redo command
        if command == "INSERT":
            if undo:
                self.db.history_delete(table, table_pk)
            else:
                self.db.history_insert(table, new_values)

            self.__undo_redo_update_insert_delete(c, undo, command, table, columns, table_pk, old_values, new_values)
        elif command == "DELETE":
            if undo:
                self.db.history_insert(table, old_values)
            else:
                self.db.history_delete(table, table_pk)

            self.__undo_redo_update_insert_delete(c, undo, command, table, columns, table_pk, old_values, new_values)
        elif command == "UPDATE":
            if undo:
                self.db.history_update(table, columns, table_pk, old_values)
            else:
                self.db.history_update(table, columns, table_pk, new_values)

            self.__undo_redo_update_update(c, undo, command, table, columns, table_pk, old_values, new_values)
        elif command == "PUSH" or command == "POP":
            pass
        else:
            logger.warning(f"Error unknown history command {command}")

        c.close()

    def __undo_redo_update_update(self, c, undo, command, table, columns, pk, old_values, new_values):
        if table is None or command != "UPDATE":
            return

        for column in columns:
            # Update tree model and emit signals
            # We can not easily implement this using triggers because they are called
            # even if the transaction is rollback because of a FK constraint
            if table == "object":
                obj = self.get_object_by_id(pk[0], pk[1])
                if obj:
                    obj.notify(column)
            elif table == "object_property":
                obj = self.get_object_by_id(pk[0], pk[1])
                self.__undo_redo_property_notify(obj, False, column, pk[2], pk[3])
            elif table == "object_layout_property":
                child = self.get_object_by_id(pk[0], pk[2])
                self.__undo_redo_property_notify(child, True, column, pk[3], pk[4])
            elif table == "object_signal":
                obj = self.get_object_by_id(old_values[1], old_values[2])
                if obj:
                    signal = obj.signals_dict[pk[0]]
                    if signal:
                        signal.notify(column)
            elif table == "object_data":
                obj = self.get_object_by_id(pk[0], pk[1])
                if obj:
                    data = obj.data_dict.get(f"{pk[2]}.{pk[4]}", None)
                    if data:
                        data.notify(column)
            elif table == "object_data_arg":
                obj = self.get_object_by_id(pk[0], pk[1])
                if obj:
                    data = obj.data_dict.get(f"{pk[2]}.{pk[4]}", None)
                    if data:
                        data._arg_changed(pk[5])
                        data.notify(column)
            elif table == "ui":
                obj = self.get_object_by_id(pk[0])
                if obj:
                    obj.notify(column)
            elif table == "ui_library":
                ui = self.get_object_by_id(pk[0])
                if ui:
                    ui._library_changed(pk[1])
            elif table == "css":
                obj = self.get_css_by_id(pk[0])
                if obj:
                    obj.notify(column)
            elif table == "gresource":
                obj = self.get_gresource_by_id(pk[0])
                if obj:
                    obj.notify(column)

    def __undo_redo_update_insert_delete(self, c, undo, command, table, columns, pk, old_values, new_values):
        if table is None:
            return

        removing = (command == "INSERT" and undo) or (command == "DELETE") and not undo
        row = old_values if command == "DELETE" else new_values

        if table == "object_property":
            obj = self.get_object_by_id(pk[0], pk[1])
            self.__undo_redo_property_notify(obj, False, "value", pk[2], pk[3])
        elif table == "object_layout_property":
            child = self.get_object_by_id(pk[0], pk[2])
            self.__undo_redo_property_notify(child, True, "value", pk[3], pk[4])
        elif table in ["object", "ui", "css", "gresource"]:
            if removing:
                if table == "object":
                    if obj := self.get_object_by_id(pk[0], pk[1]):
                        self.__remove_object(obj)
                elif table == "ui":
                    obj = self.get_object_by_id(pk[0])
                    self.__remove_ui(obj)
                elif table == "css":
                    obj = self.get_css_by_id(pk[0])
                    self.__remove_css(obj)
                elif table == "gresource":
                    obj = self.get_gresource_by_id(pk[0])
                    self.__remove_gresource(obj)
            else:
                if table == "ui":
                    self.__add_ui(True, *row)
                elif table == "object":
                    obj = self.__add_object(True, *row)

                    if obj.ui.template_id == obj.object_id:
                        self.__update_template_type_info(obj.ui)
                elif table == "css":
                    self.__add_css(True, *row)
                elif table == "gresource":
                    self.__add_gresource(True, *row)
        elif table in ["object_signal", "object_data", "object_data_arg"]:
            if table == "object_signal":
                obj = self.get_object_by_id(row[1], row[2])
                if removing:
                    for signal in obj.signals:
                        if signal.signal_pk == row[0]:
                            obj._remove_signal(signal)
                            break
                else:
                    obj._add_signal(row[0], row[3], row[4], row[5], row[6], row[7], row[8], row[9])
            elif table == "object_data":
                obj = self.get_object_by_id(row[0], row[1])

                if removing:
                    data = obj.data_dict.get(f"{row[2]}.{row[4]}", None)
                    if data:
                        if data.parent:
                            data.parent._remove_child(data)
                        else:
                            obj._remove_data(data)
                else:
                    owner_id, data_id, id, parent_id = row[2], row[3], row[4], row[6]

                    parent = obj.data_dict.get(f"{owner_id}.{parent_id}", None)

                    if parent:
                        parent._add_child(owner_id, data_id, id)
                    else:
                        info = self.type_info.get(owner_id)
                        taginfo = None

                        if info:
                            r = self.db.execute(
                                "SELECT key FROM type_data WHERE owner_id=? AND data_id=?;",
                                (owner_id, data_id)
                            ).fetchone()

                            data_key = r[0] if r else None
                            if data_key:
                                taginfo = info.get_data_info(data_key)

                        obj._add_data(owner_id, data_id, id, info=taginfo)
            elif table == "object_data_arg":
                obj = self.get_object_by_id(pk[0], pk[1])
                if obj:
                    data = obj.data_dict.get(f"{pk[2]}.{pk[4]}", None)
                    if data:
                        data._arg_changed(pk[5])
        elif table == "css_ui":
            obj = self.get_css_by_id(pk[0])
            if obj:
                obj.notify("provider-for")
        elif table == "ui_library":
            ui = self.get_object_by_id(pk[0])
            if ui:
                ui._library_changed(pk[1])

    def __db_freeze(self):
        self.history_enabled = False
        self.db.foreign_keys = False
        self.db.ignore_check_constraints = True

    def __db_thaw(self):
        self.db.foreign_keys = True
        self.db.ignore_check_constraints = False
        self.history_enabled = True

    def clear_history(self):
        self.history_index = 0
        self.db.clear_history()
        self.emit("changed")

    def __undo_redo_get_children(self, parent):
        return [parent.get_item(i) for i in range(parent.get_n_items())]

    def __undo_redo_is_listed(self, parent):
        if isinstance(parent, AakaarUI):
            return self.get_object_by_id(parent.ui_id) is parent
        elif isinstance(parent, AakaarObject):
            return self.get_object_by_id(parent.ui_id, parent.object_id) is parent

        return self.get_gresource_by_id(parent.gresource_id) is parent

    def __undo_redo_get_parents(self, command, range_id):
        """Every parent which can get different children, with the ones it has now"""
        if command in ["PUSH", "POP"]:
            first, last = sorted([range_id, self.history_index])
        else:
            first = last = self.history_index

        parents = {}
        for table, *values in self.db.execute(
            """
            SELECT table_name, old_values, new_values FROM history
            WHERE history_id BETWEEN ? AND ? AND table_name IN ('object', 'gresource');
            """,
            (first, last),
        ).fetchall():
            for row in [json.loads(value) for value in values if value]:
                if table == "object":
                    key = (table, row[0], row[4])
                    parent = self.get_object_by_id(row[0], row[4]) if key not in parents else None
                else:
                    key = (table, row[2])
                    parent = self.get_gresource_by_id(row[2]) if key not in parents and row[2] else None

                if parent:
                    parents[key] = (parent, self.__undo_redo_get_children(parent))

        return list(parents.values())

    def __undo_redo(self, undo):
        selection = self.get_selection()
        selection_keys = self.__get_selection_keys()

        command, range_id, table = self.db.execute(
            "SELECT command, range_id, table_name FROM history WHERE history_id=?", (self.history_index,)
        ).fetchone()

        parents = self.__undo_redo_get_parents(command, range_id)

        try:
            self.__db_freeze()

            if command == "POP":
                if undo:
                    self.history_index -= 1
                    while range_id < self.history_index:
                        self.__undo_redo_do(True)
                        self.history_index -= 1
                else:
                    logger.warning("Error on undo/redo stack: we should not try to redo a POP command")
            elif command == "PUSH":
                if not undo:
                    while range_id > self.history_index:
                        self.history_index += 1
                        self.__undo_redo_do(undo)
                else:
                    logger.warning("Error on undo/redo stack: we should not try to undo a PUSH command")
            else:
                # Undo / Redo in DB
                self.__undo_redo_do(undo)

            self.__db_thaw()
        except sqlite3.Error as e:
            self.__db_thaw()
            self.clear_history()
            raise e

        # Update GListModel, only once per parent because the DB is already in its final state
        for parent, old in parents:
            # Its own parent takes care of it if it is gone
            if not self.__undo_redo_is_listed(parent):
                continue

            new = self.__undo_redo_get_children(parent)
            n_old, n_new = len(old), len(new)

            start = 0
            while start < min(n_old, n_new) and old[start] is new[start]:
                start += 1

            end = 0
            while end < min(n_old, n_new) - start and old[n_old - 1 - end] is new[n_new - 1 - end]:
                end += 1

            if start == n_old == n_new:
                continue

            parent.items_changed(start, n_old - start - end, n_new - start - end)
            if n_old != n_new:
                parent.notify("n-items")

        self.set_selection(selection or self.__find_selection(selection_keys))

    def _get_object_list_names(self, ui_id, object_list):
        if object_list is None or object_list == "":
            return []

        # Object list stored as a list of integers separated with a ,
        ids = [int(id.strip()) for id in object_list.split(",")]
        names = []

        for id in ids:
            obj = self.get_object_by_id(ui_id, id)
            if obj:
                names.append(obj.name)

        return names

    def get_undo_redo_msg(self):
        """What undo and redo would do"""
        return self.__get_step_messages([self.history_index, self.history_index + 1])

    def get_history(self):
        """Every step as (history_index after it, message), the oldest first"""
        ends, index = [], 1
        ranges = dict(self.db.execute("SELECT history_id, range_id FROM history WHERE command='PUSH';").fetchall())
        while index <= self.history_index_max:
            # What is in a group belongs to its step
            end = ranges.get(index, None) or index
            ends.append(end)
            index = end + 1
        return list(zip(ends, self.__get_step_messages(ends)))

    def go_to_step(self, index):
        """Undo or redo until history_index is index, one of get_history() or 0"""
        while self.history_index > index:
            self.undo()
        while self.history_index < min(index, self.history_index_max):
            self.redo()

    def __get_step_messages(self, indexes):
        c = self.db.cursor()

        def get_type_data_name(owner_id, data_id):
            c.execute("SELECT key FROM type_data WHERE owner_id=? AND data_id=?;", (owner_id, data_id))
            row = c.fetchone()
            return f"{owner_id}:{row[0]}" if row is not None else f"{owner_id}:{data_id}"

        def get_msg_vars(table, column, data):
            retval = {"ui": "", "css": "", "obj": "", "prop": "", "value": "", "field": column}

            if data is None:
                return retval

            if table == "ui":
                ui_id = data[0]
                ui = self.get_object_by_id(ui_id)
                retval["ui"] = ui.display_name if ui else AakaarUI.get_display_name(ui_id, data[3])
            elif table == "ui_library":
                ui_id = data[0]
                ui = self.get_object_by_id(ui_id)
                retval["ui"] = ui.display_name if ui else AakaarUI.get_display_name(ui_id, None)
                retval["lib"] = data[1]
                retval["version"] = data[2]
            elif table == "css":
                retval["css"] = data[1]
            elif table == "css_ui":
                css_id = data[0]
                ui_id = data[1]

                css = self.get_css_by_id(css_id)
                ui = self.get_object_by_id(ui_id)

                retval["css"] = css.display_name if css else AakaarCSS.get_display_name(css_id, None)
                retval["ui"] = ui.display_name if ui else AakaarUI.get_display_name(ui_id, None)
            else:
                if table == "object_signal":
                    ui_id = data[1]
                    object_id = data[2]
                else:
                    ui_id = data[0]
                    object_id = data[1]

                if table == "object":
                    retval["obj"] = data[3] if data[3] is not None else data[2]
                else:
                    c.execute("SELECT type_id, name FROM object WHERE ui_id=? AND object_id=?", (ui_id, object_id))
                    row = c.fetchone()
                    if row is not None:
                        type_id, name = row
                        retval["obj"] = name if name is not None else type_id

                if table == "object_property":
                    property_id = data[3]

                    retval["prop"] = f'"{property_id}" {column}' if column else property_id
                    # Translators: This refers to "properties" in object property undo/redo messages
                    retval["prop_type"] = _("property")

                    if column == "translatable":
                        retval["value"] = _("True") if data[5] else _("False")
                    elif column == "comment":
                        retval["value"] = f'"{data[6]}"'
                    elif column == "translation_context":
                        retval["value"] = f'"{data[7]}"'
                    elif column == "translation_comments":
                        retval["value"] = f'"{data[8]}"'
                    else:
                        ui_id = data[0]
                        object_id = data[1]
                        owner_id = data[2]

                        value = data[4]

                        if AakaarPropertyInfo.type_is_accessible(owner_id):
                            retval["prop_type"] = {
                                # Translators: This refers to accessibility properties in object property undo/redo messages
                                "AakaarAccessibleProperty": _("a11y property"),
                                # Translators: This refers to accessibility relations in object property undo/redo messages
                                "AakaarAccessibleRelation": _("a11y relation"),
                                # Translators: This refers to accessibility states in object property undo/redo messages
                                "AakaarAccessibleState": _("a11y state"),
                                # Translators: This refers to accessibility actions in object property undo/redo messages
                                "AakaarAccessibleAction": _("a11y action"),
                            }.get(owner_id, None)

                            retval["prop"] = AakaarPropertyInfo.accessible_property_remove_prefix(owner_id, property_id)

                            if (
                                (info := self.type_info.get(owner_id, None))
                                and (pinfo := info.properties.get(property_id, None))
                                and pinfo.type_id == "AakaarAccessibleList"
                            ):
                                names = self._get_object_list_names(ui_id, value)
                                retval["value"] = ", ".join(names)
                            else:
                                retval["value"] = value
                        else:
                            retval["prop"] = f'"{property_id}"'
                            retval["value"] = value
                elif table == "object_layout_property":
                    retval["prop"] = f'"{data[4]}" {column}'

                    if column == "translatable":
                        retval["value"] = _("True") if data[5] else _("False")
                    elif column == "comment":
                        retval["value"] = f'"{data[7]}"'
                    elif column == "translation_context":
                        retval["value"] = f'"{data[8]}"'
                    elif column == "translation_comments":
                        retval["value"] = f'"{data[9]}"'
                    else:
                        retval["prop"] = f'"{data[4]}"'
                        retval["value"] = data[5]
                elif table == "object_signal":
                    retval["signal"] = data[4]
                elif table == "object_data":
                    retval["data"] = get_type_data_name(data[2], data[3])
                    retval["value"] = data[5]
                elif table == "object_data_arg":
                    data_name = get_type_data_name(data[2], data[3])
                    retval["data"] = f"{data_name} {data[5]}"
                    retval["value"] = data[6]

            return retval

        def get_msg(index):
            cmd = c.execute(
                """
                SELECT command, range_id, table_name, columns, message, old_values, new_values
                FROM history
                WHERE history_id=?
                """,
                (index,),
            ).fetchone()

            if cmd is None:
                return None
            command, range_id, table, columns, message, old_values, new_values = cmd

            columns = json.loads(columns) if columns else []

            if message is not None:
                return message

            if command == "DELETE":
                values = json.loads(old_values) if old_values else None
            else:
                values = json.loads(new_values) if new_values else None

            msg = (
                {
                    "ui": {
                        "INSERT": _("Create UI {ui}"),
                        "DELETE": _("Remove UI {ui}"),
                        "UPDATE": _("Update {field} of UI {ui}"),
                    },
                    "ui_library": {
                        "INSERT": _("Set {ui} {lib} to {version}"),
                        "DELETE": _("Remove {ui} {lib}"),
                        "UPDATE": _("Update {lib} of UI {ui} to {version}"),
                    },
                    "css": {
                        "INSERT": _("Add CSS provider {css}"),
                        "DELETE": _("Remove CSS provider {css}"),
                        "UPDATE": _("Update {field} of CSS provider {css}"),
                    },
                    "css_ui": {
                        "INSERT": _("Add {ui} to CSS provider {css}"),
                        "DELETE": _("Remove {ui} from CSS provider {css}"),
                    },
                    "object": {
                        "INSERT": _("Create object {obj}"),
                        "DELETE": _("Remove object {obj}"),
                        "UPDATE": _("Update {field} of object {obj}"),
                    },
                    "object_property": {
                        # Translators: This text is used for object properties undo/redo messages
                        # prop_type could be "property", "a11y property", "a11y relation", "a11y state" or "a11y action"
                        "INSERT": _("Set {obj} {prop} {prop_type} to {value}"),
                        "DELETE": _("Unset {obj} {prop} {prop_type}"),
                        "UPDATE": _("Update {obj} {prop} {prop_type} to {value}"),
                    },
                    "object_layout_property": {
                        "INSERT": _("Set {obj} {prop} layout property to {value}"),
                        "DELETE": _("Unset {obj} {prop} layout property"),
                        "UPDATE": _("Update {obj} {prop} layout property to {value}"),
                    },
                    "object_signal": {
                        "INSERT": _("Add {signal} signal to {obj}"),
                        "DELETE": _("Remove {signal} signal from {obj}"),
                        "UPDATE": _("Update {signal} signal of {obj}"),
                    },
                    "object_data": {
                        "INSERT": _("Add {data}={value} to {obj}"),
                        "DELETE": _("Remove {data}={value} from {obj}"),
                        "UPDATE": _("Update {data} of {obj} to {value}"),
                    },
                    "object_data_arg": {
                        "INSERT": _("Add {data}={value} to {obj}"),
                        "DELETE": _("Remove {data}={value} from {obj}"),
                        "UPDATE": _("Update {data} of {obj} to {value}"),
                    },
                }
                .get(table, {})
                .get(command, None)
            )

            if msg is None:
                return None

            if columns:
                msgs = []
                for column in columns:
                    msgs.append(msg.format(**get_msg_vars(table, column, values)))

                return "\n".join(msgs) if len(msgs) > 1 else (msgs[0] if msgs else None)
            else:
                return msg.format(**get_msg_vars(table, None, values))

        messages = tuple(get_msg(index) for index in indexes)
        c.close()

        return messages

    def undo(self):
        if self.history_index == 0:
            return

        self.__undo_redo(True)
        self.history_index -= 1
        self.emit("changed")
        self.emit("notes-changed")

    def redo(self):
        if self.history_index >= self.history_index_max:
            return

        self.history_index += 1
        self.__undo_redo(False)
        self.emit("changed")
        self.emit("notes-changed")

    def get_type_properties(self, name):
        info = self.type_info.get(name, None)
        return info.properties if info else None

    def __object_update_row(self, ui, object_id):
        obj = self.get_object_by_id(ui.ui_id, object_id)
        if obj:
            obj.notify("display-name")
        ui.notify("display-name")

    def __update_template_type_info(self, ui):
        template_info, template_id = self.__template_info.get(ui.ui_id, (None, None))

        if ui.template_id:
            c = self.db.execute("SELECT type_id, name FROM object WHERE ui_id=? AND object_id=?;", (ui.ui_id, ui.template_id))
            row = c.fetchone()

            if row is None:
                return

            parent_id, type_id = row

            # Ignore templates without a name set
            if type_id is None:
                return

            if template_info is None:
                parent_info = self.type_info.get(parent_id, None)

                info = AakaarTypeInfo(
                    project=self,
                    type_id=type_id,
                    parent_id=parent_id,
                    # NOTE: we assume it is derivable
                    derivable=1,
                    library_id=None,
                    version=None,
                    deprecated_version=None,
                    abstract=None,
                    layout=parent_info.layout,
                    category=parent_info.category,
                    workspace_type=parent_info.workspace_type,
                )

                # Set parent back reference
                info.parent = parent_info

                self.type_info[type_id] = info
                self.__template_info[ui.ui_id] = (type_id, ui.template_id)

                self.emit("type-info-added", info)
            elif type_id and template_info != type_id:
                # name changed
                info = self.type_info.pop(template_info)

                self.type_info[type_id] = info
                self.__template_info[ui.ui_id] = (type_id, ui.template_id)

                # Update object property since its not read from DB each time
                info.type_id = type_id
                info.parent_id = parent_id
                info.parent = self.type_info.get(parent_id, None)
                self.emit("type-info-changed", info)

            self.__object_update_row(ui, ui.template_id)

        if template_info and template_info in self.type_info:
            info = self.type_info.pop(template_info)
            self.__template_info.pop(ui.ui_id)
            self.emit("type-info-removed", info)
            self.__object_update_row(ui, template_id)

    def _ui_changed(self, ui, field):
        if field == "template-id":
            self.__update_template_type_info(ui)

        self.emit("ui-changed", ui, field)

    def _ui_library_changed(self, ui, lib):
        self.emit("ui-library-changed", ui, lib)

    def _object_changed(self, obj, field):
        # Update template type id
        if field == "name":
            ui = obj.ui
            if obj.object_id == ui.template_id:
                self.__update_template_type_info(ui)

        self.emit("object-changed", obj, field)

    def _object_property_changed(self, obj, prop, field):
        self.emit("object-property-changed", obj, prop, field)

    def _object_layout_property_changed(self, obj, child, prop):
        self.emit("object-layout-property-changed", obj, child, prop)

    def _object_property_binding_changed(self, obj, prop):
        self.emit("object-property-binding-changed", obj, prop)

    def _object_signal_removed(self, obj, signal):
        self.emit("object-signal-removed", obj, signal)

    def _object_signal_added(self, obj, signal):
        self.emit("object-signal-added", obj, signal)

    def _object_signal_changed(self, obj, signal):
        self.emit("object-signal-changed", obj, signal)

    def _object_data_data_removed(self, parent, data):
        self.emit("object-data-data-removed", parent, data)

    def _object_data_data_added(self, parent, data):
        self.emit("object-data-data-added", parent, data)

    def _object_data_arg_changed(self, data, key):
        self.emit("object-data-arg-changed", data, key)

    def _object_data_removed(self, obj, data):
        self.emit("object-data-removed", obj, data)

    def _object_data_added(self, obj, data):
        self.emit("object-data-added", obj, data)

    def _object_data_changed(self, data):
        self.emit("object-data-changed", data)

    def _object_child_reordered(self, obj, child, old_position, new_position):
        self.emit("object-child-reordered", obj, child, old_position, new_position)

    def _css_changed(self, obj, field):
        self.emit("css-changed", obj, field)

    def _gresource_changed(self, obj, field):
        self.emit("gresource-changed", obj, field)

    def _library_info_changed(self, obj, field):
        self.emit("library-info-changed", obj, field)

        if field == "enabled" and obj.enabled:
            self.__disable_rival(obj.library_id)

    def __disable_rival(self, library_id):
        """libadwaita and libadapta both style the whole application, the last one chosen wins"""
        rivals = {"libadwaita": "libadapta", "libadapta": "libadwaita"}
        rival = self.library_info.get(rivals.get(library_id))
        if not rival or not rival.enabled:
            return

        # What is used stays, its elements would be lost
        types = list(rival.type_info)
        marks = ",".join("?" * len(types))
        if not self.db.execute(f"SELECT 1 FROM object WHERE type_id IN ({marks}) LIMIT 1;", types).fetchone():
            rival.enabled = False

    def db_move_to_fs(self, filename):
        self.db.move_to_fs(filename)

    def use_modern_look(self):
        """What new GTK 4 projects start with, the look of current GNOME applications"""
        library = self.library_info.get("libadwaita")
        if self.target_tk == "gtk-4.0" and library:
            library.enabled = True

    def history_push(self, message):
        if not self.history_enabled:
            return

        # Make sure we clear history on new push
        self.db.clear_history()

        self.db.execute(
            "INSERT INTO history (history_id, command, message) VALUES (?, 'PUSH', ?)",
            (self.history_index_max + 1, message),
        )

    def history_pop(self):
        if not self.history_enabled:
            return

        self.db.execute("INSERT INTO history (history_id, command) VALUES (?, 'POP')", (self.history_index_max + 1,))
        self.emit("changed")

    def get_selected_objects(self):
        """Without the ones inside another one, they come with it"""

        def is_inside_selection(obj):
            while obj := obj.parent:
                if obj in self.__selection:
                    return True
            return False

        return [o for o in self.__selection if isinstance(o, AakaarObject) and not is_inside_selection(o)]

    def is_hidden(self, obj):
        return (obj.ui_id, obj.object_id) in self.__hidden

    def has_hidden(self):
        return bool(self.__hidden)

    def get_hidden_ids(self, ui_id):
        return sorted(object_id for hidden_ui_id, object_id in self.__hidden if hidden_ui_id == ui_id)

    def set_hidden(self, objects, hidden):
        """For everything if objects is None"""
        keys = self.__hidden if objects is None else {(obj.ui_id, obj.object_id) for obj in objects}
        changed = self.__hidden | keys if hidden else self.__hidden - keys
        if changed != self.__hidden:
            self.__hidden = changed
            self.emit("hidden-changed")

    def copy(self):
        self.clipboard = [self.db.copy_object(o.ui_id, o.object_id) for o in self.get_selected_objects()]

    def can_paste(self, item, parent):
        # There is no way to know with an unknown class, but where it was is fine
        if item.type_id == constants.CUSTOM_TYPE:
            return parent.type_id == item.parent_type_id
        return self._check_can_add(item.type_id, parent.type_id)

    def paste_object(self, item, ui_id, parent_id=None, layout=None, child_type=None, new_names=None):
        """
        Add something from copy_object(). See paste_elements() and duplicate_elements() for a place it fits in,
        this only refuses what GTK can not do.
        """
        parent = self.get_object_by_id(ui_id, parent_id) if parent_id else None
        if parent and not self.can_paste(item, parent):
            return None

        if new_names is None:
            new_names = self.db.get_new_names(ui_id, item.names)

        self.history_push(_("Paste {name}").format(name=item.names[0] if item.names else item.type_id))
        object_id, object_ids = self.db.paste_object(item, ui_id, parent_id, new_names, child_type)
        self.db.commit()

        # Update UI objects
        for child_id in object_ids:
            row = self.db.execute("SELECT * FROM object WHERE ui_id=? AND object_id=?;", (ui_id, child_id)).fetchone()
            self.__add_object(False, *row)

        obj = self.get_object_by_id(ui_id, object_id)
        for property_id, value in (layout or {}).items():
            if prop := obj.layout_dict.get(property_id, None):
                prop.value = value
        self.history_pop()
        self.db.commit()

        item.places.add((ui_id, object_id))
        self.emit("object-added", obj)
        obj._update_new_parent()

        return obj

    def cut(self):
        selection = self.get_selected_objects()

        # Copy to clipboard
        self.copy()

        # Something else can get the same id
        for item in self.clipboard:
            item.places.clear()

        # Delete from project
        try:
            n_objects = len(selection)

            if n_objects == 1:
                obj = selection[0]
                self.history_push(_("Cut object {name}").format(name=obj.display_name))
            else:
                self.history_push(_("Cut {n_objects} object").format(n_objects=n_objects))

            for obj in selection:
                self.remove_object(obj)

            self.history_pop()
            self.db.commit()
        except Exception:
            # TODO: rollback whole transaction?
            pass

    def add_parent(self, type_id, obj: AakaarObject):
        if not isinstance(obj, AakaarObject):
            raise Exception(f"Can not add parent to {obj}")
            return

        try:
            self.history_push(_("Add {type_id} parent to {name}").format(name=obj.display_name, type_id=type_id))

            ui_id = obj.ui_id
            object_id = obj.object_id
            grand_parent_id = obj.parent_id or None
            position = obj.position
            list_position = obj.list_position
            child_type = obj.type
            inline_property_id = obj.inline_property_id
            binding_expression_property_id = obj.binding_expression_property_id

            self.db.ignore_check_constraints = True
            self.db.execute("UPDATE object SET position=-1 WHERE ui_id=? AND object_id=?;", (ui_id, object_id))

            new_parent_id = self.db.add_object(
                ui_id,
                type_id,
                None,
                grand_parent_id,
                position=position,
                child_type=child_type,
            )

            self.db.execute("UPDATE object SET parent_id=? WHERE ui_id=? AND object_id=?;", (new_parent_id, ui_id, object_id))

            self.db.execute("UPDATE object SET position=0 WHERE ui_id=? AND object_id=?;", (ui_id, object_id))

            if inline_property_id:
                self.db.execute(
                    "UPDATE object_property SET inline_object_id=? WHERE ui_id=? AND object_id=? AND property_id=?;",
                    (new_parent_id, ui_id, grand_parent_id, inline_property_id)
                )

            if binding_expression_property_id:
                self.db.execute(
                    "UPDATE object_property SET binding_expression_id=? WHERE ui_id=? AND object_id=? AND property_id=?;",
                    (new_parent_id, ui_id, grand_parent_id, binding_expression_property_id)
                )

            self.db.ignore_check_constraints = False

            # Move all layout properties from obj to parent
            if grand_parent_id is not None:
                self.db.execute(
                    "UPDATE object_layout_property SET child_id=? WHERE ui_id=? AND object_id=? AND child_id=?;",
                    (new_parent_id, ui_id, grand_parent_id, object_id),
                )

            self.history_pop()
            self.db.commit()
        except Exception as e:
            raise Exception(f"Error adding parent {type_id} to object {obj} {e}")
        finally:
            new_parent = self.__add_object(False, ui_id, new_parent_id, type_id, None, grand_parent_id, position=position)

            if new_parent.parent:
                new_parent.parent.items_changed(list_position, 1, 1)
            else:
                new_parent.ui.items_changed(list_position, 1, 1)

            self.emit("object-added", new_parent)
            new_parent.notify("n-items")
            self.set_selection([new_parent])

    def remove_parent(self, obj):
        if obj is None:
            return

        parent = obj.parent

        if parent is None or parent.n_items > 1:
            return

        try:
            self.history_push(_("Remove parent of {name}").format(name=obj.display_name))

            ui_id = obj.ui_id
            object_id = obj.object_id

            grand_parent = parent.parent
            grand_parent_id = parent.parent_id

            # Object to remove
            parent_id = obj.parent_id

            # Position where the child will be
            position = parent.position
            list_position = parent.list_position

            # Remove all object layout properties
            self.db.execute(
                "DELETE FROM object_layout_property WHERE ui_id=? AND object_id=? AND child_id=?;",
                (ui_id, parent_id, object_id),
            )

            # Move all layout properties from parent to object
            if grand_parent_id:
                self.db.execute(
                    "UPDATE object_layout_property SET child_id=? WHERE ui_id=? AND object_id=? AND child_id=?;",
                    (object_id, ui_id, grand_parent_id, parent_id),
                )

            self.db.ignore_check_constraints = True
            self.db.execute("UPDATE object SET position=-1 WHERE ui_id=? AND object_id=?;", (ui_id, parent_id))

            if grand_parent_id:
                self.db.execute(
                    "UPDATE object SET parent_id=?, position=? WHERE ui_id=? AND object_id=?;",
                    (grand_parent_id, position, ui_id, object_id),
                )
            else:
                self.db.execute(
                    "UPDATE object SET parent_id=NULL, position=? WHERE ui_id=? AND object_id=?;", (position, ui_id, object_id)
                )

            self.db.execute("DELETE FROM object WHERE ui_id=? AND object_id=?;", (ui_id, parent_id))
            self.db.ignore_check_constraints = False

            self.history_pop()
            self.db.commit()
        except Exception as e:
            logger.warning(f"Error removing parent of object {obj} {e}")
        finally:
            self.__remove_object(parent)
            if grand_parent is None:
                parent.ui.items_changed(list_position, 1, 1)
            else:
                grand_parent.items_changed(list_position, 1, 1)

            self.set_selection([obj])
            obj.notify("parent-id")

    def clipboard_count(self):
        return len(self.clipboard)

    @staticmethod
    def get_target_from_ui_file(filename):
        tree = etree.parse(filename)
        root = tree.getroot()

        lib, ver, inferred = AakaarDB._get_target_from_node(root)

        return f"{lib}-{ver}" if lib is not None else None

    def get_path_item(self, directory):
        return self.__path_items.get(directory, None)

    def add_item(self, item):
        display_name = item.display_name
        is_path = isinstance(item, AakaarPath)

        if is_path and item.path:
            self.__path_items[item.path] = item

        if item == self.__unsaved_item:
            i = len(self.__items)
        else:
            i = 0
            for list_item in self.__items:
                if list_item == self.__unsaved_item:
                    break

                if is_path:
                    if not isinstance(list_item, AakaarPath):
                        break

                    if display_name < list_item.display_name:
                        break
                elif not isinstance(list_item, AakaarPath) and display_name < list_item.display_name:
                    break

                i += 1

        item.path_parent = None
        self.__items.insert(i, item)
        self.items_changed(i, 0, 1)

    def __get_path_for_filename(self, filename):
        dirname = Path(os.path.dirname(filename))

        node = self
        for directory in dirname.parts:
            item = node.get_path_item(directory)

            # Ensure we have the path in it
            if item is None:
                item = AakaarPath(path=directory)
                node.add_item(item)

            node = item

        return node

    # Default handlers
    def __add_item(self, item, filename):
        if filename is None:
            # Ensure folder for unsaved files
            if self.__unsaved_item is None:
                self.__unsaved_item = AakaarPath()
                self.add_item(self.__unsaved_item)

            # Use unsaved special folder
            path = self.__unsaved_item
        else:
            path = self.__get_path_for_filename(filename)

        path.add_item(item)

    def __remove_item(self, item):
        path_parent = item.path_parent

        if path_parent:
            path_parent.remove_item(item)
        else:
            if self.__unsaved_item == item:
                self.__unsaved_item = None

            if isinstance(item, AakaarPath) and item.path in self.__path_items:
                del self.__path_items[item.path]

            i = self.__items.index(item)
            self.__items.pop(i)
            self.items_changed(i, 1, 0)

    def __update_path_idle(self, data):
        item, filename = data
        in_selection = [item] == self.__selection

        path_parent = item.path_parent

        # It could be gone by now
        if not path_parent and item not in self.__items:
            return GLib.SOURCE_REMOVE

        # Without a name it goes with the unsaved ones
        if filename is None:
            if path_parent and path_parent is self.__unsaved_item:
                return GLib.SOURCE_REMOVE
        # Do not do anything if item has no parent
        elif not path_parent and not os.path.dirname(filename):
            return GLib.SOURCE_REMOVE
        # Do not do anything if the path is the same
        elif path_parent and path_parent.path and path_parent.path == os.path.dirname(filename):
            return GLib.SOURCE_REMOVE

        # Remove item
        self.__remove_item(item)
        # add it again
        self.__add_item(item, filename)

        # Clear unused paths
        if path_parent and path_parent.n_items == 0:
            while path_parent is not None:
                next_parent = path_parent.path_parent

                if path_parent.n_items != 1:
                    break

                path_parent = next_parent

            if path_parent:
                if path_parent.path_parent:
                    path_parent.path_parent.remove_item(path_parent)
                else:
                    self.__remove_item(path_parent)

        if in_selection:
            self.set_selection([item])

        return GLib.SOURCE_REMOVE

    def do_ui_added(self, ui):
        self.__add_item(ui, ui.filename)
        self.emit("changed")

    def do_ui_removed(self, ui):
        self.__remove_item(ui)
        self.emit("changed")

    def do_ui_changed(self, ui, field):
        if field == "filename":
            GLib.idle_add(self.__update_path_idle, (ui, ui.filename))

        self.emit("changed")

    def do_ui_library_changed(self, ui, lib):
        self.emit("changed")

    def do_css_added(self, css):
        self.__add_item(css, css.filename)
        self.emit("changed")

    def do_css_removed(self, css):
        self.__remove_item(css)
        self.emit("changed")

    def do_css_changed(self, css, field):
        if field == "filename":
            GLib.idle_add(self.__update_path_idle, (css, css.filename))

        self.emit("changed")

    def do_gresource_added(self, gresource):
        if gresource.resource_type == "gresources":
            self.__add_item(gresource, gresource.gresources_filename)

        if gresource.resource_type in ["gresources", "gresource"]:
            self.notify("gresource-overlays")

        self.emit("changed")

    def do_gresource_removed(self, gresource):
        if gresource.resource_type == "gresources":
            self.__remove_item(gresource)

        if gresource.resource_type in ["gresources", "gresource"]:
            self.notify("gresource-overlays")

        self.emit("changed")

    def do_gresource_changed(self, gresource, field):
        if gresource.resource_type == "gresources" and field == "gresources-filename":
            GLib.idle_add(self.__update_path_idle, (gresource, gresource.gresources_filename))
            self.notify("gresource-overlays")

        if gresource.resource_type == "gresource" and field == "gresources-prefix":
            self.notify("gresource-overlays")

        if gresource.resource_type == "file" and field == "file-alias":
            self.notify("gresource-overlays")

        self.emit("changed")

    def do_object_added(self, obj):
        self.emit("changed")

    def do_object_removed(self, obj):
        self.emit("changed")

    def do_object_changed(self, obj, field):
        self.emit("changed")

    def do_object_property_changed(self, obj, prop, field):
        self.emit("changed")

    def do_object_layout_property_changed(self, obj, child, prop):
        self.emit("changed")

    def do_object_property_binding_changed(self, obj, prop):
        self.emit("changed")

    def do_object_signal_added(self, obj, signal):
        self.emit("changed")

    def do_object_signal_removed(self, obj, signal):
        self.emit("changed")

    def do_object_signal_changed(self, obj, signal):
        self.emit("changed")

    def do_object_data_added(self, obj, data):
        self.emit("changed")

    def do_object_data_removed(self, obj, data):
        self.emit("changed")

    def do_object_data_changed(self, data):
        self.emit("changed")

    def do_object_data_data_added(self, parent, data):
        self.emit("changed")

    def do_object_data_data_removed(self, parent, data):
        self.emit("changed")

    def do_object_data_arg_changed(self, data, arg):
        self.emit("changed")

    # GListModel iface
    def do_get_item(self, position):
        return self.__items[position] if position < len(self.__items) else None

    def do_get_item_type(self):
        return AakaarBase

    def do_get_n_items(self):
        return len(self.__items)
