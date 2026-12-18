#!/usr/bin/env python3
"""Copy published chapters from the Obsidian vault's wiki/ into content/ for Quartz.

Usage:
    python3 scripts/build_content.py /path/to/vault/wiki --chapters 13

What it does (read-only on the vault):
- Copies concept, structure, and comparison pages whose `chapter:` is listed.
- Leaves out source notes (sources/, src-*), the vault's study/ pages (instructor
  materials), and every embedded file (scanned textbook figures and PDFs).
- Turns "(from: [[src-ch13-p497-506]])" into "(Textbook, pp. 497–506)" and the
  "Sources" section into a "Textbook pages" list.
- Replaces each "Diagrams" embed with a pointer such as
  "See textbook Figure 13.5, p. 498: ...".
- Links to pages that aren't published yet become plain text.
- Copies hand-written pages from site-extra/ (study pages in our own words).
- Builds the quiz page (quartz/static/quiz/chNN.html) from the flashcard term list.
- Writes content/index.md.
"""
import argparse
import json
import re
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CONTENT = REPO / "content"
EXTRA = REPO / "site-extra"
QUIZ_DIR = REPO / "quartz" / "static" / "quiz"
QUIZ_TEMPLATE = REPO / "scripts" / "quiz-template.html"
# Abbreviations and typed-out forms (Na+/K+ for Na⁺/K⁺) that site search should find,
# keyed by "folder/slug". Each page gets a "Search terms" line at the top, where the
# search index weighs it most. Site-only: the vault pages are not changed.
SEARCH_ALIASES = REPO / "scripts" / "search-aliases.json"

PAGE_FOLDERS = ["concepts", "structures", "comparisons"]
# Never published, whatever their frontmatter says: condensed textbook chapters
# (vault-only; they follow the book too closely) and any page marked `private: true`.
PRIVATE_FOLDERS = {"chapters", "sources", "raw"}


def is_private(path, fm, wiki):
    rel = path.relative_to(wiki).parts
    return (bool(rel) and rel[0] in PRIVATE_FOLDERS) or str(fm.get("private", "")).strip().lower() in {"true", "yes"}
FOLDER_NAMES = {"concepts": "Concepts", "structures": "Structures", "comparisons": "Comparisons"}
CHAPTER_NAMES = {
    1: "The Human Body: An Orientation",
    2: "Chemistry Comes Alive",
    3: "Cells: The Living Units",
    4: "Tissue: The Living Fabric",
    5: "The Integumentary System",
    6: "Bones and Skeletal Tissues",
    7: "The Skeleton",
    8: "Joints",
    9: "Muscles and Muscle Tissue",
    10: "The Muscular System",
    11: "Fundamentals of the Nervous System and Nervous Tissue",
    12: "Central Nervous System",
    13: "Peripheral Nervous System and Reflex Activity",
    14: "Autonomic Nervous System",
    15: "Special Senses",
}
# Frontmatter keys that stay on the site. Everything else (checked, sources, related, ...) is dropped.
# Other accepted names in the quiz, where the course term list and the textbook differ.
QUIZ_ALIASES = {
    "Meissner's corpuscles": ["tactile corpuscles"],
    "Pacinian corpuscles": ["lamellar corpuscles"],
    "Golgi tendon organs": ["tendon organs"],
    "Magnitude detection": ["magnitude estimation"],
    "Spatial detection": ["spatial discrimination"],
    "Naked/free (nonencapsulated) nerve endings": ["free nerve endings", "naked nerve endings"],
    "External auditory meatus": ["external acoustic meatus", "ear canal"],
    "Auditory tube": ["pharyngotympanic tube", "eustachian tube"],
    "Olfactory receptor cells": ["olfactory sensory neurons", "olfactory receptors"],
    "Vitreous segment": ["posterior segment"],
    "Aqueous segment": ["anterior segment"],
    "Palpebrae": ["eyelids"],
    "Tympanic membrane": ["eardrum"],
    "Spiral organ (of Corti)": ["organ of corti"],
    "Lobule": ["earlobe"],
    "Auricle": ["pinna"],
    "Ossicles": ["auditory ossicles"],
    "Basal nuclei": ["basal ganglia"],
    "Pituitary gland": ["hypophysis"],
    "Visual areas": ["visual cortex", "primary visual cortex"],
    "Dorsal, lateral, and ventral funiculi": ["funiculi"],
    "Pineal gland": ["pineal body"],
    "Primary (somatic) motor cortex": ["primary motor cortex", "motor cortex"],
}
# Better "more" page for a term, where the section's first link isn't the right one.
PAGE_OVERRIDES = {
    "Adrenergic receptors": "cholinergic-vs-adrenergic-receptors",
    "Alpha receptors": "cholinergic-vs-adrenergic-receptors",
    "Beta receptors": "cholinergic-vs-adrenergic-receptors",
    "Lingual papillae": "taste-buds",
    "Five basic tastes": "taste",
    "Tympanic cavity": "middle-ear",
    "Auditory tube": "middle-ear",
    "Scala vestibuli": "cochlea",
    "Scala tympani": "cochlea",
    "Scala media": "cochlea",
    "Broca's area": "brocas-area",
    "Wernicke's area": "wernickes-area",
    "Choroid plexuses": "choroid-plexus",
    "Epithalamus": "epithalamus-and-pineal-gland",
    "Pineal gland": "epithalamus-and-pineal-gland",
    "Dura mater": "dura-vs-arachnoid-vs-pia-mater",
    "Arachnoid mater": "dura-vs-arachnoid-vs-pia-mater",
    "Pia mater": "dura-vs-arachnoid-vs-pia-mater",
    "Posterior median sulcus": "spinal-cord-gray-and-white-matter",
    "Anterior median fissure": "spinal-cord-gray-and-white-matter",
    "Dorsal horns": "spinal-cord-gray-and-white-matter",
    "Ventral horns": "spinal-cord-gray-and-white-matter",
    "Lateral horns": "spinal-cord-gray-and-white-matter",
    "White columns (funiculi)": "spinal-cord-gray-and-white-matter",
    "Dorsal, lateral, and ventral funiculi": "spinal-cord-gray-and-white-matter",
    "Rods": "rods-vs-cones",
    "Cones": "rods-vs-cones",
}
DROP_TAGS = {"course-objective"}  # vault bookkeeping, meaningless on the site
KEEP_KEYS = {"type", "unit", "chapter", "tags", "updated"}

WIKILINK = re.compile(r"(!?)\[\[([^\]|#]+)(#[^\]|]*)?(?:\|([^\]]*))?\]\]")
SRC_RANGE = re.compile(r"src-ch(\d+)-p(\d+)-(\d+)")
SRC_GAP = re.compile(r"src-ch(\d+)-gap-pages")
SRC_INSTRUCTOR = re.compile(r"src-ch(\d+)-instructor-materials")


def split_frontmatter(text):
    if text.startswith("---\n"):
        end = text.find("\n---\n", 4)
        if end != -1:
            return text[4:end], text[end + 5 :]
    return "", text


def parse_frontmatter(fm):
    """Tiny YAML subset: `key: value` and `key:` followed by `  - item` lines."""
    data, key = {}, None
    for line in fm.splitlines():
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if m:
            key, val = m.group(1), m.group(2).strip()
            data[key] = val if val else []
        elif key and re.match(r"^\s+-\s+", line):
            if not isinstance(data[key], list):
                data[key] = []
            data[key].append(re.sub(r"^\s+-\s+", "", line).strip().strip('"'))
    return data


def parse_tags(val):
    if isinstance(val, list):
        return val
    return [t.strip() for t in val.strip("[]").split(",") if t.strip()]


def pretty(slug):
    return slug.replace("-", " ")


def src_label(name):
    """Turn a source-note name into a textbook citation, or None for non-textbook notes."""
    m = SRC_RANGE.search(name)
    if m:
        a, b = m.group(2), m.group(3)
        return f"pp. {a}–{b}" if a != b else f"p. {a}"
    if SRC_GAP.search(name):
        return f"Ch. {SRC_GAP.search(name).group(1)}"
    return None


def rewrite_from(text):
    """(from: [[src-...]]) -> (Textbook, pp. X–Y); instructor notes -> (course term list)."""

    def repl(m):
        inner = m.group(1)
        names = [x.group(2) for x in WIKILINK.finditer(inner)]
        labels, course = [], False
        for n in names:
            if SRC_INSTRUCTOR.search(n):
                course = True
            else:
                lab = src_label(n)
                if lab:
                    labels.append(lab)
        parts = []
        if labels:
            parts.append("Textbook, " + "; ".join(labels))
        if course:
            parts.append("course term list")
        return "(" + "; ".join(parts) + ")" if parts else ""

    # "(p. 596; from: [[src-...]])": the page is already given, so drop the source name.
    text = re.sub(r";\s*from:\s*(?:\[\[[^\]]+\]\][,;\s]*)+\)", ")", text)
    text = re.sub(r"\(from:\s*((?:\[\[[^\]]+\]\][,;\s]*)+)\)", repl, text)

    # Rarer shapes, such as "(from: [[src]], pp. 451–452)", "(from: [[src]]; see [[x]])",
    # "(All from: [[src]], pp. 464–465.)", and "(from: [[src]] for *algia*)".
    srcs = r"((?:\[\[src-[^\]]+\]\](?:,\s*)?)+)"

    def labels_of(m):
        labs = [src_label(x.group(2)) for x in WIKILINK.finditer(m.group(1))]
        labs = [l for l in labs if l]
        return "Textbook, " + "; ".join(labs) if labs else "textbook"

    text = re.sub(r"All from:\s*" + srcs + r",\s*(?=pp?\.)", "All from the textbook, ", text)
    text = re.sub(r"from:\s*" + srcs + r",\s*(?=pp?\.)", "Textbook, ", text)
    text = re.sub(r"(\(pp?\.\s*[^;()]+);\s*from:\s*" + srcs, r"\1", text)
    text = re.sub(r"from:\s*" + srcs.rstrip(")") + r")\s*(?=for )",
                  lambda m: labels_of(m) + ", ", text)
    text = re.sub(r"from:\s*" + srcs, labels_of, text)

    # Anything left is a bare source link in running text.
    text = re.sub(r"\s+in\s+\[\[src-[^\]]+\]\]", "", text)          # "(p. 451 in [[src]])"
    text = re.sub(r";\s*see\s+\[\[src-[^\]]+\]\]", "", text)        # "(p. 585; see [[src]])"
    return re.sub(r"\[\[(src-[^\]|#]+)(?:\|[^\]]*)?\]\]",
                  lambda m: ("the course term list" if SRC_INSTRUCTOR.search(m.group(1))
                             else "Textbook, " + (src_label(m.group(1)) or "")).rstrip(", "), text)


def caption_to_pointer(cap):
    cap = cap.strip()
    m = re.match(r"^(.*?)\s*\((pp?\.\s*[^)]+)\):\s*(.*)$", cap)
    if m:
        what, page, rest = m.groups()
        if not re.match(r"(Focus )?(Figure|Table)s?\b", what):
            # "Trigeminal nerve (p. 502): ..." -> "See textbook p. 502 (trigeminal nerve): ..."
            return f"See textbook {page} ({what[:1].lower() + what[1:]}): {rest}".rstrip()
        return f"See textbook {what}, {page}: {rest}".rstrip()
    m = re.match(r"^Page (\d+):\s*(.*)$", cap)
    if m:
        return f"See textbook p. {m.group(1)}: {m.group(2)}"
    m = re.match(r"^(.*?)\s*\((pp?\.\s*[^)]+)\)[.,:]?\s*(.*)$", cap)
    if m:  # "Facial nerve branches ... (p. 504)." or "Figure 12.10 (p. 446), clear copy: ..."
        what, page, rest = m.groups()
        if re.match(r"(Focus )?(Figure|Table)s?\b", what):
            return f"See textbook {what}, {page}: {rest}".rstrip(": ")
        what = what[:1].lower() + what[1:]
        return f"See textbook {page}: {what}" + (f", {rest}" if rest else ".")
    return f"See textbook: {cap}"


def split_sections(body):
    """Return (preamble, [(heading, lines)]) for level-2 sections."""
    pre, secs, cur = [], [], None
    for line in body.split("\n"):
        if line.startswith("## "):
            cur = (line[3:].strip(), [])
            secs.append(cur)
        elif cur is None:
            pre.append(line)
        else:
            cur[1].append(line)
    return pre, secs


def transform_diagrams(lines):
    out = []
    for line in lines:
        s = line.strip()
        if s.startswith("![["):
            continue  # scanned figure: never published
        if s:
            out.append("- " + caption_to_pointer(s))
    return out


def transform_sources(lines):
    out = []
    for line in lines:
        s = line.strip()
        if not s:
            continue
        cites = []
        for m in WIKILINK.finditer(s):
            name = m.group(2)
            if SRC_INSTRUCTOR.search(name):
                continue
            lab = src_label(name)
            if lab:
                cites.append(lab)
        if not cites:
            continue
        note = re.search(r"\]\]\s*\(([^)]*)\)\s*$", s)
        pages = note.group(1) if note and re.match(r"pp?\.", note.group(1)) else None
        ch = SRC_RANGE.search(s) or SRC_GAP.search(s)
        chap = f"Ch. {ch.group(1)}" if ch else ""
        out.append((chap, pages or ", ".join(cites)))
    # One line per chapter: "- Ch. 13: p. 496; p. 497"
    merged = {}
    for chap, pg in out:
        merged.setdefault(chap, []).append(pg)
    return [f"- {c}: " + "; ".join(dict.fromkeys(v)) for c, v in merged.items()]


def relink(text, published, titles):
    def repl(m):
        bang, target, anchor, alias = m.groups()
        target = target.strip()
        if bang:
            return ""
        if target in published:
            return f"[[{target}{anchor or ''}|{alias}]]" if alias else f"[[{target}{anchor or ''}]]"
        # Unpublished: plain text.
        return alias or titles.get(target, pretty(target))

    return WIKILINK.sub(repl, text)


def page_title(path):
    fm = parse_frontmatter(split_frontmatter(path.read_text(encoding="utf-8"))[0])
    return str(fm.get("title") or path.stem).strip('"')


def first_h1(body):
    m = re.search(r"^# (.+)$", body, re.M)
    return m.group(1).strip() if m else None


def render_page(path, published, titles, aliases=()):
    fm_raw, body = split_frontmatter(path.read_text(encoding="utf-8"))
    fm = parse_frontmatter(fm_raw)
    title = first_h1(body) or pretty(path.stem)
    body = re.sub(r"^# .+\n+", "", body, count=1, flags=re.M)
    body = re.sub(r"<!--SR:.*?-->\n?", "", body)
    body = rewrite_from(body)

    pre, secs = split_sections(body)
    out_secs = []
    for head, lines in secs:
        if head == "Diagrams":
            lines = transform_diagrams(lines)
            head = "Figures in the textbook"
        elif head == "Sources":
            lines = transform_sources(lines)
            head = "Textbook pages"
        else:
            lines = [l for l in lines if not l.strip().startswith("![[")]
        if not any(l.strip() for l in lines):
            continue  # drop empty sections such as "Open questions"
        out_secs.append((head, lines))

    related = [r.strip("[]") for r in fm.get("related", []) if isinstance(fm.get("related"), list)]
    related = [r for r in related if r in published and r != path.stem]
    if related:
        out_secs.append(("Related pages", [f"- [[{r}]]" for r in related]))

    text = "\n".join(pre).strip("\n") + "\n\n"
    if aliases:
        text = f"*Search terms: {', '.join(aliases)}*\n\n" + text
    for head, lines in out_secs:
        text += f"## {head}\n" + "\n".join(lines).strip("\n") + "\n\n"
    text = relink(text, published, titles)
    text = re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"

    meta = {k: v for k, v in fm.items() if k in KEEP_KEYS}
    lines = ["---", f"title: {json.dumps(title, ensure_ascii=False)}"]
    for k in ["type", "unit", "chapter", "updated"]:
        if k in meta and meta[k]:
            lines.append(f"{k}: {meta[k]}")
    tags = [t for t in parse_tags(meta.get("tags", [])) if t not in DROP_TAGS]
    if tags:
        lines.append("tags: [" + ", ".join(tags) + "]")
    lines.append("---")
    return "\n".join(lines) + "\n\n" + text, title, fm


def parse_flashcards(path, published):
    cards, section, see = [], None, []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            section, see = line[3:].strip(), []
            if section == "Sources":
                break
        elif line.startswith("See [["):
            see = [m.group(2) for m in WIKILINK.finditer(line)]
        elif ":::" in line and section:
            term, definition = line.split(":::", 1)
            term, aka = term.strip(), []
            m = re.search(r'\s*\(instructor: "([^"]+)"\)', term)
            if m:  # e.g. 'Scala vestibuli (instructor: "scala vestibule")'
                term, aka = term.replace(m.group(0), ""), [m.group(1)]
            cards.append({
                "term": term,
                "aka": aka,
                "def": rewrite_from(definition.strip()),
                "section": section,
                "see": [s for s in see if s in published],
            })
    return cards


def card_page(card, published):
    if PAGE_OVERRIDES.get(card["term"]) in published:
        return PAGE_OVERRIDES[card["term"]]
    s = re.sub(r"\(.*?\)", "", card["term"].lower()).strip()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    for cand in (s, s.rstrip("s")):
        if cand in published:
            return cand
    return card["see"][0] if card["see"] else None


def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def home_page(by_chapter, decks, extra_pages):
    """One collapsible section per chapter: study tools first, then collapsible
    Concepts, Structures, and Comparisons lists (the order search uses)."""
    live = sorted(by_chapter)
    n_pages = len({slug for f in by_chapter.values() for v in f.values() for _, slug in v})
    n_terms = sum(len(d) for d in decks.values())

    labels = [
        ("terms", "Term list", "Every term, defined in a line"),
        ("study-questions", "Review questions", "Try first, then open the answer"),
        ("objectives", "Learning goals", "The chapter in short answers"),
        ("video-outline", "Lecture outline", "Follows the lecture video"),
    ]

    sections = []
    for ch in sorted(set(CHAPTER_NAMES) | set(live)):
        name = esc(CHAPTER_NAMES.get(ch, ""))
        if ch not in by_chapter:
            sections.append(
                f'<div class="ch-section soon" aria-disabled="true"><div class="ch-summary">'
                f'<span class="ch-num">Chapter {ch}</span><span class="ch-title">{name}</span>'
                f'<span class="ch-meta">Coming soon</span></div></div>')
            continue
        pages = sum(len(v) for v in by_chapter[ch].values())
        terms = f" · {len(decks[ch])} quiz terms" if ch in decks else ""
        body = []
        quick = []
        if ch in decks:
            quick.append(f'<a class="quick quiz" href="static/quiz/ch{ch}.html" data-router-ignore>'
                         f'<strong>Quiz</strong><span>{len(decks[ch])} terms, two ways to play</span></a>')
        for suffix, label, sub in labels:
            slug = f"ch{ch}-{suffix}"
            if slug in extra_pages:
                quick.append(f'<a class="quick" href="./study/{slug}"><strong>{label}</strong><span>{sub}</span></a>')
        if quick:
            body.append(f'<h3 class="home-sub">Study tools</h3><div class="quick-grid">{"".join(quick)}</div>')
        else:
            body.append('<p class="home-note">Reading pages only. There\'s no quiz or review set for this chapter.</p>')
        for folder in PAGE_FOLDERS:
            items = sorted(by_chapter[ch].get(folder, []))
            if not items:
                continue
            links = "".join(f'<li><a href="./{folder}/{slug}">{esc(title)}</a></li>' for title, slug in items)
            body.append(f'<details class="ch-list"><summary>{FOLDER_NAMES[folder]} '
                        f'<span class="ch-count">{len(items)}</span></summary><ul>{links}</ul></details>')
        sections.append(
            f'<details class="ch-section" id="chapter-{ch}"><summary class="ch-summary">'
            f'<span class="ch-num">Chapter {ch}</span><span class="ch-title">{name}</span>'
            f'<span class="ch-meta">{pages} pages{terms}</span></summary>'
            f'<div class="ch-body">{"".join(body)}</div></details>')

    html = (
        '<div class="home">'
        '<section class="home-hero">'
        '<p class="home-lede">Plain-language study pages for college Anatomy &amp; Physiology, written from the textbook and linked together. Each fact cites the textbook page it comes from.</p>'
        f'<p class="home-search">Open a chapter below for its quiz, review tools, and pages. Search {n_pages} pages and {n_terms} terms with the search box, or press <kbd>Ctrl</kbd> <kbd>K</kbd> (<kbd>⌘</kbd> <kbd>K</kbd> on a Mac).</p>'
        '</section>'
        '<h2 class="home-h" id="chapters">Chapters</h2>'
        f'<div class="ch-sections">{"".join(sections)}</div>'
        '<p class="home-note">Textbook figures aren\'t reproduced here; each page names the figure and page to look at in the book. Lines marked <em>general knowledge</em> come from outside the textbook. These are study notes, not medical advice.</p>'
        '</div>')

    return ["---", "title: A&P Wiki", "---", "", html, ""]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("wiki", type=Path, help="path to the vault's wiki/ folder")
    ap.add_argument("--chapters", type=int, nargs="+", required=True)
    args = ap.parse_args()
    wiki = args.wiki
    if not (wiki / "index.md").exists():
        sys.exit(f"{wiki} doesn't look like the wiki folder (no index.md)")

    # 1. Pick pages.
    pages = {}
    for folder in PAGE_FOLDERS:
        for p in sorted((wiki / folder).glob("*.md")):
            fm = parse_frontmatter(split_frontmatter(p.read_text(encoding="utf-8"))[0])
            if is_private(p, fm, wiki):
                continue
            # `chapter:` is one number, or several ("3, 11") for a page shared by chapters.
            try:
                chs = [int(c) for c in str(fm.get("chapter", "")).strip().strip("[]\"'").split(",")]
            except ValueError:
                continue
            chs = [c for c in chs if c in args.chapters]
            if chs:
                pages[p.stem] = (folder, p, chs)

    extra_pages = {p.stem: p for p in EXTRA.rglob("*.md")} if EXTRA.exists() else {}
    published = set(pages) | set(extra_pages) | {"index"}

    # Titles for every vault page, so unpublished links read nicely as plain text.
    titles = {}
    for p in wiki.rglob("*.md"):
        fm, body = split_frontmatter(p.read_text(encoding="utf-8"))
        if is_private(p, parse_frontmatter(fm), wiki) and not p.parts[-2] == "sources":
            continue  # links to private pages show the bare page name, not its title
        h = first_h1(body)
        if h:
            titles[p.stem] = h

    # 2. Rebuild content/.
    if CONTENT.exists():
        shutil.rmtree(CONTENT)
    CONTENT.mkdir()
    aliases = json.loads(SEARCH_ALIASES.read_text(encoding="utf-8")) if SEARCH_ALIASES.exists() else {}
    for key in aliases:
        if key.split("/", 1)[-1] not in pages:
            print(f"warning: search-aliases.json names {key}, which isn't published", file=sys.stderr)
    by_chapter = {}
    for slug, (folder, path, chs) in pages.items():
        text, title, _ = render_page(path, published, titles, aliases.get(f"{folder}/{slug}", ()))
        dest = CONTENT / folder / f"{slug}.md"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text, encoding="utf-8")
        for ch in chs:
            by_chapter.setdefault(ch, {}).setdefault(folder, []).append((title, slug))

    for slug, src in extra_pages.items():
        dest = CONTENT / src.relative_to(EXTRA)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(relink(src.read_text(encoding="utf-8"), published, titles), encoding="utf-8")

    # 3. Quiz decks from the term lists (term names + definitions written for the wiki).
    QUIZ_DIR.mkdir(parents=True, exist_ok=True)
    for old in QUIZ_DIR.glob("ch*.*"):
        old.unlink()
    decks = {}
    for ch in args.chapters:
        fc = wiki / "study" / f"ch{ch}-terminology-flashcards.md"
        if not fc.exists():
            continue
        cards = parse_flashcards(fc, published)
        for c in cards:
            pg = card_page(c, published)
            c["page"] = (pages[pg][0] + "/" + pg) if pg in pages else None
            del c["see"]
            if c["term"] in QUIZ_ALIASES:
                c["aka"] = c["aka"] + QUIZ_ALIASES[c["term"]]
            if not c["aka"]:
                del c["aka"]
        decks[ch] = cards
        deck_js = json.dumps(cards, ensure_ascii=False).replace("</", "<\\/")
        quiz = QUIZ_TEMPLATE.read_text(encoding="utf-8").replace("__CH__", str(ch)).replace("__CARDS__", deck_js)
        (QUIZ_DIR / f"ch{ch}.html").write_text(quiz, encoding="utf-8")
        # Glossary page: the term list, with definitions written for this wiki.
        g = ["---", f"title: \"Ch. {ch} terms\"", "tags: [terms, glossary]", "---", "",
             f"Every term on the Ch. {ch} term list, defined in a line. "
             f'Quiz yourself on them with the <a href="../static/quiz/ch{ch}.html" data-router-ignore>Ch. {ch} quiz</a>.', ""]
        sec = None
        for c in cards:
            if c["section"] != sec:
                sec = c["section"]
                g += ["", f"## {sec}", ""]
            link = f" ([[{c['page'].split('/')[-1]}|more]])" if c["page"] else ""
            g.append(f"- **{c['term']}**: {c['def']}{link}")
        dest = CONTENT / "study" / f"ch{ch}-terms.md"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text("\n".join(g) + "\n", encoding="utf-8")
        extra_pages.setdefault(f"ch{ch}-terms", dest)

    # 4. Home page: a landing section (raw HTML styled by quartz/styles/custom.scss),
    # then the full page list for each published chapter.
    lines = home_page(by_chapter, decks, extra_pages)
    (CONTENT / "index.md").write_text("\n".join(lines), encoding="utf-8")
    for folder, name in {**FOLDER_NAMES, "study": "Study tools"}.items():
        if (CONTENT / folder).exists():
            (CONTENT / folder / "index.md").write_text(f"---\ntitle: {name}\n---\n", encoding="utf-8")

    n = len(pages)
    print(f"Published {n} wiki pages, {len(extra_pages)} study pages, "
          f"{sum(len(d) for d in decks.values())} quiz terms for chapters {args.chapters}.")


if __name__ == "__main__":
    main()
