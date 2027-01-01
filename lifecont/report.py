"""Fill the Markdown templates with numbers taken from the study results."""

import math
import re
from pathlib import Path


def _money(value: float) -> str:
    sign = "-" if value < 0 else ""
    return f"{sign}${abs(value):,.0f}"


def _pct(value: float, digits: int = 1) -> str:
    return f"{100 * value:.{digits}f}%"


def _runs(ages: list[int]) -> list[list[int]]:
    """Split sorted ages into runs of consecutive ages."""
    runs: list[list[int]] = []
    for age in ages:
        if runs and age == runs[-1][-1] + 1:
            runs[-1].append(age)
        else:
            runs.append([age])
    return runs


def _ranges(ages: list[int]) -> str:
    """Ages as text: [25, 26, 27, 95, 96] reads "25-27 and 95-96"."""
    return " and ".join(f"{r[0]}-{r[-1]}" if len(r) > 1 else str(r[0]) for r in _runs(ages))


def _data_values(study: dict) -> dict[str, str]:
    """The repeated table and what the choice about it changes."""
    quality = study["data_quality"]
    repeats = {pair["sex"]: pair for pair in quality["repeated_tables"]}
    if sorted(repeats) != ["female", "male"] or repeats["male"]["years"] != repeats["female"][
        "years"
    ]:
        raise ValueError("docs/templates describe one repeated year per sex; revise them")
    published, kept, earlier = (
        quality["sensitivity"][name]["male"]
        for name in ("published", "repeated_table_kept", "earlier_copy_excluded")
    )
    first, second = repeats["male"]["years"]
    values = {
        "REPEAT_FIRST": str(first),
        "REPEAT_SECOND": str(second),
        "M_REPEAT_SAME": str(repeats["male"]["ages_identical"]),
        "F_REPEAT_SAME": str(repeats["female"]["ages_identical"]),
        "F_REPEAT_GAP": f"{repeats['female']['max_abs_difference']:.5f}",
        # Quoted as "at least", so rounded down.
        "OTHER_CHANGE": f"{math.floor(1e4 * quality['smallest_other_median_change']) / 100:.2f}%",
    }
    for name, figures in (("", published), ("KEPT_", kept), ("EARLIER_", earlier)):
        values |= {
            f"{name}DQ_DRIFT": f"{figures['drift']:.3f}",
            f"{name}DQ_SIGMA": f"{figures['sigma']:.3f}",
            f"{name}DQ_E65": f"{figures['e65_cohort']:.3f}",
            f"{name}DQ_PREMIUM": f"${figures['gross_premium']:,.2f}",
            f"{name}DQ_STRESS": _pct(figures["stress_995"], 2),
        }
    return values


def context(study: dict) -> dict[str, str]:
    """Format model results and assumptions for the published documents."""
    male, female = study["mortality"]["male"], study["mortality"]["female"]
    test = study["profit_test"]
    assumptions = test["assumptions"]
    annuity = study["longevity"]["by_sex"]["male"]
    hedge = annuity["natural_hedge"]
    values: dict[str, str] = {}
    for sex, section in (("M", male), ("F", female)):
        back = section["backtest"]
        values |= {
            f"{sex}_DRIFT": f"{section['drift']:.3f}",
            f"{sex}_DRIFT_RECENT": f"{section['drift_recent']:.3f}",
            f"{sex}_EXPLAINED": _pct(section["explained_variance"]),
            f"{sex}_E65_STATIC": f"{section['e65_static']:.2f}",
            f"{sex}_E65_COHORT": f"{section['e65_cohort']:.2f}",
            f"{sex}_E65_RECENT": f"{section['e65_cohort_recent_trend']:.2f}",
            f"{sex}_BT_LC": f"{back['lee_carter']['rmse_log_m']:.4f}",
            f"{sex}_BT_FLAT": f"{back['no_improvement']['rmse_log_m']:.4f}",
            f"{sex}_BT_E_LC": f"{back['lee_carter']['mean_abs_error_e65']:.2f}",
            f"{sex}_BT_E_FLAT": f"{back['no_improvement']['mean_abs_error_e65']:.2f}",
            f"{sex}_COVID_FORECAST": f"{section['pandemic']['2020']['forecast']:.2f}",
            f"{sex}_COVID_OBSERVED": f"{section['pandemic']['2020']['observed']:.2f}",
            f"{sex}_E65_2023": f"{section['e65_observed']['2023']:.2f}",
            f"{sex}_E65_2019": f"{section['e65_observed']['2019']:.2f}",
            f"{sex}_E65_COHORT3": f"{section['e65_cohort']:.3f}",
            f"{sex}_E65_UNFLOORED3": f"{section['e65_cohort_unfloored']:.3f}",
            f"{sex}_FLOORED": _ranges(section["ages_with_negative_bx"]),
            f"{sex}_HELD_FROM": str(_runs(section["ages_with_negative_bx"])[-1][0]),
            f"{sex}_TERM30": f"{section['flooring']['term20_premium_per_1000']:.3f}",
            f"{sex}_TERM30_RAW": (
                f"{section['flooring']['term20_premium_per_1000_unfloored']:.3f}"
            ),
            f"{sex}_BT_LC_RAW": f"{back['lee_carter_unfloored']['rmse_log_m']:.4f}",
            f"{sex}_STEP_RHO": f"{section['step_diagnostics']['lag1_autocorrelation']:.2f}",
        }
    steps = male["step_diagnostics"]
    gap = study["data_quality"]["expectancy_against_source"]["largest_gap"]
    values |= {
        "STEPS": str(steps["steps"]),
        "STEP_BAND": f"{steps['independence_band']:.2f}",
        "M_DRIFT_BEFORE": f"{steps['drift_before']:.3f}",
        # Quoted as "within", so rounded up.
        "E65_GAP": f"{math.ceil(1000 * gap) / 1000:.3f}",
    }
    tested = male["backtest"]["test_years"]
    left_out = [str(y) for y in range(tested[0], tested[-1] + 1) if y not in tested]
    values["BT_SPAN"] = f"{tested[0]}-{tested[-1]}" + (
        f" without {', '.join(left_out)}" if left_out else ""
    )
    values |= _data_values(study)
    values |= {
        "VAL_INTEREST": _pct(assumptions["valuation_interest"]),
        "LAPSE_FIRST": _pct(assumptions["lapse_first_year"], 0),
        "LAPSE_LATER": _pct(assumptions["lapse_later_years"], 0),
        "INIT_EXPENSE": _money(assumptions["initial_expense"]),
        "INIT_SHARE": _pct(assumptions["initial_expense_of_premium"], 0),
        "RENEWAL_EXPENSE": _money(assumptions["renewal_expense"]),
        "RENEWAL_SHARE": _pct(assumptions["renewal_expense_of_premium"], 0),
        "INFLATION": _pct(assumptions["expense_inflation"], 0),
        "FIRST_YEAR_CASH": _money(test["first_year_cash"]),
    }
    values |= {
        "PRODUCT": test["product"],
        "COVER": _money(assumptions["sum_assured"]),
        "EARNED": _pct(assumptions["earned_rate"]),
        "HURDLE": _pct(assumptions["hurdle_rate"], 0),
        "SEED": str(study["longevity"]["seed"]),
        "OMEGA": str(study["settings"]["omega"]),
        "PREMIUM": f"${test['gross_premium']:,.2f}",
        "NET_PREMIUM": f"${test['net_premium_valuation_basis']:,.2f}",
        "NPV": _money(test["npv"]),
        "MARGIN": _pct(test["margin"]),
        "IRR": _pct(test["irr"]),
        "PAYBACK": str(test["payback_year"]),
        "STRAIN": _money(test["profit_signature"][0]),
        "A_STATIC": f"{annuity['annuity_static']:.4f}",
        "A_CENTRAL": f"{annuity['annuity_central']:.4f}",
        "A_RECENT": f"{annuity['annuity_recent_trend']:.4f}",
        "IMPROVEMENT_COST": _pct(annuity["improvement_cost"]),
        "STRESS": _pct(annuity["stress_995"], 2),
        "FLOOR": _pct(annuity["systematic_floor_over_mean"], 2),
        "SD_10": _pct(annuity["pooled_sd_over_mean"]["10"]),
        "SD_100": _pct(annuity["pooled_sd_over_mean"]["100"]),
        "SD_10000": _pct(annuity["pooled_sd_over_mean"]["10000"], 2),
        "SHARE_BELOW_STATIC": _pct(annuity["share_below_static"], 2),
        "DF": str(annuity["drift_degrees_of_freedom"]),
        "HEDGE_AGE": str(hedge["insurance_age"]),
        "HEDGE_UNITS": f"{hedge['units']:.1f}",
        "HEDGE_PAID_UP": f"{hedge['paid_up_units']:.1f}",
        "HEDGE_REDUCTION": _pct(hedge["variance_reduction"]),
        "HEDGE_CORRELATION": f"{hedge['correlation']:.2f}",
        "PATHS": f"{study['longevity']['paths']:,}",
        "INTEREST": _pct(study["settings"]["interest"]),
    }
    by_name = {s["scenario"]: s for s in test["sensitivities"]}
    values["LAPSE_UP_NPV"] = _money(by_name["Lapses x1.5"]["npv"])
    values["LAPSE_DOWN_NPV"] = _money(by_name["Lapses x0.5"]["npv"])
    mortality_up = by_name["Mortality +10%"]
    values["MORTALITY_UP"] = mortality_up["scenario"]
    values["MORTALITY_UP_NPV"] = _money(mortality_up["npv"])
    sized, on_trend = hedge["finite_pool_hedge"], hedge["finite_pool_reduction"]
    for lives in ("100", "1000"):
        values |= {
            f"HEDGE_UNITS_{lives}": f"{sized[lives]['units']:.1f}",
            f"SIZED_{lives}": _pct(sized[lives]["variance_reduction"]),
            f"POOL_{lives}": _pct(on_trend[lives]),
        }
    values["HEDGE_POOL_ROWS"] = "\n".join(
        f"| {int(lives):,} | {pool['units']:.1f} | {_pct(pool['variance_reduction'])} | "
        f"{_pct(on_trend[lives])} |"
        for lives, pool in sized.items()
    )
    values["SENSITIVITY_ROWS"] = "\n".join(
        f"| {s['scenario']} | {_money(s['npv'])} | {_pct(s['margin'])} |"
        for s in test["sensitivities"]
    )
    values["PRICING_ROWS"] = "\n".join(
        f"| {r['sex']} | {r['age']} | {r['whole_life_premium_per_1000']:.2f} | "
        f"{r['term20_premium_per_1000']:.2f} | {r['annuity_due']:.3f} |"
        for r in study["pricing"]
    )
    return values


def render(template: Path, target: Path, values: dict[str, str]) -> None:
    text = template.read_text(encoding="utf-8")
    missing = sorted(set(re.findall(r"\{\{(\w+)\}\}", text)) - set(values))
    if missing:
        raise KeyError(f"{template.name} uses unknown tokens: {missing}")
    text = re.sub(r"\{\{(\w+)\}\}", lambda match: values[match.group(1)], text)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8", newline="\n")
