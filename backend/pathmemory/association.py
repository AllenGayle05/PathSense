"""Deciding whether a new sighting is a hazard already remembered.

This is the component that turns a stream of detections into a set of hazards.
Without it, walking the same street on Monday and on Friday produces two
records; walking it twenty times produces twenty. The question it answers is

    given a sighting at an uncertain position, and a set of remembered hazards
    at uncertain positions, which -- if any -- is the same physical object?

The naive answer is a radius: attach the sighting to any hazard within R
metres. That fails in both directions and the failures are not symmetric. With
R too small, a 12 m GPS error on a revisit creates a duplicate. With R too
large, two genuinely distinct potholes 8 m apart are merged forever, and no
later observation can separate them. Worse, a fixed radius ignores the one
thing the system actually knows about each position: how uncertain it is. A
sighting through a 4 m fix and a sighting through a 30 m fix are not the same
kind of claim, and a radius test treats them identically.

What is implemented instead is standard single-frame data association from the
tracking literature, applied across visits rather than across frames:

    1. GATE      Mahalanobis distance in the local tangent plane against the
                 combined positional covariance. The gate is a chi-square
                 quantile, so it adapts: a precise sighting gets a tight gate,
                 a vague one a loose gate, automatically.

    2. SCORE     log-likelihood ratio of "same hazard" against "new hazard",
                 with the null hypothesis modelled as a Poisson process of new
                 hazards at a known spatial density. This is what makes the
                 accept/reject threshold principled rather than tuned: a
                 candidate is accepted when the evidence that it is the same
                 object beats the prior odds of a new object appearing there.

    3. ASSIGN    Hungarian assignment over the resulting cost matrix, so that
                 several sightings in one pass cannot all claim the same
                 remembered hazard, and the globally best consistent set of
                 matches is chosen rather than a greedy nearest-first one.

Appearance is folded into the score as a scale term. It is weak evidence -- a
normalised box area is not a descriptor -- so it is weighted low and can only
break ties between geometrically plausible candidates, never create a match on
its own.
"""
import math

import numpy as np
from scipy.optimize import linear_sum_assignment

from . import taxonomy
from .geo import enu_offset_m

# Chi-square quantile with 2 degrees of freedom. 5.99 is the 95th percentile.
#
# The 99th percentile (9.21) was tried first and measured worse: it admits
# candidates out to about 3.0 sigma, which on a road whose hazards sit a median
# of 12.5 m apart, with a post-alignment positional sigma near 4.4 m, reaches
# past the true match and onto its neighbour. The asymmetry of the two errors
# decides the trade: a rejected true match opens a duplicate record that a
# later visit can still merge, whereas a wrong match fuses two real hazards
# into one and no later observation can separate them.
CHI2_GATE_2DOF = 5.99

# Prior density of *new* distinct hazards, per square metre. This sets the
# null hypothesis in the likelihood ratio. 1 / 40000 is one new hazard per
# 200 m x 200 m block, a deliberately conservative figure that biases towards
# creating a new record when the geometry is ambiguous. Over-merging is
# unrecoverable; over-splitting is repaired by the next confident observation.
NEW_HAZARD_DENSITY = 1.0 / 40000.0

# Floor on positional variance. Prevents a hazard observed many times from
# collapsing to a delta function that no future sighting can ever match.
MIN_POS_VAR_M2 = 4.0
MAX_POS_VAR_M2 = 900.0

# Weight on the appearance (scale) term, relative to geometry.
SCALE_WEIGHT = 0.35

# Score below which a gated candidate is still refused.
MIN_ACCEPT_SCORE = 0.0

# Log-likelihood margin the best candidate must hold over the second best.
#
# This is the single most effective guard against over-merging, and it targets
# the failure directly. The dangerous case is not a sighting that is far from
# everything -- that one simply opens a new record. It is a sighting whose true
# match was missed on this pass (the detector has finite recall) and which is
# then almost equally well explained by two neighbouring memories. Committing
# to either is a coin flip, and losing the flip is irreversible.
#
# So an ambiguous association is refused outright. A margin of 0.5 in log space
# means the winner must be about 1.6 times more likely than the runner up. The
# cost is a duplicate record, which the consolidation pass in store.py can
# still merge; the benefit is avoiding a merge, which nothing can undo. The
# same reasoning underlies the ratio test used in feature matching.
#
# The value is not guessed. eval/eval_association.py sweeps it over
# {0, 0.5, 1.0, 1.5, 2.5} and reports B-cubed precision, recall and F1: raising
# the margin trades recall for precision monotonically, and 0.5 maximises F1.
MIN_MARGIN_OVER_RUNNER_UP = 0.5


def _scale_llr(obs_scale, haz_scale_mean, haz_scale_var):
    """Weak appearance agreement between a sighting and a memory.

    Normalised box area is a poor descriptor: it moves with range, viewpoint and
    the detector box tightness. It is included because it is free and because it
    reliably separates a kerbside pothole from a lorry, and it is weighted so
    that it can never carry a match on its own.
    """
    if obs_scale is None or haz_scale_mean is None:
        return 0.0
    var = max(1e-4, float(haz_scale_var or 0.0) + 4e-3)
    d = float(obs_scale) - float(haz_scale_mean)
    return -0.5 * (d * d) / var


def score_pair(obs, hazard):
    """(gate_passed, mahalanobis_sq, score) for one sighting/memory pair.

    `score` is the log-likelihood ratio of the same-hazard hypothesis against
    the new-hazard hypothesis. Positive means the sighting is better explained
    as a revisit than as something new.
    """
    if not taxonomy.compatible(obs["hazard_type"], hazard["hazard_type"]):
        return False, float("inf"), -float("inf")

    east, north = enu_offset_m(hazard["lat"], hazard["lon"],
                              obs["lat"], obs["lon"])
    r2 = east * east + north * north

    var = (max(MIN_POS_VAR_M2, float(hazard.get("pos_var_m2") or MIN_POS_VAR_M2))
           + max(MIN_POS_VAR_M2, float(obs.get("pos_var_m2") or MIN_POS_VAR_M2)))
    var = min(MAX_POS_VAR_M2 * 2.0, var)

    d2 = r2 / var
    if d2 > CHI2_GATE_2DOF:
        return False, d2, -float("inf")

    # log N(r; 0, var*I2) for the same-hazard hypothesis, against the log
    # density of the Poisson new-hazard process for the alternative.
    log_same = -0.5 * d2 - math.log(2.0 * math.pi * var)
    log_new = math.log(NEW_HAZARD_DENSITY)
    score = log_same - log_new

    score += SCALE_WEIGHT * _scale_llr(obs.get("scale"),
                                       hazard.get("scale_mean"),
                                       hazard.get("scale_var"))

    # A sighting of the exact same taxonomy key is better evidence than one
    # matched only through the group relaxation in taxonomy.compatible.
    if obs["hazard_type"] != hazard["hazard_type"]:
        score -= 1.5

    return True, d2, score


def _separable(hazard_a, hazard_b):
    """Can these two remembered hazards be told apart at all?

    Two records whose positions agree within their combined covariance are not
    distinguishable by any observation, so nothing downstream can be protected
    by treating them as competing explanations. The test uses the same
    chi-square gate as association itself, so "separable" means exactly "an
    observation could in principle be assigned to one and not the other".
    """
    east, north = enu_offset_m(hazard_a["lat"], hazard_a["lon"],
                               hazard_b["lat"], hazard_b["lon"])
    var = (max(MIN_POS_VAR_M2, float(hazard_a.get("pos_var_m2") or MIN_POS_VAR_M2))
           + max(MIN_POS_VAR_M2, float(hazard_b.get("pos_var_m2") or MIN_POS_VAR_M2)))
    return ((east * east + north * north) / var) > CHI2_GATE_2DOF


def associate(observations, candidates):
    """Match a pass of sightings against the hazards remembered nearby.

    Returns (matches, unmatched_observation_indices) where `matches` is a list
    of (obs_index, candidate_index, score, mahalanobis_sq).

    The Hungarian step is what makes this a joint decision. Two potholes 6 m
    apart, seen together, will not both be assigned to whichever remembered
    hazard happens to sit between them: the assignment that maximises total
    score across the pass wins, so one takes the memory and the other opens a
    new record.
    """
    n_obs = len(observations)
    n_cand = len(candidates)
    if n_obs == 0:
        return [], []
    if n_cand == 0:
        return [], list(range(n_obs))

    NEG = -1e9
    scores = np.full((n_obs, n_cand), NEG, dtype=float)
    d2s = np.full((n_obs, n_cand), float("inf"), dtype=float)

    any_gate = False
    for i, obs in enumerate(observations):
        for j, cand in enumerate(candidates):
            ok, d2, s = score_pair(obs, cand)
            d2s[i, j] = d2
            if ok and s > MIN_ACCEPT_SCORE:
                scores[i, j] = s
                any_gate = True

    if not any_gate:
        return [], list(range(n_obs))

    rows, cols = linear_sum_assignment(-scores)

    matches = []
    matched_obs = set()
    for i, j in zip(rows, cols):
        i, j = int(i), int(j)
        if scores[i, j] <= NEG / 2.0:
            continue                       # padding cell, not a real match

        # Ambiguity test. Compare the assigned candidate against the best
        # alternative for this same observation; if the two are comparably
        # good, refuse rather than guess.
        #
        # A runner-up only counts as a genuine alternative if it is
        # *separable* from the winner. Two candidates whose own positions agree
        # within their combined covariance are not two explanations of the
        # sighting; they are one explanation recorded twice, and choosing
        # between them is not a decision that can be got wrong. Refusing in
        # that case protects nothing and guarantees a fresh duplicate on every
        # pass -- which is exactly what happened when a heading was
        # unavailable and every detection was localised to the same fix.
        row = scores[i].copy()
        best = row[j]
        row[j] = NEG
        runner_up = NEG
        for k in range(n_cand):
            if k == j or row[k] <= NEG / 2.0:
                continue
            if _separable(candidates[j], candidates[k]):
                runner_up = max(runner_up, row[k])
        if runner_up > NEG / 2.0 and (best - runner_up) < MIN_MARGIN_OVER_RUNNER_UP:
            continue

        matches.append((i, j, float(best), float(d2s[i, j])))
        matched_obs.add(i)

    unmatched = [i for i in range(n_obs) if i not in matched_obs]
    return matches, unmatched


def fuse_position(hazard, obs):
    """Inverse-variance fusion of a sighting into a remembered position.

    A scalar Kalman update in the local tangent plane. Each sighting pulls the
    remembered position towards itself in proportion to how much more certain
    it is, and shrinks the variance. The variance floor keeps the record open
    to future correction rather than letting it freeze.

    Returns (lat, lon, pos_var_m2).
    """
    hv = max(MIN_POS_VAR_M2, float(hazard.get("pos_var_m2") or MIN_POS_VAR_M2))
    ov = max(MIN_POS_VAR_M2, float(obs.get("pos_var_m2") or MIN_POS_VAR_M2))

    k = hv / (hv + ov)                      # Kalman gain
    east, north = enu_offset_m(hazard["lat"], hazard["lon"], obs["lat"], obs["lon"])

    from .geo import offset_to_latlon
    lat, lon = offset_to_latlon(hazard["lat"], hazard["lon"], k * east, k * north)

    new_var = max(MIN_POS_VAR_M2, (1.0 - k) * hv)
    return lat, lon, new_var


def welford_update(mean, m2, count, value):
    """One step of Welford variance accumulation for the scale descriptor."""
    if value is None:
        return mean, m2, count
    count = int(count or 0) + 1
    if mean is None:
        return float(value), 0.0, count
    delta = float(value) - float(mean)
    mean = float(mean) + delta / count
    m2 = float(m2 or 0.0) + delta * (float(value) - mean)
    return mean, m2, count


def welford_variance(m2, count):
    c = int(count or 0)
    if c < 2:
        return 4e-3
    return max(1e-5, float(m2 or 0.0) / (c - 1))
