"""Life-contingent present values and net premium reserves at a level interest rate.

Every function takes q[0..n-1]: the death probabilities of one life from its current age,
ending with q = 1. Premiums are paid annually in advance and death benefits of 1 are paid
at the end of the year of death.
"""

import numpy as np

from lifecont.tables import survival


def _terms(q: np.ndarray, term: int | None) -> int:
    n = len(q) if term is None else term
    if not 0 <= n <= len(q):
        raise ValueError("term is outside the table")
    return n


def annuity_due(q: np.ndarray, i: float, term: int | None = None) -> float:
    n = _terms(q, term)
    v = 1 / (1 + i)
    return float(np.sum(v ** np.arange(n) * survival(q)[:n]))


def insurance(q: np.ndarray, i: float, term: int | None = None, power: int = 1) -> float:
    """A(x), or the n-year term value. power=2 gives the second moment (discounting at v^2)."""
    n = _terms(q, term)
    v = (1 / (1 + i)) ** power
    return float(np.sum(v ** np.arange(1, n + 1) * survival(q)[:n] * q[:n]))


def net_premium(q: np.ndarray, i: float, term: int | None = None) -> float:
    return insurance(q, i, term) / annuity_due(q, i, term)


def reserves(q: np.ndarray, i: float, term: int | None = None) -> np.ndarray:
    """Prospective net premium reserves tV per unit sum assured, while a life can be in force.

    A term policy gives t = 0..n: survivors at n hold cover that has ended, so nV = 0. Whole
    life (term=None) gives t = 0..n-1: q ends with 1, so nobody reaches n and nV does not
    exist. Its last value, v - P, is the reserve at the start of the final year.
    """
    n = _terms(q, term)
    premium = net_premium(q, i, term)
    values = np.zeros(n if term is None else n + 1)
    for t in range(n):
        remaining = None if term is None else n - t
        values[t] = insurance(q[t:], i, remaining) - premium * annuity_due(q[t:], i, remaining)
    return values


def reserves_by_recursion(q: np.ndarray, i: float, term: int | None = None) -> np.ndarray:
    """Fackler, (tV + P)(1 + i) = q + p (t+1)V, solved backwards from nV = 0.

    Running it forwards divides by p each year, which blows rounding errors up at old ages.
    0V coming out as zero is then an independent check of the premium. The durations are
    those of `reserves`.
    """
    n = _terms(q, term)
    premium = net_premium(q, i, term)
    values = np.zeros(n + 1)
    for t in range(n - 1, -1, -1):
        values[t] = (q[t] + (1 - q[t]) * values[t + 1]) / (1 + i) - premium
    # Whole life has p = 0 in its last year, so the starting value at n carries no weight.
    return values[:n] if term is None else values


def loss_variance(q: np.ndarray, i: float) -> float:
    """Variance of the loss at issue for a whole life policy at the net premium."""
    a = insurance(q, i)
    second = insurance(q, i, power=2)
    premium = net_premium(q, i)
    return float((1 + premium / (i / (1 + i))) ** 2 * (second - a**2))
