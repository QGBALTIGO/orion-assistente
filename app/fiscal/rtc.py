"""Date- and model-specific lookups from the official pinned RTC offline catalogue."""

import gzip
import json
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field

from app.fiscal.domain import Payload


class ClassificationQuery(Payload):
    code: str = Field(pattern=r"^[0-9]{6}$")
    tax_group: Literal["IBS-CBS"] = "IBS-CBS"
    model: Literal["55", "65", "57"]
    effective_on: date


@lru_cache(maxsize=1)
def catalogue():
    source = Path(__file__).parent / "resources/rtc-catalog.json.gz"
    return json.loads(gzip.decompress(source.read_bytes()))


def lookup(query):
    catalog = catalogue()
    day = query.effective_on.isoformat()
    rows = [
        row
        for row in catalog["entries"]
        if row["code"] == query.code
        and str(row["model"]) == query.model
        and row["tax_group"] == query.tax_group
        and row["start"] <= day <= row["end"]
    ]
    return {
        "code": query.code,
        "model": query.model,
        "tax_group": query.tax_group,
        "effective_on": day,
        "database_version": catalog["version"],
        "source_revision": catalog["revision"],
        "matches": [
            {
                "cst": r["cst"],
                "description": r["description"],
                "valid_from": r["start"],
                "valid_through": None if r["end"] == "9999-12-31" else r["end"],
            }
            for r in rows
        ],
    }
