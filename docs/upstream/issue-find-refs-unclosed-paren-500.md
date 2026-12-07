<!-- DRAFT, not filed: waits for the two checks below (after the hp_live run). Owner files it (Sefaria/Sefaria-Project).
     Found by citenorm's linker evaluation, 2026-12-06/07: 81 of 19,227 real citations, sent alone to
     find-refs, answer HTTP 500; all 81 have an unclosed parenthesis. Full list:
     pipeline/linker_eval/context_crashes.jsonl and isolate_crashes.jsonl (gitignored).
     All requests were made with ?debug=1. To check before filing, once no other job is
     talking to Sefaria: the same lines without debug=1; "(7:13" alone; the cause in the code
     (the linker's span detection or part splitting on an unmatched "(").
     Narrowed 2026-12-07: in the hp_live run, 18 whole Halachipedia footnotes with an unclosed "("
     all answered (none crashed); there the "(" is followed by more words. Every crash so far ends
     the text right after the reference ("Ezekiel (7:13"). Third check: the same citation with words
     after it ("Ezekiel (7:13 says"). Until then the title and "Why it matters" overstate the scope.
     Post everything below this comment. -->

**Title:** find-refs answers HTTP 500 for any text containing a citation with an unclosed parenthesis, e.g. `Ezekiel (7:13`

**What happens** (production, 2026-12-07): `POST /api/find-refs?debug=1` with the body text below, then `GET /api/async/<task_id>`, gives HTTP 500. The same text with the parenthesis closed links normally.

| body text | result |
|---|---|
| `Ezekiel (7:13` | **500** |
| `Ezekiel (7:13)` | Ezekiel 7:13 |
| `Moed katan (21b` | **500** |
| `Moed katan (21b)` | Moed Katan 21b |
| `Mishnah (Oholot 7:6` | **500** |
| `Mishnah (Oholot 7:6)` | Mishnah Oholot 7:6 |
| `Rashi (21:11` | **500** |
| `Rashi (21:11)` | no link (no error) |

**How often:** of 19,227 citations from pages that link to Sefaria, each sent alone, 81 answered 500, and all 81 have an unclosed parenthesis: a title, then `(`, then a reference, with no `)`. Of the citations that answered, 4 had an unclosed parenthesis, each with words rather than a reference after it (`Shulchan Aruch O.C. 143:4 (Mechaber`, `Rif (12b in Dafei HaRif`). Each of the 81 failed twice, a minute apart, and a request for `Genesis 1:1` sent right after answered, so the failure follows the text, not the server's load.

More examples: `Aruch Hashulchan (154:5`, `Kaf HaChayim (264:38`, `Bereishis Rabbah (6,6`, `Gemara Berachos (40a`, `Midrash Tanchuma (Balak 16`, `Mishna berura (442:42-44`, `Moreh Nevuchim (3:49`, `Rashi (to 25:19`.

**Why it matters:** one such citation fails the whole request. With 25 citations per request, one line per citation, 23 of about 700 requests answered 500, and none of their 575 lines got an answer; sent one by one, 503 of those 575 answered. Real pages produce this text: a footnote cut off mid-parenthesis, a quotation, a typo. A page with one such citation would get no links from the linker at all (an inference from the requests above; not tested on a page).

**Expected:** an unclosed parenthesis is ignored or treated as closed at the end of the citation, or at worst that one citation fails to link (`linkFailed`) and the rest of the text is answered.
