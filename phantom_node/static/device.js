// A PHANTOM device identity in the browser: a P-256 key pair made locally, no SIM, no account.
// Must produce exactly the same canonical bytes as phantom_node/protocol.py.

const enc = new TextEncoder();

export function canonical(obj) {
  const sort = (v) => Array.isArray(v) ? v.map(sort)
    : v && typeof v === "object" ? Object.fromEntries(Object.keys(v).sort().map((k) => [k, sort(v[k])])) : v;
  const signed = Object.fromEntries(Object.entries(obj).filter(([k]) => k !== "sig" && k !== "via"));
  return enc.encode(JSON.stringify(sort(signed)));
}

const b64 = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf)));
const b64url = (buf) => b64(buf).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");

export async function fingerprint(spki) {
  const h = await crypto.subtle.digest("SHA-256", spki);
  return b64url(h.slice(0, 16));
}

function load(k) { try { return localStorage.getItem(k); } catch { return null; } }
function save(k, v) { try { localStorage.setItem(k, v); } catch { /* private mode: identity lasts this tab */ } }

export async function loadDevice(slot = "phantom-test-device") {
  let keys;
  const stored = load(slot);
  if (stored) {
    const { priv, pub } = JSON.parse(stored);
    keys = {
      privateKey: await crypto.subtle.importKey("jwk", priv, { name: "ECDSA", namedCurve: "P-256" }, true, ["sign"]),
      publicKey: await crypto.subtle.importKey("jwk", pub, { name: "ECDSA", namedCurve: "P-256" }, true, ["verify"]),
    };
  } else {
    keys = await crypto.subtle.generateKey({ name: "ECDSA", namedCurve: "P-256" }, true, ["sign", "verify"]);
    save(slot, JSON.stringify({ priv: await crypto.subtle.exportKey("jwk", keys.privateKey),
                                pub: await crypto.subtle.exportKey("jwk", keys.publicKey) }));
  }
  const spki = await crypto.subtle.exportKey("spki", keys.publicKey);
  const id = await fingerprint(spki);
  const seqKey = `${slot}-seq`;
  return {
    id,
    async ask(question, lang = "en") {
      const seq = Number(load(seqKey) || 0) + 1;
      save(seqKey, String(seq));
      const env = { v: 1, id: crypto.randomUUID(), kind: "ask", device: id, pub: b64(spki), seq,
                    ts: Date.now(), body: { q: question, lang } };
      env.sig = b64(await crypto.subtle.sign({ name: "ECDSA", hash: "SHA-256" }, keys.privateKey, canonical(env)));
      return env;
    },
  };
}
