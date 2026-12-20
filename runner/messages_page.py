"""GET /messages - read-only view of saved messages and the reminders
schedule parsed from the live group description, to check what will go out."""

from datetime import datetime
from html import escape
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import HTMLResponse

from . import messages
from .workflows import reminders

router = APIRouter()

STYLE = """
body { font-family: system-ui, sans-serif; max-width: 960px; margin: 2rem auto; padding: 0 1rem; }
table { border-collapse: collapse; width: 100%; margin-bottom: 2rem; }
td, th { text-align: left; padding: .4rem .6rem; border-bottom: 1px solid #ddd; vertical-align: top; }
.card { display: flex; gap: 1rem; padding: 1rem 0; border-bottom: 1px solid #ddd; }
.card img { width: 220px; height: auto; border-radius: 6px; }
.caption { white-space: pre-wrap; margin: .5rem 0; }
.muted { color: #777; font-size: .9em; }
.warn { color: #b00; }
.tag { background: #eee; border-radius: 4px; padding: 0 .4rem; font-size: .85em; }
"""


def _fmt(dt: datetime) -> str:
    return dt.strftime("%a %d %b, %H:%M")


@router.get("/messages", response_class=HTMLResponse)
def messages_page():
    saved = {m.name: m for m in messages.all_messages()}
    now = datetime.now(reminders.TZ)

    try:
        slots, problems = reminders.load_schedule()
        schedule_error = None
    except Exception as exc:
        slots, problems, schedule_error = [], [], str(exc)

    rows = []
    for slot in sorted(slots, key=lambda s: s.next_run(now)):
        missing = "" if slot.name in saved else ' <span class="warn">no saved message!</span>'
        rows.append(
            f"<tr><td>{_fmt(slot.next_run(now))}</td><td>{escape(slot.name)}{missing}</td>"
            f"<td>{slot.channel}</td></tr>"
        )

    warnings = [f'<p class="warn">Couldn\'t read the group description: {escape(schedule_error)}</p>'] if schedule_error else []
    warnings += [f'<p class="warn">Skipped {escape(p)}</p>' for p in problems]

    cards = []
    for msg in saved.values():
        when = [f"{reminders.DAYS[s.weekday][:3]} {s.hour:02d}:00 ({s.channel})" for s in slots if s.name == msg.name]
        audience = '<span class="tag">brothers only</span>' if msg.brothers_only else ""
        cards.append(
            f'<div class="card"><img src="/messages/{quote(msg.name)}/image" alt="">'
            f"<div><b>{escape(msg.name)}</b> {audience}"
            f'<div class="caption">{escape(msg.text) or "<i class=muted>no caption</i>"}</div>'
            f'<div class="muted">{escape(", ".join(when) or "not scheduled")} · updated {escape(msg.updated_at)}</div>'
            "</div></div>"
        )

    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Messages</title>
<meta name="viewport" content="width=device-width, initial-scale=1"><style>{STYLE}</style></head><body>
<h1>Upcoming reminders</h1>{"".join(warnings)}
<table><tr><th>Next</th><th>Message</th><th>Channel</th></tr>{"".join(rows) or "<tr><td colspan=3 class=muted>nothing scheduled</td></tr>"}</table>
<h1>Saved messages</h1>{"".join(cards) or '<p class="muted">none yet - reply to an image post with bot&gt;set&gt;NAME</p>'}
</body></html>"""


@router.get("/messages/{name}/image")
def message_image(name: str):
    msg = messages.get(name)
    if msg is None:
        raise HTTPException(status_code=404, detail=f"no message named '{name}'")
    return Response(content=msg.image, media_type="image/jpeg")
