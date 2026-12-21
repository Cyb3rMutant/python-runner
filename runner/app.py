from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import schedule
from .bot import ai_router, webhook
from .jobs import routes as jobs
from .messages import page as messages_page
from .workflows import penpot


@asynccontextmanager
async def lifespan(app: FastAPI):
    schedule.start()
    yield
    schedule.stop()


app = FastAPI(title="Python Runner", lifespan=lifespan)

# Browser callers (the Penpot plugin) send cross-origin requests with a
# non-simple Content-Type, so the browser preflights them. Tailnet-only,
# so any origin is fine.
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

app.include_router(ai_router.router)
app.include_router(webhook.router)
app.include_router(penpot.router)
app.include_router(schedule.router)
app.include_router(messages_page.router)
# Last: its catch-all /{name} routes would otherwise shadow the ones above.
app.include_router(jobs.router)
