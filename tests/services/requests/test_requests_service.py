# SPDX-FileCopyrightText: 2021 CERN.
# SPDX-FileCopyrightText: 2021 Northwestern University.
# SPDX-License-Identifier: MIT

"""Service tests."""

import pytest
from invenio_records_resources.services.errors import PermissionDeniedError
from marshmallow import ValidationError

from invenio_requests.customizations.event_types import CommentEventType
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


def test_update_request(app, identity_simple, submit_request, requests_service):
    request = submit_request(identity_simple)
    request_id = request.id

    request = requests_service.update(
        identity_simple, request_id, {"title": "Zim boum ba", "type": "default-request"}
    )

    request_dict = request.to_dict()
    assert "Zim boum ba" == request_dict["title"]


@pytest.mark.parametrize("field", ["receiver", "topic"])
@pytest.mark.parametrize("submitted", [False, True])
def test_update_receiver_and_topic_not_allowed(
    app,
    identity_simple,
    user1,
    create_request,
    submit_request,
    requests_service,
    field,
    submitted,
):
    """The receiver and topic cannot be changed once the request is created."""
    request = (submit_request if submitted else create_request)(identity_simple)
    before = requests_service.read(identity_simple, request.id).to_dict()
    new_value = {"user": str(user1.id)}
    assert before[field] != new_value

    with pytest.raises(ValidationError) as exc:
        requests_service.update(
            identity_simple, request.id, {"title": "New title", field: new_value}
        )
    assert field in exc.value.normalized_messages()

    after = requests_service.read(identity_simple, request.id).to_dict()
    assert before["title"] == after["title"]
    assert before[field] == after[field]


def test_update_unchanged_receiver_and_topic(
    app, identity_simple, create_request, requests_service
):
    """Sending back the current receiver and topic is allowed."""
    request = create_request(identity_simple)
    before = requests_service.read(identity_simple, request.id).to_dict()

    data = {k: before[k] for k in ("receiver", "topic")}
    requests_service.update(identity_simple, request.id, {"title": "New title", **data})

    after = requests_service.read(identity_simple, request.id).to_dict()
    assert "New title" == after["title"]
    assert before["receiver"] == after["receiver"]
    assert before["topic"] == after["topic"]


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
