from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient
from prepmitra_ai import FakeProvider
from prepmitra_api.main import create_app
from prepmitra_core import db
from prepmitra_core.exam_config import load_exam_configs, sync_exam_configs
from prepmitra_core.models import Base
from prepmitra_core.pipeline.runner import run_pending
from prepmitra_core.settings import Settings, find_repo_root
from prepmitra_core.storage import LocalStorage


class Harness:
    """A running API plus a way to run the worker's queued jobs on demand."""

    def __init__(self, tmp_path, ai_provider: str, embedded_worker: bool = False) -> None:
        # SQLite in memory by default. Set TEST_DATABASE_URL to a throwaway
        # PostgreSQL database to run the same tests there (its tables are dropped).
        self.settings = Settings(
            _env_file=None,
            database_url=os.environ.get("TEST_DATABASE_URL", "sqlite://"),
            storage_backend="local",
            local_storage_dir=str(tmp_path / "storage"),
            session_secret="test-secret",
            auth_dev_login=True,
            ai_provider=ai_provider,
            embedded_worker=embedded_worker,
        )
        engine = db.configure(self.settings.database_url)
        Base.metadata.drop_all(engine)
        Base.metadata.create_all(engine)
        with db.session_scope() as session:
            sync_exam_configs(
                session, load_exam_configs(find_repo_root() / "packages" / "exam-configs")
            )
        self.storage = LocalStorage(self.settings.local_storage_path, self.settings.session_secret)
        self.ai = FakeProvider() if ai_provider == "fake" else None
        self.app = create_app(self.settings, storage=self.storage, ai=self.ai, configure_db=False)
        if self.ai is None:
            self.app.state.ai = None

    def client(self, email: str = "asha@example.com") -> TestClient:
        client = TestClient(self.app)
        response = client.post("/v1/auth/dev", json={"email": email, "name": "Test User"})
        assert response.status_code == 200, response.text
        return client

    def anonymous(self) -> TestClient:
        return TestClient(self.app)

    def work(self) -> int:
        """Run every queued job, as the worker process would."""
        return run_pending(self.storage, self.ai, self.settings)


@pytest.fixture
def harness(tmp_path):
    return Harness(tmp_path, ai_provider="fake")


@pytest.fixture
def harness_no_ai(tmp_path):
    return Harness(tmp_path, ai_provider="none")
