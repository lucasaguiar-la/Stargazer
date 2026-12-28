from datetime import datetime, timedelta, timezone

from core.timeutil import as_utc, from_iso


def test_a_naive_datetime_is_taken_as_utc():
    assert as_utc(datetime(2026, 12, 1, 10, 0)) == datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
    assert as_utc(None) is None


def test_an_aware_datetime_is_kept():
    brt = datetime(2026, 12, 1, 7, 0, tzinfo=timezone(timedelta(hours=-3)))
    assert as_utc(brt) is brt


def test_iso_timestamps_with_a_z_or_an_offset_end_in_utc():
    expected = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
    assert from_iso("2026-12-01T10:00:00Z") == expected
    assert from_iso("2026-12-01T07:00:00-03:00") == expected
    assert from_iso("2026-12-01T07:00:00-03:00").tzinfo == timezone.utc
