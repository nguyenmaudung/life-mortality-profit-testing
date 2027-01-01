"""Fill the Markdown templates with numbers taken from the study results."""

import re
from pathlib import Path


def _money(value: float) -> str:
    sign = "-" if value < 0 else ""
    return f"{sign}${abs(value):,.0f}"


def _pct(value: float, digits: int = 1) -> str:
    return f"{100 * value:.{digits}f}%"


def context(study: dict) -> dict[str, str]:
    """Format model results and assumptions for the published documents."""
    male, female = study["mortality"]["male"], study["mortality"]["female"]
    test = study["profit_test"]
    assumptions = test["assumptions"]
    annuity = study["longevity"]["by_sex"]["male"]
    values: dict[str, str] = {}
    for sex, section in (("M", male), ("F", female)):
        back = section["backtest"]
        values |= {
            f"{sex}_DRIFT": f"{section['drift']:.3f}",
            f"{sex}_DRIFT_RECENT": f"{section['drift_recent']:.3f}",
            f"{sex}_EXPLAINED": _pct(section["explained_variance"]),
            f"{sex}_E65_STATIC": f"{section['e65_static']:.2f}",
            f"{sex}_E65_COHORT": f"{section['e65_cohort']:.2f}",
            f"{sex}_E65_UNFLOORED": f"{section['e65_cohort_unfloored']:.2f}",
            f"{sex}_E65_RECENT": f"{section['e65_cohort_recent_trend']:.2f}",
            f"{sex}_BT_LC": f"{back['lee_carter']['rmse_log_m']:.4f}",
            f"{sex}_BT_FLAT": f"{back['no_improvement']['rmse_log_m']:.4f}",
            f"{sex}_BT_E_LC": f"{back['lee_carter']['mean_abs_error_e65']:.2f}",
            f"{sex}_BT_E_FLAT": f"{back['no_improvement']['mean_abs_error_e65']:.2f}",
            f"{sex}_COVID_FORECAST": f"{section['pandemic']['2020']['forecast']:.2f}",
            f"{sex}_COVID_OBSERVED": f"{section['pandemic']['2020']['observed']:.2f}",
            f"{sex}_E65_2023": f"{section['e65_observed']['2023']:.2f}",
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
        "STRESS": _pct(annuity["stress_995"]),
        "FLOOR": _pct(annuity["systematic_floor_over_mean"], 2),
        "SD_10": _pct(annuity["pooled_sd_over_mean"]["10"]),
        "SD_100": _pct(annuity["pooled_sd_over_mean"]["100"]),
        "SD_10000": _pct(annuity["pooled_sd_over_mean"]["10000"], 2),
        "HEDGE_UNITS": f"{annuity['natural_hedge']['units']:.1f}",
        "HEDGE_REDUCTION": _pct(annuity["natural_hedge"]["variance_reduction"]),
        "HEDGE_CORRELATION": f"{annuity['natural_hedge']['correlation']:.2f}",
        "PATHS": f"{study['longevity']['paths']:,}",
        "INTEREST": _pct(study["settings"]["interest"]),
    }
    by_name = {s["scenario"]: s for s in test["sensitivities"]}
    values["LAPSE_UP_NPV"] = _money(by_name["Lapses x1.5"]["npv"])
    values["LAPSE_DOWN_NPV"] = _money(by_name["Lapses x0.5"]["npv"])
    mortality_up = by_name["Mortality +10%"]
    values["MORTALITY_UP"] = mortality_up["scenario"]
    values["MORTALITY_UP_NPV"] = _money(mortality_up["npv"])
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
