# Privacy and trust boundaries

## What each operation reads or writes

| Operation | Inputs | Persistent output |
| --- | --- | --- |
| `gate` (tree) | Locally available Git refs and recursive entry names, including directory prefixes inferred from leaf paths | Report on stdout; the Action normally writes the comparison to its GitHub step summary |
| `gate --staged` | Names from the local Git index and conflict stages, optional baseline tree | Same CLI comparison; unstaged file content is not read |
| `index` | Commit metadata on one first-parent route, tree names, shallow boundary | Operator-selected SQLite file: commit IDs and labels, paths with findings, events and run provenance |
| `triage` | An existing finding ID and the status, owner and note you provide | SQLite current disposition **and append-only decision history**; updating a note does not erase older notes |
| `query`, `runs`, `log` | Operator-owned SQLite index | Matching records on stdout |
| `report` | One indexed run and current annotations | HTML or JSON written to the path you specify; no automatic upload |

These commands do not need a token or a service. They do not check out blobs, run target build scripts, import target packages, inspect symlink targets or descend into submodule repositories. To obtain missing history, fetch from a trusted remote separately and rerun. Indexing may use significant memory or disk on very large histories: start with a small `--limit` and give CI jobs a timeout.

## Operating on someone else's project

- Use a current, trusted installation of Git and Python, and a trusted `PATH`. Install this tool from a reviewed release; do not use an untrusted project's Python modules to start it.
- Audit a local clone **you created** in a trusted operating environment. Do not treat an arbitrary archived `.git` directory, local Git configuration, replacement executable or unknown SQLite file as a sandbox. Do not relax Git's repository ownership checks globally.
- Put SQLite files and private reports **outside the audited worktree**. Ignore rules are convenience, not an access control. Keep backups with the same permissions. The index binds to the repository location; use a new index after moving/cloning a repository.
- In GitHub Actions, use a reviewed and SHA-pinned remote copy of the Action from a trusted workflow. Do not check out an untrusted PR and execute its local action with privileged credentials. The gate needs no write token or secrets. Disable checkout credential persistence. Review displayed path names before posting logs or summaries externally.
- Set the `repository` action input to an operator-selected checkout on the runner; absolute local paths are intentionally supported. Pin the precise baseline and candidate commits when a branch name can move. An explicitly requested but missing ref returns an error rather than a clean scan; omitting the baseline intentionally selects a full audit.

## Before handing off an export

The file includes branch/ref labels, commit IDs, commit subjects, historical filename hazards and current governance notes. A screenshot or exported HTML can expose names even when it contains no source contents. **Browser filters do not redact the underlying file.** A SHA identifies an object; it does not anonymize it.

Use a deliberately public fixture for demos. Do not place private indexes, Git directories, live credentials or customer reports in release archives. If you require partial or redacted disclosure, prepare a separately reviewed artifact rather than sending the full offline report. See [Reading an offline report](offline-report.md).
