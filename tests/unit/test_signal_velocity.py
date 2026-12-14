from datetime import date

import pytest

from collector.signals.registry import cumulative_sources
from core.signal_scoring import ScoringConfig, SignalPoint, score_topics
from core.signal_velocity import ESTIMATED, MEASURED, growth_speed, velocity_per_day
from datetime import datetime, timedelta, timezone

D = date(2026, 11, 20)


def test_speed_is_the_total_gained_divided_by_the_days_between_snapshots():
    result = velocity_per_day([(date(2026, 11, 20), 100), (date(2026, 11, 24), 140)])
    assert result["per_day"] == 10.0 and result["days_observed"] == 4
    assert result["change"] == 40 and result["first_metric"] == 100 and result["last_metric"] == 140
    assert result["first_date"] == date(2026, 11, 20) and result["last_date"] == date(2026, 11, 24)


def test_only_the_first_and_last_snapshots_matter_and_order_is_irrelevant():
    points = [(date(2026, 11, 24), 140), (date(2026, 11, 22), 5000), (date(2026, 11, 20), 100)]
    assert velocity_per_day(points)["per_day"] == 10.0


def test_fractional_and_negative_speeds():
    assert velocity_per_day([(D, 10), (date(2026, 11, 23), 11)])["per_day"] == 0.333
    assert velocity_per_day([(D, 100), (date(2026, 11, 22), 90)])["per_day"] == -5.0
    assert velocity_per_day([(D, 100), (date(2026, 11, 22), 100)])["per_day"] == 0.0


@pytest.mark.parametrize(
    "points",
    [[], [(D, 10)], [(D, 10), (D, 20)]],  # none, one, or two on the same day
)
def test_no_speed_without_two_snapshots_on_different_days(points):
    assert velocity_per_day(points) is None


def test_minimum_days_between_snapshots():
    points = [(D, 10), (date(2026, 11, 22), 30)]
    assert velocity_per_day(points, min_days=2)["per_day"] == 10.0
    assert velocity_per_day(points, min_days=3) is None


def _created(day):
    return datetime(2026, 11, day, 23, 0, tzinfo=timezone.utc)


def test_one_snapshot_is_estimated_from_the_age():
    speed = growth_speed([(date(2026, 11, 20), 300)], _created(10))
    assert speed["basis"] == ESTIMATED and speed["per_day"] == 30.0  # 300 stars / 10 days
    assert speed["age_days"] == 10 and speed["days_observed"] == 0 and speed["change"] is None
    assert speed["first_date"] == speed["last_date"] == date(2026, 11, 20)


def test_the_measured_speed_replaces_the_estimate_on_the_second_day():
    speed = growth_speed([(D, 300), (date(2026, 11, 21), 302)], _created(10))
    assert speed["basis"] == MEASURED and speed["per_day"] == 2.0
    assert speed["change"] == 2 and speed["age_days"] is None


def test_estimate_uses_the_latest_snapshot_while_the_span_is_below_the_minimum():
    points = [(date(2026, 11, 22), 130), (D, 100)]
    speed = growth_speed(points, _created(12), min_days=3)
    assert speed["basis"] == ESTIMATED and speed["per_day"] == 13.0  # 130 / 10 days
    assert speed["days_observed"] == 2


def test_a_repository_created_today_counts_one_day():
    speed = growth_speed([(D, 80)], datetime(2026, 11, 20, 8, 0, tzinfo=timezone.utc))
    assert speed["age_days"] == 1 and speed["per_day"] == 80.0


def test_age_is_counted_in_utc_dates():
    # 22:00 at -03:00 on the 10th is already the 11th in UTC.
    created = datetime(2026, 11, 10, 22, 0, tzinfo=timezone(timedelta(hours=-3)))
    assert growth_speed([(D, 90)], created)["age_days"] == 9


def test_no_speed_without_snapshots_on_two_days_or_a_creation_date():
    assert growth_speed([(D, 10)], None) is None
    assert growth_speed([], _created(10)) is None


def test_only_github_is_a_cumulative_source():
    assert cumulative_sources() == ["github"]


def test_percentiles_rank_the_speed_when_a_rank_value_is_given():
    now = datetime(2026, 11, 25, tzinfo=timezone.utc)

    def point(i, total, speed):
        return SignalPoint(
            signal_id=i, source="github", signal_type="trend", topic="python", title=f"r{i}",
            url=f"https://x/{i}", metric=total, metric_label="stars", published_at=now,
            rank_value=speed,
        )

    # The most-starred repository is the slowest one.
    points = [point(1, 900, 0.5), point(2, 500, 3.0), point(3, 300, 6.0),
              point(4, 200, 9.0), point(5, 100, 12.0)]
    result = score_topics(points, now, ScoringConfig(top_n=1, min_sample=5))
    top = result["topics"][0]["sources"][0]
    assert top["basis"] == "velocity"
    assert top["top_signal"]["title"] == "r5"  # the fastest, not the biggest
    assert top["top_signal"]["velocity_per_day"] == 12.0 and top["top_signal"]["metric"] == 100
