# Aakaar
#
# Copyright (C) 2021-2024  Juan Pablo Ugarte
# Copyright (C) 2026  Aakaar developers
#
# This library is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation;
# version 2.1 of the License.
#
# library is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
# Lesser General Public License for more details.
#
# You should have received a copy of the GNU Lesser General Public
# License along with this library; if not, write to the Free Software
# Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston, MA  02110-1301  USA
#
# Authors:
#   Juan Pablo Ugarte <juanpablougarte@gmail.com>
#
# SPDX-License-Identifier: LGPL-2.1-only
#

import os
import gi
import logging
import gettext
import builtins

from . import config

gi.require_version("GIRepository", "3.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

# flake8: noqa: E402,F401
from gi.repository import Gio

# Ensure _() builtin
if "_" not in builtins.__dict__:
    _ = gettext.gettext

if "ngettext" not in builtins.__dict__:
    ngettext = gettext.ngettext

resource = Gio.Resource.load(os.path.join(config.pkgdatadir, "aakaar.gresource"))
resource._register()


def getLogger(name):
    formatter = logging.Formatter("%(levelname)s:%(name)s %(message)s")

    ch = logging.StreamHandler()
    ch.setFormatter(formatter)

    logger = logging.getLogger(name)
    logger.setLevel(os.environ.get("AAKAAR_LOGLEVEL", "WARNING").upper())
    logger.addHandler(ch)

    return logger

from .aakaar_base_objects import AakaarBaseObject
from .aakaar_base_file_monitor import AakaarBaseFileMonitor
from .aakaar_project_watch import AakaarProjectWatch
from .aakaar_live_watch import AakaarLiveWatch
from .aakaar_css import AakaarCSS
from .aakaar_ui import AakaarUI
from .aakaar_object import AakaarObject
from .aakaar_gresource import AakaarGResource

# from .aakaar_object_data import AakaarObjectData
from .aakaar_property import AakaarProperty
from .aakaar_property_label import AakaarPropertyLabel
from .aakaar_layout_property import AakaarLayoutProperty
from .aakaar_type_info import AakaarTypeInfo
from .aakaar_project import AakaarProject
