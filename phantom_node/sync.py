"""Node-to-node carrying, with the same SYNC / PUSH exchange every PHANTOM device speaks.

Any link works: the same LAN, a phone's mobile data, the internet between two islands. Each round,
this node tells a peer what it carries, takes what it lacked, and hands over what the peer lacked.
Duplicates, loops and replays are stopped by the store, so the network needs no fixed shape.
"""

import logging
import threading
import time

import httpx

from . import protocol as P
from .store import Store

log = logging.getLogger("phantom.sync")


def exchange_once(store: Store, sync, push) -> tuple[int, int]:
    """One swap with a peer.

    `sync(ids)` returns the peer's /v1/mesh/sync JSON; `push(items, peer)` hands it items.
    Returns (items taken, items given).
    """
    data = sync(store.mesh_ids())
    peer = data["node"]
    taken = 0
    for env in data.get("items", []):
        try:
            P.validate(env)
            if store.accept(env, from_peer=peer, quiet=True)[0] != "duplicate":
                taken += 1
        except P.ProtocolError as e:
            if e.code not in ("loop", "replay"):
                store.reject(env.get("id") if isinstance(env, dict) else None, f"from peer: {e.code}")
    give = store.mesh_missing(data.get("ids", []))
    if give:
        push(give, store.node_id)
    return taken, len(give)


def run_forever(store: Store, peers: list[str], interval_s: float = 2.0) -> threading.Thread:
    """Background carrier: keep swapping with every peer. An unreachable peer is simply tried again later."""

    def loop():
        with httpx.Client(timeout=8) as http:
            while True:
                for peer in peers:
                    try:
                        taken, given = exchange_once(
                            store,
                            lambda ids: http.post(f"{peer}/v1/mesh/sync", json={"ids": ids}).json(),
                            lambda items, me: http.post(f"{peer}/v1/mesh/push", json={"items": items, "peer": me}))
                        if taken or given:
                            log.info("swapped with %s: took %d, gave %d", peer, taken, given)
                    except (httpx.HTTPError, ValueError, KeyError):
                        pass  # no path to that peer right now: store-and-forward, try again
                time.sleep(interval_s)

    t = threading.Thread(target=loop, name="phantom-sync", daemon=True)
    t.start()
    return t
