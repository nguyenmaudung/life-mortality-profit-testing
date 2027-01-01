"""Streamlit explorer for the mortality study. Runs locally and in the browser (stlite)."""

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from lifecont import actuarial, profit
from lifecont.basis import Basis
from lifecont.tables import life_expectancy

ROOT = Path(__file__).resolve().parent
REPO_URL = "https://github.com/nguyenmaudung/life-mortality-profit-testing"
FITTED_AGES = np.arange(20, 100)

st.set_page_config(page_title="Life mortality and profit testing", layout="wide")


@st.cache_data
def load_study() -> dict:
    return json.loads((ROOT / "reports" / "study.json").read_text(encoding="utf-8"))


@st.cache_data
def load_audit() -> dict:
    return json.loads((ROOT / "reports" / "data_audit.json").read_text(encoding="utf-8"))


def basis_for(study: dict, sex: str, trend: str) -> Basis:
    section = study["mortality"][sex]
    projection = section["projection"]
    drift = {"1997-2019 trend": section["drift"], "2009-2019 trend": section["drift_recent"]}.get(
        trend, 0.0
    )
    return Basis(
        ages=FITTED_AGES,
        bx=np.array(projection["bx"]),
        jump_off_log_m=np.array(projection["jump_off_log_m"]),
        drift=drift,
        jump_off_year=projection["jump_off_year"],
    )


def line_chart(series: dict[str, tuple], title: str, x_title: str, y_title: str) -> go.Figure:
    figure = go.Figure()
    for name, (x, y) in series.items():
        figure.add_trace(go.Scatter(x=list(x), y=list(y), mode="lines", name=name))
    figure.update_layout(title=title, xaxis_title=x_title, yaxis_title=y_title, height=380)
    return figure


def mortality_tab(study: dict, sex: str) -> None:
    section = study["mortality"][sex]
    left, middle, right = st.columns(3)
    left.metric("e65, 2023 table", f"{section['e65_observed']['2023']:.2f}")
    middle.metric("e65, cohort 2024 (1997-2019 trend)", f"{section['e65_cohort']:.2f}")
    right.metric("e65, cohort 2024 (2009-2019 trend)", f"{section['e65_cohort_recent_trend']:.2f}")

    test = section["backtest"]
    test_years = np.arange(test["test_years"][0], test["test_years"][1] + 1)
    observed = section["e65_observed"]
    pandemic = section["pandemic"]
    st.plotly_chart(
        line_chart(
            {
                "Observed": ([int(y) for y in observed], observed.values()),
                "Backtest (fitted 1997-2009)": (test_years, test["e65_lee_carter"]),
                "Forecast (fitted 1997-2019)": (
                    [int(y) for y in pandemic],
                    [v["forecast"] for v in pandemic.values()],
                ),
            },
            "Period life expectancy at 65",
            "calendar year",
            "years",
        )
    )
    st.warning(
        "Backtest 2010-2019: Lee-Carter fitted to 2009 had an RMSE of ln m of "
        f"{test['lee_carter']['rmse_log_m']:.4f}, against "
        f"{test['no_improvement']['rmse_log_m']:.4f} for simply holding the 2009 table. "
        "US improvement slowed after 2010."
    )
    st.plotly_chart(
        line_chart(
            {"b(x)": (FITTED_AGES, section["bx"])},
            "How strongly each age moves with the mortality index",
            "age",
            "b(x)",
        )
    )


def pricing_tab(study: dict, sex: str, interest: float) -> None:
    left, middle, right = st.columns(3)
    age = left.slider("Issue age", 20, 70, 40, key="price_age")
    product = middle.selectbox("Product", ["20-year term", "Whole life"], key="price_product")
    trend = right.selectbox(
        "Mortality improvement",
        ["1997-2019 trend", "2009-2019 trend", "none"],
        key="price_trend",
    )
    q = basis_for(study, sex, trend).q_from_age(age)
    term = 20 if product == "20-year term" else None
    one, two, three, four = st.columns(4)
    premium = 1000 * actuarial.net_premium(q, interest, term)
    one.metric("Net premium per 1,000", f"{premium:.3f}")
    two.metric("Value of benefit per 1,000", f"{1000 * actuarial.insurance(q, interest, term):.2f}")
    three.metric("Annuity-due factor", f"{actuarial.annuity_due(q, interest, term):.3f}")
    four.metric("Life expectancy at issue", f"{life_expectancy(q):.2f}")
    values = 1000 * actuarial.reserves(q, interest, term)
    st.plotly_chart(
        line_chart(
            {"Net premium reserve": (np.arange(len(values)), values)},
            "Reserve per 1,000 of sum assured",
            "policy year",
            "reserve",
        )
    )
    st.caption(
        "Net premiums on population mortality (no expenses or margin). Insured lives usually "
        "die later than the general population."
    )


def profit_tab(study: dict) -> None:
    test = study["profit_test"]
    base = profit.Assumptions(**test["assumptions"])
    st.subheader(test["product"])
    left, middle, right = st.columns(3)
    premium = left.number_input(
        "Gross annual premium (USD)",
        min_value=500.0,
        max_value=10_000.0,
        value=round(test["gross_premium"], 2),
        step=25.0,
        key="premium",
    )
    mortality = middle.slider("Experience mortality, % of priced", 70, 150, 100, key="mortality")
    lapses = right.slider("Lapse rates, % of priced", 0, 300, 100, key="lapses")
    earned = left.slider("Earned rate, %", 2.0, 7.0, 100 * base.earned_rate, 0.25, key="earned")
    hurdle = middle.slider("Hurdle rate, %", 5.0, 20.0, 100 * base.hurdle_rate, 0.5, key="hurdle")
    expense = right.slider("Expenses, % of priced", 50, 200, 100, key="expense")

    scale = expense / 100
    assumptions = replace(
        base,
        earned_rate=earned / 100,
        hurdle_rate=hurdle / 100,
        lapse_first_year=min(base.lapse_first_year * lapses / 100, 1.0),
        lapse_later_years=min(base.lapse_later_years * lapses / 100, 1.0),
        initial_expense=base.initial_expense * scale,
        initial_expense_of_premium=base.initial_expense_of_premium * scale,
        renewal_expense=base.renewal_expense * scale,
        renewal_expense_of_premium=base.renewal_expense_of_premium * scale,
    )
    priced_q = basis_for(study, "male", "1997-2019 trend").q_from_age(40)
    experience = np.minimum(priced_q * mortality / 100, 1.0)
    result = profit.profit_test(experience, float(premium), assumptions, reserve_q=priced_q)

    one, two, three, four = st.columns(4)
    one.metric("NPV (USD)", f"{result['npv']:,.0f}")
    two.metric("Profit margin", f"{100 * result['margin']:.2f}%")
    three.metric("IRR", "n/a" if result["irr"] is None else f"{100 * result['irr']:.1f}%")
    four.metric("Discounted payback year", result["payback_year"] or "none")
    years = np.arange(1, assumptions.term + 1)
    figure = go.Figure(go.Bar(x=years, y=result["profit_signature"]))
    figure.update_layout(
        title="Profit signature per policy issued",
        xaxis_title="policy year",
        yaxis_title="USD",
        height=380,
    )
    st.plotly_chart(figure)
    st.caption(
        "Reserves stay on the priced mortality at the valuation rate. More lapses raise profit "
        "here because no cash value is paid: the product is lapse-supported."
    )


def longevity_tab(study: dict, sex: str) -> None:
    section = study["longevity"]["by_sex"][sex]
    one, two, three, four = st.columns(4)
    one.metric("Annuity at 65, no improvement", f"{section['annuity_static']:.3f}")
    two.metric("With projected improvement", f"{section['annuity_central']:.3f}")
    three.metric("99.5th percentile above mean", f"{100 * section['stress_995']:.2f}%")
    four.metric("Longevity floor", f"{100 * section['systematic_floor_over_mean']:.2f}%")

    edges = np.array(section["histogram"]["edges"])
    centres = 0.5 * (edges[:-1] + edges[1:])
    figure = go.Figure(go.Bar(x=centres, y=section["histogram"]["counts"]))
    figure.update_layout(
        title=f"Annuity value across {study['longevity']['paths']:,} simulated trends",
        xaxis_title="present value of 1 a year",
        yaxis_title="paths",
        height=360,
    )
    st.plotly_chart(figure)
    pools = section["pooled_sd_over_mean"]
    st.dataframe(
        pd.DataFrame(
            {
                "Annuitants": [int(n) for n in pools],
                "Standard deviation, % of mean": [100 * v for v in pools.values()],
            }
        ),
        hide_index=True,
    )
    hedge = section["natural_hedge"]
    st.info(
        f"Whole life insurance issued at {hedge['insurance_age']} with a sum assured of "
        f"{hedge['units']:.1f} per 1 of annual annuity removes "
        f"{100 * hedge['variance_reduction']:.0f}% of the variance (correlation "
        f"{hedge['correlation']:.2f}). A one-factor model overstates how well this works."
    )


def data_tab(audit: dict) -> None:
    st.markdown(
        "Source: [Human Life-Table Database](http://www.lifetable.de), US population tables "
        "from the National Center for Health Statistics."
    )
    st.write(f"{audit['tables_checked']} annual tables checked:")
    for check in audit["checks"]:
        st.write(f"- {check}")
    st.markdown(
        "**Limitations:** population mortality, not insured lives; one-factor model that "
        "failed its 2010-2019 backtest against a flat table; lapses and expenses are "
        "assumptions; level interest rates; no capital, tax or reinsurance.\n\n"
        "**Disclosure (ASOP 56 / 23 / 41):** code and text were written with AI assistants. "
        "Numbers come from tested, deterministic Python. No human code review and no review by "
        "a credentialed actuary. Educational use only."
    )


def main() -> None:
    study, audit = load_study(), load_audit()
    with st.sidebar:
        st.header("Settings")
        sex = st.radio("Sex", ["male", "female"], key="sex")
        interest = st.slider("Interest rate, %", 1.0, 8.0, 4.5, 0.25, key="interest") / 100
        st.caption("Interest applies to pricing; the profit test has its own rates.")
        st.markdown(f"[Source code and method]({REPO_URL})")

    st.title("Life mortality, reserves and profit testing")
    st.caption("US population life tables 1997-2023, Lee-Carter projection, life contingencies")
    mortality, pricing, profits, longevity, data_view = st.tabs(
        ["Mortality", "Pricing and reserves", "Profit test", "Longevity risk", "Data and limits"]
    )
    with mortality:
        mortality_tab(study, sex)
    with pricing:
        pricing_tab(study, sex, interest)
    with profits:
        profit_tab(study)
    with longevity:
        longevity_tab(study, sex)
    with data_view:
        data_tab(audit)


main()
