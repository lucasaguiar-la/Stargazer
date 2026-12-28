from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.dependencies import get_db
from api.schemas.report import ReportGenerateRequest, ReportOut, TrendingOut
from api.security import require_admin
from collector.report_generator import generate_report, run_monthly_reports, run_weekly_reports
from db.models import Report, Repository
from db.queries.repositories import latest_repository_snapshots

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/trending")
def get_trending(
    language: Optional[str] = None,
    days: int = Query(7, ge=1, le=30),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    cutoff = date.today() - timedelta(days=days)

    latest_subq = latest_repository_snapshots(since=cutoff)

    stmt = (
        select(
            Repository.id.label("repository_id"),
            Repository.full_name,
            Repository.language,
            Repository.description,
            Repository.html_url,
            latest_subq.stars_count,
            latest_subq.stars_delta_7d,
            latest_subq.stars_delta_30d,
            latest_subq.engagement_score,
        )
        .select_from(Repository)
        .join(latest_subq, Repository.id == latest_subq.repository_id)
    )

    if language:
        # A column filter, not text() + .params(): .params() copies the statement, and the
        # copy no longer matches the snapshot alias, which then shows up twice in the FROM.
        stmt = stmt.where(func.lower(Repository.language) == language.lower())

    order_col = latest_subq.stars_delta_7d if days <= 7 else latest_subq.stars_delta_30d
    stmt = stmt.order_by(order_col.desc().nullslast()).limit(limit)

    rows = db.execute(stmt).all()
    return {
        "data": [
            TrendingOut(
                repository_id=r.repository_id,
                full_name=r.full_name,
                language=r.language,
                description=r.description,
                html_url=r.html_url,
                stars_count=r.stars_count,
                stars_delta_7d=r.stars_delta_7d,
                stars_delta_30d=r.stars_delta_30d,
                engagement_score=r.engagement_score,
            )
            for r in rows
        ],
        "meta": {"days": days, "language": language, "total": len(rows)},
    }


@router.get("/weekly", response_model=ReportOut)
def get_weekly_report(
    language: Optional[str] = None,
    period: Optional[date] = None,
    db: Session = Depends(get_db),
):
    stmt = select(Report).where(Report.report_type == "weekly")
    if language:
        stmt = stmt.where(Report.language == language.lower())
    if period:
        stmt = stmt.where(Report.period_start == period)
    else:
        stmt = stmt.order_by(Report.period_start.desc())

    report = db.scalar(stmt.limit(1))
    if not report:
        raise HTTPException(status_code=404, detail="No weekly report found.")
    return ReportOut.model_validate(report)


@router.get("/monthly", response_model=ReportOut)
def get_monthly_report(
    language: Optional[str] = None,
    period: Optional[date] = None,
    db: Session = Depends(get_db),
):
    stmt = select(Report).where(Report.report_type == "monthly")
    if language:
        stmt = stmt.where(Report.language == language.lower())
    if period:
        stmt = stmt.where(Report.period_start == period)
    else:
        stmt = stmt.order_by(Report.period_start.desc())

    report = db.scalar(stmt.limit(1))
    if not report:
        raise HTTPException(status_code=404, detail="No monthly report found.")
    return ReportOut.model_validate(report)


@router.post("/generate", status_code=201, dependencies=[Depends(require_admin)])
def trigger_report_generation(payload: ReportGenerateRequest):
    """Generate a report now. Needs the `X-Admin-Token` header: the scheduler already
    writes them every week and month, and generating one for every language is heavy."""
    if payload.all_languages:
        if payload.report_type == "weekly":
            run_weekly_reports()
        else:
            run_monthly_reports()
        return {"status": "ok", "report_type": payload.report_type, "scope": "all_languages"}

    language = payload.language.lower() if payload.language else None
    ok = generate_report(payload.report_type, language)
    if not ok:
        raise HTTPException(status_code=500, detail="Report generation failed. Check API logs.")
    return {"status": "ok", "report_type": payload.report_type, "language": language}
