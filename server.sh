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
    -h|--help) sed -n '2,14p' "$0"; exit 0 ;;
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

# due <name> <max-age-days>: true if the step has never run, is older than max-age, or --force.
due() {
  [[ $FORCE == 1 ]] && return 0
  local f="$STAMPS/$1"
  [[ ! -f $f ]] && return 0
  [[ -n $(find "$f" -mtime +"$2" 2>/dev/null) ]]
}
stamp() { touch "$STAMPS/$1"; CHANGED=1; }
step() { echo; echo "==> $*"; }

if [[ $SYNC == 1 ]]; then
  free_kb=$(df -k data | awk 'NR==2 {print $4}')
  if (( free_kb < 2000000 )); then
    echo "Warning: only $((free_kb / 1024)) MB free on this disk. Imports may fail." >&2
  fi

  if due parliament 30; then step "Parliaments, members, parties (APH)"; "${RS[@]}" sync-parliament && stamp parliament; fi
  if due boundaries 180; then step "Electoral boundaries (ABS)"; "${RS[@]}" sync-boundaries && stamp boundaries; fi
  if due parties 7; then step "Party register (AEC)"; "${RS[@]}" sync-parties && stamp parties; fi
  if due aec 7; then step "Political donations (AEC Transparency Register)"; "${RS[@]}" sync-aec && stamp aec; fi
  if due state 7 || [[ $NSW == 1 ]]; then
    step "Political donations (state and territory electoral commissions)"
    nsw_flag=(); [[ $NSW == 1 ]] && nsw_flag=(--nsw-crawl)
    "${RS[@]}" sync-state-donations ${nsw_flag[@]+"${nsw_flag[@]}"} && stamp state
  fi
  if due elections 30; then step "Election results (AEC Tally Room)"; "${RS[@]}" sync-election-results && stamp elections; fi
  if due tenders 1; then step "Contracts (AusTender OCDS, incremental)"; "${RS[@]}" sync-tenders && stamp tenders; fi

  shopt -s nullglob
  inbox=(data/inbox/*.csv data/inbox/*.xlsx)
  shopt -u nullglob
  if (( ${#inbox[@]} )); then step "Importing ${#inbox[@]} grant export(s) from data/inbox/"; "${RS[@]}" import-grants && stamp grants; fi

  if [[ $GRANTS_WEB == 1 ]]; then step "Grants (grants.gov.au via browser)"; "${RS[@]}" sync-grants && stamp grants; fi

  if [[ $ABR == 1 ]] && due abr 30; then step "ABN bulk extract + ASIC companies"; "${RS[@]}" sync-abr && stamp abr; fi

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
