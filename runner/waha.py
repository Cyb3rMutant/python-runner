import requests
from fastapi import APIRouter, Request

from . import wa
from .ai_router import IMAGE_REQUIRED, JOB_TOOLS, decide_what_to_call
from .registry import JOBS

router = APIRouter()

TARGET_GROUP = wa.CHATS["live"]


def _link_caption(function_name: str, meta: dict) -> str | None:
    short_url = meta.get("short_url")
    if not short_url:
        return None
    long_url = meta.get("long_url")

    if function_name == "get_link":
        return f"{short_url}\nPoints to: {long_url}"
    if meta.get("old_url"):
        return f"Updated {short_url}\nOld: {meta['old_url']}\nNew: {long_url}"
    return f"Created {short_url}\nPoints to: {long_url}"


def _format_confidence(confidence: float | None) -> str:
    if confidence is None:
        return "Confidence: unknown"
    return f"Confidence: {confidence:.0%}"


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

    # Easter egg - answered directly, never reaches the model.
    if text.lower() == "kys":
        wa.send_text(chat_id, "yes master")
        return {"status": "ok"}

    media = payload.get("media") if payload.get("hasMedia") else None
    image_attached = bool(media and media.get("url"))

    decision = decide_what_to_call(text)
    print(decision)
    conf = _format_confidence(decision["confidence"])

    function_name = decision["function"]
    if function_name not in JOB_TOOLS:
        reason = decision["reason"] or f"unknown function {function_name!r}"
        wa.send_text(chat_id, f"Sorry, I couldn't do that - {reason}.\n{conf}")
        return {"status": "ok"}

    if function_name in IMAGE_REQUIRED and not image_attached:
        wa.send_text(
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
        wa.send_text(chat_id, f"Failed: {function_name} errored - {exc}\n{conf}")
        return {"status": "ok"}

    content, file_type, meta = result if len(result) == 3 else (*result, {})

    wa.send_file(chat_id, content, file_type, caption=_link_caption(function_name, meta))
    if meta.get("short_url"):
        # Separate message so it's easy to long-press copy / forward.
        wa.send_text(chat_id, meta["short_url"])
    wa.send_text(chat_id, f"Done: {function_name}\n{conf}")

    return {"status": "ok"}
