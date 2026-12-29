# MCP Server — Agent-Driven UI Building

Feasibility study and design for an MCP (Model Context Protocol) server in Aakaar so AI
agents can connect and build UIs directly from user specifications.

Status: **server implemented 2026-12-23** (A8-01…A8-10, A8-12, A8-13).
The app notices when an agent saves the open project and shows what changed, to keep or reject it (A8-14).
To use the server see §11; §5 is the
original design, §12 lists what the implementation does differently.

## 1. Goal

An AI agent (any MCP-capable host) connects to Aakaar and incrementally builds
a GTK UI from a natural-language spec: create the project, add widgets, set properties,
wire signals — getting structured feedback at each step — and end with valid `.ui` files
the Aakaar GUI (or any GtkBuilder app) can open.

## 2. Verdict

**Feasible, small scope.** The hard part already exists: `AakaarProject`/`AakaarDB` are a
complete CRUD API over the project model with undo history, name validation and `.ui`
export. The MCP server is a thin façade over that API. One refactor is required
(package init is GUI-coupled), plus a validation layer the model intentionally lacks.

## 3. Why the architecture fits

- **The model layer is already headless-shaped.** `aakaar_db.py` needs only
  `GLib/Gio/GObject` + `lxml`; the SQL history triggers (`db/aakaar_history.sql`,
  `aakaar_db.py` history trigger generation) give transactional undo/redo for free.
- **Full object/property/signal API.** `add_object(ui_id, type_id, name, parent_id,
  position)` (`aakaar_project.py:1354`), `remove_object`, `AakaarObject.parent_id` setter,
  `reorder_child(child, position)` (`aakaar_object.py:501`),
  `add_signal(owner_id, signal_id, handler, detail, user_data, swap, after)`
  (`aakaar_object.py:394`), property edits via `AakaarProperty.value` setters.
- **Export path exists.** `AakaarProject.save()` writes `.ui` (GtkBuilder XML), `.css` and
  `app.gresource.xml`; the project itself persists as `.aakaar` XML (or `.cmb`, which Cambalache can open).
- **Import path with structured errors.** `import_file` accepts `.ui` and `.blp`
  (Blueprint) and reports unknown types/properties/signals with line numbers — ideal
  agent error feedback. `aakaar_blueprint.py` adds compile/decompile (optional
  `blueprintcompiler` dependency).
- **Type discovery data exists.** Type catalogs (`catalogs/`, loaded by `aakaar_db.py`,
  generated from typelibs by `tools/aakaar_catalog_gen`) expose per-type properties,
  signals, child rules (`_check_can_add`, `aakaar_project.py:1330`) and version info.
- **Live GUI sync is nearly free.** The model emits GObject signals (`do_object_added`,
  `do_object_property_changed`, …) that the app views already bind to — the same
  server can run headless *or* inside the running app, with a human watching the agent
  build live.

## 4. Required groundwork (the one real obstacle)

`aakaar/__init__.py:50-60` runs GUI bootstrap at import time: loads
`aakaar.gresource`, installs CSS, calls `Gdk.Display.get_default()`, sets the icon
theme — then exports both model classes and every editor widget. So
`from aakaar import AakaarProject` currently needs a display and an installed runtime.

The model modules themselves only import `_, getLogger, config, utils, ngettext` from the
package root. Fix: move display/CSS/gresource/editor-widget bootstrap into `app/` and
keep the package root as config + logging + model exports. This also makes the existing
pytest suite display-free.

Residual headless risk: `aakaar_type_info.py` imports `Gtk` and `aakaar_project.py:138` uses
`Gtk.StringList()`. These should work without a display (no `Gdk` use); if GTK init turns
out to require one, fall back to running the server under GTK's Broadway backend
(`broadwayd`) — still no real display.

## 5. Tool surface (MCP tools → model API)

| MCP tool | Model API |
|---|---|
| `project_create` / `project_open` / `project_save` | `AakaarProject(filename=…)`, `save()` |
| `ui_add` / `ui_remove` | `add_ui(filename, requirements)`, `remove_ui` |
| `object_add` | `add_object(ui_id, type_id, name, parent_id, position)` |
| `object_remove` / `object_reparent` / `object_reorder` | `remove_object`, `parent_id` setter, `reorder_child` |
| `property_set` / `property_unset` | `AakaarProperty.value` setter |
| `layout_property_set` | `AakaarLayoutProperty` (child properties) |
| `signal_add` / `signal_remove` | `AakaarObject.add_signal(...)` |
| `data_set` | `AakaarObjectData` (templates, custom data) |
| `type_list` / `type_info` / `child_types` | `AakaarTypeInfo`, `AakaarPropertyInfo`, `AakaarSignalInfo`, `_check_can_add` |
| `import_ui` (`.ui` / `.blp`) | `import_file` + structured error list |
| `export_ui` | `save()` (`.ui` XML files) |
| `undo` / `redo` / `history_group_begin` / `history_group_end` | `undo()`, `redo()`, `history_push()` / `history_pop()` |
| `blueprint_compile` / `blueprint_decompile` | `aakaar_blueprint.py` |

MCP resources: project tree (objects, properties, signals), target catalog
(GTK3/GTK4 + libadwaita), per-type property/signal documentation.

## 6. Gaps the server must fill

1. **Value validation.** `AakaarProperty._set_value` (`aakaar_property.py:125`) writes strings
   to the DB unchecked; invalid values surface only at `.ui` load. The server must
   validate against `AakaarPropertyInfo` (type, enum/flags, version) and return errors.
2. **Session semantics.** One `AakaarProject` per connection; one undo history group per
   agent request so a failed multi-tool step can be reverted atomically.
3. **Connection guide.** Host config (stdio entry) and a
   tool reference for agent prompts.

## 7. MCP configuration screen (in-app)

A **separate, dedicated configuration screen/page** for the agent connection — its own
dialog/page, not a tab in existing preferences — built as **GTK4 + libadwaita** like the
rest of the app shell (same direction as A2-07 native styling). GTK3 support stays where
it belongs: as a *project target* (`target_tk`), never as app UI.

The screen owns what a user needs to run agent-driven building:

- **Allow agents** — on/off switch for the agent connection (refuses requests when off)
- **Connect an agent** — one-click copy of the ready-to-paste connection info
  (command line / JSON host config), ready without choosing anything first:
  **local-only stdio — no network listener, no socket, no auth tokens (D-17)**
- **Scope** — the folder agents may edit (`--root`; project files only, see non-goals): the one of the open project,
  the last one chosen, or `~/Aakaar`
- **Status** — running servers with their last request/time (the agent app starts and
  stops the server; no start button)

Implementation: `aakaar/app/aakaar_agent_dialog.py`, `aakaar/aakaar_mcp_state.py`,
menu item "Agent Connection" (tracker A8-12/A8-13). It is a screen in the Aakaar GUI,
not an MCP tool.

**No authentication, by design (D-17):** the server runs on the user's own machine and
is spawned by the agent host as the same user over stdio — whoever can spawn it can
already read the user's files. Access control is therefore the "Allow agents" switch
plus the project-folder scope (`--root`), not a credential.

## 8. Non-goals (v1)

- **Runtime preview / rendering** — that is Merengue + Casilda. Not needed to *build*
  UIs; opening the result in Aakaar covers it. Optional later: `validate_ui` loading
  the XML with `Gtk.Builder` in a Broadway subprocess.
- **Arbitrary code execution or general file write.** Trust boundary: the server only
  manipulates the project model and the project's own `.ui`/`.css`/`.blp`/`.aakaar`/`.cmb` files.
- **Remote multi-user server / network access.** stdio per connection, local only;
  no socket/HTTP transport and no authentication (D-17). Shipping target is Flatpak
  (D-16): the agent host spawns the stdio server itself (host- or app-side launcher —
  settled by the `aakaar-mcp` entry point).

## 9. Phased plan & acceptance

Phase mapping matches `Aakaar/Task-Tracker.md` (Phase 8).

| Phase | Tasks | Acceptance |
|---|---|---|
| P8a Groundwork | A8-01, A8-02 | `import aakaar` + project CRUD run with no display; existing tests green |
| P8b MVP server | A8-03…A8-06 | Agent builds "window + label + button, named, styled, signal wired" over MCP and saves valid `.ui` |
| P8c Discovery + import | A8-07, A8-08 | Agent queries types without guessing; `.blp`/`.ui` round-trips with structured errors |
| P8d Docs + tests | A8-09, A8-10 | Connection guide works from a fresh host; headless test suite green |
| P8e Config screen | A8-12, A8-13 | User enables the server, copies the agent connection config and sees status from the dedicated GTK4 screen |
| P8f Optional | A8-11 | In-app live mode decision (D-11) |

MVP proof slice: `project_open → ui_add → object_add ×3 → property_set ×5 →
signal_add → export_ui`, then open the `.ui` in Aakaar.

## 10. Risks

| Risk | Mitigation |
|---|---|
| GTK init needs a display for some model objects | Broadway fallback; prove in A8-02 before building the server |
| Unvalidated property values poison the project | Server-side `AakaarPropertyInfo` validation (A8-06) + optional `validate_ui` |
| Catalogs must be installed (build-time generated) | Server runs against the `tools/aakaar_init_dev.py` dev bootstrap or a normal install |
| Single-threaded GObject model | One process per session; asyncio host keeps the server event loop free |
| MCP SDK dependency | Official Python SDK (`mcp`, stdio transport), pinned; server-only dependency |

## 11. Connecting an agent

The easiest way is **main menu → Connect your agent**: copy the command or the settings from there.

The server speaks MCP over stdio and needs no display. It only reads and writes inside
the folder given with `--root`.

Flatpak (the shipping target):

```jsonc
{
  "mcpServers": {
    "aakaar": {
      "command": "flatpak",
      "args": ["run", "--command=aakaar-mcp", "io.github.nityam_vasu.Aakaar",
               "--root", "/home/you/projects"]
    }
  }
}
```

The folder has to be visible inside the sandbox (the app has `--filesystem=home`).

From the source tree:

```jsonc
{
  "mcpServers": {
    "aakaar": {
      "command": "python3",
      "args": ["/path/to/aakaar/tools/aakaar_mcp_server.py", "--root", "/home/you/projects"]
    }
  }
}
```

Agents in the terminal usually have a command to add a server, which takes the command line of Aakaar at the end, such as
`<agent> mcp add aakaar -- flatpak run --command=aakaar-mcp io.github.nityam_vasu.Aakaar --root ~/projects`

### Tools

| Group | Tools |
|---|---|
| Project | `project_create`, `project_open`, `project_save`, `project_tree` |
| UI files | `ui_add` (empty or from a template), `ui_remove`, `import_ui` (`.ui`/`.blp`, also to read one again), `export_ui` (XML or Blueprint) |
| Elements | `object_add` (also with others in it), `object_duplicate`, `object_remove`, `object_reparent`, `object_reorder`, `object_rename`, `object_info` |
| Settings | `property_set`, `property_unset`, `layout_property_set`, `signal_add`, `signal_remove` |
| Custom data | `data_add`, `data_remove` (style classes, list items, filters), `answers_set` (the buttons of a question) |
| Small screens | `breakpoint_set` (what is different while a window is narrow) |
| Templates | `template_set` |
| CSS | `css_add`, `css_set` (also to read a file again), `css_info`, `css_remove` |
| GResource | `resource_add`, `resource_remove` |
| Icons | `icons_add`, `icons_remove` (a folder of the project with your own icons, `project_tree` lists them) |
| Links | `link_add`, `link_remove` (a button opens a window, goes to a page…), `value_follow` (a label shows what is typed) |
| Looking | `screen_picture` (a PNG of the windows of a screen or of a popover in one, light or dark, in any size), `check_screen` (missing names, weak contrast, small buttons, pictures and icons which are not there) |
| The user | `attached_picture` (the sketch or screenshot of a request), `note_done` (`project_tree` lists the notes), `suggestion_add` (one of several to choose from) |
| Code | `starter_code` (a Python program which shows a screen and does what its links say) |
| Discovery | `type_list`, `type_info` |
| History | `undo`, `redo` |

`object_add` finds the usual place of an element, `child_type` is for another one (`top`, `start`, `end`…, `type_info` of
the parent lists them). A list or model becomes the value of the property which takes it, `property` says which one if
there are several. `children` adds a whole group in one call, all of it or nothing. Properties which are another element,
such as `activatable-widget`, can name one of the same call.

`type_info` has all there is to know about the properties of the type itself. Of the inherited ones it only has the names,
`query` tells more about them. Types of a library the project does not use yet, such as `GtkSourceView`, are found with
`query` in `type_list`, and `object_add` switches the library on. A terminal (`VteTerminal`) and a map (`ShumateSimpleMap`)
are a box with their name in pictures, the file has the real element. `for_screen_readers` lists the names of accessible properties, which `object_add` and
`property_set` take like any other.

`project_tree` has everything of a small project. With more than 150 elements it only lists the files, and what is at the
top of each, `ui` shows all of one. `project_open`, `undo` and `redo` answer the same.

`property_set` takes `changes`, a list with `object`, `property` and `value`, to set many properties in one step. If one
is wrong, nothing changes. Messages about an element in a group say which one it is.

A screen which only scrolls has no size of its own, its picture is as large as what is in it, up to 800 × 600. With
`width` and `height` a window is drawn as if the user made it that large, with its breakpoints.

Typical order: `project_create` → `ui_add` → `object_add` … → `signal_add` → `project_save`.
Changes are only written to disk by `project_save`. It refuses when somebody else changed the files since they were read,
so that nothing gets lost: call `project_open` again, or save with `overwrite` if the user wants that. A file which is
removed from the project and added again counts as read, and so does one after `import_ui` with `reload`, or `css_set` with
`reload` for a CSS file. Both keep the unsaved changes in all the others. What the user saved while watching the agent work
is no reason to refuse, the agent has all of it.

### The connect screen and the agent panel

**Main menu → Connect your agent** has a tab for an agent in a terminal, for one in an editor or application, and for a
service with a key. The line below the title says if something is connected, and once an agent changed something a row
shows what it did. The switch at the bottom applies to running connections too. The gear button has the folder agents can
use (`--root`).

The **Agent** button of an open project shows a panel in place of the properties:

- With a custom API (any address with OpenAI-compatible chat completions or Anthropic-compatible messages, the model has
  to support tool calls), typing what should change does it on the open project. **Show changes** compares it with before,
  **Undo request** takes all of it back. Saving stays with you.
- With only a connected agent, the text is copied with the project and selected element, to paste into the agent. MCP
  gives Aakaar no way to send it by itself.

- **Make 3 to choose from** runs the request three times at once in copies of the project. A connected agent makes them one
  after the other: `suggestion_add` keeps the project as it is in `$XDG_DATA_HOME/aakaar/versions/…/suggestions/`
  (`aakaar/aakaar_suggestions.py`), and opens the one on disk again.
- A picture for a connected agent is in `$XDG_CACHE_HOME/aakaar/attachments/` for 7 days, `attached_picture` returns it.
- Notes are `<note>` elements of the project file (`aakaar/aakaar_notes.py`).

**Agent changes** lists what each `project_save` and each request changed, with a **Take back** button for every line.
`project_save` writes the project before and after to `$XDG_DATA_HOME/aakaar/versions/` (`aakaar/aakaar_versions.py`), the
application adds what was written to the files in another way. `aakaar/aakaar_take_back.py` looks for a change in the
project of today and puts only that back.

Settings and status live in `$XDG_CONFIG_HOME/aakaar/` (`aakaar/aakaar_mcp_state.py`, `aakaar/aakaar_assistant.py`).

## 12. Implementation notes

- **Code:** `aakaar/aakaar_mcp_tools.py` (tools), `aakaar/aakaar_mcp_server.py` (protocol),
  `aakaar/aakaar-mcp.in` (installed launcher), `tests/test_aakaar_mcp.py`.
- **No MCP SDK dependency** (changes §10): only tool calls are needed, so the protocol is
  implemented directly to keep the Flatpak free of the SDK's dependency chain. Checked
  against the official Python SDK client.
- **No MCP resources** yet; discovery is done with tools.
- **One call is one undo step.** A call that fails leaves the project unchanged.
  There are no explicit history group tools.
- **Removing** a CSS or resource entry only removes it from the project, files stay on disk.
- **Blueprint** is GTK 4 only, so GTK 3 projects use `.ui` files. It needs `blueprintcompiler`,
  which is available in the Flatpak.
- The app shows a bar with **Review changes** when the server saves the project that is open in it, and asks
  before discarding or overwriting. The server does not reload changes made in the app, so
  run `project_open` again after saving there.
