# Interview defense

The pipeline fills these notes from the published study results.

## 30-second pitch

“I used US life tables to explore how mortality affects insurance prices, reserves and
annuity costs. The term policy earns $831 in present value at a 5.0% margin, but
the *Mortality +10%* scenario takes that to -$287. That sensitivity matters
because a flat table beat Lee-Carter in the backtest for both sexes. I’d show the slower
trend alongside the central projection before relying on either for a pricing decision.”

## Questions

1. **What does Lee-Carter assume?** One index k(t) drives every age, each with its own
   sensitivity b(x), around an average shape a(x). So all ages move together.
2. **Why do b(x) and k(t) need constraints?** The product b(x)k(t) is unchanged if one is
   scaled up and the other down. We fix sum b = 1 and sum k = 0.
3. **How is it fitted?** Subtract the row means a(x) from ln m, then take the first singular
   vectors. It fits log rates, not death counts, because only rates are available here.
4. **The source data had a problem. What did you do?** The archive holds one table for both
   2016 and 2017 (male m(x) identical at all 100 ages).
   I leave 2017 out and treat the step over it as two years. Keeping the copy gives
   volatility 0.471 instead of 0.527 and a 99.5th percentile of
   3.06% instead of 3.25%. Dropping 2016 instead gives
   3.25%, so which copy goes matters little.
5. **Why start the projection from the 2023 table and not the fitted 2019 values?** To start
   from the latest observed level; the trend is still estimated on 1997-2019. The cost is that
   2023 may still carry some pandemic excess: period e65 was 18.19 against
   18.20 in 2019 for men, and 20.71 against 20.82 for women.
6. **Why exclude 2020-2023 from the fit?** The pandemic is a shock, not a trend. The model
   expected male period e65 of 18.30 in 2020 and it was 17.03.
7. **Did the model pass its backtest?** No. RMSE of ln m was 0.1139 against 0.0828
   for a flat table (male, 2010-2019 without 2017). The floor on b(x) is not the cause: the unfloored
   forecast scores 0.1138. Improvement slowed after 2010.
8. **So why use it?** To see what the long-run trend implies, next to a slower trend
   (18.83 instead of 19.34 for male cohort e65). Using only the best
   backtest would mean assuming no improvement ever, which understates annuity liabilities.
9. **Why set negative b(x) to zero?** At male ages 25-35 and 95-99 death rates rose as the
   index fell, and projecting that for a century is not credible. It hardly moves the results:
   the male age-30 term premium per 1,000 is 2.690 with the floor and
   2.698 without, and cohort e65 is 19.340 against
   19.330 (a 65-year-old only meets the floored old ages).
10. **Can projected mortality get worse over time here?** No. The 2023 table is closed to age
    120 with one Kannisto curve, b(x) is never negative and tapers to zero, and k falls
    on the central path. Refitting the curve in every projection year, as an earlier version
    did, raised rates above age 99 while younger ages improved.
11. **Period versus cohort life expectancy?** Period uses one calendar year's rates; cohort
    follows one birth year through future years, including improvement.
12. **Net versus gross premium?** Net premium covers benefits only on the valuation basis
    ($2,374.16). Gross premium ($2,670.13) also pays expenses and the 5.0% margin.
13. **Why is year 1 negative (-$1,514)?** New business strain: initial expenses and the
    first reserve come before the later profits. Discounted payback is year 9. The
    acquisition cost is paid with the first premium, which exceeds it by $818;
    if it did not, the model would finance the gap at the earned rate and flatter NPV.
14. **Why do more lapses help?** No cash value is paid, so the reserve is released on lapse
    (NPV $923 with 1.5x lapses, $551 with half). This is
    lapse-supported pricing, and persistency improving would hurt.
15. **Which published stress gives the lowest NPV?** The *Mortality +10%* scenario
    gives -$287 at the original premium and reserve basis. The stresses use
    different sizes, so ranking them does not establish their relative likelihood.
16. **Can diversification remove longevity risk?** Only the random part. Per-annuitant risk
    falls from 11.1% (10 lives) to 1.28% (10,000) with a floor of 1.23%.
17. **How is the longevity range built, and what is missing?** Each of 5,000 paths draws a
    volatility and a drift from their posterior, then yearly noise, so the drift error is
    Student-t with 20 degrees of freedom. b(x), the base table, model form and regime
    change are not sampled. Only 0.36% of paths fall below the
    no-improvement annuity although the flat table won the backtest, so I would not call this
    a full uncertainty estimate. The walk also takes yearly steps to be independent. Their
    lag-1 correlation in the fitted years is 0.29 for men and 0.22 for
    women, inside the ±0.43 that chance allows with 21 steps, but the male
    drift slowed from -0.733 in 1997-2009 to -0.292 in 2009-2019. If
    that persistence is real, the drift is less certain than the simulation says.
18. **Does life insurance hedge annuities?** Partly. Annual-premium whole life from age
    45 has correlation -0.92 with the annuity across paths, and
    17.4 of sum assured per 1 of annuity removes 84.6% of the
    systematic variance. Random deaths change the best size. With 1,000 lives in each book it
    is 10.0, removing 27.0% of the variance, while 17.4
    would remove 12.4%. With 100 lives each it is 2.1 and removes
    1.1%; holding 17.4 there gives -59.4%, so an oversized hedge adds
    risk. With annual premiums longer life delays the claim and also brings in more premiums;
    paid-up cover gets only the first effect, so it would need more (22.7). A
    one-factor model makes the two books move together more than they would.
19. **How do you turn m(x) into q(x)?** q = m / (1 + m/2), with deaths spread evenly over each
    year of age, which is the relation the source tables satisfy. The half year added to life
    expectancy rests on the same assumption, and period e65 recomputed this way is within
    0.010 years of every source table's own figure. An earlier version took q from a
    constant force of mortality and still added the half year, which overstated life
    expectancy.
20. **What did AI contribute?** Anthropic Claude and OpenAI Codex assisted with code, tests
    and drafts. The pipeline generates the numbers. The tests check selected calculations
    and consistency, while the actuarial assumptions still require professional judgment.

## Formulas

- From the central death rate: q = m / (1 + m/2). Complete life expectancy: sum of kpx over
  k >= 1, plus 1/2.
- Survival: kpx = product of (1 - q(x+j)) for j < k.
- Whole life insurance: A = sum of v^(k+1) kpx q(x+k). Annuity-due: a = sum of v^k kpx.
  Identity: A + d a = 1, with d = i / (1 + i).
- Net premium: P = A / a. Prospective reserve: tV = A(x+t) - P a(x+t), both over the
  remaining n - t years for an n-year term.
- Fackler: (tV + P)(1 + i_v) = q(x+t) + p(x+t) (t+1)V, with i_v the valuation rate.
- Profit vector: (V(t-1) + G - e)(1 + i_e) - q S - (1 - q)(1 - w) V(t), with i_e the earned
  rate. Signature: profit vector times the probability of being in force at the start of the
  year.
- Whole life loss variance: (1 + P/d)^2 (²A - A^2), where ²A is A at double the force of
  interest. It does not hold for term cover.
- Random walk over a gap of h years: k(t+h) - k(t) ~ N(h drift, h sigma^2).
- Pooled annuity risk: Var = E[Var(Z | path)] / N + Var(E[Z | path]).
- Minimum-variance hedge: h = -Cov(E[Z | path], E[L | path]) / Var(E[L | path]), with Z the
  annuity value and L the policy's loss. With N lives in each book and random deaths:
  h(N) = -Cov(E[Z | path], E[L | path]) / (Var(E[L | path]) + E[Var(L | path)] / N).

## Do it by hand once

With constant mortality q and i = 4.5%, compute A = q / (i + q), a = (1 + i) / (i + q) and
P = q / (1 + i). Then check A + d a = 1.
