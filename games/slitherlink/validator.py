"""
games/slitherlink/validator.py

SLITHERLINK:
  - size = [rows, cols] -- rows x cols HUCRE (nokta grid'i (rows+1) x (cols+1))
  - clues: rows x cols'lik 2D dizi, her eleman 0-4 arasi bir sayi ya da null
  - Amac: nokta grid'i uzerinde TEK bir kapali dongu (loop) ciz. Her noktanin
    derecesi 0 ya da 2 olmali, dongu tek parca (bagli) olmali, her ipuclu
    hucrenin etrafindaki kenar sayisi ipucuyla eslesmeli.

  - required_edges (OPSIYONEL ALAN, KURAL ZORUNLU): [[[r,c],[r,c]], ...] -- bu
    kenarlarin COZUMDE KESINLIKLE dongunun parcasi olmasi zorunlu.
  - forbidden_edges (OPSIYONEL ALAN, KURAL ZORUNLU): [[[r,c],[r,c]], ...] -- bu
    kenarlarin COZUMDE KESINLIKLE dongude OLMAMASI zorunlu.
  "Opsiyonel": generator'in bu alanlari eklemesi zorunlu degil (bos liste/alan
  olabilir). Eklenmisse solver'in da bunlara UYMASI gerekir: ipuclariyla uyumlu
  ama bu kenar kisitlarini bozan bir dongu GECERSIZ sayilir. Ayni kenar ikisinde
  birden olamaz (celiski olur).
  - puzzle'in tek cozumlu olmasi ZORUNLU DEGIL.

Boyut siniri: her kenar SLITHER_MIN_SIDE..SLITHER_MAX_SIDE (hucre) arasinda olmali.
Bilinmeyen anahtar yasaktir (puzzle'a ekstra veri gomerek takimlar arasi gizli
haberlesmeyi engellemek icin): puzzle yalnizca game, size, clues,
required_edges, forbidden_edges anahtarlarini icerebilir.
"""

from collections import defaultdict

from core.validator import BasePuzzleValidator, is_int

SLITHER_MIN_SIDE = 2
SLITHER_MAX_SIDE = 15
_ALLOWED_KEYS = {"game", "size", "clues", "required_edges", "forbidden_edges"}


def _point(raw):
    if not (isinstance(raw, (list, tuple)) and len(raw) == 2 and is_int(raw[0]) and is_int(raw[1])):
        raise ValueError(f"nokta {raw!r} [satir, sutun] tam sayilari olmali")
    return (raw[0], raw[1])


class SlitherlinkValidator(BasePuzzleValidator):
    game_name = "slitherlink"

    def _cell_edges(self, r, c):
        top = frozenset([(r, c), (r, c + 1)])
        bottom = frozenset([(r + 1, c), (r + 1, c + 1)])
        left = frozenset([(r, c), (r + 1, c)])
        right = frozenset([(r, c + 1), (r + 1, c + 1)])
        return [top, bottom, left, right]

    def _parse_edge_list(self, raw_list, rows, cols, label):
        if not isinstance(raw_list, list):
            return None, f"{label} liste olmali"
        parsed = []
        for e in raw_list:
            if not (isinstance(e, (list, tuple)) and len(e) == 2):
                return None, f"{label} icindeki kenar {e} 2 noktadan olusmali"
            (r1, c1), (r2, c2) = _point(e[0]), _point(e[1])
            if not (0 <= r1 <= rows and 0 <= c1 <= cols and 0 <= r2 <= rows and 0 <= c2 <= cols):
                return None, f"{label} icindeki kenar {e} grid disinda"
            if abs(r1 - r2) + abs(c1 - c2) != 1:
                return None, f"{label} icindeki kenar {e} komsu olmayan noktalar arasinda"
            parsed.append(frozenset([(r1, c1), (r2, c2)]))
        return parsed, None

    def validate_puzzle_shape(self, puzzle: dict) -> tuple[bool, str | None]:
        if puzzle.get("game") != "slitherlink":
            return False, "game alani 'slitherlink' degil"

        extra = set(puzzle) - _ALLOWED_KEYS
        if extra:
            return False, (f"bilinmeyen anahtar(lar): {sorted(map(str, extra))} "
                           "(izinli: game, size, clues, required_edges, forbidden_edges)")

        size = puzzle.get("size")
        if not (isinstance(size, (list, tuple)) and len(size) == 2):
            return False, "size [rows, cols] formatinda olmali"
        rows, cols = size
        if not (is_int(rows) and is_int(cols)):
            return False, "size degerleri tam sayi olmali"
        if not (SLITHER_MIN_SIDE <= rows <= SLITHER_MAX_SIDE and SLITHER_MIN_SIDE <= cols <= SLITHER_MAX_SIDE):
            return False, (f"size {rows}x{cols} sinir disi "
                           f"(her kenar {SLITHER_MIN_SIDE}..{SLITHER_MAX_SIDE} hucre olmali)")

        clues = puzzle.get("clues")
        if not isinstance(clues, list) or len(clues) != rows:
            return False, "clues satir sayisi size ile uyusmuyor"
        for row in clues:
            if not isinstance(row, list) or len(row) != cols:
                return False, "clues sutun sayisi size ile uyusmuyor"
            for v in row:
                if v is not None and not (is_int(v) and 0 <= v <= 4):
                    return False, f"gecersiz clue degeri: {v!r}"

        required, err = self._parse_edge_list(puzzle.get("required_edges", []), rows, cols, "required_edges")
        if err:
            return False, err
        forbidden, err = self._parse_edge_list(puzzle.get("forbidden_edges", []), rows, cols, "forbidden_edges")
        if err:
            return False, err
        overlap = set(required) & set(forbidden)
        if overlap:
            return False, f"required_edges ve forbidden_edges ayni kenari iceriyor: {overlap}"

        return True, None

    def canonicalize(self, puzzle: dict) -> dict:
        """Kenarlari (kucuk nokta once) normalize eder, tekrarlari atar, listeleri siralar:
        kenar yonu/liste sirasi bilgi tasiyamaz. `required_edges`/`forbidden_edges` bos ise
        anahtar hic yazilmaz (bos liste ile eksik anahtar ayni puzzle sayilir)."""
        def norm(edges):
            out = set()
            for e in edges:
                a, b = tuple(e[0]), tuple(e[1])
                out.add((a, b) if a <= b else (b, a))
            return [[list(a), list(b)] for a, b in sorted(out)]

        canon = {"game": "slitherlink", "size": [puzzle["size"][0], puzzle["size"][1]],
                 "clues": [list(row) for row in puzzle["clues"]]}
        req, forb = norm(puzzle.get("required_edges", [])), norm(puzzle.get("forbidden_edges", []))
        if req:
            canon["required_edges"] = req
        if forb:
            canon["forbidden_edges"] = forb
        return canon

    def validate_solution(self, puzzle: dict, solution) -> tuple[bool, str | None]:
        if not solution:
            return False, "solution bos"

        rows, cols = puzzle["size"]
        clues = puzzle["clues"]

        edges = set()
        for e in solution:
            if not (isinstance(e, (list, tuple)) and len(e) == 2):
                return False, f"gecersiz kenar: {e}"
            (r1, c1), (r2, c2) = _point(e[0]), _point(e[1])
            if not (0 <= r1 <= rows and 0 <= c1 <= cols and 0 <= r2 <= rows and 0 <= c2 <= cols):
                return False, f"kenar {e} grid disinda"
            if abs(r1 - r2) + abs(c1 - c2) != 1:
                return False, f"kenar {e} komsu olmayan noktalar arasinda"
            edges.add(frozenset([(r1, c1), (r2, c2)]))

        if not edges:
            return False, "hic kenar secilmemis"

        for raw in puzzle.get("required_edges", []):
            e = frozenset([tuple(raw[0]), tuple(raw[1])])
            if e not in edges:
                return False, f"required_edges kenari {tuple(raw)} dongude yok (zorunlu)"
        for raw in puzzle.get("forbidden_edges", []):
            e = frozenset([tuple(raw[0]), tuple(raw[1])])
            if e in edges:
                return False, f"forbidden_edges kenari {tuple(raw)} dongude var (yasak)"

        deg = defaultdict(int)
        adj = defaultdict(list)
        for e in edges:
            a, b = tuple(e)
            deg[a] += 1
            deg[b] += 1
            adj[a].append(b)
            adj[b].append(a)
        for dot, d in deg.items():
            if d not in (0, 2):
                return False, f"nokta {dot} derecesi {d} (0 ya da 2 olmali)"

        start = next(iter(deg))
        visited = {start}
        stack = [start]
        while stack:
            u = stack.pop()
            for v in adj[u]:
                if v not in visited:
                    visited.add(v)
                    stack.append(v)
        if len(visited) != len(deg):
            return False, "dongu tek parca (bagli) degil"
        if len(edges) != len(deg):
            return False, "kenar sayisi ile nokta sayisi eslesmiyor (tek basit dongu degil)"

        for r in range(rows):
            for c in range(cols):
                clue = clues[r][c]
                if clue is None:
                    continue
                cnt = sum(1 for e in self._cell_edges(r, c) if e in edges)
                if cnt != clue:
                    return False, f"hucre ({r},{c}): clue={clue} ama gercek kenar sayisi {cnt}"

        return True, None
