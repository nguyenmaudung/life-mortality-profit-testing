# Life mortality, reserves and profit testing

[![CI](https://github.com/nguyenmaudung/life-mortality-profit-testing/actions/workflows/ci.yml/badge.svg)](https://github.com/nguyenmaudung/life-mortality-profit-testing/actions/workflows/ci.yml)

Lee-Carter mortality projection on US population life tables 1997-2023, turned into life
insurance premiums, reserves, a term insurance profit test and annuity longevity risk.

**Live demo:** https://nguyenmaudung-life-mortality.streamlit.app (if it is asleep, press the
wake-up button). In-browser version: https://nguyenmaudung.github.io/life-mortality-profit-testing/
(Python runs in your browser, so the first visit can take a minute or two; if a package download
fails, reload).
**Excel workbook:** [reports/profit_test.xlsx](reports/profit_test.xlsx), a profit test in live
formulas.

## Results

| Question | Male | Female |
|---|---|---|
| Life expectancy at 65, 2023 table | 18.20 | 20.72 |
| Cohort aged 65 in 2024, with projected improvement | 19.35 | 21.66 |
| Same, at the slower 2009-2019 trend | 18.92 | 21.51 |
| Backtest 2010-2019, RMSE of ln m: Lee-Carter | 0.1216 | 0.0861 |
| Backtest 2010-2019, RMSE of ln m: no improvement | 0.0884 | 0.0696 |

**The backtest is the finding to keep in mind.** Fitted to 1997-2009, Lee-Carter predicted
2010-2019 *worse* than simply holding the 2009 table unchanged: improvement in US mortality
slowed after 2010 and the model carried the old trend forward. Every long-term figure here
should be read with that in mind, which is why a slower trend is shown beside it.

![Life expectancy at 65](reports/figures/life_expectancy.png)

### Term insurance profit test

20-year level term, male aged 40, $500,000 sum assured, 4.5% earned, 10% hurdle rate.

| Gross premium | Net premium (valuation) | NPV | Margin | IRR | Discounted payback |
|---|---|---|---|---|---|
| $2,670.97 | $2,374.85 | $831 | 5.0% | 18.8% | year 9 |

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

Higher lapses *raise* the profit here: with no cash value, each lapse releases the reserve.
The product is lapse-supported, which is a risk if policyholders keep their cover.

![Profit signature](reports/figures/profit_signature.png)

### Annuity longevity risk

A male annuity of 1 a year from age 65 is worth 12.2344 on the 2023 table,
12.7039 with projected improvement (3.8% more) and 12.5290 at the
slower trend. Across 5,000 simulated index paths the 99.5th percentile is 2.7% above
the mean. Pooling lives removes random deaths but not the shared trend: risk per annuitant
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

These are net premiums on **population** mortality, which is heavier than the mortality of
people who buy insurance, so real premiums for healthy applicants are lower.

## Method

1. **Data checks (ASOP 23).** 54 annual tables (27 years, two sexes): one source per year,
   ages 0-99 complete, rates in range, and l(x) consistent with q(x).
   Results: [reports/data_audit.json](reports/data_audit.json).
2. **Model.** `ln m(x,t) = a(x) + b(x) k(t)` for ages 20-99, fitted by singular value
   decomposition on 1997-2019. The first component explains 74.3% (male) and
   75.4% (female) of the variation. `k` follows a random walk with drift
   (-0.510 a year, male).
3. **Projection.** Starts from the observed 2023 table. Where b(x) is negative (ages 23-36 and
   the oldest ages) it is set to zero, so that the 2010s rise in young-adult death rates is not
   extended for a century. Ages 100-120 follow a Kannisto curve.
4. **Life contingencies.** Annual premiums in advance, benefits at the end of the year of
   death, prospective net premium reserves checked against the Fackler recursion.
5. **Pandemic.** 2020-2023 are left out of the fit and compared with it: the model expected a
   male life expectancy at 65 of 18.31 in 2020; it was 17.03.

## Run it

```bash
python -m venv .venv && .venv/Scripts/python -m pip install -r requirements-dev.txt
python -m scripts.download_data   # about 3 MB from lifetable.de
python -m scripts.run_pipeline    # rebuilds reports/, README.md and docs/INTERVIEW_DEFENSE.md
pytest && ruff check .
streamlit run app.py
```

## Data

Life tables: [Human Life-Table Database](http://www.lifetable.de) (original tables from the
US National Center for Health Statistics). The database asks users not to pass on their copy,
so the raw file is not in this repository; `scripts/download_data.py` fetches it from the
source. Published here are model parameters and results.

## Limitations

- Population, not insured-lives or annuitant, mortality; no select period.
- One-factor model: it cannot move young and old ages independently, and it failed the
  2010-2019 backtest against a flat table.
- No death counts or exposures, so k(t) is not refitted to deaths.
- Level interest rates; lapses and expenses are stated assumptions, not data.
- No tax, capital requirement, reinsurance or cash values.

## AI-Assisted Engineering & Actuarial Governance Disclosure (ASOP 56 / 23 / 41)

The code, tests and text in this repository were written with AI assistants (Claude Code,
Anthropic). Numbers come only from the deterministic Python pipeline (seed 42) and are covered
by unit tests with known answers. No person has reviewed the code line by line, and no
credentialed actuary has reviewed the results: this is an educational project, not an
actuarial opinion or a pricing basis. See [docs/AI_GOVERNANCE_LOG.md](docs/AI_GOVERNANCE_LOG.md)
and [docs/INTERVIEW_DEFENSE.md](docs/INTERVIEW_DEFENSE.md).
