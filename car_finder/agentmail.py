"""AgentMail REST client (https://docs.agentmail.to)."""

import logging
from dataclasses import dataclass

import requests

logger = logging.getLogger(__name__)

BASE_URL = "https://api.agentmail.to/v0"
_PAGE_SIZE = 50
_TIMEOUT = 30  # seconds


class AgentMailError(RuntimeError):
    """AgentMail API returned an error response."""


@dataclass(frozen=True)
class MailMessage:
    message_id: str
    timestamp: str  # ISO datetime as returned by the API
    sender: str
    subject: str


class AgentMailClient:
    """Minimal client: list otomoto-sent messages and fetch a message's text body."""

    def __init__(
        self,
        api_key: str,
        inbox_id: str,
        session: requests.Session | None = None,
        timeout: float = _TIMEOUT,
    ):
        self._inbox_id = inbox_id
        self._timeout = timeout
        self._session = session if session is not None else requests.Session()
        self._session.headers["Authorization"] = f"Bearer {api_key}"

    def list_otomoto_messages(self, after: str | None = None) -> list[MailMessage]:
        """All otomoto-sent messages newer than `after`, oldest first.

        Paginates through every page via next_page_token.
        """
        url = f"{BASE_URL}/inboxes/{self._inbox_id}/messages"
        params: dict = {"from": "otomoto", "ascending": "true", "limit": _PAGE_SIZE}
        if after is not None:
            params["after"] = after
        messages: list[MailMessage] = []
        while True:
            response = self._session.get(url, params=params, timeout=self._timeout)
            if response.status_code != 200:
                raise AgentMailError(
                    f"list messages failed: HTTP {response.status_code}: {response.text[:200]}"
                )
            data = response.json()
            for item in data.get("messages", []):
                messages.append(
                    MailMessage(
                        message_id=item["message_id"],
                        timestamp=item["timestamp"],
                        sender=item.get("from", ""),
                        subject=item.get("subject", ""),
                    )
                )
            page_token = data.get("next_page_token")
            if not page_token:
                return messages
            params["page_token"] = page_token

    def get_message_text(self, message_id: str) -> str | None:
        """Plain text body of a message; None when the mail has no text part."""
        url = f"{BASE_URL}/inboxes/{self._inbox_id}/messages/{message_id}"
        response = self._session.get(url, timeout=self._timeout)
        if response.status_code != 200:
            raise AgentMailError(
                f"get message {message_id} failed: HTTP {response.status_code}: {response.text[:200]}"
            )
        data = response.json()
        return data.get("text") or data.get("extracted_text") or None
