import subprocess
import sys
from pathlib import Path

import pytest
from mediguard_contracts.pcap_catalog import reviewed_pcap_input

from scripts import pcap_source
from scripts.pcap_source import Refusal, check_output, main, select_entry

PACKAGED = (
    Path(__file__).resolve().parents[1]
    / "packages/contracts/src/mediguard_contracts/fixtures/pcap-v1"
)


def stage(tmp_path: Path, conn: bytes, *extra: str) -> Path:
    output = tmp_path / "out"
    output.mkdir()
    (output / "conn.log").write_bytes(conn)
    (output / "inventory.txt").write_text("", encoding="utf-8")
    (output / "diagnostics.txt").write_text("", encoding="utf-8")
    for name in extra:
        (output / name).write_text("{}\n", encoding="utf-8")
    return output


def test_unknown_malformed_and_unreviewed_entries_are_refused_before_any_run():
    for bad in ("pcap-v1-unknown", "../pcap-v1-header", "metadata-v1-normal", "/etc/passwd"):
        with pytest.raises(Refusal) as refusal:
            select_entry(bad)
        assert refusal.value.code in {"unknown_catalog_entry", "invalid_catalog_id"}
    with pytest.raises(Refusal, match="native_zeek_output_not_reviewed"):
        select_entry("pcap-v1-failures")
    assert select_entry("pcap-v1-header").dataset == "header"


def test_matching_conn_log_passes_even_with_fresh_uids(tmp_path):
    entry = select_entry("pcap-v1-matrix")
    raw = (PACKAGED / "matrix.jsonl").read_bytes()
    fresh = b"".join(line.replace(b'"uid":"', b'"uid":"Fresh') + b"\n" for line in raw.splitlines())
    check_output(stage(tmp_path, fresh), entry)


@pytest.mark.parametrize("extra", ["dns.log", "http.log", "files.log", "weird.log", "ssl.log"])
def test_any_extra_log_file_is_refused(tmp_path, extra):
    entry = select_entry("pcap-v1-header")
    output = stage(tmp_path, (PACKAGED / "header.jsonl").read_bytes(), extra)
    with pytest.raises(Refusal, match="unexpected_output_file"):
        check_output(output, entry)


def test_missing_conn_log_and_changed_facts_are_refused(tmp_path):
    entry = select_entry("pcap-v1-header")
    output = stage(tmp_path, b"")
    (output / "conn.log").unlink()
    with pytest.raises(Refusal, match="unexpected_output_file"):
        check_output(output, entry)
    changed = (PACKAGED / "header.jsonl").read_bytes().replace(b"SF", b"S0")
    with pytest.raises(Refusal, match="zeek_output_differs_from_reviewed_log"):
        check_output(_alt(tmp_path, changed), entry)
    payload = (PACKAGED / "header.jsonl").read_bytes().replace(b'"orig_bytes":0', b'"orig_bytes":9')
    with pytest.raises(Refusal, match="unexpected_connection_records"):
        check_output(_alt(tmp_path, payload, "payload"), entry)


def _alt(tmp_path: Path, conn: bytes, name: str = "alt") -> Path:
    base = tmp_path / name
    base.mkdir()
    return stage(base, conn)


def test_pinned_image_is_required_and_nothing_is_forwarded(monkeypatch, capsys):
    calls: list[list[str]] = []
    monkeypatch.setattr(
        pcap_source.zeek_verify,
        "docker",
        lambda args, timeout=90: subprocess.CompletedProcess(args, 1, "", "No such image"),
    )
    monkeypatch.setattr(pcap_source, "hand_off", lambda *a: calls.append(list(a)) or 0)
    assert main(["pcap-v1-header"]) == 1
    assert "pinned_image_required" in capsys.readouterr().out and calls == []


def test_cli_has_no_path_interface_or_script_argument(capsys):
    for argv in (["pcap-v1-header", "--interface", "eth0"], ["pcap-v1-header", "capture.pcap"]):
        with pytest.raises(SystemExit):
            main(argv)
    assert main(["pcap-v1-failures"]) == 1
    assert "nothing was forwarded" in capsys.readouterr().out


def test_mg_task_takes_exactly_one_catalog_id_and_never_a_path():
    mg = Path(__file__).resolve().parents[1] / "scripts/mg.py"
    for argv in (["pcap-source"], ["doctor", "pcap-v1-header"], ["pcap-source", "a", "b"]):
        result = subprocess.run(
            [sys.executable, str(mg), *argv], capture_output=True, text=True, check=False
        )
        assert result.returncode == 2
    assert reviewed_pcap_input("pcap-v1-header")[0].record_count == 1
