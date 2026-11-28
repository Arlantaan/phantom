"""The operator node's state: jobs, per-device replay windows, and an append-only hash-chained ledger.

SQLite, one file per operator. Every state change also writes a ledger entry, and each entry commits
to the previous one, so the history can be checked later by anyone holding the operator's public key.
"""

import hashlib
import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from cryptography.hazmat.primitives import serialization

from . import protocol as P

CACHE_TTL_MS = 24 * 3600 * 1000
CLAIM_TIMEOUT_MS = 2 * 60 * 1000
ROUTES = {"on-device", "cloud", "cache"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
  id TEXT PRIMARY KEY, device TEXT NOT NULL, seq INTEGER NOT NULL, qhash TEXT NOT NULL,
  question TEXT NOT NULL, lang TEXT NOT NULL, envelope TEXT NOT NULL,
  state TEXT NOT NULL,             -- queued | claimed | answered
  same_as TEXT,                    -- duplicate work: the job whose answer this one shares
  received_ms INTEGER NOT NULL, claimed_ms INTEGER, answered_ms INTEGER,
  answer TEXT, route TEXT, model TEXT, answer_sig TEXT,
  image TEXT,                      -- sha256 of the attached photo in DATA_DIR/images, or NULL
  UNIQUE (device, seq)
);
CREATE INDEX IF NOT EXISTS jobs_qhash ON jobs (qhash, state);
CREATE TABLE IF NOT EXISTS mail (
  n INTEGER PRIMARY KEY AUTOINCREMENT,   -- local order, the cursor other gateways sync from
  id TEXT UNIQUE NOT NULL, sender TEXT NOT NULL, seq INTEGER NOT NULL, recipient TEXT NOT NULL,
  envelope TEXT NOT NULL, via TEXT NOT NULL, received_ms INTEGER NOT NULL,
  UNIQUE (sender, seq)
);
CREATE INDEX IF NOT EXISTS mail_recipient ON mail (recipient, n);
CREATE TABLE IF NOT EXISTS carry (
  n INTEGER PRIMARY KEY AUTOINCREMENT,   -- every signed item this node carries, of every kind, in arrival order
  id TEXT UNIQUE NOT NULL, kind TEXT NOT NULL, device TEXT NOT NULL, seq INTEGER NOT NULL,
  envelope TEXT NOT NULL, received_ms INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS ledger (
  n INTEGER PRIMARY KEY, ts INTEGER NOT NULL, event TEXT NOT NULL, data TEXT NOT NULL,
  prev TEXT NOT NULL, hash TEXT NOT NULL, sig TEXT NOT NULL
);
"""


class Store:
    def __init__(self, data_dir: Path, node_name: str = "operator"):
        self.dir = Path(data_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(self.dir / "node.db", check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        cols = [r["name"] for r in self.db.execute("PRAGMA table_info(jobs)")]
        if "image" not in cols:   # a database from before photo questions keeps working
            self.db.execute("ALTER TABLE jobs ADD COLUMN image TEXT")
        self.key = self._load_key()
        self.pub = P.spki(self.key)
        self.node_id = P.fingerprint(self.pub)
        self.name = node_name
        # The console shows "chain verified" every 1.5 s. Re-checking every signature each time made the
        # station unusable once the ledger grew (17k entries: 55 s a check). Each entry is now checked once
        # and remembered; verify_ledger() is still the full audit.
        self._vlock = threading.Lock()
        self._v_n, self._v_prev, self._v_ok = 0, "0" * 64, True
        self.quiet_duplicates = 0   # repeated mesh copies: counted, not written to the ledger

    def _load_key(self):
        path = self.dir / "operator_key.pem"
        if path.exists():
            return serialization.load_pem_private_key(path.read_bytes(), password=None)
        key = P.new_key()
        path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                           serialization.NoEncryption()))
        return key

    # --- ledger -------------------------------------------------------------------------------

    def _log(self, event: str, data: dict) -> dict:
        last = self.db.execute("SELECT n, hash FROM ledger ORDER BY n DESC LIMIT 1").fetchone()
        n, prev = (last["n"] + 1, last["hash"]) if last else (1, "0" * 64)
        ts = now_ms()
        body = json.dumps({"n": n, "ts": ts, "event": event, "data": data, "prev": prev},
                          sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        h = hashlib.sha256(body.encode()).hexdigest()
        sig = P.sign_bytes(self.key, h.encode())
        self.db.execute("INSERT INTO ledger VALUES (?,?,?,?,?,?,?)",
                        (n, ts, event, json.dumps(data, ensure_ascii=False), prev, h, sig))
        return {"n": n, "event": event, "data": data, "hash": h}

    def ledger(self, since: int = 0, limit: int = 200) -> list[dict]:
        rows = self.db.execute("SELECT * FROM ledger WHERE n > ? ORDER BY n LIMIT ?", (since, limit))
        return [{**dict(r), "data": json.loads(r["data"])} for r in rows]

    def ledger_tail(self, limit: int = 200) -> list[dict]:
        """The newest entries, oldest first."""
        rows = self.db.execute("SELECT * FROM ledger ORDER BY n DESC LIMIT ?", (limit,)).fetchall()
        return [{**dict(r), "data": json.loads(r["data"])} for r in reversed(rows)]

    def ledger_still_ok(self) -> bool:
        """Fast check for the console: verify only the entries added since the last check."""
        if not self._vlock.acquire(blocking=False):
            return self._v_ok                      # a check is already running (e.g. the first, at start-up)
        try:
            if not self._v_ok:
                return False
            with self.lock:
                rows = self.db.execute("SELECT * FROM ledger WHERE n > ? ORDER BY n", (self._v_n,)).fetchall()
            prev = self._v_prev
            for r in rows:
                body = json.dumps({"n": r["n"], "ts": r["ts"], "event": r["event"], "data": json.loads(r["data"]),
                                   "prev": prev}, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
                h = hashlib.sha256(body.encode()).hexdigest()
                if r["prev"] != prev or r["hash"] != h or not P.verify_bytes(self.pub, h.encode(), P.b64d(r["sig"])):
                    self._v_ok = False
                    return False
                prev = h
                self._v_n, self._v_prev = r["n"], prev
            return True
        finally:
            self._vlock.release()

    def verify_ledger(self) -> bool:
        """Full audit: re-check every entry from the start."""
        prev = "0" * 64
        for r in self.db.execute("SELECT * FROM ledger ORDER BY n"):
            body = json.dumps({"n": r["n"], "ts": r["ts"], "event": r["event"], "data": json.loads(r["data"]),
                               "prev": prev}, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
            h = hashlib.sha256(body.encode()).hexdigest()
            if r["prev"] != prev or r["hash"] != h or not P.verify_bytes(self.pub, h.encode(), P.b64d(r["sig"])):
                return False
            prev = h
        return True

    # --- intake -------------------------------------------------------------------------------

    def submit(self, env: dict, relayed_by: str | None = None) -> tuple[str, dict]:
        """Accept a validated envelope. Returns (outcome, job), outcome in accepted|duplicate|cached|joined.

        Raises ProtocolError("replay") when the same device sequence number arrives with a different id.
        """
        with self.lock:
            existing = self._job(env["id"])
            if existing:
                if existing["envelope_raw"] != P.canonical(env).decode():
                    raise P.ProtocolError("replay", "message id reused with different content")
                self._log("DUPLICATE", {"id": env["id"], "via": relayed_by})
                return "duplicate", existing
            if self._seq_used(env["device"], env["seq"]):
                self._log("REJECTED", {"id": env["id"], "device": env["device"], "seq": env["seq"], "reason": "replay"})
                raise P.ProtocolError("replay", f"device already used sequence number {env['seq']}")

            q, lang = env["body"]["q"], env["body"].get("lang", "en")
            qh = P.question_hash(q, lang)
            # Only a photo this station received itself counts: another device can't point at a stored photo.
            img = env["body"].get("img") if env["device"] == self.node_id else None
            if img:   # a shared answer only matches the same question about the same photo
                qh = hashlib.sha256(f"{qh}\n{img}".encode()).hexdigest()
            t = now_ms()
            same = self.db.execute(
                "SELECT * FROM jobs WHERE qhash=? AND same_as IS NULL AND "
                "(state!='answered' OR answered_ms > ?) ORDER BY received_ms DESC LIMIT 1",
                (qh, t - CACHE_TTL_MS)).fetchone()
            leader = dict(same) if same else None
            outcome = "accepted"
            self.db.execute(
                "INSERT INTO jobs (id, device, seq, qhash, question, lang, envelope, state, same_as, received_ms, image) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (env["id"], env["device"], env["seq"], qh, q, lang, P.canonical(env).decode(),
                 "queued", leader["id"] if leader else None, t, img or None))
            self._log("ACCEPTED", {"id": env["id"], "device": env["device"], "seq": env["seq"], "via": relayed_by})
            if leader and leader["state"] == "answered":
                self._answer_row(env["id"], leader["answer"], "cache", leader["model"])
                self._log("CACHE_HIT", {"id": env["id"], "from": leader["id"]})
                outcome = "cached"
            elif leader:
                self._log("JOINED", {"id": env["id"], "leader": leader["id"]})
                outcome = "joined"
            return outcome, self._job(env["id"])

    def _seq_used(self, device: str, seq: int) -> bool:
        """A device's sequence numbers are shared by all its messages, of every kind."""
        return bool(self.db.execute("SELECT 1 FROM jobs WHERE device=? AND seq=? UNION "
                                    "SELECT 1 FROM mail WHERE sender=? AND seq=? UNION "
                                    "SELECT 1 FROM carry WHERE device=? AND seq=?",
                                    (device, seq, device, seq, device, seq)).fetchone())

    # --- one role for every device: carry signed items, swap them with any PHANTOM peer -----------
    # A phone, a laptop or a rooftop box all run these same rules. Questions (ask), answers (ans) and
    # messages (msg) are the same signed items everywhere; this node also turns them into its local
    # work: a question becomes a job its own AI can answer, an answer settles a waiting job.

    def accept(self, env: dict, from_peer: str | None = None, quiet: bool = False) -> tuple[str, dict | None]:
        """Take a validated envelope of any kind, from a phone, a peer node or HTTP.

        Returns (outcome, job-or-None). Raises ProtocolError on replay or loop.
        """
        with self.lock:
            row = self.db.execute("SELECT envelope FROM carry WHERE id=?", (env["id"],)).fetchone()
            if row:
                if P.canonical(json.loads(row["envelope"])) != P.canonical(env):
                    raise P.ProtocolError("replay", "message id reused with different content")
                if quiet:   # a mesh peer re-sending what we already carry: normal, not worth a ledger entry
                    self.quiet_duplicates += 1
                else:
                    self._log("DUPLICATE", {"id": env["id"], "via": from_peer})
                return "duplicate", self._job(env["id"])
            job = None
            if env["kind"] == "ask":
                outcome, job = self.submit(env, relayed_by=from_peer)
            elif env["kind"] == "msg":
                via = list(env.get("via", [])) + ([from_peer] if from_peer else [])
                outcome = self.submit_mail(env, via=via, carried_by=from_peer)
            else:  # ans: someone's signed answer to a question
                if self._seq_used(env["device"], env["seq"]):
                    self._log("REJECTED", {"id": env["id"], "device": env["device"], "seq": env["seq"], "reason": "replay"})
                    raise P.ProtocolError("replay", f"device already used sequence number {env['seq']}")
                outcome = "accepted"
            self._carry_insert(env)
            if env["kind"] == "ans":
                self._settle(env)
            if from_peer and outcome != "duplicate":
                self._log("CARRIED", {"id": env["id"], "kind": env["kind"], "from": from_peer})
            return outcome, job

    def _carry_insert(self, env: dict):
        self.db.execute("INSERT OR IGNORE INTO carry (id, kind, device, seq, envelope, received_ms) VALUES (?,?,?,?,?,?)",
                        (env["id"], env["kind"], env["device"], env["seq"],
                         json.dumps({k: v for k, v in env.items() if k != "via"}, ensure_ascii=False), now_ms()))

    def _settle(self, ans: dict):
        """A device's answer reached this node: settle the matching job if it is still waiting."""
        b = ans["body"]
        job = self._job(b["for"])
        if not job or job["same_as"] or job["state"] == "answered" or b.get("route") not in ("on-device", "cloud"):
            return
        self.answer(job["id"], b["text"], b["route"], f"{b.get('model', 'unknown')} via {ans['device'][:8]}",
                    credit_to=ans["device"], announce=False)

    def _next_seq(self) -> int:
        row = self.db.execute("SELECT v FROM meta WHERE k='seq'").fetchone()
        n = int(row["v"]) + 1 if row else 1
        self.db.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('seq', ?)", (str(n),))
        return n

    def _announce(self, job_id: str, text: str, route: str, model: str):
        """This node produced an answer: publish it as a signed item so it travels the mesh like any other."""
        pub = self.pub
        env = {"v": P.VERSION, "id": str(uuid.uuid4()), "kind": "ans", "device": self.node_id, "pub": P.b64e(pub),
               "seq": self._next_seq(), "ts": now_ms(),
               "body": {"for": job_id, "text": text, "route": route, "model": model or "unknown"}}
        env["sig"] = P.sign_bytes(self.key, P.canonical(env))
        self._carry_insert(env)

    def guest_ask(self, client: str, question: str, image_sha: str | None = None) -> dict:
        """A phone with no PHANTOM app asked through the station's web page. The station signs the question
        on the phone's behalf (a browser page on plain Wi-Fi can't hold a key safely) and keeps who asked."""
        with self.lock:
            pub = self.pub
            body = {"q": question, "lang": "auto", "guest": client}
            if image_sha:
                body["img"] = image_sha
            env = {"v": P.VERSION, "id": str(uuid.uuid4()), "kind": "ask", "device": self.node_id, "pub": P.b64e(pub),
                   "seq": self._next_seq(), "ts": now_ms(), "body": body}
            env["sig"] = P.sign_bytes(self.key, P.canonical(env))
            if image_sha:
                # A photo question stays on this station: the photo never travels the mesh, so the
                # question must not either. submit() queues it locally without touching carry.
                self.submit(env)
            else:
                self.accept(env, from_peer=None)
            return env

    def mesh_ids(self, limit: int = 150) -> list[str]:
        rows = self.db.execute("SELECT id FROM carry ORDER BY n DESC LIMIT ?", (limit,)).fetchall()
        return [r["id"] for r in reversed(rows)]

    def mesh_missing(self, their_ids, limit: int = 12) -> list[dict]:
        """Items the other device lacks, newest first, at most `limit` (one exchange stays small)."""
        theirs = set(their_ids)
        out = []
        for r in self.db.execute("SELECT id, envelope FROM carry WHERE received_ms > ? ORDER BY n DESC",
                                 (now_ms() - CACHE_TTL_MS,)):
            if r["id"] not in theirs:
                out.append(json.loads(r["envelope"]))
                if len(out) >= limit:
                    break
        return out

    # --- person-to-person mail: carried by whatever path exists -----------------------------------

    def submit_mail(self, env: dict, via: list[str], carried_by: str | None = None) -> str:
        """Accept a validated msg envelope. Returns accepted | duplicate. Raises ProtocolError on replay/loops.

        `via` is the list of nodes it already passed through; this node is appended when it is passed on.
        """
        with self.lock:
            row = self.db.execute("SELECT envelope FROM mail WHERE id=?", (env["id"],)).fetchone()
            if row:
                if P.canonical(json.loads(row["envelope"])) != P.canonical(env):
                    raise P.ProtocolError("replay", "message id reused with different content")
                self._log("DUPLICATE", {"id": env["id"], "via": carried_by})
                return "duplicate"
            if self.node_id in via:
                raise P.ProtocolError("loop", "message already passed through this node")
            if len(via) >= P.MAX_HOPS:
                raise P.ProtocolError("loop", "too many hops")
            if self._seq_used(env["device"], env["seq"]):
                self._log("REJECTED", {"id": env["id"], "device": env["device"], "seq": env["seq"], "reason": "replay"})
                raise P.ProtocolError("replay", f"device already used sequence number {env['seq']}")
            self.db.execute("INSERT INTO mail (id, sender, seq, recipient, envelope, via, received_ms) VALUES (?,?,?,?,?,?,?)",
                            (env["id"], env["device"], env["seq"], env["body"]["to"],
                             json.dumps({k: v for k, v in env.items() if k != "via"}, ensure_ascii=False),
                             json.dumps(via), now_ms()))
            self._log("MAIL", {"id": env["id"], "from": env["device"], "to": env["body"]["to"], "hops": len(via)})
            if carried_by:
                # The node that handed it over did real work: it carried a message that was new here.
                self._log("CARRY_CREDIT", {"to": carried_by, "for": env["id"], "units": 1})
            return "accepted"

    def inbox(self, recipient: str, since: int = 0) -> list[dict]:
        rows = self.db.execute("SELECT n, envelope, via, received_ms FROM mail WHERE recipient=? AND n>? ORDER BY n",
                               (recipient, since))
        return [{"n": r["n"], "envelope": json.loads(r["envelope"]), "via": json.loads(r["via"]),
                 "received_ms": r["received_ms"]} for r in rows]

    def bundle(self, since: int = 0, limit: int = 200) -> list[dict]:
        """Everything this node holds, for another node to carry onward (store-and-forward, flooding)."""
        rows = self.db.execute("SELECT n, envelope, via FROM mail WHERE n>? ORDER BY n LIMIT ?", (since, limit))
        return [{"n": r["n"], "envelope": json.loads(r["envelope"]), "via": json.loads(r["via"])} for r in rows]

    def report(self, device: str, text: str):
        with self.lock:
            self._log("DEVICE_REPORT", {"device": device, "text": text})

    def reject(self, msg_id, reason: str):
        """Record a message that failed validation (bad signature, wrong identity, malformed)."""
        with self.lock:
            self._log("REJECTED", {"id": msg_id if isinstance(msg_id, str) else None, "reason": reason})

    # --- work ---------------------------------------------------------------------------------

    def claim(self, worker: str, min_age_ms: int = 0, claim_timeout_ms: int = CLAIM_TIMEOUT_MS,
              with_images: bool = True, plain_only: bool = False, device: str | None = None) -> dict | None:
        """Hand the oldest unclaimed job to a worker. Stale claims are re-offered.

        Workers are the operator's browser, or any attached phone lending its own connection (uplink).
        `min_age_ms` lets the operator's own machine try first; a phone only gets jobs that are waiting.
        `with_images=False` skips photo questions: a helper phone would get the words without the photo.
        `plain_only=True` skips tool requests ([[translate ...]], [[summarize]]...): only the station's Chrome
        can run those, so a helper phone would answer the raw request as if it were a question.
        `device`: only that device's own questions (a phone answering its own, with its own data).
        """
        with self.lock:
            t = now_ms()
            row = self.db.execute(
                "SELECT id FROM jobs WHERE same_as IS NULL AND received_ms <= ? AND "
                "(state='queued' OR (state='claimed' AND claimed_ms < ?))" +
                ("" if with_images else " AND image IS NULL") +
                (" AND question NOT LIKE '[[%'" if plain_only else "") +
                (" AND device = ?" if device else "") + " ORDER BY received_ms LIMIT 1",
                (t - min_age_ms, t - claim_timeout_ms, *([device] if device else []))).fetchone()
            if not row:
                return None
            self.db.execute("UPDATE jobs SET state='claimed', claimed_ms=? WHERE id=?", (t, row["id"]))
            self._log("CLAIMED", {"id": row["id"], "worker": worker})
            return self._job(row["id"])

    def release(self, job_id: str, reason: str) -> None:
        """Put a claimed job back in the queue, e.g. when the model call failed."""
        with self.lock:
            cur = self.db.execute("UPDATE jobs SET state='queued', claimed_ms=NULL WHERE id=? AND state='claimed'", (job_id,))
            if cur.rowcount:
                self._log("RELEASED", {"id": job_id, "reason": reason[:200]})

    def answer(self, job_id: str, text: str, route: str, model: str, credit_to: str | None = None,
               announce: bool = True) -> dict:
        if route not in ROUTES - {"cache"}:
            raise ValueError("route must be on-device or cloud")
        with self.lock:
            job = self._job(job_id)
            if not job or job["same_as"]:
                raise KeyError(job_id)
            if job["state"] == "answered":
                return job
            self._answer_row(job_id, text, route, model)
            self._log("ANSWERED", {"id": job_id, "route": route, "model": model, "chars": len(text)})
            followers = [r["id"] for r in self.db.execute("SELECT id FROM jobs WHERE same_as=? AND state!='answered'", (job_id,))]
            for f in followers:
                self._answer_row(f, text, "cache", model)
                self._announce(f, text, route, model)        # their askers may only be reachable through the mesh
            if announce:
                self._announce(job_id, text, route, model)
            if followers:
                self._log("SHARED", {"id": job_id, "with": followers})
            # One credit per unique piece of work, never per copy: duplicates and cache hits earn nothing.
            # Credit goes to whoever did the work: this gateway, or a phone that lent its own connection.
            self._log("CREDIT", {"to": credit_to or self.node_id, "for": job_id, "units": 1, "route": route})
            return self._job(job_id)

    def _answer_row(self, job_id: str, text: str, route: str, model: str | None):
        payload = json.dumps({"id": job_id, "answer": text, "route": route, "model": model, "node": self.node_id},
                             sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        self.db.execute("UPDATE jobs SET state='answered', answered_ms=?, answer=?, route=?, model=?, answer_sig=? "
                        "WHERE id=?", (now_ms(), text, route, model, P.sign_bytes(self.key, payload.encode()), job_id))

    # --- reads --------------------------------------------------------------------------------

    def _job(self, job_id: str) -> dict | None:
        r = self.db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["envelope_raw"] = d.pop("envelope")
        return d

    def job(self, job_id: str) -> dict | None:
        return self._job(job_id)

    def jobs(self, limit: int = 100) -> list[dict]:
        """Newest first. `who` is the asker: the phone's PHANTOM id, or for a phone using the web page, its
        browser id (the station signs those questions itself, so `device` alone would lump them together)."""
        out = []
        for r in self.db.execute(
                "SELECT id, device, seq, question, lang, state, same_as, received_ms, answered_ms, route, model, answer, "
                "image, envelope FROM jobs ORDER BY received_ms DESC LIMIT ?", (limit,)):
            d = dict(r)
            guest = None
            if d["device"] == self.node_id:
                try:
                    guest = json.loads(d["envelope"])["body"].get("guest")
                except (ValueError, KeyError, TypeError):
                    pass
            del d["envelope"]
            d["who"] = f"web:{guest}" if guest else d["device"]
            out.append(d)
        return out

    def stats(self) -> dict:
        q = lambda sql: self.db.execute(sql).fetchone()[0]
        return {
            "jobs": q("SELECT COUNT(*) FROM jobs"),
            "queued": q("SELECT COUNT(*) FROM jobs WHERE state!='answered'"),
            # Phones that use the web page share the station's id, so count them by their browser id.
            "devices": self.db.execute(
                "SELECT COUNT(DISTINCT CASE WHEN device=? THEN 'web:' || COALESCE(json_extract(envelope, '$.body.guest'), '') "
                "ELSE device END) FROM jobs", (self.node_id,)).fetchone()[0],
            "on_device": q("SELECT COUNT(*) FROM jobs WHERE route='on-device'"),
            "cloud": q("SELECT COUNT(*) FROM jobs WHERE route='cloud'"),
            "shared": q("SELECT COUNT(*) FROM jobs WHERE route='cache'"),
            "rejected": q("SELECT COUNT(*) FROM ledger WHERE event='REJECTED'"),
            "duplicates": q("SELECT COUNT(*) FROM ledger WHERE event='DUPLICATE'") + self.quiet_duplicates,
            "credits": q("SELECT COUNT(*) FROM ledger WHERE event IN ('CREDIT','CARRY_CREDIT')"),
            "mail": q("SELECT COUNT(*) FROM mail"),
            "carried": q("SELECT COUNT(*) FROM ledger WHERE event='CARRIED'"),
            "mesh_items": q("SELECT COUNT(*) FROM carry"),
            "photos": q("SELECT COUNT(*) FROM jobs WHERE image IS NOT NULL"),
        }


def now_ms() -> int:
    return int(time.time() * 1000)
