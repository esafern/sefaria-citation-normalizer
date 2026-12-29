**Correction, 2026-12-29: the cause and the proposed fix below are wrong; the fix is insufficient.**
A comment on #4186 (2026-12-28) showed it; checked in Sefaria's source at
8eceb2ed6f0cc197287d642f1eb0e7e543501eea (sefaria/model/text.py, schema.py) and live on 2026-12-29.
The symptoms below still reproduce (`Chizkuni, Noach 6:9`: 500; `Genesis, Noach 6:9`: Genesis 9:18-10:32).

- Depth 1 (a Torah parasha): `Ref.__get_sections` reads only `use_node.depth` numbers (its loop is
  `for i in range(use_node.depth)`), so `Genesis, Noach 6:9` reaches
  `ArrayMapNode.get_ref_from_sections` as `[6]`. The `:9` is lost before the mapper, so the proposed
  `len(sections) > depth` guard never fires; nothing indexes into an aliyah's ref string.
- Depth 0 (Chizkuni's parashot, Shulchan Arukh topics, Psalms' books): the 500 comes earlier.
  `after_title_regex` calls `address_regex`, which reads `self._addressTypes[0]`; a depth-0 node has
  no addressTypes, so `_addressTypes` is `[]` and this raises IndexError. The `except AttributeError`
  around `after_title_regex` doesn't catch it. `get_ref_from_sections` is never reached, so the
  proposed fix there changes nothing.
- Not in the issue as filed: `Genesis, Noach 0` gives Genesis 11:1-32 (the section becomes index -1,
  the last aliyah; live 2026-12-29).

A fix would have to sit where the numbers are parsed (`__get_sections`, `address_regex`, and the
alt-structure branch of `Ref.__init_tref`), not in `get_ref_from_sections` (untested: read from
the code, no fix written or run).

The filed text contradicted itself: if `6:9` reached the mapper as `[6, 9]` and the 9 indexed
into the aliyah's ref string, the answer would be one character (`"Genesis 9:18-10:32"[8]` is
`"9"`), not the aliyah the site returned (LESSONS 23).

By LESSONS 24: symptoms rechecked live 2026-12-29; cause traced at 8eceb2ed (not run: no
Sefaria install), step by step for the depth-1 case: `Ref("Genesis, Noach 6:9")` ->
`__init_tref`: no dash; the scan's longest title is `Genesis` (`Genesis, Noach` is an
alt-structure title, not in the title dict) -> the Genesis node's terminated regex doesn't
match `, Noach 6:9`, so no sections -> the alt-titles regex matches `Genesis, Noach`, a depth-1
`ArrayMapNode` -> its non-terminated `after_title_regex` matches ` 6` (the lookahead `(?=\W|$)`
lets `:9` follow) -> `__get_sections` reads one group, `[6]` -> `get_ref_from_sections([6])` ->
`refs[5]` = `"Genesis 9:18-10:32"` -> `__reinit_tref`. Live: Genesis 9:18-10:32. Matches. With
`0`: `[0]` -> `refs[-1]`, the last aliyah, Genesis 11:1-32; live the same. Depth 0
(`Chizkuni, Noach 6:9`): the same path to the alt-titles match, then `after_title_regex` ->
`address_regex` -> `self._addressTypes[0]` on `[]` -> IndexError, not caught -> HTTP 500; live,
500. Second reader (24.4): norm-operator read the same cause in the source (#170). The text as filed follows,
unchanged except for one marker line before its proposed fix.

<!-- FILED as https://github.com/Sefaria/Sefaria-Project/issues/4186 on 2026-11-29 (esafern).
     Permalinks pinned to master @ 45445db (2026-11-29). Repro checked live 2026-11-29.
     Scope from Sefaria's developer database dump of 2026-11-29 (index collection): 1,107 indexes
     have alternate-structure nodes of depth 0.
     Found by citenorm's full evaluation: 10 of 19,227 real citations can't be resolved because of it.
     Post everything below this comment.
     Checked 2026-12-27: #4186 open, no comments. Live, /api/name/Psalms, Book 1 3 and
     /api/name/Chizkuni, Noach 6:9 still answer 500; Genesis, Noach 6:9 still gives
     Genesis 9:18-10:32. -->

**Title:** Numbers after an alternate-structure title (a parasha, a Shulchan Arukh topic, a book of Psalms) give a 500 on the reader page and the API, or silently drop the extra numbers: `ArrayMapNode.get_ref_from_sections` doesn't check them against the node's depth

**1. A 500, on the reader page too** (production, today):

| request | result |
|---|---|
| `https://www.sefaria.org/Psalms,_Book_1.3` (reader page) | **500** |
| `https://www.sefaria.org/Shulchan_Arukh,_Orach_Chayim,_Laws_Upon_Awakening_in_the_Morning.2` (reader page) | **500** |
| `https://www.sefaria.org/Chizkuni,_Noach.6.9` (reader page) | **500** |
| `/api/name/Psalms, Book 1 3`, `/api/name/Psalms, Day 1 2` | **500** |
| `/api/name/Shulchan Arukh, Orach Chayim, Laws Upon Awakening in the Morning 2` | **500** |
| `/api/name/Chizkuni, Noach 6:9`, `/api/name/Chizkuni, Bereshit 38:9` | **500** |
| `/api/name/Midrash Aggadah, Noach 6:9` | **500** |
| `/api/texts/Chizkuni, Noach 6:9` | **500** |
| `/api/v3/texts/Chizkuni, Noach 6:9` | 404 (handled) |

The titles alone are fine: `Psalms, Book 1` is Psalms 1-41, `Shulchan Arukh, Orach Chayim, Laws Upon
Awakening in the Morning` is Shulchan Arukh, Orach Chayim 1-7, `Chizkuni, Noach` is Chizkuni, Genesis
6:9:1-11:31:3. Any number after one of them is a server error. In Sefaria's database dump of today,
**1,107 indexes** have such nodes: the Bavli's chapter structure (833 under Talmud), the Shulchan Arukh's
topics, Psalms' books and 30-day cycle, Sefer HaChinukh, Kitzur Shulchan Arukh, Pele Yoetz, Torah
commentaries with a Parasha structure (Chizkuni, Midrash Aggadah), and more. (Not every one is reachable
by its title in `/api/name` today, so not every one shows the 500; the ones above do.)

**2. A wrong passage, with no error** (production, today):

| request | result | what the numbers were |
|---|---|---|
| `/api/name/Genesis, Noach 6:9` | `is_ref: true`, **Genesis 9:18-10:32** | Genesis 6:9 is the first verse of Noach |
| `/api/name/Genesis, Noach 2:5` | `is_ref: true`, Genesis 7:1-16 | |
| `/api/name/Exodus, Ki Tisa 3:12` | `is_ref: true`, Exodus 33:12-16 | |
| `/api/name/Genesis, Noach 6` | `is_ref: true`, Genesis 9:18-10:32 (aliyah 6, as designed) | |

The Torah's parasha nodes have depth 1 (their address is the aliyah), so `Noach 6` is aliyah 6. But the
`:9` in `Genesis, Noach 6:9` is silently dropped, and a writer citing chapter and verse after the
parasha name is sent to a different passage. (Writers do cite that way: my test data, mined from
Mi Yodeya, has `Chizkuni, Bereshis 38:9`, `Midrash Aggadah, Bereshit 9:3`, `Chizkuni, Vayikra 15:13`.)

**Cause:** the alternate-structure branch of
[`Ref.__init_tref`](https://github.com/Sefaria/Sefaria-Project/blob/45445db22f00ab80e19facb6586452fa826c0526/sefaria/model/text.py#L2710-L2762)
parses the numbers after the matched title as sections and calls
`alt_struct_node.get_ref_from_sections(alt_struct_indexes)`, catching only `IndexError`:

```python
try:
    new_tref = alt_struct_node.get_ref_from_sections(alt_struct_indexes)
except IndexError:
    raise InputError(f"Sections {alt_struct_indexes} not found in {alt_struct_node.full_title()}")
```

[`ArrayMapNode.get_ref_from_sections`](https://github.com/Sefaria/Sefaria-Project/blob/45445db22f00ab80e19facb6586452fa826c0526/sefaria/model/schema.py#L1242-L1245)
walks `self.refs` by those numbers without checking how many levels the node has:

```python
def get_ref_from_sections(self, sections):
    if not sections:
        return self.wholeRef
    return reduce(lambda a, i: a[i], [s - 1 for s in sections], self.refs)
```

- **Depth 0** (a parasha of Chizkuni, a Shulchan Arukh topic, a book of Psalms): the node has a
  `wholeRef` and no `refs` (Chizkuni's index: `"nodeType": "ArrayMapNode", "depth": 0, "wholeRef":
  "Chizkuni, Genesis 6:9:1-11:31:3"`, no `refs`). `self.refs` raises `AttributeError`, which passes the
  `except IndexError` and becomes the 500.
- **Depth 1** (a parasha of the Torah: `refs` is the list of its 7 aliyot): the first number picks an
  aliyah; the second indexes into that aliyah's ref *string*, and the result is not checked, so the
  extra number is lost and the aliyah comes back.

> [2026-12-29: insufficient; see the correction at the top.]

**Proposed fix:** refuse more numbers than the node has levels, with the exception the caller already
handles:

```python
def get_ref_from_sections(self, sections):
    if not sections:
        return self.wholeRef
    if len(sections) > getattr(self, "depth", 0) or not getattr(self, "refs", None):
        raise IndexError(f"{self.full_title()} has no sections {sections}")
    return reduce(lambda a, i: a[i], [s - 1 for s in sections], self.refs)
```

Then `Psalms, Book 1 3` and `Chizkuni, Noach 6:9` are a normal "not a reference" (`is_ref: false`, a
404 page), and `Genesis, Noach 6:9` stops pointing at Genesis 9:18. Reading chapter and verse after a
parasha name as chapter and verse of its book (`Chizkuni, Bereshit 38:9` = Chizkuni, Genesis 38:9) would
be a separate, larger change; the TODO above that branch ("handle commentator on alt structure") may be
the same thought.

**Why it matters to API users:** a client can't tell this 500 from an outage. My citation
normalizer (https://github.com/esafern/sefaria-citation-normalizer) treats a 5xx as "Sefaria is
unavailable, try later", so these citations are retried forever and never resolve; and the depth-1
case returns a confident wrong answer that no client can detect.
