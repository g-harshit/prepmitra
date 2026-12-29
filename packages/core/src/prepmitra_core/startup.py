"""Bring the database up to date when a hosted API starts.

A host that puts the service to sleep starts it again for the first visitor, who
waits for the whole start. Running ``alembic upgrade head`` and the seed command
as two extra programs took most of that wait, although on nearly every start there
is nothing to do. This does the same work inside the API's own process: one query
to see that the tables are current, and a handful to compare the exam settings.
"""

from __future__ import annotations

import logging
import re
import subprocess
import sys
import time
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from . import db
from .exam_config import load_exam_configs, sync_exam_configs
from .settings import Settings, find_repo_root

log = logging.getLogger("prepmitra.startup")

MIGRATIONS = Path("packages") / "core" / "migrations" / "versions"
_REVISION = re.compile(r"^revision\b[^=]*=\s*[\"']([^\"']+)[\"']", re.MULTILINE)
_DOWN_REVISION = re.compile(r"^down_revision\b[^=]*=\s*[\"']([^\"']+)[\"']", re.MULTILINE)


def newest_migration(folder: Path) -> str | None:
    """The id of the newest migration file, read without loading Alembic.

    None when it cannot be told (no files, or two branches), and the caller then
    lets Alembic decide.
    """
    revisions: set[str] = set()
    replaced: set[str] = set()
    for path in folder.glob("*.py"):
        source = path.read_text(encoding="utf-8")
        found = _REVISION.search(source)
        if found is None:
            return None
        revisions.add(found.group(1))
        down = _DOWN_REVISION.search(source)
        if down is not None:
            replaced.add(down.group(1))
    heads = revisions - replaced
    return heads.pop() if len(heads) == 1 else None


def database_revision() -> str | None:
    """The migration the database is at, or None when it has no tables yet."""
    try:
        with db.session_scope() as session:
            return session.scalar(text("SELECT version_num FROM alembic_version"))
    except DBAPIError:
        return None


def prepare_database(settings: Settings, root: Path | None = None) -> None:
    """Create or update the tables if needed, then copy the exam settings in."""
    started = time.monotonic()
    root = root or find_repo_root()
    head = newest_migration(root / MIGRATIONS)
    current = database_revision()
    if head is None or current != head:
        log.info("Updating the database tables (at %s, newest is %s).", current, head or "unknown")
        # Its own program: Alembic sets up logging for the whole process it runs in.
        subprocess.run(  # noqa: S603 (fixed arguments)
            [sys.executable, "-m", "alembic", "upgrade", "head"], cwd=root, check=True
        )
    with db.session_scope() as session:
        sync_exam_configs(session, load_exam_configs(settings.exam_config_path))
    log.info("Database ready after %.1f s.", time.monotonic() - started)
