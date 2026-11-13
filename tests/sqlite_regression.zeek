@load base/frameworks/input
@load base/frameworks/input/readers/sqlite

redef exit_only_after_terminate = T;

type SQLiteResult: record {
    version: string;
    source_id: string;
    omitted: bool;
    threads: bool;
};

global sqlite_rows: count = 0;

event sqlite_row(desc: Input::EventDescription, kind: Input::Event, row: SQLiteResult)
    {
    ++sqlite_rows;
    if ( kind != Input::EVENT_NEW || row$version != "3.54.1" ||
         row$source_id != "2026-10-16 14:45:20 555e07ef33f69a0957d24d8e555b702464a131d6f1607f4c3c1e4551e8e6ca76" ||
         ! row$omitted || ! row$threads )
        Reporter::fatal(fmt("Embedded SQLite identity/options mismatch: %s", row));
    print fmt("Embedded SQLite %s source identity, omitted extensions and thread safety: passed", row$version);
    }

event zeek_init()
    {
    if ( ! Input::add_event([$source="/tmp/mediguard-probe", $name="sqlite-probe",
           $reader=Input::READER_SQLITE, $mode=Input::MANUAL,
           $fields=SQLiteResult, $ev=sqlite_row,
           $config=table(["query"]="SELECT sqlite_version() AS version, sqlite_source_id() AS source_id, sqlite_compileoption_used('OMIT_LOAD_EXTENSION') AS omitted, sqlite_compileoption_used('THREADSAFE=1') AS threads")]) )
        Reporter::fatal("Could not initialize the private synthetic SQLite probe");
    }

event Input::end_of_data(name: string, source: string)
    {
    if ( name != "sqlite-probe" || sqlite_rows != 1 )
        Reporter::fatal("Unexpected embedded SQLite probe row count");
    Input::remove(name);
    terminate();
    }
