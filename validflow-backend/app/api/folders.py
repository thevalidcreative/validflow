from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.models import Rule, WatchedFolder
from app.runtime import watcher
from app.schemas import FolderIn
from app.services import scope
from app.services.watcher import folder_path

router = APIRouter(prefix="/folders", tags=["folders"])


def view(f: WatchedFolder) -> dict[str, Any]:
    return {
        "id": f.id, "path": f.path, "name": folder_path(f).name, "recursive": f.recursive,
        "enabled": f.enabled, "sweep_minutes": f.sweep_minutes,
        "exists": folder_path(f).is_dir(),
    }  # fmt: skip


def _check(db: Session, data: FolderIn, own_id: int | None = None) -> None:
    candidate = WatchedFolder(path=data.path)
    path = folder_path(candidate)
    for other in db.scalars(select(WatchedFolder)):
        if other.id != own_id and folder_path(other) == path:
            raise HTTPException(409, "That folder is already watched")
        if other.id == own_id and other.path == data.path:
            return  # unchanged, so let a folder on an unplugged drive be edited
    if not path.is_dir():
        raise HTTPException(422, "That folder can't be found")
    if problem := scope.problem_with(path):
        raise HTTPException(422, problem)


@router.get("")
def list_folders(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [view(f) for f in db.scalars(select(WatchedFolder).order_by(WatchedFolder.id))]


@router.post("", status_code=201)
def add_folder(data: FolderIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    _check(db, data)
    folder = WatchedFolder(**data.model_dump())
    db.add(folder)
    db.commit()
    watcher.reload()
    return view(folder)


@router.put("/{folder_id}")
def edit_folder(folder_id: int, data: FolderIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    folder = db.get(WatchedFolder, folder_id)
    if not folder:
        raise HTTPException(404, "That folder is no longer in the list")
    _check(db, data, folder_id)
    for key, value in data.model_dump().items():
        setattr(folder, key, value)
    db.commit()
    watcher.reload()
    return view(folder)


@router.delete("/{folder_id}", status_code=204)
def remove_folder(folder_id: int, db: Session = Depends(get_db)) -> None:
    folder = db.get(WatchedFolder, folder_id)
    if not folder:
        raise HTTPException(404, "That folder is no longer in the list")
    only_here = [r.name for r in db.scalars(select(Rule)) if r.folder_ids == [folder_id]]
    if only_here:
        # Dropping the id would quietly widen or break those rules.
        raise HTTPException(
            409, f"These rules only use this folder: {', '.join(only_here)}. Change them first"
        )
    for rule in db.scalars(select(Rule)):
        if rule.folder_ids and folder_id in rule.folder_ids:
            rule.folder_ids = [i for i in rule.folder_ids if i != folder_id]
    db.delete(folder)
    db.commit()
    watcher.reload()
