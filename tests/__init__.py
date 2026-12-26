# SPDX-FileCopyrightText: Juan Pablo Ugarte, Aakaar developers
# SPDX-License-Identifier: LGPL-2.1-only
import os
import tempfile
import gi

basedir = os.path.join(os.path.split(os.path.dirname(__file__))[0])

# Ensure home directory
homedir = os.path.join(basedir, ".local", "home")
os.makedirs(os.path.join(homedir, "Projects"), exist_ok=True)

os.environ["AAKAAR_NOTIFICATION_URL"] = "https://dummybackend.local:2000"
os.environ["GSETTINGS_BACKEND"] = "memory"
os.environ["HOME"] = homedir
# What agents did in the tests is not for whoever runs them
os.environ["XDG_DATA_HOME"] = tempfile.mkdtemp(prefix="aakaar-tests-")

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk # noqa E402
from tools.aakaar_init_dev import aakaar_init_dev # noqa E402

# Disable animations
settings = Gtk.Settings.get_default()
if settings:  # None without a display, model and server tests do not need one
    settings.props.gtk_enable_animations = False

# Make sure we can run Aakaar from sources
aakaar_init_dev()

