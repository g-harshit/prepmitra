"""The background worker. It claims jobs from the database and runs pipeline stages.

Run with ``python -m prepmitra_worker.main`` (or ``make worker``). Several
workers can run at once on PostgreSQL. On SQLite run only one.
"""

from __future__ import annotations

import logging
import signal
import time

from prepmitra_ai import build_provider
from prepmitra_core import db
from prepmitra_core.pipeline.runner import recover_interrupted, run_pending
from prepmitra_core.settings import get_settings
from prepmitra_core.storage import build_storage

log = logging.getLogger("prepmitra.worker")
POLL_SECONDS = 1.0


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    settings = get_settings()
    db.configure(settings.database_url)
    storage = build_storage(settings)
    try:
        ai = build_provider(
            settings.ai_provider,
            openai_api_key=settings.openai_api_key,
            openai_model=settings.openai_model,
            openai_vision_model=settings.openai_vision_model,
            openai_image_detail=settings.openai_image_detail,
        )
    except ValueError as exc:
        log.error("AI is off: %s", exc)
        ai = None
    log.info("Worker started. storage=%s ai=%s", settings.storage_backend, settings.ai_provider)
    recovered = recover_interrupted()
    if recovered:
        log.warning("%d interrupted job(s) found from an earlier run.", recovered)

    running = True

    def stop(*_: object) -> None:
        nonlocal running
        running = False
        log.info("Stopping after the current job.")

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)

    while running:
        ran = run_pending(storage, ai, settings, limit=1)
        if ran == 0:
            time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
