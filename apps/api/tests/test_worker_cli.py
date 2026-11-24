from datetime import UTC, datetime
from uuid import UUID

import pytest
from mediguard_api.detection import __main__ as cli
from mediguard_api.detection.__main__ import main


@pytest.mark.parametrize(
    "argv",
    [
        ["--poll-seconds", "0"],
        ["--poll-seconds", "61"],
        ["--poll-seconds", "nan"],
        ["--poll-seconds", "arbitrary-private-value"],
        ["--follow=arbitrary-private-value"],
        ["--max-jobs", "0"],
        ["--max-tenants", "1001"],
        ["--max-jobs", "10001"],
        ["--after-tenant", "arbitrary-private-value"],
        ["--unexpected", "arbitrary-private-value"],
        ["--max-jobs", "arbitrary-private-value"],
    ],
)
def test_invalid_worker_arguments_never_echo_values_or_connect(argv, capsys, monkeypatch):
    def forbidden():
        raise AssertionError("invalid arguments must not read configuration")

    monkeypatch.setattr("mediguard_api.detection.__main__.Settings", forbidden)
    with pytest.raises(SystemExit) as result:
        main(argv)
    assert result.value.code == 2
    output = capsys.readouterr()
    assert "worker_usage" in output.out
    assert "arbitrary-private-value" not in output.out + output.err


def test_follow_rotates_per_complete_traversal_and_suppresses_unchanged_idle_pages(
    monkeypatch, capsys
):
    visits, sleeps = [], []
    ids = [UUID(int=i) for i in range(1, 5)]
    expected_offsets = (0, 1, 2, 3, cli.RETENTION_QUEUE, cli.POSITIVE_ERASURE_QUEUE, 0)

    def batch(engine, clock, **options):
        visits.append((options["after"], options["queue_offset"]))
        index = ids.index(options["after"]) + 1 if options["after"] else 0
        return cli.BatchResult(
            "idle_supported", 0, 1, ids[index] if index < 3 else None, 0, 0, 0, 1
        )

    def sleep(seconds):
        sleeps.append(seconds)
        if len(sleeps) == len(expected_offsets):
            raise KeyboardInterrupt

    monkeypatch.setattr(cli, "run_batch", batch)
    with pytest.raises(KeyboardInterrupt):
        cli.follow(
            None,
            lambda: datetime.now(UTC),
            max_jobs=1,
            max_tenants=1,
            after=None,
            poll_seconds=1,
            sleep=sleep,
        )
    assert visits == [(after, offset) for offset in expected_offsets for after in [None, *ids[:3]]]
    output = capsys.readouterr().out
    assert output.count("status: idle_supported") == 1
    assert "scheduled_timers: 4" in output and sleeps == [1] * len(expected_offsets)


def test_follow_infrastructure_retry_preserves_cursor_uses_bounded_backoff_and_redacts(
    monkeypatch, capsys
):
    visits, sleeps = [], []
    cursor = UUID(int=3)

    def batch(engine, clock, **options):
        visits.append(options["after"])
        if len(visits) <= 7:
            raise RuntimeError("arbitrary-private-value")
        return cli.BatchResult("idle_supported", 0, 1, None, 0, 0, 0, 1)

    def sleep(seconds):
        sleeps.append(seconds)
        if len(sleeps) == 8:
            raise KeyboardInterrupt

    monkeypatch.setattr(cli, "run_batch", batch)
    with pytest.raises(KeyboardInterrupt):
        cli.follow(
            None,
            lambda: datetime.now(UTC),
            max_jobs=1,
            max_tenants=1,
            after=cursor,
            poll_seconds=1,
            sleep=sleep,
        )
    assert visits == [cursor] * 8
    assert sleeps == [1, 2, 4, 8, 16, 30, 30, 1]
    output = capsys.readouterr()
    assert output.out.count("error: worker_unavailable") == 1
    assert "worker_reconnected" in output.out
    assert "arbitrary-private-value" not in output.out + output.err


def test_follow_yields_after_progress_across_pages_but_waits_when_work_is_only_leased(
    monkeypatch,
):
    visits, sleeps = [], []
    cursor = UUID(int=7)

    def batch(engine, clock, **options):
        visits.append((options["after"], options["queue_offset"]))
        first = options["after"] is None
        progress = len(visits) == 1
        return cli.BatchResult(
            "work_outstanding", 3 if progress else 0, 1, cursor if first else None, 0, 1, 0, 0
        )

    def sleep(seconds):
        sleeps.append(seconds)
        if len(sleeps) == 2:
            raise KeyboardInterrupt

    monkeypatch.setattr(cli, "run_batch", batch)
    with pytest.raises(KeyboardInterrupt):
        cli.follow(
            None,
            lambda: datetime.now(UTC),
            max_jobs=10,
            max_tenants=1,
            after=None,
            poll_seconds=7,
            sleep=sleep,
        )
    assert visits == [(None, 0), (cursor, 0), (None, 1), (cursor, 1)]
    assert sleeps == [0, 7]
