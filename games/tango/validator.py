"""
games/tango/validator.py

TANGO (LinkedIn oyunu) - bloklu (dokunulmaz) hucre destekli versiyon.
  - size = [rows, cols]  (kare olmak zorunda degil)
  - blocked_cells: DOKUNULMAZ hucreler (sun/moon konulamaz, bos kalir)
  - her hucre (bloklu olmayan) "sun" ya da "moon"
  - her satir/sutunda (bloklu haric, SERBEST hucreler arasinda) esit sayida
    sun/moon -- bu yuzden her satir/sutunun serbest hucre sayisi CIFT olmali
  - yan yana/alt alta 3 ayni sembol OLAMAZ. Bloklu bir hucre seriyi KESER
    (ornegin sun, blocked, sun, sun gecerlidir: 3 ardisik sun sayilmaz)
  - constraints: bazi komsu (ikisi de serbest) hucre ciftleri arasinda
    "equal"/"opposite" kisiti. Ayni hucre cifti icin en fazla 1 kisit verilebilir.
  - prefilled: bazi serbest hucreler bastan verilmis ipucu
  - puzzle'in tek cozumlu olmasi ZORUNLU DEGIL: kurallari saglayan her cozum kabul edilir

Boyut siniri: her kenar TANGO_MIN_SIDE..TANGO_MAX_SIDE arasinda olmali.
Bilinmeyen anahtar yasaktir (puzzle'a ekstra veri gomerek takimlar arasi gizli
haberlesmeyi engellemek icin): puzzle yalnizca game, size, blocked_cells,
prefilled, constraints anahtarlarini icerebilir; prefilled ogeleri tam olarak
{pos, value}, constraints ogeleri tam olarak {cell1, cell2, type} olmalidir.
"""

from core.validator import BasePuzzleValidator, is_int

TANGO_MIN_SIDE = 2
TANGO_MAX_SIDE = 14
_ALLOWED_KEYS = {"game", "size", "blocked_cells", "prefilled", "constraints"}


def _cell(raw, label):
    """[r, c] -> (r, c); tam sayi degilse ValueError."""
    if not (isinstance(raw, (list, tuple)) and len(raw) == 2 and is_int(raw[0]) and is_int(raw[1])):
        raise ValueError(f"{label}: {raw!r} [satir, sutun] tam sayilari olmali")
    return (raw[0], raw[1])


class TangoValidator(BasePuzzleValidator):
    game_name = "tango"

    def validate_puzzle_shape(self, puzzle: dict) -> tuple[bool, str | None]:
        if puzzle.get("game") != "tango":
            return False, "game alani 'tango' degil"

        extra = set(puzzle) - _ALLOWED_KEYS
        if extra:
            return False, (f"bilinmeyen anahtar(lar): {sorted(map(str, extra))} "
                           "(izinli: game, size, blocked_cells, prefilled, constraints)")

        size = puzzle.get("size")
        if not (isinstance(size, (list, tuple)) and len(size) == 2):
            return False, "size [rows, cols] formatinda olmali"
        rows, cols = size
        if not (is_int(rows) and is_int(cols)):
            return False, "size degerleri tam sayi olmali"
        if not (TANGO_MIN_SIDE <= rows <= TANGO_MAX_SIDE and TANGO_MIN_SIDE <= cols <= TANGO_MAX_SIDE):
            return False, (f"size {rows}x{cols} sinir disi "
                           f"(her kenar {TANGO_MIN_SIDE}..{TANGO_MAX_SIDE} arasinda olmali)")

        raw_blocked = puzzle.get("blocked_cells", [])
        if not isinstance(raw_blocked, list):
            return False, "blocked_cells liste olmali"
        blocked_list = [_cell(c, "blocked_cell") for c in raw_blocked]
        blocked = set(blocked_list)
        if len(blocked) != len(blocked_list):
            return False, "blocked_cells icinde tekrar eden hucre var"
        for (r, c) in blocked:
            if not (0 <= r < rows and 0 <= c < cols):
                return False, f"blocked_cell {(r, c)} grid disinda"

        for r in range(rows):
            free_in_row = cols - sum(1 for c in range(cols) if (r, c) in blocked)
            if free_in_row % 2 != 0:
                return False, f"satir {r}: serbest hucre sayisi ({free_in_row}) tek -- esit dagilim imkansiz"
        for c in range(cols):
            free_in_col = rows - sum(1 for r in range(rows) if (r, c) in blocked)
            if free_in_col % 2 != 0:
                return False, f"sutun {c}: serbest hucre sayisi ({free_in_col}) tek -- esit dagilim imkansiz"

        prefilled = puzzle.get("prefilled", [])
        if not isinstance(prefilled, list):
            return False, "prefilled liste olmali"
        prefilled_positions = set()
        for cell in prefilled:
            if not isinstance(cell, dict) or set(cell) != {"pos", "value"}:
                return False, f"prefilled ogesi tam olarak {{pos, value}} anahtarlarini icermeli: {cell!r}"
            r, c = _cell(cell["pos"], "prefilled pos")
            if not (0 <= r < rows and 0 <= c < cols):
                return False, f"prefilled {cell} grid disinda"
            if (r, c) in blocked:
                return False, f"prefilled {cell} bloklu bir hucrede"
            if cell["value"] not in ("sun", "moon"):
                return False, f"prefilled {cell} value 'sun'/'moon' olmali"
            if (r, c) in prefilled_positions:
                return False, f"prefilled hucre tekrar ediyor: {(r, c)}"
            prefilled_positions.add((r, c))

        constraints = puzzle.get("constraints", [])
        if not isinstance(constraints, list):
            return False, "constraints liste olmali"
        seen_pairs = set()
        for con in constraints:
            if not isinstance(con, dict) or set(con) != {"cell1", "cell2", "type"}:
                return False, f"constraint ogesi tam olarak {{cell1, cell2, type}} anahtarlarini icermeli: {con!r}"
            r1, c1 = _cell(con["cell1"], "constraint cell1")
            r2, c2 = _cell(con["cell2"], "constraint cell2")
            if not (0 <= r1 < rows and 0 <= c1 < cols and 0 <= r2 < rows and 0 <= c2 < cols):
                return False, f"constraint {con} grid disinda"
            if (r1, c1) in blocked or (r2, c2) in blocked:
                return False, f"constraint {con} bloklu bir hucreye degiyor"
            if abs(r1 - r2) + abs(c1 - c2) != 1:
                return False, f"constraint {con} komsu olmayan hucreler arasinda"
            if con["type"] not in ("equal", "opposite"):
                return False, f"constraint {con} type 'equal'/'opposite' olmali"
            pair = frozenset([(r1, c1), (r2, c2)])
            if pair in seen_pairs:
                return False, f"ayni hucre cifti icin birden fazla constraint: {con}"
            seen_pairs.add(pair)

        return True, None

    def canonicalize(self, puzzle: dict) -> dict:
        """Listeleri siralar, constraint hucre ciftlerini (cell1 < cell2) normalize eder:
        liste sirasi/hucre sirasi bilgi tasiyamaz."""
        blocked = sorted([list(c) for c in puzzle.get("blocked_cells", [])])
        prefilled = sorted(
            ({"pos": list(p["pos"]), "value": p["value"]} for p in puzzle.get("prefilled", [])),
            key=lambda p: tuple(p["pos"]),
        )
        cons = []
        for con in puzzle.get("constraints", []):
            a, b = list(con["cell1"]), list(con["cell2"])
            if tuple(a) > tuple(b):
                a, b = b, a
            cons.append({"cell1": a, "cell2": b, "type": con["type"]})
        cons.sort(key=lambda c: (tuple(c["cell1"]), tuple(c["cell2"])))
        return {"game": "tango", "size": [puzzle["size"][0], puzzle["size"][1]],
                "blocked_cells": blocked, "prefilled": prefilled, "constraints": cons}

    def validate_solution(self, puzzle: dict, solution) -> tuple[bool, str | None]:
        if not solution:
            return False, "solution bos"

        rows, cols = puzzle["size"]
        blocked = {tuple(c) for c in puzzle.get("blocked_cells", [])}
        if len(solution) != rows or any(len(row) != cols for row in solution):
            return False, "solution boyutu size ile uyusmuyor"

        for r in range(rows):
            for c in range(cols):
                val = solution[r][c]
                if (r, c) in blocked:
                    if val != "blocked":
                        return False, f"({r},{c}) bloklu ama solution'da '{val}' yaziyor, 'blocked' olmali"
                elif val not in ("sun", "moon"):
                    return False, f"({r},{c}) degeri 'sun'/'moon' degil: {val}"

        for cell in puzzle.get("prefilled", []):
            r, c = cell["pos"]
            if solution[r][c] != cell["value"]:
                return False, f"prefilled ({r},{c})={cell['value']} ile cozum celisiyor"

        for r in range(rows):
            free_in_row = cols - sum(1 for c in range(cols) if (r, c) in blocked)
            suns = sum(1 for c in range(cols) if solution[r][c] == "sun")
            if suns != free_in_row // 2:
                return False, f"satir {r}: {suns} sun, beklenen {free_in_row // 2}"
        for c in range(cols):
            free_in_col = rows - sum(1 for r in range(rows) if (r, c) in blocked)
            suns = sum(1 for r in range(rows) if solution[r][c] == "sun")
            if suns != free_in_col // 2:
                return False, f"sutun {c}: {suns} sun, beklenen {free_in_col // 2}"

        for r in range(rows):
            for c in range(cols - 2):
                if solution[r][c] in ("sun", "moon") and solution[r][c] == solution[r][c + 1] == solution[r][c + 2]:
                    return False, f"satir {r}, sutun {c}-{c+2}: 3 art arda ayni sembol"
        for c in range(cols):
            for r in range(rows - 2):
                if solution[r][c] in ("sun", "moon") and solution[r][c] == solution[r + 1][c] == solution[r + 2][c]:
                    return False, f"sutun {c}, satir {r}-{r+2}: 3 art arda ayni sembol"

        for con in puzzle.get("constraints", []):
            r1, c1 = con["cell1"]
            r2, c2 = con["cell2"]
            v1, v2 = solution[r1][c1], solution[r2][c2]
            if con["type"] == "equal" and v1 != v2:
                return False, f"constraint {con}: '=' ama {v1} != {v2}"
            if con["type"] == "opposite" and v1 == v2:
                return False, f"constraint {con}: 'x' ama {v1} == {v2}"

        return True, None
