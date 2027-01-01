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

    @property
    def span(self) -> int:
        """Calendar years from the first observation to the last."""
        return int(self.years[-1] - self.years[0])

    @property
    def degrees_of_freedom(self) -> int:
        """Increments of k(t) observed, less one for the fitted drift."""
        return len(self.years) - 2

    @property
    def innovations(self) -> np.ndarray:
        """Steps of k(t) less the drift, which the random walk takes to be independent."""
        return standardised_innovations(self.kt, self.years, self.drift)


def standardised_innovations(kt: np.ndarray, years: np.ndarray, drift: float) -> np.ndarray:
    """A step over a gap of h years is divided by sqrt(h), so each has variance sigma^2."""
    gaps = np.diff(years)
    return (np.diff(kt) - drift * gaps) / np.sqrt(gaps)


def lag1_autocorrelation(values: np.ndarray) -> float:
    """Sample correlation of each value with the one before it."""
    centred = values - values.mean()
    return float(centred[1:] @ centred[:-1] / (centred @ centred))


def fit(m: np.ndarray, ages: np.ndarray, years: np.ndarray) -> LeeCarter:
    """Least-squares fit by singular value decomposition, with sum b = 1 and sum k = 0.

    Years may have gaps: an increment over n years has mean n * drift and variance
    n * sigma^2. Without death counts and exposures there is no second-stage refit of k(t),
    so the fit matches log rates rather than the number of deaths.
    """
    if m.shape != (len(ages), len(years)) or len(years) < 3:
        raise ValueError("m must have shape (ages, years) with at least three years")
    gaps = np.diff(years)
    if np.any(gaps <= 0):
        raise ValueError("years must increase")
    if np.any(m <= 0):
        raise ValueError("death rates must be positive")
    log_m = np.log(m)
    ax = log_m.mean(axis=1)
    u, s, vt = np.linalg.svd(log_m - ax[:, None], full_matrices=False)
    bx, kt = u[:, 0], s[0] * vt[0]
    scale = bx.sum()
    bx, kt = bx / scale, kt * scale
    drift = float((kt[-1] - kt[0]) / (years[-1] - years[0]))
    errors = standardised_innovations(kt, years, drift)
    sigma = float(np.sqrt(errors @ errors / (len(errors) - 1)))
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
    parameter_uncertainty: bool = True,
) -> np.ndarray:
    """Paths of k(T+h) - k(T), shape (n_paths, horizon).

    With parameter_uncertainty each path first draws its own volatility and drift from their
    posterior under the usual non-informative prior: sigma^2 = df * s^2 / chi^2(df), then the
    drift from N(estimate, sigma^2 / span). The drift error is therefore Student-t with df
    degrees of freedom, wider than a normal plug-in. b(x), a(x), the base table and the form
    of the model are not sampled.
    """
    sigma = np.full(n_paths, model.sigma)
    drift = np.full(n_paths, model.drift)
    if parameter_uncertainty:
        df = model.degrees_of_freedom
        sigma = model.sigma * np.sqrt(df / rng.chisquare(df, n_paths))
        drift = drift + rng.standard_normal(n_paths) * sigma / np.sqrt(model.span)
    noise = rng.standard_normal((n_paths, horizon)) * sigma[:, None]
    return np.outer(drift, np.arange(1, horizon + 1)) + np.cumsum(noise, axis=1)
