"""Monthly prayer timetable - was the n8n 'timetable' workflow.

1. Generate this month's timetable PDF.
2. Commit it to the uwe-timetable repo (what uwe.isoc.link/timetable serves).
3. Post a JPG of it to announcements + general, forward to sisters.
4. Post the PDF and an A3 print version to live.

Scheduled in runner/schedule.py. Run by hand with:
  python -m runner.workflows.timetable
  or POST /schedule/timetable/run
"""

from datetime import date

from scripts.img_a3.run import run as img_a3
from scripts.pdf_jpg.run import run as pdf_jpg
from scripts.timetable.run import run as timetable

from ..clients import github, whatsapp

REPO = "Cyb3rMutant/uwe-timetable"


def run() -> None:
    month = date.today().strftime("%B")

    pdf, _ = timetable()
    jpg, _ = pdf_jpg(pdf)
    a3_pdf, _ = img_a3(jpg)

    github.put_file(REPO, "prayer_time.pdf", pdf, month)

    caption = (
        "السلام عليكم\n"
        f"{month} timetable, you can grab a copy from the prayer room "
        "and find it online at uwe.isoc.link/timetable"
    )
    announcement_id = whatsapp.send_file(whatsapp.CHATS["announcements"], jpg, "jpg", caption, "prayer_time.jpg")
    whatsapp.send_file(whatsapp.CHATS["general"], jpg, "jpg", caption, "prayer_time.jpg")
    whatsapp.to_sisters(announcement_id)

    whatsapp.send_file(whatsapp.CHATS["live"], pdf, "pdf", filename="prayer_time.pdf")
    whatsapp.send_file(whatsapp.CHATS["live"], a3_pdf, "pdf", filename="prayer_time_a3.pdf")


if __name__ == "__main__":
    run()
