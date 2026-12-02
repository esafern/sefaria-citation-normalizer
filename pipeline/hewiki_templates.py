#!/usr/bin/env python3
"""Hebrew citations from Hebrew Wikipedia's citation templates.

Editors cite through templates - {{בבלי|ברכות|ה|א}}, {{תנ"ך|במדבר|ל|טו}}, {{משנה|כלאים|ז|ב}},
{{ירושלמי|יבמות|טז|ג}}, {{שולחן ערוך|אורח חיים|רעא|א}} - whose parameters are the reference.
So each call gives a labeled pair:
  citation  the template's display text, as a reader sees it ("תלמוד בבלי, מסכת ברכות, דף ה',
            עמוד א'"), from Wikipedia's own rendering (expandtemplates, many calls per request);
  label     the parameters mapped to Sefaria's English reference (Berakhot 5a), with Sefaria's
            Hebrew titles (citenorm/he_titles.json); checked live like every other label.
The text is the template's standard form, not free writing, and the label comes from the
parameters, not from a link the writer chose - so this is its own dataset part
(hebrew_templates), and held-out data for the Hebrew rules. CC BY-SA, like Wikipedia.

  python3 pipeline/hewiki_templates.py mine [--pages 300] [--calls 600]   # per template
      -> pipeline/web_pairs_raw/hewiki_templates_pairs.jsonl
"""
import json
import os
import random
import re
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RAW = os.path.join(HERE, "web_pairs_raw")
API = "https://he.wikipedia.org/w/api.php"
UA = {"User-Agent": "citenorm-research/0.1 (+https://github.com/esafern/sefaria-citation-normalizer)"}
TEMPLATES = ('תנ"ך', "בבלי", "משנה", "ירושלמי", "שולחן ערוך")
SA_SECTIONS = {"אורח חיים": "Orach Chayim", "יורה דעה": "Yoreh De'ah", "אבן העזר": "Even HaEzer",
               "חושן משפט": "Choshen Mishpat"}
SEED = 20261202


def _api(params, post=False):
    params = dict(params, format="json", formatversion="2")
    data = urllib.parse.urlencode(params).encode() if post else None
    url = API if post else API + "?" + urllib.parse.urlencode(params)
    for i in range(4):
        try:
            d = json.load(urllib.request.urlopen(urllib.request.Request(url, data=data, headers=UA), timeout=60))
            time.sleep(1.0)
            return d
        except Exception as e:
            print(f"    retry after {e}", flush=True)
            time.sleep(10 * (i + 1))
    raise RuntimeError(url)


def pages_using(template, limit):
    out, cont = [], {}
    while True:
        d = _api(dict(action="query", list="embeddedin", eititle="תבנית:" + template, einamespace=0,
                      eilimit=500, **cont))
        out += [p["title"] for p in d["query"]["embeddedin"]]
        if "continue" not in d or len(out) >= limit * 10:
            break
        cont = d["continue"]
    random.Random(SEED).shuffle(out)
    return out[:limit]


def calls_in(titles, template):
    pat = re.compile(r"\{\{\s*" + re.escape(template) + r"\s*\|[^{}]*\}\}")
    found = []
    for i in range(0, len(titles), 20):
        d = _api(dict(action="query", prop="revisions", rvprop="content", rvslots="main",
                      titles="|".join(titles[i:i + 20])), post=True)
        for p in d["query"]["pages"]:
            try:
                text = p["revisions"][0]["slots"]["main"]["content"]
            except (KeyError, IndexError):
                continue
            found += [(m.group(0), p["title"]) for m in pat.finditer(text)]
    return found


def render(calls):
    """Display text of each call: expanded together, one per line, split on a marker."""
    out = {}
    for i in range(0, len(calls), 40):
        batch = calls[i:i + 40]
        text = "\n".join(f"@@{j}@@ {c}" for j, c in enumerate(batch))
        w = _api(dict(action="expandtemplates", text=text, prop="wikitext"), post=True)["expandtemplates"]["wikitext"]
        for j, chunk in re.findall(r"@@(\d+)@@ (.*?)(?=\n@@\d+@@ |\Z)", w, re.S):
            shown = re.sub(r"\[\[[^|\]]*\|([^\]]*)\]\]", r"\1", chunk)
            shown = re.sub(r"\[\[([^\]]*)\]\]", r"\1", shown)
            shown = re.sub(r"\[\S+ ([^\]]*)\]", r"\1", shown)
            shown = re.sub(r"<[^>]+>|'''?|&nbsp;", " ", shown)
            shown = re.sub(r"\s+", " ", shown).strip()
            if shown and "שגיאה" not in shown and "שגיאת" not in shown:
                out[batch[int(j)]] = shown
    return out


def label(call):
    """The English Sefaria reference a call stands for, or None."""
    sys.path.insert(0, ROOT)
    from citenorm.hebrew import number, _table, _key
    name, *params = [p.strip() for p in call.strip("{}").split("|")]
    params = [p for p in params if p and "=" not in p]
    if not params:
        return None
    nums = [number(p) for p in params[1:]]
    if any(n is None for n in nums):
        return None
    table = _table()

    def title(base, kind):
        hits = [r for r in table.get(tuple(_key(w) for w in base.split()), []) if r[0] == kind]
        return hits[0][1] if len(hits) == 1 else None
    if name == 'תנ"ך':
        t = title(params[0], "tanakh")
        if not t or not nums:
            return None
        if len(nums) == 1:
            return f"{t} {nums[0]}"
        return f"{t} {nums[0]}:{nums[1]}" + (f"-{nums[2]}" if len(nums) > 2 else "")
    if name == "בבלי":
        t = title(params[0], "bavli")
        if not t or not nums:
            return None
        side = {"א": "a", "ב": "b"}.get(params[2], "") if len(params) > 2 else ""
        return f"{t} {nums[0]}{side}"
    if name in ("משנה", "ירושלמי"):
        t = title(params[0], "mishnah" if name == "משנה" else "yerushalmi")
        if not t or not nums:
            return None
        return f"{t} {nums[0]}" + (f":{nums[1]}" if len(nums) > 1 else "")
    if name == "שולחן ערוך":
        sec = SA_SECTIONS.get(params[0])
        if not sec or not nums:
            return None
        return f"Shulchan Arukh, {sec} {nums[0]}" + (f":{nums[1]}" if len(nums) > 1 else "")
    return None


def mine(pages=300, calls_per=600):
    os.makedirs(RAW, exist_ok=True)
    path = os.path.join(RAW, "hewiki_templates_pairs.jsonl")
    n = 0
    with open(path, "w", encoding="utf-8") as out:
        for tpl in TEMPLATES:
            titles = pages_using(tpl, pages)
            calls = calls_in(titles, tpl)
            uniq = {}
            for c, t in calls:
                uniq.setdefault(c, t)
            pick = sorted(uniq)
            random.Random(SEED).shuffle(pick)
            pick = [c for c in pick if label(c)][:calls_per]
            shown = render(pick)
            k = 0
            for c in pick:
                ref = label(c)
                if c in shown and ref:
                    out.write(json.dumps({"raw": shown[c], "tref": ref, "href": "", "call": c,
                                          "source": "hewiki_templates",
                                          "where": "https://he.wikipedia.org/wiki/" + urllib.parse.quote(
                                              uniq[c].replace(" ", "_"))}, ensure_ascii=False) + "\n")
                    k += 1
            n += k
            print(f"{{{{{tpl}}}}}: {len(titles)} pages, {len(uniq)} distinct calls, {k} pairs", flush=True)
    print(f"{n} pairs -> {path}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["mine"]:
        mine(int(a[a.index("--pages") + 1]) if "--pages" in a else 300,
             int(a[a.index("--calls") + 1]) if "--calls" in a else 600)
    else:
        print(__doc__)
