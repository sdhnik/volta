"""Розмови з Claude на сторінці: картка, підсумок, картки повторення, факти Міхаліса, резерв, календар."""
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
import practice  # noqa: E402
import talk  # noqa: E402

CARD = {"date": "2027-01-05", "kind": "character", "minutes": "5–7", "level": 1,
        "user": {"role": "Ти питаєш сусідку.", "task": "Дізнайся дві речі.", "items": [{"id": "g1", "label": "адреса"}, {"id": "g2", "label": "година"}]},
        "card": {"name": "Ζωή", "persona": "сусідка", "names": ["Ζωή"], "silent": ["щось"],
                 "items": [{"id": "g1", "el": "Οδός Αθηνάς 5", "uk": "вулиця Афінас, 5"}, {"id": "g2", "el": "στις οκτώ", "uk": "о восьмій"}]},
        "after": {"g1": {"clue": "E99", "use": "далі", "backup": "записка"}, "g2": {"use": "далі", "backup": "дзвінок"}}}
V = {"date": "2027-01-05", "kind": "character", "score": 3, "got": ["g1"], "missed": ["g2"], "keys": ["name"], "help": {"hint": 1}, "seconds": 320, "turns": 9,
     "errors": [{"was": "στο Πάφος", "right": "Μένω στην Πάφο.", "uk": "Я живу в Пафосі.", "why": "рід"}], "hard_words": [{"el": "το επώνυμο", "uk": "прізвище"}, {"el": "ο γείτονας", "uk": "сусід"}]}


class Talk(unittest.TestCase):
    def test_card(self):
        self.assertEqual(talk.check(CARD), [])
        for change, word in ((lambda c: c["user"].update(task="Чи це Οδός Αθηνάς 5?"), "відповідь g1"), (lambda c: c["user"].update(context="Її звати Ζωή"), "нове ім'я"),
                             (lambda c: c["after"].pop("g2"), "after.g2"), (lambda c: c["card"].update(note="E12"), "ключів доказів"),
                             (lambda c: c["user"].update(hidden="x"), "зайві поля"), (lambda c: c["card"].update(silent=[]), "silent")):
            c = copy.deepcopy(CARD)
            change(c)
            self.assertTrue(any(word in e for e in talk.check(c)), word)

    def test_page_hides_and_public_is_bare(self):
        p = json.dumps(talk.page(CARD), ensure_ascii=False)
        for secret in ("Αθηνάς", "backup", "E99", "Ζωή"):
            self.assertNotIn(secret, p)
        with tempfile.TemporaryDirectory() as d:
            f = pathlib.Path(d) / "2027-01-05" / "talk.json"
            talk.write(f, talk.public(CARD))
            self.assertEqual(check_lesson.check_talk(f), [])
            talk.write(f, dict(talk.public(CARD), role="x"))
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

    def test_mikhalis_remembers_only_facts(self):
        with mock.patch.object(cards, "load_progress", return_value=[talk.progress(V)]):
            f = {x["id"]: x["text"] for x in practice.talk_facts("2027-01-06", "am")}
            self.assertIn("дізнався 1 з 2", f["talk:2027-01-05"])
            self.assertIn("το επώνυμο", f["talk_words:2027-01-05"])
            self.assertEqual(practice.talk_facts("2027-01-05", "pm"), [], "розмова ввечері ще попереду")
            c = practice.constructions(practice.talks("2027-01-06", "am"), practice.load("sources/constructions.json")["constructions"])
            self.assertEqual(next(x for x in c if x["key"] == "name")["hard"], 1)

    def test_backup(self):
        with tempfile.TemporaryDirectory() as d:
            m = pathlib.Path(d)
            talk.write(m / "story/talks/2027-01-05.json", CARD)
            talk.write(m / "story/scenes/e09-am-1.json", {"id": "e09-am-1", "talk_backup": ["2027-01-05:g2"], "talk_used": ["2027-01-05:g1"]})
            heard = {"date": "2027-01-06", "slot": "am", "started": "2027-01-06T07:00:00Z", "parts": [{"id": "s1", "type": "story", "story": "e09-am-1", "status": "done", "heard": 300}]}

            def st(rows, now):
                with mock.patch.object(cards, "load_progress", return_value=rows):
                    return talk.state(m, now)
            self.assertEqual(st([], "2027-01-05")["backup_due"], [], "сьогодні ще не пропуск")
            self.assertEqual(st([], "2027-01-06")["backup_due"], ["2027-01-05:g1", "2027-01-05:g2"])
            s = st([talk.progress(V)], "2027-01-06")
            self.assertEqual((s["backup_due"], s["use_next"], list(s["clues"])), (["2027-01-05:g2"], ["2027-01-05:g1"], ["E99"]))
            s = st([talk.progress(V), heard], "2027-01-07")
            self.assertEqual((s["backup_due"], s["use_next"]), ([], []))

    def test_calendar(self):
        kind = lambda d: (plan_day.duties(d, True)["talk"] or {}).get("kind")  # noqa: E731
        self.assertEqual([kind(f"2027-01-{d:02}") for d in (5, 12, 19, 26)], ["mikhalis", "character"] * 2)
        self.assertEqual([kind(d) for d in ("2027-02-02", "2027-02-04", "2027-02-09", "2027-02-11")], ["mikhalis", "character", "mikhalis", "exam"])
        self.assertEqual([kind(d) for d in ("2027-04-20", "2027-04-24", "2027-05-04")], ["exam"] * 3)

    def test_js(self):
        out = subprocess.run(["node", str(ROOT / "tests" / "talk.mjs")], capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(out.returncode, 0, out.stderr)
        r = json.loads(out.stdout)
        mine, phone = talk.progress(r["pub"]), r["built"]
        for k in mine:
            self.assertEqual(mine[k], phone[k], k)  # телефон і запасний шлях пишуть те саме


if __name__ == "__main__":
    unittest.main()
