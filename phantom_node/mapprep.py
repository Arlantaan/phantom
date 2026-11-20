"""The station prepares the map of where it is, by itself.

A phone reports its live GPS (over Wi-Fi Direct, no internet needed). If no map on this station covers that
spot and the station is online, it cuts a new offline map around it: vector tiles (streets, buildings,
names) from the Protomaps OpenStreetMap build, and the places people look for (pharmacies, police, prayer,
money, food, transport) from OpenStreetMap. Written to maps/here.json + maps/here.pmtiles. Once prepared,
everything works offline. Map data © OpenStreetMap contributors (ODbL).
"""
from __future__ import annotations

import importlib.util
import json
import math
import threading
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
MAPS = ROOT / "maps"
RADIUS_KM = 3.0
COVERED_KM = 2.0          # a map covers a spot within this distance of its centre
state = {"state": "idle", "lat": None, "lon": None, "error": "", "at": 0.0}
_lock = threading.Lock()

PLACES_QUERY = """[out:json][timeout:90];(
nwr["amenity"~"pharmacy|hospital|clinic|doctors|police|atm|bank|bureau_de_change|place_of_worship|bus_station|fuel|toilets|marketplace|restaurant|cafe|fast_food|post_office|drinking_water|information"](around:{m},{lat},{lon});
nwr["shop"~"supermarket|mobile_phone|convenience|chemist"](around:{m},{lat},{lon});
nwr["highway"="bus_stop"](around:{m},{lat},{lon});
nwr["aeroway"~"gate|terminal"](around:{m},{lat},{lon});
nwr["tourism"="information"](around:{m},{lat},{lon});
node["place"~"city|town|village|suburb|neighbourhood|quarter"](around:{m},{lat},{lon});
);out tags center;"""


def area_name(osm: dict, lat: float, lon: float) -> str:
    """The nearest town or neighbourhood, so each map is named after its place ("Around Bijilo")."""
    best = None
    for e in (osm or {}).get("elements", []):
        t = e.get("tags", {})
        if "place" in t and (t.get("name:en") or t.get("name")) and "lat" in e:
            d = km(lat, lon, e["lat"], e["lon"])
            if best is None or d < best[0]:
                best = (d, t.get("name:en") or t["name"])
    return f"Around {best[1]}" if best else "Around you"
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]


def _tool(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def km(a_lat, a_lon, b_lat, b_lon) -> float:
    x = math.radians(b_lon - a_lon) * math.cos(math.radians((a_lat + b_lat) / 2))
    return math.hypot(x, math.radians(b_lat - a_lat)) * 6371.0


def covered(lat: float, lon: float, dirs: list[Path]) -> bool:
    """Is this spot on one of the station's maps (with offline tiles)?"""
    for d in dirs:
        for f in d.glob("*.json") if d.is_dir() else []:
            if not f.with_suffix(".pmtiles").is_file():
                continue
            try:
                here = json.loads(f.read_text(encoding="utf8"))["here"]
            except (ValueError, KeyError):
                continue
            if km(lat, lon, here["lat"], here["lon"]) < COVERED_KM:
                return True
    return False


def prepare(lat: float, lon: float, map_id: str = "", name: str = "Around you") -> None:
    """Cut the offline map around (lat, lon). Needs internet; runs in the background; one at a time."""
    # One map per place (about 1 km apart), so a phone never mistakes an old copy for the new place.
    map_id = map_id or f"here{int(round(lat * 100)):+d}{int(round(lon * 100)):+d}".replace("+", "p").replace("-", "m")
    with _lock:
        if state["state"] == "preparing":
            return
        state.update(state="preparing", lat=lat, lon=lon, error="", at=time.time())

    def run():
        try:
            MAPS.mkdir(exist_ok=True)
            tiles, places = MAPS / f"{map_id}.pmtiles.new", MAPS / f"{map_id}.json.new"
            _tool("extract_tiles").main(lat, lon, RADIUS_KM, str(tiles))
            q = PLACES_QUERY.format(m=int(RADIUS_KM * 1000), lat=lat, lon=lon)
            osm = None
            for attempt in range(4):
                for url in OVERPASS:
                    try:
                        r = httpx.post(url, data={"data": q}, timeout=120, headers={"User-Agent": "phantom-station-map"})
                        if r.status_code == 200 and r.text.startswith("{"):
                            osm = r.json(); break
                    except httpx.HTTPError:
                        pass
                if osm:
                    break
                time.sleep(10 * (attempt + 1))
            build = _tool("build_airport_map")
            m = build.build(osm or {"elements": []}, {"lat": round(lat, 6), "lon": round(lon, 6), "label": "PHANTOM station"},
                            area_name(osm, lat, lon) if name == "Around you" else name)
            m["note"] = "Map of the area around this station." + ("" if osm else " Places could not be fetched.")
            places.write_text(json.dumps(m, ensure_ascii=False, separators=(",", ":")), encoding="utf8")
            tiles.replace(MAPS / f"{map_id}.pmtiles")
            places.replace(MAPS / f"{map_id}.json")
            state.update(state="ready", at=time.time())
        except Exception as e:   # no internet, a server down: the station keeps its old maps
            state.update(state="failed", error=f"{type(e).__name__}: {e}"[:200], at=time.time())

    threading.Thread(target=run, daemon=True).start()
