"""Placing a detection on the Earth, with honest uncertainty.

The detector returns a pixel box. Memory needs a latitude and longitude. What
bridges them is a range and a bearing from the user, and on a hand-held phone
neither is directly measurable. This module estimates both and -- more
importantly -- estimates how wrong they are likely to be.

**The claim being made is deliberately weak.** This is not depth estimation. No
metric depth network is run, no camera calibration is assumed, and no accuracy
better than "roughly this far, give or take a lot" is claimed. For a ground-plane
hazard viewed by a roughly forward-facing camera, the row at which the object
meets the ground falls monotonically with distance, and that ordinal fact is all
the range model uses. The result is a range with a large, explicit variance.

**Why a weak estimate is still enough.** The association step in
`association.py` does not compare positions against a fixed radius; it compares
them against their combined covariance. Feeding it a vague position does not
break it -- it widens the gate, which is the correct response to a vague
observation. The system therefore degrades gracefully as range uncertainty
grows, instead of silently mis-associating. The uncertainty computed here is
what makes that possible, so it is computed carefully even though the range is
not.

Every parameter below is a documented default that can be overridden per
request, because a phone in a chest harness and a phone held at arm's length
have genuinely different geometry, and the system should not pretend to know
which it is looking through.
"""
import math

from .geo import project_range_bearing

# Horizontal field of view, degrees. A typical rear-facing phone main camera at
# its default zoom. Used only to convert horizontal pixel offset into a bearing
# offset; an error here rotates the estimate slightly and inflates cross-track
# error, which the corridor test tolerates.
DEFAULT_HFOV_DEG = 65.0

# Range model. The near limit is roughly where the ground enters frame for a
# camera held at chest height; the far limit is where a pothole stops being
# reliably resolvable at 640 px.
MIN_RANGE_M = 0.8
MAX_RANGE_M = 12.0

# Fraction of the estimated range taken as one standard deviation, plus a
# constant floor. Deliberately large: a 30 % proportional error on a monocular
# ground-plane estimate with unknown intrinsics is not pessimistic.
RANGE_SIGMA_FRAC = 0.35
RANGE_SIGMA_FLOOR_M = 1.2

# Bearing uncertainty, degrees. Combines an unknown device yaw relative to the
# direction of travel with heading noise from consumer GPS.
BEARING_SIGMA_DEG = 12.0

# Positional variance used when there is no heading at all: the hazard is
# placed at the user's own fix, and the variance is inflated to cover the fact
# that it could be anywhere within the visible range in any direction.
NO_HEADING_EXTRA_VAR_M2 = 36.0


def estimate_range_m(box, frame_h, min_range=MIN_RANGE_M, max_range=MAX_RANGE_M):
    """Ordinal range from the contact row of a box.

    The bottom edge of a box on a ground-plane hazard is where the object meets
    the road. Low in the frame means close. The mapping is the simplest one
    consistent with that: linear in normalised contact row, clamped.

    A perspective-correct mapping would be range = h / tan(pitch + row angle),
    which needs camera height and pitch. Neither is observable from a browser
    on an arbitrary phone, and assuming values for them would produce a
    confidently wrong number rather than an honestly vague one.
    """
    if not box or frame_h <= 0:
        return max_range
    y2 = float(box[3])
    y_hat = max(0.0, min(1.0, y2 / float(frame_h)))
    rng = max_range - (max_range - min_range) * y_hat
    return max(min_range, min(max_range, rng))


def estimate_bearing_offset_deg(box, frame_w, hfov_deg=DEFAULT_HFOV_DEG,
                                mirrored=False):
    """Azimuth of a box relative to the camera axis, in degrees.

    Positive is to the right of the axis. `mirrored` accounts for the live
    preview being displayed mirrored; the detection boxes themselves come from
    the unmirrored capture, so this is normally False and is exposed only so a
    caller that has already mirrored coordinates can say so.
    """
    if not box or frame_w <= 0:
        return 0.0
    cx = (float(box[0]) + float(box[2])) / 2.0
    offset = (cx / float(frame_w)) - 0.5
    if mirrored:
        offset = -offset
    return offset * float(hfov_deg)


def localise(box, frame_w, frame_h, user_lat, user_lon, heading_deg,
             gps_accuracy_m, hfov_deg=DEFAULT_HFOV_DEG, mirrored=False):
    """Estimate a hazard position and its variance from one box and one fix.

    Returns a dict with lat, lon, pos_var_m2, range_m and bearing_deg.

    The variance sums three independent contributions, which is the whole point
    of the function:

        the GPS fix           sigma = reported accuracy
        the range estimate    sigma = 35 % of range, floored
        the bearing estimate  sigma = range * sin(bearing sigma)

    The third term is why a distant hazard is uncertain *laterally* as well as
    in depth, and it is what stops a detection at 12 m from being written into
    memory as though it were a survey point.
    """
    acc = float(gps_accuracy_m if gps_accuracy_m is not None else 15.0)
    gps_var = acc ** 2

    rng = estimate_range_m(box, frame_h)
    range_sigma = RANGE_SIGMA_FRAC * rng + RANGE_SIGMA_FLOOR_M
    range_var = range_sigma ** 2

    if heading_deg is None:
        # No direction of travel: the bearing is unknown, so the hazard is
        # placed at the fix and the variance absorbs the whole visible disc.
        # Guessing a bearing here would put a hazard on the wrong side of the
        # street and corrupt the memory permanently.
        return {
            "lat": user_lat,
            "lon": user_lon,
            "pos_var_m2": gps_var + range_var + NO_HEADING_EXTRA_VAR_M2,
            "range_m": rng,
            "bearing_deg": None,
            "bearing_known": False,
        }

    az = estimate_bearing_offset_deg(box, frame_w, hfov_deg, mirrored)
    bearing = (float(heading_deg) + az) % 360.0

    lateral_sigma = rng * math.sin(math.radians(BEARING_SIGMA_DEG))
    lateral_var = lateral_sigma ** 2

    lat, lon = project_range_bearing(user_lat, user_lon, rng, bearing)

    return {
        "lat": lat,
        "lon": lon,
        "pos_var_m2": gps_var + range_var + lateral_var,
        "range_m": rng,
        "bearing_deg": bearing,
        "bearing_known": True,
    }
