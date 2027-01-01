"""Run the study and write every published number to reports/study.json."""

import json
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np

from lifecont import actuarial, data, leecarter, longevity, profit, tables
from lifecont.basis import Basis

ROOT = Path(__file__).resolve().parent.parent

AGES = np.arange(20, 100)
FIT_YEARS = (1997, 2019)  # the pandemic years are compared with the model, not fitted
BACKTEST_YEARS = (1997, 2009)
RECENT_FROM = 2009  # a slower, last-decade trend, used as a sensitivity
JUMP_OFF_YEAR = 2023
INTEREST = 0.045
PRICING_AGES = (30, 40, 50, 60)
ISSUE_AGE = 40
ANNUITY_AGE = 65
HEDGE_AGE = 45
N_PATHS = 5_000
SEED = 42


def column(md: data.MortalityData, sex: str, year: int) -> np.ndarray:
    """Observed ln m at ages 20-99 in one calendar year."""
    return np.log(md.m[sex][AGES, int(year - md.years[0])])


def fit_years(md: data.MortalityData, sex: str, first: int, last: int) -> leecarter.LeeCarter:
    use = (md.years >= first) & (md.years <= last)
    return leecarter.fit(md.m[sex][np.ix_(AGES, np.flatnonzero(use))], AGES, md.years[use])


def period_e(log_m: np.ndarray, age: int) -> float:
    """Period life expectancy at `age` from one year's rates, extended to OMEGA."""
    q = tables.q_from_log_m(tables.kannisto_extend(log_m, AGES))[age - AGES[0] :].copy()
    q[-1] = 1.0
    return tables.life_expectancy(q)


def backtest(md: data.MortalityData, sex: str) -> dict:
    """Fit to 2009, forecast 2010-2019 and compare with holding the 2009 table flat."""
    first, last = BACKTEST_YEARS
    model = fit_years(md, sex, first, last)
    start = column(md, sex, last)
    years = np.arange(last + 1, FIT_YEARS[1] + 1)
    observed = np.column_stack([column(md, sex, y) for y in years])
    forecast = leecarter.central_log_m(model.bx, model.drift, start, len(years))
    flat = np.repeat(start[:, None], len(years), axis=1)
    e_observed = [period_e(observed[:, k], ANNUITY_AGE) for k in range(len(years))]
    e_forecast = [period_e(forecast[:, k], ANNUITY_AGE) for k in range(len(years))]
    e_flat = [period_e(flat[:, k], ANNUITY_AGE) for k in range(len(years))]

    def summary(predicted: np.ndarray, e_predicted: list[float]) -> dict:
        error = predicted - observed
        return {
            "rmse_log_m": float(np.sqrt(np.mean(error**2))),
            "mean_error_log_m": float(error.mean()),
            "mean_abs_error_e65": float(np.mean(np.abs(np.subtract(e_predicted, e_observed)))),
        }

    return {
        "fit_years": [first, last],
        "test_years": [int(years[0]), int(years[-1])],
        "lee_carter": summary(forecast, e_forecast),
        "no_improvement": summary(flat, e_flat),
        "e65_observed": e_observed,
        "e65_lee_carter": e_forecast,
    }


def recent_drift(model: leecarter.LeeCarter) -> float:
    start = int(np.flatnonzero(model.years == RECENT_FROM)[0])
    return float((model.kt[-1] - model.kt[start]) / (model.years[-1] - RECENT_FROM))


def mortality_section(md: data.MortalityData, sex: str, model: leecarter.LeeCarter) -> dict:
    basis = Basis.from_model(model, column(md, sex, JUMP_OFF_YEAR), JUMP_OFF_YEAR)
    raw = Basis.from_model(model, basis.jump_off_log_m, JUMP_OFF_YEAR, floor_bx=False)
    recent = replace(basis, drift=recent_drift(model))
    pandemic_years = [2020, 2021, 2022, 2023]
    from_2019 = leecarter.central_log_m(
        model.bx, model.drift, column(md, sex, FIT_YEARS[1]), len(pandemic_years)
    )
    return {
        "drift": model.drift,
        "sigma": model.sigma,
        "explained_variance": model.explained,
        "ages_with_negative_bx": [int(a) for a in AGES[model.bx < 0]],
        "ax": model.ax.tolist(),
        "bx": model.bx.tolist(),
        "kt": model.kt.tolist(),
        "projection": {
            "jump_off_year": JUMP_OFF_YEAR,
            "bx": basis.bx.tolist(),
            "jump_off_log_m": basis.jump_off_log_m.tolist(),
        },
        "e65_observed": {
            str(int(y)): period_e(column(md, sex, y), ANNUITY_AGE) for y in md.years
        },
        "e65_cohort": tables.life_expectancy(basis.q_from_age(ANNUITY_AGE)),
        "e65_cohort_unfloored": tables.life_expectancy(raw.q_from_age(ANNUITY_AGE)),
        "e65_static": tables.life_expectancy(basis.q_from_age(ANNUITY_AGE, improvement=False)),
        "drift_recent": recent.drift,
        "e65_cohort_recent_trend": tables.life_expectancy(recent.q_from_age(ANNUITY_AGE)),
        "pandemic": {
            str(year): {
                "forecast": period_e(from_2019[:, k], ANNUITY_AGE),
                "observed": period_e(column(md, sex, year), ANNUITY_AGE),
            }
            for k, year in enumerate(pandemic_years)
        },
        "backtest": backtest(md, sex),
    }


def pricing_rows(bases: dict[str, Basis]) -> list[dict]:
    rows = []
    for sex, basis in bases.items():
        for age in PRICING_AGES:
            q = basis.q_from_age(age)
            rows.append(
                {
                    "sex": sex,
                    "age": age,
                    "whole_life_A": actuarial.insurance(q, INTEREST),
                    "annuity_due": actuarial.annuity_due(q, INTEREST),
                    "whole_life_premium_per_1000": 1000 * actuarial.net_premium(q, INTEREST),
                    "term20_premium_per_1000": 1000 * actuarial.net_premium(q, INTEREST, 20),
                    "whole_life_loss_sd_per_1000": 1000
                    * float(np.sqrt(actuarial.loss_variance(q, INTEREST))),
                }
            )
    return rows


def _scaled(q: np.ndarray, factor: float) -> np.ndarray:
    scaled = np.minimum(q * factor, 1.0)
    scaled[-1] = 1.0
    return scaled


def profit_section(basis: Basis, recent: Basis) -> dict:
    base = profit.Assumptions()
    q = basis.q_from_age(ISSUE_AGE)
    premium = profit.premium_for_margin(q, base, base.target_margin)
    result = profit.profit_test(q, premium, base)
    scenarios = {
        "Mortality +10%": (base, _scaled(q, 1.1)),
        "Mortality -10%": (base, _scaled(q, 0.9)),
        "No mortality improvement": (base, basis.q_from_age(ISSUE_AGE, improvement=False)),
        "Improvement at the 2009-2019 trend": (base, recent.q_from_age(ISSUE_AGE)),
        "Lapses x1.5": (
            replace(
                base,
                lapse_first_year=1.5 * base.lapse_first_year,
                lapse_later_years=1.5 * base.lapse_later_years,
            ),
            q,
        ),
        "Lapses x0.5": (
            replace(
                base,
                lapse_first_year=0.5 * base.lapse_first_year,
                lapse_later_years=0.5 * base.lapse_later_years,
            ),
            q,
        ),
        "Expenses +20%": (
            replace(
                base,
                initial_expense=1.2 * base.initial_expense,
                initial_expense_of_premium=1.2 * base.initial_expense_of_premium,
                renewal_expense=1.2 * base.renewal_expense,
                renewal_expense_of_premium=1.2 * base.renewal_expense_of_premium,
            ),
            q,
        ),
        "Earned rate -1pp": (replace(base, earned_rate=base.earned_rate - 0.01), q),
        "Earned rate +1pp": (replace(base, earned_rate=base.earned_rate + 0.01), q),
        "Hurdle rate 12%": (replace(base, hurdle_rate=0.12), q),
    }
    sensitivities = []
    for name, (assumptions, experience) in scenarios.items():
        # The premium and the reserving basis stay as priced; only experience changes.
        outcome = profit.profit_test(experience, premium, assumptions, reserve_q=q)
        sensitivities.append(
            {"scenario": name, "npv": outcome["npv"], "margin": outcome["margin"]}
        )
    return {
        "product": f"{base.term}-year level term, male, issue age {ISSUE_AGE}",
        "assumptions": asdict(base),
        "gross_premium": premium,
        "net_premium_valuation_basis": base.sum_assured
        * actuarial.net_premium(q, base.valuation_interest, base.term),
        "npv": result["npv"],
        "pv_premiums": result["pv_premiums"],
        "margin": result["margin"],
        "irr": result["irr"],
        "payback_year": result["payback_year"],
        "q": q[: base.term].tolist(),
        "reserve": result["reserve"].tolist(),
        "in_force": result["in_force"].tolist(),
        "profit_vector": result["profit_vector"].tolist(),
        "profit_signature": result["profit_signature"].tolist(),
        "sensitivities": sensitivities,
    }


def longevity_section(models: dict, bases: dict[str, Basis]) -> dict:
    section = {"paths": N_PATHS, "seed": SEED, "interest": INTEREST, "by_sex": {}}
    for sex, model in models.items():
        basis = bases[sex]
        floored = replace(model, bx=basis.bx)
        changes = longevity.simulate(floored, N_PATHS, SEED)
        paths = longevity.cohort_q_paths(floored, basis.jump_off_log_m, changes, ANNUITY_AGE)
        expected, second = longevity.annuity_moments(paths, INTEREST)
        mean = float(expected.mean())
        central = actuarial.annuity_due(basis.q_from_age(ANNUITY_AGE), INTEREST)
        static = actuarial.annuity_due(
            basis.q_from_age(ANNUITY_AGE, improvement=False), INTEREST
        )
        counts, edges = np.histogram(expected, bins=30)
        whole_life = longevity.insurance_value_paths(
            longevity.cohort_q_paths(floored, basis.jump_off_log_m, changes, HEDGE_AGE), INTEREST
        )
        section["by_sex"][sex] = {
            "annuity_static": static,
            "annuity_central": central,
            "improvement_cost": central / static - 1,
            "annuity_mean": mean,
            "annuity_recent_trend": actuarial.annuity_due(
                replace(basis, drift=recent_drift(model)).q_from_age(ANNUITY_AGE), INTEREST
            ),
            "annuity_sd": float(expected.std()),
            "annuity_p005": float(np.quantile(expected, 0.005)),
            "annuity_p995": float(np.quantile(expected, 0.995)),
            "stress_995": float(np.quantile(expected, 0.995) / mean - 1),
            "pooled_sd_over_mean": {
                str(n): longevity.pooled_sd(expected, second, n) / mean
                for n in (10, 100, 1_000, 10_000)
            },
            "systematic_floor_over_mean": float(expected.std()) / mean,
            "histogram": {"edges": edges.tolist(), "counts": counts.tolist()},
            "natural_hedge": {
                "insurance_age": HEDGE_AGE,
                **longevity.minimum_variance_hedge(expected, whole_life),
            },
        }
    return section


def study(md: data.MortalityData) -> dict:
    models = {sex: fit_years(md, sex, *FIT_YEARS) for sex in data.SEXES}
    bases = {
        sex: Basis.from_model(model, column(md, sex, JUMP_OFF_YEAR), JUMP_OFF_YEAR)
        for sex, model in models.items()
    }
    return {
        "settings": {
            "fit_ages": [int(AGES[0]), int(AGES[-1])],
            "fit_years": list(FIT_YEARS),
            "jump_off_year": JUMP_OFF_YEAR,
            "interest": INTEREST,
            "omega": tables.OMEGA,
        },
        "mortality": {sex: mortality_section(md, sex, models[sex]) for sex in data.SEXES},
        "pricing": pricing_rows(bases),
        "profit_test": profit_section(
            bases["male"], replace(bases["male"], drift=recent_drift(models["male"]))
        ),
        "longevity": longevity_section(models, bases),
    }


def _rounded(value):
    if isinstance(value, float):
        return float(f"{value:.10g}")
    if isinstance(value, dict):
        return {key: _rounded(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [_rounded(item) for item in value]
    return value


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(_rounded(payload), indent=1, allow_nan=False)
    path.write_text(text + "\n", encoding="utf-8", newline="\n")
