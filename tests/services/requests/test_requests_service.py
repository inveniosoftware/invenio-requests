# SPDX-FileCopyrightText: 2021 CERN.
# SPDX-FileCopyrightText: 2021 Northwestern University.
# SPDX-License-Identifier: MIT

"""Service tests."""

import pytest
from invenio_records_resources.services.errors import PermissionDeniedError

from invenio_requests.customizations.event_types import CommentEventType
from invenio_requests.errors import CannotExecuteActionError
from invenio_requests.records.api import Request, RequestEvent, RequestEventFormat


def test_submit_request(app, identity_simple, submit_request, request_events_service):
    request = submit_request(identity_simple)
    request_id = request.id
    RequestEvent.index.refresh()

    assert "submitted" == request.status
    results = request_events_service.search(identity_simple, request_id)
    assert 1 == results.total
    hits = list(results.hits)
    assert CommentEventType.type_id == hits[0]["type"]
    assert "Can I belong to the community?" == hits[0]["payload"]["content"]


def test_accept_request(
    app,
    identity_simple,
    identity_simple_2,
    submit_request,
    requests_service,
    request_events_service,
):
    # Submit a request
    request = submit_request(identity_simple)
    request_id = request.id
    # Other user accepts it with comment
    data = {
        "payload": {
            "content": "Welcome to the community!",
            "format": RequestEventFormat.HTML.value,
        }
    }

    result = requests_service.execute_action(
        identity_simple_2, request_id, "accept", data
    )
    request = result._request
    RequestEvent.index.refresh()

    assert "accepted" == request.status
    results = request_events_service.search(identity_simple, request_id)
    assert 3 == results.total  # submit comment + accept event + comment


def test_cancel_request(
    app,
    identity_simple,
    identity_simple_2,
    submit_request,
    requests_service,
    request_events_service,
):
    # Submit a request
    request = submit_request(identity_simple)
    request_id = request.id

    # Cancel it  (no comment is fine)
    result = requests_service.execute_action(identity_simple, request_id, "cancel", {})
    request = result._request

    RequestEvent.index.refresh()

    assert "cancelled" == request.status
    results = request_events_service.search(identity_simple, request_id)
    assert 2 == results.total  # submit comment + cancel event


def test_delete_request(
    app,
    identity_simple,
    identity_simple_2,
    submit_request,
    requests_service,
    request_events_service,
    create_request,
):
    # Create a request
    request = create_request(identity_simple)
    Request.index.refresh()

    # Delete it
    result = requests_service.execute_action(identity_simple, request.id, "delete", {})
    request = result._request

    RequestEvent.index.refresh()

    assert "deleted" == request.status
    results = request_events_service.search(identity_simple, request.id)
    assert 1 == results.total


def test_decline_request(
    app,
    identity_simple,
    identity_simple_2,
    submit_request,
    requests_service,
    request_events_service,
):
    # Submit a request
    request = submit_request(identity_simple)
    request_id = request.id

    data = {
        "payload": {"content": "Sorry but no.", "format": RequestEventFormat.HTML.value}
    }

    # Other user declines it
    result = requests_service.execute_action(
        identity_simple_2, request_id, "decline", data
    )
    request = result._request

    RequestEvent.index.refresh()

    assert "declined" == request.status
    results = request_events_service.search(identity_simple, request_id)
    assert 3 == results.total  # submit comment + decline event + comment


@pytest.mark.parametrize(
    "data",
    [
        None,
        {},
        {"payload": {}},
        {"payload": {"content": "", "format": "html"}},
        {"payload": {"content": "<p> </p>", "format": "html"}},
        {"payload": {"content": "<p>&nbsp;</p>", "format": "html"}},
        {"payload": {"content": "<p><br></p>", "format": "html"}},
    ],
)
def test_decline_requires_comment(
    app,
    monkeypatch,
    identity_simple,
    identity_simple_2,
    submit_request,
    requests_service,
    data,
):
    """Declining a request requires a non-blank comment when configured."""
    monkeypatch.setitem(app.config, "REQUESTS_DECLINE_COMMENT_REQUIRED", True)
    request = submit_request(identity_simple)
    read_item = requests_service.read(identity_simple, request.id)
    assert ["decline"] == read_item["comment_required_actions"]

    with pytest.raises(CannotExecuteActionError):
        requests_service.execute_action(identity_simple_2, request.id, "decline", data)

    assert "submitted" == requests_service.read(identity_simple, request.id)["status"]


def test_decline_without_comment_by_default(
    app, identity_simple, identity_simple_2, submit_request, requests_service
):
    """By default, declining a request does not require a comment."""
    request = submit_request(identity_simple)
    read_item = requests_service.read(identity_simple, request.id)
    assert [] == read_item["comment_required_actions"]

    result = requests_service.execute_action(identity_simple_2, request.id, "decline")

    assert "declined" == result._request.status


def test_update_request(app, identity_simple, submit_request, requests_service):
    request = submit_request(identity_simple)
    request_id = request.id

    request = requests_service.update(
        identity_simple, request_id, {"title": "Zim boum ba", "type": "default-request"}
    )

    request_dict = request.to_dict()
    assert "Zim boum ba" == request_dict["title"]


def test_search_user_requests(
    app,
    identity_simple,
    identity_simple_2,
    user1,
    submit_request,
    requests_service,
    create_request,
):
    request = submit_request(identity_simple, receiver=user1.user)
    request_id = request.id
    Request.index.refresh()

    # creator can see the requests
    hits = requests_service.search_user_requests(identity_simple).to_dict()["hits"][
        "hits"
    ]

    assert str(request_id) in [h["id"] for h in hits]

    # requests with created status are not returned to the user
    previous_hits = len(hits)
    create_request(identity_simple)
    Request.index.refresh()
    hits = requests_service.search_user_requests(identity_simple).to_dict()["hits"][
        "hits"
    ]

    assert len(hits) == previous_hits

    # others cannot see the request
    hits = requests_service.search_user_requests(identity=identity_simple_2).to_dict()[
        "hits"
    ]["hits"]

    assert str(request_id) not in [h["id"] for h in hits]


def test_lock_request(
    app,
    identity_simple_2,
    request_with_locking_enabled,
    requests_service,
    monkeypatch,
):
    monkeypatch.setitem(app.config, "REQUESTS_LOCKING_ENABLED", True)
    request = request_with_locking_enabled
    request_id = request.id

    # Lock request
    requests_service.lock_request(identity_simple_2, request_id)
    updated_request = requests_service.record_cls.get_record(request_id)
    assert updated_request["is_locked"] == True

    # Unlock request
    requests_service.unlock_request(identity_simple_2, request_id)
    updated_request = requests_service.record_cls.get_record(request_id)

    assert updated_request["is_locked"] == False

    # Locking is disabled
    monkeypatch.setitem(app.config, "REQUESTS_LOCKING_ENABLED", False)
    with pytest.raises(PermissionDeniedError):
        requests_service.lock_request(identity_simple_2, request_id)
