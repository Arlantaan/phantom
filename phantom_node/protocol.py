"""PHANTOM wire protocol, v1.

A message is a JSON envelope signed by the device that wrote it. Identity is the device's own
P-256 key pair: no SIM, no account, no registry. See PROTOCOL.md.
"""

import base64
import hashlib
import json
import time
import uuid

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

VERSION = 1
KINDS = {"ask", "msg", "ans"}
MAX_HOPS = 16  # a message relayed through more nodes than this is dropped (loop guard)
MAX_QUESTION_CHARS = 2000
MAX_FUTURE_SKEW_MS = 5 * 60 * 1000
UNSIGNED_FIELDS = {"sig", "via"}  # "via" is the relay path, appended by relays, so it can't be signed


class ProtocolError(ValueError):
    def __init__(self, code: str, detail: str):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


def b64e(b: bytes) -> str:
    return base64.b64encode(b).decode()


def b64d(s: str) -> bytes:
    return base64.b64decode(s, validate=True)


def canonical(obj: dict) -> bytes:
    """The exact bytes that are signed: every field except sig/via, keys sorted, no whitespace, UTF-8."""
    signed = {k: v for k, v in obj.items() if k not in UNSIGNED_FIELDS}
    return json.dumps(signed, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def fingerprint(spki_der: bytes) -> str:
    """Device id: first 16 bytes of SHA-256 over the public key, base64url without padding."""
    return base64.urlsafe_b64encode(hashlib.sha256(spki_der).digest()[:16]).decode().rstrip("=")


_CONTRACTIONS = {"where's": "where is", "what's": "what is", "who's": "who is", "how's": "how is",
                 "when's": "when is", "it's": "it is", "i'm": "i am", "can't": "cannot", "don't": "do not",
                 "isn't": "is not", "whats": "what is", "wheres": "where is"}
_POLITE = {"please", "pls", "plz", "hi", "hello", "hey", "kindly"}


def normalize_question(q: str) -> str:
    """The same question asked a little differently gets the same key, so it is answered once and shared:
    "Where's gate B4?" = "where is gate b4" = "Hi, where is Gate B4 please". Only spelling noise is
    dropped (case, punctuation, contractions, greetings), never words that change the meaning."""
    import re
    words = [_CONTRACTIONS.get(w, w) for w in q.lower().replace("’", "'").split()]
    text = re.sub(r"[^\w\s']", " ", " ".join(words)).replace("'", "")
    core = [w for w in text.split() if w not in _POLITE]
    return " ".join(core or text.split())


def question_hash(q: str, lang: str) -> str:
    return hashlib.sha256(f"{lang}\n{normalize_question(q)}".encode()).hexdigest()


# --- keys --------------------------------------------------------------------------------------

def new_key() -> ec.EllipticCurvePrivateKey:
    return ec.generate_private_key(ec.SECP256R1())


def spki(key) -> bytes:
    pub = key.public_key() if isinstance(key, ec.EllipticCurvePrivateKey) else key
    return pub.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)


def sign_bytes(key: ec.EllipticCurvePrivateKey, data: bytes) -> str:
    return b64e(key.sign(data, ec.ECDSA(hashes.SHA256())))


def verify_bytes(spki_der: bytes, data: bytes, sig: bytes) -> bool:
    """Accepts DER signatures (Android, Java) and raw 64-byte r||s signatures (WebCrypto)."""
    try:
        pub = serialization.load_der_public_key(spki_der)
    except ValueError:
        return False
    if not isinstance(pub, ec.EllipticCurvePublicKey) or not isinstance(pub.curve, ec.SECP256R1):
        return False
    if len(sig) == 64:
        sig = encode_dss_signature(int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:], "big"))
    try:
        pub.verify(sig, data, ec.ECDSA(hashes.SHA256()))
        return True
    except InvalidSignature:
        return False


# --- envelopes ---------------------------------------------------------------------------------

def make_msg(key, seq: int, to: str, text: str, ts: int | None = None) -> dict:
    """Build and sign a person-to-person message."""
    pub = spki(key)
    env = {"v": VERSION, "id": str(uuid.uuid4()), "kind": "msg", "device": fingerprint(pub), "pub": b64e(pub),
           "seq": seq, "ts": ts if ts is not None else int(time.time() * 1000), "body": {"to": to, "text": text}}
    env["sig"] = sign_bytes(key, canonical(env))
    return env


def make_ask(key, seq: int, question: str, lang: str = "en", ts: int | None = None) -> dict:
    """Build and sign an ask envelope. Used by tests and the reference client."""
    pub = spki(key)
    env = {"v": VERSION, "id": str(uuid.uuid4()), "kind": "ask", "device": fingerprint(pub), "pub": b64e(pub),
           "seq": seq, "ts": ts if ts is not None else int(time.time() * 1000),
           "body": {"q": question, "lang": lang}}
    env["sig"] = sign_bytes(key, canonical(env))
    return env


def validate(env: dict, now_ms: int | None = None) -> dict:
    """Check shape, identity and signature. Returns the envelope; raises ProtocolError otherwise.

    Replay and duplicate checks need history, so the store does them, not this function.
    """
    if not isinstance(env, dict):
        raise ProtocolError("malformed", "envelope must be a JSON object")
    if env.get("v") != VERSION:
        raise ProtocolError("version", f"unsupported version {env.get('v')!r}")
    if env.get("kind") not in KINDS:
        raise ProtocolError("malformed", f"unknown kind {env.get('kind')!r}")
    for field, typ in (("id", str), ("device", str), ("pub", str), ("seq", int), ("ts", int), ("body", dict),
                       ("sig", str)):
        if not isinstance(env.get(field), typ) or isinstance(env.get(field), bool):
            raise ProtocolError("malformed", f"field {field!r} missing or wrong type")
    try:
        uuid.UUID(env["id"])
    except ValueError:
        raise ProtocolError("malformed", "id must be a UUID")
    if env["seq"] < 1:
        raise ProtocolError("malformed", "seq must be >= 1")
    if env["kind"] == "ask":
        q, lang = env["body"].get("q"), env["body"].get("lang", "en")
        if not isinstance(q, str) or not q.strip() or len(q) > MAX_QUESTION_CHARS:
            raise ProtocolError("malformed", f"body.q must be 1-{MAX_QUESTION_CHARS} characters")
        if not isinstance(lang, str) or not 2 <= len(lang) <= 10:
            raise ProtocolError("malformed", "body.lang must be a language code")
    elif env["kind"] == "ans":  # a device's signed answer to someone's question
        b = env["body"]
        try:
            uuid.UUID(str(b.get("for")))
        except ValueError:
            raise ProtocolError("malformed", "body.for must be the question's id")
        if not isinstance(b.get("text"), str) or not b["text"].strip() or len(b["text"]) > 20000:
            raise ProtocolError("malformed", "body.text must be 1-20000 characters")
        if b.get("route") not in ("on-device", "cloud"):
            raise ProtocolError("malformed", "body.route must be on-device or cloud")
        if not isinstance(b.get("model", ""), str) or len(b.get("model", "")) > 100:
            raise ProtocolError("malformed", "body.model must be a short string")
    else:  # msg: one person to another, addressed by PHANTOM number (the recipient's device id)
        to, text = env["body"].get("to"), env["body"].get("text")
        if not isinstance(to, str) or not 16 <= len(to) <= 32 or not all(c.isalnum() or c in "-_" for c in to):
            raise ProtocolError("malformed", "body.to must be a PHANTOM number")
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_QUESTION_CHARS:
            raise ProtocolError("malformed", f"body.text must be 1-{MAX_QUESTION_CHARS} characters")
    via = env.get("via", [])
    if not isinstance(via, list) or not all(isinstance(x, str) for x in via) or len(via) > MAX_HOPS:
        raise ProtocolError("malformed", "via must be a list of at most 16 node ids")
    try:
        pub, sig = b64d(env["pub"]), b64d(env["sig"])
    except ValueError:
        raise ProtocolError("malformed", "pub and sig must be base64")
    if fingerprint(pub) != env["device"]:
        raise ProtocolError("identity", "device id does not match its public key")
    if not verify_bytes(pub, canonical(env), sig):
        raise ProtocolError("signature", "signature does not verify")
    now_ms = now_ms if now_ms is not None else int(time.time() * 1000)
    if env["ts"] > now_ms + MAX_FUTURE_SKEW_MS:
        raise ProtocolError("clock", "timestamp is in the future")
    return env
