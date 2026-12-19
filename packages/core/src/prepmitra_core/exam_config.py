"""Load exam settings from data files and copy them into the database.

Each exam paper is one YAML file under ``packages/exam-configs``. Adding an
exam means adding a file and running ``sync_exam_configs`` (``make seed``).
"""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import ExamPaper, QuestionType, Topic


class NegativeMarking(BaseModel):
    numerator: int = 0
    denominator: int = 1


class QuestionTypeConfig(BaseModel):
    slug: str
    name: str
    description: str = ""


class SubtopicConfig(BaseModel):
    slug: str
    name: str


class TopicConfig(BaseModel):
    slug: str
    name: str
    subtopics: list[SubtopicConfig] = Field(default_factory=list)


class ExamConfig(BaseModel):
    slug: str
    exam_name: str
    paper_name: str
    config_version: int = 1
    question_count: int
    # Give one of the two. With total_marks, each question is worth total_marks / question_count.
    marks_per_question: float | None = None
    total_marks: float | None = None
    negative_marking: NegativeMarking = Field(default_factory=NegativeMarking)
    options: list[str] = Field(default_factory=lambda: ["a", "b", "c", "d"])
    languages: list[str] = Field(default_factory=lambda: ["en"])
    question_types: list[QuestionTypeConfig]
    topics: list[TopicConfig]

    @model_validator(mode="after")
    def _marks_are_given_once(self) -> ExamConfig:
        if (self.marks_per_question is None) == (self.total_marks is None):
            raise ValueError(f"{self.slug}: give exactly one of marks_per_question and total_marks")
        return self

    @property
    def marks_each(self) -> float:
        if self.marks_per_question is not None:
            return self.marks_per_question
        assert self.total_marks is not None
        return self.total_marks / self.question_count


def load_exam_configs(folder: Path) -> list[ExamConfig]:
    configs = []
    for path in sorted(folder.rglob("*.yaml")):
        with path.open(encoding="utf-8") as handle:
            configs.append(ExamConfig.model_validate(yaml.safe_load(handle)))
    slugs = [c.slug for c in configs]
    if len(slugs) != len(set(slugs)):
        raise ValueError("Two exam config files share the same slug")
    return configs


def sync_exam_configs(session: Session, configs: list[ExamConfig]) -> list[ExamPaper]:
    """Create or update exam papers, topics and question types to match the files.

    Rows are matched by slug and never deleted, so tags on old mocks stay valid.
    """
    papers = []
    for config in configs:
        paper = session.scalar(select(ExamPaper).where(ExamPaper.slug == config.slug))
        if paper is None:
            paper = ExamPaper(slug=config.slug)
            session.add(paper)
        paper.exam_name = config.exam_name
        paper.paper_name = config.paper_name
        paper.question_count = config.question_count
        paper.marks_per_question = config.marks_each
        paper.negative_numerator = config.negative_marking.numerator
        paper.negative_denominator = config.negative_marking.denominator
        paper.config_version = config.config_version
        paper.active = True
        session.flush()

        existing_types = {
            t.slug: t
            for t in session.scalars(
                select(QuestionType).where(QuestionType.exam_paper_id == paper.id)
            )
        }
        for position, item in enumerate(config.question_types):
            row = existing_types.get(item.slug)
            if row is None:
                row = QuestionType(exam_paper_id=paper.id, slug=item.slug)
                session.add(row)
            row.name = item.name
            row.description = item.description
            row.position = position

        existing_topics = {
            t.slug: t for t in session.scalars(select(Topic).where(Topic.exam_paper_id == paper.id))
        }
        for position, topic_config in enumerate(config.topics):
            topic = existing_topics.get(topic_config.slug)
            if topic is None:
                topic = Topic(exam_paper_id=paper.id, slug=topic_config.slug)
                session.add(topic)
            topic.name = topic_config.name
            topic.parent_id = None
            topic.position = position
            session.flush()
            for sub_position, sub_config in enumerate(topic_config.subtopics):
                sub = existing_topics.get(sub_config.slug)
                if sub is None:
                    sub = Topic(exam_paper_id=paper.id, slug=sub_config.slug)
                    session.add(sub)
                sub.name = sub_config.name
                sub.parent_id = topic.id
                sub.position = sub_position
        session.flush()
        papers.append(paper)
    return papers
