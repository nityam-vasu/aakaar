#!/bin/sh
#
# Run the test suite against the installed Flatpak, not against the sources.
#
# Build and install the Flatpak first. Needs xvfb on the host (not for Wayland) and, the first
# time, network access to fetch pytest.
#
#   tools/flatpak_test.sh [pytest arguments]
#
# Set AAKAAR_APP_ID to test another one than the released application.
#
# SPDX-License-Identifier: LGPL-2.1-only
#
set -eu

app=${AAKAAR_APP_ID:-io.github.nityam_vasu.Aakaar}
source=$(cd "$(dirname "$0")/.." && pwd)
# Has to be under home, the sandbox has its own /tmp
work=${XDG_CACHE_HOME:-$HOME/.cache}/aakaar-flatpak-tests
deps=$work/deps
tree=$work/tree

# The tests run with the SDK, which has libraries that the runtime of the users does not
missing=$(flatpak run --command=sh $app -c 'find /app/lib -name "*.so*" -type f -exec ldd {} + 2>/dev/null' |
    grep "not found" | sort -u || true)
if [ -n "$missing" ]; then
    echo "Libraries missing in the runtime:" >&2
    echo "$missing" >&2
    exit 1
fi

if [ ! -d "$deps/pytest" ]; then
    flatpak run --devel --share=network --filesystem="$work":create --command=pip3 $app \
        install --quiet --target "$deps" pytest pytest-mock
fi

rm -rf "$tree"
mkdir -p "$tree/tools"
cp -R "$source/tests" "$tree/"
rm -rf "$tree/tests/__pycache__"
touch "$tree/tools/__init__.py"

# Use the installed application where the tests expect the development tools
cat > "$tree/tools/aakaar_init_dev.py" <<'PY'
import sys


def aakaar_init_dev():
    from aakaar import config

    sys.path[1:1] = [config.pkgdatadir, config.merenguedir]
PY
cat > "$tree/tools/aakaar_mcp_server.py" <<'PY'
import os
import sys

os.execv("/app/bin/aakaar-mcp", ["aakaar-mcp"] + sys.argv[1:])
PY

# By default tests run on a virtual X11 display. To run them on Wayland set
# AAKAAR_WAYLAND_SOCKET to the socket path of a running compositor.
run="xvfb-run -a"
if [ -n "${AAKAAR_WAYLAND_SOCKET:-}" ]; then
    unset DISPLAY
    run=""
    display="--nosocket=x11 --nosocket=fallback-x11 --env=GDK_BACKEND=wayland"
    display="$display --filesystem=$(dirname "$AAKAAR_WAYLAND_SOCKET") --env=WAYLAND_DISPLAY=$AAKAAR_WAYLAND_SOCKET"
else
    display="--nosocket=wayland --socket=x11 --env=GDK_BACKEND=x11"
fi

# The XDG folders are moved so that tests do not touch the data of the user
# shellcheck disable=SC2086
$run flatpak run --devel $display --filesystem="$work" --env=GSK_RENDERER=cairo \
    --env=PYTHONPATH="$deps:$tree" --command=sh $app -c '
        cd "$0"
        export XDG_CONFIG_HOME="$0/xdg/config" XDG_DATA_HOME="$0/xdg/data" XDG_CACHE_HOME="$0/xdg/cache"
        exec dbus-run-session -- python3 -m pytest tests -p no:cacheprovider -q "$@"
    ' "$tree" "$@"
