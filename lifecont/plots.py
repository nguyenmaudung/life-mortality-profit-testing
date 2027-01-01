"""Static figures for the README, drawn from the study results."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from lifecont.ui import with_gaps  # noqa: E402

BLUE, ORANGE, GREY = "#1f4e79", "#d95f02", "#5f6b7a"


def _save(figure, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    for axis in figure.axes:
        axis.set_axisbelow(True)
        axis.grid(axis="y", color="#e4e9ef")
        axis.spines[["top", "right"]].set_visible(False)
        axis.spines[["bottom", "left"]].set_color("#bfcad6")
        axis.title.set_color("#1c2430")
    figure.tight_layout()
    figure.savefig(path, dpi=180, metadata={"Software": None})
    plt.close(figure)


def life_expectancy(study: dict, path: Path) -> None:
    figure, axes = plt.subplots(1, 2, figsize=(11, 4), sharey=True)
    excluded = study["settings"]["excluded_years"]
    for axis, sex in zip(axes, ("male", "female"), strict=True):
        section = study["mortality"][sex]
        observed = section["e65_observed"]
        years = [int(y) for y in observed]
        axis.plot(
            *with_gaps(years, observed.values(), excluded), color="black", label="Observed"
        )
        test = section["backtest"]
        axis.plot(
            *with_gaps(test["test_years"], test["e65_lee_carter"], excluded),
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
        axis.set_title(f"{sex.title()} period life expectancy at 65")
        axis.set_xlabel("Calendar year")
    axes[0].set_ylabel("Remaining life (years)")
    axes[0].legend(frameon=False, fontsize=9, loc="upper left")
    _save(figure, path)


def improvement_pattern(study: dict, path: Path) -> None:
    ages = np.arange(study["settings"]["fit_ages"][0], study["settings"]["fit_ages"][1] + 1)
    figure, axis = plt.subplots(figsize=(8, 4))
    for sex, colour in (("male", BLUE), ("female", ORANGE)):
        axis.plot(ages, study["mortality"][sex]["bx"], color=colour, label=sex.title())
    axis.axhline(0, color=GREY, linewidth=1)
    axis.set_title("Mortality sensitivity by age")
    axis.set_xlabel("Age (years)")
    axis.set_ylabel("b(x), log mortality change per index unit")
    axis.legend(frameon=False)
    _save(figure, path)


def profit_signature(study: dict, path: Path) -> None:
    test = study["profit_test"]
    years = np.arange(1, len(test["profit_signature"]) + 1)
    figure, axis = plt.subplots(figsize=(8, 4))
    values = np.array(test["profit_signature"])
    axis.bar(years, values, color=np.where(values < 0, ORANGE, BLUE))
    axis.axhline(0, color=GREY, linewidth=1)
    axis.set_title(f"Profit per policy · {test['product']}")
    axis.set_xlabel("Policy year")
    axis.set_xticks(years)
    axis.set_ylabel("Expected profit (USD)")
    _save(figure, path)


def longevity_risk(study: dict, path: Path) -> None:
    section = study["longevity"]["by_sex"]["male"]
    figure, (left, right) = plt.subplots(1, 2, figsize=(11, 4))
    edges = np.array(section["histogram"]["edges"])
    left.bar(
        edges[:-1], section["histogram"]["counts"], width=np.diff(edges), align="edge", color=BLUE
    )
    left.axvline(section["annuity_central"], color="black", label="Central projection")
    left.axvline(section["annuity_static"], color=ORANGE, label="No improvement")
    left.set_title("Male annuity values at age 65")
    left.set_xlabel("Present value per dollar paid annually")
    left.set_ylabel("Simulated paths (count)")
    left.legend(frameon=False, fontsize=9, loc="upper left", bbox_to_anchor=(0.16, 1))
    lives = [int(n) for n in section["pooled_sd_over_mean"]]
    right.plot(
        lives, [100 * v for v in section["pooled_sd_over_mean"].values()], marker="o", color=BLUE
    )
    floor = 100 * section["systematic_floor_over_mean"]
    right.axhline(floor, color=ORANGE, linestyle="--", label="Longevity floor")
    right.set_xscale("log")
    right.set_title("Risk per annuitant against pool size")
    right.set_xlabel("Annuitants in pool (log scale)")
    right.set_ylabel("Standard deviation (% of mean)")
    right.legend(frameon=False)
    _save(figure, path)


def write_all(study: dict, folder: Path) -> None:
    life_expectancy(study, folder / "life_expectancy.png")
    improvement_pattern(study, folder / "improvement_by_age.png")
    profit_signature(study, folder / "profit_signature.png")
    longevity_risk(study, folder / "longevity_risk.png")
