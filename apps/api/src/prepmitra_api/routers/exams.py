"""The supported exams and the "Request my exam" link."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from prepmitra_core.models import ExamPaper, ExamRequest, User
from prepmitra_core.scoring import MarkingScheme
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..deps import current_user, get_session
from ..schemas import ExamOut, ExamRequestIn, PaperOut

router = APIRouter(tags=["exams"])


@router.get("/exams", response_model=list[ExamOut])
def list_exams(
    session: Session = Depends(get_session), _: User = Depends(current_user)
) -> list[ExamOut]:
    papers = session.scalars(
        select(ExamPaper)
        .where(ExamPaper.active)
        .order_by(ExamPaper.exam_name, ExamPaper.paper_name)
    )
    exams: dict[str, list[PaperOut]] = {}
    for paper in papers:
        scheme = MarkingScheme(
            marks_per_question=paper.marks_per_question,
            negative_numerator=paper.negative_numerator,
            negative_denominator=paper.negative_denominator or 1,
        )
        exams.setdefault(paper.exam_name, []).append(
            PaperOut(
                id=paper.id,
                slug=paper.slug,
                paper_name=paper.paper_name,
                question_count=paper.question_count,
                marks_per_question=round(float(scheme.marks), 2),
                penalty_per_wrong=round(float(scheme.penalty), 2),
            )
        )
    return [ExamOut(exam_name=name, papers=items) for name, items in exams.items()]


@router.post("/exam-requests", status_code=201)
def request_exam(
    body: ExamRequestIn,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> dict[str, str]:
    session.add(ExamRequest(user_id=user.id, exam_name=body.exam_name.strip()))
    return {"status": "recorded"}
