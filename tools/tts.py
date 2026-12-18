"""Volta: озвучує уроки.

Проходить по lessons/**/*.json і для кожної фрази, яку треба озвучити,
шукає готовий файл або озвучує його.

Ідентифікатор фрази (card id) = sha1("<голос>|<темп>|<текст>")[:16], де голос
це ключ із VOICES (f, m, uk), а темп це slow або normal. Плеєр знаходить файл
через audio/index.json:

    "<card id>": {"file": "<ім'я>.mp3", "voice": "...", "rate": "...", "fallback": false,
                  "duration": 1.23}

duration (секунди) потрібна плеєру для смужки прогресу, перемотки й хвилин.

Порядок спроб для кожної фрази:
  1. основний голос edge-tts, кілька спроб;
  2. ще одне коло наприкінці запуску для всього, що не вийшло;
  3. запасний голос (FALLBACKS), файл позначається fallback: true.
Наступні запуски знову пробують основний голос для фраз із fallback
і замінюють запасний файл, щойно вийде.

Запуск: python tools/tts.py [--samples]
"""
import asyncio
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
CARDS = ROOT / "audio" / "cards"
SAMPLES = ROOT / "audio" / "samples"
INDEX = ROOT / "audio" / "index.json"

VOICES = {
    "f": "el-GR-AthinaNeural",
    "m": "el-GR-NestorasNeural",
    "uk": "uk-UA-PolinaNeural",
}
RATES = {"slow": "-25%", "normal": "+0%"}

# Запасні варіанти по черзі. ("edge", голос) або ("google", мова).
FALLBACKS = {
    "f": [("google", "el")],
    "m": [("edge", "el-GR-AthinaNeural"), ("google", "el")],
    "uk": [("edge", "uk-UA-OstapNeural"), ("google", "uk")],
}
WORD_VOICE = "m"  # слова читає Nestoras: звучить краще й стабільніший


def card_id(voice: str, speed: str, text: str) -> str:
    return hashlib.sha1(f"{voice}|{speed}|{text}".encode("utf-8")).hexdigest()[:16]


def file_id(engine: str, voice: str, speed: str, text: str) -> str:
    """Ім'я файлу для запасного варіанта, щоб не плутати з основним."""
    return hashlib.sha1(f"{engine}:{voice}|{speed}|{text}".encode("utf-8")).hexdigest()[:16]


def jobs_for_lesson(lesson: dict):
    """Повертає список (voice, speed, text) для всіх фраз уроку."""
    out = []
    for part in lesson.get("parts", []):
        if part.get("intro"):
            out.append(("uk", "normal", part["intro"]))
        if part["type"] in ("words", "review"):
            voice = part.get("voice", WORD_VOICE)
            for item in part["items"]:
                out.append(("uk", "normal", item["uk"]))
                out.append((voice, "slow", item["el"]))
                out.append((voice, "normal", item["el"]))
        elif part["type"] == "dialogue":
            for speed in part.get("speeds", ["normal"]):
                for line in part["lines"]:
                    out.append((line.get("voice", "f"), speed, line["el"]))
        elif part["type"] == "explain":
            for line in part["lines"]:
                if line.get("uk"):
                    out.append(("uk", "normal", line["uk"]))
                if line.get("el"):
                    out.append(("m", "slow", line["el"]))
                    out.append(("m", "normal", line["el"]))
        elif part["type"] == "questions":
            # запитання читає Nestoras повільно, зразок відповіді Athina
            for item in part["items"]:
                out.append(("m", "slow", item["el"]))
                out.append(("f", "normal", item["answer"]))
    return out


async def edge_save(text: str, voice: str, speed: str, path: pathlib.Path, tries: int) -> bool:
    import edge_tts  # тут, щоб check_lesson міг брати jobs_for_lesson без edge-tts

    for attempt in range(1, tries + 1):
        try:
            await edge_tts.Communicate(text, voice, rate=RATES[speed]).save(str(path))
            await asyncio.sleep(1)  # не засипати сервіс запитами
            return True
        except Exception as exc:  # мережа або сервіс
            print(f"  {voice} {speed} спроба {attempt}/{tries}: {type(exc).__name__}")
            path.unlink(missing_ok=True)
            if attempt < tries:
                await asyncio.sleep(3 * attempt)
    return False


async def google_save(text: str, lang: str, speed: str, path: pathlib.Path, tries: int = 3) -> bool:
    from gtts import gTTS  # Google Translate, без ключа; темп лише slow/normal

    for attempt in range(1, tries + 1):
        try:
            await asyncio.to_thread(gTTS(text, lang=lang, slow=(speed == "slow")).save, str(path))
            return True
        except Exception as exc:
            print(f"  google {lang} {speed} спроба {attempt}/{tries}: {type(exc).__name__}")
            path.unlink(missing_ok=True)
            await asyncio.sleep(5 * attempt)
    return False


async def primary(voice: str, speed: str, text: str, tries: int) -> dict | None:
    cid = card_id(voice, speed, text)
    path = CARDS / f"{cid}.mp3"
    if path.exists() or await edge_save(text, VOICES[voice], speed, path, tries):
        return {"file": path.name, "voice": VOICES[voice], "rate": RATES[speed], "fallback": False}
    return None


async def fallback(voice: str, speed: str, text: str) -> dict | None:
    for engine, name in FALLBACKS[voice]:
        fid = file_id(engine, name, speed, text)
        path = CARDS / f"{fid}.mp3"
        if path.exists():
            ok = True
        elif engine == "edge":
            ok = await edge_save(text, name, speed, path, tries=3)
        else:
            ok = await google_save(text, name, speed, path)
        if ok:
            rate = RATES[speed] if engine == "edge" else speed
            return {"file": path.name, "voice": f"{engine}:{name}", "rate": rate, "fallback": True}
    return None


def duration(path: pathlib.Path) -> float:
    from mutagen.mp3 import MP3

    return round(MP3(str(path)).info.length, 2)


def load_index() -> dict:
    if INDEX.exists():
        return json.loads(INDEX.read_text("utf-8"))
    return {}


def save_index(index: dict):
    INDEX.write_text(json.dumps(dict(sorted(index.items())), ensure_ascii=False, indent=1) + "\n", "utf-8")


def all_jobs():
    """Фрази всіх уроків і список зламаних файлів (їх пропускаємо, решта озвучується)."""
    seen, broken = {}, []
    for lesson_path in sorted((ROOT / "lessons").rglob("*.json")):
        if lesson_path.stem not in ("am", "pm"):  # talk.json — бриф розмови, озвучувати нічого
            continue
        try:
            jobs = jobs_for_lesson(json.loads(lesson_path.read_text("utf-8")))
        except Exception as exc:  # зламаний JSON чи немає поля: не зупиняти озвучку решти
            rel = lesson_path.relative_to(ROOT)
            print(f"ПОМИЛКА {rel}: {type(exc).__name__}: {exc} — урок пропущено")
            broken.append(str(rel))
            continue
        for job in jobs:
            seen[card_id(*job)] = job
    return seen, broken


async def build_lessons() -> list:
    CARDS.mkdir(parents=True, exist_ok=True)
    index = load_index()
    jobs, broken = all_jobs()
    stats = {"ready": 0, "new": 0, "upgraded": 0, "fallback": 0}

    # 1. Основний голос: нові фрази й ті, що досі на запасному.
    pending = []
    for cid, (voice, speed, text) in jobs.items():
        entry = index.get(cid)
        if entry and not entry["fallback"]:
            stats["ready"] += 1
            continue
        tries = 1 if entry else 3  # запасний файл уже є: лише одна спроба оновити
        got = await primary(voice, speed, text, tries)
        if got:
            stats["upgraded" if entry else "new"] += 1
            index[cid] = got
        elif not entry:
            pending.append(cid)

    # 2. Ще одне коло: збої edge-tts часто короткочасні.
    if pending:
        print(f"друге коло для {len(pending)} фраз")
        await asyncio.sleep(20)
    failed = []
    for cid in pending:
        voice, speed, text = jobs[cid]
        got = await primary(voice, speed, text, 3) or await fallback(voice, speed, text)
        if got:
            index[cid] = got
            stats["fallback" if got["fallback"] else "new"] += 1
            if got["fallback"]:
                print(f"  запасний голос {got['voice']}: {text}")
        else:
            failed.append(jobs[cid])

    # 3. Прибрати із каталогу записи, яких немає в жодному уроці, і осиротілі файли.
    #    Якщо якийсь урок зламаний, не прибираємо нічого: його фрази теж здавалися б зайвими.
    if broken:
        print("прибирання пропущено: є зламані уроки")
    else:
        for cid in list(index):
            if cid not in jobs:
                del index[cid]
        used = {e["file"] for e in index.values()}
        for mp3 in CARDS.glob("*.mp3"):
            if mp3.name not in used:
                mp3.unlink()

    # 4. Тривалість кожного файлу для плеєра.
    for entry in index.values():
        if "duration" not in entry:
            entry["duration"] = duration(CARDS / entry["file"])

    save_index(index)
    print("cards: " + ", ".join(f"{k} {v}" for k, v in stats.items()))
    on_fallback = sum(e["fallback"] for e in index.values())
    if on_fallback:
        print(f"на запасному голосі зараз: {on_fallback}")
    return failed, broken


async def build_samples():
    """Короткі зразки голосів, щоб обрати, які звучать найкраще."""
    import edge_tts

    SAMPLES.mkdir(parents=True, exist_ok=True)
    voices = await edge_tts.list_voices()
    greek = [v["ShortName"] for v in voices if v["Locale"] == "el-GR"]
    ukrainian = [v["ShortName"] for v in voices if v["Locale"] == "uk-UA"]
    print("el-GR voices:", greek)
    print("uk-UA voices:", ukrainian)
    el_text = "Συγγνώμη, πού είναι η στάση; Θέλω ένα εισιτήριο για τη Λευκωσία."
    uk_text = "Зараз нові слова. Тема: транспорт і місто."
    for name in greek:
        for speed in RATES:
            ok = await edge_save(el_text, name, speed, SAMPLES / f"{name}_{speed}.mp3", 4)
            print(f"{name} {speed}: {'ok' if ok else 'FAIL'}")
    for name in ukrainian:
        ok = await edge_save(uk_text, name, "normal", SAMPLES / f"{name}.mp3", 4)
        print(f"{name}: {'ok' if ok else 'FAIL'}")


if __name__ == "__main__":
    if "--samples" in sys.argv and not any(SAMPLES.glob("*.mp3")):
        asyncio.run(build_samples())
    failed, broken = asyncio.run(build_lessons())
    if failed:
        print(f"не озвучено зовсім: {len(failed)}")
        for voice, speed, text in failed:
            print("  -", voice, speed, text)
    if broken:
        print(f"зламані уроки (не озвучені): {', '.join(broken)}")
    if failed or broken:
        sys.exit(1)
