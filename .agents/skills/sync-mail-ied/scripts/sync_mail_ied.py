#!/usr/bin/env python3
"""Sincronizza la casella Gmail IED con il Second Brain (read-only + deduplicazione SHA-256)."""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import email.utils
import hashlib
import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from html.parser import HTMLParser
from pathlib import Path
from typing import Any


VAULT_ROOT = Path(__file__).resolve().parents[4]
MAIL_DIR = VAULT_ROOT / "03 - Risorse/Mail IED"
ATTACH_BASE = VAULT_ROOT / "99 - Sistema/Allegati"
MAIL_ATTACH_DIR = ATTACH_BASE / "Mail IED"
REGISTRY_PATH = VAULT_ROOT / "99 - Sistema/Sync Mail IED.md"


class _HTMLTextExtractor(HTMLParser):
    """Converte HTML email in testo leggibile preservando paragrafi e link."""

    BLOCK_TAGS = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "hr"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._out: list[str] = []
        self._skip_depth = 0
        self._link_href: str | None = None
        self._link_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in ("style", "script", "head"):
            self._skip_depth += 1
            return
        if self._skip_depth:
            return
        if t in self.BLOCK_TAGS:
            self._out.append("\n")
        if t == "li":
            self._out.append("- ")
        if t == "a":
            href = dict(attrs).get("href") or ""
            if href.startswith(("http://", "https://")):
                self._link_href = href
                self._link_text = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("style", "script", "head") and self._skip_depth:
            self._skip_depth -= 1
            return
        if self._skip_depth:
            return
        if t == "a" and self._link_href:
            label = re.sub(r"\s+", " ", "".join(self._link_text)).strip()
            if label and self._link_href not in label:
                self._out.append(f" ({self._link_href})")
            self._link_href = None
            self._link_text = []
        if t in ("p", "div", "tr", "h1", "h2", "h3", "h4"):
            self._out.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        self._out.append(data)
        if self._link_href is not None:
            self._link_text.append(data)

    def get_text(self) -> str:
        raw = "".join(self._out)
        lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in raw.splitlines()]
        text = "\n".join(lines)
        return re.sub(r"\n{3,}", "\n\n", text).strip()


def html_to_text(markup: str) -> str:
    parser = _HTMLTextExtractor()
    parser.feed(markup or "")
    parser.close()
    return parser.get_text()


def run_gmail(args: list[str], timeout: int = 30) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["gmail", *args],
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        timeout=timeout,
    )


def decode_b64url(data: str) -> str:
    if not data:
        return ""
    pad = "=" * ((4 - len(data) % 4) % 4)
    try:
        raw = base64.urlsafe_b64decode(data + pad)
        return raw.decode("utf-8", errors="replace")
    except Exception:
        return ""


def _extract_bodies(part: dict[str, Any], plain_out: list[str], html_out: list[str]) -> None:
    mime = (part.get("mimeType") or "").lower()
    body = part.get("body") or {}
    if mime == "text/plain" and body.get("data"):
        plain_out.append(decode_b64url(body["data"]))
    elif mime == "text/html" and body.get("data"):
        html_out.append(decode_b64url(body["data"]))
    for sub in part.get("parts") or []:
        _extract_bodies(sub, plain_out, html_out)


def _header_value(headers: list[dict[str, str]], name: str) -> str:
    target = name.lower()
    for h in headers or []:
        if (h.get("name") or "").lower() == target:
            return h.get("value") or ""
    return ""


def _extract_attachments(part: dict[str, Any], out: list[dict[str, Any]]) -> None:
    filename = unicodedata.normalize("NFC", (part.get("filename") or "").strip())
    body = part.get("body") or {}
    att_id = body.get("attachmentId") or ""
    if filename and att_id:
        headers = part.get("headers") or []
        disp = _header_value(headers, "Content-Disposition").lower()
        mime = (part.get("mimeType") or "").lower()
        size = int(body.get("size") or 0)
        is_logo = "logo_ied" in filename.lower() or (
            "inline" in disp and mime.startswith("image/") and size < 20000
        )
        if not is_logo:
            out.append({"filename": filename, "attachment_id": att_id, "mime": mime, "size": size})
    for sub in part.get("parts") or []:
        _extract_attachments(sub, out)


def clean_email_body(text: str) -> str:
    txt = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    boilerplate_markers = [
        r"\n\s*Prima di stampare,\s*pensa all'ambiente",
        r"\n\s*Think about the environment before printing",
        r"\n\s*Riservatezza e privacy\s*[-–]",
        r"\n\s*Confidentiality\s*[-–]\s*According to law",
    ]
    for pat in boilerplate_markers:
        m = re.search(pat, txt, re.IGNORECASE)
        if m:
            txt = txt[: m.start()]
    txt = re.sub(r"\n{3,}", "\n\n", txt).strip()
    return txt


def parse_sender(from_header: str) -> tuple[str, str]:
    name, addr = email.utils.parseaddr(from_header or "")
    name = re.sub(r"\s+", " ", name).strip(' "')
    addr = addr.strip().lower()
    display = f"{name} ({addr})" if name and addr else (name or addr or "Mittente sconosciuto")
    return display, addr


def parse_message_datetime(date_hdr: str, internal_ms: str | int | None) -> dt.datetime:
    if date_hdr:
        try:
            parsed = email.utils.parsedate_to_datetime(date_hdr)
            if parsed.tzinfo is not None:
                return parsed.astimezone().replace(tzinfo=None)
            return parsed
        except Exception:
            pass
    try:
        ms = int(internal_ms or 0)
        if ms > 0:
            return dt.datetime.fromtimestamp(ms / 1000.0)
    except Exception:
        pass
    return dt.datetime.now()


def classify_email(sender_addr: str, subject: str, body: str, labels: list[str]) -> tuple[str, str, str]:
    subj_l = (subject or "").lower()
    body_l = (body or "").lower()
    hay = f"{sender_addr} {subj_l} {body_l[:1500]}"

    if (
        "accounts.google.com" in sender_addr
        or re.search(
            r"(avviso di sicurezza|nuova autenticazione|iscrizione in ied|enrolment to ied|reset.?password|codice di verifica)",
            subj_l,
        )
        or re.search(r"(?:password|pin)\s*[:=]\s*\S+", body_l[:2000])
    ):
        return "skipped-security", "Sicurezza / Credenziali", ""

    is_ied_domain = sender_addr.endswith(("ied.it", "ied.edu"))
    if (
        re.search(r"(vickeyclub|adobe\.com|mail-noreply@google\.com)", sender_addr)
        or (not is_ied_domain and any(lb in labels for lb in ("CATEGORY_PROMOTIONS", "CATEGORY_SOCIAL")))
    ):
        return "skipped-noise", "Promo / Rumore", ""

    if re.search(r"(career|tirocinio|stage|alumni|placement)", hay):
        return "import", "Career & Tirocinio", "mail-ied/career"
    if re.search(r"(biblio|bibliotec|librar|mlol|opac|agevolazioni musei|musei)", hay):
        return "import", "Biblioteca & Risorse", "mail-ied/risorse"
    if re.search(
        r"(workshop|call for participants|welcome night|open labs|fuori scaletta|piu'? libri|mostra|design week)",
        hay,
    ):
        return "import", "Eventi & Workshop", "mail-ied/eventi"
    if re.search(
        r"(faculty\.ied\.edu|e learning|e-learning|moodle|master comunicazione|sala posa|docent|lezion|appunti)",
        hay,
    ):
        return "import", "Corsi & Didattica", "mail-ied/corsi"
    return "import", "Sede & Amministrazione", "mail-ied/amministrazione"


def sanitize_filename(name: str, max_len: int = 80) -> str:
    cleaned = unicodedata.normalize("NFC", name or "Comunicazione IED")
    cleaned = re.sub(r"[\x00-\x1f]", "", cleaned)
    cleaned = re.sub(r'[:/\\?*<>|"\n\r\t]', " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    if len(cleaned) > max_len:
        cleaned = cleaned[:max_len].rstrip(" .")
    return cleaned or "Comunicazione IED"


def unique_path(directory: Path, stem: str, ext: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    candidate = directory / f"{stem}{ext}"
    idx = 2
    while candidate.exists():
        candidate = directory / f"{stem} ({idx}){ext}"
        idx += 1
    return candidate


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def build_attachment_hash_map(base_dir: Path) -> dict[str, Path]:
    hashes: dict[str, Path] = {}
    if not base_dir.is_dir():
        return hashes
    for p in base_dir.rglob("*"):
        if p.is_file() and not p.name.startswith("."):
            try:
                hashes[sha256_file(p)] = p
            except OSError:
                pass
    return hashes


def load_existing_registry(path: Path) -> dict[str, dict[str, str]]:
    rows: dict[str, dict[str, str]] = {}
    if not path.is_file():
        return rows
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 7:
            continue
        msg_id = cells[0].strip("` ")
        if not msg_id or msg_id.lower() in ("message id", "---") or set(msg_id) <= {"-", ":"}:
            continue
        rows[msg_id] = {
            "id": msg_id,
            "date": cells[1],
            "sender": cells[2],
            "subject": cells[3],
            "category": cells[4],
            "status": cells[5],
            "detail": cells[6],
        }
    return rows


def cell_safe(val: str) -> str:
    return re.sub(r"\s+", " ", (val or "").replace("|", "¦")).strip()


def write_registry(path: Path, rows: dict[str, dict[str, str]], synced_at: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    ordered = sorted(rows.values(), key=lambda r: (r.get("date") or "", r.get("id") or ""), reverse=True)
    imported_cnt = sum(1 for r in ordered if r.get("status") == "importata")
    skipped_cnt = len(ordered) - imported_cnt

    lines = [
        "---",
        "tipo: sistema",
        "stato: attivo",
        f'ultimo_sync: "{synced_at}"',
        f"totale_importate: {imported_cnt}",
        f"totale_ignorate: {skipped_cnt}",
        "tags:",
        "  - sistema/automazione",
        "  - sistema/mail-ied",
        "---",
        "",
        "# ✉️ Sync Mail IED",
        "",
        "Registro cronologico e deduplicato delle comunicazioni sincronizzate dalla casella Gmail IED tramite `/sync-mail-ied`.",
        "- **Privacy & Sicurezza:** la cartella `03 - Risorse/Mail IED/` e questo registro sono esclusi dal repository pubblico GitHub tramite `.gitignore`; le email con password o avvisi di sicurezza vengono scartate automaticamente.",
        "- **Riepilogo:** "
        + f"**{imported_cnt}** comunicazioni importate · **{skipped_cnt}** filtrate (sicurezza/promo) · ultimo controllo `{synced_at}`.",
        "",
        "## 📋 Registro Messaggi",
        "",
        "| Message ID | Data | Mittente | Oggetto | Categoria | Stato | Nota / Allegati |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in ordered:
        lines.append(
            f"| `{cell_safe(r['id'])}` | {cell_safe(r['date'])} | {cell_safe(r['sender'])} | "
            f"{cell_safe(r['subject'])} | {cell_safe(r['category'])} | {cell_safe(r['status'])} | {cell_safe(r['detail'])} |"
        )
    lines.extend(["", "---", "← Torna a [[Home]] · [[Sync Moodle IED]] · [[wasdelo brain OS]]", ""])
    path.write_text("\n".join(lines), encoding="utf-8")


def sync_mailbox(max_messages: int = 100) -> dict[str, Any]:
    existing = load_existing_registry(REGISTRY_PATH)
    search_res = run_gmail(["readonly", "search", "--json", "--max", str(max_messages), "--", "-in:trash -in:spam"])
    if search_res.returncode != 0:
        raise RuntimeError(search_res.stderr.strip() or search_res.stdout.strip() or "Errore gmail readonly search")

    try:
        hits = json.loads(search_res.stdout or "[]")
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Risposta JSON non valida da gmail search: {exc}") from exc

    hash_map = build_attachment_hash_map(ATTACH_BASE)
    new_imported: list[dict[str, Any]] = []
    new_skipped: list[dict[str, str]] = []
    attachments_saved = 0

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_root = Path(tmpdir)
        for item in hits:
            msg_id = str(item.get("id") or "").strip()
            if not msg_id or msg_id in existing:
                continue

            get_res = run_gmail(["readonly", "get", msg_id, "--json"])
            if get_res.returncode != 0:
                continue
            try:
                msg = json.loads(get_res.stdout)
            except json.JSONDecodeError:
                continue

            payload = msg.get("payload") or {}
            headers = payload.get("headers") or []
            from_hdr = _header_value(headers, "From")
            subj_raw = _header_value(headers, "Subject") or "(Senza oggetto)"
            subj_clean = re.sub(r"\s+", " ", html.unescape(subj_raw)).strip()
            date_hdr = _header_value(headers, "Date")
            msg_dt = parse_message_datetime(date_hdr, msg.get("internalDate"))
            date_day = msg_dt.strftime("%Y-%m-%d")
            date_full = msg_dt.strftime("%Y-%m-%d %H:%M")

            plain_parts: list[str] = []
            html_parts: list[str] = []
            _extract_bodies(payload, plain_parts, html_parts)
            raw_body = "\n\n".join(plain_parts).strip() if plain_parts else html_to_text("\n\n".join(html_parts))
            body = clean_email_body(raw_body) or (msg.get("snippet") or "").strip()

            sender_display, sender_addr = parse_sender(from_hdr)
            labels = msg.get("labelIds") or []
            action, category, cat_tag = classify_email(sender_addr, subj_clean, body, labels)

            if action != "import":
                reason = "Credenziali / sicurezza escluse" if action == "skipped-security" else "Newsletter / promo filtrata"
                existing[msg_id] = {
                    "id": msg_id,
                    "date": date_full,
                    "sender": sender_display,
                    "subject": subj_clean,
                    "category": category,
                    "status": action,
                    "detail": reason,
                }
                new_skipped.append({"id": msg_id, "subject": subj_clean, "status": action, "reason": reason})
                continue

            att_specs: list[dict[str, Any]] = []
            _extract_attachments(payload, att_specs)
            saved_att_names: list[str] = []
            for spec in att_specs:
                safe_att_name = sanitize_filename(spec["filename"], max_len=90)
                tmp_att = tmp_root / f"{msg_id}_{safe_att_name}"
                dl_res = run_gmail(
                    ["readonly", "download-attachment", msg_id, spec["attachment_id"], str(tmp_att)],
                    timeout=60,
                )
                if dl_res.returncode != 0 or not tmp_att.is_file():
                    continue
                digest = sha256_file(tmp_att)
                if digest in hash_map:
                    saved_att_names.append(hash_map[digest].name)
                    continue
                dest_stem = Path(safe_att_name).stem
                dest_ext = Path(safe_att_name).suffix
                dest_path = unique_path(MAIL_ATTACH_DIR, dest_stem, dest_ext)
                shutil.move(str(tmp_att), str(dest_path))
                hash_map[digest] = dest_path
                saved_att_names.append(dest_path.name)
                attachments_saved += 1

            note_stem = f"{date_day} - {sanitize_filename(subj_clean, max_len=76)}"
            note_path = unique_path(MAIL_DIR, note_stem, ".md")
            note_lines = [
                "---",
                "tipo: mail-ied",
                f'message_id: {json.dumps(msg_id)}',
                f'thread_id: {json.dumps(str(msg.get("threadId") or ""))}',
                f'mittente: {json.dumps(sender_display, ensure_ascii=False)}',
                f'data: "{date_full}"',
                f'categoria: {json.dumps(category, ensure_ascii=False)}',
                "stato: da-leggere",
                "tags:",
                "  - fonte/mail-ied",
                f"  - {cat_tag}",
                "  - area/master-ied",
                "---",
                "",
                f"# ✉️ {subj_clean}",
                "",
                f"- **Mittente:** {sender_display}",
                f"- **Data:** {date_full}",
                f"- **Categoria:** {category}",
                "",
                "## 📄 Contenuto",
                "",
                body,
                "",
            ]
            if saved_att_names:
                note_lines.append("## 📎 Allegati")
                note_lines.append("")
                for fn in saved_att_names:
                    note_lines.append(f"- [[{fn}]]")
                note_lines.append("")

            note_lines.extend(
                [
                    "## 🔗 Collegamenti",
                    "- [[Sync Mail IED]]",
                    "- [[Sync Moodle IED]] · [[Home]]",
                    "",
                ]
            )
            note_path.write_text("\n".join(note_lines), encoding="utf-8")

            rel_note = unicodedata.normalize("NFC", str(note_path.relative_to(VAULT_ROOT)))
            att_info = f" ({len(saved_att_names)} alleg.)" if saved_att_names else ""
            existing[msg_id] = {
                "id": msg_id,
                "date": date_full,
                "sender": sender_display,
                "subject": subj_clean,
                "category": category,
                "status": "importata",
                "detail": f"[[{note_path.stem}]]{att_info}",
            }
            new_imported.append(
                {
                    "id": msg_id,
                    "date": date_full,
                    "sender": sender_display,
                    "subject": subj_clean,
                    "category": category,
                    "path": rel_note,
                    "attachments": saved_att_names,
                }
            )

    synced_at = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    write_registry(REGISTRY_PATH, existing, synced_at)
    total_imp = sum(1 for r in existing.values() if r.get("status") == "importata")
    total_skip = len(existing) - total_imp

    return {
        "synced_at": synced_at,
        "new_imported": new_imported,
        "new_skipped": new_skipped,
        "total_imported": total_imp,
        "total_skipped": total_skip,
        "attachments_saved": attachments_saved,
        "registry": "99 - Sistema/Sync Mail IED.md",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Sincronizza la casella Gmail IED con il Second Brain.")
    parser.add_argument("--max", type=int, default=100, help="Numero massimo di messaggi recenti da controllare.")
    parser.add_argument("--json", action="store_true", help="Stampa il risultato in formato JSON.")
    args = parser.parse_args()

    result = sync_mailbox(max_messages=max(1, args.max))
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(
            f"Sync Mail IED ({result['synced_at']}): "
            f"{len(result['new_imported'])} nuove importate, "
            f"{len(result['new_skipped'])} filtrate, "
            f"{result['attachments_saved']} allegati salvati."
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
