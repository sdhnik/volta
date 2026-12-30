"""Персонаж діалогу має один голос, навіть коли основний голос збоїть (рішення користувача 23 грудня 2026)."""
import asyncio
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import local_voice  # noqa: E402
import tts  # noqa: E402

A = [("f", "Γεια σου!"), ("m", "Τι κάνεις;"), ("f", "Καλά."), ("m", "Ωραία."), ("f", "Πάμε;")]
B = [("f", "Πάμε;"), ("f2", "Ναι."), ("f", "Τώρα.")]
C = [("f", "Άλλο."), ("m", "Ναι, άλλο.")]


def part(lines, **kw):
    return {"id": "p1", "type": "dialogue", "title": "x", "lines": [{"voice": v, "el": el, "uk": "y"} for v, el in lines], **kw}


class Voices(unittest.TestCase):
    def run_tts(self, parts, bad, index=None):
        """bad: множина (голос, текст), які не озвучуються. Повертає {(ключ, темп, текст): голос}."""
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "lessons/2027-01-01").mkdir(parents=True)
            (root / "audio").mkdir()
            lesson = {"parts": parts}
            (root / "lessons/2027-01-01/am.json").write_text(json.dumps(lesson), "utf-8")
            if index:
                (root / "audio/index.json").write_text(json.dumps(index), "utf-8")

            async def synth(engine, name, speed, text, path, tries):
                if (name, text) in bad or (name, "*") in bad:
                    return False
                path.write_bytes(b"x")
                return True

            async def no_sleep(_):
                pass

            with mock.patch.multiple(tts, ROOT=root, CARDS=root / "audio/cards", INDEX=root / "audio/index.json",
                                     synth=synth, duration=lambda p: 1.0, pace=lambda p, t: 4.0), mock.patch.object(tts.asyncio, "sleep", no_sleep):
                failed, _ = asyncio.run(tts.build_lessons())
                self.index = tts.load_index()
            return {j: self.index.get(tts.card_id(*j), {}).get("voice") for j in tts.jobs_for_lesson(lesson)}, failed

    def who(self, got, key):
        return {v for (k, _, _), v in got.items() if k == key}

    def test_one_failed_line_moves_whole_character(self):
        got, failed = self.run_tts([part(A, speeds=["slow", "normal"]), part(C)], {("el-GR-AthinaNeural", "Καλά.")})
        self.assertFalse(failed)
        f = {v for (k, _, t), v in got.items() if k == "f" and t != "Άλλο."}
        self.assertEqual(f, {"pocket:athina"})
        self.assertEqual(self.who(got, "m"), {"el-GR-NestorasNeural"})
        self.assertEqual(got[("f", "normal", "Άλλο.")], "el-GR-AthinaNeural", "інший діалог лишається за Афіною")

    def test_backup_differs_from_other_characters(self):
        # «Πάμε;» спільна для A і B, тож обидва діалоги переходять разом; f2 уже має голос pocket:athina
        got, _ = self.run_tts([part(A), part(B)], {("el-GR-AthinaNeural", "Γεια σου!")})
        self.assertEqual(self.who(got, "f"), {"pocket:katerina"})
        self.assertEqual(self.who(got, "f2"), {"pocket:athina"})

    def test_backup_that_fails_midway_is_not_mixed(self):
        bad = {("el-GR-AthinaNeural", "Καλά."), ("athina", "Πάμε;"), ("katerina", "*")}
        got, _ = self.run_tts([part(A)], bad)
        self.assertEqual(self.who(got, "f"), {"google:el"})

    def test_returns_to_main_voice_only_as_a_whole(self):
        self.run_tts([part(A)], {("el-GR-AthinaNeural", "Καλά.")})
        old = self.index
        got, _ = self.run_tts([part(A)], {("el-GR-AthinaNeural", "Πάμε;")}, old)
        self.assertEqual(self.who(got, "f"), {"pocket:athina"})
        got, _ = self.run_tts([part(A)], set(), old)
        self.assertEqual(self.who(got, "f"), {"el-GR-AthinaNeural"})

    def test_recogniser_compares_sounds(self):
        self.assertTrue(local_voice.heard_ok("Πού είναι η στάση;", "που ινε ι στασι"))
        self.assertFalse(local_voice.heard_ok("Θέλω ένα εισιτήριο για τη Λευκωσία.", "Θέλω ένα εισιτήριο."))


class MixedText(unittest.TestCase):
    """Поліна мовчки пропускає грецькі літери: їх читає Несторас у тому самому файлі."""

    def test_runs(self):
        self.assertEqual(tts.mixed_runs("Якщо це правда, кажи «Σωστό». Якщо неправда, кажи «Λάθος»."),
                         [("uk", "Якщо це правда, кажи"), ("el", "Σωστό"), ("uk", ". Якщо неправда, кажи"), ("el", "Λάθος")])
        self.assertEqual(tts.mixed_runs("Пастка: чути «αλάτι», але далі «αλλά όχι πολύ».")[-1], ("el", "αλλά όχι πολύ"))
        self.assertTrue(tts.is_mixed("uk", "Στυλό — ручка."))
        self.assertFalse(tts.is_mixed("uk", "Просто текст."))
        self.assertFalse(tts.is_mixed("m", "Σωστό."))


if __name__ == "__main__":
    unittest.main()
