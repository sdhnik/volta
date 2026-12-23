"""«За столом»: формат desk.json, озвучка (tools/tts.py ↔ site/src/desk.js), результат і звіт.
Запуск: python -m unittest discover tests"""
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import check_lesson  # noqa: E402
import report  # noqa: E402
import tts  # noqa: E402

SAMPLE = ROOT / "lessons" / "_sample" / "desk.json"
JS = json.loads(subprocess.run(["node", str(ROOT / "tests" / "desk.mjs")], capture_output=True, text=True, check=True).stdout)


class DeskFormat(unittest.TestCase):
    def test_sample_is_valid(self):
        self.assertEqual(check_lesson.check_desk(SAMPLE), [])

    def check(self, change):
        d = json.loads(SAMPLE.read_text("utf-8"))
        change(d)
        with tempfile.TemporaryDirectory() as t:
            p = pathlib.Path(t) / "desk.json"
            p.write_text(json.dumps(d, ensure_ascii=False), "utf-8")
            return " | ".join(check_lesson.check_desk(p))

    def test_errors(self):
        self.assertIn("зайве", self.check(lambda d: d["pictures"].pop()))
        self.assertIn("wikimedia", self.check(lambda d: d["pictures"][0].update(url="https://example.com/a.jpg")))
        self.assertIn("не з pictures", self.check(lambda d: d["dialogues"][0].update(key="Ω")))
        self.assertIn("повторюються", self.check(lambda d: d["dialogues"][1].update(key=d["dialogues"][0]["key"])))
        self.assertIn("перемішай", self.check(lambda d: [x.update(key=k) for x, k in zip(d["dialogues"], "Α Β Γ Δ Ε".split())]))


class DeskAudio(unittest.TestCase):
    def test_tts_matches_player(self):
        desk = json.loads(SAMPLE.read_text("utf-8"))
        self.assertEqual([list(j) for j in tts.desk_jobs(desk)], JS["jobs"])

    def test_sample_voiced_by_action(self):
        jobs, *_ = tts.all_jobs()
        for job in tts.desk_jobs(json.loads(SAMPLE.read_text("utf-8"))):
            self.assertIn(tts.card_id(*job), jobs)

    def test_chain(self):
        self.assertEqual(JS["missing"], 0)
        self.assertGreater(JS["missingEmpty"], 0, "без озвучки екран має це бачити")
        self.assertEqual(JS["phases"], ["look", "pass1", "pause", "pass2", "end"])
        self.assertAlmostEqual(JS["lookDur"], 30, delta=1)
        self.assertAlmostEqual(JS["firstLeft"], JS["lookDur"], delta=0.01)
        self.assertEqual(JS["dlgs"], [0, 1, 2, 3, 4], "інструкція лише перед першим разом")


class DeskResult(unittest.TestCase):
    def test_result_and_progress(self):
        r = JS["result"]
        self.assertEqual((r["right"], r["total"]), (3, 5))
        self.assertEqual(r["wrong"], [2, 4], "неправильна й порожня відповідь — помилки")
        self.assertEqual(r["extra"], ["ΣΤ"])
        p = JS["progress"]
        self.assertEqual((p["slot"], p["items"], p["right"], p["wrong"]), ("desk", 5, 3, [2, 4]))
        self.assertNotIn("parts", p)

    def test_report_section(self):
        rows = [{"date": "2027-02-05", "slot": "desk", "title": "т", "checked": "x", "items": 5, "right": 4, "wrong": [2]}]
        text = "\n".join(report.desk_section(rows))
        self.assertIn("4 з 5", text)
        self.assertIn("80%", text)
        self.assertIn("ще не було", "\n".join(report.desk_section([])))


if __name__ == "__main__":
    unittest.main()
