# Reading an offline report

The HTML file is a point-in-time view of **one indexed first-parent route** and the governance annotations present at export. It does not poll SQLite. You can move the file to a machine without Git, Python, a checkout or a network connection; open it in a browser with JavaScript enabled.

## Follow a change

1. Read the scope below **Checkout history**. A root start differs from a history-window or shallow-clone boundary. A finding already present at an incomplete boundary is *observed*, not proven to have been introduced there.
2. The line plots finding counts per commit, not counts of affected files. The horizontal axis is commit order, not elapsed time. Select a stop on the plot, or use the keyboard-accessible **Commits** list, to inspect its tree and changes. Long routes use bucket minima and maxima for drawing; the commits list retains every indexed commit.
3. In **Risk register**, select **At tip** to prioritize what is still present, or **Historical only** to investigate past incidents. Search paths, rule names, owners or notes; rule and status filters combine with the search. **Clear filters** restores all records.
4. Select a finding. Its latest observed spellings, current governance annotation and chronological transitions appear in **Finding detail**. A commit link opens that precise snapshot; **Inspect finding** in a commit returns to the register. In an alias-membership change, commit detail lists the previous and updated spellings separately.
5. To hand off ownership, copy the full **Finding identifier** from its expandable detail, update the SQLite index through the CLI and export a fresh HTML. Changing the display filter or reading a report never changes the index or bypasses a gate.

## What can be shared?

This is a standalone file, **not a redacted report**. It contains the ref, commit subjects and identifiers, path findings (including resolved ones), owner and note fields. Search and filters only change what is shown. Review the complete contents before distributing; avoid private paths or sensitive notes in a public export.

The data is escaped separately from executable code. Script/style hashes and a content security policy prohibit outbound connections. The UI displays undecodable bytes as `\xNN`, selected invisible/control characters as `\uNNNN`, and trailing spaces as `␠`. These are display conventions; the underlying export preserves the original spellings.

**Print view** prints the selected record (not the entire filtered table). For automation or lossless machine-readable interchange, use the JSON export instead.
