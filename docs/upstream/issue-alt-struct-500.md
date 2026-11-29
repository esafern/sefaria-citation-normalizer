<!-- Draft NEW issue for https://github.com/Sefaria/Sefaria-Project/issues (NOT POSTED).
     Permalinks pinned to master @ 45445db (2026-11-29). Repro checked live 2026-11-29.
     Found by citenorm's full evaluation: 10 of 19,227 real citations can't be resolved because of it.
     Post everything below this comment. -->

**Title:** A parasha reference followed by a chapter or verse is a 500 (reader page, `/api/name`, `/api/texts`): `ArrayMapNode.get_ref_from_sections` raises `AttributeError` on a depth-0 node

**Repro** (production, today):

| request | result |
|---|---|
| `https://www.sefaria.org/Chizkuni,_Noach.6.9` (the reader page) | **500** Internal Server Error |
| `/api/name/Chizkuni, Noach 6:9` | **500** |
| `/api/texts/Chizkuni, Noach 6:9` | **500** |
| `/api/v3/texts/Chizkuni, Noach 6:9` | 404 (handled) |
| `/api/name/Chizkuni, Noach` | 200, `is_ref: true`, `Chizkuni, Genesis 6:9:1-11:31:3` |
| `/api/name/Chizkuni, Genesis 6:9` | 200, `is_ref: true` |

The same happens for any parasha of Chizkuni (`Chizkuni, Bereshit 38:9`, `Chizkuni, Lech Lecha 12:1`,
`Chizkuni, Vayikra 15:13`), with a chapter alone (`Chizkuni, Noach 6`), and in other books with a
"Parasha" alternate structure (`Midrash Aggadah, Noach 6:9`). Writers cite this way when they use the
Hebrew name of the book, which is also the name of its first parasha: `Chizkuni, Bereshis 38:9`
means Genesis 38:9.

**Cause:** the alternate-structure branch of
[`Ref.__init_tref`](https://github.com/Sefaria/Sefaria-Project/blob/45445db22f00ab80e19facb6586452fa826c0526/sefaria/model/text.py#L2710-L2762)
matches the parasha title, parses the numbers after it as sections, and calls
`alt_struct_node.get_ref_from_sections(alt_struct_indexes)`, catching only `IndexError`:

```python
try:
    new_tref = alt_struct_node.get_ref_from_sections(alt_struct_indexes)
except IndexError:
    raise InputError(f"Sections {alt_struct_indexes} not found in {alt_struct_node.full_title()}")
```

[`ArrayMapNode.get_ref_from_sections`](https://github.com/Sefaria/Sefaria-Project/blob/45445db22f00ab80e19facb6586452fa826c0526/sefaria/model/schema.py#L1242-L1245)
indexes into `self.refs`:

```python
def get_ref_from_sections(self, sections):
    if not sections:
        return self.wholeRef
    return reduce(lambda a, i: a[i], [s - 1 for s in sections], self.refs)
```

A parasha node is an `ArrayMapNode` of depth 0, with a `wholeRef` and no `refs` (Chizkuni's index:
`"nodeType": "ArrayMapNode", "depth": 0, "wholeRef": "Chizkuni, Genesis 6:9:1-11:31:3"`, no
`refs` key). So any numbers after the parasha name reach `self.refs`, raise `AttributeError`, pass the
`except IndexError`, and surface as a 500. (On a node of depth 1, more numbers than its depth would
index into a ref string instead, which looks equally unintended.)

**Proposed fix** (either):
- in `ArrayMapNode.get_ref_from_sections`, refuse sections the node doesn't have, with the exception
  the caller already handles:

  ```python
  def get_ref_from_sections(self, sections):
      if not sections:
          return self.wholeRef
      if len(sections) > getattr(self, "depth", 0) or not getattr(self, "refs", None):
          raise IndexError(f"{self.full_title()} has no sections {sections}")
      return reduce(lambda a, i: a[i], [s - 1 for s in sections], self.refs)
  ```

- or catch `(IndexError, AttributeError, TypeError)` at the call site in `__init_tref`.

Either way `Chizkuni, Noach 6:9` becomes a normal "not a reference" (`is_ref: false`, 404 on the
reader page) instead of a server error. Reading the numbers as chapter and verse of the parasha's
book (so that `Chizkuni, Bereshit 38:9` resolves to `Chizkuni, Genesis 38:9`) would be a separate,
larger change; the TODO above that branch ("handle commentator on alt structure") may be the same
thought.

**Why it matters to API users:** a client can't tell this 500 from an outage. Our citation
normalizer (https://github.com/esafern/sefaria-citation-normalizer) treats a 5xx as "Sefaria is
unavailable, try later", so these citations are retried forever and never resolve; a 404 or
`is_ref: false` would let it move on to other spellings.
