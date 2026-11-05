from datetime import UTC, datetime, timedelta

import pytest
from mediguard_api.detection.clock import classify_time

AT = datetime(2026, 11, 5, 6, 30, tzinfo=UTC)


@pytest.mark.parametrize(
    "microseconds,expected",
    [
        (120_000_000, "eligible"),
        (-120_000_000, "eligible"),
        (120_000_001, "skew_excluded"),
        (-120_000_001, "skew_excluded"),
    ],
)
def test_live_skew_has_exact_inclusive_120_second_edge(microseconds, expected):
    decision = classify_time(AT + timedelta(microseconds=microseconds), AT, None, fixture=False)
    assert decision.status == expected
    assert (decision.maximum is None) == (expected == "skew_excluded")


def test_lateness_equality_is_eligible_and_excluded_outlier_never_advances_clock():
    maximum = AT + timedelta(seconds=60)
    assert classify_time(AT + timedelta(seconds=30), AT, maximum, fixture=True).status == "eligible"
    late = classify_time(
        AT + timedelta(seconds=30) - timedelta(microseconds=1), AT, maximum, fixture=True
    )
    assert late.status == "late_excluded" and late.maximum == maximum
    skew = classify_time(AT + timedelta(seconds=1000), AT, maximum, fixture=False)
    assert skew.status == "skew_excluded" and skew.maximum == maximum
    assert skew.watermark == maximum - timedelta(seconds=30)


def test_registered_fixture_uses_its_synthetic_clock_without_rewriting_wall_skew():
    received = AT + timedelta(days=365)
    decision = classify_time(AT, received, None, fixture=True)
    assert decision.status == "eligible" and decision.maximum == AT
    assert decision.watermark == AT - timedelta(seconds=30)
