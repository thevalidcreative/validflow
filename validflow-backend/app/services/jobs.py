"""Long tasks that report progress and can be cancelled."""

import logging
import threading
import uuid
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from app.services.store import explain

log = logging.getLogger(__name__)
KEEP = 20


@dataclass
class Job:
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    status: str = "running"
    done: int = 0
    total: int | None = None
    result: Any = None
    error: str | None = None
    cancelled: threading.Event = field(default_factory=threading.Event)

    def view(self) -> dict[str, Any]:
        return {k: getattr(self, k) for k in ("id", "status", "done", "total", "result", "error")}


_jobs: OrderedDict[str, Job] = OrderedDict()
_lock = threading.Lock()


def start(work: Callable[[Job], Any]) -> Job:
    job = Job()

    def run() -> None:
        try:
            job.result = work(job)
            job.status = "cancelled" if job.cancelled.is_set() else "done"
        except Exception as e:
            log.exception("Job failed")
            job.error, job.status = explain(e), "failed"

    with _lock:
        _jobs[job.id] = job
        for old in [j for j in _jobs.values() if j.status != "running"][:-KEEP]:
            del _jobs[old.id]
    threading.Thread(target=run, name=f"job-{job.id[:6]}", daemon=True).start()
    return job


def get(job_id: str) -> Job | None:
    return _jobs.get(job_id)
