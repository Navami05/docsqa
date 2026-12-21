import os
import re

import httpx

BASE_URL = os.getenv("API_URL", "http://127.0.0.1:8000")


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def cited_numbers(text: str) -> set[int]:
    """Find citation markers like [1] or [2, 3] in an answer."""
    numbers: set[int] = set()
    for group in re.findall(r"\[(\d+(?:\s*,\s*\d+)*)\]", text):
        numbers.update(int(n) for n in re.split(r"\s*,\s*", group))
    return numbers


class ApiClient:
    def __init__(self, base_url: str = BASE_URL, token: str | None = None, transport=None):
        self.base_url = base_url
        self.token = token
        self._transport = transport

    def _request(self, method: str, path: str, **kwargs):
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        try:
            with httpx.Client(
                base_url=self.base_url, timeout=90, transport=self._transport
            ) as http:
                r = http.request(method, path, headers=headers, **kwargs)
        except httpx.RequestError:
            raise ApiError(0, "Cannot reach the server. Is the API running?")

        if r.status_code >= 400:
            try:
                detail = r.json().get("detail", r.text)
            except ValueError:
                detail = r.text
            if isinstance(detail, list):  # FastAPI validation errors
                detail = "; ".join(str(d.get("msg", d)) for d in detail)
            raise ApiError(r.status_code, str(detail))
        if r.status_code == 204:
            return None
        return r.json()

    # auth
    def register(self, username: str, password: str, invite_code: str = ""):
        return self._request(
            "POST",
            "/auth/register",
            json={"username": username, "password": password, "invite_code": invite_code},
        )

    def login(self, username: str, password: str) -> str:
        data = self._request(
            "POST", "/auth/login", data={"username": username, "password": password}
        )
        return data["access_token"]

    # documents
    def list_documents(self):
        return self._request("GET", "/documents")

    def upload_document(self, filename: str, content: bytes, content_type: str):
        return self._request(
            "POST", "/documents", files={"file": (filename, content, content_type)}
        )

    def delete_document(self, doc_id: int):
        return self._request("DELETE", f"/documents/{doc_id}")

    # conversations
    def list_conversations(self):
        return self._request("GET", "/conversations")

    def create_conversation(self, document_id: int | None = None):
        return self._request("POST", "/conversations", json={"document_id": document_id})

    def get_conversation(self, conv_id: int):
        return self._request("GET", f"/conversations/{conv_id}")

    def delete_conversation(self, conv_id: int):
        return self._request("DELETE", f"/conversations/{conv_id}")

    def send_message(self, conv_id: int, content: str):
        return self._request(
            "POST", f"/conversations/{conv_id}/messages", json={"content": content}
        )