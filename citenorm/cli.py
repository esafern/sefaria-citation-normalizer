"""Command line: citenorm "Berachos 5a" "SA OC 271:1"   (or one citation per line on stdin)

Prints one tab-separated line per citation: the citation, then the Sefaria URL,
"-" when it can't be linked without guessing, or "?" when Sefaria couldn't be
reached (not cached; exit status 1). --explain prints, for each citation, the spellings
tried and every suggestion accepted or rejected, with the reason.

--offline answers from the cache only, never asking Sefaria (for a build that must not call
out): a citation not in the cache prints "?" and the exit status is 1. --cache-info and
--cache-clear [PATTERN] show and empty the answer cache. The default cache is named after the
resolver's code (resolve.<fingerprint>.json), so an upgrade starts a fresh one, as the demo's and
the API's do; --cache-info lists older ones to delete.

--linker-fallback (off by default) asks Sefaria's linker about a citation citenorm leaves
unlinked and takes its answer when citenorm's checks pass and the calibrated confidence reaches
--linker-cutoff (default 0.99). It can link wrongly, at a measured rate (docs/EVALUATION.md): each line it
links gets a third column, "linker <confidence>" (in --json: "via" and "confidence").
"""
import argparse
import io
import json
import os
import sys

from . import __version__
import re

from . import code_fingerprint
from .resolve import Cache, resolve_info, explain, CONVENTIONS, ResolverUnavailable, NotCached, _cache_dir
from .linker import CACHE_PREFIX as _LINKER_KEY, DEFAULT_CUTOFF


def default_cache():
    """~/.cache/citenorm/resolve.<fingerprint>.json: answers of this code only (audit 2026-12-24,
    finding 7: resolve.json outlived upgrades and served older code's answers)."""
    return os.path.join(_cache_dir(), f"resolve.{code_fingerprint()}.json")


def _older_caches(current):
    """Default caches of other code versions beside `current` (and the old resolve.json)."""
    d = os.path.dirname(current) or "."
    try:
        names = os.listdir(d)
    except OSError:
        return []
    return sorted(os.path.join(d, n) for n in names
                  if re.fullmatch(r"resolve(\.[0-9a-f]{10})?\.json", n) and os.path.join(d, n) != current)


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="citenorm",
        description="Normalize messy Torah citations to Sefaria links (propose candidates, verify with Sefaria).")
    ap.add_argument("citations", nargs="*", help="citations; if none, read one per line from stdin")
    ap.add_argument("--conventions", choices=CONVENTIONS, default="common",
                    help="'strict' leaves bare Shulchan Arukh sections, tractate+chapter:mishnah and "
                         "2-3 letter aliases unlinked instead of following Sefaria's convention")
    ap.add_argument("--json", action="store_true", help="print JSON lines instead of TSV")
    ap.add_argument("--explain", action="store_true",
                    help="show why each citation was linked or left unlinked: the spellings tried, "
                         "the suggestions accepted or rejected (and why). Ignores the cache.")
    ap.add_argument("--cache", default=None,
                    help="answer cache (default: ~/.cache/citenorm/resolve.<code fingerprint>.json, "
                         "fresh after an upgrade; '' to disable)")
    ap.add_argument("--polite", type=float, default=0.3,
                    help="seconds to wait between requests to Sefaria (default 0.3)")
    ap.add_argument("--offline", action="store_true",
                    help="answer from the cache only, never asking Sefaria; uncached citations print '?'")
    ap.add_argument("--linker-fallback", action="store_true",
                    help="opt-in: for a citation left unlinked, take Sefaria's linker's answer when "
                         "citenorm's checks pass and its calibrated confidence is at least "
                         "--linker-cutoff. It can link wrongly, at a measured rate; not with "
                         "--conventions strict")
    ap.add_argument("--linker-cutoff", type=float, default=DEFAULT_CUTOFF, metavar="P",
                    help=f"the confidence --linker-fallback asks for (default {DEFAULT_CUTOFF})")
    ap.add_argument("--cache-info", action="store_true", help="show the answer cache's size and contents")
    ap.add_argument("--cache-clear", nargs="?", const="", metavar="PATTERN",
                    help="empty the answer cache, or only citations matching PATTERN (a regular "
                         "expression, case-insensitive)")
    ap.add_argument("--version", action="version", version=f"citenorm {__version__}")
    a = ap.parse_args(argv)
    if a.cache is None:
        a.cache = default_cache()
    if a.cache_info or a.cache_clear is not None:
        return _cache_command(a)

    if not 0 < a.linker_cutoff <= 1:
        ap.error("--linker-cutoff: a confidence between 0 and 1, e.g. 0.99")
    a.linker_fallback = a.linker_cutoff if a.linker_fallback else None
    if a.linker_fallback is not None and a.conventions == "strict":
        ap.error("--linker-fallback can't be used with --conventions strict: the linker follows "
                 "Sefaria's conventions")
    if a.citations:
        cits = a.citations
    else:
        # a byte that isn't UTF-8 must not stop the run (it stopped Python 3.14 before any answer)
        buf = getattr(sys.stdin, "buffer", None)
        stdin = io.TextIOWrapper(buf, encoding="utf-8", errors="replace") if buf else sys.stdin
        cits = [line.strip() for line in stdin if line.strip()]
    if a.explain:
        return _explain_all(cits, a)
    cache = Cache(a.cache) if a.cache else None
    try:
        failed = 0
        for c in cits:
            info = {}
            bad = _bad_line(c)
            if bad:
                failed += 1
                print(f"citenorm: {_shown(c)[:80]!r}: {bad}; not asked", file=sys.stderr)
                print(json.dumps({"citation": c, "url": None, "error": bad}, ensure_ascii=False) if a.json
                      else f"{_shown(c)}\t?")
                continue
            try:
                info = resolve_info(c, cache=cache, polite=a.polite, conventions=a.conventions,
                                    online=not a.offline, linker_fallback=a.linker_fallback)
                url, err = info["url"], None
            except ResolverUnavailable as e:
                url, err, failed = None, str(e), failed + 1
                print(f"citenorm: {c!r}: Sefaria unreachable ({e})", file=sys.stderr)
            except NotCached:
                url, err, failed = None, "not in the cache", failed + 1
                print(f"citenorm: {c!r}: not in the cache (--offline)", file=sys.stderr)
            via = info.get("via") == "linker"
            if a.json:
                print(json.dumps({"citation": c, "url": url, **({"error": err} if err else {}),
                                  **({"via": "linker", "confidence": info["confidence"]} if via else {})},
                                 ensure_ascii=False))
            else:
                print(f"{_shown(c)}\t{_shown(url) if url else ('?' if err else '-')}"
                      + (f"\tlinker {info['confidence']:.3f}" if via else ""))
            sys.stdout.flush()
    finally:
        if cache is not None:
            cache.save()
    return 1 if failed else 0


MAX_LINE = 300       # the REST API's limit; the demo's is 200


def _bad_line(c):
    """Why a line isn't asked, or None: too long (the rewrites slow down with the square of the
    length), or a control character (a tab forged the URL column; a NUL reached the linker's
    own cache key) (audit 2026-12-27)."""
    if len(c) > MAX_LINE:
        return f"longer than {MAX_LINE} characters"
    if re.search(r"[\x00-\x1f\x7f-\x9f]", c):
        return "a control character"
    return None


def _shown(s):
    """Text for the tab-separated output: control characters as spaces, so a citation can't add a
    column or drive the terminal."""
    return re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", s)


def _explain_all(cits, a):
    """--explain: resolve each citation fresh (no cache) and print the trace. The text view
    is a summary; --json has every step."""
    failed = 0
    for c in cits:
        bad = _bad_line(c)
        if bad:
            failed += 1
            print(f"citenorm: {_shown(c)[:80]!r}: {bad}; not asked", file=sys.stderr)
            continue
        r = explain(c, conventions=a.conventions, polite=a.polite, linker_fallback=a.linker_fallback)
        failed += r["outcome"] == "unavailable"
        if a.json:
            print(json.dumps(r, ensure_ascii=False))
        else:
            print(_explain_text(c, r))
        sys.stdout.flush()
    return 1 if failed else 0


def _explain_text(c, r, max_rejected=5):
    head = {"linked": f"linked: {r['url']}", "unlinked": "left unlinked",
            "unavailable": "Sefaria unreachable (not cached; try again)"}[r["outcome"]]
    out = [_shown(c), f"  {head}"]
    steps = r["steps"]
    tried = [st for st in steps if st["step"] == "tried"]
    # suggestions rejected because they drop or add words: the closest first
    word_rejects = [st for st in steps if st["step"] == "rejected" and "suggestion" in st]
    word_rejects.sort(key=lambda st: (st["reason"].count(",") + 1, len(st["reason"])))
    shown = set(id(st) for st in word_rejects[:max_rejected])
    for st in steps:
        kind = st["step"]
        if kind == "candidates":
            cands = st["candidates"]
            out.append(f"    - {len(cands)} spellings: {'; '.join(cands[:8])}" + (" ..." if len(cands) > 8 else ""))
        elif kind == "tried":
            if st is tried[0]:
                out.append(f"    - tried {len(tried)} of them on Sefaria: none is a reference as written"
                           if r["outcome"] != "linked" or not any(x["step"] == "matched" and x.get("via") == "spelling"
                                                                  for x in steps)
                           else f"    - tried {len(tried)} spellings before one matched")
        elif kind == "rejected" and "suggestion" in st:
            if id(st) in shown:
                out.append(f"    - {st['text']}")
        else:
            out.append(f"    - {st['text']}")
    if len(word_rejects) > max_rejected:
        out.append(f"    - ...and {len(word_rejects) - max_rejected} more suggestions rejected (--json for all)")
    return "\n".join(out) + "\n"


def _cache_command(a):
    if not a.cache:
        print("citenorm: no cache (--cache '')", file=sys.stderr)
        return 1
    cache = Cache(a.cache)
    if a.cache_clear is not None:
        try:
            pat = re.compile(a.cache_clear, re.I) if a.cache_clear else None
        except re.error as e:
            print(f"citenorm: --cache-clear: not a valid pattern ({e}); nothing removed", file=sys.stderr)
            return 2
        gone = [k for k in list(cache.data) if pat is None or pat.search(k)]
        for k in gone:
            del cache.data[k]
        cache._dirty = bool(gone)
        cache.save()
        print(f"removed {len(gone)} answer(s) from {a.cache}; {len(cache.data)} left")
        return 0
    own = {k: v for k, v in cache.data.items() if not k.startswith(_LINKER_KEY)}
    n = len(own)
    linked = sum(1 for v in own.values() if v)
    size = os.path.getsize(a.cache) if os.path.exists(a.cache) else 0
    print(f"{a.cache}: {n} answers ({linked} linked, {n - linked} left unlinked), {size:,} bytes")
    if len(cache.data) > n:
        print(f"  and {len(cache.data) - n} answers of Sefaria's linker (--linker-fallback)")
    if a.cache == default_cache():
        print(f"citenorm {__version__}, code {code_fingerprint()}: the default cache holds this code's "
              f"answers only; an upgrade starts a fresh one")
        for p in _older_caches(a.cache):
            print(f"older code's cache, no longer read (delete it): {p} ({os.path.getsize(p):,} bytes)")
    else:
        print(f"citenorm {__version__}, code {code_fingerprint()}: a cache named by --cache keeps answers "
              f"from the code that made them; after an upgrade, --cache-clear")
    return 0


# last, so every function above is defined: above _cache_command, `python3 -m citenorm.cli
# --cache-info` was a NameError (audit 2026-12-24, finding 11)
if __name__ == "__main__":
    sys.exit(main())

