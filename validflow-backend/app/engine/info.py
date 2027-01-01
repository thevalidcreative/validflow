import time
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

from app.engine.content import extract_text
from app.engine.fileops import Signature, signature, split_name
from app.engine.kinds import kind_of
from app.engine.origin import origins


@dataclass
class FileInfo:
    """A file as the rules see it.

    `path` can be ahead of `real` while planning: after a planned rename, later rules
    see the new name even though nothing on disk has changed.
    """

    real: Path
    path: Path
    sig: Signature
    now: float = field(default_factory=time.time)

    @classmethod
    def read(cls, path: Path) -> "FileInfo":
        return cls(real=path, path=path, sig=signature(path))

    @property
    def name(self) -> str:
        return self.path.name

    @property
    def stem(self) -> str:
        return split_name(self.name)[0]

    @property
    def dotted_extension(self) -> str:
        return split_name(self.name)[1]

    @property
    def extension(self) -> str:
        return self.path.suffix.lower().lstrip(".")

    @property
    def kind(self) -> str:
        return kind_of(self.extension)

    @property
    def size_kb(self) -> float:
        return self.sig.size / 1024

    @property
    def modified(self) -> float:
        return self.sig.mtime_ns / 1e9

    @property
    def age_days(self) -> float:
        return max(0.0, (self.now - self.modified) / 86400)

    @cached_property
    def text(self) -> str:
        return extract_text(self.real)

    @cached_property
    def origins(self) -> list[str]:
        return origins(self.real)
