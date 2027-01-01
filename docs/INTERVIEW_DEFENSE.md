# Interview defense

Study this until you can answer without it. Numbers are filled in by the pipeline.

## 30-second pitch

"I built a mortality projection on US life tables from 1997 to 2023 and used it to price and
reserve life insurance, profit-test a 20-year term policy and measure annuity longevity risk.
The result I learned most from is the backtest: Lee-Carter fitted to 2009 predicted the next
decade worse than assuming no improvement at all, so I show a slower-trend scenario next to
the model."

## Questions

1. **What does Lee-Carter assume?** One index k(t) drives every age, each with its own
   sensitivity b(x), around an average shape a(x). So all ages move together.
2. **Why do b(x) and k(t) need constraints?** The product b(x)k(t) is unchanged if one is
   scaled up and the other down. We fix sum b = 1 and sum k = 0.
3. **How is it fitted?** Subtract the row means a(x) from ln m, then take the first singular
   vectors. It fits log rates, not death counts, because only rates are available here.
4. **Why start the projection from the 2023 table and not the fitted 2019 values?** To start
   from the latest observed level; the trend is still estimated on 1997-2019.
5. **Why exclude 2020-2023 from the fit?** The pandemic is a shock, not a trend. The model
   expected male e65 of 18.31 in 2020 and it was 17.03.
6. **Did the model pass its backtest?** No. RMSE of ln m was 0.1216 against 0.0884
   for a flat table (male). Improvement slowed after 2010.
7. **So why use it?** To see what the long-run trend implies, next to a slower trend
   (18.92 instead of 19.35 for male cohort e65). Using only the best
   backtest would mean assuming no improvement ever, which understates annuity liabilities.
8. **Why set negative b(x) to zero?** Death rates at ages 23-36 rose in the 2010s. Projecting
   that rise for 100 years is not credible. It changes male cohort e65 only from
   19.35 to 19.35.
9. **Period versus cohort life expectancy?** Period uses one calendar year's rates; cohort
   follows one birth year through future years, including improvement.
10. **Net versus gross premium?** Net premium covers benefits only on the valuation basis
    ($2,374.85). Gross premium ($2,670.97) also pays expenses and the 5.0% margin.
11. **Why is year 1 negative (-$1,515)?** New business strain: initial expenses and the
    first reserve come before the later profits. Discounted payback is year 9.
12. **Why do more lapses help?** No cash value is paid, so the reserve is released on lapse
    (NPV $922 with 1.5x lapses, $551 with half). This is
    lapse-supported pricing, and persistency improving would hurt.
13. **Which assumption matters most?** Mortality: 10% higher experience gives NPV
    -$287.
14. **Can diversification remove longevity risk?** Only the random part. Per-annuitant risk
    falls from 11.1% (10 lives) to 1.14% (10,000) with a floor of 1.09%.
15. **Does life insurance hedge annuities?** Partly: correlation -0.92, and
    84.0% variance reduction here. A one-factor model overstates this, because
    the insured and the annuitants are assumed to improve together.
16. **What did you do yourself and what did AI do?** Answer truthfully: the code and drafts
    were written with AI assistants. Before an interview, re-derive the formulas below, change
    inputs in the workbook, and be able to explain each result.

## Formulas

- Survival: kpx = product of (1 - q(x+j)) for j < k.
- Whole life insurance: A = sum of v^(k+1) kpx q(x+k). Annuity-due: a = sum of v^k kpx.
  Identity: A + d a = 1, with d = i / (1 + i).
- Net premium: P = A / a. Prospective reserve: tV = A(x+t) - P a(x+t).
- Fackler: (tV + P)(1 + i) = q(x+t) + p(x+t) (t+1)V.
- Profit vector: (V(t-1) + G - e)(1 + i) - q S - (1 - q)(1 - w) V(t).
  Signature: profit vector times the probability of being in force at the start of the year.
- Loss variance: (1 + P/d)^2 (2A - A^2).
- Pooled annuity risk: Var = E[Var(Z | path)] / N + Var(E[Z | path]).

## Do it by hand once

With q constant at 0.02 and i = 4.5%, compute A = q / (i + q), a = (1 + i) / (i + q) and
P = q / (1 + i). Then check A + d a = 1.
