import pytest
from mediguard_forwarder.errors import ForwarderError
from mediguard_forwarder.reader import read_lines


def test_partial_utf8_and_final_line_never_advance_until_lf(tmp_path):
    path = tmp_path / "synthetic.jsonl"
    path.write_bytes(b'{}\n"\xc3')
    ident, rows = read_lines(path, 0)
    assert len(rows) == 1 and rows[0].end == 3
    assert read_lines(path, 3)[1] == ()
    with path.open("ab") as stream:
        stream.write(b'\xa9"\n')
    current, rows = read_lines(path, 3)
    assert current == ident and rows[0].raw == '"é"\n'.encode()


def test_oversized_complete_line_is_hashed_without_retaining_raw_and_next_line_survives(tmp_path):
    import hashlib

    path = tmp_path / "synthetic.jsonl"
    huge = b"x" * 100_000 + b"\n"
    path.write_bytes(huge + b"{}\n")
    _, rows = read_lines(path, 0)
    assert len(rows) == 2 and rows[0].raw is None
    assert rows[0].digest == hashlib.sha256(huge).hexdigest()
    assert rows[1].start == len(huge) and rows[1].raw == b"{}\n"


def test_partial_oversized_record_is_not_checkpointable(tmp_path):
    path = tmp_path / "synthetic.jsonl"
    path.write_bytes(b"x" * 100_000)
    assert read_lines(path, 0)[1] == ()


def test_file_limits_and_truncation_halt_instead_of_skipping(tmp_path):
    path = tmp_path / "synthetic.jsonl"
    path.write_bytes(b"{}\n")
    with pytest.raises(ForwarderError, match="input_truncated"):
        read_lines(path, 4)
    path.write_bytes(b"x" * 2_097_153)
    with pytest.raises(ForwarderError, match="input_too_large"):
        read_lines(path, 0)


def test_line_count_and_byte_work_are_bounded(tmp_path):
    path = tmp_path / "synthetic.jsonl"
    path.write_bytes(b"{}\n" * 1000)
    assert len(read_lines(path, 0)[1]) == 500
    assert len(read_lines(path, 0, byte_budget=6)[1]) == 2
