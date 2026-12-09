"""Turn quiz answers into weights, factor scores and a fit score for every county.

Factor score (0-100, best county = 100):
  * "lower is better" / "higher is better" factors: percentile rank across all scored counties.
      score = (rank - 1) / (n - 1) x 100, ranking from worst to best; ties share their average rank.
  * Crime: the mean of the violent-crime and property-crime percentile scores.
  * Job change: a percentile score whose direction the visitor picks (steady = lower change is better,
    job-hopping = higher change is better).
  * Setting (rural-urban code 1-9): closeness to the visitor's chosen code, score = 100 x (1 - |code - target| / 8).
  * Distance from home: 100 inside the chosen band; counties outside it are ranked by miles outside the band,
    from 0 (farthest) to just under 100 (nearest).
Weights: each importance answer is worth points (Not important 0 ... Essential 4); a factor's weight is its points
divided by the sum of all points, so weights add to 100%. A preference factor answered "No preference" gets 0.
Fit score = sum over factors of weight x factor score (0-100).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

MPH = 65
IMPORTANCE = {"Not important": 0, "A little": 1, "Somewhat": 2, "Very": 3, "Essential": 4}


@dataclass(frozen=True)
class Factor:
    key: str
    label: str
    columns: tuple          # data columns shown for this factor
    unit: str
    direction: str          # "lower", "higher", "preference"
    question: str


FACTORS = [
    Factor("rent", "Rent", ("rent",), "$ per month", "lower",
           "How much does low rent matter to you?"),
    Factor("crime", "Low crime", ("violent_rate", "property_rate"), "crimes per 100,000 residents", "lower",
           "How much does a low crime rate matter to you?"),
    Factor("col", "Cost of living", ("col_index",), "index, U.S. average = 100", "lower",
           "How much does a low overall cost of living matter to you?"),
    Factor("unemployment", "Unemployment", ("unemployment_rate",), "% of labor force", "lower",
           "How much does a low unemployment rate matter to you?"),
    Factor("pay", "Average pay", ("avg_pay",), "$ per year", "higher",
           "How much do high average wages matter to you?"),
    Factor("labor_force", "Labor-force growth", ("labor_force_change",), "% change 2018-2023", "higher",
           "How much does a growing workforce matter to you?"),
    Factor("job_change", "Job change", ("job_change",), "% change in jobs 2024-2025", "preference",
           "How much does your career-style preference matter?"),
    Factor("setting", "Setting", ("rucc",), "USDA rural-urban code (1 = big metro, 9 = most rural)", "preference",
           "How much does the setting matter to you?"),
    Factor("distance", "Distance from home", ("distance_mi",), "miles (straight line)", "preference",
           "How much does the distance from home matter to you?"),
]
BY_KEY = {f.key: f for f in FACTORS}

CAREER_STYLES = {
    "No preference": None,
    "Climb the ladder (steady job markets)": "lower",
    "Hop around (fast-changing job markets)": "higher",
}
SETTINGS = {
    "No preference": None,
    "Big metro (1 million+ people)": 1,
    "Mid-size metro (250,000 to 1 million)": 2,
    "Small metro (under 250,000)": 3,
    "Small town": 6,
    "Rural / countryside": 9,
}
DISTANCE_BANDS = {  # hours at 65 mph -> miles
    "No preference": None,
    "Close (under 2 hours)": (0, 2 * MPH),
    "Medium (2 to 4 hours)": (2 * MPH, 4 * MPH),
    "Far (4+ hours)": (4 * MPH, np.inf),
}


def percentile_score(values: pd.Series, better: str) -> pd.Series:
    """0-100 percentile score; the best county scores 100. Ties share their average rank."""
    v = values if better == "higher" else -values
    r = v.rank(method="average")
    n = v.notna().sum()
    return (r - 1) / (n - 1) * 100


def setting_score(rucc: pd.Series, target: int) -> pd.Series:
    return 100 * (1 - (rucc.astype(float) - target).abs() / 8)


def distance_score(miles: pd.Series, band: tuple) -> pd.Series:
    """100 inside the band. Outside it, counties are ranked by miles outside the band: the farthest scores 0
    and the nearest scores just under 100, score = (rank - 1) / n_outside x 100 (ties share their average rank)."""
    lo, hi = band
    gap = pd.Series(np.where(miles < lo, lo - miles, np.where(miles > hi, miles - hi, 0.0)), index=miles.index)
    out = gap > 0
    s = pd.Series(100.0, index=miles.index)
    if out.any():
        r = (-gap[out]).rank(method="average")
        s[out] = (r - 1) / out.sum() * 100
    return s


def weights(answers: dict) -> pd.Series:
    """answers: {factor key: importance label}; preference factors already set to 'Not important' when the
    visitor has no preference. Returns weights that sum to 1 (all zero if every answer is 'Not important')."""
    pts = pd.Series({k: IMPORTANCE[answers[k]] for k in BY_KEY}, dtype=float)
    return pts / pts.sum() if pts.sum() > 0 else pts * 0


def factor_scores(d: pd.DataFrame, career: str | None, setting: int | None, band: tuple | None) -> pd.DataFrame:
    s = pd.DataFrame(index=d.index)
    s["rent"] = percentile_score(d.rent, "lower")
    s["crime"] = (percentile_score(d.violent_rate, "lower") + percentile_score(d.property_rate, "lower")) / 2
    s["col"] = percentile_score(d.col_index, "lower")
    s["unemployment"] = percentile_score(d.unemployment_rate, "lower")
    s["pay"] = percentile_score(d.avg_pay, "higher")
    s["labor_force"] = percentile_score(d.labor_force_change, "higher")
    s["job_change"] = percentile_score(d.job_change, career) if career else np.nan
    s["setting"] = setting_score(d.rucc, setting) if setting else np.nan
    s["distance"] = distance_score(d.distance_mi, band) if band and "distance_mi" in d else np.nan
    return s


def fit_score(scores: pd.DataFrame, w: pd.Series) -> pd.Series:
    active = w[w > 0].index
    return (scores[active] * w[active]).sum(axis=1)
