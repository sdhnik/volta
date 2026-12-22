"""Треки з walk: false (потрібен екран або не перевірено на слух) у прогулянку не проходять.
Запуск: python -m unittest discover tests"""
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
TRACKS = json.loads((ROOT / "sources" / "media-youtube-a2.json").read_text("utf-8"))["tracks"]


def check(track):
    part = {"id": "p1", "type": "media", "title": "т", "intro": "т", "subtitle": "т",
            "media": {"source": "youtube-a2", **{k: track[k] for k in ("n", "title", "src", "duration")}}}
    with tempfile.TemporaryDirectory() as d:
        f = pathlib.Path(d) / "am.json"
        f.write_text(json.dumps({"date": "2027-01-11", "slot": "am", "title": "т", "hint": "т", "parts": [part]}, ensure_ascii=False), "utf-8")
        r = subprocess.run([sys.executable, str(ROOT / "tools" / "check_lesson.py"), str(f)], capture_output=True, text=True)
        return r.stdout + r.stderr


class WalkFlag(unittest.TestCase):
    def test_blocked_and_allowed(self):
        self.assertIn("не для прогулянки", check(next(t for t in TRACKS if t.get("walk") is False)))
        out = check(next(t for t in TRACKS if "walk" not in t))
        self.assertNotIn("не для прогулянки", out)
        self.assertNotIn("немає в sources", out)


if __name__ == "__main__":
    unittest.main()
