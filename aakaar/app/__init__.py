# Aakaar Application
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

gi.require_version('GIRepository', '3.0')
gi.require_version("GtkSource", "5")
gi.require_version('Adw', '1')

# flake8: noqa: E402,F401
from aakaar import config
from gi.repository import Gio, Gdk, Gtk

resource = Gio.Resource.load(os.path.join(config.pkgdatadir, "app.gresource"))
resource._register()

# GUI display bootstrap (moved from aakaar/__init__.py so the model imports headless)
provider = Gtk.CssProvider()
provider.load_from_resource("/io/github/nityam_vasu/Aakaar/aakaar.css")
display = Gdk.Display.get_default()
Gtk.StyleContext.add_provider_for_display(display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

# FIXME: this is needed in flatpak for icons to work
Gtk.IconTheme.get_for_display(display).add_search_path("/app/share/icons")

repository = gi.Repository.get_default()
repository.prepend_search_path(config.privateaakaardir)
repository.prepend_library_path(config.privateaakaardir)

gi.require_version('AakaarPrivate', '4.0')

# GUI widget exports (moved from aakaar/__init__.py to keep the model headless)
from ..aakaar_db_inspector import AakaarDBInspector
from ..aakaar_file_status_bar import AakaarFileStatusBar
from ..aakaar_graphics_offload import AakaarGraphicsOffload
from ..aakaar_zoom import AakaarZoom
from ..aakaar_view import AakaarView
from ..aakaar_list_view import AakaarListView
from ..aakaar_notification import notification_center, AakaarNotification, AakaarNotificationCenter
from ..aakaar_notification_list_view import AakaarNotificationListView
from ..aakaar_object_property_editor import AakaarObjectPropertyEditor
from ..aakaar_actions_editor import AakaarActionsEditor
from ..aakaar_advanced_editor import AakaarCodeSnippet, AakaarStyleTags, AakaarTemplateRow
from ..aakaar_linked_values import AakaarLinkedValuesEditor
from ..aakaar_links_editor import AakaarLinksEditor
from ..aakaar_design_editor import AakaarDesignEditor
from ..aakaar_object_editor import AakaarObjectEditor
from ..aakaar_signal_editor import AakaarSignalEditor
from ..aakaar_ui_property_editor import AakaarUIPropertyEditor
from ..aakaar_ui_requires_editor import AakaarUIRequiresEditor
from ..aakaar_ui_editor import AakaarUIEditor
from ..aakaar_css_editor import AakaarCSSEditor
from ..aakaar_gresource_editor import AakaarGResourceEditor
from ..aakaar_fragment_editor import AakaarFragmentEditor
from ..aakaar_accessible_editor import AakaarAccessibleEditor
from ..aakaar_type_chooser import AakaarTypeChooser
from ..aakaar_type_chooser_widget import AakaarTypeChooserWidget
from ..aakaar_type_chooser_popover import AakaarTypeChooserPopover
from ..aakaar_project_settings import AakaarProjectSettings

from .aakaar_application import AakaarApplication
from .aakaar_scrolled_window import AakaarScrolledWindow
from .aakaar_picture import AakaarPicture
