import copy

import pytest
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from fastapi.testclient import TestClient

from phantom_node import app as node
from phantom_node import protocol as P
from phantom_node.store import Store


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(node, "store", Store(tmp_path, "test-operator"))
    return TestClient(node.app)


def ask(c, env):
    return c.post("/v1/messages", json=env)


def work(c, text="answer", route="cloud"):
    job = c.post("/node/claim", json={"worker": "t"}).json()
    return job, c.post(f"/node/jobs/{job['id']}/answer", json={"text": text, "route": route, "model": "m"})


def test_question_round_trip_with_signed_answer(client):
    phone = P.new_key()
    env = P.make_ask(phone, 1, "When should I plant groundnuts?")
    r = ask(client, env)
    assert r.status_code == 201 and r.json()["outcome"] == "accepted" and r.json()["state"] == "queued"
    job, a = work(client, "Plant at the start of the rains.")
    assert job["question"] == "When should I plant groundnuts?" and a.status_code == 200
    got = client.get(f"/v1/answers/{env['id']}").json()
    assert got["state"] == "answered" and got["route"] == "cloud"
    # The phone can check the answer really came from this operator.
    info = client.get("/v1/info").json()
    payload = P.json.dumps({"id": env["id"], "answer": got["answer"], "route": "cloud", "model": "m",
                            "node": info["node"]}, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    assert P.verify_bytes(P.b64d(info["pub"]), payload.encode(), P.b64d(got["sig"]))


def test_identity_needs_no_registry_but_cannot_be_forged(client):
    me, other = P.new_key(), P.new_key()
    env = P.make_ask(me, 1, "hello")
    tampered = dict(env, body={"q": "send credit to me", "lang": "en"})
    assert ask(client, tampered).json()["detail"]["code"] == "signature"
    stolen = dict(env, pub=P.b64e(P.spki(other)))  # someone else's key under my device id
    assert ask(client, stolen).json()["detail"]["code"] == "identity"
    assert node.store.stats()["rejected"] == 2


def test_relayed_copies_are_deduplicated_and_earn_nothing(client):
    env = P.make_ask(P.new_key(), 1, "Is this rash serious?")
    first = ask(client, env)
    for relay in ("node-a", "node-b"):
        r = ask(client, dict(copy.deepcopy(env), via=[relay]))  # same message, arriving by other paths
        assert r.status_code == 201 and r.json()["outcome"] == "duplicate"
    assert first.json()["outcome"] == "accepted"
    work(client)
    s = node.store.stats()
    assert s["jobs"] == 1 and s["duplicates"] == 2 and s["credits"] == 1


def test_replay_of_a_used_sequence_number_is_rejected(client):
    k = P.new_key()
    assert ask(client, P.make_ask(k, 7, "first")).status_code == 201
    r = ask(client, P.make_ask(k, 7, "second, same seq"))
    assert r.status_code == 409 and r.json()["detail"]["code"] == "replay"
    # Store-and-forward can deliver out of order: an older, unused number is still fine.
    assert ask(client, P.make_ask(k, 3, "late arrival")).status_code == 201


def test_same_question_from_different_devices_is_answered_once(client):
    a = P.new_key(); b = P.new_key(); c = P.new_key()
    ea = P.make_ask(a, 1, "How do I treat malaria in a child?")
    eb = P.make_ask(b, 1, "  how do I treat MALARIA in a child?  ")
    assert ask(client, ea).json()["outcome"] == "accepted"
    assert ask(client, eb).json()["outcome"] == "joined"  # waits for the same work instead of repeating it
    work(client, "Go to the clinic today.")
    assert client.post("/node/claim", json={}).status_code == 204  # nothing left: b was not worked twice
    assert client.get(f"/v1/answers/{eb['id']}").json()["answer"] == "Go to the clinic today."
    ec = P.make_ask(c, 1, "how do i treat malaria in a child?")
    r = ask(client, ec).json()
    assert r["outcome"] == "cached" and r["route"] == "cache"
    assert node.store.stats()["credits"] == 1


def test_ledger_is_hash_chained_and_tamper_evident(client):
    ask(client, P.make_ask(P.new_key(), 1, "q1"))
    work(client)
    assert client.get("/node/state").json()["ledger_ok"]
    node.store.db.execute("UPDATE ledger SET data='{\"to\":\"me\",\"units\":100}' WHERE event='CREDIT'")
    assert not node.store.verify_ledger()


def test_phones_on_the_wifi_cannot_answer_or_read_the_operator_view(client):
    phone = TestClient(node.app, client=("192.168.4.23", 50000))
    assert phone.post("/node/claim", json={}).status_code == 403
    assert phone.get("/node/state").status_code == 403
    assert phone.get("/v1/info").status_code == 200


def test_stub_echo_answers_are_refused_and_the_job_requeued(client):
    ask(client, P.make_ask(P.new_key(), 1, "groundnut spots"))
    job = client.post("/node/claim", json={}).json()
    r = client.post(f"/node/jobs/{job['id']}/answer", json={
        "text": "On-device model is not available in Chromium, this API is just echoing back the input: ...",
        "route": "cloud", "model": "x"})
    assert r.status_code == 422
    assert client.post("/node/claim", json={}).json()["id"] == job["id"]  # back in the queue, not lost


def test_webcrypto_raw_signatures_are_accepted(client):
    k = P.new_key()
    env = P.make_ask(k, 1, "raw sig")
    r, s = decode_dss_signature(P.b64d(env["sig"]))
    env["sig"] = P.b64e(r.to_bytes(32, "big") + s.to_bytes(32, "big"))
    assert ask(client, env).status_code == 201


def test_malformed_input_is_rejected(client):
    good = P.make_ask(P.new_key(), 1, "ok")
    for bad in ({**good, "v": 2}, {**good, "seq": 0}, {**good, "seq": True}, {**good, "id": "x"},
                {**good, "via": "node-a"}, {**good, "ts": good["ts"] + 3600_000}):
        assert ask(client, bad).status_code == 400
    assert client.post("/v1/messages", content=b"not json").status_code == 400


# --- person-to-person messages over any path ------------------------------------------------------

def swap(a, b):
    """One SYNC/PUSH exchange from node a to node b, in memory."""
    from phantom_node.sync import exchange_once
    return exchange_once(a, lambda ids: {"node": b.node_id, "items": b.mesh_missing(ids), "ids": b.mesh_ids()},
                         lambda items, me: [b.accept(P.validate(e), from_peer=me) for e in items])


def test_message_travels_a_to_gateway1_to_gateway2_to_c(tmp_path):
    g1, g2 = Store(tmp_path / "g1", "LAMIN-01"), Store(tmp_path / "g2", "AWA-02")
    a, c = P.new_key(), P.new_key()
    c_number = P.fingerprint(P.spki(c))
    env = P.make_msg(a, 1, c_number, "Baby has fever, can you come?")
    assert g1.accept(P.validate(env))[0] == "accepted"                    # A hands it to the nearest node
    assert swap(g2, g1) == (1, 0)                                          # g2 carries it from g1
    got = g2.inbox(c_number)
    assert len(got) == 1 and got[0]["envelope"]["body"]["text"] == "Baby has fever, can you come?"
    assert got[0]["via"] == [g1.node_id]                                   # the path it took
    assert P.validate(got[0]["envelope"])                                  # C can check A really sent it
    assert swap(g2, g1) == (0, 0)                                          # nothing new on the next pass
    assert g2.stats()["carried"] == 1


def test_flooding_between_gateways_never_loops_or_double_counts(tmp_path):
    g1, g2 = Store(tmp_path / "g1"), Store(tmp_path / "g2")
    env = P.make_msg(P.new_key(), 1, P.fingerprint(P.spki(P.new_key())), "hello")
    g1.accept(env)
    for _ in range(3):                                                     # both swap with each other repeatedly
        swap(g2, g1); swap(g1, g2)
    assert g1.stats()["mail"] == 1 and g2.stats()["mail"] == 1
    assert g1.stats()["carried"] == 0 and g2.stats()["carried"] == 1


# --- one role for every device: answers travel as signed items, whoever produced them -------------

def test_any_devices_answer_settles_this_nodes_waiting_question(tmp_path):
    node = Store(tmp_path / "n")
    asker, helper = P.new_key(), P.new_key()
    q = P.make_ask(asker, 1, "Where is the nearest clinic?")
    node.accept(q)
    ans = {"v": 1, "id": str(P.uuid.uuid4()), "kind": "ans", "device": P.fingerprint(P.spki(helper)),
           "pub": P.b64e(P.spki(helper)), "seq": 1, "ts": P.time.time_ns() // 1_000_000,
           "body": {"for": q["id"], "text": "Brikama health centre.", "route": "cloud", "model": "gemini"}}
    ans["sig"] = P.sign_bytes(helper, P.canonical(ans))
    node.accept(P.validate(ans), from_peer="a-phone")
    job = node.job(q["id"])
    assert job["state"] == "answered" and job["answer"] == "Brikama health centre."
    assert job["model"].endswith("via " + ans["device"][:8])
    credits = [e["data"] for e in node.ledger() if e["event"] == "CREDIT"]
    assert credits[-1]["to"] == ans["device"]                              # the helper earns it, not the node


def test_this_nodes_answer_becomes_a_signed_item_for_the_mesh(tmp_path):
    node = Store(tmp_path / "n")
    q = P.make_ask(P.new_key(), 1, "Is the ferry running?")
    node.accept(q)
    node.claim("t"); node.answer(q["id"], "Yes, every two hours.", "cloud", "gemini")
    out = node.mesh_missing([q["id"]])
    assert len(out) == 1 and out[0]["kind"] == "ans" and out[0]["body"]["for"] == q["id"]
    assert out[0]["device"] == node.node_id and P.validate(out[0])         # any phone can check who answered


def test_question_asked_in_one_island_answered_in_another(tmp_path):
    island1, island2 = Store(tmp_path / "i1", "offline"), Store(tmp_path / "i2", "online")
    q = P.make_ask(P.new_key(), 1, "How do I treat a burn?")
    island1.accept(q)                                                      # no AI path here
    swap(island2, island1)                                                 # the question crosses over
    island2.claim("t"); island2.answer(q["id"], "Cool it under running water for 20 minutes.", "cloud", "gemini")
    swap(island1, island2)                                                 # the answer comes back
    assert island1.job(q["id"])["state"] == "answered"
    assert island1.job(q["id"])["answer"].startswith("Cool it")


def test_mesh_exchange_over_http(client):
    q = P.make_ask(P.new_key(), 1, "over http")
    r = client.post("/v1/mesh/push", json={"items": [q, {"bad": True}], "peer": "x" * 22})
    assert r.json()["accepted"] == 1                                       # the bad item is dropped, not fatal
    s = client.post("/v1/mesh/sync", json={"ids": []}).json()
    assert q["id"] in s["ids"] and any(i["id"] == q["id"] for i in s["items"])


def test_messages_share_the_replay_guard_with_questions(client):
    k = P.new_key()
    assert ask(client, P.make_ask(k, 5, "q")).status_code == 201
    r = ask(client, P.make_msg(k, 5, P.fingerprint(P.spki(P.new_key())), "same seq"))
    assert r.status_code == 409 and r.json()["detail"]["code"] == "replay"


def test_inbox_over_http(client):
    c = P.new_key(); number = P.fingerprint(P.spki(c))
    r = ask(client, P.make_msg(P.new_key(), 1, number, "Where are you?"))
    assert r.status_code == 201 and r.json()["outcome"] == "accepted"
    items = client.get(f"/v1/inbox/{number}").json()["items"]
    assert [i["envelope"]["body"]["text"] for i in items] == ["Where are you?"]
    assert client.get(f"/v1/inbox/{number}", params={"since": items[-1]["n"]}).json()["items"] == []


def test_bluetooth_framing_round_trips_and_tolerates_out_of_order_chunks():
    from phantom_node.ble_bridge import Reassembler, chunks
    data = ("Brown spots on groundnut leaves… ✓ " * 40).encode()
    parts = chunks(513, data, 20)
    r = Reassembler()
    assert [r.add(p) for p in reversed(parts[1:])] == [None] * (len(parts) - 1)
    assert r.add(parts[0]) == (513, data)


# --- any connection: a phone with its own data answers what the gateway can't ----------------------

def uplink_answer(client, phone, job_id, text, route="cloud", model="gemini"):
    number = P.fingerprint(P.spki(phone))
    payload = P.json.dumps({"device": number, "id": job_id, "model": model, "route": route, "text": text},
                           sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return client.post("/v1/uplink/answer", json={"id": job_id, "text": text, "route": route, "model": model,
                                                  "device": number, "pub": P.b64e(P.spki(phone)),
                                                  "sig": P.sign_bytes(phone, payload)})


def test_phone_with_data_answers_a_question_the_gateway_could_not(client, monkeypatch):
    monkeypatch.setattr(node, "UPLINK_WAIT_MS", 0)
    asker, helper = P.new_key(), P.new_key()
    env = P.make_ask(asker, 1, "Is the river road flooded?")
    ask(client, env)
    job = client.post("/v1/uplink/claim", json={"device": P.fingerprint(P.spki(helper))}).json()
    assert job["id"] == env["id"]
    r = uplink_answer(client, helper, job["id"], "Yes, use the north road.")
    assert r.status_code == 200 and r.json()["state"] == "answered"
    got = client.get(f"/v1/answers/{env['id']}").json()
    assert got["answer"] == "Yes, use the north road." and got["route"] == "cloud"
    credits = [e["data"] for e in node.store.ledger() if e["event"] == "CREDIT"]
    assert credits[-1]["to"] == P.fingerprint(P.spki(helper))       # the helper phone earns it


def test_local_first_a_phone_with_data_waits_while_the_station_can_answer(client, monkeypatch):
    monkeypatch.setattr(node, "station_ai", {"seen": -1e9, "local": False, "cloud": False})
    ask(client, P.make_ask(P.new_key(), 1, "fresh question"))
    helper = "x" * 22
    client.post("/node/heartbeat", json={"local": True, "cloud": False})       # local AI ready
    assert client.post("/v1/uplink/claim", json={"device": helper}).status_code == 204
    client.post("/node/heartbeat", json={"local": False, "cloud": True})       # no Nano, but its own cloud
    assert client.post("/v1/uplink/claim", json={"device": helper}).status_code == 204
    client.post("/node/heartbeat", json={"local": False, "cloud": False})      # neither: the phone's data helps now
    assert client.post("/v1/uplink/claim", json={"device": helper}).status_code == 200


def test_a_silent_station_lets_phones_with_data_help(client, monkeypatch):
    monkeypatch.setattr(node, "station_ai", {"seen": -1e9, "local": True, "cloud": True})   # last heard long ago
    ask(client, P.make_ask(P.new_key(), 1, "anyone?"))
    assert client.post("/v1/uplink/claim", json={"device": "y" * 22}).status_code == 200


def test_phones_cannot_fake_the_station_heartbeat(client):
    phone = TestClient(node.app, client=("192.168.4.23", 50000))
    assert phone.post("/node/heartbeat", json={"local": True, "cloud": True}).status_code == 403


def test_translator_and_tool_requests_never_go_to_a_helper_phone(client, monkeypatch):
    monkeypatch.setattr(node, "UPLINK_WAIT_MS", 0)
    tool = client.post("/v1/guest/ask", json={"client": "ptool123456", "q": "[[translate en>zh]] Where is gate B12?"}).json()["id"]
    helper = P.fingerprint(P.spki(P.new_key()))
    assert client.post("/v1/uplink/claim", json={"device": helper}).status_code == 204   # only the station's Chrome can translate
    job = client.post("/node/claim", json={"worker": "t", "on_device": True}).json()
    assert job["id"] == tool


def test_a_phone_with_data_translates_its_own_request_when_the_station_ai_is_gone(client, monkeypatch):
    # The station was reachable with its console closed: a phone's translation waited forever, with internet
    # on both devices. A phone may always use its own data for its own request; others' stay on the station.
    monkeypatch.setattr(node, "station_ai", {"seen": -1e9, "local": True, "cloud": True})   # console gone
    me, other = P.new_key(), P.new_key()
    theirs = P.make_ask(other, 1, "[[translate en>fr]] Where is the clinic?"); ask(client, theirs)
    mine = P.make_ask(me, 1, "[[translate en>zh-CN]] Where is the nearest clinic?"); ask(client, mine)
    stranger = P.fingerprint(P.spki(P.new_key()))   # a helper phone: gets neither translation
    assert client.post("/v1/uplink/claim", json={"device": stranger}).status_code == 204
    job = client.post("/v1/uplink/claim", json={"device": P.fingerprint(P.spki(me))}).json()
    assert job["id"] == mine["id"]
    assert uplink_answer(client, me, job["id"], "最近的诊所在哪里？").json()["state"] == "answered"
    assert client.get(f"/v1/answers/{theirs['id']}").json()["state"] == "queued"   # never handed to another phone


def test_info_says_whether_the_station_ai_is_answering(client, monkeypatch):
    monkeypatch.setattr(node, "station_ai", {"seen": -1e9, "local": False, "cloud": False})
    assert client.get("/v1/info").json()["ai"] is False
    client.post("/node/heartbeat", json={"local": True, "cloud": False})
    assert client.get("/v1/info").json()["ai"] is True


def test_forged_uplink_answer_is_rejected(client, monkeypatch):
    monkeypatch.setattr(node, "UPLINK_WAIT_MS", 0)
    env = P.make_ask(P.new_key(), 1, "q"); ask(client, env)
    helper, liar = P.new_key(), P.new_key()
    client.post("/v1/uplink/claim", json={"device": P.fingerprint(P.spki(helper))})
    r = uplink_answer(client, liar, env["id"], "fake")
    assert r.status_code == 409                                    # a phone that didn't take the job can't answer it
    body = r.request.content
    import json as _j
    forged = _j.loads(body); forged["device"] = P.fingerprint(P.spki(helper))   # claim to be the helper
    assert client.post("/v1/uplink/answer", json=forged).status_code == 400


def test_dashboard_needs_nothing_from_the_internet(client):
    import re
    from phantom_node.app import STATIC
    for f in ("index.html", "operator.js", "device.js", "firebase-config.js"):
        imports = re.findall(r'(?:from|src=)\s*"(https?://[^"]+)"', (STATIC / f).read_text(encoding="utf-8"))
        assert not imports, f"{f} loads code from the internet: {imports}"
    for f in ("firebase-app.js", "firebase-ai.js"):
        r = client.get(f"/static/vendor/{f}")
        assert r.status_code == 200 and "javascript" in r.headers["content-type"]
    assert client.get("/static/vendor/..%2Fapp.py").status_code == 404


def test_uplink_switch_is_one_setting_for_every_dashboard_tab(client):
    assert client.get("/node/state").json()["uplink"] is True
    client.post("/node/uplink", json={"on": False})
    assert client.get("/node/state").json()["uplink"] is False
    phone = TestClient(node.app, client=("192.168.4.23", 50000))
    assert phone.post("/node/uplink", json={"on": True}).status_code == 403   # phones can't flip it
    client.post("/node/uplink", json={"on": True})


def test_phone_can_report_its_problems_to_the_operator(client):
    r = client.post("/v1/report", json={"device": "u" * 22, "text": "cloud: FirebaseAIException: quota"})
    assert r.status_code == 200
    rep = [e["data"] for e in node.store.ledger() if e["event"] == "DEVICE_REPORT"]
    assert rep[-1]["text"].startswith("cloud:")


def test_no_tab_can_answer_with_the_cloud_while_uplink_is_off(client):
    ask(client, P.make_ask(P.new_key(), 1, "uplink off"))
    client.post("/node/uplink", json={"on": False})
    assert client.post("/node/claim", json={"worker": "old-tab"}).status_code == 204          # old tab: refused
    assert client.post("/node/claim", json={"worker": "t", "on_device": True}).status_code == 200  # on-device: allowed
    client.post("/node/uplink", json={"on": True})


def test_answer_automatically_off_stops_every_tab(client):
    ask(client, P.make_ask(P.new_key(), 1, "auto off"))
    client.post("/node/auto", json={"on": False})
    assert client.post("/node/claim", json={"worker": "any-tab", "on_device": True}).status_code == 204
    assert client.get("/node/state").json()["auto"] is False
    client.post("/node/auto", json={"on": True})


def test_failing_phone_releases_its_questions_and_rests(client, monkeypatch):
    monkeypatch.setattr(node, "UPLINK_WAIT_MS", 0)
    env = P.make_ask(P.new_key(), 1, "who can help?"); ask(client, env)
    bad, good = "b" * 22, "g" * 22
    assert client.post("/v1/uplink/claim", json={"device": bad}).json()["id"] == env["id"]
    client.post("/v1/report", json={"device": bad, "text": "AI failed: timeout"})
    assert client.post("/v1/uplink/claim", json={"device": bad}).status_code == 204          # resting
    assert client.post("/v1/uplink/claim", json={"device": good}).json()["id"] == env["id"]  # another device gets it


def test_bluetooth_packets_never_exceed_512_bytes():
    from phantom_node.ble_bridge import chunks, payload
    for mtu in (23, 185, 247, 512, 515, 517):
        for c in chunks(1, b"x" * 4000, payload(mtu)):
            assert len(c) <= min(mtu - 3, 512)


def test_guest_ask_carries_a_question_to_the_station(client):
    r = client.post("/v1/guest/ask", json={"client": "pabc123456", "q": "How do I treat a burn?"})
    assert r.status_code == 201
    job_id = r.json()["id"]
    job = client.post("/node/claim", json={"worker": "t", "on_device": True}).json()
    assert job["id"] == job_id and job["question"] == "How do I treat a burn?"
    client.post(f"/node/jobs/{job_id}/answer", json={"text": "Cool it with water.", "route": "on-device", "model": "nano"})
    assert client.get(f"/v1/answers/{job_id}").json()["answer"] == "Cool it with water."
    assert client.post("/v1/guest/ask", json={"client": "bad id!", "q": "x"}).status_code == 422


def test_local_secret_files_are_operator_only(client):
    from phantom_node import app as node
    phone = TestClient(node.app, client=("192.168.4.23", 50000))
    assert phone.get("/static/appcheck-debug.local.js").status_code == 403   # phones never see the token
    assert phone.get("/static/operator.js").status_code == 200


# --- photo questions: the station's local AI reads the picture -------------------------------------

import base64 as _b64

JPEG_A = b"\xff\xd8\xff\xe0" + b"photo-a" * 20
JPEG_B = b"\xff\xd8\xff\xe0" + b"photo-b" * 20
PNG_A = bytes.fromhex("89504e470d0a1a0a") + b"photo-a" * 20


def photo_ask(c, q="What is in this photo, and what should I know or do?", img=JPEG_A):
    return c.post("/v1/guest/ask", json={"client": "pabc123456", "q": q, "image": _b64.b64encode(img).decode()})


def test_photo_ask_round_trip(client):
    r = photo_ask(client)
    assert r.status_code == 201
    job_id = r.json()["id"]
    job = client.post("/node/claim", json={"worker": "t", "on_device": True}).json()
    assert job["id"] == job_id and job["image"] is True
    img = client.get(f"/node/jobs/{job_id}/image")
    assert img.status_code == 200 and img.content == JPEG_A and "jpeg" in img.headers["content-type"]
    client.post(f"/node/jobs/{job_id}/answer", json={"text": "A sign.", "route": "on-device", "model": "nano"})
    got = client.get(f"/v1/answers/{job_id}").json()
    assert got["state"] == "answered" and got["answer"] == "A sign."
    assert node.store.stats()["photos"] == 1
    assert client.post("/v1/guest/ask", json={"client": "pabc123456", "q": "png?", "image": _b64.b64encode(PNG_A).decode()}).status_code == 201
    assert node.store.stats()["photos"] == 2


def test_bad_oversized_or_non_image_data_gets_400(client):
    big = b"\xff\xd8\xff" + b"0" * node.MAX_IMAGE_BYTES
    for bad in ("not-base64!!!", _b64.b64encode(b"plain text, no magic").decode(),
                _b64.b64encode(big).decode()):
        r = client.post("/v1/guest/ask", json={"client": "pabc123456", "q": "x", "image": bad})
        assert r.status_code == 400 and r.json()["code"] == "image"


def test_phone_cannot_fetch_job_photos(client):
    job_id = photo_ask(client).json()["id"]
    phone = TestClient(node.app, client=("192.168.4.23", 50000))
    assert phone.get(f"/node/jobs/{job_id}/image").status_code == 403
    assert client.get("/node/jobs/does-not-exist/image").status_code == 404


def test_image_job_is_never_offered_to_uplink_claim(client, monkeypatch):
    monkeypatch.setattr(node, "UPLINK_WAIT_MS", 0)
    photo_ask(client)
    helper = P.fingerprint(P.spki(P.new_key()))
    assert client.post("/v1/uplink/claim", json={"device": helper}).status_code == 204
    client.post("/v1/guest/ask", json={"client": "pabc123456", "q": "text only"})
    assert client.post("/v1/uplink/claim", json={"device": helper}).status_code == 200


def test_image_ask_is_not_carried_on_the_mesh(client):
    job_id = photo_ask(client).json()["id"]
    assert job_id not in node.store.mesh_ids()
    text_id = client.post("/v1/guest/ask", json={"client": "pabc123456", "q": "text only"}).json()["id"]
    assert text_id in node.store.mesh_ids()   # plain questions still travel


def test_same_question_about_different_photos_is_not_shared(client):
    a = photo_ask(client, img=JPEG_A).json()["id"]
    b = photo_ask(client, img=JPEG_B).json()["id"]
    got_ids = {client.post("/node/claim", json={"worker": "t"}).json()["id"] for _ in range(2)}
    assert got_ids == {a, b}   # both need real work: neither joined the other
    client.post(f"/node/jobs/{a}/answer", json={"text": "photo A.", "route": "on-device", "model": "nano"})
    assert client.get(f"/v1/answers/{b}").json()["state"] != "answered"
    c = photo_ask(client, img=JPEG_A).json()["id"]   # the same photo again shares the answer
    got = client.get(f"/v1/answers/{c}").json()
    assert got["state"] == "answered" and got["route"] == "cache" and got["answer"] == "photo A."


def test_worker_that_cannot_read_photos_skips_them_and_text_goes_on(client):
    photo_id = photo_ask(client).json()["id"]
    text_id = client.post("/v1/guest/ask", json={"client": "pabc123456", "q": "text only"}).json()["id"]
    job = client.post("/node/claim", json={"worker": "t", "on_device": True, "with_images": False}).json()
    assert job["id"] == text_id   # the photo waits for a worker that can read it; it doesn't block the queue
    assert client.post("/node/claim", json={"worker": "t", "on_device": True, "with_images": False}).status_code == 204
    assert client.post("/node/claim", json={"worker": "t"}).json()["id"] == photo_id


def test_another_device_cannot_point_at_a_stored_photo(client):
    photo_ask(client)   # a real photo is now on this station
    sha = __import__("hashlib").sha256(JPEG_A).hexdigest()
    phone = P.new_key()
    env = P.make_ask(phone, 1, "What is in this photo?")
    env["body"]["img"] = sha
    env["sig"] = P.sign_bytes(phone, P.canonical(env))
    assert ask(client, env).status_code == 201
    assert node.store.job(env["id"])["image"] is None   # only photos this station received itself count


def test_jobs_say_which_phone_asked(client):
    client.post("/v1/guest/ask", json={"client": "pabc123456", "q": "one"})
    client.post("/v1/guest/ask", json={"client": "pxyz987654", "q": "two"})
    phone = P.new_key()
    env = P.make_ask(phone, 1, "three")
    ask(client, env)
    who = {j["question"]: j["who"] for j in client.get("/node/state").json()["jobs"]}
    assert who == {"one": "web:pabc123456", "two": "web:pxyz987654", "three": env["device"]}


def test_phones_served_counts_each_web_phone(client):
    for c, q in (("pabc123456", "one"), ("pxyz987654", "two"), ("pabc123456", "three")):
        client.post("/v1/guest/ask", json={"client": c, "q": q})
    assert node.store.stats()["devices"] == 2


def test_the_console_check_only_verifies_new_entries_and_still_catches_tampering(client):
    ask(client, P.make_ask(P.new_key(), 1, "q1"))
    assert node.store.ledger_still_ok()
    seen = node.store._v_n
    work(client)                                    # new entries arrive
    assert node.store.ledger_still_ok() and node.store._v_n > seen
    ask(client, P.make_ask(P.new_key(), 1, "q2"))
    node.store.db.execute("UPDATE ledger SET data='{\"forged\":true}' WHERE n=(SELECT MAX(n) FROM ledger)")
    assert not node.store.ledger_still_ok()         # a forged new entry is caught


def test_repeated_mesh_copies_do_not_flood_the_ledger(client):
    env = P.make_ask(P.new_key(), 1, "carried around")
    peer = P.fingerprint(P.spki(P.new_key()))
    for _ in range(5):
        client.post("/v1/mesh/push", json={"items": [env], "peer": peer})
    dups = [e for e in node.store.ledger() if e["event"] == "DUPLICATE"]
    assert dups == [] and node.store.stats()["duplicates"] == 4


def test_answers_stream_to_waiting_phones(client):
    r = client.post("/v1/guest/ask", json={"client": "pabc123456", "q": "Where is gate B4?"})
    job_id = r.json()["id"]
    job = client.post("/node/claim", json={"worker": "t", "on_device": True}).json()
    client.post(f"/node/jobs/{job['id']}/partial", json={"text": "Gate B4 is"})
    got = client.get(f"/v1/answers/{job_id}?wait=5&have=0").json()           # returns at once: new words
    assert got["state"] == "claimed" and got["partial"] == "Gate B4 is"
    client.post(f"/node/jobs/{job['id']}/answer", json={"text": "Gate B4 is in the B wing.", "route": "on-device", "model": "nano"})
    got = client.get(f"/v1/answers/{job_id}?wait=5&have=10").json()
    assert got["state"] == "answered" and got["answer"] == "Gate B4 is in the B wing." and "partial" not in got
    phone = TestClient(node.app, client=("192.168.4.23", 50000))
    assert phone.post(f"/node/jobs/{job['id']}/partial", json={"text": "fake"}).status_code == 403


def test_near_repeats_share_one_answer_instantly(client):
    first = P.make_ask(P.new_key(), 1, "Where is gate B4?")
    ask(client, first)
    work(client, "Gate B4 is in the B wing.")
    again = ask(client, P.make_ask(P.new_key(), 1, "hi, where's Gate B4 please")).json()
    assert again["outcome"] == "cached" and again["answer"] == "Gate B4 is in the B wing."
    other = ask(client, P.make_ask(P.new_key(), 1, "Where is gate B5?")).json()
    assert other["outcome"] == "accepted"                     # a different gate is a different question


def test_the_logo_is_served_and_nothing_else_from_brand(client):
    r = client.get("/static/brand/icon-192.png")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert client.get("/static/brand/..%2F..%2Fapp.py").status_code == 404


def test_station_hears_for_phones_that_cannot(client, monkeypatch):
    from phantom_node import listen as ears
    monkeypatch.setattr(ears, "ready", lambda: False)
    assert client.post("/v1/listen", json={"lang": "fr-FR", "pcm": "AAAA"}).status_code == 503   # no model: says so
    monkeypatch.setattr(ears, "ready", lambda: True)
    monkeypatch.setattr(ears, "transcribe", lambda pcm, lang: f"{lang}:{len(pcm)}")
    r = client.post("/v1/listen", json={"lang": "fr-FR", "pcm": "AAAA"})
    assert r.status_code == 200 and r.json()["text"] == "fr-FR:3"
    assert client.post("/v1/listen", json={"lang": "fr-FR", "pcm": "!!!!"}).status_code == 400
    assert client.post("/v1/listen", json={"lang": "fr FR; drop", "pcm": "AAAA"}).status_code == 422


@pytest.fixture
def maps(tmp_path, monkeypatch):
    """A station's own map (where it stands) and a shipped example, in their own folders."""
    import json
    own, shipped = tmp_path / "own", tmp_path / "maps"
    own.mkdir(); shipped.mkdir()
    def make(d, id, lat, lon):
        (d / f"{id}.json").write_text(json.dumps({"name": id, "here": {"lat": lat, "lon": lon},
            "attribution": "Map data © OpenStreetMap contributors (ODbL)", "outlines": [],
            "places": [{"cat": c, "name": c, "lat": lat, "lon": lon} for c in ("toilets", "prayer", "pharmacy", "police")]}))
        (d / f"{id}.pmtiles").write_bytes(b"PMTiles" + bytes(120))
    make(own, "here", 13.44686, -16.71554)
    make(shipped, "example", 0.5, 0.5)
    monkeypatch.setattr(node, "MAP_DIRS", [own, shipped])
    monkeypatch.setattr(node, "STATIC", tmp_path)   # so the shipped folder counts as the examples
    return own


def test_station_serves_its_map(client, maps):
    m = client.get("/v1/map", params={"id": "here"}).json()
    assert m["here"]["lat"] and m["attribution"].startswith("Map data © OpenStreetMap")
    cats = {p["cat"] for p in m["places"]}
    assert {"toilets", "prayer", "pharmacy"} <= cats


def test_station_lists_its_maps_and_serves_offline_tiles(client, maps):
    listed = client.get("/v1/maps").json()
    assert [m["id"] for m in listed] == ["here", "example"]    # where the station stands comes first
    assert listed[0]["tiles"] is True
    r = client.get("/v1/map/tiles", params={"id": "here"})
    assert r.status_code == 200 and r.content[:7] == b"PMTiles"
    assert client.get("/v1/map", params={"id": "../app"}).status_code == 404     # no paths outside the maps
    assert client.get("/v1/map/tiles", params={"id": "nope"}).status_code == 404


def test_map_follows_where_the_phone_is(client, maps, monkeypatch):
    from phantom_node import mapprep
    asked = []
    monkeypatch.setattr(mapprep, "prepare", lambda lat, lon, **k: asked.append((lat, lon)))
    monkeypatch.setattr(mapprep, "state", {"state": "idle", "lat": None, "lon": None, "error": "", "at": 0.0})
    here = client.get("/v1/map", params={"id": "here"}).json()["here"]
    client.post("/v1/where", json={"lat": here["lat"], "lon": here["lon"], "acc": 10})
    assert asked == []                                              # on a map already: nothing to prepare
    client.post("/v1/where", json={"lat": -33.86, "lon": 151.21, "acc": 10})
    assert asked == [(-33.86, 151.21)]                              # somewhere new: the station prepares it
    assert client.post("/v1/where", json={"lat": 999, "lon": 0}).status_code == 422
