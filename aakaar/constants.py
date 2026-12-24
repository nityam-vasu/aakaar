# Constants
#
# Copyright (C) 2023  Juan Pablo Ugarte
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

# This is the name used for external objects references. See gtk_builder_expose_object()
# It is not a valid GType name on purpose since it will never be exported.
EXTERNAL_TYPE = "(external)"

# This type is used for unknown types, the xml is preserved vervatim
CUSTOM_TYPE = "(custom)"

GMENU_TYPE = "(menu)"
GMENU_SECTION_TYPE = "(section)"
GMENU_SUBMENU_TYPE = "(submenu)"
GMENU_ITEM_TYPE = "(item)"

# Files written by Cambalache, the project Aakaar is based on, are still read
PROJECT_TAGS = ("aakaar-project", "cambalache-project")

# The first one is for new projects. The other one is written so that Cambalache can open it
PROJECT_EXTENSION = ".aakaar"
CAMBALACHE_EXTENSION = ".cmb"
PROJECT_EXTENSIONS = (PROJECT_EXTENSION, CAMBALACHE_EXTENSION)
PROJECT_MIME_TYPES = ("application/x-aakaar-project", "application/x-cambalache-project")
CATALOG_DOCTYPES = tuple(
    f'<!DOCTYPE {name}-catalog SYSTEM "{name}-catalog.dtd">' for name in ("aakaar", "cambalache")
)

# Types which every catalog can use, by the name they have in the catalogs of Cambalache
CAMBALACHE_TYPES = {
    f"Cmb{name}": f"Aakaar{name}"
    for name in ("AccessibleList", "BooleanUndefined", "IconName", "StockId", "Text")
}
