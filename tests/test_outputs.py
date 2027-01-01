"""The committed reports, workbook, documents and app must agree with the engine."""

import json
import re
from pathlib import Path

import numpy as np
import openpyxl
import pytest
from PIL import Image
from streamlit.testing.v1 import AppTest

from lifecont import actuarial, excel, profit, report
from lifecont.basis import Basis
from lifecont.pipeline import ROOT

STUDY = json.loads((ROOT / "reports" / "study.json").read_text(encoding="utf-8"))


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


def test_stored_profit_test_can_be_reproduced_from_the_stored_basis():
    stored = STUDY["profit_test"]
    assumptions = profit.Assumptions(**stored["assumptions"])
    q = stored_basis().q_from_age(40)
    assert q[: assumptions.term] == pytest.approx(stored["q"], rel=1e-7)
    result = profit.profit_test(q, stored["gross_premium"], assumptions)
    assert result["npv"] == pytest.approx(stored["npv"], abs=0.01)
    assert result["margin"] == pytest.approx(assumptions.target_margin, abs=1e-6)


def test_stored_pricing_table_can_be_reproduced():
    for row in STUDY["pricing"]:
        q = stored_basis(row["sex"]).q_from_age(row["age"])
        interest = STUDY["settings"]["interest"]
        assert 1000 * actuarial.net_premium(q, interest, 20) == pytest.approx(
            row["term20_premium_per_1000"], rel=1e-7
        )


def test_documents_have_no_unfilled_tokens_and_quote_the_reports(tmp_path: Path) -> None:
    values = report.context(STUDY)
    audit = json.loads((ROOT / "reports/data_audit.json").read_text(encoding="utf-8"))
    values["TABLES_CHECKED"] = str(audit["tables_checked"])
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    report.render(ROOT / "docs/templates/README.md.tmpl", tmp_path / "README.md", values)
    assert readme == (tmp_path / "README.md").read_text(encoding="utf-8")
    defense = (ROOT / "docs" / "INTERVIEW_DEFENSE.md").read_text(encoding="utf-8")
    for text in (readme, defense):
        assert not re.search(r"\{\{\w+\}\}", text)
    for key in ("PREMIUM", "NPV", "M_E65_COHORT", "M_BT_LC", "F_BT_LC", "FLOOR"):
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
    app.slider(key="lapses").set_value(0).run()
    assert not app.exception
    assert [card.value for card in app.metric[:4]] == expected
