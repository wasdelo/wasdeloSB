#!/usr/bin/env python3
"""Health check and LLM-Wiki linter for wasdelo's Second Brain."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any

WIKILINK_RE = re.compile(r"\[\[([^\[\]|#]+)(?:#[^\[\]|]+)?(?:\|([^\[\]]+))?\]\]")
FENCE_RE = re.compile(r"```[\s\S]*?```", re.MULTILINE)
INLINE_CODE_RE = re.compile(r"`[^`\n]+`")


def resolve_vault_root() -> Path:
    here = Path(__file__).resolve()
    for cand in [Path.cwd().resolve(), *here.parents]:
        if (cand / "99 - Sistema").is_dir():
            return cand
    return here.parents[4]


def parse_frontmatter(text: str) -> tuple[bool, dict[str, Any], str]:
    if not text.startswith("---"):
        return False, {}, text
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return False, {}, text
    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() in ("---", "..."):
            end_idx = idx
            break
    if end_idx is None:
        return False, {}, text

    meta: dict[str, Any] = {}
    curr_list: str | None = None
    for raw in lines[1:end_idx]:
        line = raw.rstrip("\r\n")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        lm = re.match(r"^\s*-\s+(.*)$", line)
        if lm and curr_list:
            val = lm.group(1).strip().strip('"').strip("'")
            meta.setdefault(curr_list, []).append(val)
            continue
        kv = re.match(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$", line)
        if kv:
            k, v = kv.group(1), kv.group(2).strip()
            if v == "":
                meta[k] = []
                curr_list = k
            else:
                curr_list = None
                if (v.startswith('"') and v.endswith('"')) or (
                    v.startswith("'") and v.endswith("'")
                ):
                    v = v[1:-1]
                meta[k] = v
    body = "".join(lines[end_idx + 1 :])
    return True, meta, body


def strip_code(text: str) -> str:
    cleaned = FENCE_RE.sub("", text)
    return INLINE_CODE_RE.sub("", cleaned)


def extract_wikilinks(text: str) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for m in WIKILINK_RE.finditer(strip_code(text)):
        target = unicodedata.normalize("NFC", m.group(1).strip())
        if target and target not in seen:
            seen.add(target)
            out.append(target)
    return out


def sha256_file(path: Path) -> str | None:
    try:
        h = hashlib.sha256()
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


def lint_vault(vault_root: Path) -> dict[str, Any]:
    today = dt.date.today().strftime("%Y-%m-%d")
    md_files: list[Path] = []
    att_by_name: dict[str, str] = {}
    att_hashes: dict[str, list[str]] = {}

    for path in sorted(vault_root.rglob("*")):
        rel_obj = path.relative_to(vault_root)
        if any(part.startswith(".") for part in rel_obj.parts):
            continue
        if not path.is_file():
            continue
        rel = unicodedata.normalize("NFC", str(rel_obj))
        if path.suffix.lower() == ".md":
            md_files.append(path)
        elif rel.startswith("99 - Sistema/Allegati/"):
            att_by_name.setdefault(unicodedata.normalize("NFC", path.name), rel)
            digest = sha256_file(path)
            if digest:
                att_hashes.setdefault(digest, []).append(rel)

    stem_to_rel: dict[str, str] = {}
    parsed_notes: list[dict[str, Any]] = []
    yaml_errors: list[dict[str, str]] = []

    for path in md_files:
        rel = unicodedata.normalize("NFC", str(path.relative_to(vault_root)))
        raw = path.read_text(encoding="utf-8", errors="ignore")
        ok_yaml, meta, _ = parse_frontmatter(raw)
        is_root_doc = rel in ("AGENTS.md", "Guida al Second Brain.md")
        if not ok_yaml and not is_root_doc:
            yaml_errors.append({"path": rel, "issue": "Frontmatter YAML mancante o non chiuso"})
        stem = unicodedata.normalize("NFC", path.stem)
        stem_to_rel.setdefault(stem, rel)
        parsed_notes.append(
            {
                "rel": rel,
                "stem": stem,
                "meta": meta,
                "raw": raw,
                "links": extract_wikilinks(raw),
            }
        )

    broken_wikilinks: list[dict[str, str]] = []
    inbound: dict[str, set[str]] = {n["rel"]: set() for n in parsed_notes}
    moc_links: set[str] = set()

    for note in parsed_notes:
        rel = note["rel"]
        is_template = rel.startswith("99 - Sistema/Template/")
        is_moc = rel.startswith("02 - Aree/") and Path(rel).name.startswith("MOC - ")
        for target in note["links"]:
            target_rel = stem_to_rel.get(target) or att_by_name.get(target)
            if not target_rel:
                if not is_template:
                    broken_wikilinks.append({"source": rel, "target": target})
            else:
                if target_rel in inbound and target_rel != rel:
                    inbound[target_rel].add(rel)
                if is_moc and target_rel in inbound:
                    moc_links.add(target_rel)

    orphan_notes: list[str] = []
    pending_distillation: list[dict[str, str]] = []
    sparse_atomic: list[dict[str, Any]] = []
    review_due: list[dict[str, Any]] = []

    for note in parsed_notes:
        rel = note["rel"]
        meta = note["meta"]
        tags = meta.get("tags") if isinstance(meta.get("tags"), list) else []
        tag_strs = [str(t) for t in tags]

        excluded_orphan = (
            rel in ("Home.md", "AGENTS.md", "Guida al Second Brain.md")
            or rel.startswith("05 - Daily/")
            or rel.startswith("99 - Sistema/Template/")
        )
        if not excluded_orphan and len(inbound.get(rel, set())) == 0:
            orphan_notes.append(rel)

        if rel.startswith("00 - Inbox/") or (
            "stato/da-distillare" in tag_strs and not rel.startswith("99 - Sistema/")
        ):
            pending_distillation.append(
                {
                    "path": rel,
                    "reason": "In 00 - Inbox" if rel.startswith("00 - Inbox/") else "Tag stato/da-distillare",
                }
            )

        if rel.startswith("03 - Risorse/Note Atomiche/"):
            atomic_neighbors = [
                stem_to_rel[t]
                for t in note["links"]
                if t in stem_to_rel
                and stem_to_rel[t].startswith("03 - Risorse/Note Atomiche/")
                and stem_to_rel[t] != rel
            ]
            in_moc = rel in moc_links
            if len(atomic_neighbors) < 2 or not in_moc:
                sparse_atomic.append(
                    {
                        "path": rel,
                        "atomic_links": len(atomic_neighbors),
                        "in_moc": in_moc,
                    }
                )
            next_rev = str(meta.get("prossimo_ripasso") or "").strip()
            if not next_rev or next_rev <= today:
                review_due.append(
                    {
                        "path": rel,
                        "title": note["stem"],
                        "prossimo_ripasso": next_rev or "mai",
                        "padronanza": int(meta.get("padronanza") or 0)
                        if str(meta.get("padronanza") or "").isdigit()
                        else 0,
                    }
                )

    duplicate_attachments = [
        paths for paths in att_hashes.values() if len(paths) > 1
    ]

    score = 100
    score -= min(40, len(yaml_errors) * 10)
    score -= min(30, len(broken_wikilinks) * 8)
    score -= min(15, len(orphan_notes) * 3)
    score -= min(10, len(duplicate_attachments) * 5)
    score -= min(10, len(sparse_atomic) * 2)
    score = max(0, score)

    return {
        "checked_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "today": today,
        "health_score": score,
        "summary": {
            "total_notes": len(parsed_notes),
            "total_attachments": len(att_by_name),
            "yaml_errors": len(yaml_errors),
            "broken_wikilinks": len(broken_wikilinks),
            "orphan_notes": len(orphan_notes),
            "pending_distillation": len(pending_distillation),
            "sparse_atomic": len(sparse_atomic),
            "review_due": len(review_due),
            "duplicate_attachments": len(duplicate_attachments),
        },
        "yaml_errors": yaml_errors,
        "broken_wikilinks": broken_wikilinks,
        "orphan_notes": orphan_notes,
        "pending_distillation": pending_distillation,
        "sparse_atomic": sparse_atomic,
        "review_due": review_due,
        "duplicate_attachments": duplicate_attachments,
    }


def format_markdown(report: dict[str, Any]) -> str:
    s = report["summary"]
    lines = [
        f"# Lint Vault — Punteggio Salute: {report['health_score']}/100",
        f"*Controllo eseguito il {report['checked_at']} · {s['total_notes']} note · {s['total_attachments']} allegati*",
        "",
        f"- **Errori YAML:** {s['yaml_errors']}",
        f"- **Wikilink rotti:** {s['broken_wikilinks']}",
        f"- **Note orfane:** {s['orphan_notes']}",
        f"- **Da distillare:** {s['pending_distillation']}",
        f"- **Atomiche poco collegate:** {s['sparse_atomic']}",
        f"- **Ripasso in scadenza oggi:** {s['review_due']}",
        f"- **Allegati duplicati (SHA-256):** {s['duplicate_attachments']}",
    ]
    if report["yaml_errors"]:
        lines.extend(["", "## Errori YAML"])
        lines.extend(f"- `{e['path']}`: {e['issue']}" for e in report["yaml_errors"])
    if report["broken_wikilinks"]:
        lines.extend(["", "## Wikilink rotti"])
        lines.extend(
            f"- `{b['source']}` → `[[{b['target']}]]`" for b in report["broken_wikilinks"]
        )
    if report["orphan_notes"]:
        lines.extend(["", "## Note orfane"])
        lines.extend(f"- `{p}`" for p in report["orphan_notes"])
    if report["pending_distillation"]:
        lines.extend(["", "## Fonti o Inbox da distillare"])
        lines.extend(
            f"- `{p['path']}` ({p['reason']})" for p in report["pending_distillation"]
        )
    return "\n".join(lines)


def main() -> int:
    root = resolve_vault_root()
    report = lint_vault(root)
    if "--markdown" in sys.argv:
        print(format_markdown(report))
    else:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
