"""PHANTOM operator node: the HTTP service an independent Wi-Fi operator runs on their own machine.

Phones on the operator's local Wi-Fi use /v1 (no internet needed on the phone, no SIM).
The operator's own browser uses /node to take queued questions and answer them with Firebase AI Logic,
on-device (Gemini Nano in Chrome) when the node is offline, in the cloud when it has a connection.

    uvicorn phantom_node.app:app --host 0.0.0.0 --port 8080
"""

import asyncio
import base64
import binascii
import hashlib
import json
import time
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field

from . import listen as ears
from . import mapprep
from . import protocol as P
from .store import Store

DATA_DIR = Path(os.environ.get("PHANTOM_DATA_DIR", Path(__file__).resolve().parent.parent / "data"))
NODE_NAME = os.environ.get("PHANTOM_NODE_NAME", "operator")
MAX_IMAGE_BYTES = int(1.5 * 1024 * 1024)   # a phone photo, shrunk by the page before it is sent


def store_images() -> Path:
    """Photo questions, one file per sha256; never synced over the mesh. Follows the live store."""
    return store.dir / "images"
# Only the operator's own machine may take and answer jobs. Phones on the Wi-Fi can only ask.
WORKER_HOSTS = set(os.environ.get("PHANTOM_WORKER_HOSTS", "127.0.0.1,::1,testclient").split(","))
STATIC = Path(__file__).resolve().parent / "static"
STUB_ECHO = "this API is just echoing back the input"
NO_CACHE = {"Cache-Control": "no-store"}  # a reload must always pick up the current dashboard code

PEERS = [p.strip().rstrip("/") for p in os.environ.get("PHANTOM_PEERS", "").split(",") if p.strip()]

app = FastAPI(title="PHANTOM operator node", version="0.2.0")
store = Store(DATA_DIR, NODE_NAME)


@app.on_event("startup")
def check_ledger_in_background():
    import threading
    threading.Thread(target=store.ledger_still_ok, daemon=True).start()   # the long first check, off the request path


@app.on_event("startup")
def warm_the_ears():
    ears.warm()   # load the speech model now, so the first phone that speaks doesn't wait for it


@app.on_event("startup")
def start_carrying():
    if PEERS:
        from .sync import run_forever
        run_forever(store, PEERS)


# Answers stream: while the station's AI writes, the words so far are kept here (not signed, not stored),
# and phones waiting on that question get them at once. The signed, final answer replaces them.
partials: dict[str, str] = {}


def partial_for(job: dict) -> str:
    return partials.get(job["id"]) or (partials.get(job["same_as"]) if job.get("same_as") else "") or ""


def public_job(job: dict) -> dict:
    out = {"id": job["id"], "state": job["state"]}
    if job["state"] == "answered":
        out.update(answer=job["answer"], route=job["route"], model=job["model"], node=store.node_id,
                   sig=job["answer_sig"])
    elif partial_for(job):
        out["partial"] = partial_for(job)
    return out


def require_operator(request: Request):
    if request.client is None or request.client.host not in WORKER_HOSTS:
        raise HTTPException(403, "Only the operator's own machine can do this.")


# --- device API (phones on the local Wi-Fi) -----------------------------------------------------

@app.get("/v1/info")
def info():
    # "ai": is this station's own AI answering right now? A station can be reachable with its AI gone (the
    # console tab closed or asleep); phones then route around it instead of waiting on it.
    return {"protocol": P.VERSION, "node": store.node_id, "name": store.name, "pub": P.b64e(store.pub),
            "ai": station_can_answer()}


@app.post("/v1/messages", status_code=201)
async def post_message(request: Request):
    try:
        env = await request.json()
    except ValueError:
        raise HTTPException(400, {"code": "malformed", "detail": "body must be JSON"})
    try:
        P.validate(env)
        outcome, job = store.accept(env, from_peer=(env.get("via") or [None])[-1])
        if job is None:
            return {"outcome": outcome, "id": env["id"], "state": "held"}
    except P.ProtocolError as e:
        if e.code not in ("replay", "loop"):
            store.reject(env.get("id") if isinstance(env, dict) else None, e.code)
        raise HTTPException(409 if e.code in ("replay", "loop") else 400, {"code": e.code, "detail": e.detail})
    return {"outcome": outcome, **public_job(job)}


@app.get("/v1/inbox/{device}")
async def inbox(device: str, since: int = 0, wait: int = 0):
    """Messages addressed to a PHANTOM number. Long-polls up to `wait` seconds (max 30).

    Each item carries the sender's signed envelope, so the recipient can check who really sent it.
    """
    deadline = asyncio.get_running_loop().time() + max(0, min(wait, 30))
    while True:
        items = store.inbox(device, since)
        if items or asyncio.get_running_loop().time() >= deadline:
            return {"node": store.node_id, "items": items}
        await asyncio.sleep(0.5)


# --- the same exchange every PHANTOM device speaks: phones, laptops, rooftop boxes ------------------

_net = {"at": 0.0, "up": False}


def has_internet() -> bool:
    """Can this node reach the AI cloud right now? (cached for 20 s)"""
    import socket, time as _t
    if _t.monotonic() - _net["at"] > 20:
        try:
            socket.create_connection(("firebasevertexai.googleapis.com", 443), timeout=1.5).close()
            _net["up"] = True
        except OSError:
            _net["up"] = False
        _net["at"] = _t.monotonic()
    return _net["up"]


def hops() -> int:
    return 0 if has_internet() else 255


class MeshSync(BaseModel):
    ids: list[str] = Field(default_factory=list, max_length=400)
    hops: int = 255


class MeshPush(BaseModel):
    items: list[dict] = Field(default_factory=list, max_length=50)
    peer: str | None = Field(default=None, max_length=64)


@app.get("/v1/mesh/state")
def mesh_state():
    return {"node": store.node_id, "name": store.name, "ids": store.mesh_ids(), "hops": hops()}


@app.post("/v1/mesh/sync")
def mesh_sync(body: MeshSync):
    """A peer says what it carries; we send what it lacks, and say what we carry."""
    return {"node": store.node_id, "items": store.mesh_missing(body.ids), "ids": store.mesh_ids(), "hops": hops()}


@app.post("/v1/mesh/push")
def mesh_push(body: MeshPush):
    """A peer hands us items we lacked. Each is checked on its own; bad ones are dropped, not fatal."""
    new = 0
    for env in body.items:
        try:
            P.validate(env)
            if store.accept(env, from_peer=body.peer, quiet=True)[0] != "duplicate":
                new += 1
        except P.ProtocolError as e:
            if e.code not in ("replay", "loop"):
                store.reject(env.get("id") if isinstance(env, dict) else None, f"mesh: {e.code}")
    return {"accepted": new}


# Local first, cloud as the fallback, as a rule. A phone with data lends its connection (the cloud) only
# when this station can't answer locally or with its own cloud. While it can, a helper phone gets a question
# only as a last resort, after UPLINK_WAIT_MS.
UPLINK_WAIT_MS = int(os.environ.get("PHANTOM_UPLINK_WAIT_MS", "120000"))
HEARTBEAT_S = 15
station_ai = {"seen": -1e9, "local": False, "cloud": False}   # what this station's own AI (the console) can do


def station_can_answer() -> bool:
    """Is this station's own AI alive and able to answer: local AI ready, or its own cloud reachable?"""
    alive = time.monotonic() - station_ai["seen"] < HEARTBEAT_S
    return node_auto["on"] and alive and (station_ai["local"] or (station_ai["cloud"] and node_uplink["on"]))
uplink_claims: dict[str, str] = {}  # job id -> the phone that took it on; only that phone may answer it


class UplinkClaim(BaseModel):
    device: str = Field(min_length=16, max_length=32)


REST_S = 30
resting: dict[str, float] = {}   # device -> time until which it is not offered questions


@app.post("/v1/uplink/claim")
def uplink_claim(body: UplinkClaim):
    """A phone with its own connection offers to answer a question this gateway can't answer right now.

    Local first: while this station's own AI can answer (local, or its own cloud), a question goes to a
    helper only as a last resort (after UPLINK_WAIT_MS). When it can't, the helper's data is the fallback now.
    """
    if resting.get(body.device, 0) > time.monotonic():
        return Response(status_code=204)
    wait = UPLINK_WAIT_MS if station_can_answer() else 0
    worker = f"phone {body.device[:8]}"
    # Its own questions first, translations and tools included: a phone may always use its own data for its
    # own request. Other people's tool requests stay on the station (a helper would get the raw request).
    job = (store.claim(worker, min_age_ms=wait, claim_timeout_ms=120_000, with_images=False, device=body.device)
           or store.claim(worker, min_age_ms=wait, claim_timeout_ms=120_000,
                          with_images=False,   # slow mobile data can take a while; photo questions stay on this station
                          plain_only=True))    # Translator and tools need the station's Chrome
    if not job:
        return Response(status_code=204)
    uplink_claims[job["id"]] = body.device
    return {"id": job["id"], "question": job["question"], "lang": job["lang"]}


class UplinkAnswer(BaseModel):
    id: str
    text: str = Field(min_length=1, max_length=20000)
    route: str = Field(pattern="^(on-device|cloud)$")
    model: str = Field(default="unknown", max_length=100)
    device: str = Field(min_length=16, max_length=32)
    pub: str
    sig: str


@app.post("/v1/uplink/answer")
def uplink_answer(body: UplinkAnswer):
    """Store an answer a phone produced with its own connection. The phone signs it, so it is accountable."""
    payload = P.json.dumps({"device": body.device, "id": body.id, "model": body.model, "route": body.route,
                            "text": body.text}, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    try:
        pub = P.b64d(body.pub)
        ok = P.fingerprint(pub) == body.device and P.verify_bytes(pub, payload, P.b64d(body.sig))
    except ValueError:
        ok = False
    if not ok:
        store.reject(body.id, "uplink answer signature")
        raise HTTPException(400, {"code": "signature", "detail": "answer signature does not verify"})
    if uplink_claims.get(body.id) != body.device:
        store.reject(body.id, "uplink answer from a phone that did not take the job")
        raise HTTPException(409, {"code": "not-yours", "detail": "this phone did not take on that question"})
    if STUB_ECHO in body.text:
        store.release(body.id, "rejected echo from a phone's stub model")
        raise HTTPException(422, "echo from a stub model")
    try:
        job = store.answer(body.id, body.text, body.route, f"{body.model} via phone {body.device[:8]}",
                           credit_to=body.device)
    except KeyError:
        raise HTTPException(404, "unknown job")
    uplink_claims.pop(body.id, None)
    return public_job(job)


class DeviceReport(BaseModel):
    device: str = Field(min_length=16, max_length=32)
    text: str = Field(min_length=1, max_length=500)


@app.post("/v1/report")
def device_report(body: DeviceReport):
    """A phone tells this node what went wrong on its side (e.g. why its AI call failed), so the operator
    can see a phone's problems without touching the phone. Recorded in the ledger."""
    store.report(body.device, body.text)
    if "failed" in body.text.lower():
        # A device that can't answer must not hold the work: free its questions for others, rest it a while.
        for job_id, dev in list(uplink_claims.items()):
            if dev == body.device:
                store.release(job_id, f"device {body.device[:8]} reported a failure")
                uplink_claims.pop(job_id, None)
        resting[body.device] = time.monotonic() + REST_S
    return {"ok": True}


class GuestAsk(BaseModel):
    client: str = Field(min_length=6, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    q: str = Field(min_length=1, max_length=P.MAX_QUESTION_CHARS)
    image: str | None = Field(default=None, max_length=MAX_IMAGE_BYTES * 4 // 3 + 4)   # base64, no data: prefix


def image_mime(raw: bytes) -> str | None:
    if raw[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if raw[:4] == b"\x89PNG":
        return "image/png"
    return None   # Gemini Nano takes JPEG and PNG only


class Listen(BaseModel):
    lang: str = Field(default="", max_length=20, pattern=r"^([A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*)?$")
    pcm: str = Field(min_length=4, max_length=16000 * 2 * ears.MAX_SECONDS * 4 // 3 + 4)   # base64


@app.post("/v1/listen")
async def listen(body: Listen):
    """A phone that can't understand this language offline sends a recording; the station hears it.

    `pcm`: base64 of 16 kHz mono signed 16-bit audio. Returns {"text"}. Works with no internet anywhere.
    """
    if not ears.ready():
        return JSONResponse({"code": "no-model", "detail": "this station has no speech model yet"}, status_code=503)
    try:
        raw = base64.b64decode(body.pcm, validate=True)
    except (binascii.Error, ValueError):
        return JSONResponse({"code": "audio", "detail": "not valid base64"}, status_code=400)
    t0 = time.monotonic()
    text = await asyncio.to_thread(ears.transcribe, raw, body.lang)
    return {"text": text, "ms": round((time.monotonic() - t0) * 1000), "seconds": round(len(raw) / 32000, 1)}


# Station maps: the demo maps that ship with PHANTOM (static/maps) and the ones this station prepared for
# where it stands (maps/, made with tools/). Each is NAME.json (places, "You are here") and, for the slick map,
# NAME.pmtiles (offline vector tiles: streets, buildings, names).
MAP_DIRS = [Path(__file__).resolve().parent.parent / "maps", STATIC / "maps"]
MAP_DEFAULT = os.environ.get("PHANTOM_MAP", "")   # empty: the station's own area first, then the demo maps
NO_MAPS = MAP_DEFAULT == "none"   # filming or a public demo: never reveal where the station really stands


def map_path(map_id: str, ext: str) -> Path | None:
    if not map_id.replace("-", "").replace("_", "").isalnum():
        return None
    return next((d / f"{map_id}.{ext}" for d in MAP_DIRS if (d / f"{map_id}.{ext}").is_file()), None)


@app.get("/v1/maps")
def station_maps():
    """The maps this station has: [{id, name, tiles}], the default first."""
    if NO_MAPS:
        return []
    seen, out = set(), []
    for d in MAP_DIRS:
        for f in sorted(d.glob("*.json")) if d.is_dir() else []:
            if f.stem in seen:
                continue
            seen.add(f.stem)
            try:
                data = json.loads(f.read_text(encoding="utf8"))
                name = data.get("name", f.stem)
            except ValueError:
                continue
            here = data.get("here") or {}
            out.append({"id": f.stem, "name": name, "tiles": map_path(f.stem, "pmtiles") is not None,
                        "lat": here.get("lat"), "lon": here.get("lon"), "demo": d == STATIC / "maps"})
    if MAP_DEFAULT:
        out.sort(key=lambda m: m["id"] != MAP_DEFAULT)
    return out   # maps/ (where this station stands) before static/maps (demos)


@app.get("/v1/map")
def station_map(id: str = ""):
    """A station map: outlines, places a traveller looks for, and where the station stands ("You are
    here": a phone linked over Wi-Fi Direct is within about 50 m of it). Small enough for Bluetooth too."""
    if NO_MAPS:
        raise HTTPException(404, "this station shares no map")
    f = map_path(id or MAP_DEFAULT or station_maps()[0]["id"], "json") if (id or MAP_DEFAULT or station_maps()) else None
    if not f:
        raise HTTPException(404, "this station has no such map")
    return FileResponse(f, media_type="application/json", headers=NO_CACHE)


class Where(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    acc: float = Field(default=50, ge=0, le=100000)


@app.post("/v1/where")
def phone_is_here(body: Where):
    """A phone's live GPS (it has no internet; the station may). If no map here covers that spot, the station
    prepares one around it, by itself, when it is online: the map follows where people actually are."""
    if body.acc <= 300 and not mapprep.covered(body.lat, body.lon, MAP_DIRS) and mapprep.state["state"] != "preparing"             and time.time() - mapprep.state["at"] > 120:
        mapprep.prepare(body.lat, body.lon)
    return map_state()


@app.get("/v1/map/state")
def map_state():
    """Is the station preparing a map? {state: idle|preparing|ready|failed, lat, lon, error}"""
    return {k: mapprep.state[k] for k in ("state", "lat", "lon", "error")}


@app.post("/node/map/prepare")
def prepare_map(body: Where, request: Request):
    """The operator's console: prepare the map around the station (its own location), while online."""
    require_operator(request)
    if not mapprep.covered(body.lat, body.lon, MAP_DIRS) or mapprep.state["state"] in ("idle", "failed"):
        mapprep.prepare(body.lat, body.lon)
    return map_state()


@app.get("/v1/map/tiles")
def station_map_tiles(id: str = ""):
    """The offline vector tiles for a map (PMTiles, one file of a few MB). Fetched once, kept on the phone."""
    if NO_MAPS:
        raise HTTPException(404, "this station shares no map")
    f = map_path(id or MAP_DEFAULT or (station_maps() or [{"id": ""}])[0]["id"], "pmtiles")
    if not f:
        raise HTTPException(404, "no offline tiles for this map")
    return FileResponse(f, media_type="application/octet-stream")


@app.post("/v1/guest/ask", status_code=201)
def guest_ask(body: GuestAsk):
    """Any phone on the station's Wi-Fi asks through the web page, no app needed."""
    sha = None
    if body.image is not None:
        try:
            raw = base64.b64decode(body.image, validate=True)
        except (binascii.Error, ValueError):
            return JSONResponse({"code": "image", "detail": "not valid base64"}, status_code=400)
        if len(raw) > MAX_IMAGE_BYTES or not image_mime(raw):
            return JSONResponse({"code": "image", "detail": "must be a JPEG or PNG photo of at most 1.5 MB"},
                                status_code=400)
        sha = hashlib.sha256(raw).hexdigest()
        store_images().mkdir(parents=True, exist_ok=True)
        (store_images() / sha).write_bytes(raw)
    env = store.guest_ask(body.client, body.q.strip(), image_sha=sha)
    return {"id": env["id"], "station": store.name}


@app.get("/v1/bundle")
def bundle(since: int = 0):
    """What this node holds, for another PHANTOM node to carry onward."""
    return {"node": store.node_id, "name": store.name, "items": store.bundle(since)}


@app.get("/v1/answers/{job_id}")
async def get_answer(job_id: str, wait: int = 0, have: int = -1):
    """Long-poll for an answer: wait up to `wait` seconds (max 30). With `have` (how much of the answer the
    phone already shows), it also returns as soon as more of a streaming answer has been written."""
    deadline = asyncio.get_running_loop().time() + max(0, min(wait, 30))
    while True:
        job = store.job(job_id)
        if not job:
            raise HTTPException(404, "unknown message id")
        if (job["state"] == "answered" or asyncio.get_running_loop().time() >= deadline
                or (have >= 0 and len(partial_for(job)) > have)):
            return public_job(job)
        await asyncio.sleep(0.1)


# --- operator API (the operator's own browser) --------------------------------------------------

class Claim(BaseModel):
    worker: str = Field(default="browser", max_length=64)
    on_device: bool = False   # the worker will answer with its own on-device model, not the cloud
    with_images: bool = True   # False when this worker can't read photos right now: they wait, text goes on


class Answer(BaseModel):
    text: str = Field(min_length=1, max_length=20000)
    route: str = Field(pattern="^(on-device|cloud)$")
    model: str = Field(default="unknown", max_length=100)


@app.post("/node/claim")
def claim(body: Claim, request: Request):
    require_operator(request)
    if not node_auto["on"]:
        return Response(status_code=204)   # this laptop answers nothing: other PHANTOM devices must
    if not node_uplink["on"] and not body.on_device:
        return Response(status_code=204)   # uplink is off: no tab (old or new) may answer with the cloud
    job = store.claim(body.worker, with_images=body.with_images)
    if not job:
        return Response(status_code=204)
    return {"id": job["id"], "question": job["question"], "lang": job["lang"], "device": job["device"],
            "image": job["image"] is not None}


@app.post("/node/jobs/{job_id}/answer")
def answer(job_id: str, body: Answer, request: Request):
    require_operator(request)
    if STUB_ECHO in body.text:
        # A browser without a real on-device model (Chromium's stub) echoes the prompt back. Never store that.
        store.release(job_id, "rejected echo from a stub on-device model")
        raise HTTPException(422, "That answer is an echo from a stub model, not a real answer.")
    partials.pop(job_id, None)
    try:
        return public_job(store.answer(job_id, body.text, body.route, body.model))
    except KeyError:
        raise HTTPException(404, "unknown job, or a job that shares another job's answer")


class Partial(BaseModel):
    text: str = Field(max_length=20000)


@app.post("/node/jobs/{job_id}/partial")
def partial(job_id: str, body: Partial, request: Request):
    """The station's AI has written this much of the answer so far."""
    require_operator(request)
    if store.job(job_id):
        partials[job_id] = body.text
    return {"ok": True}


class Release(BaseModel):
    reason: str = Field(default="", max_length=500)


@app.get("/node/jobs/{job_id}/image")
def job_image(job_id: str, request: Request):
    """The photo behind a photo question, for the operator's own machine only."""
    require_operator(request)
    job = store.job(job_id)
    sha = (job or {}).get("image")
    if not sha or len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha):
        raise HTTPException(404, "no photo for this job")
    path = store_images() / sha
    if not path.is_file():
        raise HTTPException(404, "photo not found")
    raw = path.read_bytes()
    return Response(raw, media_type=image_mime(raw) or "application/octet-stream")


@app.post("/node/jobs/{job_id}/release")
def release(job_id: str, body: Release, request: Request):
    require_operator(request)
    partials.pop(job_id, None)
    store.release(job_id, body.reason)
    return {"ok": True}


# One uplink switch for the whole node: every dashboard tab obeys it, so no forgotten tab answers by itself.
node_uplink = {"on": True}
node_auto = {"on": True}   # "Answer automatically": when off, this laptop answers nothing; other devices must


class UplinkSwitch(BaseModel):
    on: bool


class Heartbeat(BaseModel):
    local: bool    # Gemini Nano is ready on this station
    cloud: bool    # this station can reach the cloud itself


@app.post("/node/heartbeat")
def heartbeat(body: Heartbeat, request: Request):
    """The station's console says, every few seconds, that it is alive and what its AI can do."""
    require_operator(request)
    station_ai.update(seen=time.monotonic(), local=body.local, cloud=body.cloud)
    return {"ok": True}


@app.post("/node/uplink")
def set_uplink(body: UplinkSwitch, request: Request):
    require_operator(request)
    node_uplink["on"] = body.on
    return node_uplink


@app.post("/node/auto")
def set_auto(body: UplinkSwitch, request: Request):
    require_operator(request)
    node_auto["on"] = body.on
    return node_auto


@app.get("/node/state")
def state(request: Request, since: int = 0):
    require_operator(request)
    return {"node": store.node_id, "name": store.name, "uplink": node_uplink["on"], "auto": node_auto["on"], "stats": store.stats(), "jobs": store.jobs(),
            "ledger": store.ledger(since=since) if since else store.ledger_tail(), "ledger_ok": store.ledger_still_ok()}


@app.get("/static/{name}")
def static_file(name: str, request: Request):
    if name.endswith(".local.js"):   # local secrets (App Check debug token): operator's machine only
        require_operator(request)
    page = (STATIC / name).resolve()
    if page.parent != STATIC.resolve() or not page.is_file():
        raise HTTPException(404)
    return FileResponse(page, headers=NO_CACHE)


@app.get("/static/brand/{name}")
def brand_file(name: str):
    """The PHANTOM logo and icons."""
    page = (STATIC / "brand" / name).resolve()
    if page.parent != (STATIC / "brand").resolve() or not page.is_file() or page.suffix not in (".png", ".svg"):
        raise HTTPException(404)
    return FileResponse(page, headers={"Cache-Control": "max-age=86400"})


@app.get("/static/vendor/{name}")
def vendor_file(name: str):
    """Local copy of the Firebase JS SDK, so the dashboard works with no internet at all."""
    page = (STATIC / "vendor" / name).resolve()
    if page.parent != (STATIC / "vendor").resolve() or not page.is_file():
        raise HTTPException(404)
    return FileResponse(page, media_type="text/css" if name.endswith(".css") else "text/javascript", headers=NO_CACHE)


@app.get("/static/maps/{name}")
def static_map_file(name: str):
    """The maps that ship with PHANTOM: the world map inside the app (world5.pmtiles) and the demo."""
    page = (STATIC / "maps" / name).resolve()
    if page.parent != (STATIC / "maps").resolve() or not page.is_file():
        raise HTTPException(404)
    return FileResponse(page, media_type="application/json" if name.endswith(".json") else "application/octet-stream")


@app.get("/")
def dashboard():
    page = STATIC / "index.html"
    if not page.exists():
        return Response("PHANTOM operator node is running. The dashboard is not built yet.", media_type="text/plain")
    return FileResponse(page, headers=NO_CACHE)
