"""Черга слів: резервний режим, перехід на нього при збої ядра, правила карток 0.2. Запуск: python -m unittest discover tests"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import cards  # noqa: E402
import vocab  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.t = pathlib.Path(t.name)
        for m, k, v in ((cards, "ROOT", self.t), (cards, "PROGRESS", self.t / "progress"), (vocab, "ROOT", self.t)):
            p = mock.patch.object(m, k, v)
            p.start()
            self.addCleanup(p.stop)
        (self.t / "program.json").write_text('{"vocab_source": "lexeis"}', "utf-8")

    def put(self, path, x):
        p = self.t / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(x, ensure_ascii=False), "utf-8")

    def walk(self, date, slot, items, kind="review", checked=True):
        self.put(f"progress/{date}-{slot}.json", {"date": date, "slot": slot, "started": f"{date}T05:00:00Z", "finished": f"{date}T05:40:00Z",
                 "checked": f"{date}T05:41:00Z" if checked else None, "parts": [{"id": "p1", "type": kind}],
                 "items": [{"part": "p1", "item": i, "uk": "", **x} for i, x in enumerate(items)]})

    def lesson(self, date, slot="am", **kw):
        self.put(f"lessons/{date}/{slot}.json", {"date": date, "slot": slot, "parts": [], **kw})

    def card(self, el="α"):
        return cards.build()["cards"][el]


class Rules(Base):
    def test_skipped_check_does_not_raise_level(self):
        self.walk("2026-12-28", "am", [{"el": "α", "check": "ok"}])
        self.walk("2026-12-29", "am", [{"el": "α"}], checked=False)
        self.assertEqual((self.card()["level"], self.card()["due"]), (1, "2026-12-29"))

    def test_active_word_without_answer(self):
        self.walk("2026-12-28", "am", [{"el": "α", "check": "ok"}])
        self.walk("2026-12-29", "am", [{"el": "α", "answer": "untested"}])
        self.assertEqual(self.card()["level"], 1)

    def test_hint_is_not_recall(self):
        self.walk("2026-12-28", "am", [{"el": "α", "check": "ok"}])
        self.walk("2026-12-29", "am", [{"el": "α", "check": "hard", "answer": "hint"}])
        self.assertEqual((self.card()["level"], self.card()["due"]), (1, "2026-12-30"))

    def test_answer_beats_back_button(self):
        self.walk("2026-12-28", "am", [{"el": "α", "back": 1, "check": "ok", "answer": "self"}])
        self.assertEqual(self.card()["level"], 1)

    def test_shadowing_is_not_recall(self):
        self.walk("2026-12-28", "am", [{"el": "Καλημέρα σας.", "check": "ok"}], kind="dialogue")
        self.assertEqual((self.card("Καλημέρα σας.")["level"], self.card("Καλημέρα σας.")["seen"]), (0, 1))

    def test_last_status_counts(self):
        """Стара позначка passive не виключає слово назавжди."""
        self.walk("2026-12-28", "am", [{"el": "α", "check": "hard"}], kind="words")
        self.lesson("2026-12-28", parts=[{"type": "words", "items": [{"el": "α", "target": "passive"}]}])
        due = lambda d: [el for el, _ in cards.due(cards.build(), d, 99)]
        self.assertEqual(due("2026-12-29"), [])
        self.lesson("2026-12-30", targets={"α": "active"})
        self.assertEqual((due("2026-12-29"), due("2026-12-30")), ([], ["α"]))
        self.lesson("2026-12-31", targets={"α": "passive"})
        self.assertEqual(due("2026-12-31"), [])


class Reserve(Base):
    def setUp(self):
        super().setUp()
        self.walk("2026-12-28", "am", [{"el": f"w{i}", "check": "hard"} for i in range(50)] + [{"el": "βήτα", "check": "hard"}], kind="words")
        self.walk("2026-12-28", "pm", [{"el": "Μια μεγάλη φράση.", "check": "hard"}], kind="dialogue")
        self.lesson("2026-12-28", parts=[{"type": "words", "items": [{"el": "βήτα", "target": "passive"}, {"el": "w1", "uk": "перше", "target": "active"}]}])

    def limits(self, q):
        els = [i["el"] for k in ("probe", "morning", "evening") for i in q[k]]
        self.assertEqual(len(els), len(set(els)))
        self.assertLessEqual(len(q["probe"]) + len(q["morning"]), 9)
        self.assertLessEqual(len(q["evening"]), 30)
        self.assertNotIn("Μια μεγάλη φράση.", els)
        self.assertNotIn("βήτα", els)

    def test_no_core(self):
        with mock.patch.dict(os.environ, {"LEXEIS_DIR": str(self.t / "немає")}):
            q = vocab.queue("2027-01-04")
        self.assertEqual(q["source"], "cards")
        self.assertIn("немає ядра", q["fallback_reason"])
        self.assertEqual([p["el"] for p in q["probe"]], ["w1"])
        self.limits(q)

    def core(self, code):
        d = self.t / "core"
        (d / "lexeis").mkdir(parents=True, exist_ok=True)
        (d / "lexeis/__init__.py").write_text("", "utf-8")
        (d / "lexeis/__main__.py").write_text(code, "utf-8")
        with mock.patch.dict(os.environ, {"LEXEIS_DIR": str(d), "PYTHONDONTWRITEBYTECODE": "1"}):
            return vocab.queue("2027-01-04")

    def test_broken_core(self):
        good = {"schema": 1, "date": "2027-01-04", "slot": "am", "probe": [], "morning": [], "evening": [{"el": "α"}], "active_per_day": 3}
        say = lambda x: f"print({json.dumps(json.dumps(x))})"
        for code, why in (("raise SystemExit(3)", "помилкою"), ("print('не json')", "не відповіло"), (say({**good, "schema": 2}), "формат"),
                          (say({**good, "date": "2027-01-03"}), "іншу дату"), (say({**good, "evening": [{"el": f"x{i}"} for i in range(31)]}), "більше карток"),
                          (say({**good, "morning": [{"el": "α"}]}), "двічі"), (say({**good, "active_per_day": 4}), "активних")):
            q = self.core(code)
            self.assertEqual(q["source"], "cards", code)
            self.assertIn(why, q["fallback_reason"])
            self.limits(q)
        self.assertEqual(self.core(say(good)), good)

    def test_slow_core(self):
        with mock.patch.object(vocab, "TIMEOUT", 0.5):
            self.assertIn("TimeoutExpired", self.core("import time; time.sleep(5)")["fallback_reason"])

    def test_switch_changes_no_file(self):
        before = {p: p.read_bytes() for p in self.t.rglob("*") if p.is_file()}
        vocab.queue("2027-01-04", source="cards")
        vocab.queue("2027-01-04", source="lexeis")
        self.assertEqual({p: p.read_bytes() for p in self.t.rglob("*") if p.is_file()}, before)

    def test_new_active_word_is_not_asked_twice(self):
        self.lesson("2026-12-29", parts=[{"type": "words", "items": [{"el": "ν", "uk": "", "target": "active"}]}])
        self.walk("2026-12-29", "am", [{"el": "ν"}], kind="words", checked=False)
        self.assertNotIn("ν", [i["el"] for i in vocab.reserve("2026-12-29", "pm")["evening"]])

    def test_portion_shrinks_with_the_queue(self):
        self.assertEqual(vocab.reserve("2026-12-29")["active_per_day"], 3)
        self.walk("2026-12-28", "am", [{"el": f"w{i}", "check": "hard"} for i in range(80)], kind="words")
        self.assertEqual(vocab.reserve("2026-12-29")["active_per_day"], 1)

    def test_friday(self):
        self.assertEqual(vocab.reserve("2027-01-08")["active_per_day"], 0)


class Lesson(Base):
    def errors(self, *parts, date="2027-01-04", slot="am", **kw):
        return " ".join(vocab.check({"date": date, "slot": slot, "parts": list(parts), **kw}))

    def test_rules(self):
        self.walk("2026-12-28", "am", [{"el": "Μια μεγάλη φράση."}], kind="dialogue")
        probe = {"type": "review", "probe": "d7", "items": [{"el": "το παιδί", "uk": "Твоя дитина. Скажи: …"}]}
        self.assertEqual(self.errors(probe), "")
        self.assertIn("репліка", self.errors({"type": "review", "items": [{"el": "Μια μεγάλη φράση."}]}))
        self.assertIn("до 9", self.errors({"type": "review", "items": [{"el": f"w{i}"} for i in range(10)]}))
        self.assertIn("двічі", self.errors(probe, {"type": "review", "items": [{"el": "το παιδί"}]}))
        self.assertIn("уже звучить", self.errors({"type": "dialogue", "title": "Діалог", "lines": [{"el": "Είναι το παιδί μου."}]}, probe))
        self.assertIn("містить відповідь", self.errors({**probe, "items": [{"el": "το παιδί", "uk": "το παιδί"}]}))
        self.assertIn("активних слів 4", self.errors({"type": "words", "items": [{"el": f"w{i}", "target": "active"} for i in range(4)]}))
        self.assertIn("пʼятницю", self.errors({"type": "words", "items": []}, date="2027-01-08"))
        self.assertEqual(self.errors({"type": "words", "items": []}, date="2027-01-08", repeat_of="2027-01-07"), "")


class Screen(unittest.TestCase):
    def test_progress_file(self):
        """Телефон: три відповіді, окремо «не перевірено», решта карток двійкова, стара прогулянка без змін."""
        r = subprocess.run(["node", str(ROOT / "tests/vocab.mjs")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
