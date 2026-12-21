"""Weekly reminders - was the n8n 'weekly reminders' workflow, plus the
`bot>set` half of the 'a3' workflow.

The schedule lives in the live group's description so the committee can edit
it from WhatsApp. One line per message, `name: day hour; day hour`, e.g.

    jumuah: friday 11
    book: tuesday 10; tuesday 17
    ###
    jumuah: thursday 18

Lines above `###` post to WhatsApp (announcements + general, forwarded to
sisters unless the message is brothers-only), lines below post an Instagram
story. Hours are 24h UK time. Checked hourly from runner/schedule.py.
"""

import os
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import requests

from scripts.img_story.run import run as img_story

from ..clients import github, whatsapp
from ..messages import store

TZ = ZoneInfo("Europe/London")
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]

REPO = "Cyb3rMutant/uwe-timetable"
# Instagram fetches the image itself, so it has to be on the public internet -
# GitHub Pages serves the repo, this app is tailnet-only.
STORY_URL = "https://cyb3rmutant.github.io/uwe-timetable/img/{name}.jpeg"

IG_USER_ID = "17841467957771869"
IG_ACCESS_TOKEN = os.environ.get("IG_ACCESS_TOKEN")
GRAPH_URL = "https://graph.facebook.com/v25.0"


@dataclass
class Slot:
    name: str
    weekday: int  # 0 = monday
    hour: int
    channel: str  # "whatsapp" | "instagram"

    def next_run(self, now: datetime) -> datetime:
        days_ahead = (self.weekday - now.weekday()) % 7
        run = (now + timedelta(days=days_ahead)).replace(hour=self.hour, minute=0, second=0, microsecond=0)
        return run if run > now else run + timedelta(days=7)


def _parse_day(word: str) -> int | None:
    word = word.lower()
    for i, day in enumerate(DAYS):
        if len(word) >= 3 and day.startswith(word):
            return i
    return None


def parse_schedule(description: str) -> tuple[list[Slot], list[str]]:
    """Returns the slots plus any lines that looked like entries but didn't parse."""
    slots, problems = [], []
    channel = "whatsapp"

    for line in description.splitlines():
        line = line.strip()
        if line == "###":
            channel = "instagram"
            continue
        if ":" not in line:
            continue

        name, times = line.split(":", 1)
        name = store.parse_name(name)[0]  # tolerate old 'quran*' style names
        for part in times.split(";"):
            bits = part.split()
            day = _parse_day(bits[0]) if len(bits) == 2 else None
            if day is None or not bits[1].isdigit() or not 0 <= int(bits[1]) <= 23:
                problems.append(f"{line!r}: can't read {part.strip()!r}")
                continue
            slots.append(Slot(name, day, int(bits[1]), channel))

    return slots, problems


def load_schedule() -> tuple[list[Slot], list[str]]:
    return parse_schedule(whatsapp.get_group_description(whatsapp.CHATS["live"]))


def post_whatsapp(msg: store.Message) -> None:
    filename = f"{msg.name}.jpg"
    announcement_id = whatsapp.send_file(whatsapp.CHATS["announcements"], msg.image, "jpg", msg.text, filename)
    whatsapp.send_file(whatsapp.CHATS["general"], msg.image, "jpg", msg.text, filename)
    if not msg.brothers_only:
        whatsapp.to_sisters(announcement_id)


def upload_story_image(msg: store.Message) -> None:
    """Story-sized copy on GitHub Pages for Instagram. Done at bot>set time so
    Pages has finished deploying long before the story is posted."""
    story, _ = img_story(msg.image, mode="fit")
    github.put_file(REPO, f"img/{msg.name}.jpeg", story, f"announcement image - {msg.name}")


def post_instagram(msg: store.Message) -> None:
    if not IG_ACCESS_TOKEN:
        raise ValueError("IG_ACCESS_TOKEN env var must be set")
    auth = {"access_token": IG_ACCESS_TOKEN}

    # Instagram publishing is two steps: create a media container from the
    # public image url, then publish it once Instagram has processed it.
    created = requests.post(
        f"{GRAPH_URL}/{IG_USER_ID}/media",
        params={**auth, "image_url": STORY_URL.format(name=msg.name), "media_type": "STORIES"},
    )
    created.raise_for_status()
    container_id = created.json()["id"]

    for _ in range(12):
        status = requests.get(f"{GRAPH_URL}/{container_id}", params={**auth, "fields": "status_code,status"})
        status.raise_for_status()
        code = status.json().get("status_code")
        if code == "FINISHED":
            break
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"instagram rejected the story: {status.json().get('status')}")
        time.sleep(5)
    else:
        raise RuntimeError("instagram took over a minute to process the story")

    requests.post(
        f"{GRAPH_URL}/{IG_USER_ID}/media_publish", params={**auth, "creation_id": container_id}
    ).raise_for_status()


def run() -> None:
    now = datetime.now(TZ)
    slots, _ = load_schedule()
    due = [s for s in slots if s.weekday == now.weekday() and s.hour == now.hour]

    errors = []
    for slot in due:
        msg = store.get(slot.name)
        try:
            if msg is None:
                raise ValueError("no saved message with that name - save one with bot>set>NAME")
            post_whatsapp(msg) if slot.channel == "whatsapp" else post_instagram(msg)
        except Exception as exc:
            # Keep going so one bad entry doesn't block the rest.
            errors.append(f"{slot.name} ({slot.channel}): {exc}")

    if errors:
        raise RuntimeError("; ".join(errors))


if __name__ == "__main__":
    run()
