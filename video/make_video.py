"""PHANTOM submission video: motion graphics cut to the voice-over.

Run:  python video/make_video.py [voice.wav] [out.mp4]
Demo scenes (S01, S05, S07) show a clearly marked placeholder until the real recordings
(clips/S01-cold-open.mp4, S05-the-cut.mp4, S07-talk.mp4) are composited in. Nothing here
fakes an app answer.
Stills for checking:  python video/make_video.py --stills 5 20 30 ...
"""
import math, os, subprocess, sys
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
VOICE = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else os.path.join(HERE, "voiceover.wav")
OUT = sys.argv[2] if len(sys.argv) > 2 and not sys.argv[1].startswith("--") else os.path.join(HERE, "PHANTOM-submission.mp4")
W, H, FPS = 1920, 1080, 30
OFF = 8.0          # the app's own answer plays first; the voice starts here
DELTA = 0.945      # the cold-open line is this much longer than the take the scene times were measured on
# Scene times below were measured on the draft voice; timemap.json (from make_voice.py) maps them onto the
# final voice, pause by pause.
import json as _json
_TM = _json.load(open(os.path.join(HERE, "timemap.json")))
def tm(x):
    pts = _TM["points"]
    for (a0, b0), (a1, b1) in zip(pts, pts[1:]):
        if x <= a1: return b0 + (b1 - b0) * (x - a0) / (a1 - a0 or 1)
    return pts[-1][1] + (x - pts[-1][0])
END = round(OFF + _TM["length"] + 2.4, 2)

BG = (5, 11, 8); INK = (233, 242, 236); MUTED = (127, 145, 135); BRAND = (16, 185, 129)
DEVICE = (52, 211, 153); CLOUD = (96, 165, 250); SHARED = (167, 139, 250); BAD = (248, 113, 113)
WARN = (251, 191, 36); PANEL = (11, 21, 17); RAISED = (18, 32, 25)

FD = "C:/Windows/Fonts/"
_fonts = {}
def F(size, w="r"):
    k = (size, w)
    if k not in _fonts:
        name = {"r": "segoeui.ttf", "b": "segoeuib.ttf", "s": "seguisb.ttf", "l": "segoeuil.ttf",
                "k": "seguibl.ttf", "y": "seguisym.ttf", "m": "consola.ttf", "mb": "consolab.ttf"}[w]
        _fonts[k] = ImageFont.truetype(FD + name, size)
    return _fonts[k]

def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def ease(x): x = clamp(x); return 1 - (1 - x) ** 3
def at(t, start, dur=0.45): return ease((t - start) / dur)       # 0 → 1 from `start`
def mix(c, a, bg=BG): return tuple(int(bg[i] + (c[i] - bg[i]) * clamp(a)) for i in range(3))

LOGO = Image.open(os.path.join(ROOT, "phantom_node/static/brand/logo.png")).convert("RGBA")
_logo = {}
def logo(img, cx, cy, size, a):
    if a <= 0.01: return
    q = round(a * 20) / 20
    k = (size, q)
    if k not in _logo:
        l = LOGO.resize((size, size), Image.LANCZOS)
        r, g, b, al = l.split()
        _logo[k] = (l, al.point(lambda v: int(v * q)))
    l, m = _logo[k]
    img.paste(l, (int(cx - size / 2), int(cy - size / 2)), m)

class Frame:
    def __init__(s, scene_alpha):
        s.img = Image.new("RGB", (W, H), BG); s.d = ImageDraw.Draw(s.img); s.sa = scene_alpha
    def text(s, xy, txt, size, color=INK, a=1.0, w="r", anchor="mm", dy=0):
        a *= s.sa
        if a <= 0.01: return
        x, y = xy
        s.d.text((x, y + (1 - a) * dy), txt, font=F(size, w), fill=mix(color, a), anchor=anchor)
    def rect(s, box, a=1.0, fill=None, outline=None, width=2, r=18):
        a *= s.sa
        if a <= 0.01: return
        s.d.rounded_rectangle(box, r, fill=mix(fill, a) if fill else None,
                              outline=mix(outline, a) if outline else None, width=width)
    def line(s, pts, color, a=1.0, width=3):
        a *= s.sa
        if a > 0.01: s.d.line(pts, fill=mix(color, a), width=width)
    def circle(s, cx, cy, r, a=1.0, fill=None, outline=None, width=3):
        a *= s.sa
        if a <= 0.01: return
        s.d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=mix(fill, a) if fill else None,
                    outline=mix(outline, a) if outline else None, width=width)
    def dashed(s, p, q, color, a=1.0, width=3, dash=14):
        (x1, y1), (x2, y2) = p, q
        n = max(1, int(math.hypot(x2 - x1, y2 - y1) / dash))
        for i in range(0, n, 2):
            s.line([(x1 + (x2 - x1) * i / n, y1 + (y2 - y1) * i / n),
                    (x1 + (x2 - x1) * (i + 1) / n, y1 + (y2 - y1) * (i + 1) / n)], color, a, width)
    def chip(s, cx, cy, txt, color, a=1.0, size=30, w="s"):
        if a * s.sa <= 0.01: return
        tw = F(size, w).getlength(txt)
        s.rect((cx - tw / 2 - 26, cy - size * 0.95, cx + tw / 2 + 26, cy + size * 0.95), a,
               fill=mix(color, 0.16), outline=color, width=2, r=int(size))
        s.text((cx, cy), txt, size, color, a, w)

def v(audio_t): return tm(audio_t + (DELTA if audio_t >= 10.0 else 0)) + OFF   # draft voice time → video time

# ---------- real recordings ----------
class Feed:
    """Frames of a real screen recording, trimmed and sped up by an exact, labelled factor."""
    def __init__(s, name, start, end, size):
        """`start`..`end`: the part of the recording that must be seen (seconds into the clip)."""
        s.path, s.start, s.end, s.size, s.speed = os.path.join(HERE, "clips", name), start, end, size, 1.0
    def fit(s, seconds):
        """Speed it up just enough to show start..end in `seconds`; the label shows exactly this factor."""
        s.speed = max(1.0, round((s.end - s.start) / seconds + 0.049, 1))
        s.proc, s.last, s.n = None, None, 0
    def ok(s): return os.path.exists(s.path) and not STILLS
    def frame(s):
        w, h = s.size
        if s.proc is None:
            s.proc = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", str(s.start), "-i", s.path, "-an", "-vf",
                f"setpts=PTS/{s.speed},fps={FPS},scale={w}:{h}:flags=lanczos", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                stdout=subprocess.PIPE)
        buf = s.proc.stdout.read(w * h * 3)
        if len(buf) == w * h * 3:
            s.last = Image.frombytes("RGB", (w, h), buf)
        return s.last

STILLS = "--stills" in sys.argv
FEEDS = {"S01": Feed("S01-cold-open-raw.mp4", 1.0, 26.5, (388, 862)),   # question typed → answer complete
         "S05": Feed("S05-the-cut.mp4", 1.5, 37.5, (1520, 832)),         # uplink click → answer on screen
         "S07": Feed("S07-talk.mp4", 1.2, 10.0, (388, 862)),             # typed → French shown and spoken
         "S09": Feed("S09-shared.mp4", 1.0, 22.5, (1520, 832)),          # typed → Shared answer → signed ledger
         "S04": Feed("S04-cloud.mp4", 1.0, 13.0, (388, 862))}             # no Nano in this browser → Cloud AI answer
WHAT = {"S01": "PHANTOM app, answering on the old laptop", "S05": "station console", "S07": "PHANTOM app · translator",
        "S09": "station console, then its ledger", "S04": "hosted app, browser without Nano"}

def real(f, key, cx=None):
    """Paste the real recording, framed, with an honest label. False if the clip isn't there."""
    fd = FEEDS[key]
    if not fd.ok(): return False
    im = fd.frame()
    if im is None: return False
    w, h = fd.size
    x, y = (W - w) // 2 if cx is None else int(cx - w / 2), 36
    f.rect((x - 10, y - 10, x + w + 10, y + h + 10), 1, fill=RAISED, outline=mix(MUTED, 0.5), width=2, r=22)
    f.img.paste(im, (x, y))
    # A quiet broadcast-style tag in the clip's bottom-right corner: real footage, and exactly how much faster.
    label = "REAL RECORDING" + ("" if fd.speed == 1 else f"  ·  {fd.speed:g}×")
    font = F(17, "s"); lw = font.getlength(label)
    px, py = (x + w - 14, y + h - 14) if w > 1000 else (x + w + 10, y + h + 52)   # inside wide clips, under phone ones
    box = (px - lw - 44, py - 32, px, py)
    f.d.rounded_rectangle(box, 16, fill=(8, 14, 11), outline=(40, 56, 48), width=1)
    f.d.ellipse((box[0] + 13, py - 20, box[0] + 21, py - 12), fill=BAD)   # the "rec" dot
    f.d.text((box[0] + 30, py - 16), label, font=font, fill=(170, 186, 178), anchor="lm")
    return True

# ---------- demo-clip slots ----------
CLIPS = {"S01": "S01-cold-open.mp4", "S05": "S05-the-cut.mp4", "S07": "S07-talk.mp4"}
def slot(f, t, key, desc):
    if real(f, key): return
    f.rect((140, 120, W - 140, H - 230), 1, fill=PANEL, r=28)
    for x in range(140, W - 140, 36):
        f.line([(x, 120), (x + 18, 120)], MUTED, 0.6, 2); f.line([(x, H - 230), (x + 18, H - 230)], MUTED, 0.6, 2)
    for y in range(120, H - 230, 36):
        f.line([(140, y), (140, y + 18)], MUTED, 0.6, 2); f.line([(W - 140, y), (W - 140, y + 18)], MUTED, 0.6, 2)
    f.chip(W / 2, 200, "PLACEHOLDER · real recording goes here", WARN, 1, 26)
    f.text((W / 2, 300), CLIPS[key], 40, MUTED, 1, "m")
    for i, ln in enumerate(desc):
        f.text((W / 2, 400 + i * 58), ln, 38, INK, 0.85, "l")

def caption(f, t, items, y=H - 130, size=56):
    """items: [(video_start, video_end, text, color)] shown as the bottom caption."""
    for s0, s1, txt, col in items:
        a = at(t, s0, 0.3) * (1 - at(t, s1 - 0.3, 0.3))
        f.text((W / 2, y), txt, size, col, a, "b", dy=16)

# ---------- scenes ----------
def s01(f, t):
    slot(f, t, "S01", ["Phone in airplane mode. Tap the mic:", "“What should I do for a bad burn?”",
                       "The answer is read aloud."])
    caption(f, t, [(v(0), v(4.0), "No cloud · No GPU", INK),
                   (v(4.0), v(10.3), "An AI on an old laptop.", BRAND)], y=H - 80)

def s02(f, t):
    a = at(t, v(10.9), 0.7)
    logo(f.img, W / 2, 440, 560, a * f.sa)
    f.text((W / 2, 820), "Share AI like you share Wi-Fi.", 64, INK, at(t, v(12.0)), "s", dy=20)

def s03(f, t):
    cols, rows, gx, gy = 16, 5, 96, 118
    x0, y0 = W / 2 - (cols - 1) * gx / 2, 250
    cx, cy = x0 + 7.5 * gx, y0 + 2 * gy
    f.text((W / 2, 110), "Billions of phones can’t run AI", 64, INK, at(t, v(16.6)), "b", dy=20)
    f.text((W / 2, 180), "too old  ·  no data  ·  data costs too much", 36, MUTED, at(t, v(18.6)), "r")
    ring = max(0, t - v(26.3)) * 520
    for r in range(rows):
        for c in range(cols):
            x, y = x0 + c * gx, y0 + r * gy
            if (c, r) == (7, 2) or (c, r) == (8, 2):
                continue
            appear = at(t, v(16.6) + (c + r) * 0.03, 0.4)
            lit = clamp((ring - math.hypot(x - cx, y - cy)) / 120)
            col = mix(DEVICE, lit, mix(MUTED, 0.55))
            f.rect((x - 22, y - 38, x + 22, y + 38), appear, outline=col, width=3, r=9)
            f.circle(x, y + 28, 3, appear, fill=col)
    # the one device that can
    hx = x0 + 7.5 * gx
    ga = at(t, v(23.2))
    for k in range(3):
        rr = (ring + k * 160) % 900 if t > v(26.3) else 0
        if rr: f.circle(hx, cy, rr, ga * (1 - rr / 900) * 0.8, outline=BRAND, width=3)
    f.rect((hx - 70, cy - 46, hx + 70, cy + 46), ga, fill=RAISED, outline=BRAND, width=4, r=12)
    f.text((hx, cy), "AI", 40, BRAND, ga, "k")
    caption(f, t, [(v(23.2), v(26.3), "…but someone nearby has a device that can.", INK),
                   (v(26.3), v(29.2), "What if AI worked like Wi-Fi?", BRAND),
                   (v(29.2), v(33.4), "One device has it. Everyone around can use it.", INK)], y=H - 110, size=52)

def s04(f, t):
    # laptop
    a = at(t, v(34.8))
    lx, ly = 470, 470
    f.rect((lx - 300, ly - 190, lx + 300, ly + 170), a, fill=PANEL, outline=MUTED, width=4, r=16)
    f.rect((lx - 360, ly + 170, lx + 360, ly + 205), a, fill=RAISED, outline=MUTED, width=3, r=10)
    f.text((lx, ly - 120), "THE STATION", 30, MUTED, a, "s")
    tags = [(v(36.4), "Old laptop", INK), (v(38.0), "No graphics card", BAD), (v(40.2), "Gemini Nano · on the CPU", DEVICE)]
    for i, (s0, txt, col) in enumerate(tags):
        f.chip(lx, ly - 40 + i * 78, txt, col, at(t, s0), 30)
    if t >= v(47.0) and real(f, "S04", cx=1250):
        f.text((1250, 960), "No Nano in this browser → the cloud answers", 34, CLOUD, 1, "s")
        d = at(t, v(51.4), 0.3)
        f.chip(lx, ly + 300, "REFERENCE STATION", BRAND, d, 40, "k")
        caption(f, t, [(v(51.4), v(53.6), "Any device with a local model can do this job.", INK),
                       (v(53.6), v(57.3), "Most will do it faster than this one.", BRAND)], y=H - 50, size=44)
        return
    # hybrid inference flow
    b = at(t, v(42.0))
    rx = 1300
    f.text((rx, 190), "Firebase AI Logic · hybrid inference", 40, INK, b, "s", dy=14)
    f.rect((rx - 190, 260, rx + 190, 340), b, fill=RAISED, outline=INK, width=2)
    f.text((rx, 300), "Question", 36, INK, b, "s")
    f.line([(rx, 340), (rx, 430)], DEVICE, at(t, v(44.0)), 5)
    f.rect((rx - 260, 430, rx + 260, 530), at(t, v(44.0)), fill=mix(DEVICE, 0.15), outline=DEVICE, width=4)
    f.text((rx, 480), "1 · On this device", 40, DEVICE, at(t, v(44.0)), "b")
    c = at(t, v(46.5))
    f.dashed((rx + 260, 480), (rx + 400, 480), CLOUD, c)
    f.dashed((rx + 400, 480), (rx + 400, 620), CLOUD, c)
    f.rect((rx + 160, 620, rx + 560, 710), c, outline=CLOUD, width=3)
    f.text((rx + 360, 665), "2 · Cloud, only if needed", 32, CLOUD, c, "s")
    d = at(t, v(51.4), 0.3)
    f.chip(lx, ly + 300, "REFERENCE STATION", BRAND, d, 40, "k")
    caption(f, t, [(v(51.4), v(53.6), "Any device with a local model can do this job.", INK),
                   (v(53.6), v(57.3), "Most will do it faster than this one.", BRAND)], y=H - 90, size=48)

def s05(f, t):
    slot(f, t, "S05", ["Console: click Uplink OFF.", "Phone: “How do I purify water to drink?”",
                       "The answer streams in, labelled On this device."])
    if not FEEDS["S05"].ok(): f.chip(W - 330, 200, "UPLINK  OFF", BAD, at(t, v(59.7), 0.2), 30, "k")
    caption(f, t, [(v(58.6), v(61.4), "Now we cut the cloud.", INK),
                   (v(61.4), v(63.2), "The cloud went away.", BAD),
                   (v(63.2), v(65.8), "The answers didn’t.", BRAND),
                   (v(65.8), v(69.9), "A processor doing its best.", MUTED),
                   (v(69.9), v(73.7), f"Sped up {FEEDS['S05'].speed:g}× — and we’re telling you.", WARN)], y=H - 60, size=48)

def s06(f, t):
    for i, w in enumerate(["Router", "Password", "Sign-up"]):
        s0 = v(75.05) + i * 0.8
        x = W / 2 + (i - 1) * 420
        f.text((x, 150), w, 52, MUTED, at(t, s0), "s")
        k = at(t, s0 + 0.35, 0.25)
        tw = F(52, "s").getlength(w)
        f.line([(x - tw / 2 - 10, 150), (x - tw / 2 - 10 + (tw + 20) * k, 150)], BAD, k, 6)
    a = at(t, v(78.6))
    px, sx, ly = 420, 1500, 520
    f.rect((px - 80, ly - 150, px + 80, ly + 150), a, fill=PANEL, outline=INK, width=4, r=24)
    f.text((px, ly + 200), "Phone", 34, INK, a, "s")
    f.rect((sx - 160, ly - 110, sx + 160, ly + 90), a, fill=PANEL, outline=BRAND, width=4, r=14)
    f.rect((sx - 200, ly + 90, sx + 200, ly + 115), a, fill=RAISED, outline=BRAND, width=3, r=8)
    f.text((sx, ly - 10), "Station", 36, BRAND, a, "s")
    f.line([(px + 80, ly - 60), (sx - 160, ly - 60)], DEVICE, a, 4)
    f.text(((px + sx) / 2, ly - 95), "Wi-Fi Direct", 32, DEVICE, a, "s")
    f.dashed((px + 80, ly + 50), (sx - 160, ly + 50), CLOUD, a, 4)
    f.text(((px + sx) / 2, ly + 90), "Bluetooth · 512 bytes at a time", 32, CLOUD, a, "s")
    # a photo crossing in pieces
    b = at(t, v(82.2))
    if b > 0:
        for k in range(16):
            p = clamp((t - v(82.2) - k * 0.32) / 1.6)
            if p <= 0 or p >= 1: continue
            x = px + 80 + (sx - px - 240) * p
            f.rect((x - 13, ly + 37, x + 13, ly + 63), b, fill=CLOUD, r=4)
        sent = int(clamp((t - v(82.2)) / (16 * 0.32 + 1.6)) * 16)
        f.text((px, ly - 230), f"photo: {sent}/16 pieces", 32, CLOUD, b, "m")
    caption(f, t, [(v(88.8), v(91.5), "Like moving house on a bicycle.", WARN)], size=60)

def s07(f, t):
    slot(f, t, "S07", ["Translator. Say: “Where is the nearest clinic?”", "PHANTOM says it in French, out loud."])
    caption(f, t, [(v(92.8), v(95.0), "Ask in your language.", INK),
                   (v(95.0), v(98.0), "Hear it in theirs. Out loud.", BRAND)], y=H - 80)

def s08(f, t):
    f.text((W / 2, 110), "The honest bit.", 76, WARN, at(t, v(99.3)), "k", dy=20)
    f.rect((180, 200, W - 180, 860), at(t, v(99.6)), fill=PANEL, outline=RAISED, width=3, r=20)
    f.text((230, 245), "failure log", 28, MUTED, at(t, v(99.6)), "m", anchor="lm")
    fails = at(t, v(126.95), 0.6)
    dim = 1 - 0.6 * fails
    rows = [(v(101.8), "top-end test phone in the cloud", "“Not on this phone”"),
            (v(110.5), "Wi-Fi Direct link restarted", None),
            (v(115.0), "compass", "looking for its keys"),
            (v(118.8), "station opened in the wrong browser", "answered: 0 · for days")]
    for i, (s0, left, right) in enumerate(rows):
        y = 320 + i * 95
        a = at(t, s0) * dim
        f.text((240, y), "✗", 40, BAD, a, "y", anchor="lm")
        f.text((300, y), left, 40, BAD, a, "m", anchor="lm")
        if i == 1:
            n = int(clamp((t - s0) / 2.2) * 39)
            f.text((1080, y), f"× {n}", 44, WARN, a, "mb", anchor="lm")
        elif right:
            f.text((W - 240, y), right, 36, MUTED, a, "m", anchor="rm")
        if i == 2:
            ang = (t - s0) * 9 + math.sin((t - s0) * 3) * 2
            cx, cy = 900, y
            f.circle(cx, cy, 34, a, outline=MUTED, width=3)
            tip = (cx + 30 * math.cos(ang), cy + 30 * math.sin(ang))
            f.line([(cx, cy), tip], BAD, a, 5)
    f.text((W / 2, 740), "Very calm. Very wrong.", 48, WARN, at(t, v(122.6)) * (1 - fails), "s")
    for i, r in enumerate(["RULE  station AI goes quiet → phones route around it",
                           "RULE  …and they tell you why"]):
        ra = at(t, v(127.0) + i * 2.8)
        f.text((240, 710 + i * 70), "✓", 40, DEVICE, ra, "y", anchor="lm")
        f.text((300, 710 + i * 70), r, 40, DEVICE, ra, "mb", anchor="lm")
    f.text((W / 2, 945), "Every failure is now a rule.", 52, INK, at(t, v(126.95)), "b")

def s09(f, t):
    if real(f, "S09"):
        caption(f, t, [(v(136.4), v(142.2), "Asked before? Answered instantly. No model work.", SHARED),
                       (v(142.2), v(145.0), "Every question and answer: signed and chained.", BRAND)], y=H - 60, size=46)
        for i, (txt, col) in enumerate([("On this device", DEVICE), ("Cloud", CLOUD), ("Shared", SHARED)]):
            f.chip(W / 2 + (i - 1) * 380, H - 60, txt, col, at(t, v(145.2) + i * 0.5) * (t >= v(145.0)), 36, "b")
        return
    a1, a2 = at(t, v(136.4)), at(t, v(137.6))
    f.rect((140, 170, 900, 260), a1, fill=RAISED, outline=INK, width=2, r=40)
    f.text((520, 215), "How do I purify water to drink?", 36, INK, a1)
    f.rect((140, 300, 900, 390), a2, fill=RAISED, outline=INK, width=2, r=40)
    f.text((520, 345), "Hi, how do I purify water to drink please", 36, INK, a2)
    b = at(t, v(138.8))
    f.line([(900, 215), (1040, 280)], SHARED, b, 4); f.line([(900, 345), (1040, 280)], SHARED, b, 4)
    f.chip(1400, 280, "Shared · instant · model work: 0", SHARED, b, 34, "b")
    # signed ledger
    c = at(t, v(142.1))
    f.text((W / 2, 520), "every question and answer, signed and chained", 34, MUTED, c, "s")
    for i in range(5):
        x = 260 + i * 350
        ai = at(t, v(142.3) + i * 0.35)
        f.rect((x - 130, 580, x + 130, 700), ai, fill=PANEL, outline=BRAND, width=3, r=12)
        f.text((x, 615), f"#{1041 + i} · signed", 28, BRAND, ai, "mb")
        f.text((x, 660), "prev → hash", 26, MUTED, ai, "m")
        if i: f.line([(x - 220, 640), (x - 130, 640)], BRAND, ai, 4)
    for i, (txt, col) in enumerate([("On this device", DEVICE), ("Cloud", CLOUD), ("Shared", SHARED)]):
        f.chip(W / 2 + (i - 1) * 440, 850, txt, col, at(t, v(145.2) + i * 0.6), 40, "b")

def s10(f, t):
    out = at(t, v(157.9), 0.5)
    f.text((W / 2, 330), "PHANTOM won’t replace the internet.", 66, INK, at(t, v(151.15)) * (1 - out), "b", dy=20)
    f.text((W / 2, 430), "It’s what you have when the internet isn’t there.", 54, MUTED, at(t, v(154.44)) * (1 - out), "s", dy=20)
    logo(f.img, W / 2, 400, 520, out * f.sa)
    f.text((W / 2, 740), "Share AI like you share Wi-Fi.", 66, INK, out, "b", dy=20)
    f.text((W / 2, 830), "Everyone deserves to know.", 54, BRAND, at(t, v(161.17)), "s", dy=20)
    f.text((W / 2, H - 50), "Built with Firebase AI Logic hybrid inference  ·  Voice: AI-generated", 26, MUTED,
           at(t, v(162.0)), "r")

_B = [0.0] + [tm(b + DELTA - OFF) + OFF for b in (17.65, 23.3, 41.5, 65.3, 81.8, 99.5, 106.0, 143.1, 157.85)] + [END]
SCENES = list(zip(_B[:-1], _B[1:], [s01, s02, s03, s04, s05, s06, s07, s08, s09, s10]))
_win = {fn: (a, b) for a, b, fn in SCENES}
for _k, _fn in (("S01", s01), ("S05", s05), ("S07", s07)):
    FEEDS[_k].fit(_win[_fn][1] - _win[_fn][0] - 0.4)
FEEDS["S09"].fit(_win[s09][1] - _win[s09][0] - 1.0)
FEEDS["S04"].fit(_win[s04][1] - v(47.0) - 0.6)

def render(t):
    for s0, s1, fn in SCENES:
        if s0 <= t < s1:
            fade = 0.35
            sa = clamp((t - s0) / fade) * clamp((s1 - t) / fade) if s0 > 0 else clamp((s1 - t) / fade)
            if fn is s10: sa = clamp((t - s0) / fade) * clamp((END - t) / 0.8)
            fr = Frame(sa); fn(fr, t)
            return fr.img
    return Image.new("RGB", (W, H), BG)

def main():
    if "--stills" in sys.argv:
        os.makedirs(os.path.join(HERE, "stills"), exist_ok=True)
        for x in sys.argv[sys.argv.index("--stills") + 1:]:
            render(float(x)).save(os.path.join(HERE, "stills", f"t{float(x):06.1f}.png"))
        return
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-i", VOICE, "-filter_complex", f"[1:a]adelay={int(OFF*1000)}:all=1,apad[a]",
           "-map", "0:v", "-map", "[a]", "-t", str(END),
           "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", OUT]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    n = int(END * FPS)
    for i in range(n):
        t = i / FPS
        p.stdin.write(render(t).tobytes())
        if i % (FPS * 10) == 0: print(f"{t:5.0f}s / {END:.0f}s", flush=True)
    p.stdin.close(); p.wait()
    print("done:", OUT)

if __name__ == "__main__":
    main()
