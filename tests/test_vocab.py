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
        env = mock.patch.dict(os.environ, {"LEXEIS_DIR": str(self.t / "ядро")})  # справжнє сховище поруч тестам не потрібне
        env.start()
        self.addCleanup(env.stop)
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

    def test_replay_is_not_an_answer(self):
        """«Назад» без самооцінки не змінює рівня, дати й статистики; явна відповідь важить більше."""
        self.walk("2026-12-28", "am", [{"el": "α", "check": "ok"}])
        before = self.card()
        self.walk("2026-12-29", "am", [{"el": "α", "back": 3}], checked=False)
        self.assertEqual(self.card(), {**before, "seen": 2})
        self.walk("2026-12-29", "am", [{"el": "α", "back": 3, "answer": "untested"}])
        self.assertEqual(self.card(), {**before, "seen": 2})
        for answer, check, level in (("self", "ok", 2), ("miss", "hard", 0), ("hint", "hard", 1)):
            self.walk("2026-12-29", "am", [{"el": "α", "back": 1, "answer": answer, "check": check}])
            self.assertEqual(self.card()["level"], level, answer)

    def test_replay_does_not_change_the_pace(self):
        self.walk("2026-12-21", "am", [{"el": f"w{i}", "back": 1} for i in range(30)], kind="words")
        with mock.patch.dict(cards.PROGRAM, {"start": "2026-12-21"}):
            self.assertEqual(cards.build()["pace"]["weeks"], [])

    def test_answers_come_from_the_private_copy(self):
        self.walk("2026-12-28", "am", [{"el": "α"}])
        public = self.t / "progress/2026-12-28-am.json"
        stub = {**json.loads(public.read_text("utf-8")), "private": True}
        self.put("progress/2026-12-28-am.json", stub)
        self.assertEqual((self.card()["level"], cards.answers_missing()), (0, ["2026-12-28-am"]))
        self.put("ядро/data/volta/progress/2026-12-28-am.json", {**stub, "items": [{"part": "p1", "item": 0, "el": "α", "uk": "", "check": "ok", "answer": "self"}]})
        self.assertEqual((self.card()["level"], cards.answers_missing()), (1, []))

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
        self.lesson("2026-12-28", parts=[{"id": "p1", "type": "words", "items": [{"el": f"w{i}", "uk": "", **({"target": "active"} if i == 1 else {})} for i in range(50)] + [{"el": "βήτα", "target": "passive"}]}])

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

    look = ("w1", "ν", "ν1", "ν2")

    def seven(self, date):
        return [(x["el"], x["introduced"]) for x in vocab.seven_days(date) if x["el"] in self.look]

    def test_missed_lesson_makes_no_seven_day_check(self):
        """Урок є, але його не слухали або не дійшли до слова: перевіряти нічого."""
        self.look = ("ν1", "ν2")
        self.lesson("2026-12-29", parts=[{"id": "p1", "type": "words", "items": [{"el": "ν1", "uk": "", "target": "active"}, {"el": "ν2", "uk": "", "target": "active"}]}])
        self.assertEqual(self.seven("2027-01-05"), [])
        self.walk("2026-12-29", "am", [{"el": "ν1"}], kind="words")
        self.assertEqual(self.seven("2027-01-05"), [("ν1", "2026-12-29")])

    def test_seven_days_from_the_real_first_day(self):
        """Урок за 29 грудня прозвучав 30-го: перевірка 6 січня, а не 5-го."""
        self.look = ("ν",)
        self.lesson("2026-12-29", parts=[{"id": "p1", "type": "words", "items": [{"el": "ν", "uk": "", "target": "active"}]}])
        self.walk("2026-12-30", "am", [{"el": "ν"}], kind="words")
        self.put("progress/2026-12-30-am.json", {**json.loads((self.t / "progress/2026-12-30-am.json").read_text("utf-8")), "lesson": "2026-12-29"})
        self.assertEqual([self.seven(f"2027-01-0{d}") for d in (5, 6)], [[], [("ν", "2026-12-30")]])

    def test_skipped_check_returns_until_day_ten(self):
        self.assertEqual([self.seven(d) for d in ("2027-01-05", "2027-01-07", "2027-01-08")], [[("w1", "2026-12-28")]] * 2 + [[]])
        self.lesson("2027-01-04", parts=[{"id": "p1", "type": "review", "probe": "d7", "items": [{"el": "w1", "uk": ""}]}])
        self.walk("2027-01-04", "am", [{"el": "w1", "back": 2, "answer": "untested"}])
        self.assertEqual(len(self.seven("2027-01-05")), 1)
        self.walk("2027-01-04", "am", [{"el": "w1", "answer": "miss", "check": "hard"}])
        self.assertEqual(self.seven("2027-01-05"), [])

    def test_day_off_moves_the_check(self):
        self.put("progress/2027-01-04-off.json", {"date": "2027-01-04", "off": True})
        self.assertEqual([len(self.seven(d)) for d in ("2027-01-04", "2027-01-05")], [0, 1])

    def test_checks_on_weekends_and_former_holidays(self):
        """Слова 1 (Новий рік), 2, 3 січня й 1 березня перевіряємо рівно через сім днів: пт, сб, нд і 8 березня."""
        self.put("program.json", {"daily_from": "2027-01-01", "exam": "2027-05-11", "holidays": {"2027-01-01": "Новий рік", "2027-03-08": "8 Березня"}})
        self.look = ("д0101", "д0102", "д0103", "д0301")
        for d in ("2027-01-01", "2027-01-02", "2027-01-03", "2027-03-01"):
            el = "д" + d[5:7] + d[8:]
            self.lesson(d, parts=[{"id": "p1", "type": "words", "items": [{"el": el, "uk": "", "target": "active"}]}])
            self.walk(d, "am", [{"el": el}], kind="words")
        for d, el in (("2027-01-08", "д0101"), ("2027-01-09", "д0102"), ("2027-01-10", "д0103"), ("2027-03-08", "д0301")):
            self.assertIn(el, [x for x, _ in self.seven(d)], d)
        self.assertNotIn("д0102", [x for x, _ in self.seven("2027-01-08")])
        self.put("progress/2027-01-09-off.json", {"date": "2027-01-09", "off": True})
        self.assertNotIn("д0102", [x for x, _ in self.seven("2027-01-09")])
        self.assertIn("д0102", [x for x, _ in self.seven("2027-01-10")])

    def test_after_a_break_checks_keep_the_limit(self):
        items = [{"el": f"п{i}", "uk": "", "target": "active"} for i in range(12)]
        self.lesson("2026-12-29", parts=[{"id": "p1", "type": "words", "items": items}])
        self.walk("2026-12-29", "am", items, kind="words")
        q = vocab.reserve("2027-01-05")
        self.assertEqual(len(q["probe"]) + len(q["morning"]), 9)
        self.assertFalse({i["el"] for i in q["evening"]} & {i["el"] for i in vocab.seven_days("2027-01-05")}, "решта чекає перевірки завтра")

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
        self.walk("2026-12-28", "am", [{"el": f"w{i}", "check": "hard"} for i in range(120)], kind="words")
        self.assertEqual(vocab.reserve("2026-12-29")["active_per_day"], 0)

    def talk(self, date, *errors, words=()):
        self.put(f"progress/{date}-talk.json", {"date": date, "slot": "talk", "errors": [{"right": e, "why": "артикль"} for e in errors], "words": [{"el": w, "uk": "нове"} for w in words]})

    def daily(self):
        self.put("program.json", {"daily_from": "2027-01-01"})
        p = mock.patch.dict(cards.PROGRAM, {"daily_from": "2027-01-01"})
        p.start()
        self.addCleanup(p.stop)

    def test_talk_phrases_share_the_portion(self):
        self.daily()
        self.walk("2026-12-29", "am", [{"el": "γάμα", "check": "ok"}], kind="words")
        self.put("sources/exam-a2-2026.json", {"words": {"x": [{"el": "το διαμέρισμα"}]}})
        self.talk("2026-12-30", "Παλιά φράση.")  # до щоденного режиму: як раніше, просто повтор завтра
        self.talk("2027-01-05", "Θέλω ψάρι.", "Μένω σε διαμέρισμα.", "γάμα", words=["ξένη"])
        self.talk("2027-01-07", "Θέλω ψάρι.")
        state = cards.build()["cards"]
        self.assertNotIn("waiting", state["Παλιά φράση."])
        self.assertEqual((state["γάμα"].get("waiting"), state["γάμα"]["due"]), (None, "2027-01-06"))
        q = vocab.reserve("2027-01-11")
        self.assertEqual((q["active_per_day"], q["phrases_waiting"]), (3, 3))
        self.assertEqual([x["el"] for x in q["phrases"]], ["Θέλω ψάρι.", "Μένω σε διαμέρισμα."])  # спершу двічі помилене
        self.assertEqual([el for el, _ in vocab.phrases_waiting(cards.build(), "2027-01-11")], ["Θέλω ψάρι.", "Μένω σε διαμέρισμα.", "ξένη"])
        self.assertFalse({"Θέλω ψάρι.", "ξένη"} & {x["el"] for k in ("morning", "evening") for x in q[k]})
        self.assertEqual((vocab.reserve("2027-01-08")["phrases"], vocab.reserve("2027-01-11", "pm")["phrases"]), ([], []))
        bad = vocab.check({"date": "2027-01-11", "slot": "am", "parts": [{"type": "review", "items": [{"el": "ξένη"}]}]})
        self.assertIn("ще не введено", " ".join(bad))
        self.walk("2027-01-11", "am", [{"el": "Θέλω ψάρι.", "uk": "Скажи: …", "answer": "self"}], kind="words")
        c = self.card("Θέλω ψάρι.")
        self.assertEqual((c.get("waiting"), c["level"], c["due"], c["uk"]), (None, 1, "2027-01-12", "Скажи: …"))
        self.assertEqual(vocab.reserve("2027-01-12")["phrases_waiting"], 2)

    def test_single_place_alternates(self):
        self.assertEqual({vocab.phrase_share(1, "2027-01-04"), vocab.phrase_share(1, "2027-01-05")}, {0, 1})
        self.assertEqual([vocab.phrase_share(n, "2027-01-05") for n in (3, 2, 0)], [2, 1, 0])

    def test_oldest_get_a_third_of_the_evening(self):
        rows = [{"el": i, "due": f"2027-01-{20 - i // 5:02}"} for i in range(60)]
        now, later = vocab.fair(rows, 30)
        self.assertEqual(([r["el"] for r in now[:20]], {r["due"] for r in now[20:]}), (list(range(20)), {"2027-01-09", "2027-01-10"}))
        self.assertEqual((len(now), len(later), vocab.fair(rows[:9], 30)), (30, 30, (rows[:9], [])))

    def test_friday(self):
        self.assertEqual(vocab.reserve("2027-01-08")["active_per_day"], 0)


class Return(Base):
    """Перший день після двох і більше днів без прогулянок: без нових слів, програма не рухається."""
    daily = Reserve.daily

    def heard(self, date, slot="am"):
        self.put(f"progress/{date}-{slot}.json", {"date": date, "slot": slot, "started": f"{date}T05:00:00Z", "parts": [{"id": "p1", "type": "review", "status": "done"}], "items": []})

    def test_when(self):
        self.daily()
        self.heard("2027-01-04", "pm")
        self.assertEqual([vocab.return_day(d) for d in ("2027-01-05", "2027-01-06")], [None, None])
        self.assertEqual(vocab.return_day("2027-01-07"), {"missed": 2, "last_walk": "2027-01-04"})
        self.put("progress/2027-01-06-am.json", {"date": "2027-01-06", "slot": "am", "started": "2027-01-06T05:00:00Z", "parts": [{"id": "p1", "status": "none"}]})
        self.assertTrue(vocab.return_day("2027-01-07"))  # відкрито, але не слухано
        self.heard("2027-01-07")
        self.assertTrue(vocab.return_day("2027-01-07"))  # увечері того самого дня правило ще діє
        self.assertIsNone(vocab.return_day("2027-01-08"))

    def test_weekends_before_daily_do_not_count(self):
        self.daily()
        self.heard("2026-12-24")
        self.assertIsNone(vocab.return_day("2026-12-28"))

    def test_both_sources_stop_new_words(self):
        self.daily()
        self.heard("2027-01-03")
        self.put("progress/2027-01-02-talk.json", {"date": "2027-01-02", "slot": "talk", "errors": [{"right": "Θέλω ψάρι.", "why": "x"}], "words": []})
        core = {**vocab.reserve("2027-01-06"), "source": "lexeis"}
        self.assertEqual((core["active_per_day"], len(core["phrases"])), (3, 1))
        with mock.patch.object(vocab, "core", return_value=(core, None)):
            for source in ("cards", "lexeis"):
                q = vocab.queue("2027-01-06", source=source)
                self.assertEqual((q["source"], q["active_per_day"], q["phrases"], q["phrases_waiting"]), (source, 0, [], 1))
                self.assertEqual(vocab.problems(q, "2027-01-06", "am"), [])

    def test_lesson(self):
        self.daily()
        self.heard("2027-01-03")
        errors = lambda **kw: " ".join(vocab.check({"date": "2027-01-06", "slot": "am", "parts": [], **kw}))
        self.assertIn("return_day", errors())
        self.assertEqual(errors(return_day=True), "")
        self.assertIn("нових слів немає", errors(return_day=True, parts=[{"type": "words", "items": []}]))

    def test_programme_waits(self):
        import plan_day
        for k, v in (("LESSONS", self.t / "lessons"), ("PROGRESS", self.t / "progress")):
            p = mock.patch.object(plan_day, k, v)
            p.start()
            self.addCleanup(p.stop)
        self.lesson("2027-01-03", day=5)
        self.heard("2027-01-03")
        self.lesson("2027-01-06", day=6, return_day=True)  # два дні позначено вихідними, день 6 ще не звучав
        self.heard("2027-01-06")
        self.assertEqual(plan_day.program_day("2027-01-07")[:2], (6, None))
        self.lesson("2027-01-07", day=6)
        self.lesson("2027-01-10", day=6, return_day=True, repeat_of="2027-01-07")  # урок 7 січня пропущено
        self.heard("2027-01-10")
        self.assertEqual(plan_day.program_day("2027-01-11")[:2], (6, "2027-01-07"))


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


class Sync(unittest.TestCase):
    def test_two_repositories(self):
        """Телефон: відповіді лише в приватному репозиторії, без доступу чекають, публічний файл не блокують."""
        r = subprocess.run(["node", str(ROOT / "tests/sync.mjs")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


class Screen(unittest.TestCase):
    def test_progress_file(self):
        """Телефон: три відповіді, окремо «не перевірено», решта карток двійкова, стара прогулянка без змін."""
        r = subprocess.run(["node", str(ROOT / "tests/vocab.mjs")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_hints(self):
        """Підказка звучить лише у звичайному повторенні, а слово з нею чекає явної відповіді."""
        r = subprocess.run(["node", str(ROOT / "tests/hints.mjs")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_words(self):
        """Словник: сховане до перевірки через сім днів, пошук, підхід практики."""
        r = subprocess.run(["node", str(ROOT / "tests/words.mjs")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
