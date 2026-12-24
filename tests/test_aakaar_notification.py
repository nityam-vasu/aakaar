#!/usr/bin/pytest
# SPDX-FileCopyrightText: Juan Pablo Ugarte, Aakaar developers
# SPDX-License-Identifier: LGPL-2.1-only

import json
import pytest
import threading
import time
from unittest.mock import MagicMock
from uuid import uuid4

from aakaar.aakaar_notification import notification_center, AakaarNotification
from aakaar import utils
from . import utils as test_utils


DAY = 3600 * 24
now = utils.utcnow()
AAKAAR_UUID = notification_center.uuid
POLL_UUID = str(uuid4())

POLL_NOTIFICATION_BASE = {
    "type": "poll",
    "start_date": now - DAY,
    "end_date":  now + DAY,
    "poll": {
        "start_date": now - DAY,
        "end_date": now + DAY,
        "allowed_votes": 1,
        "description": "A poll to test the frontend",
        "id": POLL_UUID,
        "options": [
            "First option",
            "Second option",
            "None of the above"
        ],
        "title": "Test Poll"
    }
}


def wait_for_all_threads():
    for t in threading.enumerate():
        if t == threading.current_thread():
            continue
        t.join()


def test_aakaar_notification_disabled():
    assert notification_center.enabled is False
    assert len(notification_center.store) == 0
    notification_center.enabled = True


@pytest.mark.parametrize("response, n", [
    (
        {
            "notification": {
                "type": "version",
                "start_date": now - DAY,
                "end_date":  now + DAY,
                "version": "1.0.0",
                "release_notes": "Some Notes",
                "read_more_url": "http://localhost"
            }
        },
        1
    ),
    (
        {
            "notification": {
                "type": "message",
                "start_date": now - DAY,
                "end_date":  now + DAY,
                "title": "A simple message",
                "message": "This is a message notification"
            }
        },
        2
    ),
    (
        {
            "notification": POLL_NOTIFICATION_BASE
        },
        3
    ),
    (
        {
            "notification": {
                **POLL_NOTIFICATION_BASE,
                "results": {
                    "total": 146,
                    "votes": [12, 56, 78]
                }
            }
        },
        4
    )
])
def test_aakaar_notification_get(mocker, response, n):
    wait_for_all_threads()

    mocker.patch(
        "http.client.HTTPSConnection.getresponse",
        return_value=MagicMock(
            status=200,
            read=MagicMock(return_value=json.dumps(response).encode())
        )
    )

    request_mock = mocker.patch("http.client.HTTPSConnection.request")

    notification_center.REQUEST_INTERVAL = 100
    notification_center.next_request = 0

    on_new_notification = MagicMock()
    notification_center.connect("new-notification", on_new_notification)

    notification_center._get_notification()

    test_utils.process_all_pending_gtk_events()

    request_mock.assert_called_with(
        "GET",
        "/notification",
        headers={
            'User-Agent': notification_center.user_agent,
            'x-aakaar-uuid': AAKAAR_UUID
        }
    )

    assert notification_center.uuid == AAKAAR_UUID
    on_new_notification.assert_called()

    assert len(notification_center.store) == n


def test_aakaar_notification_get_interval(mocker):
    wait_for_all_threads()

    mocker.patch(
        "http.client.HTTPSConnection.getresponse",
        return_value=MagicMock(
            status=200,
            read=MagicMock(return_value=json.dumps({}).encode())
        )
    )

    request_mock = mocker.patch("http.client.HTTPSConnection.request")

    notification_center.REQUEST_INTERVAL = 1
    notification_center.next_request = 0

    try:
        notification_center._get_notification()

        # Test if more than one notification is called
        # First time will be called immediately and then every 1 second. GLib second
        # timers are only accurate to about a second, so wait instead of counting on a fixed delay
        deadline = time.monotonic() + 15
        while request_mock.call_count <= 2 and time.monotonic() < deadline:
            test_utils.process_all_pending_gtk_events()

        assert request_mock.call_count > 2
        assert notification_center.next_request > now
    finally:
        # Let the in flight request finish before pushing the next one far away
        wait_for_all_threads()
        test_utils.process_all_pending_gtk_events()
        notification_center.REQUEST_INTERVAL = 100
        notification_center.next_request = now + DAY


def test_aakaar_notification_post_vote(mocker):
    wait_for_all_threads()

    poll = notification_center.store[0]
    assert isinstance(poll, AakaarNotification)
    assert poll.poll.id == POLL_UUID
    assert poll.results.total == 146
    assert poll.results.votes == [12, 56, 78]

    mocker.patch(
        "http.client.HTTPSConnection.getresponse",
        return_value=MagicMock(
            status=200,
            read=MagicMock(return_value=json.dumps({
                "uuid": POLL_UUID,
                "results": {
                    "total": 1,
                    "votes": [0, 1, 0]
                }
            }).encode())
        )
    )

    request_mock = mocker.patch("http.client.HTTPSConnection.request")

    notification_center.poll_vote(poll, [1])

    test_utils.process_all_pending_gtk_events()

    request_mock.assert_called_with(
        "POST",
        f"/poll/{POLL_UUID}",
        json.dumps({"votes": [1]}),
        {
            "User-Agent": notification_center.user_agent,
            "x-aakaar-uuid": AAKAAR_UUID,
            "Content-type": "application/json"
        }
    )

    assert poll.results.total == 1
    assert poll.results.votes == [0, 1, 0]


def test_aakaar_notification_refresh_results(mocker):
    wait_for_all_threads()

    poll = notification_center.store[0]
    assert isinstance(poll, AakaarNotification)
    assert poll.poll.id == POLL_UUID
    assert poll.results.total == 1
    assert poll.results.votes == [0, 1, 0]

    mocker.patch(
        "http.client.HTTPSConnection.getresponse",
        return_value=MagicMock(
            status=200,
            read=MagicMock(return_value=json.dumps({
                "uuid": POLL_UUID,
                "results": {
                    "total": 2,
                    "votes": [0, 1, 1]
                }
            }).encode())
        )
    )

    request_mock = mocker.patch("http.client.HTTPSConnection.request")

    notification_center.poll_refresh_results(poll)

    test_utils.process_all_pending_gtk_events()

    request_mock.assert_called_with(
        "GET",
        f"/poll/{POLL_UUID}",
        None,
        {
            "User-Agent": notification_center.user_agent,
            "x-aakaar-uuid": AAKAAR_UUID,
            "Content-type": "application/json"
        }
    )

    assert poll.results.total == 2
    assert poll.results.votes == [0, 1, 1]


# This should cleanup all notifications
def test_aakaar_notification_remove_all(mocker):
    wait_for_all_threads()

    assert notification_center.store.props.n_items > 0

    notification_center.remove_all()

    assert notification_center.store.props.n_items == 0
