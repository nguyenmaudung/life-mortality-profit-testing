"""Identities and closed forms for premiums, reserves, profit testing and longevity."""

from dataclasses import replace

import numpy as np
import pytest

from lifecont import actuarial, leecarter, longevity, profit, tables

RATE = 0.045


def gompertz_q(age: int = 40, omega: int = 120) -> np.ndarray:
    ages = np.arange(age, omega + 1)
    q = 1 - np.exp(-0.00005 * np.exp(0.095 * ages))
    q[-1] = 1.0
    return q


def test_insurance_and_annuity_identity():
    q = gompertz_q()
    d = RATE / (1 + RATE)
    assert actuarial.insurance(q, RATE) + d * actuarial.annuity_due(q, RATE) == pytest.approx(1.0)
    premium = actuarial.net_premium(q, RATE)
    assert premium == pytest.approx(1 / actuarial.annuity_due(q, RATE) - d)


def test_constant_mortality_closed_forms():
    q = np.full(3000, 0.02)
    q[-1] = 1.0
    assert actuarial.insurance(q, RATE) == pytest.approx(0.02 / (RATE + 0.02))
    assert actuarial.annuity_due(q, RATE) == pytest.approx((1 + RATE) / (RATE + 0.02))
    assert actuarial.net_premium(q, RATE) == pytest.approx(0.02 / (1 + RATE))


@pytest.mark.parametrize("term", [None, 1, 20])
def test_prospective_reserves_agree_with_the_recursion(term):
    q = gompertz_q()
    prospective = actuarial.reserves(q, RATE, term)
    assert prospective[0] == pytest.approx(0.0, abs=1e-12)
    assert actuarial.reserves_by_recursion(q, RATE, term) == pytest.approx(prospective, abs=1e-9)
    if term is None:
        # Nobody outlives the table: the curve ends at v - P, not at a zero past the last age.
        assert len(prospective) == len(q)
        assert prospective[-1] == pytest.approx(1 / (1 + RATE) - actuarial.net_premium(q, RATE))
    else:
        assert len(prospective) == term + 1
        assert prospective[-1] == 0.0


def test_loss_variance_matches_direct_enumeration():
    q = gompertz_q(70)
    premium = actuarial.net_premium(q, RATE)
    v = 1 / (1 + RATE)
    probability = tables.survival(q) * q
    k = np.arange(len(q))
    loss = v ** (k + 1) - premium * (1 - v ** (k + 1)) / (RATE * v)
    assert probability.sum() == pytest.approx(1.0)
    assert probability @ loss == pytest.approx(0.0, abs=1e-12)
    assert actuarial.loss_variance(q, RATE) == pytest.approx(probability @ loss**2)


def test_profit_vanishes_when_nothing_differs_from_the_valuation_basis():
    q = gompertz_q()
    free = replace(
        profit.Assumptions(),
        earned_rate=0.035,
        lapse_first_year=0.0,
        lapse_later_years=0.0,
        initial_expense=0.0,
        initial_expense_of_premium=0.0,
        renewal_expense=0.0,
        renewal_expense_of_premium=0.0,
    )
    premium = free.sum_assured * actuarial.net_premium(q, free.valuation_interest, free.term)
    result = profit.profit_test(q, premium, free)
    assert result["profit_vector"] == pytest.approx(np.zeros(free.term), abs=1e-6)


@pytest.mark.parametrize("margin", [0.0, 0.05, 0.2])
def test_solved_premium_delivers_the_margin(margin):
    q, base = gompertz_q(), profit.Assumptions()
    premium = profit.premium_for_margin(q, base, margin)
    assert profit.profit_test(q, premium, base)["margin"] == pytest.approx(margin, abs=1e-9)


def test_profit_vector_by_hand_for_a_two_year_term():
    q = np.array([0.1, 0.2, 1.0])
    a = replace(
        profit.Assumptions(),
        sum_assured=1000.0,
        term=2,
        valuation_interest=0.0,
        earned_rate=0.0,
        lapse_first_year=0.5,
        initial_expense=10.0,
        initial_expense_of_premium=0.0,
        renewal_expense=5.0,
        renewal_expense_of_premium=0.0,
        expense_inflation=0.0,
    )
    # Net premium at 0%: (0.1 + 0.9 * 0.2) / (1 + 0.9) of 1000 = 147.368421; 1V = 52.631579.
    result = profit.profit_test(q, 200.0, a)
    assert result["reserve"] == pytest.approx([0.0, 1000 * (0.2 - 0.28 / 1.9), 0.0])
    first = (200 - 10) - 0.1 * 1000 - 0.9 * 0.5 * result["reserve"][1]
    second = result["reserve"][1] + 200 - 5 - 0.2 * 1000
    assert result["profit_vector"] == pytest.approx([first, second])
    assert result["in_force"] == pytest.approx([1.0, 0.45])


def test_irr_of_a_known_cash_flow():
    # -100 at the end of year 1 and +121 at the end of year 3: (1 + r)^2 = 1.21.
    assert profit.irr(np.array([-100.0, 0.0, 121.0])) == pytest.approx(0.1)
    assert profit.irr(np.array([-100.0, 250.0, -10.0])) is None
    # Money received first and repaid later is borrowing: 21% is a cost, not a return.
    assert profit.irr(np.array([100.0, -121.0])) is None
    assert profit.irr(np.zeros(3)) is None


@pytest.mark.parametrize(
    "flows, rate",
    [
        ([-1.0, 30.0], 29.0),
        ([-1000.0, 1.0], -0.999),
        ([0.0, -100.0, 0.0, 121.0, 0.0], 0.1),
    ],
    ids=["above 1000 percent", "near minus 100 percent", "zeros at both ends"],
)
def test_irr_needs_no_bracket(flows, rate):
    assert profit.irr(np.array(flows)) == pytest.approx(rate)


def test_irr_is_found_when_the_first_year_loss_is_tiny():
    q, a = gompertz_q(), profit.Assumptions()
    # The first year's result is linear in the premium: pick the premium that loses 1.
    low, high = (profit.profit_test(q, g, a)["profit_signature"][0] for g in (1_000.0, 2_000.0))
    result = profit.profit_test(q, 1_000.0 + 1_000.0 * (-1.0 - low) / (high - low), a)
    flows = result["profit_signature"]
    assert flows[0] == pytest.approx(-1.0) and np.all(flows[1:] > 0)
    assert result["irr"] > 10
    discount = (1 + result["irr"]) ** -np.arange(1.0, a.term + 1)
    assert flows @ discount == pytest.approx(0.0, abs=1e-9)


def test_a_constant_central_rate_gives_a_life_expectancy_of_one_over_m():
    # Holds only if q and the half year share one assumption about deaths within the year.
    for m in (0.02, 0.4):
        q = tables.q_from_log_m(np.full(3_000, np.log(m)))
        assert q[0] == pytest.approx(m / (1 + m / 2))
        q[-1] = 1.0
        assert tables.life_expectancy(q) == pytest.approx(1 / m)
    assert tables.q_from_log_m(np.log([2.0, 5.0])) == pytest.approx([1.0, 1.0])


def test_annuity_moments_match_the_single_life_functions():
    q = gompertz_q(65)
    paths = np.column_stack([q, q])
    expected, second = longevity.annuity_moments(paths, RATE)
    assert expected == pytest.approx([actuarial.annuity_due(q, RATE)] * 2)
    assert np.all(second > expected**2)
    assert longevity.insurance_value_paths(paths, RATE) == pytest.approx(
        [actuarial.insurance(q, RATE)] * 2
    )


def test_pooling_removes_random_deaths_but_not_the_trend():
    expected = np.array([12.0, 13.0, 14.0])
    second = expected**2 + 9.0
    floor = float(np.std(expected))
    assert longevity.pooled_sd(expected, second, 1) == pytest.approx(np.sqrt(9 + floor**2))
    assert longevity.pooled_sd(expected, second, 10**12) == pytest.approx(floor)


def test_a_liability_is_hedged_exactly_by_itself():
    liability = np.array([1.0, 2.0, 4.0, 8.0])
    hedge = longevity.minimum_variance_hedge(liability, -2 * liability)
    assert hedge["units"] == pytest.approx(0.5)
    assert hedge["variance_reduction"] == pytest.approx(1.0)


def test_annual_premium_policy_moments_match_the_single_life_functions():
    q = gompertz_q(45)
    paths = np.column_stack([q, q])
    mean, variance = longevity.whole_life_loss_moments(paths, RATE)
    assert mean == pytest.approx([actuarial.insurance(q, RATE)] * 2)
    assert variance == pytest.approx(
        [actuarial.insurance(q, RATE, power=2) - actuarial.insurance(q, RATE) ** 2] * 2
    )
    # At the net premium the expected loss is nil and the variance is the textbook one.
    premium = actuarial.net_premium(q, RATE)
    mean, variance = longevity.whole_life_loss_moments(paths, RATE, premium)
    assert mean == pytest.approx([0.0, 0.0], abs=1e-12)
    assert variance == pytest.approx([actuarial.loss_variance(q, RATE)] * 2)


def test_random_deaths_dilute_a_hedge_until_both_books_are_large():
    annuity = np.array([12.0, 12.4, 12.8, 13.2])
    policy = np.array([0.30, 0.26, 0.25, 0.20])
    hedge = longevity.minimum_variance_hedge(annuity, policy)
    within = np.full(4, 20.0), np.full(4, 0.03)
    reduction = {
        lives: longevity.finite_pool_reduction(
            annuity, within[0], policy, within[1], hedge["units"], lives
        )
        for lives in (10, 10_000, 10**12)
    }
    assert reduction[10] < 0 < reduction[10_000] < reduction[10**12]
    assert reduction[10**12] == pytest.approx(hedge["variance_reduction"])


def test_a_finite_pool_takes_fewer_units_and_the_hedge_never_adds_risk():
    annuity = np.array([12.0, 12.4, 12.8, 13.2])
    policy = np.array([0.30, 0.26, 0.25, 0.20])
    books = annuity, np.full(4, 20.0), policy, np.full(4, 0.03)
    covariance = np.cov(annuity, policy, ddof=0)[0, 1]
    units = []
    for lives in (1, 10, 10_000, 10**12):
        best = longevity.finite_pool_hedge(*books, lives)
        units.append(best["units"])
        # Closed form: the squared correlation of the two books' averages.
        spread = (np.var(annuity) + 20.0 / lives) * (np.var(policy) + 0.03 / lives)
        assert best["variance_reduction"] == pytest.approx(covariance**2 / spread)
        for nudge in (-0.01, 0.01):
            other = longevity.finite_pool_reduction(*books, best["units"] + nudge, lives)
            assert other < best["variance_reduction"]
    assert units == sorted(units)
    assert units[-1] == pytest.approx(longevity.minimum_variance_hedge(annuity, policy)["units"])


@pytest.mark.parametrize("uncertain, quantile", [(True, 4.032), (False, 2.576)])
def test_drift_error_is_student_t_not_normal(uncertain, quantile):
    # Seven years of data give 5 degrees of freedom: t(5) at 99.5% is 4.032, normal 2.576.
    years = np.arange(2000, 2007)
    flat = np.zeros(1)
    model = leecarter.LeeCarter(flat, years, flat, flat, np.zeros(7), 0.0, 1.0, 1.0)
    assert (model.degrees_of_freedom, model.span) == (5, 6)
    change = leecarter.simulate_index_change(
        model, 1, 200_000, np.random.default_rng(1), parameter_uncertainty=uncertain
    )[:, 0]
    standardised = change / np.sqrt(1 + (1 / model.span if uncertain else 0))
    assert np.quantile(standardised, 0.995) == pytest.approx(quantile, abs=0.15)
    assert np.quantile(standardised, 0.005) == pytest.approx(-quantile, abs=0.15)
