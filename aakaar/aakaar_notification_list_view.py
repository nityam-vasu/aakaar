#
# AakaarNotificationListView
#
# Copyright (C) 2025  Juan Pablo Ugarte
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

from aakaar import getLogger
from gi.repository import GObject, Gtk
from .aakaar_version_notification_view import AakaarVersionNotificationView
from .aakaar_message_notification_view import AakaarMessageNotificationView
from .aakaar_poll_notification_view import AakaarPollNotificationView
from .aakaar_notification_list_row import AakaarNotificationListRow
from .aakaar_notification import (
    AakaarNotificationCenter,
    AakaarVersionNotification,
    AakaarMessageNotification,
    AakaarPollNotification,
)

logger = getLogger(__name__)


@Gtk.Template(resource_path="/io/github/nityam_vasu/Aakaar/aakaar_notification_list_view.ui")
class AakaarNotificationListView(Gtk.Box):
    __gtype_name__ = "AakaarNotificationListView"

    notification_center = GObject.Property(type=AakaarNotificationCenter, flags=GObject.ParamFlags.READWRITE)

    list_box = Gtk.Template.Child()

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.connect("notify::notification-center", self.__on_notification_center_notify)

    def __on_notification_center_notify(self, obj, pspec):
        self.list_box.bind_model(self.notification_center.store, self.__create_widget_func)
        GObject.Object.bind_property(
            self.notification_center.store,
            "n-items",
            self.list_box,
            "visible",
            GObject.BindingFlags.SYNC_CREATE,
        )

    def __create_widget_func(self, item):
        if isinstance(item, AakaarVersionNotification):
            view = AakaarVersionNotificationView(notification=item)
        elif isinstance(item, AakaarMessageNotification):
            view = AakaarMessageNotificationView(notification=item)
        elif isinstance(item, AakaarPollNotification):
            view = AakaarPollNotificationView(notification=item)

        return AakaarNotificationListRow(view=view)
