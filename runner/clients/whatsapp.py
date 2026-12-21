"""Thin WAHA (WhatsApp HTTP API) client shared by the webhook and workflows."""

import base64
import os

import requests

from ..jobs.media_types import MEDIA_TYPES

WAHA_URL = "https://waha.yzd.uk"
WAHA_SESSION = "default"
WAHA_API_KEY = os.environ.get("WAHA_API_KEY")

# Replaces n8n's "chats" data table - five rows that never change at runtime.
CHATS = {
    "live": "120363429725042048@g.us",
    "staging": "120363404740054418@g.us",
    "general": "120363143741118051@g.us",
    "announcements": "120363165693633628@g.us",
    "sisters": "120363410549410539@g.us",
}


def _headers() -> dict:
    headers = {"Content-Type": "application/json"}
    if WAHA_API_KEY:
        headers["X-Api-Key"] = WAHA_API_KEY
    return headers


def _post(endpoint: str, body: dict) -> dict:
    resp = requests.post(
        f"{WAHA_URL}/api/{endpoint}",
        json={"session": WAHA_SESSION, **body},
        headers=_headers(),
    )
    resp.raise_for_status()
    return resp.json() if resp.content else {}


def get_group_description(chat_id: str) -> str:
    resp = requests.get(f"{WAHA_URL}/api/{WAHA_SESSION}/groups/{chat_id}", headers=_headers())
    resp.raise_for_status()
    group = resp.json()
    # WEBJS nests it under groupMetadata (what the n8n workflow read); other
    # engines return it at the top level.
    return (group.get("groupMetadata") or group).get("desc") or ""


def download_media(url: str) -> bytes:
    resp = requests.get(url, headers=_headers())
    resp.raise_for_status()
    return resp.content


def _message_id(sent: dict) -> str:
    # WAHA returns the id as a string or as {"_serialized": ...} depending on engine.
    msg_id = sent.get("id")
    return msg_id.get("_serialized") if isinstance(msg_id, dict) else msg_id


def send_text(chat_id: str, text: str) -> str:
    return _message_id(_post("sendText", {"chatId": chat_id, "text": text}))


def send_file(
    chat_id: str,
    content: bytes,
    file_type: str,
    caption: str | None = None,
    filename: str | None = None,
) -> str:
    """Images go via sendImage (shown inline), everything else via sendFile."""
    mimetype = MEDIA_TYPES.get(file_type, "application/octet-stream")
    body = {
        "chatId": chat_id,
        "file": {
            "mimetype": mimetype,
            "filename": filename or f"result.{file_type}",
            "data": base64.b64encode(content).decode(),
        },
    }
    if caption:
        body["caption"] = caption
    endpoint = "sendImage" if mimetype.startswith("image/") else "sendFile"
    return _message_id(_post(endpoint, body))


def forward(chat_id: str, message_id: str) -> str:
    return _message_id(_post("forwardMessage", {"chatId": chat_id, "messageId": message_id}))


def to_sisters(message_id: str) -> None:
    """Was the 'to sisters' sub-workflow."""
    forward(CHATS["sisters"], message_id)
    send_text(CHATS["sisters"], "to sisters pls ^^")
