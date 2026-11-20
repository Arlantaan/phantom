"""Build a PHANTOM station map from OpenStreetMap data.

    python tools/build_airport_map.py osm.json phantom_node/static/maps/hamad.json

`osm.json` is an Overpass API result (`out tags geom`) for the airport area. The output is small, readable
JSON: building outlines, places by category, where the station stands ("You are here"), the data credit.
Map data © OpenStreetMap contributors, available under the Open Database License (ODbL).
"""
import json
import math
import sys

# OpenStreetMap tag -> PHANTOM category (what a traveller looks for)
def category(t: dict) -> str | None:
    a, ae, sh, to = t.get("amenity"), t.get("aeroway"), t.get("shop"), t.get("tourism")
    if ae == "gate":
        return "gate"
    if a == "toilets":
        return "toilets"
    if a in ("place_of_worship", "quiet_room"):
        return "prayer"
    if a in ("pharmacy", "clinic", "doctors", "hospital", "first_aid") or sh == "chemist":
        return "pharmacy"
    if a == "police":
        return "police"
    if a == "marketplace" or sh in ("supermarket", "convenience", "mobile_phone"):
        return "market"
    if a == "fuel":
        return "fuel"
    if a in ("bureau_de_change", "atm", "bank", "post_office"):
        return "money"
    if to == "information" or a == "information":
        return "info"
    if a in ("cafe", "restaurant", "fast_food", "food_court", "bar") or (a or "").startswith("restaurant;"):
        return "food"
    if a == "drinking_water":
        return "water"
    if a in ("bus_station", "shelter", "taxi", "parking_entrance") or t.get("entrance") or t.get("public_transport")             or t.get("highway") == "bus_stop":
        return "transport"
    if a == "lounge":
        return "lounge"
    if to == "hotel":
        return "hotel"
    if a == "smoking_area":
        return "smoking"
    if sh:
        return "shop"
    return None


def centre(e: dict):
    if "center" in e:
        return e["center"]["lat"], e["center"]["lon"]
    if "lat" in e:
        return e["lat"], e["lon"]
    g = e.get("geometry") or []
    if g:
        return sum(p["lat"] for p in g) / len(g), sum(p["lon"] for p in g) / len(g)
    return None


def area(pts):   # rough, in square metres: big enough to draw?
    lat0 = sum(p[0] for p in pts) / len(pts)
    xs = [(p[1]) * 111320 * math.cos(math.radians(lat0)) for p in pts]
    ys = [p[0] * 110540 for p in pts]
    return abs(sum(xs[i] * ys[i - 1] - xs[i - 1] * ys[i] for i in range(len(pts)))) / 2


def build(osm: dict, here: dict, name: str) -> dict:
    outlines, places, seen = [], [], set()
    for e in osm["elements"]:
        t = e.get("tags", {})
        g = e.get("geometry")
        if e["type"] == "way" and g and (t.get("aeroway") == "terminal" or (t.get("building") in ("yes", "transportation", "roof"))):
            pts = [[round(p["lat"], 6), round(p["lon"], 6)] for p in g]
            if len(pts) >= 4 and (t.get("aeroway") == "terminal" or area(pts) > 4000):
                outlines.append({"name": t.get("name:en") or t.get("name") or "",
                                 "kind": "terminal" if t.get("aeroway") == "terminal" else "building", "pts": pts})
        cat = category(t)
        c = centre(e)
        if not cat or not c:
            continue
        label = t.get("name:en") or t.get("name") or t.get("ref") or ""
        if cat == "gate":
            label = f"Gate {t.get('ref') or t.get('name') or ''}".strip()
        key = (cat, label, round(c[0], 4), round(c[1], 4))
        if key in seen:
            continue
        seen.add(key)
        # The same place mapped twice (a point and its building): keep one when the name matches within 80 m.
        if label and any(q["cat"] == cat and q["name"] == label and abs(q["lat"] - c[0]) < 0.0008
                         and abs(q["lon"] - c[1]) < 0.0008 for q in places):
            continue
        p = {"cat": cat, "name": label, "lat": round(c[0], 6), "lon": round(c[1], 6)}
        if t.get("level"):
            p["level"] = t["level"]
        if t.get("opening_hours"):
            p["hours"] = t["opening_hours"]
        places.append(p)
    outlines.sort(key=lambda o: o["kind"] != "terminal")   # buildings first in the file, terminals drawn on top
    return {"name": name, "here": here, "attribution": "Map data © OpenStreetMap contributors (ODbL)",
            "note": "Demo map. PHANTOM is not affiliated with the airport.", "outlines": outlines, "places": places}


if __name__ == "__main__":
    # python tools/build_airport_map.py OSM.json OUT.json                  -> the Hamad demo (station by the Lamp Bear)
    # python tools/build_airport_map.py OSM.json OUT.json LAT LON "NAME"   -> any place; the station stands at LAT, LON
    src, dst = sys.argv[1], sys.argv[2]
    osm = json.load(open(src, encoding="utf8"))
    if len(sys.argv) >= 6:
        here = {"lat": float(sys.argv[3]), "lon": float(sys.argv[4]), "label": "PHANTOM station"}
        name = sys.argv[5]
    else:
        # The demo station stands in the central hall, by the big "Lamp Bear" artwork that everyone knows.
        bear = next((centre(e) for e in osm["elements"] if "Lamp Bear" in (e.get("tags", {}).get("name") or "")), None)
        here = {"lat": round(bear[0], 6), "lon": round(bear[1], 6), "label": "PHANTOM station · central hall, by the Lamp Bear"}             if bear else {"lat": 25.2609, "lon": 51.6138, "label": "PHANTOM station"}
        name = "Hamad International Airport (demo)"
    m = build(osm, here, name)
    if len(sys.argv) >= 6:
        m["note"] = "Map of the area around this station."
    json.dump(m, open(dst, "w", encoding="utf8"), ensure_ascii=False, separators=(",", ":"))
    from collections import Counter
    print(len(m["outlines"]), "outlines,", len(m["places"]), "places:", dict(Counter(p["cat"] for p in m["places"])))
    print("here:", m["here"])
