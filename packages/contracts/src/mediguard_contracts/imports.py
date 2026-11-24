"""Synthetic external-data import contracts: CMMS assets, NAC endpoints, LLDP neighbors (F11).

Local lab only; the external gate is open. Input is a versioned CSV or JSON file an administrator
uploads. There is no outbound connection, no vendor API and no patient or person field. Every
contract is closed: a column or key outside the allowlist is rejected, and a short list of
person-like names gets a specific refusal so a wrong export is recognized as such.

Text values are stored and shown literally. A leading ``=``, ``+``, ``-`` or ``@`` is accepted as
data (it is a legitimate asset label) and is neutralized by the export path instead.
"""

import csv
import hashlib
import io
import json
import re
from dataclasses import dataclass
from typing import Final, Literal

from mediguard_contracts.identity import normalize_mac

IMPORT_CONTRACT_VERSION: Final = 1
ImportKind = Literal["cmms_assets", "nac_endpoints", "lldp_neighbors"]
IMPORT_KINDS: Final[tuple[ImportKind, ...]] = ("cmms_assets", "nac_endpoints", "lldp_neighbors")
MAX_IMPORT_ROWS: Final = 500
MAX_IMPORT_CHARS: Final = 200_000
MAX_CELL_CHARS: Final = 64

COLUMNS: Final[dict[str, tuple[str, ...]]] = {
    "cmms_assets": ("asset_tag", "model", "location_label"),
    "nac_endpoints": ("mac", "ip", "segment", "posture"),
    "lldp_neighbors": ("asset_tag", "neighbor_chassis", "neighbor_port"),
}
# Names that would indicate person or patient data. Anything unknown is refused anyway; these get a
# specific code so the operator learns the file is the wrong kind of export.
FORBIDDEN_PERSON_FIELDS: Final = frozenset(
    {
        "patient",
        "patient_id",
        "patient_name",
        "mrn",
        "dob",
        "name",
        "first_name",
        "last_name",
        "person",
        "owner",
        "user",
        "username",
        "email",
        "phone",
        "address",
        "ssn",
        "diagnosis",
        "room_patient",
    }
)
_ASSET_TAG = re.compile(r"^[A-Z0-9][A-Z0-9_-]{1,63}$")
_SEGMENT = re.compile(r"^[a-z][a-z0-9-]{1,62}$")
_PORT = re.compile(r"^[A-Za-z0-9/._-]{1,32}$")
_CHASSIS = re.compile(r"^(02(:[0-9a-f]{2}){5}|lab-[a-z0-9.-]{1,40})$")
_PRINTABLE = re.compile(r"^[\x20-\x7e]+$")


class ImportParseError(ValueError):
    """A file-level problem; ``code`` is a stable machine value, never an echo of the content."""

    def __init__(self, code: str, row: int | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.row = row


@dataclass(frozen=True)
class ParsedImport:
    kind: ImportKind
    rows: tuple[dict[str, str], ...]
    digest: str


def _label(value: object, *, maximum: int = MAX_CELL_CHARS) -> str:
    if not isinstance(value, str):
        raise ValueError("not_text")
    text = value.strip()
    if not text or len(text) > maximum or not _PRINTABLE.fullmatch(text):
        raise ValueError("invalid_label")
    return text


def _row(kind: str, raw: dict[str, object]) -> dict[str, str]:
    if kind == "cmms_assets":
        tag = raw["asset_tag"]
        if not isinstance(tag, str) or not _ASSET_TAG.fullmatch(tag.strip()):
            raise ValueError("invalid_asset_tag")
        return {
            "asset_tag": tag.strip(),
            "model": _label(raw["model"]),
            "location_label": _label(raw["location_label"]),
        }
    if kind == "nac_endpoints":
        from ipaddress import ip_address

        segment = raw["segment"]
        if not isinstance(segment, str) or not _SEGMENT.fullmatch(segment.strip()):
            raise ValueError("invalid_segment")
        address, mac = raw["ip"], raw["mac"]
        if not isinstance(address, str) or not isinstance(mac, str):
            raise ValueError("not_text")
        return {
            "mac": normalize_mac(mac.strip()),
            "ip": str(ip_address(address.strip())),
            "segment": segment.strip(),
            "posture": _label(raw["posture"], maximum=32),
        }
    tag = raw["asset_tag"]
    chassis, port = raw["neighbor_chassis"], raw["neighbor_port"]
    if not isinstance(tag, str) or not _ASSET_TAG.fullmatch(tag.strip()):
        raise ValueError("invalid_asset_tag")
    if not isinstance(chassis, str) or not _CHASSIS.fullmatch(chassis.strip().lower()):
        raise ValueError("invalid_chassis")
    if not isinstance(port, str) or not _PORT.fullmatch(port.strip()):
        raise ValueError("invalid_port")
    return {
        "asset_tag": tag.strip(),
        "neighbor_chassis": chassis.strip().lower(),
        "neighbor_port": port.strip(),
    }


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def _shape(kind: str, header: list[str]) -> None:
    allowed = COLUMNS[kind]
    lowered = [name.strip().lower() for name in header]
    if any(name in FORBIDDEN_PERSON_FIELDS for name in lowered):
        raise ImportParseError("forbidden_person_field")
    if len(set(lowered)) != len(lowered):
        raise ImportParseError("duplicate_column")
    if sorted(lowered) != sorted(allowed):
        raise ImportParseError("columns_not_allowed")


def _records_csv(kind: str, content: str) -> list[dict[str, object]]:
    try:
        reader = csv.reader(io.StringIO(content, newline=""), strict=True)
        table = list(reader)
    except csv.Error as error:
        raise ImportParseError("malformed_csv") from error
    if not table:
        raise ImportParseError("empty_file")
    header = [cell.lstrip("﻿") for cell in table[0]]
    _shape(kind, header)
    names = [name.strip().lower() for name in header]
    records: list[dict[str, object]] = []
    for index, cells in enumerate(table[1:], start=1):
        if len(cells) != len(names):
            raise ImportParseError("malformed_csv", index)
        records.append(dict(zip(names, cells, strict=True)))
    return records


def _records_json(kind: str, content: str) -> list[dict[str, object]]:
    try:
        document = json.loads(content, object_pairs_hook=_unique, parse_constant=_reject)
    except (ValueError, RecursionError) as error:
        raise ImportParseError("malformed_json") from error
    if not isinstance(document, dict) or set(document) != {"contract_version", "rows"}:
        raise ImportParseError("malformed_json")
    version = document["contract_version"]
    if isinstance(version, bool) or version != IMPORT_CONTRACT_VERSION:
        raise ImportParseError("unsupported_version")
    rows = document["rows"]
    if not isinstance(rows, list):
        raise ImportParseError("malformed_json")
    for item in rows:
        if not isinstance(item, dict):
            raise ImportParseError("malformed_json")
        _shape(kind, list(item))
    return rows


def _reject(value: str) -> None:
    raise ValueError("nonfinite JSON")


def parse_import(kind: str, file_format: Literal["csv", "json"], content: str) -> ParsedImport:
    """Validate a whole file. Nothing is partially accepted: the first bad row refuses the file."""
    if kind not in COLUMNS:
        raise ImportParseError("unknown_kind")
    if len(content) > MAX_IMPORT_CHARS:
        raise ImportParseError("file_too_large")
    if "\x00" in content:
        raise ImportParseError("malformed_csv" if file_format == "csv" else "malformed_json")
    records = _records_csv(kind, content) if file_format == "csv" else _records_json(kind, content)
    if not records:
        raise ImportParseError("empty_file")
    if len(records) > MAX_IMPORT_ROWS:
        raise ImportParseError("too_many_rows")
    rows: list[dict[str, str]] = []
    for index, record in enumerate(records, start=1):
        try:
            rows.append(_row(kind, record))
        except (ValueError, KeyError, TypeError) as error:
            code = str(error) if str(error).startswith(("invalid_", "not_")) else "invalid_value"
            raise ImportParseError(code, index) from None
    keys = [_natural_key(kind, row) for row in rows]
    if len(set(keys)) != len(keys):
        raise ImportParseError("duplicate_row")
    return ParsedImport(kind, tuple(rows), import_digest(kind, rows))  # type: ignore[arg-type]


def _natural_key(kind: str, row: dict[str, str]) -> tuple[str, ...]:
    if kind == "cmms_assets":
        return (row["asset_tag"],)
    if kind == "nac_endpoints":
        return (row["segment"], row["mac"])
    return (row["asset_tag"], row["neighbor_port"])


def import_digest(kind: str, rows: list[dict[str, str]]) -> str:
    """Format-independent digest of the validated rows: the same facts always hash alike."""
    canonical = json.dumps(
        {"version": IMPORT_CONTRACT_VERSION, "kind": kind, "rows": sorted(rows, key=_sort_key)},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


def _sort_key(row: dict[str, str]) -> str:
    return json.dumps(row, sort_keys=True)
