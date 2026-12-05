#!/usr/bin/env bash
# Load all missing data, step by step, with timestamps and row counts.
# Output goes to the terminal and to data/logs/load_<timestamp>.log.
# Finishes with "ALL DONE" (or "FAILED at step …").
#
#   scripts/load_data.sh                    # everything, including contracts backfill to 2005
#   SKIP_TENDERS_BACKFILL=1 scripts/load_data.sh
#   SKIP_GRANTS=1 scripts/load_data.sh      # don't re-import grants
#   ONLY_BACKFILL=1 scripts/load_data.sh    # just the contracts backfill + relink
#   GRANTS_CSV="data/…csv" scripts/load_data.sh
set -uo pipefail
cd "$(dirname "$0")/.."

GRANTS_CSV="${GRANTS_CSV:-data/GrantConnect Dashboard 1 (2) Export_Detailed Export_data.csv}"
TENDERS_FROM="${TENDERS_FROM:-2005-01-01}"
mkdir -p data/logs
LOG="data/logs/load_$(date +%Y%m%d_%H%M%S).log"
exec > >(tee -a "$LOG") 2>&1

RS=(uv run rortsnort)
DB=data/rortsnort.sqlite
T0=$(date +%s)
STEP=0
q() { sqlite3 "$DB" "$1" 2>/dev/null; }

counts() {
  echo "    rows: grants=$(q 'select count(*) from grant_awards') (valued=$(q 'select count(total_value) from grant_awards'))" \
       "contracts=$(q 'select count(*) from contracts')" \
       "placed=$(q "select count(*) from award_location where kind='grant'")" \
       "members=$(q "select count(*) from award_member where kind='grant' and phid is not null")" \
       "abr=$(q 'select count(*) from abr_entities') asic=$(q 'select count(*) from asic_companies')" \
       "name_matches=$(q 'select count(*) from name_matches') donor_matches=$(q 'select count(*) from donor_matches')" \
       "officers=$(q 'select count(*) from company_officers') party_officials=$(q 'select count(*) from party_officials')"
}

run() {
  local name="$1"; shift
  STEP=$((STEP + 1))
  local s=$(date +%s)
  echo
  echo "================================================================"
  echo "[$(date '+%H:%M:%S')] STEP $STEP START: $name"
  echo "    \$ $*"
  echo "================================================================"
  if "$@"; then
    echo "[$(date '+%H:%M:%S')] STEP $STEP DONE: $name ($(( $(date +%s) - s ))s)"
    counts
  else
    local rc=$?
    echo "[$(date '+%H:%M:%S')] STEP $STEP FAILED: $name (exit $rc after $(( $(date +%s) - s ))s)"
    echo "FAILED at step $STEP ($name). Log: $LOG"
    exit $rc
  fi
}

echo "Load started $(date). Log: $LOG"
if [[ "${ONLY_BACKFILL:-0}" == "1" ]]; then SKIP_GRANTS=1; fi
echo "Free disk: $(df -h data | awk 'NR==2 {print $4}')"
counts

run "Schema" "${RS[@]}" init-db

if [[ "${SKIP_GRANTS:-0}" == "1" ]]; then
  echo "SKIP_GRANTS=1: keeping existing grant data."
elif [[ -f "$GRANTS_CSV" ]]; then
  run "Grants: clean re-import of GrantConnect detailed export (~600k rows, progress every 5,000)" \
      "${RS[@]}" reimport-grants "$GRANTS_CSV"
else
  echo "Grants CSV not found at '$GRANTS_CSV'; skipping grant import."
fi

if [[ "$(q 'select count(*) from place_electorates')" == "0" || -z "$(q 'select count(*) from place_electorates')" ]]; then
  run "Electoral boundaries + suburb/postcode shares" "${RS[@]}" sync-boundaries
else
  echo "Boundaries already loaded ($(q 'select count(*) from place_electorates') place shares); skipping."
fi

if [[ "${ONLY_BACKFILL:-0}" != "1" ]]; then
run "Party register + party officials seed" "${RS[@]}" sync-parties
run "Election results (AEC Tally Room)" "${RS[@]}" sync-election-results
run "Company officers seed" "${RS[@]}" sync-officers
run "Contracts: incremental update" "${RS[@]}" sync-tenders
run "Link: parliament / electorate / member context" "${RS[@]}" link context
run "ABN bulk extract + ASIC companies (downloads ~1.1 GB)" "${RS[@]}" sync-abr
run "Link: entity names, MP/official name matches, donor matches" "${RS[@]}" link names
run "Link: donor matches" "${RS[@]}" link donors
run "Director research worklists (top 50 grant recipients / donors)" "${RS[@]}" research-worklist --top 50
fi

if [[ "${SKIP_TENDERS_BACKFILL:-0}" != "1" ]]; then
  run "Contracts: backfill from $TENDERS_FROM (long: one line per week of notices)" \
      "${RS[@]}" sync-tenders --since "$TENDERS_FROM" --no-raw
  run "Contracts: ABR records for new suppliers" "${RS[@]}" sync-abr
  run "Link everything again" "${RS[@]}" link all
  run "Research worklists (refresh)" "${RS[@]}" research-worklist --top 50
fi

run "Summary" "${RS[@]}" stats
echo
echo "################################################################"
echo "ALL DONE at $(date '+%H:%M:%S') in $(( ($(date +%s) - T0) / 60 )) min. Log: $LOG"
echo "################################################################"
