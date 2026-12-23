"""Логіка частин уроку живе в трьох місцях: плеєр (site/src/timeline.js), озвучка (tools/tts.py)
і перевірка (tools/check_lesson.py). Тест ганяє всі уроки з lessons/ і tests/fixtures/all-types.json
через усі три й перевіряє, що вони збігаються:
  * плеєр шукає рівно ті фрази, які озвучує tts.py (інакше в дорозі будуть пропуски);
  * check_lesson оцінює тривалість частини так само, як плеєр (з допуском на тривалість тиші).
Новий тип частини треба додати в усі три місця, інакше тест упаде.

Запуск: python -m unittest discover tests     (потрібен node 22)
"""
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import check_lesson  # noqa: E402
import tts  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "all-types.json"


def lesson_files():
    files = sorted(p for p in (ROOT / "lessons").rglob("*.json") if p.stem in ("am", "pm"))
    return files + [FIXTURE]


class PartsAgree(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = lesson_files()
        real = json.loads((ROOT / "audio" / "index.json").read_text("utf-8"))
        # каталог озвучки з усіма фразами, які обіцяє tts.py: справжні тривалості, де вони є
        index = {}
        for f in cls.files:
            for job in tts.jobs_for_lesson(json.loads(f.read_text("utf-8"))):
                cid = tts.card_id(*job)
                index[cid] = real.get(cid) or {"file": f"{cid}.mp3", "duration": 2.0}
        cls.index = index
        check_lesson.AUDIO.update(index)  # щоб check_lesson брав ті самі тривалості
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tmp:
            json.dump(index, tmp)
        out = subprocess.run(["node", str(ROOT / "tests" / "parts.mjs"), tmp.name, *map(str, cls.files)],
                             check=True, capture_output=True, text=True, cwd=ROOT)
        cls.player = json.loads(out.stdout)
        cls.stderr = out.stderr

    def test_fixture_covers_every_type(self):
        types = {p["type"] for p in json.loads(FIXTURE.read_text("utf-8"))["parts"]}
        self.assertEqual(types, check_lesson.TYPES, "додай новий тип частини в tests/fixtures/all-types.json")

    def test_player_phrases_equal_tts_jobs(self):
        for f in self.files:
            with self.subTest(lesson=f.relative_to(ROOT)):
                jobs = {"|".join(j) for j in tts.jobs_for_lesson(json.loads(f.read_text("utf-8")))}
                parts = self.player[str(f)]
                clips = {c for p in parts for c in p["clips"]}
                self.assertEqual(sum(p["missing"] for p in parts), 0, self.stderr)
                self.assertEqual(clips, jobs)

    def test_check_lesson_duration_matches_player(self):
        for f in self.files:
            lesson = json.loads(f.read_text("utf-8"))
            for i, (part, played) in enumerate(zip(lesson["parts"], self.player[str(f)])):
                with self.subTest(lesson=f.relative_to(ROOT), part=part["id"], type=part["type"]):
                    est = check_lesson.part_seconds(part, i)
                    # тиша в плеєрі трохи довша за номінал (5.06 с замість 5) і тік перед першим словом
                    self.assertAlmostEqual(est, played["dur"], delta=2 + 0.04 * played["dur"])

    def test_long_phrase_is_read_in_pieces(self):
        text = "Με καλέσατε για να δώσω μια κατάθεση για το ατύχημα."
        self.assertEqual(tts.pieces(text), ["Με καλέσατε,", "για να δώσω μια κατάθεση,", "για το ατύχημα."])
        card = {"parts": [{"type": "review", "items": [{"uk": "x", "el": text}, {"uk": "y", "el": "Πώς ονομάζεστε;"}]}]}
        self.assertEqual([s for v, s, _ in tts.jobs_for_lesson(card) if v == "m"], ["pieces", "normal", "slow", "normal"])

    def test_character_phrase_keeps_character_voice(self):
        card = {"parts": [{"type": "review", "items": [{"uk": "x", "el": "Μένω στην Πλάκα.", "voice": "f"}, {"uk": "y", "el": "η οδός"}]}]}
        self.assertEqual([v for v, _, _ in tts.jobs_for_lesson(card) if v != "uk"], ["f", "f", "m", "m"])


if __name__ == "__main__":
    unittest.main()
