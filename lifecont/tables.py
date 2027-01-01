"""Old-age extension, cohort death probabilities and survival."""

import numpy as np

OMEGA = 120  # q(OMEGA) = 1
FIT_FROM_AGE = 80


def kannisto_extend(log_m: np.ndarray, ages: np.ndarray, omega: int = OMEGA) -> np.ndarray:
    """Extend ln m beyond the last age with a logistic (Kannisto) curve fitted from age 80.

    log_m has ages on axis 0; any further axes (years, paths) are fitted independently.
    """
    use = ages >= FIT_FROM_AGE
    x = ages[use].astype(float)
    m = np.exp(log_m[use])
    if np.any(m >= 1):
        raise ValueError("Kannisto needs death rates below 1 at the fitted ages")
    logit = np.log(m / (1 - m))
    centred = x - x.mean()
    slope = np.tensordot(centred, logit, axes=1) / (centred @ centred)
    intercept = logit.mean(axis=0) - slope * x.mean()
    new_ages = np.arange(ages[-1] + 1, omega + 1)
    shape = (len(new_ages),) + (1,) * (log_m.ndim - 1)
    z = intercept + new_ages.reshape(shape) * slope
    return np.concatenate([log_m, -np.logaddexp(0.0, -z)], axis=0)


def taper_sensitivity(bx: np.ndarray, ages: np.ndarray, omega: int = OMEGA) -> np.ndarray:
    """Continue b(x) past the last fitted age, falling linearly to zero at omega.

    Rates beyond the last age then follow the base table and this b(x) rather than a curve
    refitted every year, which could tilt upwards while younger ages improved.
    """
    beyond = np.arange(ages[-1] + 1, omega + 1)
    return np.concatenate([bx, bx[-1] * (omega - beyond) / (omega - ages[-1])])


def q_from_log_m(log_m: np.ndarray) -> np.ndarray:
    """Death probability from ln m, with deaths spread evenly over each year of age.

    q = m / (1 + m / 2) is the relation the source tables satisfy (data.check_table tests
    it), and the extra half year in life_expectancy rests on the same assumption. The cap
    only matters if m reaches 2.
    """
    m = np.exp(log_m)
    return np.minimum(m / (1 + 0.5 * m), 1.0)


def cohort_q(q_by_year: np.ndarray, first_age: int, age: int) -> np.ndarray:
    """Read one life's q along the diagonal of a projected surface.

    q_by_year has ages first_age..OMEGA on axis 0 and projection years 1.. on axis 1. A life
    aged `age` at the start of year 1 is aged age + k in year k + 1. The last value is 1.
    """
    length = OMEGA - age + 1
    rows = np.arange(age - first_age, age - first_age + length)
    if age < first_age or q_by_year.shape[1] < length:
        raise ValueError("the surface does not cover this life's whole future")
    q = q_by_year[rows, np.arange(length)].copy()
    q[-1] = 1.0
    return q


def survival(q: np.ndarray) -> np.ndarray:
    """kpx for k = 0..len(q)-1, the probability of surviving k full years."""
    return np.concatenate([np.ones((1,) + q.shape[1:]), np.cumprod(1 - q[:-1], axis=0)])


def life_expectancy(q: np.ndarray) -> float:
    """Complete expectation of life: curtate plus half a year for the year of death."""
    return float(np.cumprod(1 - q).sum() + 0.5)
