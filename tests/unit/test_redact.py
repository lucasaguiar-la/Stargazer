from datetime import datetime, timezone

from sqlalchemy import select

from collector import run_tracker
from core.collector_status import get_sources_status
from core.redact import redact_secrets
from db.models import CollectorRun

URL = "https://api.adzuna.com/v1/api/jobs/br/search/1?app_id=abc123&app_key=s3cr3t&what=python"
MESSAGE = f"503 Server Error: Service Temporarily Unavailable for url: {URL}"


def test_redacts_credentials_and_keeps_the_rest():
    redacted = redact_secrets(MESSAGE)
    assert "abc123" not in redacted and "s3cr3t" not in redacted
    assert "app_id=***&app_key=***&what=python" in redacted
    assert redacted.startswith("503 Server Error")


def test_leaves_harmless_text_alone():
    assert redact_secrets(None) is None
    assert redact_secrets("403 for url: https://x.test/search?q=key&sort=stars") == (
        "403 for url: https://x.test/search?q=key&sort=stars"
    )


def test_run_tracker_stores_the_message_redacted(isolated_run_tracker):
    run_tracker.track_source("adzuna", lambda: [{"error": MESSAGE}])

    db = isolated_run_tracker()
    try:
        stored = db.scalars(select(CollectorRun)).one().error_message
    finally:
        db.close()
    assert "s3cr3t" not in stored and "app_key=***" in stored


def test_status_masks_messages_stored_before_redaction(db_session):
    now = datetime.now(timezone.utc)
    for id_, source, language in ((1, "adzuna", None), (2, "github", "python")):
        db_session.add(
            CollectorRun(
                id=id_, source=source, language=language, status="error",
                started_at=now, finished_at=now, error_message=MESSAGE,
            )
        )
    db_session.commit()

    served = str(get_sources_status(db_session, now=now))

    assert "app_key=***" in served
    assert "s3cr3t" not in served and "abc123" not in served


def test_redacts_api_keys_by_their_shape_wherever_they_appear():
    samples = [
        "sk-ant-api03-AbCdEf0123456789_xyz",
        "sk-proj-0123456789abcdefghij",
        "AIzaSyA-0123456789abcdefghijkLMN",
        "Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig",
    ]
    for key in samples:
        redacted = redact_secrets(f"401 calling the API with {key} in the request")
        assert key not in redacted and "***" in redacted
        assert redacted.endswith("in the request")


def test_redacts_the_value_of_a_key_header():
    for text in (
        "x-api-key: abc123456789",
        "{'x-goog-api-key': 'abc123456789', 'accept': 'json'}",
        '"X-User-Api-Key"="abc123456789"',
    ):
        redacted = redact_secrets(text)
        assert "abc123456789" not in redacted
    assert "'accept': 'json'" in redact_secrets("{'x-goog-api-key': 'abc123456789', 'accept': 'json'}")


def test_ordinary_words_that_look_a_little_like_keys_stay():
    text = "the sk-8 model and a bearer of news; task-runner AIza"
    assert redact_secrets(text) == text
