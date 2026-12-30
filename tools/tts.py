"""Volta: озвучує уроки.

Проходить по lessons/**/*.json і для кожної фрази, яку треба озвучити,
шукає готовий файл або озвучує його.

Ідентифікатор фрази (card id) = sha1("<голос>|<темп>|<текст>")[:16], де голос
це ключ із VOICES (f, m, uk; f2, f3, m2, m3, m4 для інших персонажів), а темп це pieces, slow або normal. Плеєр знаходить файл
через audio/index.json:

    "<card id>": {"file": "<ім'я>.mp3", "voice": "...", "rate": "...", "fallback": false,
                  "duration": 1.23}

duration (секунди) потрібна плеєру для смужки прогресу, перемотки й хвилин.

Порядок спроб для кожної фрази:
  1. основний голос, кілька спроб;
     (темп не вийшов — робимо його з іншого запису того самого голосу);
  2. ще одне коло наприкінці запуску для всього, що не вийшло;
  3. запасний голос (BACKUP, потім Google), файл позначається fallback: true.
Персонаж діалогу завжди має один голос: якщо не вийшла хоч одна його репліка, запасний голос читає всі
його репліки в цьому діалозі, в обох темпах, і не збігається з голосами інших персонажів (groups).
Наступні запуски знову пробують основний голос для фраз із fallback і замінюють запасні файли,
щойно вийдуть усі репліки персонажа.

Запуск: python tools/tts.py [--samples]
"""
import asyncio
import hashlib
import json
import pathlib
import re
import sys
import unicodedata

ROOT = pathlib.Path(__file__).resolve().parent.parent
CARDS = ROOT / "audio" / "cards"
SAMPLES = ROOT / "audio" / "samples"
INDEX = ROOT / "audio" / "index.json"

VOICES = {
    "f": "el-GR-AthinaNeural",
    "m": "el-GR-NestorasNeural",
    "uk": "uk-UA-PolinaNeural",
    # голоси, які обрав користувач (22–23 грудня 2026), для інших персонажів діалогів: tools/local_voice.py
    "f2": "pocket:athina",
    "f3": "pocket:katerina",
    "m2": "pocket:spyros",
    "m3": "pocket:kostas",
    "m4": "pocket:nikos",
}
GREEK = tuple(v for v in VOICES if v != "uk")
RATES = {"pieces": "-35%", "slow": "-25%", "normal": "+0%"}
TEMPO = {"pieces": 0.6, "slow": 0.75, "normal": 1}
TEMPO_EDGE = {"pieces": 0.65, "slow": 0.75}  # те саме, що RATES

# Довгі фрази (рішення користувача 23 грудня 2026: «хай буде довше, але зрозуміло»). На слух -25% для них
# усе одно швидко, тож замість slow звучить pieces (по 2–4 слова з паузами). Друге читання завжди у звичайному
# темпі: порядок «повільно, потім нормально» користувач просив повернути того ж вечора.
# Довжину рахує також isLong у site/src/timeline.js: міняй разом. Завдань іспиту й «За столом» це не стосується.
# Однаковий відсоток дає різну швидкість: «Πώς ονομάζεστε;» повільне, а «το επώνυμο» майже як у розмові.
# Тому повільні записи (slow, pieces) ще й міряємо: швидші за CALM_MAX перечитуємо до CALM складів за секунду.
CALM, CALM_MAX = 4.5, 4.8
LONG = 11  # груп голосних, приблизно від 5–6 слів
PIECE_GAP = 0.8  # пауза між шматками, с
STARTERS = set("""και κι αλλά γιατί επειδή όταν αν ότι που για από σε στο στη στην στον στα στις στους με χωρίς μέχρι
    πριν μετά να""".split())


def is_long(text: str) -> bool:
    plain = "".join(c for c in unicodedata.normalize("NFD", text.lower()) if not unicodedata.combining(c))
    return len(re.findall("[αεηιουω]+", plain)) >= LONG


def syllables(text: str) -> int:
    t = unicodedata.normalize("NFC", text.lower())
    t = re.sub("[αά]ι|αί|[εέ]ι|εί|[οό]ι|οί|ού|ου|υι|αυ|αύ|ευ|εύ", "α", t)
    t = "".join(c for c in unicodedata.normalize("NFD", t) if not unicodedata.combining(c))
    return len(re.findall("[αεηιουω]", t))


def pace(path: pathlib.Path, text: str) -> float:
    """Складів за секунду мовлення, без пауз довших за чверть секунди. 0, якщо виміряти не вдалося."""
    import array
    import subprocess

    raw = subprocess.run(["ffmpeg", "-v", "quiet", "-i", str(path), "-f", "s16le", "-ar", "8000", "-ac", "1", "-"],
                         capture_output=True).stdout
    a = array.array("h", raw[: len(raw) // 2 * 2])
    spoken = quiet = 0
    for i in range(0, len(a), 160):  # кадри по 20 мс
        if max(map(abs, a[i : i + 160])) > 330:
            spoken += 1 + (quiet if spoken and quiet <= 12 else 0)
            quiet = 0
        else:
            quiet += 1
    return round(syllables(text) / (spoken * 0.02), 2) if spoken else 0


def needs_calm(key: str, speed: str, text: str) -> bool:
    """Довге slow буває лише в завданнях іспиту: там темп не сповільнюємо."""
    return split_voice(key) != ("uk", None) and (speed == "pieces" or (speed == "slow" and not is_long(text)))


def tempo(speed: str, text: str) -> str:
    """Темп із поправкою на довжину фрази."""
    return "pieces" if speed == "slow" and is_long(text) else speed


def pieces(text: str) -> list[str]:
    """Ділить фразу на смислові шматки: після розділових знаків і перед прийменником чи сполучником."""
    words, out, cur = text.split(), [], []
    for i, word in enumerate(words):
        w = word.lower()
        enough = 3 if w == "να" else 2
        if w in STARTERS and len(cur) >= enough and len(words) - i >= 2 and cur[-1].lower() not in STARTERS:
            out.append(" ".join(cur) + ",")  # кома: диктор не завершує фразу
            cur = []
        cur.append(word)
        if re.search(r"[.,;!?:·…][»)\"]*$", word):
            out.append(" ".join(cur))
            cur = []
    return out + ([" ".join(cur)] if cur else [])

# Запасні голоси по черзі: ("pocket"|"edge", голос) або ("google", мова).
FEMALE = [("pocket", "athina"), ("pocket", "katerina")]
MALE = [("pocket", "spyros"), ("pocket", "kostas"), ("pocket", "nikos")]
BACKUP = {
    "f": [*FEMALE, ("google", "el")],
    "m": [*MALE, ("google", "el")],
    "uk": [("edge", "uk-UA-OstapNeural"), ("google", "uk")],
}


def backups(key: str) -> list:
    """Запасні голоси того самого роду, крім самого себе."""
    voice = split_voice(key)[0]
    return [b for b in BACKUP["uk" if voice == "uk" else voice[0]] if ":".join(b) != VOICES[voice]]


WORD_VOICE = "m"  # слова читає Nestoras: звучить краще й стабільніший

# Ефекти для записів завдань іспиту на етапі «Симуляції». Голос із ефектом пишеться як "f+room":
# card id рахується з повним ключем, тож файл окремий від чистого голосу.
#   room   тихий гомін аудиторії: наші ж грецькі фрази задом наперед, приглушені, + рожевий шум
#   phone  «погана колонка»: лише смуга 300–3400 Гц, стиснення
FX = ("room", "phone")


def fx_voice(voice: str, fx: str | None) -> str:
    return f"{voice}+{fx}" if fx else voice


def split_voice(key: str) -> tuple[str, str | None]:
    voice, _, fx = key.partition("+")
    return voice, fx or None


def babble_sources(text: str, n: int = 3) -> list[pathlib.Path]:
    """Кілька вже озвучених грецьких фраз для гомону; вибір залежить від тексту, щоб був стабільним."""
    index = load_index()
    greek = sorted(e["file"] for e in index.values() if e.get("voice", "").startswith("el-GR") and not e.get("fx"))
    if not greek:
        return []
    h = int(hashlib.sha1(text.encode("utf-8")).hexdigest(), 16)
    picks = [greek[(h >> (8 * i)) % len(greek)] for i in range(n)]
    return [CARDS / f for f in picks if (CARDS / f).exists()]


def apply_fx(path: pathlib.Path, fx: str, text: str) -> bool:
    """Накладає ефект на готовий mp3 (ffmpeg). Тривалість фрази не змінюється."""
    import subprocess

    tmp = path.with_suffix(".fx.mp3")
    if fx == "phone":
        args = ["-i", str(path), "-af", "highpass=f=300,lowpass=f=3400,acompressor=threshold=0.1:ratio=4,volume=1.6"]
    elif fx == "room":
        src = babble_sources(text)
        args = ["-i", str(path)]
        for b in src:
            args += ["-i", str(b)]
        n = len(src)
        chains = [f"anoisesrc=color=pink:amplitude=0.02:sample_rate=24000,lowpass=f=1500[noise]"]
        mix = ["[0:a]apad=pad_dur=0.3[speech]"]
        inputs = "[speech][noise]"
        if n:
            joined = "".join(f"[{i + 1}:a]" for i in range(n))
            chains.append(f"{joined}concat=n={n}:v=0:a=1,areverse,lowpass=f=1800,volume=0.18,aloop=loop=-1:size=2000000000[babble]")
            inputs += "[babble]"
        graph = ";".join(mix + chains + [f"{inputs}amix=inputs={2 + bool(n)}:duration=first:normalize=0[out]"])
        args += ["-filter_complex", graph, "-map", "[out]"]
    else:
        raise ValueError(f"невідомий ефект {fx}")
    res = subprocess.run(["ffmpeg", "-v", "error", "-y", *args, "-ac", "1", "-b:a", "48k", str(tmp)], capture_output=True, text=True)
    if res.returncode:
        print(f"  ефект {fx} не вдався: {res.stderr.strip()[:200]}")
        tmp.unlink(missing_ok=True)
        return False
    tmp.replace(path)
    return True


def card_id(voice: str, speed: str, text: str) -> str:
    return hashlib.sha1(f"{voice}|{speed}|{text}".encode("utf-8")).hexdigest()[:16]


def file_id(engine: str, voice: str, speed: str, text: str) -> str:
    """Ім'я файлу для запасного варіанта, щоб не плутати з основним."""
    return hashlib.sha1(f"{engine}:{voice}|{speed}|{text}".encode("utf-8")).hexdigest()[:16]


def question_voices(part: dict) -> tuple[str, str]:
    """Голоси запитання й відповіді. Відповідь від імені користувача позначає answer_voice: "m"."""
    return ("f", "m") if part.get("answer_voice") == "m" else ("m", "f")


def jobs_for_lesson(lesson: dict):
    """Повертає список (voice, speed, text) для всіх фраз уроку."""
    out = []
    for part in lesson.get("parts", []):
        if part.get("intro"):
            out.append(("uk", "normal", part["intro"]))
        if part["type"] in ("words", "review"):
            for item in part["items"]:
                voice = item.get("voice") or part.get("voice", WORD_VOICE)  # фразу персонажа читає його голос
                out.append(("uk", "normal", item["uk"]))
                out.append((voice, tempo("slow", item["el"]), item["el"]))
                out.append((voice, "normal", item["el"]))
        elif part["type"] == "dialogue":
            for speed in part.get("speeds", ["normal"]):
                for line in part["lines"]:
                    out.append((line.get("voice", "f"), tempo(speed, line["el"]), line["el"]))
        elif part["type"] == "explain":
            for line in part["lines"]:
                if line.get("uk"):
                    out.append(("uk", "normal", line["uk"]))
                if line.get("el"):
                    voice = line.get("voice") or WORD_VOICE
                    out.append((voice, tempo("slow", line["el"]), line["el"]))
                    out.append((voice, "normal", line["el"]))
        elif part["type"] == "exam":
            # завдання іспиту: як examSegs у site/src/timeline.js
            if part.get("instruction"):
                out.append(("m", "normal", part["instruction"]))
            guide = part.get("guide") or {}
            for line in guide.get("how", []):
                if line.get("uk"):
                    out.append(("uk", "normal", line["uk"]))
                if line.get("el"):
                    out.append(("m", "slow", line["el"]))
            for k in ("play", "again", "answer"):
                if guide.get(k) and (k != "again" or part.get("plays", 2) > 1):
                    out.append(("uk", "normal", guide[k]))
            for o in part.get("options", []):
                out.append(("m", "slow", o["el"]))
            for item in part["items"]:
                out.append(("m", "slow", item["el"]))
                for opt in item.get("options", []):
                    out.append(("m", "slow", opt))
            if part.get("plays", 2):
                for line in part["recording"]:
                    out.append((fx_voice(line.get("voice", "f"), line.get("fx", part.get("fx"))), part.get("speed", "normal"), line["el"]))
            for item in part["items"]:
                out.append(("m", "normal", item["el"]))
                out.append(("f", "normal", item.get("say") or item["answer"]))
                if item.get("why"):
                    out.append(("uk", "normal", item["why"]))
        elif part["type"] == "questions":
            # запитання читає Nestoras повільно, зразок відповіді Athina повільно й у темпі (answer_voice: "m" — навпаки)
            for item in part["items"]:
                ask, answer = question_voices(part)
                out.append((ask, tempo("slow", item["el"]), item["el"]))
                if not item.get("me") and not item.get("open"):  # me озвучує volta-media; open без зразка
                    out.append((answer, tempo("slow", item["answer"]), item["answer"]))
                    out.append((answer, "normal", item["answer"]))
    return out


# «За столом»: номери діалогів, як DLG_NAMES у site/src/desk.js
DESK_DLG = ["Πρώτος διάλογος.", "Δεύτερος διάλογος.", "Τρίτος διάλογος.", "Τέταρτος διάλογος.", "Πέμπτος διάλογος.", "Έκτος διάλογος."]


def desk_jobs(desk: dict):
    """Фрази вправи за столом (lessons/<дата>/desk.json), як deskJobs у site/src/desk.js."""
    out = []
    if desk.get("instruction"):
        out.append(("m", "normal", desk["instruction"]))
    for i, d in enumerate(desk.get("dialogues", [])):
        out.append(("m", "normal", DESK_DLG[i]))
        for line in d.get("lines", []):
            out.append((fx_voice(line.get("voice", "f"), line.get("fx", desk.get("fx"))), desk.get("speed", "normal"), line["el"]))
    return out


def ready(path: pathlib.Path) -> bool:
    """Запис є і не порожній (перерваний запуск лишає файл без звуку)."""
    return path.exists() and path.stat().st_size > 0


async def edge_save(text: str, voice: str, speed: str, path: pathlib.Path, tries: int, rate: str | None = None) -> bool:
    import edge_tts  # тут, щоб check_lesson міг брати jobs_for_lesson без edge-tts

    for attempt in range(1, tries + 1):
        try:
            await edge_tts.Communicate(text, voice, rate=rate or RATES[speed]).save(str(path))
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
            await asyncio.to_thread(gTTS(text, lang=lang, slow=(speed != "normal")).save, str(path))
            return True
        except Exception as exc:
            print(f"  google {lang} {speed} спроба {attempt}/{tries}: {type(exc).__name__}")
            path.unlink(missing_ok=True)
            await asyncio.sleep(5 * attempt)
    return False


def join(files: list, path: pathlib.Path, gap: float) -> bool:
    """Склеює записи з паузою gap секунд."""
    import subprocess

    # edge-tts додає понад секунду тиші в кінці: обрізаємо по краях і ставимо свою паузу
    cut = "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.08"
    chains = [f"[{i}:a]aresample=24000,{cut},areverse,{cut},areverse,apad=pad_dur={gap if i < len(files) - 1 else 0.3}[p{i}]"
              for i in range(len(files))]
    joined = "".join(f"[p{i}]" for i in range(len(files)))
    graph = ";".join([*chains, f"{joined}concat=n={len(files)}:v=0:a=1[out]"])
    inputs = [a for f in files for a in ("-i", str(f))]
    res = subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", graph, "-map", "[out]",
                          "-ac", "1", "-b:a", "48k", str(path)], capture_output=True, text=True)
    if res.returncode:
        print(f"  склеювання не вдалося: {res.stderr.strip()[:200]}")
    return res.returncode == 0


# Грецькі слова всередині українського речення. Поліна мовчки пропускає грецькі літери (користувач почув це
# 30 грудня 2026), тож такі шматки читає Несторас, а все речення лишається одним файлом.
GREEK_RUN = re.compile(r"-?[\u0370-\u03ff\u1f00-\u1fff]+(?:[ ,’'-]+[\u0370-\u03ff\u1f00-\u1fff]+)*")
MIX_GAP = 0.2
MIX = "-mix"  # інше імʼя файлу, бо телефон кешує аудіо за адресою


def mixed_runs(text: str) -> list[tuple[str, str]]:
    """Ділить українське речення на [("uk"|"el", шматок)]; без грецьких слів — один шматок."""
    out, pos = [], 0
    for m in GREEK_RUN.finditer(text):
        out += [("uk", text[pos : m.start()]), ("el", m.group().lstrip("-"))]
        pos = m.end()
    out.append(("uk", text[pos:]))
    out = [(lang, s.strip(" «»\"")) for lang, s in out]
    return [(lang, s) for lang, s in out if re.search(r"\w", s)]


def is_mixed(key: str, text: str) -> bool:
    return split_voice(key)[0] == "uk" and bool(GREEK_RUN.search(text))


async def mixed_save(engine: str, name: str, speed: str, text: str, path: pathlib.Path, tries: int) -> bool:
    files, ok = [], True
    for i, (lang, run) in enumerate(mixed_runs(text)):
        files.append(path.with_name(f"{path.stem}.part{i}.mp3"))
        if lang == "el":
            run = {"ι": "ί"}.get(run, run)  # саму «ι» edge-tts не читає
            ok = await synth("edge", VOICES[WORD_VOICE], "slow", run, files[-1], tries)
        else:
            ok = await synth(engine, name, speed, re.sub(r"^[\s»«.,:;—–-]+", "", run), files[-1], tries)
        if not ok:
            break
    ok = ok and join(files, path, MIX_GAP)
    for f in files:
        f.unlink(missing_ok=True)
    return ok


async def pieces_save(text: str, voice: str, path: pathlib.Path, tries: int, rate: str | None = None) -> bool:
    """Озвучує шматки фрази окремо (щоб у кожного була своя інтонація) і склеює з паузами."""
    files, ok = [], True
    for i, piece in enumerate(pieces(text)):
        files.append(path.with_name(f"{path.stem}.part{i}.mp3"))
        ok = await edge_save(piece, voice, "pieces", files[-1], tries, rate)
        if not ok:
            break
    ok = ok and join(files, path, PIECE_GAP)
    for f in files:
        f.unlink(missing_ok=True)
    return ok


async def stretched(text: str, voice: str, speed: str, path: pathlib.Path) -> bool:
    """Робить потрібний темп з іншого запису того самого голосу (без зміни висоти).

    Афіна часто збоїть на одному темпі й читає в іншому, тож персонаж не переходить на запасний голос."""
    import subprocess

    key = next((k for k, v in VOICES.items() if v == voice), None)
    for other in [s for s in ("slow", "normal") if s != speed]:
        src = CARDS / f"{card_id(key, other, text)}.mp3"
        own = src if key and ready(src) else path.with_name(f"{path.stem}.{other}.mp3")
        if own != src and not await edge_save(text, voice, other, own, 2):
            continue
        cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(own), "-af", f"atempo={TEMPO[speed] / TEMPO[other]}",
               "-ac", "1", "-b:a", "48k", str(path)]
        ok = subprocess.run(cmd).returncode == 0
        if own != src:
            own.unlink(missing_ok=True)
        if ok:
            return True
        path.unlink(missing_ok=True)
    return False


async def synth(engine: str, name: str, speed: str, text: str, path: pathlib.Path, tries: int) -> bool:
    if engine == "pocket":
        import local_voice

        return local_voice.save(name, TEMPO[speed], text, path)
    if engine == "google":
        return await google_save(text, name, speed, path)
    if speed == "pieces":
        return await pieces_save(text, name, path, tries) or await stretched(text, name, speed, path)
    ok = await edge_save(text, name, speed, path, tries)
    return ok or await stretched(text, name, speed, path)


async def render(engine, name, fx, speed, text, path, tries) -> bool:
    """Файл уже є або озвучено (з ефектом, якщо треба)."""
    if ready(path):
        return True  # ефект накладено, коли файл створювали
    if path.stem.endswith(MIX):
        ok = await mixed_save(engine, name, speed, text, path, tries)
    else:
        ok = await synth(engine, name, speed, text, path, tries)
    ok = ok and (not fx or apply_fx(path, fx, text))
    if not ok:
        path.unlink(missing_ok=True)
    return ok


async def calm(engine, name, speed, text, path, now: float) -> pathlib.Path | None:
    """Перечитує надто швидкий «повільний» запис. Файл має інше ім'я, бо телефон кешує аудіо за адресою."""
    import subprocess

    out = path.with_name(f"{path.stem}-calm.mp3")
    if ready(out):
        return out
    factor = max(CALM / now, 0.6)
    if engine == "edge":
        rate = f"{round((TEMPO_EDGE[speed] * factor - 1) * 100):+d}%"
        save = pieces_save(text, name, out, 2, rate) if speed == "pieces" else edge_save(text, name, speed, out, 2, rate)
        if await save:
            return out
    out.unlink(missing_ok=True)
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(path), "-af", f"atempo={factor:.3f}", "-ac", "1", "-b:a", "48k", str(out)]
    if subprocess.run(cmd).returncode == 0:
        return out
    out.unlink(missing_ok=True)
    return None


async def primary(key: str, speed: str, text: str, tries: int) -> dict | None:
    voice, fx = split_voice(key)
    mix = is_mixed(key, text)
    path = CARDS / f"{card_id(key, speed, text)}{MIX if mix else ''}.mp3"
    full = VOICES[voice]
    engine, name = full.split(":") if ":" in full else ("edge", full)
    if not await render(engine, name, fx, speed, text, path, tries):
        return None
    entry = {"file": path.name, "voice": full, "rate": RATES[speed], "fallback": False} | ({"mixed": True} if mix else {})
    if needs_calm(key, speed, text):
        entry["pace"] = pace(path, text)
        if entry["pace"] > CALM_MAX and (slower := await calm(engine, name, speed, text, path, entry["pace"])):
            entry |= {"file": slower.name, "pace": pace(slower, text)}
    return entry | ({"fx": fx} if fx else {})


async def backup(engine: str, name: str, key: str, speed: str, text: str) -> dict | None:
    fx, mix = split_voice(key)[1], is_mixed(key, text)
    path = CARDS / f"{file_id(engine, f'{name}+{fx}' if fx else name, speed, text)}{MIX if mix else ''}.mp3"
    if not await render(engine, name, fx, speed, text, path, tries=3):
        return None
    rate = speed if engine == "google" else RATES[speed]
    entry = {"file": path.name, "voice": f"{engine}:{name}", "rate": rate, "fallback": True} | ({"mixed": True} if mix else {})
    return entry | ({"fx": fx} if fx else {})


def scenes(data: dict, desk: bool = False):
    """Діалоги уроку: {голос без ефекту: {card id його реплік}} для кожного."""
    out = []
    for part in [data] if desk else data.get("parts", []):
        if desk:
            talks, speeds = [d.get("lines", []) for d in part.get("dialogues", [])], [part.get("speed", "normal")]
        elif part["type"] == "dialogue":
            talks, speeds = [part["lines"]], part.get("speeds", ["normal"])
        elif part["type"] == "exam" and part.get("plays", 2):
            talks, speeds = [part["recording"]], [part.get("speed", "normal")]
        else:
            continue
        for lines in talks:
            who = {}
            for line in lines:
                voice = line.get("voice", "f")
                dialogue = not desk and part["type"] == "dialogue"
                key = voice if dialogue else fx_voice(voice, line.get("fx", part.get("fx")))
                who.setdefault(voice, set()).update(
                    card_id(key, tempo(sp, line["el"]) if dialogue else sp, line["el"]) for sp in speeds)
            out.append(who)
    return out


def groups(dialogues: list, ids) -> list:
    """Фрази, які має читати один голос: [(card id…, {card id інших персонажів тих самих діалогів})].

    Репліки персонажа в діалозі йдуть разом. Якщо та сама репліка звучить у двох діалогах, файл у неї один,
    тож обидва діалоги теж ідуть разом. Решта фраз (слова, пояснення) поодинці.
    """
    parent = {c: c for c in ids}

    def root(c):
        while parent[c] != c:
            parent[c] = parent[parent[c]]
            c = parent[c]
        return c

    for who in dialogues:
        for cards in who.values():
            first, *rest = sorted(cards)
            for c in rest:
                parent[root(c)] = root(first)
    together, others = {}, {}
    for c in ids:
        together.setdefault(root(c), []).append(c)
    for who in dialogues:
        for voice, cards in who.items():
            r = root(next(iter(cards)))
            others.setdefault(r, set()).update(c for v, cs in who.items() if v != voice for c in cs)
    return [(cards, others.get(r, set()) - set(cards)) for r, cards in together.items()]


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
    """Фрази всіх уроків, діалоги (scenes) і список зламаних файлів (їх пропускаємо, решта озвучується)."""
    seen, dialogues, broken = {}, [], []
    for lesson_path in sorted((ROOT / "lessons").rglob("*.json")):
        if lesson_path.stem not in ("am", "pm", "desk"):  # talk.json — бриф розмови, озвучувати нічого
            continue
        try:
            data = json.loads(lesson_path.read_text("utf-8"))
            desk = lesson_path.stem == "desk"
            jobs = desk_jobs(data) if desk else jobs_for_lesson(data)
            talks = scenes(data, desk)
        except Exception as exc:  # зламаний JSON чи немає поля: не зупиняти озвучку решти
            rel = lesson_path.relative_to(ROOT)
            print(f"ПОМИЛКА {rel}: {type(exc).__name__}: {exc} — урок пропущено")
            broken.append(str(rel))
            continue
        for job in jobs:
            seen[card_id(*job)] = job
        dialogues += talks
    return seen, dialogues, broken


async def build_lessons() -> list:
    CARDS.mkdir(parents=True, exist_ok=True)
    index = load_index()
    jobs, dialogues, broken = all_jobs()
    stats = {"ready": 0, "new": 0, "upgraded": 0, "fallback": 0}

    # 1. Основний голос: нові фрази й ті, що досі на запасному.
    got = {}
    for cid, (voice, speed, text) in jobs.items():
        entry = index.get(cid)
        if entry and not entry["fallback"] and ("pace" in entry or not needs_calm(voice, speed, text)) \
                and ("mixed" in entry or not is_mixed(voice, text)):
            stats["ready"] += 1
            got[cid] = entry
            continue
        tries = 1 if entry else 3  # запасний файл уже є: лише одна спроба оновити
        got[cid] = await primary(voice, speed, text, tries)

    # 2. Ще одне коло: збої edge-tts часто короткочасні.
    pending = [cid for cid in jobs if not got[cid] and cid not in index]
    if pending:
        print(f"друге коло для {len(pending)} фраз")
        await asyncio.sleep(20)
        for cid in pending:
            got[cid] = await primary(*jobs[cid], 3)

    # Голос вирішуємо для всіх реплік персонажа разом: або основний усюди, або один запасний усюди.
    failed, later = [], []

    def put(cards, entries, kind):
        for cid in cards:
            if index.get(cid) != entries[cid]:
                stats["upgraded" if kind == "new" and cid in index else kind] += 1
            index[cid] = entries[cid]

    for cards, others in groups(dialogues, jobs):
        if all(got[c] for c in cards):
            put(cards, got, "new")
        else:
            later.append((cards, others))
    for cards, others in later:
        now = {index[c]["voice"] if c in index else None for c in cards}
        if len(now) == 1 and None not in now and index[cards[0]]["fallback"]:
            continue  # усе вже на одному запасному голосі
        key = jobs[cards[0]][0]
        taken = {index[c]["voice"] for c in others if c in index} | {VOICES[split_voice(jobs[c][0])[0]] for c in others if c in jobs}
        options = backups(key)
        for engine, name in [b for b in options if ":".join(b) not in taken] or options:
            entries = {}
            for c in cards:
                entries[c] = await backup(engine, name, *jobs[c])
                if not entries[c]:
                    break
            if len(entries) == len(cards) and all(entries.values()):
                put(cards, entries, "fallback")
                print(f"  запасний голос {engine}:{name} для {len(cards)} фраз: {jobs[cards[0]][2]}")
                break
        else:  # не вийшло ніким: лишаємо те, що вже було, а нове показуємо як не озвучене
            failed += [jobs[c] for c in cards if c not in index]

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
