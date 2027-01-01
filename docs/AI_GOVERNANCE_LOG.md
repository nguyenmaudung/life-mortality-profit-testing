# AI governance log

## Tools

| Date | Tool | Role |
|---|---|---|
| 2027-01-01 | Anthropic Claude (Claude Code) | Drafted the modelling code, tests, workbook generator and initial documents |
| 2027-01-01 | OpenAI Codex | Updated the app, browser theme, charts and documentation, expanded tests and checked the rebuilt report files |
| 2027-01-01 | A separate AI reviewer (read-only) | Reviewed the code and published figures and listed findings |
| 2027-01-01 | Anthropic Claude (Claude Code) | Checked those findings against the code and data, fixed the confirmed ones with tests and rebuilt the reports |
| 2027-01-02 | Anthropic Claude (Claude Code) | Reproduced in Excel a finding from a separate AI review of the workbook checks, guarded the formulas and added a test |
| 2027-01-02 | A separate AI reviewer (read-only) | Reviewed the code, published figures and workbook a second time and listed findings |
| 2027-01-02 | Anthropic Claude (Claude Code) | Checked those findings against the code and data, fixed the confirmed ones with tests and rebuilt the reports |

No person has reviewed the code line by line, and no credentialed actuary has reviewed the
results.

## Controls

- The pipeline fills document templates with named values from the study and data audit.
  Rendering fails on an unknown token.
- Data checks stop the pipeline on a broken table and set aside a year that repeats another.
- AppTest checks the five tabs, published cards, chart settings and scenario data. The site
  test compares the browser theme with the local Streamlit configuration.
- Known-answer tests: A + d a = 1, constant-mortality closed forms, prospective versus
  recursive reserves, loss variance by direct enumeration, zero profit on the valuation basis,
  a two-year profit test by hand, exact recovery of a synthetic Lee-Carter surface, drift and
  volatility across a missing year, Student-t quantiles of the simulated drift error, life
  expectancy of 1/m at a constant central rate, the finite-pool hedge as a squared correlation,
  and IRRs far outside the usual range.
- Tests re-derive the pricing table, the profit test with every sensitivity, the cohort life
  expectancies and the longevity simulation (same seed) from the committed fitted parameters,
  with the volatility and step diagnostics from k(t), regenerate both documents from the
  committed JSON and compare every part of the committed workbook with a fresh one. Observed
  life expectancies for earlier years, the model fit, the backtest and the pandemic comparison
  need the raw archive; no test in CI covers their published values, only a rerun of the
  pipeline does.
- The pipeline compares period life expectancy at 65 recomputed from m(x) with each original
  table's own figure (column e(x)Orig). The gap is stored in study.json and quoted in the README.
- The main claims made in words (who won the backtest, the signs of the stresses, that the
  floor and the choice of copy matter little) are asserted in a test, so that new numbers
  cannot silently contradict the text.
- The pipeline was run twice and gave byte-identical reports, figures, workbook and documents.
- The rebuilt workbook was recalculated in Microsoft Excel: at the delivered inputs there
  were no formula errors and every check passed, and NPV, margin, IRR and payback matched
  Python at those inputs and under mortality, expense, premium, lapse and interest stresses.
  After the check formulas were guarded, mortality at 100%, 110% and 200% was recalculated
  again with no error cell in the workbook. After the second review's changes it was
  recalculated once more: every check passed at the delivered inputs, mortality at 110% and
  200% gave no error cell, and at a $6,000 premium Excel and Python gave the same IRR. CI does
  not run Excel.

## Issues found and fixed during build

| Symptom | Root cause | Fix | Regression test |
|---|---|---|---|
| Death rates rose indefinitely at some ages | Negative fitted age sensitivities extrapolated deterioration | Floor negative sensitivities for projection and disclose the raw comparison | `test_flooring_removes_only_projected_deterioration` |
| Old-age reserves diverged from prospective values | Forward recursion magnified rounding when survival probabilities were small | Run the recursion backwards from the terminal reserve | `test_prospective_reserves_agree_with_the_recursion` |
| Identical workbook inputs yielded different files | openpyxl recorded save times | Fix timestamps at packaging | `test_workbook_bytes_are_reproducible` |
| Browser build omitted the local theme | The mount configuration did not include Streamlit theme settings | Read the local TOML and pass its theme through `streamlitConfig` | `test_site_bundle_contains_every_file_it_references` |
| Published charts fell below the requested resolution | The shared figure writer saved at 130 dpi | Export at 180 dpi | `test_published_figures_have_print_resolution` |
| One year of the source tables was a copy of another and passed every check | Each table was checked on its own | Compare years, leave the later copy out and treat the gap as two years | `test_a_copied_year_is_left_out_of_every_fit`, `test_the_repeated_year_is_absent_everywhere` |
| The modelled column m(x) was never compared with q(x); a repeated age would be silently overwritten | Checks covered only q(x) and l(x) | Check m(x) against q(x) and reject repeated ages | `test_data_checks_reject_a_broken_table` |
| Projected death rates above age 99 rose over time | A Kannisto curve was refitted in every projection year and simulated path | Close the base table once and taper b(x) to zero | `test_no_projected_rate_rises_with_time_at_any_age` |
| The hedge ratio was quoted for whole life but valued paid-up cover, and left out random deaths | Only the benefit was valued on each path | Value the annual-premium loss and report finite books | `test_annual_premium_policy_moments_match_the_single_life_functions`, `test_random_deaths_dilute_a_hedge_until_both_books_are_large` |
| Backtest and pandemic forecasts used unfloored b(x) while pricing used floored; floored old ages were not disclosed | Two projection code paths | One projection for both, with the floored ages listed | `test_the_backtest_tests_the_floored_projection_used_for_pricing` |
| Drift error was simulated as normal although estimated from about twenty steps | Plug-in normal distribution | Draw volatility and drift from their posterior | `test_drift_error_is_student_t_not_normal` |
| IRR reported a rate for cash flows that start positive | Only sign changes were counted | Require the first flow to be negative | `test_irr_of_a_known_cash_flow` |
| Workbook issue age and term looked editable but broke the model; payback and IRR could differ from Python | Blue input styling and unguarded formulas | Fixed labels and guarded formulas | `test_workbook_only_offers_inputs_that_work` |
| This log said the tests re-derived the committed reports when they covered a few fields | Overstated control | Extend the tests and state what they do not cover | `test_longevity_results_are_re_derived_with_the_stored_seed` |
| Under the +10% mortality stress the workbook's IRR and payback checks showed `#VALUE!` | The checks subtracted results that had become the text "n/a" or "none" | Guard the comparisons with `ISNUMBER` and show "Changed scenario" | `test_workbook_checks_survive_a_scenario_without_irr_or_payback` |
| Small books showed a natural hedge that added risk, and mid-sized ones much less than it could remove | The sum assured was sized on the shared trend alone, ignoring random deaths | Also size it for each pool and report both | `test_a_finite_pool_takes_fewer_units_and_the_hedge_never_adds_risk` |
| The app's whole life reserve curve dropped to zero at the end | A value was stored for a duration no life reaches | Whole life reserves stop at the start of the last year | `test_prospective_reserves_agree_with_the_recursion` |
| Recomputed period life expectancy sat above the source tables' own figures | q came from a constant force of mortality while life expectancy added half a year | Use q = m / (1 + m/2) throughout and compare with the source | `test_a_constant_central_rate_gives_a_life_expectancy_of_one_over_m`, `test_the_expectancy_check_compares_every_table_with_its_source` |
| The app showed IRR "n/a" at high premiums where the workbook gave a rate | The search stopped at a rate of 1,000% | Solve for the discount factor, which needs no upper bound | `test_irr_needs_no_bracket`, `test_irr_is_found_when_the_first_year_loss_is_tiny` |
| The longevity range assumed independent yearly steps and reported no check of it | No diagnostic of the random-walk errors | Report their lag-1 correlation and the drift before and after 2009, with what they mean for the range | `test_step_diagnostics_show_a_change_of_drift`, `test_the_claims_written_in_words_still_hold` |
| Life expectancy charts drew a line across the omitted year | The series skipped the year instead of leaving it empty | Add an empty point at each excluded year | `test_app_runs_and_shows_the_stored_results` |
| The smallest year-to-year change in the data audit could include the excluded copy, and the text said "at the median age" for a median across ages | Only the later year of each pair was filtered | Filter both years and reword; the published figure did not change | `test_the_smallest_other_change_ignores_both_neighbours_of_a_copy` |
| CI checked only a few cells of the committed workbook and did not re-derive the volatility | The workbook test compared two fresh files with each other | Compare the committed workbook part by part and re-derive the volatility | `test_the_committed_workbook_is_the_one_the_study_produces`, `test_pricing_table_and_cohort_figures_are_re_derived` |

## Limitations

The flat table had lower backtest error for both sexes. The slower improvement scenario
illustrates the uncertainty, and the original result remains visible. Which year the repeated
table belongs to is unknown. The simulated range leaves out b(x), base-table, model and regime
uncertainty and takes the yearly steps of k(t) to be independent. The profit test has no
separate time-0 expense row. Population tables do not establish insured mortality. Lapses and
expenses lack experience calibration. The one-factor model can overstate natural hedging. See
the [README](../README.md) for scope.
