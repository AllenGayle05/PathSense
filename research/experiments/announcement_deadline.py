"""Does the utterance itself consume the lead time?

PathSense's relevance layer already computes, for every remembered hazard,

    deadline_s = TTE - tau/1000 - REACTION_MARGIN_S

that is, the latest moment an utterance may *start* if it is to *finish* with
enough margin for the user to act. This script measures the consequence of that
rule against the real database through the public query API: how much lead
distance each output encoding costs, and therefore which hazards are
announceable at all.

The measured utterance durations come from the project's own audio work
(`research/results/` / `tau_encoding.json`): a rendered sentence is 1631 ms, a
single word 1302 ms, a non-speech earcon 167 ms.

Nothing is modified. Every value is read back from the deployed relevance code.

    python research/experiments/announcement_deadline.py
"""

import json
import math
import sys
from datetime import datetime
from pathlib import Path

import requests

REPO = Path(__file__).resolve().parents[2]
BASE = "http://127.0.0.1:8000"
OUT = REPO / "research" / "results"

# Measured on this project's own renders; see tau_encoding.json (85 renders).
TAUS = [("earcon", 167.0), ("word", 1302.0), ("sentence", 1631.1)]
SPEEDS = [0.8, 1.3, 1.8]              # slow / normal / brisk walking, m/s
DISTANCES = [3, 4, 5, 6, 8, 10, 15, 20, 25, 30, 35, 40]
SITES = [20, 21, 22, 23, 24, 25]


def m_to_deg_lat(m):
    return m / 111_320.0


def m_to_deg_lon(m, lat):
    return m / (111_320.0 * math.cos(math.radians(lat)))


def offset(lat, lon, heading_deg, metres):
    th = math.radians(heading_deg)
    return (lat + m_to_deg_lat(metres * math.cos(th)),
            lon + m_to_deg_lon(metres * math.sin(th), lat))


def confirmed_hazards():
    out = []
    for n in SITES:
        lat0 = 12.9500 + 0.01 * (n - 1)
        r = requests.get(BASE + "/api/memory/hazards",
                         params={"lat": lat0, "lon": 77.6000, "radius": 400,
                                 "limit": 200}, timeout=60)
        r.raise_for_status()
        for h in r.json().get("hazards", []):
            if h["status"] == "active" and h["visits"] >= 2:
                out.append({"site": n, "id": h["id"], "lat": h["lat"], "lon": h["lon"]})
    return out


def query(lat, lon, heading, speed, tau_ms):
    r = requests.post(BASE + "/api/memory/query",
                      json={"lat": lat, "lon": lon, "heading": heading,
                            "speed": speed, "accuracy": 8.0, "radius": 150,
                            "tau_ms": tau_ms}, timeout=60)
    r.raise_for_status()
    return r.json()


def main():
    cfg = requests.get(BASE + "/api/memory/config", timeout=60).json()
    rel = cfg["relevance"]
    haz = confirmed_hazards()
    # One confirmed hazard per site keeps the sweep tractable (each hazard costs
    # len(DISTANCES) x len(SPEEDS) x len(TAUS) queries) while still covering all
    # six route geometries.
    seen, sampled = set(), []
    for h in haz:
        if h["site"] not in seen:
            seen.add(h["site"]); sampled.append(h)
    haz = sampled
    if not haz:
        print("no confirmed hazards at the experiment sites; run memory_benefit first")
        return 2
    print("confirmed hazards: %d across %d sites" % (haz and len(haz), len(SITES)))

    # heading per site matches how the route was learned
    HEADINGS = {20: 90.0, 21: 45.0, 22: 135.0, 23: 0.0, 24: 270.0, 25: 180.0}

    rows = []
    for h in haz:
        head = HEADINGS[h["site"]]
        back = (head + 180.0) % 360.0
        for d in DISTANCES:
            lat, lon = offset(h["lat"], h["lon"], back, float(d))
            for speed in SPEEDS:
                for name, tau in TAUS:
                    q = query(lat, lon, head, speed, tau)
                    hit = next((c for c in (q.get("relevant") or [])
                                if c["id"] == h["id"]), None)
                    rows.append({
                        "hazard_id": h["id"], "site": h["site"],
                        "approach_m": d, "speed_mps": speed,
                        "encoding": name, "tau_ms": tau,
                        "retrieved": hit is not None,
                        "tte_s": hit["tte_s"] if hit else None,
                        "deadline_s": hit["deadline_s"] if hit else None,
                        "feasible": bool(hit and hit["deadline_s"] is not None
                                         and hit["deadline_s"] > 0),
                        "rejected_by_reason": q.get("rejected_by_reason"),
                    })

    # ---- summarise: the feasibility floor per encoding
    summary = {}
    for name, tau in TAUS:
        per_speed = {}
        for speed in SPEEDS:
            sub = [r for r in rows if r["encoding"] == name and r["speed_mps"] == speed]
            feas = [r["approach_m"] for r in sub if r["feasible"]]
            retr = [r["approach_m"] for r in sub if r["retrieved"]]
            # theoretical floor implied by the rule itself
            floor = speed * (tau / 1000.0 + rel["reaction_margin_s"])
            per_speed[str(speed)] = {
                "min_feasible_approach_m": min(feas) if feas else None,
                "max_feasible_approach_m": max(feas) if feas else None,
                "min_retrieved_approach_m": min(retr) if retr else None,
                "feasible_trials": len(feas), "trials": len(sub),
                "feasible_fraction": round(len(feas) / len(sub), 4) if sub else None,
                "implied_floor_m_v_times_tau_plus_margin": round(floor, 2),
            }
        summary[name] = {"tau_ms": tau, "by_speed": per_speed}

    res = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "evaluation": "controlled indoor replay; scripted coordinates; "
                      "source=stationary_test; NOT field validation",
        "relevance_config_from_running_system": {
            "reaction_margin_s": rel["reaction_margin_s"],
            "max_tte_s": rel["max_tte_s"], "min_tte_s": rel["min_tte_s"],
            "horizon_m": rel["horizon_m"],
            "effective_range_at_walking_pace_m": rel.get("effective_range_at_walking_pace_m"),
        },
        "hazards": len(haz), "trials": len(rows),
        "summary": summary, "rows": rows,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "announcement_deadline.json").write_text(json.dumps(res, indent=2),
                                                    encoding="utf-8")

    print("\n" + "=" * 74)
    print("ANNOUNCEMENT DEADLINE  -  how much lead distance the utterance costs")
    print("=" * 74)
    print("  reaction margin %.1f s   max TTE %.0f s   effective range %.1f m"
          % (rel["reaction_margin_s"], rel["max_tte_s"],
             rel.get("effective_range_at_walking_pace_m") or 0))
    print("\n  %-9s %-7s %-9s %-11s %-11s %s"
          % ("encoding", "tau ms", "speed", "floor (m)", "min feas.", "feasible"))
    for name, tau in TAUS:
        for speed in SPEEDS:
            s = summary[name]["by_speed"][str(speed)]
            print("  %-9s %-7.0f %-9.1f %-11.2f %-11s %d/%d"
                  % (name, tau, speed,
                     s["implied_floor_m_v_times_tau_plus_margin"],
                     s["min_feasible_approach_m"] if s["min_feasible_approach_m"] is not None else "-",
                     s["feasible_trials"], s["trials"]))
    print("\n  wrote research/results/announcement_deadline.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
