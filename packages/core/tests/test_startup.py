from __future__ import annotations

import subprocess

from prepmitra_core import db, startup
from prepmitra_core.models import ExamPaper
from prepmitra_core.settings import Settings, find_repo_root, get_settings
from sqlalchemy import event, func, select


def _migration(folder, name, revision, down):
    down_text = "None" if down is None else f'"{down}"'
    (folder / f"{name}.py").write_text(
        f'"""A migration."""\n\nrevision: str = "{revision}"\n'
        f"down_revision: str | None = {down_text}\n"
    )


def test_newest_migration_is_read_from_the_files(tmp_path):
    assert startup.newest_migration(tmp_path) is None  # no files: let Alembic decide

    _migration(tmp_path, "one", "aaa", None)
    _migration(tmp_path, "two", "bbb", "aaa")
    _migration(tmp_path, "three", "ccc", "bbb")
    assert startup.newest_migration(tmp_path) == "ccc"

    # Two branches: not something to guess at.
    _migration(tmp_path, "other", "ddd", "bbb")
    assert startup.newest_migration(tmp_path) is None

    assert startup.newest_migration(find_repo_root() / startup.MIGRATIONS) is not None


def test_a_start_creates_the_tables_once_and_then_only_checks(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'start.db'}"
    monkeypatch.setenv("DATABASE_URL", url)  # the migration runs as its own program
    get_settings.cache_clear()
    settings = Settings(_env_file=None, database_url=url)
    engine = db.configure(url)
    try:
        assert startup.database_revision() is None

        startup.prepare_database(settings)
        assert startup.database_revision() == startup.newest_migration(
            find_repo_root() / startup.MIGRATIONS
        )
        with db.session_scope() as session:
            papers = session.scalar(select(func.count()).select_from(ExamPaper))
        assert papers >= 2

        # A second start, as after the host woke the service: no migration program,
        # no writes, and only a few questions to the database.
        def no_program(*args, **kwargs):
            raise AssertionError("the tables are current, so Alembic must not run")

        monkeypatch.setattr(subprocess, "run", no_program)
        statements: list[str] = []

        def record(conn, cursor, statement, parameters, context, executemany):
            statements.append(statement.split()[0].upper())

        event.listen(engine, "before_cursor_execute", record)
        try:
            startup.prepare_database(settings)
        finally:
            event.remove(engine, "before_cursor_execute", record)
        assert set(statements) <= {"SELECT", "PRAGMA"}, statements
        assert len(statements) <= 1 + 3 * papers, statements
    finally:
        engine.dispose()
        get_settings.cache_clear()


def test_storage_and_ai_clients_are_not_built_at_start():
    from prepmitra_ai.openai_provider import OpenAIProvider
    from prepmitra_core.storage import S3Storage

    storage = S3Storage("some-bucket", "http://127.0.0.1:9", "key", "secret")
    assert "_client" not in vars(storage)
    assert storage._client is storage._client  # built on first use, then kept

    ai = OpenAIProvider("key", "some-model")
    assert ai._made_client is None
    given = object()
    assert OpenAIProvider("key", "some-model", client=given)._client is given


def test_ai_requests_run_a_few_at_a_time_and_keep_their_places():
    import threading
    import time

    from prepmitra_ai import AIError
    from prepmitra_core.pipeline.context import ask_together

    running = 0
    most = 0
    lock = threading.Lock()

    def call(number: int) -> int:
        nonlocal running, most
        with lock:
            running += 1
            most = max(most, running)
        time.sleep(0.05)
        with lock:
            running -= 1
        if number == 3:
            raise AIError("no answer")
        return number * 10

    calls = [lambda n=n: call(n) for n in range(8)]
    started = time.monotonic()
    answers = dict(ask_together(calls, workers=4))
    took = time.monotonic() - started

    assert most == 4, "four at a time, never more"
    assert took < 0.05 * 8 * 0.75, "faster than one after another"
    assert isinstance(answers.pop(3), AIError), "a failed request is handed back, not raised"
    assert answers == {n: n * 10 for n in range(8) if n != 3}

    # One at a time when asked to, in order.
    most = 0
    assert [p for p, _ in ask_together(calls, workers=1)] == list(range(8))
    assert most == 1
