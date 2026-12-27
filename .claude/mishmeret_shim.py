"""HOW THIS PROJECT RUNS MISHMERET: every hook and command in `.claude/` is a few lines that call `stand_in` here. It runs
the same-named module of the ONE Mishmeret commit the project's config names (`mishmeret_commit`; `.mishmeret/config.json`,
else its old home `.claude/mishmeret.json`), from that commit's own worktree, `<checkout>/.pins/<sha>` - so the code
every hook runs and the config it reads change in one commit. The checkout is `~/work/mishmeret`, or MISHMERET_DIR. A
command (never a hook, whose environment is Claude Code's) may name another tree in MISHMERET_TREE - a branch being
built. The README's "How a project uses it"; this file is the project's own, written by Mishmeret's
mishmeret/setup_project.py from its mishmeret/project_shim.py.

    stand_in(__name__, ".claude/board/board.py", "board", "command")

Run as a script, the moved module runs as `__main__` with the same arguments and its exit status; imported, the moved
module is put in `sys.modules` under the old name, so the importer gets it.

WHAT A FAULT DOES IS THE PATH'S OWN: a missing checkout or pin, an unreadable config, a fault in the import or the run -
each prints its sentence and exits 2 where the path `refuses` (it guards: a 1 would let the action through), 1 where it
`reports` or is a command."""
import json
import os
import runpy
import sys
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = next((p for p in (os.path.join(ROOT, ".mishmeret", "config.json"), os.path.join(ROOT, ".claude", "mishmeret.json"))
               if os.path.exists(p)), os.path.join(ROOT, ".mishmeret", "config.json"))
KINDS = {"refuses": 2, "reports": 1, "command": 1}


class Missing(Exception):
    pass


def tree(kind):
    """The Mishmeret tree to run: MISHMERET_TREE for a command, else the pinned commit's worktree. Raises Missing with
    the sentence to print."""
    if kind == "command" and os.environ.get("MISHMERET_TREE"):
        return os.environ["MISHMERET_TREE"]
    with open(CONFIG, encoding="utf-8") as fh:
        cfg = json.load(fh)
    checkout = os.path.expanduser(os.environ.get("MISHMERET_DIR") or "~/work/mishmeret")
    if not os.path.isdir(checkout):
        raise Missing(f"Mishmeret is not at {checkout}: from a terminal on this machine, clone {cfg['repository']} "
                      f"there, or set MISHMERET_DIR to its checkout.")
    sha = cfg["mishmeret_commit"]
    pin = os.path.join(checkout, ".pins", sha)
    if not os.path.isdir(os.path.join(pin, "mishmeret")):
        raise Missing(f"Mishmeret's pinned commit {sha} has no worktree at {pin}: from a terminal on this "
                      f"machine, run\n"
                      f"git -C {checkout} fetch\nthen\ngit -C {checkout} worktree add --detach {pin} {sha}")
    return pin


def _prepare(old, kind):
    pkg = os.path.join(tree(kind), "mishmeret")
    # A CONFIG A SHIM SET IS ITS OWN TREE'S, NEVER ANOTHER'S: a value a shim set (marked in MISHMERET_CONFIG_BY_SHIM)
    # gives way to this shim's own; one set by hand - a test's placeholder project - is kept.
    if os.environ.get("MISHMERET_CONFIG") in (None, os.environ.get("MISHMERET_CONFIG_BY_SHIM")):
        os.environ["MISHMERET_CONFIG"] = os.environ["MISHMERET_CONFIG_BY_SHIM"] = CONFIG
    os.environ["MISHMERET_AS"] = old
    # FIRST on the path, every time: a shim's folder put in front of it later would make the moved name find the shim
    # again, which imports itself until Python's recursion limit
    while pkg in sys.path:
        sys.path.remove(pkg)
    sys.path.insert(0, pkg)
    return pkg


def _fail(old, kind, said):
    print(f"{said} ({old} did not run.)", file=sys.stderr)
    sys.exit(KINDS[kind])


# NO GUARD TO RUN, its checkout or its pin missing (notes/PLAN-MISSING-PIN.md; Board #153 A): a cloud session, or a
# clone on a computer where Mishmeret is not set up. These tools alone pass, only inside this clone, and only while no
# `guard.sensitive_paths` entry lies inside it: narrower than the guard, held to it one way by a test. Every other tool
# is refused.
# TO ADD THIS TO A SHIM THAT DIFFERS, two steps: copy the lines from here to `stand_in` and put them above that shim's
# own `stand_in`; in it, make `_without_guard(old, module, e)` the first line under its first `except Missing as e:`.
# They use the shim's own CONFIG, ROOT and _fail.
READS = ("Read", "Grep", "Glob", "ToolSearch")


def _inside(path, root):
    path, root = os.path.realpath(path).casefold(), os.path.realpath(root).casefold().rstrip(os.sep)
    return path == root or path.startswith(root + os.sep)


def _reads_pass(event):
    """True when the guard's hook may let `event`'s call through with no guard to run. A fault is the caller's."""
    import glob                                 # here, so the block brings what it needs
    tool, args, cwd = event.get("tool_name"), event.get("tool_input") or {}, event.get("cwd")
    if tool not in READS:
        return False
    if tool == "ToolSearch":                    # a query: no file, nothing sent out
        return True
    with open(CONFIG, encoding="utf-8") as fh:
        listed = json.load(fh).get("guard", {}).get("sensitive_paths", [])
    files = [q for p in listed for q in glob.glob(os.path.expanduser(p))] + [os.path.expanduser(p) for p in listed]
    files += [os.path.join(d, x) for q in files if q.endswith(os.sep) for d, dirs, names in os.walk(q)
              for x in dirs + names]            # a folder's entry, read as the guard reads it
    if any(_inside(f, ROOT) for f in files):    # a secret inside the clone: nothing passes
        return False
    path = os.path.expanduser(args.get("file_path" if tool == "Read" else "path") or ("" if tool == "Read" else "."))
    if not path or not (os.path.isabs(path) or cwd):
        return False                            # no base for a relative path
    path = os.path.join(cwd or "", path)
    if tool == "Glob":                          # the pattern joined and normalized: a `..` may not climb out
        pattern = os.path.normpath(os.path.join(path, os.path.expanduser(args.get("pattern") or "")))
        if not _inside(pattern, ROOT):
            return False
    if not _inside(path, ROOT):
        return False
    # a file with a second name may be a secret from outside the clone, and one that no list here holds: the guard
    # closes some that no config names (a Glob gives names alone; git checks a file out with one name)
    return tool == "Glob" or not (os.path.isfile(path) and os.stat(path).st_nlink > 1)


def _without_guard(old, module, missing):
    """For the guard's own hook alone: exit 0 on a call `_reads_pass` passes, else refuse it, saying what passes."""
    if module != "role_guard":
        return
    tool, fault = "call", ""
    try:                                        # any fault refuses: uncaught it would exit 1, a pass
        event = json.loads("{}" if sys.stdin.isatty() else sys.stdin.read())
        tool = event.get("tool_name") or tool
        if _reads_pass(event):
            sys.exit(0)
    except Exception as e:
        fault = f" (This check failed: {type(e).__name__}: {e}.)"
    _fail(old, "refuses", f"This {tool} is refused: Mishmeret, which guards this project, cannot run here. "
                          f"Read, Grep and Glob inside {ROOT}, and ToolSearch, pass, so a session that only reads can "
                          f"go on.{fault}\n{missing}")


def stand_in(name, old, module, kind):
    """Run (`name` is "__main__") or stand in for (imported) the moved `module`; `old` is this path, from the root."""
    if kind not in KINDS:
        raise ValueError(f"kind {kind!r}: one of {', '.join(KINDS)}")
    if name != "__main__":
        _prepare(old, "command" if kind == "command" else kind)
        sys.modules.pop(module, None)
        moved = __import__(module)
        sys.modules[name] = moved
        return moved
    try:
        pkg = _prepare(old, kind)
    except Missing as e:
        _without_guard(old, module, e)
        _fail(old, kind, str(e))
    except Exception:
        _fail(old, kind, "Mishmeret could not be found: " + traceback.format_exc().strip())
    path = os.path.join(pkg, module + ".py")
    sys.argv[0] = path
    try:
        runpy.run_path(path, run_name="__main__")
    except SystemExit:
        raise
    except Exception:
        _fail(old, kind, traceback.format_exc().strip())
    sys.exit(0)


def main(argv):
    """`--sh NAME OLD ARGS...`: the shell script NAME of the tree, run by /bin/bash with ARGS, after the same checks - the
    root's agents.sh and agents-morning.sh, which setup_project.py writes (notes/PLAN-NORM-FIX.md: a project set up by
    it had no way to run them). As Mishmeret's own .claude/mishmeret_shim.py does it."""
    if len(argv) < 3 or argv[0] != "--sh":
        print("usage: mishmeret_shim.py --sh NAME OLD [ARGS...]", file=sys.stderr)
        return 2
    script, old = argv[1], argv[2]
    try:
        pkg = _prepare(old, "command")
    except Missing as e:
        _fail(old, "command", str(e))
    except Exception:
        _fail(old, "command", "Mishmeret could not be found: " + traceback.format_exc().strip())
    os.execv("/bin/bash", ["/bin/bash", os.path.join(pkg, script)] + argv[3:])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
