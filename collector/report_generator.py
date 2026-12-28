import logging
from datetime import date, timedelta

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert

from core.languages import get_active_languages
from db.models import Report, Repository
from db.queries.repositories import latest_repository_snapshots
from db.session import SessionLocal

logger = logging.getLogger("stargazer.reports")

TOP_N = 10


def _top_repos(db, language, period_start, period_end, metric):
    latest_subq = latest_repository_snapshots(since=period_start, until=period_end)

    stmt = (
        select(
            Repository.id,
            Repository.full_name,
            Repository.language,
            Repository.html_url,
            latest_subq.stars_count,
            latest_subq.forks_count,
            latest_subq.engagement_score,
            latest_subq.stars_delta_7d,
            latest_subq.stars_delta_30d,
        )
        .select_from(Repository)
        .join(latest_subq, Repository.id == latest_subq.repository_id)
    )

    if language:
        # A column filter, not text() + .params(): .params() copies the statement, and the
        # copy no longer matches the snapshot alias, which then shows up twice in the FROM.
        stmt = stmt.where(func.lower(Repository.language) == language.lower())

    if metric == "stars":
        stmt = stmt.order_by(latest_subq.stars_count.desc().nullslast())
    elif metric == "engagement":
        stmt = stmt.order_by(latest_subq.engagement_score.desc().nullslast())
    elif metric == "growth_7d":
        stmt = stmt.order_by(latest_subq.stars_delta_7d.desc().nullslast())
    elif metric == "growth_30d":
        stmt = stmt.order_by(latest_subq.stars_delta_30d.desc().nullslast())

    rows = db.execute(stmt.limit(TOP_N)).all()
    return [
        {
            "rank": i + 1,
            "repository_id": r.id,
            "full_name": r.full_name,
            "language": r.language,
            "html_url": r.html_url,
            "stars_count": r.stars_count,
            "forks_count": r.forks_count,
            "engagement_score": round(r.engagement_score, 3) if r.engagement_score is not None else None,
            "stars_delta_7d": r.stars_delta_7d,
            "stars_delta_30d": r.stars_delta_30d,
        }
        for i, r in enumerate(rows)
    ]


def _upsert_report(db, report_type, language, period_start, period_end, content):
    stmt = (
        pg_insert(Report)
        .values(
            report_type=report_type,
            language=language,
            period_start=period_start,
            period_end=period_end,
            content_json=content,
        )
        .on_conflict_do_update(
            constraint="uq_report_per_period",
            set_={"content_json": content, "period_end": period_end},
        )
    )
    db.execute(stmt)
    db.commit()


def generate_report(report_type: str, language: str | None = None) -> bool:
    today = date.today()

    if report_type == "weekly":
        period_start = today - timedelta(days=7)
        growth_metric = "growth_7d"
    else:
        period_start = today - timedelta(days=30)
        growth_metric = "growth_30d"

    period_end = today

    db = SessionLocal()
    try:
        repos_count_stmt = select(func.count()).select_from(Repository)
        if language:
            repos_count_stmt = repos_count_stmt.where(
                text("lower(repositories.language) = lower(:lang)")
            ).params(lang=language)
        repos_tracked = db.scalar(repos_count_stmt) or 0

        content = {
            "language": language,
            "period_start": period_start.isoformat(),
            "period_end": period_end.isoformat(),
            "repos_tracked": repos_tracked,
            "top_by_stars": _top_repos(db, language, period_start, period_end, "stars"),
            "top_by_engagement": _top_repos(db, language, period_start, period_end, "engagement"),
            "top_by_growth": _top_repos(db, language, period_start, period_end, growth_metric),
        }

        _upsert_report(db, report_type, language, period_start, period_end, content)
        logger.info("Generated %s report for language=%s", report_type, language or "all")
        return True
    except Exception as exc:
        db.rollback()
        logger.error(
            "Failed to generate %s report for language=%s: %s",
            report_type, language, exc,
        )
        return False
    finally:
        db.close()


def run_reports(report_type: str) -> None:
    """Generate a `report_type` report for each configured language, then one for all."""
    logger.info("Generating %s reports...", report_type)
    for lang in get_active_languages():
        generate_report(report_type, lang)
    generate_report(report_type, None)
    logger.info("%s reports done.", report_type.capitalize())


def run_weekly_reports() -> None:
    run_reports("weekly")


def run_monthly_reports() -> None:
    run_reports("monthly")
