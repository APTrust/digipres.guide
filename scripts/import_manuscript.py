#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Import the toolkit manuscript (.docx) into one Markdown page per section.

Usage:
    python3 scripts/import_manuscript.py content-drafts/<draft>.docx [--out DIR]

Needs pandoc (https://pandoc.org/).

By default the pages go to private/content/ and the figures to
private/static/media/manuscript/. private/ is ignored by git, so the toolkit
text stays out of the public repository and off the public site until the team
decides to publish it. Preview it locally with:

    hugo server --config hugo.toml,hugo.private.toml

To publish at launch, run with --out content to write into the site itself.

How pages are split: SECTION_MAP below lists, in manuscript order, each
heading (or bold-only paragraph, used as a heading in the draft) that starts a
page. Everything up to the next listed heading belongs to that page. A
section's ID is made from its heading in the draft ("Policies and Policy
Frameworks" -> ready/policies-and-policy-frameworks); it is the section's URL
and anchor. The import writes the list of sections to data/sections.yaml, which
the path data converter checks the sheet against, and adds or removes the
public "coming soon" placeholders in content/ to match. When a heading is
renamed, update its text in SECTION_MAP; before launch the ID simply follows
the new heading, and after launch pin the old ID in ID_OVERRIDES.

Each phase ends with "Further Reading with Annotations". Those lists are
gathered into one further-reading page: the resources only (annotations are
dropped), duplicates removed, sorted A to Z.

Checklists come in two forms in the draft: a "**Checklist: Title**" paragraph
followed by bullets (with optional *italic note* and ***Group*** lines), or
quoted paragraphs that start with "☐". Both become task lists with the
.checklist class. Sections that have no checklist in the manuscript can get one
from content-drafts/distilled-checklists.md (git-ignored): "## <page id>"
followed by a "**Checklist: ...**" block. Once the manuscript has its own
checklist for that page, the distilled one is skipped.

The glossary appendix is handled by scripts/import_glossary.py; this script
stops where the glossary begins.
"""
import hashlib
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from convert_path_data import write_yaml  # noqa: E402  (shared YAML writer)

FURTHER = "further-reading"
REFERENCES = "references"
DISTILLED = ROOT / "content-drafts" / "distilled-checklists.md"
FIGURE_ALT = ROOT / "content-drafts" / "figure-alt.md"
SECTION = "section"

# The headings that start a page, in manuscript order. Heading text is matched
# ignoring case, bold markers, curly quotes, and trailing spaces. SECTION means
# a section of the current phase: its ID, and so its URL and anchor
# (/ready/#policies-and-policy-frameworks), is made from the heading text in
# the draft. "<phase>/_index" pages keep the front matter of the committed
# placeholder.
SECTION_MAP = [
    ("Digital Preservation Crash Course (LEARN)", "learn/_index"),
    ("What is digital preservation?", SECTION),
    ("Why is digital preservation so important?", SECTION),
    ("Digital Preservation is a strategy, not a tool", SECTION),
    ("Types of digital preservation systems", SECTION),
    ("The Digital Preservation Community", SECTION),
    ("Getting READY for Digital Preservation", "ready/_index"),
    ("Building Digital Preservation Knowledge, Skills, and Abilities", SECTION),
    ("Organizing Files Into Preservation Objects", SECTION),
    ("Tools and Workflows for Digital Preservation", SECTION),
    ("Documentation and Record Keeping", SECTION),
    ("Risk Management and Prioritization", SECTION),
    ("Disaster Recovery and Business Continuity", SECTION),
    ("Policies and Policy Frameworks", SECTION),
    ("Start Doing - CURATE", "curate/_index"),
    ("Prepare", SECTION),
    ("Curate", SECTION),
    ("Check", SECTION),
    ("Transfer", SECTION),
    ("Save & Maintain", SECTION),
    ("Storage", SECTION),
    ("Reviewing Learning Objectives", SECTION),
    ("What's in your Toolbox?", SECTION),
    ("Keep Doing Digital Preservation - PRESERVE", "preserve/_index"),
    ("Reappraisal", SECTION),
    ("Deaccession", SECTION),
    ("Future migrations", SECTION),
    ("Checking Integrity Over Time", SECTION),
    ("Restoring a corrupted file", SECTION),
    ("Program Benchmarking", SECTION),
    ("Conclusion", "conclusion"),
    ("References", REFERENCES),
    # Appears once per phase; all of them are gathered into one page.
    ("Further Reading with Annotations", FURTHER),
]
# After launch, URLs must not change. If the final text renames a heading,
# pin its old ID here: {"new heading text": "phase/old-id"}.
ID_OVERRIDES = {}
GLOSSARY_SOURCES = {"dpc glossary", "saa dictionary", "fadgi glossary"}


def norm(s):
    s = s.replace("**", "").replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", s).strip().lower()


MAP = {}
for heading, pid in SECTION_MAP:
    MAP[norm(heading)] = pid
OVERRIDES = {norm(h): pid for h, pid in ID_OVERRIDES.items()}


def section_slug(heading):
    """'Save & Maintain' -> 'save-and-maintain'; "What's in your Toolbox?" -> 'whats-in-your-toolbox'."""
    t = norm(heading).replace("&", " and ").replace("'", "").replace('"', "")
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def unwrap_link(m):
    text, url = m.group(1), m.group(2)
    if "zotero.org/google-docs" in url:
        return text  # Zotero citation placeholders: keep the citation text only
    if "safelinks.protection.outlook.com" in url:
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        url = q.get("url", [url])[0]
    return f"[{text}]({url})"


def clean(text, stats):
    stats["highlights"] += len(re.findall(r'<span class="mark">', text))
    text = re.sub(r'<span class="mark">(.*?)</span>', r"\1", text, flags=re.S)
    text = re.sub(r"</?u>", "", text)
    text = text.replace("<!-- -->", "")
    # Word soft line breaks (Shift+Enter) at the end of bold or italic text come
    # out of pandoc as "**Title\**", which Markdown reads as a literal asterisk.
    # Move the line break outside the emphasis: "**Title**\".
    text = re.sub(r"\\(\*{1,3})$", r"\1\\", text, flags=re.M)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", unwrap_link, text)

    def img(m):
        src = Path(m.group(1))
        if not src.exists():
            print(f"warning: image {src.name} not found in the .docx", file=sys.stderr)
            return ""
        # Named by content, so a changed figure gets a new URL (no stale browser cache)
        # and its alt text in content-drafts/figure-alt.md follows it between drafts.
        key = hashlib.sha256(src.read_bytes()).hexdigest()[:12]
        name = f"fig-{key}{src.suffix.lower()}"
        stats["images"].append((src, name))
        word_alt = re.search(r'alt="([^"]*)"', m.group(0))
        alt = stats["alt"].get(key) or (word_alt.group(1).strip() if word_alt else "")
        if not alt:
            after = m.string[m.end():].strip().split("\n")[0][:80]
            stats["no_alt"].append(f"{key} (before: {after!r})")
        alt = re.sub(r"\s+", " ", alt).replace("[", "(").replace("]", ")")
        return f"![{alt}](/media/manuscript/{name})"

    text = re.sub(r'<img src="([^"]+)"[^>]*/?>', img, text)
    lines = [l for l in text.split("\n") if l.strip() not in ("\\", "-")]  # Word page-break leftovers
    text = "\n".join(checklists(titled_checklists(lines, stats), stats))
    text = re.sub(r"[ \t]+\n", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def checklists(lines, stats):
    """The draft sets checklists and tips as quoted paragraphs that start with
    "☐" or "•". A quote made only of ☐ items becomes a task list with the
    .checklist class (interactive on the site, see assets/js/checklists.js);
    "•" items inside a quote become an ordinary list in that quote."""
    out, run = [], []

    def flush():
        items = [l.lstrip(">").strip() for l in run]
        filled = [i for i in items if i]
        if filled and all(i.startswith("☐") for i in filled):
            stats["checklists"] += 1
            # "*" rather than "-", so a list just before it can't absorb it.
            out.extend(f"* [ ] {i.lstrip('☐').strip()}" for i in filled)
            out.append("{.checklist}")
        else:
            out.extend(re.sub(r"^>\s*•\s*", "> - ", l) for l in run)
        run.clear()

    for line in lines:
        if line.startswith(">"):
            run.append(line)
            continue
        if run:
            flush()
        out.append(line)
    if run:
        flush()
    return out


def titled_checklists(lines, stats):
    """A "**Checklist: Title**" paragraph and the bullets after it (with
    optional *italic note* and ***Group*** lines) become a titled task list.
    Paragraph classes: checklist-title, checklist-note, checklist-group."""
    out, i = [], 0
    while i < len(lines):
        m = re.match(r"^\*\*Checklist:\s*(.+?)\s*\*\*\s*$", lines[i])
        if not m:
            out.append(lines[i])
            i += 1
            continue
        stats["checklists"] += 1
        out += [f"**{m.group(1)}**", "{.checklist-title}", ""]
        i += 1
        items = []

        def flush():
            if items:
                out.extend(items + ["{.checklist}", ""])
                items.clear()

        while i < len(lines):
            line = lines[i]
            bullet = re.match(r"^[-*] (.*)$", line)
            group = re.match(r"^\*\*\*(.+?)\*\*\*\s*$", line)
            note = re.match(r"^\*[^*].*\*\s*$", line)
            if not line.strip():
                pass
            elif bullet:
                items.append(f"* [ ] {bullet.group(1).strip()}")
            elif items and re.match(r"^\s{2,}\S", line):
                items.append(line)  # sub-bullet or continuation of the last item
            elif group:
                flush()
                out += [f"**{group.group(1).strip()}**", "{.checklist-group}", ""]
            elif note and not items:
                out += [line.strip(), "{.checklist-note}", ""]
            else:
                break
            i += 1
        flush()
    return out


URL_RE = re.compile(r"https?://[^\s)\]>]+")


def is_resource(p):
    """A further-reading entry (a bibliographic description of a resource),
    as opposed to an annotation paragraph about it."""
    if URL_RE.search(p):
        return True
    return bool(re.match(r"^(\*|“|\"|[A-Z][\w’'-]+, )", p) and re.search(r"\b(1[89]|20)\d\d\b", p))


def further_reading(lines, stats):
    """Resources from every phase's further-reading list, without annotations,
    deduplicated and sorted. Returns Markdown and prints what it dropped."""
    text = "\n".join(re.sub(r"^>\s?", "", l) for l in lines)
    paras = [re.sub(r"\s*\n\s*", " ", p).strip() for p in re.split(r"\n\s*\n", text)]
    seen, cites, dropped, dupes = set(), [], 0, 0
    for p in paras:
        p = p.rstrip("\\ ").strip()
        if not p:
            continue
        if not is_resource(p):
            dropped += 1
            continue
        p = clean(p, stats)
        url = URL_RE.search(p)
        key = re.sub(r"^https?://(www\.)?|[/.]+$", "", url.group(0).lower()) if url else norm(re.sub(r"[*“”\"]", "", p))
        if key in seen:
            dupes += 1
            continue
        seen.add(key)
        cites.append(p)

    def sort_key(c):
        c = re.sub(r"^[*“\"‘\[]+", "", c)
        return re.sub(r"^the\s+", "", c.lower())

    cites.sort(key=sort_key)
    print(f"note: further reading: {len(cites)} resources; dropped {dropped} annotation paragraph(s) "
          f"and {dupes} duplicate(s)")
    return "\n".join(f"- {c}" for c in cites) + "\n{.bibliography}"


YEAR = r"\b\d{4}[a-z]?\b|\bn\.d\.(?:-[a-z])?"


def author_key(author):
    """'Kenney, Anne R.' / 'Kenney and McGovern' / 'DPC (Digital ...)' -> 'kenney' / 'dpc'."""
    words = re.split(r"[\s,(]+", author.replace("\\[", " ").replace("“", "").strip())
    return re.sub(r"[^a-z0-9]", "", words[0].lower()) if words else ""


def references(md):
    """Give each References entry an anchor (#ref-<author>-<year>). Returns the
    page body and a lookup for link_citations()."""
    out, keys, by_author, ids = [], {}, {}, set()
    for p in re.split(r"\n\s*\n", md):
        p = p.strip()
        if not p:
            continue
        author = re.split(r"\.\s", p, maxsplit=1)[0]
        first = author_key(author)
        m = re.search(YEAR, p[len(author):])
        year = m.group(0).lower() if m else "nd"
        rid = "ref-" + re.sub(r"[^a-z0-9]+", "-", f"{first} {year}").strip("-")
        base, n = rid, 2
        while rid in ids:
            rid, n = f"{base}-{n}", n + 1
        ids.add(rid)
        keys[(first, year)] = rid
        by_author.setdefault(first, []).append(rid)
        out.append(p + "\n{#" + rid + " .reference}")
    return "\n\n".join(out), (keys, by_author)


def link_citations(text, refs, stats):
    """Link author-date citations, "(DPC 2023b)", "(NEDCC, n.d.; MetaArchive
    Cooperative 2010)", and "Kenney and McGovern (2003)", to their entries on
    the References page. Unmatched ones are left as they are and reported."""
    keys, by_author = refs

    def resolve(author, year):
        first = author_key(author)
        rid = keys.get((first, year.lower()))
        if not rid and len(by_author.get(first, [])) == 1:
            rid = by_author[first][0]  # one work by this author; the year differs in the draft
        return rid

    def paren(m):
        parts, linked = m.group(1).split(";"), False
        for i, part in enumerate(parts):
            pm = re.match(rf"^(\s*)([^\s].*?),?\s+({YEAR})(\s*)$", part)
            if not pm:
                continue
            rid = resolve(pm.group(2), pm.group(3))
            if rid:
                parts[i] = f"{pm.group(1)}[{part.strip()}](/{REFERENCES}/#{rid}){pm.group(4)}"
                linked = True
                stats["citations"] += 1
            elif ":" not in part:  # "(Indianapolis: ACM, 2013)" is a publisher, not a citation
                stats["unlinked"].add(part.strip())
        return "(" + ";".join(parts) + ")" if linked else m.group(0)

    def narrative(m):
        rid = resolve(m.group(1), m.group(3))
        if not rid:
            return m.group(0)
        stats["citations"] += 1
        return f"{m.group(1)}{m.group(2)} ([{m.group(3)}](/{REFERENCES}/#{rid}))"

    text = re.sub(rf"\(([^()\n]{{1,160}}?(?:{YEAR}))\)", paren, text)
    return re.sub(rf"\b([A-Z][\w’'-]+)((?: and [A-Z][\w’'-]+| et al\.)?) \(({YEAR})\)", narrative, text)


def figure_alt():
    """Alt text from content-drafts/figure-alt.md: "## <figure key>" then the
    text. The key is the start of the image's SHA-256, also its file name
    (fig-<key>.png); the import lists keys of figures that have no alt text."""
    alt, key = {}, None
    if FIGURE_ALT.exists():
        for line in FIGURE_ALT.read_text(encoding="utf-8").split("\n"):
            m = re.match(r"^## ([0-9a-f]{12})\b", line)
            if m:
                key = m.group(1)
                alt[key] = ""
            elif key and line.strip():
                alt[key] = (alt[key] + " " + line.strip()).strip()
    return alt


def distilled_checklists(pages):
    """Append checklists from content-drafts/distilled-checklists.md to pages
    that have none in the manuscript."""
    if not DISTILLED.exists():
        return
    blocks, pid = {}, None
    for line in DISTILLED.read_text(encoding="utf-8").split("\n"):
        m = re.match(r"^## (\S+)\s*$", line)
        if m:
            pid = m.group(1)
            blocks[pid] = []
        elif pid:
            blocks[pid].append(line)
    for pid, block in blocks.items():
        if pid not in pages:
            print(f"warning: {DISTILLED.name} has a checklist for '{pid}', which isn't in this draft",
                  file=sys.stderr)
            continue
        own = "\n".join(pages[pid]["lines"])
        if "☐" in own or "**Checklist:" in own:
            print(f"note: '{pid}' now has its own checklist; skipped the distilled one")
            continue
        pages[pid]["lines"] += [""] + block
        print(f"note: added the distilled checklist to '{pid}'")


def sync_placeholders(sections):
    """Keep the public "coming soon" pages (content/<phase>/<id>.md, stub: true)
    in step with the sections: add one for each new section ID and delete
    placeholders whose ID no longer exists. Pages without stub: true are never
    touched."""
    log, ids = [], {s["id"] for s in sections}
    for s in sections:
        page = ROOT / "content" / f"{s['id']}.md"
        if not page.exists():
            page.parent.mkdir(parents=True, exist_ok=True)
            page.write_text(f"---\ntitle: {yaml_str(s['title'])}\nstub: true\n---\n\n"
                            "This section is coming soon. It will be imported from the final manuscript "
                            "in January 2027.\n", encoding="utf-8")
            log.append(f"placeholder added: content/{s['id']}.md")
    for phase in {s["id"].split("/")[0] for s in sections}:
        for page in sorted((ROOT / "content" / phase).glob("*.md")):
            pid = f"{phase}/{page.stem}"
            if page.stem == "_index" or pid in ids:
                continue
            if re.search(r"^stub: true$", page.read_text(encoding="utf-8"), re.M):
                page.unlink()
                log.append(f"placeholder removed: content/{pid}.md (no such section now)")
            else:
                print(f"warning: content/{pid}.md isn't a section in this draft", file=sys.stderr)
    return log


def empty_dir(path):
    """Delete what's inside a folder but keep the folder, so a running
    `hugo server` keeps watching it and picks up the new files."""
    for child in path.iterdir():
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()


def split_footnotes(md):
    """Return (body, {label: definition line}). pandoc puts definitions at the end."""
    defs = {}
    body = []
    for line in md.split("\n"):
        m = re.match(r"^\[\^([^\]]+)\]: (.*)$", line)
        if m:
            defs[m.group(1)] = m.group(2)
        else:
            body.append(line)
    return "\n".join(body), defs


def front_matter_of(path):
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    return m.group(1) if m else None


def yaml_str(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    out_root = ROOT / "private"
    if "--out" in argv:
        i = argv.index("--out")
        out_root = None
        content_dir = (ROOT / argv[i + 1]).resolve()
        args = [a for a in args if a != argv[i + 1]]
    if len(args) != 1:
        sys.exit(__doc__)
    src = Path(args[0])
    if out_root is not None:
        content_dir = out_root / "content"
        media_dir = out_root / "static" / "media" / "manuscript"
    else:
        media_dir = ROOT / "static" / "media" / "manuscript"

    with tempfile.TemporaryDirectory() as tmp:
        md = subprocess.run(["pandoc", str(src), "-t", "gfm", "--wrap=none", f"--extract-media={tmp}"],
                            check=True, capture_output=True, text=True).stdout
        md, footnotes = split_footnotes(md)
        lines = md.split("\n")

        pages = {}      # id -> {"title", "level", "lines", "order"}
        order = []
        current = None
        phase = None
        heading_level = 0
        intro, in_intro = [], True
        unmapped = []

        def next_nonblank(i):
            for j in range(i + 1, len(lines)):
                if lines[j].strip():
                    return lines[j].strip()
            return ""

        for i, line in enumerate(lines):
            if re.match(r"^#{1,6}\s*$", line):
                continue  # empty heading
            h = re.match(r"^(#{1,6}) (.+?)\s*$", line)
            bold = re.match(r"^\*\*([^*]+)\*\*\s*$", line)
            text = h.group(2) if h else bold.group(1) if bold else None

            if h and len(h.group(1)) == 1 and norm(next_nonblank(i).lstrip("#")) in GLOSSARY_SOURCES:
                break  # the glossary appendix starts here

            if in_intro:
                if line.startswith("\\_\\_\\_"):
                    in_intro = False  # the rule after the introduction; working notes follow
                    continue
                if i > 0:  # line 0 is the book title
                    intro.append(line)
                continue

            pid = MAP.get(norm(text)) if text else None
            if pid == SECTION:
                if not phase:
                    print(f"warning: section heading '{text}' comes before any phase; skipped", file=sys.stderr)
                    pid = None
                else:
                    pid = OVERRIDES.get(norm(text)) or f"{phase}/{section_slug(text)}"
            if pid:
                if pid == FURTHER:
                    if pid not in pages:
                        pages[pid] = {"title": "Further Reading", "lines": [], "order": 0}
                    current = pid
                    continue
                if "/" in pid:
                    phase = pid.split("/")[0]
                elif pid in ("conclusion", "references"):
                    phase = None
                if pid in pages:
                    print(f"warning: '{text}' starts '{pid}' a second time; appending", file=sys.stderr)
                else:
                    pages[pid] = {"title": text.replace("**", "").strip(), "lines": [], "order": len(order)}
                    order.append(pid)
                current = pid
                heading_level = len(h.group(1)) if h else 2
                continue

            if current is None:
                continue  # outline and working notes before the first section
            if h:
                lvl = max(2, len(h.group(1)) - heading_level + 1)
                if len(h.group(1)) <= 2:
                    unmapped.append(f"{current}: '{h.group(2).strip()}'")
                line = "#" * lvl + " " + h.group(2).replace("**", "").strip()
            pages[current]["lines"].append(line)

        pages["introduction"] = {"title": "Introduction", "lines": intro, "order": -1}
        order.insert(0, "introduction")
        if FURTHER in pages:
            order.append(FURTHER)  # after the references
        distilled_checklists(pages)

        # Fresh output each run.
        if out_root is not None and content_dir.exists():
            empty_dir(content_dir)
        if media_dir.exists():
            empty_dir(media_dir)

        stats = {"highlights": 0, "images": [], "checklists": 0, "alt": figure_alt(), "no_alt": [],
                 "citations": 0, "unlinked": set()}
        refs = ({}, {})
        if REFERENCES in pages:
            scratch = {"highlights": 0, "images": [], "checklists": 0, "alt": {}, "no_alt": []}
            refs_md, refs = references(clean("\n".join(pages[REFERENCES]["lines"]), scratch))
        written = []
        for weight, pid in enumerate(order, start=1):
            page = pages[pid]
            if pid == FURTHER:
                body = further_reading(page["lines"], stats)
            elif pid == REFERENCES:
                body = refs_md
            else:
                body = link_citations(clean("\n".join(page["lines"]), stats), refs, stats)
            used = []
            for label in re.findall(r"\[\^([^\]]+)\]", body):
                if label not in used:
                    used.append(label)
            missing = [l for l in used if l not in footnotes]
            if missing:
                print(f"warning: {pid} cites footnote(s) {missing} with no definition", file=sys.stderr)
            notes = "\n\n".join(f"[^{l}]: {link_citations(clean(footnotes[l], stats), refs, stats)}"
                                  for l in used if l in footnotes)
            if pid.endswith("/_index"):
                committed = ROOT / "content" / f"{pid}.md"
                fm = front_matter_of(committed) if committed.exists() else f"title: {yaml_str(page['title'])}"
                path = content_dir / f"{pid}.md"
            else:
                fm = f"title: {yaml_str(page['title'])}\nweight: {weight}\nimported_from: {yaml_str(src.name)}"
                path = content_dir / f"{pid}.md"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"---\n{fm}\n---\n\n{body}\n" + (f"\n{notes}\n" if notes else ""), encoding="utf-8")
            written.append(pid)

        media_dir.mkdir(parents=True, exist_ok=True)
        for src, name in stats["images"]:
            shutil.copy(src, media_dir / name)

    # Report
    print(f"wrote {len(written)} pages to {content_dir.relative_to(ROOT)}/ and "
          f"{len(stats['images'])} figures to {media_dir.relative_to(ROOT)}/")
    found = {norm(p["title"]) for p in pages.values()}
    not_found = [h for h, pid in SECTION_MAP if norm(h) not in found and pid not in pages]
    for h in not_found:
        print(f"warning: heading '{h}' wasn't found in this draft", file=sys.stderr)
    sections = [{"id": pid, "phase": pid.split("/")[0].upper(), "title": pages[pid]["title"]}
                for pid in order if "/" in pid and not pid.endswith("/_index")]
    out = write_yaml("sections.yaml", sections, src.name, by="scripts/import_manuscript.py",
                     how="the IDs come from the manuscript headings; re-run the import")
    print(f"wrote {out.relative_to(ROOT)}: {len(sections)} sections")
    for line in sync_placeholders(sections):
        print(line)
    if stats["highlights"]:
        print(f"note: removed Word highlighting from {stats['highlights']} passage(s)")
    if stats["citations"]:
        print(f"note: linked {stats['citations']} citation(s) to the References page")
    for c in sorted(stats["unlinked"]):
        print(f"warning: citation '{c}' matches no entry in References; left unlinked", file=sys.stderr)
    for f in stats["no_alt"]:
        print(f"warning: figure {f} has no alt text; add it to {FIGURE_ALT.name}", file=sys.stderr)
    if stats["checklists"]:
        print(f"note: made {stats['checklists']} checklist(s)")
    for u in unmapped:
        print(f"note: subheading kept inside {u}")


if __name__ == "__main__":
    main(sys.argv[1:])
