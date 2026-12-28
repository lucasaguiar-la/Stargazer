from datetime import date
from unittest.mock import patch

import pytest
from fastapi import HTTPException

from api.routers.reports import get_monthly_report, get_weekly_report
from collector import report_generator
from db.models import Report


def _report(db, report_id, report_type, language, period_start):
    db.add(
        Report(
            id=report_id,
            report_type=report_type,
            language=language,
            period_start=period_start,
            period_end=period_start,
            content_json={"id": report_id},
        )
    )
    db.commit()


def test_weekly_and_monthly_reports_read_their_own_type(db_session):
    _report(db_session, 1, "weekly", "python", date(2026, 12, 1))
    _report(db_session, 2, "weekly", "python", date(2026, 12, 8))
    _report(db_session, 3, "monthly", "python", date(2026, 11, 1))

    assert get_weekly_report(language="Python", period=None, db=db_session).content_json == {"id": 2}
    assert get_weekly_report(language="python", period=date(2026, 12, 1), db=db_session).content_json == {"id": 1}
    assert get_monthly_report(language="python", period=None, db=db_session).content_json == {"id": 3}
    with pytest.raises(HTTPException) as missing:
        get_monthly_report(language="go", period=None, db=db_session)
    assert (missing.value.status_code, missing.value.detail) == (404, "No monthly report found.")


def test_reports_run_for_each_language_then_for_all(monkeypatch):
    from config.settings import settings

    monkeypatch.setattr(settings, "languages", "python,go")
    with patch.object(report_generator, "generate_report") as generate:
        report_generator.run_monthly_reports()
    assert [c.args for c in generate.call_args_list] == [
        ("monthly", "python"), ("monthly", "go"), ("monthly", None),
    ]
