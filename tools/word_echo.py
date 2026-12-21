"""Volta: чи звучать вивчені слова ще десь, крім карток (docs/daily-run.md, «Вивчені слова в інших аудіо»).

Картки (words, review) тут не рахуються: шукаємо слова в наших частинах (dialogue, questions, explain, exam)
і в чужих треках, що мають розшифровку (NeoHel, Super Easy Greek). Розшифровки приватні: читаються з
sdhnik/volta-media через gh у тимчасову теку поза репо і в уроки не копіюються.

Збіг наближений: порівнюються основи слів на слух, без наголосів, закінчень і різниці η/ι/υ, ο/ω (розпізнавання
пише «ανήπαντρος»). Інша основа (πάω / πήγα) не збігається, тож «не звучить» перевір очима.

Запуск:
  python tools/word_echo.py lessons/2026-12-29           де звучать нові слова дня (ранок + вечір) і недавні слова
  python tools/word_echo.py --rank 1 "η ηλικία; το όνομα"  треки NeoHel кроку 1, де цих слів найбільше
  python tools/word_echo.py --rank stories "ο φίλος"      те саме для ще не чутих епізодів Super Easy Greek
  --offline                                               без чужих треків (лише наші частини)
Лише довідка: код виходу завжди 0, правило не важливіше за програму.
"""
import json
import pathlib
import re
import subprocess
import sys
import tempfile
import unicodedata
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parent.parent
LESSONS = ROOT / "lessons"
CACHE = pathlib.Path(tempfile.gettempdir()) / "volta-transcripts"
MIN_PLACES = 2   # нове слово: стільки інших місць того ж дня
RECENT_DAYS = 4  # «недавні» слова: нові слова стількох попередніх уроків
ARTICLES = {"ο", "η", "το", "οι", "τα", "τον", "την", "τη", "του", "της", "των", "τουσ", "τισ", "στο", "στη", "στην",
            "στον", "στα", "ενα", "ενασ", "μια", "μου", "σου", "με", "να", "σε", "και"}
ENDINGS = sorted("""ομαστε ομαι ονται οντουσαν εσαι εσαστε εται εστε ειστε ουμαστε ουνται ουμε ουνε ουν ετε ειτε ειται ειμαι ουμαι αμαι ασαι αται
    αμε ατε ανε αω αει ας εις ει ω ος ου ον ο οι ους ων η ης ες α ας ια ιας ιες ιων ι ιο ιου ματα ματος ματων μα
    ε ο υς υ""".replace("ς", "σ").split(), key=len, reverse=True)


SAME_SOUND = [("ει", "ι"), ("οι", "ι"), ("αι", "ε"), ("η", "ι"), ("υ", "ι"), ("ω", "ο"), ("γγ", "γ"), ("νγ", "γ")]
ZO = {"ζω", "ζεισ", "ζει", "ζουμε", "ζειτε", "ζουν", "ζουνε"}  # основа з однієї літери


def tokens(text: str):
    flat = "".join(c for c in unicodedata.normalize("NFD", text.lower()) if unicodedata.category(c) != "Mn")
    return re.findall("[α-ω]+", flat.replace("ς", "σ"))


def stem(token: str) -> str:
    """Основа слова, як вона звучить: «ηλικίας» → «ιλικ», «οδό» → «οδ»."""
    if token in ZO:
        return "ζο"
    shortest = 2 if len(token) <= 4 else 3
    base = next((token[: -len(e)] for e in ENDINGS if token.endswith(e) and len(token) - len(e) >= shortest), token)
    for a, b in SAME_SOUND:
        base = base.replace(a, b)
    return re.sub(r"(.)\1", r"\1", base)


def word_stems(el: str):
    """Основи значущих слів картки: «ο τόπος γέννησης» → [τοπ, γενισ]."""
    toks = tokens(el)
    return [stem(t) for t in toks if t not in ARTICLES] or toks


def sounds_in(el: str, text: str) -> bool:
    """Усі слова картки звучать поруч (між ними щонайбільше 2 інші слова)."""
    need, have = word_stems(el), [stem(t) for t in tokens(text)]
    if not need:
        return False
    window = len(need) + 2 if len(need) > 1 else 1
    return any(set(need) <= set(have[i:i + window]) for i in range(len(have)))


def part_text(p: dict) -> str:
    """Грецькі тексти, які плеєр промовляє в нашій частині."""
    out = [p.get("instruction", "")]
    for it in p.get("lines", []) + p.get("recording", []) + p.get("items", []) + p.get("options", []):
        out += [it.get("el", ""), it.get("say") or it.get("answer") or "", *it.get("options", [])]
    return " . ".join(x for x in out if x)


def transcript(path: str):
    """Текст розшифровки з volta-media або None (немає доступу чи файлу)."""
    f = CACHE / path
    if not f.exists():
        r = subprocess.run(["gh", "api", f"repos/sdhnik/volta-media/contents/{path}", "-H",
                            "Accept: application/vnd.github.raw"], capture_output=True)
        if r.returncode:
            return None
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(r.stdout)
    return json.loads(f.read_text("utf-8")).get("text", "")


def prefetch(paths):
    """Завантажує розшифровки паралельно: по одній епізоди Super Easy Greek тягнуться пів хвилини."""
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(transcript, set(paths)))


def neohel_path(n):
    return f"neohel-a2/transcripts/{n}.json"


def story_path(n):
    return f"podcasts/super-easy-greek/transcripts/{n}.json"


def transcript_paths(p: dict):
    m, pod = p.get("media") or {}, p.get("podcast") or {}
    out = [neohel_path(pathlib.PurePath(t["src"]).stem) for t in m.get("tracks", [m])
           if t.get("src", "").startswith("neohel-a2/cd/")]
    if pod.get("source") == "super-easy-greek":
        out.append(story_path(pod["n"]))
    return out


def places(words, lessons, fetch=transcript):
    """{слово: [«am p4», …]} — частини, крім карток, де воно звучить. Друге значення — недоступні розшифровки."""
    found, missing = {w: [] for w in words}, []
    for lesson in lessons:
        for p in lesson.get("parts", []):
            if p["type"] in ("words", "review"):
                continue
            texts = [part_text(p)]
            for path in transcript_paths(p) if fetch else []:
                t = fetch(path)
                if t is None:
                    missing.append(path)
                else:
                    texts.append(t)
            for w in words:
                if any(sounds_in(w, t) for t in texts):
                    found[w].append(f"{lesson['slot']} {p['id']}")
    return found, missing


def load(date: str):
    return [json.loads(f.read_text("utf-8")) for f in (LESSONS / date / "am.json", LESSONS / date / "pm.json") if f.exists()]


def new_words(lessons):
    return list(dict.fromkeys(i["el"] for x in lessons for p in x.get("parts", []) if p["type"] == "words" for i in p["items"]))


def recent_words(date: str):
    days = sorted(d.name for d in LESSONS.iterdir() if (d / "am.json").exists() and not d.name.startswith(("_", ".")) and d.name < date)
    return list(dict.fromkeys(w for d in days[-RECENT_DAYS:] for w in new_words(load(d))))


def report(date: str, fetch):
    lessons = load(date)
    today = new_words(lessons)
    recent = [w for w in recent_words(date) if w not in today]
    found, missing = places(today + recent, lessons, fetch)
    print(f"{date}: нові слова (ціль — {MIN_PLACES} інші місця)")
    for w in today:
        print(f"  {'ок  ' if len(found[w]) >= MIN_PLACES else 'мало'} {w}: {', '.join(found[w]) or 'ніде, крім карток'}")
    back = [w for w in recent if found[w]]
    print(f"недавні слова: звучать {len(back)} з {len(recent)}")
    if len(back) < len(recent):
        print("  не звучать:", "; ".join(w for w in recent if not found[w]))
    if missing:
        print(f"увага: {len(set(missing))} розшифровок недоступні, ці треки не враховано")


def rank(what: str, words, fetch):
    import plan_day  # потрібен лише тут: що вже звучало
    used = plan_day.used_media("9999")
    if what == "stories":
        eps = json.loads((ROOT / "sources" / "super-easy-greek.json").read_text("utf-8"))["episodes"]
        pool = [(story_path(e["n"]), f"n={e['n']} {e['title']}", used.get(f"super-easy-greek#{e['n']}")) for e in eps]
        pool = [x for x in pool if not x[2]]
    else:
        tracks = json.loads((ROOT / "sources" / "media-neohel-a2.json").read_text("utf-8"))["tracks"]
        pool = [(neohel_path(t["n"]), f"n={t['n']}", used.get(t["src"])) for t in tracks if t.get("step") == int(what)]
    if fetch is transcript:
        prefetch(x[0] for x in pool)
    rows, missing = [], 0
    for path, name, heard in pool:
        text = fetch(path)
        if text is None:
            missing += 1
            continue
        hits = [w for w in words if sounds_in(w, text)]
        if hits:
            rows.append((len(hits), name, heard, hits))
    for n, name, heard, hits in sorted(rows, key=lambda r: -r[0])[:12]:
        print(f"{n}  {name}{' (звучав ' + heard[-1] + ')' if heard else ''}: {'; '.join(hits)}")
    if not rows:
        print("жодного збігу: обирай за темою")
    if missing:
        print(f"увага: {missing} розшифровок недоступні")


def main():
    args = [a for a in sys.argv[1:] if a != "--offline"]
    fetch = None if "--offline" in sys.argv else transcript
    if len(args) == 3 and args[0] == "--rank" and fetch:
        rank(args[1], [w.strip() for w in args[2].split(";") if w.strip()], fetch)
    elif len(args) == 1 and not args[0].startswith("--"):
        report(pathlib.Path(args[0]).name, fetch)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
