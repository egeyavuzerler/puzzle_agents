"""
Bulgular raporundaki (prova) acik kapilarin kalici kaniti:
  - boyut siniri (dev puzzle ile hakemi/rakipleri bogmak)
  - bolge id'si / tip sikiligi (str, negatif, bool, float)
  - ekstra anahtar ile takimlar arasi gizli haberlesme
  - kanonik form (liste sirasi, bolge numaralandirma, kenar yonu)
  - check_submission statik taramasi (yasak import, dosya adi, sinif adi)
"""
import json
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agents_examples.baseline import BaselineGenerator
from arena.check_submission import run_checks
from bank.build_bank import build_bank
from core.registry import _auto_register_defaults, get_validator

_auto_register_defaults()
_YARISMA = ["queens", "tango", "slitherlink"]


def _queens(n=4):
    # satir basina bir bolge: gecerli sekil
    return {"game": "queens", "size": [n, n], "regions": [[r] * n for r in range(n)]}


class QueensSikilik(unittest.TestCase):
    def setUp(self):
        self.v = get_validator("queens")

    def ok(self, p):
        return self.v.validate_puzzle_shape(p)[0]

    def test_gecerli(self):
        self.assertTrue(self.ok(_queens(4)))
        self.assertTrue(self.ok(_queens(16)))

    def test_boyut_siniri(self):
        for n in (3, 17, 501, 3001):
            self.assertFalse(self.ok(_queens(n)), n)

    def test_kare_olmayan_ve_tip(self):
        p = _queens(4); p["size"] = [4, 5]; p["regions"] = [[r] * 5 for r in range(4)]
        self.assertFalse(self.ok(p))
        p = _queens(4); p["size"] = [True, 4]
        self.assertFalse(self.ok(p))
        p = _queens(4); p["size"] = [4.0, 4.0]
        self.assertFalse(self.ok(p))

    def test_bolge_id_tipi_ve_araligi(self):
        for rid in (-1, "a", None, 4, 1.0, True):
            p = _queens(4); p["regions"][0][0] = rid
            self.assertFalse(self.ok(p), rid)

    def test_ekstra_anahtar(self):
        p = _queens(4); p["x_cozum"] = "gizli"
        self.assertFalse(self.ok(p))

    def test_kanonik_numaralandirma(self):
        p = _queens(4); p["regions"] = [[3] * 4, [1] * 4, [0] * 4, [2] * 4]
        c = self.v.canonicalize(p)
        self.assertEqual(c["regions"], [[0] * 4, [1] * 4, [2] * 4, [3] * 4])


class TangoSikilik(unittest.TestCase):
    def setUp(self):
        self.v = get_validator("tango")
        self.base = {"game": "tango", "size": [4, 4], "blocked_cells": [], "prefilled": [], "constraints": []}

    def ok(self, p):
        return self.v.validate_puzzle_shape(p)[0]

    def test_gecerli_ve_dikdortgen(self):
        self.assertTrue(self.ok(self.base))
        self.base["size"] = [2, 6]
        self.assertTrue(self.ok(self.base))

    def test_boyut_siniri(self):
        for size in ([16, 16], [100, 100], [1, 4]):
            p = dict(self.base, size=size)
            self.assertFalse(self.ok(p), size)

    def test_ekstra_anahtarlar(self):
        self.assertFalse(self.ok(dict(self.base, meta={"k": 1})))
        p = dict(self.base, prefilled=[{"pos": [0, 0], "value": "sun", "not": "x"}])
        self.assertFalse(self.ok(p))
        p = dict(self.base, constraints=[{"cell1": [0, 0], "cell2": [0, 1], "type": "equal", "x": 1}])
        self.assertFalse(self.ok(p))

    def test_ayni_cift_iki_kisit(self):
        cons = [{"cell1": [0, 0], "cell2": [0, 1], "type": "equal"},
                {"cell1": [0, 1], "cell2": [0, 0], "type": "opposite"}]
        self.assertFalse(self.ok(dict(self.base, constraints=cons)))

    def test_kanonik_siralama(self):
        p = dict(self.base,
                 prefilled=[{"pos": [3, 3], "value": "moon"}, {"pos": [0, 0], "value": "sun"}],
                 constraints=[{"cell1": [0, 2], "cell2": [0, 1], "type": "equal"},
                              {"cell1": [0, 0], "cell2": [1, 0], "type": "opposite"}])
        c = self.v.canonicalize(p)
        self.assertEqual([x["pos"] for x in c["prefilled"]], [[0, 0], [3, 3]])
        self.assertEqual(c["constraints"][0]["cell1"], [0, 0])
        self.assertEqual(c["constraints"][1], {"cell1": [0, 1], "cell2": [0, 2], "type": "equal"})


class SlitherlinkSikilik(unittest.TestCase):
    def setUp(self):
        self.v = get_validator("slitherlink")

    def puzzle(self, n=2):
        return {"game": "slitherlink", "size": [n, n], "clues": [[None] * n for _ in range(n)]}

    def ok(self, p):
        return self.v.validate_puzzle_shape(p)[0]

    def test_gecerli_ve_sinir(self):
        self.assertTrue(self.ok(self.puzzle(2)))
        self.assertTrue(self.ok(self.puzzle(15)))
        for n in (1, 16, 400):
            self.assertFalse(self.ok(self.puzzle(n)), n)

    def test_ekstra_anahtar_ve_clue_tipi(self):
        self.assertFalse(self.ok(dict(self.puzzle(), solution_hint=[1, 2, 3])))
        p = self.puzzle(); p["clues"][0][0] = True
        self.assertFalse(self.ok(p))
        p = self.puzzle(); p["clues"][0][0] = 2.0
        self.assertFalse(self.ok(p))

    def test_kenar_kanonik(self):
        p = dict(self.puzzle(),
                 required_edges=[[[0, 1], [0, 0]], [[0, 0], [0, 1]]],
                 forbidden_edges=[])
        c = self.v.canonicalize(p)
        self.assertEqual(c["required_edges"], [[[0, 0], [0, 1]]])
        self.assertNotIn("forbidden_edges", c)


class BankKanonikVeBoyut(unittest.TestCase):
    def test_baseline_kanonik_ve_gecerli(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = str(Path(tmp, "b.jsonl"))
            res = build_bank(BaselineGenerator(), 3, out, isolate=False, games=_YARISMA)
            self.assertEqual(res["written"], 9, res)
            for line in Path(out).read_text().splitlines():
                rec = json.loads(line)
                v = get_validator(rec["game"])
                self.assertEqual(rec["puzzle"], v.canonicalize(rec["puzzle"]))

    def test_ekstra_anahtarli_ve_dev_puzzle_havuza_girmez(self):
        class Sinsi(BaselineGenerator):
            def generate(self, game, difficulty, seed=None):
                p, sol = super().generate(game, difficulty, seed)
                p["gizli"] = "cozum"
                return p, sol
        with tempfile.TemporaryDirectory() as tmp:
            res = build_bank(Sinsi(), 2, str(Path(tmp, "b.jsonl")), isolate=False, max_consecutive_failures=2,
                             games=_YARISMA)
            self.assertEqual(res["written"], 0, res)
            self.assertGreater(res["failed_shape"], 0)

    def test_puzzle_json_siniri(self):
        class Dev(BaselineGenerator):
            def generate(self, game, difficulty, seed=None):
                p, sol = super().generate(game, difficulty, seed)
                if game == "queens":
                    return p, [list(x) for x in sol] + [[0] * 200_000]
                return p, sol
        with tempfile.TemporaryDirectory() as tmp:
            res = build_bank(Dev(), 2, str(Path(tmp, "b.jsonl")), isolate=False, max_consecutive_failures=2,
                             games=["queens"])
            self.assertEqual(res["per_game"]["queens"]["ok"], 0, res)


class StatikTarama(unittest.TestCase):
    def _run(self, name, code, cls_gen="MyGenerator", cls_sol="MySolver"):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, name).write_text(textwrap.dedent(code), encoding="utf-8")
            lines = []
            mod = name[:-3]
            report = run_checks(f"{mod}:{cls_gen}", f"{mod}:{cls_sol}", games=["queens"], per_type=1,
                                extra_paths=[tmp], out=lines.append)
            return report, "\n".join(lines)

    GOOD = '''
        from agents_examples.baseline import BaselineGenerator, BaselineSolver
        class MyGenerator(BaselineGenerator): pass
        class MySolver(BaselineSolver): pass
    '''

    def test_iyi_dosya_temiz(self):
        report, text = self._run("takim_iyi.py", self.GOOD)
        self.assertEqual(report["errors"], 0, text)
        self.assertEqual(report["warnings"], 0, text)

    def test_numpy_hata(self):
        report, text = self._run("takim_np.py", "import numpy\n" + textwrap.dedent(self.GOOD))
        self.assertGreaterEqual(report["errors"], 1, text)
        self.assertIn("numpy", text)

    def test_goreli_ve_diger_yerel_modul_hata(self):
        report, text = self._run("takim_yerel.py", "import baska_dosyam\n" + textwrap.dedent(self.GOOD))
        self.assertGreaterEqual(report["errors"], 1, text)

    def test_dosya_adi(self):
        report, text = self._run("takim adi.py", self.GOOD)
        self.assertGreaterEqual(report["errors"], 1, text)
        self.assertIn("dosya adi", text)

    def test_sinif_adi(self):
        code = '''
            from agents_examples.baseline import BaselineGenerator, BaselineSolver
            class Gen(BaselineGenerator): pass
            class Sol(BaselineSolver): pass
        '''
        report, text = self._run("takim_sinif.py", code, "Gen", "Sol")
        self.assertGreaterEqual(report["errors"], 2, text)

    def test_yavas_generator_doluluk_uyarisi(self):
        import arena.check_submission as cs
        eski = cs._REFEREE_GAME_BUDGET_S
        cs._REFEREE_GAME_BUDGET_S = 1e-9      # hakem butcesini minicik yap: her generator "yavas" gorunsun
        try:
            report, text = self._run("takim_yavas.py", self.GOOD)
        finally:
            cs._REFEREE_GAME_BUDGET_S = eski
        self.assertIn("havuz eksik kalir", text)
        self.assertEqual(report["errors"], 0, text)

    def test_yazma_uyarisi(self):
        code = textwrap.dedent(self.GOOD) + "\ndef _w():\n    open('x.txt', 'w').write('a')\n"
        report, text = self._run("takim_yaz.py", code)
        self.assertEqual(report["errors"], 0, text)
        self.assertGreaterEqual(report["warnings"], 1, text)


if __name__ == "__main__":
    unittest.main()
