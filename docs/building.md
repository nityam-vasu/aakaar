# Building Aakaar

Most people only need the Flatpak, see the [README](../README.md#install). This page has the rest.

The shortest way from the sources to an installed Flatpak needs `make`, `flatpak` and `flatpak-builder`:

```bash
git clone https://github.com/nityam-vasu/aakaar.git
cd aakaar
make install
flatpak run io.github.nityam_vasu.Aakaar
```

## Running from Sources

To run it without installing, use the `run-dev.py` script.
It will automatically compile Aakaar under the `.local` directory and set up all environment 
variables needed to run the app from the source directory.
(Follow the manual installation to ensure you have everything needed)

```bash
./run-dev.py
```

> This is meant for **Aakaar development only**.

## Dependencies

- **Python 3** - Aakaar is written in Python
- **[Meson](http://mesonbuild.com)** build system
- **[GTK](http://www.gtk.org)** 3 and 4
- **python-gi** - Python GTK bindings
- **python3-lxml** - Python libxml2 bindings
- **[Casilda](https://gitlab.gnome.org/jpu/casilda)** - Workspace custom compositor

## Flatpak

How bundles are built, tested and published is described in [releasing.md](releasing.md).

### Build Dependencies

Use the following commands to install build dependencies:

```bash
flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
flatpak install --user flathub org.gnome.Sdk//51 org.gnome.Platform//51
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

## MS Windows

Instructions to run in **MS Windows** are [here](../README.win.md)

> **Note:** There is no official support for Windows yet, these instructions should be taken with a grain of salt as they might not work on all Windows versions or be obsolete.

## MacOS

Instructions to run in **MacOS** are [here](../README.mac.md)

> **Note:** There is no official support for MacOS yet, these instructions should be taken with a grain of salt as they might not work on all MacOS versions or be obsolete.

## How it works

The project lives in a data model, everything else follows it.

![Data model diagram](../aakaar/app/images/datamodel.svg)

The canvas is drawn by GTK itself in a separate process, called Merengue, inside a small Wayland compositor. This is
how one application can show GTK 3 and GTK 4.

![Merengue diagram](../aakaar/app/images/merengue.svg)

## aakaar-catalog-gen

This tool is used to generate **Aakaar catalogs** from GIR files.

A catalog is a XML file with all the necessary data for Aakaar to produce UI files with widgets from a particular library,
this includes the different GTypes, with their properties, signals and everything else except the actual
object implementations.
