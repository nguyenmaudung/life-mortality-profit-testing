# Life mortality, reserves and profit testing

**What do changes in U.S. mortality do to the price, the reserves and the profit of life insurance?** In the *Mortality +10%* scenario, the value of a 20-year policy falls from $831 to -$287. And a well-known forecast (Lee-Carter) did worse than assuming no change at all on the years it had not seen.

**Live demo:** https://nguyenmaudung-life-mortality.streamlit.app (if it is asleep, press the wake-up button) · [Run in your browser](https://nguyenmaudung.github.io/life-mortality-profit-testing/) · [Excel workbook](reports/profit_test.xlsx) · [Results JSON](reports/study.json)

[![CI](https://github.com/nguyenmaudung/life-mortality-profit-testing/actions/workflows/ci.yml/badge.svg)](https://github.com/nguyenmaudung/life-mortality-profit-testing/actions/workflows/ci.yml)

![Deaths by age for U.S. men, one line per year from 1997 to 2023, with 2021 in red](assets/cover.jpg)

## Results

**20-year level term, male, issue age 40, $500,000 of cover** · 4.5% earned rate · 10% hurdle rate

| Annual gross premium | Net premium (valuation) | NPV per policy | Margin | IRR | Discounted payback |
|---:|---:|---:|---:|---:|---:|
| $2,670.13 | $2,374.16 | $831 | 5.0% | 18.8% | Year 9 |

Assumptions: net premium reserves at 3.5%; lapses of 10% in year 1 and
6% after, with no surrender value; acquisition expense of $250 plus
60% of the first premium; renewal expense of $40, rising 2% a year,
plus 5% of premium. All are assumptions, not company experience.

**Higher mortality reverses the profit.** In the *Mortality +10%* scenario, NPV falls
from $831 to -$287 per policy at the same premium and reserves.

### Mortality and forecast validation

| Question | Male | Female |
|---|---|---|
| Period life expectancy at 65, 2023 table | 18.19 | 20.71 |
| Cohort aged 65 in 2024, with projected improvement | 19.34 | 21.66 |
| Same, at the slower 2009-2019 trend | 18.83 | 21.46 |
| Backtest 2010-2019 without 2017, RMSE of ln m: Lee-Carter | 0.1139 | 0.0805 |
| Backtest 2010-2019 without 2017, RMSE of ln m: no improvement | 0.0828 | 0.0658 |

**The flat table beat Lee-Carter for both sexes.** US mortality improvement slowed after
2010. The model fitted to 1997–2009 carried the earlier trend forward, so the study also
shows how a slower trend changes remaining years of life at age 65.

![Life expectancy at 65](reports/figures/life_expectancy.png)

### Data quality: one year is a copy

The source archive holds the same table for 2016 and 2017. Male m(x)
is identical at all 100 ages. Female m(x) is identical at 60 ages
and within 0.00016 at the others. In every other pair of neighbouring years the median
relative difference in m(x) across ages is at least 0.58%. The pipeline detects the
copy and leaves 2017 out of every fit, backtest and chart. Interpolating would add
a year nobody observed, and the archive does not show which of the two years the table belongs
to.

| Male results | 2017 left out (used) | Copy kept | 2016 left out instead |
|---|---:|---:|---:|
| Drift of k(t) a year | -0.533 | -0.510 | -0.533 |
| Random-walk volatility | 0.527 | 0.471 | 0.528 |
| Cohort life expectancy at 65 | 19.340 | 19.350 | 19.340 |
| Term premium for a 5.0% margin | $2,670.13 | $2,670.98 | $2,670.13 |
| Annuity 99.5th percentile above mean | 3.25% | 3.06% | 3.25% |

### Term insurance profit test

| Scenario (premium and reserves unchanged) | NPV | Margin |
|---|---|---|
| Mortality +10% | -$287 | -1.7% |
| Mortality -10% | $1,955 | 11.7% |
| No mortality improvement | $280 | 1.7% |
| Improvement at the 2009-2019 trend | $586 | 3.5% |
| Lapses x1.5 | $923 | 6.6% |
| Lapses x0.5 | $551 | 2.8% |
| Expenses +20% | $302 | 1.8% |
| Earned rate -1pp | $511 | 3.1% |
| Earned rate +1pp | $1,151 | 6.9% |
| Hurdle rate 12% | $573 | 3.7% |

Higher lapses *raise* profit here because each lapse releases the reserve without a cash
payment. The product is lapse-supported, which is a risk if policyholders keep their cover.

![Profit signature](reports/figures/profit_signature.png)

### Annuity longevity risk

A male annuity of 1 a year from age 65, paid in advance and discounted at 4.5%, is worth
12.2326 on the 2023 table, 12.6985 with projected improvement (3.8%
more) and 12.4905 at the slower trend. Across 5,000 simulated index paths the 99.5th
percentile is 3.25% above the mean. This is a run-off measure, not a one-year capital
figure. Pooling diversifies individual deaths. The shared trend remains. Risk per annuitant falls
from 11.1% of the mean with 10 lives to 1.28% with 10,000, against a floor of
1.23%.

The paths sample the yearly noise of the random walk and the error in its drift and volatility
(a Student-t drift error with 20 degrees of freedom). They do not sample b(x), the base
table, the form of the model or a change of regime. Only 0.36% of paths end
below the no-improvement value, although the flat table won the backtest, so the real
uncertainty is wider than this range.

The random walk also takes the yearly steps of k(t) to be independent. In the fitted years the
lag-1 correlation of the steps is 0.29 (male) and 0.22 (female). With
21 steps, chance alone usually stays within ±0.43, so this does not reject
independence, nor does it establish it. The male drift did slow, from -0.733 a year
in 1997-2009 to -0.292 in 2009-2019. If that persistence is real, the range is too
narrow.

Whole life insurance bought at age 45 with level annual premiums hedges part of the
shared trend: a sum assured of 17.4 per 1 of annual annuity removes
84.6% of the systematic variance (paid-up cover would need 22.7).
That sizing ignores random deaths. With as many policyholders as annuitants, a small life book
is noisy and the variance-minimising sum assured is smaller:

| Lives in each book | Sum assured sized for the book | Variance removed | Removed with 17.4, sized on the trend alone |
|---:|---:|---:|---:|
| 100 | 2.1 | 1.1% | -59.4% |
| 1,000 | 10.0 | 27.0% | 12.4% |
| 10,000 | 16.2 | 72.9% | 72.5% |

A negative figure means the hedge adds risk: that comes from holding the trend-only sum assured
in a small book. The one-factor model also overstates how well real books hedge.

![Longevity risk](reports/figures/longevity_risk.png)

### Premiums and annuity values (interest 4.5%, paid in advance)

| Sex | Age | Whole life, per 1,000 | 20-year term, per 1,000 | Life annuity-due |
|---|---|---|---|---|
| male | 30 | 6.79 | 2.69 | 20.058 |
| male | 40 | 10.37 | 4.61 | 18.717 |
| male | 50 | 16.54 | 8.82 | 16.778 |
| male | 60 | 27.38 | 17.36 | 14.196 |
| female | 30 | 5.27 | 1.42 | 20.691 |
| female | 40 | 8.31 | 2.73 | 19.464 |
| female | 50 | 13.48 | 5.46 | 17.687 |
| female | 60 | 22.66 | 11.98 | 15.216 |

These net premiums use **population** mortality. Underwriting can change the risk profile
of insured lives, and actual premiums also depend on expenses and margins.

## How it works

```mermaid
flowchart LR
    A["US life tables"] --> B["Tested Python engine"]
    B --> C["reports/*.json"]
    C --> D["Streamlit app"]
    C --> E["README and interview notes"]
```

## What it demonstrates

- **Data quality** — catch a repeated source table and show what the fix changes.
- **Mortality modelling** — fit Lee-Carter and compare forecasts with a flat table.
- **Life contingencies** — price term and whole life benefits using the equivalence principle.
- **Reserving** — reconcile prospective reserves with the Fackler recursion.
- **Profit testing** — measure strain, discounted payback and sensitivity to lapses and mortality.
- **Longevity risk** — separate pooling effects from shared trends and test a natural hedge.

## Method

1. **Data checks (ASOP 23).** Across 54 annual tables: one source per sex and
   year, ages 0-99 present once each, rates in range, l(x) and m(x) consistent with q(x), and no
   year repeating another. See the [data audit](reports/data_audit.json).
2. **Model.** `ln m(x,t) = a(x) + b(x) k(t)` for ages 20-99, fitted by singular value
   decomposition on 1997-2019 without 2017. The first component explains
   75.8% (male) and 76.1% (female) of the variation. `k` follows a random
   walk with drift (-0.533 a year, male); the two-year step over the gap has twice the
   variance.
3. **Projection.** Start from the observed 2023 table, closed to age 120 with a Kannisto
   curve. Negative b(x) is set to zero (male ages 25-35 and 95-99, female 23-36 and 96-99) so that
   past rises in death rates are not projected. b(x) tapers to zero from age 99 to 120,
   so no projected rate rises with time and none improves from age 95 (male) or
   96 (female). The floor barely moves prices: the male age-30 term premium per
   1,000 is 2.690 with it and 2.698 without.
4. **Life contingencies.** Annual premiums in advance, benefits at the end of the year of
   death, prospective net premium reserves checked against the Fackler recursion. Rates become
   probabilities as q = m / (1 + m/2), with deaths spread evenly over each year of age, which is
   the relation the source tables satisfy. In all 54 tables, period life
   expectancy at 65 recomputed this way from m(x) is within 0.010 years of the original
   table's own figure (the archive's e(x)Orig column).
5. **Pandemic.** The fit excludes 2020–2023. The model forecast a period life expectancy of
   18.30 years for men aged 65 in 2020. The observed value was
   17.03.

## Run it

With the project environment installed, the app and tests run offline from committed reports.
For a fresh environment, install `requirements-dev.txt` for development or `requirements.txt`
for the app alone.

```powershell
$env:PYTHONUTF8 = "1"
.venv\Scripts\python.exe -m streamlit run app.py
```

Run the checks and build the browser bundle from the repository root.

```powershell
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m ruff check .
.venv\Scripts\python.exe -m scripts.build_site
```

To regenerate the reports, figures, workbook and documents, download the tables once
with network access. Skip the download if the archive is already present.

```powershell
.venv\Scripts\python.exe -m scripts.download_data
.venv\Scripts\python.exe -m scripts.run_pipeline
```

## Data

The [Human Life-Table Database](https://www.lifetable.de) provides US life tables from the
National Center for Health Statistics for 1997–2023. The database asks users to obtain their
own copies. This repository publishes model parameters and results and omits the raw archive.

## Limitations

- Population mortality may differ from insured or annuitant experience. There is no select period.
- The one-factor model cannot move young and old ages independently, and it lost to a flat
  table in the backtest (2010-2019 without 2017).
- The longevity range leaves out b(x), base-table, model and regime uncertainty, takes the
  yearly steps of k(t) to be independent, and projects no improvement at the oldest ages.
- The source repeats one table; the study leaves one of the two years out and cannot recover
  the missing one.
- No death counts or exposures, so k(t) is not refitted to deaths.
- Interest rates are level. Lapses and expenses are assumptions without experience calibration.
- No tax, capital requirement, reinsurance or cash values.

## AI-Assisted Engineering & Actuarial Governance Disclosure (ASOP 56 / 23 / 41)

OpenAI Codex and Anthropic Claude helped produce the code, tests and first drafts.
Deterministic Python generates the published figures with simulation seed 42.
Tests check known answers, actuarial identities and agreement with the reports. No
credentialed actuary has reviewed the results. This educational study provides neither an
actuarial opinion nor a pricing basis.

The governance notes cover modelling (ASOP 56, effective 1 October 2020), data quality
(ASOP 23, effective 30 April 2017) and communication (ASOP 41, 2010 revision effective
1 May 2011). The next ASOP 41 revision takes effect 1 July 2027.
See the [governance log](docs/AI_GOVERNANCE_LOG.md) and [interview notes](docs/INTERVIEW_DEFENSE.md).
