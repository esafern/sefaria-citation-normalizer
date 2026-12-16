"""Writing the pipeline's JSON files safely.

dump_atomic writes to a temporary file and renames it over the target, so a run stopped in the
middle of a write leaves the old file whole, never broken JSON that the next run cannot load
(audit 2026-12-15, finding 9). UTF-8 on any locale; ensure_ascii=False unless asked.
"""
import json
import os


def dump_atomic(obj, path, **kw):
    kw.setdefault("ensure_ascii", False)
    tmp = f"{path}.tmp.{os.getpid()}"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, **kw)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
