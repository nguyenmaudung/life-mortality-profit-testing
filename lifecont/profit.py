"""Annual profit test of a level premium term assurance with deaths and lapses."""

from dataclasses import dataclass

import numpy as np

from lifecont import actuarial


@dataclass(frozen=True)
class Assumptions:
    sum_assured: float = 500_000.0
    term: int = 20
    valuation_interest: float = 0.035
    earned_rate: float = 0.045
    hurdle_rate: float = 0.10
    lapse_first_year: float = 0.10
    lapse_later_years: float = 0.06
    initial_expense: float = 250.0
    initial_expense_of_premium: float = 0.60
    renewal_expense: float = 40.0
    renewal_expense_of_premium: float = 0.05
    expense_inflation: float = 0.02
    target_margin: float = 0.05


def lapse_rates(a: Assumptions) -> np.ndarray:
    w = np.full(a.term, a.lapse_later_years)
    w[0] = a.lapse_first_year
    w[-1] = 0.0  # cover ends with the term, so nothing is left to lapse
    return w


def expenses(a: Assumptions, premium: float) -> np.ndarray:
    """Expenses at the start of each policy year.

    The acquisition cost is paid with the first premium, at the start of year 1: there is no
    separate time-0 row, so a first premium short of it is financed at the earned rate.
    """
    e = a.renewal_expense * (1 + a.expense_inflation) ** np.arange(a.term)
    e = e + a.renewal_expense_of_premium * premium
    e[0] = a.initial_expense + a.initial_expense_of_premium * premium
    return e


def irr(cash_flows: np.ndarray) -> float | None:
    """Internal rate of return of an investment: outflows first, then inflows, else None.

    End-of-year flows that start positive are borrowing, whose rate is a cost rather than a
    return, and more than one sign change can give several rates.
    """
    signs = np.sign(cash_flows[cash_flows != 0])
    if signs.size == 0 or signs[0] > 0 or np.count_nonzero(np.diff(signs)) != 1:
        return None
    years = np.arange(1, len(cash_flows) + 1)

    def value(rate: float) -> float:
        return float(np.sum(cash_flows / (1 + rate) ** years))

    low, high = -0.99, 10.0
    if value(low) * value(high) > 0:
        return None
    for _ in range(200):
        middle = 0.5 * (low + high)
        if value(low) * value(middle) <= 0:
            high = middle
        else:
            low = middle
    return 0.5 * (low + high)


def profit_test(
    q: np.ndarray, premium: float, a: Assumptions, reserve_q: np.ndarray | None = None
) -> dict:
    """Profit vector, signature and summary measures for one policy.

    q is the expected mortality from issue; reserve_q (default: q) is the valuation basis.
    Year t: (V(t-1) + G - e(t))(1 + earned) - q S - (1 - q)(1 - w) V(t). There is no cash
    value on lapse, so a lapsing policy releases its reserve.
    """
    n = a.term
    valuation_q = q if reserve_q is None else reserve_q
    reserve = a.sum_assured * actuarial.reserves(valuation_q, a.valuation_interest, n)
    w = lapse_rates(a)
    e = expenses(a, premium)
    death = q[:n]
    stay = (1 - death) * (1 - w)
    vector = (
        (reserve[:n] + premium - e) * (1 + a.earned_rate)
        - death * a.sum_assured
        - stay * reserve[1:]
    )
    in_force = np.concatenate([[1.0], np.cumprod(stay)[:-1]])
    signature = in_force * vector
    discount = (1 + a.hurdle_rate) ** -np.arange(1, n + 1)
    npv = float(signature @ discount)
    premium_value = float(premium * (in_force @ (discount * (1 + a.hurdle_rate))))
    cumulative = np.cumsum(signature * discount)
    paid_back = np.flatnonzero(cumulative >= 0)
    return {
        "reserve": reserve,
        "in_force": in_force,
        "profit_vector": vector,
        "profit_signature": signature,
        "npv": npv,
        "pv_premiums": premium_value,
        "margin": npv / premium_value,
        "irr": irr(signature),
        "payback_year": int(paid_back[0]) + 1 if paid_back.size and npv >= 0 else None,
    }


def premium_for_margin(
    q: np.ndarray, a: Assumptions, margin: float, reserve_q: np.ndarray | None = None
) -> float:
    """Gross premium whose profit margin is `margin`.

    NPV and the value of premiums are both linear in the premium, so two tests solve it.
    """
    low = profit_test(q, 1_000.0, a, reserve_q)
    high = profit_test(q, 2_000.0, a, reserve_q)
    slope = (high["npv"] - low["npv"]) / 1_000.0
    intercept = low["npv"] - slope * 1_000.0
    premium_value_per_unit = low["pv_premiums"] / 1_000.0
    denominator = slope - margin * premium_value_per_unit
    if denominator <= 0:
        raise ValueError("no premium reaches this margin")
    return float(-intercept / denominator)
