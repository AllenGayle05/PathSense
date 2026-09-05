"""Pass-level constellation alignment: the piece that makes re-identification work.

This module exists because of a measurement, not a hunch. Associating each
sighting independently against memory -- the obvious design, and the one
`association.py` implements -- was evaluated in `eval/eval_association.py` and
over-merged 41 % of its records. The cause is not a badly chosen threshold. It
is a wrong noise model.

**The wrong model.** Independent association assumes each sighting's position
error is drawn independently. Consumer GNSS does not behave that way. Its error
is dominated by slowly varying bias -- multipath, ionospheric delay, satellite
geometry -- which is nearly constant over tens of seconds and *different on a
different day*. So the whole constellation of hazards seen during one walk is
displaced by nearly the same vector, and that vector is redrawn on the next
visit.

Independent association is forced to absorb that bias into each observation's
variance. With a typical bias of 6-10 m the combined gate radius grows past
30 m, and on a road whose hazards are spaced about 20 m apart, a 30 m gate
cross-associates neighbours. Tightening the gate instead is not an option:
without the bias in the variance the gate rejects true revisits.

**The right model.** The bias is shared, so it is estimable. If the same five
potholes are seen on Friday that were seen on Monday, the offset between the
two constellations is the bias difference, and it can be recovered from the
constellation itself -- exactly the idea behind scan matching in SLAM, applied
across visits rather than across scans.

The estimator is a robust vote:

    1. Every type-compatible (sighting, memory) pair within a generous search
       radius casts one vote for the translation that would align them.
    2. True correspondences all vote for nearly the same translation. False
       ones scatter, because there is no reason for a wrong pairing to agree
       with another wrong pairing.
    3. The densest cluster of votes wins, and is refined by averaging its
       inliers.

Voting is used rather than least squares because the correspondences are
unknown and mostly wrong -- least squares would be dragged by every outlier,
while a vote simply ignores them.

Once the offset is removed, the residual is only the *uncorrelated* part of the
error: receiver noise and monocular range error, a few metres rather than
tens. `association.py` is then run with a correspondingly tighter variance, and
the gate can finally distinguish neighbouring hazards.

The estimate is maintained per session and smoothed over the pass, so it
improves as more of the road is walked, and it degrades safely: with too few
votes the offset is held at zero and the system falls back to exactly the
independent behaviour it had before.
"""
import math

from .geo import enu_offset_m, offset_to_latlon
from . import taxonomy

# How far apart a sighting and a memory may be and still cast a vote. Must
# exceed the plausible bias difference between two visits: two independent
# biases of ~8 m can differ by ~25 m, and the search has to be able to see that
# far or the true translation never gets a vote.
SEARCH_RADIUS_M = 35.0

# Vote bin size, metres. Coarse enough that true correspondences perturbed by a
# few metres of independent noise land in the same bin, fine enough that the
# winning bin localises the bias usefully.
VOTE_BIN_M = 3.0

# Inliers are refined within this distance of the winning bin centre.
INLIER_RADIUS_M = 4.5

# Minimum votes in the winning cluster before the offset is trusted. Two
# independent correspondences agreeing on a translation is weak; three is the
# point at which chance agreement becomes unlikely for the cloud sizes here.
MIN_SUPPORT = 3

# The offset cannot exceed what GNSS bias can plausibly produce. A larger
# apparent shift is evidence of a mis-aligned constellation, not of a real bias.
MAX_OFFSET_M = 30.0

# Standard deviation of the prior on the offset magnitude, metres. Set from
# what GNSS bias actually does: a per-visit bias of ~5 m on each axis gives a
# difference between two visits of ~7 m per axis, so 12 m is roughly 1.7 sigma
# and admits every plausible offset while suppressing aliases a full hazard
# spacing away.
OFFSET_PRIOR_SIGMA_M = 12.0

# Exponential smoothing across updates within one pass.
SMOOTHING = 0.5

# Variance (m^2) attributed to the *uncorrelated* part of the error once the
# common offset has been removed. Replaces the GPS-accuracy term, which after
# alignment is double counting.
RESIDUAL_GPS_VAR_M2 = 6.0


def _hold(prior_align):
    """Carry a previous estimate forward when this update has no support.

    Confidence is decayed so that an alignment which stops being confirmed
    stops being trusted, rather than persisting indefinitely on the strength of
    one good update early in the pass.
    """
    out = PassAlignment()
    if prior_align is not None:
        out.east = prior_align.east
        out.north = prior_align.north
        out.support = prior_align.support
        out.updates = prior_align.updates
        out.confidence = prior_align.confidence * 0.9
        out.last_update_ts = prior_align.last_update_ts
    return out


class PassAlignment:
    """Running estimate of the translation between this pass and memory."""

    __slots__ = ("east", "north", "support", "updates", "confidence",
                 "last_update_ts")

    def __init__(self):
        self.east = 0.0
        self.north = 0.0
        self.support = 0
        self.updates = 0
        self.confidence = 0.0
        self.last_update_ts = None

    @property
    def active(self):
        return self.support >= MIN_SUPPORT

    @property
    def magnitude_m(self):
        return math.hypot(self.east, self.north)

    def as_dict(self):
        return {
            "east_m": round(self.east, 2),
            "north_m": round(self.north, 2),
            "magnitude_m": round(self.magnitude_m, 2),
            "support": self.support,
            "updates": self.updates,
            "confidence": round(self.confidence, 3),
            "active": self.active,
        }


def estimate_offset(observations, candidates, prior=None, ts=None):
    """Estimate the translation aligning `observations` onto `candidates`.

    Returns a PassAlignment. When support is insufficient the previous estimate
    is carried forward with decayed confidence, or -- if there is none -- an
    inactive zero offset, so callers get the unaligned behaviour rather than a
    guess.
    """
    prior_arg = prior
    align = PassAlignment()
    if prior_arg is not None:
        align.east, align.north = prior_arg.east, prior_arg.north
        align.updates = prior_arg.updates

    if not observations or not candidates:
        return _hold(prior_align=prior_arg)

    # --- 1. cast votes --------------------------------------------------
    # Each vote is weighted rather than counted. Two things make a vote worth
    # more: a confident, well-localised sighting, and an offset that is
    # plausible a priori.
    #
    # The prior matters more than it looks. Hazards along a road are roughly
    # evenly spaced, and an evenly spaced constellation aligns with itself
    # under a shift of one whole spacing -- so an unweighted vote can pick the
    # alias instead of the truth, which was measured happening here. The bias
    # being estimated is GNSS error, whose magnitude distribution is known and
    # is concentrated well below one hazard spacing. Weighting each vote by
    # that distribution resolves the ambiguity for the right reason rather than
    # by an arbitrary tiebreak.
    votes = []
    for obs in observations:
        q = float(obs.get("quality") or 0.5)
        for cand in candidates:
            if not taxonomy.compatible(obs["hazard_type"], cand["hazard_type"]):
                continue
            de, dn = enu_offset_m(obs["lat"], obs["lon"],
                                  cand["lat"], cand["lon"])
            mag = math.hypot(de, dn)
            if mag > SEARCH_RADIUS_M:
                continue
            prior = math.exp(-0.5 * (mag / OFFSET_PRIOR_SIGMA_M) ** 2)
            votes.append((de, dn, max(0.05, q) * prior))

    if len(votes) < MIN_SUPPORT:
        return _hold(prior_align=prior_arg)

    # --- 2. find the densest bin ----------------------------------------
    bins = {}
    for v in votes:
        key = (int(math.floor(v[0] / VOTE_BIN_M)), int(math.floor(v[1] / VOTE_BIN_M)))
        bins.setdefault(key, []).append(v)

    # A vote near a bin boundary would otherwise split its cluster in two, so
    # each bin is scored by its own votes plus its neighbours'.
    def neighbourhood(key):
        kx, ky = key
        out = []
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                out.extend(bins.get((kx + i, ky + j), ()))
        return out

    def weight(vs):
        return sum(v[2] for v in vs)

    best_key = max(bins, key=lambda k: weight(neighbourhood(k)))
    cluster = neighbourhood(best_key)
    if len(cluster) < MIN_SUPPORT:
        return _hold(prior_align=prior_arg)

    wsum = weight(cluster)
    cx = sum(v[0] * v[2] for v in cluster) / wsum
    cy = sum(v[1] * v[2] for v in cluster) / wsum

    # --- 3. refine on inliers -------------------------------------------
    inliers = [v for v in votes
               if math.hypot(v[0] - cx, v[1] - cy) <= INLIER_RADIUS_M]
    if len(inliers) < MIN_SUPPORT:
        inliers = cluster

    wsum = sum(v[2] for v in inliers) or 1e-9
    est_e = sum(v[0] * v[2] for v in inliers) / wsum
    est_n = sum(v[1] * v[2] for v in inliers) / wsum

    if math.hypot(est_e, est_n) > MAX_OFFSET_M:
        return _hold(prior_align=prior_arg)

    # --- 4. smooth against the running estimate -------------------------
    if prior_arg is not None and prior_arg.active:
        align.east = (1.0 - SMOOTHING) * prior_arg.east + SMOOTHING * est_e
        align.north = (1.0 - SMOOTHING) * prior_arg.north + SMOOTHING * est_n
    else:
        align.east, align.north = est_e, est_n

    align.support = len(inliers)
    align.updates = (prior_arg.updates + 1) if prior_arg is not None else 1
    align.last_update_ts = ts

    # Confidence rises with support and falls with the scatter of the inliers:
    # a tight cluster of many votes is a real alignment, a loose cluster of a
    # few is a coincidence.
    spread = (sum(math.hypot(v[0] - est_e, v[1] - est_n) for v in inliers)
              / len(inliers))
    align.confidence = max(0.0, min(1.0,
                                    (len(inliers) / 6.0) * (1.0 / (1.0 + spread / 3.0))))
    return align


def apply_offset(observations, align):
    """Copy the sightings into the aligned frame.

    The originals are not mutated: the unaligned position is what gets written
    to memory if alignment turns out to be wrong, and it is what the next pass
    will vote with.
    """
    if align is None or not align.active:
        return observations

    out = []
    for obs in observations:
        lat, lon = offset_to_latlon(obs["lat"], obs["lon"],
                                    align.east, align.north)
        aligned = dict(obs)
        aligned["lat"] = lat
        aligned["lon"] = lon
        aligned["unaligned_lat"] = obs["lat"]
        aligned["unaligned_lon"] = obs["lon"]
        # The shared bias has been removed, so only the uncorrelated error
        # remains. Keeping the full GPS variance here would discard the entire
        # benefit of aligning.
        gps_var = float(obs.get("gps_accuracy_m") or 10.0) ** 2
        residual = max(RESIDUAL_GPS_VAR_M2,
                       float(obs.get("pos_var_m2") or 25.0) - gps_var
                       + RESIDUAL_GPS_VAR_M2)
        aligned["pos_var_m2"] = residual
        aligned["aligned"] = True
        out.append(aligned)
    return out
