"""Lee-Carter, old-age extension and data checks on data with known answers."""

import numpy as np
import pytest

from lifecont import data, leecarter, tables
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
    ],
    ids=["missing age", "survivors increase", "zero rate", "q inconsistent with l"],
)
def test_data_checks_reject_a_broken_table(corrupt):
    with pytest.raises(data.DataError):
        data.check_table(corrupt(table_rows()), "synthetic")


def test_missing_download_says_how_to_get_it(tmp_path):
    with pytest.raises(data.DataError, match="download_data"):
        data.load(tmp_path / "USA.zip")
