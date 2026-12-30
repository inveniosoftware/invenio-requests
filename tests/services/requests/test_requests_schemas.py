# SPDX-FileCopyrightText: 2022 CERN.
# SPDX-FileCopyrightText: 2022 Northwestern University.
# SPDX-License-Identifier: MIT

"""Schemas tests."""

from invenio_requests.proxies import current_requests


def test_load_dump_only_field(app, identity_simple, submit_request, requests_service):
    request = submit_request(identity_simple)
    schema = requests_service._wrap_schema(request.type.marshmallow_schema())

    data, errors = schema.load(
        {"status": "cancelled"},
        context={
            "identity": identity_simple,
            "record": request,
        },
    )

    assert {} == data
    # This might seem surprising, but it's a side-effect of pre-load cleaning.
    # That the data above doesn't have the "status" field because it is marked as dump_only, is the most important part.
    assert [] == errors


def test_load_additional_field(
    app, identity_simple, submit_request, requests_service, monkeypatch
):
    monkeypatch.setitem(app.config, "REQUESTS_LOCKING_ENABLED", True)
    current_requests._schema_cache.clear()

    request = submit_request(identity_simple)
    schema = requests_service._wrap_schema(request.type.marshmallow_schema())

    data, errors = schema.load(
        {"receiver": {"user": "42"}},
        context={
            "identity": identity_simple,
            "record": request,
        },
    )

    assert {"receiver": {"user": "42"}, "is_locked": False} == data
    # This might seem surprising, but it's a side-effect of pre-load cleaning.
    # That the data above has the "is_locked" field because it is marked as load_default=False, is the most important part.
    assert [] == errors


def test_description_sanitized(app, identity_simple, submit_request, requests_service):
    """The request description is sanitized as HTML on load."""
    request = submit_request(identity_simple)
    schema = requests_service._wrap_schema(request.type.marshmallow_schema())

    data, errors = schema.load(
        {"description": "<script>alert(1)</script><b>ok</b>"},
        context={"identity": identity_simple, "record": request},
    )

    assert [] == errors
    assert "<script>" not in data["description"]
    assert "<b>ok</b>" in data["description"]
