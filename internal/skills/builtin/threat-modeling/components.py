#!/usr/bin/env python3
"""Per-component expansion for the STRIDE / LINDDUN analysis file.

Companion script for the `threat-modeling` skill's framework-analysis phase.
`scaffold.py` writes ONE `<!-- PENDING: component-sections -->` marker for the
whole per-component part of `2-<framework>-analysis.md`. That is a single
multi-thousand-token job (every component x three tiers x an 8-column table),
and a small local model either truncates it or never starts it (it keeps
researching instead). This script turns it into small, independent units:

  expand   RUN_DIR   Replace the one marker with, for every Key Component in
                     0.1-architecture.md, a `## <Component>` section holding
                     four keyed markers: `component-<slug>-meta` (trust
                     boundary + data flows) and `component-<slug>-t1/-t2/-t3`
                     (one per tier). Idempotent: a no-op once expanded.
  list     RUN_DIR   Print the component names (one per line, document order).
  brief    RUN_DIR NAME
                     Print the evidence the phase needs for one component —
                     its Key Components row, exposure row, data flows, trust
                     boundaries — so the model writes instead of re-researching.
  renumber RUN_DIR   Renumber threat ids T1..Tn sequentially in document
                     order (units write component-local ids; this makes them
                     file-global, which verify.py requires).
  summary  RUN_DIR   Fill the Summary table from the threat rows themselves,
                     replacing `<!-- PENDING: summary -->`, or regenerating the
                     table if a unit already filled that marker. Counts are
                     derived, never model-written, so they cannot disagree with
                     the rows.

Python 3.7+, standard library only. Facts only: no judgment lives here.
"""
import argparse
import glob
import os
import re
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # pragma: no cover - very old pythons
    pass

COMPONENT_MARKER = "<!-- PENDING: component-sections -->"
SUMMARY_MARKER = "<!-- PENDING: summary -->"
# Left behind by expand so a resumed run can tell a split analysis from one
# written in a single pass. internal/drive/units.go matches this exact text.
EXPANDED_SENTINEL = "<!-- components.py: expanded -->"
TIERS = [
    ("t1", "Tier 1 — Direct Exposure (No Prerequisites)"),
    ("t2", "Tier 2 — Conditional Risk"),
    ("t3", "Tier 3 — Defense-in-Depth"),
]
TIER_COLS = ("| ID | Category | Threat | Evidence | Prerequisite | Mitigation "
             "| Residual risk | Severity |")
CATEGORY_ABBR = {
    "spoofing": "S", "tampering": "T", "repudiation": "R",
    "information disclosure": "I", "denial of service": "D",
    "elevation of privilege": "E", "abuse of functionality": "A",
}


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def write(path, text):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def analysis_path(run_dir):
    hits = sorted(glob.glob(os.path.join(run_dir, "2-*-analysis.md")))
    if not hits:
        sys.exit("components.py: no 2-*-analysis.md in %s" % run_dir)
    return hits[0]


def split_row(line):
    cells = [c.strip() for c in line.strip().strip("|").split("|")]
    return cells


def table_after(text, heading):
    """Rows (list of cell lists) of the first table under `## heading`."""
    m = re.search(r"^##\s+%s\s*$" % re.escape(heading), text, re.M)
    if not m:
        return None, []
    rest = text[m.end():]
    nxt = re.search(r"^##\s", rest, re.M)
    body = rest[:nxt.start()] if nxt else rest
    header, rows = None, []
    for line in body.splitlines():
        if not line.lstrip().startswith("|"):
            continue
        cells = split_row(line)
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
            continue
        if header is None:
            header = cells
        else:
            rows.append(cells)
    return header, rows


def components(run_dir):
    arch = read(os.path.join(run_dir, "0.1-architecture.md"))
    header, rows = table_after(arch, "Key Components")
    if not header:
        sys.exit("components.py: no Key Components table in 0.1-architecture.md")
    out = []
    for r in rows:
        if r and r[0] and not r[0].startswith("<!--"):
            out.append(r)
    return header, out


def cmd_list(run_dir):
    for r in components(run_dir)[1]:
        print(r[0])


def cmd_expand(run_dir):
    path = analysis_path(run_dir)
    text = read(path)
    if COMPONENT_MARKER not in text:
        print("already expanded (no component-sections marker)")
        return
    blocks = []
    for row in components(run_dir)[1]:
        name = row[0]
        s = slug(name)
        parts = ["## %s" % name, "",
                 "<!-- PENDING: component-%s-meta -->" % s, ""]
        for key, title in TIERS:
            parts += [
                "#### %s" % title, "",
                "<!-- guidance: replace the marker below with EITHER this "
                "table (header row, separator, then one row per threat) OR the "
                "single line `*No Tier %s threats identified for this "
                "component.*` — never both. Header row to copy: %s -->"
                % (key[1], TIER_COLS),
                "<!-- PENDING: component-%s-%s -->" % (s, key), "",
            ]
        blocks.append("\n".join(parts))
    write(path, text.replace(
        COMPONENT_MARKER, "\n".join([EXPANDED_SENTINEL, ""] + blocks)))
    print("expanded %d components" % len(blocks))


def cmd_brief(run_dir, name):
    arch = read(os.path.join(run_dir, "0.1-architecture.md"))
    model_path = os.path.join(run_dir, "1-model.md")
    model = read(model_path) if os.path.exists(model_path) else ""
    want = name.strip().lower()
    out = ["# Evidence brief — %s" % name, ""]
    _, comps = components(run_dir)
    ch, _ = table_after(arch, "Key Components")
    for r in comps:
        if r[0].lower() == want:
            out.append("## Key Components row")
            out += ["- **%s**: %s" % (h, r[i]) for i, h in enumerate(ch)
                    if i < len(r)]
            break
    eh, erows = table_after(arch, "Component Exposure Table")
    for r in erows:
        if r and r[0].lower() == want:
            out += ["", "## Exposure (binding — no threat prerequisite may sit below Min Prerequisite)"]
            out += ["- **%s**: %s" % (h, r[i]) for i, h in enumerate(eh)
                    if i < len(r)]
            break
    dh, drows = table_after(model, "Data Flow Table")
    flows = [r for r in drows if len(r) > 2 and
             want in (r[1].lower(), r[2].lower())]
    out += ["", "## Data flows touching this component"]
    out += ["- " + " | ".join(r) for r in flows] or ["- (none found in 1-model.md)"]
    bh, brows = table_after(model, "Trust Boundary Table")
    mine = [r for r in brows if any(name.lower() in c.lower() for c in r)]
    out += ["", "## Trust boundaries mentioning this component"]
    out += ["- " + " | ".join(r) for r in mine] or ["- (none found)"]
    print("\n".join(out))


ROW_ID = re.compile(r"^(\|\s*)T(\d+)(\s*\|)")


def cmd_renumber(run_dir):
    path = analysis_path(run_dir)
    n = 0
    out = []
    for line in read(path).splitlines():
        m = ROW_ID.match(line)
        if m:
            n += 1
            line = "%sT%d%s%s" % (m.group(1), n, m.group(3), line[m.end():])
        out.append(line)
    write(path, "\n".join(out) + "\n")
    print("renumbered %d threat rows" % n)


def cmd_summary(run_dir):
    path = analysis_path(run_dir)
    text = read(path)
    m = re.search(r"^\|\s*Component\s*\|.*$", text, re.M)
    if not m:
        sys.exit("components.py: summary table header not found")
    cols = [c for c in split_row(m.group(0))]
    cat_cols = [c for c in cols if c in set(CATEGORY_ABBR.values())]
    comp_order = [r[0] for r in components(run_dir)[1]]
    counts = {c: {"cat": {k: 0 for k in cat_cols}, "tier": {1: 0, 2: 0, 3: 0}}
              for c in comp_order}
    comp, tier = None, None
    for line in text.splitlines():
        h2 = re.match(r"^##\s+(.+?)\s*$", line)
        if h2:
            comp = h2.group(1) if h2.group(1) in counts else None
            tier = None
            continue
        h4 = re.match(r"^####\s+Tier\s+(\d)", line)
        if h4:
            tier = int(h4.group(1))
            continue
        if comp and tier and ROW_ID.match(line):
            cells = split_row(line)
            ab = CATEGORY_ABBR.get(cells[1].lower()) if len(cells) > 1 else None
            if ab in counts[comp]["cat"]:
                counts[comp]["cat"][ab] += 1
            counts[comp]["tier"][tier] += 1
    rows, tot = [], {"cat": {k: 0 for k in cat_cols}, "tier": {1: 0, 2: 0, 3: 0}}
    for c in comp_order:
        d = counts[c]
        total = sum(d["tier"].values())
        rows.append("| %s | %s | %d | %d | %d | %d |" % (
            c, " | ".join(str(d["cat"][k]) for k in cat_cols), total,
            d["tier"][1], d["tier"][2], d["tier"][3]))
        for k in cat_cols:
            tot["cat"][k] += d["cat"][k]
        for t in (1, 2, 3):
            tot["tier"][t] += d["tier"][t]
    grand = sum(tot["tier"].values())
    rows.append("| **Total** | %s | **%d** | **%d** | **%d** | **%d** |" % (
        " | ".join(str(tot["cat"][k]) for k in cat_cols), grand,
        tot["tier"][1], tot["tier"][2], tot["tier"][3]))
    if SUMMARY_MARKER in text:
        text = text.replace(SUMMARY_MARKER, "\n".join(rows))
    else:
        # A unit's model may have filled the marker early with partial counts.
        # Regenerate: drop the data rows under the header/separator, rewrite.
        lines = text.split("\n")
        start = text[:m.start()].count("\n")  # header line index
        i = start + 2  # first data row (after header + separator)
        keep = []
        while i < len(lines) and lines[i].lstrip().startswith(("|", "<!--")):
            if lines[i].lstrip().startswith("<!--"):
                keep.append(lines[i])
            i += 1
        lines[start + 2:i] = keep + rows
        text = "\n".join(lines)
    write(path, text)
    print("summary filled: %d components, %d threats" % (len(comp_order), grand))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("expand", "list", "renumber", "summary"):
        sub.add_parser(name).add_argument("run_dir")
    b = sub.add_parser("brief")
    b.add_argument("run_dir")
    b.add_argument("component")
    a = ap.parse_args(argv)
    if a.cmd == "brief":
        cmd_brief(a.run_dir, a.component)
    else:
        globals()["cmd_" + a.cmd](a.run_dir)


if __name__ == "__main__":
    main()
