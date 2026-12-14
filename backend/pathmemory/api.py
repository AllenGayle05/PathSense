"""HTTP surface for Path Memory.

Every route lives under `/api/memory`, a namespace that did not previously
exist, so no existing endpoint changes shape or behaviour. The live detection
path is deliberately *not* here: it is an extension of the existing `/detect`
endpoint in backend/app.py, because splitting it would mean two round trips per
frame on a channel whose latency this project has spent considerable effort
measuring.
"""
import csv
import io
import time

from fastapi import APIRouter, Body, Query
from fastapi.responses import JSONResponse, StreamingResponse

from . import evidence, relevance, taxonomy
from .geo import bbox_of_radius


def build_router(get_service):
    """Construct the router.

    `get_service` is a callable returning the PathMemoryService, so the router
    can be created before the service exists and stays testable with a stub.
    """
    router = APIRouter(prefix="/api/memory", tags=["path-memory"])

    def _svc():
        svc = get_service()
        if svc is None:
            raise RuntimeError("Path Memory service is not available")
        return svc

    # -- read ---------------------------------------------------------------
    @router.get("/hazards")
    def list_hazards(
        lat: float = Query(None), lon: float = Query(None),
        radius: float = Query(None, description="metres; requires lat and lon"),
        status: str = Query(None, description="comma-separated status filter"),
        hazard_type: str = Query(None, description="comma-separated type filter"),
        q: str = Query(None, description="free-text search"),
        bbox: str = Query(None, description="min_lat,min_lon,max_lat,max_lon"),
        order: str = Query("last_seen"),
        include_expired: bool = Query(True),
        limit: int = Query(200, ge=1, le=2000),
        offset: int = Query(0, ge=0),
    ):
        """Hazards, either near a fix or filtered across the whole memory."""
        try:
            svc = _svc()
            statuses = [s.strip() for s in status.split(",")] if status else None
            types = [t.strip() for t in hazard_type.split(",")] if hazard_type else None

            if lat is not None and lon is not None and radius:
                rows = svc.store.hazards_near(
                    lat, lon, float(radius),
                    include_expired=include_expired,
                    hazard_types=types, limit=limit)
                if statuses:
                    rows = [h for h in rows if h["status"] in statuses]
                total = len(rows)
            else:
                box = None
                if bbox:
                    parts = [float(p) for p in bbox.split(",")]
                    if len(parts) == 4:
                        box = (parts[0], parts[2], parts[1], parts[3])
                rows, total = svc.store.list_hazards(
                    status=statuses, hazard_type=types, search=q, bbox=box,
                    order=order, limit=limit, offset=offset,
                    include_expired=include_expired)

            return {"hazards": [_public(h) for h in rows],
                    "total": total, "limit": limit, "offset": offset}
        except Exception as exc:
            return JSONResponse(status_code=500, content={"error": str(exc)})

    @router.get("/hazards/{hazard_id}")
    def hazard_detail(hazard_id: str, history: int = Query(50, ge=0, le=200)):
        """One hazard and its observation history."""
        try:
            svc = _svc()
            h = svc.store.get(hazard_id, with_history=history > 0,
                              history_limit=history)
            if h is None:
                return JSONResponse(status_code=404,
                                    content={"error": "hazard not found"})
            payload = _public(h)
            payload["history"] = [_public_obs(o) for o in h.get("history", [])]
            payload["timeline"] = _timeline(h, payload["history"])
            return payload
        except Exception as exc:
            return JSONResponse(status_code=500, content={"error": str(exc)})

    @router.get("/events")
    def recent_events(limit: int = 60):
        """Lifecycle feed: what memory has been learning, most recent first."""
        svc = get_service()
        if svc is None:
            return JSONResponse(status_code=503,
                                content={"error": "path memory unavailable"})
        return {"events": svc.store.recent_events(limit=max(1, min(int(limit), 300)))}

    @router.get("/stats")
    def stats():
        """Aggregate statistics. Every value is computed from the database."""
        try:
            svc = _svc()
            s = svc.store.stats()
            s["active_sessions"] = len(svc.sessions)
            s["taxonomy_size"] = len(taxonomy.HAZARD_TYPES)
            return s
        except Exception as exc:
            return JSONResponse(status_code=500, content={"error": str(exc)})

    @router.get("/config")
    def config():
        """Every tunable parameter, for reproducibility."""
        try:
            return _svc().config()
        except Exception as exc:
            return JSONResponse(status_code=500, content={"error": str(exc)})

    # -- relevance ----------------------------------------------------------
    @router.post("/query")
    def query(payload: dict = Body(...)):
        """Which remembered hazards are relevant to a position and heading.

        Read-only. Used by the client when location is on but the camera is
        off, and by the evaluation harness.
        """
        try:
            svc = _svc()
            lat = payload.get("lat")
            lon = payload.get("lon")
            if lat is None or lon is None:
                return JSONResponse(status_code=400,
                                    content={"error": "lat and lon are required"})
            return svc.query_relevant(
                float(lat), float(lon),
                heading=_opt_float(payload.get("heading")),
                speed=_opt_float(payload.get("speed")),
                accuracy=_opt_float(payload.get("accuracy")),
                radius_m=float(payload.get("radius") or 100.0),
                tau_ms=_opt_float(payload.get("tau_ms")))
        except Exception as exc:
            return JSONResponse(status_code=500, content={"error": str(exc)})

    @router.post("/observe")
    def observe(payload: dict = Body(...)):
        """Submit pre-computed detections for one frame.

        The live path uses `/detect`, which runs the detector and calls the
        same pipeline in one round trip. This route exists for the evaluation
        harness and for the uploaded-video path, where detections already
        exist and re-running inference would be wasteful.
        """
        try:
            svc = _svc()
            session_id = payload.get("session_id")
            if not session_id:
                return JSONResponse(status_code=400,
                                    content={"error": "session_id is required"})
            return svc.observe_frame(
                session_id,
                payload.get("detections") or [],
                int(payload.get("frame_width") or 640),
                int(payload.get("frame_height") or 480),
                gps=payload.get("gps"),
                source=payload.get("source") or "live",
                tau_ms=_opt_float(payload.get("tau_ms")))
        except Exception as exc:
            return JSONResponse(status_code=500, content={"error": str(exc)})

    @router.post("/session/{session_id}/end")
    def end_session(session_id: str, payload: dict = Body(default={})):
        """Flush a walking session, committing any tracks still in flight."""
        try:
            svc = _svc()
            return svc.end_session(
                session_id,
                frame_w=int((payload or {}).get("frame_width") or 640),
                frame_h=int((payload or {}).get("frame_height") or 480),
                source=(payload or {}).get("source") or "live")
        except Exception as exc:
            return JSONResponse(status_code=500, content={"error": str(exc)})

    # -- write / correction -------------------------------------------------
    @router.post("/hazards/{hazard_id}/confirm")
    def confirm(hazard_id: str):
        """User states the hazard is still there."""
        try:
            h = _svc().store.apply_user_feedback(hazard_id, present=True)
            if h is None:
                return JSONResponse(status_code=404,
                                    content={"error": "hazard not found"})
            return _public(h)
        except Exception as exc:
            return JSONResponse(status_code=500, content={"error": str(exc)})

    @router.post("/hazards/{hazard_id}/dismiss")
    def dismiss(hazard_id: str):
        """User states the hazard is gone.

        Strong negative evidence rather than a deletion, so that the record can
        recover if the hazard is seen again -- a repaired pothole that reopens
        is a real event, and discarding the history would lose it.
        """
        try:
            h = _svc().store.apply_user_feedback(hazard_id, present=False)
            if h is None:
                return JSONResponse(status_code=404,
                                    content={"error": "hazard not found"})
            return _public(h)
        except Exception as exc:
            return JSONResponse(status_code=500, content={"error": str(exc)})

    @router.delete("/hazards/{hazard_id}")
    def delete(hazard_id: str):
        """Permanently remove a hazard and its history."""
        try:
            ok = _svc().store.delete(hazard_id)
            if not ok:
                return JSONResponse(status_code=404,
                                    content={"error": "hazard not found"})
            return {"deleted": True, "id": hazard_id}
        except Exception as exc:
            return JSONResponse(status_code=500, content={"error": str(exc)})

    @router.post("/maintenance")
    def maintenance(gc: bool = Query(False), lat: float = Query(None),
                    lon: float = Query(None)):
        """Apply decay, optionally consolidate near a fix and collect expired rows."""
        try:
            return _svc().maintain(gc=gc, lat=lat, lon=lon)
        except Exception as exc:
            return JSONResponse(status_code=500, content={"error": str(exc)})

    # -- export -------------------------------------------------------------
    @router.get("/export")
    def export(fmt: str = Query("csv", pattern="^(csv|json)$"),
               status: str = Query(None),
               lat: float = Query(None), lon: float = Query(None),
               radius: float = Query(None)):
        """Export remembered hazards, for Civic Connect and for analysis."""
        try:
            svc = _svc()
            statuses = [s.strip() for s in status.split(",")] if status else None
            if lat is not None and lon is not None and radius:
                rows = svc.store.hazards_near(lat, lon, float(radius),
                                              include_expired=True, limit=5000)
                if statuses:
                    rows = [h for h in rows if h["status"] in statuses]
            else:
                rows, _ = svc.store.list_hazards(status=statuses, limit=5000)

            if fmt == "json":
                return {"hazards": [_public(h) for h in rows],
                        "count": len(rows),
                        "exported_at": time.time()}

            cols = ["id", "hazard_type", "label", "persistence", "lat", "lon",
                    "position_uncertainty_m", "status", "confidence",
                    "severity", "observations", "visits", "confirmations",
                    "misses", "first_seen_iso", "last_seen_iso",
                    "announcements", "source"]
            buf = io.StringIO()
            w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            for h in rows:
                p = _public(h)
                w.writerow({c: p.get(c) for c in cols})
            buf.seek(0)
            return StreamingResponse(
                iter([buf.getvalue()]), media_type="text/csv",
                headers={"Content-Disposition":
                         "attachment; filename=path_memory_hazards.csv"})
        except Exception as exc:
            return JSONResponse(status_code=500, content={"error": str(exc)})

    @router.get("/taxonomy")
    def get_taxonomy():
        return {"types": taxonomy.public_taxonomy(),
                "statuses": [evidence.STATUS_PROVISIONAL, evidence.STATUS_ACTIVE,
                             evidence.STATUS_AGING, evidence.STATUS_EXPIRED]}

    @router.get("/sessions")
    def sessions():
        """Active walking sessions. Diagnostic; holds no persisted data."""
        try:
            return {"sessions": [s.summary() for s in _svc().sessions.active()]}
        except Exception as exc:
            return JSONResponse(status_code=500, content={"error": str(exc)})

    return router


# ---------------------------------------------------------------------------
# Serialisation
# ---------------------------------------------------------------------------
def _opt_float(v):
    if v is None or v == "":
        return None
    try:
        f = float(v)
        return None if f != f else f          # reject NaN
    except (TypeError, ValueError):
        return None


def _iso(ts):
    if not ts:
        return None
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(float(ts)))


def _public(h):
    """Hazard row -> API shape.

    Confidence is exposed as a probability rather than log-odds: the internal
    representation is additive and unbounded, which is right for the update
    rules and wrong for a user interface.
    """
    ht = h.get("hazard_type")
    p = h.get("p_exists")
    if p is None:
        p = evidence.prob(h.get("log_odds", 0.0))
    var = float(h.get("pos_var_m2") or 9.0)
    return {
        "id": h.get("id"),
        "hazard_type": ht,
        "label": taxonomy.label(ht),
        "phrase": taxonomy.phrase(ht),
        "persistence": h.get("persistence") or taxonomy.spec(ht)["persistence"],
        "group": taxonomy.spec(ht)["group"],
        "lat": h.get("lat"),
        "lon": h.get("lon"),
        "position_uncertainty_m": round(var ** 0.5, 2),
        "status": h.get("status"),
        "confidence": round(float(p), 4),
        "confidence_pct": round(float(p) * 100.0, 1),
        "log_odds": round(float(h.get("log_odds") or 0.0), 4),
        "severity": round(float(h.get("severity") or 0.0), 3),
        "severity_band": _severity_band(h.get("severity")),
        "observations": int(h.get("observations") or 0),
        "confirmations": int(h.get("confirmations") or 0),
        "visits": int(h.get("visits") or 0),
        "misses": int(h.get("misses") or 0),
        "encounter_rate": round(float(h.get("encounter_rate") or 0.0), 3),
        "first_seen": h.get("first_seen"),
        "last_seen": h.get("last_seen"),
        "last_checked": h.get("last_checked"),
        "first_seen_iso": _iso(h.get("first_seen")),
        "last_seen_iso": _iso(h.get("last_seen")),
        "age_days": (round(float(h.get("age_s") or 0.0) / 86400.0, 2)
                     if h.get("age_s") is not None else None),
        "announcements": int(h.get("announcements") or 0),
        "last_announced": h.get("last_announced"),
        "source": h.get("source"),
        "distance_m": (round(float(h["distance_m"]), 1)
                       if h.get("distance_m") is not None else None),
        "half_life_days": taxonomy.spec(ht)["half_life_days"],
    }


def _severity_band(sev):
    s = float(sev or 0.0)
    if s >= 0.7:
        return "high"
    if s >= 0.45:
        return "medium"
    return "low"


def _public_obs(o):
    return {
        "obs_id": o.get("obs_id"),
        "ts": o.get("ts"),
        "ts_iso": _iso(o.get("ts")),
        "kind": o.get("kind"),
        "detector_confidence": (round(float(o["det_conf"]), 3)
                               if o.get("det_conf") is not None else None),
        "track_len": o.get("track_len"),
        "urgency": o.get("urgency"),
        "range_m": (round(float(o["range_m"]), 2)
                    if o.get("range_m") is not None else None),
        "gps_accuracy_m": o.get("gps_accuracy_m"),
        "quality": (round(float(o["quality"]), 3)
                    if o.get("quality") is not None else None),
        "llr": (round(float(o["llr"]), 3) if o.get("llr") is not None else None),
        "confidence_after": round(float(o.get("p_after") or 0.0), 4),
        "association_score": (round(float(o["assoc_score"]), 2)
                              if o.get("assoc_score") is not None else None),
        "association_d2": (round(float(o["assoc_d2"]), 2)
                           if o.get("assoc_d2") is not None else None),
        "source": o.get("source"),
    }


def _timeline(hazard, history):
    """Compact belief trajectory for the detail view, oldest first."""
    pts = [{"ts": o["ts"], "ts_iso": o["ts_iso"], "kind": o["kind"],
            "confidence": o["confidence_after"]}
           for o in reversed(history) if o.get("ts")]
    return pts
