"""Write the profit test as a formula-driven Excel workbook.

The only numbers typed into it are the inputs and the projected death probabilities;
reserves, cash flows and summary measures are Excel formulas.
"""

import datetime
import io
import re
import zipfile
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

FONT = "Arial"
INPUT = Font(name=FONT, color="0000FF")
LINK = Font(name=FONT, color="008000")
PLAIN = Font(name=FONT)
BOLD = Font(name=FONT, bold=True)
TITLE = Font(name=FONT, bold=True, size=14)
KEY = PatternFill("solid", start_color="FFFF00")
HEADER = PatternFill("solid", start_color="D9E1F2")
MONEY = '#,##0.00;(#,##0.00);"-"'
WHOLE = '#,##0;(#,##0);"-"'
RATE = '0.00%;(0.00%);"-"'
PROB = "0.000000"
FIXED_TIME = datetime.datetime(2027, 1, 1)

INPUT_ROWS = [
    # key, label, number format, note
    ("issue_age", "Issue age", "0", "Fixed: q(x) is for this male age from 2024"),
    ("sum_assured", "Sum assured (USD)", WHOLE, "Paid at the end of the year of death"),
    ("term", "Term (years)", "0", "Fixed: the sheets are laid out for this term"),
    ("premium", "Gross annual premium (USD)", MONEY, "Solved in Python for the target margin"),
    ("valuation_interest", "Valuation interest rate", RATE, "Net premium reserve basis"),
    ("earned_rate", "Earned interest rate", RATE, "Return on reserves and cash flows"),
    ("hurdle_rate", "Hurdle rate", RATE, "Discount rate for profit"),
    ("lapse_first_year", "Lapse rate, year 1", RATE, "Assumption, not from data"),
    ("lapse_later_years", "Lapse rate, later years", RATE, "Assumption, not from data"),
    ("initial_expense", "Initial expense (USD)", MONEY, "Assumption"),
    ("initial_expense_of_premium", "Initial expense, share of premium", RATE, "Assumption"),
    ("renewal_expense", "Renewal expense (USD)", MONEY, "Assumption, inflates yearly"),
    ("renewal_expense_of_premium", "Renewal expense, share of premium", RATE, "Assumption"),
    ("expense_inflation", "Expense inflation", RATE, "Assumption"),
    ("mortality_multiplier", "Experience mortality multiplier", RATE, "100% = as priced"),
]
# Shown for information: the q(x) column and the sheet layout depend on them.
FIXED_ROWS = {"issue_age", "term"}


def _cell(sheet, ref: str, value, font: Font = PLAIN, number_format: str | None = None):
    cell = sheet[ref]
    cell.value = value
    cell.font = font
    if number_format:
        cell.number_format = number_format
    return cell


def _header(sheet, row: int, labels: list[str]) -> None:
    for index, label in enumerate(labels, start=1):
        cell = sheet.cell(row=row, column=index, value=label)
        cell.font = BOLD
        cell.fill = HEADER
        cell.alignment = Alignment(wrap_text=True, vertical="top")


def _widths(sheet, widths: list[int]) -> None:
    for index, width in enumerate(widths):
        sheet.column_dimensions[chr(ord("A") + index)].width = width


def build_workbook(test: dict) -> Workbook:
    """test is the profit_test section of reports/study.json."""
    assumptions = test["assumptions"]
    term = assumptions["term"]
    values = {
        **assumptions,
        "issue_age": 40,
        "premium": test["gross_premium"],
        "mortality_multiplier": 1.0,
    }
    book = Workbook()
    readme = book.active
    readme.title = "Read me"
    inputs = book.create_sheet("Inputs")
    reserves = book.create_sheet("Reserves")
    flows = book.create_sheet("ProfitTest")
    checks = book.create_sheet("Checks")

    _cell(readme, "A1", f"Profit test: {test['product']}", TITLE)
    basis = test["basis"]
    first_year, last_year = basis["fit_years"]
    left_out = ", ".join(map(str, basis["excluded_years"]))
    improvement = f"{first_year}-{last_year}" + (f" (without {left_out})" if left_out else "")
    notes = [
        "Change the blue cells on the Inputs sheet. Issue age and term are fixed.",
        "Blue = input, black = formula or fixed value, green = link, yellow = key input.",
        "Death probabilities (Reserves column C) come from the Python Lee-Carter basis:",
        f"the {basis['jump_off_year']} US male population table with {improvement} "
        "improvement, b(x) floored at zero.",
        "Source data: Human Life-Table Database, http://www.lifetable.de (NCHS tables).",
        "Population mortality is heavier than insured-lives mortality; this is a teaching",
        "model, not a pricing basis. Built with AI assistants; no human review is claimed.",
    ]
    for row, note in enumerate(notes, start=3):
        _cell(readme, f"A{row}", note)
    _widths(readme, [90])

    _header(inputs, 1, ["Input", "Value", "Note"])
    ref: dict[str, str] = {}
    for row, (key, label, number_format, note) in enumerate(INPUT_ROWS, start=2):
        _cell(inputs, f"A{row}", label)
        font = PLAIN if key in FIXED_ROWS else INPUT
        value = _cell(inputs, f"B{row}", values[key], font, number_format)
        if key in {"premium", "mortality_multiplier", "lapse_later_years", "earned_rate"}:
            value.fill = KEY
        _cell(inputs, f"C{row}", note)
        ref[key] = f"Inputs!$B${row}"
    _widths(inputs, [36, 16, 44])

    first, last = 2, term + 1
    _header(
        reserves,
        1,
        [
            "Policy year t",
            "Age at start",
            "q (valuation)",
            "Survival to start",
            "v^(t-1)",
            "v^t",
            "PV benefit per 1",
            "PV premium per 1",
            "Reserve at start (t-1)V",
            "Reserve at end tV",
        ],
    )
    for t in range(1, term + 1):
        row = t + 1
        _cell(reserves, f"A{row}", t)
        _cell(reserves, f"B{row}", f"={ref['issue_age']}+A{row}-1", LINK, "0")
        _cell(reserves, f"C{row}", test["q"][t - 1], INPUT, PROB)
        survival = "=1" if t == 1 else f"=D{row - 1}*(1-C{row - 1})"
        _cell(reserves, f"D{row}", survival, PLAIN, PROB)
        _cell(reserves, f"E{row}", f"=(1+{ref['valuation_interest']})^-(A{row}-1)", LINK, PROB)
        _cell(reserves, f"F{row}", f"=(1+{ref['valuation_interest']})^-A{row}", LINK, PROB)
        _cell(reserves, f"G{row}", f"=F{row}*D{row}*C{row}", PLAIN, PROB)
        _cell(reserves, f"H{row}", f"=E{row}*D{row}", PLAIN, PROB)
        end = "=0" if t == term else f"=I{row + 1}"
        _cell(reserves, f"J{row}", end, PLAIN, MONEY)
        _cell(
            reserves,
            f"I{row}",
            f"=(C{row}*{ref['sum_assured']}+(1-C{row})*J{row})/(1+{ref['valuation_interest']})"
            f"-$B${last + 3}",
            LINK,
            MONEY,
        )
    _cell(reserves, f"A{last + 2}", "Net premium per 1", BOLD)
    _cell(reserves, f"B{last + 2}", f"=SUM(G{first}:G{last})/SUM(H{first}:H{last})", PLAIN, PROB)
    _cell(reserves, f"A{last + 3}", "Net annual premium (USD)", BOLD)
    _cell(reserves, f"B{last + 3}", f"=B{last + 2}*{ref['sum_assured']}", LINK, MONEY)
    _widths(reserves, [26, 14, 14, 14, 12, 12, 14, 14, 18, 16])
    reserves.freeze_panes = "B2"

    top = 9
    first, last = top + 1, top + term
    _header(
        flows,
        top,
        [
            "Policy year t",
            "q (experience)",
            "Lapse rate",
            "In force at start",
            "Premium",
            "Expenses",
            "Reserve brought forward",
            "Interest",
            "Death claims",
            "Reserve carried forward",
            "Profit vector",
            "Profit signature",
            "Discount factor",
            "PV of profit",
            "PV of premium",
            "Cumulative PV of profit",
            "Last non-zero sign of profit",
            "Sign change",
        ],
    )
    for t in range(1, term + 1):
        row, res = top + t, t + 1
        _cell(flows, f"A{row}", t)
        _cell(
            flows,
            f"B{row}",
            f"=MIN(1,Reserves!C{res}*{ref['mortality_multiplier']})",
            LINK,
            PROB,
        )
        lapse = (
            "=0"
            if t == term
            else f"=IF(A{row}=1,{ref['lapse_first_year']},{ref['lapse_later_years']})"
        )
        _cell(flows, f"C{row}", lapse, PLAIN if t == term else LINK, RATE)
        in_force = "=1" if t == 1 else f"=D{row - 1}*(1-B{row - 1})*(1-C{row - 1})"
        _cell(flows, f"D{row}", in_force, PLAIN, PROB)
        _cell(flows, f"E{row}", f"={ref['premium']}", LINK, MONEY)
        _cell(
            flows,
            f"F{row}",
            f"=IF(A{row}=1,{ref['initial_expense']}+{ref['initial_expense_of_premium']}*E{row},"
            f"{ref['renewal_expense']}*(1+{ref['expense_inflation']})^(A{row}-1)"
            f"+{ref['renewal_expense_of_premium']}*E{row})",
            LINK,
            MONEY,
        )
        _cell(flows, f"G{row}", f"=Reserves!I{res}", LINK, MONEY)
        _cell(flows, f"H{row}", f"=(G{row}+E{row}-F{row})*{ref['earned_rate']}", LINK, MONEY)
        _cell(flows, f"I{row}", f"=B{row}*{ref['sum_assured']}", LINK, MONEY)
        _cell(flows, f"J{row}", f"=(1-B{row})*(1-C{row})*Reserves!J{res}", LINK, MONEY)
        _cell(flows, f"K{row}", f"=G{row}+E{row}-F{row}+H{row}-I{row}-J{row}", PLAIN, MONEY)
        _cell(flows, f"L{row}", f"=D{row}*K{row}", PLAIN, MONEY)
        _cell(flows, f"M{row}", f"=(1+{ref['hurdle_rate']})^-A{row}", LINK, PROB)
        _cell(flows, f"N{row}", f"=L{row}*M{row}", PLAIN, MONEY)
        _cell(
            flows,
            f"O{row}",
            f"=E{row}*D{row}*(1+{ref['hurdle_rate']})^-(A{row}-1)",
            LINK,
            MONEY,
        )
        previous = "" if t == 1 else f"+P{row - 1}"
        _cell(flows, f"P{row}", f"=N{row}{previous}", PLAIN, MONEY)
        sign = f"=SIGN(L{row})" if t == 1 else f"=IF(L{row}=0,Q{row - 1},SIGN(L{row}))"
        _cell(flows, f"Q{row}", sign, PLAIN, "0")
        change = "=0" if t == 1 else f"=IF(AND(Q{row - 1}<>0,Q{row}<>Q{row - 1}),1,0)"
        _cell(flows, f"R{row}", change, PLAIN, "0")

    _cell(flows, "A1", "Profit test results", TITLE)
    summary = [
        ("Net present value at the hurdle rate (USD)", f"=SUM(N{first}:N{last})", MONEY),
        ("Present value of premiums (USD)", f"=SUM(O{first}:O{last})", MONEY),
        ("Profit margin", "=B2/B3", RATE),
        (
            # Only an investment has a return: one sign change, from loss to profit.
            "Internal rate of return",
            f'=IF(AND(SUM(R{first}:R{last})=1,Q{last}>0),IFERROR(IRR(L{first}:L{last}),"n/a")'
            ',"n/a")',
            RATE,
        ),
        (
            "Discounted payback year",
            f'=IF(B2<0,"none",IFERROR(INDEX(A{first}:A{last},'
            f'MATCH(TRUE,INDEX(P{first}:P{last}>=0,0),0)),"none"))',
            "0",
        ),
    ]
    for row, (label, formula, number_format) in enumerate(summary, start=2):
        _cell(flows, f"A{row}", label, BOLD)
        _cell(flows, f"B{row}", formula, PLAIN, number_format)
    _widths(flows, [44, 16] + [14] * 16)
    flows.freeze_panes = f"B{first}"

    _header(checks, 1, ["Check", "Value", "Expected", "Passes"])
    rows = [
        ("Reserve at issue is zero (USD)", "=Reserves!I2", 0, 0.01, MONEY),
        ("Profit margin as priced", "=ProfitTest!B4", test["margin"], 1e-6, RATE),
        ("NPV as priced (USD)", "=ProfitTest!B2", test["npv"], 0.01, MONEY),
        (
            "Net premium (USD)",
            f"=Reserves!B{term + 4}",
            test["net_premium_valuation_basis"],
            0.01,
            MONEY,
        ),
    ]
    for label, formula, key, tolerance, number_format in (
        ("Internal rate of return", "=ProfitTest!B5", "irr", 1e-6, RATE),
        ("Discounted payback year", "=ProfitTest!B6", "payback_year", 0, "0"),
    ):
        if test[key] is not None:
            rows.append((label, formula, test[key], tolerance, number_format))
    for row, (label, formula, expected, tolerance, number_format) in enumerate(rows, start=2):
        _cell(checks, f"A{row}", label)
        _cell(checks, f"B{row}", formula, LINK, number_format)
        _cell(checks, f"C{row}", expected, INPUT, number_format)
        # A changed input can turn a result into text: IRR "n/a", payback year "none".
        _cell(
            checks,
            f"D{row}",
            f'=IF(ISNUMBER(B{row}),ABS(B{row}-C{row})<={tolerance},"Changed scenario")',
        )
    _cell(
        checks,
        f"A{len(rows) + 3}",
        "Expected values are the Python results at the delivered inputs. A changed input can make "
        "a check read FALSE, or Changed scenario when there is no number to compare.",
    )
    _widths(checks, [40, 18, 18, 20])

    book.calculation.fullCalcOnLoad = True
    book.properties.creator = "life-mortality-profit-testing"
    book.properties.created = FIXED_TIME
    book.properties.modified = FIXED_TIME
    return book


def write_workbook(path: Path, test: dict) -> None:
    """Save with fixed zip timestamps so that an unchanged study gives identical bytes."""
    buffer = io.BytesIO()
    build_workbook(test).save(buffer)
    path.parent.mkdir(parents=True, exist_ok=True)
    stamp = FIXED_TIME.strftime("%Y-%m-%dT%H:%M:%SZ").encode()
    with zipfile.ZipFile(buffer) as source, zipfile.ZipFile(path, "w") as target:
        for name in source.namelist():
            info = zipfile.ZipInfo(name, date_time=FIXED_TIME.timetuple()[:6])
            info.compress_type = zipfile.ZIP_DEFLATED
            content = source.read(name)
            if name == "docProps/core.xml":
                # openpyxl stamps the save time here whatever the properties say.
                content = re.sub(rb"(<dcterms:modified[^>]*>)[^<]*", rb"\g<1>" + stamp, content)
            target.writestr(info, content)
