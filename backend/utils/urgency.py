"""Proximity-weighted hazard selection.

The deployed guidance rule (backend/app.py) reasons about horizontal position
only: it selects the detection whose centroid is nearest the frame centre and
breaks ties on confidence. That rule cannot distinguish a pothole about to be
stepped in from one twenty metres away, because both can sit in the middle third
of the frame.

This module adds a proximity proxy computed from geometry the detector already
produces, with no depth sensor and no second network. For a ground-plane hazard
seen by a forward-facing camera, two quantities increase monotonically as the
hazard gets nearer:

    apparent size        area grows as the inverse square of distance
    contact row          the bottom edge of the box moves down the image

Neither is metric depth, and this module does not claim to estimate depth. Both
are ordinal cues, and an ordinal cue is all that is needed to answer the only
question the guidance rule actually asks: of the hazards visible right now, which
one matters most?
"""

# Weight on apparent size versus contact row in the urgency score.
# 0.0 uses contact row alone, 1.0 uses apparent size alone.
LAMBDA_AREA = 0.5

# Hazards scoring below this are not worth interrupting the user for; the rule
# reports a clear path instead. 0.0 disables suppression and reproduces the
# deployed behaviour of announcing every detection.
URGENCY_FLOOR = 0.0


def urgency(box, frame_w, frame_h, lambda_area=LAMBDA_AREA):
    """Ordinal proximity score in [0, 1] for one box [x1, y1, x2, y2].

    The square root on the area term linearises it: box area scales roughly as
    the inverse square of distance, so its square root scales as inverse
    distance and the two cues combine on comparable scales.
    """
    x1, y1, x2, y2 = box
    w = max(0.0, float(x2 - x1))
    h = max(0.0, float(y2 - y1))
    if w <= 0.0 or h <= 0.0 or frame_w <= 0 or frame_h <= 0:
        return 0.0
    area_norm = (w * h) / float(frame_w * frame_h)
    a_hat = min(1.0, area_norm ** 0.5)          # inverse-distance-like
    y_hat = min(1.0, max(0.0, float(y2) / float(frame_h)))   # contact row
    return lambda_area * a_hat + (1.0 - lambda_area) * y_hat


def guidance_baseline(dets, frame_w):
    """The deployed rule, verbatim: centre-most detection, ties on confidence.

    `dets` is a list of dicts with keys `box` and `confidence`.
    """
    if not dets:
        return "path clear", None
    one_third, two_third = frame_w / 3.0, 2.0 * frame_w / 3.0
    mid = frame_w / 2.0
    for d in dets:
        d["cx"] = (d["box"][0] + d["box"][2]) / 2.0
    left = [d for d in dets if d["cx"] < one_third]
    right = [d for d in dets if d["cx"] > two_third]
    sel = sorted(dets, key=lambda d: (abs(d["cx"] - mid), -d["confidence"]))[0]
    cx = sel["cx"]
    if left and right:
        return "pothole ahead", sel
    if cx < one_third:
        return "move right", sel
    if cx > two_third:
        return "move left", sel
    return "pothole detected", sel


def guidance_urgency(dets, frame_w, frame_h,
                     lambda_area=LAMBDA_AREA, floor=URGENCY_FLOOR):
    """Proximity-weighted rule.

    Identical to the deployed rule in its command alphabet and in its lateral
    thirds test. It differs in two places:

      1. selection is by highest urgency rather than by proximity to the frame
         centre, so the command describes the nearest hazard;
      2. if the most urgent hazard scores below `floor`, nothing is announced.

    Returns (command, selected_detection, max_urgency).
    """
    if not dets:
        return "path clear", None, 0.0
    one_third, two_third = frame_w / 3.0, 2.0 * frame_w / 3.0
    for d in dets:
        d["cx"] = (d["box"][0] + d["box"][2]) / 2.0
        d["urgency"] = urgency(d["box"], frame_w, frame_h, lambda_area)

    sel = sorted(dets, key=lambda d: (-d["urgency"], -d["confidence"]))[0]
    u_max = sel["urgency"]
    if u_max < floor:
        return "path clear", None, u_max

    # The both-sides test is applied only to hazards that clear the floor, so a
    # distant box on the far side cannot promote the command to "pothole ahead".
    live = [d for d in dets if d["urgency"] >= floor]
    left = [d for d in live if d["cx"] < one_third]
    right = [d for d in live if d["cx"] > two_third]
    if left and right:
        return "pothole ahead", sel, u_max

    cx = sel["cx"]
    if cx < one_third:
        return "move right", sel, u_max
    if cx > two_third:
        return "move left", sel, u_max
    return "pothole detected", sel, u_max
