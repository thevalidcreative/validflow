import os
from pathlib import Path

from fastapi import HTTPException

from app.services import scope
from app.services.organiser import Outcome


def scan_folder(raw: str) -> Path:
    path = Path(os.path.expanduser(raw.strip()))
    if not path.is_absolute() or not path.is_dir():
        raise HTTPException(404, "That folder can't be found")
    if problem := scope.problem_with(path):
        raise HTTPException(422, problem)
    return path


def outcome_view(o: Outcome) -> dict[str, object]:
    return {"done": o.done, "failed": o.failed, "messages": (o.messages or [])[:50]}
