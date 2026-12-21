"""Every scheduled workflow, in one place.

Each entry is (workflow function, cron trigger, misfire grace in seconds -
how late a run may still start if the app was down/restarting at the exact
minute). Times are UK local, so they follow GMT/BST automatically. Started/stopped with the app in app.py.

  GET  /schedule              -> each job and when it next runs
  POST /schedule/{name}/run   -> run a job right now (for testing)
"""

import traceback

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi import APIRouter, HTTPException

from .clients import whatsapp
from .workflows import reminders, timetable

TZ = "Europe/London"

SCHEDULE = {
    # 00:00 on the 1st of every month
    "timetable": (timetable.run, CronTrigger(day=1, hour=0, minute=0, timezone=TZ), 3600),
    # Top of every hour; posts whatever the live group description says is
    # due this hour. Short grace - a late run would check the wrong hour.
    "reminders": (reminders.run, CronTrigger(minute=0, timezone=TZ), 300),
}

router = APIRouter()
scheduler = BackgroundScheduler(timezone=TZ)


def _run(name: str) -> None:
    """Runs a workflow, reporting any failure to the staging group so a
    broken scheduled job doesn't fail silently."""
    func = SCHEDULE[name][0]
    try:
        func()
    except Exception:
        tb = traceback.format_exc()
        print(f"[schedule] {name} failed:\n{tb}")
        try:
            whatsapp.send_text(whatsapp.CHATS["staging"], f"Scheduled job '{name}' failed:\n{tb[-1500:]}")
        except Exception as exc:
            print(f"[schedule] couldn't report failure: {exc}")
        raise


def start() -> None:
    for name, (_, trigger, grace) in SCHEDULE.items():
        scheduler.add_job(_run, trigger, args=[name], id=name, misfire_grace_time=grace)
    scheduler.start()


def stop() -> None:
    scheduler.shutdown(wait=False)


@router.get("/schedule")
def list_schedule():
    return {
        job.id: {"next_run": job.next_run_time.isoformat() if job.next_run_time else None}
        for job in scheduler.get_jobs()
    }


@router.post("/schedule/{name}/run")
def run_now(name: str):
    if name not in SCHEDULE:
        raise HTTPException(status_code=404, detail=f"no scheduled job named '{name}'")
    try:
        _run(name)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return {"status": "ok"}
