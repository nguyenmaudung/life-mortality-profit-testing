"""Lee-Carter (1992): ln m(x,t) = a(x) + b(x) k(t), with a random walk with drift for k."""

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class LeeCarter:
    ages: np.ndarray
    years: np.ndarray
    ax: np.ndarray
    bx: np.ndarray
    kt: np.ndarray
    drift: float
    sigma: float
    explained: float

    def fitted_log_m(self) -> np.ndarray:
        return self.ax[:, None] + np.outer(self.bx, self.kt)


def fit(m: np.ndarray, ages: np.ndarray, years: np.ndarray) -> LeeCarter:
    """Least-squares fit by singular value decomposition, with sum b = 1 and sum k = 0.

    Without death counts and exposures there is no second-stage refit of k(t), so the fit
    matches log rates rather than the number of deaths.
    """
    if m.shape != (len(ages), len(years)) or len(years) < 3:
        raise ValueError("m must have shape (ages, years) with at least three years")
    if np.any(m <= 0):
        raise ValueError("death rates must be positive")
    log_m = np.log(m)
    ax = log_m.mean(axis=1)
    u, s, vt = np.linalg.svd(log_m - ax[:, None], full_matrices=False)
    bx, kt = u[:, 0], s[0] * vt[0]
    scale = bx.sum()
    bx, kt = bx / scale, kt * scale
    drift = float((kt[-1] - kt[0]) / (len(kt) - 1))
    innovations = np.diff(kt) - drift
    sigma = float(np.sqrt(innovations @ innovations / (len(innovations) - 1)))
    explained = float(s[0] ** 2 / np.sum(s**2))
    return LeeCarter(ages, years, ax, bx, kt, drift, sigma, explained)


def central_log_m(
    bx: np.ndarray, drift: float, jump_off_log_m: np.ndarray, horizon: int
) -> np.ndarray:
    """Projected ln m for steps 1..horizon after the jump-off year, shape (ages, horizon).

    The jump-off is the latest observed table, so the projection does not start from a
    fitted value that the most recent data have already left behind.
    """
    steps = np.arange(1, horizon + 1)
    return jump_off_log_m[:, None] + np.outer(bx, drift * steps)


def simulate_index_change(
    model: LeeCarter,
    horizon: int,
    n_paths: int,
    rng: np.random.Generator,
    drift_uncertainty: bool = True,
) -> np.ndarray:
    """Paths of k(T+h) - k(T), shape (n_paths, horizon).

    With drift_uncertainty each path draws its own drift from the sampling distribution of
    the estimate, N(drift, sigma^2 / (number of years - 1)).
    """
    drift = np.full(n_paths, model.drift)
    if drift_uncertainty:
        drift = drift + rng.standard_normal(n_paths) * model.sigma / np.sqrt(len(model.years) - 1)
    noise = rng.standard_normal((n_paths, horizon)) * model.sigma
    return np.outer(drift, np.arange(1, horizon + 1)) + np.cumsum(noise, axis=1)
