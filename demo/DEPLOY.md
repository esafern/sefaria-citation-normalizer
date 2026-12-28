# Deploying the citation-linker demo on girsa.net

For girsa-demo-operator. This is a separate, self-contained web app; it doesn't touch the
Girsa demo at app.girsa.net or its wrapper. The one change to existing Girsa files is a
footer link on the home page (section 6), already live.

## Changes since the last deployed archive (8cdf70e0, 0.4.0, live since 2026-12-28)

- Some answers are narrower (visible): a daf in parentheses that Sefaria reads as the whole daf
  or a range is linked to the side it names, when Sefaria's answer contains it: `Shabbat (23a)`
  -> Shabbat 23a (was Shabbat 23), `Sanhedrin (59b)` -> Sanhedrin 59b (was 59b-60a). Measured:
  benchmark 0 WRONG, all 139 answers equal; trap 0 linked; web sample 4 answers narrowed; the
  development set 45, none to wrong. The code fingerprint is 4c55d9376e: the next archive starts
  a fresh answer cache (`demo.4c55d9376e.sqlite3`).

## Earlier changes

### 67e07578 -> 8cdf70e0 (0.4.0), live 2026-12-28 (tag demo-2026-12-28)

On the reviewer's go of 2026-12-27 (#134, #147); the first two items are visible.

- The page counts the lines it doesn't look up. Past the first 20 it says "5 more lines were not
  checked: the page checks the first 20 lines at a time. Paste the rest to check them."; after
  the server's "please wait" (a 429) it says "... the server asked to wait. Try them again in a
  minute." Before, those lines vanished with no message. Muted text under the answers; nothing
  else on the page moves.
- Some answers change (resolver fixes of 2026-12-27). A closed "(M)" after a final number is read
  as N:M, as an unclosed one was: `Beraishis 33 (14)` -> Genesis 33:14 (was the chapter),
  `Menachos 10 (5)` -> Mishnah Menachot 10:5 (was a Talmud daf); a daf in parentheses is
  unwrapped (`Talmud Brachot (3a)`). A Sefaria title that repeats one word of the citation is
  refused (`Ibn Ezra to 5(1)` was Ibn Ezra on Ezra). The Hilchot rewrite keeps a named
  commentator (`Kesef Mishneh on Hilchos Teshuva 2:5` was linked to the Rambam's own text; now
  unlinked). Measured: benchmark 0 WRONG; web sample unchanged; on the development set
  with its brackets and labels fixed, 72 answers changed (57 to another outcome) and none became wrong (mangled WRONG
  63 -> 54).
- Rate limits: an IPv6 visitor is counted by its /64 (an IPv4 address as before). A cached
  answer that is not a Sefaria link is not served. A "/" in a name is encoded in the request to
  Sefaria. Pacing holds across a worker's threads (section 1: per worker). Not visible.
- The resolver paces every request to Sefaria in one place (0.25 s after the previous one ended,
  the demo's setting); some routes sent requests back to back. Answers unchanged; the code
  fingerprint changes, so the next archive starts a fresh answer cache again.
- A HEAD request gets GET's headers and no body (it got the whole body). Not visible.
- The resolver has an opt-in fallback to Sefaria's linker (`linker_fallback`, off by default):
  `citenorm/linker.py` and `citenorm/linker_model.json` are new files in the archive (the code
  fingerprint reads them). **Off in the demo:** `app.py` calls `_resolve_common`, which never
  asks the linker; only `resolve_info` with `linker_fallback` set does. Not visible.
- The title-list pass, which compares a citation's spellings with Sefaria's titles before any
  request, had no bound of its own: neither the request budget nor the rate limits bounded a
  crafted citation that took minutes of CPU. Now at most 450,000 word matches per citation
  (`COMPARE_BUDGET`); past it the citation is left unlinked. No held citation comes near it (the
  most: 279,000), so no answer changes (audit 2026-12-27, item 1; kept private until this archive
  was live). Not visible.

For the deploy:

1. **A fresh answer cache.** The resolver's code changed (fingerprint af901bd8d9), so the cache
   is now `demo.af901bd8d9.sqlite3` (section 3); the live `demo.0ebc33734d.sqlite3` is no longer
   read. The new file starts empty: the first lookups after the deploy go to Sefaria (about 1-20 s
   each). Once `check_demo.py` passes live, delete the older `demo.*.sqlite3` files. Keep
   `titles.json` and `salt`.
2. **The reasons view stays on:** `CITENORM_DEMO_REASONS=1`, as now (section 7).
3. **The live check:** `python3 check_demo.py https://girsa.net/cite/ --version 0.4.0`
   (section 5); the version stays 0.4.0.
4. **Unchanged:** the URL, the startup file and entry point (the host's own `passenger_wsgi.py`
   stays), `CITENORM_DEMO_DATA`, the limits, the home-page link. No new dependency.

What visitors see: the count of lines not checked, under the answers; the changed answers
above.

### 81465ddd -> 67e07578 (0.4.0), live 2026-12-24 (tag demo-2026-12-24)

One change to the resolver: `citenorm/rules.py`'s `candidates()` backtracked exponentially on
repeated words in its Rambam-sections pattern ("Rambam " 16 times and an "x": over 20 s; 200
characters of "Hil " or "Yad ": over 8 s), before any request to Sefaria, so neither the request
budget nor the rate limits bounded it (audit 2026-12-24, finding 1; kept private until this
archive was live). Fixed; the version stays 0.4.0. Its answers are 81465ddd's: `candidates()` gives the same list for each of
27,410 citations held, and the benchmark's 139 and the web sample's 1,588 answers are all
unchanged.

For the deploy:

1. **A fresh answer cache.** The resolver's code changed, so the cache is now
   `demo.0ebc33734d.sqlite3` (section 3); the live `demo.43a09ee71e.sqlite3` is no longer read.
   The new file starts empty: the first lookups after the deploy go to Sefaria (about 1-20 s
   each). Once `check_demo.py` passes live, delete the older `demo.*.sqlite3` files. Keep
   `titles.json` and `salt`.
2. **The reasons view stays on:** `CITENORM_DEMO_REASONS=1`, as now (section 7).
3. **The live check:** `python3 check_demo.py https://girsa.net/cite/ --version 0.4.0`
   (section 5).
4. **Unchanged:** the URL, the startup file and entry point (the host's own `passenger_wsgi.py`
   stays), `CITENORM_DEMO_DATA`, the limits, the home-page link, the page. No new dependency, no
   new file in the archive. `test_cache_offline.py` has one new case (the `known-good` branch); it
   needs `release_check.py`, which is not in the archive, so it is skipped there.

What visitors see: no change.

### 636f114b (0.3.0) -> 81465ddd (0.4.0), live 2026-12-21

This archive is release 0.4.0 (v0.4.0) plus this note and one change to `app.py`: the reasons view
names the request budget when a search stopped there (below). The resolver is 0.4.0's, and its
answers are 0.3.0's: on all 19,227 web citations every answer is the same.

For the deploy:

1. **A fresh answer cache.** The resolver's code changed (the request budget), so the cache is
   now `demo.43a09ee71e.sqlite3` (section 3); the live `demo.6ebdeb4b61.sqlite3` is no longer
   read. The new file starts empty: the first lookups after the deploy go to Sefaria (about
   1-20 s each). Once `check_demo.py` passes live, delete the older `demo.*.sqlite3` files.
   Keep `titles.json` and `salt`.
2. **The reasons view stays on:** `CITENORM_DEMO_REASONS=1`, as now (section 7).
3. **The live check:** `python3 check_demo.py https://girsa.net/cite/ --version 0.4.0` (section 5):
   it also fails unless `/cite/api/health` reports 0.4.0.
4. **Unchanged:** the URL, the startup file and entry point (the host's own `passenger_wsgi.py`
   stays, section 3), `CITENORM_DEMO_DATA`, the limits, the home-page link. No new dependency,
   no new file in the archive.

What visitors and the host see:

- At most 150 requests to Sefaria for one citation. A citation that would need more (none of
  the 19,227 tested needs more than 56) is left unlinked, and the reasons view says "stopped
  after 150 requests to Sefaria for this citation". Before, one such citation could hold a
  worker for a minute or more.
- `/cite/api/health` reports version 0.4.0.

For the check (no change to what visitors see):

- `check_demo.py` prints an "error" answer's text. When Sefaria didn't answer, it asks that
  citation once more, 10 s later, before failing it; the app's own "something went wrong" fails
  at once (section 5). `app.py` only names its "Sefaria didn't answer" text once (`NO_ANSWER`);
  what visitors see is unchanged, and the resolver too: nothing to redeploy for this alone.
- This file: section 5 on "error" answers during the check; section 3, the host's own
  `passenger_wsgi.py` stays.
- `check_demo.py`: an HTTP error from the demo (a 429 from its limits, a 5xx) is a FAIL line with
  its code, not a traceback; `--version X` also fails unless `/api/health` reports version X
  (section 5). Checking only: nothing to redeploy for this alone.

### 0.1.0 (most likely 2ccd85ea) -> 636f114b (0.3.0)

Before this deploy the live demo reported version 0.1.0 (`/cite/api/health`) and served the page
of 2f6a5cd6 to 2ccd85ea; the archive handed over then was 2ccd85ea. 636f114b is release 0.3.0.

For the deploy:

1. **Turn the reasons view on:** `CITENORM_DEMO_REASONS=1` in the app's environment (section 7;
   the reviewer's go, 2026-12-16). An unlinked citation then shows the resolver's own reason.
2. **A fresh answer cache.** The cache is now `demo.<fingerprint>.sqlite3`, named after the
   resolver's code (section 3); the old `demo.sqlite3` is no longer read. The new file starts
   empty: the first lookups after the deploy go to Sefaria (about 1-20 s each). Once
   `check_demo.py` passes live, delete `demo.sqlite3` from the data folder. Keep `titles.json`.
3. **The salt:** if `CITENORM_DEMO_SALT` is not set, a random one is made on first start and kept
   as `salt` in the data folder (it was derived from the folder's path). It only resets the
   per-minute counts; nothing to do.
4. **Unchanged:** the URL, the startup file and entry point, `CITENORM_DEMO_DATA`, the limits, the
   home-page link. No new dependency (standard library only). The archive adds
   `citenorm/api.py`, `citenorm/hebrew.py` and `citenorm/he_titles.json`.

What visitors see:

- Better answers: on 7,250 web citations not in Sefaria's own form, correct 2,688 -> 2,871 and
  wrong 94 -> 65, from the code before 0.2.0 to 0.3.0's (`CHANGELOG.md`'s 0.2.0 and 0.3.0 lines).
- Hebrew-script citations are read by citenorm's own rules (`citenorm/hebrew.py`, new):
  `ברכות ה ע"א` -> Berakhot 5a.
- An unlinked citation says why (item 1).
- `/cite` (no slash) now redirects to `/cite/`; before, the page's images could fail there.
- An error that is not Sefaria's (a bug, a full disk) says "something went wrong" and writes its
  traceback to the host's error log; "Sefaria didn't answer" is kept for Sefaria's outages. A POST
  body that is not a JSON object is a 400 (was a 500); a negative `Content-Length` is a 413.

### 2f6a5cd6 (taken down) -> 2ccd85ea

All four of girsa-demo-operator's findings on 2f6a5cd6 are fixed. Each fix has an offline test
that fails on 2f6a5cd6 and passes on this archive (`test_cache_offline.py`,
`test_demo_offline.py`, both included).

1. **Encoding (the blocker).** Every file citenorm reads or writes now names UTF-8. The title
   list is written as plain ASCII (escaped JSON), so it is the same file under any locale.
   Checked with the operator's reproduction: under `LC_ALL=C` and `python3 -X utf8=0`, the old
   code wrote a 100-byte `titles.json`; this one writes the full 3.3 MB, and `check_demo.py`
   passes 7/7, including "Hilchos Eidus 4:1".
2. **No stub can stay.** Both caches are written to a temporary file and renamed into place,
   so a failed write leaves nothing. A `titles.json` that is unreadable or far too small
   (under 10,000 titles; Sefaria has about 67,000) is deleted and fetched once more; if that
   fails too, it's an error, never an empty index, and the next request tries again.
3. **No wrong answers cached.** Every failed request to Sefaria, and a missing title list, now
   raises an error (`ResolverUnavailable`) instead of producing "no answer". Nothing is cached
   then. The page shows "Sefaria didn't answer; please try again shortly", not "left unlinked".
4. **(LOW)** Per-visitor limits key on `REMOTE_ADDR` only.

Before this archive goes up, clear `titles.json` (under the data folder's `citenorm/`) and
`demo.sqlite3` on the host, as planned: the old ones hold the stub and answers cached while
the index was broken.

- **2f6a5cd6 -> d18cb656:** the visitor's address for the per-visitor limits now comes from
  `REMOTE_ADDR` alone. Before, the first `X-Forwarded-For` value was used, which a visitor can
  set to anything, so the per-visitor limits could be dodged (girsa-demo-operator's LOW on
  2f6a5cd6; the 60-a-minute cap across all visitors held). `test_demo_offline.py` checks it,
  fails on 2f6a5cd6 and passes on this build. No other change to what visitors see.

## 1. What it is

A page where a visitor pastes Torah citations ("Berachos 5a", "SA OC 271:1") and gets
Sefaria links, or a plain explanation of why a citation stays unlinked. Source:
https://github.com/esafern/sefaria-citation-normalizer (`demo/`, plus the `citenorm` package).

- Python 3.10+, **standard library only** (the host's 3.13 is fine). No pip installs.
- A WSGI app: `passenger_wsgi.py` exposes `application`.
- It calls **www.sefaria.org over HTTPS** (outbound), paced at 0.25 s between requests, one at a
  time, in each worker process: N workers may together send up to N requests in 0.25 s.
- State: one SQLite file plus Sefaria's title list (about 3 MB) in a data folder, safe with
  forked workers that share no memory.

## 2. The archive

`dist/citenorm-demo-<commit>.tar.gz` (built by `python3 demo/build.py` from a clean commit)
contains one folder, `citenorm-demo/`:

```
passenger_wsgi.py   app.py   check_demo.py   test_demo_offline.py   test_cache_offline.py
DEPLOY.md   VERSION   LICENSE (MIT)
static/   index.html, powered-by-sefaria-white.png, powered-by-sefaria-blue.png
citenorm/ every .py and .json of the package: __init__.py, __main__.py, api.py, cli.py,
          hebrew.py, he_titles.json, linker.py, linker_model.json, resolve.py, rules.py,
          shared_dialect.py
```

It contains binary files (the two badges), so per your README it goes up as one archive
uploaded by the reviewer through cPanel's File Manager, to the home folder.

## 3. Suggested setup

- **URL:** `https://girsa.net/cite/` (cPanel, Setup Python App: domain girsa.net, URL
  `cite`). A subdomain (`cite.girsa.net`) also works but needs the reviewer to add it in
  Spaceship's dashboard. The page uses relative links, so any path works.
- **App root:** e.g. `~/citenorm_app` (the extracted `citenorm-demo/` folder).
- **Startup file / entry point:** `passenger_wsgi.py` / `application`. If the host already has
  its own `passenger_wsgi.py` (the one the hosting service made, which loads `app.py`'s
  `application`), keep it and don't install the archive's: girsa.net's host keeps its own. The
  archive's is for a host that has none.
- **Environment:**
  - `CITENORM_DEMO_DATA=~/citenorm_demo_data`: keep it outside the app root, so an upgrade
    doesn't wipe the answer cache. Default if unset: `~/citenorm_demo_data`.
  - `CITENORM_DEMO_SALT=<any random string>`: used to hash visitor IPs for rate limiting.
    Optional; otherwise a random one is made on first start and kept in the data folder as
    `salt` (keep it: a new one only resets the per-minute counts).
- **No cron.** Nothing needs resetting; the cache grows by one small row per new citation anyone
  tries (at most 60 a minute across all visitors), and a resolver change starts a fresh file.
- **The answer cache is per resolver version:** `demo.<fingerprint>.sqlite3` in the data folder,
  named after the resolver's code (`citenorm.code_fingerprint()`). A deploy that changes the
  resolver starts a fresh file, so no answer from older code is shown; one that leaves it alone
  keeps the cache. Older `demo.*.sqlite3` files (and a `demo.sqlite3` from before this) are no
  longer read: delete them after the deploy, once the new version answers. The file holds the
  REST API's tables (`citenorm/api.py`: one answer cache and one rate limiter for both), plus the
  reasons shown for unlinked citations.

## 4. Load, limits and privacy

- Per visitor (by `REMOTE_ADDR`, never `X-Forwarded-For`): 20 new (uncached) citations a minute and 120 in all. Across all visitors: 60
  new citations a minute. Beyond that the page says "please wait a minute" (HTTP 429).
- One citation per request; the page loops. A new citation takes about 1-20 s (it may need
  several requests to Sefaria); a cached one is instant.
- The app writes no request log. The cache holds citations and their answers only. Rate
  limiting keeps a salted hash of the IP for about two minutes.

## 5. Checks

On a copy first, then live:

```bash
python3 test_demo_offline.py                                      # no network: limits, headers, traversal
python3 test_cache_offline.py                                     # no network: locale, stub files, outages
cd ~/citenorm_app
CHECK_DATA=$(mktemp -d)                                          # a folder of your own, not a shared /tmp name
CITENORM_DEMO_DATA=$CHECK_DATA python3 app.py 8765 &             # local copy
python3 check_demo.py http://127.0.0.1:8765/
python3 check_demo.py https://girsa.net/cite/                    # live
python3 check_demo.py https://girsa.net/cite/ --version 0.3.0    # live, and the deployed version
```

`check_demo.py` checks the health endpoint, the page, both badges, and 7 citations with
known answers (including one that must stay unlinked and the strict setting). It exits 1 on
any mismatch.

**Run it once right after each deploy:** a fresh install has nothing cached, so the check's
citations go to Sefaria, and the first one that needs it downloads Sefaria's title list (about
3 MB); the check warms the cache, so no visitor waits for that. New citations take about 1-20 s;
cached ones are instant.

**An "error" answer during the check:** each of the demo's requests to Sefaria waits at most 15 s
(the title list, 60 s). One that takes longer, or fails, makes the whole citation an "error"
("Sefaria didn't answer; please try again shortly"), and nothing is cached, so asking again is
safe. The check prints the error's text and asks such a citation once more, 10 s later; it fails
only if the second answer is wrong too. Any other error fails at once, with no second try:
"something went wrong" is the app's own fault (a bug, a full disk, a locked database), and its
traceback is in the host's error log. On 2026-12-18 (01:18 IST; reported 12-19) a first run on a
copy with an empty data folder failed 2 of 7 (after 20 s and 38 s; the check did not retry then)
and the second run, a minute later, passed. It was Sefaria not answering, not the app: the
copy's log has no traceback, and the two answers' sizes (106 and 112 bytes) are those of
"Sefaria didn't answer" for those citations ("something went wrong" would be 79 and 85).
If "Sefaria didn't answer" still fails it, run it again a minute later; one that stays is
Sefaria's or the host's network. A "something went wrong" is not retried: read the traceback
before going live.

**What goes public:** the page contains no email addresses or home-folder paths (the build
refuses them). It does name the GitHub repository, whose URL includes the account name
`esafern`. If your public-content check refuses that, the reviewer decides.

**Rollback:** stop or remove the Python app in cPanel; the home page link (if added) comes out
with its own commit.

## 7. Showing why a citation stayed unlinked (built, off by default; on from 0.3.0, the reviewer's go 2026-12-16)

Today an unlinked citation shows one general sentence. With `CITENORM_DEMO_REASONS=1` in the app's
environment, it shows the resolver's own reason instead, the first ambiguity or refused suggestion,
e.g. "Sefaria suggested 'I Samuel' for 'Shmuel': rejected, it adds 'I'". The reason is stored with
the cached answer (a `reasons` table in the same database), so later visitors see it too; answers
cached before the switch show the general sentence until they're asked again. A visible change;
the reviewer gave the go on 2026-12-16. Off, the page and the API behave exactly as before.

## 6. The home-page link (live; checked 2026-12-17)

Live on girsa.net's home page, in the footer after the user guide's link, as proposed below.
Nothing to do for this deploy. The proposal as it was:

The reviewer wants a link that **doesn't distract from the video**. Proposal: one short item
in the existing footer, after the copyright, in the footer's own muted color and size. No
button, no image, **no Powered-by badge** (the reviewer, 2026-11-25: no badge on the home page;
the badge stays on the demo page itself), nothing above the fold. In `handover/web/site/index.html`:

```html
<footer>
  <span data-for="en">© 2026 Girsa · <a href="/cite/">Citation linker for Sefaria</a></span><span data-for="he" lang="he" dir="rtl" hidden>© 2026 גירסא · <a href="/cite/">קישור מראי מקומות לספריא (באנגלית)</a></span>
</footer>
```

and one line of CSS so the link keeps the footer's muted color instead of the browser's
blue:

```css
footer a { color: inherit; text-underline-offset: 2px; }
```

The Hebrew label says "link citations to Sefaria (in English)", since the tool reads English
citations; the reviewer may prefer other words. The look of the page is girsa-ui-steward's,
so it may want to weigh in on the CSS line.
