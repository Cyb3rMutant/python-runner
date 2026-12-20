"""One-off: import n8n's isoc_messages data table export into the SQLite store.

    python -m runner.import_n8n_messages n8n-export/isoc_messages.csv [--upload-stories]

'quran*'-style rows become 'quran' with brothers_only set. Where both 'quran'
and 'quran*' exist, the most recently updated one wins. --upload-stories
re-pushes every story image to GitHub under the new names (needs GITHUB_TOKEN).
"""

import base64
import csv
import sys

from . import messages
from .workflows import reminders


def main(path: str, upload_stories: bool) -> None:
    csv.field_size_limit(sys.maxsize)  # images are base64 in a column
    with open(path, encoding="utf-8-sig") as f:
        rows = sorted(csv.DictReader(f), key=lambda r: r["updatedAt"])

    for row in rows:  # oldest first, so newer duplicates overwrite older ones
        name, brothers_only = messages.parse_name(row["name"])
        messages.save(name, row["text"] or "", base64.b64decode(row["image"]), brothers_only, row["updatedAt"])
        print(f"{row['name']!r:>10} -> {name!r}{' (brothers only)' if brothers_only else ''}  {row['updatedAt']}")

    if upload_stories:
        for msg in messages.all_messages():
            reminders.upload_story_image(msg)
            print(f"uploaded img/{msg.name}.jpeg")


if __name__ == "__main__":
    main(sys.argv[1], "--upload-stories" in sys.argv)
