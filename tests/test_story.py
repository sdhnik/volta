"""Серіал: черга сцен, заміна частин, важкі слова, рівні конструкцій, захист від спойлерів."""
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
import practice  # noqa: E402
import report  # noqa: E402
import story  # noqa: E402

REG = practice.load("sources/constructions.json")["constructions"]
W = {"el": "το επώνυμο", "uk": "прізвище", "since": "2026-12-22"}


def walk(date, slot, asks=(), checked=True, parts=()):
    asks = [dict({"part": "s1", "item": i}, **a) for i, a in enumerate(asks)]
    if checked:
        asks = [dict({"check": "ok"}, **a) for a in asks]
    return {"date": date, "slot": slot, "started": f"{date}T07:00:00Z", "finished": f"{date}T08:00:00Z", "checked": checked and f"{date}T08:10:00Z",
            "title": "урок", "parts": list(parts), "items": [], "asks": asks}


def recall(**k):
    return dict({"kind": "recall", "el": W["el"], "uk": W["uk"], "dir": "uk-el", "hint": 3, "story": "p1-am-1"}, **k)


def ask(key="name", **k):
    return dict({"kind": "question", "key": key, "el": "x", "uk": "y"}, **k)


class HardWords(unittest.TestCase):
    def test_ladder_evening_next_day_then_longer(self):
        s = practice.word_state(W, [])
        self.assertEqual((s["hint"], s["due"], s["dir"]), (3, "2026-12-22", "uk-el"))
        past = [walk("2026-12-28", "am", [recall()])]
        s = practice.word_state(W, past)
        self.assertEqual((s["hint"], s["due"], s["dir"]), (2, "2026-12-28", "el-uk"))  # того ж вечора
        past.append(walk("2026-12-28", "pm", [recall()]))
        self.assertEqual(practice.word_state(W, past)["due"], "2026-12-29")
        past.append(walk("2026-12-29", "am", [recall()]))
        s = practice.word_state(W, past)
        self.assertEqual((s["hint"], s["due"]), (0, "2027-01-01"))

    def test_failure_steps_back(self):
        past = [walk("2026-12-28", "am", [recall()]), walk("2026-12-28", "pm", [recall(check="hard")])]
        s = practice.word_state(W, past)
        self.assertEqual((s["hint"], s["due"], s["ok"]), (3, "2026-12-29", 1))

    def test_heard_without_check_proves_nothing(self):
        s = practice.word_state(W, [walk(f"2026-12-{d}", "am", [recall(hint=0)], checked=False) for d in (28, 29, 30, 31)])
        self.assertEqual((s["hint"], s["ok"], s["unproven"], s["done"]), (3, 0, 4, False))

    def test_done_needs_three_days_both_directions(self):
        one = [walk(f"2027-01-{d:02}", "am", [recall(hint=0)]) for d in (4, 5, 6)]
        self.assertFalse(practice.word_state(W, one)["done"])
        self.assertTrue(practice.word_state(W, one + [walk("2027-01-07", "am", [recall(hint=0, dir="el-uk")])])["done"])

    def test_limits(self):
        cs = {f"λ{i}": {"uk": "", "kind": "word", "hard": 9 - i, "level": 0} for i in range(6)}
        past = []
        for d in ("2026-12-21", "2026-12-22", "2026-12-23"):
            w = walk(d, "am", parts=[{"id": "p1", "type": "words"}])
            w["items"] = [{"part": "p1", "item": i, "el": el, "check": "hard"} for i, el in enumerate(cs)]
            past.append(w)
        h = practice.hard_words(past, cs, "2026-12-28")
        self.assertEqual((len(h["today"]), len(h["active"]), len(h["waiting"])), (2, 3, 4))
        self.assertEqual(h["today"][0]["el"], "το επώνυμο")


class Constructions(unittest.TestCase):
    def level(self, rows, key="name"):
        return next(c for c in practice.constructions(rows, REG) if c["key"] == key)["level"]

    def test_levels(self):
        ok = [walk(f"2027-01-0{d}", "am", [ask()]) for d in (4, 5, 6)]
        self.assertEqual([self.level(ok[:n]) for n in range(4)], [1, 2, 2, 3])
        hard = [walk(f"2027-01-{d}", "am", [ask(check="hard")]) for d in (11, 12)]
        self.assertEqual(self.level(ok + hard[:1]), 2)
        self.assertEqual(self.level(ok + hard), 1)

    def test_same_day_or_unchecked_is_not_calm(self):
        same = [walk("2027-01-04", s, [ask()]) for s in ("am", "pm")] * 2
        self.assertEqual(self.level(same), 2)
        self.assertEqual(self.level([walk(f"2027-01-0{d}", "am", [ask()], checked=False) for d in (4, 5, 6, 7)]), 2)

    def test_registry_recognises_lesson_questions(self):
        for el, key in {"Πώς σας λένε;": "name", "Ποιο είναι το επώνυμό σας;": "surname", "Πόσων χρονών είναι;": "age", "Πού μένετε;": "live",
                        "Από πού είστε;": "from", "Πού γεννηθήκατε;": "born", "Τι ιθαγένεια έχετε;": "nationality", "Τι δουλειά κάνετε;": "job"}.items():
            self.assertEqual(practice.construction_key(el, REG), key, el)


class Facts(unittest.TestCase):
    def test_no_invented_history(self):
        self.assertEqual(practice.facts([], {}, "2026-12-28", "am")[0]["id"], "none")
        f = practice.facts([walk("2026-12-24", "pm")], {}, "2026-12-29", "am")
        ids = [x["id"] for x in f]
        self.assertIn("last:2026-12-24-pm", ids)
        self.assertIn("missed:2026-12-28:1", ids)  # 25 грудня свято, 26–27 вихідні

    def test_new_words_live_in_scenes_after_cards(self):
        b = {"date": "2026-12-28", "slot": "am", "facts": [], "constructions": [], "vocabulary": {"new_today": ["α", "β", "γ", "δ"]},
             "hard_words": {"today": []}, "limits": {"level1_per_scene": 2, "level1_per_walk": 3}}
        s = {"id": "p1-am-2", "date": "2026-12-28", "place": "after:words", "words": ["α", "β", "γ"]}
        self.assertEqual(practice.check([s], b), ([], []))
        self.assertTrue(practice.check([dict(s, words=["α"])], b)[1])
        self.assertTrue(practice.check([dict(s, place="start")], b)[0])
        self.assertTrue(practice.check([dict(s, words=["α", "β", "ω"])], b)[0])

    def test_check_rejects_unknown_fact_and_wrong_date(self):
        b = {"date": "2026-12-28", "facts": [{"id": "walks:3"}], "constructions": [{"key": "name", "level": 1}],
             "hard_words": {"today": []}, "limits": {"level1_per_scene": 2, "level1_per_walk": 3}}
        good = {"id": "p1-am-1", "date": "2026-12-28", "facts": ["walks:3"], "cues": [ask(level=1)]}
        self.assertEqual(practice.check([good], b), ([], []))
        steps = {"id": "p1-am-1", "date": "2026-12-28", "facts": [], "steps": [["n", "x"], ["Q", "name", 2], ["cue", {"kind": "choice"}]]}
        self.assertEqual(len(practice.check([steps], b)[1]), 1)  # рівень не збігається з історією
        self.assertEqual(len(practice.check([dict(good, facts=["walks:9"], date="2026-12-29")], b)[0]), 2)

    def test_story_date(self):
        self.assertEqual(practice.story_date("2026-12-28"), "2087-12-28")


def fake_media(d, ids):
    m = pathlib.Path(d)
    for sub in ("scenes", "audio"):
        (m / "story" / sub).mkdir(parents=True)
    for i in ids:
        story.write(m / "story" / "scenes" / f"{i}.json", {"id": i, "date": "2026-12-28", "place": "start", "clues": [f"k-{i}"], "facts": []})
        story.write(m / "story" / "audio" / f"{i}.json", {"id": i, "ok": True, "file": f"{i}-ab.mp3", "duration": 300, "cues": []})
        (m / "story" / "audio" / f"{i}-ab.mp3").touch()
    return m


class Queue(unittest.TestCase):
    IDS = ["e01-am-1", "p1-am-1", "p1-am-2", "p1-pm-1", "p2-am-1"]

    def state(self, seen):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(story, "progress_scenes", return_value=seen):
            return story.state(fake_media(d, self.IDS))

    def test_missed_walk_loses_nothing(self):
        self.assertEqual(self.state({})["groups_ready"], ["p1-am", "p1-pm", "p2-am", "e01-am"])
        done = {"date": "2026-12-28", "slot": "am", "status": "done", "heard": 300}
        half = dict(done, status="partial", heard=100)
        st = self.state({"p1-am-1": done, "p1-am-2": half})
        self.assertEqual(st["next_group"], "p1-am")
        self.assertEqual(st["partly_heard"], ["p1-am-2"])
        self.assertEqual(list(st["clues_given"]), ["k-p1-am-1"])  # недослухана сцена доказу ще не дала
        st = self.state({"p1-am-1": done, "p1-am-2": dict(half, heard=290)})
        self.assertEqual(st["next_group"], "p1-pm")


class Attach(unittest.TestCase):
    def lesson(self, slot):
        parts = json.loads((ROOT / "lessons" / "2026-12-24" / f"{slot}.json").read_text("utf-8"))
        return parts

    def test_round_trip_and_floors(self):
        for slot in ("am", "pm"):
            base = self.lesson(slot)
            got, _ = story.attach(base, [("p1-am-1", "start"), ("p1-am-2", "end")], lambda i: 420, check_lesson.part_seconds)
            self.assertEqual(story.expand(got["parts"]), base["parts"])
            again, _ = story.attach(got, [("p1-am-1", "start"), ("p1-am-2", "end")], lambda i: 420, check_lesson.part_seconds)
            self.assertEqual(again, got)
            moved = [x for p in got["parts"] for x in p.get("instead", [])]
            self.assertTrue(moved)
            for x in moved:
                self.assertNotIn(x["type"], ("words", "review", "dialogue", "questions", "exam"))
                self.assertNotEqual(story.source(x), "neohel")
            for p in got["parts"]:
                if p["type"] == "story":
                    self.assertEqual(check_lesson.check_story(p), [])

    def test_diagnostic_goes_first(self):
        base = self.lesson("pm")
        base["parts"].insert(1, {"id": "d1", "type": "questions", "title": "Діагностика", "diagnostic": 1, "items": []})
        got, _ = story.attach(base, [("p3-pm-1", "start")], lambda i: 150, check_lesson.part_seconds)
        types = [p["type"] for p in got["parts"]]
        self.assertGreater(types.index("story"), 1)
        self.assertTrue(all(p.get("bonus") for p in got["parts"][types.index("story") + 1:]))

    def test_record_tasks_wait_out_diagnostic(self):
        base = self.lesson("pm")
        base["parts"].insert(1, {"id": "d1", "type": "questions", "title": "Діагностика", "diagnostic": 1, "items": []})
        got, warns = story.attach(base, [("p3-am-1", "start"), ("p3-am-2", "before:questions")], lambda i: 60, check_lesson.part_seconds)
        self.assertEqual(got["parts"], base["parts"])
        self.assertTrue(warns)

    def test_other_ids_keep_place(self):
        base = self.lesson("am")
        base["parts"].insert(1, {"id": "d1", "type": "questions", "title": "x", "items": []})
        self.assertEqual([p["id"] for p in story.expand(base["parts"])], [p["id"] for p in base["parts"]])
        got, _ = story.attach(base, [("e01-am-1", "start")], lambda i: 300, check_lesson.part_seconds)
        self.assertEqual([p["id"] for p in story.expand(got["parts"])], [p["id"] for p in base["parts"]])

    def test_short_scenes_do_not_shorten_walk(self):
        got, _ = story.attach(self.lesson("pm"), [("e01-pm-1", "start"), ("e01-pm-2", "end")], lambda i: 120, check_lesson.part_seconds)
        self.assertGreaterEqual(sum(check_lesson.part_seconds(p, 1) for p in got["parts"]), story.TOTAL_MIN - 60)

    def test_public_lesson_has_no_details(self):
        p = {"id": "s1", "type": "story", "title": "Η Σκιά", "story": {"id": "p1-am-1", "duration": 9}, "instead": [{"type": "media"}]}
        self.assertEqual(check_lesson.check_story(p), [])
        self.assertTrue(check_lesson.check_story(dict(p, title="Η Σκιά: хто винен")))
        self.assertTrue(check_lesson.check_story(dict(p, intro="підказка")))
        self.assertEqual(check_lesson.check_story(dict(p, instead=[])), [])  # коротка репліка може просто випасти
        self.assertTrue(check_lesson.check_story(dict(p, instead=[], story={"id": "p1-am-1", "duration": 300})))

    def test_records_as_evidence(self):
        base = self.lesson("am")
        src = next(p["media"]["src"] for p in base["parts"] if (p.get("media") or {}).get("source") == "neohel" and p["media"].get("src"))
        group = [("e01-am-1", "start"), ("e01-am-2", f"before:{src}"), ("e01-am-3", f"after:{src}"), ("e01-am-4", "after:words"), ("e01-am-5", "end")]
        secs = {"e01-am-1": 200, "e01-am-2": 20, "e01-am-3": 40, "e01-am-4": 30, "e01-am-5": 200}
        got, warns = story.attach(base, group, secs.get, check_lesson.part_seconds)
        self.assertEqual(warns, [])
        ids = [p["story"]["id"] if p["type"] == "story" else p["id"] for p in got["parts"]]
        at = ids.index("e01-am-2")
        self.assertEqual(got["parts"][at + 1]["media"]["src"], src)
        self.assertTrue(got["parts"][at]["quiet_next"])
        self.assertEqual(ids[at + 2], "e01-am-3")
        self.assertEqual((ids[0], ids[-1]), ("e01-am-1", "e01-am-5"))  # історія на початку й у кінці, бонус раніше
        self.assertFalse(any(p.get("bonus") for p in got["parts"]))
        self.assertLessEqual(sum(check_lesson.part_seconds(p, 1) for p in got["parts"]), story.TOTAL_MAX)
        self.assertEqual(story.expand(got["parts"]), base["parts"])
        self.assertEqual(story.attach(got, group, secs.get, check_lesson.part_seconds)[0], got)
        got, warns = story.attach(base, [("e01-am-1", "start"), ("e01-am-2", "before:neohel-a2/cd/999.mp3"), ("e01-am-3", "end")], lambda i: 60, check_lesson.part_seconds)
        self.assertEqual([p["story"]["id"] for p in got["parts"] if p["type"] == "story"], ["e01-am-1"])
        self.assertIn("ПОМИЛКА", warns[0])

    def test_quote_must_sound_in_record(self):
        text = "Μένω στο κέντρο του Πειρεά, στην Οδόττσα-Μαδού 5. Είμαι θεολόγος"
        self.assertTrue(story.quote_found("Μένω στο κέντρο του Πειραιά", text))
        self.assertFalse(story.quote_found("Μένω στο κέντρο της Λευκωσίας", text))
        self.assertFalse(story.quote_found("Μένω στη Λευκωσία με τη μητέρα μου", text))


class Player(unittest.TestCase):
    def test_story_js(self):
        out = subprocess.run(["node", str(ROOT / "tests" / "story.mjs")], capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(out.returncode, 0, out.stderr)


class Report(unittest.TestCase):
    def test_story_section(self):
        w = walk("2026-12-28", "am", [ask(level=1, story="p1-am-1"), recall(check="hard")], parts=[{"id": "s1", "type": "story", "story": "p1-am-1", "status": "done", "heard": 580}])
        text = "\n".join(report.story_section([walk("2026-12-24", "am"), w], "2026-12-28"))
        self.assertIn("1 з 1 (100%)", text)
        self.assertIn("Даних ще мало", text)


if __name__ == "__main__":
    unittest.main()
