"""
arena/run_tournament.py yarisma gunu ozellikleri: --games kisitlamasi, --workers (paralel solver),
--prebuilt-banks (generator'i hakem process'inde import etmeden hazir havuz), olcek tahmini.
"""
import sys
import tempfile
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from arena.run_tournament import estimate_worst_case, parse_team_spec, run_tournament

SPEC = "{}:agents_examples.baseline:BaselineGenerator:BaselineSolver"


def _teams(names, **kw):
    return [parse_team_spec(SPEC.format(n), sandbox="local", **kw) for n in names]


def _close(teams):
    for t in teams:
        if hasattr(t["solver"], "close"):
            t["solver"].close()


class TournamentFlowTest(unittest.TestCase):
    def test_games_kisitlamasi_ve_paralel(self):
        teams = _teams(["a", "b"])
        try:
            with tempfile.TemporaryDirectory() as tmp:
                res = run_tournament(teams, 2, tmp, 5.0, 8.0, 1024, 60, games=["queens"], workers=2)
        finally:
            _close(teams)
        self.assertEqual(res["teams"], ["a", "b"])
        # yalnizca queens oynandi: her mac ozetinde sadece queens var
        for g in ("a", "b"):
            for s in ("a", "b"):
                self.assertEqual(set(res["full_results"][g][s]["per_game"]), {"queens"})
        # referans solver referans havuzunu cozer -> generator skoru 0, solver skoru 1
        self.assertAlmostEqual(res["solver_scores"]["a"], 1.0, places=3)
        self.assertAlmostEqual(res["generator_scores"]["a"], 0.0, places=3)

    def test_hazir_havuz_generator_import_edilmez(self):
        from bank.build_bank import build_bank
        from agents_examples.baseline import BaselineGenerator
        with tempfile.TemporaryDirectory() as tmp:
            build_bank(BaselineGenerator(), 2, str(Path(tmp, "a_bank.jsonl")), games=["queens"], isolate=False)
            # b'nin havuzu hic yok -> bos sayilir, a'nin solver'i b'yi cezalandirmaz, b'nin generator'i tam ceza yer
            teams = _teams(["a", "b"], load_generator=False)
            try:
                self.assertTrue(all(t["generator"] is None for t in teams))
                res = run_tournament(teams, 2, tmp, 5.0, 8.0, 1024, 60, games=["queens"],
                                     workers=2, prebuilt_banks=True)
            finally:
                _close(teams)
        self.assertAlmostEqual(res["generator_scores"]["b"], 0.0, places=3)   # bos havuz: tum puzzle "cozuldu" sayilir
        self.assertAlmostEqual(res["solver_scores"]["a"], 1.0, places=3)

    def test_bilinmeyen_oyun(self):
        teams = _teams(["a"])
        try:
            with tempfile.TemporaryDirectory() as tmp:
                with self.assertRaises(ValueError):
                    run_tournament(teams, 1, tmp, 5.0, 8.0, 1024, 60, games=["yok_boyle_oyun"])
        finally:
            _close(teams)

    @unittest.skipUnless(sys.platform.startswith("linux"), "ad-hoc modul fork gerektirir")
    def test_solver_skoru_kendi_havuzunu_saymaz(self):
        from agents_examples.baseline import BaselineGenerator, BaselineSolver
        from core.base import SolveResult

        class Gen4(BaselineGenerator):          # hep 4x4 (satir-bolgeli) Queens uretir
            def generate(self, game, difficulty, seed=None):
                if game == "queens":
                    return ({"game": "queens", "size": [4, 4], "regions": [[r] * 4 for r in range(4)]},
                            [[0, 1], [1, 3], [2, 0], [3, 2]])
                return super().generate(game, difficulty, seed)

        class Only4(BaselineSolver):            # yalnizca 4x4'u cozer
            def solve(self, puzzle, time_limit_s=30.0):
                if puzzle["size"][0] == 4:
                    return super().solve(puzzle, time_limit_s)
                return SolveResult(solved=False, error="sadece 4x4")

        mod = types.ModuleType("fake_takimlar")
        mod.Gen4, mod.Only4 = Gen4, Only4
        mod.Base_G, mod.Base_S = BaselineGenerator, BaselineSolver
        sys.modules["fake_takimlar"] = mod
        try:
            teams = [parse_team_spec("x:fake_takimlar:Gen4:Only4"),
                     parse_team_spec("y:fake_takimlar:Base_G:Base_S")]
            with tempfile.TemporaryDirectory() as tmp:
                res = run_tournament(teams, 1, tmp, 5.0, 8.0, 1024, 60, games=["queens"])
        finally:
            sys.modules.pop("fake_takimlar", None)
        # x'in solver'i kendi (4x4) havuzunda 1.0, y'nin (10x10) havuzunda 0.0 -> kendi havuzu sayilmazsa 0.0
        self.assertAlmostEqual(res["solver_scores"]["x"], 0.0, places=3)
        self.assertAlmostEqual(res["solver_scores"]["y"], 1.0, places=3)

    def test_submission_dir_takim_basina(self):
        team = parse_team_spec("takimx:agents_examples.baseline:BaselineGenerator:BaselineSolver",
                               sandbox="docker", submission_dir="submissions/{team}", load_generator=False)
        self.assertEqual(team["solver"].submission_dir, "submissions/takimx")

    def test_havuz_zaman_butcesi(self):
        teams = _teams(["a", "b"])
        try:
            with tempfile.TemporaryDirectory() as tmp:
                res = run_tournament(teams, 2, tmp, 5.0, 8.0, 1024, 60, games=["queens"], pool_time_budget_s=0.0)
        finally:
            _close(teams)
        m = res["full_results"]["a"]["b"]["per_game"]["queens"]
        self.assertGreaterEqual(m["budget_skipped"], m["total"] - 1)  # butce 0: en fazla ilk puzzle calisir
        self.assertLessEqual(res["solver_scores"]["a"], 0.5)

    def test_uretim_butcesi_deneme_arasinda(self):
        import time
        from bank.build_bank import build_bank
        from core.base import BaseGeneratorAgent

        class Yavas(BaseGeneratorAgent):
            def generate(self, game, difficulty, seed=None):
                time.sleep(0.3)
                raise RuntimeError("hep hata")

        with tempfile.TemporaryDirectory() as tmp:
            t0 = time.time()
            build_bank(Yavas(), 1, str(Path(tmp, "x.jsonl")), games=["queens"], isolate=False,
                       game_time_budget_s=0.5, max_consecutive_failures=1000)
            self.assertLess(time.time() - t0, 3.0)  # butcesiz: 20 deneme x 0.3 sn x puzzle sayisi

    def test_art_arda_hata_kesmesi(self):
        from arena.run_match import run_match
        with tempfile.TemporaryDirectory() as tmp:
            from bank.build_bank import build_bank
            from agents_examples.baseline import BaselineGenerator
            bank = str(Path(tmp, "b.jsonl"))
            build_bank(BaselineGenerator(), 3, bank, games=["queens"], isolate=False)
            from arena.sandboxed_solver import SandboxedSolver
            s = SandboxedSolver("agents_examples.evil_solvers:CrashingSolver", mode="local")
            try:
                m = run_match(s, bank, 5.0, 8.0, max_consecutive_errors=2)
            finally:
                s.close()
        g = m["per_game"]["queens"]
        self.assertEqual(g["budget_skipped"], g["total"] - 2)

    def test_art_arda_hata_sayaci_oyun_basina(self):
        from arena.run_match import run_match
        from bank.build_bank import build_bank
        from agents_examples.baseline import BaselineGenerator
        from arena.sandboxed_solver import SandboxedSolver
        with tempfile.TemporaryDirectory() as tmp:
            bank = str(Path(tmp, "b.jsonl"))
            build_bank(BaselineGenerator(), 4, bank, games=["queens", "tango"], isolate=False)
            s = SandboxedSolver("agents_examples.evil_solvers:CrashingSolver", mode="local")
            try:
                m = run_match(s, bank, 5.0, 8.0, max_consecutive_errors=2)
            finally:
                s.close()
        for g in ("queens", "tango"):   # her oyunda ilk 2 puzzle calisir, kalani atlanir (sayac oyun basina)
            self.assertEqual(m["per_game"][g]["budget_skipped"], m["per_game"][g]["total"] - 2)

    def test_tahmin(self):
        solves, secs = estimate_worst_case(15, 10, 3, 12.0, workers=4)
        self.assertEqual(solves, 15 * 15 * 10 * 3)
        self.assertAlmostEqual(secs, solves * 12.0 / 4)


if __name__ == "__main__":
    unittest.main()
