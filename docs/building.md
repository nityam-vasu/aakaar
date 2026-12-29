# Building Aakaar

Most people only need the Flatpak, see [Install and update](install.md). This page is for changing Aakaar, and for
knowing how it works inside.

| You want to | Use |
|---|---|
| Change the code and see it right away | [Run from the sources](#run-from-the-sources) |
| Build the app the way others get it | [Flatpak](#flatpak) |
| Install it without Flatpak | [Meson](#manual-installation) |
| Know how it works | [How it works](#how-it-works) and [Where is what](#where-is-what) |

Every way starts with the sources:

```bash
git clone https://github.com/nityam-vasu/aakaar.git
cd aakaar
```

## Run from the sources

```bash
./run-dev.py
```

The first start compiles what is written in C into the folder `.local`. After a change in Python, start it again.

It needs these versions or newer. If your distribution has older ones, use the Flatpak:

| Package | Version |
|---|---|
| GTK 4 | 4.24 |
| Libadwaita | 1.10 |
| GtkSourceView | 5.21 |
| [Casilda](https://gitlab.gnome.org/jpu/casilda) | 1.6 |
| PyGObject | 3.58 |
| libxml2 | 2.15 |

Also Python 3 with `lxml`, [Meson](https://mesonbuild.com), Ninja, a C compiler, `pkg-config` and the tools of GObject
introspection. GTK 3, libhandy, Libadapta and WebKitGTK are optional. `Dockerfile.test` has the names of the packages in
Debian.

## Tests

They run in a container with a screen of its own, the same way as on GitHub:

```bash
docker build -f Dockerfile.test -t aakaar-test .
docker run --rm --user "$(id -u):$(id -g)" -v /etc/passwd:/etc/passwd:ro -v "$PWD:/src" aakaar-test sh -c 'HOME=/tmp GSK_RENDERER=cairo dbus-run-session -- xvfb-run -a python3 -m pytest tests/test_links.py -q -p no:cacheprovider'
```

Write `tests` instead of `tests/test_links.py` for all of them.

## Flatpak

This needs `make`, `flatpak` and `flatpak-builder`. It gets everything else, builds the app and installs it:

```bash
make install
flatpak run --user io.github.nityam_vasu.Aakaar//master
```

Only what is committed in Git is in the build. [Builds and releases](releasing.md) tells how the published ones are made.

## Manual installation

```bash
meson setup --prefix=~/.local _build .
ninja -C _build install
```

Python has to find it there. On Debian and Ubuntu:

```bash
export PYTHONPATH=~/.local/lib/python3/dist-packages
~/.local/bin/aakaar
```

`No module named 'aakaar'` means that this path is another one on your system.

## How it works

### The data model

An open project is a database in memory (SQLite), and everything in the window works on it. An agent has the same kind of
database in a program of its own, the two meet in the files of the project.

![Three parts: what GTK has, your project, and the history for undo and redo](images/data-model.svg)

- **What GTK has** comes from the catalogs, files which describe the elements of a library. That is how Aakaar knows which
  properties a button has.
- **Your project** has only what you set. Everything else stays the default of GTK, so the `.ui` files stay small.
- **Undo** needs no code for each action: triggers of the database write down every change by themselves.

Saving writes the screens as `.ui` files, which every GTK app can load. The `.aakaar` file lists them, and has what `.ui`
files have no place for, such as links and notes.

### The canvas

GTK itself draws your windows, so they look the way they will in your app. This happens in a second program, Merengue.
That is how one application can show GTK 3 and GTK 4, and a design which makes GTK stop does not take your work with it.

![Aakaar and Merengue talk with JSON messages, the picture comes back over Wayland](images/canvas.svg)

### What happens when you change a text

1. The editor writes the new value to `object_property`.
2. A trigger adds a row to `history`, now you can undo it.
3. The canvas sends `object_property_changed` to Merengue, and GTK shows it.

## Where is what

| Place | What is in it |
|---|---|
| `aakaar/db/` | The tables of the data model |
| `aakaar/aakaar_db.py`, `aakaar_project.py` | The database and the project: open, change, save |
| `aakaar/app/` | The windows and dialogs of the app |
| `aakaar/aakaar_view.py` | The canvas, on the side of Aakaar |
| `aakaar/merengue/` | The program which draws your windows |
| `aakaar/aakaar_mcp_tools.py` | What agents can do, see [MCP server](mcp-server.md) |
| `catalogs/` | The elements of each library |
| `templates/` | The templates of the start page |
| `docs/`, `website/` | The guides and the website |

## Add a library

`aakaar-catalog-gen` makes a catalog from the GIR file of a library. It creates the elements to look at them, so it has to
run on a desktop. From the folder `catalogs`:

```bash
aakaar-catalog-gen --gtk-version 4 --dependencies gtk-4.0 --gir /usr/share/gir-1.0/Casilda-1.0.gir --external-catalogs glib/*-2.0.xml gdkpixbuf/gdkpixbuf-2.0.xml pango/pango-1.0.xml gtk/gdk-4.0.xml gtk/gsk-4.0.xml gtk/gtk-4.0.xml --output casilda-1.0.xml
```

If it stops at an element which can not be created alone, leave that one out with `--skip-types`. `catalogs/Makefile` has
the commands for the libraries which are there already.
