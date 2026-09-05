"""Path Memory: persistent, evidence-weighted spatial memory of road hazards.

The package is layered so that every algorithmic claim can be tested without a
database, a camera or a network:

    geo.py          geodesy and the geohash spatial index
    taxonomy.py     what is remembered, and whether it has a persistent identity
    localise.py     a detection box plus a fix -> a position with a covariance
    tracker.py      frames -> tracks, so one hazard yields one observation
    association.py  is this sighting a hazard already remembered?
    evidence.py     how belief in a hazard grows, decays and expires
    relevance.py    is a remembered hazard on the path being walked, and when
    store.py        SQLite persistence with a geohash index
    session.py      per-walk state; in memory only, never persisted
    service.py      the pipeline that connects them
    api.py          FastAPI routes under /api/memory
"""
from .service import PathMemoryService

__all__ = ["PathMemoryService"]
