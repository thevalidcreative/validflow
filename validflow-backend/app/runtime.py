"""The one watcher this process runs."""

from app.core.migrate import migrate
from app.services.watcher import Watcher

migrate()
watcher = Watcher()
