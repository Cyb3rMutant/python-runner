import requests
from fastapi import APIRouter, Request

from ..clients import whatsapp
from ..jobs.registry import JOBS
from ..messages import store
from ..workflows import reminders
from .ai_router import IMAGE_REQUIRED, JOB_TOOLS, decide_what_to_call

router = APIRouter()

TARGET_GROUP = whatsapp.CHATS["live"]


def _link_caption(function_name: str, meta: dict) -> str | None:
    short_url = meta.get("short_url")
    if not short_url:
        return None
    long_url = meta.get("long_url")

    if function_name == "get_link":
        clicks = f"\nClicks: {meta['clicks']}" if meta.get("clicks") else ""
        return f"{short_url}\nPoints to: {long_url}{clicks}"
    if meta.get("old_url"):
        return f"Updated {short_url}\nOld: {meta['old_url']}\nNew: {long_url}"
    return f"Created {short_url}\nPoints to: {long_url}"


def _format_confidence(confidence: float | None) -> str:
    if confidence is None:
        return "Confidence: unknown"
    return f"Confidence: {confidence:.0%}"


def _handle_set(chat_id: str, raw_name: str, reply: dict | None) -> None:
    """bot>set>NAME, sent as a reply to an image post: saves that image and
    caption as message NAME for weekly reminders. NAME* = brothers-only."""
    name, brothers_only = store.parse_name(raw_name)
    reply = reply or {}
    media_url = (reply.get("media") or {}).get("url")
    if not name or not media_url:
        whatsapp.send_text(chat_id, "Reply to an image post with bot>set>NAME (NAME* for brothers only).")
        return

    # WEBJS keeps the caption in _data.caption; for a captionless image its
    # `body` is the base64 thumbnail, so never fall back to body there. Other
    # engines have no _data and put the caption in body.
    if "_data" in reply:
        caption = (reply["_data"] or {}).get("caption") or ""
    else:
        caption = reply.get("body") or ""
    try:
        msg = store.Message(name, caption, whatsapp.download_media(media_url), brothers_only, "")
        store.save(msg.name, msg.text, msg.image, msg.brothers_only)
    except Exception as exc:
        whatsapp.send_text(chat_id, f"Failed: couldn't save '{name}' - {exc}")
        return

    try:
        reminders.upload_story_image(msg)
        story_note = "story image uploaded"
    except Exception as exc:
        story_note = f"story image upload failed - {exc}"

    audience = "brothers only" if brothers_only else "forwarded to sisters"
    whatsapp.send_text(
        chat_id,
        f"Saved '{name}' ({audience}), {story_note}.\nCheck it at https://runner.yzd.uk/messages",
    )


@router.post("/webhook/waha")
async def waha_webhook(request: Request):
    data = await request.json()

    # Only process incoming messages
    if data.get("event") != "message.any":
        return {"status": "ignored"}

    payload = data.get("payload", {})

    body = payload.get("body") or ""
    chat_id = payload.get("_data", {}).get("id", {}).get("remote")

    if chat_id != TARGET_GROUP:
        return {"status": "ignored"}

    print("Message:", body)

    if not body.startswith("bot>"):
        return {"status": "ignored"}

    text = body[len("bot>") :].strip()

    if text.lower().startswith("set>"):
        _handle_set(chat_id, text[len("set>") :], payload.get("replyTo"))
        return {"status": "ok"}

    # Easter egg - answered directly, never reaches the model.
    if text.lower() == "kys":
        whatsapp.send_text(chat_id, "yes master")
        return {"status": "ok"}

    media = payload.get("media") if payload.get("hasMedia") else None
    image_attached = bool(media and media.get("url"))

    decision = decide_what_to_call(text)
    print(decision)
    conf = _format_confidence(decision["confidence"])

    function_name = decision["function"]
    if function_name not in JOB_TOOLS:
        reason = decision["reason"] or f"unknown function {function_name!r}"
        whatsapp.send_text(chat_id, f"Sorry, I couldn't do that - {reason}.\n{conf}")
        return {"status": "ok"}

    if function_name in IMAGE_REQUIRED and not image_attached:
        whatsapp.send_text(
            chat_id,
            f"Failed: {function_name} needs an image - attach one with your bot> request.\n{conf}",
        )
        return {"status": "ok"}

    file_bytes = None
    if media and media.get("url"):
        image_resp = requests.get(media["url"])
        image_resp.raise_for_status()
        file_bytes = image_resp.content

    job_name, fixed_args = JOB_TOOLS[function_name]
    try:
        result = JOBS[job_name](file_bytes, **fixed_args, **decision["arguments"])
    except Exception as exc:
        print(exc)
        whatsapp.send_text(chat_id, f"Failed: {function_name} errored - {exc}\n{conf}")
        return {"status": "ok"}

    content, file_type, meta = result if len(result) == 3 else (*result, {})

    whatsapp.send_file(chat_id, content, file_type, caption=_link_caption(function_name, meta))
    if meta.get("short_url"):
        # Separate message so it's easy to long-press copy / forward.
        whatsapp.send_text(chat_id, meta["short_url"])
    whatsapp.send_text(chat_id, f"Done: {function_name}\n{conf}")

    return {"status": "ok"}
