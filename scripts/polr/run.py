"""Short link manager for uwe.isoc.link, using the ISoc.link v2 API
(https://uwe.isoc.link/api/docs). Every action returns a black & white QR
code for the short link, plus meta with `short_url`, `long_url`, and either
`old_url` (when an existing link was repointed) or `clicks` (on lookup).
"""

import os
from typing import Any

import requests

from scripts.qr_style.run import run as generate_styled_qr

API_URL = "https://uwe.isoc.link/api/v2/action"

API_KEY = os.environ.get("POLR_API_KEY")


class PolrError(Exception):
    def __init__(self, status: int, error_code: str, message: str):
        super().__init__(f"{message} ({error_code})")
        self.status = status
        self.error_code = error_code


def _call(method: str, action: str, params: dict | None = None, json: dict | None = None) -> Any:
    """The key goes in the body, never the query string, to keep it out of
    access logs - the API accepts it there on every non-GET endpoint."""
    if not API_KEY:
        raise ValueError("POLR_API_KEY env var must be set")

    params = {"response_type": "json", **(params or {})}
    if json is not None:
        resp = requests.request(method, f"{API_URL}/{action}", params=params, json={**json, "key": API_KEY})
    else:
        resp = requests.request(method, f"{API_URL}/{action}", params=params, data={"key": API_KEY})

    if not resp.ok:
        try:
            body = resp.json()
        except ValueError:
            body = {}
        # The framework's own rate limit answers {"message": ...} instead of
        # the usual {error_code, error} envelope.
        # Some failures are an HTML error page - don't dump that into chat.
        message = body.get("error") or body.get("message") or f"HTTP {resp.status_code} from the link shortener"
        raise PolrError(resp.status_code, body.get("error_code", f"HTTP_{resp.status_code}"), message)
    return resp.json()["result"]


def lookup(ending: str) -> dict | None:
    """{long_url, clicks, ...}, or None if the ending doesn't exist."""
    try:
        return _call("POST", "lookup", params={"url_ending": ending})
    except PolrError as exc:
        if exc.status == 404:
            return None
        # Despite the docs promising a 404, a missing ending currently 500s
        # with an HTML page. Confirm with check_ending rather than treating
        # every 500 as "doesn't exist" and masking real outages.
        if exc.status == 500 and _call("POST", "check_ending", params={"url_ending": ending})["available"]:
            return None
        raise


def shorten(url: str, ending: str) -> str:
    # With a custom_ending this always creates a new link, even if the URL is
    # already shortened elsewhere (dedupe only applies to generated endings).
    return _call("POST", "shorten", params={"url": url, "custom_ending": ending})


def update(ending: str, url: str) -> str:
    try:
        return _call("PATCH", "update", json={"url_ending": ending, "long_url": url})["short_url"]
    except PolrError as exc:
        if exc.error_code == "ACCESS_DENIED":
            raise ValueError(
                f"'{ending}' was made by someone else, and POLR_API_KEY can only edit its own links - "
                "use an admin's key to edit any link"
            ) from exc
        raise


def run(
    file: bytes | None = None,
    *,
    action: str = "get",
    ending: str | None = None,
    url: str | None = None,
):
    if not ending:
        raise ValueError("`ending` is required")

    existing = lookup(ending)
    meta = {}

    if action == "set":
        if not url:
            raise ValueError("`url` is required for action=set")
        if existing is None:
            short_url = shorten(url, ending)
        else:
            short_url = update(ending, url)
            meta["old_url"] = existing["long_url"]
        long_url = url

    elif action == "get":
        if existing is None:
            raise ValueError(f"'{ending}' does not exist")
        # The API builds short urls from the ISoc's primary hostname; lookup
        # doesn't return one, so build it the same way the old code did.
        short_url = f"https://uwe.isoc.link/{ending}"
        long_url = existing["long_url"]
        meta["clicks"] = str(existing.get("clicks", 0))

    else:
        raise ValueError(f"unknown action: {action!r} (expected set|get)")

    png_bytes, file_type = generate_styled_qr(data=short_url)
    return png_bytes, file_type, {"short_url": short_url, "long_url": long_url, **meta}
