# Lessons learned

_What the 2026-11-23/24 sessions taught about building this normalizer. Read
alongside `HANDOFF.md` ("Current status"). Each lesson names the incident that taught it._

1. **Measure correctness, not "something resolved."** `benchmark.py` reported 83% for
   months while 7 of those "resolved" citations linked to the wrong text. For a system
   whose promise is "unlinked, never mislinked", wrong links are the number to track.
   *Now:* `benchmark.py --strict` fails on any WRONG.

2. **Check against labels you didn't make.** The first guard looked perfect on the old
   benchmark (0 wrong); the web pairs immediately found 29 more wrong links. 32 of the 139
   benchmark rows had been labeled by our own rules, so the benchmark was partly scoring
   the rules against themselves (one of those labels was simply wrong: `Sh'mot 19`).

3. **People who link to Sefaria label the data for free.** Link text is the citation as a
   human wrote it; the href is the right answer. Mi Yodeya, Wikipedia and other Stack
   Exchange sites gave ~20k labeled pairs in an afternoon, with no manual or LLM labeling,
   from openly licensed, bulk-downloadable sources.

4. **"Closest title" suggestions change meaning in predictable ways.** Asking `/api/name`
   to canonicalize a name returns completions that *drop* words (Palagi, Tosfot), *add*
   them (`, Prefatory Remarks`, `Sefer`, `I`), *reorder* them (Arukh HaShulchan -> Shulchan
   Arukh), *add numbers* (`, Part 1`), or *pick an edition* through an alt title (Noda
   BiYehudah **I**). Each failure mode became an explicit check in `_keeps_all_words`.
   Canonicalization may change spelling and casing, never meaning.

5. **Every fix gets run against the whole test set, not just its motivating case.** My
   own fixes introduced new mislinks three times: allowing `Sefer` to be added (*Sefer
   Yesodei HaTorah* is a different book), Hilchot -> Rambam (the Baal HaTanya also wrote a
   *Hilkhot Talmud Torah*), and quoted `Y"D` reaching the bare-section rule. All were
   caught only by re-running the broad data.

6. **Over-generating rewrites is safe; choosing between meanings is not.** A rewritten
   candidate only counts if Sefaria verifies it exactly, so a bad rewrite just fails to
   resolve. Mislinks come from *choices*: a section (`YD` -> Shulchan Arukh or Tur?), an
   edition, I vs II Samuel, Mishnah vs Bavli. When the text doesn't make the choice, leave
   it unlinked. Where convention makes a choice usually right (bare sections: 87% Shulchan
   Arukh), measure it and make it an explicit owner decision, not a silent default.

7. **Bounded lists are fine; open-ended spelling lists aren't.** The 24 Tanakh book names
   and a handful of abbreviations are finite and stable, so a table is right. Tractate
   and section spellings are an open tail, so they're resolved through Sefaria's own
   titles and completions instead. When a name is also something else (Shoftim is a
   parasha; Yonah is a person), restrict where the table applies or leave the name out.

8. **Separate label noise from errors, or the errors get buried.** Writers link the
   commentary they were reading, use Christian verse numbering, cite one place and link
   another, or make typos. A `label_noise` bucket (same location, differing only by
   something the writer didn't say) kept the WRONG list down to real problems.

9. **Read the raw data before trusting a filter.** Hand-reading 40 random pairs exposed
   prose link text (`writes`, `cattlemen`), double-encoded URLs (`%252C`), `sefaria.org.il`
   links, and abbreviation-only anchors (`S"A O"C`) that the first filter rejected.

10. **Keep the evaluation sample stable.** Adding a source silently reshuffled the sample
    twice (a shared random state, then alphabetical dedup credit). Before/after numbers on
    different samples mean nothing. Existing sources now come first in a fixed order, and
    a check confirms the original 1,000 rows survive.

11. **Every external service has its own limits; respect them.** The Common Crawl CDX
    index timed out on every query; Stack Exchange's API stops at page 25 without a key
    (slide the date window instead) and returns throttling errors as HTTP 400; Quora's
    robots.txt forbids AI use; Reddit's terms are restrictive. Serial pacing, honoring
    backoff, bulk dumps over crawling, and checking robots.txt kept every source usable.

12. **A Sefaria API quirk is often a Sefaria bug worth reporting, with data.** The case
    sensitivity of `Ref()` was already a 2022 issue (#1016). What a report
    can add is the cause in their code, the scope (every Ref endpoint, including their own
    linker), and a full check that a fix is safe: all 1,097 case-variant groups resolve to
    one text each. That check also turned up two more unreachable title families
    (lowercase-initial, hyphenated).

13. **Concurrent jobs must not share a writable cache.** A background full run and a
    sample run shared one resolver cache file. Each loaded it at start and overwrote it on
    save, so either could write back answers computed by older code, and the other then
    reported them as current. Give every run its own cache (keyed by its output) and
    clear it whenever the code it caches changes.

14. **Stop background processes by PID, never by pattern.** `pkill -f "web_pairs.py eval$"`
    meant for one job also killed another with the identical command line, losing hours
    of a full run. `ps`, pick the PID, `kill <pid>`.

15. **Autocomplete is not a lookup.** `/api/name` completions are ranked for humans
    typing, not for canonicalization; the right title is often in Sefaria's title list
    but not in the top suggestions. Matching against the full title list, with the same
    guard and live verification, recovers these without guessing.

16. **Coarse labels make a benchmark flatter itself.** Labels derived from the old rules
    (`Genesis 1:1 (SP)` labeled "Genesis 1") scored coarse answers as "correct". Relabeling
    to what the text actually says turned 7 apparent successes into visible "coarser"
    results, which were then fixed (precise-first candidate order, verse-part letters).

17. **Check what users will actually see, in a real browser.** The demo looked right in its
    tests but a rendered screenshot showed a link in the browser's default blue (unreadable in
    dark mode), quoted examples that read badly, and, worse, a one-hour cache header on the page
    itself, which made Chrome show a stale copy after an update. The visitor-facing page is now
    served `no-cache`; only images are cached. Test screenshots must use a fresh browser profile.

18. **Respect another project's process when contributing to it.** The Girsa demo has an operator
    role, a stability-first rule and a go that only the reviewer can give. An outside session
    prepares a self-contained archive, checks and a deploy guide, and hands off; it doesn't send
    messages under a role it doesn't hold, or touch that repository.

19. **A message to another role must stand on its own.** Asked to have an operator "commit and
    push", I offered "Commit and push your current work." The operator doesn't know this role's
    work, so that message is useless: it needs the repository, branch, commit range, what's in it,
    the test status and what to leave alone. And an action the owner must take belongs in the
    reply's closing summary, not mid-text where it scrolls away.

20. **Measure every rule against the whole set, then let the data remove rules too.** Tonight's
    spelling rules were each motivated by one failure; the full run showed a short-word vowel rule
    that blocked real spellings (Bovo, Odom) and prevented nothing, and a loose tractate match that
    let an abbreviation (Makhsh.) pass for Makos. Rules made from failures fit the data they came
    from; a held-out set (`pipeline/holdout.py`) is the check that they generalize.


21. **Ask the live system what it does; a stored record says what it did once.** We said Sefaria's
    linker read "Igrot Moshe OC 4:72" as Shulchan Arukh OC 4:72. The evidence was a reference in
    Sefaria's webpages records for that Halachipedia page, matched to the footnote because "4:72"
    appears nowhere else on it. Two inferences, neither checked: that the records show the current
    linker (they gather references from older linker versions and older page texts; a recent
    `lastUpdated` doesn't make every reference recent), and that this footnote produced that
    reference. We checked the consequence instead (siman 4 has 23 se'ifim) and called it verified.
    One live find-refs call on the footnote would have shown the linker declining to link it.
    *Now:* any claim about what another system does gets reproduced against that system, live,
    before it's reported; derived data carries its date and source, and checks test the claim
    itself, not what would follow from it.

22. **Before blaming the writers or the other system, read the source and our own cleanup.** We
    said 81 citations crashed find-refs because writers left a parenthesis unclosed, and a
    our notes called the 2026-12-22 linker run "one citation per request" and gave
    pattern counts as causes. Our own `clean_anchor` had cut the ")" (the pages have it), the
    run sent 25 per request, and the patterns were the first regular expression to match, not
    tested causes (#123). *Now:* a claim about where data came from is checked against the page;
    a run's method is read from its code or log; a cause is a label until removing it changes
    the answer.

23. **A cause filed with another project is traced, not assembled; a fix is run or marked
    untested.** Sefaria #4186 gave a cause and a fix as facts. We had reproduced the symptoms
    live, then quoted the caller and `ArrayMapNode.get_ref_from_sections` and assumed "6:9"
    reached the mapper as two numbers. `Ref.__get_sections`, between them, passes on only one;
    for depth 0 the error comes earlier still, in `address_regex`. The code was the same at the
    commit we cited. The proposed guard was never run and not labeled untested. The report
    contradicted itself: if "6:9" reached the mapper as two numbers and the second indexed into
    the aliyah's ref string, the answer would be one character (`"Genesis 9:18-10:32"[8]` is
    `"9"`), not the whole aliyah the live site returned. Working the one example by hand would
    have shown the cause was wrong. A commenter found it a month later; our recheck of 2026-12-27 looked at the symptoms only. Rechecking
    the older drafts the same way found two more (#1016: the linker blamed on `Ref()`, which it
    uses only as a fallback; a fix offered untested). *Now:* before a cause is filed, one
    failing input is traced through every step, with a traceback or a run where possible; a
    proposed fix is run on the failing cases, or labeled "untested"; a recheck rechecks the
    cause, not only the symptoms. The rule is 24.

24. **Reports to other projects: symptom, cause and fix are three claims, each with its own
    evidence** (the reviewer, 2026-12-29, #172; proposed to Mishmeret too).
    1. Symptom: reproduce it on the live system. Give the date, the exact input and the output.
    2. Cause: follow one failing input through every step, from entry to the wrong result,
       writing down the value each step passes on. The end must match the output seen,
       exactly. Use a traceback or a run where you can. If any step was assumed, write
       "likely cause, not traced".
    3. Fix: run it on every case in the report, and on a few that work today and must keep
       working. If you can't, write "untested" beside the fix itself.
    4. Second reader: before filing, someone other than the author checks the cause and the
       fix against the source, not against the report.
    5. Recheck: say which of the three was checked again. "Still broken" says nothing about
       the cause.

    A good bug report needs only the symptom. Leave out a cause or fix you can't support.
    *Why:* we filed #4186 with real symptoms but a wrong cause and a fix that didn't work, both
    stated as fact. We had read the function we suspected, but not the step before it, and the
    report's own explanation gave a different output from the one we saw (23). An outside
    reader found the mistake a month later.

25. **A loose match over a fixed list is safe only against the words it meets, not the list.**
    The Bible-name and tractate matches were called safe because their targets (20 names, 63
    tractates) are unlike each other. Nobody counted the words outside the lists that fall
    into the same shapes: Yereim (Sefer Yereim) became Jeremiah, Yehashaya Joshua, Shik (Maharam
    Shik) Sukkah, and Shach, Shmita and Zachor joined tractates and books too (audit
    2026-12-30). *Now:* a loose match also checks what its shape drops (the ending, the vowels
    at either end), and a change to one is measured over every stored citation string, word by
    word as well as answer by answer.
