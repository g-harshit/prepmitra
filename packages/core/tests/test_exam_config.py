from prepmitra_core import db
from prepmitra_core.exam_config import load_exam_configs, sync_exam_configs
from prepmitra_core.models import Base, ExamPaper, QuestionType, Topic
from prepmitra_core.settings import find_repo_root
from sqlalchemy import func, select


def test_upsc_config_loads_and_syncs():
    configs = load_exam_configs(find_repo_root() / "packages" / "exam-configs")
    upsc = next(c for c in configs if c.slug == "upsc-cse-prelims-gs1")
    assert upsc.question_count == 100
    assert upsc.marks_per_question == 2
    assert (upsc.negative_marking.numerator, upsc.negative_marking.denominator) == (1, 3)

    engine = db.configure("sqlite://")
    Base.metadata.create_all(engine)
    with db.session_scope() as session:
        sync_exam_configs(session, configs)
        sync_exam_configs(session, configs)  # running twice must not duplicate rows
        paper = session.scalar(select(ExamPaper).where(ExamPaper.slug == upsc.slug))
        topics = session.scalar(select(func.count()).select_from(Topic))
        types = session.scalar(select(func.count()).select_from(QuestionType))
        expected_topics = len(upsc.topics) + sum(len(t.subtopics) for t in upsc.topics)
        assert paper is not None
        assert topics == expected_topics
        assert types == len(upsc.question_types)
        slugs = [t.slug for t in upsc.topics for t in t.subtopics] + [t.slug for t in upsc.topics]
        assert len(slugs) == len(set(slugs)), "topic and subtopic slugs must be unique"
