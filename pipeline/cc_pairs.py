#!/usr/bin/env python3
"""Citation -> Sefaria link pairs from Common Crawl, one site at a time.

For a site that writes its own links to Sefaria (not ones added in the browser by Sefaria's
linker plugin), the link text is the citation as written and the link target its answer, as
with the web pairs. Common Crawl stores the pages; this lists a site's pages from its index and
fetches only those records (by byte range) from data.commoncrawl.org, gently: one request at a
time, a pause between, retries when the index is busy (it often answers 502/504).

Licenses are the site's own: these pairs are for evaluation here, not for republishing in the
dataset.

Yield (2026-11-30): low. Most Torah sites link through Sefaria's linker plugin, which adds links
in the visitor's browser, so the stored pages don't have them: thetorah.com 1 of 40 pages,
thelehrhaus.com 1 of 30; hadar.org had no pages in CC-MAIN-2026-47. Worth it only for a site
known to hard-code its links.

  python3 pipeline/cc_pairs.py thetorah.com [--pages 300] [--crawl CC-MAIN-2026-47]
      -> pipeline/web_pairs_raw/cc_<site>_pairs.jsonl
"""
import gzip
import html
import io
import json
import os
import random
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "web_pairs_raw")
UA = {"User-Agent": "citenorm-research/0.1 (+https://github.com/esafern/sefaria-citation-normalizer)"}


def _get(url, headers=None, tries=5, timeout=60):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={**UA, **(headers or {})})
            return urllib.request.urlopen(req, timeout=timeout).read()
        except Exception as e:                       # the index is often busy: back off
            if i == tries - 1:
                raise
            print(f"    retry after {e}", flush=True)
            time.sleep(10 * (i + 1))


def list_pages(site, crawl, limit):
    api = f"https://index.commoncrawl.org/{crawl}-index"
    out, page = [], 0
    while len(out) < limit * 3:
        q = urllib.parse.urlencode({"url": f"{site}/*", "output": "json", "page": page,
                                    "filter": ["status:200", "mime:text/html"]}, doseq=True)
        try:
            body = _get(f"{api}?{q}").decode()
        except Exception as e:
            print(f"  index gave up at page {page}: {e}")
            break
        rows = []
        for line in body.splitlines():               # the index sometimes cuts a line short
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
        if not rows:
            break
        out += rows
        page += 1
        time.sleep(2)
    seen, uniq = set(), []
    for r in out:
        u = r["url"].split("?")[0].rstrip("/")
        if u not in seen:
            seen.add(u)
            uniq.append(r)
    random.Random(20261130).shuffle(uniq)
    return uniq[:limit]


def fetch(rec):
    off, ln = int(rec["offset"]), int(rec["length"])
    raw = _get("https://data.commoncrawl.org/" + rec["filename"],
               headers={"Range": f"bytes={off}-{off + ln - 1}"})
    warc = gzip.GzipFile(fileobj=io.BytesIO(raw)).read()
    parts = warc.split(b"\r\n\r\n", 2)                 # WARC headers, HTTP headers, body
    return parts[2].decode("utf-8", "replace") if len(parts) == 3 else ""


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    sys.path.insert(0, HERE)
    from web_pairs import _A, href_to_tref, clean_anchor, anchor_ok
    site = argv[0]
    pages = int(argv[argv.index("--pages") + 1]) if "--pages" in argv else 300
    crawl = argv[argv.index("--crawl") + 1] if "--crawl" in argv else "CC-MAIN-2026-47"
    recs = list_pages(site, crawl, pages)
    print(f"{site}: {len(recs)} pages from {crawl}")
    source = "cc_" + site.replace(".", "_")
    n_pages = n_pairs = 0
    with open(os.path.join(RAW, f"{source}_pairs.jsonl"), "w", encoding="utf-8") as out:
        for i, rec in enumerate(recs, 1):
            try:
                body = fetch(rec)
            except Exception as e:
                print(f"  skipped {rec['url']}: {e}")
                continue
            hits = [(h, a) for h, a in _A.findall(body) if "sefaria.org" in h]
            n_pages += bool(hits)
            for href, inner in hits:
                href = html.unescape(href)
                tref, a = href_to_tref(href), clean_anchor(inner)
                if tref and anchor_ok(a):
                    n_pairs += 1
                    out.write(json.dumps({"raw": a, "href": href, "tref": tref, "source": source,
                                          "where": rec["url"]}, ensure_ascii=False) + "\n")
            if i % 25 == 0:
                print(f"  {i}/{len(recs)} pages, {n_pages} with Sefaria links, {n_pairs} pairs", flush=True)
            time.sleep(1.0)
    print(f"{site}: {n_pages} of {len(recs)} pages link to Sefaria; {n_pairs} pairs")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
