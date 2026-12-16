"""Volta: службові звуки плеєра (audio/ui/).

Синтезує власні звуки, без чужих файлів:
  tick.mp3     короткий тихий сигнал між словами й репліками
  chime.mp3    дзвіночок між частинами плейлиста
  silence-*.mp3 тиша для пауз (0.5, 1, 2, 5 с): паузи грають як звук,
               тож телефон не зупиняє плеєр на заблокованому екрані

Формат як у edge-tts: mp3, моно, 24 кГц, 48 кбіт/с.
Запуск: python tools/ui_sounds.py (потрібні numpy і ffmpeg)
"""
import pathlib
import subprocess
import wave

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "audio" / "ui"
RATE = 24000


def tone(freqs, dur, decay, gain):
    t = np.arange(int(RATE * dur)) / RATE
    sig = np.zeros_like(t)
    for f, a in freqs:
        sig += a * np.sin(2 * np.pi * f * t)
    attack = np.minimum(1, t / 0.008)
    return gain * sig * attack * np.exp(-t / decay)


def bell(f, dur, gain):
    # дзвіночок: основний тон і кілька негармонійних обертонів
    return tone([(f, 1.0), (f * 2.0, 0.35), (f * 2.76, 0.18), (f * 5.4, 0.06)], dur, dur / 4, gain)


def save(name, sig):
    OUT.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(sig, -1, 1) * 32767).astype("<i2")
    wav = OUT / f"{name}.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm.tobytes())
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-ac", "1", "-ar", str(RATE),
         "-b:a", "48k", str(OUT / f"{name}.mp3")],
        check=True,
    )
    wav.unlink()


def main():
    # тік: м'який короткий «тук», 120 мс
    save("tick", np.concatenate([tone([(1320, 1.0), (2640, 0.2)], 0.12, 0.025, 0.22), np.zeros(int(RATE * 0.05))]))

    # дзвіночок: дві ноти вгору (мі → ля), ~1.3 с
    a = bell(659.25, 1.3, 0.22)
    b = bell(880.0, 1.1, 0.22)
    sig = np.zeros(int(RATE * 1.45))
    sig[: len(a)] += a
    off = int(RATE * 0.16)
    sig[off: off + len(b)] += b
    save("chime", sig / max(1.0, np.abs(sig).max() / 0.5))

    for sec in (0.5, 1, 2, 5):
        save(f"silence-{sec:g}", np.zeros(int(RATE * sec)))


if __name__ == "__main__":
    main()
