"""Class-aware guidance: deciding what to say about which hazard.

The original guidance rule split the frame into vertical thirds, picked the
detection nearest the centre, and worded every outcome as a pothole. That was
adequate when the detector had exactly one class. With a multi-class detector it
produces the failure this module exists to remove: a confident `person 0.94` is
announced as "pothole detected", because the rule never looked at the class.

Three things are wrong with the thirds rule beyond the wording, and all three
are fixed here.

**Thirds ignore perspective.** A forward-facing camera sees the ground as a
trapezoid: the walking corridor occupies a narrow band near the horizon and a
wide one at the user's feet. A fixed vertical third counts a hazard at the far
kerb as "centre" and one at the near kerb as "side", which is backwards. The
corridor model below is a trapezoid anchored on the contact row of each box.

**Thirds ignore what the object is.** A car and a plastic bag both centred in
frame are not the same event. Priority here is a product of what the class is
worth worrying about, how confident the detector is, how close the object
appears, and how much of the walking corridor it actually blocks.

**Thirds ignore blockage.** "Move left" is only useful advice if left is open.
When the corridor is blocked across its width the correct instruction is to
stop, and that is a geometric question about the union of the obstacles, not
about any single one.

The output keeps the legacy five-command alphabet so the earcon encodings in
`utils/encodings.py` and the governor in `utils/governor.py` continue to work
unchanged. The rich sentence is carried separately, in `speech_text`.
"""

try:
    from ..pathmemory import taxonomy
except ImportError:
    from pathmemory import taxonomy


# ---------------------------------------------------------------------------
# Walking corridor
# ---------------------------------------------------------------------------
# The corridor is a trapezoid in image space: narrow at the horizon, wide at the
# bottom of the frame. These fractions describe its half-width as a fraction of
# frame width, at the horizon and at the bottom edge.
CORRIDOR_HALF_AT_HORIZON = 0.07
CORRIDOR_HALF_AT_FEET = 0.40

# Fraction of frame height treated as above the ground plane. Boxes whose
# contact row sits above this are far away or not on the ground; they are still
# reported but cannot trigger a stop.
HORIZON_FRACTION = 0.42

# Fraction of the corridor width an obstacle must occupy before it is treated as
# blocking rather than merely intruding.
BLOCKING_OVERLAP = 0.55

# Fraction of the corridor that must be covered, by all obstacles together,
# before the corridor counts as impassable.
CORRIDOR_BLOCKED_FRACTION = 0.80

# Proximity (urgency) above which a corridor obstacle warrants a stop rather
# than a steer. Urgency is the existing ordinal proximity proxy from
# utils/urgency.py: apparent size combined with contact row.
STOP_URGENCY = 0.33

# Detections below this confidence never drive guidance. They may still be
# drawn and still reach Path Memory, which has its own evidence model, but they
# do not get to interrupt the user.
MIN_GUIDANCE_CONF = 0.35

# Legacy command alphabet. Preserved exactly so earcons and the speech governor
# keep working; the class-aware wording travels in `speech_text` instead.
CMD_CLEAR = "path clear"
CMD_STOP = "pothole ahead"          # earcon: three rising pulses = stop
CMD_LEFT = "move left"
CMD_RIGHT = "move right"
CMD_PRESENT = "pothole detected"    # earcon: two pulses = hazard present

# How a raw detector label is spoken. Anything absent is spoken as-is, which is
# correct for `person`, `dog`, `cat`, `bicycle`, `bus`, `truck` and `pothole`.
SPOKEN_NAME = {
    "motorcycle": "motorbike",
    "potted plant": "planter",
    "fire hydrant": "hydrant",
    "parking meter": "post",
    "stop sign": "sign post",
    "traffic light": "signal post",
    "suitcase": "obstacle",
    "backpack": "obstacle",
    "couch": "obstacle",
    "chair": "chair",
    "bench": "bench",
}

# Classes for which a stop is preferred over a steer whenever they occupy the
# corridor, regardless of apparent proximity. Walking around a moving vehicle or
# an animal is not a decision a warning system should make on the user's behalf.
STOP_PREFERRED = {"vehicle", "heavy_vehicle", "person", "animal", "cycle",
                  "barrier"}


def corridor_bounds(frame_w, frame_h, y):
    """Left and right edge of the walking corridor at image row `y`."""
    horizon = HORIZON_FRACTION * frame_h
    if frame_h <= horizon:
        t = 1.0
    else:
        t = (float(y) - horizon) / (frame_h - horizon)
    t = max(0.0, min(1.0, t))
    half = (CORRIDOR_HALF_AT_HORIZON
            + (CORRIDOR_HALF_AT_FEET - CORRIDOR_HALF_AT_HORIZON) * t) * frame_w
    centre = frame_w / 2.0
    return centre - half, centre + half


def _overlap(a1, a2, b1, b2):
    return max(0.0, min(a2, b2) - max(a1, b1))


def assess(det, frame_w, frame_h):
    """Geometry and priority for one detection."""
    x1, y1, x2, y2 = [float(v) for v in det["box"]]
    conf = float(det.get("confidence") or 0.0)
    hazard_type = det.get("hazard_type") or "pothole"
    label = (det.get("label") or hazard_type)
    urgency = float(det.get("urgency") or 0.0)

    contact_row = y2
    left, right = corridor_bounds(frame_w, frame_h, contact_row)
    corridor_w = max(1e-6, right - left)

    inter = _overlap(x1, x2, left, right)
    corridor_overlap = inter / corridor_w        # how much corridor it covers
    box_in_corridor = inter / max(1e-6, x2 - x1)  # how much of it is in corridor

    # --- which side is it on -------------------------------------------
    # The zone is decided by position relative to the *centre of the camera
    # view*, which is what the user has to steer around, not by how much of the
    # corridor the box happens to overlap.
    #
    # Overlap alone was tried and is wrong at the bottom of the frame, where the
    # perspective corridor is at its widest: a large object hard against the
    # left edge still had most of its area inside the corridor, scored as
    # "centre", and was announced as "ahead, stop" when the correct instruction
    # was "on the left, move right".
    #
    # The rule is therefore the direct one. An object is in the walking path
    # when it straddles the centre line of the view -- that is precisely the
    # case where stepping aside is not possible without choosing a side.
    # Otherwise it lies to whichever side its own centre falls, and the
    # instruction is to move the other way.
    frame_centre = frame_w / 2.0
    centre_x = (x1 + x2) / 2.0
    straddles_centre = (x1 <= frame_centre <= x2)

    if straddles_centre:
        zone = "center"
    else:
        zone = "left" if centre_x < frame_centre else "right"

    severity = taxonomy.base_severity(hazard_type)

    # Confidence enters as a soft factor rather than a gate, so a very confident
    # detection of a mild hazard does not outrank a probable detection of a
    # dangerous one.
    conf_factor = max(0.0, min(1.0, (conf - 0.25) / 0.55))

    # Being in the corridor is what makes a hazard the user's problem. Something
    # entirely outside it is reported but heavily discounted.
    corridor_factor = 0.15 + 0.85 * max(0.0, min(1.0, corridor_overlap * 1.6))

    priority = severity * (0.35 + 0.65 * conf_factor) * (0.30 + 0.70 * urgency) \
        * corridor_factor

    # Blocking bonus. An object standing in the walking corridor is the user's
    # problem in a way that a more dangerous object beside the corridor is not:
    # they are going to walk into the first one and not the second. Without
    # this, a large pothole off to one side outranks a person standing directly
    # in the path, because a pothole carries the higher base severity -- and the
    # user is then told about the pothole while walking into the person.
    if zone == "center":
        priority *= 1.7
        if hazard_type in STOP_PREFERRED:
            # Classes that cannot be safely walked around get a further lift,
            # so a vehicle or an animal in the corridor is never displaced by a
            # surface defect elsewhere in frame.
            priority *= 1.25
    priority = min(1.0, priority)

    return {
        "box": [x1, y1, x2, y2],
        "label": label,
        "hazard_type": hazard_type,
        "confidence": conf,
        "urgency": urgency,
        "zone": zone,
        "corridor_overlap": round(corridor_overlap, 4),
        "corridor_left": round(left, 1),
        "corridor_right": round(right, 1),
        "in_corridor": inter > 0.0,
        "severity": round(severity, 3),
        "priority": round(priority, 4),
        "track_id": det.get("track_id"),
        "coasting": bool(det.get("coasting")),
    }


def _spoken(label, hazard_type):
    raw = str(label or hazard_type or "obstacle").lower()
    name = SPOKEN_NAME.get(raw, raw)
    return name[:1].upper() + name[1:]


def _corridor_coverage(assessments, frame_w, frame_h):
    """Fraction of the corridor covered by obstacles near the user.

    Measured at the bottom of the frame, where the corridor is widest and the
    hazards are closest, using the union of the intruding boxes rather than
    their sum, so two overlapping detections do not double-count.
    """
    row = frame_h * 0.92
    left, right = corridor_bounds(frame_w, frame_h, row)
    width = max(1e-6, right - left)

    spans = []
    for a in assessments:
        if a["urgency"] < STOP_URGENCY * 0.6:
            continue
        x1, _y1, x2, _y2 = a["box"]
        lo, hi = max(x1, left), min(x2, right)
        if hi > lo:
            spans.append((lo, hi))
    if not spans:
        return 0.0, (left, right)

    spans.sort()
    merged = [list(spans[0])]
    for lo, hi in spans[1:]:
        if lo <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], hi)
        else:
            merged.append([lo, hi])
    covered = sum(hi - lo for lo, hi in merged)
    return covered / width, (left, right)


def decide(detections, frame_w, frame_h, mirrored=False, memory_hint=None):
    """Choose one guidance action and the sentence that expresses it.

    `mirrored` says the user is looking at a mirrored preview (a front-facing
    or laptop camera), in which case image-left is the user's right. The flip is
    applied once, here, so that every consumer -- overlay, speech and Path
    Memory -- agrees about which side a hazard is on.

    `memory_hint` optionally carries the highest-priority relevant hazard from
    Path Memory, used only to break ties between live hazards of equal
    priority; it never creates guidance on its own, because a hazard in view
    outranks a hazard in memory.
    """
    usable = [d for d in (detections or [])
              if float(d.get("confidence") or 0.0) >= MIN_GUIDANCE_CONF]

    assessments = [assess(d, frame_w, frame_h) for d in usable]
    assessments.sort(key=lambda a: -a["priority"])

    result = {
        "command": CMD_CLEAR,
        "action": "clear",
        "speech_text": "Path clear",
        "hazard": None,
        "zone": None,
        "assessments": assessments,
        "corridor_coverage": 0.0,
        "reason": "no_detections",
        "mirrored": bool(mirrored),
    }

    if not assessments:
        return result

    coverage, (c_left, c_right) = _corridor_coverage(
        assessments, frame_w, frame_h)
    result["corridor_coverage"] = round(coverage, 3)

    top = assessments[0]
    zone = top["zone"]
    if mirrored and zone in ("left", "right"):
        zone = "right" if zone == "left" else "left"

    name = _spoken(top["label"], top["hazard_type"])
    result["hazard"] = {
        "label": top["label"],
        "spoken_name": name,
        "hazard_type": top["hazard_type"],
        "confidence": round(top["confidence"], 3),
        "severity": top["severity"],
        "priority": top["priority"],
        "urgency": round(top["urgency"], 3),
        "corridor_overlap": top["corridor_overlap"],
        "track_id": top.get("track_id"),
        "box": [int(v) for v in top["box"]],
    }
    result["zone"] = zone

    # --- the corridor is impassable -----------------------------------
    if coverage >= CORRIDOR_BLOCKED_FRACTION:
        result.update(command=CMD_STOP, action="stop",
                      speech_text="Path blocked. Stop.",
                      reason="corridor_blocked", zone="center")
        return result

    # --- something is in the walking corridor -------------------------
    if top["zone"] == "center":
        must_stop = (top["urgency"] >= STOP_URGENCY
                     or top["hazard_type"] in STOP_PREFERRED
                     or top["corridor_overlap"] >= BLOCKING_OVERLAP)
        if must_stop:
            result.update(command=CMD_STOP, action="stop",
                          speech_text="%s ahead. Stop." % name,
                          reason="corridor_obstacle", zone="center")
            return result

        # In the corridor but still distant: steer towards whichever side has
        # more room, rather than announcing a stop the user does not yet need.
        gap_left = top["box"][0] - c_left
        gap_right = c_right - top["box"][2]
        if gap_right >= gap_left:
            side, cmd, act = "right", CMD_RIGHT, "move_right"
        else:
            side, cmd, act = "left", CMD_LEFT, "move_left"
        if mirrored:
            side = "right" if side == "left" else "left"
            cmd = CMD_RIGHT if cmd == CMD_LEFT else CMD_LEFT
            act = "move_right" if act == "move_left" else "move_left"
        result.update(command=cmd, action=act,
                      speech_text="%s ahead. Move %s." % (name, side),
                      reason="corridor_obstacle_distant", zone="center")
        return result

    # --- the hazard is off to one side --------------------------------
    if top["in_corridor"] or top["urgency"] >= STOP_URGENCY * 0.7:
        # Intruding on the corridor edge, or close enough to matter: steer away.
        if zone == "left":
            cmd, act, move = CMD_RIGHT, "move_right", "right"
        else:
            cmd, act, move = CMD_LEFT, "move_left", "left"
        result.update(command=cmd, action=act,
                      speech_text="%s on the %s. Move %s."
                                  % (name, zone, move),
                      reason="side_obstacle")
        return result

    # --- present, but not on the walking path -------------------------
    result.update(command=CMD_PRESENT, action="present",
                  speech_text="%s on the %s." % (name, zone),
                  reason="off_path")
    return result


def semantic_key(decision):
    """A key that changes exactly when the situation meaningfully changes.

    The speech governor deduplicates on this. Keying on the sentence would
    re-announce whenever a word changed; keying on the legacy command alone
    would stay silent when a dog replaced a pothole in the same place. The
    tuple below changes when the action changes, when the kind of hazard
    changes, or when it moves to a different side -- and not otherwise.
    """
    hz = decision.get("hazard") or {}
    return "|".join([
        decision.get("action") or "clear",
        str(hz.get("hazard_type") or ""),
        str(decision.get("zone") or ""),
    ])
