"""Committed MG-075 provider review records gate external AI enablement (fail closed)."""

import json
import re
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

REVIEW_ID = re.compile(r"MG-075-[A-Za-z0-9][A-Za-z0-9-]{0,40}")
MODEL = re.compile(r"[a-z0-9][a-z0-9.-]{0,80}")
# No record is committed yet. A record is a JSON file named <review_id>.json here.
REVIEW_DIR = Path(__file__).resolve().parents[5] / "docs" / "reviews" / "mg-075"
MAX_RECORD_BYTES = 16_384


class ReviewRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    review_id: str
    provider: Literal["gemini", "openai"]
    model: str
    status: Literal["approved"]
    egress_reviewed: Literal[True]
    minimization_reviewed: Literal[True]
    retention_reviewed: Literal[True]
    region_reviewed: Literal[True]
    reviewed_by: str
    reviewed_on: date


class ReviewError(ValueError):
    """Message is safe to log; it never contains configuration values."""


def verify_review(
    review_id: str | None,
    provider: str,
    model: str | None,
    *,
    directory: Path | None = None,
) -> ReviewRecord:
    if not review_id or REVIEW_ID.fullmatch(review_id) is None:
        raise ReviewError("External AI requires a committed MG-075 provider review")
    if not model or MODEL.fullmatch(model) is None:
        raise ReviewError("External AI requires a valid model name")
    path = (directory or REVIEW_DIR) / f"{review_id}.json"
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_RECORD_BYTES:
            raise ReviewError("External AI requires a committed MG-075 provider review")
        record = ReviewRecord.model_validate(
            json.loads(path.read_text(encoding="utf-8")), strict=False
        )
    except (OSError, ValueError, ValidationError):
        raise ReviewError("External AI requires a committed MG-075 provider review") from None
    if (record.review_id, record.provider, record.model) != (review_id, provider, model):
        raise ReviewError("The MG-075 review does not cover this provider and model")
    return record
