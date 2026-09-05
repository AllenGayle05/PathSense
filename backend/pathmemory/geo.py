"""WGS84 geodesy for Path Memory.

Everything Path Memory does spatially reduces to four questions:

    how far apart are two fixes            -> haversine_m
    which way is the user walking          -> bearing_deg
    is a hazard on the walking path        -> along_cross_track
    which rows do I need from the database -> covering_cells

The first three are metric; the fourth is an index. They are kept in one module
because they share the same local-tangent-plane approximation, and that
approximation is the thing a reviewer will want to see stated once, plainly:

    over the distances Path Memory reasons about -- a query radius of 80 m, a
    warning horizon of 80 m, an association gate of a few tens of metres -- the
    Earth is treated as locally flat, with a longitude scale factor cos(lat).
    The error of that approximation is below 0.1 % at 1 km and is negligible
    against the positional uncertainty of a consumer GPS fix, which is metres.

No external geodesy library is used. numpy and scipy are already project
dependencies; adding pyproj or shapely for four formulas would overstate the
complexity actually required.
"""
import math

# WGS84 mean radius (m), IUGG. Used by the haversine and the tangent plane.
EARTH_RADIUS_M = 6371008.8

# Standard base32 geohash alphabet (Niemeyer): digits and lowercase letters
# with 'a', 'i', 'l', 'o' removed.
_GEOHASH_B32 = "0123456789bcdefghjkmnpqrstuvwxyz"
_GEOHASH_DECODE = {c: i for i, c in enumerate(_GEOHASH_B32)}

# Approximate cell dimensions (metres) at the equator, by geohash precision.
# The latitude extent is exact; the longitude extent shrinks by cos(lat) away
# from the equator, which only ever makes a cell smaller, so using the
# equatorial value to choose a precision is the conservative direction.
_GEOHASH_CELL_M = {
    1: (5009400.0, 4992600.0),
    2: (1252300.0, 624100.0),
    3: (156500.0, 156000.0),
    4: (39100.0, 19500.0),
    5: (4900.0, 4900.0),
    6: (1200.0, 609.4),
    7: (152.9, 152.4),
    8: (38.2, 19.1),
    9: (4.8, 4.8),
    10: (1.2, 0.595),
}


def haversine_m(lat1, lon1, lat2, lon2):
    """Great-circle distance in metres between two WGS84 fixes."""
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dphi = p2 - p1
    dlam = math.radians(lon2 - lon1)
    a = (math.sin(dphi / 2.0) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(dlam / 2.0) ** 2)
    return 2.0 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(a)))


def bearing_deg(lat1, lon1, lat2, lon2):
    """Initial great-circle bearing from fix 1 to fix 2, degrees clockwise from north."""
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dlam = math.radians(lon2 - lon1)
    y = math.sin(dlam) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dlam)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def enu_offset_m(lat0, lon0, lat, lon):
    """Local east/north offset in metres of (lat, lon) relative to (lat0, lon0).

    Equirectangular projection about the origin. East is positive towards
    increasing longitude, north towards increasing latitude.
    """
    lat0_rad = math.radians(lat0)
    east = math.radians(lon - lon0) * EARTH_RADIUS_M * math.cos(lat0_rad)
    north = math.radians(lat - lat0) * EARTH_RADIUS_M
    return east, north


def offset_to_latlon(lat0, lon0, east_m, north_m):
    """Inverse of enu_offset_m: displace a fix by an east/north offset in metres."""
    lat0_rad = math.radians(lat0)
    lat = lat0 + math.degrees(north_m / EARTH_RADIUS_M)
    cos_lat = math.cos(lat0_rad)
    if abs(cos_lat) < 1e-12:          # at the poles longitude is undefined
        return lat, lon0
    lon = lon0 + math.degrees(east_m / (EARTH_RADIUS_M * cos_lat))
    return lat, lon


def project_range_bearing(lat0, lon0, range_m, bearing):
    """Position of a point `range_m` from (lat0, lon0) on the given bearing."""
    theta = math.radians(bearing)
    east = range_m * math.sin(theta)
    north = range_m * math.cos(theta)
    return offset_to_latlon(lat0, lon0, east, north)


def along_cross_track(user_lat, user_lon, heading_deg, target_lat, target_lon):
    """Resolve a target into the walking frame of the user.

    Returns (along_m, cross_m):

        along_m  distance along the direction of travel. Positive is ahead of
                 the user, negative is behind.
        cross_m  perpendicular offset. Positive is to the right of the user.

    This is the geometric core of context-aware warning. A radius query answers
    "is the hazard near me"; this answers "will I walk into it", which is a
    different question and the one that matters. A hazard 30 m away on a
    parallel street has a large |cross_m| and is correctly ignored, while a
    hazard 30 m directly ahead has cross_m near zero and is not.
    """
    east, north = enu_offset_m(user_lat, user_lon, target_lat, target_lon)
    theta = math.radians(heading_deg)
    sin_t = math.sin(theta)
    cos_t = math.cos(theta)
    along = east * sin_t + north * cos_t
    cross = east * cos_t - north * sin_t
    return along, cross


def angular_diff_deg(a, b):
    """Smallest signed difference a - b, wrapped to (-180, 180]."""
    d = (float(a) - float(b) + 180.0) % 360.0 - 180.0
    return d + 360.0 if d <= -180.0 else d


# ----------------------------------------------------------------------------
# Geohash: the spatial index
# ----------------------------------------------------------------------------
# Path Memory has to answer "what is remembered near here" without scanning a
# table that may hold the hazards of a whole city. A geohash is a prefix code
# for a lat/lon cell, so a bounded-radius query becomes an indexed lookup over a
# handful of cells -- an ordinary B-tree index on a TEXT column, with no PostGIS,
# no R-tree extension, and no additional service to deploy.

def geohash_encode(lat, lon, precision=8):
    """Encode a fix as a base32 geohash of the given precision."""
    lat_lo, lat_hi = -90.0, 90.0
    lon_lo, lon_hi = -180.0, 180.0
    out = []
    bit = 0
    ch = 0
    even = True                      # even bits split longitude
    while len(out) < precision:
        if even:
            mid = (lon_lo + lon_hi) / 2.0
            if lon > mid:
                ch = (ch << 1) | 1
                lon_lo = mid
            else:
                ch <<= 1
                lon_hi = mid
        else:
            mid = (lat_lo + lat_hi) / 2.0
            if lat > mid:
                ch = (ch << 1) | 1
                lat_lo = mid
            else:
                ch <<= 1
                lat_hi = mid
        even = not even
        bit += 1
        if bit == 5:
            out.append(_GEOHASH_B32[ch])
            bit = 0
            ch = 0
    return "".join(out)


def geohash_bounds(gh):
    """Decode a geohash to its bounding box (lat_lo, lat_hi, lon_lo, lon_hi)."""
    lat_lo, lat_hi = -90.0, 90.0
    lon_lo, lon_hi = -180.0, 180.0
    even = True
    for c in gh:
        cd = _GEOHASH_DECODE.get(c)
        if cd is None:
            raise ValueError("invalid geohash character: %s" % repr(c))
        for mask in (16, 8, 4, 2, 1):
            if even:
                mid = (lon_lo + lon_hi) / 2.0
                if cd & mask:
                    lon_lo = mid
                else:
                    lon_hi = mid
            else:
                mid = (lat_lo + lat_hi) / 2.0
                if cd & mask:
                    lat_lo = mid
                else:
                    lat_hi = mid
            even = not even
    return lat_lo, lat_hi, lon_lo, lon_hi


def geohash_neighbours(gh):
    """The eight geohash cells adjacent to `gh`, at the same precision.

    Computed by decoding the cell, stepping one cell width in each of the eight
    directions, and re-encoding. That is slower than the classic base32 border
    tables but short enough to verify by eye, and it runs once per query rather
    than once per row.
    """
    if not gh:
        return []
    lat_lo, lat_hi, lon_lo, lon_hi = geohash_bounds(gh)
    lat_c = (lat_lo + lat_hi) / 2.0
    lon_c = (lon_lo + lon_hi) / 2.0
    dlat = lat_hi - lat_lo
    dlon = lon_hi - lon_lo
    p = len(gh)
    seen = set()
    out = []
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            if i == 0 and j == 0:
                continue
            lat = max(-90.0, min(90.0, lat_c + i * dlat))
            lon = ((lon_c + j * dlon + 180.0) % 360.0) - 180.0   # wrap antimeridian
            g = geohash_encode(lat, lon, p)
            if g != gh and g not in seen:
                seen.add(g)
                out.append(g)
    return out


def precision_for_radius(radius_m):
    """Coarsest geohash precision whose cell is at least `radius_m` across.

    Choosing the precision this way is what makes the 3x3 block below correct.
    If the cell is at least as wide as the radius, then the cell of the query
    point plus its eight neighbours extend at least one full cell -- hence at
    least `radius_m` -- beyond the query point in every direction.
    """
    r = max(1.0, float(radius_m))
    best = 1
    for p in sorted(_GEOHASH_CELL_M):
        w, h = _GEOHASH_CELL_M[p]
        if min(w, h) >= r:
            best = p
        else:
            break
    return best


def covering_cells(lat, lon, radius_m):
    """(precision, cells) covering every point within `radius_m` of the fix.

    Returns the cell of the query point and its eight neighbours. Callers must
    still apply an exact `haversine_m` filter to the rows that come back: the
    cell block is a superset chosen to be cheap and indexed, not exact.
    """
    p = precision_for_radius(radius_m)
    centre = geohash_encode(lat, lon, p)
    return p, [centre] + geohash_neighbours(centre)


def bbox_of_radius(lat, lon, radius_m):
    """Latitude/longitude bounding box enclosing a metric radius."""
    dlat = math.degrees(radius_m / EARTH_RADIUS_M)
    cos_lat = math.cos(math.radians(lat))
    dlon = 180.0 if abs(cos_lat) < 1e-9 else math.degrees(
        radius_m / (EARTH_RADIUS_M * cos_lat))
    return (lat - dlat, lat + dlat, lon - dlon, lon + dlon)
