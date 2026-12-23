"""Грецькі голоси, які озвучують на самій машині (Pocket TTS Greek, CC BY 4.0, myned-ai): f2, f3, m2, m3, m4 у tools/tts.py.

Модель щоразу читає трохи інакше й інколи ковтає слово, тому кожну фразу слухає розпізнавач (Whisper)
і невдалу спробу повторюємо. Важкі пакети ставляться лише в GitHub Actions і лише тоді, коли такий голос потрібен.
"""
import difflib
import os
import pathlib
import re
import subprocess
import sys
import unicodedata

MODEL = "hf://myned-ai/pocket-tts-greek"
TRIES = 6
WHISPER = os.environ.get("VOLTA_WHISPER", "large-v3-turbo")
LOUD = -18.5  # гучність мовлення, дБ: між Афіною й Несторасом з edge-tts
# Короткі репліки модель ковтає. Тому читає їх після вступного речення, а його відрізаємо по паузі.
LEAD = "Άκουσε προσεκτικά την επόμενη λέξη. "
SHORT = 3  # слів
STATE = {}


def ensure():
    try:
        import faster_whisper  # noqa: F401
        import numpy  # noqa: F401
        import pocket_tts  # noqa: F401
    except ImportError:
        if not os.environ.get("GITHUB_ACTIONS"):
            raise
        pip = [sys.executable, "-m", "pip", "install", "-q"]
        subprocess.run([*pip, "torch", "--index-url", "https://download.pytorch.org/whl/cpu"], check=True)
        subprocess.run([*pip, "numpy", "pocket-tts==4.0.1", "faster-whisper"], check=True)


def sounds(text: str) -> str:
    """Як фраза звучить, без правопису: розпізнавач пише «ι» замість «η» чи «ει»."""
    t = unicodedata.normalize("NFD", text.lower())
    t = "".join(c for c in t if not unicodedata.combining(c)).replace("ς", "σ")
    for a, b in (("αι", "ε"), ("ει", "ι"), ("οι", "ι"), ("υι", "ι"), ("η", "ι"), ("υ", "ι"), ("ω", "ο")):
        t = t.replace(a, b)
    t = re.sub(r"[^α-ω]", "", t)
    return re.sub(r"(.)\1", r"\1", t)


def heard_ok(text: str, heard: str) -> bool:
    if re.search(r"\d", heard):  # числа розпізнавач пише цифрами: звіряємо лише решту
        words = [sounds(w) for w in re.findall(r"[^\W\d_]+", heard)]
        return all(not w or w in sounds(text) for w in words)
    want, got = sounds(text), sounds(heard)
    if len(want) <= 5:  # коротке «Ναι» розпізнавач чує по-різному: досить схожості
        return difflib.SequenceMatcher(None, want, got, autojunk=False).ratio() >= 0.6
    return difflib.SequenceMatcher(None, want, got, autojunk=False).ratio() >= 0.88


def transcribe(audio, rate: int) -> str:
    import numpy as np
    from faster_whisper import WhisperModel

    if "whisper" not in STATE:
        STATE["whisper"] = WhisperModel(WHISPER, device="cpu", compute_type="int8", cpu_threads=os.cpu_count())
    n = int(len(audio) * 16000 / rate)
    a = np.interp(np.arange(n) * rate / 16000, np.arange(len(audio)), audio).astype(np.float32)
    segs, _ = STATE["whisper"].transcribe(a, language="el", beam_size=1, condition_on_previous_text=False)
    return " ".join(s.text.strip() for s in segs)


def trim(audio, rate: int):
    """Без тиші по краях і з однаковою гучністю."""
    import numpy as np

    loud = np.flatnonzero(np.abs(audio) > 0.01)
    if not len(loud):
        return audio
    a = audio[max(loud[0] - rate // 20, 0) : loud[-1] + rate // 8]
    n = rate // 50
    frames = np.sqrt((a[: len(a) // n * n].reshape(-1, n) ** 2).mean(1))
    speech = np.sqrt((frames[frames > frames.max() * 0.1] ** 2).mean())
    gain = min(10 ** (LOUD / 20) / speech, 0.95 / np.abs(a).max())
    return np.concatenate([a * gain, np.zeros(rate // 5, a.dtype)])


def after_pause(audio, rate: int):
    """Те, що звучить після найдовшої паузи, або None."""
    import numpy as np

    n = rate // 50
    loud = np.flatnonzero(np.abs(audio[: len(audio) // n * n]).reshape(-1, n).max(1) > 0.012)
    gaps = np.diff(loud)
    if not len(gaps) or gaps.max() < 10:  # менше 0,2 с: межі речень не чути
        return None
    return audio[(loud[int(np.argmax(gaps)) + 1] - 3) * n :]


def speech(name: str, text: str):
    """Перевірена озвучка фрази (для slow і normal та сама) або None."""
    key = (name, text)
    if key in STATE:
        return STATE[key]
    ensure()  # до будь-якого важкого імпорту: у GitHub Actions пакетів ще немає
    import numpy as np
    from pocket_tts import TTSModel

    if "model" not in STATE:
        STATE["model"] = TTSModel.load_model(config=f"{MODEL}/greek.yaml")
    model = STATE["model"]
    if name not in STATE:
        STATE[name] = model.get_state_for_audio_prompt(f"{MODEL}/voices/{name}.wav")
    STATE[key] = None
    for n in range(1, TRIES + 1):
        lead = len(text.split()) <= SHORT and n % 3  # двічі зі вступом, раз без нього
        a = model.generate_audio(STATE[name], (LEAD if lead else "") + text).numpy().reshape(-1).astype(np.float32)
        if lead:
            a = after_pause(a, model.sample_rate)
            if a is None:
                continue
        heard = transcribe(a, model.sample_rate)
        if heard_ok(text, heard):
            STATE[key] = trim(a, model.sample_rate), model.sample_rate
            break
        print(f"  {name} спроба {n}/{TRIES}: «{text}» почуто «{heard}»")
    return STATE[key]


def save(name: str, tempo: float, text: str, path: pathlib.Path) -> bool:
    try:
        got = speech(name, text)
    except Exception as exc:  # немає пакетів, моделі чи мережі: далі запасний голос
        print(f"  {name}: {type(exc).__name__}: {str(exc)[:200]}")
        return False
    if not got:
        return False
    audio, rate = got
    af = ["-af", f"atempo={tempo}"] if tempo != 1 else []
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(rate), "-ac", "1", "-i", "-", *af, "-b:a", "48k", str(path)]
    return subprocess.run(cmd, input=audio.tobytes()).returncode == 0
