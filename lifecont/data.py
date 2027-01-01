"""Load the annual single-age US population life tables and check them (ASOP 23)."""

import csv
import hashlib
import io
import zipfile
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
RAW_ZIP = ROOT / "data" / "raw" / "USA.zip"

YEARS = np.arange(1997, 2024)
TABLE_AGES = np.arange(0, 100)
SEXES = {"male": "1", "female": "2"}
# Bell and Miller's 1900-1999 historical series overlaps 1997-1999 with a different method.
EXCLUDED_REFERENCES = {"427.1"}
NATIONAL = {"Region": "0", "Residence": "0", "Ethnicity": "0", "SocDem": "0"}


class DataError(ValueError):
    """The downloaded tables do not meet the checks the model relies on."""


@dataclass(frozen=True)
class MortalityData:
    """Central death rates m[sex] with shape (ages 0-99, years 1997-2023)."""

    ages: np.ndarray
    years: np.ndarray
    m: dict[str, np.ndarray]
    audit: dict


def load_rows(path: Path = RAW_ZIP) -> list[dict[str, str]]:
    if not path.exists():
        raise DataError(f"{path} is missing; run: python -m scripts.download_data")
    with zipfile.ZipFile(path) as archive, archive.open("USA.csv") as handle:
        return list(csv.DictReader(io.TextIOWrapper(handle, encoding="utf-8-sig")))


def check_table(rows: list[dict[str, str]], label: str) -> np.ndarray:
    """Validate one year's complete table and return m(x) for ages 0-99."""
    by_age = {int(r["Age"]): r for r in rows if r["AgeInt"] == "1"}
    if sorted(by_age) != list(TABLE_AGES):
        raise DataError(f"{label}: expected single ages 0-99, got {len(by_age)} rows")
    m = np.array([float(by_age[x]["m(x)"]) for x in TABLE_AGES])
    q = np.array([float(by_age[x]["q(x)"]) for x in TABLE_AGES])
    survivors = np.array([float(by_age[x]["l(x)"]) for x in TABLE_AGES])
    if not (np.all(m > 0) and np.all((q > 0) & (q < 1))):
        raise DataError(f"{label}: death rates must lie in (0, 1)")
    if np.any(np.diff(survivors) > 0):
        raise DataError(f"{label}: l(x) increases with age")
    # l(x+1) = l(x) (1 - q(x)), within the rounding of integer l(x) and five-decimal q(x).
    gap = np.abs(survivors[:-1] * (1 - q[:-1]) - survivors[1:])
    if np.any(gap > 2.0):
        raise DataError(f"{label}: l(x) and q(x) disagree by {gap.max():.1f} lives")
    return m


def load(path: Path = RAW_ZIP) -> MortalityData:
    rows = load_rows(path)
    grouped: dict[tuple[str, int], list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        if any(row[key] != value for key, value in NATIONAL.items()):
            continue
        if row["TypeLT"] != "1" or row["Year1"] != row["Year2"]:
            continue
        if row["Ref-ID"] in EXCLUDED_REFERENCES:
            continue
        grouped[(row["Sex"], int(row["Year1"]))].append(row)

    m: dict[str, np.ndarray] = {}
    references: dict[str, dict[str, str]] = {}
    for sex, code in SEXES.items():
        columns = []
        references[sex] = {}
        for year in YEARS:
            table = grouped.get((code, int(year)), [])
            refs = sorted({r["Ref-ID"] for r in table})
            if len(refs) != 1:
                raise DataError(f"{sex} {year}: expected one source table, found {refs}")
            references[sex][str(year)] = refs[0]
            columns.append(check_table(table, f"{sex} {year}"))
        m[sex] = np.column_stack(columns)

    audit = {
        "source": "Human Life-Table Database, http://www.lifetable.de (original tables: NCHS)",
        "file": "USA.zip",
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "years": [int(YEARS[0]), int(YEARS[-1])],
        "ages": [0, 99],
        "tables_checked": len(YEARS) * len(SEXES),
        "checks": [
            "one source table per sex and year",
            "single ages 0-99 all present",
            "0 < q(x) < 1 and m(x) > 0",
            "l(x) does not increase with age",
            "l(x+1) matches l(x)(1-q(x)) within 2 lives of 100,000",
        ],
        "reference_ids": references,
    }
    return MortalityData(ages=TABLE_AGES, years=YEARS, m=m, audit=audit)
