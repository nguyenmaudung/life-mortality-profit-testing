# Life mortality, reserves and profit testing

See how changes in US mortality affect life insurance premiums, reserves, term profits and annuity costs.

[![CI](https://github.com/nguyenmaudung/life-mortality-profit-testing/actions/workflows/ci.yml/badge.svg)](https://github.com/nguyenmaudung/life-mortality-profit-testing/actions/workflows/ci.yml)
[![Live app](https://img.shields.io/badge/live-app-1f4e79)](https://nguyenmaudung-life-mortality.streamlit.app)
![Python 3.12](https://img.shields.io/badge/python-3.12-1f4e79)

**Live demo:** https://nguyenmaudung-life-mortality.streamlit.app (if it is asleep, press the wake-up button)

[Run in your browser](https://nguyenmaudung.github.io/life-mortality-profit-testing/) ·
[Explore the Excel formulas](reports/profit_test.xlsx) · [View the results JSON](reports/study.json)

## Results

**20-year level term, male, issue age 40, $500,000 of cover** · 4.5% earned rate · 10% hurdle rate

| Annual gross premium | Net premium (valuation) | NPV per policy | Margin | IRR | Discounted payback |
|---:|---:|---:|---:|---:|---:|
| $2,670.97 | $2,374.85 | $831 | 5.0% | 18.8% | Year 9 |

**Higher mortality reverses the profit.** In the *Mortality +10%* scenario, NPV falls
from $831 to -$287 per policy at the same premium and reserves.

### Mortality and forecast validation

| Question | Male | Female |
|---|---|---|
| Life expectancy at 65, 2023 table | 18.20 | 20.72 |
| Cohort aged 65 in 2024, with projected improvement | 19.35 | 21.66 |
| Same, at the slower 2009-2019 trend | 18.92 | 21.51 |
| Backtest 2010-2019, RMSE of ln m: Lee-Carter | 0.1216 | 0.0861 |
| Backtest 2010-2019, RMSE of ln m: no improvement | 0.0884 | 0.0696 |

**The flat table beat Lee-Carter for both sexes.** US mortality improvement slowed after
2010. The model fitted to 1997–2009 carried the earlier trend forward, so the study also
shows how a slower trend changes remaining years of life at age 65.

![Life expectancy at 65](reports/figures/life_expectancy.png)

### Term insurance profit test

| Scenario (premium and reserves unchanged) | NPV | Margin |
|---|---|---|
| Mortality +10% | -$287 | -1.7% |
| Mortality -10% | $1,955 | 11.7% |
| No mortality improvement | $284 | 1.7% |
| Improvement at the 2009-2019 trend | $629 | 3.8% |
| Lapses x1.5 | $922 | 6.6% |
| Lapses x0.5 | $551 | 2.8% |
| Expenses +20% | $302 | 1.8% |
| Earned rate -1pp | $511 | 3.1% |
| Earned rate +1pp | $1,151 | 6.9% |
| Hurdle rate 12% | $573 | 3.7% |

Higher lapses *raise* profit here because each lapse releases the reserve without a cash
payment. The product is lapse-supported, which is a risk if policyholders keep their cover.

![Profit signature](reports/figures/profit_signature.png)

### Annuity longevity risk

A male annuity of 1 a year from age 65 is worth 12.2344 on the 2023 table,
12.7039 with projected improvement (3.8% more) and 12.5290 at the
slower trend. Across 5,000 simulated index paths the 99.5th percentile is 2.7% above
the mean. Pooling diversifies individual deaths. The shared trend remains. Risk per annuitant
falls from 11.1% of the mean with 10 lives to 1.14% with 10,000, against a floor of
1.09%. Selling whole life insurance at age 45 offsets part of it (22.8 of sum
assured per 1 of annual annuity removes 84.0% of the variance in this one-factor
model, which overstates how well real books hedge).

![Longevity risk](reports/figures/longevity_risk.png)

### Premiums and annuity values (interest 4.5%)

| Sex | Age | Whole life, per 1,000 | 20-year term, per 1,000 | Life annuity-due |
|---|---|---|---|---|
| male | 30 | 6.80 | 2.70 | 20.056 |
| male | 40 | 10.36 | 4.61 | 18.718 |
| male | 50 | 16.53 | 8.83 | 16.779 |
| male | 60 | 27.36 | 17.35 | 14.200 |
| female | 30 | 5.28 | 1.43 | 20.688 |
| female | 40 | 8.32 | 2.74 | 19.461 |
| female | 50 | 13.49 | 5.47 | 17.683 |
| female | 60 | 22.67 | 11.99 | 15.214 |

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

- **Mortality modelling** — fit Lee-Carter and compare forecasts with a flat table.
- **Life contingencies** — price term and whole life benefits using the equivalence principle.
- **Reserving** — reconcile prospective reserves with the Fackler recursion.
- **Profit testing** — measure strain, discounted payback and sensitivity to lapses and mortality.
- **Longevity risk** — separate pooling effects from shared trends and estimate a natural hedge.

## Method

1. **Data checks (ASOP 23).** Across 54 annual tables, check one source per sex and year,
   ages 0-99 complete, rates in range, and l(x) consistent with q(x).
   See the [data audit](reports/data_audit.json).
2. **Model.** `ln m(x,t) = a(x) + b(x) k(t)` for ages 20-99, fitted by singular value
   decomposition on 1997-2019. The first component explains 74.3% (male) and
   75.4% (female) of the variation. `k` follows a random walk with drift
   (-0.510 a year, male).
3. **Projection.** Start from the observed 2023 table. Set negative b(x) to zero to avoid
   extending past increases in young-adult death rates indefinitely. A Kannisto curve
   extends mortality through age 120.
4. **Life contingencies.** Annual premiums in advance, benefits at the end of the year of
   death, prospective net premium reserves checked against the Fackler recursion.
5. **Pandemic.** The fit excludes 2020–2023. The model forecast 18.31 remaining
   years for men aged 65 in 2020. The observed value was 17.03.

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
- The one-factor model cannot move young and old ages independently, and it failed the
  2010-2019 backtest against a flat table.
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
