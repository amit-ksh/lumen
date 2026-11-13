#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <sqlite3.h>

#ifdef NDEBUG
#error "Build this regression with assertions enabled"
#endif

static int execute(sqlite3 *db, const char *sql) {
    char *error = NULL;
    int result = sqlite3_exec(db, sql, NULL, NULL, &error);
    sqlite3_free(error);
    return result;
}

static sqlite3_stmt *prepare(sqlite3 *db, const char *sql) {
    sqlite3_stmt *statement = NULL;
    assert(sqlite3_prepare_v3(db, sql, -1, SQLITE_PREPARE_PERSISTENT,
                              &statement, NULL) == SQLITE_OK);
    return statement;
}

static int scalar(sqlite3 *db, const char *sql) {
    sqlite3_stmt *statement = prepare(db, sql);
    assert(sqlite3_step(statement) == SQLITE_ROW);
    int value = sqlite3_column_int(statement, 0);
    assert(sqlite3_step(statement) == SQLITE_DONE);
    assert(sqlite3_finalize(statement) == SQLITE_OK);
    return value;
}

static void text_result(sqlite3 *db, const char *sql, const char *expected) {
    sqlite3_stmt *statement = prepare(db, sql);
    assert(sqlite3_step(statement) == SQLITE_ROW);
    assert(sqlite3_column_type(statement, 0) == SQLITE_TEXT);
    assert(strcmp((const char *)sqlite3_column_text(statement, 0), expected) == 0);
    assert(sqlite3_step(statement) == SQLITE_DONE);
    assert(sqlite3_finalize(statement) == SQLITE_OK);
}

int main(void) {
    assert(SQLITE_VERSION_NUMBER == 3054001);
    assert(sqlite3_libversion_number() == SQLITE_VERSION_NUMBER);
    assert(strcmp(sqlite3_libversion(), SQLITE_VERSION) == 0);
    assert(strcmp(sqlite3_sourceid(), SQLITE_SOURCE_ID) == 0);
    assert(sqlite3_threadsafe() == 1);
    assert(sqlite3_compileoption_used("THREADSAFE=1"));
    assert(sqlite3_compileoption_used("OMIT_LOAD_EXTENSION"));
    sqlite3 *db = NULL;
    assert(sqlite3_open(":memory:", &db) == SQLITE_OK);
    assert(execute(db, "CREATE TABLE counters(name TEXT COLLATE NOCASE PRIMARY KEY, "
                       "n INTEGER NOT NULL, value BLOB, optional, fraction REAL)") == SQLITE_OK);
    sqlite3_stmt *statement = prepare(db, "INSERT INTO counters VALUES(?,?,?,?,?)");
    const char value[] = "synthetic\0value";
    const char name[] = "synthetic'); DROP TABLE counters; --";
    assert(sqlite3_bind_text(statement, 1, name, -1, SQLITE_TRANSIENT) == SQLITE_OK);
    assert(sqlite3_bind_int64(statement, 2, 4294967297LL) == SQLITE_OK);
    assert(sqlite3_bind_blob64(statement, 3, value, sizeof(value), SQLITE_TRANSIENT) == SQLITE_OK);
    assert(sqlite3_bind_null(statement, 4) == SQLITE_OK);
    assert(sqlite3_bind_double(statement, 5, 1.25) == SQLITE_OK);
    assert(sqlite3_step(statement) == SQLITE_DONE && sqlite3_changes(db) == 1);
    assert(sqlite3_reset(statement) == SQLITE_OK);
    assert(sqlite3_clear_bindings(statement) == SQLITE_OK);
    assert(sqlite3_finalize(statement) == SQLITE_OK);
    statement = prepare(db, "SELECT name,n,value,optional,fraction FROM counters WHERE name=?");
    assert(sqlite3_bind_text(statement, 1, name, -1, SQLITE_TRANSIENT) == SQLITE_OK);
    assert(sqlite3_step(statement) == SQLITE_ROW);
    assert(sqlite3_column_count(statement) == 5);
    assert(strcmp(sqlite3_column_name(statement, 1), "n") == 0);
    assert(strcmp((const char *)sqlite3_column_text(statement, 0), name) == 0);
    assert(sqlite3_column_int64(statement, 1) == 4294967297LL);
    assert(sqlite3_column_type(statement, 2) == SQLITE_BLOB);
    assert(sqlite3_column_bytes(statement, 2) == (int)sizeof(value));
    assert(memcmp(sqlite3_column_blob(statement, 2), value, sizeof(value)) == 0);
    assert(sqlite3_column_type(statement, 3) == SQLITE_NULL);
    assert(sqlite3_column_double(statement, 4) == 1.25);
    assert(sqlite3_step(statement) == SQLITE_DONE);
    assert(sqlite3_finalize(statement) == SQLITE_OK);
    assert(execute(db, "INSERT INTO counters(name,n) VALUES('case-check',1)") == SQLITE_OK);
    assert(execute(db, "INSERT INTO counters(name,n) VALUES('CASE-CHECK',2)") == SQLITE_CONSTRAINT);
    assert(execute(db, "BEGIN; UPDATE counters SET n=2 WHERE name='CASE-CHECK'; ROLLBACK") == SQLITE_OK);
    assert(scalar(db, "SELECT n FROM counters WHERE name='CASE-CHECK'") == 1);
    text_result(db, "SELECT concat_ws('|','alpha','beta')", "alpha|beta");
    assert(execute(db, "SELECT missing_column FROM counters") == SQLITE_ERROR);
    assert(execute(db, "SELECT load_extension('synthetic-not-a-library')") == SQLITE_ERROR);
    assert(sqlite3_close(db) == SQLITE_OK);

    /* This fixed file exists only inside the documented disposable private tmpfs. */
    const char *path = "/tmp/mediguard-sqlite-regression.db";
    assert(sqlite3_open_v2(path, &db, SQLITE_OPEN_READWRITE | SQLITE_OPEN_CREATE, NULL) == SQLITE_OK);
    assert(scalar(db, "PRAGMA page_count") == 0);
    assert(execute(db, "PRAGMA max_page_count=128; PRAGMA synchronous=FULL") == SQLITE_OK);
    text_result(db, "PRAGMA journal_mode=WAL", "wal");
    assert(execute(db, "CREATE TABLE counters(n INTEGER); INSERT INTO counters VALUES(1)") == SQLITE_OK);
    sqlite3 *peer = NULL;
    assert(sqlite3_open_v2(path, &peer, SQLITE_OPEN_READWRITE, NULL) == SQLITE_OK);
    assert(sqlite3_busy_timeout(peer, 0) == SQLITE_OK);
    assert(execute(db, "BEGIN IMMEDIATE") == SQLITE_OK);
    assert(execute(peer, "BEGIN IMMEDIATE") == SQLITE_BUSY);
    assert(execute(peer, "BEGIN") == SQLITE_OK);
    assert(scalar(peer, "SELECT n FROM counters") == 1);
    assert(execute(db, "UPDATE counters SET n=2; COMMIT") == SQLITE_OK);
    assert(scalar(peer, "SELECT n FROM counters") == 1);
    assert(execute(peer, "COMMIT") == SQLITE_OK);
    assert(scalar(peer, "SELECT n FROM counters") == 2);
    assert(execute(db, "BEGIN; UPDATE counters SET n=3; ROLLBACK") == SQLITE_OK);
    assert(scalar(peer, "SELECT n FROM counters") == 2);
    assert(sqlite3_close_v2(peer) == SQLITE_OK);
    int log_frames = -1, checkpointed = -1;
    assert(sqlite3_wal_checkpoint_v2(db, NULL, SQLITE_CHECKPOINT_TRUNCATE,
                                    &log_frames, &checkpointed) == SQLITE_OK);
    assert(log_frames == 0 && checkpointed == 0);
    assert(scalar(db, "PRAGMA page_count") <= 128);
    text_result(db, "PRAGMA integrity_check", "ok");
    assert(sqlite3_close(db) == SQLITE_OK);
    assert(sqlite3_open_v2(path, &db, SQLITE_OPEN_READONLY, NULL) == SQLITE_OK);
    assert(scalar(db, "SELECT n FROM counters") == 2);
    assert(execute(db, "UPDATE counters SET n=4") == SQLITE_READONLY);
    assert(sqlite3_close(db) == SQLITE_OK);
    puts("SQLite version/source, bindings, collation, rollback, invalid SQL, omitted extensions, WAL isolation/busy/checkpoint/reopen/read-only: passed");
    return 0;
}
