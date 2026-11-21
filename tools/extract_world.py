"""Cut the whole world, down to a zoom level, out of the Protomaps OpenStreetMap world build.

    python tools/extract_world.py MAX_ZOOM OUT.pmtiles [BUILD_URL]

The map under everything: countries, coastlines, cities (zoom 5, ~15 MB, ships inside the app), or towns,
main roads, rivers and lakes too (zoom 7, ~190 MB, a station gives it to phones over Wi-Fi Direct). With it
the map is never blank anywhere on Earth, with no internet; street-level detail sits on top wherever a
station prepared it. Reads only what it needs over HTTP range requests (the build is ~140 GB). Low-zoom
tiles sit together at the start of the build, so this is a few large downloads, not thousands of small ones.
Map data © OpenStreetMap contributors (ODbL), tiles by Protomaps.
"""
import sys
import time

import httpx
from pmtiles.tile import deserialize_directory, deserialize_header, tileid_to_zxy, zxy_to_tileid
from pmtiles.writer import Writer

DEFAULT_BUILD = "https://build.protomaps.com/20261118.pmtiles"
CHUNK = 8_000_000


def main(max_zoom: int, out: str, url: str = DEFAULT_BUILD):
    http = httpx.Client(timeout=httpx.Timeout(180, connect=30), headers={"User-Agent": "phantom-station-map"})

    def get(offset, length):
        for attempt in range(8):
            try:
                r = http.get(url, headers={"Range": f"bytes={offset}-{offset + length - 1}"})
                r.raise_for_status()
                if len(r.content) == length:
                    return r.content
            except httpx.HTTPError:
                pass
            if attempt == 7:
                raise RuntimeError(f"could not read bytes {offset}+{length}")
            time.sleep(2 + attempt * 3)

    header = deserialize_header(get(0, 127))
    limit = zxy_to_tileid(max_zoom + 1, 0, 0)
    tiles = []   # (tile_id, offset in tile data, length)

    def walk(offset, length):
        for e in deserialize_directory(get(offset, length)):
            if e.tile_id >= limit:
                return False
            if e.run_length == 0:   # a leaf directory
                if walk(header["leaf_directory_offset"] + e.offset, e.length) is False:
                    return False
            else:
                tiles.extend((t, e.offset, e.length) for t in range(e.tile_id, min(e.tile_id + e.run_length, limit)))
        return True

    walk(header["root_offset"], header["root_length"])

    # Download the tile bytes in large contiguous pieces (repeated tiles, like open ocean, share bytes).
    spans = sorted({(o, n) for _, o, n in tiles})
    data, start, end = {}, None, None
    pieces = []
    for o, n in spans:
        if start is not None and o <= end + 65536 and o + n - start <= CHUNK:
            end = max(end, o + n)
        else:
            if start is not None:
                pieces.append((start, end))
            start, end = o, o + n
    if start is not None:
        pieces.append((start, end))
    total = sum(e - s for s, e in pieces)
    done = 0
    blobs = []
    for s, e in pieces:
        blobs.append((s, get(header["tile_data_offset"] + s, e - s)))
        done += e - s
        print(f"\r{done / 1e6:7.1f} / {total / 1e6:.1f} MB", end="", flush=True)
    print()
    bi = 0
    for o, n in spans:
        while not (blobs[bi][0] <= o < blobs[bi][0] + len(blobs[bi][1])):
            bi += 1
        s, b = blobs[bi]
        data[(o, n)] = b[o - s:o - s + n]

    with open(out, "wb") as f:
        w = Writer(f)
        for t, o, n in sorted(tiles):
            w.write_tile(t, data[(o, n)])
        header.update({"min_zoom": 0, "max_zoom": max_zoom, "center_zoom": 2,
                       "min_lon_e7": -1800000000, "min_lat_e7": -850000000,
                       "max_lon_e7": 1800000000, "max_lat_e7": 850000000, "center_lon_e7": 0, "center_lat_e7": 0})
        from pmtiles.reader import Reader
        meta = Reader(get).metadata()
        meta["attribution"] = "© OpenStreetMap contributors · Protomaps"
        w.finalize(header, meta)
    print(f"{len(tiles)} tiles, z0-{max_zoom} -> {out}")


if __name__ == "__main__":
    a = sys.argv[1:]
    main(int(a[0]), a[1], *(a[2:3] or [DEFAULT_BUILD]))
