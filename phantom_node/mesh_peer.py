"""A second PHANTOM phone, played by this laptop's Bluetooth radio, for testing the phone-to-phone mesh
with only one real phone.

It links to a PHANTOM phone exactly as another phone would (HELLO role "phone"), then swaps signed
envelopes with it (SYNC / PUSH) every few seconds, using the same rules as the Android app.

    # the laptop "phone" has internet and answers questions it carries, for anyone:
    python -m phantom_node.mesh_peer --internet
    # the laptop "phone" has no internet and asks a question, to be answered by the real phone:
    python -m phantom_node.mesh_peer --ask "How do I purify river water?"
    # send a message to a PHANTOM number through the mesh:
    python -m phantom_node.mesh_peer --to <number> --say "Hello through the mesh"
"""

import argparse
import asyncio
import json
import pathlib
import random
import time
import uuid

import httpx
from bleak import BleakClient, BleakScanner
from cryptography.hazmat.primitives import serialization

from . import protocol as P
from .ble_bridge import DOWN, SERVICE, UP, Reassembler, chunks, payload

MAKER = 0xFFFF
DATA = pathlib.Path(__file__).resolve().parent.parent / "data" / "mesh_peer"
FIREBASE = ("https://firebasevertexai.googleapis.com/v1beta/projects/phantom-251cd/models/"
            "gemini-3.5-flash-lite:generateContent")
API_KEY = "AIzaSyCsK71HWaReXMKIAO319kVxHyMSYxoITy8"   # project identifier (not a secret), see firebase-config.js
INSTRUCTION = ("You answer questions for people who reach you through PHANTOM, a network that works "
               "without a SIM or mobile data. Be practical and short: at most 6 sentences. For health questions, give "
               "safe first steps and say when to go to a health centre. Never invent phone numbers.\n\nQuestion: ")


class Phone:
    """This laptop's PHANTOM identity and the envelopes it carries."""

    def __init__(self):
        DATA.mkdir(parents=True, exist_ok=True)
        kp = DATA / "key.pem"
        if kp.exists():
            self.key = serialization.load_pem_private_key(kp.read_bytes(), None)
        else:
            self.key = P.new_key()
            kp.write_bytes(self.key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                  serialization.NoEncryption()))
        self.number = P.fingerprint(P.spki(self.key))
        self.items: dict[str, dict] = {}

    def sign(self, kind: str, body: dict) -> dict:
        seq_file = DATA / "seq"
        seq = int(seq_file.read_text()) + 1 if seq_file.exists() else 1
        seq_file.write_text(str(seq))
        pub = P.spki(self.key)
        env = {"v": 1, "id": str(uuid.uuid4()), "kind": kind, "device": self.number, "pub": P.b64e(pub),
               "seq": seq, "ts": int(time.time() * 1000), "body": body}
        env["sig"] = P.sign_bytes(self.key, P.canonical(env))
        return env

    def add(self, env: dict, source: str) -> bool:
        if env.get("id") in self.items:
            return False
        try:
            pub = P.b64d(env["pub"])
            if P.fingerprint(pub) != env["device"] or not P.verify_bytes(pub, P.canonical(env), P.b64d(env["sig"])):
                print(f"  ✗ dropped an envelope with a bad signature from {source}")
                return False
        except (KeyError, ValueError):
            return False
        self.items[env["id"]] = env
        b = env["body"]
        who = env["device"][:8]
        if env["kind"] == "ask":
            print(f"  ← carried question from {who}: {b.get('q')!r}")
        elif env["kind"] == "ans":
            print(f"  ← carried ANSWER by {who} ({b.get('route')}) for {b.get('for', '')[:8]}:\n     {b.get('text')}")
        elif env["kind"] == "msg":
            to_me = " (FOR ME)" if b.get("to") == self.number else ""
            print(f"  ← carried message from {who}{to_me}: {b.get('text')!r}")
        return True

    def missing_from(self, theirs) -> list[dict]:
        s = set(theirs)
        return [e for e in reversed(list(self.items.values())) if e["id"] not in s][:12]

    def unanswered(self) -> list[dict]:
        answered = {e["body"].get("for") for e in self.items.values() if e["kind"] == "ans"}
        return [e for e in self.items.values() if e["kind"] == "ask" and e["id"] not in answered]


async def find_phone():
    print("Looking for a PHANTOM phone (v0.5+) over Bluetooth…")
    while True:
        for d, adv in (await BleakScanner.discover(timeout=5, service_uuids=[SERVICE], return_adv=True)).values():
            data = adv.manufacturer_data.get(MAKER)
            if data:
                return d, data[0], data[1:].decode(errors="replace")
        print("  none yet (is PHANTOM 0.5 open on the phone, Bluetooth on?)")


async def main(a):
    me = Phone()
    hops = 0 if a.internet else 255
    print(f"Laptop playing a PHANTOM phone: number {me.number}, {'HAS' if a.internet else 'NO'} internet")
    mine = None
    if a.ask:
        mine = me.sign("ask", {"q": a.ask, "lang": "en"}); me.add(mine, "me")
    if a.say and a.to:
        me.add(me.sign("msg", {"to": a.to, "text": a.say}), "me")

    device, their_hops, their_number = await find_phone()
    print(f"Found phone {their_number}… (internet {'here' if their_hops == 0 else 'unknown' if their_hops == 255 else f'{their_hops} hops away'})")
    async with BleakClient(device, timeout=20) as client:
        size = (client.mtu_size or 23)
        pending: dict[int, asyncio.Future] = {}
        rebuild = Reassembler()
        lock = asyncio.Lock()
        next_id = random.randint(1000, 60000)

        def on_up(_, data):
            done = rebuild.add(bytes(data))
            if done:
                mid, raw = done
                msg = json.loads(raw)
                if "c" in msg and mid in pending:
                    pending.pop(mid).set_result(msg)

        async def request(obj: dict) -> dict:
            nonlocal next_id
            next_id = (next_id + 1) & 0xFFFF
            fut = asyncio.get_running_loop().create_future(); pending[next_id] = fut
            async with lock:
                for c in chunks(next_id, json.dumps(obj).encode(), payload(size)):
                    await client.write_gatt_char(DOWN, c, response=True)
            return await asyncio.wait_for(fut, 20)

        await client.start_notify(UP, on_up)
        await request({"m": "HELLO", "role": "phone", "number": me.number})
        print("Linked as a PHANTOM phone. Swapping every 4 s. Ctrl+C to stop.\n")
        async with httpx.AsyncClient(timeout=40) as http:
            while client.is_connected:
                r = await request({"m": "SYNC", "hops": hops, "ids": list(me.items)[-150:]})
                for e in r.get("items", []):
                    me.add(e, "phone")
                give = me.missing_from(r.get("ids", []))
                if give:
                    await request({"m": "PUSH", "items": give})
                    for e in give:
                        print(f"  → handed {e['kind']} {e['id'][:8]} to the phone")
                if a.internet:
                    for q in me.unanswered():
                        resp = await http.post(FIREBASE, headers={"x-goog-api-key": API_KEY},
                                               json={"contents": [{"role": "user", "parts": [{"text": INSTRUCTION + q["body"]["q"]}]}]})
                        text = resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
                        ans = me.sign("ans", {"for": q["id"], "text": text, "route": "cloud", "model": "gemini-3.5-flash-lite"})
                        me.add(ans, "me")
                        print(f"  ✓ answered {q['device'][:8]}'s question for them (cloud)")
                if mine and any(e["kind"] == "ans" and e["body"].get("for") == mine["id"] for e in me.items.values()):
                    print("\n✓ My question was answered by the phone, through the mesh.")
                    mine = None
                await asyncio.sleep(4)
    print("Phone left Bluetooth range.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--internet", action="store_true", help="this laptop 'phone' has internet and answers for others")
    ap.add_argument("--ask", help="ask a question through the mesh")
    ap.add_argument("--to", help="PHANTOM number to message")
    ap.add_argument("--say", help="message text")
    asyncio.run(main(ap.parse_args()))
