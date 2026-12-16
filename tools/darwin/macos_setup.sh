#!/bin/bash
#
# Copyright (C) 2026  The Document Foundation
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as
# published by the Free Software Foundation; version 2 of the License.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program; if not, write to the Free Software
# Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston, MA 02110-1301, USA.
#
# Authors:
#   Juan Pablo Ugarte <juanpablougarte@gmail.com>

set -e

if [ $# != 1 ]; then
	echo "Usage: ./macos_setup.sh build_directory"
	exit 0
fi

BUILD_DIR=$1

DIRNAME=`dirname $0`
BASEDIR=`realpath $DIRNAME`
PATCH=$BASEDIR/patch
PYTHON_VERSION=3.14

# Ensure build directory
mkdir -p $BUILD_DIR

# Make it fullpath
export BUILD_DIR=`realpath $BUILD_DIR`

# Change to work directory
cd $BUILD_DIR

CI_API_V4_URL=https://gitlab.gnome.org/api/v4
VIRTUAL_ENV=$BUILD_DIR/dist
N_CORES=`sysctl -n hw.ncpu`

# Build variables
export MACOSX_DEPLOYMENT_TARGET=26
export CFLAGS="-mmacosx-version-min=$MACOSX_DEPLOYMENT_TARGET -I$VIRTUAL_ENV/include"
export LDFLAGS="-mmacosx-version-min=$MACOSX_DEPLOYMENT_TARGET -L$VIRTUAL_ENV/lib -Wl,-rpath,$VIRTUAL_ENV/lib"
export RUSTFLAGS="-C link-arg=-Wl,-rpath,$VIRTUAL_ENV/lib"
export CXXFLAGS=$CFLAGS

# Runtime variables
export DYLD_LIBRARY_PATH=$VIRTUAL_ENV/lib
export PKG_CONFIG_PATH=$DYLD_LIBRARY_PATH/pkgconfig:$VIRTUAL_ENV/share/pkgconfig
export GI_TYPELIB_PATH=$DYLD_LIBRARY_PATH/girepository-1.0
export XDG_DATA_DIRS=$VIRTUAL_ENV/share
export PATH=$VIRTUAL_ENV/bin:$BUILD_DIR/.local/bin:$PATH
export MERENGUE_FORCE_SOFTWARE=1
export ACTIVATE=$VIRTUAL_ENV/bin/activate

# Ensure clang is installed
if [ ! -d /Library/Developer/CommandLineTools ]; then
	xcode-select --install
	echo "Please install command line tools from the dialog"
	exit
fi

# Show system information
system_profiler SPSoftwareDataType || :

mkdir -p $VIRTUAL_ENV
mkdir -p $BUILD_DIR/.local/bin

# Download CMake and link in $BUILD_DIR/.local/bin
if [ ! -d CMake.app ]; then
	curl -L https://github.com/Kitware/CMake/releases/download/v4.5.1/cmake-4.5.1-macos10.10-universal.tar.gz | tar -xzf - --strip-components=1 -C $BUILD_DIR
	ln -s $BUILD_DIR/CMake.app/Contents/bin/* $BUILD_DIR/.local/bin
fi

# Install python from sources
if [ ! -f $VIRTUAL_ENV/bin/python3 ]; then
	# OpenSSL
	git clone --depth 1 --branch openssl-3.6 https://github.com/openssl/openssl.git
	pushd openssl
	./Configure --prefix=$VIRTUAL_ENV --openssldir=$VIRTUAL_ENV/ssl shared enable-ec_nistp_64_gcc_128 no-ssl3 no-comp no-unit-test no-weak-ssl-ciphers no-docs
	make -j$N_CORES && make install
	popd

	# Curl CA certificates
	curl https://curl.se/ca/cacert-2026-12-03.pem > $VIRTUAL_ENV/ssl/cert.pem

	# XZ aka lzma
	git clone --depth 1 --branch v5.8 https://github.com/tukaani-project/xz
	mkdir xz/build && pushd xz/build
	cmake .. -DCMAKE_INSTALL_PREFIX=$VIRTUAL_ENV
	cmake --build .
	cmake --build . --target install
	popd

	# Python with shared library
	git clone --depth 1 --branch $PYTHON_VERSION https://github.com/python/cpython.git
	pushd cpython
	./configure --prefix=$VIRTUAL_ENV --with-openssl=$VIRTUAL_ENV --disable-test-modules --enable-optimizations --enable-shared
	make -j$N_CORES
	make install
	popd
	
	# Create virtual env
	$VIRTUAL_ENV/bin/python3 -m venv $VIRTUAL_ENV

	# Add environment variables to activate script
	for VAR in BUILD_DIR MACOSX_DEPLOYMENT_TARGET CFLAGS CXXFLAGS RUSTFLAGS LDFLAGS DYLD_LIBRARY_PATH PKG_CONFIG_PATH GI_TYPELIB_PATH XDG_DATA_DIRS PATH MERENGUE_FORCE_SOFTWARE; do
		echo export $VAR=\"${!VAR}\" >> $ACTIVATE
	done
	echo export XDG_RUNTIME_DIR=\"\${TMPDIR}\" >> $ACTIVATE
fi

source $VIRTUAL_ENV/bin/activate

# Install basic dev tools in $BUILD_DIR/.local
if [ ! -f $BUILD_DIR/.local/bin/ninja ]; then
	# Install ninja
	curl -L https://github.com/ninja-build/ninja/releases/download/v1.13.2/ninja-mac.zip | tar -C $BUILD_DIR/.local/bin -xJ
	chmod +x $BUILD_DIR/.local/bin/ninja

	# The introspection feature requires pkg-config and bison
	curl -L $CI_API_V4_URL/projects/30437/packages/generic/pkgconfig/v0.29.2+10/pkg-config-0.29.2+10_$(uname -m).tar.xz | tar -C $BUILD_DIR/.local -xJ
	curl -L $CI_API_V4_URL/projects/30438/packages/generic/bison/v3.8.2+3/bison-3.8.2+3_$(uname -m).tar.xz | tar -C $BUILD_DIR/.local -xJ
fi

# Install rust and cargo-cbuild, needed for librsvg
if [ ! -f $BUILD_DIR/.local/bin/rustc ]; then
	export CARGO_HOME=$BUILD_DIR/.local
	export RUSTUP_HOME=$BUILD_DIR/.local
	curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | bash -s -- -y
	cargo install cargo-c
fi

# Ensure gtk-mac-bundler
if [ ! -f $BUILD_DIR/.local/bin/gtk-mac-bundler ]; then
	git clone --depth 1 https://gitlab.gnome.org/GNOME/gtk-mac-bundler.git
	pushd gtk-mac-bundler
	make install bindir=$BUILD_DIR/.local/bin
	popd
fi

if [ ! -f $VIRTUAL_ENV/bin/gettext ]; then
	export am_cv_func_iconv_works=yes
	curl -L https://ftp.gnu.org/pub/gnu/gettext/gettext-1.0.tar.gz | tar -xJ
	pushd gettext-1.0
	./configure --prefix=$VIRTUAL_ENV \
		--with-included-gettext \
		--with-included-libxml \
		--with-included-libunistring \
		--with-included-libcroco \
		--disable-silent-rules \
		--disable-java \
		--disable-csharp \
		--without-emacs \
		--without-git \
		--without-cvs \
		--without-xz
	make -j$N_CORES
	make install
	popd
fi

# Meson is a python package
if [ ! -f $VIRTUAL_ENV/bin/meson ]; then
	pip3 install meson setuptools dmgbuild
fi

# Break GLib gobject introspection dependency cycle
if ! pkg-config glib-2.0; then
	git clone --depth 1 --branch 2.90.0 https://gitlab.gnome.org/gnome/glib.git
	meson setup --wipe -Dprefix=$VIRTUAL_ENV -Dintrospection=disabled -Dtests=false glib/_build glib
	meson install -C glib/_build
fi

# Now build gobject introspection
if ! pkg-config gobject-introspection-1.0; then
	git clone --depth 1 --branch 1.84.0 --recurse-submodules https://gitlab.gnome.org/gnome/gobject-introspection.git
	meson setup --wipe --prefix=$VIRTUAL_ENV gobject-introspection/_build gobject-introspection
	meson install -C gobject-introspection/_build

	# And rebuild glib with instrospection
	meson configure -Dintrospection=enabled glib/_build
	meson install -C glib/_build
fi

# We need Linux input event codes
if [ ! -f $VIRTUAL_ENV/include/linux/input-event-codes.h ]; then
	mkdir -p $VIRTUAL_ENV/include/linux
	curl https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/plain/include/uapi/linux/input-event-codes.h > $VIRTUAL_ENV/include/linux/input-event-codes.h
	echo "#include \"input-event-codes.h\"" > $VIRTUAL_ENV/include/linux/input.h
fi

# Build epoll shim library
if ! pkg-config epoll-shim; then
	git clone --depth 1 --branch master https://github.com/jiixyj/epoll-shim.git
	mkdir epoll-shim/build && pushd epoll-shim/build
	cmake .. -DCMAKE_INSTALL_PREFIX=$VIRTUAL_ENV -DCMAKE_INSTALL_PKGCONFIGDIR=$VIRTUAL_ENV/lib/pkgconfig
	cmake --build .
	cmake --build . --target install
	popd
fi

# Libxml is needed at runtime
if ! pkg-config libxml-2.0; then
	git clone --depth 1 https://gitlab.gnome.org/GNOME/libxml2.git
	meson setup --wipe --prefix=$VIRTUAL_ENV libxml2/_build libxml2
	meson install -C libxml2/_build
fi

# Build wayland
if ! pkg-config wayland-server; then
	git clone --depth 1 https://gitlab.freedesktop.org/wayland/wayland.git
	git -C wayland am $PATCH/wayland-0001-meson-add-support-for-darwin-hosts.patch
	meson setup --wipe --prefix=$VIRTUAL_ENV -Ddocumentation=false -Dtests=false wayland/_build wayland
	meson install -C wayland/_build
fi

# Build mesa with gallium softpipe driver to get a fallback EGL implementation on wayland
if ! pkg-config egl; then
	git clone --depth 1 https://gitlab.freedesktop.org/Mesa/mesa.git
	git -C mesa am $PATCH/mesa-0001-meson-enable-gallium-driver-and-wayland-platform-on-.patch
	pip3 install mako pyyaml
	meson setup --wipe --prefix=$VIRTUAL_ENV -Dplatforms=wayland -Dgallium-drivers=softpipe -Degl=enabled -Dgles2=enabled -Dglx=disabled -Dgbm=disabled -Dllvm=disabled mesa/_build mesa
	meson install -C mesa/_build
fi

# TODO: Ideally we can use angle to translate EGL to Metal but that would require to make wayland-egl work first
# xcodebuild -downloadComponent MetalToolchain

# git clone --depth 1 https://chromium.googlesource.com/chromium/tools/depot_tools.git
# export PATH=$PWD/depot_tools:$PATH

# git clone --depth 1 https://chromium.googlesource.com/angle/angle
# cd angle
# python scripts/bootstrap.py
# gclient sync
# gn gen out/Release
# ninja -C out/Release

# for d in EGL GLES GLES2 GLES3 KHR; do
#   cp -r include/$d $VIRTUAL_ENV/include
# done

# cp out/Release/libGLESv2.dylib out/Release/libEGL.dylib $VIRTUAL_ENV/lib


# Epoxy with EGL support
if ! pkg-config epoxy; then
	git clone --depth 1 https://github.com/anholt/libepoxy.git
	meson setup --wipe --prefix=$VIRTUAL_ENV -Ddocs=false -Dglx=no -Degl=yes -Dx11=false -Dtests=false libepoxy/_build libepoxy
	meson install -C libepoxy/_build
fi

if ! pkg-config pixman-1; then
	git clone --depth 1 --branch pixman-0.46.4 https://gitlab.freedesktop.org/pixman/pixman.git
	meson setup --wipe --prefix=$VIRTUAL_ENV pixman/_build pixman
	meson install -C pixman/_build
fi

if ! pkg-config freetype2; then
	git clone --depth 1 --branch VER-2-15-0 https://gitlab.freedesktop.org/freetype/freetype.git
	meson setup --wipe -Dprefix=$VIRTUAL_ENV freetype/_build freetype
	meson install -C freetype/_build
fi

if ! pkg-config cairo; then
	git clone --depth 1 https://gitlab.freedesktop.org/cairo/cairo
	meson setup --wipe --prefix=$VIRTUAL_ENV cairo/_build cairo
	meson install -C cairo/_build
fi

# We need harfbuzz-subset dependency at runtime
if ! pkg-config harfbuzz; then
	git clone --depth 1 https://github.com/harfbuzz/harfbuzz.git
	meson setup --wipe --prefix=$VIRTUAL_ENV -Dcoretext=enabled harfbuzz/_build harfbuzz
	meson install -C harfbuzz/_build
fi

if ! pkg-config libdrm; then
	git clone --depth 1 https://gitlab.freedesktop.org/mesa/libdrm.git
	git -C libdrm am $PATCH/libdrm-0001-Add-darwing-host-to-build.patch
	meson setup --wipe --prefix=$VIRTUAL_ENV -Dintel=disabled -Dradeon=disabled -Damdgpu=disabled -Dnouveau=disabled -Dvmwgfx=disabled -Domap=disabled -Dexynos=disabled -Dtegra=disabled -Dvc4=disabled -Detnaviv=disabled -Dcairo-tests=disabled -Dman-pages=disabled -Dvalgrind=disabled -Dudev=false -Dtests=false libdrm/_build libdrm
	meson install -C libdrm/_build
fi

if ! pkg-config libseat; then
	git clone --depth 1 --branch 0.9.3 https://github.com/kennylevinsen/seatd.git
	git -C seatd am $PATCH/seatd-0001-add-epoll-dep.patch
	meson setup --wipe --prefix=$VIRTUAL_ENV -Dserver=disabled -Dman-pages=disabled -Dlibseat-logind=disabled -Dlibseat-seatd=disabled -Dlibseat-builtin=disabled seatd/_build seatd
	meson install -C seatd/_build
fi

if ! pkg-config xkeyboard-config; then
	git clone --depth 1 --branch xkeyboard-config-2.49 https://gitlab.freedesktop.org/xkeyboard-config/xkeyboard-config.git
	meson setup --wipe --prefix=$VIRTUAL_ENV xkeyboard-config/_build xkeyboard-config
	meson install -C xkeyboard-config/_build
fi

if ! pkg-config xkbcommon; then
	git clone --depth 1 --branch xkbcommon-1.14.0-beta2 https://github.com/xkbcommon/libxkbcommon.git
	git -C libxkbcommon am $PATCH/libxkbcommon-0001-Disable-tests-fuzz-and-bench-targets.patch
	meson setup --wipe --prefix=$VIRTUAL_ENV -Denable-tools=false -Denable-x11=false -Denable-docs=false -Denable-xkbregistry=false -Dxkb-config-root= libxkbcommon/_build libxkbcommon
	meson install -C libxkbcommon/_build
fi

if ! pkg-config pango; then
	git clone --depth 1 --branch 1.58.2 https://gitlab.gnome.org/GNOME/pango.git
	meson setup --wipe --prefix=$VIRTUAL_ENV -Dintrospection=enabled pango/_build pango
	meson install -C pango/_build
fi

if ! pkg-config shared-mime-info; then
	git clone --depth 1 --branch 2.5.1 https://gitlab.freedesktop.org/xdg/shared-mime-info.git
	meson setup --wipe --prefix=$VIRTUAL_ENV -Dbuild-spec=false -Dbuild-tests=false shared-mime-info/_build shared-mime-info
	meson install -C shared-mime-info/_build
fi

if ! pkg-config gtk4; then
	git clone --depth 1 --branch gtk-4-24 https://gitlab.gnome.org/GNOME/gtk.git
	git -C gtk am $PATCH/gtk4-0001-Add-wayland-support-on-MacOS.patch
	meson setup --wipe --prefix=$VIRTUAL_ENV -Dintrospection=enabled -Dx11-backend=false -Dmacos-backend=true -Dwayland-backend=true -Dman-pages=false -Dmedia-gstreamer=disabled -Dvulkan=disabled -Dbuild-testsuite=false -Dbuild-examples=false -Dbuild-tests=false gtk/_build gtk
	meson install -C gtk/_build
fi

if ! pkg-config librsvg-2.0; then
	git clone --depth 1 --branch librsvg-2.62 https://gitlab.gnome.org/GNOME/librsvg.git
	meson setup --wipe -Dprefix=$VIRTUAL_ENV -Dintrospection=enabled -Dpixbuf=enabled -Dpixbuf-loader=enabled -Drsvg-convert=disabled librsvg/_build librsvg
	meson install -C librsvg/_build

	gdk-pixbuf-query-loaders $VIRTUAL_ENV/lib/gdk-pixbuf-2.0/2.10.0/loaders/* > $VIRTUAL_ENV/lib/gdk-pixbuf-2.0/2.10.0/loaders.cache
fi

if ! pkg-config wlroots-0.20; then
	git clone --depth 1 --branch 0.20 https://gitlab.freedesktop.org/wlroots/wlroots.git
	git -C wlroots am $PATCH/wlroots-0001-Add-macos-support.patch
	meson setup --wipe --prefix=$VIRTUAL_ENV -Dexamples=false -Dbackends=[] wlroots/_build wlroots
	meson install -C wlroots/_build
fi

if ! pkg-config atk; then
	git clone --depth 1 https://gitlab.gnome.org/GNOME/atk.git
	meson setup --wipe --prefix=$VIRTUAL_ENV atk/_build atk
	meson install -C atk/_build
fi

if ! pkg-config gtk+-3.0; then
	git clone --depth 1 --branch gtk-3-24 https://gitlab.gnome.org/GNOME/gtk.git gtk3
	git -C gtk3 am $PATCH/gtk3-0001-Add-wayland-support-on-MacOS.patch
	meson setup --wipe --prefix=$VIRTUAL_ENV -Dintrospection=true -Dquartz_backend=true -Dwayland_backend=true -Dgtk_doc=false -Dman=false -Dexamples=false -Dtests=false gtk3/_build gtk3
	meson install -C gtk3/_build
fi


if [ ! -f $VIRTUAL_ENV/share/icons/hicolor/index.theme ]; then
	git clone --depth 1  https://gitlab.freedesktop.org/xdg/default-icon-theme.git
	meson setup --wipe --prefix=$VIRTUAL_ENV default-icon-theme/_build default-icon-theme
	meson install -C default-icon-theme/_build
fi


if [ ! -f $VIRTUAL_ENV/bin/cambalache ]; then
	pip3 install lxml
	# Shallow copy of local Cambalache repository
	git clone --depth 1 $BASEDIR/../../../cambalache
	meson setup --wipe --prefix=$VIRTUAL_ENV -Dpython-modules-check=false cambalache/_build cambalache
	meson install -C cambalache/_build
fi

if [ ! -d $BUILD_DIR/Cambalache.app ]; then
	echo Bundling application at $BUILD_DIR
	gtk-mac-bundler cambalache/tools/darwin/Cambalache.bundle
	CONTENTS=$BUILD_DIR/Cambalache.app/Contents
	#
	# TODO: fix gtk-mac-bundle
	# Strip prefix from module path
	gdk-pixbuf-query-loaders $CONTENTS/Resources/lib/gdk-pixbuf-2.0/2.10.0/loaders/* | sed s#$CONTENTS/## > $CONTENTS/Resources/lib/gdk-pixbuf-2.0/2.10.0/loaders.cache
	#
	# Remove python dev packages
	pushd $CONTENTS/Resources/lib/python$PYTHON_VERSION/site-packages
	rm -rf pip mako yaml mesonbuild dmgbuild
	popd
fi

if [ ! -f $BUILD_DIR/Cambalache-Installer.dmg ]; then
	dmgbuild -s cambalache/tools/darwin/dmg-settings.py -D bg=cambalache/tools/darwin/dmg-background.png "Cambalache Installer" $BUILD_DIR/Cambalache-Installer.dmg
fi
