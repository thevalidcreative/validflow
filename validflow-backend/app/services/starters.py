"""Ready-made rules. Each opens in the rule builder, where it can be checked first."""

import sys
from typing import Any

VIDEOS = "~/Movies" if sys.platform == "darwin" else "~/Videos"


def _rule(
    key: str, name: str, about: str, items: list[dict[str, Any]], actions: list[dict[str, Any]]
) -> dict[str, Any]:
    return {
        "key": key,
        "about": about,
        "rule": {
            "name": name, "enabled": True, "stop_on_match": True, "folder_ids": None,
            "conditions": {"match": "all", "items": items}, "actions": actions,
        },
    }  # fmt: skip


def _is(field: str, *values: str) -> dict[str, Any]:
    return {"field": field, "op": "in", "value": list(values)}


def _any(*items: dict[str, Any]) -> dict[str, Any]:
    return {"match": "any", "items": list(items)}


def _has(field: str, value: str) -> dict[str, Any]:
    return {"field": field, "op": "contains", "value": value}


def _move(to: str) -> dict[str, Any]:
    return {"type": "move", "to": to}


STARTERS = [
    _rule("screenshots", "Screenshots", "Screenshots go to their own folder, by month",
          [_is("kind", "image"),
           _any(_has("name", "screenshot"), _has("name", "screen shot"),
                _has("name", "schermafbeelding"), _has("name", "bildschirmfoto"),
                _has("name", "captura de pantalla"))],
          [_move("~/Pictures/Screenshots/{modified:%Y-%m}")]),
    _rule("invoices", "Invoices and receipts", "PDFs that mention an invoice or receipt, by year",
          [_is("extension", "pdf"),
           _any(_has("name", "invoice"), _has("name", "receipt"),
                _has("content", "invoice"), _has("content", "receipt"))],
          [_move("~/Documents/Invoices/{modified:%Y}")]),
    _rule("photos", "Photos by month", "Pictures go into a folder for each month",
          [_is("extension", "jpg", "jpeg", "heic", "png", "webp", "raw", "dng")],
          [_move("~/Pictures/{modified:%Y}/{modified:%m}")]),
    _rule("installers", "Old installers", "Installers unchanged for 30 days go to the bin",
          [_is("kind", "installer"), {"field": "age", "op": "at_least", "value": 30}],
          [{"type": "bin"}]),
    _rule("documents", "Documents", "Office files, PDFs and notes go to Documents",
          [_is("kind", "document", "spreadsheet", "presentation")],
          [_move("~/Documents/Sorted/{kind}")]),
    _rule("music", "Music", "Audio files go to Music",
          [_is("kind", "audio")], [_move("~/Music/Downloads")]),
    _rule("videos", "Videos", "Video files go to Videos",
          [_is("kind", "video")], [_move(f"{VIDEOS}/Downloads")]),
    _rule("archives", "Archives", "Zip, RAR and similar files go to one folder",
          [_is("kind", "archive")], [_move("~/Documents/Archives")]),
    _rule("dated", "Add the date to PDFs", "“Report.pdf” becomes “2027-01-31 Report.pdf”",
          [_is("extension", "pdf")],
          [{"type": "rename", "template": "{modified:%Y-%m-%d} {name}{ext}"}]),
    _rule("by-site", "Sort by website", "Files go to a folder named after the site they came from",
          [_has("site", ".")], [_move("~/Downloads/Sites/{site}")]),
]  # fmt: skip
