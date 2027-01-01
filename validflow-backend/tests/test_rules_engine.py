import os
import time
import zipfile

import pytest
from pydantic import ValidationError

from app.engine import content, naming
from app.engine.conditions import evaluate
from app.engine.info import FileInfo
from app.schemas import RuleIn


@pytest.fixture
def info(tmp_path):
    def build(name="Invoice March.pdf", data=b"x", age_days=0):
        path = tmp_path / name
        path.write_bytes(data)
        if age_days:
            then = time.time() - age_days * 86400
            os.utime(path, (then, then))
        return FileInfo.read(path)

    return build


def cond(field, op, value, **extra):
    return {"field": field, "op": op, "value": value, **extra}


def hit(info, *items, match="all"):
    return evaluate({"match": match, "items": list(items)}, info)[0]


@pytest.mark.parametrize(
    ("op", "value", "expected"),
    [
        ("contains", "invoice", True),
        ("contains", "receipt", False),
        ("not_contains", "receipt", True),
        ("is", "invoice march", True),
        ("is", "invoice march.pdf", True),
        ("is", "invoice", False),
        ("starts_with", "inv", True),
        ("ends_with", "march", True),
        ("ends_with", ".pdf", True),
        ("matches", r"^invoice \w+\.pdf$", True),
        ("matches", r"^\d+$", False),
    ],
)
def test_name(info, op, value, expected):
    assert hit(info(), cond("name", op, value)) is expected


def test_case_can_matter(info):
    assert not hit(info(), cond("name", "contains", "invoice", case_sensitive=True))


def test_type_and_kind(info):
    f = info("backup.tar.gz")
    assert hit(f, cond("extension", "in", ["gz"]))
    assert hit(f, cond("extension", "in", ["tar.gz"]))
    assert hit(f, cond("kind", "in", ["archive"]))
    assert hit(f, cond("kind", "not_in", ["image"]))


def test_size_and_age(info):
    f = info(data=b"x" * 2048, age_days=10)
    assert hit(f, cond("size", "at_least", 2), cond("size", "at_most", 2))
    assert not hit(f, cond("size", "at_least", 3))
    assert hit(f, cond("age", "at_least", 9), cond("age", "at_most", 11))


def test_groups(info):
    either = {"match": "any", "items": [cond("name", "contains", "receipt"),
                                        cond("name", "contains", "invoice")]}  # fmt: skip
    assert hit(info(), cond("extension", "in", ["pdf"]), either)
    assert not hit(info("Report.pdf"), cond("extension", "in", ["pdf"]), either)
    assert hit(info("Report.pdf"), cond("extension", "in", ["pdf"]), either, match="any")


def test_reasons_are_readable(info):
    assert evaluate({"match": "all", "items": [cond("name", "contains", "invoice")]}, info()) == (
        True,
        ["name contains “invoice”"],
    )


def test_runaway_pattern_is_stopped(info):
    started = time.monotonic()
    assert not hit(info("a" * 60 + "!.txt"), cond("name", "matches", r"^(a|a)*(a|a)*$"))
    assert time.monotonic() - started < 5


def test_contents(info, tmp_path):
    assert hit(info("note.txt", b"Total DUE: 40"), cond("content", "contains", "total due"))
    docx = tmp_path / "letter.docx"
    with zipfile.ZipFile(docx, "w") as z:
        z.writestr("word/document.xml", "<w:p><w:t>Dear</w:t></w:p><w:p><w:t>A &amp; B</w:t></w:p>")
    assert content.extract_text(docx) == "Dear\nA & B\n"
    assert content.extract_text(info("broken.pdf", b"%PDF-nonsense").real) == ""


def test_pdf_contents(tmp_path):
    from tests.pdf import write_pdf

    path = tmp_path / "bill.pdf"
    write_pdf(path, "Invoice 2027-001")
    assert "Invoice 2027-001" in content.extract_text(path)


def test_rename_patterns(info):
    f = info("Report.PDF")
    assert naming.render_name("{name}_x{ext}", f) == "Report_x.PDF"
    assert naming.render_name("{name}_x", f) == "Report_x.PDF"  # extension is never lost
    assert naming.render_name("{modified:%Y}", f) == time.strftime("%Y") + ".PDF"
    assert naming.render_name("{name}{ext}", info("x" * 200 + ".txt")).endswith(".txt")
    long = naming.render_name("{name}{name}{ext}", info("é" * 90 + ".txt"))
    assert len(long.encode()) <= 255 and long.endswith(".txt")


def test_values_cannot_redirect_a_destination(info, tmp_path, monkeypatch):
    monkeypatch.setattr(FileInfo, "origins", ["https://../../etc/passwd"])
    f = info()
    target = naming.render_folder(f"{tmp_path}/Sites/{{site}}", f)
    assert target.parent == tmp_path / "Sites" and target.name not in ("..", ".")


def rule(**over):
    base = {
        "name": "R",
        "conditions": {"match": "all", "items": []},
        "actions": [{"type": "bin"}],
    }
    return RuleIn.model_validate(base | over)


@pytest.mark.parametrize(
    "bad",
    [
        {"name": "  "},
        {"actions": []},
        {"actions": [{"type": "bin"}, {"type": "move", "to": "~/x"}]},
        {"actions": [{"type": "move", "to": "relative/path"}]},
        {"actions": [{"type": "move", "to": "~/a/../../b"}]},
        {"actions": [{"type": "move", "to": "~/{nope}"}]},
        {"actions": [{"type": "rename", "template": "a/b"}]},
        {"actions": [{"type": "rename", "template": "{name"}]},
        {"conditions": {"items": [cond("name", "matches", "(")]}},
        {"conditions": {"items": [cond("size", "at_least", "big")]}},
        {"conditions": {"items": [cond("size", "contains", "1")]}},
        {"conditions": {"items": [cond("extension", "in", [])]}},
        {"conditions": {"items": [cond("kind", "in", ["nonsense"])]}},
    ],
)
def test_bad_rules_are_refused(bad):
    with pytest.raises(ValidationError):
        rule(**bad)


def test_every_starter_is_a_valid_rule():
    from app.services.starters import STARTERS

    for starter in STARTERS:
        RuleIn.model_validate(starter["rule"])
