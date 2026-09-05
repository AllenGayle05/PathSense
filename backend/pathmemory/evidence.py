"""How a remembered hazard gains and loses belief.

A hazard record carries one scalar state: the log-odds `L` that the hazard is
still physically present. Probability follows as sigmoid(L). Log-odds is used
rather than probability because the three things that happen to a belief are
each additive in that space, which keeps the update rules short enough to
verify:

    a hazard is seen again      L += LLR_positive     (evidence for)
    a hazard is looked for and
    not seen                    L += LLR_negative     (evidence against, < 0)
    time passes                 L *= 2 ** (-dt / T)   (evidence decays)

Three properties of this design are worth stating explicitly, because they are
what separate it from a "last seen" timestamp with a threshold.

**Absence of evidence decays towards ignorance, not towards disproof.** The
decay multiplies L towards zero, and L = 0 is p = 0.5, meaning "unknown". A
hazard not visited for a year is not thereby declared repaired; it is declared
unknown, and the first revisit settles it. A timestamp-and-threshold scheme
cannot express that difference.

**Not seeing a hazard is only evidence when the system actually looked.** The
negative update is applied when the user passes through a place where the
hazard should have been plainly visible and the detector reported nothing
compatible. Walking past on the far side of the road, or passing at night, or
passing with a poor GPS fix, all weaken or void that inference, and the
`visibility` factor carries exactly that. This is the mechanism that lets a
repaired pothole expire on evidence rather than on a timer.

**A single confident detection cannot dominate.** The per-observation
log-likelihood ratio is clamped. A detector reporting 0.99 is not 99 % likely
to be right about a hazard existing at a place -- that number is a box score,
not a calibrated existence probability -- so the contribution of any one
observation is bounded, and belief is built from repetition across visits
rather than from one confident frame.
"""
import math

# --- belief bounds ---------------------------------------------------------
# L is clamped so that a hazard can always be argued back the other way within
# a bounded number of observations. Without this, a hazard observed two hundred
# times would need dozens of negative observations to expire, and a repaired
# road would stay hazardous for months.
L_MAX = 6.0                 # p = 0.9975
L_MIN = -6.0

# --- per-observation evidence strength -------------------------------------
LLR_POS_MAX = 1.60          # ceiling on one positive observation
LLR_POS_MIN = 0.10
LLR_NEG_MAX = 1.20          # magnitude ceiling on one negative observation

# Prior probability that a detection at a novel place corresponds to a real,
# persistent hazard. Used to strip the implicit prior out of a detector
# confidence before treating it as a likelihood ratio.
P_PRIOR = 0.5

# Effective recall assumed when converting "looked and did not see" into
# evidence. Deliberately conservative: assuming the detector is better than it
# is would expire real hazards. The evaluation harness measures the value that
# should be used here for a given detector and reports it rather than assuming.
DETECTOR_RECALL = 0.70
DETECTOR_FPR = 0.10

# --- status thresholds -----------------------------------------------------
P_ACTIVE = 0.65
P_AGING = 0.35
CONFIRM_VISITS = 2          # distinct visits before a hazard leaves provisional
REVISIT_GAP_S = 600.0       # two observations closer than this are one visit
EXPIRE_AFTER_S = 400 * 86400.0   # hard ceiling on an unvisited memory

STATUS_PROVISIONAL = "provisional"
STATUS_ACTIVE = "active"
STATUS_AGING = "aging"
STATUS_EXPIRED = "expired"


def prob(log_odds):
    """Sigmoid. Guarded against overflow at the clamped extremes."""
    x = max(-40.0, min(40.0, float(log_odds)))
    return 1.0 / (1.0 + math.exp(-x))


def log_odds_of(p):
    p = max(1e-6, min(1.0 - 1e-6, float(p)))
    return math.log(p / (1.0 - p))


def clamp_log_odds(l):
    return max(L_MIN, min(L_MAX, float(l)))


def decay(log_odds, dt_s, half_life_s):
    """Relax belief towards ignorance over `dt_s` seconds.

    Geometric in log-odds, so belief halves every `half_life_s` regardless of
    how strong it was. The half-life is a property of the hazard type: a
    pothole persists, a fallen branch does not.
    """
    if dt_s <= 0.0 or half_life_s <= 0.0:
        return float(log_odds)
    return float(log_odds) * (2.0 ** (-float(dt_s) / float(half_life_s)))


def observation_quality(det_conf, track_len, gps_accuracy_m, range_m):
    """How much a single observation deserves to be believed, in [0, 1].

    This scores one question only: **is a hazard really there?** It does not
    score *where* it is. That separation was got wrong in the first version and
    the consequence was measurable, so it is worth stating plainly.

    Positional uncertainty already has a home. The GPS accuracy and the range
    estimate both flow into `pos_var_m2`, which is what the association gate
    reasons about. Multiplying them into the existence belief as well counted
    them twice, and it coupled two things that are not related: how precisely
    the phone knows its own position says nothing about whether the detector is
    looking at a pothole. On an indoor fix of 91 m the old formula returned a
    quality of 0.015, which pinned the confidence of every record at 50 % no
    matter how many times the hazard was seen -- a hazard observed twenty times
    stayed indistinguishable from one seen once.

    So existence is evidenced by the two things that actually bear on it:

        track_len   a hazard held across many frames by the tracker is a
                    hazard, not a flicker. One-frame detections are the
                    dominant false-positive mode in this pipeline.
        det_conf    the detector score for the box.

    Range keeps a weak influence, because a detection at the far edge of the
    usable range is genuinely a less reliable *detection*, not merely a less
    well-placed one. GPS accuracy keeps a very weak influence for the same
    reason -- a hopeless fix hints the observation may be credited to the wrong
    record -- but it can no longer veto.
    """
    q_track = min(1.0, max(0.0, (float(track_len) - 1.0) / 6.0)) if track_len else 0.0
    q_conf = min(1.0, max(0.0, (float(det_conf or 0.0) - 0.25) / 0.5))

    rng = max(0.5, float(range_m or 5.0))
    q_range = 0.55 + 0.45 / (1.0 + (rng / 14.0) ** 2)

    acc = float(gps_accuracy_m or 30.0)
    q_gps = 0.70 + 0.30 / (1.0 + (acc / 45.0) ** 2)

    return max(0.0, min(1.0, q_track * q_conf * q_range * q_gps))


def positive_llr(det_conf, quality):
    """Log-likelihood ratio contributed by one confirmed sighting.

    The detector score is treated as a posterior over "this box is a hazard",
    so the implicit prior is removed to recover a likelihood ratio, and the
    result is scaled by observation quality and clamped. The clamp is doing
    real work: see the module docstring.
    """
    c = max(0.05, min(0.95, float(det_conf or 0.5)))
    raw = math.log(c / (1.0 - c)) - math.log(P_PRIOR / (1.0 - P_PRIOR))
    raw = max(0.0, raw)
    llr = raw * float(quality)
    if llr <= 0.0:
        return LLR_POS_MIN * float(quality)
    return min(LLR_POS_MAX, max(LLR_POS_MIN * float(quality), llr))


def negative_llr(visibility):
    """Log-likelihood ratio contributed by looking and not seeing.

    P(no detection | hazard present) = 1 - recall
    P(no detection | hazard absent)  = 1 - false-positive rate

    so the ratio is log((1 - recall) / (1 - fpr)), a negative number. It is
    scaled by `visibility`: how sure we are that the hazard would have been
    detectable on this pass at all. Visibility near zero means the pass carries
    no information, and the belief is left alone.
    """
    v = max(0.0, min(1.0, float(visibility)))
    if v <= 0.0:
        return 0.0
    raw = math.log((1.0 - DETECTOR_RECALL) / (1.0 - DETECTOR_FPR))
    return max(-LLR_NEG_MAX, raw * v)


def visibility_factor(cross_m, along_m, gps_accuracy_m, pos_sigma_m,
                      corridor_m=2.5, near_m=6.0):
    """Confidence that a remembered hazard *should* have been detected on this pass.

    Falls off with lateral offset from the walking line, with how far away the
    closest approach was, and with the positional uncertainty of both the fix
    and the memory. A hazard whose recorded position is uncertain to 15 m
    cannot be declared missing by walking past one point.
    """
    sigma = math.sqrt(max(1.0, float(pos_sigma_m) ** 2 + float(gps_accuracy_m or 10.0) ** 2))
    if sigma > 25.0:
        return 0.0
    lateral = abs(float(cross_m))
    if lateral > corridor_m + sigma:
        return 0.0
    v_lat = math.exp(-0.5 * (lateral / max(1.0, corridor_m)) ** 2)
    dist = abs(float(along_m))
    v_rng = 1.0 if dist <= near_m else math.exp(-0.5 * ((dist - near_m) / 8.0) ** 2)
    v_sig = 1.0 / (1.0 + (sigma / 10.0) ** 2)
    return max(0.0, min(1.0, v_lat * v_rng * v_sig))


def classify(log_odds, visits, last_seen_s_ago):
    """Map belief and history onto the lifecycle state.

    provisional -> active -> aging -> expired, with recovery in either
    direction: a hazard that is seen again climbs back out of `aging`, which is
    the behaviour a decaying belief should produce and a one-way state machine
    cannot.
    """
    p = prob(log_odds)
    if last_seen_s_ago is not None and last_seen_s_ago > EXPIRE_AFTER_S:
        return STATUS_EXPIRED
    if p < P_AGING:
        return STATUS_EXPIRED
    if visits < CONFIRM_VISITS:
        return STATUS_PROVISIONAL
    if p >= P_ACTIVE:
        return STATUS_ACTIVE
    return STATUS_AGING


def initial_log_odds(det_conf, quality):
    """Belief assigned to a hazard the first time it is ever seen.

    A first sighting opens a provisional record. It is deliberately not enough
    to reach `active` on its own -- that requires a second visit -- so a single
    false detection cannot produce a hazard the system will later announce.
    """
    return clamp_log_odds(positive_llr(det_conf, quality))


def severity_from(base_severity, urgency, scale):
    """Per-hazard severity, in [0, 1].

    The taxonomy sets what this kind of hazard is worth worrying about; the
    observation adjusts it by how big and how close it appeared. `urgency` is
    the existing proximity proxy from backend/utils/urgency.py, reused rather
    than reinvented so that memory severity and live guidance priority are on
    the same scale.
    """
    b = float(base_severity)
    u = max(0.0, min(1.0, float(urgency or 0.0)))
    s = max(0.0, min(1.0, float(scale or 0.0)))
    return max(0.0, min(1.0, 0.6 * b + 0.25 * u + 0.15 * min(1.0, s * 4.0)))
