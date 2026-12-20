"""Writing the pipeline's JSON files safely.

dump_atomic writes to a temporary file and renames it over the target, so a run stopped in the
middle of a write leaves the old file whole, never broken JSON that the next run cannot load
(audit 2026-12-15, finding 9). UTF-8 on any locale; ensure_ascii=False unless asked.
"""
import json
import os
import threading


def dump_atomic(obj, path, **kw):
    kw.setdefault("ensure_ascii", False)
    # per process and thread: the miners write their caches from a thread pool
    tmp = f"{path}.tmp.{os.getpid()}.{threading.get_ident()}"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, **kw)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


MISSING = object()


def load_cached(path):
    """A per-item cache file's value, or MISSING when there is none or it is broken (a write
    stopped midway by older code): the caller fetches again and overwrites it, instead of failing
    on that file in every later run (audit 2026-12-20, finding 9's rest). UTF-8 on any locale."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return MISSING
    except (ValueError, UnicodeDecodeError):
        return MISSING
