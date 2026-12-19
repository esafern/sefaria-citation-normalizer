#!/bin/sh
# N1 probe (new finding): does test_cache_offline.py really run its cases "with Python's UTF-8 mode off"?
# Usage: sh p07_locale_test_blind.sh SNAPSHOT_DIR SCRATCH_DIR
# 1) prints the UTF-8 mode Python gets under the test's own environment (LC_ALL=C, PYTHONUTF8 unset);
# 2) breaks a copy of the code the way the 2026-11-25 host bug did (resolve._write_json_atomic and
#    Cache.save writing in the locale's encoding) and runs the suite as written and with PYTHONUTF8=0.
src=$1; d=$2
echo "utf8_mode under the test's env: $(env -u PYTHONUTF8 LC_ALL=C LANG=C python3 -c 'import sys; print(sys.flags.utf8_mode)')"
rm -rf "$d"; cp -r "$src" "$d"
sed -i 's/with open(tmp, "w", encoding="utf-8") as f:/with open(tmp, "w") as f:/' "$d/citenorm/resolve.py"
echo "lines changed in the broken copy: $(grep -c 'with open(tmp, "w") as f:' "$d/citenorm/resolve.py")"
cd "$d"
echo "-- suite as written (PYTHONUTF8 unset):"; env -u PYTHONUTF8 python3 test_cache_offline.py 2>&1 | tail -1
echo "-- suite with PYTHONUTF8=0 in its environment:"; PYTHONUTF8=0 python3 test_cache_offline.py 2>&1 | grep -E '^FAIL|passed' | head -6
