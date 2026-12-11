# Checkout Atlas

[ç®€ä½“ä¸­æ–‡](README.zh-CN.md) Â· [Interactive workbench](https://master-626.github.io/checkout-atlas/demo.html) Â· [Watch the walkthrough](https://master-626.github.io/checkout-atlas/#watch) Â· [Releases](https://github.com/Master-626/checkout-atlas/releases)

![Checkout Atlas â€” a portable release history, illustrated with the running workbench](docs/media/cover.png)

**Will this release still check out on your usersâ€™ machines?** Gate a pull request on *new* path hazards, trace a finding to the commit that brought it onto your release branch, then hand off a searchable offline report. No checkout, server, or runtime Python dependencies. Requires **Python 3.10+ and Git 2.45+** on PATH.

### Start with a real Git history

Download [the portable CLI](https://github.com/Master-626/checkout-atlas/releases/latest/download/checkout-atlas.pyz) or install the wheel from the [release](https://github.com/Master-626/checkout-atlas/releases). The installable command is `checkout-atlas`; the equivalent standalone invocation is `python checkout-atlas.pyz`. From a **trusted source copy**:

```sh
python -m pip install --no-index --no-deps .
python examples/history_demo.py relay.git
checkout-atlas gate --repo relay.git --base release-base --head release-candidate
# Expected exit 1: three regressions (directory alias, trailing dot, colon).
checkout-atlas gate --repo relay.git --base release-base --head release-fixed
# Expected exit 0: the regressions were repaired; one inherited device name remains.
checkout-atlas index --repo relay.git --ref main --db relay.sqlite
checkout-atlas query --db relay.sqlite --state active
checkout-atlas report --db relay.sqlite --out handoff.html
```

Open `handoff.html` directly in a browser. Select a finding to inspect its path spellings, commit transitions, and disposition; select a commit to inspect the changes there. Nothing is uploaded. The included Relay example is **fictional release data stored as actual Git objects**: eight first-parent commits and a real merge. There is also an [independent case from a public repository](docs/case-study/README.md).

<details><summary>Inspect the running Relay workbench</summary>

![Offline risk register and first-parent route](docs/media/workbench.png)

[Reading the offline report](docs/offline-report.md) Â· [Privacy before sharing](docs/privacy.md)

</details>

### The maintainer loop

| Question | Command |
|---|---|
| Does the staging **index**, not my working directory, introduce a regression? | `checkout-atlas gate --staged --base HEAD` |
| What landed on this release line? | `checkout-atlas index --repo PATH --ref main --limit 200 --db release.sqlite` |
| Which historical aliases no longer exist at the tip? | `checkout-atlas query --db release.sqlite --state resolved --rule alias` |
| Who is taking the remaining debt? | `checkout-atlas triage --db release.sqlite --id FULL_ID --status planned --owner release --note "Rename before packaging"` |
| What changed in that decision? | `checkout-atlas log --db release.sqlite --id FULL_ID` |
| Which analysis should I hand off? | `checkout-atlas runs --db release.sqlite`, then `report --run NUMBER --db release.sqlite --out handoff.html` |
| Can I page through a large finding register? | `checkout-atlas query --db release.sqlite --state all --offset 100 --limit 50 --format json` |

Use `query --limit N --offset N` to page through the deterministic result order; omitting both preserves the unbounded default. Use a full finding ID from `query`; `triage` replaces the whole disposition (status, owner, note). It **never** silences a gate. A report freezes current dispositions at export; re-export with `--force` to refresh. JSON is available on gate, query and report. Use one operator-owned SQLite index per project. A run identifies a first-parent lineage and horizon, not a clock-time scan.

### Pull-request gate

Run in a trusted workflow on Linux so a Windows checkout is not a prerequisite for detecting an invalid Windows name. This compares the PR merge candidate with the base commit; for head-only comparisons, select the exact head and base tree-ishes you intend. In production, pin this action to the full commit of a reviewed release.

```yaml
on: pull_request
permissions:
  contents: read
jobs:
  portability:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@d23441a48e516b6c34aea4fa41551a30e30af803
        with:
          fetch-depth: 0
          persist-credentials: false
      - uses: Master-626/checkout-atlas@v1.0.0
        with:
          base: ${{ github.event.pull_request.base.sha }}
          head: HEAD
```

Exit codes: **0** no new findings, **1** new findings, **2** invalid input or incomplete comparison. A missing base is not a passing comparison. Omit `--base` deliberately for a full audit against an empty baseline.

### What it does â€” and does not â€” prove

The path module flags case/Unicode aliases, Windows device names, forbidden characters, trailing spaces/dots, and non-UTF-8 names. Trees and staged indexes are read as NUL-separated paths: nothing checks out the target, imports its code, invokes builds, or reads file contents. History additionally reads commit headers and a truncated subject. This is a conservative **name policy**, not an OS emulator. It does not test binaries, dependencies, permissions, symlink targets, installer behavior, complete path lengths, or submodule contents.

A merge marks when a finding arrived **on this first-parent route**, not who originally wrote it. Hazards already present at the first sampled commit of a shallow/windowed history are *observed*, not attributed to that commit. A real root can establish introduction. [History model and SQL](docs/history.md) Â· [Architecture, recovery and safe operation](docs/architecture.md) Â· [Build & contribute](CONTRIBUTING.md).

MIT. The unpublished Git Pathgate engine is integrated with its original notice; competing tools were researched, not vendored. Implementation and documentation were developed with AI assistance. All visual previews use the running Relay fixture.
