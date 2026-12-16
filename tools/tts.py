"""Volta: озвучує уроки через edge-tts.

Проходить по lessons/**/*.json і для кожної фрази, яку треба озвучити,
створює audio/cards/<hash>.mp3, якщо такого файлу ще немає.
Хеш береться від голосу, швидкості й тексту, тож однакові фрази
озвучуються один раз і перевикористовуються.

Запуск: python tools/tts.py [--samples]
"""
import asyncio
import hashlib
import json
import pathlib
import sys

import edge_tts

ROOT = pathlib.Path(__file__).resolve().parent.parent
CARDS = ROOT / "audio" / "cards"
SAMPLES = ROOT / "audio" / "samples"

VOICES = {
    "f": "el-GR-AthinaNeural",
    "m": "el-GR-NestorasNeural",
    "uk": "uk-UA-PolinaNeural",
}
RATES = {"slow": "-25%", "normal": "+0%"}


def card_id(voice: str, rate: str, text: str) -> str:
    return hashlib.sha1(f"{voice}|{rate}|{text}".encode("utf-8")).hexdigest()[:16]


def jobs_for_lesson(lesson: dict):
    """Повертає список (voice, rate, text) для всіх фраз уроку."""
    out = []
    for part in lesson.get("parts", []):
        if part.get("intro"):
            out.append(("uk", "normal", part["intro"]))
        if part["type"] == "words":
            for item in part["items"]:
                out.append(("uk", "normal", item["uk"]))
                out.append(("f", "slow", item["el"]))
                out.append(("f", "normal", item["el"]))
        elif part["type"] == "dialogue":
            for speed in part.get("speeds", ["normal"]):
                for line in part["lines"]:
                    out.append((line.get("voice", "f"), speed, line["el"]))
    return out


async def synth(voice_key: str, speed: str, text: str, path: pathlib.Path):
    communicate = edge_tts.Communicate(text, VOICES[voice_key], rate=RATES[speed])
    await communicate.save(str(path))


async def build_lessons():
    CARDS.mkdir(parents=True, exist_ok=True)
    made = skipped = 0
    for lesson_path in sorted((ROOT / "lessons").rglob("*.json")):
        lesson = json.loads(lesson_path.read_text("utf-8"))
        for voice, speed, text in jobs_for_lesson(lesson):
            path = CARDS / f"{card_id(voice, speed, text)}.mp3"
            if path.exists():
                skipped += 1
                continue
            await synth(voice, speed, text, path)
            made += 1
    print(f"cards: {made} new, {skipped} already there")


async def build_samples():
    """Короткі зразки голосів, щоб обрати, які звучать найкраще."""
    SAMPLES.mkdir(parents=True, exist_ok=True)
    voices = await edge_tts.list_voices()
    greek = [v["ShortName"] for v in voices if v["Locale"] == "el-GR"]
    ukrainian = [v["ShortName"] for v in voices if v["Locale"] == "uk-UA"]
    print("el-GR voices:", greek)
    print("uk-UA voices:", ukrainian)
    el_text = "Συγγνώμη, πού είναι η στάση; Θέλω ένα εισιτήριο για τη Λευκωσία."
    uk_text = "Зараз нові слова. Тема: транспорт і місто."
    for name in greek:
        for speed, rate in RATES.items():
            await edge_tts.Communicate(el_text, name, rate=rate).save(str(SAMPLES / f"{name}_{speed}.mp3"))
    for name in ukrainian:
        await edge_tts.Communicate(uk_text, name).save(str(SAMPLES / f"{name}.mp3"))


if __name__ == "__main__":
    if "--samples" in sys.argv:
        asyncio.run(build_samples())
    asyncio.run(build_lessons())
