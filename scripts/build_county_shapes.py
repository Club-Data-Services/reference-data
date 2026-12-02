"""Convert a Census cartographic-boundary county or ZCTA shapefile (cb_2020_us_county_* / cb_2020_us_zcta520_*)
to GeoJSON or TopoJSON.

Plain Python (no GIS packages). Each feature carries CountyFIPS, County, StateAbbr, State, CountyState
("Westchester County, NY" - the same key as us-zip-codes.csv / us-counties.csv).

  --format geojson     RFC 7946 (outer rings counter-clockwise) - Azure Maps reference layer, web maps
  --format topojson    one object "counties", no shared arcs or quantization, shapefile winding (outer rings
                       clockwise, as d3 / the Power BI Shape Map expect)
  --states 36,34,09    keep only these state FIPS codes
  --near LAT,LON,MILES keep counties whose shape comes within MILES of the point (by any vertex)
  --tolerance DEG      Douglas-Peucker simplification per ring, in degrees (0 = none; 0.001 ~ 100 m)
  --digits N           round coordinates to N decimals (default 5, ~1 m)
  --kind zcta          ZCTA (zip code area) file: each feature carries Zip only (--states does not apply)
  --fill-opacity F     add "fillOpacity": F to every feature (Azure Map draws data-bound shapes at 50% otherwise)

Usage: python -I build_county_shapes.py <path/cb_2020_us_county_5m> OUT_FILE [options]
"""
import argparse
import json
import math
import struct


def read_dbf(path):
    with open(path, "rb") as f:
        data = f.read()
    n, hlen, rlen = struct.unpack("<IHH", data[4:12])
    fields, pos = [], 32
    while data[pos] != 0x0D:
        name = data[pos:pos + 11].split(b"\0")[0].decode("ascii")
        fields.append((name, data[pos + 16]))
        pos += 32
    rows = []
    for i in range(n):
        rec, off, row = data[hlen + i * rlen: hlen + (i + 1) * rlen], 1, {}
        for name, length in fields:
            row[name] = rec[off:off + length].decode("utf-8", "replace").strip()
            off += length
        rows.append(row)
    return rows


def read_shp(path):
    with open(path, "rb") as f:
        data = f.read()
    pos, shapes = 100, []
    while pos < len(data):
        _, clen = struct.unpack(">ii", data[pos:pos + 8])
        body = data[pos + 8: pos + 8 + clen * 2]
        pos += 8 + clen * 2
        stype = struct.unpack("<i", body[:4])[0]
        if stype == 0:
            shapes.append([])
            continue
        if stype != 5:
            raise SystemExit(f"unsupported shape type {stype}")
        nparts, npts = struct.unpack("<ii", body[36:44])
        parts = list(struct.unpack(f"<{nparts}i", body[44:44 + 4 * nparts])) + [npts]
        pts = struct.unpack(f"<{2 * npts}d", body[44 + 4 * nparts: 44 + 4 * nparts + 16 * npts])
        shapes.append([[(pts[2 * k], pts[2 * k + 1]) for k in range(parts[j], parts[j + 1])] for j in range(nparts)])
    return shapes


def signed_area(ring):  # > 0 counter-clockwise
    return sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(ring, ring[1:])) / 2


def simplify(ring, tol):
    if tol <= 0 or len(ring) < 5:
        return ring
    keep = [False] * len(ring)
    keep[0] = keep[-1] = True
    stack = [(0, len(ring) - 1)]
    while stack:
        a, b = stack.pop()
        (ax, ay), (bx, by) = ring[a], ring[b]
        dx, dy = bx - ax, by - ay
        norm = math.hypot(dx, dy)
        best, idx = 0.0, None
        for i in range(a + 1, b):
            px, py = ring[i]
            d = abs(dy * (px - ax) - dx * (py - ay)) / norm if norm else math.hypot(px - ax, py - ay)
            if d > best:
                best, idx = d, i
        if idx is not None and best > tol:
            keep[idx] = True
            stack += [(a, idx), (idx, b)]
    out = [p for p, k in zip(ring, keep) if k]
    if len(out) < 4:  # keep tiny islands as a triangle
        step = max(1, (len(ring) - 1) // 3)
        out = [ring[0], ring[step], ring[2 * step], ring[0]]
    return out


def to_polygons(rings):
    """Shapefile rings -> list of polygons (outer + holes), outer clockwise as in the shapefile."""
    polys = []
    for r in rings:
        if signed_area(r) <= 0 or not polys:  # clockwise = outer
            polys.append([r])
        else:
            polys[-1].append(r)
    return polys


def miles(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 3958.8 * 2 * math.asin(math.sqrt(a))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base")
    ap.add_argument("out")
    ap.add_argument("--format", choices=["geojson", "topojson"], default="geojson")
    ap.add_argument("--states")
    ap.add_argument("--near")
    ap.add_argument("--tolerance", type=float, default=0.0)
    ap.add_argument("--digits", type=int, default=5)
    ap.add_argument("--kind", choices=["county", "zcta"], default="county")
    ap.add_argument("--fill-opacity", type=float)
    a = ap.parse_args()

    rows, shapes = read_dbf(a.base + ".dbf"), read_shp(a.base + ".shp")
    states = set(a.states.split(",")) if a.states else None
    near = [float(v) for v in a.near.split(",")] if a.near else None
    feats = []
    for row, rings in zip(rows, shapes):
        if not rings or (states and a.kind == "county" and row["STATEFP"] not in states):
            continue
        if near and miles(near[0], near[1], rings[0][0][1], rings[0][0][0]) > near[2] + 60:  # quick reject
            continue
        if near and min(miles(near[0], near[1], y, x) for r in rings for x, y in r[::5] + [r[-1]]) > near[2]:
            continue
        rings = [[(round(x, a.digits), round(y, a.digits)) for x, y in simplify(r, a.tolerance)] for r in rings]
        if a.kind == "zcta":
            props = {"Zip": row["ZCTA5CE20"]}
        else:
            props = {"CountyFIPS": row["GEOID"], "County": row["NAMELSAD"], "StateAbbr": row["STUSPS"],
                     "State": row["STATE_NAME"], "CountyState": f'{row["NAMELSAD"]}, {row["STUSPS"]}'}
        if a.fill_opacity is not None:
            props["fillOpacity"] = a.fill_opacity
        feats.append((props, to_polygons(rings)))
    feats.sort(key=lambda f: f[0].get("CountyFIPS") or f[0]["Zip"])

    if a.format == "geojson":
        def rfc(poly):  # outer CCW, holes CW
            return [r[::-1] if (signed_area(r) > 0) != (i == 0) else r for i, r in enumerate(poly)]
        doc = {"type": "FeatureCollection", "features": [
            {"type": "Feature", "properties": p,
             "geometry": {"type": "MultiPolygon", "coordinates": [[[list(pt) for pt in r] for r in rfc(poly)] for poly in polys]}}
            for p, polys in feats]}
    else:
        arcs, geoms = [], []
        for p, polys in feats:
            mp = []
            for poly in polys:
                idx = []
                for r in poly:
                    arcs.append([list(pt) for pt in r])
                    idx.append([len(arcs) - 1])
                mp.append(idx)
            geoms.append({"type": "MultiPolygon", "arcs": mp, "properties": p})
        doc = {"type": "Topology", "objects": {"counties": {"type": "GeometryCollection", "geometries": geoms}},
               "arcs": arcs}
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(doc, f, separators=(",", ":"))
    print(f"{a.out}: {len(feats)} {'zip areas' if a.kind == 'zcta' else 'counties'}")


if __name__ == "__main__":
    main()
