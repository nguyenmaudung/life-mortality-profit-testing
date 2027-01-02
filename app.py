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
from lifecont.ui import COLORS, chart, header, line_chart, with_gaps

ROOT = Path(__file__).resolve().parent
REPO_URL = "https://github.com/nguyenmaudung/life-mortality-profit-testing"
FITTED_AGES = np.arange(20, 100)

st.set_page_config(page_title="Life mortality and profit testing", page_icon="📊", layout="wide")


def load_study() -> dict:
    """Read the published results and fitted parameters."""
    return json.loads((ROOT / "reports" / "study.json").read_text(encoding="utf-8"))


def load_audit() -> dict:
    """Read validation results without accessing the source archive."""
    return json.loads((ROOT / "reports" / "data_audit.json").read_text(encoding="utf-8"))


def basis_for(study: dict, sex: str, trend: str) -> Basis:
    """Select a projection from the fitted parameters in the study."""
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


def headline(test: dict) -> None:
    """Keep the published case visible while users change individual assumptions."""
    header(
        "Life mortality, reserves and profit testing",
        "How do changes in mortality affect insurance prices, profits and annuity costs?",
    )
    premium, npv, margin, irr = st.columns(4)
    premium.metric("Annual gross premium", f"${test['gross_premium']:,.2f}", border=True)
    npv.metric("Net present value", f"${test['npv']:,.0f}", border=True)
    margin.metric("Base profit margin", f"{test['margin']:.1%}", border=True)
    irr.metric("Internal rate of return", f"{test['irr']:.1%}", border=True)
    st.caption(
        f"Published base case · {test['product']} · "
        f"${test['assumptions']['sum_assured']:,.0f} cover · USD per policy. "
        "The cards stay fixed as you explore scenarios."
    )


def mortality_tab(study: dict, sex: str) -> None:
    """Compare observed period life expectancy with both forecasts."""
    st.caption("Compare observed life expectancy with the forecasts and check the backtest error.")
    section = study["mortality"][sex]
    left, middle, right = st.columns(3)
    left.metric("e65, 2023 table", f"{section['e65_observed']['2023']:.2f}")
    middle.metric("e65, cohort 2024 (1997-2019 trend)", f"{section['e65_cohort']:.2f}")
    right.metric("e65, cohort 2024 (2009-2019 trend)", f"{section['e65_cohort_recent_trend']:.2f}")

    test = section["backtest"]
    test_years = test["test_years"]
    observed = section["e65_observed"]
    pandemic = section["pandemic"]
    excluded = study["settings"]["excluded_years"]
    st.plotly_chart(
        line_chart(
            {
                "Observed": with_gaps([int(y) for y in observed], observed.values(), excluded),
                "Backtest (fitted 1997-2009)": with_gaps(
                    test_years, test["e65_lee_carter"], excluded
                ),
                "Forecast (fitted 1997-2019)": (
                    [int(y) for y in pandemic],
                    [v["forecast"] for v in pandemic.values()],
                ),
            },
            "Period life expectancy at 65",
            "Calendar year",
            "Remaining life (years)",
            "%{fullData.name} · %{y:.2f} years",
            years=True,
        ),
        theme=None,
    )
    if excluded:
        st.caption(
            f"{', '.join(map(str, excluded))} is not plotted or fitted: the source archive "
            "repeats an earlier year's table."
        )
    flat_error = test["no_improvement"]["rmse_log_m"]
    model_error = test["lee_carter"]["rmse_log_m"]
    better = "flat table" if flat_error < model_error else "Lee-Carter forecast"
    st.warning(
        f"**The {better} had lower error in {test_years[0]}–{test_years[-1]}.** "
        f"Root mean square error in log mortality was {flat_error:.4f} with the "
        f"{test['fit_years'][1]} table held flat and {model_error:.4f} with Lee-Carter. "
        "US mortality improvement slowed during the test period."
    )
    st.plotly_chart(
        line_chart(
            {
                "Fitted b(x)": (FITTED_AGES, section["bx"]),
                "Used in projections": (FITTED_AGES, section["projection"]["bx"]),
            },
            "Mortality sensitivity by age",
            "Age (years)",
            "Log mortality change per index unit",
            "%{fullData.name} · age %{x} · %{y:.4f}",
        ),
        theme=None,
    )
    st.caption("Projections set negative b(x) to zero so past rises are not extended.")


def pricing_tab(study: dict, sex: str, interest: float) -> None:
    """Explore net premiums and prospective reserves on the stored basis."""
    st.caption("Change the issue age, cover or mortality trend to compare premiums and reserves.")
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
            "Net premium reserve",
            "Policy year",
            "Reserve (USD per $1,000 of cover)",
            "Reserve · $%{y:,.2f}",
            years=True,
        ),
        theme=None,
    )
    st.caption(
        "Net premiums on population mortality (no expenses or margin). Insured lives usually "
        "die later than the general population."
    )


def scenario_table(test: dict) -> None:
    """Display and export the same published base case and sensitivity results."""
    base = {"scenario": "Base case", "npv": test["npv"], "margin": test["margin"]}
    results = pd.DataFrame([base, *test["sensitivities"]]).rename(
        columns={"scenario": "Scenario", "npv": "NPV (USD)", "margin": "Profit margin"}
    )
    st.subheader("Published profit scenarios")
    st.caption("These scenarios hold the premium and reserves fixed at the published values.")
    st.dataframe(
        results,
        column_config={
            "NPV (USD)": st.column_config.NumberColumn(format="dollar"),
            "Profit margin": st.column_config.NumberColumn(format="percent"),
        },
        hide_index=True,
    )
    st.download_button(
        "Download profit scenarios (CSV)",
        results.to_csv(index=False),
        file_name="profit_scenarios.csv",
        mime="text/csv",
        on_click="ignore",
    )


def profit_tab(study: dict) -> None:
    """Show the adjustable policy and fixed scenario comparison separately."""
    st.caption("Stress the priced policy and see when later profits recover the initial loss.")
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
    shortfall = profit.expenses(assumptions, float(premium))[0] - premium
    if shortfall > 0:
        st.caption(
            f"First-year expenses exceed the first premium by ${shortfall:,.0f}. The model "
            "finances that at the earned rate, not the hurdle rate, which flatters NPV."
        )

    one, two, three, four = st.columns(4)
    one.metric("NPV (USD)", f"{result['npv']:,.0f}")
    two.metric("Profit margin", f"{100 * result['margin']:.2f}%")
    three.metric("IRR", "n/a" if result["irr"] is None else f"{100 * result['irr']:.1f}%")
    four.metric("Discounted payback year", result["payback_year"] or "none")
    years = np.arange(1, assumptions.term + 1)
    signature = result["profit_signature"]
    bars = go.Bar(
        x=years.tolist(),
        y=signature.tolist(),
        marker_color=[COLORS[1] if value < 0 else COLORS[0] for value in signature],
    )
    st.plotly_chart(
        chart(
            go.Figure(bars),
            "Profit per policy issued",
            "Policy year",
            "Expected profit (USD)",
            "Profit · $%{y:,.2f}",
            years=True,
        ),
        theme=None,
    )
    st.caption(
        "Reserves stay on the priced mortality at the valuation rate. More lapses raise profit "
        "here because the product pays no cash value on lapse."
    )
    scenario_table(test)


def longevity_tab(study: dict, sex: str) -> None:
    """Summarize simulated annuity values, pooling and the natural hedge."""
    st.caption("See how much risk remains when more annuitants share the same mortality trend.")
    section = study["longevity"]["by_sex"][sex]
    one, two, three, four = st.columns(4)
    one.metric("Annuity at 65, no improvement", f"{section['annuity_static']:.3f}")
    two.metric("With projected improvement", f"{section['annuity_central']:.3f}")
    three.metric("99.5th percentile above mean", f"{100 * section['stress_995']:.2f}%")
    four.metric("Longevity floor", f"{100 * section['systematic_floor_over_mean']:.2f}%")

    edges = np.array(section["histogram"]["edges"])
    centres = 0.5 * (edges[:-1] + edges[1:])
    bars = go.Bar(x=centres.tolist(), y=section["histogram"]["counts"])
    st.plotly_chart(
        chart(
            go.Figure(bars),
            f"Annuity values across {study['longevity']['paths']:,} simulated trends",
            "Present value (USD per $1 paid annually)",
            "Simulated paths (count)",
            "Bin centre $%{x:.3f} · %{y:,d} paths",
        ),
        theme=None,
    )
    pools = section["pooled_sd_over_mean"]
    st.dataframe(
        pd.DataFrame(
            {
                "Annuitants": [int(n) for n in pools],
                "Standard deviation as a share of mean": list(pools.values()),
            }
        ),
        column_config={
            "Annuitants": st.column_config.NumberColumn(format="localized"),
            "Standard deviation as a share of mean": st.column_config.NumberColumn(
                format="percent"
            ),
        },
        hide_index=True,
    )
    hedge = section["natural_hedge"]
    st.info(
        f"Whole life insurance bought at {hedge['insurance_age']} with level annual premiums, "
        f"with a sum assured of {hedge['units']:.1f} per 1 of annual annuity, removes "
        f"{100 * hedge['variance_reduction']:.0f}% of the systematic variance (correlation "
        f"{hedge['correlation']:.2f}). Random deaths make a small life book noisy, so it calls "
        "for less cover, as the table shows. A one-factor model overstates how well this works."
    )
    hedge_table(hedge)
    st.caption(
        "Simulated: yearly noise and the uncertainty in the drift and volatility of k(t). Not "
        "simulated: b(x), the base table, model form and regime change. "
        f"{100 * section['share_below_static']:.2f}% of paths fall below the value with no "
        "improvement."
    )
    fitted = study["mortality"][sex]
    steps = fitted["step_diagnostics"]
    st.caption(
        "Yearly steps of k(t) are taken to be independent. In the fitted years their lag-1 "
        f"correlation is {steps['lag1_autocorrelation']:.2f} (chance alone usually stays within "
        f"±{steps['independence_band']:.2f}) and the drift slowed from "
        f"{steps['drift_before']:.2f} a year in 1997-2009 to {fitted['drift_recent']:.2f} in "
        "2009-2019. If that persistence is real, this range is too narrow."
    )


def hedge_table(hedge: dict) -> None:
    """The hedge once random deaths count, sized for each pool or on the shared trend."""
    sized = hedge["finite_pool_hedge"]
    on_trend = f"Removed with {hedge['units']:.1f}"
    st.dataframe(
        pd.DataFrame(
            {
                "Lives in each book": [int(n) for n in sized],
                "Sum assured sized for the book": [pool["units"] for pool in sized.values()],
                "Removed with that sum": [pool["variance_reduction"] for pool in sized.values()],
                on_trend: [hedge["finite_pool_reduction"][n] for n in sized],
            }
        ),
        column_config={
            "Lives in each book": st.column_config.NumberColumn(format="localized"),
            "Sum assured sized for the book": st.column_config.NumberColumn(format="%.1f"),
            "Removed with that sum": st.column_config.NumberColumn(format="percent"),
            on_trend: st.column_config.NumberColumn(format="percent"),
        },
        hide_index=True,
    )
    st.caption(
        "Share of the variance per annuitant removed, with as many policyholders as "
        "annuitants. A negative share means the hedge adds risk."
    )


def data_tab(audit: dict) -> None:
    """Explain the source, automated checks and limits of the study."""
    st.caption("Review the source tables, validation checks and limits on using these results.")
    st.markdown(
        "The [Human Life-Table Database](http://www.lifetable.de) provides US population "
        "tables from the National Center for Health Statistics."
    )
    st.subheader(f"{audit['tables_checked']} annual tables checked")
    for check in audit["checks"]:
        st.write(f"- {check}")
    for pair in audit["repeated_tables"]:
        first, second = pair["years"]
        gap = pair["max_abs_difference"]
        rest = f", largest difference elsewhere {gap:.5f}" if gap else ""
        st.warning(
            f"{pair['sex'].title()} {first} and {second}: m(x) identical at "
            f"{pair['ages_identical']} of 100 ages{rest}. {second} is left out."
        )
    st.markdown(
        "**Limitations**\n\nPopulation mortality may differ from insured experience. The "
        "one-factor model lost to a flat table in the backtest. The longevity range takes "
        "yearly mortality shocks to be independent. Lapses and expenses are assumptions. "
        "Rates are level. The study omits capital, tax and reinsurance.\n\n"
        "**Disclosure (ASOP 56 / 23 / 41)**\n\nOpenAI Codex and Anthropic Claude assisted "
        "with code and first drafts. Tested, deterministic Python generates the figures. "
        "No credentialed actuary has reviewed the results. Educational use only."
    )


def main() -> None:
    """Render the shared study summary and all five sections."""
    study, audit = load_study(), load_audit()
    with st.sidebar:
        st.header("Settings")
        sex = st.radio("Sex", ["male", "female"], key="sex")
        rate = 100 * study["settings"]["interest"]
        interest = st.slider("Interest rate, %", 1.0, 8.0, rate, 0.25, key="interest") / 100
        st.caption("Interest applies to pricing only. The profit test uses a fixed male profile.")
        st.divider()
        st.header("About")
        st.markdown(
            "Price life cover and track reserves.  \n"
            "Stress term profits and explore annuity risk."
        )
        first, last = audit["years"]
        st.markdown(
            f"US NCHS tables, {first}–{last} via the "
            "[Human Life-Table Database](http://www.lifetable.de)"
        )
        st.write("Lee-Carter projection and discounted cash flows.")
        st.markdown(f"[Code]({REPO_URL}) · [Portfolio](https://nguyenmaudung.github.io)")
        st.caption("Built with AI coding assistants; figures come from tested code.")

    headline(study["profit_test"])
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
