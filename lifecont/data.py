"""Load the annual single-age US population life tables and check them (ASOP 23)."""

import csv
import hashlib
import io
import zipfile
from collections import defaultdict
from dataclasses import dataclass, field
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
# Two years whose m(x) have a median relative difference across ages under 0.1% hold the same
# table.
SAME_TABLE_TOLERANCE = 0.001
# q(x) = m(x) / (1 + m(x) / 2) from age 1, within the five decimals the tables are given to.
M_Q_TOLERANCE = 2e-5
# The age at which each table's own life expectancy is kept, to check the model against.
PUBLISHED_E_AGE = 65


class DataError(ValueError):
    """The downloaded tables do not meet the checks the model relies on."""


@dataclass(frozen=True)
class MortalityData:
    """Central death rates m[sex] with shape (ages 0-99, years 1997-2023).

    excluded_years repeat an earlier year's table, so no fit or comparison may use them.
    published_e[sex] holds the source's own life expectancy at PUBLISHED_E_AGE, by year.
    """

    ages: np.ndarray
    years: np.ndarray
    m: dict[str, np.ndarray]
    audit: dict
    excluded_years: tuple[int, ...] = ()
    published_e: dict[str, np.ndarray] = field(default_factory=dict)


def load_rows(path: Path = RAW_ZIP) -> list[dict[str, str]]:
    if not path.exists():
        raise DataError(f"{path} is missing; run: python -m scripts.download_data")
    with zipfile.ZipFile(path) as archive, archive.open("USA.csv") as handle:
        return list(csv.DictReader(io.TextIOWrapper(handle, encoding="utf-8-sig")))


def check_table(rows: list[dict[str, str]], label: str) -> np.ndarray:
    """Validate one year's complete table and return m(x) for ages 0-99."""
    single = [r for r in rows if r["AgeInt"] == "1"]
    by_age = {int(r["Age"]): r for r in single}
    if len(by_age) != len(single):
        raise DataError(f"{label}: an age is listed twice")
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
    # The model reads only m(x), so m(x) has to agree with the q(x) and l(x) checked above.
    if np.any(np.abs(m[1:] / (1 + 0.5 * m[1:]) - q[1:]) > M_Q_TOLERANCE):
        raise DataError(f"{label}: m(x) and q(x) disagree")
    return m


def source_expectancy(rows: list[dict[str, str]]) -> float:
    """The original table's own life expectancy at PUBLISHED_E_AGE (column e(x)Orig)."""
    (row,) = [r for r in rows if r["AgeInt"] == "1" and int(r["Age"]) == PUBLISHED_E_AGE]
    return float(row["e(x)Orig"])


def _median_change(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.median(np.abs(b / a - 1)))


def repeated_tables(m: np.ndarray, years: np.ndarray) -> list[dict]:
    """Pairs of years that hold the same table, exactly or up to rounding.

    Independent years differ at almost every age, so a median relative difference in m(x)
    close to zero means one of the two is a copy. Which year it belongs to is unknown.
    """
    found = []
    for later in range(len(years)):
        for earlier in range(later):
            a, b = m[:, earlier], m[:, later]
            if _median_change(a, b) < SAME_TABLE_TOLERANCE:
                found.append(
                    {
                        "years": [int(years[earlier]), int(years[later])],
                        "ages_identical": int(np.sum(a == b)),
                        "max_abs_difference": float(np.max(np.abs(b - a))),
                    }
                )
    return found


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
    expectancy: dict[str, np.ndarray] = {}
    references: dict[str, dict[str, str]] = {}
    for sex, code in SEXES.items():
        columns, published = [], []
        references[sex] = {}
        for year in YEARS:
            table = grouped.get((code, int(year)), [])
            refs = sorted({r["Ref-ID"] for r in table})
            if len(refs) != 1:
                raise DataError(f"{sex} {year}: expected one source table, found {refs}")
            references[sex][str(year)] = refs[0]
            columns.append(check_table(table, f"{sex} {year}"))
            published.append(source_expectancy(table))
        m[sex] = np.column_stack(columns)
        expectancy[sex] = np.array(published)

    repeats = [{"sex": sex, **pair} for sex in SEXES for pair in repeated_tables(m[sex], YEARS)]
    excluded = sorted({pair["years"][1] for pair in repeats})
    other_changes = [
        _median_change(m[sex][:, k], m[sex][:, k + 1])
        for sex in SEXES
        for k in range(len(YEARS) - 1)
        if not {int(YEARS[k]), int(YEARS[k + 1])} & set(excluded)
    ]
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
            "q(x) matches m(x)/(1 + m(x)/2) from age 1 within 0.00002",
            "no age listed twice in a table",
            "no year repeats another year's table (a repeat is left out of every fit)",
        ],
        "repeated_tables": repeats,
        "excluded_years": excluded,
        "smallest_other_median_change": min(other_changes),
        "reference_ids": references,
    }
    return MortalityData(
        ages=TABLE_AGES,
        years=YEARS,
        m=m,
        audit=audit,
        excluded_years=tuple(excluded),
        published_e=expectancy,
    )
