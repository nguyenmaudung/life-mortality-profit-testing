"""The committed reports, workbook, documents and app must agree with the engine."""

import json
import re
import zipfile
from dataclasses import replace
from pathlib import Path

import numpy as np
import openpyxl
import pytest
from PIL import Image
from streamlit.testing.v1 import AppTest

from lifecont import actuarial, excel, leecarter, pipeline, profit, report, tables
from lifecont.basis import Basis
from lifecont.pipeline import ROOT

STUDY = json.loads((ROOT / "reports" / "study.json").read_text(encoding="utf-8"))
AUDIT = json.loads((ROOT / "reports" / "data_audit.json").read_text(encoding="utf-8"))
SEXES = ("male", "female")


def stored_basis(sex: str = "male") -> Basis:
    section = STUDY["mortality"][sex]
    projection = section["projection"]
    return Basis(
        np.arange(20, 100),
        np.array(projection["bx"]),
        np.array(projection["jump_off_log_m"]),
        section["drift"],
        projection["jump_off_year"],
    )


def stored_model(sex: str) -> leecarter.LeeCarter:
    section = STUDY["mortality"][sex]
    first, last = STUDY["settings"]["fit_years"]
    left_out = STUDY["settings"]["excluded_years"]
    years = np.array([y for y in range(first, last + 1) if y not in left_out])
    return leecarter.LeeCarter(
        np.arange(20, 100),
        years,
        np.array(section["ax"]),
        np.array(section["bx"]),
        np.array(section["kt"]),
        section["drift"],
        section["sigma"],
        section["explained_variance"],
    )


def assert_matches(actual, stored, where: str = "") -> None:
    """Compare a recomputed result with the committed one, number by number."""
    if isinstance(stored, dict):
        assert set(actual) == set(stored), where
        for key, value in stored.items():
            assert_matches(actual[key], value, f"{where}.{key}")
    elif isinstance(stored, list):
        assert len(actual) == len(stored), where
        for index, value in enumerate(stored):
            assert_matches(actual[index], value, f"{where}[{index}]")
    elif isinstance(stored, float):
        assert actual == pytest.approx(stored, rel=1e-6, abs=1e-6), where
    else:
        assert actual == stored, where


def test_profit_test_and_all_sensitivities_are_re_derived_from_the_stored_basis():
    basis = stored_basis()
    recent = replace(basis, drift=STUDY["mortality"]["male"]["drift_recent"])
    excluded = tuple(STUDY["settings"]["excluded_years"])
    section = pipeline._rounded(pipeline.profit_section(basis, recent, excluded))
    assert_matches(section, STUDY["profit_test"])
    assert STUDY["profit_test"]["margin"] == pytest.approx(
        profit.Assumptions().target_margin, abs=1e-6
    )


def test_pricing_table_and_cohort_figures_are_re_derived():
    bases = {sex: stored_basis(sex) for sex in SEXES}
    assert_matches(pipeline._rounded(pipeline.pricing_rows(bases)), STUDY["pricing"])
    for sex in SEXES:
        model, jump_off = stored_model(sex), bases[sex].jump_off_log_m
        stored = STUDY["mortality"][sex]
        assert stored["drift"] == pytest.approx((model.kt[-1] - model.kt[0]) / model.span)
        errors = model.innovations
        assert stored["sigma"] == pytest.approx(np.sqrt(errors @ errors / (len(errors) - 1)))
        assert_matches(
            pipeline._rounded(pipeline.step_diagnostics(model)), stored["step_diagnostics"]
        )
        assert stored["e65_observed"]["2023"] == pytest.approx(stored["e65_static"])
        for key, value in pipeline.cohort_figures(model, jump_off).items():
            assert value == pytest.approx(stored[key], rel=1e-7), key
        assert_matches(
            pipeline._rounded(pipeline.flooring_impact(model, jump_off)), stored["flooring"]
        )


def test_longevity_results_are_re_derived_with_the_stored_seed():
    models = {sex: stored_model(sex) for sex in SEXES}
    bases = {sex: stored_basis(sex) for sex in SEXES}
    section = pipeline._rounded(pipeline.longevity_section(models, bases))
    assert_matches(section, STUDY["longevity"])


def test_the_published_basis_never_lets_a_rate_rise_with_time():
    for sex in SEXES:
        surface = stored_basis(sex).surface()
        assert surface.shape[0] == tables.OMEGA - 20 + 1
        assert np.all(np.diff(surface, axis=1) <= 1e-12), sex


def test_the_repeated_year_is_absent_everywhere():
    excluded = STUDY["settings"]["excluded_years"]
    assert excluded == AUDIT["excluded_years"] == [2017]
    assert STUDY["data_quality"]["repeated_tables"] == AUDIT["repeated_tables"]
    for sex in SEXES:
        section = STUDY["mortality"][sex]
        assert len(section["kt"]) == len(stored_model(sex).years)
        assert "2017" not in section["e65_observed"]
        assert 2017 not in section["backtest"]["test_years"]
        published = STUDY["data_quality"]["sensitivity"]["published"][sex]
        for key, value in published.items():
            source = section if key in section else STUDY["longevity"]["by_sex"][sex]
            source = STUDY["profit_test"] if key == "gross_premium" else source
            assert source[key] == pytest.approx(value), key


def test_the_claims_written_in_words_still_hold():
    """The templates state these in prose, so a change of sign must fail the build."""
    for sex in SEXES:
        section = STUDY["mortality"][sex]
        backtest, flooring = section["backtest"], section["flooring"]
        flat = backtest["no_improvement"]["rmse_log_m"]
        assert flat < backtest["lee_carter"]["rmse_log_m"]
        assert flat < backtest["lee_carter_unfloored"]["rmse_log_m"]
        # The floor barely moves prices, and reaches the oldest ages, which then stay flat.
        assert flooring["term20_premium_per_1000"] == pytest.approx(
            flooring["term20_premium_per_1000_unfloored"], rel=0.01
        )
        assert section["ages_with_negative_bx"][-1] == 99
    variants = STUDY["data_quality"]["sensitivity"]
    assert variants["published"]["male"]["stress_995"] == pytest.approx(
        variants["earlier_copy_excluded"]["male"]["stress_995"], abs=0.001
    )
    test = STUDY["profit_test"]
    npv = {row["scenario"]: row["npv"] for row in test["sensitivities"]}
    assert npv["Mortality +10%"] < 0 < test["npv"]
    assert npv["Lapses x0.5"] < test["npv"] < npv["Lapses x1.5"]
    assert test["profit_signature"][0] < 0 < test["first_year_cash"]
    male = STUDY["longevity"]["by_sex"]["male"]
    assert male["share_below_static"] < 0.01
    assert male["natural_hedge"]["units"] < male["natural_hedge"]["paid_up_units"]
    for sex in SEXES:
        section = STUDY["mortality"][sex]
        steps = section["step_diagnostics"]
        # Persistence that chance could explain, and a drift that slowed.
        assert 0 < steps["lag1_autocorrelation"] < steps["independence_band"]
        assert steps["drift_before"] < section["drift_recent"] < 0
        hedge = STUDY["longevity"]["by_sex"][sex]["natural_hedge"]
        sized, on_trend = hedge["finite_pool_hedge"], hedge["finite_pool_reduction"]
        units = [pool["units"] for pool in sized.values()]
        assert units == sorted(units) and units[-1] < hedge["units"]
        assert all(0 <= sized[n]["variance_reduction"] >= on_trend[n] for n in sized)
        assert on_trend["100"] < 0  # an oversized hedge adds risk to a small book
    # The conversion from m(x) reproduces the source's own life expectancy.
    assert STUDY["data_quality"]["expectancy_against_source"]["largest_gap"] < 0.02


def test_documents_have_no_unfilled_tokens_and_quote_the_reports(tmp_path: Path) -> None:
    values = report.context(STUDY)
    values["TABLES_CHECKED"] = str(AUDIT["tables_checked"])
    for template, document in (
        ("README.md.tmpl", "README.md"),
        ("INTERVIEW_DEFENSE.md.tmpl", "docs/INTERVIEW_DEFENSE.md"),
    ):
        text = (ROOT / document).read_text(encoding="utf-8")
        report.render(ROOT / "docs/templates" / template, tmp_path / "out.md", values)
        assert text == (tmp_path / "out.md").read_text(encoding="utf-8"), document
        assert not re.search(r"\{\{\w+\}\}", text)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for key in ("PREMIUM", "NPV", "M_E65_COHORT", "M_BT_LC", "F_BT_LC", "FLOOR", "HEDGE_UNITS"):
        assert values[key] in readme


def test_render_refuses_unknown_tokens(tmp_path):
    template = tmp_path / "t.tmpl"
    template.write_text("{{NOT_A_TOKEN}}", encoding="utf-8")
    with pytest.raises(KeyError, match="NOT_A_TOKEN"):
        report.render(template, tmp_path / "out.md", {})


def test_published_figures_have_print_resolution() -> None:
    for name in ("improvement_by_age", "life_expectancy", "longevity_risk", "profit_signature"):
        with Image.open(ROOT / "reports/figures" / f"{name}.png") as figure:
            assert min(figure.info["dpi"]) >= 150, name


def test_workbook_is_formulas_driven_by_the_stored_inputs():
    book = openpyxl.load_workbook(ROOT / "reports" / "profit_test.xlsx")
    stored = STUDY["profit_test"]
    assert book["Inputs"]["B5"].value == pytest.approx(stored["gross_premium"])
    assert book["Reserves"]["C2"].value == pytest.approx(stored["q"][0])
    assert all(str(book["Reserves"][f"I{row}"].value).startswith("=") for row in range(2, 22))
    assert all(str(book["ProfitTest"][f"K{row}"].value).startswith("=") for row in range(10, 30))
    assert book["ProfitTest"]["B2"].value.startswith("=SUM(")


def test_workbook_only_offers_inputs_that_work():
    book = openpyxl.load_workbook(ROOT / "reports" / "profit_test.xlsx")
    inputs, flows = book["Inputs"], book["ProfitTest"]
    blue = "000000FF"
    labels = {inputs[f"A{row}"].value: inputs[f"B{row}"] for row in range(2, inputs.max_row + 1)}
    assert labels["Issue age"].font.color is None
    assert labels["Term (years)"].font.color is None
    assert labels["Gross annual premium (USD)"].font.color.rgb == blue
    # Issue age and term are labels only: no calculation may depend on editing them.
    for sheet in (book["Reserves"], flows):
        for row in sheet.iter_rows(min_col=3):
            for cell in row:
                assert "Inputs!$B$2" not in str(cell.value)
                assert "Inputs!$B$4" not in str(cell.value)
    # Payback and IRR follow profit.py: none at a loss, no rate unless loss precedes profit.
    assert flows["B6"].value.startswith('=IF(B2<0,"none",')
    assert flows["B5"].value.startswith("=IF(AND(SUM(R10:R29)=1,Q29>0),")


def test_workbook_checks_survive_a_scenario_without_irr_or_payback():
    """CI has no Excel: show the scenario yields no number, then that the checks guard for it."""
    test = STUDY["profit_test"]
    priced = np.array(test["q"])
    stressed = profit.profit_test(
        np.minimum(1.0, 1.1 * priced),  # Mortality +10%, as the ProfitTest sheet applies it
        test["gross_premium"],
        profit.Assumptions(**test["assumptions"]),
        reserve_q=priced,
    )
    assert stressed["irr"] is None and stressed["payback_year"] is None

    book = openpyxl.load_workbook(ROOT / "reports" / "profit_test.xlsx")
    flows, checks = book["ProfitTest"], book["Checks"]
    # The result cells that Excel fills with a word when there is no number.
    text_cells = {
        f"=ProfitTest!{cell.coordinate}"
        for cell in flows["B"]
        if '"n/a"' in str(cell.value) or '"none"' in str(cell.value)
    }
    assert text_cells == {"=ProfitTest!B5", "=ProfitTest!B6"}
    rows = [r for r in range(2, checks.max_row + 1) if checks[f"B{r}"].value in text_cells]
    assert len(rows) == len(text_cells)
    for row in rows:
        formula = checks[f"D{row}"].value
        assert formula.startswith(f"=IF(ISNUMBER(B{row}),ABS(B{row}-C{row})<=")
        assert formula.endswith(',"Changed scenario")')


def parts(path: Path) -> dict[str, bytes]:
    """The files inside a workbook, unpacked so that the zip library's version cannot matter."""
    with zipfile.ZipFile(path) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def test_the_committed_workbook_is_the_one_the_study_produces(tmp_path):
    excel.write_workbook(tmp_path / "a.xlsx", STUDY["profit_test"])
    assert parts(ROOT / "reports" / "profit_test.xlsx") == parts(tmp_path / "a.xlsx")


def test_workbook_bytes_are_reproducible(tmp_path):
    excel.write_workbook(tmp_path / "a.xlsx", STUDY["profit_test"])
    excel.write_workbook(tmp_path / "b.xlsx", STUDY["profit_test"])
    assert (tmp_path / "a.xlsx").read_bytes() == (tmp_path / "b.xlsx").read_bytes()


def test_app_runs_and_shows_the_stored_results() -> None:
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
    assert not app.exception
    assert [tab.label for tab in app.tabs] == [
        "Mortality",
        "Pricing and reserves",
        "Profit test",
        "Longevity risk",
        "Data and limits",
    ]
    assert all(tab.caption for tab in app.tabs)
    test = STUDY["profit_test"]
    values = report.context(STUDY)
    expected = [values[key] for key in ("PREMIUM", "NPV", "MARGIN", "IRR")]
    assert [card.value for card in app.metric[:4]] == expected
    assert all(card.proto.show_border for card in app.metric[:4])
    assert len(app.get("download_button")) == 1
    charts = [json.loads(element.proto.spec) for element in app.get("plotly_chart")]
    assert len(charts) == 5
    for spec in charts:
        layout = spec["layout"]
        template = layout["template"]["layout"]
        assert template["xaxis"]["showgrid"] is False
        assert template["yaxis"]["showgrid"] is True
        assert all(trace["hovertemplate"] for trace in spec["data"])
        if layout["xaxis"]["title"]["text"] in ("Calendar year", "Policy year"):
            assert layout["hovermode"] == "x unified"
    results = app.dataframe[0].value
    assert results["Scenario"].tolist() == ["Base case"] + [
        row["scenario"] for row in test["sensitivities"]
    ]
    for column, key in (("NPV (USD)", "npv"), ("Profit margin", "margin")):
        assert results[column].tolist() == [test[key], *(r[key] for r in test["sensitivities"])]
    shown = {metric.label: metric.value for metric in app.metric}
    assert shown["Profit margin"] == f"{100 * STUDY['profit_test']['margin']:.2f}%"
    assert shown["e65, cohort 2024 (1997-2019 trend)"] == (
        f"{STUDY['mortality']['male']['e65_cohort']:.2f}"
    )
    app.radio(key="sex").set_value("female").run()
    assert not app.exception
    app.selectbox(key="price_product").set_value("Whole life").run()
    assert not app.exception
    # The whole life curve runs from issue age 40 to the start of age 120 and ends at v - P.
    specs = [json.loads(element.proto.spec) for element in app.get("plotly_chart")]
    by_title = {spec["layout"]["title"]["text"]: spec["data"] for spec in specs}
    (curve,) = by_title["Net premium reserve"]
    premium = actuarial.net_premium(stored_basis("female").q_from_age(40), 0.045)
    assert len(curve["y"]) == tables.OMEGA - 40 + 1
    assert curve["y"][-1] == pytest.approx(1000 * (1 / 1.045 - premium))
    observed = by_title["Period life expectancy at 65"][0]
    assert observed["y"][observed["x"].index(2017)] is None  # a break, not a drawn line
    app.slider(key="lapses").set_value(0).run()
    assert not app.exception
    assert [card.value for card in app.metric[:4]] == expected
