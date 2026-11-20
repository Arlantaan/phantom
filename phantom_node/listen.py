"""The station's ears: speech to text, offline, in about 100 languages.

A phone with no data can't download a speech pack for French or Chinese, so it can't understand those
languages by itself. It records instead and sends the recording here (16 kHz mono 16-bit PCM). The station
turns it into text with Whisper, running on this machine. The model is downloaded once, while the station
is online (`python -m phantom_node.listen download`), into models/; after that nothing leaves the station.
"""
from __future__ import annotations

import os
import sys
import threading
from pathlib import Path

MODEL_DIR = Path(__file__).resolve().parent.parent / "models"
SIZES = ("small", "base")          # best first: small is clearly better at Chinese; base is faster
MAX_SECONDS = 30
_model = None
_size = None
_lock = threading.Lock()


def available_size() -> str | None:
    """The best model already downloaded to this station, or None."""
    want = os.environ.get("PHANTOM_LISTEN_MODEL")
    for size in ([want] if want else SIZES):
        if any(MODEL_DIR.glob(f"models--Systran--faster-whisper-{size}/snapshots/*/model.bin")):
            return size
    return None


def ready() -> bool:
    return available_size() is not None


def _load():
    global _model, _size
    if _model is None:
        size = available_size()
        if size is None:
            raise RuntimeError("no speech model on this station: run python -m phantom_node.listen download")
        from faster_whisper import WhisperModel
        _model = WhisperModel(size, device="cpu", compute_type="int8", download_root=str(MODEL_DIR),
                              local_files_only=True, cpu_threads=max(2, (os.cpu_count() or 4) - 1))
        _size = size
    return _model


def warm() -> None:
    """Load the model in the background at startup, so the first phone doesn't wait for it."""
    if ready():
        threading.Thread(target=lambda: _with_lock(_load), daemon=True).start()


def _with_lock(fn):
    with _lock:
        return fn()


# Whisper writes Chinese in traditional or simplified characters at random; a short hint in simplified
# characters keeps it simplified (what Chrome's Translator and most travellers expect).
HINTS = {"zh": "以下是普通话的句子。"}


def transcribe(pcm: bytes, lang: str) -> str:
    """`pcm`: 16 kHz mono signed 16-bit little-endian. `lang`: a tag such as "fr-FR" ("" = detect)."""
    import numpy as np
    audio = np.frombuffer(pcm[: len(pcm) // 2 * 2], dtype="<i2").astype(np.float32) / 32768.0
    audio = audio[: 16000 * MAX_SECONDS]
    code = (lang or "").split("-")[0].lower() or None

    def run():
        segments, _ = _load().transcribe(audio, language=code, beam_size=1, vad_filter=True,
                                         condition_on_previous_text=False, initial_prompt=HINTS.get(code or ""))
        return " ".join(s.text.strip() for s in segments).strip()
    return _with_lock(run)


def download(sizes=SIZES) -> None:
    from faster_whisper import WhisperModel
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    for size in sizes:
        WhisperModel(size, device="cpu", compute_type="int8", download_root=str(MODEL_DIR))
        print(f"speech model '{size}' ready in {MODEL_DIR}")


if __name__ == "__main__":
    if sys.argv[1:2] == ["download"]:
        download(tuple(sys.argv[2:]) or SIZES)
    else:
        print("usage: python -m phantom_node.listen download [small|base]")
