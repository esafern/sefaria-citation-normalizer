# citenorm: Torah citations to Sefaria links

[![tests](https://github.com/esafern/sefaria-citation-normalizer/actions/workflows/tests.yml/badge.svg)](https://github.com/esafern/sefaria-citation-normalizer/actions/workflows/tests.yml)

Turns citations of Jewish texts, as people actually write them in English, into links to
[Sefaria](https://www.sefaria.org). When it can't be sure, it leaves the citation unlinked
rather than guessing.

**Try it:** https://girsa.net/cite/ · **How it works:** [docs/METHOD.md](docs/METHOD.md)

```
Berachos 5a                          -> https://www.sefaria.org/Berakhot.5a
Hilchos Eidus 4:1                    -> https://www.sefaria.org/Mishneh_Torah,_Testimony.4.1
Ohr HaChaim to Shemot 23:2           -> https://www.sefaria.org/Or_HaChaim_on_Exodus.23.2
Pirke De-Rabbi Eliezer, chapter 24   -> https://www.sefaria.org/Pirkei_DeRabbi_Eliezer.24
Shmuel A 9:2                         -> https://www.sefaria.org/I_Samuel.9.2
Shmuel 23:8                          -> (unlinked: I or II Samuel?)
Kaf HaHayim 92:8                     -> (unlinked: Orach Chayim or Yoreh De'ah?)
```

It's aimed at the shorthand of English Torah writing (Ashkenazi and academic
transliterations, abbreviations like `S"A O"C`, `B"M`, `Hil.`, Hebrew book names,
"chapter 2, ¶ 3") that Sefaria's own linker often detects but can't resolve. It complements
that linker; it doesn't replace it.

<a href="https://developers.sefaria.org/docs/powered-by-sefaria"><picture><source media="(prefers-color-scheme: dark)" srcset="demo/static/powered-by-sefaria-blue.png"><img src="demo/static/powered-by-sefaria-white.png" alt="Powered by Sefaria" width="120"></picture></a>

*Not developed by or affiliated with Sefaria. It uses Sefaria's public API.*

## How it works: propose, then verify

```
citation -> rules propose many plausible normalized forms
         -> Sefaria's /api/name says which one is a real reference
         -> checks reject any answer that changed the meaning
         -> cache (so reruns are offline and deterministic)
```

The rules don't need to know Sefaria's canonical titles (which are sometimes
transliterations, sometimes English translations); they over-generate, and Sefaria
confirms. A bad candidate simply doesn't resolve. The risky part is **choosing**, so
every answer that came from Sefaria's suggestions or title list passes checks that reject:

- dropped words (`Kaf Hachaim Palagi` is not *Kaf HaChayim on Shulchan Arukh*)
- added words (`Moreh Nevuchim` is not *Guide for the Perplexed, Prefatory Remarks*)
- reordered words (*Arukh HaShulchan* is not *Shulchan Arukh*)
- an added number or part (`Noda B'Yehuda, YD 81`: which edition?)
- a Talmud side (a or b) or a Shulchan Arukh section Sefaria filled in on its own
- look-alike spellings that are different words (`Challah` is not `Kallah`, `Deot` is not
  `Deut`, `Kilayim` is not `Kelim`)

## Install and use

Python 3.10+, standard library only.

```bash
pip install git+https://github.com/esafern/sefaria-citation-normalizer
citenorm "Berachos 5a" "SA OC 271:1"
citenorm < citations.txt              # one per line; prints citation<TAB>url (or -)
citenorm --json --conventions strict "YD 289"
citenorm --explain "Kaf Hachaim Palagi 11:23"    # why it was linked or left unlinked
citenorm --offline < citations.txt    # cache only, no requests (e.g. in a build); "?" if not cached
citenorm --cache-info                 # what the answer cache holds (one per code version), older ones to delete
citenorm --linker-fallback < citations.txt   # opt-in: Sefaria's linker for what citenorm leaves unlinked (see below)
```

**Linker fallback (opt-in, off by default).** `--linker-fallback` (Python:
`resolve(..., linker_fallback=True)`) asks Sefaria's linker about each citation citenorm leaves
unlinked, and takes its answer only when it read the citation one way, used no context, filled in
nothing the citation didn't say, passes citenorm's structure checks, and has a calibrated
confidence of at least 0.99 (`--linker-cutoff`). Such lines get a third column, `linker
<confidence>`. This trades the "unlinked rather than guessing" promise for coverage, at a
measured rate: on the development set it added 115 right links and 5 wrong ones; on a small
held-out set, 6 right and none wrong ([EVALUATION.md](docs/EVALUATION.md)). Not with
`--conventions strict`.

`--explain` shows the spellings tried and every suggestion accepted or rejected, with the
reason:

```
Kaf Hachaim Palagi 11:23
  left unlinked
    - 3 spellings: Kaf Hachaim Palagi 11:23; Kaf HaChaim Palagi 11: 23; Kaf Hachaim Palagi 11
    - tried 3 of them on Sefaria: none is a reference as written
    - Sefaria suggested 'Kaf HaChaim' for 'Kaf Hachaim Palagi': rejected, it drops 'Palagi'
    ...
```

```python
from citenorm.resolve import resolve, Cache

cache = Cache("cache.json")
resolve("ArtScroll Berachos 57b, note 38", cache=cache)   # 'https://www.sefaria.org/Berakhot.57b'
resolve("Shmuel 23:8", cache=cache)                       # None (ambiguous)
cache.save()

from citenorm.resolve import explain
explain("Shmuel 23:8")["steps"]                           # [{"step": "rejected", "text": "... adds 'I'"}, ...]
```

### REST API

`citenorm-api` serves a versioned HTTP API (`/v1/resolve`, batch `POST`, `/v1/explain`,
`/v1/openapi.json`) with rate limits, optional API keys and CORS: see [docs/API.md](docs/API.md).
Not yet deployed publicly.

Planned: batch CSV files and linking running text ([docs/ROADMAP.md](docs/ROADMAP.md)).

### Conventions: `common` (default) or `strict`

Three citation patterns are ambiguous, and Sefaria resolves them by convention:

| Pattern | Sefaria's reading | Measured on ~19,000 real citations |
|---|---|---|
| A Shulchan Arukh section with no work named (`YD 289`) | the Shulchan Arukh | 87% of writers meant that; 13% meant the Tur, Arukh HaShulchan, Mishnah Berurah, Beit Yosef or a responsum |
| A tractate with chapter:mishnah (`Kilayim 9:3`) | the Mishnah | some writers meant the Yerushalmi or a Mishneh Torah section |
| A 2-3 letter abbreviation (`Ber 9`) | Sefaria's alias (Berakhot) | `Ber.` also means Bereshit in academic writing |

`conventions="common"` follows Sefaria; `"strict"` leaves these unlinked.

### Being polite to Sefaria

Requests identify themselves (`User-Agent: citenorm/<version> (+this repo)`), wait 0.2 s
between calls by default (0.3 s on the command line), and every answer is cached; Sefaria's
title list is downloaded once to `~/.cache/citenorm/` (override with `CITENORM_CACHE`). For
large batches, keep the default pacing and keep the cache.

## How accurate is it?

Measured against citations whose correct answer was chosen by their writers: about 19,000
links to Sefaria collected from Mi Yodeya, English Wikipedia and other Stack Exchange sites
([the dataset on Hugging Face](https://huggingface.co/datasets/esafern/torah-citations-to-sefaria),
[its card](docs/DATASET.md); method and numbers in [docs/EVALUATION.md](docs/EVALUATION.md)).
On a 1,588-pair sample, for the 616 citations Sefaria does **not** resolve as written:

| correct | coarser (e.g. the chapter, not the verse) | wrong | unlinked |
|---|---|---|---|
| 267 (43%) | 161 (26%) | 6 (1.0%) | 164 (27%) |

(+1 finer, +17 where the writer's link disagrees with their own text; scored 2026-12-24.) Of the
6 wrong: 3 follow one of the conventions above, 3 are writer-side typos or link mismatches. The
original 139-citation benchmark (`benchmark.py`): 100 correct, 2 coarser or finer, **0 wrong**.

What stays unlinked is mostly genuinely ambiguous (no work named, `Shmuel` without I/II), or
needs knowledge the rules don't have (English translations of titles, rare works).

## Also in this repo

- **[What Sefaria is missing](data/SEFARIA-MOST-WANTED.md):** 71 works Halachipedia cites
  that Sefaria doesn't have, ranked by 6,771 citations from 640 Halachipedia pages and split
  into public-domain (digitize) vs modern (license). R. Ovadia Yosef's works are the single
  biggest gap.
- **Upstream bug reports** found along the way ([docs/upstream/](docs/upstream/)): `Ref()`
  title matching is case-sensitive (Sefaria-Project
  [#1016](https://github.com/Sefaria/Sefaria-Project/issues/1016)); titles containing a hyphen
  can never resolve ([#4150](https://github.com/Sefaria/Sefaria-Project/issues/4150)); and some
  title-data errors. Sefaria closed #1016 and #4150 (2026-11-30): its linker, not `Ref()`, is to
  be the front door for citations as written; both behaviors were unchanged on 2026-12-27.
  Numbers after an alternate-structure title answer HTTP 500
  ([#4186](https://github.com/Sefaria/Sefaria-Project/issues/4186), open).
- **The method in one page:** [docs/METHOD.md](docs/METHOD.md).
- **Research notes:** [docs/FINDINGS.md](docs/FINDINGS.md) (cross-corpus findings),
  [docs/notes/LESSONS.md](docs/notes/LESSONS.md) (what building this taught), and the working
  notes in `docs/notes/`.

## Layout

```
citenorm/            the package: rules.py (candidates), resolve.py (verify + checks), cli.py
benchmark.py         scores the original 139-citation set (--strict fails on any wrong link)
test_rules_offline.py  offline regression cases, each from a real failure (run in CI)
pipeline/            mining and evaluation: web_pairs.py (collect, verify, score), export_dataset.py,
                     the Halachipedia and source-sheet miners
data/                the datasets and analyses (see data/README.md for sources and licenses)
docs/                evaluation, dataset card, licensing, upstream reports, notes
```

## Development

```bash
python3 test_rules_offline.py         # offline, fast; must pass
python3 benchmark.py --strict         # networked; must show WRONG 0
python3 pipeline/web_pairs.py eval    # networked; scores data/web_pairs.json
python3 test_absent_trap.py           # networked; works Sefaria lacks must stay unlinked
```

Every rule should be checked against the whole evaluation set, not just the case that
prompted it: three of our own fixes caused new wrong links that only the broad data caught
([LESSONS.md](docs/notes/LESSONS.md)).

## License

Code: [MIT](LICENSE). Data: CC BY-SA 4.0 where it comes from CC BY-SA sources (see
[data/README.md](data/README.md)). Why MIT: [docs/LICENSING.md](docs/LICENSING.md).

Sefaria is a trademark of Sefaria. This project is not developed by Sefaria.
