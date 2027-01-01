import errno
import os
import shutil
import threading
import zipfile
from pathlib import Path

import pytest

from app.engine import fileops
from tests.conftest import IS_WINDOWS, names


def make(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def test_move_never_overwrites(tmp_path):
    src = make(tmp_path / "a" / "x.pdf", "new")
    old = make(tmp_path / "b" / "x.pdf", "old")
    final = fileops.move(src, old)
    assert final.name == "x (1).pdf"
    assert old.read_text() == "old" and final.read_text() == "new"
    assert not src.exists()


def test_double_extensions_stay_together(tmp_path):
    make(tmp_path / "b" / "x.tar.gz", "old")
    final = fileops.move(make(tmp_path / "a" / "x.tar.gz", "new"), tmp_path / "b" / "x.tar.gz")
    assert final.name == "x (1).tar.gz"


def test_simultaneous_moves_to_one_name_keep_every_file(tmp_path):
    sources = [make(tmp_path / f"s{i}" / "same.txt", str(i)) for i in range(24)]
    start = threading.Barrier(len(sources))

    def go(src):
        start.wait()
        fileops.move(src, tmp_path / "out" / "same.txt")

    threads = [threading.Thread(target=go, args=(s,)) for s in sources]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    found = sorted(int(p.read_text()) for p in (tmp_path / "out").iterdir())
    assert found == list(range(24))


@pytest.mark.skipif(IS_WINDOWS, reason="Windows does not use hard links here")
def test_drives_without_hard_links(tmp_path, monkeypatch):
    def no_links(*_a, **_k):
        raise OSError(errno.EPERM, "not supported")

    monkeypatch.setattr(os, "link", no_links)
    old = make(tmp_path / "b" / "x.txt", "old")
    final = fileops.move(make(tmp_path / "a" / "x.txt", "new"), old)
    assert final.name == "x (1).txt"
    assert old.read_text() == "old" and final.read_text() == "new"


@pytest.fixture
def other_drive(monkeypatch):
    """Make moves between different folders behave as if they cross drives."""
    real = fileops._publish

    def publish(src, dst):
        if src.parent != dst.parent:
            raise OSError(errno.EXDEV, "different drive")
        real(src, dst)

    monkeypatch.setattr(fileops, "_publish", publish)


def test_moving_between_drives(tmp_path, other_drive):
    src = make(tmp_path / "a" / "x.txt", "data")
    before = src.stat().st_mtime
    final = fileops.move(src, tmp_path / "b" / "x.txt")
    assert final.read_text() == "data" and not src.exists()
    assert abs(final.stat().st_mtime - before) < 2
    assert names(tmp_path / "b") == ["x.txt"]


def test_a_damaged_copy_keeps_the_original(tmp_path, other_drive, monkeypatch):
    src = make(tmp_path / "a" / "x.txt", "data")
    monkeypatch.setattr(shutil, "copy2", lambda _s, d: Path(d).write_text("dat"))
    with pytest.raises(fileops.FileOpError):
        fileops.move(src, tmp_path / "b" / "x.txt")
    assert src.read_text() == "data"
    assert names(tmp_path / "b") == []


def test_a_full_drive_keeps_the_original(tmp_path, other_drive, monkeypatch):
    src = make(tmp_path / "a" / "x.txt", "data")
    usage = shutil.disk_usage(tmp_path)
    monkeypatch.setattr(shutil, "disk_usage", lambda _p: usage._replace(free=10))
    with pytest.raises(fileops.FileOpError, match="Not enough space"):
        fileops.move(src, tmp_path / "b" / "x.txt")
    assert src.read_text() == "data"


@pytest.mark.skipif(IS_WINDOWS, reason="POSIX folder permissions")
def test_no_second_copy_when_the_source_cannot_be_removed(tmp_path, monkeypatch):
    src = make(tmp_path / "a" / "x.txt", "data")
    real = os.unlink

    def locked(path, *a, **k):
        if Path(path) == src:
            raise PermissionError(errno.EACCES, "denied")
        real(path, *a, **k)

    monkeypatch.setattr(os, "unlink", locked)
    with pytest.raises(PermissionError):
        fileops.move(src, tmp_path / "b" / "x.txt")
    assert src.read_text() == "data"
    assert names(tmp_path / "b") == []


def test_zip_is_verified_and_leaves_the_source(tmp_path):
    src = make(tmp_path / "x.txt", "hello" * 100)
    final = fileops.zip_file(src, tmp_path / "x.zip")
    assert src.exists()
    with zipfile.ZipFile(final) as z:
        assert z.read("x.txt").decode() == "hello" * 100


def test_same_content(tmp_path):
    a, b = make(tmp_path / "a", "1"), make(tmp_path / "b", "1")
    assert fileops.same_content(a, b)
    assert not fileops.same_content(a, a)  # one file is not a duplicate of itself
    assert not fileops.same_content(a, make(tmp_path / "c", "2"))
