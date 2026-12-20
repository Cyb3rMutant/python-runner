"""Minimal GitHub contents API client - create-or-update a file in one call."""

import base64
import os

import requests

GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN")
API = "https://api.github.com/repos"


def put_file(repo: str, path: str, content: bytes, message: str) -> None:
    """Creates `path` in `repo`, or overwrites it if it already exists."""
    if not GITHUB_TOKEN:
        raise ValueError("GITHUB_TOKEN env var must be set")

    url = f"{API}/{repo}/contents/{path}"
    headers = {"Authorization": f"Bearer {GITHUB_TOKEN}", "Accept": "application/vnd.github+json"}

    # Overwriting needs the current file's sha; a 404 just means it's new.
    existing = requests.get(url, headers=headers)
    if existing.status_code not in (200, 404):
        existing.raise_for_status()
    sha = existing.json()["sha"] if existing.ok else None

    body = {"message": message, "content": base64.b64encode(content).decode()}
    if sha:
        body["sha"] = sha
    requests.put(url, headers=headers, json=body).raise_for_status()
