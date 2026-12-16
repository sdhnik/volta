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


FAILED = []


async def save_with_retry(text: str, voice: str, rate: str, path: pathlib.Path, tries: int = 6) -> bool:
    for attempt in range(1, tries + 1):
        try:
            await edge_tts.Communicate(text, voice, rate=rate).save(str(path))
            await asyncio.sleep(1)  # не засипати сервіс запитами
            return True
        except Exception as exc:  # мережа або сервіс
            print(f"  спроба {attempt}/{tries} не вдалася ({voice}, {rate}): {type(exc).__name__}")
            if path.exists():
                path.unlink()
            await asyncio.sleep(3 * attempt)
    FAILED.append((voice, rate, text))
    return False


async def synth(voice_key: str, speed: str, text: str, path: pathlib.Path):
    return await save_with_retry(text, VOICES[voice_key], RATES[speed], path)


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
            if await synth(voice, speed, text, path):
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
            ok = await save_with_retry(el_text, name, rate, SAMPLES / f"{name}_{speed}.mp3")
            print(f"{name} {speed}: {'ok' if ok else 'FAIL'}")
    for name in ukrainian:
        ok = await save_with_retry(uk_text, name, "+0%", SAMPLES / f"{name}.mp3")
        print(f"{name}: {'ok' if ok else 'FAIL'}")


if __name__ == "__main__":
    if "--samples" in sys.argv and not any(SAMPLES.glob("*.mp3")):
        asyncio.run(build_samples())
    asyncio.run(build_lessons())
    if FAILED:
        print(f"не озвучено: {len(FAILED)}")
        for voice, rate, text in FAILED:
            print("  -", voice, rate, text)
        sys.exit(1)
