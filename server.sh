#!/usr/bin/env bash
# Run whichever importers are due, re-link if anything changed, then start the website and open it.
#
#   ./server.sh                 # sync what's stale, then serve on http://127.0.0.1:8000
#   ./server.sh --no-sync       # just serve
#   ./server.sh --force         # run every importer regardless of age
#   ./server.sh --abr           # also load ABN bulk extract + ASIC companies (~1.5 GB download)
#   ./server.sh --grants-web    # also pull new grants from grants.gov.au via the browser
#   ./server.sh --nsw           # also refresh the NSW disclosure crawl (hours on first run, ~1h weekly after)
#   ./server.sh --admin         # enable review buttons on match pages
#   PORT=8080 ./server.sh
#   STALE_DAYS=2 ./server.sh    # refresh sources older than 2 days (default 5; slower sources wait longer)
#
# Grant exports (GrantConnect dashboard "Detailed Export" .csv, or award list .xlsx/.csv) dropped into
# data/inbox/ are imported automatically.
set -euo pipefail

cd "$(dirname "$0")"
PORT="${PORT:-8000}"
HOST="${HOST:-127.0.0.1}"
SYNC=1 FORCE=0 ABR=0 GRANTS_WEB=0 NSW=0 ADMIN=""
for arg in "$@"; do
  case "$arg" in
    --no-sync) SYNC=0 ;;
    --force) FORCE=1 ;;
    --abr) ABR=1 ;;
    --grants-web) GRANTS_WEB=1 ;;
    --nsw) NSW=1 ;;
    --admin) ADMIN="--admin" ;;
    -h|--help) sed -n '2,15p' "$0"; exit 0 ;;
    *) echo "Unknown option: $arg" >&2; exit 2 ;;
  esac
done

command -v uv >/dev/null || { echo "uv is required: brew install uv" >&2; exit 1; }
uv sync --quiet
RS=(uv run rortsnort)
"${RS[@]}" init-db >/dev/null

STAMPS=data/.stamps
mkdir -p "$STAMPS" data/inbox
CHANGED=0

STALE_DAYS="${STALE_DAYS:-5}"

# due <name> [max-age-days]: true if the step has never run, its last run is older than
# max(max-age, STALE_DAYS) days, or --force.
due() {
  [[ $FORCE == 1 ]] && return 0
  local f="$STAMPS/$1" days="${2:-$STALE_DAYS}"
  (( days < STALE_DAYS )) && days=$STALE_DAYS
  [[ ! -f $f ]] && return 0
  [[ -n $(find "$f" -mmin +$((days * 1440)) 2>/dev/null) ]]
}
step() { echo; echo "==> $*"; }
# run <name> <cmd...>: run an importer and stamp it. A failed run is still stamped (so it isn't
# retried on every launch) but doesn't trigger a re-link; use --force to retry sooner.
run() {
  local name="$1"; shift
  if "$@"; then
    touch "$STAMPS/$name"; CHANGED=1
  else
    echo "Warning: '$name' refresh failed; will retry after $STALE_DAYS days or with --force." >&2
    touch "$STAMPS/$name"
  fi
}

if [[ $SYNC == 1 ]]; then
  free_kb=$(df -k data | awk 'NR==2 {print $4}')
  if (( free_kb < 2000000 )); then
    echo "Warning: only $((free_kb / 1024)) MB free on this disk. Imports may fail." >&2
  fi

  if due parliament 30; then step "Parliaments, members, parties (APH)"; run parliament "${RS[@]}" sync-parliament; fi
  if due boundaries 180; then step "Electoral boundaries (ABS)"; run boundaries "${RS[@]}" sync-boundaries; fi
  if due parties; then step "Party register (AEC)"; run parties "${RS[@]}" sync-parties; fi
  if due aec; then step "Political donations (AEC Transparency Register)"; run aec "${RS[@]}" sync-aec; fi
  if due state || [[ $NSW == 1 ]]; then
    step "Political donations (state and territory electoral commissions)"
    nsw_flag=(); [[ $NSW == 1 ]] && nsw_flag=(--nsw-crawl)
    run state "${RS[@]}" sync-state-donations ${nsw_flag[@]+"${nsw_flag[@]}"}
  fi
  if due elections 30; then step "Election results (AEC Tally Room)"; run elections "${RS[@]}" sync-election-results; fi
  if due tenders; then step "Contracts (AusTender OCDS, incremental)"; run tenders "${RS[@]}" sync-tenders; fi

  shopt -s nullglob
  inbox=(data/inbox/*.csv data/inbox/*.xlsx)
  shopt -u nullglob
  if (( ${#inbox[@]} )); then step "Importing ${#inbox[@]} grant export(s) from data/inbox/"; run grants "${RS[@]}" import-grants; fi

  if [[ $GRANTS_WEB == 1 ]]; then step "Grants (grants.gov.au via browser)"; run grants "${RS[@]}" sync-grants; fi

  if [[ $ABR == 1 ]] && due abr 30; then step "ABN bulk extract + ASIC companies"; run abr "${RS[@]}" sync-abr; fi

  contributions=$("${RS[@]}" public-data-fingerprint)
  linked_contributions=""
  if [[ -f "$STAMPS/public-data" ]]; then linked_contributions=$(<"$STAMPS/public-data"); fi
  if [[ $CHANGED == 1 || ! -f "$STAMPS/link" || "$contributions" != "$linked_contributions" ]]; then
    step "Applying public contributions and rebuilding links"
    "${RS[@]}" link all
    touch "$STAMPS/link"
    printf '%s\n' "$contributions" > "$STAMPS/public-data"
  fi
fi

URL="http://$HOST:$PORT/"
step "Starting website at $URL (Ctrl-C to stop)"
(
  for _ in $(seq 1 60); do
    if curl -fs -o /dev/null "$URL"; then
      if command -v open >/dev/null; then open "$URL"; elif command -v xdg-open >/dev/null; then xdg-open "$URL"; fi
      exit 0
    fi
    sleep 0.5
  done
) &
exec "${RS[@]}" serve --host "$HOST" --port "$PORT" $ADMIN
