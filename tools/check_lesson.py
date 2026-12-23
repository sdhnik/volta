"""Volta: перевірка уроку перед комітом.

Перевіряє lessons/<дата>/<am|pm>.json: поля, типи частин, що медіатреки є в списках
sources/media-*.json, що нові слова справді нові, і оцінює тривалість як плеєр
(site/src/timeline.js). Тривалість фрази береться з audio/index.json, а якщо фразу ще
не озвучено — оцінюється за довжиною тексту.

Запуск:
  python tools/check_lesson.py lessons/2026-12-28            обидва слоти дня
  python tools/check_lesson.py lessons/2026-12-28/am.json …   окремі файли
  python tools/check_lesson.py lessons/2026-12-28 --audio    ще й чи всі фрази вже озвучені
                                                              (після пушу, коли Action «Озвучка уроків» пройшов)
Код виходу 1, якщо є помилки (попередження не зупиняють).
"""
import hashlib
import math
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from tts import DESK_DLG, card_id, desk_jobs, jobs_for_lesson  # noqa: E402
AUDIO = json.loads((ROOT / "audio" / "index.json").read_text("utf-8"))
WORD_VOICE = "m"
TYPES = {"explain", "words", "review", "dialogue", "questions", "exam", "media", "podcast", "lt", "story"}
EXAM_TASKS = {"tf", "choice", "fill", "match"}
CORE_MIN, CORE_MAX = 30 * 60, 37 * 60  # ядро прогулянки: ціль 32–35 хв
TOTAL_MIN, TOTAL_MAX = 40 * 60, 48 * 60  # з бонусом: ціль 40–45 хв (прогулянка 35–45 хв, тиші в кінці не має бути)
PAUSE = dict(answer=5, slowToNormal=1, afterWord=2, afterIntro=1, dialogueLine=1, betweenSpeeds=2, question=8, afterAnswer=2,
             examRead=5, examAnswer=4, examPlays=2, open=15)
TICK, CHIME = 0.24, 1.51
# Джерела, від яких користувач відмовився: тека у volta-media → останній день, коли вони ще могли звучати
RETIRED = {"learn-greek-with-katerina-dialogues/": "2026-12-22"}


def media_tracks():
    out = {}
    for f in (ROOT / "sources").glob("media-*.json"):
        for t in json.loads(f.read_text("utf-8"))["tracks"]:
            out[t["src"]] = t
    return out


def podcasts():
    out = {}
    for f in (ROOT / "sources").glob("*.json"):
        data = json.loads(f.read_text("utf-8"))
        for e in data.get("episodes", []):
            if e.get("url"):
                out[e["url"]] = e
    return out


def clip(voice, speed, text):
    key = hashlib.sha1(f"{voice}|{speed}|{text}".encode()).hexdigest()[:16]
    if key in AUDIO:
        return AUDIO[key].get("duration") or 2
    per_char = 0.065 if voice == "uk" else 0.075
    return max(1.0, len(text) * per_char * (1.33 if speed == "slow" else 1))


def part_seconds(p, i):
    t = CHIME if i else 0
    if p.get("intro"):
        t += clip("uk", "normal", p["intro"]) + PAUSE["afterIntro"]
    kind = p["type"]
    if kind in ("words", "review"):
        v = p.get("voice", WORD_VOICE)
        for it in p.get("items", []):
            t += TICK + clip("uk", "normal", it["uk"]) + p.get("pause", PAUSE["answer"])
            t += clip(v, "slow", it["el"]) + 1 + clip(v, "normal", it["el"]) + PAUSE["afterWord"]
    elif kind == "dialogue":
        for si, speed in enumerate(p.get("speeds", ["normal"])):
            t += PAUSE["betweenSpeeds"] if si else 0
            for line in p.get("lines", []):
                c = clip(line.get("voice", "f"), speed, line["el"])
                t += TICK + c + ((int(c) + 2) if p.get("shadow") else PAUSE["dialogueLine"])
    elif kind == "questions":
        for it in p.get("items", []):
            t += TICK + clip("m", "slow", it["el"])
            if it.get("me"):  # як у timeline.js: пауза → зразок → повтор уголос → зразок
                d = it["me"].get("duration") or 5
                t += it.get("pause", p.get("pause", max(12, math.ceil(d) + 8))) + d + math.ceil(d) + 2 + d + PAUSE["afterAnswer"]
            elif it.get("open"):  # непідготовлене запитання: лише пауза, зразка немає
                t += it.get("pause", PAUSE["open"])
            else:
                t += p.get("pause", PAUSE["question"]) + clip("f", "normal", it["answer"]) + PAUSE["afterAnswer"]
    elif kind == "explain":
        for line in p.get("lines", []):
            if line.get("uk"):
                t += clip("uk", "normal", line["uk"])
            if line.get("el"):
                t += 0.5 + clip("m", "slow", line["el"]) + 1 + clip("m", "normal", line["el"])
            t += 1
    elif kind == "exam":
        if p.get("instruction"):
            t += clip("m", "normal", p["instruction"]) + 1
        for o in p.get("options", []):
            t += TICK + clip("m", "slow", o["el"]) + 0.5
        for it in p.get("items", []):
            t += TICK + clip("m", "slow", it["el"])
            t += sum(0.5 + clip("m", "slow", o) for o in it.get("options", []))
        t += p.get("read_pause", PAUSE["examRead"])
        speed = p.get("speed", "normal")
        for _ in range(p.get("plays", PAUSE["examPlays"])):
            t += PAUSE["betweenSpeeds"]
            for line in p.get("recording", []):
                fx = line.get("fx", p.get("fx"))
                v = f"{line.get('voice', 'f')}+{fx}" if fx else line.get("voice", "f")
                t += clip(v, speed, line["el"]) + PAUSE["dialogueLine"] + line.get("pause", 0)
        t += PAUSE["betweenSpeeds"]
        for it in p.get("items", []):
            t += TICK + clip("m", "normal", it["el"]) + p.get("answer_pause", PAUSE["examAnswer"])
            t += clip("f", "normal", it.get("say") or it["answer"]) + 1
            if it.get("why"):
                t += 0.5 + clip("uk", "normal", it["why"])
    elif kind == "media":
        m = p.get("media", {})
        t += sum(x.get("duration") or 300 for x in m.get("tracks", [m])) + TICK * (len(m.get("tracks", [m])) - 1)
    elif kind == "podcast":
        t += p.get("podcast", {}).get("duration") or 300
    elif kind == "story":
        t += p.get("story", {}).get("duration") or 300
    elif kind == "lt":
        t += 480
    return t


LECTURE_SOURCES = ("speakasap/",)  # лекції російською; Linguatree — повільна грецька, це слухання


def is_lecture(p):
    """Лекції SpeakASAP (не вправи)."""
    m = p.get("media", {})
    srcs = [t.get("src", "") for t in m.get("tracks", [m])]
    return any(s.startswith(LECTURE_SOURCES) and "_answer" not in s for s in srcs)


def known_before(date):
    words = set()
    for d in sorted((ROOT / "lessons").iterdir()):
        if d.name.startswith("_") or d.name >= date:
            continue
        for f in d.glob("*.json"):
            if f.stem not in ("am", "pm"):  # talk.json — бриф розмови, не плейлист
                continue
            for p in json.loads(f.read_text("utf-8")).get("parts", []):
                if p["type"] == "words":
                    words.update(i["el"] for i in p.get("items", []))
    return words


def check(path: pathlib.Path, tracks, pods):
    errors, warns = [], []
    try:
        L = json.loads(path.read_text("utf-8"))
    except Exception as e:  # noqa: BLE001
        return [f"не JSON: {e}"], [], 0, 0
    date, slot = path.parent.name, path.stem
    for k in ("date", "slot", "title", "hint", "week", "day", "theme", "parts"):
        if k not in L:
            errors.append(f"немає поля {k}")
    if L.get("date") != date or L.get("slot") != slot:
        errors.append(f"date/slot {L.get('date')}/{L.get('slot')} не збігаються з шляхом {date}/{slot}")
    ids = [p.get("id") for p in L.get("parts", [])] + [x.get("id") for p in L.get("parts", []) for x in p.get("instead", [])]
    if len(ids) != len(set(ids)):
        errors.append("повторюються id частин")
    core = bonus = 0
    known = known_before(date)
    top = L.get("parts", [])
    # частини instead (грають, якщо сцени серіалу немає) перевіряємо так само, але тривалість рахуємо зі сценою
    rows = [(i, p, True) for i, p in enumerate(top)] + [(1, x, False) for p in top for x in p.get("instead", [])]
    for i, p, counts in rows:
        tag = f"{p.get('id')} ({p.get('type')})"
        if p.get("type") not in TYPES:
            errors.append(f"{tag}: невідомий тип")
            continue
        if not p.get("title"):
            errors.append(f"{tag}: немає title")
        kind = p["type"]
        if kind in ("words", "review"):
            for it in p.get("items", []):
                if not it.get("el") or not it.get("uk"):
                    errors.append(f"{tag}: слово без el/uk: {it}")
                if kind == "words" and it.get("el") in known:
                    warns.append(f"{tag}: «{it['el']}» уже було в нових словах раніше")
        if kind == "words":
            for it in p.get("items", []):
                if not it.get("translit"):
                    warns.append(f"{tag}: «{it.get('el')}» без translit")
        if kind == "dialogue":
            for line in p.get("lines", []):
                if not line.get("el") or line.get("voice") not in ("m", "f"):
                    errors.append(f"{tag}: репліка без el або voice m/f: {line}")
                elif not line.get("uk"):
                    warns.append(f"{tag}: репліка без перекладу uk: «{line['el']}»")
        if kind == "questions":
            for it in p.get("items", []):
                if it.get("me"):
                    me = it["me"]
                    if not all(me.get(k) for k in ("id", "file", "duration")):
                        errors.append(f"{tag}: me потребує id, file, duration з volta-media about-me/index.json: {it}")
                    if me.get("level") not in (None, "short", "full"):
                        errors.append(f"{tag}: me.level лише short або full")
                    if it.get("answer"):
                        errors.append(f"{tag}: при me не пиши answer — текст про користувача лише в приватному volta-media")
                elif it.get("open"):
                    if not it.get("el") or not it.get("uk"):
                        errors.append(f"{tag}: непідготовлене запитання без el/uk: {it}")
                    if it.get("answer"):
                        errors.append(f"{tag}: у непідготовленого запитання (open) немає зразка: прибери answer")
                elif not all(it.get(k) for k in ("el", "uk", "answer")):
                    errors.append(f"{tag}: запитання без el/uk/answer (або open: true для непідготовленого): {it}")
        if kind == "exam":
            task = p.get("task")
            if task not in EXAM_TASKS:
                errors.append(f"{tag}: task має бути одним з {sorted(EXAM_TASKS)}")
            if not p.get("recording") or not p.get("items"):
                errors.append(f"{tag}: потрібні recording і items")
            for line in p.get("recording", []):
                if not line.get("el") or line.get("voice") not in ("m", "f"):
                    errors.append(f"{tag}: репліка запису без el або voice m/f: {line}")
                if line.get("fx", p.get("fx")) not in (None, "room", "phone"):
                    errors.append(f"{tag}: fx лише room або phone")
            for it in p.get("items", []):
                if not it.get("el") or not it.get("answer"):
                    errors.append(f"{tag}: пункт без el/answer: {it}")
                if task == "tf" and it.get("answer") not in ("Σωστό", "Λάθος"):
                    errors.append(f"{tag}: відповідь Σωστό/Λάθος має бути «Σωστό» або «Λάθος»: {it.get('el')}")
                if task == "choice" and len(it.get("options", [])) < 3:
                    errors.append(f"{tag}: у виборі потрібно 3–4 варіанти: {it.get('el')}")
                if task == "fill" and "…" not in it.get("el", ""):
                    errors.append(f"{tag}: у реченні для вписування потрібен пропуск «…»: {it.get('el')}")
            if task == "match" and len(p.get("options", [])) <= len(p.get("items", [])):
                warns.append(f"{tag}: у підбиранні місць має бути більше, ніж висловлювань (частина зайва)")
            if task == "tf" and p.get("items"):
                share = sum(it.get("answer") == "Σωστό" for it in p["items"]) / len(p["items"])
                if share in (0, 1):
                    warns.append(f"{tag}: усі відповіді однакові")
        if kind == "explain":
            for line in p.get("lines", []):
                if not line.get("uk") and not line.get("el"):
                    errors.append(f"{tag}: порожній рядок пояснення")
        if kind == "media":
            m = p.get("media", {})
            for t in m.get("tracks", [m]):
                src = t.get("src")
                retired = next((r for r in RETIRED if (src or "").startswith(r)), None)
                if retired:
                    if str(L.get("date", "")) > RETIRED[retired]:
                        errors.append(f"{tag}: джерело {retired} прибрано з уроків, постав інше аудіо")
                elif src not in tracks:
                    errors.append(f"{tag}: трека {src!r} немає в sources/media-*.json")
                elif tracks[src].get("walk") is False:
                    errors.append(f"{tag}: {src} не для прогулянки (walk: false у списку), постав інше аудіо")
                elif abs((t.get("duration") or 0) - (tracks[src].get("duration") or 0)) > 1:
                    warns.append(f"{tag}: тривалість {src} не збігається зі списком")
        if kind == "story":
            errors += [f"{tag}: {e}" for e in check_story(p)]
        if kind == "podcast":
            url = p.get("podcast", {}).get("url")
            if url not in pods:
                errors.append(f"{tag}: епізоду {url!r} немає в списках подкастів")
        sec = part_seconds(p, i) if counts else 0
        if p.get("bonus"):
            bonus += sec
        else:
            core += sec
    if not L.get("parts"):
        errors.append("немає частин")
    lectures = sum(part_seconds(p, i) for i, p in enumerate(L.get("parts", []))
                   if p.get("type") == "media" and not p.get("bonus") and is_lecture(p))
    if core and lectures > core / 3 + 120:  # половина уроку SpeakASAP (9–11 хв) — норма
        warns.append(f"лекції в ядрі {lectures / 60:.0f} хв з {core / 60:.0f}: більше третини (SpeakASAP бери половинами _part1/_part2)")
    stories = [i for i, p in enumerate(top) if p.get("type") == "story"]
    if stories:
        swap = sum(part_seconds(x, 1) for p in top for x in p.get("instead", []))
        with_swap = core + bonus - sum(part_seconds(top[i], i) for i in stories) + swap
        if with_swap < TOTAL_MIN - 180:
            warns.append(f"без сцен серіалу лишиться {with_swap / 60:.0f} хв: додай частин в instead")
        diag = [i for i, p in enumerate(top) if p.get("diagnostic")]
        if diag and min(stories) < max(diag):
            errors.append("сцена серіалу стоїть до діагностики: діагностика йде першою, без сюжету")
    # сцени замінюють і бонус, тож з ними ядро довше, а межа одна: 40–45 хв разом
    if not (CORE_MIN <= core <= (TOTAL_MAX if stories else CORE_MAX)):
        warns.append(f"ядро {core / 60:.0f} хв, ціль 32–35")
    if core and not (TOTAL_MIN <= core + bonus <= TOTAL_MAX):
        warns.append(f"разом з бонусом {(core + bonus) / 60:.0f} хв, ціль 40–45")
    parts = L.get("parts", [])
    first_bonus = next((i for i, p in enumerate(parts) if p.get("bonus")), len(parts))
    if any(not p.get("bonus") for p in parts[first_bonus:]):
        errors.append("бонусні частини мають іти в кінці, після всього ядра")
    return errors, warns, core, bonus


STORY_ID = re.compile(r"^[a-z]+\d+-(am|pm)-\d+$")


def check_story(p):
    """Сцена серіалу. Репо публічне: в уроці лише id і тривалість, жодного тексту чи назви зі сюжету."""
    out = []
    s = p.get("story") or {}
    if not STORY_ID.match(str(s.get("id", ""))):
        out.append(f"story.id має бути як p1-am-1 чи e01-pm-2: {s.get('id')!r}")
    if not s.get("duration"):
        out.append("немає story.duration")
    extra = (set(p) - {"id", "type", "title", "story", "instead", "bonus", "quiet_next"}) | (set(s) - {"id", "duration"})
    if extra:
        out.append(f"зайві поля {sorted(extra)}: подробиці сцени лише у приватному volta-media")
    if not re.fullmatch(r"Η Σκιά( · сцена \d+)?", p.get("title", "")):
        out.append("title лише «Η Σκιά» або «Η Σκιά · сцена N»: назви сцен можуть бути спойлером")
    if not p.get("instead") and s.get("duration", 0) > 90:
        out.append("немає instead: без нього прогулянка лишиться з діркою, якщо сцена не озвучиться")
    if any(x.get("type") == "story" for x in p.get("instead", [])):
        out.append("в instead лише звичайні частини")
    return out


def missing_audio(path: pathlib.Path):
    """Фрази уроку, яких ще немає в audio/index.json."""
    try:
        data = json.loads(path.read_text("utf-8"))
        jobs = desk_jobs(data) if path.stem == "desk" else jobs_for_lesson(data)
    except Exception as e:  # noqa: BLE001 — зламаний урок уже показує check()
        return []
    return [f"{v} {sp}: {t}" for v, sp, t in dict.fromkeys(jobs) if card_id(v, sp, t) not in AUDIO]


TALK_KINDS = ("about", "picture", "choice", "story", "scene", "repeat")


def check_talk(path: pathlib.Path):
    """Бриф розмови lessons/<дата>/talk.json (формат у docs/daily-run.md)."""
    errors = []
    try:
        T = json.loads(path.read_text("utf-8"))
    except Exception as e:  # noqa: BLE001
        return [f"не JSON: {e}"]
    if T.get("mode") == "page":  # розмова на сторінці «Volta: розмова»: запитання й картинка лежать там
        import talk
        if set(T) != {"date", "mode", "kind", "title", "minutes", "parts"}:
            errors.append(f"розмова на сторінці: лише date, mode, kind, title, minutes, parts, а є {sorted(T)}")
        if T.get("kind") != "exam" or not T.get("title") or not set(T.get("parts") or ["?"]) <= set(talk.PARTS):
            errors.append("kind, title і parts пише tools/talk.py build")
        if T.get("date") != path.parent.name:
            errors.append(f"date {T.get('date')} не збігається з текою {path.parent.name}")
        return errors
    for k in ("date", "title_el", "title_uk", "parts", "brief"):
        if not T.get(k):
            errors.append(f"немає поля {k}")
    if T.get("date") and T["date"] != path.parent.name:
        errors.append(f"date {T['date']} не збігається з текою {path.parent.name}")
    brief = T.get("brief") or ""
    if brief and not brief.startswith("ΒΡΙΦ VOLTA"):
        errors.append("brief має починатися з «ΒΡΙΦ VOLTA»")
    if brief and "ПОЧАТОК:" not in brief:
        errors.append("у brief немає рядка «ПОЧАТОК: …»")
    for i, part in enumerate(T.get("parts") or []):
        if part.get("kind") not in TALK_KINDS or not part.get("title"):
            errors.append(f"частина {i + 1}: kind {'/'.join(TALK_KINDS)} і title обовʼязкові")
        if part.get("kind") == "picture":
            img = part.get("image") or {}
            if not str(img.get("url", "")).startswith(("https://upload.wikimedia.org/", "https://thumb.wikimedia.org/")):
                errors.append(f"частина {i + 1}: picture потребує image.url з upload/thumb.wikimedia.org (лише посилання)")
            if not img.get("page"):
                errors.append(f"частина {i + 1}: picture потребує image.page (сторінка файлу на Commons, ліцензія)")
            if "картинка" not in brief.lower() and "εικόνα" not in brief:
                errors.append(f"частина {i + 1}: у brief немає опису картинки для Claude")
        if part.get("card") is not None:
            card = part["card"]
            if part.get("kind") != "scene" or not isinstance(card, dict) or not card.get("goal"):
                errors.append(f"частина {i + 1}: card лише в scene і з goal (картка користувача)")
            if "картка Claude:" not in brief:
                errors.append(f"частина {i + 1}: рольова гра з двома картками — у brief потрібен рядок «картка Claude: …»")
    return errors


DESK_LETTERS = ["Α", "Β", "Γ", "Δ", "Ε", "ΣΤ", "Ζ", "Η"]


def check_desk(path: pathlib.Path):
    """Вправа за столом lessons/<дата>/desk.json (формат у docs/daily-run.md, розділ «За столом»)."""
    try:
        D = json.loads(path.read_text("utf-8"))
    except Exception as e:  # noqa: BLE001
        return [f"не JSON: {e}"]
    errors = []
    if D.get("kind", "pictures") != "pictures":
        errors.append("kind: поки є лише pictures (повне аудіювання за столом ще не зроблено)")
    if not D.get("title"):
        errors.append("немає title")
    pics, dlgs = D.get("pictures") or [], D.get("dialogues") or []
    ids = [p.get("id") for p in pics]
    if ids != DESK_LETTERS[: len(pics)]:
        errors.append(f"pictures[].id мають іти по черзі {' '.join(DESK_LETTERS[:len(pics)])}, а є {ids}")
    if not 3 <= len(dlgs) <= len(DESK_DLG):
        errors.append(f"dialogues: від 3 до {len(DESK_DLG)}")
    if len(pics) <= len(dlgs):
        errors.append("фото має бути більше, ніж діалогів (хоча б одне зайве)")
    for i, p in enumerate(pics):
        if not str(p.get("url", "")).startswith(("https://upload.wikimedia.org/", "https://thumb.wikimedia.org/")):
            errors.append(f"фото {i + 1}: url лише з upload/thumb.wikimedia.org (посилання, не копія)")
        if not p.get("page") or not p.get("credit"):
            errors.append(f"фото {i + 1}: потрібні page (сторінка файлу на Commons) і credit (автор · ліцензія)")
    keys = [d.get("key") for d in dlgs]
    for i, d in enumerate(dlgs):
        if d.get("key") not in ids:
            errors.append(f"діалог {i + 1}: key {d.get('key')!r} не з pictures")
        if not d.get("lines") or any(not ln.get("el") for ln in d["lines"]):
            errors.append(f"діалог {i + 1}: lines з el обовʼязкові")
    if len(set(keys)) != len(keys):
        errors.append("ключі діалогів повторюються: кожне фото — щонайбільше один діалог")
    if keys and keys == ids[: len(keys)]:
        errors.append("ключі йдуть по черзі Α, Β, Γ…: перемішай фото")
    return errors


def main():
    audio = "--audio" in sys.argv
    files = []
    for a in [x for x in sys.argv[1:] if not x.startswith("--")]:
        p = pathlib.Path(a)
        files += sorted(x for x in p.glob("*.json") if x.stem in ("am", "pm", "talk", "desk")) if p.is_dir() else [p]
    tracks, pods = media_tracks(), podcasts()
    bad = False
    for f in files:
        if f.stem == "talk":
            errors = check_talk(f)
            print(f"{f}: бриф розмови")
            for e in errors:
                print("  ПОМИЛКА", e)
            bad |= bool(errors)
            continue
        if f.stem == "desk":
            errors = check_desk(f)
            if audio and not errors:
                miss = missing_audio(f)
                if miss:
                    errors.append(f"без озвучки {len(miss)} фраз: " + "; ".join(miss[:5]) + (" …" if len(miss) > 5 else ""))
            print(f"{f}: за столом")
            for e in errors:
                print("  ПОМИЛКА", e)
            bad |= bool(errors)
            continue
        errors, warns, core, bonus = check(f, tracks, pods)
        if audio:
            miss = missing_audio(f)
            if miss:
                errors.append(f"без озвучки {len(miss)} фраз: " + "; ".join(miss[:5]) + (" …" if len(miss) > 5 else ""))
        print(f"{f}: ядро {core / 60:.1f} хв, бонус {bonus / 60:.1f} хв")
        for e in errors:
            print("  ПОМИЛКА", e)
        for w in warns:
            print("  увага", w)
        bad |= bool(errors)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
