"""The projected mortality basis: latest observed table plus Lee-Carter improvement."""

from dataclasses import dataclass

import numpy as np

from lifecont.leecarter import LeeCarter, central_log_m
from lifecont.tables import cohort_q, kannisto_extend, q_from_log_m, taper_sensitivity

HORIZON = 101


@dataclass(frozen=True)
class Basis:
    """ages are the fitted ages (20-99); jump_off_log_m is the latest observed ln m."""

    ages: np.ndarray
    bx: np.ndarray
    jump_off_log_m: np.ndarray
    drift: float
    jump_off_year: int

    @classmethod
    def from_model(
        cls, model: LeeCarter, jump_off_log_m: np.ndarray, year: int, floor_bx: bool = True
    ) -> "Basis":
        """floor_bx removes projected deterioration at ages whose fitted b(x) is negative.

        US mortality at many young adult ages rose over the 2010s (drug overdoses), and the
        fitted b(x) is also slightly negative at the oldest ages. The unfloored model would
        extend both for a century.
        """
        bx = np.clip(model.bx, 0.0, None) if floor_bx else model.bx
        return cls(model.ages, bx, jump_off_log_m, model.drift, year)

    def log_m(self, horizon: int = HORIZON, improvement: bool = True) -> np.ndarray:
        """ln m by age (20..OMEGA) and projection year (1..horizon).

        The jump-off table is closed to OMEGA once with a Kannisto curve and b(x) tapers to
        zero there. With b(x) >= 0 and a falling k(t), no rate ever rises with time.
        improvement=False repeats the jump-off table, the "static" basis.
        """
        drift = self.drift if improvement else 0.0
        return central_log_m(
            taper_sensitivity(self.bx, self.ages),
            drift,
            kannisto_extend(self.jump_off_log_m, self.ages),
            horizon,
        )

    def surface(self, improvement: bool = True) -> np.ndarray:
        """q by age (20..OMEGA) and projection year (1..HORIZON)."""
        return q_from_log_m(self.log_m(improvement=improvement))

    def q_from_age(self, age: int, improvement: bool = True) -> np.ndarray:
        """q for a life aged `age` at the start of the year after the jump-off year."""
        return cohort_q(self.surface(improvement), int(self.ages[0]), age)
