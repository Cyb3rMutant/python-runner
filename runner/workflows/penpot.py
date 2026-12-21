"""Penpot poster export - was the n8n 'penpot' workflow.

The Penpot plugin (projects/penpot-plugin) POSTs the selected board as
raw PNG bytes, with the board name as a `boardName` query param. It goes
to live as-is (for people) and as an A3 PDF (for printing on walls).
"""

from fastapi import APIRouter, HTTPException, Request
from starlette.datastructures import UploadFile

from scripts.img_a3.run import run as img_a3

from ..clients import whatsapp

router = APIRouter()


async def _read_upload(request: Request) -> bytes:
    """Accepts either a multipart upload (any field name) or a raw body."""
    if request.headers.get("content-type", "").startswith("multipart/form-data"):
        form = await request.form()
        for _, value in form.multi_items():
            if isinstance(value, UploadFile):
                return await value.read()
        raise HTTPException(status_code=400, detail="no file in form")
    return await request.body()


@router.post("/webhook/penpot")
async def penpot_webhook(request: Request, boardName: str = ""):
    png = await _read_upload(request)
    if not png:
        raise HTTPException(status_code=400, detail="empty body")

    a3_pdf, _ = img_a3(png)

    name = boardName.strip() or "poster"
    whatsapp.send_file(whatsapp.CHATS["live"], png, "png", filename=f"{name}.png")
    whatsapp.send_file(whatsapp.CHATS["live"], a3_pdf, "pdf", filename=f"{name} A3.pdf")

    return {"status": "ok"}
