# N1 probe (new finding): which User-Agent the pipeline's Sefaria calls send.
# Usage: python3 -I p09_user_agent.py REPO_ROOT. Captures what urlopen is given; no network.
import io, os, sys, urllib.request
root = sys.argv[1]
sys.path[:0] = [root, os.path.join(root, "pipeline")]
seen = []
def capture(req, timeout=None):
    ua = req.get_header("User-agent") if isinstance(req, urllib.request.Request) else None
    seen.append(ua or "none set (Python-urllib default)")
    return io.BytesIO(b'{"is_ref": false, "completions": [], "completion_objects": []}')
import presence, web_pairs, time
import citenorm.resolve as R
presence.urllib.request.urlopen = capture; web_pairs.urllib.request.urlopen = capture; R.urllib.request.urlopen = capture
time.sleep = lambda s: None
presence.check("Probe Work", delay=0); print("presence.check (test_absent_trap, build_final):", seen[-1])
web_pairs._name("Probe 1:1", {}, os.devnull) if "path" in web_pairs._name.__code__.co_varnames else web_pairs._name("Probe 1:1", {})
print("web_pairs._name (verify, holdout, hewiki_templates):", seen[-1])
R._name("Probe 1:1"); print("citenorm.resolve._name (the package):", seen[-1])
