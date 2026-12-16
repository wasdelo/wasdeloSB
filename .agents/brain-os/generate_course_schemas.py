#!/usr/bin/env python3
"""
Generatore nativo e standalone degli Schemi Riassuntivi PDF A4 dei corsi Master IED.

Scansiona automaticamente i file `Corso - *.md`, le lezioni collegate, gli appunti
presi a mano, le Note Atomiche, i testi di riferimento ed eventuali nuovi allegati
(.pptx / .pdf) importati da Moodle o caricati manualmente, generando un PDF A4 curato
tramite Google Chrome headless (senza dipendere da Antigravity IDE / agentapi).
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.parse
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

CHROME_BIN = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

DEFAULT_CANONICAL_PDFS: dict[str, str] = {
    "Corso - Diritto dell'Informazione e della Comunicazione Digitale": (
        "Schema Riassuntivo - Diritto dell'Informazione (Salvini).pdf"
    ),
    "Corso - Elementi di Storia della Comunicazione Sociale": (
        "Schema Riassuntivo - Storia della Comunicazione Sociale (Bastianetto).pdf"
    ),
    "Corso - Fondamenti di Marketing Culturale": (
        "Schema Riassuntivo - Fondamenti di Marketing Culturale (Tartaglia).pdf"
    ),
    "Corso - Metodologia Progettuale della Comunicazione Visiva": (
        "Schema Riassuntivo - Metodologia Progettuale e Brand Communication (Di Loreto).pdf"
    ),
}

COURSE_PALETTES: dict[str, dict[str, str]] = {
    "Corso - Diritto dell'Informazione e della Comunicazione Digitale": {
        "hero_a": "#0F172A",
        "hero_b": "#1E3A8A",
        "accent": "#6366F1",
        "navy": "#1E3A8A",
        "soft_bg": "#EEF2FF",
        "soft_border": "#C7D2FE",
        "kicker": "ABLE70 · DIRITTO DELL'INFORMAZIONE",
    },
    "Corso - Elementi di Storia della Comunicazione Sociale": {
        "hero_a": "#18181B",
        "hero_b": "#7C2D12",
        "accent": "#EA580C",
        "navy": "#9A3412",
        "soft_bg": "#FFF7ED",
        "soft_border": "#FED7AA",
        "kicker": "ABPC68 · STORIA DELLA COMUNICAZIONE SOCIALE",
    },
    "Corso - Fondamenti di Marketing Culturale": {
        "hero_a": "#064E3B",
        "hero_b": "#0F766E",
        "accent": "#10B981",
        "navy": "#065F46",
        "soft_bg": "#ECFDF5",
        "soft_border": "#A7F3D0",
        "kicker": "ABLE69 · FONDAMENTI DI MARKETING CULTURALE",
    },
    "Corso - Metodologia Progettuale della Comunicazione Visiva": {
        "hero_a": "#3B0764",
        "hero_b": "#6D28D9",
        "accent": "#A855F7",
        "navy": "#5B21B6",
        "soft_bg": "#F5F3FF",
        "soft_border": "#DDD6FE",
        "kicker": "UD 3 · METODOLOGIA PROGETTUALE & BRAND STRATEGY",
    },
}

DEFAULT_PALETTE: dict[str, str] = {
    "hero_a": "#0F172A",
    "hero_b": "#334155",
    "accent": "#38BDF8",
    "navy": "#1E293B",
    "soft_bg": "#F1F5F9",
    "soft_border": "#CBD5E1",
    "kicker": "IED · MASTER IN COMUNICAZIONE",
}


def detect_vault_root() -> Path:
    here = Path(__file__).resolve()
    for parent in [here.parent, *here.parents]:
        if (parent / "03 - Risorse/Fonti").is_dir() and (parent / "99 - Sistema").is_dir():
            return parent
    return Path.cwd().resolve()


def parse_frontmatter(raw: str) -> tuple[dict[str, Any], str]:
    if not raw.startswith("---\n") and not raw.startswith("---\r\n"):
        return {}, raw
    lines = raw.splitlines()
    end_idx = -1
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end_idx = i
            break
    if end_idx == -1:
        return {}, raw

    meta: dict[str, Any] = {}
    cur_list_key: str | None = None
    for line in lines[1:end_idx]:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("- ") and cur_list_key:
            val = stripped[2:].strip().strip('"').strip("'")
            meta.setdefault(cur_list_key, []).append(val)
            continue
        if ":" in line:
            k, v = line.split(":", 1)
            key = k.strip()
            val = v.strip()
            if not val:
                meta[key] = []
                cur_list_key = key
            else:
                cur_list_key = None
                meta[key] = val.strip('"').strip("'")
    body = "\n".join(lines[end_idx + 1 :]).lstrip("\n")
    return meta, body


def extract_wikilinks(raw: str) -> list[str]:
    found: list[str] = []
    for m in re.finditer(r"(!)?\[\[([^\]]+)\]\]", raw):
        if m.group(1):
            continue
        inner = m.group(2).split("|", 1)[0].split("#", 1)[0].strip()
        if inner and inner not in found:
            found.append(inner)
    return found


def clean_wikilinks_text(text: str) -> str:
    # Remove image/audio embeds completely
    text = re.sub(r"!\[\[[^\]]+\]\]", "", text)

    def _repl(m: re.Match[str]) -> str:
        inner = m.group(1)
        if "|" in inner:
            alias = inner.split("|", 1)[1].strip()
            return alias or inner.split("|", 1)[0].strip()
        target = inner.split("#", 1)[0].strip()
        return target

    return re.sub(r"\[\[([^\]]+)\]\]", _repl, text)


def format_inline_html(raw: str) -> str:
    cleaned = clean_wikilinks_text(raw)
    code_tokens: list[str] = []

    def _hold_code(m: re.Match[str]) -> str:
        code_tokens.append(f"<code>{html.escape(m.group(1))}</code>")
        return f"\x00CODE{len(code_tokens) - 1}\x00"

    cleaned = re.sub(r"`([^`]+)`", _hold_code, cleaned)
    # Markdown links [label](url)
    link_tokens: list[str] = []

    def _hold_link(m: re.Match[str]) -> str:
        label = html.escape(m.group(1))
        url = html.escape(m.group(2), quote=True)
        link_tokens.append(f'<a href="{url}">{label}</a>')
        return f"\x00LINK{len(link_tokens) - 1}\x00"

    cleaned = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", _hold_link, cleaned)
    s = html.escape(cleaned)
    s = re.sub(r"~~([^~]+)~~", r"<del>\1</del>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", s)
    for idx, tok in enumerate(code_tokens):
        s = s.replace(f"\x00CODE{idx}\x00", tok)
    for idx, tok in enumerate(link_tokens):
        s = s.replace(f"\x00LINK{idx}\x00", tok)
    return s


def markdown_to_html(md_text: str) -> str:
    """Convert structured Obsidian Markdown into clean printable HTML."""
    lines = md_text.splitlines()
    out: list[str] = []
    i = 0
    in_ul = False
    in_ol = False

    def _close_lists() -> None:
        nonlocal in_ul, in_ol
        if in_ul:
            out.append("</ul>")
            in_ul = False
        if in_ol:
            out.append("</ol>")
            in_ol = False

    while i < len(lines):
        raw_line = lines[i]
        stripped = raw_line.strip()

        # Skip standalone embeds or empty separator lines
        if re.fullmatch(r"!\[\[[^\]]+\]\]", stripped):
            i += 1
            continue

        # Code fences (skip mermaid blocks as clean preformatted badge if needed)
        if stripped.startswith("```"):
            _close_lists()
            lang = stripped[3:].strip().lower()
            block: list[str] = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                block.append(lines[i])
                i += 1
            if lang == "mermaid":
                # Extract quoted labels for readable flow
                labels = re.findall(r'\[(?:"([^"]+)"|([^\]"]+))\]', "\n".join(block))
                pretty = [re.sub(r"<br\s*/?>", " · ", (a or b)).strip() for a, b in labels if (a or b).strip()]
                if pretty:
                    nodes_html = '<span class="flow-arr">→</span>'.join(
                        f'<div class="flow-node">{html.escape(p)}</div>' for p in pretty[:6]
                    )
                    out.append(f'<div class="flow-box">{nodes_html}</div>')
            else:
                out.append(f"<pre><code>{html.escape(chr(10).join(block))}</code></pre>")
            i += 1
            continue

        if not stripped:
            _close_lists()
            i += 1
            continue

        if stripped == "---":
            _close_lists()
            out.append('<hr class="soft-hr">')
            i += 1
            continue

        # Markdown table
        if "|" in stripped and i + 1 < len(lines) and re.match(r"^\s*\|?[:\-\s|]+\|[:\-\s|]*$", lines[i + 1].strip()):
            _close_lists()
            headers = [c.strip() for c in stripped.strip("|").split("|")]
            i += 2
            rows: list[list[str]] = []
            while i < len(lines) and "|" in lines[i].strip() and lines[i].strip():
                row_cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                rows.append(row_cells)
                i += 1
            th_html = "".join(f"<th>{format_inline_html(h)}</th>" for h in headers)
            tr_html = ""
            for r in rows:
                padded = r + [""] * max(0, len(headers) - len(r))
                tds = "".join(f"<td>{format_inline_html(c)}</td>" for c in padded[: len(headers)])
                tr_html += f"<tr>{tds}</tr>"
            out.append(f"<table><thead><tr>{th_html}</tr></thead><tbody>{tr_html}</tbody></table>")
            continue

        # Headings (strip top # Title if redundant)
        hm = re.match(r"^(#{1,4})\s+(.+)$", stripped)
        if hm:
            _close_lists()
            lvl = len(hm.group(1))
            htext = format_inline_html(hm.group(2))
            tag = "h3" if lvl <= 2 else "h4"
            out.append(f"<{tag}>{htext}</{tag}>")
            i += 1
            continue

        # Blockquote / callout
        if stripped.startswith(">"):
            _close_lists()
            q_lines: list[str] = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                q_lines.append(lines[i].strip().lstrip(">").strip())
                i += 1
            joined = " ".join(x for x in q_lines if x)
            if joined:
                out.append(f'<div class="callout">{format_inline_html(joined)}</div>')
            continue

        # Unordered list
        um = re.match(r"^(\s*)[-*]\s+(.+)$", raw_line)
        if um:
            if in_ol:
                out.append("</ol>")
                in_ol = False
            if not in_ul:
                out.append("<ul>")
                in_ul = True
            indent = len(um.group(1))
            cls = ' class="sub-li"' if indent >= 2 else ""
            out.append(f"<li{cls}>{format_inline_html(um.group(2))}</li>")
            i += 1
            continue

        # Ordered list
        om = re.match(r"^(\s*)\d+[.)]\s+(.+)$", raw_line)
        if om:
            if in_ul:
                out.append("</ul>")
                in_ul = False
            if not in_ol:
                out.append("<ol>")
                in_ol = True
            out.append(f"<li>{format_inline_html(om.group(2))}</li>")
            i += 1
            continue

        _close_lists()
        out.append(f"<p>{format_inline_html(stripped)}</p>")
        i += 1

    _close_lists()
    return "\n".join(out)


def split_markdown_sections(body: str) -> list[tuple[str, str]]:
    """Split markdown body by ## headings into (heading, content) pairs."""
    sections: list[tuple[str, str]] = []
    cur_title = ""
    cur_lines: list[str] = []
    for line in body.splitlines():
        if re.match(r"^##\s+", line):
            if cur_title or "\n".join(cur_lines).strip():
                sections.append((cur_title, "\n".join(cur_lines).strip()))
            cur_title = re.sub(r"^##\s+", "", line).strip()
            cur_lines = []
        elif re.match(r"^#\s+", line) and not cur_title:
            continue
        else:
            cur_lines.append(line)
    if cur_title or "\n".join(cur_lines).strip():
        sections.append((cur_title, "\n".join(cur_lines).strip()))
    return sections


def extract_section(body: str, *keywords: str) -> str:
    for heading, content in split_markdown_sections(body):
        low = heading.lower()
        if any(kw.lower() in low for kw in keywords):
            return content
    return ""


def strip_noise_sections(body: str) -> str:
    """Keep substantive sections and drop pure link-index / schema-link sections."""
    drop_kws = ("collegamenti", "schemi e sintesi", "appunti presi a mano", "slide e lezioni")
    kept: list[str] = []
    for heading, content in split_markdown_sections(body):
        low = heading.lower()
        if any(k in low for k in drop_kws):
            continue
        if not content.strip():
            continue
        if heading:
            kept.append(f"### {heading}\n{content}")
        else:
            kept.append(content)
    return "\n\n".join(kept)


def extract_qa_pairs(md_texts: list[str]) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    seen_q: set[str] = set()
    for text in md_texts:
        lines = text.splitlines()
        for idx, line in enumerate(lines):
            m = re.match(r"^\s*[-*]\s*\*\*Domanda:\*\*\s*(.+)$", line.strip())
            if not m:
                continue
            q = clean_wikilinks_text(m.group(1)).strip()
            ans = ""
            for j in range(idx + 1, min(idx + 5, len(lines))):
                am = re.match(r"^\s*[-*]?\s*\*?Risposta:\*?\s*(.+)$", lines[j].strip())
                if am:
                    ans = clean_wikilinks_text(am.group(1)).strip()
                    break
            if q and q not in seen_q:
                seen_q.add(q)
                pairs.append((q, ans or "Rielabora dagli appunti e dalle lezioni collegate."))
    return pairs


def extract_pptx_outline(pptx_path: Path, max_slides: int = 24) -> list[str]:
    """Extract concise per-slide headings from a .pptx using stdlib zipfile + XML."""
    outlines: list[str] = []
    ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
    try:
        with zipfile.ZipFile(pptx_path, "r") as zf:
            slide_names = sorted(
                (n for n in zf.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                key=lambda s: int(re.search(r"slide(\d+)\.xml$", s).group(1)),  # type: ignore[union-attr]
            )
            for sname in slide_names[:max_slides]:
                raw_xml = zf.read(sname)
                root = ET.fromstring(raw_xml)
                texts = [
                    t.text.strip()
                    for t in root.findall(".//a:t", ns)
                    if t.text and t.text.strip()
                ]
                if texts:
                    joined = " · ".join(dict.fromkeys(texts[:4]))
                    if len(joined) > 170:
                        joined = joined[:167].rstrip() + "…"
                    outlines.append(joined)
    except Exception:
        return []
    return outlines


def resolve_schema_target(course_stem: str, course_raw: str, course_title: str, vault_root: Path) -> Path:
    course_name = course_stem.replace("Corso - ", "").strip()
    attach_dir = vault_root / "99 - Sistema/Allegati" / course_name
    if not attach_dir.is_dir():
        # Match best existing subfolder under Allegati
        allegati_root = vault_root / "99 - Sistema/Allegati"
        if allegati_root.is_dir():
            for d in allegati_root.iterdir():
                if d.is_dir() and d.name.lower() in course_name.lower():
                    attach_dir = d
                    break

    # 1. Existing [[Schema Riassuntivo - ...pdf]] wikilink in the course note
    m = re.search(r"\[\[(Schema Riassuntivo - [^\]]+\.pdf)(?:\|[^\]]+)?\]\]", course_raw)
    if m:
        candidate = attach_dir / m.group(1).strip()
        return candidate

    # 2. Canonical map
    if course_stem in DEFAULT_CANONICAL_PDFS:
        return attach_dir / DEFAULT_CANONICAL_PDFS[course_stem]

    # 3. Fallback for new future courses
    safe_title = re.sub(r'[\\/:*?"<>|]', "", course_title).strip() or course_name
    return attach_dir / f"Schema Riassuntivo - {safe_title}.pdf"


def collect_course_bundle(course_path: Path, vault_root: Path) -> dict[str, Any]:
    raw = course_path.read_text(encoding="utf-8", errors="ignore")
    meta, body = parse_frontmatter(raw)
    stem = course_path.stem
    title = stem.replace("Corso - ", "").strip()
    m1 = re.search(r"^#\s+(.+)$", body, re.M)
    if m1:
        title = m1.group(1).replace("Corso — ", "").replace("Corso - ", "").strip()

    # Load Fonti & Note Atomiche indexes
    fonti_dir = vault_root / "03 - Risorse/Fonti"
    atomic_dir = vault_root / "03 - Risorse/Note Atomiche"
    fonti_by_stem: dict[str, tuple[Path, str, dict[str, Any], str]] = {}
    atomic_by_stem: dict[str, tuple[Path, str, dict[str, Any], str]] = {}

    if fonti_dir.is_dir():
        for p in sorted(fonti_dir.glob("*.md")):
            r = p.read_text(encoding="utf-8", errors="ignore")
            m, b = parse_frontmatter(r)
            fonti_by_stem[p.stem] = (p, r, m, b)

    if atomic_dir.is_dir():
        for p in sorted(atomic_dir.glob("*.md")):
            r = p.read_text(encoding="utf-8", errors="ignore")
            m, b = parse_frontmatter(r)
            atomic_by_stem[p.stem] = (p, r, m, b)

    # Collect linked stems from course + inverse wikilinks to this course
    linked_stems = extract_wikilinks(raw)
    for fstem, (_fp, fraw, _fm, _fb) in fonti_by_stem.items():
        if fstem == stem:
            continue
        if stem in extract_wikilinks(fraw) and fstem not in linked_stems:
            linked_stems.append(fstem)

    lessons: list[dict[str, Any]] = []
    handwritten: list[dict[str, Any]] = []
    books: list[dict[str, Any]] = []
    seen_fonti: set[str] = set()

    for lstem in linked_stems:
        if lstem not in fonti_by_stem or lstem in seen_fonti:
            continue
        seen_fonti.add(lstem)
        p, r, m, b = fonti_by_stem[lstem]
        tipo = str(m.get("tipo", "")).lower()
        h1 = re.search(r"^#\s+(.+)$", b, re.M)
        display_title = h1.group(1).strip() if h1 else lstem
        entry = {
            "stem": lstem,
            "path": str(p.relative_to(vault_root)),
            "title": display_title,
            "meta": m,
            "raw": r,
            "body": b,
        }
        if lstem.startswith("Appunti a mano") or tipo == "appunti-mano":
            handwritten.append(entry)
        elif lstem.startswith("Lezione") or tipo == "lezione":
            lessons.append(entry)
        elif not lstem.startswith("Corso -"):
            books.append(entry)

    # Collect atomic notes from course + linked lessons + handwritten notes + inverse links
    atomic_stems: list[str] = []
    search_sources = [raw] + [x["raw"] for x in lessons] + [x["raw"] for x in handwritten]
    for src in search_sources:
        for w in extract_wikilinks(src):
            if w in atomic_by_stem and w not in atomic_stems:
                atomic_stems.append(w)
    course_source_stems = {stem, *(x["stem"] for x in lessons), *(x["stem"] for x in handwritten)}
    for astem, (_ap, araw, _am, _ab) in atomic_by_stem.items():
        if astem in atomic_stems:
            continue
        awinks = set(extract_wikilinks(araw))
        if awinks & course_source_stems:
            atomic_stems.append(astem)

    atomics: list[dict[str, Any]] = []
    for astem in atomic_stems:
        ap, araw, am, ab = atomic_by_stem[astem]
        h1 = re.search(r"^#\s+(.+)$", ab, re.M)
        one_liner = ""
        m_one = re.search(r"\*\*In una frase:\*\*\s*(.+)", ab)
        if m_one:
            one_liner = clean_wikilinks_text(m_one.group(1)).strip()
        spiegazione = extract_section(ab, "spiegazione", "quando si applica")
        esempio = extract_section(ab, "esempio")
        atomics.append(
            {
                "stem": astem,
                "path": str(ap.relative_to(vault_root)),
                "title": h1.group(1).strip() if h1 else astem,
                "meta": am,
                "one_liner": one_liner,
                "spiegazione": spiegazione,
                "esempio": esempio,
                "body": ab,
            }
        )

    schema_pdf = resolve_schema_target(stem, raw, title, vault_root)
    attach_dir = schema_pdf.parent
    cited_blobs = "\n".join([raw, *(x["raw"] for x in lessons), *(x["raw"] for x in books), *(x["raw"] for x in handwritten)])

    unsynthesized_files: list[dict[str, Any]] = []
    if attach_dir.is_dir():
        for att in sorted(attach_dir.iterdir()):
            if not att.is_file() or att.name == schema_pdf.name:
                continue
            if att.suffix.lower() not in (".pdf", ".pptx"):
                continue
            if att.name not in cited_blobs and att.stem not in cited_blobs:
                outline = extract_pptx_outline(att) if att.suffix.lower() == ".pptx" else []
                unsynthesized_files.append(
                    {
                        "name": att.name,
                        "ext": att.suffix.lower(),
                        "size_kb": max(1, round(att.stat().st_size / 1024)),
                        "mtime": dt.datetime.fromtimestamp(att.stat().st_mtime).strftime("%d/%m/%Y"),
                        "outline": outline,
                    }
                )

    qa_pairs = extract_qa_pairs([body, *(x["body"] for x in lessons), *(x["body"] for x in handwritten)])

    return {
        "stem": stem,
        "path": str(course_path.relative_to(vault_root)),
        "course_path": course_path,
        "title": title,
        "meta": meta,
        "raw": raw,
        "body": body,
        "schema_pdf": schema_pdf,
        "schema_rel": str(schema_pdf.relative_to(vault_root)),
        "lessons": lessons,
        "handwritten": handwritten,
        "atomics": atomics,
        "books": books,
        "unsynthesized": unsynthesized_files,
        "qa_pairs": qa_pairs,
    }


def render_course_html(bundle: dict[str, Any], generated_dt: dt.datetime | None = None) -> str:
    now = generated_dt or dt.datetime.now()
    date_it = now.strftime("%d/%m/%Y")
    palette = COURSE_PALETTES.get(bundle["stem"], DEFAULT_PALETTE)
    docente = clean_wikilinks_text(str(bundle["meta"].get("docente_o_piattaforma", "")))
    modulo = clean_wikilinks_text(str(bundle["meta"].get("modulo", "")))
    title_esc = html.escape(bundle["title"])

    counts_parts = [
        f"{len(bundle['lessons'])} Lezioni",
        f"{len(bundle['handwritten'])} Appunti a mano",
        f"{len(bundle['atomics'])} Note Atomiche",
    ]
    if bundle["books"]:
        counts_parts.append(f"{len(bundle['books'])} Testi")
    pill_text = f"{' · '.join(counts_parts)} · Agg. {date_it}"

    # Course overview sections (Obiettivo + Concetti principali dal programma)
    overview_blocks: list[str] = []
    obj_md = extract_section(bundle["body"], "obiettivo")
    prog_md = extract_section(bundle["body"], "concetti principali", "programma")
    if obj_md:
        overview_blocks.append(
            f'<div class="card card-accent"><h4>Obiettivo del Corso</h4>{markdown_to_html(obj_md)}</div>'
        )
    if prog_md:
        overview_blocks.append(
            f'<div class="card card-soft"><h4>Mappa del Programma e Moduli</h4>{markdown_to_html(prog_md)}</div>'
        )
    overview_html = (
        f'<div class="grid-2">{"".join(overview_blocks)}</div>'
        if len(overview_blocks) == 2
        else "".join(overview_blocks)
    )

    # Lessons sections
    lessons_html_parts: list[str] = []
    for idx, les in enumerate(bundle["lessons"], start=1):
        cleaned_body = strip_noise_sections(les["body"])
        les_html = markdown_to_html(cleaned_body)
        les_date = str(les["meta"].get("creato", ""))
        date_badge = f'<span class="ph-tag">{html.escape(les_date)}</span>' if les_date else ""
        lessons_html_parts.append(
            f"""
            <section class="lesson-block">
              <div class="page-header">
                <span class="ph-title">{idx}. {html.escape(les["title"])}</span>
                {date_badge}
              </div>
              <div class="lesson-body">{les_html}</div>
            </section>
            """
        )

    # Unsynthesized newly imported attachments
    unsynth_html = ""
    if bundle["unsynthesized"]:
        cards = []
        for u in bundle["unsynthesized"]:
            outline_html = ""
            if u["outline"]:
                items = "".join(f"<li>{html.escape(line)}</li>" for line in u["outline"][:12])
                outline_html = f"<ul>{items}</ul>"
            else:
                outline_html = "<p>Allegato presente nella cartella del corso (PDF pronto per eventuale sintesi dedicata).</p>"
            cards.append(
                f"""
                <div class="card card-amber">
                  <h4>{html.escape(u["name"])} <span class="badge">{u["ext"].upper()} · {u["size_kb"]} KB · {html.escape(u["mtime"])}</span></h4>
                  {outline_html}
                </div>
                """
            )
        unsynth_html = f"""
        <section class="major-section">
          <div class="sec-title">Nuovi Materiali Importati (Anteprima Diretta)</div>
          <div class="stack-cards">{"".join(cards)}</div>
        </section>
        """

    # Handwritten notes section
    handwritten_html = ""
    if bundle["handwritten"]:
        hw_cards = []
        for hw in bundle["handwritten"]:
            cleaned = strip_noise_sections(hw["body"])
            # Keep Syntesi Rapida + Trascrizione Strutturata cleanly
            hw_date = str(hw["meta"].get("data_appunti") or hw["meta"].get("creato") or "")
            db = f'<span class="badge">{html.escape(hw_date)}</span>' if hw_date else ""
            hw_cards.append(
                f"""
                <article class="card card-soft hw-card">
                  <div class="hw-head">
                    <h4>{html.escape(hw["title"])}</h4>
                    {db}
                  </div>
                  {markdown_to_html(cleaned)}
                </article>
                """
            )
        handwritten_html = f"""
        <section class="major-section">
          <div class="sec-title">Appunti Presi a Mano Integrati ({len(bundle["handwritten"])})</div>
          <div class="stack-cards">{"".join(hw_cards)}</div>
        </section>
        """

    # Atomic notes summary grid
    atomic_html = ""
    if bundle["atomics"]:
        a_cards = []
        for at in bundle["atomics"]:
            one = f'<p class="atomic-one"><strong>Sintesi:</strong> {html.escape(at["one_liner"])}</p>' if at["one_liner"] else ""
            spieg = markdown_to_html(at["spiegazione"]) if at["spiegazione"] else ""
            ex = f'<div class="atomic-ex"><strong>Esempio:</strong> {markdown_to_html(at["esempio"])}</div>' if at["esempio"] else ""
            pad = at["meta"].get("padronanza", "")
            pad_badge = f'<span class="badge">Padronanza {html.escape(str(pad))}/5</span>' if str(pad) != "" else ""
            a_cards.append(
                f"""
                <article class="card card-accent atomic-card">
                  <div class="hw-head">
                    <h4>{html.escape(at["title"])}</h4>
                    {pad_badge}
                  </div>
                  {one}
                  {spieg}
                  {ex}
                </article>
                """
            )
        atomic_html = f"""
        <section class="major-section">
          <div class="sec-title">Concetti Fondamentali — Note Atomiche ({len(bundle["atomics"])})</div>
          <div class="grid-2">{"".join(a_cards)}</div>
        </section>
        """

    # Reference books / extra sources table
    books_html = ""
    if bundle["books"]:
        rows_html = []
        for bk in bundle["books"]:
            author = clean_wikilinks_text(str(bk["meta"].get("autore") or bk["meta"].get("docente_o_piattaforma") or ""))
            cleaned = strip_noise_sections(bk["body"])
            # Take compact summary (first ~450 chars of plain bullets/paragraphs)
            snippet_lines = [
                ln.strip()
                for ln in cleaned.splitlines()
                if ln.strip() and not ln.strip().startswith("#")
            ][:5]
            summary_html = markdown_to_html("\n".join(snippet_lines))
            rows_html.append(
                f"<tr><td><strong>{html.escape(bk['title'])}</strong>"
                + (f"<br><small>{html.escape(author)}</small>" if author else "")
                + f"</td><td>{summary_html}</td></tr>"
            )
        books_html = f"""
        <section class="major-section">
          <div class="sec-title">Testi di Riferimento &amp; Ricerche Collegate ({len(bundle["books"])})</div>
          <table>
            <thead><tr><th style="width:30%">Fonte / Autore</th><th>Punti Chiave dal Second Brain</th></tr></thead>
            <tbody>{"".join(rows_html)}</tbody>
          </table>
        </section>
        """

    # Active Recall Q&A section
    qa_html = ""
    if bundle["qa_pairs"]:
        qa_cards = "".join(
            f"""
            <div class="qa">
              <div class="qa-q">{html.escape(q)}</div>
              <p class="qa-a">{html.escape(a)}</p>
            </div>
            """
            for q, a in bundle["qa_pairs"]
        )
        qa_html = f"""
        <section class="major-section">
          <div class="sec-title">Domande di Ripasso Attivo (Active Recall · {len(bundle["qa_pairs"])})</div>
          {qa_cards}
        </section>
        """

    footer_label = (modulo or bundle["title"]).replace('"', "'")
    return f"""<!DOCTYPE html>
<html lang="it">
<head>
<meta charset="UTF-8">
<title>Schema Riassuntivo — {title_esc}</title>
<style>
  @page {{
    size: A4 portrait;
    margin: 12mm 13mm 14mm 13mm;
    @bottom-left {{
      content: "{footer_label} · Agg. {date_it}";
      font-family: -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif;
      font-size: 7.4pt;
      color: #64748B;
    }}
    @bottom-right {{
      content: "Pag. " counter(page) " / " counter(pages);
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 7.4pt;
      color: #64748B;
    }}
  }}
  :root {{
    --ink: #0F172A;
    --navy: {palette["navy"]};
    --accent: {palette["accent"]};
    --slate: #334155;
    --muted: #64748B;
    --bg-soft: #F8FAFC;
    --bg-accent: {palette["soft_bg"]};
    --border-accent: {palette["soft_border"]};
    --border: #CBD5E1;
  }}
  * {{
    box-sizing: border-box;
    -webkit-print-color-adjust: exact !important;
    print-color-adjust: exact !important;
  }}
  html, body {{
    margin: 0;
    padding: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif;
    font-size: 8.5pt;
    line-height: 1.4;
    color: var(--ink);
    background: #FFFFFF;
  }}
  .hero {{
    background: linear-gradient(135deg, {palette["hero_a"]} 0%, {palette["hero_b"]} 100%);
    color: #FFFFFF;
    border-radius: 8px;
    padding: 13px 16px;
    margin-bottom: 11px;
    border-bottom: 3.5px solid var(--accent);
  }}
  .hero-top {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    margin-bottom: 5px;
  }}
  .hero-kicker {{
    font-family: ui-monospace, Menlo, monospace;
    font-size: 7.2pt;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: #E2E8F0;
    font-weight: 700;
  }}
  .hero-pill {{
    font-family: ui-monospace, Menlo, monospace;
    font-size: 7pt;
    background: rgba(255,255,255,0.16);
    border: 1px solid rgba(255,255,255,0.28);
    color: #F8FAFC;
    padding: 2px 8px;
    border-radius: 999px;
    white-space: nowrap;
  }}
  .hero h1 {{
    font-family: Georgia, serif;
    font-size: 16pt;
    line-height: 1.15;
    margin: 0 0 4px 0;
    color: #FFFFFF;
  }}
  .hero-sub {{
    font-size: 8pt;
    color: #E2E8F0;
    margin: 0;
  }}
  .sec-title {{
    font-family: Georgia, serif;
    font-size: 10.5pt;
    font-weight: 700;
    color: var(--navy);
    border-left: 3.5px solid var(--accent);
    padding-left: 8px;
    margin: 12px 0 7px 0;
    break-after: avoid;
    page-break-after: avoid;
  }}
  .page-header {{
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 10px;
    border-bottom: 2px solid var(--navy);
    padding-bottom: 4px;
    margin: 12px 0 7px 0;
    break-after: avoid;
    page-break-after: avoid;
  }}
  .ph-title {{
    font-family: Georgia, serif;
    font-size: 11.2pt;
    font-weight: 700;
    color: var(--ink);
  }}
  .ph-tag {{
    font-family: ui-monospace, Menlo, monospace;
    font-size: 7.2pt;
    color: var(--navy);
    font-weight: 700;
    white-space: nowrap;
  }}
  .grid-2 {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 8px;
    margin-bottom: 8px;
  }}
  .stack-cards {{
    display: flex;
    flex-direction: column;
    gap: 8px;
  }}
  .card {{
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 8px 10px;
    background: #FFFFFF;
    break-inside: avoid-page;
    page-break-inside: avoid;
  }}
  .hw-card {{
    break-inside: auto;
    page-break-inside: auto;
  }}
  .card-soft {{
    background: var(--bg-soft);
  }}
  .card-accent {{
    background: var(--bg-accent);
    border-color: var(--border-accent);
  }}
  .card-amber {{
    background: #FFFBEB;
    border-color: #FDE68A;
  }}
  .hw-head {{
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 8px;
    margin-bottom: 4px;
  }}
  h3 {{
    font-size: 9.2pt;
    color: var(--navy);
    margin: 7px 0 3px 0;
    font-weight: 700;
    break-after: avoid;
  }}
  h4 {{
    margin: 0 0 4px 0;
    font-size: 8.8pt;
    color: var(--ink);
    font-weight: 700;
  }}
  p, li {{
    margin: 0 0 3px 0;
    font-size: 8.15pt;
    color: var(--slate);
  }}
  ul, ol {{
    margin: 2px 0 4px 0;
    padding-left: 15px;
  }}
  li.sub-li {{
    margin-left: 12px;
    list-style-type: circle;
  }}
  li:last-child, p:last-child {{
    margin-bottom: 0;
  }}
  .lesson-body {{
    padding-left: 2px;
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    margin: 5px 0 8px 0;
    font-size: 7.9pt;
  }}
  th {{
    background: var(--navy);
    color: #FFFFFF;
    text-align: left;
    padding: 5px 7px;
    font-weight: 600;
    font-size: 7.7pt;
  }}
  td {{
    border: 1px solid var(--border);
    padding: 4.5px 7px;
    vertical-align: top;
    color: var(--slate);
  }}
  tr:nth-child(even) td {{
    background: var(--bg-soft);
  }}
  .callout {{
    border-left: 3px solid var(--accent);
    background: var(--bg-accent);
    padding: 5px 9px;
    border-radius: 0 5px 5px 0;
    margin: 5px 0;
    font-size: 8.1pt;
    color: var(--ink);
  }}
  .badge {{
    display: inline-block;
    font-family: ui-monospace, Menlo, monospace;
    font-size: 6.8pt;
    padding: 1px 5px;
    border-radius: 4px;
    background: #FFFFFF;
    border: 1px solid var(--border);
    color: var(--navy);
    font-weight: 700;
    white-space: nowrap;
  }}
  .qa {{
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 6px 9px;
    margin-bottom: 6px;
    background: var(--bg-soft);
    break-inside: avoid;
    page-break-inside: avoid;
  }}
  .qa-q {{
    font-weight: 700;
    color: var(--navy);
    font-size: 8.2pt;
    margin-bottom: 2px;
  }}
  .qa-a {{
    color: var(--slate);
    font-size: 8.05pt;
    margin: 0;
  }}
  .flow-box {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 5px;
    margin: 6px 0;
    break-inside: avoid;
  }}
  .flow-node {{
    flex: 1;
    border: 1px solid var(--border-accent);
    background: var(--bg-accent);
    border-radius: 5px;
    padding: 5px 6px;
    text-align: center;
    font-size: 7.6pt;
    font-weight: 600;
    color: var(--navy);
  }}
  .flow-arr {{
    color: var(--accent);
    font-weight: 700;
    font-size: 10pt;
  }}
  .soft-hr {{
    border: 0;
    border-top: 1px dashed var(--border);
    margin: 6px 0;
  }}
  .atomic-one {{
    color: var(--ink);
    margin-bottom: 4px;
  }}
  .atomic-ex {{
    margin-top: 4px;
    padding-top: 4px;
    border-top: 1px dashed var(--border-accent);
    font-size: 7.9pt;
  }}
  code {{
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 7.6pt;
    background: rgba(15, 23, 42, 0.06);
    padding: 0.5px 3px;
    border-radius: 3px;
  }}
  a {{
    color: var(--navy);
    text-decoration: underline;
    word-break: break-word;
  }}
</style>
</head>
<body>
  <header class="hero">
    <div class="hero-top">
      <span class="hero-kicker">{html.escape(palette["kicker"])}</span>
      <span class="hero-pill">{html.escape(pill_text)}</span>
    </div>
    <h1>{title_esc}</h1>
    <p class="hero-sub">{html.escape(docente or "Master IED in Comunicazione 26/27")} · Schema riassuntivo vivo dal Second Brain</p>
  </header>

  {overview_html}
  {"".join(lessons_html_parts)}
  {unsynth_html}
  {handwritten_html}
  {atomic_html}
  {books_html}
  {qa_html}
</body>
</html>
"""


def render_html_to_pdf(html_text: str, out_pdf: Path) -> None:
    chrome = Path(CHROME_BIN)
    if not chrome.is_file():
        raise RuntimeError(f"Google Chrome non trovato in {CHROME_BIN}")

    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="wasdelo-schema-") as tmpdir:
        tmp_path = Path(tmpdir)
        html_file = tmp_path / "schema.html"
        pdf_tmp = tmp_path / "schema.pdf"
        user_data = tmp_path / "chrome-profile"
        html_file.write_text(html_text, encoding="utf-8")
        file_url = "file://" + urllib.parse.quote(str(html_file))

        base_flags = [
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            "--no-pdf-header-footer",
            f"--user-data-dir={user_data}",
            f"--print-to-pdf={pdf_tmp}",
            file_url,
        ]
        attempts = [
            [str(chrome), "--headless=new", *base_flags],
            [str(chrome), "--headless", *base_flags],
        ]
        last_err = ""
        for cmd in attempts:
            if pdf_tmp.exists():
                pdf_tmp.unlink()
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
            if proc.returncode == 0 and pdf_tmp.is_file() and pdf_tmp.stat().st_size > 2048:
                header = pdf_tmp.read_bytes()[:5]
                if header == b"%PDF-":
                    fd, staged_name = tempfile.mkstemp(
                        dir=str(out_pdf.parent), prefix=".schema-", suffix=".pdf.tmp"
                    )
                    os.close(fd)
                    staged = Path(staged_name)
                    staged.write_bytes(pdf_tmp.read_bytes())
                    os.chmod(staged, 0o644)
                    os.replace(staged, out_pdf)
                    return
            last_err = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"Generazione PDF Chrome fallita per {out_pdf.name}: {last_err[:300]}")


def update_course_note_schema_line(bundle: dict[str, Any], date_it: str) -> None:
    course_path: Path = bundle["course_path"]
    raw = course_path.read_text(encoding="utf-8")
    pdf_name = bundle["schema_pdf"].name
    parts = [f"{len(bundle['lessons'])} lezioni"]
    if bundle["handwritten"]:
        parts.append(f"{len(bundle['handwritten'])} appunti a mano")
    if bundle["atomics"]:
        parts.append(f"{len(bundle['atomics'])} Note Atomiche")
    if bundle["books"]:
        parts.append(f"{len(bundle['books'])} testi")
    if bundle["unsynthesized"]:
        parts.append(f"{len(bundle['unsynthesized'])} nuovi allegati")
    desc = f"*(schema riassuntivo {' + '.join(parts)}, aggiornato al {date_it})*"
    new_line = f"- [[{pdf_name}]] {desc}"

    pattern = re.compile(
        r"^(?:- \[\[" + re.escape(pdf_name) + r"(?:\|[^\]]+)?\]\][^\n]*)$",
        re.MULTILINE,
    )
    if pattern.search(raw):
        updated = pattern.sub(new_line, raw, count=1)
    elif "## 📄 Schemi e Sintesi" in raw:
        updated = raw.replace(
            "## 📄 Schemi e Sintesi\n",
            f"## 📄 Schemi e Sintesi\n{new_line}\n",
            1,
        )
    elif "## 🔗 Collegamenti" in raw:
        updated = raw.replace(
            "## 🔗 Collegamenti",
            f"## 📄 Schemi e Sintesi\n{new_line}\n\n## 🔗 Collegamenti",
            1,
        )
    else:
        updated = raw.rstrip() + f"\n\n## 📄 Schemi e Sintesi\n{new_line}\n"

    if updated != raw:
        course_path.write_text(updated, encoding="utf-8")


def append_log_entry(vault_root: Path, results: list[dict[str, Any]]) -> None:
    log_path = vault_root / "99 - Sistema/Log Conoscenza.md"
    if not log_path.is_file() or not results:
        return
    today = dt.date.today().strftime("%Y-%m-%d")
    names = ", ".join(f"`{r['pdf_name']}`" for r in results)
    entry = f"- **{today} — Aggiornamento Schemi PDF:** rigenerati {len(results)} schemi corso ({names})."
    cur = log_path.read_text(encoding="utf-8", errors="ignore")
    if entry not in cur:
        log_path.write_text(cur.rstrip() + "\n" + entry + "\n", encoding="utf-8")


def find_course_files(vault_root: Path, course_filter: str = "") -> list[Path]:
    fonti_dir = vault_root / "03 - Risorse/Fonti"
    courses = sorted(fonti_dir.glob("Corso - *.md"))
    q = course_filter.strip().lower()
    if not q or q == "all":
        return courses
    return [c for c in courses if q == c.stem.lower() or q in c.stem.lower()]


def generate_schemas(vault_root: Path, course_filter: str = "") -> dict[str, Any]:
    course_files = find_course_files(vault_root, course_filter)
    if not course_files:
        raise RuntimeError(f"Nessun corso trovato per filtro '{course_filter}'.")

    now = dt.datetime.now()
    date_it = now.strftime("%d/%m/%Y")
    results: list[dict[str, Any]] = []
    errors: list[str] = []

    for cp in course_files:
        try:
            bundle = collect_course_bundle(cp, vault_root)
            html_doc = render_course_html(bundle, now)
            render_html_to_pdf(html_doc, bundle["schema_pdf"])
            update_course_note_schema_line(bundle, date_it)
            results.append(
                {
                    "stem": bundle["stem"],
                    "title": bundle["title"],
                    "pdf_name": bundle["schema_pdf"].name,
                    "pdf_path": bundle["schema_rel"],
                    "size_bytes": bundle["schema_pdf"].stat().st_size,
                    "lessons": len(bundle["lessons"]),
                    "handwritten": len(bundle["handwritten"]),
                    "atomics": len(bundle["atomics"]),
                    "books": len(bundle["books"]),
                    "unsynthesized": len(bundle["unsynthesized"]),
                    "qa_pairs": len(bundle["qa_pairs"]),
                }
            )
        except Exception as exc:
            errors.append(f"{cp.stem}: {exc}")

    if results:
        append_log_entry(vault_root, results)

    return {
        "ok": len(results) > 0 and not errors,
        "updated_at": now.strftime("%Y-%m-%d %H:%M"),
        "date_it": date_it,
        "count": len(results),
        "schemas": results,
        "errors": errors,
    }


def run_self_test(vault_root: Path) -> int:
    print("[self-test] 1. Discovery corsi Master...")
    courses = find_course_files(vault_root)
    assert len(courses) >= 4, f"Attesi >=4 corsi, trovati {len(courses)}"
    print(f"  PASS: trovati {len(courses)} corsi")

    print("[self-test] 2. Estrazione bundle aggiornati (incluse Lez. 2 & G03)...")
    bundles = [collect_course_bundle(cp, vault_root) for cp in courses]
    by_stem = {b["stem"]: b for b in bundles}
    salvini = by_stem["Corso - Diritto dell'Informazione e della Comunicazione Digitale"]
    assert any("Lezione 2" in l["stem"] for l in salvini["lessons"]), "Lezione 2 Salvini mancante"
    assert len(salvini["handwritten"]) >= 2, "Appunti a mano Salvini mancanti"
    assert len(salvini["atomics"]) >= 4, "Note atomiche Salvini mancanti"

    diloreto = by_stem["Corso - Metodologia Progettuale della Comunicazione Visiva"]
    assert any("Lezione 2" in l["stem"] for l in diloreto["lessons"]), "Lezione 2 Di Loreto mancante"

    tartaglia = by_stem["Corso - Fondamenti di Marketing Culturale"]
    assert any("G03" in l["stem"] for l in tartaglia["lessons"]), "Lezione G03 Tartaglia mancante"
    assert len(tartaglia["books"]) >= 12, "Testi Tartaglia mancanti"
    print("  PASS: tutti i contenuti recenti rilevati")

    print("[self-test] 3. Nomi PDF canonici & preservazione wikilink...")
    for stem, expected_name in DEFAULT_CANONICAL_PDFS.items():
        actual_name = by_stem[stem]["schema_pdf"].name
        assert actual_name == expected_name, f"{stem}: atteso {expected_name}, ottenuto {actual_name}"
    print("  PASS: nomi canonici preservati")

    print("[self-test] 4. Rendering HTML A4 in memoria senza scritture sul vault...")
    with tempfile.TemporaryDirectory(prefix="schema-selftest-") as tmp:
        for b in bundles:
            html_doc = render_course_html(b)
            assert "<title>Schema Riassuntivo" in html_doc
            assert "<!DOCTYPE html>" in html_doc
            (Path(tmp) / f"{b['stem']}.html").write_text(html_doc, encoding="utf-8")
    print(f"  PASS: {len(bundles)} HTML A4 generati e validati in tmp")

    print("[self-test] 5. Verifica presenza binario Chrome headless...")
    assert Path(CHROME_BIN).is_file(), f"Chrome non trovato: {CHROME_BIN}"
    print("  PASS: Chrome disponibile")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Generatore Schemi PDF Corsi — wasdelo brain OS")
    parser.add_argument("--all", action="store_true", help="Aggiorna gli schemi PDF di tutti i corsi")
    parser.add_argument("--course", default="", help="Aggiorna solo il corso indicato (stem o parte del nome)")
    parser.add_argument("--json", action="store_true", help="Stampa risultato in JSON")
    parser.add_argument("--self-test", action="store_true", help="Esegue i test interni senza modificare il vault")
    args = parser.parse_args()

    vault_root = detect_vault_root()
    if args.self_test:
        return run_self_test(vault_root)

    if not args.all and not args.course:
        args.all = True

    res = generate_schemas(vault_root, args.course)
    if args.json:
        print(json.dumps(res, ensure_ascii=False))
    else:
        for s in res["schemas"]:
            kb = round(s["size_bytes"] / 1024)
            print(f"[OK] {s['pdf_name']} ({kb} KB) — {s['lessons']} lez, {s['handwritten']} app, {s['atomics']} atom")
        if res["errors"]:
            for e in res["errors"]:
                print(f"[ERRORE] {e}", file=sys.stderr)
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
