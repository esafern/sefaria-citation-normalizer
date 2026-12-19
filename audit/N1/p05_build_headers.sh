#!/bin/sh
# N1 probe for the 12-15 smaller item "demo/build.py writes the builder's account name into the
# archive's tar headers". Usage: sh p05_build_headers.sh SNAPSHOT_DIR SCRATCH_DIR
# Copies the snapshot into a throwaway git repository, runs demo/build.py there, lists header owners.
set -e
src=$1; d=$2
rm -rf "$d"; cp -r "$src" "$d"; cd "$d"
git init -q . && git add -A && git -c user.name=probe -c user.email=probe@invalid commit -qm probe
python3 demo/build.py >/dev/null 2>&1 || { echo "build.py refused or failed: $(python3 demo/build.py 2>&1 | tail -1)"; exit 0; }
python3 -c "
import glob, tarfile
p = sorted(glob.glob('dist/citenorm-demo-*.tar.gz'))[-1]
owners = {(m.uname, m.gname, m.uid, m.gid) for m in tarfile.open(p).getmembers()}
print('owners in headers:', owners)
"
