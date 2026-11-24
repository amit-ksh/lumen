import json

import pytest
from mediguard_contracts.imports import (
    MAX_IMPORT_CHARS,
    MAX_IMPORT_ROWS,
    ImportParseError,
    parse_import,
)

CMMS = "asset_tag,model,location_label\nPUMP-01,Model A,Lab bay 3\nPUMP-02,Model B,Lab bay 4\n"
NAC = "mac,ip,segment,posture\n02:00:5e:20:00:01,192.0.2.30,lab-a,compliant\n"
LLDP = "asset_tag,neighbor_chassis,neighbor_port\nPUMP-01,lab-switch-1,Gi1/0/3\n"


def refuse(kind, content, fmt="csv"):
    with pytest.raises(ImportParseError) as caught:
        parse_import(kind, fmt, content)
    return caught.value


def test_valid_files_parse_and_digest_ignores_row_order_and_format():
    first = parse_import("cmms_assets", "csv", CMMS)
    reordered = parse_import(
        "cmms_assets",
        "csv",
        "asset_tag,model,location_label\nPUMP-02,Model B,Lab bay 4\nPUMP-01,Model A,Lab bay 3\n",
    )
    document = json.dumps({"contract_version": 1, "rows": list(first.rows)})
    as_json = parse_import("cmms_assets", "json", document)
    assert first.digest == reordered.digest == as_json.digest
    assert parse_import("nac_endpoints", "csv", NAC).rows[0]["mac"] == "02:00:5e:20:00:01"
    assert parse_import("lldp_neighbors", "csv", LLDP).rows[0]["neighbor_port"] == "Gi1/0/3"


def test_formula_prefixes_are_data_not_errors():
    parsed = parse_import(
        "cmms_assets", "csv", 'asset_tag,model,location_label\nPUMP-01,"=1+1","@SUM(A1)"\n'
    )
    assert parsed.rows[0]["model"] == "=1+1" and parsed.rows[0]["location_label"] == "@SUM(A1)"


@pytest.mark.parametrize(
    "header",
    [
        "asset_tag,model,location_label,patient_name",
        "asset_tag,model,location_label,mrn",
        "asset_tag,model,owner",
    ],
)
def test_person_fields_are_refused_by_name(header):
    assert refuse("cmms_assets", header + "\nPUMP-01,a,b,c\n").code == "forbidden_person_field"


def test_unknown_columns_missing_columns_and_duplicates_are_refused():
    assert refuse("cmms_assets", "asset_tag,model,room\nA1,b,c\n").code == "columns_not_allowed"
    assert refuse("cmms_assets", "asset_tag,model\nA1,b\n").code == "columns_not_allowed"
    assert refuse("cmms_assets", "asset_tag,asset_tag,model\nA1,A1,b\n").code == "duplicate_column"
    dup = CMMS + "PUMP-01,Other,Elsewhere\n"
    assert refuse("cmms_assets", dup).code == "duplicate_row"


def test_synthetic_prefix_and_value_shapes():
    assert refuse("nac_endpoints", NAC.replace("02:00:5e", "00:1a:2b")).code == "invalid_value"
    assert refuse("nac_endpoints", NAC.replace("192.0.2.30", "999.1.1.1")).code == "invalid_value"
    assert refuse("nac_endpoints", NAC.replace("lab-a", "Lab A")).code == "invalid_segment"
    assert refuse("lldp_neighbors", LLDP.replace("lab-switch-1", "00:1a:2b:3c:4d:5e")).code == (
        "invalid_chassis"
    )
    assert refuse("cmms_assets", CMMS.replace("PUMP-01", "pump 01")).code == "invalid_asset_tag"
    assert refuse("cmms_assets", CMMS.replace("Model A", "x" * 65)).code == "invalid_label"
    assert refuse("cmms_assets", CMMS.replace("Model A", "café")).code == "invalid_label"


def test_malformed_oversized_and_empty_files():
    assert refuse("cmms_assets", "").code == "empty_file"
    assert refuse("cmms_assets", "asset_tag,model,location_label\n").code == "empty_file"
    assert refuse("cmms_assets", "asset_tag,model,location_label\nA1,b\n").code == "malformed_csv"
    assert refuse("cmms_assets", CMMS + "\x00").code == "malformed_csv"
    assert refuse("cmms_assets", "x" * (MAX_IMPORT_CHARS + 1)).code == "file_too_large"
    big = "asset_tag,model,location_label\n" + "".join(
        f"A{index:04d},m,l\n" for index in range(MAX_IMPORT_ROWS + 1)
    )
    assert refuse("cmms_assets", big).code == "too_many_rows"
    assert refuse("cmms_assets", "{", "json").code == "malformed_json"
    assert refuse("cmms_assets", '{"contract_version":2,"rows":[]}', "json").code == (
        "unsupported_version"
    )
    assert refuse("cmms_assets", '{"contract_version":1,"rows":[],"x":1}', "json").code == (
        "malformed_json"
    )
    assert refuse("cmms_assets", '{"contract_version":NaN,"rows":[]}', "json").code == (
        "malformed_json"
    )
    assert refuse("nope", CMMS).code == "unknown_kind"


def test_error_never_echoes_content():
    error = refuse("cmms_assets", CMMS.replace("Model A", "x" * 65))
    assert "xxxx" not in str(error) and error.row == 1
