# AI governance log

## Tools

| Date | Tool | Role |
|---|---|---|
| 2027-01-01 | Claude Code (Anthropic) | Wrote the code, tests, workbook generator and documents; ran the checks below |

No person has reviewed the code line by line, and no credentialed actuary has reviewed the
results.

## Controls

- Every published number comes from `python -m scripts.run_pipeline`; documents are filled
  from `reports/study.json` through named tokens, and rendering fails on an unknown token.
- Known-answer tests: A + d a = 1, constant-mortality closed forms, prospective versus
  recursive reserves, loss variance by direct enumeration, zero profit on the valuation basis,
  a two-year profit test by hand, exact recovery of a synthetic Lee-Carter surface.
- The pipeline was run twice and gave byte-identical reports, figures and workbook.
- The workbook was recalculated in Microsoft Excel: no formula errors, and NPV, margin, IRR,
  payback and a 110% mortality sensitivity matched Python.
- Committed reports are re-derived from the committed basis in the test suite.

## Issues found while building, and what was done

| Issue | Action |
|---|---|
| Fitted b(x) is negative at ages 23-36 and 95-99, so the raw model projects rising death rates for a century | Projection floors b(x) at zero; the unfloored result is published beside it |
| Forward Fackler recursion divides by p and amplified rounding into errors above 100,000 times the sum assured at old ages (found by a test) | Recursion now runs backwards from nV = 0 |
| The 2010-2019 backtest is worse than a flat table | Disclosed at the top of the README; a slower-trend scenario added |
| openpyxl stamps the save time into the workbook, breaking reproducibility | Timestamp fixed when the file is packaged |

## Limitations

See the README. The main ones: population mortality, a one-factor model that failed its
backtest, and lapse and expense assumptions that are not based on data.
