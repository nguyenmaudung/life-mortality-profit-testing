"""Lee-Carter, old-age extension and data checks on data with known answers."""

import csv
import io
import zipfile
from dataclasses import replace

import numpy as np
import pytest

from lifecont import data, leecarter, longevity, pipeline, tables
from lifecont.basis import Basis


def synthetic_surface():
    ages = np.arange(20, 100)
    years = np.arange(2000, 2015)
    ax = -9 + 0.09 * (ages - 20)
    bx = np.linspace(2.0, 0.5, len(ages))
    bx = bx / bx.sum()
    kt = -0.8 * (years - years.mean())
    return ages, years, ax, bx, kt, np.exp(ax[:, None] + np.outer(bx, kt))


def test_fit_recovers_an_exact_lee_carter_surface():
    ages, years, ax, bx, kt, m = synthetic_surface()
    model = leecarter.fit(m, ages, years)
    assert model.ax == pytest.approx(ax, abs=1e-10)
    assert model.bx == pytest.approx(bx, abs=1e-10)
    assert model.kt == pytest.approx(kt, abs=1e-8)
    assert model.bx.sum() == pytest.approx(1.0)
    assert model.kt.sum() == pytest.approx(0.0, abs=1e-8)
    assert model.drift == pytest.approx(-0.8)
    assert model.sigma == pytest.approx(0.0, abs=1e-8)
    assert model.explained == pytest.approx(1.0)


def test_fit_rejects_zero_rates():
    ages, years, *_, m = synthetic_surface()
    m = m.copy()
    m[0, 0] = 0.0
    with pytest.raises(ValueError):
        leecarter.fit(m, ages, years)


def test_without_noise_the_simulation_is_the_central_forecast():
    ages, years, *_, m = synthetic_surface()
    model = leecarter.fit(m, ages, years)
    changes = leecarter.simulate_index_change(model, 5, 3, np.random.default_rng(1))
    assert changes == pytest.approx(np.tile(model.drift * np.arange(1, 6), (3, 1)), abs=1e-6)


def test_a_gap_in_the_years_counts_as_a_longer_step():
    years = np.array([2000, 2001, 2003])
    bx = np.array([0.5, 0.3, 0.2])
    kt = np.array([1.0, 0.0, -3.0])
    kt = kt - kt.mean()
    model = leecarter.fit(np.exp(-3 + np.outer(bx, kt)), np.arange(3), years)
    # Steps of -1 over one year and -3 over two: drift -4 / 3, variance (1/9 + 1/18) / 1.
    assert model.drift == pytest.approx(-4 / 3)
    assert model.sigma == pytest.approx(np.sqrt(1 / 6))
    assert model.innovations == pytest.approx([1 / 3, -1 / (3 * np.sqrt(2))])
    assert (model.span, model.degrees_of_freedom) == (3, 1)
    with pytest.raises(ValueError, match="increase"):
        leecarter.fit(np.exp(-3 + np.outer(bx, kt)), np.arange(3), years[::-1])


def test_lag_one_autocorrelation_of_an_alternating_series():
    assert leecarter.lag1_autocorrelation(np.array([1.0, -1.0, 1.0, -1.0])) == pytest.approx(-0.75)


def test_step_diagnostics_show_a_change_of_drift():
    years = np.array([y for y in range(1997, 2020) if y != 2017])
    kt = np.where(years <= 2009, -1.0 * (years - 1997), -12.0 - 0.5 * (years - 2009))
    bx = np.array([0.5, 0.3, 0.2])
    model = leecarter.fit(np.exp(-3 + np.outer(bx, kt - kt.mean())), np.arange(3), years)
    found = pipeline.step_diagnostics(model)
    assert found["steps"] == 21
    assert found["independence_band"] == pytest.approx(1.96 / np.sqrt(21))
    assert found["drift_before"] == pytest.approx(-1.0)
    assert pipeline.recent_drift(model) == pytest.approx(-0.5)
    # One change of drift looks like persistence: neighbouring steps share a sign.
    assert found["lag1_autocorrelation"] > found["independence_band"]


def test_kannisto_extension_is_exact_for_a_logistic_hazard():
    ages = np.arange(20, 100)
    true_m = 1 / (1 + np.exp(-(-10.5 + 0.105 * np.arange(20, 121))))
    extended = tables.kannisto_extend(np.log(true_m[:80]), ages)
    assert np.exp(extended) == pytest.approx(true_m, rel=1e-9)


def test_cohort_reads_the_diagonal():
    surface = np.tile(np.arange(101) / 1000, (101, 1)) + np.arange(101)[:, None] / 100_000
    q = tables.cohort_q(surface, 20, 60)
    assert q[0] == pytest.approx(surface[40, 0])
    assert q[5] == pytest.approx(surface[45, 5])
    assert q[-1] == 1.0
    assert len(q) == tables.OMEGA - 60 + 1


def test_flooring_removes_only_projected_deterioration():
    ages, years, *_, m = synthetic_surface()
    model = leecarter.fit(m, ages, years)
    bx = model.bx.copy()
    bx[:5] = -0.01
    worse = leecarter.LeeCarter(
        ages, years, model.ax, bx, model.kt, model.drift, model.sigma, model.explained
    )
    jump_off = np.log(m[:, -1])
    floored = Basis.from_model(worse, jump_off, 2014)
    raw = Basis.from_model(worse, jump_off, 2014, floor_bx=False)
    assert floored.bx.min() == 0.0
    assert raw.surface()[0, 10] > floored.surface()[0, 10]
    assert raw.surface()[40, 10] == pytest.approx(floored.surface()[40, 10])


def table_rows(m: float = 0.01) -> list[dict[str, str]]:
    q = round(1 - np.exp(-m), 5)
    survivors, rows = 100_000.0, []
    for age in range(100):
        rows.append(
            {
                "Age": str(age),
                "AgeInt": "1",
                "m(x)": str(m),
                "q(x)": str(q),
                "l(x)": str(round(survivors)),
            }
        )
        survivors *= 1 - q
    return rows


def test_data_checks_accept_a_consistent_table():
    assert data.check_table(table_rows(), "synthetic").shape == (100,)


@pytest.mark.parametrize(
    "corrupt",
    [
        lambda rows: rows[:-1],
        lambda rows: rows[:50] + [rows[50] | {"l(x)": "99999"}] + rows[51:],
        lambda rows: rows[:50] + [rows[50] | {"m(x)": "0"}] + rows[51:],
        lambda rows: rows[:50] + [rows[50] | {"q(x)": "0.5"}] + rows[51:],
        lambda rows: [row | {"m(x)": str(1000 * float(row["m(x)"]))} for row in rows],
        lambda rows: rows + [rows[50]],
    ],
    ids=[
        "missing age",
        "survivors increase",
        "zero rate",
        "q inconsistent with l",
        "m per thousand",
        "age listed twice",
    ],
)
def test_data_checks_reject_a_broken_table(corrupt):
    with pytest.raises(data.DataError):
        data.check_table(corrupt(table_rows()), "synthetic")


def test_missing_download_says_how_to_get_it(tmp_path):
    with pytest.raises(data.DataError, match="download_data"):
        data.load(tmp_path / "USA.zip")


def synthetic_m(year: int, level: float = 1.0) -> np.ndarray:
    ages = np.arange(100)
    return level * (0.002 + 0.00004 * ages**2) * (1 - 0.012 * (year - 1997))


def test_repeated_tables_are_found_exact_or_rounded():
    years = np.arange(2000, 2004)
    m = np.round(np.column_stack([synthetic_m(year) for year in years]), 5)
    assert data.repeated_tables(m, years) == []
    m[:, 2] = m[:, 1]
    assert data.repeated_tables(m, years) == [
        {"years": [2001, 2002], "ages_identical": 100, "max_abs_difference": 0.0}
    ]
    m[::3, 2] += 0.00001
    (pair,) = data.repeated_tables(m, years)
    assert pair["years"] == [2001, 2002]
    assert pair["ages_identical"] == 66
    assert pair["max_abs_difference"] == pytest.approx(0.00001)


def write_archive(path, copies: dict[int, int], scale: dict[int, float] | None = None) -> None:
    """A synthetic USA.zip; copies maps a year to the year whose table it repeats.

    scale multiplies a year's rates. e(x)Orig is a made-up figure that only has to be read.
    """
    columns = ["Region", "Residence", "Ethnicity", "SocDem", "Ref-ID", "Year1", "Year2"]
    columns += ["TypeLT", "Sex", "Age", "AgeInt", "m(x)", "q(x)", "l(x)", "e(x)Orig"]
    text = io.StringIO()
    writer = csv.DictWriter(text, fieldnames=columns)
    writer.writeheader()
    for sex, level in (("1", 1.0), ("2", 0.8)):
        for year in data.YEARS:
            survivors = 100_000.0
            source = synthetic_m(copies.get(int(year), int(year)), level)
            source = source * (scale or {}).get(int(year), 1.0)
            for age, m in enumerate(np.round(source, 5)):
                q = round(float(m / (1 + 0.5 * m)), 5)
                writer.writerow(
                    data.NATIONAL
                    | {"Ref-ID": f"{year}", "Year1": year, "Year2": year, "TypeLT": "1"}
                    | {"Sex": sex, "Age": age, "AgeInt": "1", "m(x)": m, "q(x)": q}
                    | {"l(x)": round(survivors), "e(x)Orig": f"{level * 20 + year - 2000:.2f}"}
                )
                survivors *= 1 - q
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("USA.csv", text.getvalue())


def test_a_copied_year_is_left_out_of_every_fit(tmp_path):
    write_archive(tmp_path / "USA.zip", {2017: 2016})
    md = data.load(tmp_path / "USA.zip")
    assert md.excluded_years == (2017,)
    assert md.audit["excluded_years"] == [2017]
    assert [pair["sex"] for pair in md.audit["repeated_tables"]] == ["male", "female"]
    assert md.audit["smallest_other_median_change"] > data.SAME_TABLE_TOLERANCE
    assert pipeline.observation_years(md, 2015, 2019).tolist() == [2015, 2016, 2018, 2019]
    assert 2017 not in pipeline.fit_years(md, "male", *pipeline.FIT_YEARS).years
    with pytest.raises(data.DataError, match="repeated"):
        pipeline.study(replace(md, excluded_years=(2019,)))


def test_the_smallest_other_change_ignores_both_neighbours_of_a_copy(tmp_path):
    # 2018 is almost the same as the copy in 2017, which is not a pair of usable years.
    write_archive(tmp_path / "USA.zip", {2017: 2016, 2018: 2016}, {2018: 1.002})
    md = data.load(tmp_path / "USA.zip")
    assert md.excluded_years == (2017,)
    assert md.audit["smallest_other_median_change"] > 0.005
    assert md.published_e["male"].tolist() == [20.0 + year - 2000 for year in data.YEARS]
    assert md.published_e["female"][0] == pytest.approx(13.0)


def test_the_expectancy_check_compares_every_table_with_its_source(tmp_path):
    write_archive(tmp_path / "USA.zip", {})
    md = data.load(tmp_path / "USA.zip")
    ours = {
        sex: np.array([pipeline.observed_e(md, sex, int(y), 65) for y in md.years])
        for sex in data.SEXES
    }
    shifted = {sex: ours[sex] - 0.01 for sex in data.SEXES}
    found = pipeline.expectancy_against_source(replace(md, published_e=shifted))
    assert (found["age"], found["tables"]) == (65, 2 * len(data.YEARS))
    assert found["mean_gap"] == pytest.approx(0.01)
    assert found["largest_gap"] == pytest.approx(0.01)


def worsening_surface() -> tuple[np.ndarray, np.ndarray]:
    """An exact Lee-Carter surface whose rates rise with time at young and very old ages."""
    ages, years, ax, *_ = synthetic_surface()
    bx = np.where((ages < 40) | (ages >= 95), -0.5, 2.0)
    bx = bx / bx.sum()
    kt = -0.8 * (years - years.mean())
    return ages, np.exp(ax[:, None] + np.outer(bx, kt))


def test_no_projected_rate_rises_with_time_at_any_age():
    ages, m = worsening_surface()
    model = leecarter.fit(m, ages, np.arange(2000, 2015))
    floored = Basis.from_model(model, np.log(m[:, -1]), 2014)
    raw = Basis.from_model(model, np.log(m[:, -1]), 2014, floor_bx=False)
    assert model.drift < 0
    assert floored.surface().shape[0] == tables.OMEGA - 20 + 1
    assert np.all(np.diff(floored.surface(), axis=1) <= 1e-15)
    assert np.any(np.diff(raw.surface(), axis=1) > 0)


def test_simulated_paths_follow_the_central_basis_when_there_is_no_noise():
    ages, m = worsening_surface()
    model = leecarter.fit(m, ages, np.arange(2000, 2015))
    basis = Basis.from_model(model, np.log(m[:, -1]), 2014)
    floored = replace(model, bx=basis.bx)
    horizon = tables.OMEGA - 20 + 1
    changes = np.tile(model.drift * np.arange(1, horizon + 1), (2, 1))
    for age in (45, 65, 99):
        paths = longevity.cohort_q_paths(floored, basis.jump_off_log_m, changes, age)
        assert paths[:, 0] == pytest.approx(basis.q_from_age(age), rel=1e-12)
        assert paths[:, 1] == pytest.approx(paths[:, 0])


def test_the_backtest_tests_the_floored_projection_used_for_pricing():
    years = data.YEARS
    ages = np.arange(100)
    ax = -9 + 0.09 * (ages - 20)
    bx = np.where(ages < 40, -0.5, 2.0) / np.where(ages < 40, -0.5, 2.0)[20:].sum()
    m = np.exp(ax[:, None] + np.outer(bx, -0.8 * (years - years.mean())))
    md = data.MortalityData(ages, years, {"male": m}, {}, excluded_years=(2017,))
    result = pipeline.backtest(md, "male")
    assert result["test_years"] == [2010, 2011, 2012, 2013, 2014, 2015, 2016, 2018, 2019]
    # The data follow Lee-Carter exactly, so only the floor at ages 20-39 can miss them.
    assert result["lee_carter_unfloored"]["rmse_log_m"] == pytest.approx(0.0, abs=1e-9)
    missed = np.outer(bx[20:40], -0.8 * (np.array(result["test_years"]) - 2009))
    expected = np.sqrt(np.sum(missed**2) / (80 * len(result["test_years"])))
    assert result["lee_carter"]["rmse_log_m"] == pytest.approx(expected)
