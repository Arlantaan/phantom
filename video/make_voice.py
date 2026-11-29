"""Natural voice-over with edge-tts, plus a time map so the video follows it.

Run with the project venv:  .venv/Scripts/python.exe video/make_voice.py [voice] [rate]
Writes video/voiceover.wav and video/timemap.json. The script is the "One-take voice-over" section of
prompt-context/09-hackathon-submission/PHANTOM-VIDEO-SCRIPT-FINAL.md; `[1s]` / `[2s]` are pauses.
The scene times in make_video.py were measured on the Windows draft voice (voiceover-draft-david.wav);
timemap.json maps each pause in that draft to the same pause in the new voice.
"""
import asyncio, json, os, re, subprocess, sys, wave
import edge_tts

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "../../../prompt-context/09-hackathon-submission/PHANTOM-VIDEO-SCRIPT-FINAL.md")
VOICE = sys.argv[1] if len(sys.argv) > 1 else "en-US-BrianNeural"
RATE = sys.argv[2] if len(sys.argv) > 2 else "+0%"
SR = 24000
PAUSE = {"1s": 0.9, "2s": 1.9}

def segments():
    text = open(SCRIPT, encoding="utf-8").read().split("## One-take voice-over")[1].split("**Recording setup")[0]
    body = " ".join(l[2:].strip() for l in text.splitlines() if l.startswith("> ") and len(l) > 3)
    parts = re.split(r"`\[(1s|2s)\]`", body)
    out = []
    for i in range(0, len(parts), 2):
        say = parts[i].strip()
        pause = PAUSE[parts[i + 1]] if i + 1 < len(parts) else 0.0
        if say: out.append((say, pause))
    return out

async def speak(text, path):
    await edge_tts.Communicate(text, VOICE, rate=RATE).save(path)

def pcm(path):
    return subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"],
                          capture_output=True, check=True).stdout

def trim(raw, thresh=300):
    """Drop the leading/trailing near-silence edge-tts adds, so the pauses are the script's own."""
    n = len(raw) // 2
    vals = memoryview(raw).cast("h")
    a = next((i for i in range(n) if abs(vals[i]) > thresh), 0)
    b = next((i for i in range(n - 1, -1, -1) if abs(vals[i]) > thresh), n - 1)
    pad = int(0.05 * SR)
    return raw[max(0, a - pad) * 2:min(n, b + pad) * 2]

def draft_pauses():
    """Speech segments of the draft voice: silences of 1.4 s and more are the script's pauses."""
    err = subprocess.run(["ffmpeg", "-hide_banner", "-i", os.path.join(HERE, "voiceover-draft-david.wav"),
                          "-af", "silencedetect=n=-45dB:d=1.4", "-f", "null", "-"], capture_output=True, text=True).stderr
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", err)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", err)]
    return list(zip(starts, ends))

def main():
    segs = segments()
    tmp = os.path.join(HERE, "tts-tmp"); os.makedirs(tmp, exist_ok=True)
    audio, t, marks = b"", 0.0, []
    for i, (say, pause) in enumerate(segs):
        mp3 = os.path.join(tmp, f"{i:02d}.mp3")
        asyncio.run(speak(say, mp3))
        raw = trim(pcm(mp3))
        audio += raw; t += len(raw) / 2 / SR
        if pause:
            marks.append((t, t + pause))
            audio += b"\0\0" * int(pause * SR); t += pause
    with wave.open(os.path.join(HERE, "voiceover.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(audio)
    old = draft_pauses()
    if len(old) != len(marks):
        sys.exit(f"pause count differs: draft {len(old)} vs new {len(marks)}; check the script markers")
    with wave.open(os.path.join(HERE, "voiceover-draft-david.wav")) as w:
        old_end = w.getnframes() / w.getframerate()
    pts = [(0.0, 0.0)]
    for (o0, o1), (n0, n1) in zip(old, marks):
        pts += [(o0, n0), (o1, n1)]
    pts.append((old_end, t))
    json.dump({"voice": VOICE, "rate": RATE, "length": t, "points": pts},
              open(os.path.join(HERE, "timemap.json"), "w"), indent=1)
    print(f"{VOICE} {RATE}: {len(segs)} lines, {t:.1f} s")

if __name__ == "__main__":
    main()
