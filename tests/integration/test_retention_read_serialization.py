"""A read waiting on the tenant writer observes the committed fence."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event
from time import monotonic, sleep

import pytest
from mediguard_api.auth.session_service import lock_tenant
from mediguard_api.db import transaction
from mediguard_api.retention.models import RetentionRun
from sqlalchemy import event, text

from tests.integration.test_retention_storage import run_values
from tests.integration.test_retention_storage import source_storage as source_storage

pytestmark = pytest.mark.postgres


def test_waiting_browser_read_sees_committed_source_fence(source_storage):
    env, source, _ = source_storage
    client, engine = env.auth.client, env.auth.engine
    filters = {"source_session_id": source["id"]}
    page = client.get("/api/v1/events", params=filters)
    assert page.status_code == 200 and len(page.json()["items"]) == 1
    reached = Event()
    reader_pid = None

    def observe(connection, cursor, statement, parameters, context, executemany):
        nonlocal reader_pid
        if "audit_heads" in statement and "FOR SHARE" in statement:
            reader_pid = connection.connection.driver_connection.info.backend_pid
            reached.set()

    event.listen(engine, "before_cursor_execute", observe)
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            with transaction(engine) as writer:
                lock_tenant(writer, env.auth.scope, write=True)
                writer_pid = writer.scalar(text("SELECT pg_backend_pid()"))
                writer.add(RetentionRun(**run_values(source_storage)))
                writer.flush()
                reading = pool.submit(client.get, "/api/v1/events", params=filters)
                assert reached.wait(5)
                deadline = monotonic() + 0.5
                with engine.connect() as observer:
                    while writer_pid not in observer.scalar(
                        text("SELECT pg_blocking_pids(:reader_pid)"),
                        {"reader_pid": reader_pid},
                    ):
                        assert monotonic() < deadline, "reader did not wait for the fence writer"
                        sleep(0.01)
                assert not reading.done()
            result = reading.result(timeout=5)
    finally:
        event.remove(engine, "before_cursor_execute", observe)
    assert result.status_code == 200
    assert result.json() == {"items": [], "next_cursor": None}
