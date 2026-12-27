<!-- DO NOT FILE: fixed upstream and now released. Checked 2026-12-27: the newest production tag,
     v7.26.2-prod.1 (commit 404b2c321, 2026-12-13), contains f0fd17dd6 (GitHub's compare: 180
     ahead, 0 behind); live, find-refs links "Ezekiel (7:13" (Ezekiel 7:13) and "Moed katan (21b"
     (Moed Katan 21b). The checks below are as of 2026-12-07, when it was not yet released.
     Cause: ResolvedRef._get_pretty_end_paren_span (sefaria/model/linker/ref_resolver.py) looks up to
     5 characters past a span with an unclosed "(" or "[" for the closing one, with
     range(curr_end, curr_end + 5) and no bound on the text's length: a span ending less than 5
     characters before the end of the text raises IndexError. Fixed on master in f0fd17dd6 (#4048,
     2026-11-26: min(curr_end + 5, len(text))); the newest production tag, v7.19.0-prod.1
     (2026-11-30), still has the old line. That the tag is what production runs, and that each line is
     its own text (why a mid-request line crashes), are inferences.
     Kept as the record of the checks. Checks done 2026-12-07 (live):
     with and without debug=1; with text before and after; a bare "(7:13".
     Found by citenorm's linker evaluation: of 19,227 real citations (sent 25 per request; the 712
     in failed requests or with context answers then sent alone), 81 answered 500 alone;
     on Halachipedia, 3 of 9,057 footnotes. Lists: pipeline/linker_eval/context_crashes.jsonl,
     isolate_crashes.jsonl, crash_checks.log (made by pipeline/find_refs_crash_checks.py); pipeline/hp_labels/hp_live.jsonl (gitignored).
     The text below was the draft as it stood before the cause was found. -->

**Title:** find-refs answers HTTP 500 when a line ends inside an unclosed parenthesis after a title, e.g. `Ezekiel (7:13`

**What happens** (production, 2026-12-07): `POST /api/find-refs` (with or without `?debug=1`) with the body text below, then `GET /api/async/<task_id>`: HTTP 500 for the first four, every time (each was sent twice, a minute apart; `Genesis 1:1` answered in the same session).

| body text | result |
|---|---|
| `Ezekiel (7:13` | **500** |
| `See Ezekiel (7:13` | **500** |
| `Moed katan (21b` | **500** |
| `Shach (Yoreh Deah 141:35` | **500** |
| `Ezekiel (7:13)` | Ezekiel 7:13 |
| `Ezekiel (7:13 says` | Ezekiel 7:13 |
| `(7:13` | no link (no error) |

So it takes a title, an opening parenthesis with a reference inside, and the end of the line before any closing parenthesis. Words before the citation don't matter; any words after it, or the `)`, avoid the error.

**How often:** of 19,227 citations taken from pages that link to Sefaria (sent 25 per request, then the 712 in failed requests or with context answers one by one), 81 answered 500 alone, all of this shape (`Aruch Hashulchan (154:5`, `Bereishis Rabbah (6,6`, `Gemara Berachos (40a`, `Midrash Tanchuma (Balak 16`, `Mishna berura (442:42-44`, `Rashi (to 25:19`, ...). On Halachipedia, 3 of 9,057 footnotes end this way, for example a footnote ending `... Shach (Yoreh Deah 141:35`.

**Why it matters:** the error takes the whole request with it, not just the one citation. Sending 25 citations per request, one per line, 23 of about 700 requests answered 500 and none of their 575 lines got an answer; sent one by one, 503 of those 575 answered. So the line doesn't have to end the text: a line ending this way anywhere in a request is enough. A page with one such footnote would presumably get no links at all (inferred from the batches; not tested on a page).

**Expected:** a parenthesis left open at the end of a line is treated as closed there, or at worst that one citation fails to link (`linkFailed`) and the rest of the text is answered.
