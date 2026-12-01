# Follow a release through Relay

The [interactive offline report](../demo.html), [screen recording](walkthrough.mp4)
and [command transcript](walkthrough.txt) all come from the same **generated
public fixture**, not from a private repository or a staged screenshot. The
transcript includes expected nonzero gate exits. The silent recording has
burned-in English captions.

| In the recording | What to look for |
| --- | --- |
| Read the route | The first-parent route covers eight commits. The number of checkout risks rises from one to four and falls back to one. |
| Filter the register | Select **Historical only**, then search for `exports`. Only the restricted-character finding remains. |
| Follow the evidence | The export first appears **on main** at `da6cfc3`, a real merge. It originated on the side branch earlier; the report does not claim main authored it. |
| Locate the repair | In **Commits**, search for `Rename`. The change at `2efbc36` resolves the export's restricted colon. |
| Hand off the debt | Return to **Risk register** and select **Planned**. The remaining `legacy/AUX.txt` finding has an owner and a note. Governance does not change the gate result. |

## Rebuild from source

From the source root (with Python and Git), use a **new** destination:

```sh
python tools/demo_report.py relay-artifacts
```

Open `relay-artifacts/demo.html` directly. The directory also contains the bare
Git repository (`relay.git`), the SQLite database (`relay.sqlite`) and observed
CLI output (`walkthrough.txt`). To create only the bare repository, use
`python examples/history_demo.py relay.git`. The fixture uses Git tree objects
and fixed commit metadata; it never checks a colon, device name or trailing
dot out onto the host. Its tags `release-base`, `release-candidate` and
`release-fixed` are stable.

**Optional media tooling:** Install Playwright for Node and its Chromium
browser, ffmpeg with libx264, and Pillow. These are not Checkout Atlas runtime
dependencies. Run:

```sh
node tools/record_walkthrough.cjs relay-artifacts/demo.html relay-media fresh-capture
python tools/make_cover.py relay-artifacts/demo.html relay-media/workbench.png relay-media/cover.png
```

The recorder uses the actual exported report over `file://`, in an offline
browser context. It operates filters, types queries, follows commit links and
asserts the rendered results. An independent caption strip and cursor indicate
the actions. A wall-clock stream of captured browser frames is encoded as
H.264 MP4; the cover uses the actual browser screenshot. Set `CHROMIUM_PATH`
or `FFMPEG` if using explicit executable paths. Wall-clock timing, codecs and
locally installed fonts can change the media bytes between recordings.

## Recorded artifact checks

- Original overview screenshot: **1440 × 900**. Social/README cover: **1280 × 640**;
  title, screenshot crop and contrast were reviewed at **640 × 320**.
- Recording: **22.792 s**, **1280 × 900**, silent H.264/MP4 at **24 fps**. The
  capture contains 136 timed browser samples. ffmpeg decoded all **547** encoded
  frames with exit 0 (`ffmpeg -i walkthrough.mp4 -map 0:v -f null -`).
- Chromium **158.0.8127.38** opened the local MP4 in a real `<video>` element.
  Playback advanced beyond one second; seeking to the final segment reached
  `ended=true` with no playback error. This check concerns the files here, not
  availability through any particular public host.
- The report was independently regenerated with identical bytes. The five
  browser chapters assert the counts, active filters, selected commit, resolved
  transition and assigned owner. The captured CLI transcript records exit **1**
  for the candidate and **0** after cleanup against the same baseline.

| Asset | SHA-256 |
| --- | --- |
| `../demo.html` | `01ac317897fcb920e63c246e77fce20edc0f569f7be77b94f723f495b42c2c61` |
| `cover.png` | `29256fed73b8ce403eae486861b82242d10b3da77bba384bcdb5737fe3644025` |
| `workbench.png` | `26d41e4d7c1985acbbd7256cbd8d5fd438255c5e05ab3ae5a52f41f084eb66f1` |
| `walkthrough.mp4` | `e7f96981affd33b73988d7b4e2a387c8cff1cd9ceebeffc976b929f77df379df` |
| `walkthrough.txt` | `92f63faa8c18e6988630898cbda9716abe1c0903ba63ca3aaf0434dddce17e25` |
