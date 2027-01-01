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
PANDEMIC_YEARS = (2020, 2021, 2022, 2023)
JUMP_OFF_YEAR = 2023
INTEREST = 0.045
PRICING_AGES = (30, 40, 50, 60)
ISSUE_AGE = 40
ANNUITY_AGE = 65
HEDGE_AGE = 45
HEDGE_POOLS = (100, 1_000, 10_000)  # lives in each book
N_PATHS = 5_000
SEED = 42


def column(md: data.MortalityData, sex: str, year: int) -> np.ndarray:
    """Observed ln m at ages 20-99 in one calendar year."""
    return np.log(md.m[sex][AGES, int(year - md.years[0])])


def observation_years(md: data.MortalityData, first: int, last: int) -> np.ndarray:
    """Calendar years in [first, last] whose table is not a repeat of another year's."""
    use = (md.years >= first) & (md.years <= last) & ~np.isin(md.years, md.excluded_years)
    return md.years[use]


def fit_years(md: data.MortalityData, sex: str, first: int, last: int) -> leecarter.LeeCarter:
    years = observation_years(md, first, last)
    return leecarter.fit(md.m[sex][np.ix_(AGES, years - md.years[0])], AGES, years)


def period_e(log_m_to_omega: np.ndarray, age: int) -> float:
    """Period life expectancy at `age` from one year's ln m at ages 20..OMEGA."""
    q = tables.q_from_log_m(log_m_to_omega[age - AGES[0] :]).copy()
    q[-1] = 1.0
    return tables.life_expectancy(q)


def observed_e(md: data.MortalityData, sex: str, year: int, age: int) -> float:
    return period_e(tables.kannisto_extend(column(md, sex, year), AGES), age)


def backtest(md: data.MortalityData, sex: str) -> dict:
    """Fit to 2009, forecast 2010-2019 and compare with holding the 2009 table flat.

    The forecast is the projection used for pricing (b(x) floored at zero, closed to OMEGA
    the same way); the unfloored Lee-Carter forecast is reported beside it.
    """
    first, last = BACKTEST_YEARS
    model = fit_years(md, sex, first, last)
    start = column(md, sex, last)
    basis = Basis.from_model(model, start, last)
    raw = Basis.from_model(model, start, last, floor_bx=False)
    years = observation_years(md, last + 1, FIT_YEARS[1])
    observed = np.column_stack([column(md, sex, y) for y in years])
    horizon, steps = FIT_YEARS[1] - last, years - last - 1
    e_observed = [observed_e(md, sex, y, ANNUITY_AGE) for y in years]

    def evaluate(projection: Basis, improvement: bool = True) -> tuple[dict, list[float]]:
        predicted = projection.log_m(horizon, improvement)[:, steps]
        e_predicted = [period_e(predicted[:, k], ANNUITY_AGE) for k in range(len(years))]
        error = predicted[: len(AGES)] - observed
        summary = {
            "rmse_log_m": float(np.sqrt(np.mean(error**2))),
            "mean_error_log_m": float(error.mean()),
            "mean_abs_error_e65": float(np.mean(np.abs(np.subtract(e_predicted, e_observed)))),
        }
        return summary, e_predicted

    lee_carter, e_forecast = evaluate(basis)
    return {
        "fit_years": [first, last],
        "test_years": [int(y) for y in years],
        "lee_carter": lee_carter,
        "lee_carter_unfloored": evaluate(raw)[0],
        "no_improvement": evaluate(basis, improvement=False)[0],
        "e65_observed": e_observed,
        "e65_lee_carter": e_forecast,
    }


def drift_between(model: leecarter.LeeCarter, first: int, last: int) -> float:
    """Average yearly change of the fitted k(t) from one observed year to a later one."""
    start, end = (int(np.flatnonzero(model.years == year)[0]) for year in (first, last))
    return float((model.kt[end] - model.kt[start]) / (last - first))


def recent_drift(model: leecarter.LeeCarter) -> float:
    return drift_between(model, RECENT_FROM, int(model.years[-1]))


def step_diagnostics(model: leecarter.LeeCarter) -> dict:
    """How well the fitted years support the random walk's independent steps."""
    errors = model.innovations
    return {
        "steps": len(errors),
        "lag1_autocorrelation": leecarter.lag1_autocorrelation(errors),
        # The usual large-sample 95% band for the correlation of independent values.
        "independence_band": 1.96 / float(np.sqrt(len(errors))),
        "drift_before": drift_between(model, int(model.years[0]), RECENT_FROM),
    }


def cohort_figures(model: leecarter.LeeCarter, jump_off_log_m: np.ndarray) -> dict:
    """Cohort life expectancy at 65 on each version of the projection."""
    basis = Basis.from_model(model, jump_off_log_m, JUMP_OFF_YEAR)
    raw = Basis.from_model(model, jump_off_log_m, JUMP_OFF_YEAR, floor_bx=False)
    recent = replace(basis, drift=recent_drift(model))
    return {
        "e65_cohort": tables.life_expectancy(basis.q_from_age(ANNUITY_AGE)),
        "e65_cohort_unfloored": tables.life_expectancy(raw.q_from_age(ANNUITY_AGE)),
        "e65_static": tables.life_expectancy(basis.q_from_age(ANNUITY_AGE, improvement=False)),
        "drift_recent": recent.drift,
        "e65_cohort_recent_trend": tables.life_expectancy(recent.q_from_age(ANNUITY_AGE)),
    }


def flooring_impact(model: leecarter.LeeCarter, jump_off_log_m: np.ndarray) -> dict:
    """What flooring b(x) does to the youngest priced 20-year term premium."""
    age = PRICING_AGES[0]
    premiums = [
        1000
        * actuarial.net_premium(
            Basis.from_model(model, jump_off_log_m, JUMP_OFF_YEAR, floor).q_from_age(age),
            INTEREST,
            20,
        )
        for floor in (True, False)
    ]
    return {
        "age": age,
        "term20_premium_per_1000": premiums[0],
        "term20_premium_per_1000_unfloored": premiums[1],
    }


def mortality_section(md: data.MortalityData, sex: str, model: leecarter.LeeCarter) -> dict:
    basis = Basis.from_model(model, column(md, sex, JUMP_OFF_YEAR), JUMP_OFF_YEAR)
    last_fit = FIT_YEARS[1]
    from_2019 = Basis.from_model(model, column(md, sex, last_fit), last_fit).log_m(
        len(PANDEMIC_YEARS)
    )
    return {
        "drift": model.drift,
        "sigma": model.sigma,
        "explained_variance": model.explained,
        "ages_with_negative_bx": [int(a) for a in AGES[model.bx < 0]],
        "ax": model.ax.tolist(),
        "bx": model.bx.tolist(),
        "kt": model.kt.tolist(),
        "step_diagnostics": step_diagnostics(model),
        "projection": {
            "jump_off_year": JUMP_OFF_YEAR,
            "bx": basis.bx.tolist(),
            "jump_off_log_m": basis.jump_off_log_m.tolist(),
        },
        "e65_observed": {
            str(int(y)): observed_e(md, sex, y, ANNUITY_AGE)
            for y in observation_years(md, int(md.years[0]), int(md.years[-1]))
        },
        **cohort_figures(model, basis.jump_off_log_m),
        "flooring": flooring_impact(model, basis.jump_off_log_m),
        "pandemic": {
            str(year): {
                "forecast": period_e(from_2019[:, year - last_fit - 1], ANNUITY_AGE),
                "observed": observed_e(md, sex, year, ANNUITY_AGE),
            }
            for year in PANDEMIC_YEARS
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


def profit_section(basis: Basis, recent: Basis, excluded_years: tuple[int, ...]) -> dict:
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
    first_expense = float(profit.expenses(base, premium)[0])
    for name, (assumptions, experience) in scenarios.items():
        # The premium and the reserving basis stay as priced; only experience changes.
        outcome = profit.profit_test(experience, premium, assumptions, reserve_q=q)
        sensitivities.append(
            {"scenario": name, "npv": outcome["npv"], "margin": outcome["margin"]}
        )
    return {
        "product": f"{base.term}-year level term, male, issue age {ISSUE_AGE}",
        "assumptions": asdict(base),
        "basis": {
            "jump_off_year": basis.jump_off_year,
            "fit_years": list(FIT_YEARS),
            "excluded_years": list(excluded_years),
        },
        "gross_premium": premium,
        "first_year_cash": premium - first_expense,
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
            "share_below_static": float(np.mean(expected < static)),
            "drift_degrees_of_freedom": model.degrees_of_freedom,
            "natural_hedge": natural_hedge(floored, basis, changes, expected, second),
        }
    return section


def natural_hedge(
    model: leecarter.LeeCarter,
    basis: Basis,
    changes: np.ndarray,
    annuity_mean: np.ndarray,
    annuity_second: np.ndarray,
) -> dict:
    """Annual-premium whole life as a hedge, priced at the net premium on the central basis."""
    paths = longevity.cohort_q_paths(model, basis.jump_off_log_m, changes, HEDGE_AGE)
    premium = actuarial.net_premium(basis.q_from_age(HEDGE_AGE), INTEREST)
    policy_mean, policy_variance = longevity.whole_life_loss_moments(paths, INTEREST, premium)
    hedge = longevity.minimum_variance_hedge(annuity_mean, policy_mean)
    paid_up = longevity.minimum_variance_hedge(
        annuity_mean, longevity.whole_life_loss_moments(paths, INTEREST)[0]
    )
    books = (annuity_mean, annuity_second - annuity_mean**2, policy_mean, policy_variance)
    return {
        "insurance_age": HEDGE_AGE,
        "annual_premium_per_1000": 1000 * premium,
        **hedge,
        "paid_up_units": paid_up["units"],
        # With random deaths: the units above, sized on the shared trend alone, and then
        # units re-sized for each pool.
        "finite_pool_reduction": {
            str(n): longevity.finite_pool_reduction(*books, hedge["units"], n) for n in HEDGE_POOLS
        },
        "finite_pool_hedge": {
            str(n): longevity.finite_pool_hedge(*books, n) for n in HEDGE_POOLS
        },
    }


def headline_figures(md: data.MortalityData) -> dict:
    """The figures that move most with the choice of years in the fit."""
    figures = {}
    for sex in data.SEXES:
        model = fit_years(md, sex, *FIT_YEARS)
        cohort = cohort_figures(model, column(md, sex, JUMP_OFF_YEAR))
        figures[sex] = {
            "drift": model.drift,
            "sigma": model.sigma,
            "e65_cohort": cohort["e65_cohort"],
        }
    male = fit_years(md, "male", *FIT_YEARS)
    basis = Basis.from_model(male, column(md, "male", JUMP_OFF_YEAR), JUMP_OFF_YEAR)
    assumptions = profit.Assumptions()
    annuity = longevity_section({"male": male}, {"male": basis})["by_sex"]["male"]
    figures["male"] |= {
        "gross_premium": profit.premium_for_margin(
            basis.q_from_age(ISSUE_AGE), assumptions, assumptions.target_margin
        ),
        "annuity_central": annuity["annuity_central"],
        "stress_995": annuity["stress_995"],
    }
    return figures


def expectancy_against_source(md: data.MortalityData) -> dict:
    """Recomputed period life expectancy less the figure each source table publishes.

    The model reads m(x) only, so this checks how it turns rates into a life expectancy.
    """
    age = data.PUBLISHED_E_AGE
    gaps = np.array(
        [
            observed_e(md, sex, int(year), age) - published
            for sex in data.SEXES
            for year, published in zip(md.years, md.published_e[sex], strict=True)
        ]
    )
    return {
        "age": age,
        "tables": len(gaps),
        "mean_gap": float(gaps.mean()),
        "largest_gap": float(np.abs(gaps).max()),
    }


def data_quality(md: data.MortalityData) -> dict:
    """The repeated tables found by the checks and what the choice about them changes."""
    repeats = md.audit.get("repeated_tables", [])
    earlier = tuple(sorted({pair["years"][0] for pair in repeats}))
    return {
        "excluded_years": list(md.excluded_years),
        "repeated_tables": repeats,
        "smallest_other_median_change": md.audit.get("smallest_other_median_change"),
        "expectancy_against_source": expectancy_against_source(md),
        "sensitivity": {
            "published": headline_figures(md),
            "repeated_table_kept": headline_figures(replace(md, excluded_years=())),
            "earlier_copy_excluded": headline_figures(replace(md, excluded_years=earlier)),
        },
    }


def study(md: data.MortalityData) -> dict:
    anchors = {*FIT_YEARS, BACKTEST_YEARS[1], RECENT_FROM, *PANDEMIC_YEARS, JUMP_OFF_YEAR}
    if anchors & set(md.excluded_years):
        raise data.DataError(f"a year the study starts from is repeated: {md.excluded_years}")
    models = {sex: fit_years(md, sex, *FIT_YEARS) for sex in data.SEXES}
    bases = {
        sex: Basis.from_model(model, column(md, sex, JUMP_OFF_YEAR), JUMP_OFF_YEAR)
        for sex, model in models.items()
    }
    return {
        "settings": {
            "fit_ages": [int(AGES[0]), int(AGES[-1])],
            "fit_years": list(FIT_YEARS),
            "excluded_years": list(md.excluded_years),
            "jump_off_year": JUMP_OFF_YEAR,
            "interest": INTEREST,
            "omega": tables.OMEGA,
        },
        "data_quality": data_quality(md),
        "mortality": {sex: mortality_section(md, sex, models[sex]) for sex in data.SEXES},
        "pricing": pricing_rows(bases),
        "profit_test": profit_section(
            bases["male"],
            replace(bases["male"], drift=recent_drift(models["male"])),
            md.excluded_years,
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
