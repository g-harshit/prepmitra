"""Copy the exam settings files into the database. Run with ``make seed``."""

from __future__ import annotations

from .. import db
from ..exam_config import load_exam_configs, sync_exam_configs
from ..settings import get_settings


def main() -> None:
    settings = get_settings()
    db.configure(settings.database_url)
    configs = load_exam_configs(settings.exam_config_path)
    with db.session_scope() as session:
        papers = sync_exam_configs(session, configs)
        for paper in papers:
            print(f"synced {paper.exam_name} - {paper.paper_name} ({paper.slug})")


if __name__ == "__main__":
    main()
