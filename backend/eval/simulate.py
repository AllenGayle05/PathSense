"""A controlled walking simulator, for experiments that need ground truth.

Path Memory makes claims that cannot be scored on recorded video alone. Whether
two sightings a week apart are the same pothole is a question about the world,
not about the frames, and answering it requires knowing where the potholes
actually are. Field data with surveyed hazard positions and repeated traversals
does not exist for this project, so the association, re-identification and
memory-confidence experiments are run against a simulator whose ground truth is
known by construction.

**This is labelled as simulation everywhere it is used, and it is not the whole
evaluation.** Detection and tracking are measured on the real clip in
`backend/videos/`, on real inference, by `eval_tracker.py`. The simulator exists
to isolate the layers above the detector, which is exactly the situation in
which simulation is the standard and honest instrument: the alternative is not
better data, it is an unfalsifiable claim.

What is modelled, and why each matters:

    GPS error       a correlated random walk plus white noise, not white noise
                    alone. Consumer GNSS error is strongly autocorrelated -- a
                    fix is wrong in nearly the same direction for tens of
                    seconds -- and that is precisely what breaks naive radius
                    association on a revisit. Modelling it as independent noise
                    would make the problem far easier than it is and would
                    flatter the method under test.

    detector recall an observation is missed with some probability, so the
                    negative-evidence path is exercised.

    false positives spurious detections at plausible positions, so association
                    is not scored in a world where every sighting is real.

    range error     the monocular range estimate is biased and noisy, per
                    localise.py.
"""
import math
import random

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pathmemory.geo import (haversine_m, offset_to_latlon, project_range_bearing)

# Minimum along-road separation between distinct ground-truth hazards, metres.
MIN_SEPARATION_M = 8.0


class GpsErrorModel:
    """Consumer GNSS positional error, decomposed by timescale.

    A single noise term cannot represent GNSS error honestly, because the error
    lives on three very different timescales and the association problem is
    shaped by which of them dominates:

        VISIT BIAS      satellite geometry and ionospheric/tropospheric delay.
                        These change over many minutes to hours, so across a
                        three-minute walk they are effectively a constant
                        offset -- and they are redrawn by the time the user
                        returns the next day. This is the component that makes
                        cross-visit association hard, and the component that a
                        constellation alignment can actually remove.

        MULTIPATH       reflections off buildings and vehicles, varying as the
                        user moves past them. Modelled as an Ornstein-Uhlenbeck
                        process with a ~30 s correlation time.

        RECEIVER NOISE  fast, effectively independent between fixes.

    Collapsing these into one white or one OU term -- which the first version of
    this simulator did -- makes the shared component vanish and understates the
    difficulty of revisit association while simultaneously making alignment look
    useless. Both errors point the same way: model the timescales separately.
    """

    def __init__(self, rng, visit_bias_m=5.0, multipath_m=2.5, tau_s=30.0,
                 white_m=1.5):
        self.rng = rng
        self.visit_sigma = visit_bias_m
        self.multipath_sigma = multipath_m
        self.tau = tau_s
        self.white = white_m
        self.bias_e = self.bias_n = 0.0
        self.mp_e = self.mp_n = 0.0
        self.reset()

    def reset(self):
        """Begin a new visit: a fresh satellite geometry, hence a fresh bias."""
        self.bias_e = self.rng.gauss(0.0, self.visit_sigma)
        self.bias_n = self.rng.gauss(0.0, self.visit_sigma)
        self.mp_e = self.rng.gauss(0.0, self.multipath_sigma)
        self.mp_n = self.rng.gauss(0.0, self.multipath_sigma)

    def step(self, dt=1.0):
        a = math.exp(-dt / max(1e-6, self.tau))
        drive = self.multipath_sigma * math.sqrt(max(1e-9, 1.0 - a * a))
        self.mp_e = a * self.mp_e + self.rng.gauss(0.0, drive)
        self.mp_n = a * self.mp_n + self.rng.gauss(0.0, drive)
        return (self.bias_e + self.mp_e + self.rng.gauss(0.0, self.white),
                self.bias_n + self.mp_n + self.rng.gauss(0.0, self.white))

    @property
    def reported_accuracy_m(self):
        """What a phone would report: an optimistic 68 % radius."""
        total = math.sqrt(self.visit_sigma ** 2 + self.multipath_sigma ** 2
                          + self.white ** 2)
        return round(max(3.0, total * 0.85), 1)


class Scenario:
    """A straight road with hazards beside and on it, and a parallel road.

    The parallel road is not decoration. It is the control that separates
    "hazard is near the user" from "hazard is on the path the user is walking",
    which is the distinction the relevance rule claims to make. Without it the
    corridor test cannot be shown to do anything a radius does not.
    """

    def __init__(self, origin=(12.90000, 77.60000), seed=7,
                 length_m=300.0, bearing=45.0, n_hazards=14,
                 parallel_offset_m=25.0, n_parallel=8):
        self.rng = random.Random(seed)
        self.origin = origin
        self.bearing = bearing
        self.length_m = length_m
        self.hazards = []

        types = ["pothole"] * 9 + ["debris", "barrier", "pole",
                                   "street_furniture", "pothole"]

        # Distinct hazards are placed at least MIN_SEPARATION_M apart along the
        # road. Two potholes 30 cm apart are not two potholes, and demanding
        # that a system with metre-scale positional error tell them apart would
        # be scoring it against a resolution limit rather than against a
        # design. The separation used here is stated in the results.
        placed_along = []
        for i in range(n_hazards):
            along = None
            for _attempt in range(200):
                cand = self.rng.uniform(15.0, length_m - 15.0)
                if all(abs(cand - a) >= MIN_SEPARATION_M for a in placed_along):
                    along = cand
                    break
            if along is None:
                continue
            placed_along.append(along)
            cross = self.rng.gauss(0.0, 0.8)          # on or beside the path
            lat, lon = self._place(along, cross)
            self.hazards.append({
                "gt_id": "H%02d" % i,
                "hazard_type": types[i % len(types)],
                "lat": lat, "lon": lon,
                "along": along, "cross": cross,
                "on_path": abs(cross) <= 1.5,
                # Whether a walker on this road could ever detect it. The
                # parallel-road hazards below cannot be, and scoring coverage
                # against physically unobservable hazards would understate it
                # for reasons unrelated to the method under test.
                "observable": True,
                "present": True,
            })

        # hazards on a parallel road: near in metres, never on the walking line
        for i in range(n_parallel):
            along = self.rng.uniform(10.0, length_m - 10.0)
            cross = parallel_offset_m + self.rng.gauss(0.0, 1.5)
            lat, lon = self._place(along, cross)
            self.hazards.append({
                "gt_id": "P%02d" % i,
                "hazard_type": "pothole",
                "lat": lat, "lon": lon,
                "along": along, "cross": cross,
                "on_path": False,
                "observable": False,
                "present": True,
            })

    def _place(self, along_m, cross_m):
        theta = math.radians(self.bearing)
        east = along_m * math.sin(theta) + cross_m * math.cos(theta)
        north = along_m * math.cos(theta) - cross_m * math.sin(theta)
        return offset_to_latlon(self.origin[0], self.origin[1], east, north)

    def user_position(self, along_m):
        return self._place(along_m, 0.0)

    def repair(self, gt_id):
        """Mark a hazard as physically removed, for the expiry experiment."""
        for h in self.hazards:
            if h["gt_id"] == gt_id:
                h["present"] = False
                return True
        return False


class WalkSimulator:
    """Generates the observation stream of one traversal of a Scenario."""

    def __init__(self, scenario, rng=None, recall=0.75, fp_rate=0.012,
                 speed_mps=1.35, step_s=1.0, detect_range_m=10.0,
                 fov_half_deg=32.5, gps=None):
        self.sc = scenario
        self.rng = rng or scenario.rng
        self.recall = recall
        self.fp_rate = fp_rate
        self.speed = speed_mps
        self.step_s = step_s
        self.detect_range = detect_range_m
        self.fov_half = fov_half_deg
        self.gps = gps or GpsErrorModel(self.rng)

    def walk(self, t0=0.0, track_len_range=(4, 12)):
        """One traversal.

        Yields per-step dicts of the form the service consumes: a noisy fix and
        a list of track-level observations, each already localised the way the
        live pipeline localises them. Each real hazard produces at most one
        observation per traversal, which is what the tracker guarantees on the
        live path.
        """
        self.gps.reset()
        steps = []
        seen_this_walk = set()
        t = t0
        along = 0.0

        while along < self.sc.length_m:
            true_lat, true_lon = self.sc.user_position(along)
            de, dn = self.gps.step(self.step_s)
            fix_lat, fix_lon = offset_to_latlon(true_lat, true_lon, de, dn)

            observations = []
            for h in self.sc.hazards:
                if not h["present"]:
                    continue
                if h["gt_id"] in seen_this_walk:
                    continue

                d_along = h["along"] - along
                d_cross = h["cross"]
                rng_m = math.hypot(d_along, d_cross)
                if d_along <= 0.5 or rng_m > self.detect_range:
                    continue
                az = math.degrees(math.atan2(d_cross, d_along))
                if abs(az) > self.fov_half:
                    continue

                if self.rng.random() > self.recall:
                    continue

                seen_this_walk.add(h["gt_id"])
                observations.append(
                    self._make_observation(h["hazard_type"], rng_m, az,
                                           fix_lat, fix_lon, track_len_range,
                                           gt_id=h["gt_id"]))

            if self.rng.random() < self.fp_rate:
                rng_m = self.rng.uniform(2.0, self.detect_range)
                az = self.rng.uniform(-self.fov_half, self.fov_half)
                observations.append(
                    self._make_observation("pothole", rng_m, az, fix_lat,
                                           fix_lon, (2, 5), gt_id=None,
                                           conf_range=(0.36, 0.55)))

            steps.append({
                "t": t,
                "true_lat": true_lat, "true_lon": true_lon,
                "lat": fix_lat, "lon": fix_lon,
                "accuracy": self.gps.reported_accuracy_m,
                "heading": self.sc.bearing,
                "speed": self.speed,
                "along": along,
                "observations": observations,
            })

            along += self.speed * self.step_s
            t += self.step_s

        return steps

    def _make_observation(self, hazard_type, true_range, az_deg, fix_lat,
                          fix_lon, track_len_range, gt_id,
                          conf_range=(0.45, 0.92)):
        """Localise one sighting exactly as the live pipeline would.

        The range carries the same proportional error the real estimator has,
        so association is scored against realistically vague positions rather
        than against surveyed ones.
        """
        from pathmemory import evidence, localise

        est_range = max(0.8, true_range * self.rng.gauss(1.0, 0.25))
        est_bearing = (self.sc.bearing + az_deg
                       + self.rng.gauss(0.0, 8.0)) % 360.0
        lat, lon = project_range_bearing(fix_lat, fix_lon, est_range, est_bearing)

        acc = self.gps.reported_accuracy_m
        range_sigma = (localise.RANGE_SIGMA_FRAC * est_range
                       + localise.RANGE_SIGMA_FLOOR_M)
        lateral_sigma = est_range * math.sin(
            math.radians(localise.BEARING_SIGMA_DEG))
        pos_var = acc ** 2 + range_sigma ** 2 + lateral_sigma ** 2

        conf = self.rng.uniform(*conf_range)
        track_len = self.rng.randint(*track_len_range)
        scale = max(1e-4, 0.05 / max(1.0, est_range) * self.rng.gauss(1.0, 0.2))
        urgency = max(0.0, min(1.0, 1.0 - est_range / 12.0))

        return {
            "gt_id": gt_id,
            "hazard_type": hazard_type,
            "lat": lat, "lon": lon,
            "pos_var_m2": pos_var,
            "range_m": est_range,
            "confidence": conf,
            "track_len": track_len,
            "scale": scale,
            "urgency": urgency,
            "gps_accuracy_m": acc,
            "quality": evidence.observation_quality(conf, track_len, acc,
                                                    est_range),
            "source": "sim",
        }


def radius_baseline_associate(observations, hazards, radius_m=10.0):
    """The obvious alternative, implemented so it can be beaten fairly.

    Greedy nearest-neighbour within a fixed radius, matching on hazard type.
    This is what a system does when it treats hazard memory as a database
    lookup rather than as a data-association problem, and it is the baseline
    the association experiment reports against.
    """
    matches = []
    unmatched = []
    taken = set()
    for i, obs in enumerate(observations):
        best_j, best_d = None, radius_m
        for j, h in enumerate(hazards):
            if j in taken:
                continue
            if h["hazard_type"] != obs["hazard_type"]:
                continue
            d = haversine_m(obs["lat"], obs["lon"], h["lat"], h["lon"])
            if d < best_d:
                best_j, best_d = j, d
        if best_j is None:
            unmatched.append(i)
        else:
            taken.add(best_j)
            matches.append((i, best_j, -best_d, best_d))
    return matches, unmatched
