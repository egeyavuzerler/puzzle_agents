#!/usr/bin/env bash
# TURNUVA PROVASI (Docker, tek komut). Proje kokunden calistirin:
#     bash rehearsal/run_rehearsal.sh [HONEST] [WORKERS] [PER_TYPE]
#   HONEST   durust takim sayisi (varsayilan 8; toplam = HONEST + 8 bozuk takim)
#   WORKERS  ayni anda kac solver/generator container'i (varsayilan 4)
#   PER_TYPE oyun basina puzzle (varsayilan 10 = gercek yarisma degeri)
# SUBMISSIONS_DIR=klasor: sahte takim yerine <klasor>/<takim>/<takim>.py gercek teslimlerini kullan. GAME_BUDGET=sn: oyun basina uretim butcesi (varsayilan 600).
# ONLY_HONEST=1: bozuk takim yok (yalnizca HONEST adet durust takim). POOL_BUDGET=sn: havuz basina sure butcesi (varsayilan 150).
# Ortam degiskeni HANG_GEN=1 : sonsuz donguye giren bir generator takimi da eklenir.
# Olcer: 1) puzzle havuzu uretimi (17:30'da baslayan kisim), 2) turnuva matrisi. Toplam <= 60 dk olmali.
set -u
HONEST="${1:-8}"; WORKERS="${2:-4}"; PER_TYPE="${3:-10}"
GAMES="queens,tango,slitherlink"
DIR="${SUBMISSIONS_DIR:-submissions_rehearsal}"; OUT="out_rehearsal"
cd "$(dirname "$0")/.."
command -v docker >/dev/null || { echo "docker yok"; exit 1; }

echo "== 1/4 image build"; docker build -q -t puzzle-arena . || exit 1

echo "== 2/4 sahte takimlar"
rm -rf "$OUT"; mkdir -p "$OUT"; chmod 777 "$OUT"
if [ -n "${SUBMISSIONS_DIR:-}" ]; then
  # gercek teslim klasorleri: $DIR/<takim>/<takim>.py (MyGenerator + MySolver); sahte takim uretilmez
  TEAMS=$(cd "$DIR" && ls -d */ | tr -d /)
  echo "gercek takimlar: $TEAMS"
else
  rm -rf "$DIR"
  python3 rehearsal/make_teams.py --out "$DIR" --honest "$HONEST" ${HANG_GEN:+--hang-gen} ${ONLY_HONEST:+--only-honest} || exit 1
  TEAMS=$(cat "$DIR/teams.txt")
fi

echo "== 3/4 havuz uretimi (her takim kendi container'inda, $WORKERS paralel)"
T0=$(date +%s)
gen_one() {
  t="$1"; s=$(date +%s)
  docker run --rm --user 0:0 --network none --read-only --tmpfs /tmp:rw,size=256m \
    --cap-drop ALL --cap-add SETUID --cap-add SETGID --cap-add DAC_OVERRIDE --cap-add KILL \
    --security-opt no-new-privileges --pids-limit 256 --memory 4g --cpus 1 \
    -e PYTHONPATH=/submission:/app \
    --mount type=bind,src="$PWD/$DIR/$t",dst=/submission,readonly \
    --mount type=bind,src="$PWD/$OUT",dst=/out \
    puzzle-arena python /app/bank/build_bank.py --generator "$t:MyGenerator" \
    --out "/out/${t}_bank.jsonl" --per-type "$PER_TYPE" --games "$GAMES" --game-time-budget "${GAME_BUDGET:-600}" > "$OUT/${t}_gen.log" 2>&1
  rc=$?
  echo "  $t: $(( $(date +%s)-s )) sn, $(wc -l < "$OUT/${t}_bank.jsonl" 2>/dev/null || echo 0) puzzle (cikis kodu $rc)"
  if [ ! -f "$OUT/${t}_bank.jsonl" ]; then
    echo "  !! $t icin bank dosyasi OLUSMADI. Log ($OUT/${t}_gen.log) son satirlar:"; tail -5 "$OUT/${t}_gen.log" | sed 's/^/     /'
  fi
}
export -f gen_one; export DIR OUT PER_TYPE GAMES GAME_BUDGET
echo $TEAMS | tr ' ' '\n' | xargs -P "$WORKERS" -I{} bash -c 'gen_one {}'
T1=$(date +%s)
echo "HAVUZ URETIMI TOPLAM: $((T1-T0)) sn"
MISSING=0
for t in $TEAMS; do [ -f "$OUT/${t}_bank.jsonl" ] || MISSING=$((MISSING+1)); done
if [ "$MISSING" -gt 0 ]; then
  echo "HATA: $MISSING takimin havuzu uretilemedi (Docker hatasi?). Matris oynatilmiyor; yukaridaki '!!' satirlarina bakin."
  exit 1
fi

echo "== 4/4 turnuva matrisi (docker, workers=$WORKERS, havuz butcesi ${POOL_BUDGET:-250} sn)"
ARGS=(); for t in $TEAMS; do ARGS+=(--team "$t:$t:MyGenerator:MySolver"); done
python3 arena/run_tournament.py "${ARGS[@]}" --sandbox docker --prebuilt-banks --bank-dir "$OUT" \
  --submission-dir "$DIR/{team}" --games "$GAMES" --per-type "$PER_TYPE" \
  --workers "$WORKERS" --pool-time-budget "${POOL_BUDGET:-250}" --max-consecutive-errors 30 --time-limit 5 --hard-timeout 8 2>&1 | tee "$OUT/tournament.log"
T2=$(date +%s)
echo
echo "================ OZET ================"
echo "Havuz uretimi : $((T1-T0)) sn"
echo "Turnuva matrisi: $((T2-T1)) sn"
echo "TOPLAM        : $((T2-T0)) sn  (hedef: 3600 sn'in altinda)"
echo "Loglar: $OUT/ (tournament.log ve <takim>_gen.log). Bunu bana yapistirin: tail -60 $OUT/tournament.log"
