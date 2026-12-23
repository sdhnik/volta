"""Розмови з Claude на сторінці: картка, підсумок, картки повторення, календар."""
import copy
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import cards  # noqa: E402
import check_lesson  # noqa: E402
import plan_day  # noqa: E402
import talk  # noqa: E402

CARD = {"date": "2027-01-05", "title": "Знайомство", "minutes": "5–7", "level": 1,
        "user": {"parts": [{"kind": "about", "title": "Про тебе"}, {"kind": "scene", "title": "Відпустка", "card": {"role": "ти", "goal": "гори", "limits": ["300 €"]}}]},
        "card": {"names": [], "parts": [{"kind": "about", "questions": ["Σε ποια πόλη ζείτε;"]}, {"kind": "scene", "role": "друг", "goal": "ТАЄМНА МЕТА", "limits": ["недалеко"]}]}}
V = {"date": "2027-01-05", "kind": "exam", "topic": "Знайомство", "score": 3, "parts": [2, 2], "help": {"hint": 1}, "seconds": 320, "turns": 9,
     "errors": [{"was": "στο Πάφος", "right": "Μένω στην Πάφο.", "uk": "Я живу в Пафосі.", "why": "рід"}], "hard_words": [{"el": "το επώνυμο", "uk": "прізвище"}, {"el": "ο γείτονας", "uk": "сусід"}]}


class Talk(unittest.TestCase):
    def test_card(self):
        self.assertEqual(talk.check(CARD), [])
        for change, word in ((lambda c: c["user"].update(hidden="x"), "зайві поля"), (lambda c: c["card"]["parts"].pop(), "ті самі kind"),
                             (lambda c: c["card"]["parts"][0].pop("questions"), "questions"), (lambda c: c["user"]["parts"][1].pop("card"), "scene"),
                             (lambda c: [c[x]["parts"][0].update(kind="picture") for x in ("user", "card")], "user.credit")):
            c = copy.deepcopy(CARD)
            change(c)
            self.assertTrue(any(word in e for e in talk.check(c)), word)
        self.assertEqual(talk.check(talk.read(ROOT / "talk-page" / "sample-card.json")), [])

    def test_page_and_public(self):
        self.assertNotIn("ТАЄМНА", json.dumps(talk.page(CARD), ensure_ascii=False))
        with tempfile.TemporaryDirectory() as d:
            f = pathlib.Path(d) / "2027-01-05" / "talk.json"
            talk.write(f, talk.public(CARD))
            self.assertEqual(check_lesson.check_talk(f), [])
            talk.write(f, dict(talk.public(CARD), brief="x"))
            self.assertTrue(check_lesson.check_talk(f))

    def test_cards(self):
        old = {"το επώνυμο": {"uk": "прізвище", "kind": "word", "added": "2026-12-21", "level": 3, "due": "2027-01-20", "seen": 5, "hard": 1}}
        cards.talk_cards(old, talk.progress(V))
        self.assertEqual((old["το επώνυμο"]["level"], old["το επώνυμο"]["due"], old["το επώνυμο"]["hard"]), (0, "2027-01-06", 2))
        self.assertEqual(old["ο γείτονας"]["due"], "2027-01-06")
        self.assertEqual(old["Μένω στην Πάφο."]["uk"], "Я живу в Пафосі.")

    def test_level(self):
        def lv(rows):
            data = {f"2027-01-{i + 5:02}": {"score": [s, 5], "help": {"hint": h}} for i, (s, h) in enumerate(rows)}
            with mock.patch.object(talk, "results", return_value=data):
                return talk.level()
        self.assertEqual([lv([]), lv([(4, 0)]), lv([(4, 0), (5, 1)]), lv([(4, 0), (4, 0), (2, 0)]), lv([(4, 0), (3, 0), (4, 0)])], [1, 1, 2, 1, 1])

    def test_calendar(self):
        days = [d for d in ("2027-01-05", "2027-01-07", "2027-01-12", "2027-02-02", "2027-02-04", "2027-02-11") if plan_day.duties(d, True)["talk"]]
        self.assertEqual(days, ["2027-01-05", "2027-01-12", "2027-02-02", "2027-02-04", "2027-02-11"])

    def test_js(self):
        out = subprocess.run(["node", str(ROOT / "tests" / "talk.mjs")], capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(out.returncode, 0, out.stderr)
        r = json.loads(out.stdout)
        mine, phone = talk.progress(r["pub"]), r["built"]
        for k in mine:
            self.assertEqual(mine[k], phone[k], k)  # телефон і запасний шлях пишуть те саме


if __name__ == "__main__":
    unittest.main()
