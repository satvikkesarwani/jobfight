#!/usr/bin/env bash
# Run the whole JobFight scraping system into the shared sheet (the one the
# mailer reads). Clean tiers only — LinkedIn (ToS-gray) is intentionally excluded
# so the public sheet stays shareable.
#
# Usage:   tools/run_all.sh [lookback_days]      (default 3 = last-3-days window)
set -uo pipefail
cd "$(dirname "$0")/.."

SID="$(cat .jobfight_public_sheet_id 2>/dev/null || true)"
if [ -z "$SID" ]; then
  echo "ERROR: .jobfight_public_sheet_id not found (create the sheet first)."; exit 1
fi
LOOKBACK="${1:-3}"
echo "== JobFight full run -> sheet $SID | lookback ${LOOKBACK}d =="

# MNC-heavy tiers first, then the feed/HTML tiers.
for tier in tier_workday tier_bulk tier1a_remote tier1b_ats tier1c_gov tier2_india; do
  echo ""
  echo "########## $tier ##########"
  python3 -m "pipelines.${tier}.pipeline" --sheet-id "$SID" --lookback-days "$LOOKBACK" 2>&1 \
    | grep -E "postings|kept|\[sheets\]|Done|WARNING pipelines" | tail -8
done

# Mirror the full backend DB into the master sheet (idempotent — no duplicates).
echo ""
echo "########## master sheet sync ##########"
python3 tools/sync_master_sheet.py 2>&1 | grep -E "master|Error" || true

echo ""
echo "== done. NOTE: LinkedIn scraping has been REMOVED (LinkedIn ToS warning)."
echo "   Previously-collected LinkedIn jobs remain in the DB; no new LinkedIn scraping runs."
