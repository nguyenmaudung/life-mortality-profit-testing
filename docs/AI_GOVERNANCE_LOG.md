# AI governance log

## Tools

| Date | Tool | Role |
|---|---|---|
| 2027-01-01 | Anthropic Claude (Claude Code) | Drafted the modelling code, tests, workbook generator and initial documents |
| 2027-01-01 | OpenAI Codex | Updated the app, browser theme, charts and documentation, expanded tests and checked the rebuilt report files |

No person has reviewed the code line by line, and no credentialed actuary has reviewed the
results.

## Controls

- The pipeline fills document templates with named values from the study and data audit.
  Rendering fails on an unknown token. Tests regenerate the README from the committed JSON.
- AppTest checks the five tabs, published cards, chart settings and scenario data. The site
  test compares the browser theme with the local Streamlit configuration.
- Known-answer tests: A + d a = 1, constant-mortality closed forms, prospective versus
  recursive reserves, loss variance by direct enumeration, zero profit on the valuation basis,
  a two-year profit test by hand, exact recovery of a synthetic Lee-Carter surface.
- The pipeline was run twice and gave byte-identical reports, figures and workbook.
- The workbook was recalculated in Microsoft Excel: no formula errors, and NPV, margin, IRR,
  payback and a 110% mortality sensitivity matched Python.
- Committed reports are re-derived from the committed basis in the test suite.

## Issues found and fixed during build

| Symptom | Root cause | Fix | Regression test |
|---|---|---|---|
| Death rates rose indefinitely at some ages | Negative fitted age sensitivities extrapolated deterioration | Floor negative sensitivities for projection and disclose the raw comparison | `test_flooring_removes_only_projected_deterioration` |
| Old-age reserves diverged from prospective values | Forward recursion magnified rounding when survival probabilities were small | Run the recursion backwards from the terminal reserve | `test_prospective_reserves_agree_with_the_recursion` |
| Identical workbook inputs yielded different files | openpyxl recorded save times | Fix timestamps at packaging | `test_workbook_bytes_are_reproducible` |
| Browser build omitted the local theme | The mount configuration did not include Streamlit theme settings | Read the local TOML and pass its theme through `streamlitConfig` | `test_site_bundle_contains_every_file_it_references` |
| Published charts fell below the requested resolution | The shared figure writer saved at 130 dpi | Export at 180 dpi | `test_published_figures_have_print_resolution` |

## Limitations

The flat table had lower backtest error for both sexes. The slower improvement scenario
illustrates the uncertainty, and the original result remains visible. Population tables
do not establish insured mortality. Lapses and expenses lack experience calibration.
The one-factor model can overstate natural hedging. See the [README](../README.md) for scope.
