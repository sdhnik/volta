"""Проставляє gain медіатрекам в уроках за списками sources/media-*.json.

gain вирівнює гучність чужих записів до наших фраз (див. tools/media_lists.py).
Запуск після media_lists.py або після генерації уроків:
    python tools/apply_gain.py [lessons/2026-12-21 ...]
"""
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def gains():
    out = {}
    for f in (ROOT / "sources").glob("media-*.json"):
        for t in json.loads(f.read_text())["tracks"]:
            out[t["src"]] = t.get("gain")
    return out

def main():
    g = gains()
    dirs = [Path(a) for a in sys.argv[1:]] or sorted(p for p in (ROOT / "lessons").iterdir() if p.is_dir() and not p.name.startswith("_"))
    changed = 0
    for d in dirs:
        for f in sorted(d.glob("*.json")):
            lesson = json.loads(f.read_text())
            before = json.dumps(lesson)
            for p in lesson.get("parts", []):
                m = p.get("media")
                if not m:
                    continue
                for t in m.get("tracks", [m]):
                    if t.get("src") in g:
                        if g[t["src"]]:
                            t["gain"] = g[t["src"]]
                        else:
                            t.pop("gain", None)
            if json.dumps(lesson) != before:
                f.write_text(json.dumps(lesson, ensure_ascii=False, indent=1) + "\n")
                changed += 1
    print("уроків змінено:", changed)

if __name__ == "__main__":
    main()
