#!/usr/bin/env python3
# SPDX-FileCopyrightText: Aakaar developers
# SPDX-License-Identifier: LGPL-2.1-only
# Headless model smoke test (A8-01/A8-02): the model layer must create, edit and save
# a project with no display attached. Run standalone (Docker or dev env):
#   python3 tests/test_aakaar_headless.py
# or via pytest.

import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))

from aakaar_init_dev import aakaar_init_dev

aakaar_init_dev()

from aakaar import AakaarProject


def test_headless_model_crud():
    with tempfile.TemporaryDirectory() as d:
        filename = os.path.join(d, "app.cmb")
        project = AakaarProject(target_tk="gtk-4.0", filename=filename)

        ui = project.add_ui("main.ui")
        win = project.add_object(ui.ui_id, "GtkWindow")
        box = project.add_object(ui.ui_id, "GtkBox", parent_id=win.object_id)
        label = project.add_object(
            ui.ui_id, "GtkLabel", parent_id=box.object_id, name="hello_label"
        )
        label.properties_dict["label"].value = "Hello"
        project.save()

        with open(os.path.join(d, "main.ui")) as fd:
            assert 'id="hello_label"' in fd.read()

        reloaded = AakaarProject(filename=filename)
        assert len(reloaded.get_ui_list()) == 1


if __name__ == "__main__":
    test_headless_model_crud()
    print("HEADLESS-OK")
