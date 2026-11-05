import pytest
from sqlalchemy import event, text

pytestmark = pytest.mark.postgres


def test_scoped_request_transactions_reuse_connections_and_rollback_before_return(raw_pg_engine):
    engine = raw_pg_engine
    created = 0

    def connected(dbapi_connection, connection_record):
        nonlocal created
        created += 1

    event.listen(engine, "connect", connected)
    backends = set()
    try:
        with engine.begin() as connection:
            schema = connection.scalar(text("SELECT current_schema()"))
            assert schema.startswith("mg_test_")
            connection.execute(
                text("CREATE TABLE connection_lifecycle_probe (id integer PRIMARY KEY)")
            )
        for value in range(50):
            with engine.connect() as connection:
                assert connection.scalar(text("SELECT current_schema()")) == schema
                backends.add(connection.scalar(text("SELECT pg_backend_pid()")))
                connection.execute(
                    text("INSERT INTO connection_lifecycle_probe (id) VALUES (:value)"),
                    {"value": value},
                )
                # Closing an uncommitted request must rollback before reuse.
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT count(*) FROM connection_lifecycle_probe")) == 0
        assert created <= 2 and len(backends) <= 2
    finally:
        event.remove(engine, "connect", connected)
