"""Write questions into the shared bank ahead of time, so practice tests are ready at once.

    python -m prepmitra_core.devtools.fill_bank --exam upsc-cse-prelims-gs1 --topic geography

For every subtopic of the topic and every level it tops the bank up to ``--per-level``
active questions. It uses the AI provider and database from the environment, so it
costs what those requests cost. Without it the bank still fills by itself, as people
ask for practice tests.
"""

from __future__ import annotations

import argparse
import logging

from prepmitra_ai import build_provider
from sqlalchemy import func, select

from .. import db, practice
from ..models import BankQuestion, ExamPaper, Topic
from ..pipeline.context import PipelineContext
from ..settings import get_settings
from ..storage import build_storage


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--exam", required=True, help="Paper slug, such as upsc-cse-prelims-gs1")
    parser.add_argument("--topic", help="Topic slug, such as geography. Leave out for all topics.")
    parser.add_argument(
        "--per-level", type=int, default=4, help="Active questions wanted per level"
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    settings = get_settings()
    db.configure(settings.database_url)
    ai = build_provider(
        settings.ai_provider,
        openai_api_key=settings.openai_api_key,
        openai_model=settings.openai_model,
        openai_vision_model=settings.openai_vision_model,
        openai_image_detail=settings.openai_image_detail,
    )
    if ai is None:
        raise SystemExit("AI is switched off (AI_PROVIDER=none), so no questions can be written.")

    with db.session_scope() as session:
        paper = session.scalar(select(ExamPaper).where(ExamPaper.slug == args.exam))
        if paper is None:
            raise SystemExit(f"No exam paper has the slug {args.exam!r}.")
        subtopics = [
            topic
            for topic in session.scalars(
                select(Topic)
                .where(Topic.exam_paper_id == paper.id, Topic.parent_id.is_not(None))
                .order_by(Topic.position)
            )
            if args.topic is None or (topic.parent and topic.parent.slug == args.topic)
        ]
        if not subtopics:
            raise SystemExit(f"No subtopics found for topic {args.topic!r} in {args.exam}.")
        ctx = PipelineContext(
            session=session, storage=build_storage(settings), ai=ai, settings=settings
        )
        active = held = 0
        for subtopic in subtopics:
            gaps = []
            for level in practice.LEVELS:
                have = session.scalar(
                    select(func.count())
                    .select_from(BankQuestion)
                    .where(
                        BankQuestion.subtopic_slug == subtopic.slug,
                        BankQuestion.difficulty == level,
                        BankQuestion.status == practice.ACTIVE,
                    )
                )
                if (have or 0) < args.per_level:
                    row = practice._plan_row(subtopic, args.per_level, level)
                    gaps.append({**row, "missing": args.per_level - (have or 0)})
            if gaps:
                added, kept_back = practice.write_questions(ctx, paper, gaps)
                session.commit()
                active += added
                held += kept_back
                print(f"{subtopic.name}: {added} added, {kept_back} held after their check")
        print(f"Done. {active} questions added to the bank, {held} held.")


if __name__ == "__main__":
    main()
