# MCP Server — Agent-Driven UI Building

Feasibility study and design for an MCP (Model Context Protocol) server in Aakaar so AI
agents can connect and build UIs directly from user specifications.

Status: **server implemented 2026-12-23** (A8-01…A8-10). The configuration screen
(A8-12/A8-13) and live in-app mode (A8-11) are not built. To use it, see §11; §5 is the
original design, §12 lists what the implementation does differently.

## 1. Goal

An AI agent (Claude, or any MCP-capable host) connects to Aakaar and incrementally builds
a GTK UI from a natural-language spec: create the project, add widgets, set properties,
wire signals — getting structured feedback at each step — and end with valid `.ui` files
the Aakaar GUI (or any GtkBuilder app) can open.

## 2. Verdict

**Feasible, small scope.** The hard part already exists: `CmbProject`/`CmbDB` are a
complete CRUD API over the project model with undo history, name validation and `.ui`
export. The MCP server is a thin façade over that API. One refactor is required
(package init is GUI-coupled), plus a validation layer the model intentionally lacks.

## 3. Why the architecture fits

- **The model layer is already headless-shaped.** `cmb_db.py` needs only
  `GLib/Gio/GObject` + `lxml`; the SQL history triggers (`db/cmb_history.sql`,
  `cmb_db.py` history trigger generation) give transactional undo/redo for free.
- **Full object/property/signal API.** `add_object(ui_id, type_id, name, parent_id,
  position)` (`cmb_project.py:1354`), `remove_object`, `CmbObject.parent_id` setter,
  `reorder_child(child, position)` (`cmb_object.py:501`),
  `add_signal(owner_id, signal_id, handler, detail, user_data, swap, after)`
  (`cmb_object.py:394`), property edits via `CmbProperty.value` setters.
- **Export path exists.** `CmbProject.save()` writes `.ui` (GtkBuilder XML), `.css` and
  `app.gresource.xml`; the project itself persists as `.cmb` XML.
- **Import path with structured errors.** `import_file` accepts `.ui` and `.blp`
  (Blueprint) and reports unknown types/properties/signals with line numbers — ideal
  agent error feedback. `cmb_blueprint.py` adds compile/decompile (optional
  `blueprintcompiler` dependency).
- **Type discovery data exists.** Type catalogs (`catalogs/`, loaded by `cmb_db.py`,
  generated from typelibs by `tools/cmb_catalog_gen`) expose per-type properties,
  signals, child rules (`_check_can_add`, `cmb_project.py:1330`) and version info.
- **Live GUI sync is nearly free.** The model emits GObject signals (`do_object_added`,
  `do_object_property_changed`, …) that the app views already bind to — the same
  server can run headless *or* inside the running app, with a human watching the agent
  build live.

## 4. Required groundwork (the one real obstacle)

`cambalache/__init__.py:50-60` runs GUI bootstrap at import time: loads
`cambalache.gresource`, installs CSS, calls `Gdk.Display.get_default()`, sets the icon
theme — then exports both model classes and every editor widget. So
`from cambalache import CmbProject` currently needs a display and an installed runtime.

The model modules themselves only import `_, getLogger, config, utils, ngettext` from the
package root. Fix: move display/CSS/gresource/editor-widget bootstrap into `app/` and
keep the package root as config + logging + model exports. This also makes the existing
pytest suite display-free.

Residual headless risk: `cmb_type_info.py` imports `Gtk` and `cmb_project.py:138` uses
`Gtk.StringList()`. These should work without a display (no `Gdk` use); if GTK init turns
out to require one, fall back to running the server under GTK's Broadway backend
(`broadwayd`) — still no real display.

## 5. Tool surface (MCP tools → model API)

| MCP tool | Model API |
|---|---|
| `project_create` / `project_open` / `project_save` | `CmbProject(filename=…)`, `save()` |
| `ui_add` / `ui_remove` | `add_ui(filename, requirements)`, `remove_ui` |
| `object_add` | `add_object(ui_id, type_id, name, parent_id, position)` |
| `object_remove` / `object_reparent` / `object_reorder` | `remove_object`, `parent_id` setter, `reorder_child` |
| `property_set` / `property_unset` | `CmbProperty.value` setter |
| `layout_property_set` | `CmbLayoutProperty` (child properties) |
| `signal_add` / `signal_remove` | `CmbObject.add_signal(...)` |
| `data_set` | `CmbObjectData` (templates, custom data) |
| `type_list` / `type_info` / `child_types` | `CmbTypeInfo`, `CmbPropertyInfo`, `CmbSignalInfo`, `_check_can_add` |
| `import_ui` (`.ui` / `.blp`) | `import_file` + structured error list |
| `export_ui` | `save()` (`.ui` XML files) |
| `undo` / `redo` / `history_group_begin` / `history_group_end` | `undo()`, `redo()`, `history_push()` / `history_pop()` |
| `blueprint_compile` / `blueprint_decompile` | `cmb_blueprint.py` |

MCP resources: project tree (objects, properties, signals), target catalog
(GTK3/GTK4 + libadwaita), per-type property/signal documentation.

## 6. Gaps the server must fill

1. **Value validation.** `CmbProperty._set_value` (`cmb_property.py:125`) writes strings
   to the DB unchecked; invalid values surface only at `.ui` load. The server must
   validate against `CmbPropertyInfo` (type, enum/flags, version) and return errors.
2. **Session semantics.** One `CmbProject` per connection; one undo history group per
   agent request so a failed multi-tool step can be reverted atomically.
3. **Connection guide.** Host config (Claude Code / Claude Desktop stdio entry) and a
   tool reference for agent prompts.

## 7. MCP configuration screen (in-app)

A **separate, dedicated configuration screen/page** for the agent connection — its own
dialog/page, not a tab in existing preferences — built as **GTK4 + libadwaita** like the
rest of the app shell (same direction as A2-07 native styling). GTK3 support stays where
it belongs: as a *project target* (`target_tk`), never as app UI.

The screen owns what a user needs to run agent-driven building:

- **Enable/disable** the MCP server (per project or workspace)
- **Connect an agent** — connection info (stdio command / socket address) with one-click
  copy of a ready-to-paste MCP host config snippet (Claude Code / Claude Desktop)
- **Scope** — which projects/files agents may edit (project files only; see non-goals
  below for the trust boundary)
- **Status** — server running/stopped, connected clients, last activity

Implementation lands in `app/` beside the existing preference surfaces and binds to the
server lifecycle (tracker A8-12/A8-13). It is a screen in the Aakaar GUI, not an MCP tool.

## 8. Non-goals (v1)

- **Runtime preview / rendering** — that is Merengue + Casilda. Not needed to *build*
  UIs; opening the result in Aakaar covers it. Optional later: `validate_ui` loading
  the XML with `Gtk.Builder` in a Broadway subprocess.
- **Arbitrary code execution or general file write.** Trust boundary: the server only
  manipulates the project model and the project's own `.ui`/`.css`/`.blp`/`.cmb` files.
- **Remote multi-user server.** stdio per connection; streamable-HTTP is a later option.
- **Shipping target is Flatpak (D-16).** The server must run in that world too: a stdio
  server is spawned by the agent host, so either the entry point is invokable outside the
  sandbox against a host-accessible project dir, or the server runs inside and is reached
  over a socket — decide in A8-09/A8-12 before the config screen ships.

## 9. Phased plan & acceptance

Phase mapping matches `Aakaar/Task-Tracker.md` (Phase 8).

| Phase | Tasks | Acceptance |
|---|---|---|
| P8a Groundwork | A8-01, A8-02 | `import cambalache` + project CRUD run with no display; existing tests green |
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
| Unvalidated property values poison the project | Server-side `CmbPropertyInfo` validation (A8-06) + optional `validate_ui` |
| Catalogs must be installed (build-time generated) | Server runs against the `tools/cmb_init_dev.py` dev bootstrap or a normal install |
| Single-threaded GObject model | One process per session; asyncio host keeps the server event loop free |
| MCP SDK dependency | Official Python SDK (`mcp`, stdio transport), pinned; server-only dependency |

## 11. Connecting an agent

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
      "args": ["/path/to/aakaar/tools/cmb_mcp_server.py", "--root", "/home/you/projects"]
    }
  }
}
```

Claude Code: `claude mcp add aakaar -- flatpak run --command=aakaar-mcp io.github.nityam_vasu.Aakaar --root ~/projects`

### Tools

| Group | Tools |
|---|---|
| Project | `project_create`, `project_open`, `project_save`, `project_tree` |
| UI files | `ui_add`, `ui_remove`, `import_ui` (`.ui`/`.blp`), `export_ui` (XML or Blueprint) |
| Elements | `object_add`, `object_remove`, `object_reparent`, `object_reorder`, `object_rename`, `object_info` |
| Settings | `property_set`, `property_unset`, `layout_property_set`, `signal_add`, `signal_remove` |
| Discovery | `type_list`, `type_info` |
| History | `undo`, `redo` |

Typical order: `project_create` → `ui_add` → `object_add` … → `signal_add` → `project_save`.
Changes are only written to disk by `project_save`.

## 12. Implementation notes

- **Code:** `cambalache/cmb_mcp_tools.py` (tools), `cambalache/cmb_mcp_server.py` (protocol),
  `cambalache/aakaar-mcp.in` (installed launcher), `tests/test_cmb_mcp.py`.
- **No MCP SDK dependency** (changes §10): only tool calls are needed, so the protocol is
  implemented directly to keep the Flatpak free of the SDK's dependency chain. Checked
  against the official Python SDK client.
- **No MCP resources** yet; discovery is done with tools.
- **One call is one undo step.** A call that fails leaves the project unchanged.
  There are no explicit history group tools.
- **Not covered:** custom object data (`data_set`), CSS and GResource editing, templates.
- **Blueprint** is GTK 4 only, so GTK 3 projects use `.ui` files. It needs `blueprintcompiler`,
  which is available in the Flatpak.
- Do not edit a project in the GUI and through the server at the same time: the server
  does not reload changes made on disk.
