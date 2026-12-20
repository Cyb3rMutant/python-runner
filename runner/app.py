from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import ai_router, jobs, waha
from .workflows import penpot

app = FastAPI(title="Python Runner")

# Browser callers (the Penpot plugin) send cross-origin requests with a
# non-simple Content-Type, so the browser preflights them. Tailnet-only,
# so any origin is fine.
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

app.include_router(ai_router.router)
app.include_router(waha.router)
app.include_router(penpot.router)
app.include_router(jobs.router)
