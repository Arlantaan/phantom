"""PHANTOM Bluetooth bridge: lets phones reach this gateway with no Wi-Fi network, no hotspot, no SIM.

It listens for PHANTOM beacons (Bluetooth Low Energy), connects to every phone it hears by itself
(no pairing), and carries each phone's requests to the local gateway. Framing matches Radio.kt:
    [msgId: 2 bytes][index: 1 byte][count: 1 byte][payload]

    python -m phantom_node.ble_bridge --gateway http://127.0.0.1:8080
"""

import argparse
import asyncio
import json
import logging

import httpx
from bleak import BleakClient, BleakScanner

SERVICE = "7a1e0001-6b2f-4e57-9c3d-50a0b1a5e001"
UP = "7a1e0002-6b2f-4e57-9c3d-50a0b1a5e001"
DOWN = "7a1e0003-6b2f-4e57-9c3d-50a0b1a5e001"
HEADER = 4

log = logging.getLogger("phantom.ble")


MAX_ATTRIBUTE = 512   # Bluetooth Core spec: an attribute value is at most 512 bytes, whatever the link's MTU


def payload(mtu: int) -> int:
    """Bytes of message per packet: never more than 512 per attribute value, minus our 4-byte header."""
    return max(16, min(mtu - 3, MAX_ATTRIBUTE) - HEADER)


LONG_EXTRA = 4   # a long message's extra header bytes: 2-byte index, 2-byte count


def chunks(msg_id: int, data: bytes, size: int) -> list[bytes]:
    """Cut a message into packets (same format as Radio.kt).

    Up to 255 packets: [id: 2][index: 1][count: 1][payload].
    More (a photo over a small-packet link): [id: 2][0][0][index: 2][count: 2][payload], up to 65535 packets.
    Count 0 marks the long form, so an older receiver drops those packets instead of misreading them.
    """
    size = max(16, size)
    count = max(1, -(-len(data) // size))
    hi, lo = msg_id >> 8 & 0xFF, msg_id & 0xFF
    if count <= 255:
        return [bytes([hi, lo, i, count]) + data[i * size:(i + 1) * size] for i in range(count)]
    big = size - LONG_EXTRA
    count = -(-len(data) // big)
    if count > 0xFFFF:
        raise ValueError("message too large for Bluetooth")
    return [bytes([hi, lo, 0, 0, i >> 8, i & 0xFF, count >> 8, count & 0xFF]) + data[i * big:(i + 1) * big]
            for i in range(count)]


class Reassembler:
    def __init__(self):
        self.parts: dict[int, list[bytes | None]] = {}

    def add(self, chunk: bytes) -> tuple[int, bytes] | None:
        if len(chunk) < HEADER:
            return None
        msg_id, index, count = chunk[0] << 8 | chunk[1], chunk[2], chunk[3]
        start = HEADER
        if count == 0 and index == 0 and len(chunk) >= HEADER + LONG_EXTRA:   # the long form
            index, count, start = chunk[4] << 8 | chunk[5], chunk[6] << 8 | chunk[7], HEADER + LONG_EXTRA
        if count == 0 or index >= count:
            return None
        parts = self.parts.setdefault(msg_id, [None] * count)
        if len(parts) != count:
            self.parts[msg_id] = parts = [None] * count
        parts[index] = chunk[start:]
        if all(p is not None for p in parts):
            del self.parts[msg_id]
            return msg_id, b"".join(parts)
        return None


async def serve_phone(address: str, gateway: str, http: httpx.AsyncClient):
    """Hold one phone's Bluetooth link open and answer its requests until it goes out of range."""
    # Never use Windows' cached copy of the phone's Bluetooth layout: after the app is updated it points at the
    # old layout ("Characteristic ... was not found") and every link fails. Read it fresh from the phone.
    async with BleakClient(address, timeout=15, winrt={"use_cached_services": False}) as client:
        size = payload(client.mtu_size or 23)
        log.info("phone %s attached over Bluetooth (mtu %s)", address, client.mtu_size)
        write_lock = asyncio.Lock()
        rebuild = Reassembler()
        mine: dict[int, asyncio.Future] = {}     # requests this laptop sent to the phone (SYNC / PUSH)
        next_id = [0xC000]

        async def ask_phone(obj: dict) -> dict:
            """Send the phone a request and wait for its answer (the phone handles SYNC / PUSH)."""
            next_id[0] = 0xC000 + (next_id[0] + 1 - 0xC000) % 0x3FFF
            mid = next_id[0]
            fut = asyncio.get_running_loop().create_future(); mine[mid] = fut
            async with write_lock:
                for c in chunks(mid, json.dumps(obj).encode(), size):
                    await client.write_gatt_char(DOWN, c, response=True)
            try:
                return await asyncio.wait_for(fut, 20)
            finally:
                mine.pop(mid, None)

        async def handle(msg_id: int, raw: bytes):
            try:
                req = json.loads(raw)
                if "m" not in req:      # a response to one of our requests, not a request
                    if msg_id in mine and not mine[msg_id].done():
                        mine[msg_id].set_result(req)
                    return
                r = await http.request(req["m"], gateway + req["p"], content=req.get("b"),
                                       headers={"Content-Type": "application/json"} if req.get("b") else None)
                out = {"c": r.status_code, "t": r.text}
            except Exception as e:  # the phone gets a clear error instead of a hang
                out = {"c": 502, "t": json.dumps({"detail": {"code": "bridge", "detail": str(e)}})}
            async with write_lock:
                for c in chunks(msg_id, json.dumps(out).encode(), size):
                    await client.write_gatt_char(DOWN, c, response=True)

        def on_up(_, data: bytearray):
            done = rebuild.add(bytes(data))
            if done:
                asyncio.get_running_loop().create_task(handle(*done))

        await client.start_notify(UP, on_up)
        # Tell the phone this link is a gateway (phones linking to each other say "phone").
        async with write_lock:
            for c in chunks(0, json.dumps({"m": "HELLO", "role": "gateway"}).encode(), size):
                await client.write_gatt_char(DOWN, c, response=True)
        # Then swap carried items with the phone, the same way phones swap with each other.
        # A link is only kept while it works. A dead link (the phone restarted its Bluetooth service,
        # walked away, or Windows closed the handle) is dropped at once, and the scanner reconnects fresh.
        silent = 0
        while client.is_connected:
            try:
                taken, given = await swap_with_phone(ask_phone, gateway, http)
                silent = 0
                log.info("swap with phone %s: took %d, gave %d", address, taken, given)
            except (asyncio.TimeoutError, KeyError) as e:
                silent += 1
                log.info("swap with phone %s: no usable reply (%s)", address, e or "timeout")
            except Exception as e:
                log.info("link to phone %s is dead (%r); reconnecting", address, e)
                break
            # Health check: Windows can keep reporting "connected" for a link whose handles are gone.
            try:
                await asyncio.wait_for(client.read_gatt_char(UP), 5)
            except Exception as e:
                log.info("link to phone %s stopped responding (%r); reconnecting", address, e)
                break
            await asyncio.sleep(4 if silent < 2 else 8)   # a phone that doesn't answer swaps still swaps by itself
    log.info("phone %s link closed", address)


async def swap_with_phone(ask_phone, gateway: str, http: httpx.AsyncClient) -> tuple[int, int]:
    """One SYNC/PUSH round between this laptop's node and a phone over Bluetooth."""
    state = (await http.get(gateway + "/v1/mesh/state")).json()
    r = await ask_phone({"m": "SYNC", "hops": state["hops"], "ids": state["ids"]})
    if r.get("c") != 200 or "ids" not in r:
        raise KeyError(f"reply c={r.get('c')} {str(r.get('t', ''))[:120]}")
    taken = 0
    if r.get("items"):
        taken = (await http.post(gateway + "/v1/mesh/push", json={"items": r["items"]})).json().get("accepted", 0)
    give = (await http.post(gateway + "/v1/mesh/sync", json={"ids": r["ids"]})).json()["items"]
    if give:
        await ask_phone({"m": "PUSH", "items": give})
    return taken, len(give)


async def main(gateway: str):
    serving: dict[str, asyncio.Task] = {}
    async with httpx.AsyncClient(timeout=40) as http:
        log.info("listening for PHANTOM beacons; gateway %s", gateway)
        while True:
            found = await BleakScanner.discover(timeout=4, service_uuids=[SERVICE], return_adv=True)
            for d, adv in found.values():
                # Phones change their Bluetooth address for privacy; their PHANTOM number doesn't change.
                # One link per phone: key by number (from the beacon), falling back to the address for old apps.
                md = adv.manufacturer_data.get(0xFFFF)
                who = md[1:].decode(errors="replace") if md and len(md) > 1 else d.address
                if who not in serving or serving[who].done():
                    async def run(addr=d.address, who=who):
                        try:
                            await serve_phone(addr, gateway, http)
                        except Exception as e:
                            log.info("link to phone %s (%s) dropped: %s", who, addr, e)
                    serving[who] = asyncio.create_task(run())
            await asyncio.sleep(1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--gateway", default="http://127.0.0.1:8080")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    asyncio.run(main(ap.parse_args().gateway.rstrip("/")))
