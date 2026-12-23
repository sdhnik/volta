"""Volta: фразу з діалогу в картках і поясненнях читає голос її персонажа (рішення користувача 23 грудня 2026).

Шукає в уроках репліку з тим самим текстом (dialogue) або картку, якій голос уже вказано раніше,
і ставить те саме поле voice в items частин words/review і рядках explain. Уже вказаний голос не змінює.
Перефразовану репліку («Μένω στην Πλάκα.») тут не впізнати: voice для неї постав сам, далі вона теж знайдеться.

Запуск: python tools/phrase_voices.py lessons/2026-12-29
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def known_voices(root: pathlib.Path = ROOT / "lessons") -> dict:
    """{текст: голос}. Діалоги важливіші за картки; для однакових реплік береться найновіший діалог."""
    cards, lines = {}, {}
    for f in sorted(root.glob("20*/[ap]m.json")):
        try:
            parts = json.loads(f.read_text("utf-8")).get("parts", [])
        except ValueError:
            continue  # про зламаний урок скаже check_lesson
        for p in parts:
            if p.get("type") == "dialogue":
                lines |= {x["el"]: x["voice"] for x in p.get("lines", []) if x.get("el") and x.get("voice")}
            else:
                cards |= {x["el"]: x["voice"] for x in phrases(p) if x.get("voice")}
    return cards | lines


def phrases(part: dict) -> list:
    key = {"words": "items", "review": "items", "explain": "lines"}.get(part.get("type"))
    return [x for x in part.get(key, []) if x.get("el")] if key else []


def default_voice(part: dict) -> str:
    return part.get("voice", "m")


def main(args):
    voices = known_voices()
    for arg in args:
        path = pathlib.Path(arg)
        for f in sorted(path.glob("[ap]m.json")) if path.is_dir() else [path]:
            lesson, n = json.loads(f.read_text("utf-8")), 0
            for p in lesson.get("parts", []):
                for x in phrases(p):
                    voice = voices.get(x["el"])
                    if voice and not x.get("voice") and voice != default_voice(p):
                        x["voice"] = voice
                        n += 1
            if n:
                f.write_text(json.dumps(lesson, ensure_ascii=False, indent=1) + "\n", "utf-8")
            print(f"{f}: голос персонажа для {n} фраз")


if __name__ == "__main__":
    main(sys.argv[1:])
