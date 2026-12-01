# Reading a lineage, not guessing a culprit

Atlas answers **“when did this checkout hazard first appear on the selected release line?”**
It does not identify the author responsible, run a historical build, or determine the
first appearance anywhere in the graph. In a merge, an issue absent from parent 1 and
present in the merge tree enters this line **at the merge**. Index the side ref
separately to investigate what happened there.

## What one run contains

1. Resolve the supplied ref once to a complete commit object ID. Walk its original
   first-parent headers, never sorting by timestamp or trusting a previous run's tip.
   A Git replacement ref does not alter the walk.
2. Observe at most the selected number of commits (default 100; range 1–10,000).
   Record the oldest edge as one of three boundaries:

   | Boundary | What the oldest record proves |
   | --- | --- |
   | `root` | The actual commit has no parents. Its findings were introduced at repository root on this line. |
   | `window` | The commit has a parent outside the chosen limit. Its findings were *observed*, not proven new. |
   | `shallow` | Git marks this commit as shallow and it has a parent. Its findings were *observed*, not proven new. |

3. Enumerate raw NUL-separated leaf paths of each previously unseen tree using
   `ls-tree`. A directory-level finding is a component, not a count of every
   descendant. Gitlinks and symlinks contribute their names, not their targets.
4. Compare adjacent snapshots in oldest-to-newest parent order. Events are
   `observed`, `introduced`, `changed` (alias membership changed), or `resolved`.
   A recurrence after resolution produces another introduction. An alias group
   shrinking from three spellings to two remains a hazard; *changed* is not a new
   issue or a resolution. The baseline PR gate decides regressions separately.
5. Publish the run, event rows, and newly observed tree/commit data in **one SQLite
   transaction**. A missing required tree or parent aborts that run; a previously
   completed run stays usable. Identical ref, tip, limit, oldest commit and boundary
   reuse the original run ID. After deepening a shallow clone, index again: an
   expanded window receives a separate run ID.

Commit subjects are display labels (first line, at most 1,024 UTF-8 input bytes,
replacement characters on decode errors). Dates are best-effort committer timestamps
in UTC; parent IDs, not clocks or labels, determine event order. Missing or malformed
timestamps may have an empty date. Standard 40- and 64-hex Git object IDs are accepted.

## Durable local index

Use an **operator-owned** SQLite file, preferably outside the audited checkout. Do not
open an untrusted database from a pull request. Each index is bound to the resolved
Git *common directory* and the detector/Unicode version: sibling worktrees can share
it, unrelated local clones cannot. If the checkout is moved or replaced, or the
policy's Unicode version changes, start a new index. Old runs can still be exported
without Git. A DB contains path spellings, refs, commit subjects, owners and notes:
review these before sharing any database, JSON or HTML. It does not contain blob
contents, remote URLs, credentials, author emails or the plaintext common directory
as collected fields. Free-text subjects and notes can themselves contain sensitive data.

- `runs` and ordered `run_commits` select the scope of **every history query**.
- `commits` and `trees` pool immutable objects across runs; `tree_findings` stores
  JSON path spellings per tree. No checked-out working tree is needed.
- `signatures` assigns 64-hex IDs to rule + raw component path, or rule + canonical
  component path for alias groups. Renames to a different identity are not followed.
- `events` records adjacent evidence inside each run (`seq` starts at zero). A
  resolution row stores the paths known immediately before disappearance.
- `governance` holds the latest operator disposition per finding; `governance_log`
  preserves every edit in recorded order. States `open`, `planned` and `accepted`
  do not change Git evidence, suppress a gate, or falsely mark an issue resolved.
  Historical reports reflect **current** triage, not a reconstructed past owner.

Examples with the standard SQLite shell; bind the selected run explicitly:

```sql
SELECT id, ref, substr(tip, 1, 12) AS tip, boundary, "limit"
FROM runs ORDER BY id DESC;

SELECT e.seq, substr(e.oid, 1, 12) AS commit_id, e.kind, s.rule, e.paths
FROM events AS e JOIN signatures AS s ON s.id = e.finding_id
WHERE e.run_id = 1 AND s.rule = 'windows-device' ORDER BY e.seq, e.finding_id;

SELECT g.status, g.owner, g.note, s.rule
FROM governance AS g JOIN signatures AS s ON s.id = g.finding_id
WHERE g.status = 'planned';

SELECT at, status, owner, note FROM governance_log
WHERE finding_id = 'COPY_THE_FULL_ID_HERE' ORDER BY id;
```

## Embedded API

```python
from atlas import history

run = history.index("/path/to/checkout", "atlas.sqlite", ref="HEAD", limit=80)
window = history.report("atlas.sqlite", run)
for item in window["findings"]:
    if item["active"] and item["rule"] == "alias":
        history.triage("atlas.sqlite", item["id"], "planned", "release", "Rename in next PR")
        print(history.log("atlas.sqlite", item["id"]))
print(history.runs("atlas.sqlite"))
```

Use `report(db, run_id)` for a fixed scan scope. Omitting `run_id` selects the
last newly inserted run, not the most recent commit date or last cache hit.
`findings[].first_seen` / `last_seen` are **in-window** observations, not global
introductions or resolution commits. `active` means present at this run's tip.
Use the events to distinguish a first observation from a proven introduction.

## I/O and recovery limits

- History needs local Git **2.45+** for `cat-file --batch-command`. Commit type and
  metadata size are checked before requesting contents; commits above 16 MiB are
  rejected. Blob contents, checkout filters, diff drivers and submodule code are
  not used. Git transports and replacement objects are disabled. Missing partial
  clone trees are never silently treated as clean. Fetch/deepen using your own
  trusted workflow, then repeat the same command.
- The commit window bounds history depth, **not** total path count. Each new tree's
  raw names and trie are scanned in memory; branches with large, distinct trees
  may need substantial RAM and time. Views/export of very large windows may also
  be large. Start with a shorter explicit limit.
- Each reader sees a consistent SQLite transaction. Only one writer indexes or
  triages at a time; if busy, wait and retry. Read-only reports never create an
  absent DB. An unrelated SQLite schema or unsupported format is rejected rather
  than migrated in place. Back up via SQLite's backup API or copy the closed DB.
