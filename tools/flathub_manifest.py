#!/usr/bin/env python3
#
# Print the manifest to submit to Flathub: the one in this repository builds the
# local checkout, Flathub needs a public URL and a fixed commit.
#
#   tools/flathub_manifest.py [tag or commit] > io.github.nityam_vasu.Aakaar.json
#
# Copyright (C) 2026  Aakaar developers
#
# SPDX-License-Identifier: GPL-2.0-only
#

import json
import os
import subprocess
import sys

URL = "https://github.com/nityam-vasu/aakaar.git"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def git(*args):
    return subprocess.run(["git", "-C", ROOT, *args], check=True, capture_output=True, text=True).stdout.strip()


def main():
    revision = sys.argv[1] if len(sys.argv) > 1 else "HEAD"
    source = {"type": "git", "url": URL, "commit": git("rev-parse", f"{revision}^{{commit}}")}

    if git("tag", "--list", revision):
        source["tag"] = revision

    # Read the manifest of that revision, not the one being edited
    manifest = json.loads(git("show", f"{revision}:io.github.nityam_vasu.Aakaar.json"))
    module = next(m for m in manifest["modules"] if m["name"] == "aakaar")
    module["sources"] = [source]

    print(json.dumps(manifest, indent=4))


if __name__ == "__main__":
    main()
