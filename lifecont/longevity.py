"""Longevity risk of a life annuity under stochastic mortality, and a natural hedge."""

import numpy as np

from lifecont.leecarter import LeeCarter, simulate_index_change
from lifecont.tables import (
    OMEGA,
    kannisto_extend,
    q_from_log_m,
    survival,
    taper_sensitivity,
)


def cohort_q_paths(
    model: LeeCarter,
    jump_off_log_m: np.ndarray,
    index_change: np.ndarray,
    age: int,
) -> np.ndarray:
    """q along one cohort's diagonal for every simulated index path, shape (ages, paths).

    Ages past the fitted range use the same base table and b(x) taper as Basis.log_m.
    """
    length = OMEGA - age + 1
    rows = np.arange(length - 1) + age - int(model.ages[0])
    base = kannisto_extend(jump_off_log_m, model.ages)[rows]
    bx = taper_sensitivity(model.bx, model.ages)[rows]
    q = np.ones((length, index_change.shape[0]))
    q[:-1] = q_from_log_m(base[:, None] + bx[:, None] * index_change[:, : length - 1].T)
    return q


def annuity_moments(q_paths: np.ndarray, i: float) -> tuple[np.ndarray, np.ndarray]:
    """Per path, E[Z] and E[Z^2] of a whole life annuity-due of 1 a year.

    Z is the annuity-certain for K + 1 payments, K being the curtate future lifetime.
    """
    v = 1 / (1 + i)
    alive = survival(q_paths)
    deaths = alive * q_paths
    certain = np.cumsum(v ** np.arange(len(q_paths)))[:, None]
    return (certain * deaths).sum(axis=0), (certain**2 * deaths).sum(axis=0)


def insurance_value_paths(q_paths: np.ndarray, i: float, power: int = 1) -> np.ndarray:
    """Per path, the value of 1 paid at the end of the year of death; power=2 is E[v^2(K+1)]."""
    v = (1 / (1 + i)) ** power
    discount = v ** np.arange(1, len(q_paths) + 1)[:, None]
    return (discount * survival(q_paths) * q_paths).sum(axis=0)


def whole_life_loss_moments(
    q_paths: np.ndarray, i: float, premium: float = 0.0
) -> tuple[np.ndarray, np.ndarray]:
    """Per path, E[L] and Var[L] for whole life of 1 with a level annual premium.

    L = v^(K+1) - P a(K+1) = (1 + P/d) v^(K+1) - P/d with d = i / (1 + i), so a premium
    payer who lives longer both delays the claim and pays more premiums. premium=0 is the
    paid-up (single premium) policy.
    """
    ratio = premium / (i / (1 + i))
    first = insurance_value_paths(q_paths, i)
    second = insurance_value_paths(q_paths, i, power=2)
    return (1 + ratio) * first - ratio, (1 + ratio) ** 2 * (second - first**2)


def pooled_sd(expected: np.ndarray, second: np.ndarray, lives: int) -> float:
    """Standard deviation of the average liability per annuitant in a pool of `lives`.

    Var = E[Var(Z | path)] / lives + Var(E[Z | path]). The first term diversifies away;
    the second is the systematic longevity floor shared by every life in the pool.
    """
    within = float(np.mean(second - expected**2))
    between = float(np.var(expected))
    return float(np.sqrt(within / lives + between))


def minimum_variance_hedge(liability: np.ndarray, hedge: np.ndarray) -> dict:
    """Units of the hedge liability that minimise the variance of liability + units * hedge."""
    covariance = np.cov(liability, hedge)
    units = float(-covariance[0, 1] / covariance[1, 1])
    combined = liability + units * hedge
    return {
        "units": units,
        "correlation": float(np.corrcoef(liability, hedge)[0, 1]),
        "variance_reduction": float(1 - np.var(combined) / np.var(liability)),
    }


def finite_pool_reduction(
    annuity_mean: np.ndarray,
    annuity_variance: np.ndarray,
    policy_mean: np.ndarray,
    policy_variance: np.ndarray,
    units: float,
    lives: int,
) -> float:
    """Variance reduction per annuitant with `lives` annuitants and `lives` policyholders.

    Each argument is per path. Random deaths on both books are added to the shared trend, so
    the result can be negative: the hedge then adds more risk than it removes.
    """
    unhedged = np.var(annuity_mean) + np.mean(annuity_variance) / lives
    hedged = np.var(annuity_mean + units * policy_mean) + (
        np.mean(annuity_variance) + units**2 * np.mean(policy_variance)
    ) / lives
    return float(1 - hedged / unhedged)


def finite_pool_hedge(
    annuity_mean: np.ndarray,
    annuity_variance: np.ndarray,
    policy_mean: np.ndarray,
    policy_variance: np.ndarray,
    lives: int,
) -> dict:
    """The minimum-variance units for two books of `lives` lives each, and what they remove.

    h = -Cov(E[Z|path], E[L|path]) / (Var(E[L|path]) + E[Var(L|path)] / lives). Random deaths
    among the policyholders make each unit noisier in a small book, so h is smaller there. It
    tends to the units of minimum_variance_hedge as the books grow, and the reduction is never
    negative.
    """
    covariance = np.cov(annuity_mean, policy_mean, ddof=0)[0, 1]
    units = float(-covariance / (np.var(policy_mean) + np.mean(policy_variance) / lives))
    reduction = finite_pool_reduction(
        annuity_mean, annuity_variance, policy_mean, policy_variance, units, lives
    )
    return {"units": units, "variance_reduction": reduction}


def simulate(model: LeeCarter, n_paths: int, seed: int) -> np.ndarray:
    """Index changes long enough for the youngest fitted age to reach OMEGA."""
    horizon = OMEGA - int(model.ages[0]) + 1
    return simulate_index_change(model, horizon, n_paths, np.random.default_rng(seed))
