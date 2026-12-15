#!/bin/bash
# sefaria-citation-normalizer's roles' sessions: Mishmeret's mishmeret/agents-morning.sh, run from the commit the project's Mishmeret config pins
# (.claude/mishmeret_shim.py), with the same arguments.
exec python3 "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/.claude/mishmeret_shim.py" --sh agents-morning.sh agents-morning.sh "$@"
