# Architecture & operational boundaries

```text
                         local Git objects / index
                                  |
                    tree or index paths (bytes)
                                  |
PR base vs candidate --------> pathgate.rules <------ first-parent commit walk
     |                        scan + compare                     |
 0 / 1 / 2                                             immutable tree cache
                                                               |
                                                  one SQLite file per project
                                                       |               |
                                                dispositions/log   run events
                                                       |               |
                                                       +--- export ----+
                                                        offline HTML/JSON
```

**Three separate notions of state.** The gate compares two explicit snapshots, not a guessed merge base. The history engine records events on a selected first-parent route, not on a global timestamp timeline. Governance is a local human decision, not evidence that Git changed. A shrinking alias group can be a history change without being a new gate regression.

**Names and object boundaries.** Worktree files, blob contents, symlink destinations, submodule contents and LFS objects are not inspected. Paths come from local Git plumbing with NUL delimiters. Rule matching works component by component: NFC → casefold → NFC is an approximation, not the OS or volume's actual collation. A problematic directory is counted once even if many leaves are below it. An alias ID groups canonical paths; ordinary finding IDs preserve the original path. A rename may therefore yield a resolution plus an introduction. No fuzzy blame is attempted.

**Execution and trust.** Use a maintained Git and Python on a trusted PATH, and run the installed CLI or verified zipapp from a trusted working directory. In particular, do not run `python -m atlas`, a build backend, a local action, or a demo script from an untrusted checkout. For PRs, reference the trusted action by release SHA, never the target's `uses: ./` or `pull_request_target` plus untrusted code. The local action in *this project's own CI* exists to test the implementation. The Git reader sets no-lazy-fetch, disallows transports, disables fsmonitor and replacement objects, and does not initialize submodules. Existing repositories, Git installations and local object-store integrity remain trust boundaries; use OS-level isolation when examining untrusted inputs under resource constraints.

**Privacy.** Use only an operator-created DB, preferably outside the audited directory. One DB contains more than an exported run; never distribute it by default. HTML/JSON includes path spellings, Git object IDs, limited commit subjects, owner and notes. Search filters only affect the view, not the embedded data. No server, telemetry, CDN, external font, or tracker is required by the workbench. There is no authentication or anonymization layer. A release engineer decides where the output goes.

### Recovery playbook

| Symptom | Expected behavior | Recovery |
|---|---|---|
| Missing base revision in CI | Gate exits 2; not a clean bill of health | Populate exact base and head locally (e.g. fetch depth 0 on a trusted runner); rerun same comparison. |
| Windows cannot check out a candidate | Checkout itself fails before a local hook can start | Audit a bare or no-checkout clone on a suitable volume; remediate names on a compatible host. |
| Shallow clone or short scan window | Boundary shows **observed**; cannot infer earlier origin | Deliberately deepen outside Atlas, or raise `--limit`, then index again. Keep both runs to compare. |
| Unmerged staged index | Gate exits 2 rather than arbitrarily selecting a stage | Resolve conflicts, or audit a named commit instead. |
| Active finding was accepted by an owner | Still active in vision of Git, never whitelisted by gate | Compare with the agreed baseline; record or update plans independently. |
| Forced branch update, moved clone or changed Unicode policy | A new tip creates a separate run; another repo location or policy rejects reuse | Query the original run number, or use a fresh database for the new location/runtime. |
| Output already exists | Report export refuses to clobber it by default | Choose a new filename; use `--force` only to replace an intended report. |

**Scale.** Each previously unseen tree is listed in full; equal tree IDs are reused within the DB. Limit the initial window on very large repositories. Findings are materialized in memory for comparison and a report embeds its complete selected run. The UI is for bounded release investigations, not unlimited multi-repository telemetry. Commit subjects are truncated display labels; object IDs are authoritative.

See [storage and event semantics](history.md) and [the offline viewer](offline-report.md).
