"""Deciding whether a remembered hazard is worth spending an utterance on.

The premise of this module is the finding the rest of the project already
measured: the audio channel, not the detector, is the binding constraint. A
spoken sentence occupies roughly 1.6 s and the guidance rule can change its mind
every 172 ms, so utterances are a scarce resource that must be allocated, not a
free side effect of detection. Section V of the paper reports what happens when
they are not: 2.6 % of utterances survive to completion.

That reframes what Path Memory is for. A remembered hazard is not simply a
marker on a map to be announced when the user is near it. It is *advance notice*
-- the one thing a camera cannot provide, because a camera sees three to five
metres of ground and at walking pace that is about two and a half seconds, which
is barely longer than a single sentence. A memory is known tens of metres out.
The warning it enables can therefore be scheduled while the audio channel is
idle, instead of contending for it during the emergency.

So relevance here is not "is the hazard nearby". It is:

    will the user walk into it          -> corridor geometry
    when                                -> time to encounter
    is there still time to say so       -> the announcement deadline
    is it worth saying at all           -> belief x severity

Distance alone answers none of those. A hazard 15 m away across a wall is
irrelevant; a hazard 40 m directly ahead is not. The difference is geometry,
and it is computed rather than approximated by a radius.
"""
import math

from . import evidence, taxonomy
from .geo import along_cross_track, haversine_m

# --- corridor -------------------------------------------------------------
# Half-width of the walking corridor before uncertainty is added. A person plus
# a cane sweep plus a margin for imprecise walking.
BODY_HALF_WIDTH_M = 1.1
# How many standard deviations of combined positional uncertainty to admit.
SIGMA_K = 1.5
# Ceiling, so that a terrible GPS fix cannot widen the corridor across a whole
# street and make every hazard in the block "on the path".
MAX_CORRIDOR_M = 12.0

# --- horizon --------------------------------------------------------------
# Two limits bound how far ahead a hazard may be and still be worth announcing,
# and they are not independent. `DEFAULT_HORIZON_M` bounds the spatial query;
# `MAX_TTE_S` bounds the announcement in *time*, which is the quantity that
# actually matters, because a warning is useful in proportion to how soon the
# user will arrive rather than to how many metres away the hazard is.
#
# At the default walking pace the time limit binds first:
#
#     effective range = MAX_TTE_S x speed = 25 s x 1.35 m/s = 33.75 m
#
# so the spatial horizon is deliberately larger than the reachable range. It is
# a query bound -- it decides how much memory is fetched and assessed, which
# also feeds the constellation alignment -- not a warning bound. Making the two
# equal would starve the alignment step of candidates; making the time limit
# larger would announce hazards a full minute before they matter.
DEFAULT_HORIZON_M = 80.0        # how far ahead memory is queried
BEHIND_TOLERANCE_M = 5.0        # a hazard just behind is still passing the user
MIN_SPEED_MPS = 0.55            # floor, so a stationary user still gets finite TTE
DEFAULT_SPEED_MPS = 1.35        # typical unaided walking pace
MAX_TTE_S = 25.0                # beyond this, a warning is not yet actionable
MIN_TTE_S = 2.0                 # below this, memory has nothing to add over sight

# Absolute cap on an undirected warning, metres.
#
# With no heading there is no corridor, so the only available test is distance,
# and distance alone is a weak reason to interrupt someone. A warning that
# cannot say which way the hazard lies is only worth spending an utterance on
# when the hazard is close enough that the user is about to reach it whichever
# way they turn. Without this cap the uncertainty-scaled fallback radius
# reaches past 35 m on a mediocre fix, which is far enough that the user may
# never go near the hazard at all.
MAX_UNDIRECTED_RADIUS_M = 22.0

# --- audio budget ---------------------------------------------------------
# Nominal utterance duration used when the caller does not supply a measured
# one. The governor supplies its live estimate in practice; this is only the
# fallback. 1600 ms is the value the deployed system is configured with in
# backend/app.py.
DEFAULT_TAU_MS = 1600.0
# Time the user needs after the utterance finishes in order to act on it.
REACTION_MARGIN_S = 1.5


def corridor_half_width(gps_accuracy_m, pos_sigma_m):
    """Half-width of the corridor a hazard must fall inside to be on the path.

    Widened by the uncertainty of both the fix and the memory, because a hazard
    recorded to +/- 10 m cannot be excluded on a 2 m lateral offset -- the
    offset is inside the noise. Capped so that a hopeless fix degrades to
    "warn about less", not "warn about everything".
    """
    sigma = math.sqrt(max(0.0, float(gps_accuracy_m or 10.0)) ** 2
                      + max(0.0, float(pos_sigma_m or 3.0)) ** 2)
    return min(MAX_CORRIDOR_M, BODY_HALF_WIDTH_M + SIGMA_K * sigma)


def time_to_encounter(along_m, speed_mps):
    """Seconds until the user reaches the hazard, at current pace."""
    v = max(MIN_SPEED_MPS, float(speed_mps or DEFAULT_SPEED_MPS))
    return float(along_m) / v


def announcement_deadline(tte_s, tau_ms=DEFAULT_TAU_MS):
    """Latest time, in seconds from now, at which an utterance may *start*.

    An utterance is only useful if it finishes with enough margin for the user
    to act. This is the constraint that a purely reactive system cannot
    satisfy for a hazard first seen at three metres, and that memory can
    satisfy at forty.
    """
    return float(tte_s) - (float(tau_ms) / 1000.0) - REACTION_MARGIN_S


def relevance(hazard, user_lat, user_lon, heading_deg, speed_mps,
              gps_accuracy_m, horizon_m=DEFAULT_HORIZON_M,
              tau_ms=DEFAULT_TAU_MS, now=None):
    """Assess one remembered hazard against the current walking state.

    Returns a dict with the geometry, the decision, and -- when rejected -- the
    reason, which is retained because the evaluation harness scores the reasons
    and the UI shows them.
    """
    pos_sigma = math.sqrt(max(1.0, float(hazard.get("pos_var_m2") or 9.0)))
    distance = haversine_m(user_lat, user_lon, hazard["lat"], hazard["lon"])

    out = {
        "hazard_id": hazard.get("id"),
        "hazard_type": hazard.get("hazard_type"),
        "distance_m": round(distance, 2),
        "relevant": False,
        "reason": None,
        "along_m": None,
        "cross_m": None,
        "tte_s": None,
        "deadline_s": None,
        "priority": 0.0,
        "corridor_m": None,
        "directional": heading_deg is not None,
    }

    p_exists = evidence.prob(hazard.get("log_odds", 0.0))
    out["p_exists"] = round(p_exists, 4)

    status = hazard.get("status")
    if status == evidence.STATUS_EXPIRED:
        out["reason"] = "expired"
        return out
    if status == evidence.STATUS_PROVISIONAL:
        # Seen once, never confirmed. Announcing these would put the audio
        # budget behind the least reliable records in the database.
        out["reason"] = "provisional"
        return out

    if distance > horizon_m:
        out["reason"] = "beyond_horizon"
        return out

    half_width = corridor_half_width(gps_accuracy_m, pos_sigma)
    out["corridor_m"] = round(half_width, 2)

    # --- no heading: degrade, do not guess -------------------------------
    # Standing still, or a device with no compass and no recent movement, gives
    # no direction of travel. Inventing one would produce confidently wrong
    # left/right guidance, so the system falls back to a proximity test with a
    # tight radius and says so, and the caller phrases the warning without a
    # direction.
    if heading_deg is None:
        near = min(horizon_m, MAX_UNDIRECTED_RADIUS_M, max(8.0, half_width * 2.0))
        out["undirected_radius_m"] = round(near, 2)
        if distance > near:
            out["reason"] = "no_heading_and_far"
            return out
        out["relevant"] = True
        out["reason"] = "omnidirectional"
        out["priority"] = _priority(p_exists, hazard, tte_s=None,
                                    distance=distance, directional=False)
        return out

    along, cross = along_cross_track(user_lat, user_lon, heading_deg,
                                     hazard["lat"], hazard["lon"])
    out["along_m"] = round(along, 2)
    out["cross_m"] = round(cross, 2)

    if along < -BEHIND_TOLERANCE_M:
        out["reason"] = "behind"
        return out
    if along > horizon_m:
        out["reason"] = "beyond_horizon"
        return out
    if abs(cross) > half_width:
        # The distinction the whole module exists to make: near, but not on the
        # path the user is walking.
        out["reason"] = "off_path"
        return out

    tte = time_to_encounter(max(0.0, along), speed_mps)
    out["tte_s"] = round(tte, 2)
    out["deadline_s"] = round(announcement_deadline(tte, tau_ms), 2)

    if tte > MAX_TTE_S:
        out["reason"] = "not_yet_actionable"
        return out

    out["relevant"] = True
    out["reason"] = "on_path"
    out["priority"] = _priority(p_exists, hazard, tte_s=tte,
                                distance=distance, directional=True)
    return out


def _priority(p_exists, hazard, tte_s, distance, directional):
    """Rank among relevant hazards, in [0, 1].

    Three factors multiply, because each can independently make a hazard not
    worth an utterance:

        belief     a hazard that is probably repaired is not worth saying
        severity   a pothole outranks a planter at equal belief and distance
        timing     rises as the announcement deadline approaches, so the
                   scheduler prefers the hazard that is about to become
                   un-announceable over one it can still warn about later

    A hazard with no heading available is discounted, because an undirected
    warning is less useful and should not out-compete a directed one.
    """
    sev = float(hazard.get("severity") or taxonomy.base_severity(
        hazard.get("hazard_type")))

    if tte_s is None:
        timing = 0.5 if distance <= 10.0 else 0.25
    elif tte_s <= MIN_TTE_S:
        timing = 1.0
    else:
        span = max(1e-6, MAX_TTE_S - MIN_TTE_S)
        timing = max(0.0, min(1.0, (MAX_TTE_S - tte_s) / span))
        timing = 0.25 + 0.75 * timing

    score = float(p_exists) * sev * timing
    if not directional:
        score *= 0.6
    return max(0.0, min(1.0, score))


def rank(hazards, user_lat, user_lon, heading_deg, speed_mps, gps_accuracy_m,
         horizon_m=DEFAULT_HORIZON_M, tau_ms=DEFAULT_TAU_MS):
    """Assess every candidate; return (relevant_sorted_desc, all_assessments)."""
    assessments = []
    for h in hazards:
        assessments.append((h, relevance(h, user_lat, user_lon, heading_deg,
                                         speed_mps, gps_accuracy_m,
                                         horizon_m, tau_ms)))
    relevant = [(h, a) for h, a in assessments if a["relevant"]]
    relevant.sort(key=lambda pair: -pair[1]["priority"])
    return relevant, assessments


def side_of_path(cross_m, half_width):
    """Which way to steer around a hazard, or None when it is dead ahead.

    Returned in world terms -- the side the hazard is on -- and converted to an
    instruction by the caller, because the live view is mirrored and the
    existing pipeline already handles that inversion in one place.
    """
    if cross_m is None:
        return None
    if abs(cross_m) < max(0.6, 0.35 * float(half_width or 1.0)):
        return None
    return "right" if cross_m > 0 else "left"


def warning_phrase(hazard, assessment):
    """The spoken text for one memory warning.

    Kept short on purpose. The measured cost of a sentence is 1631 ms against
    167 ms for an earcon, so every additional word is spent from a budget the
    system has already been shown to overrun. The word "known" is what marks
    the utterance as coming from memory rather than from sight, which is the
    distinction a user needs in order to trust it: it means the hazard is not
    visible yet.
    """
    ht = hazard.get("hazard_type")
    noun = taxonomy.phrase(ht)

    if taxonomy.is_recurrent(ht):
        # A recurrent hazard is a property of the place, not an object present
        # right now, so it is phrased as a tendency.
        return "%s often here" % noun

    side = side_of_path(assessment.get("cross_m"), assessment.get("corridor_m"))
    if not assessment.get("directional"):
        return "known %s nearby" % noun
    if side is None:
        return "known %s ahead" % noun
    return "known %s on the %s" % (noun, side)
