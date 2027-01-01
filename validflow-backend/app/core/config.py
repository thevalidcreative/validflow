"""Where ValidFlow keeps its data. Same location as v1, so upgrades find it."""

import os
from pathlib import Path

DEFAULT_PORT = 4427


class Settings:
    def __init__(self) -> None:
        override = os.environ.get("VALIDFLOW_DATA_DIR")
        self.data_dir = (
            Path(override) if override else Path.home() / "Documents" / "ValidFlow"
        ).absolute()
        self.db_path = self.data_dir / "db" / "validflow.db"
        self.bin_dir = self.data_dir / "bin"
        self.log_dir = self.data_dir / "logs"

    @property
    def default_watch_dir(self) -> Path:
        return Path.home() / "Downloads"


settings = Settings()
