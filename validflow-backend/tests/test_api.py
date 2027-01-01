import os
from pathlib import Path

import pytest

from tests.conftest import names, run_job

RULE = {
    "name": "PDFs",
    "conditions": {"match": "all", "items": [{"field": "extension", "op": "in", "value": "pdf"}]},
}


def body(out, **over):
    return RULE | {"actions": [{"type": "move", "to": str(out)}]} | over


# --- access


def test_requests_without_the_token_are_refused(client, tmp_path):
    victim = tmp_path / "precious.txt"
    victim.write_text("x")
    client.headers["Authorization"] = "Bearer wrong"
    item = {"path": str(victim), "size": 1, "mtime_ns": "0"}
    assert client.post("/bin/files", json={"items": [item]}).status_code == 401
    assert client.get("/rules").status_code == 401
    assert client.get("/status").json() == {"status": "success", "api": 2}
    assert victim.exists()


def test_other_websites_get_no_cors_permission(client):
    evil = {"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"}
    assert "access-control-allow-origin" not in client.options("/rules", headers=evil).headers
    ours = evil | {"Origin": "tauri://localhost"}
    response = client.options("/rules", headers=ours)
    assert response.headers["access-control-allow-origin"] == "tauri://localhost"


def test_rebound_host_names_are_refused(client):
    assert client.get("/status", headers={"Host": "evil.example"}).status_code == 403


# --- rules


def test_rule_lifecycle(client, watched, tmp_path):
    first = client.post("/rules", json=body(tmp_path)).json()
    second = client.post("/rules", json=body(tmp_path, name="Second")).json()
    order = client.post("/rules/order", json={"ids": [second["id"], first["id"]]}).json()
    assert [r["name"] for r in order] == ["Second", "PDFs"]
    assert client.post("/rules/order", json={"ids": [first["id"]]}).status_code == 409
    off = client.patch(f"/rules/{first['id']}", json={"enabled": False}).json()
    assert off["enabled"] is False
    assert client.put(f"/rules/{first['id']}", json=body(tmp_path, name="New")).json()["name"] == (
        "New"
    )
    assert client.delete(f"/rules/{first['id']}").status_code == 204
    assert client.delete(f"/rules/{first['id']}").status_code == 404


def test_errors_are_readable(client):
    response = client.post("/rules", json=body("relative"))
    assert response.status_code == 422
    assert response.json()["detail"].startswith("Use a full folder path")
    bad = {"match": "all", "items": [{"field": "name", "op": "matches", "value": "("}]}
    assert "pattern isn't valid" in client.post(
        "/rules", json=body("~/x", conditions=bad)
    ).json()["detail"]  # fmt: skip


def test_draft_preview_changes_nothing(client, watched, inbox, tmp_path):
    (inbox / "a.pdf").write_text("x")
    (inbox / "b.txt").write_text("x")
    (inbox / "folder.pdf").mkdir()  # v1 listed folders too
    result = run_job(client, client.post("/rules/preview", json={"rule": body(tmp_path / "out")}))
    assert result["checked"] == 2 and result["matched"] == 1
    assert result["files"][0]["steps"][0]["to"] == str(tmp_path / "out" / "a.pdf")
    assert result["files"][0]["why"] == [{"rule": "PDFs", "why": ["type is pdf"]}]
    assert names(inbox) == ["a.pdf", "b.txt", "folder.pdf"] and not (tmp_path / "out").exists()


def test_preview_predicts_clashes(client, watched, inbox, tmp_path):
    rule = body(tmp_path / "out", actions=[{"type": "rename", "template": "same{ext}"}])
    for n in "ab":
        (inbox / f"{n}.pdf").write_text(n)
    result = run_job(client, client.post("/rules/preview", json={"rule": rule}))
    assert [Path(f["steps"][0]["to"]).name for f in result["files"]] == ["same.pdf", "same (1).pdf"]


def test_export_and_import(client, watched):
    here = str(Path.home() / "Documents" / "X")
    client.post("/rules", json=body(here, folder_ids=[watched]))
    exported = client.get("/rules/export").json()
    assert exported["rules"][0]["actions"][0]["to"] == "~" + os.sep + os.path.join("Documents", "X")
    assert client.post("/rules/import", json=exported).json() == {"added": 1}
    imported = client.get("/rules").json()[1]
    assert imported["enabled"] is False and imported["folder_ids"] is None
    exported["rules"].append({"name": "Bad"})
    assert client.post("/rules/import", json=exported).status_code == 422
    assert len(client.get("/rules").json()) == 2  # all or nothing
    assert client.post("/rules/import", json=exported | {"format": "x"}).status_code == 422


# --- organise


def test_organise_existing_files(client, watched, inbox, tmp_path):
    out = tmp_path / "out"
    client.post("/rules", json=body(out))
    for n in "abc":
        (inbox / f"{n}.pdf").write_text(n)
    preview = run_job(client, client.post("/organise/preview", json={}))
    assert len(preview["files"]) == 3
    (inbox / "b.pdf").write_text("changed since")
    items = [{k: f[k] for k in ("path", "folder_id", "token")} for f in preview["files"]]
    result = run_job(client, client.post("/organise/run", json={"items": items}))
    assert (result["done"], result["failed"]) == (2, 1)
    assert names(out) == ["a.pdf", "c.pdf"] and names(inbox) == ["b.pdf"]
    undone = client.post("/activity/undo", json={"batch_id": result["batch_id"]}).json()
    assert undone["done"] == 2 and names(inbox) == ["a.pdf", "b.pdf", "c.pdf"]


def test_run_refuses_when_the_rule_changed(client, watched, inbox, tmp_path):
    rule = client.post("/rules", json=body(tmp_path / "one")).json()
    (inbox / "a.pdf").write_text("a")
    preview = run_job(client, client.post("/organise/preview", json={}))
    client.put(f"/rules/{rule['id']}", json=body(tmp_path / "two"))
    items = [{k: f[k] for k in ("path", "folder_id", "token")} for f in preview["files"]]
    assert run_job(client, client.post("/organise/run", json={"items": items}))["failed"] == 1
    assert names(inbox) == ["a.pdf"]


def test_history_search_filters_and_pages(client, watched, inbox, tmp_path):
    client.post("/rules", json=body(tmp_path / "out"))
    for n in range(5):
        (inbox / f"file_{n}.pdf").write_text(str(n))
    preview = run_job(client, client.post("/organise/preview", json={}))
    items = [{k: f[k] for k in ("path", "folder_id", "token")} for f in preview["files"]]
    run_job(client, client.post("/organise/run", json={"items": items}))
    page = client.get("/activity", params={"limit": 2}).json()
    assert [e["name"] for e in page["entries"]] == ["file_4.pdf", "file_3.pdf"]
    rest = client.get("/activity", params={"before": page["next"]}).json()
    assert len(rest["entries"]) == 3 and rest["next"] is None
    assert len(client.get("/activity", params={"q": "file_2"}).json()["entries"]) == 1
    assert client.get("/activity", params={"q": "file%2"}).json()["entries"] == []
    assert client.get("/activity", params={"action": "bin"}).json()["entries"] == []
    stats = client.get("/stats").json()
    assert stats["total"] == 5 and stats["days"][-1]["files"] == 5
    assert stats["kinds"] == [{"kind": "document", "files": 5}]


# --- folders and settings


def test_folder_checks(client, watched, inbox, tmp_path):
    assert client.post("/folders", json={"path": str(inbox)}).status_code == 409
    assert client.post("/folders", json={"path": str(tmp_path / "no")}).status_code == 422
    root = Path(tmp_path.anchor)
    assert "whole disk" in client.post("/folders", json={"path": str(root)}).json()["detail"]
    other = tmp_path / "other"
    other.mkdir()
    made = client.post("/folders", json={"path": str(other)}).json()
    client.post("/rules", json=body(tmp_path, folder_ids=[made["id"]]))
    assert client.delete(f"/folders/{made['id']}").status_code == 409  # a rule depends on it


@pytest.mark.skipif(os.name == "nt", reason="POSIX path")
def test_system_folders_are_refused(client):
    assert "system folder" in client.post("/folders", json={"path": "/etc"}).json()["detail"]


def test_settings(client):
    prefs = client.get("/settings").json()
    prefs["quiet_hours"] = {"enabled": True, "start": "21:30", "end": "06:00"}
    assert client.put("/settings", json=prefs).json()["quiet_hours"]["start"] == "21:30"
    prefs["quiet_hours"]["start"] = "25:00"
    assert client.put("/settings", json=prefs).status_code == 422


def test_pause(client):
    client.post("/pause", json={"minutes": 30})
    assert client.get("/state").json()["paused"]["until"]
    client.post("/resume")
    assert client.get("/state").json()["paused"] is None


# --- clean-up


def test_duplicates(client, tmp_path):
    root = tmp_path / "mess"
    (root / "sub").mkdir(parents=True)
    (root / "a.bin").write_bytes(b"x" * 5000)
    (root / "sub" / "copy.bin").write_bytes(b"x" * 5000)
    (root / "near.bin").write_bytes(b"x" * 4999 + b"y")  # same size, different end
    os.link(root / "a.bin", root / "linked.bin")  # shares a.bin's space, not a copy
    result = run_job(client, client.post("/scan/duplicates", json={"folder": str(root)}))
    assert len(result["groups"]) == 1 and result["wasted"] == 5000
    paths = [f["path"] for f in result["groups"][0]["files"]]
    assert len(paths) == 2 and str(root / "near.bin") not in paths
    everything = {"groups": [{"keep": paths[0], "remove": paths}]}
    assert client.post("/bin/duplicates", json=everything).status_code == 422
    chosen = {"groups": [{"keep": paths[0], "remove": paths[1:]}]}
    assert run_job(client, client.post("/bin/duplicates", json=chosen))["done"] == 1
    assert Path(paths[0]).exists() and not Path(paths[1]).exists()


def test_a_copy_edited_after_the_scan_is_kept(client, tmp_path):
    a, b = tmp_path / "a.bin", tmp_path / "b.bin"
    a.write_bytes(b"x" * 2000)
    b.write_bytes(b"z" * 2000)
    chosen = {"groups": [{"keep": str(a), "remove": [str(b)]}]}
    result = run_job(client, client.post("/bin/duplicates", json=chosen))
    assert result["failed"] == 1 and "identical" in result["messages"][0]
    assert b.exists()


def test_large_files(client, tmp_path):
    root = tmp_path / "big"
    root.mkdir()
    (root / "big.iso").write_bytes(b"0" * 2_000_000)
    (root / "small.txt").write_text("x")
    result = run_job(client, client.post("/scan/large", json={"folder": str(root), "min_mb": 1}))
    assert [f["name"] for f in result["files"]] == ["big.iso"]
    item = {k: result["files"][0][k] for k in ("path", "size", "mtime_ns")}
    (root / "big.iso").write_bytes(b"1" * 2_000_001)
    assert run_job(client, client.post("/bin/files", json={"items": [item]}))["failed"] == 1
    assert (root / "big.iso").exists()
    old = {"folder": str(root), "min_mb": 0, "older_days": 5}
    assert run_job(client, client.post("/scan/large", json=old))["total"] == 0


# --- suggestions


def test_suggestions(client, watched, inbox):
    for n in range(4):
        (inbox / f"Payslip-{n}.pdf").write_text("x")
        (inbox / f"IMG{n}.jpg").write_text("x")
    (inbox / "Recipes").mkdir()
    for n in range(2):
        (inbox / f"lasagne{n}.txt").write_text("x")
        (inbox / "Recipes" / f"lasagne-old{n}.txt").write_text("x")
    found = {s["title"]: s for s in client.get("/suggestions").json()}
    assert found["Payslip"]["count"] == 4 and found["Images"]["count"] == 4
    lasagne = found["Lasagne to Recipes"]
    assert lasagne["rule"]["actions"][0]["to"] == str(inbox / "Recipes")
    assert client.post("/rules", json=lasagne["rule"]).status_code == 201
    client.post("/suggestions/dismiss", json={"key": found["Images"]["key"]})
    assert {s["title"] for s in client.get("/suggestions").json()} == {"Payslip"}
