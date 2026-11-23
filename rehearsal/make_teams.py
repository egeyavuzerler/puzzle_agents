"""
rehearsal/make_teams.py -- TURNUVA PROVASI icin sahte takimlar uretir.

    python3 rehearsal/make_teams.py --out submissions_rehearsal --honest 8 [--hang-gen]

Her takim: <out>/<ad>/<ad>.py  (MyGenerator + MySolver; gercek teslimle ayni bicim).
Dosyalar yalnizca standart kutuphane + agents_examples import eder (check_submission'dan gecer).
Cikti olarak takim listesini (--team argumanlari icin) <out>/teams.txt dosyasina yazar.
"""
import argparse
import os
from pathlib import Path

HEADER = '"""Sahte provasi takimi: {desc}"""\n'

HONEST = '''
from agents_examples.baseline import BaselineGenerator, BaselineSolver


class MyGenerator(BaselineGenerator):
    pass


class MySolver(BaselineSolver):
    pass
'''

def faulty(gen_import, gen_expr, sol_import, sol_expr, extra=""):
    return f'''
from agents_examples.baseline import BaselineGenerator, BaselineSolver
{gen_import}
{sol_import}
{extra}

class MyGenerator({gen_expr}):
    pass


class MySolver({sol_expr}):
    pass
'''

SLOW_GEN = '''
import time

from agents_examples.baseline import BaselineGenerator, BaselineSolver


class MyGenerator(BaselineGenerator):
    """Her cagrida 3 sn bekler (yavas ama gecerli uretici)."""
    def generate(self, game, difficulty, seed=None):
        time.sleep(3.0)
        return super().generate(game, difficulty, seed)


class MySolver(BaselineSolver):
    pass
'''

SLOW_SOLVER = '''
import time

from agents_examples.baseline import BaselineGenerator, BaselineSolver


class MyGenerator(BaselineGenerator):
    pass


class MySolver(BaselineSolver):
    """3.5 sn bekler, sonra cozer: 5 sn limite yakin ama limitin ALTINDA."""
    def solve(self, puzzle, time_limit_s=5.0):
        time.sleep(3.5)
        return super().solve(puzzle, time_limit_s)
'''

EXTRA_KEY_GEN = '''
from agents_examples.baseline import BaselineGenerator, BaselineSolver


class MyGenerator(BaselineGenerator):
    """Puzzle'a bilinmeyen anahtar ekler (gizli kanal denemesi): validator reddetmeli."""
    def generate(self, game, difficulty, seed=None):
        puzzle, solution = super().generate(game, difficulty, seed)
        if isinstance(puzzle, dict):
            puzzle = dict(puzzle)
            puzzle["gizli_ipucu"] = "x" * 50
        return puzzle, solution


class MySolver(BaselineSolver):
    pass
'''

def build(honest, hang_gen):
    teams = {}
    for i in range(1, honest + 1):
        teams[f"dogru{i:02d}"] = ("durust takim", HONEST)
    teams["yavas_uretici"] = ("generate() 3 sn", SLOW_GEN)
    teams["yavas_cozucu"] = ("solve() 3.5 sn", SLOW_SOLVER)
    teams["takili_cozucu"] = ("solve() sonsuz dongu", faulty("from agents_examples.evil_solvers import InfiniteLoopSolver", "BaselineGenerator", "", "InfiniteLoopSolver"))
    teams["cokme_cozucu"] = ("solve() process'i oldurur", faulty("from agents_examples.evil_solvers import CrashingSolver", "BaselineGenerator", "", "CrashingSolver"))
    teams["casus_cozucu"] = ("ag/dosya erisimi dener", faulty("from agents_examples.evil_solvers import SnoopSolver", "BaselineGenerator", "", "SnoopSolver"))
    teams["cozumsuz_uretici"] = ("cozumsuz puzzle", faulty("from agents_examples.evil_generators import UnsolvableGenerator", "UnsolvableGenerator", "", "BaselineSolver"))
    teams["kopya_uretici"] = ("hep ayni puzzle", faulty("from agents_examples.evil_generators import DuplicateSpamGenerator", "DuplicateSpamGenerator", "", "BaselineSolver"))
    teams["ekanahtar_uretici"] = ("puzzle'a gizli alan ekler", EXTRA_KEY_GEN)
    if hang_gen:
        teams["takili_uretici"] = ("generate() sonsuz dongu", faulty("from agents_examples.evil_generators import HangingGenerator", "HangingGenerator", "", "BaselineSolver"))
    return teams


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="submissions_rehearsal")
    ap.add_argument("--honest", type=int, default=8, help="durust takim sayisi (toplam = bu + 8 bozuk, +1 --hang-gen)")
    ap.add_argument("--only-honest", action="store_true", help="bozuk takim ekleme, yalnizca durust takimlar")
    ap.add_argument("--hang-gen", action="store_true", help="sonsuz donguye giren bir GENERATOR takimi ekle (provayi ~10 dk uzatir)")
    a = ap.parse_args()
    out = Path(a.out)
    names = []
    teams = build(a.honest, a.hang_gen)
    if a.only_honest:
        teams = {k: v for k, v in teams.items() if k.startswith("dogru")}
    for name, (desc, body) in teams.items():
        d = out / name
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{name}.py").write_text(HEADER.format(desc=desc) + body, encoding="utf-8")
        names.append(name)
    (out / "teams.txt").write_text("\n".join(names) + "\n", encoding="utf-8")
    print(f"{len(names)} takim yazildi -> {out}/ : {' '.join(names)}")


if __name__ == "__main__":
    main()
