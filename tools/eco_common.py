#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Eco-FedScore | shared constants, trip-aggregation and utilities.

All thresholds are frozen in FROZEN_CRITERIA.md. This module is the single
source of truth used by eco_build_metrics / eco_score_model / eco_validate /
eco_explain so criteria cannot drift between stages.

Roles (FROZEN_CRITERIA.md §0):
  - SCORE features = driver-controllable behaviour domain (5 dims) -> y
  - VALIDATION truth = Fuel Rate / Energy_Consumption (NOT in score)
  - CONTEXT covariates = |Gradient| / congestion / load (NOT in score)
"""
from pathlib import Path
import numpy as np

# ---- frozen from FROZEN_CRITERIA.md ----
SEEDS = [20261215, 20261216, 20261217, 20261218, 20261219]
TAUS = [0.1, 0.5]
T_ROUNDS = 10
MIN_TRIPS_PER_DRIVER = 30
R2_MIN = 0.99
MSE_MAX = 1e-3
NEG_RHO_MIN = 0.55          # -spearman(y, energy) >= 0.55
P_VALID_MIN = 0.01           # validation significance
ALPHA = 0.05
COHEN_D_MIN = 0.5
Q_WHATIF = 0.50              # improve short-board feature to pooled median
CONGESTION_SPEED_KMH = 15.0
IDLE_SPEED_KMH = 5.0
IDLE_RPM = 1000.0
HARSH_ACCEL_MPS2 = 2.0
HARSH_BRAKE_MPS2 = -2.5
OVERSPEED_FACTOR = 1.05
PILOT_FILE = "eVED_181107_week.csv"

# eVED real columns (verified against 35-col header)
COLS = {
    "vid": "VehId", "trip": "Trip", "ts": "Timestamp(ms)",
    "speed": "Vehicle Speed[km/h]", "rpm": "Engine RPM[RPM]",
    "load": "Absolute Load[%]", "fuel": "Fuel Rate[L/hr]",
    "energy": "Energy_Consumption", "grade": "Gradient",
    "limit": "Speed Limit[km/h]",
}
USECOLS = list(COLS.values())
SCORE_FEATURES = ["harsh_accel", "harsh_brake", "overspeed", "idle", "speed_cv"]
TRUTH_FEATURES = ["energy_per_km", "energy_mean", "fuel_per_km"]
CONTEXT_FEATURES = ["grade_abs_mean", "congestion_frac", "load_mean"]


def here():
    return Path(__file__).resolve().parent


def data_dir():
    return here().parent / "data" / "eved"


def cache_dir():
    d = here().parent / "data" / "metrics"
    d.mkdir(parents=True, exist_ok=True)
    return d


def result_dir():
    d = here().parent / "results"
    d.mkdir(parents=True, exist_ok=True)
    return d


def list_files(mode):
    dd = data_dir()
    if mode == "pilot":
        return [dd / PILOT_FILE]
    if mode == "full":
        files = sorted(dd.glob("eVED_*_week.csv"))
        if len(files) != 54:
            raise SystemExit("ERROR: expected 54 eVED week files, found %d" % len(files))
        return files
    raise SystemExit("usage: <pilot|full>")


def cdf_rank_transform(x):
    """Empirical-CDF mapping to [0,1] used as f_j in CRITIC-DM scoring.

    Lower raw behaviour value is better for all 5 features -> f = 1 - F(x)
    so that higher f means more ecological. Ties averaged. Deterministic.
    """
    x = np.asarray(x, dtype=float)
    n = len(x)
    order = np.argsort(x, kind="mergesort")
    ranks = np.empty(n, dtype=float)
    sorted_x = x[order]
    i = 0
    while i < n:
        j = i
        while j + 1 < n and sorted_x[j + 1] == sorted_x[i]:
            j += 1
        avg_rank = (i + j) / 2.0 + 1.0
        ranks[order[i:j + 1]] = avg_rank
        i = j + 1
    F = ranks / n
    return 1.0 - F  # higher f = better (rarer high-risk value pushed down)


def crisp_w(x_matrix):
    """CRITIC objective weights: contrast (std) x conflict (1 - |corr|)."""
    X = np.asarray(x_matrix, dtype=float)
    sd = X.std(axis=0)
    corr = np.corrcoef(X, rowvar=False)
    if corr.ndim == 0:
        corr = np.array([[1.0]])
    conflict = np.sum(1.0 - np.abs(np.nan_to_num(corr)), axis=1)
    info = sd * conflict
    total = info.sum()
    if total <= 0 or not np.isfinite(total):
        return np.ones(X.shape[1]) / X.shape[1]
    return info / total


def spearman(a, b):
    """Spearman rho via rank-then-pearson (no scipy dependency)."""
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    ra = _rankdata(a)
    rb = _rankdata(b)
    if ra.std() == 0 or rb.std() == 0:
        return 0.0
    return float(np.corrcoef(ra, rb)[0, 1])


def _rankdata(a):
    order = np.argsort(a, kind="mergesort")
    ranks = np.empty(len(a), dtype=float)
    sa = a[order]
    i = 0
    while i < len(a):
        j = i
        while j + 1 < len(a) and sa[j + 1] == sa[i]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2.0 + 1.0
        i = j + 1
    return ranks


def two_sided_p_from_r(r, n):
    """p-value for Pearson/Spearman r with n observations (t approximation)."""
    if n <= 2 or not np.isfinite(r):
        return 1.0
    r = min(max(abs(r), 0.0), 0.999999)
    t = r * np.sqrt((n - 2.0) / (1.0 - r * r))
    # normal approx to t tail (n large in this study)
    p = 2.0 * (1.0 - 0.5 * (1.0 + math_erf(t / np.sqrt(2.0))))
    return float(p)


def math_erf(z):
    try:
        from math import erf
        return np.vectorize(erf)(z)
    except Exception:
        return np.tanh(z)


def cohens_d(a, b):
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    na, nb = len(a), len(b)
    if na < 2 or nb < 2:
        return 0.0
    pooled = np.sqrt(((na - 1) * a.var(ddof=1) + (nb - 1) * b.var(ddof=1)) / (na + nb - 2))
    if pooled < 1e-12:
        return 0.0
    return float((a.mean() - b.mean()) / pooled)


def holm_adjust(pvals):
    """Holm-Bonferroni step-down adjustment."""
    p = np.asarray(pvals, dtype=float)
    m = len(p)
    order = np.argsort(p)
    adj = np.empty(m, dtype=float)
    running = 0.0
    for rank, idx in enumerate(order):
        val = (m - rank) * p[idx]
        running = max(running, val)
        adj[idx] = min(running, 1.0)
    return adj


CAVEATS = [
    "Energy_Consumption and Gradient are eVED map-matched DERIVED fields, not on-board ground truth",
    "fuel_per_km and energy_mean are ecological PROXIES, not measured emissions",
    "VehId is a vehicle identifier used as driver proxy; one-person-one-car is unknown",
    "improvement injection is SEMI-SYNTHETIC, not natural driving change",
    "behaviour thresholds (2.0/-2.5 m/s^2, 1.05x limit) are pre-registered design choices, not community gold standard",
    "C2 uses -rho convention: rho(s,better ecology) should be negative; positive rho => C2 fails",
]
