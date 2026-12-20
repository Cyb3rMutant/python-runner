"""Monthly prayer timetable - was the n8n 'timetable' workflow.

1. Generate this month's timetable PDF.
2. Commit it to the uwe-timetable repo (what uwe.isoc.link/timetable serves).
3. Post a JPG of it to announcements + general, forward to sisters.
4. Post the PDF and an A3 print version to live.

Run by hand with: python -m runner.workflows.timetable
"""

import base64
import os
from datetime import date

import requests

from scripts.img_a3.run import run as img_a3
from scripts.pdf_jpg.run import run as pdf_jpg
from scripts.timetable.run import run as timetable

from .. import wa

GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN")
REPO = "Cyb3rMutant/uwe-timetable"
REPO_PATH = "prayer_time.pdf"


def commit_to_github(content: bytes, message: str) -> None:
    url = f"https://api.github.com/repos/{REPO}/contents/{REPO_PATH}"
    headers = {"Authorization": f"Bearer {GITHUB_TOKEN}", "Accept": "application/vnd.github+json"}

    existing = requests.get(url, headers=headers)
    sha = existing.json()["sha"] if existing.ok else None

    requests.put(
        url,
        headers=headers,
        json={"message": message, "content": base64.b64encode(content).decode(), "sha": sha},
    ).raise_for_status()


def run() -> None:
    month = date.today().strftime("%B")

    pdf, _ = timetable()
    jpg, _ = pdf_jpg(pdf)
    a3_pdf, _ = img_a3(jpg)

    commit_to_github(pdf, month)

    caption = (
        "السلام عليكم\n"
        f"{month} timetable, you can grab a copy from the prayer room "
        "and find it online at uwe.isoc.link/timetable"
    )
    announcement_id = wa.send_file(wa.CHATS["announcements"], jpg, "jpg", caption, "prayer_time.jpg")
    wa.send_file(wa.CHATS["general"], jpg, "jpg", caption, "prayer_time.jpg")
    wa.to_sisters(announcement_id)

    wa.send_file(wa.CHATS["live"], pdf, "pdf", filename="prayer_time.pdf")
    wa.send_file(wa.CHATS["live"], a3_pdf, "pdf", filename="prayer_time_a3.pdf")


if __name__ == "__main__":
    run()
