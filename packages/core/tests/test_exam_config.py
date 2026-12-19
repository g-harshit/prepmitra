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
        topics = session.scalar(
            select(func.count()).select_from(Topic).where(Topic.exam_paper_id == paper.id)
        )
        types = session.scalar(
            select(func.count())
            .select_from(QuestionType)
            .where(QuestionType.exam_paper_id == paper.id)
        )
        expected_topics = len(upsc.topics) + sum(len(t.subtopics) for t in upsc.topics)
        assert paper is not None
        assert topics == expected_topics
        assert types == len(upsc.question_types)
        slugs = [t.slug for t in upsc.topics for t in t.subtopics] + [t.slug for t in upsc.topics]
        assert len(slugs) == len(set(slugs)), "topic and subtopic slugs must be unique"


def test_every_exam_file_is_valid():
    configs = load_exam_configs(find_repo_root() / "packages" / "exam-configs")
    assert {c.slug for c in configs} >= {"upsc-cse-prelims-gs1", "uppcs-prelims-gs1"}
    for config in configs:
        slugs = [t.slug for t in config.topics] + [
            s.slug for t in config.topics for s in t.subtopics
        ]
        assert len(slugs) == len(set(slugs)), f"{config.slug}: topic slugs must be unique"
        types = [t.slug for t in config.question_types]
        assert len(types) == len(set(types)), f"{config.slug}: question type slugs must be unique"
        assert config.marks_each > 0


def test_uppcs_marks_come_from_total_marks():
    configs = load_exam_configs(find_repo_root() / "packages" / "exam-configs")
    uppcs = next(c for c in configs if c.slug == "uppcs-prelims-gs1")
    assert uppcs.question_count == 150
    assert uppcs.total_marks == 200
    assert round(uppcs.marks_each, 4) == 1.3333


def test_marks_must_be_given_exactly_once():
    import pytest
    from prepmitra_core.exam_config import ExamConfig

    base = {
        "slug": "x",
        "exam_name": "X",
        "paper_name": "P",
        "question_count": 10,
        "question_types": [],
        "topics": [],
    }
    with pytest.raises(ValueError, match="exactly one"):
        ExamConfig.model_validate(base)
    with pytest.raises(ValueError, match="exactly one"):
        ExamConfig.model_validate({**base, "marks_per_question": 1, "total_marks": 10})
