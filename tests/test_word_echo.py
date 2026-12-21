"""Вивчені слова в інших аудіо (tools/word_echo.py). Запуск: python -m unittest discover tests"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from word_echo import places, sounds_in  # noqa: E402


class Match(unittest.TestCase):
    def test_other_forms_of_the_word(self):
        for el, text in [("η ηλικία", "Τι ηλικίας είστε;"), ("εργάζομαι", "Πού εργάζεστε;"), ("ασχολούμαι", "Με τι ασχολείστε;"),
                         ("παντρεμένος", "Είναι παντρεμένη;"), ("ζω", "Οι γονείς μου ζουν εδώ."), ("η οδός", "στην οδό Λυσίου"),
                         ("ο τόπος γέννησης", "Τόπος γέννησης: Πάτρα")]:
            self.assertTrue(sounds_in(el, text), (el, text))

    def test_speech_recognition_spelling(self):
        self.assertTrue(sounds_in("ανύπαντρος", "Όχι, ανήπαντρος είμαι."))
        self.assertTrue(sounds_in("το επάγγελμα", "Επάνγελμα."))

    def test_different_words(self):
        self.assertFalse(sounds_in("το όνομα", "Πώς ονομάζεστε;"))
        self.assertFalse(sounds_in("ο φίλος", "Η γυναίκα μου."))
        self.assertFalse(sounds_in("ο τόπος γέννησης", "Ο τόπος είναι ωραίος."))


class Places(unittest.TestCase):
    LESSON = {"slot": "am", "parts": [
        {"id": "p1", "type": "words", "items": [{"el": "η ηλικία", "uk": "вік"}]},
        {"id": "p2", "type": "review", "items": [{"el": "η ηλικία", "uk": "вік"}]},
        {"id": "p3", "type": "questions", "items": [{"el": "Πόσων χρονών είστε;", "answer": "Η ηλικία μου είναι…"}]},
        {"id": "p4", "type": "media", "media": {"src": "neohel-a2/cd/1.mp3"}}]}

    def test_cards_do_not_count_tracks_do(self):
        found, missing = places(["η ηλικία"], [self.LESSON], lambda path: "Ηλικία; Τριάντα επτά.")
        self.assertEqual(found["η ηλικία"], ["am p3", "am p4"])
        self.assertEqual(missing, [])

    def test_no_access_to_transcripts(self):
        found, missing = places(["η ηλικία"], [self.LESSON], lambda path: None)
        self.assertEqual(found["η ηλικία"], ["am p3"])
        self.assertEqual(missing, ["neohel-a2/transcripts/1.json"])


if __name__ == "__main__":
    unittest.main()
