"""Portable-name policy for Git tree paths. No checkout or filesystem access.

Alias matching is a conservative Unicode policy, not an emulator for any one
OS: normalize each component to NFC, casefold, and normalize to NFC again.
"""

from collections.abc import Iterable
import unicodedata


_DEVICES = {
    "CON", "PRN", "NUL", "AUX",
    *(f"{base}{n}" for base in ("COM", "LPT") for n in "123456789¹²³"),
}
_FORBIDDEN = frozenset('<>:"\\|?*')


def _key(name: str) -> str:
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", name).casefold())


def _issues(name: str):
    if any("\udc80" <= c <= "\udcff" for c in name):
        yield "non-utf8"
    # Device names are matched before the first period, including on directories.
    # Conservatively ignore trailing ASCII spaces in that stem ("NUL .csv").
    # No NFKC equivalence, leading-space trimming, or COM0/COM10 matching.
    if name.partition(".")[0].rstrip(" ").upper() in _DEVICES:
        yield "windows-device"
    if any(c in _FORBIDDEN or ord(c) < 32 for c in name):
        yield "windows-character"
    if name.endswith((" ", ".")):
        yield "windows-trailing"


def _order(finding: dict):
    return finding["rule"], finding["paths"]


def scan(paths: Iterable[bytes]) -> list[dict]:
    """Return unique findings, sorted by rule and by original path spelling.

    Each input is one raw, nonempty Git tree entry; slash is the only separator.
    Non-UTF-8 names are returned with surrogateescape to preserve Git's bytes.
    """
    # Two tries: one for original spellings, one for canonical paths. A node's
    # integer parent represents its whole ancestor chain without storing an
    # expanded string for every prefix. Child canonical IDs are shared even
    # when the parents differ only in case/normalization.
    nodes = [(0, "")]
    canonical = [0]  # raw node id -> representative canonical node id
    raw_edges: dict[tuple[int, bytes], int] = {}
    canonical_edges: dict[tuple[int, str], int] = {}
    aliases: dict[int, list[int]] = {}
    hits: list[tuple[str, list[int]]] = []

    for path in paths:
        if not isinstance(path, bytes):
            raise TypeError("Expected Git path entries as bytes.")
        parent = 0
        for part in path.split(b"/"):
            if not part:
                raise ValueError("Expected a nonempty relative Git path with no empty components.")
            edge = (parent, part)
            node = raw_edges.get(edge)
            if node is None:
                node = len(nodes)
                name = part.decode("utf-8", errors="surrogateescape")
                nodes.append((parent, name))
                raw_edges[edge] = node
                key = (canonical[parent], _key(name))
                representative = canonical_edges.setdefault(key, node)
                canonical.append(representative)
                if representative != node:
                    aliases.setdefault(representative, [representative]).append(node)
                for rule in _issues(name):
                    hits.append((rule, [node]))
            parent = node

    hits.extend(("alias", ids) for ids in aliases.values())
    # Construct the full prefix only when there is a finding to report.
    def path_for(node: int) -> str:
        pieces = []
        while node:
            node, name = nodes[node]
            pieces.append(name)
        return "/".join(reversed(pieces))

    findings = [{"rule": rule, "paths": sorted(path_for(n) for n in ids)}
                for rule, ids in hits]
    return sorted(findings, key=_order)


def new_findings(current: Iterable[dict], baseline: Iterable[dict]) -> list[dict]:
    """Compare reports returned by scan(). A shrinking alias group is not new."""
    known = set()
    membership = {}
    for finding in baseline:
        paths = finding["paths"]
        if finding["rule"] == "alias":
            # Sharing one frozen set per group avoids quadratic storage and
            # pairwise comparisons. A raw prefix belongs to one canonical key.
            group = frozenset(paths)
            for path in group:
                membership[path] = group
        else:
            known.update((finding["rule"], p) for p in paths)
    result = []
    for finding in current:
        paths = finding["paths"]
        if finding["rule"] == "alias":
            old = membership.get(paths[0])
            is_new = old is None or any(path not in old for path in paths)
        else:
            is_new = any((finding["rule"], p) not in known for p in paths)
        if is_new:
            result.append(finding)
    return sorted(result, key=_order)
