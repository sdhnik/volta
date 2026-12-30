"""Редакція 2 програми (затверджено 2026-12-21): календар у program.json → plan_day.duties, діагностики,
непідготовлені запитання, результати завдань у прогресі, звіт. Запуск: python -m unittest discover tests"""
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import check_lesson  # noqa: E402
import plan_day  # noqa: E402
import report  # noqa: E402

PLAN = plan_day.PROGRAM["calendar"]
DIAG = json.loads((ROOT / "sources" / "diagnostics.json").read_text("utf-8"))


def duty(date):
    return plan_day.duties(date, plan_day.is_working(date))


class Calendar(unittest.TestCase):
    def test_diagnostics_on_dates_and_replace_weekly_check(self):
        self.assertEqual(duty("2026-12-30")["diagnostic"]["n"], 1)
        self.assertEqual(duty("2027-01-29")["diagnostic"]["n"], 2)
        self.assertIsNone(duty("2027-01-28")["evening_check"], "у тиждень діагностики окремої перевірки немає")
        self.assertIsNone(duty("2026-12-31")["evening_check"])

    def test_checks_per_period(self):
        self.assertIsNone(duty("2026-12-29")["evening_check"], "до 30 грудня перевірок немає")
        jan = duty("2027-01-07")["evening_check"]
        self.assertEqual(jan["tasks"], ["tf"])
        self.assertIn("українською", jan["instruction"])
        self.assertIn("грецькою", duty("2027-01-14")["evening_check"]["instruction"])
        # лютий: вт і чт, у тиждень картинок за столом чт знімається
        self.assertIsNotNone(duty("2027-02-02")["evening_check"])
        self.assertIsNone(duty("2027-02-04")["evening_check"])
        self.assertEqual(duty("2027-02-05")["desk"]["kind"], "pictures")
        self.assertIsNotNone(duty("2027-02-11")["evening_check"])
        self.assertIsNone(duty("2027-02-12")["desk"])
        # «Формат»: усі види, шум раз на два тижні
        self.assertEqual(len(duty("2027-02-23")["evening_check"]["tasks"]), 4)
        self.assertTrue(duty("2027-02-22")["evening_check"]["noise"])
        self.assertFalse(duty("2027-03-01")["evening_check"]["noise"])
        self.assertIsNone(duty("2027-05-04")["evening_check"], "травень без нових перевірок")

    def test_week_count_never_exceeds_plan(self):
        # навантаження не росте: перевірок на тиждень не більше, ніж у редакції 2
        limits = {"jan": 1, "feb": 2, "format": 3}
        import datetime as dt
        d = dt.date(2026, 12, 21)
        weeks = {}
        while d <= dt.date(2027, 4, 7):
            r = duty(d.isoformat())
            if r["evening_check"] or r["diagnostic"]:
                key = (r["period"], d.isocalendar()[1])
                weeks[key] = weeks.get(key, 0) + 1
            d += dt.timedelta(days=1)
        for (per, wk), n in weeks.items():
            self.assertLessEqual(n, limits.get(per, 1), f"{per} тиждень {wk}: {n}")

    def test_talks(self):
        self.assertIsNone(duty("2026-12-29")["talk"])
        self.assertEqual(duty("2027-01-05")["talk"]["minutes"], "5–7")
        self.assertIsNone(duty("2027-01-07")["talk"], "у січні розмова лише у вівторок")
        self.assertEqual(duty("2027-02-04")["talk"]["minutes"], "10")
        for d in ("2027-01-04", "2027-01-06", "2027-01-08"):  # дні уроків з викладачем
            self.assertIsNone(duty(d)["talk"])
        self.assertTrue(duty("2027-04-24")["talk"]["saturday"])
        self.assertIsNone(duty("2027-04-23")["talk_brief_for_saturday"], "субота робоча: бриф пише її власний денний запуск")
        self.assertIsNone(duty("2027-05-01")["talk"])

    def test_cards_and_core(self):
        fixed = duty("2027-01-04")["new_cards"]["fixed"]
        self.assertEqual([x["el"] for x in fixed], ["Μπορείτε να το επαναλάβετε;", "Πιο αργά, παρακαλώ."])
        self.assertNotIn("collocations", duty("2027-01-08")["new_cards"])
        self.assertIn("collocations", duty("2027-01-11")["new_cards"])
        self.assertIsNone(duty("2027-01-08")["core_sources_max"])
        self.assertEqual(duty("2027-01-11")["core_sources_max"], 3)

    def test_events_and_desk(self):
        self.assertEqual(duty("2027-03-26")["desk"]["kind"], "full")
        self.assertEqual(duty("2027-04-11")["desk"]["kind"], "joint")
        self.assertEqual(duty("2027-04-30")["desk"]["kind"], "final")
        self.assertTrue(duty("2027-04-19")["full_listening_am"])
        self.assertFalse(duty("2027-04-22")["full_listening_am"], "чт повного аудіювання на прогулянці немає")

    def test_pace_unchanged(self):
        wp = plan_day.PROGRAM["pace"]["words_per_day"]
        self.assertEqual((wp["start"], wp["min"], wp["max"], wp["hard_low"], wp["hard_high"]), (8, 5, 15, 0.15, 0.33))
        self.assertEqual(plan_day.PROGRAM["pace"]["core_minutes"], 35)


class Daily(unittest.TestCase):
    """З 1 січня 2027 заняття щодня до екзамену (рішення користувача 28 грудня 2026)."""

    def test_every_day_from_january_until_exam(self):
        import datetime as dt
        d, n = dt.date(2027, 1, 1), 0
        while d < dt.date(2027, 5, 11):
            self.assertTrue(plan_day.is_working(d.isoformat(), False), d)
            self.assertIsNotNone(plan_day.period(d.isoformat()), f"{d} не належить жодному періоду")
            d, n = d + dt.timedelta(days=1), n + 1
        self.assertEqual(n, 130)
        self.assertFalse(plan_day.is_working("2027-05-11"), "день іспиту")

    def test_december_rules_unchanged(self):
        self.assertEqual([plan_day.is_working(f"2026-12-{d}", False) for d in (24, 25, 26, 27, 28, 31)], [True, False, False, False, True, True])
        self.assertEqual(plan_day.next_working("2026-12-24"), "2026-12-28")
        self.assertEqual(plan_day.next_working("2027-01-01"), "2027-01-02")
        self.assertEqual(plan_day.next_working("2027-05-10"), "2027-05-11", "за екзамен не заходимо")

    def test_weekends_add_no_checks_or_talks(self):
        import datetime as dt
        d = dt.date(2027, 1, 1)
        extra = []
        while d < dt.date(2027, 5, 11):
            r = duty(d.isoformat())
            if d.weekday() >= 5 and (r["evening_check"] or r["diagnostic"] or r["talk"]):
                extra.append(d.isoformat())
            d += dt.timedelta(days=1)
        self.assertEqual(extra, ["2027-04-24"], "лише суботня розмова «Симуляцій», яка була й раніше")

    def test_light_evenings_and_may_recall(self):
        for d in PLAN["light_evenings"]["dates"]:
            self.assertTrue(duty(d)["light_evening"], d)
            self.assertEqual(duty(d)["weekday"], "Sun")
        self.assertIsNone(duty("2027-04-30")["light_recall"])
        self.assertEqual([duty(d)["light_recall"]["evening_cards"] for d in ("2027-05-01", "2027-05-07", "2027-05-08", "2027-05-10")], [15, 15, 9, 9])
        self.assertTrue(all(duty(f"2027-05-{d:02}")["evening_check"] is None for d in range(1, 11)))

    def test_themes_end_with_review_and_leave_reserve(self):
        themes = plan_day.PROGRAM["themes"]
        self.assertTrue(all(t["days"] >= 6 for t in themes))
        for a, b in zip(themes, themes[1:]):
            self.assertEqual(plan_day.next_working(a["to"]), b["from"])
        self.assertLess(themes[-1]["to"], "2027-04-12", "щонайменше тиждень запасу до «Симуляцій»")
        self.assertEqual(plan_day.PROGRAM["buffer"]["sim_start"], "2027-04-19")

    def test_app_and_tools_agree(self):
        import datetime as dt
        out = subprocess.run(["node", str(ROOT / "tests" / "daily.mjs")], check=True, capture_output=True, text=True, cwd=ROOT)
        days = [(dt.date(2026, 12, 21) + dt.timedelta(days=i)).isoformat() for i in range(150)]
        self.assertEqual(json.loads(out.stdout), [d for d in days if plan_day.is_working(d, False)])


class Diagnostics(unittest.TestCase):
    def test_same_structure_and_valid(self):
        tracks, pods = check_lesson.media_tracks(), check_lesson.podcasts()
        shapes = []
        for n in ("1", "2"):
            exam, qs = DIAG[n]["parts"]
            words = sum(len(r["el"].split()) for r in exam["recording"])
            self.assertTrue(100 <= words <= 140, f"діагностика {n}: {words} слів")
            self.assertEqual({r["voice"] for r in exam["recording"]}, {"m", "f"})
            self.assertEqual(exam["speed"], "slow")
            shapes.append((exam["task"], len(exam["items"]), sum(i["answer"] == "Σωστό" for i in exam["items"]), len(qs["items"]), exam["plays"]))
            self.assertTrue(all(i.get("open") and "answer" not in i for i in qs["items"]))
            lesson = {"date": DIAG[n]["date"], "slot": "pm", "title": "т", "hint": "т", "week": 1, "day": 1, "theme": {"step": 1, "text": "т"}, "parts": DIAG[n]["parts"]}
            with tempfile.TemporaryDirectory() as tmp:
                f = pathlib.Path(tmp) / DIAG[n]["date"] / "pm.json"
                f.parent.mkdir()
                f.write_text(json.dumps(lesson, ensure_ascii=False), "utf-8")
                errors, _, core, _ = check_lesson.check(f, tracks, pods)
            self.assertEqual(errors, [], f"діагностика {n}")
            self.assertLess(core, 10 * 60, "діагностика замість одного треку, не довша за 10 хв")
        self.assertEqual(shapes[0], shapes[1], "обидві діагностики однакової будови")
        self.assertEqual(shapes[0], ("tf", 6, 3, 5, 2))


class Guides(unittest.TestCase):
    """Завдання без усного пояснення користувач не зрозумів (30 грудня 2026)."""

    def errors(self, date, **extra):
        guides = json.loads((ROOT / "sources" / "exam-guides.json").read_text("utf-8"))
        part = {"id": "p1", "type": "exam", "task": "tf", "title": "т", "instruction": "Ακούστε.", "recording": [{"voice": "f", "el": "α", "uk": "а"}],
                "items": [{"el": "α", "answer": "Σωστό"}, {"el": "β", "answer": "Λάθος"}], **extra}
        if part.get("guide"):
            part["guide"] = guides[part["guide"]]
        with tempfile.TemporaryDirectory() as tmp:
            f = pathlib.Path(tmp) / date / "pm.json"
            f.parent.mkdir()
            f.write_text(json.dumps({"date": date, "slot": "pm", "title": "т", "hint": "т", "week": 1, "day": 1, "theme": {}, "parts": [part]}, ensure_ascii=False), "utf-8")
            return [e for e in check_lesson.check(f, {}, {})[0] if "guide" in e]

    def test_guide_required(self):
        self.assertTrue(self.errors("2027-01-07"))
        self.assertTrue(self.errors("2027-01-29", diagnostic=2))
        self.assertTrue(self.errors("2027-03-10", task="match"), "новий вид завдання без пояснення")
        self.assertEqual(self.errors("2027-01-07", guide="tf"), [])

    def test_every_task_has_guide(self):
        guides = json.loads((ROOT / "sources" / "exam-guides.json").read_text("utf-8"))
        for task in check_lesson.EXAM_TASKS:
            self.assertTrue(all(guides[task].get(k) for k in ("how", "play", "again", "answer")), task)
        self.assertEqual(DIAG["2"]["parts"][0]["guide"], guides["tf"])


class AppPieces(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        out = subprocess.run(["node", str(ROOT / "tests" / "edition2.mjs")], check=True, capture_output=True, text=True, cwd=ROOT)
        cls.r = json.loads(out.stdout)

    def test_exam_results_in_progress(self):
        p = self.r["checked"]
        self.assertEqual(p["exam"], [{"part": "p1", "task": "tf", "diagnostic": 1, "items": 3, "heard": 3, "right": 2, "wrong": [1]}])
        # чули лише перше відкрите запитання (reached 0), на нього не відповів
        self.assertEqual(p["open"], [{"part": "p2", "item": 0, "el": "q1", "ok": False}])
        self.assertTrue(all(i["part"] != "p1" for i in p["items"]), "завдання іспиту не стають картками")

    def test_no_results_without_check(self):
        self.assertNotIn("exam", self.r["unchecked"])
        self.assertNotIn("open", self.r["unchecked"])

    def test_keys_hidden_until_heard(self):
        before = self.r["linesBefore"]
        self.assertTrue(all(l["uk"] == "→ …" for l in before[:3]))
        self.assertNotIn("р", [l["uk"] for l in before], "текст запису з перекладом прихований")
        during = self.r["linesDuring"]
        self.assertEqual(during[0]["uk"], "→ Σωστό")
        self.assertEqual(during[1]["uk"], "→ …")
        done = self.r["linesDone"]
        self.assertEqual(done[1]["uk"], "→ Λάθος · w")
        self.assertEqual(done[-1]["el"], "r")

    def test_summary_recovery(self):
        self.assertEqual(self.r["summary"]["recovery"], "так, перепитав")


class Report(unittest.TestCase):
    def test_runs(self):
        walks, talks = report.collect("2027-01-08")
        text = "\n".join(report.load_section(walks, "2027-01-08") + report.exam_section(walks) + report.talk_section(talks))
        self.assertIn("Навантаження карток", text)
        self.assertNotIn("точність:", text.lower())


if __name__ == "__main__":
    unittest.main()
