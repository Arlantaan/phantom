"""Cut a small offline map (PMTiles vector tiles) out of the Protomaps OpenStreetMap world build.

    python tools/extract_tiles.py LAT LON RADIUS_KM OUT.pmtiles [BUILD_URL]

Reads only the tiles it needs from the world build, over HTTP range requests (no 100 GB download), and
writes them into one small file a station can serve with no internet. Zoom 0-15 inside the area (the map
engine zooms further by itself). Map data © OpenStreetMap contributors (ODbL), tiles by Protomaps.
"""
import gzip
import json
import math
import sys

import httpx
from pmtiles.reader import Reader
from pmtiles.tile import Compression, zxy_to_tileid
from pmtiles.writer import Writer

DEFAULT_BUILD = "https://build.protomaps.com/20261118.pmtiles"


def tile_range(lat0, lon0, lat1, lon1, z):
    n = 2 ** z
    def tx(lon): return min(n - 1, max(0, int((lon + 180) / 360 * n)))
    def ty(lat):
        r = math.radians(max(-85.05, min(85.05, lat)))
        return min(n - 1, max(0, int((1 - math.log(math.tan(r) + 1 / math.cos(r)) / math.pi) / 2 * n)))
    return range(tx(lon0), tx(lon1) + 1), range(ty(lat1), ty(lat0) + 1)


def main(lat, lon, km, out, url=DEFAULT_BUILD):
    dlat, dlon = km / 110.54, km / (111.32 * math.cos(math.radians(lat)))
    box = (lat - dlat, lon - dlon, lat + dlat, lon + dlon)
    http = httpx.Client(timeout=httpx.Timeout(120, connect=30), headers={"User-Agent": "phantom-station-map"})
    cache = {}   # the archive's directories are read again for every tile: fetch each piece once

    def get_bytes(offset, length):
        if (offset, length) in cache:
            return cache[(offset, length)]
        for attempt in range(6):
            try:
                r = http.get(url, headers={"Range": f"bytes={offset}-{offset + length - 1}"})
                r.raise_for_status()
                if length > 4096 or offset < 1_000_000:   # directories (and the header): keep
                    cache[(offset, length)] = r.content
                return r.content
            except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError):
                if attempt == 5:
                    raise
                import time
                time.sleep(2 + attempt * 3)

    src = Reader(get_bytes)
    header = src.header()
    wanted = []
    for z in range(0, 16):
        xs, ys = tile_range(*box, z)
        wanted += [(z, x, y) for x in xs for y in ys]
    with open(out, "wb") as f:
        w = Writer(f)
        got = 0
        for z, x, y in sorted(wanted, key=lambda t: zxy_to_tileid(*t)):
            data = src.get(z, x, y)
            if data:
                w.write_tile(zxy_to_tileid(z, x, y), data)
                got += 1
        header.update({"min_zoom": 0, "max_zoom": 15, "center_zoom": 14,
                       "min_lon_e7": int(box[1] * 1e7), "min_lat_e7": int(box[0] * 1e7),
                       "max_lon_e7": int(box[3] * 1e7), "max_lat_e7": int(box[2] * 1e7),
                       "center_lon_e7": int(lon * 1e7), "center_lat_e7": int(lat * 1e7)})
        meta = src.metadata()
        meta["attribution"] = "© OpenStreetMap contributors · Protomaps"
        w.finalize(header, meta)
    print(f"{got} tiles of {len(wanted)} -> {out}")


if __name__ == "__main__":
    a = sys.argv[1:]
    main(float(a[0]), float(a[1]), float(a[2]), a[3], *(a[4:5] or [DEFAULT_BUILD]))
