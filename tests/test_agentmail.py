"""Tests for the AgentMail client, with a fake HTTP session (no network)."""

import pytest

from car_finder.agentmail import AgentMailClient, AgentMailError


class FakeResponse:
    def __init__(self, payload=None, status_code=200):
        self._payload = payload
        self.status_code = status_code
        self.text = str(payload)

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, pages):
        self.headers = {}
        self._pages = iter(pages)
        self.requests = []

    def get(self, url, params=None, timeout=None):
        self.requests.append((url, dict(params or {})))
        page = next(self._pages)
        return page if isinstance(page, FakeResponse) else FakeResponse(payload=page)


def _msg(message_id: str, timestamp: str) -> dict:
    return {"message_id": message_id, "timestamp": timestamp, "from": "Otomoto <x@updates.otomoto.pl>", "subject": "s"}


def make_client(session) -> AgentMailClient:
    return AgentMailClient("test-key", "inbox-1", session=session)


def test_list_paginates_and_sends_expected_params():
    page1 = {"messages": [_msg("m1", "2026-12-24T10:00:00Z")], "next_page_token": "tok"}
    page2 = {"messages": [_msg("m2", "2026-12-25T10:00:00Z")]}
    session = FakeSession([page1, page2])
    messages = make_client(session).list_otomoto_messages(after="2026-12-24T09:00:00Z")

    assert [m.message_id for m in messages] == ["m1", "m2"]
    url, params = session.requests[0]
    assert url == "https://api.agentmail.to/v0/inboxes/inbox-1/messages"
    assert params["from"] == "otomoto"
    assert params["ascending"] == "true"
    assert params["after"] == "2026-12-24T09:00:00Z"
    assert session.requests[1][1]["page_token"] == "tok"


def test_list_without_after_omits_param():
    session = FakeSession([{"messages": []}])
    make_client(session).list_otomoto_messages()
    assert "after" not in session.requests[0][1]


def test_authorization_header_set_on_session():
    session = FakeSession([{"messages": []}])
    make_client(session)
    assert session.headers["Authorization"] == "Bearer test-key"


def test_list_http_error_raises():
    session = FakeSession([FakeResponse(status_code=401, payload={"message": "unauthorized"})])
    with pytest.raises(AgentMailError):
        make_client(session).list_otomoto_messages()


def test_get_message_text_prefers_text_over_extracted():
    session = FakeSession([FakeResponse(payload={"text": "BODY", "extracted_text": "EXTRACTED"})])
    assert make_client(session).get_message_text("m1") == "BODY"


def test_get_message_text_falls_back_to_extracted():
    session = FakeSession([FakeResponse(payload={"extracted_text": "EXTRACTED"})])
    assert make_client(session).get_message_text("m1") == "EXTRACTED"


def test_get_message_text_none_when_html_only():
    session = FakeSession([FakeResponse(payload={"html": "<p>x</p>"})])
    assert make_client(session).get_message_text("m1") is None


def test_get_message_http_error_raises():
    session = FakeSession([FakeResponse(status_code=404, payload={"message": "nope"})])
    with pytest.raises(AgentMailError):
        make_client(session).get_message_text("m1")
