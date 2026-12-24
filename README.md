![Aakaar](aakaar/app/images/banner.svg)

**Aakaar** is a sophisticated RAD tool for GTK 4 and GTK 3, featuring a clean MVC design
and a data model-first philosophy. This architectural approach translates to comprehensive
feature coverage with minimal developer intervention for basic support.

![Designing a notes application](data/screenshots/main.png)

- **Start** from a template, a `.ui` file or the Notes demo. "New to GTK?" in the menu explains the basics.
- **Add elements** by name with one click, and edit the most used properties first. Everything GTK has is one step further.
- **Link** a button to a window or page it opens, and try it in the preview.
- **Edit the code** next to the design, both always say the same.
- **Projects** are `.aakaar` files. `.cmb` projects of Cambalache open too, and can stay `.cmb` to be used in both.
- **Agents** can build screens through the [MCP server](docs/mcp-server.md).

Start it with `CMB_UI_SHELL=classic` to use the previous window layout.


## Data Model
![Data Model Diagram](aakaar/app/images/datamodel.svg)

To support multiple GTK versions, it renders the workspace out-of-process using a 
custom Wayland compositor widget based on **wlroots**.

## Merengue
![Merengue Diagram](aakaar/app/images/merengue.svg)

---

## License

**Aakaar** is distributed under the [GNU Lesser General Public License](https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html),
version 2.1 (LGPL) as described in the `COPYING` file.

**Tools** are distributed under the [GNU General Public License](https://www.gnu.org/licenses/gpl-2.0.en.html),
version 2 (GPL) as described in the `COPYING.GPL` file.

---

## Source Code

Source code lives on **GitHub** [here](https://github.com/nityam-vasu/aakaar)

```bash
git clone https://github.com/nityam-vasu/aakaar.git
```

---

## Dependencies

- **Python 3** - Aakaar is written in Python
- **[Meson](http://mesonbuild.com)** build system
- **[GTK](http://www.gtk.org)** 3 and 4
- **python-gi** - Python GTK bindings
- **python3-lxml** - Python libxml2 bindings
- **[Casilda](https://gitlab.gnome.org/jpu/casilda)** - Workspace custom compositor

---

## Install

Aakaar is distributed from its own Flatpak remote, not from Flathub. Until the first release is
published there, build the Flatpak as described below.

---

## Flatpak

How bundles are built, tested and published is described in [docs/releasing.md](./docs/releasing.md).

### Build Dependencies

Use the following commands to install build dependencies:

```bash
flatpak remote-add --user --if-not-exists gnome-nightly https://nightly.gnome.org/gnome-nightly.flatpakrepo
flatpak install --user org.gnome.Sdk//master
flatpak install --user org.gnome.Platform//master
```

### Building Your Bundle

Build your bundle with the following commands:

```bash
flatpak-builder --force-clean --repo=repo build io.github.nityam_vasu.Aakaar.json
flatpak build-bundle repo aakaar.flatpak io.github.nityam_vasu.Aakaar
flatpak install --user aakaar.flatpak
```

Or if you have `make` installed in your host:

```bash
make install
```

This will create the Flatpak repository, then the bundle and install it.

### Running

```bash
flatpak run --user io.github.nityam_vasu.Aakaar//master
```

---

## Manual Installation

This is a regular **Meson** package and can be installed the usual way.

```bash
# Configure project in _build directory
meson setup --wipe --prefix=~/.local _build . && ninja -C _build install

# Build and install in ~/.local
ninja -C _build install
```

To run it from `.local/` you might need to setup a few environment variables
depending on your distribution:

```bash
export PYTHONPATH=~/.local/lib/python3/dist-packages/
export LD_LIBRARY_PATH=~/.local/lib/x86_64-linux-gnu/
export GI_TYPELIB_PATH=~/.local/lib/x86_64-linux-gnu/girepository-1.0/
aakaar
```

---

## Docker

While Docker is not meant for UI applications, it is possible to build an image with **Aakaar** and run it.

### Build the Image

```bash
docker build -t aakaar .
```

### Running on Linux

**On Wayland:**
```bash
docker run \
    -e XDG_RUNTIME_DIR=/tmp \
    -e WAYLAND_DISPLAY=$WAYLAND_DISPLAY \
    -v $XDG_RUNTIME_DIR/$WAYLAND_DISPLAY:/tmp/$WAYLAND_DISPLAY  \
    --user=$(id -u):$(id -g) \
    aakaar
```

**On X Server:**
```bash
xhost +local:
docker run -v /tmp/.X11-unix:/tmp/.X11-unix aakaar
```

> **Note:** There is no official support for Docker, please use Flatpak if possible.

---

## MS Windows

Instructions to run in **MS Windows** are [here](README.win.md)

> **Note:** There is no official support for Windows yet, these instructions should be taken with a grain of salt as they might not work on all Windows versions or be obsolete.

---

## MacOS

Instructions to run in **MacOS** are [here](README.mac.md)

> **Note:** There is no official support for MacOS yet, these instructions should be taken with a grain of salt as they might not work on all MacOS versions or be obsolete.

---

## Running from Sources

To run it without installing, use the `run-dev.py` script.
It will automatically compile Aakaar under the `.local` directory and set up all environment 
variables needed to run the app from the source directory.
(Follow manual installation to ensure you have everything needed)

```bash
./run-dev.py
```

> This is meant for **Aakaar development only**.

---

## Contributing

If you are interested in contributing, you can open an
[issue](https://github.com/nityam-vasu/aakaar/issues) or a
[pull request](https://github.com/nityam-vasu/aakaar/pulls)

---

## Credits

Built on [Cambalache](https://gitlab.gnome.org/jpu/cambalache) by Juan Pablo Ugarte (LGPL 2.1).

See [NOTICE](./NOTICE) for licenses and [docs/privacy.md](./docs/privacy.md) for what the app stores and sends.

---

## cmb-catalog-gen

This tool is used to generate **Aakaar catalogs** from GIR files.

A catalog is a XML file with all the necessary data for Aakaar to produce UI files with widgets from a particular library,
this includes the different GTypes, with their properties, signals and everything else except the actual
object implementations.
