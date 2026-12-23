"""Граматика з Міхалісом: порядок сцен, вечір, контроль і рішення щодо лекції."""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import grammar  # noqa: E402

B = grammar.blocks()[0]
TRACKS = {t["src"]: t for t in json.loads((ROOT / "sources" / "media-grammar.json").read_text("utf-8"))["tracks"]}


def walk(date, scene=None, slot="am", status="done", heard=600, items=(), checked=True):
    parts = [{"id": "p1", "type": "media", "media": B["scenes"][scene]["src"], "status": status, "heard": heard}] if scene is not None else []
    return {"date": date, "slot": slot, "parts": parts, "items": list(items), "checked": "x" if checked else None}


def control(date, hard):
    return walk(date, slot="pm", items=[{"el": i["el"], "uk": i["uk"], "check": "hard" if k < hard else "ok"} for k, i in enumerate(B["control"])])


ALL = [walk(d, i) for i, d in enumerate(("2027-01-04", "2027-01-06", "2027-01-08", "2027-01-11"))]


class Plan(unittest.TestCase):
    def plan(self, date, progress, **k):
        return grammar.plan(date, progress, **k)[0]

    def test_starts_on_date_and_keeps_gap(self):
        self.assertIsNone(self.plan("2026-12-31", [])["am"])
        self.assertEqual(self.plan("2027-01-04", [])["am"]["scene"], "gr3-1")
        self.assertIsNone(self.plan("2027-01-05", ALL[:1])["am"], "між сценами щонайменше два дні")
        self.assertEqual(self.plan("2027-01-06", ALL[:1])["am"]["scene"], "gr3-2")
        self.assertIsNone(self.plan("2027-01-06", ALL[:1], diagnostic=True)["am"])

    def test_unheard_scene_repeats(self):
        self.assertEqual(self.plan("2027-01-06", [walk("2027-01-04", 0, status="partial", heard=60)])["am"]["scene"], "gr3-1")

    def test_evening_needs_heard_morning(self):
        self.assertFalse(self.plan("2027-01-04", [])["pm"]["heard_today"])
        self.assertTrue(self.plan("2027-01-04", ALL[:1])["pm"]["heard_today"])

    def test_control_after_a_week_and_verdict(self):
        self.assertIsNone(self.plan("2027-01-15", ALL)["control"])
        self.assertIsNotNone(self.plan("2027-01-18", ALL)["control"])
        ok = self.plan("2027-01-19", ALL + [control("2027-01-18", 2)])
        self.assertTrue(ok["result"]["passed"])
        self.assertIsNone(ok["control"])
        bad = self.plan("2027-01-19", ALL + [control("2027-01-18", 3)])
        self.assertIn("ядро", bad["lecture"])
        self.assertIsNone(bad["control"])
        self.assertIsNotNone(self.plan("2027-01-25", ALL + [control("2027-01-18", 3)])["control"])

    def test_bonus_follows_scenes(self):
        self.assertIsNone(self.plan("2027-01-05", ALL[:1])["bonus"])
        self.assertTrue(self.plan("2027-01-07", ALL[:2])["bonus"].endswith("lesson3_part1.mp3"))

    def test_data_is_consistent(self):
        for s in B["scenes"]:
            self.assertEqual(TRACKS[s["src"]]["duration"], s["duration"])
            self.assertLessEqual(len(s["words"]) + len(s["evening"]), 8)
        taught = {i["el"] for s in B["scenes"] for i in s["evening"]}
        self.assertFalse(taught & {i["el"] for i in B["control"]}, "контроль має бути новими фразами")


if __name__ == "__main__":
    unittest.main()
