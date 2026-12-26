#!/usr/bin/env python3
#
# Print the CHANGELOG.md notes of a release, and fail if the version of the tag, the
# build files, the metainfo and the changelog do not match.
#
#   tools/release_notes.py [v0.1]
#
# Without a tag it is the version of the build files.
#
# Copyright (C) 2026  Aakaar developers
#
# SPDX-License-Identifier: GPL-2.0-only
#

import os
import re
import sys
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as fd:
        return fd.read()


def main():
    if len(sys.argv) > 2:
        sys.exit("usage: release_notes.py [TAG]")

    found = re.search(r"^\s+version: '([^']+)'", read("meson.build"), re.M).group(1)
    version = sys.argv[1].removeprefix("v") if len(sys.argv) == 2 else found
    errors = []

    if found != version:
        errors.append(f"meson.build has version {found}")

    release = ET.fromstring(read("data/io.github.nityam_vasu.Aakaar.metainfo.xml.in")).find("releases/release")
    if release.get("version") != version:
        errors.append(f"the newest release in the metainfo is {release.get('version')}")
    elif release.get("type", "stable") != "stable":
        errors.append(f"the metainfo marks {version} as a {release.get('type')} release")

    # "## 0.1" but not "## 0.1 Dev", which is still being worked on
    notes = re.search(rf"^## {re.escape(version)}[ \t]*\n(.*?)(?=^## |\Z)", read("CHANGELOG.md"), re.M | re.S)
    if notes is None:
        errors.append(f'CHANGELOG.md has no "## {version}" section')

    if errors:
        sys.exit(f"Can not release {version}:\n  " + "\n  ".join(errors))

    print(notes.group(1).strip())


if __name__ == "__main__":
    main()
