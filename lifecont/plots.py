"""Static figures for the README, drawn from the study results."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

BLUE, ORANGE, GREY = "#1f77b4", "#ff7f0e", "#7f7f7f"


def _save(figure, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    figure.tight_layout()
    figure.savefig(path, dpi=130, metadata={"Software": None})
    plt.close(figure)


def life_expectancy(study: dict, path: Path) -> None:
    figure, axes = plt.subplots(1, 2, figsize=(11, 4), sharey=True)
    for axis, sex in zip(axes, ("male", "female"), strict=True):
        section = study["mortality"][sex]
        years = [int(y) for y in section["e65_observed"]]
        axis.plot(years, list(section["e65_observed"].values()), color="black", label="Observed")
        test = section["backtest"]
        test_years = np.arange(test["test_years"][0], test["test_years"][1] + 1)
        axis.plot(
            test_years,
            test["e65_lee_carter"],
            color=ORANGE,
            label=f"Lee-Carter fitted to {test['fit_years'][1]}",
        )
        pandemic = section["pandemic"]
        axis.plot(
            [int(y) for y in pandemic],
            [v["forecast"] for v in pandemic.values()],
            color=BLUE,
            linestyle="--",
            label=f"Lee-Carter fitted to {study['settings']['fit_years'][1]}",
        )
        axis.set_title(f"{sex.title()}: period life expectancy at 65")
        axis.grid(alpha=0.3)
    axes[0].set_ylabel("years")
    axes[0].legend(frameon=False)
    _save(figure, path)


def improvement_pattern(study: dict, path: Path) -> None:
    ages = np.arange(study["settings"]["fit_ages"][0], study["settings"]["fit_ages"][1] + 1)
    figure, axis = plt.subplots(figsize=(8, 4))
    for sex, colour in (("male", BLUE), ("female", ORANGE)):
        axis.plot(ages, study["mortality"][sex]["bx"], color=colour, label=sex.title())
    axis.axhline(0, color=GREY, linewidth=1)
    axis.set_title("b(x): how strongly each age moves with the mortality index")
    axis.set_xlabel("age")
    axis.legend(frameon=False)
    axis.grid(alpha=0.3)
    _save(figure, path)


def profit_signature(study: dict, path: Path) -> None:
    test = study["profit_test"]
    years = np.arange(1, len(test["profit_signature"]) + 1)
    figure, axis = plt.subplots(figsize=(8, 4))
    values = np.array(test["profit_signature"])
    axis.bar(years, values, color=np.where(values < 0, ORANGE, BLUE))
    axis.axhline(0, color=GREY, linewidth=1)
    axis.set_title(f"Profit signature per policy: {test['product']}")
    axis.set_xlabel("policy year")
    axis.set_ylabel("USD")
    axis.grid(alpha=0.3, axis="y")
    _save(figure, path)


def longevity_risk(study: dict, path: Path) -> None:
    section = study["longevity"]["by_sex"]["male"]
    figure, (left, right) = plt.subplots(1, 2, figsize=(11, 4))
    edges = np.array(section["histogram"]["edges"])
    left.bar(edges[:-1], section["histogram"]["counts"], width=np.diff(edges), align="edge")
    left.axvline(section["annuity_central"], color="black", label="Central projection")
    left.axvline(section["annuity_static"], color=ORANGE, label="No improvement")
    left.set_title("Male annuity at 65: value across simulated trends")
    left.set_xlabel("present value of 1 a year")
    left.legend(frameon=False)
    lives = [int(n) for n in section["pooled_sd_over_mean"]]
    right.plot(lives, [100 * v for v in section["pooled_sd_over_mean"].values()], marker="o")
    floor = 100 * section["systematic_floor_over_mean"]
    right.axhline(floor, color=ORANGE, linestyle="--", label="Longevity floor")
    right.set_xscale("log")
    right.set_title("Risk per annuitant against pool size")
    right.set_xlabel("annuitants in the pool")
    right.set_ylabel("standard deviation, % of mean")
    right.legend(frameon=False)
    right.grid(alpha=0.3)
    _save(figure, path)


def write_all(study: dict, folder: Path) -> None:
    life_expectancy(study, folder / "life_expectancy.png")
    improvement_pattern(study, folder / "improvement_by_age.png")
    profit_signature(study, folder / "profit_signature.png")
    longevity_risk(study, folder / "longevity_risk.png")
