"""The projected mortality basis: latest observed table plus Lee-Carter improvement."""

from dataclasses import dataclass

import numpy as np

from lifecont.leecarter import LeeCarter, central_log_m
from lifecont.tables import OMEGA, cohort_q, kannisto_extend, q_from_log_m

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

        US mortality at ages 23-36 rose over the 2010s (drug overdoses), and the unfloored
        model would extend that rise for a century.
        """
        bx = np.clip(model.bx, 0.0, None) if floor_bx else model.bx
        return cls(model.ages, bx, jump_off_log_m, model.drift, year)

    def surface(self, improvement: bool = True) -> np.ndarray:
        """q by age (20..OMEGA) and projection year (1..HORIZON).

        improvement=False repeats the jump-off table, the "static" basis.
        """
        drift = self.drift if improvement else 0.0
        log_m = central_log_m(self.bx, drift, self.jump_off_log_m, HORIZON)
        return q_from_log_m(kannisto_extend(log_m, self.ages, OMEGA))

    def q_from_age(self, age: int, improvement: bool = True) -> np.ndarray:
        """q for a life aged `age` at the start of the year after the jump-off year."""
        return cohort_q(self.surface(improvement), int(self.ages[0]), age)
