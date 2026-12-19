#!/bin/sh
# N1 static checks for 12-15 findings 6, 9, 14, 15, 16 on a snapshot. Usage: sh p04_static.sh SNAPSHOT_DIR
cd "$1"
echo "F6 email-like strings outside data/ and docs/notes/ (expect none):"
grep -rnE '[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}' --include='*.py' --include='*.md' --include='*.json' . \
  | grep -vE '^\./(data|docs/notes)/|^\./pipeline/[a-z_0-9]+\.json:' | grep -vE 'noreply|example\.' || echo "  none"
echo "F9 evaluate(): scores written before the stamp (line numbers, scores first):"
grep -nE 'dump_atomic\((pairs|stamp)' pipeline/web_pairs.py
echo "F9 json.dump straight into open(...) in pipeline/*.py (not atomic), by file:"
grep -cE 'json\.dump\([^)]*open\(' pipeline/*.py | grep -v ':0$'
echo "F14 leftovers (expect none): if True / or True / PROVENANCE / 'pass' branch in _refs"
grep -nE 'if True:|or True\b|^PROVENANCE' citenorm/*.py || echo "  none"
echo "F15 copies: hp_resolve.py, mine_v2.py present?"; ls pipeline/hp_resolve.py pipeline/mine_v2.py 2>&1 | sed 's/^/  /'
echo "F15 scripts that still carry their own find-refs submit-and-poll helper:"; grep -l 'api/async' pipeline/*.py | sed 's/^/  /'
echo "F16 README test count line:"; grep -n 'test_rules_offline.py  ' README.md
echo "F16 RELEASING suites listed:"; grep -c 'offline.py' docs/RELEASING.md
