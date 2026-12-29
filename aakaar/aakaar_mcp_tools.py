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
A thin layer over AakaarProject for agents. It adds what the model does not do:
keeps file access inside one folder, validates values before they are stored,
and makes every call a single undo step which is rolled back if it fails.
"""

import base64
import math
import os
import re
import time
from contextlib import contextmanager
from types import SimpleNamespace

from lxml import etree
from gi.repository import Gdk

from . import aakaar_attachment, constants
from .aakaar_blueprint import aakaar_blueprint_compile, aakaar_blueprint_decompile
from .aakaar_checks import find_icon_folders, find_problems, get_missing_fonts, prepare_drawings
from .aakaar_compare import get_changes
from .aakaar_db import AakaarDB
from .aakaar_dependencies import is_installed
from .aakaar_links import add_link, get_actions, get_links, get_link_problem, get_targets, get_triggers, remove_link
from .aakaar_links import resolve_target
from .aakaar_notes import get_notes, remove_note
from .aakaar_picture import PictureError, get_pictures
from .aakaar_placement import duplicate_object, get_room
from .aakaar_plain_events import get_signal_name
from .aakaar_project import AakaarCodeError, AakaarProject
from .aakaar_small_screens import can_have_rules, describe_rule, get_missing, is_condition, set_rule
from .aakaar_starters import fill_screen, get_starters
from .aakaar_starter_code import get_starter_code
from .aakaar_suggestions import AakaarSuggestion, add_suggestion
from .aakaar_value_links import get_linked_properties, get_sources, link_value
from .aakaar_versions import add_version
from .utils import file_digest, find_icon_files, get_icon_name, get_place

TARGETS = {"gtk4": "gtk-4.0", "gtk-4.0": "gtk-4.0", "gtk3": "gtk+-3.0", "gtk+-3.0": "gtk+-3.0"}

INTEGER_TYPES = {"gchar", "guchar", "gint", "guint", "glong", "gulong", "gint64", "guint64"}
# What something in children of object_add can have
RIVALS = ("libadwaita", "libadapta")
# Projects with more elements than this are described without them, the answer would be too long to read
MAX_ELEMENTS = 150
SIZES = (100, 3000)
ANSWER_KEYS = ("id", "label", "appearance", "enabled")
SETTER_KEYS = ("object", "property", "value")
# What screen readers say is the same for every widget
ACCESSIBLE_TYPES = ("AakaarAccessibleProperty", "AakaarAccessibleRelation", "AakaarAccessibleState")
# How to set what is no property
TYPE_NOTES = {
    "AdwBreakpoint": "breakpoint_set sets its condition and what is different then",
    "AdwAlertDialog": "answers_set sets its answers",
    "AdwMessageDialog": "answers_set sets its answers",
}
# What reads a file of the project again after somebody else changed it
RELOAD_TOOLS = {
    ".ui": "import_ui with reload", ".blp": "import_ui with reload", ".css": "css_set with reload",
}
CHILD_KEYS = ("type", "name", "properties", "child_type", "property", "children")
MAX_COPIES = 50
# How many names of icons an answer has
MAX_ICONS = 100
NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_\-]*$")


class ToolError(Exception):
    """An error meant to be read by the agent. place is the element it is about, if the message says it"""

    def __init__(self, message, place=None):
        super().__init__(message)
        self.place = place


class ToolContent:
    """What a tool answers with when it is more than data, as parts of an MCP result"""

    def __init__(self, parts):
        self.parts = parts


class ToolWork:
    """
    An answer which takes a moment. work does not touch the project, so that it can be done in a thread, finish
    makes the answer of what it returns.
    """

    def __init__(self, work, finish):
        self.work = work
        self.finish = finish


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
CHILD_TYPE = {"type": "string", "description": "Where it goes in parent, such as top, start or end. type_info of the parent "
                                               "lists them. Default is the usual place"}


class AakaarAgentSession:
    def __init__(self, root):
        self.root = os.path.realpath(root)
        if not os.path.isdir(self.root):
            raise ToolError(f"Root folder {root} does not exist")
        self.project = None
        # The name the agent has for itself
        self.client = None
        # What the files of the project had in them the last time they were read or written here
        self.digests = {}
        # The same as an AakaarContents, to remember what changed
        self.saved = None
        # How the project was since then, the user could see and save each of them. Fingerprints of AakaarContents
        self.known = []
        # Who calls it does what a ToolWork is about
        self.returns_work = False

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

        try:
            data = function(self, **arguments)
        finally:
            self._remember_files()
        if isinstance(data, ToolWork) and not self.returns_work:
            return data.finish(data.work())
        return data

    # Helpers

    def _forget_file(self, path):
        """It is about to be read again, whatever was in it before does not matter anymore"""
        for known in [known for known in self.digests if os.path.realpath(known) == path]:
            del self.digests[known]

    def _remember_files(self, again=False):
        """Files which are new in the project, or all of them again"""
        if again:
            self.digests = {}
        for path in self.project.get_files() if self.project else []:
            if path not in self.digests:
                self.digests[path] = file_digest(path)

    def _get_changed_files(self):
        """Files somebody else wrote after they were read here"""
        files = self.project.get_files()
        return [p for p in files if p in self.digests and file_digest(p) not in [None, self.digests[p]]]

    def _get_contents_on_disk(self):
        try:
            return AakaarProject(filename=self.project.filename).get_contents()
        except Exception:
            # The user can have left it broken
            return None

    def _set_saved(self):
        """The project is the same as its files now"""
        self.saved = self.project.get_contents()
        self.known = [self.saved.get_fingerprint()]
        self._remember_files(again=True)

    def get_draft(self):
        """The open project as it is now, for the application to show, and how it was before since it was saved"""
        if self.project is None:
            return None
        contents = self.project.get_contents()
        if (fingerprint := contents.get_fingerprint()) not in self.known:
            self.known.append(fingerprint)
        return {
            "place": get_place(self.project.filename), "time": time.time(), "client": self.client,
            "known": self.known, "contents": contents.to_dict(),
        }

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

        # Something removed can still be known to the project, for undo
        exists = self.project.db.execute(
            "SELECT 1 FROM object WHERE ui_id=? AND object_id=?;", (ui.ui_id, object_id)
        ).fetchone()
        obj = self.project.get_object_by_id(ui.ui_id, object_id) if exists else None
        if obj is None:
            raise ToolError(f"Object {ref!r} not found in {self._ui_name(ui)}, see project_tree")
        return obj

    def _find_type(self, type_id):
        """Also in the libraries which are not switched on"""
        project = self._project()
        if info := project.type_info.get(type_id, None):
            return info
        return next((lib.type_info[type_id] for lib in project.library_info.values() if type_id in lib.type_info), None)

    @contextmanager
    def _libraries_for(self, type, children):
        """Switches on what an element with others in it needs, if it can be added. Returns the names of new libraries"""
        project = self.project
        types, waiting = [type], list(children or [])
        while waiting:
            child = waiting.pop()
            if isinstance(child, dict):
                types.append(child.get("type"))
                waiting += child["children"] if isinstance(child.get("children"), list) else []
        before = {library_id: bool(info.enabled) for library_id, info in project.library_info.items()}
        added = [library_id for library_id, info in project.library_info.items()
                 if not before[library_id] and any(isinstance(t, str) and t in info.type_info for t in types)]
        try:
            for library_id in added:
                project.library_info[library_id].enabled = True
            if all(project.library_info[name].enabled for name in RIVALS if name in project.library_info) and \
                    any(name in added for name in RIVALS):
                raise ToolError(f"{' and '.join(RIVALS)} can not be in one project, both style the whole application")
            yield added
        except Exception:
            for library_id in added:
                project.library_info[library_id].enabled = False
            for library_id, enabled in before.items():
                if enabled:
                    project.library_info[library_id].enabled = True
            raise

    def _type(self, type_id):
        info = self._find_type(type_id)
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
            parent = self._find_type(type_id)
            if parent is None:
                continue
            for key, value in getattr(parent, attribute).items():
                retval.setdefault(key, value)
        return retval

    def _accessible_members(self, info):
        """What can be set for screen readers"""
        if not info.is_a("GtkWidget"):
            return {}
        types = [self.project.type_info.get(type_id, None) for type_id in ACCESSIBLE_TYPES]
        role = self._type_members(info, "properties").get("accessible-role", None)
        return {
            key: prop for accessible in types if accessible for key, prop in accessible.properties.items()
            if not role or self.project.db.is_accessible_allowed(role.default_value, prop.owner_id, prop.a11y_property_id)
        }

    def _choices(self, type_id):
        """Return (kind, rows) for enum and flags types"""
        info = self._find_type(type_id)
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
            try:
                target = self._object(ui, value)
            except ToolError as e:
                raise ToolError(f"The {where} needs an element: {e}")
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
                number = float(text)
                if not math.isfinite(number):
                    raise ValueError()
                if info.type_id in INTEGER_TYPES:
                    # Some agents write every number as 400.0
                    number = int(number) if isinstance(value, float) and number.is_integer() else int(text)
                    text = str(number)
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
        retval = {"object_id": obj.object_id, "type": obj.type_id, "name": obj.name}
        if obj.type:
            retval["child_type"] = obj.type
        if obj.parent_id and (property_id := obj.inline_property_id):
            retval["property"] = property_id
        return retval

    def _get_child_type(self, parent, info, wanted, obj=None):
        """Where an element of the type info goes in parent, None if there is only one place. obj is there already"""
        places = self._type_members(parent.info, "child_types")
        if wanted is None:
            place = (get_room(parent, info) or {}).get("child_type", None)
            return place if place in places else None

        if wanted not in places:
            names = f"it can be {', '.join(sorted(places))}" if places else "it has none"
            raise ToolError(f"{parent.type_id} has no child_type {wanted!r}, {names}")
        siblings = [parent.get_item(i) for i in range(parent.get_n_items())]
        there = [child for child in siblings if child is not obj and child.type == wanted]
        if (most := places[wanted].max_children) and len(there) >= most:
            raise ToolError(f"{parent.type_id} already has {there[0].name or there[0].type_id} as {wanted}")
        return wanted

    def _can_be_value(self, prop_info, info):
        return bool(
            prop_info.is_object and not prop_info.disabled and not prop_info.disable_inline_object
            and prop_info.type_id not in ["GObject", "GtkWidget"] and info.is_a(prop_info.type_id)
        )

    def _get_value_property(self, parent, info, wanted):
        """The property of parent a new element of the type info is the value of, None if it is a child like others"""
        known = self._type_members(parent.info, "properties")
        if wanted is None:
            if self.project.target_tk != "gtk-4.0" or info.is_builtin or info.is_a("GtkWidget"):
                return None
            if info.is_a("GtkExpression"):
                return None
            # A list or a model is not a child of what shows it
            found = [property_id for property_id, prop_info in known.items() if self._can_be_value(prop_info, info)]
            if not found:
                return None
            if len(found) > 1:
                raise ToolError(
                    f"{info.type_id} is not shown by {parent.type_id} itself. Use property to say what it is for: "
                    f"{', '.join(sorted(found))}"
                )
            wanted = found[0]

        prop = self._property(parent, wanted)
        if self.project.target_tk != "gtk-4.0" or prop.info.disable_inline_object:
            raise ToolError(f"Add it without parent, and use property_set to set {wanted} to its name")
        if not prop.info.is_object or prop.info.type_id != "GObject" and not info.is_a(prop.info.type_id):
            raise ToolError(f"The property {wanted} needs a {prop.info.type_id}, not a {info.type_id}")
        if prop.inline_object_id or prop.value not in [None, "", "0", prop.info.default_value]:
            raise ToolError(f"{wanted} of {parent.name or parent.type_id} already has a value, remove it first")
        return wanted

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
        project = AakaarProject(filename=path, target_tk=target_tk)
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
        self._set_saved()

    def _check_blueprint(self):
        if self._project().target_tk != "gtk-4.0":
            raise ToolError("Blueprint only supports GTK 4, use .ui files in a GTK 3 project")

    # Project

    @tool("Create a new project (.aakaar) inside the allowed folder", required=["path"], path=STR,
          target={"type": "string", "enum": ["gtk4", "gtk3"], "description": "Toolkit, default gtk4"})
    def project_create(self, path, target="gtk4"):
        full = self._path(path)
        if not full.endswith(constants.PROJECT_EXTENSIONS):
            raise ToolError("Project file name must end in .aakaar, or .cmb to use it in Cambalache too")
        if os.path.exists(full):
            raise ToolError(f"{path} already exists, use project_open")
        if target not in TARGETS:
            raise ToolError("target must be gtk4 or gtk3")
        os.makedirs(os.path.dirname(full), exist_ok=True)
        self._open(full, TARGETS[target])
        self.project.use_modern_look()
        self.project.save()
        self._set_saved()
        return {"project": full, "target": TARGETS[target]}

    @tool("Open an existing .aakaar or .cmb project. Unsaved changes of the current project are lost",
          required=["path"], path=STR)
    def project_open(self, path):
        full = self._path(path)
        if not os.path.isfile(full):
            raise ToolError(f"{path} does not exist")
        self._open(full)
        return self.project_tree()

    @tool("Write the project and its UI files to disk. It refuses to when the user saved something else meanwhile",
          overwrite={"type": "boolean", "description": "Replace what the user saved. Only after asking the user"})
    def project_save(self, overwrite=False):
        project = self._project()
        changed = self._get_changed_files()
        on_disk = self._get_contents_on_disk() if changed else None
        # The user can save what they see while the agent works, nothing of it is missing here
        is_ours = on_disk is not None and on_disk.get_fingerprint() in self.known
        if changed and not is_ours and not overwrite:
            names = ", ".join(os.path.relpath(path, self.root) for path in changed)
            again = {RELOAD_TOOLS.get(os.path.splitext(path)[1], None) for path in changed}
            if None in again:
                advice = "Use project_open to get that version and make your changes again"
            else:
                advice = f"Use {' and '.join(sorted(again))} to get that version, what you changed in other files stays"
            raise ToolError(
                f"Not saved, the user changed {names} after you opened the project. {advice}. Or ask the user, and use "
                "overwrite if that version is not needed"
            )
        # What is replaced is the one of the user then
        before = self.saved if is_ours else on_disk or self.saved
        files = [self._project_path(self._ui_name(ui)) for ui in project.get_ui_list()]
        for filename in files:
            os.makedirs(os.path.dirname(filename), exist_ok=True)
        if not project.save():
            raise ToolError("The project could not be saved")
        self._set_saved()
        add_version(project.filename, before, self.saved, author=self.client)
        return {"saved": [project.filename] + files}

    @tool("Show the UI files with their elements, links and notes. Of a large project you get only the files and what is at "
          "the top of each, use ui to see everything in one", ui={"type": "string", "description": "Only this UI file"})
    def project_tree(self, ui=None):
        project = self._project()
        if ui is not None:
            return self._describe_ui(self._ui(ui))

        uis = project.get_ui_list()
        is_large = len(uis) > 1 and sum(map(self._count_elements, uis)) > MAX_ELEMENTS
        return {
            "project": project.filename,
            "target": project.target_tk,
            "uis": [self._describe_ui(ui, not is_large) for ui in uis],
            **({"more": "Use project_tree with ui to see all elements of one of them"} if is_large else {}),
            "css": [css.filename for css in project.get_css_providers()],
            "resources": self._gresource_tree(),
            **({"icon_folders": folders} if (folders := project.get_icon_folders()) else {}),
        }

    def _count_elements(self, ui):
        return self.project.db.execute("SELECT count(*) FROM object WHERE ui_id=?;", (ui.ui_id,)).fetchone()[0]

    def _describe_ui(self, ui, with_elements=True):
        retval = {"ui": self._ui_name(ui)}
        if with_elements:
            retval["objects"] = self._tree(ui, None)
        else:
            retval["elements"] = self._count_elements(ui)
            retval["at_the_top"] = [self._describe(ui.get_item(i)) for i in range(ui.get_n_items())]
        if with_elements and (links := get_links(self.project, ui.ui_id)):
            retval["links"] = [self._describe_link(link) for link in links]
        if notes := get_notes(self.project, ui.ui_id):
            retval["notes_of_the_user"] = [
                {"note_id": note.note_id, "object": note.object.name or note.object.object_id, "text": note.text}
                for note in notes
            ]
        if ui.template_id:
            retval["template"] = self.project.get_object_by_id(ui.ui_id, ui.template_id).name
        return retval

    # UI files

    @tool("Add a new UI file (.ui or .blp) to the project, empty or from a ready-made screen: "
          "app-window (title bar and a button), settings (switches and fields), list-detail (list with what is chosen "
          "next to it) or dialog (a question). Look at project_tree afterwards for the names in it",
          required=["filename"], filename=STR,
          start_from={"type": "string", "enum": [s.id for s in get_starters()], "description": "Default blank"})
    def ui_add(self, filename, start_from="blank"):
        starters = [s.id for s in get_starters() if self._project().target_tk in s.targets]
        if start_from not in starters:
            raise ToolError(f"start_from must be one of {', '.join(starters)}")
        full = self._project_path(filename)
        if not filename.endswith((".ui", ".blp")):
            raise ToolError("UI file name must end in .ui or .blp")
        if filename.endswith(".blp"):
            self._check_blueprint()
        if os.path.exists(full):
            raise ToolError(f"{filename} already exists on disk, use import_ui")
        if self.project.get_ui_by_filename(full):
            raise ToolError(f"{filename} is already part of the project")
        with self._step(f"Add UI {filename}"):
            ui = self.project.add_ui(full)
            if ui is None:
                raise ToolError(f"Could not add {filename}")
            fill_screen(ui, start_from)
        return self._describe_ui(ui)

    @tool("Remove a UI from the project, the file on disk is kept", required=["ui"], ui=UI)
    def ui_remove(self, ui):
        obj = self._ui(ui)
        with self._step(f"Remove UI {ui}"):
            self.project.remove_ui(obj)
        return {"removed": ui}

    @tool("Import an existing .ui or .blp file into the project and report what was not understood",
          required=["path"], path=STR,
          reload={"type": "boolean", "description": "Read a file of the project again after it was changed on disk. What you "
                                                    "changed in this one and did not save is lost, the others stay"})
    def import_ui(self, path, reload=False):
        full = self._path(path)
        project = self._project()
        if not os.path.isfile(full):
            raise ToolError(f"{path} does not exist")
        if not full.endswith((".ui", ".blp")):
            raise ToolError("Only .ui and .blp files can be imported")
        if full.endswith(".blp"):
            self._check_blueprint()
        known = project.get_ui_by_filename(full)
        if known and not reload:
            raise ToolError(f"{path} is already part of the project, use reload to read it again")

        # Check syntax first, the importer can not recover from a broken file
        try:
            with open(full, "rb") as fd:
                data = fd.read()
            if full.endswith(".blp"):
                data = aakaar_blueprint_compile(data.decode())
            etree.fromstring(data)
        except Exception as e:
            raise ToolError(f"Could not parse {path}: {e}")

        if full.endswith(".ui"):
            target = AakaarDB.get_target_from_file(full) or AakaarProject.get_target_from_ui_file(full)
            if target and target != project.target_tk:
                raise ToolError(f"{path} is a {target} file, this project targets {project.target_tk}")

        self._forget_file(full)
        if known:
            try:
                project.set_ui_code(known, data.decode())
            except AakaarCodeError as e:
                raise ToolError(f"Could not read {path} again: {e}")
            project.db.commit()
            return {"ui": self._ui_name(known), "elements": self._count_elements(known)}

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
                return {"blueprint": aakaar_blueprint_decompile(xml)}
            except Exception as e:
                raise ToolError(f"Could not convert to Blueprint: {e}")
        return {"xml": xml}

    @tool("Get a picture of a screen as it looks now, to check your work. Without object you get every window in it. "
          "What opens in a window is not in its picture, use object with the GtkPopover to see it. It shows how things look, "
          "not what happens when they are used",
          ui=UI, object=OBJ, dark={"type": "boolean", "description": "With the dark style, default false"},
          width={"type": "integer", "description": "How wide the user made the window, such as 360 for a phone. Default is "
                                                   "its own size"},
          height={"type": "integer", "description": "The same for the height"})
    def screen_picture(self, ui=None, object=None, dark=False, width=None, height=None):
        ui_obj = self._ui(ui)
        obj = self._object(ui_obj, object) if object is not None else None
        if obj and obj.parent_id and not obj.info.is_a("GtkPopover"):
            raise ToolError("Only a window, a popover or something else without a parent can be drawn alone. Leave object out "
                            "to see it in its window")
        for name, value in [("width", width), ("height", height)]:
            if value is not None and (not isinstance(value, int) or isinstance(value, bool)
                                      or not SIZES[0] <= value <= SIZES[1]):
                raise ToolError(f"{name} must be between {SIZES[0]} and {SIZES[1]}")

        toplevel, missing_icons = obj, {}
        try:
            pictures = get_pictures(
                self.project, ui_obj, obj.object_id if obj else None, "dark" if dark else "light", (width, height),
                missing_icons
            )
        except PictureError as e:
            raise ToolError(str(e))

        parts = []
        for object_id, real_width, real_height, png in pictures:
            obj = self.project.get_object_by_id(ui_obj.ui_id, object_id)
            text = f"{obj.type_id} {obj.name or object_id}, {real_width} × {real_height} pixels"
            if real_width > (width or real_width) or real_height > (height or real_height):
                text += ". It can not be smaller, because of what is in it or its width-request and height-request"
            parts += [{"type": "text", "text": text}, {"type": "image", "data": png, "mimeType": "image/png"}]
        texts = [*self._describe_fonts().get("fonts", []), *self._describe_icons(ui_obj, missing_icons, toplevel)]
        parts += [{"type": "text", "text": text} for text in texts]
        return ToolContent(parts)

    def _describe_fonts(self):
        """Nothing else says that a picture has another font than the styles"""
        fonts = get_missing_fonts(self.project)
        texts = [f"The font {name} of {css} is not installed here, another one is used instead" for name, css in fonts]
        return {"fonts": texts} if texts else {}

    def _describe_contrast(self, about):
        """What check_screen does not call a problem, or could not look at"""
        texts = []
        if pale := about.get("pale"):
            texts.append(
                f"{len(pale)} {'text has' if len(pale) == 1 else 'texts have'} the style dimmed or dim-label and a contrast "
                f"of {min(pale.values()):.1f} to 1. That is how the system shows less important text, so it is not in the "
                "problems. Do not use this style for what everybody has to read"
            )
        if hidden := about.get("hidden"):
            texts.append(
                f"{len(hidden)} {'text' if len(hidden) == 1 else 'texts'} can not be seen when the screen opens, such as on "
                "another page, in a popover or only shown under the pointer, so their contrast was not checked"
            )
        return {"about_contrast": texts} if texts else {}

    def _describe_icons(self, ui, missing, toplevel=None):
        """The missing icons of what is in a picture"""
        icons = []
        for object_id, names in missing.items():
            obj = self.project.get_object_by_id(ui.ui_id, object_id)
            while toplevel and obj and obj is not toplevel:
                obj = obj.parent
            if obj:
                icons += names
        texts, folders = [], find_icon_folders(self.project, icons) if icons else {}
        for icon in dict.fromkeys(icons):
            if folder := folders.get(icon):
                where = f"but it is in the folder {folder}. It has to be one of the icon folders of the project (icons_add)"
            else:
                where = "so the sign for a missing one is in the picture"
            texts.append(f"The icon {icon} is not known here, {where}")
        return texts

    @tool("Look for what makes a screen hard to use: missing names for screen readers, weak contrast in light and dark "
          "colors, buttons which are too small, pictures and icons which are not there", ui=UI)
    def check_screen(self, ui=None):
        ui_obj = self._ui(ui)
        errors = []

        def finish(drawings):
            problems = find_problems(ui_obj, drawings, about := {})
            return {"problems": [
                {**self._describe(problem.object), "problem": problem.title, "detail": problem.detail} for problem in problems
            ], **({"not_checked": f"Contrast and sizes, because there is no picture: {errors[0]}"} if errors else {}),
                **self._describe_fonts(), **self._describe_contrast(about)}

        return ToolWork(prepare_drawings(ui_obj, errors), finish)

    @tool("The sketch or screenshot the user gave with a request, which says its id", required=["id"], id=STR)
    def attached_picture(self, id):
        if (png := aakaar_attachment.load(id)) is None:
            raise ToolError("This picture is not there anymore, ask the user for it")
        return ToolContent([{"type": "image", "data": base64.b64encode(png).decode(), "mimeType": "image/png"}])

    @tool("A note of the user is done, after what it says about its element was changed. project_tree lists the notes",
          required=["note_id"], note_id=INT)
    def note_done(self, note_id):
        note = next((note for note in get_notes(self._project()) if note.note_id == note_id), None)
        if note is None:
            raise ToolError(f"There is no note {note_id}")
        with self._step(f"Note done: {note.text}"):
            remove_note(self.project, note_id)
        return {"done": note.text}

    @tool("Offer the project as it is now as a suggestion and start again from the one on disk, which stays as it is. "
          "Use it when the user wants several to choose from: make up to three which are clearly different, one after "
          "the other. The user sees them next to each other in Aakaar", required=["title"],
          title={"type": "string", "description": "Two to four words which say what is different about it"})
    def suggestion_add(self, title):
        project = self._project()
        after = project.get_contents()
        if not title.strip():
            raise ToolError("It needs a title")
        if not get_changes(self.saved, after):
            raise ToolError("Nothing is different from the project on disk, make the change first")
        add_suggestion(project.filename, AakaarSuggestion(title, self.saved, after, self.client))
        self._open(project.filename)
        return {"suggestion": title, "next": "The project is as it was before. Make the next one, or tell the user to look"}

    @tool("A complete Python program which shows the screen and does what its links say, to start an application from. "
          "Nothing is written, save it next to the .ui file", ui=UI)
    def starter_code(self, ui=None):
        return {"python": get_starter_code(self.project, self._ui(ui))}

    # Objects

    @tool("Add an element, also with others in it. properties is an object of property name to value", required=["type"],
          ui=UI, type={"type": "string", "description": "Type name such as GtkButton, see type_list"},
          parent=OBJ, name=STR, position={"type": "integer", "description": "Among the elements in parent, starting at 0. "
                                                                            "Default is the end"},
          properties={"type": "object"}, child_type=CHILD_TYPE,
          property={"type": "string", "description": "It is the value of this property of parent and not a child, such as "
                                                     "model for the entries of a drop-down"},
          children={"type": "array", "items": {"type": "object"}, "description":
                    "Elements to add in it, each an object with type and the others from here: name, properties, child_type, "
                    "property, children"})
    def object_add(self, type, ui=None, parent=None, name=None, position=None, properties=None, child_type=None,
                   property=None, children=None):
        ui_obj = self._ui(ui)
        parent_obj = self._object(ui_obj, parent) if parent is not None else None
        links = []
        with self._libraries_for(type, children) as libraries, self._step(f"Add object {name or type}"):
            obj = self._add(ui_obj, parent_obj, type, name, position, properties, child_type, property, children, links)
            for link in links:
                self._set_link(ui_obj, *link)
        retval = self._describe(obj)
        if libraries:
            retval["new_library"] = f"The application needs {', '.join(libraries)} now"
            boxes = [name for name in libraries if not is_installed(self.project.library_info[name])]
            if boxes:
                retval["new_library"] += (
                    f". Aakaar does not have {' and '.join(boxes)}, so the canvas and pictures show a box with the name of the "
                    "element. The file has the real one, the code of the application has to load the library and fill it"
                )
        if children:
            retval["children"] = self._tree(ui_obj, obj.object_id)
        return retval

    def _set_link(self, ui, obj, property_id, value, place):
        prop = self._property(obj, property_id)
        try:
            prop.value = self._value(prop.info, value, ui)
        except ToolError as e:
            raise ToolError(f"{' in '.join(place)}: {e}", place[0]) if place else e

    def _add(self, ui_obj, parent_obj, type, name=None, position=None, properties=None, child_type=None, property=None,
             children=None, links=None, place=()):
        """
        Properties which are another element are added to links, as the arguments of _set_link(). They can be about something
        which is added later, so they have to be set at the end. place is what messages call it, and what it is in
        """
        info = self._type(type)
        if not info.instantiable and not info.is_menu_builtin:
            raise ToolError(f"{type} can not be created, pick a concrete type")

        if parent_obj and not self.project._check_can_add(type, parent_obj.type_id):
            raise ToolError(f"{type} can not be a child of {parent_obj.type_id}")
        if parent_obj is None and (child_type or property):
            raise ToolError(f"{'child_type' if child_type else 'property'} needs a parent")
        if child_type and property:
            raise ToolError("Use child_type for a child or property for a value, not both")
        if parent_obj:
            if not child_type:
                property = self._get_value_property(parent_obj, info, property)
            if not property:
                child_type = self._get_child_type(parent_obj, info, child_type)
        if name is not None:
            self._check_name(ui_obj, name)
        if position is not None:
            if parent_obj is None:
                raise ToolError("position needs a parent")
            if not 0 <= position <= parent_obj.n_items:
                raise ToolError(f"position must be between 0 and {parent_obj.n_items}")

        # Validate every property before changing anything
        known = {**self._accessible_members(info), **self._type_members(info, "properties")}
        for property_id, value in (properties or {}).items():
            if property_id not in known:
                raise ToolError(f"{type} has no property {property_id!r}, see type_info")
            if not known[property_id].is_object:
                self._value(known[property_id], value, ui_obj)
        for child in children or []:
            self._check_child(child, name or type)

        obj = self.project.add_object(
            ui_obj.ui_id, type, name, parent_obj.object_id if parent_obj else None, child_type=child_type,
            inline_property=property,
        )
        if obj is None:
            raise ToolError(f"Could not add {type}")
        # The others make room for it
        if position is not None and position != obj.position:
            parent_obj.reorder_child(obj, position)
        for property_id, value in (properties or {}).items():
            prop = self._property(obj, property_id)
            if prop.info.is_object:
                links.append((obj, property_id, value, place))
            else:
                prop.value = self._value(prop.info, value, ui_obj)
        for i, child in enumerate(children or []):
            inside = child.get("name") or f"{child['type']}, number {i + 1}", name or type
            try:
                self._add(ui_obj, obj, **child, links=links, place=inside)
            except ToolError as e:
                if e.place:
                    raise
                raise ToolError(f"{' in '.join(inside)}: {e}", inside[0])
        return obj

    def _check_child(self, child, parent):
        if not isinstance(child, dict) or not isinstance(child.get("type"), str):
            raise ToolError(f"Each of the children of {parent} has to be an object with a type")
        if unknown := [key for key in child if key not in CHILD_KEYS]:
            raise ToolError(f"Unknown arguments of a {child['type']} in {parent}: {', '.join(unknown)}")
        if not isinstance(child.get("properties") or {}, dict) or not isinstance(child.get("children") or [], list):
            raise ToolError(f"properties of a {child['type']} in {parent} has to be an object, and children an array")

    @tool("Copy an element with everything in it, to right after it. Names in the copies are new, the answer has them",
          required=["object"], ui=UI, object=OBJ,
          count={"type": "integer", "description": f"How many copies, default 1, at most {MAX_COPIES}"})
    def object_duplicate(self, object, ui=None, count=1):
        ui_obj = self._ui(ui)
        obj = self._object(ui_obj, object)
        if not isinstance(count, int) or isinstance(count, bool) or not 1 <= count <= MAX_COPIES:
            raise ToolError(f"count must be between 1 and {MAX_COPIES}")
        if obj.internal:
            raise ToolError("Internal objects can not be copied")
        with self._step(f"Duplicate {object}"):
            copies = None if obj.inline_property_id else duplicate_object(obj, count)
            if copies is None:
                raise ToolError(f"There is no room next to {object} in its parent, put it in a GtkBox or similar first")
        retval = []
        for copy in copies:
            children = self._tree(ui_obj, copy.object_id)
            retval.append({**self._describe(copy), **({"children": children} if children else {})})
        return {"copies": retval}

    @tool("Remove an element and its children", required=["object"], ui=UI, object=OBJ)
    def object_remove(self, object, ui=None):
        obj = self._object(self._ui(ui), object)
        if obj.internal:
            raise ToolError("Internal objects can not be removed")
        retval = self._describe(obj)
        with self._step(f"Remove object {object}"):
            self.project.remove_object(obj)
        return {"removed": retval}

    @tool("Move an element into another parent or to another place in the same one, omit parent to make it a toplevel",
          required=["object"], ui=UI, object=OBJ, parent=OBJ, child_type=CHILD_TYPE)
    def object_reparent(self, object, ui=None, parent=None, child_type=None):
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

        elif child_type:
            raise ToolError("child_type needs a parent")

        is_there = parent_obj is not None and obj.parent_id == parent_obj.object_id
        if parent_obj and (child_type or not is_there):
            child_type = self._get_child_type(parent_obj, obj.info, child_type, obj)
        elif is_there:
            child_type = obj.type

        with self._step(f"Move object {object}"):
            if not is_there:
                obj.parent_id = parent_obj.object_id if parent_obj else 0
            if (obj.type or None) != (child_type or None):
                obj.type = child_type or None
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
        retval["data"] = [self._describe_data(d) for d in obj.data]
        if obj.type_id == "AdwBreakpoint":
            retval.update(describe_rule(obj))
        elif obj.custom_fragment:
            retval["extra_code"] = obj.custom_fragment
        if links := get_links(self.project, ui_obj.ui_id, obj):
            retval["links"] = [self._describe_link(link) for link in links]
        if follows := [prop for prop in get_linked_properties(obj) if prop.bind_property]:
            retval["follows"] = {prop.property_id: self._describe_follow(prop) for prop in follows}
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

    @tool("Set a property of an element: object, property and value are needed. Or set several of one or more elements "
          "with changes, all of them or none", ui=UI, object=OBJ, property=STR, value=VALUE, translatable=BOOL,
          changes={"type": "array", "items": {"type": "object"}, "description":
                   "Each an object with object, property and value, and translatable if needed"})
    def property_set(self, object=None, property=None, value=None, ui=None, translatable=None, changes=None):
        ui_obj = self._ui(ui)
        single = {"object": object, "property": property, "value": value}
        if changes is None:
            if missing := [key for key, given in single.items() if given is None]:
                raise ToolError(f"Missing arguments: {', '.join(missing)}")
            prop, text = self._check_property(ui_obj, **single, translatable=translatable)
            with self._step(f"Set {property}"):
                self._apply_property(prop, text, translatable)
            retval = {"property": property, "value": text}
            if prop.version_warning:
                retval["warning"] = prop.version_warning
            return retval

        if any(given is not None for given in (*single.values(), translatable)):
            raise ToolError("Use changes alone, each of them has its own object, property and value")
        self._check_entries("changes", changes, (*SETTER_KEYS, "translatable"), SETTER_KEYS)
        if not changes:
            raise ToolError("changes is empty")
        checked = []
        for change in changes:
            try:
                checked.append((*self._check_property(ui_obj, **change), change.get("translatable")))
            except ToolError as e:
                raise ToolError(f"Nothing was changed. {change['property']} of {change['object']}: {e}")
        with self._step(f"Set {len(changes)} properties"):
            for prop, text, can_be_translated in checked:
                self._apply_property(prop, text, can_be_translated)
        warnings = [f"{prop.object.name or prop.object.object_id}: {prop.version_warning}"
                    for prop, _text, _translatable in checked if prop.version_warning]
        return {"changed": len(changes), **({"warnings": warnings} if warnings else {})}

    def _check_property(self, ui, object, property, value, translatable=None):
        prop = self._property(self._object(ui, object), property)
        text = self._value(prop.info, value, ui)
        if translatable and not prop.info.translatable:
            raise ToolError(f"{property} is not translatable")
        return prop, text

    def _apply_property(self, prop, text, translatable):
        prop.value = text
        if translatable is not None:
            prop.translatable = translatable

    @tool("Restore a property to its default", required=["object", "property"], ui=UI, object=OBJ, property=STR)
    def property_unset(self, object, property, ui=None):
        prop = self._property(self._object(self._ui(ui), object), property)
        with self._step(f"Unset {property}"):
            prop.clear_binding()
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

    # Links and values which follow others

    def _describe_link(self, link):
        return {
            "link_id": link.link_id,
            "source": link.source.name,
            "event": link.trigger,
            "action": link.action,
            "target": link.target.name,
            "handler": link.signal.handler,
        }

    @tool("Make an element do something to another one of the same UI file, such as a button which opens a window or "
          "goes to a page. The user can try it in the preview and sees an arrow. The .ui file only has the name of the "
          "handler function, the application has to do the action in it",
          required=["source", "target"], ui=UI, source=OBJ, target=OBJ,
          action={"type": "string", "enum": ["open", "close", "show", "hide", "toggle", "page"],
                  "description": "open and close are for windows, page for what is in a stack or notebook. "
                                 "Default is the most likely one"},
          event={"type": "string", "description": "What the user does, e.g. clicked or notify::active"})
    def link_add(self, source, target, ui=None, action=None, event=None):
        ui_obj = self._ui(ui)
        source_obj, target_obj = self._object(ui_obj, source), self._object(ui_obj, target)
        target_obj = resolve_target(target_obj)

        if get_link_problem(source_obj, target_obj):
            if not get_triggers(source_obj):
                raise ToolError(f"{source_obj.type_id} can not start a link, use something to click, switch or type in")
            names = ", ".join(str(obj.name or obj.object_id) for obj in get_targets(source_obj)[:20])
            raise ToolError(f"{source!r} can not be linked to {target!r}, it can to: {names or 'nothing in this file'}")

        actions = get_actions(source_obj, target_obj)
        if action is not None and action not in actions:
            raise ToolError(f"The action for {target!r} must be one of {', '.join(actions)}, got {action!r}")
        events = [get_signal_name(e.signal_id, e.detail) for e in get_triggers(source_obj)]
        if event is not None and event not in events:
            raise ToolError(f"The event of {source!r} must be one of {', '.join(events)}, got {event!r}")

        with self._step(f"Link {source} to {target}"):
            link = add_link(source_obj, target_obj, action, event)
        return self._describe_link(link)

    @tool("Remove a link and its handler, see project_tree for the links", required=["link_id"], ui=UI, link_id=INT)
    def link_remove(self, link_id, ui=None):
        links = get_links(self._project(), self._ui(ui).ui_id)
        link = next((link for link in links if link.link_id == link_id), None)
        if link is None:
            raise ToolError(f"No link {link_id}, available: {', '.join(str(link.link_id) for link in links) or 'none'}")
        with self._step("Remove link"):
            remove_link(link)
        return {"removed": link_id}

    def _describe_follow(self, prop):
        source = prop.bind_property
        both_ways = "bidirectional" in (prop.bind_flags or "").lower()
        return {"source": source.object.name, "source_property": source.property_id, "both_ways": both_ways}

    @tool("Make a property always have the value of another one of the same UI file, such as a label which shows what is "
          "typed in a field. GTK does it, the application needs no code. property_unset stops it",
          required=["object", "property", "source", "source_property"], ui=UI, object=OBJ, property=STR, source=OBJ,
          source_property=STR, both_ways={"type": "boolean", "description": "Also change the source, default false"})
    def value_follow(self, object, property, source, source_property, ui=None, both_ways=False):
        ui_obj = self._ui(ui)
        prop = self._property(self._object(ui_obj, object), property)
        if prop.info.disabled or prop.info.construct_only:
            raise ToolError(f"{property} can not follow another property")
        source_obj = self._object(ui_obj, source)
        source_prop = self._property(source_obj, source_property)

        usable = next(([p.property_id for p in props] for obj, props in get_sources(prop) if obj is source_obj), [])
        if source_property not in usable:
            names = ", ".join(usable) or "none"
            raise ToolError(f"{property} can not follow {source_property} of {source!r}, usable: {names}")

        with self._step(f"{property} follows {source}"):
            link_value(prop, source_prop, both_ways)
        return self._describe_follow(prop)

    # Custom data (style classes, list items, file filters...)

    def _data(self, obj, data_id):
        data = obj.data_dict.get(data_id, None)
        if data is None:
            raise ToolError(f"No data {data_id!r}, see object_info")
        return data

    def _data_specs(self, info):
        """Data tags a type accepts including the inherited ones"""
        return self._type_members(info, "data")

    def _data_value(self, key, type_id, value):
        spec = SimpleNamespace(
            property_id=key, type_id=type_id, is_object=False, disabled=False, minimum=None, maximum=None
        )
        return self._value(spec, value)

    def _describe_spec(self, spec):
        retval = {}
        if spec.type_id:
            retval["value"] = spec.type_id
        if spec.args:
            retval["args"] = {key: arg.type_id for key, arg in spec.args.items()}
        if spec.children:
            retval["children"] = {key: self._describe_spec(child) for key, child in spec.children.items()}
        return retval

    def _describe_data(self, data):
        retval = {"data": data.get_id_string(), "key": data.info.key}
        if data.value is not None:
            retval["value"] = data.value
        args = {key: data.get_arg(key) for key in data.info.args if data.get_arg(key) is not None}
        if args:
            retval["args"] = args
        if data.children:
            retval["children"] = [self._describe_data(child) for child in data.children]
        return retval

    @tool("Add custom data such as a style class (key 'style', then child 'class' with args name) or "
          "list items. type_info shows which keys a type accepts", required=["object", "key"], ui=UI,
          object=OBJ, key=STR, value=VALUE, args={"type": "object"}, translatable=BOOL,
          parent={"type": "string", "description": "data id of the entry to add a child to"})
    def data_add(self, object, key, ui=None, value=None, args=None, translatable=None, parent=None):
        obj = self._object(self._ui(ui), object)

        if parent is None:
            container = obj
            specs = self._data_specs(self._type(obj.type_id))
        else:
            container = self._data(obj, parent)
            specs = container.info.children

        spec = specs.get(key, None)
        if spec is None:
            raise ToolError(f"No data key {key!r} here, available: {', '.join(sorted(specs)) or 'none'}")

        if value is not None:
            if not spec.type_id:
                raise ToolError(f"{key} is a container and takes no value, add children to it")
            value = self._data_value(key, spec.type_id, value)
        if translatable and not spec.translatable:
            raise ToolError(f"{key} is not translatable")

        unknown = [name for name in (args or {}) if name not in spec.args]
        if unknown:
            raise ToolError(f"{key} has no argument {', '.join(unknown)}; it takes {', '.join(spec.args) or 'none'}")
        values = {name: self._data_value(name, spec.args[name].type_id, v) for name, v in (args or {}).items()}

        with self._step(f"Add {key}"):
            data = container.add_data(key, value)
            if data is None:
                raise ToolError(f"Could not add {key}")
            # The listed wrapper is the one which keeps track of children
            data = obj.data_dict.get(data.get_id_string(), data)
            for name, text in values.items():
                data.set_arg(name, text)
            if translatable is not None:
                data.translatable = translatable
        return self._describe_data(data)

    @tool("Remove a custom data entry and its children", required=["object", "data"], ui=UI, object=OBJ,
          data={"type": "string", "description": "data id from object_info"})
    def data_remove(self, object, data, ui=None):
        obj = self._object(self._ui(ui), object)
        entry = self._data(obj, data)
        container = entry.parent if entry.parent else obj
        with self._step("Remove data"):
            if not container.remove_data(entry):
                raise ToolError(f"Could not remove {data}")
        return {"removed": data}

    def _check_entries(self, name, entries, keys, required):
        if not isinstance(entries, list):
            raise ToolError(f"{name} has to be an array")
        for entry in entries:
            if not isinstance(entry, dict):
                raise ToolError(f"Each of {name} has to be an object with {', '.join(keys)}")
            if missing := [key for key in required if entry.get(key) is None]:
                raise ToolError(f"Each of {name} needs {', '.join(missing)}")
            if unknown := [key for key in entry if key not in keys]:
                raise ToolError(f"Unknown in {name}: {', '.join(unknown)}")

    @tool("Set the answers of a question such as an AdwAlertDialog, the buttons at its bottom. They replace the ones it has. "
          "The application gets the id of what the user chose", required=["object", "answers"], ui=UI, object=OBJ,
          answers={"type": "array", "items": {"type": "object"}, "description":
                   "Each an object with id and label, and if needed appearance (suggested or destructive) and enabled"},
          translatable={"type": "boolean", "description": "The labels can be translated, default true"})
    def answers_set(self, object, answers, ui=None, translatable=True):
        obj = self._object(self._ui(ui), object)
        spec = self._data_specs(self._type(obj.type_id)).get("responses", None)
        if spec is None:
            raise ToolError(f"{obj.type_id} has no answers, use an AdwAlertDialog")
        self._check_entries("answers", answers, ANSWER_KEYS, ("id", "label"))
        ids = [str(answer["id"]) for answer in answers]
        if len(set(ids)) != len(ids) or "" in ids:
            raise ToolError("Each of the answers needs an id of its own")
        args = spec.children["response"].args
        values = [
            {key: self._data_value(key, args[key].type_id, answer[key]) for key in args if answer.get(key) is not None}
            for answer in answers
        ]

        with self._step(f"Set answers of {object}"):
            for data in [data for data in obj.data if data.info.key == "responses"]:
                obj.remove_data(data)
            container = obj.add_data("responses") if answers else None
            for answer, value in zip(answers, values):
                data = container.add_data("response", str(answer["label"]))
                for key, text in value.items():
                    data.set_arg(key, text)
                data.translatable = translatable
        return {**self._describe(obj), "answers": answers}

    @tool("Make elements different while a window or dialog is small or large, with an AdwBreakpoint of Libadwaita. It works "
          "without code. screen_picture with a width shows it, and object_remove of the breakpoint takes it away",
          required=["object", "condition", "setters"], ui=UI,
          object={**OBJ, "description": "The window or dialog for a new one, or a breakpoint which is there to change it"},
          condition={"type": "string", "description": "When, such as max-width: 500sp. Also min-width, max-height, "
                                                      "min-height, max-aspect-ratio: 4/3, and several with and, or"},
          setters={"type": "array", "items": {"type": "object"}, "description":
                   "What is different then, each an object with object, property and value"})
    def breakpoint_set(self, object, condition, setters, ui=None):
        ui_obj = self._ui(ui)
        obj = self._object(ui_obj, object)
        is_there = obj.type_id == "AdwBreakpoint"
        if missing := get_missing(obj):
            raise ToolError({
                "gtk4": "It needs GTK 4", "libadwaita": "It needs Libadwaita, which this project does not use",
                "window": "It is for what is in a window or dialog",
            }[missing])
        if not is_there and not can_have_rules(obj):
            raise ToolError(f"{object!r} has to be a window or dialog with something in it, or an AdwBreakpointBin")
        if not is_condition(condition):
            raise ToolError(f"{condition!r} is not a condition like max-width: 500sp")

        self._check_entries("setters", setters, SETTER_KEYS, SETTER_KEYS)
        changes = []
        for setter in setters:
            target = self._object(ui_obj, setter["object"])
            prop = self._property(target, setter["property"])
            if prop.info.construct_only:
                raise ToolError(f"{setter['property']} can not change later")
            value = self._value(prop.info, setter["value"], ui_obj)
            if prop.info.is_object:
                value = self._object(ui_obj, value).name
                if not value:
                    raise ToolError(f"{setter['value']!r} needs a name first, see object_rename")
            changes.append((target, prop.property_id, value))

        with self._step(f"Set breakpoint of {object}"):
            rule = set_rule(obj, condition.strip(), changes)
        return {**self._describe(rule), **describe_rule(rule)}

    # Templates

    @tool("Make a toplevel object a composite widget template, its name becomes the new type name. "
          "Without object the UI stops being a template", ui=UI, object=OBJ)
    def template_set(self, object=None, ui=None):
        ui = self._ui(ui)
        obj = None
        if object is not None:
            obj = self._object(ui, object)
            if obj.parent_id:
                raise ToolError("Only a toplevel object can be a template")
            if not obj.name:
                raise ToolError("Give the object a name first, it is used as the type name")
        with self._step("Set template"):
            ui.template_id = obj.object_id if obj else 0
        return {"template": obj.name if obj else None}

    # CSS

    def _css(self, name):
        for css in self._project().get_css_providers():
            if css.filename == name:
                return css
        raise ToolError(f"No CSS file {name!r}, see project_tree")

    def _css_apply(self, css, content, priority, is_global, uis):
        if content is not None:
            css.css = content
        if priority is not None:
            css.priority = priority
        if is_global is not None:
            css.is_global = is_global
        if uis is not None:
            wanted = [self._ui(name) for name in uis]
            for ui in self.project.get_ui_list():
                if ui in wanted:
                    css.add_ui(ui)
                elif ui.ui_id in css.provider_for:
                    css.remove_ui(ui)

    CSS_ARGS = {
        "content": STR,
        "priority": INT,
        "is_global": {"type": "boolean", "description": "Apply to every UI"},
        "uis": {"type": "array", "items": STR, "description": "UI files using it when not global"},
    }

    @tool("Add a CSS file to the project, an existing file is loaded", required=["filename"], filename=STR, **CSS_ARGS)
    def css_add(self, filename, content=None, priority=None, is_global=None, uis=None):
        project = self._project()
        full = self._project_path(filename)
        if not full.endswith(".css"):
            raise ToolError("CSS file name must end in .css")
        relpath = os.path.relpath(full, os.path.dirname(project.filename))
        if any(css.filename == relpath for css in project.get_css_providers()):
            raise ToolError(f"{filename} is already part of the project")
        for name in uis or []:
            self._ui(name)

        self._forget_file(full)
        with self._step("Add CSS"):
            css = project.add_css(full)
            if css is None:
                raise ToolError(f"Could not add {filename}")
            if content is None and css.css is None:
                content = ""
            self._css_apply(css, content, priority, is_global, uis)
        return {"css": css.filename}

    @tool("Change the content or settings of a CSS file, or read it again", required=["css"], css=STR, **CSS_ARGS,
          reload={"type": "boolean", "description": "Take the content from the file after it was changed on disk. What you "
                                                    "changed in this one and did not save is lost, the others stay"})
    def css_set(self, css, content=None, priority=None, is_global=None, uis=None, reload=False):
        provider = self._css(css)
        for name in uis or []:
            self._ui(name)
        if reload:
            if content is not None:
                raise ToolError("Use content or reload, not both")
            full = self._project_path(css)
            try:
                with open(full, encoding="utf-8") as fd:
                    content = fd.read()
            except (OSError, UnicodeDecodeError) as e:
                raise ToolError(f"Could not read {css} again: {e}")
            self._forget_file(full)
        with self._step("Change CSS"):
            self._css_apply(provider, content, priority, is_global, uis)
        return {"css": css}

    @tool("Get a CSS file", required=["css"], css=STR)
    def css_info(self, css):
        provider = self._css(css)
        return {
            "css": css,
            "content": provider.css,
            "priority": provider.priority,
            "is_global": bool(provider.is_global),
            "uis": [ui.filename for ui in self.project.get_ui_list() if ui.ui_id in provider.provider_for],
        }

    @tool("Remove a CSS file from the project, the file stays on disk", required=["css"], css=STR)
    def css_remove(self, css):
        provider = self._css(css)
        with self._step("Remove CSS"):
            self.project.remove_css(provider)
        return {"removed": css}

    # Icons

    @tool("Use the icons in a folder of the project by their names, such as app-heading-symbolic for "
          "icons/app-heading-symbolic.svg. These are the icon folders in the project settings. The application needs the same "
          "ones in its icon theme, starter_code shows how",
          required=["folder"], folder={"type": "string", "description": "From the folder of the project, such as icons"})
    def icons_add(self, folder):
        project = self._project()
        full = self._project_path(folder)
        if not os.path.isdir(full):
            raise ToolError(f"There is no folder {folder} beside the project")
        relpath = os.path.relpath(full, os.path.realpath(project.dirname))
        if relpath in project.get_icon_folders():
            raise ToolError(f"{folder} is already one of the icon folders")
        names = sorted(set(filter(None, (get_icon_name(os.path.basename(path)) for path in find_icon_files(full)))))
        if not names:
            raise ToolError(f"There are no icons in {folder}. They have to be SVG or PNG files right in it, or in a folder "
                            "with the name hicolor in it")
        project.icontheme_search_paths.append(relpath)
        return {"icon_folder": relpath, "icons": names[:MAX_ICONS],
                **({"more": f"{len(names) - MAX_ICONS} others"} if len(names) > MAX_ICONS else {})}

    @tool("Do not look for icons in a folder anymore, its files stay on disk", required=["folder"], folder=STR)
    def icons_remove(self, folder):
        folders = self._project().get_icon_folders()
        if folder not in folders:
            raise ToolError(f"{folder} is not one of the icon folders: {', '.join(folders) or 'there are none'}")
        self.project.icontheme_search_paths.remove(folders.index(folder))
        return {"removed": folder}

    # GResource

    def _gresource_rows(self, parent_id=None):
        """Children of a resource node as (id, name) in order"""
        column, where = ("gresources_filename", "parent_id IS NULL") if parent_id is None else (
            "coalesce(gresource_prefix, file_filename)", "parent_id=?")
        query = f"SELECT gresource_id, {column} FROM gresource WHERE {where} ORDER BY position;"
        return self.project.db.execute(query, () if parent_id is None else (parent_id,)).fetchall()

    def _gresource_find(self, name, parent_id=None):
        for gresource_id, value in self._gresource_rows(parent_id):
            if value == name:
                return gresource_id
        return None

    def _gresource_tree(self):
        return [
            {
                "resource": filename,
                "prefixes": [
                    {"prefix": prefix, "files": [name for _id, name in self._gresource_rows(prefix_id)]}
                    for prefix_id, prefix in self._gresource_rows(bundle_id)
                ],
            }
            for bundle_id, filename in self._gresource_rows()
        ]

    @tool("Add a file to a GResource bundle, creating the bundle and prefix as needed",
          required=["resource", "file"], resource={"type": "string", "description": "*.gresource.xml file"},
          prefix={"type": "string", "description": "like /org/example/app"},
          file={"type": "string", "description": "path relative to the bundle file"},
          alias=STR, compressed=BOOL, preprocess=STR)
    def resource_add(self, resource, file, prefix="/", alias=None, compressed=None, preprocess=None):
        project = self._project()
        full = self._project_path(resource)
        if not full.endswith(".gresource.xml"):
            raise ToolError("Resource bundle name must end in .gresource.xml")
        relpath = os.path.relpath(full, os.path.dirname(project.filename))
        self._path(os.path.join(os.path.dirname(full), file))

        bundle_id = self._gresource_find(relpath)
        if bundle_id is None and os.path.exists(full):
            raise ToolError(f"{resource} already exists and is not part of the project")
        prefix_id = None if bundle_id is None else self._gresource_find(prefix, bundle_id)
        if prefix_id is not None and self._gresource_find(file, prefix_id) is not None:
            raise ToolError(f"{file} is already in {prefix}")

        def add(resource_type, **kwargs):
            node = project.add_gresource(resource_type, **kwargs)
            if node is None:
                raise ToolError(f"Could not add the {resource_type}")
            return node.gresource_id

        with self._step("Add resource"):
            if bundle_id is None:
                bundle_id = add("gresources", gresources_filename=relpath)
            if prefix_id is None:
                prefix_id = add("gresource", parent_id=bundle_id, gresource_prefix=prefix)
            add("file", parent_id=prefix_id, file_filename=file, file_alias=alias,
                file_compressed=compressed, file_preprocess=preprocess)
        retval = {"resource": relpath, "prefix": prefix, "file": file}
        if not os.path.isfile(os.path.join(os.path.dirname(full), file)):
            retval["warning"] = f"{file} does not exist yet, the application can not be built without it"
        return retval

    @tool("Remove a file, a prefix or a whole bundle from the GResource list, files stay on disk",
          required=["resource"], resource=STR, prefix=STR, file=STR)
    def resource_remove(self, resource, prefix=None, file=None):
        project = self._project()
        node_id = self._gresource_find(resource)
        if node_id is None:
            raise ToolError(f"No resource bundle {resource!r}, see project_tree")
        if file is not None and prefix is None:
            prefix = "/"
        for name in (prefix, file):
            if name is not None:
                node_id = self._gresource_find(name, node_id)
                if node_id is None:
                    raise ToolError(f"{name!r} is not in {resource}")
        with self._step("Remove resource"):
            project.remove_gresource(project.get_gresource_by_id(node_id))
        return {"removed": file or prefix or resource}

    # Discovery

    @tool("List the element types that can be created. Of libraries the project does not use yet only what fits query, "
          "object_add switches them on", query={"type": "string", "description": "Name filter"},
          parent_type={"type": "string", "description": "Only types that can go inside this type"})
    def type_list(self, query="", parent_type=None):
        project = self._project()
        if parent_type:
            self._type(parent_type)
        retval = []
        for type_id, info in project.type_info.items():
            # What is in a menu is not a widget, and only (menu) has it in its name
            if info.is_menu_builtin:
                if query.lower() not in type_id.lower() and not "menu".startswith(query.lower()):
                    continue
            elif not info.instantiable or info.is_builtin or query.lower() not in type_id.lower():
                continue
            library = project.library_info.get(info.library_id, None)
            if library and library.third_party and not library.enabled:
                continue
            if parent_type and not project._check_can_add(type_id, parent_type):
                continue
            retval.append(type_id)

        others = {}
        for library_id, library in project.library_info.items():
            if not query or library.enabled:
                continue
            names = sorted(
                type_id for type_id, info in library.type_info.items() if query.lower() in type_id.lower()
                and info.instantiable and not info.is_builtin
            )
            if names:
                others[library_id] = names
        return {"types": sorted(retval), **({"in_other_libraries": others} if others else {})}

    @tool("Describe the properties, signals and custom data of a type. Of the inherited properties you get only the names, "
          "use query to know more about them", required=["type"], type=STR,
          query={"type": "string", "description": "Only members whose name contains this, also inherited ones"})
    def type_info(self, type, query=""):
        info = self._type(type)
        properties, inherited = {}, {}
        # The ones of the type itself first, then up to GObject
        order = {type_id: i for i, type_id in enumerate([type, *info.hierarchy])}

        def get_order(item):
            return order.get(item[1].owner_id, len(order)), item[0]

        accessible = self._accessible_members(info)
        members = {**self._type_members(info, "properties"), **(accessible if query else {})}
        for key, prop in sorted(members.items(), key=get_order):
            if query not in key or prop.disabled:
                continue
            if not query and prop.owner_id != type:
                inherited.setdefault(prop.owner_id, []).append(key)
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
        signals = [key for key, _signal in sorted(self._type_members(info, "signals").items(), key=get_order) if query in key]
        data = {key: self._describe_spec(spec) for key, spec in self._data_specs(info).items() if query in key}
        places = sorted(self._type_members(info, "child_types"))
        return {
            "type": type,
            "parents": list(info.hierarchy),
            **({"child_types": places} if places else {}),
            "properties": properties,
            **({"inherited_properties": inherited} if inherited else {}),
            **({"for_screen_readers": sorted(accessible)} if accessible and not query else {}),
            **({"note": TYPE_NOTES[type]} if type in TYPE_NOTES else {}),
            "signals": signals,
            "data": data,
        }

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
