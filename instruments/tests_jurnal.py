"""Lab 7, task 4: the logging settings. One file per level, verbose; WARNING and above in the terminal, simple.

    python manage.py test instruments.tests_jurnal
"""
import logging
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

from .jurnal import DoarNivelul

NIVELURI = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class JurnalTest(SimpleTestCase):
    def test_formatele(self):
        verbose = settings.LOGGING["formatters"]["verbose"]["format"]
        for camp in ("{levelname}", "{asctime}", "{module}", "{funcName}", "{lineno:d}", "{process:d}", "{message}"):
            self.assertIn(camp, verbose)
        self.assertEqual(settings.LOGGING["formatters"]["simple"]["format"], "{levelname} {message}")

    def test_consola_de_la_warning_in_format_simplu(self):
        consola = settings.LOGGING["handlers"]["consola"]
        self.assertEqual((consola["level"], consola["formatter"]), ("WARNING", "simple"))

    def test_un_fisier_pe_nivel(self):
        for nivel in NIVELURI:
            fisier = settings.LOGGING["handlers"][f"fisier_{nivel.lower()}"]
            self.assertEqual(Path(fisier["filename"]).name, f"{nivel.lower()}.log")
            self.assertEqual((fisier["level"], fisier["formatter"]), (nivel, "verbose"))

    def test_filtrul_lasa_doar_nivelul_lui(self):
        filtru = DoarNivelul("ERROR")
        inregistrare = lambda nivel: logging.LogRecord("x", nivel, __file__, 1, "m", None, None)  # noqa: E731
        self.assertTrue(filtru.filter(inregistrare(logging.ERROR)))
        self.assertFalse(filtru.filter(inregistrare(logging.WARNING)))
        self.assertFalse(filtru.filter(inregistrare(logging.CRITICAL)))  # it has its own file

    def test_fiecare_mesaj_ajunge_doar_in_fisierul_lui(self):
        dosar = Path(settings.DOSAR_LOGURI)
        self.assertEqual(dosar.name, "teste")  # the tests write apart from the site's own logs
        inainte = {n: (dosar / f"{n.lower()}.log").read_text(encoding="utf-8") if (dosar / f"{n.lower()}.log").exists() else ""
                   for n in NIVELURI}
        jurnal = logging.getLogger("instruments.tests_jurnal")  # a child of "instruments": its handlers take it
        for nivel in NIVELURI:
            jurnal.log(logging.getLevelNamesMapping()[nivel], "proba %s", nivel)
        for nivel in NIVELURI:
            nou = (dosar / f"{nivel.lower()}.log").read_text(encoding="utf-8")[len(inainte[nivel]):]
            self.assertIn(f"proba {nivel}", nou)
            self.assertIn("test_fiecare_mesaj_ajunge_doar_in_fisierul_lui()", nou)  # the function's name
            self.assertRegex(nou, r"line \d+ process \d+")  # its line and the process
            alte = [n for n in NIVELURI if n != nivel]
            for alt in alte:
                self.assertNotIn(f"proba {alt}", nou)
