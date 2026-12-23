#
# Aakaar - tools an AI agent can call to build user interfaces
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
"""
A thin layer over CmbProject for agents. It adds what the model does not do:
keeps file access inside one folder, validates values before they are stored,
and makes every call a single undo step which is rolled back if it fails.
"""

import os
import re
from contextlib import contextmanager

from lxml import etree
from gi.repository import Gdk

from . import constants
from .cmb_blueprint import cmb_blueprint_compile, cmb_blueprint_decompile
from .cmb_db import CmbDB
from .cmb_project import CmbProject

TARGETS = {"gtk4": "gtk-4.0", "gtk-4.0": "gtk-4.0", "gtk3": "gtk+-3.0", "gtk+-3.0": "gtk+-3.0"}

INTEGER_TYPES = {"gchar", "guchar", "gint", "guint", "glong", "gulong", "gint64", "guint64"}
NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_\-]*$")


class ToolError(Exception):
    """An error meant to be read by the agent"""


TOOLS = {}


def tool(description, required=(), **properties):
    """Register a method as a tool, properties are JSON schema types"""

    def decorator(function):
        schema = {"type": "object", "properties": {}, "required": list(required), "additionalProperties": False}
        for name, spec in properties.items():
            schema["properties"][name] = spec
        TOOLS[function.__name__] = (function, description, schema)
        return function

    return decorator


STR = {"type": "string"}
INT = {"type": "integer"}
BOOL = {"type": "boolean"}
UI = {"type": "string", "description": "UI file name; optional if the project has only one"}
OBJ = {"type": ["string", "integer"], "description": "Object name or object_id inside the UI"}
VALUE = {"type": ["string", "number", "boolean"]}


class CmbAgentSession:
    def __init__(self, root):
        self.root = os.path.realpath(root)
        if not os.path.isdir(self.root):
            raise ToolError(f"Root folder {root} does not exist")
        self.project = None

    def call(self, name, arguments):
        if name not in TOOLS:
            raise ToolError(f"Unknown tool {name}")

        function, _description, schema = TOOLS[name]
        missing = [key for key in schema["required"] if arguments.get(key) is None]
        unknown = [key for key in arguments if key not in schema["properties"]]
        if missing:
            raise ToolError(f"Missing arguments: {', '.join(missing)}")
        if unknown:
            raise ToolError(f"Unknown arguments: {', '.join(unknown)}")

        return function(self, **arguments)

    # Helpers

    def _path(self, path):
        full = os.path.realpath(os.path.join(self.root, os.path.expanduser(path)))
        if os.path.commonpath([self.root, full]) != self.root:
            raise ToolError(f"{path} is outside the allowed folder {self.root}")
        return full

    def _project(self):
        if self.project is None:
            raise ToolError("No project open, use project_create or project_open first")
        return self.project

    def _project_path(self, filename):
        """Path of a file referenced by the open project"""
        dirname = os.path.dirname(self._project().filename)
        return self._path(os.path.join(dirname, filename))

    def _ui_name(self, ui):
        row = self.project.db.execute("SELECT filename FROM ui WHERE ui_id=?;", (ui.ui_id,)).fetchone()
        return row[0] if row and row[0] else f"ui_{ui.ui_id}"

    def _ui(self, ui=None):
        uis = self._project().get_ui_list()
        names = {self._ui_name(o): o for o in uis}
        if ui is None and len(uis) == 1:
            return uis[0]
        if ui in names:
            return names[ui]
        raise ToolError(f"UI {ui!r} not found, available: {', '.join(names) or 'none, use ui_add'}")

    def _object(self, ui, ref):
        if isinstance(ref, str) and not ref.isdigit():
            row = self.project.db.execute(
                "SELECT object_id FROM object WHERE ui_id=? AND name=?;", (ui.ui_id, ref)
            ).fetchone()
            object_id = row[0] if row else None
        else:
            object_id = int(ref)

        obj = self.project.get_object_by_id(ui.ui_id, object_id) if object_id else None
        if obj is None:
            raise ToolError(f"Object {ref!r} not found in {self._ui_name(ui)}, see project_tree")
        return obj

    def _type(self, type_id):
        info = self._project().type_info.get(type_id, None)
        if info is None or type_id in (constants.EXTERNAL_TYPE, constants.CUSTOM_TYPE):
            raise ToolError(f"Unknown type {type_id!r} for {self.project.target_tk}, see type_list")
        return info

    def _check_name(self, ui, name, obj=None):
        if not NAME_RE.match(name):
            raise ToolError(f"Invalid name {name!r}: use letters, digits, '_' or '-', not starting with a digit")
        row = self.project.db.execute(
            "SELECT object_id FROM object WHERE ui_id=? AND name=?;", (ui.ui_id, name)
        ).fetchone()
        if row and (obj is None or row[0] != obj.object_id):
            raise ToolError(f"Name {name!r} is already used in {self._ui_name(ui)}")

    def _type_members(self, info, attribute):
        """Properties or signals of a type including the inherited ones"""
        retval = {}
        for type_id in [info.type_id] + list(info.hierarchy):
            parent = self.project.type_info.get(type_id, None)
            if parent is None:
                continue
            for key, value in getattr(parent, attribute).items():
                retval.setdefault(key, value)
        return retval

    def _choices(self, type_id):
        """Return (kind, rows) for enum and flags types"""
        info = self.project.type_info.get(type_id, None)
        if info is None or info.parent_id not in ("enum", "flags"):
            return None, []
        kind = info.parent_id
        rows = self.project.db.execute(f"SELECT name, nick, value FROM type_{kind} WHERE type_id=?;", (type_id,))
        return kind, rows.fetchall()

    def _value(self, info, value, ui=None):
        """Validate value for property info and return the string the model stores"""
        where = f"property {info.property_id} ({info.type_id})"

        if info.disabled:
            raise ToolError(f"The {where} can not be set")

        text = str(value)

        if info.is_object:
            if ui is None:
                return text
            target = self._object(ui, value)
            target_info = self.project.type_info.get(target.type_id, None)
            if info.type_id != "GObject" and target_info and not target_info.is_a(info.type_id):
                raise ToolError(f"The {where} needs a {info.type_id}, {value!r} is a {target.type_id}")
            return str(target.object_id)

        if info.type_id == "gboolean":
            if text.lower() in ("true", "1", "yes"):
                return "True"
            if text.lower() in ("false", "0", "no"):
                return "False"
            raise ToolError(f"The {where} needs true or false, got {value!r}")

        if info.type_id in INTEGER_TYPES or info.type_id in ("gfloat", "gdouble"):
            try:
                if isinstance(value, bool):
                    raise ValueError()
                number = int(text) if info.type_id in INTEGER_TYPES else float(text)
            except ValueError:
                raise ToolError(f"The {where} needs a number, got {value!r}")

            minimum, maximum = info.minimum, info.maximum
            if info.type_id in ("guint", "gulong", "guint64", "guchar") and number < 0:
                raise ToolError(f"The {where} can not be negative")
            for limit, out in ((minimum, lambda x: number < x), (maximum, lambda x: number > x)):
                try:
                    bound = float(limit)
                except (TypeError, ValueError):
                    continue
                if out(bound):
                    raise ToolError(f"The {where} must be between {minimum} and {maximum}, got {value}")
            return text

        if info.type_id in ("GdkRGBA", "GdkColor"):
            if not Gdk.RGBA().parse(text):
                raise ToolError(f"The {where} needs a color like #3584e4, got {value!r}")
            return text

        kind, rows = self._choices(info.type_id)
        if kind:
            tokens = [t.strip() for t in text.split("|")] if kind == "flags" else [text]
            nicks = []
            for token in tokens:
                match = [nick for name, nick, number in rows if token in (name, nick, str(number))]
                if not match:
                    raise ToolError(f"The {where} accepts {', '.join(row[1] for row in rows)}; got {token!r}")
                nicks.append(match[0])
            return "|".join(nicks)

        return text

    def _property(self, obj, property_id):
        prop = obj.properties_dict.get(property_id, None)
        if prop is None:
            raise ToolError(f"{obj.type_id} has no property {property_id!r}, see type_info")
        return prop

    @contextmanager
    def _step(self, message):
        """Group changes into one undo step, rolling them back on failure"""
        project = self.project
        before = project.history_index
        project.history_push(message)
        try:
            yield
        except Exception:
            project.history_pop()
            project.db.commit()
            if project.history_index > before:
                project.undo()
            raise
        project.history_pop()
        project.db.commit()

    def _describe(self, obj):
        return {"object_id": obj.object_id, "type": obj.type_id, "name": obj.name}

    def _tree(self, ui, parent_id):
        rows = self.project.db.execute(
            "SELECT object_id FROM object WHERE ui_id=? AND parent_id IS ? ORDER BY position, object_id;",
            (ui.ui_id, parent_id),
        ).fetchall()
        retval = []
        for (object_id,) in rows:
            node = self._describe(self.project.get_object_by_id(ui.ui_id, object_id))
            children = self._tree(ui, object_id)
            if children:
                node["children"] = children
            retval.append(node)
        return retval

    def _open(self, path, target_tk=None):
        project = CmbProject(filename=path, target_tk=target_tk)
        self.project = project

        # A project file must not make us touch files outside the root
        try:
            for table, column in (("ui", "filename"), ("css", "filename"), ("gresource", "gresources_filename")):
                query = f"SELECT {column} FROM {table} WHERE {column} IS NOT NULL;"
                for (filename,) in project.db.execute(query).fetchall():
                    self._project_path(filename)
        except ToolError:
            self.project = None
            raise

        project.history_enabled = True

    def _check_blueprint(self):
        if self._project().target_tk != "gtk-4.0":
            raise ToolError("Blueprint only supports GTK 4, use .ui files in a GTK 3 project")

    # Project

    @tool("Create a new project (.cmb) inside the allowed folder", required=["path"], path=STR,
          target={"type": "string", "enum": ["gtk4", "gtk3"], "description": "Toolkit, default gtk4"})
    def project_create(self, path, target="gtk4"):
        full = self._path(path)
        if not full.endswith(".cmb"):
            raise ToolError("Project file name must end in .cmb")
        if os.path.exists(full):
            raise ToolError(f"{path} already exists, use project_open")
        if target not in TARGETS:
            raise ToolError("target must be gtk4 or gtk3")
        os.makedirs(os.path.dirname(full), exist_ok=True)
        self._open(full, TARGETS[target])
        self.project.save()
        return {"project": full, "target": TARGETS[target]}

    @tool("Open an existing .cmb project. Unsaved changes of the current project are lost",
          required=["path"], path=STR)
    def project_open(self, path):
        full = self._path(path)
        if not os.path.isfile(full):
            raise ToolError(f"{path} does not exist")
        self._open(full)
        return self.project_tree()

    @tool("Write the project and its UI files to disk")
    def project_save(self):
        project = self._project()
        files = [self._project_path(self._ui_name(ui)) for ui in project.get_ui_list()]
        for filename in files:
            os.makedirs(os.path.dirname(filename), exist_ok=True)
        if not project.save():
            raise ToolError("The project could not be saved")
        return {"saved": [project.filename] + files}

    @tool("Show every UI file and its object tree")
    def project_tree(self):
        project = self._project()
        return {
            "project": project.filename,
            "target": project.target_tk,
            "uis": [{"ui": self._ui_name(ui), "objects": self._tree(ui, None)} for ui in project.get_ui_list()],
        }

    # UI files

    @tool("Add a new empty UI file (.ui or .blp) to the project", required=["filename"], filename=STR)
    def ui_add(self, filename):
        full = self._project_path(filename)
        if not filename.endswith((".ui", ".blp")):
            raise ToolError("UI file name must end in .ui or .blp")
        if filename.endswith(".blp"):
            self._check_blueprint()
        if os.path.exists(full):
            raise ToolError(f"{filename} already exists on disk, use import_ui")
        if self.project.get_ui_by_filename(os.path.relpath(full, os.path.dirname(self.project.filename))):
            raise ToolError(f"{filename} is already part of the project")
        with self._step(f"Add UI {filename}"):
            ui = self.project.add_ui(full)
            if ui is None:
                raise ToolError(f"Could not add {filename}")
        return {"ui": self._ui_name(ui)}

    @tool("Remove a UI from the project, the file on disk is kept", required=["ui"], ui=UI)
    def ui_remove(self, ui):
        obj = self._ui(ui)
        with self._step(f"Remove UI {ui}"):
            self.project.remove_ui(obj)
        return {"removed": ui}

    @tool("Import an existing .ui or .blp file into the project and report what was not understood",
          required=["path"], path=STR)
    def import_ui(self, path):
        full = self._path(path)
        project = self._project()
        if not os.path.isfile(full):
            raise ToolError(f"{path} does not exist")
        if not full.endswith((".ui", ".blp")):
            raise ToolError("Only .ui and .blp files can be imported")
        if full.endswith(".blp"):
            self._check_blueprint()
        if project.get_ui_by_filename(os.path.relpath(full, os.path.dirname(project.filename))):
            raise ToolError(f"{path} is already part of the project")

        # Check syntax first, the importer can not recover from a broken file
        try:
            with open(full, "rb") as fd:
                data = fd.read()
            if full.endswith(".blp"):
                data = cmb_blueprint_compile(data.decode())
            etree.fromstring(data)
        except Exception as e:
            raise ToolError(f"Could not parse {path}: {e}")

        if full.endswith(".ui"):
            target = CmbDB.get_target_from_file(full) or CmbProject.get_target_from_ui_file(full)
            if target and target != project.target_tk:
                raise ToolError(f"{path} is a {target} file, this project targets {project.target_tk}")

        with self._step(f"Import {path}"):
            ui, messages, detail = project.import_file(full)
        return {"ui": self._ui_name(ui), "warnings": list(messages or []), "details": list(detail or [])}

    @tool("Return the generated UI definition without writing it", ui=UI,
          format={"type": "string", "enum": ["xml", "blueprint"]})
    def export_ui(self, ui=None, format="xml"):
        obj = self._ui(ui)
        xml = self.project.db.tostring(obj.ui_id)
        if format == "blueprint":
            self._check_blueprint()
            try:
                return {"blueprint": cmb_blueprint_decompile(xml)}
            except Exception as e:
                raise ToolError(f"Could not convert to Blueprint: {e}")
        return {"xml": xml}

    # Objects

    @tool("Add an element. properties is an object of property name to value", required=["type"], ui=UI,
          type={"type": "string", "description": "Type name such as GtkButton, see type_list"},
          parent=OBJ, name=STR, position=INT, properties={"type": "object"})
    def object_add(self, type, ui=None, parent=None, name=None, position=None, properties=None):
        ui_obj = self._ui(ui)
        info = self._type(type)
        if not info.instantiable:
            raise ToolError(f"{type} can not be created, pick a concrete type")

        parent_obj = self._object(ui_obj, parent) if parent is not None else None
        if parent_obj and not self.project._check_can_add(type, parent_obj.type_id):
            raise ToolError(f"{type} can not be a child of {parent_obj.type_id}")
        if name is not None:
            self._check_name(ui_obj, name)

        # Validate every property before changing anything
        known = self._type_members(info, "properties")
        for property_id, value in (properties or {}).items():
            if property_id not in known:
                raise ToolError(f"{type} has no property {property_id!r}, see type_info")
            self._value(known[property_id], value, ui_obj)

        with self._step(f"Add object {name or type}"):
            obj = self.project.add_object(
                ui_obj.ui_id, type, name, parent_obj.object_id if parent_obj else None, position=position
            )
            if obj is None:
                raise ToolError(f"Could not add {type}")
            for property_id, value in (properties or {}).items():
                prop = self._property(obj, property_id)
                prop.value = self._value(prop.info, value, ui_obj)
        return self._describe(obj)

    @tool("Remove an element and its children", required=["object"], ui=UI, object=OBJ)
    def object_remove(self, object, ui=None):
        obj = self._object(self._ui(ui), object)
        if obj.internal:
            raise ToolError("Internal objects can not be removed")
        retval = self._describe(obj)
        with self._step(f"Remove object {object}"):
            self.project.remove_object(obj)
        return {"removed": retval}

    @tool("Move an element into another parent, omit parent to make it a toplevel",
          required=["object"], ui=UI, object=OBJ, parent=OBJ)
    def object_reparent(self, object, ui=None, parent=None):
        ui_obj = self._ui(ui)
        obj = self._object(ui_obj, object)
        parent_obj = self._object(ui_obj, parent) if parent is not None else None

        if parent_obj:
            if not self.project._check_can_add(obj.type_id, parent_obj.type_id):
                raise ToolError(f"{obj.type_id} can not be a child of {parent_obj.type_id}")
            node = parent_obj
            while node:
                if node.object_id == obj.object_id:
                    raise ToolError("An element can not be moved inside itself")
                node = self.project.get_object_by_id(ui_obj.ui_id, node.parent_id) if node.parent_id else None

        with self._step(f"Move object {object}"):
            obj.parent_id = parent_obj.object_id if parent_obj else 0
        return self._describe(obj)

    @tool("Change the position of an element among its siblings, starting at 0",
          required=["object", "position"], ui=UI, object=OBJ, position=INT)
    def object_reorder(self, object, position, ui=None):
        ui_obj = self._ui(ui)
        obj = self._object(ui_obj, object)
        if not obj.parent_id:
            raise ToolError("Only elements inside a parent can be reordered")
        parent = self.project.get_object_by_id(ui_obj.ui_id, obj.parent_id)
        if not 0 <= position < parent.n_items:
            raise ToolError(f"position must be between 0 and {parent.n_items - 1}")
        with self._step(f"Reorder object {object}"):
            parent.reorder_child(obj, position)
        return self._describe(obj)

    @tool("Show an element with the properties, layout properties and signals that are set",
          required=["object"], ui=UI, object=OBJ)
    def object_info(self, object, ui=None):
        ui_obj = self._ui(ui)
        obj = self._object(ui_obj, object)
        retval = self._describe(obj)
        retval["properties"] = {
            p.property_id: p.value for p in obj.properties_dict.values() if p.value != p.info.default_value
        }
        retval["layout"] = {
            p.property_id: p.value for p in obj.layout_dict.values() if p.value != p.info.default_value
        }
        retval["layout_properties_available"] = sorted(obj.layout_dict)
        retval["signals"] = [
            {"signal_pk": s.signal_pk, "signal": s.signal_id, "detail": s.detail, "handler": s.handler}
            for s in obj.signals
        ]
        return retval

    @tool("Set the code name of an element", required=["object", "name"], ui=UI, object=OBJ, name=STR)
    def object_rename(self, object, name, ui=None):
        ui_obj = self._ui(ui)
        obj = self._object(ui_obj, object)
        self._check_name(ui_obj, name, obj)
        with self._step(f"Rename object {object}"):
            obj.name = name
        return self._describe(obj)

    # Properties and signals

    @tool("Set a property of an element", required=["object", "property", "value"], ui=UI, object=OBJ,
          property=STR, value=VALUE, translatable=BOOL)
    def property_set(self, object, property, value, ui=None, translatable=None):
        ui_obj = self._ui(ui)
        prop = self._property(self._object(ui_obj, object), property)
        text = self._value(prop.info, value, ui_obj)
        if translatable and not prop.info.translatable:
            raise ToolError(f"{property} is not translatable")
        with self._step(f"Set {property}"):
            prop.value = text
            if translatable is not None:
                prop.translatable = translatable
        retval = {"property": property, "value": text}
        if prop.version_warning:
            retval["warning"] = prop.version_warning
        return retval

    @tool("Restore a property to its default", required=["object", "property"], ui=UI, object=OBJ, property=STR)
    def property_unset(self, object, property, ui=None):
        prop = self._property(self._object(self._ui(ui), object), property)
        with self._step(f"Unset {property}"):
            prop.reset()
        return {"property": property, "value": prop.value}

    @tool("Set how an element is placed inside its parent, see object_info for the available names",
          required=["object", "property", "value"], ui=UI, object=OBJ, property=STR, value=VALUE)
    def layout_property_set(self, object, property, value, ui=None):
        ui_obj = self._ui(ui)
        obj = self._object(ui_obj, object)
        prop = obj.layout_dict.get(property, None)
        if prop is None:
            available = ", ".join(sorted(obj.layout_dict)) or "none for this parent"
            raise ToolError(f"No layout property {property!r}, available: {available}")
        text = self._value(prop.info, value, ui_obj)
        with self._step(f"Set layout {property}"):
            prop.value = text
        return {"property": property, "value": text}

    @tool("Connect a signal to a handler function name", required=["object", "signal", "handler"], ui=UI,
          object=OBJ, signal={"type": "string", "description": "e.g. clicked or notify::label"},
          handler=STR, swapped=BOOL, after=BOOL)
    def signal_add(self, object, signal, handler, ui=None, swapped=False, after=False):
        obj = self._object(self._ui(ui), object)
        signal_id, _sep, detail = signal.partition("::")
        signals = self._type_members(self._type(obj.type_id), "signals")
        if signal_id not in signals:
            raise ToolError(f"{obj.type_id} has no signal {signal_id!r}, see type_info")
        if detail and not signals[signal_id].detailed:
            raise ToolError(f"Signal {signal_id} does not accept a detail")
        if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", handler):
            raise ToolError("handler must be a function name")
        with self._step(f"Add signal {signal}"):
            added = obj.add_signal(
                signals[signal_id].owner_id, signal_id, handler, detail=detail or None, swap=swapped, after=after
            )
            if added is None:
                raise ToolError(f"Could not add signal {signal}")
        return {"signal_pk": added.signal_pk, "signal": signal, "handler": handler}

    @tool("Remove a signal connection", required=["object", "signal_pk"], ui=UI, object=OBJ, signal_pk=INT)
    def signal_remove(self, object, signal_pk, ui=None):
        obj = self._object(self._ui(ui), object)
        match = [s for s in obj.signals if s.signal_pk == signal_pk]
        if not match:
            raise ToolError(f"No signal {signal_pk} on {object}, see object_info")
        with self._step("Remove signal"):
            obj.remove_signal(match[0])
        return {"removed": signal_pk}

    # Discovery

    @tool("List the element types that can be created", query={"type": "string", "description": "Name filter"},
          parent_type={"type": "string", "description": "Only types that can go inside this type"})
    def type_list(self, query="", parent_type=None):
        project = self._project()
        if parent_type:
            self._type(parent_type)
        retval = []
        for type_id, info in project.type_info.items():
            if not info.instantiable or info.is_builtin or query.lower() not in type_id.lower():
                continue
            library = project.library_info.get(info.library_id, None)
            if library and library.third_party and not library.enabled:
                continue
            if parent_type and not project._check_can_add(type_id, parent_type):
                continue
            retval.append(type_id)
        return {"types": sorted(retval)}

    @tool("Describe the properties and signals of a type", required=["type"], type=STR,
          query={"type": "string", "description": "Only members whose name contains this"})
    def type_info(self, type, query=""):
        info = self._type(type)
        properties = {}
        for key, prop in sorted(self._type_members(info, "properties").items()):
            if query not in key or prop.disabled:
                continue
            data = {"type": prop.type_id, "default": prop.default_value, "from": prop.owner_id}
            kind, rows = self._choices(prop.type_id)
            if kind:
                data[kind] = [row[1] for row in rows]
            if prop.minimum is not None:
                data["minimum"], data["maximum"] = prop.minimum, prop.maximum
            if prop.version:
                data["since"] = prop.version
            properties[key] = data
        signals = sorted(key for key in self._type_members(info, "signals") if query in key)
        return {"type": type, "parents": list(info.hierarchy), "properties": properties, "signals": signals}

    # History

    @tool("Undo the last change")
    def undo(self):
        project = self._project()
        if project.history_index == 0:
            raise ToolError("Nothing to undo")
        project.undo()
        project.db.commit()
        return self.project_tree()

    @tool("Redo the last undone change")
    def redo(self):
        project = self._project()
        if project.history_index >= project.history_index_max:
            raise ToolError("Nothing to redo")
        project.redo()
        project.db.commit()
        return self.project_tree()
