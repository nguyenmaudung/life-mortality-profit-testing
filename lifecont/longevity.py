"""Longevity risk of a life annuity under stochastic mortality, and a natural hedge."""

import numpy as np

from lifecont.leecarter import LeeCarter, simulate_index_change
from lifecont.tables import OMEGA, kannisto_extend, q_from_log_m, survival


def cohort_q_paths(
    model: LeeCarter,
    jump_off_log_m: np.ndarray,
    index_change: np.ndarray,
    age: int,
) -> np.ndarray:
    """q along one cohort's diagonal for every simulated index path, shape (ages, paths)."""
    length = OMEGA - age + 1
    n_paths = index_change.shape[0]
    first = int(model.ages[0])
    q = np.ones((length, n_paths))
    for k in range(length - 1):
        log_m = jump_off_log_m[:, None] + np.outer(model.bx, index_change[:, k])
        attained = age + k
        if attained > model.ages[-1]:
            log_m = kannisto_extend(log_m, model.ages)
        q[k] = q_from_log_m(log_m[attained - first])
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


def insurance_value_paths(q_paths: np.ndarray, i: float) -> np.ndarray:
    v = 1 / (1 + i)
    discount = v ** np.arange(1, len(q_paths) + 1)[:, None]
    return (discount * survival(q_paths) * q_paths).sum(axis=0)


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


def simulate(model: LeeCarter, n_paths: int, seed: int) -> np.ndarray:
    """Index changes long enough for the youngest fitted age to reach OMEGA."""
    horizon = OMEGA - int(model.ages[0]) + 1
    return simulate_index_change(model, horizon, n_paths, np.random.default_rng(seed))
