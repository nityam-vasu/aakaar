#!/usr/bin/env python3
#
# Change the Flatpak manifest to the one of a channel and print the id of its application.
# nightly and experiments are applications of their own, to have them next to the released one.
#
#   tools/prepare_manifest.py CHANNEL STAGE
#
# Copyright (C) 2026  Aakaar developers
#
# SPDX-License-Identifier: GPL-2.0-only
#
import json
import os
import sys

APP_ID = "io.github.nityam_vasu.Aakaar"
# The ones with an id of their own
CHANNELS = ("nightly", "experiments")
MANIFEST = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), f"{APP_ID}.json")


def prepare(manifest, channel, stage):
    app = next(module for module in manifest["modules"] if module["name"] == "aakaar")
    app["config-opts"].append(f"-Dstage={stage}")

    changes = []

    if channel in CHANNELS:
        name = channel.capitalize()
        manifest["app-id"] = f"{APP_ID}.{name}"
        # Flatpak only shows the desktop what has the id in its name
        manifest["rename-desktop-file"] = f"{APP_ID}.desktop"
        manifest["rename-appdata-file"] = f"{APP_ID}.metainfo.xml"
        manifest["rename-icon"] = APP_ID
        manifest["copy-icon"] = True
        manifest["rename-mime-file"] = f"{APP_ID}.mime.xml"
        manifest["rename-mime-icons"] = [f"{APP_ID}.mime"]
        manifest["desktop-file-name-suffix"] = f" ({name})"
        # That is only the name in the menu, software centers show the one of the metainfo
        changes.append(f"s|(<name[^>]*>Aakaar)</name>|\\1 ({name})</name>|")

    # Software centers keep a screenshot for as long as its address is the same, so every build has its own.
    # The build leaves out what it can not download, a commit which is not on GitHub has none of them
    source = os.environ.get("GITHUB_SHA") or (channel if channel in CHANNELS else "main")
    changes.append(f"s|/aakaar/main/data/screenshots/|/aakaar/{source}/data/screenshots/|")
    expressions = " ".join(f"-e '{change}'" for change in changes)
    app["post-install"] = [f"sed -i -E {expressions} ${{FLATPAK_DEST}}/share/metainfo/{APP_ID}.metainfo.xml"]

    return manifest["app-id"]


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: prepare_manifest.py CHANNEL STAGE")

    with open(MANIFEST) as fd:
        data = json.load(fd)
    print(prepare(data, *sys.argv[1:]))
    with open(MANIFEST, "w") as fd:
        json.dump(data, fd, indent=4)
