# Why this exists

**A directory a maintainer did not notice could not be checked out on Windows.** In [OrFeed issue #81](https://github.com/ProofSuite/OrFeed/issues/81), a user reported a checkout problem. [PR #82](https://github.com/ProofSuite/OrFeed/pull/82) removes a trailing space from a directory name. One invalid component sat above 13 leaf paths; the leaf count did not change when the component was fixed.

| Public Git snapshot | Leaf paths | Flagged components | Descendant leaves affected |
| --- | ---: | ---: | ---: |
| [Before: 1009152](https://github.com/ProofSuite/OrFeed/tree/1009152ae6e2ca981378039dbbd997b632fec8f3) | 141 | 1 | 13 |
| [After: bfd7fe3](https://github.com/ProofSuite/OrFeed/tree/bfd7fe36d966a39f418d50069e1eed323ba1c58f) | 141 | 0 | 0 |

The affected prefix, JSON-quoted to make the final space explicit, was `"nodeJSAppExamples/basicArbExample "`. These numbers come from applying the shipped rules to both complete public Git trees, **not** from counting matching issue comments or running OrFeed. Independently rerun `python tools/verify_public_case.py` (network required); it checks commit/tree identities, non-truncation, counts, findings and the SHA-256 of sorted NUL-terminated path bytes. The [evidence file](orfeed.json) contains only hashes, counts, the one relevant path and public references. No third-party source is shipped.

### Which tool to use

- [pre-commit-hooks](https://github.com/pre-commit/pre-commit-hooks#hooks-available) offers focused case-conflict and illegal-Windows-name checks. Use these for fast contributor-side feedback. Atlas is designed for a different question: how does the proposed release compare with an exact baseline, where did a checkout hazard enter its release line, and what remains assigned?
- [git-sizer](https://github.com/github/git-sizer) measures repository size characteristics including maximum path length and depth. Use it for repository bloat or sizing a migration. Atlas does not replace those metrics; it links specific name-policy findings to snapshots, first-parent transitions and owner decisions.
- Native [git ls-tree](https://git-scm.com/docs/git-ls-tree) and [git ls-files](https://git-scm.com/docs/git-ls-files) are enough to list paths without checkout. Atlas adds equivalence grouping across directories, a baseline policy, persistent indexing, and an explorable handoff.

This case demonstrates one real failure mode, not demand statistics, adoption by OrFeed, or field evidence for every policy rule.
