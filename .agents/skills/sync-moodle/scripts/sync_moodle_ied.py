#!/usr/bin/env python3
"""Standalone LEARN IED (Moodle) synchronization with macOS Keychain credentials."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import http.cookiejar
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from typing import Any


MOODLE_BASE = "https://learn.ied.it"
KEYCHAIN_SERVICE = "wasdelo-brain-os-moodle"
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def resolve_vault_root() -> Path:
    env_vault = os.environ.get("SECOND_BRAIN_VAULT", "").strip()
    if env_vault:
        cand = Path(env_vault).resolve()
        if (cand / "99 - Sistema").is_dir():
            return cand
    here = Path(__file__).resolve()
    for cand in [Path.cwd().resolve(), *here.parents]:
        if (cand / "99 - Sistema").is_dir():
            return cand
    return here.parents[4]


def runtime_config_path(vault_root: Path) -> Path:
    data_dir = os.environ.get("WASDELO_UI_DATA_DIR", "").strip()
    base = Path(data_dir) if data_dir else (vault_root / ".agents/brain-os/.runtime")
    return base / "moodle.json"


def read_runtime_username(vault_root: Path) -> str:
    cfg_path = runtime_config_path(vault_root)
    if not cfg_path.is_file():
        return ""
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
        return str(data.get("username") or "").strip()
    except Exception:
        return ""


def write_runtime_username(vault_root: Path, username: str) -> None:
    cfg_path = runtime_config_path(vault_root)
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(cfg_path.parent, 0o700)
    payload = {
        "username": username.strip(),
        "updated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    cfg_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    os.chmod(cfg_path, 0o600)


def _security_find_password(username: str = "") -> str | None:
    if sys.platform != "darwin":
        return None
    cmd = ["/usr/bin/security", "find-generic-password", "-s", KEYCHAIN_SERVICE]
    if username:
        cmd.extend(["-a", username])
    cmd.append("-w")
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode == 0:
        return res.stdout.rstrip("\r\n")
    return None


def _security_delete_all() -> None:
    if sys.platform != "darwin":
        return
    for _ in range(6):
        res = subprocess.run(
            ["/usr/bin/security", "delete-generic-password", "-s", KEYCHAIN_SERVICE],
            capture_output=True,
            text=True,
        )
        if res.returncode != 0:
            break


def save_credentials(vault_root: Path, username: str, password: str) -> dict[str, Any]:
    user = username.strip()
    if not user or not password:
        raise ValueError("Username e password sono obbligatori.")
    if sys.platform != "darwin":
        raise RuntimeError("Portachiavi macOS disponibile solo su macOS.")

    _security_delete_all()
    res = subprocess.run(
        [
            "/usr/bin/security",
            "add-generic-password",
            "-U",
            "-s",
            KEYCHAIN_SERVICE,
            "-a",
            user,
            "-w",
            password,
        ],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        err = res.stderr.strip() or res.stdout.strip() or f"exit {res.returncode}"
        raise RuntimeError(f"Errore salvataggio Portachiavi macOS: {err}")

    write_runtime_username(vault_root, user)
    return {"ok": True, "configured": True, "username": user}


def delete_credentials(vault_root: Path) -> dict[str, Any]:
    _security_delete_all()
    cfg_path = runtime_config_path(vault_root)
    cfg_path.unlink(missing_ok=True)
    return {"ok": True, "configured": False, "username": ""}


def get_credentials_status(vault_root: Path) -> dict[str, Any]:
    username = read_runtime_username(vault_root)
    if not username:
        return {"configured": False, "username": ""}
    pwd = _security_find_password(username)
    return {"configured": bool(pwd), "username": username}


def get_credentials(vault_root: Path) -> tuple[str, str]:
    username = read_runtime_username(vault_root)
    if not username:
        return "", ""
    pwd = _security_find_password(username) or ""
    return username, pwd


class LinkParser(HTMLParser):
    """Collects anchor tags, title, and input fields from HTML."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[dict[str, str]] = []
        self.inputs: list[dict[str, str]] = []
        self.in_title = False
        self.title = ""
        self._curr_href: str | None = None
        self._curr_classes: str = ""
        self._curr_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if tag.lower() == "title":
            self.in_title = True
        elif tag.lower() == "input":
            self.inputs.append(attr_map)
        elif tag.lower() == "a":
            href = attr_map.get("href", "").strip()
            if href:
                self._curr_href = href
                self._curr_classes = attr_map.get("class", "")
                self._curr_text = []

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "title":
            self.in_title = False
        elif tag.lower() == "a" and self._curr_href is not None:
            text = re.sub(r"\s+", " ", "".join(self._curr_text)).strip()
            self.links.append(
                {
                    "href": self._curr_href,
                    "class": self._curr_classes,
                    "text": text,
                }
            )
            self._curr_href = None
            self._curr_classes = ""
            self._curr_text = []

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title += data
        if self._curr_href is not None:
            self._curr_text.append(data)


def build_opener() -> urllib.request.OpenerDirector:
    jar = http.cookiejar.CookieJar()
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))


def http_get_text(
    opener: urllib.request.OpenerDirector, url: str, timeout: int = 25
) -> tuple[str, str, str]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with opener.open(req, timeout=timeout) as resp:
        final_url = resp.geturl()
        ctype = (resp.headers.get("Content-Type") or "").lower()
        charset = resp.headers.get_content_charset() or "utf-8"
        raw = resp.read()
    return final_url, ctype, raw.decode(charset, errors="replace")


def extract_logintoken(html_text: str) -> str:
    parser = LinkParser()
    parser.feed(html_text)
    for inp in parser.inputs:
        if inp.get("name") == "logintoken" and inp.get("value"):
            return inp["value"]
    m = re.search(r'name=["\']logintoken["\'][^>]*value=["\']([^"\']+)["\']', html_text, re.I)
    if m:
        return html.unescape(m.group(1))
    return ""


def moodle_login(opener: urllib.request.OpenerDirector, username: str, password: str) -> tuple[bool, str]:
    login_url = f"{MOODLE_BASE}/login/index.php"
    final_url, _, html_text = http_get_text(opener, login_url)

    # Check if external SSO redirect happened instead of Moodle login form
    parsed_final = urllib.parse.urlparse(final_url)
    if parsed_final.netloc and parsed_final.netloc != urllib.parse.urlparse(MOODLE_BASE).netloc:
        return (
            False,
            f"LEARN IED ha reindirizzato a SSO esterno ({parsed_final.netloc}): usa /sync-moodle in Antigravity per autenticarti dal browser.",
        )

    token = extract_logintoken(html_text)
    if not token and "sesskey" in html_text:
        return True, ""

    form_data = urllib.parse.urlencode(
        {
            "anchor": "",
            "logintoken": token,
            "username": username,
            "password": password,
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        login_url,
        data=form_data,
        headers={
            "User-Agent": USER_AGENT,
            "Content-Type": "application/x-www-form-urlencoded",
            "Referer": login_url,
        },
        method="POST",
    )
    with opener.open(req, timeout=25) as resp:
        after_url = resp.geturl()
        after_html = resp.read().decode(resp.headers.get_content_charset() or "utf-8", errors="replace")

    if "/login/index.php" in after_url and "sesskey" not in after_html:
        return (
            False,
            "Credenziali LEARN IED non valide o login rifiutato. Verifica username e password.",
        )
    if 'name="logintoken"' in after_html and "sesskey" not in after_html:
        return (
            False,
            "Accesso LEARN IED non riuscito. Verifica le credenziali.",
        )
    return True, ""


def sanitize_filename(name: str) -> str:
    clean = unicodedata.normalize("NFC", name.strip())
    clean = clean.replace("/", "_").replace("\x00", "")
    clean = re.sub(r"[\r\n\t]+", " ", clean).strip()
    return clean or "materiale_moodle"


def filename_from_headers(headers: Any, url: str) -> str:
    cd = ""
    if headers is not None:
        cd = headers.get("Content-Disposition") or headers.get("content-disposition") or ""
    if cd:
        m_ext = re.search(r"filename\*\s*=\s*(?:UTF-8''|utf-8'')([^;\r\n]+)", cd)
        if m_ext:
            return sanitize_filename(urllib.parse.unquote(m_ext.group(1)))
        m_std = re.search(r'filename\s*=\s*"([^"]+)"|filename\s*=\s*([^;\r\n]+)', cd, re.I)
        if m_std:
            raw_fn = m_std.group(1) or m_std.group(2) or ""
            return sanitize_filename(urllib.parse.unquote(raw_fn))
    path_name = Path(urllib.parse.urlparse(url).path).name
    if path_name:
        return sanitize_filename(urllib.parse.unquote(path_name))
    return "materiale_moodle"


def normalize_url_with_download(url: str) -> str:
    if "pluginfile.php" not in url:
        return url
    parsed = urllib.parse.urlparse(url)
    qs = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
    qs["forcedownload"] = ["1"]
    new_query = urllib.parse.urlencode(qs, doseq=True)
    return urllib.parse.urlunparse(parsed._replace(query=new_query))


def extract_course_links(course_html: str, base_url: str) -> dict[str, list[dict[str, str]]]:
    parser = LinkParser()
    parser.feed(course_html)

    resources: list[dict[str, str]] = []
    folders: list[dict[str, str]] = []
    direct_files: list[dict[str, str]] = []
    forums_or_tasks: list[dict[str, str]] = []
    seen: set[str] = set()

    for link in parser.links:
        href = urllib.parse.urljoin(base_url, link["href"])
        if not href.startswith(MOODLE_BASE):
            continue
        title = link["text"] or Path(urllib.parse.urlparse(href).path).name
        if "/mod/folder/view.php" in href:
            if href not in seen:
                seen.add(href)
                folders.append({"url": href, "title": title})
        elif "/mod/resource/view.php" in href:
            if href not in seen:
                seen.add(href)
                resources.append({"url": href, "title": title})
        elif "pluginfile.php" in href and "/course/" not in href and "/theme/" not in href:
            dl = normalize_url_with_download(href)
            if dl not in seen:
                seen.add(dl)
                direct_files.append({"url": dl, "title": title})
        elif any(p in href for p in ("/mod/assign/view.php", "/mod/quiz/view.php")):
            if href not in seen:
                seen.add(href)
                forums_or_tasks.append({"url": href, "title": title})

    return {
        "resources": resources,
        "folders": folders,
        "direct_files": direct_files,
        "tasks": forums_or_tasks,
    }


def extract_folder_files(folder_html: str, base_url: str) -> list[dict[str, str]]:
    parser = LinkParser()
    parser.feed(folder_html)
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for link in parser.links:
        href = urllib.parse.urljoin(base_url, link["href"])
        if "pluginfile.php" in href and "/mod_folder/" in href:
            dl = normalize_url_with_download(href)
            if dl not in seen:
                seen.add(dl)
                out.append({"url": dl, "title": link["text"] or ""})
    return out


def download_candidate(
    opener: urllib.request.OpenerDirector, url: str, dest_dir: Path
) -> tuple[Path | None, str, str | None]:
    """Downloads a Moodle resource or pluginfile URL into dest_dir.
    Returns (local_path, original_filename, error)."""
    try:
        target_url = normalize_url_with_download(url)
        req = urllib.request.Request(target_url, headers={"User-Agent": USER_AGENT})
        with opener.open(req, timeout=45) as resp:
            final_url = resp.geturl()
            ctype = (resp.headers.get("Content-Type") or "").lower()
            headers = resp.headers
            data = resp.read()

        if "text/html" in ctype:
            html_str = data.decode("utf-8", errors="replace")
            if "/login/index.php" in final_url or 'name="logintoken"' in html_str:
                return None, "", "Sessione scaduta durante il download."
            parser = LinkParser()
            parser.feed(html_str)
            nested_url = None
            for link in parser.links:
                abs_href = urllib.parse.urljoin(final_url, link["href"])
                if "pluginfile.php" in abs_href and (
                    "/mod_resource/" in abs_href or "/mod_folder/" in abs_href or "resourceworkaround" in link["class"]
                ):
                    nested_url = normalize_url_with_download(abs_href)
                    break
            if not nested_url:
                return None, "", None
            req2 = urllib.request.Request(nested_url, headers={"User-Agent": USER_AGENT})
            with opener.open(req2, timeout=45) as resp2:
                final_url = resp2.geturl()
                ctype2 = (resp2.headers.get("Content-Type") or "").lower()
                if "text/html" in ctype2:
                    return None, "", None
                headers = resp2.headers
                data = resp2.read()

        if not data:
            return None, "", "File vuoto."

        orig_name = filename_from_headers(headers, final_url)
        out_path = dest_dir / orig_name
        out_path.write_bytes(data)
        return out_path, orig_name, None
    except Exception as exc:
        return None, "", str(exc)


def scan_existing_attachments(vault_root: Path) -> tuple[dict[str, str], dict[str, str], set[str]]:
    """Returns (full_sha -> rel, sha12 -> rel, existing_filenames_nfc)."""
    att_dir = vault_root / "99 - Sistema/Allegati"
    by_full: dict[str, str] = {}
    by_12: dict[str, str] = {}
    names: set[str] = set()
    if not att_dir.is_dir():
        return by_full, by_12, names
    for path in att_dir.rglob("*"):
        if not path.is_file() or any(p.startswith(".") for p in path.relative_to(att_dir).parts):
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        rel = unicodedata.normalize("NFC", str(path.relative_to(vault_root)))
        by_full[digest] = rel
        by_12[digest[:12]] = rel
        names.add(unicodedata.normalize("NFC", path.name))
    return by_full, by_12, names


def parse_registry(registry_path: Path) -> tuple[list[dict[str, str]], set[str], set[str]]:
    """Parses Corsi Monitorati & Registro File Sincronizzati from Sync Moodle IED.md."""
    text = registry_path.read_text(encoding="utf-8", errors="ignore")
    courses: list[dict[str, str]] = []
    known_files: set[str] = set()
    known_sha12: set[str] = set()
    section = ""

    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("## "):
            section = stripped[3:].strip()
            continue
        if not stripped.startswith("|") or stripped.startswith("| ---"):
            continue
        cells = [c.strip() for c in stripped.strip("|").split("|")]
        if section.startswith("Corsi Monitorati") and len(cells) >= 5 and cells[1].isdigit():
            courses.append(
                {
                    "name": cells[0],
                    "id": cells[1],
                    "url": cells[2],
                    "course_note_wikilink": cells[3],
                    "attachments_folder": cells[4].strip("` ").rstrip("/"),
                }
            )
        elif section.startswith("Registro File Sincronizzati") and len(cells) >= 6 and cells[0] != "Corso":
            fname = cells[1].replace("[[", "").replace("]]", "").strip()
            sha12 = cells[3].strip("` ").lower()
            if fname:
                known_files.add(unicodedata.normalize("NFC", fname))
            if len(sha12) >= 8:
                known_sha12.add(sha12[:12])
    return courses, known_files, known_sha12


def extract_pptx_summary_bullets(pptx_path: Path, max_slides: int = 25) -> tuple[list[str], list[str]]:
    """Extracts concise slide bullets and external URLs from a .pptx using stdlib zipfile."""
    slides_text: list[str] = []
    links: list[str] = []
    seen_links: set[str] = set()
    ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
    try:
        with zipfile.ZipFile(pptx_path, "r") as zf:
            slide_names = [
                n for n in zf.namelist() if re.match(r"^ppt/slides/slide(\d+)\.xml$", n)
            ]
            slide_names.sort(key=lambda n: int(re.search(r"(\d+)", n).group(1)))
            for sname in slide_names[:max_slides]:
                num = re.search(r"(\d+)", sname).group(1)
                raw_xml = zf.read(sname)
                root = ET.fromstring(raw_xml)
                paras: list[str] = []
                for p in root.findall(".//a:p", ns):
                    txt = "".join((t.text or "") for t in p.findall(".//a:t", ns)).strip()
                    if txt:
                        paras.append(txt)
                if paras:
                    slides_text.append(f"- **Slide {num}:** " + " · ".join(paras[:6]))
                rels_name = f"ppt/slides/_rels/slide{num}.xml.rels"
                if rels_name in zf.namelist():
                    rels_txt = zf.read(rels_name).decode("utf-8", errors="ignore")
                    for m in re.finditer(r'Target\s*=\s*["\'](https?://[^"\']+)["\']', rels_txt, re.I):
                        url = html.unescape(m.group(1))
                        if url not in seen_links:
                            seen_links.add(url)
                            links.append(url)
    except Exception:
        pass
    return slides_text, links


def course_area_and_short(course_name: str, course_id: str) -> tuple[str, str, str, str]:
    low = course_name.lower()
    if "diritto" in low or course_id == "6831":
        return (
            "[[MOC - Comunicazione e Marketing]]",
            "Diritto dell'Informazione (6831)",
            "Avv. Salvini",
            "Diritto dell'Informazione",
        )
    if "marketing" in low or course_id == "6882":
        return (
            "[[MOC - Comunicazione e Marketing]]",
            "Marketing Culturale (6882)",
            "Prof. Tartaglia",
            "Marketing Culturale",
        )
    if "metodologia" in low or course_id == "6879":
        return (
            "[[MOC - Comunicazione e Marketing]]",
            "Metodologia Progettuale (6879)",
            "Prof. Di Loreto",
            "Metodologia Progettuale",
        )
    if "storia" in low or course_id == "6887":
        return (
            "[[MOC - Comunicazione e Marketing]]",
            "Storia Com. Sociale (6887)",
            "Prof. Bastianetto",
            "Storia della Comunicazione Sociale",
        )
    return "[[MOC - Comunicazione e Marketing]]", f"Corso {course_id}", "Docente IED", course_name


def create_material_note(
    vault_root: Path,
    course: dict[str, str],
    orig_filename: str,
    local_att_path: Path,
    today: str,
) -> Path:
    stem = Path(orig_filename).stem
    safe_stem = re.sub(r'[:\\/?*<>|"]', "-", stem).strip(" .-") or f"Materiale_{course['id']}"
    area_moc, _, teacher, short_course = course_area_and_short(course["name"], course["id"])
    note_title = f"{short_course} - {safe_stem}"
    note_rel = Path("03 - Risorse/Fonti") / f"{note_title}.md"
    note_path = vault_root / note_rel

    if note_path.exists():
        return note_path

    ext = local_att_path.suffix.lower().lstrip(".")
    bullets: list[str] = []
    ext_links: list[str] = []
    if ext == "pptx":
        bullets, ext_links = extract_pptx_summary_bullets(local_att_path)

    concepts_block = (
        "\n".join(bullets)
        if bullets
        else f"- Materiale importato automaticamente da LEARN IED (`{orig_filename}`). Apri l'allegato [[{orig_filename}]] e usa **Distilla** se vuoi una sintesi AI approfondita."
    )
    links_extra = (
        "\n\n## 🔗 Risorse Esterne nelle Slide\n" + "\n".join(f"- {u}" for u in ext_links)
        if ext_links
        else ""
    )

    content = f"""---
tipo: lezione
docente_o_piattaforma: "{teacher}"
modulo: "{course['name']}"
stato: da-distillare
area: "{area_moc}"
creato: {today}
tags:
  - fonte/corso
  - stato/da-distillare
  - area/comunicazione
---

# {note_title}

## 🎯 Obiettivo della lezione / modulo
- Nuovo materiale pubblicato su LEARN IED per {course['course_note_wikilink']}.
- Allegato originale archiviato: [[{orig_filename}]]

## 🧠 Concetti Principali
{concepts_block}{links_extra}

## 🔁 Domande di Ripasso (Active Recall)
- **Domanda:** Quali sono i concetti chiave introdotti in *{safe_stem}* e come si collegano al programma del corso?
  - *Risposta:* Da completare dopo lo studio dell'allegato [[{orig_filename}]].

## 🔗 Collegamenti
- Corso: {course['course_note_wikilink']}
- Area: {area_moc}
"""
    note_path.parent.mkdir(parents=True, exist_ok=True)
    note_path.write_text(content, encoding="utf-8")

    # Link the new note inside the Course Hub if present
    course_stem = course["course_note_wikilink"].replace("[[", "").replace("]]", "").strip()
    course_note = vault_root / "03 - Risorse/Fonti" / f"{course_stem}.md"
    if course_note.is_file():
        c_raw = course_note.read_text(encoding="utf-8", errors="ignore")
        wikiref = f"[[{note_title}]]"
        if wikiref not in c_raw:
            addition = f"- {wikiref} — allegato [[{orig_filename}]] *(sync {today})*\n"
            course_note.write_text(c_raw.rstrip() + "\n" + addition, encoding="utf-8")

    return note_path


def update_registry_file(
    registry_path: Path,
    today: str,
    new_rows: list[str],
    notes_lines: list[str],
) -> None:
    raw = registry_path.read_text(encoding="utf-8")
    raw = re.sub(
        r"(?m)^ultimo_sync:\s*.*$",
        f"ultimo_sync: {today}",
        raw,
        count=1,
    )

    if new_rows:
        anchor = "## Note per il Prossimo Sync"
        insert_block = "\n".join(new_rows) + "\n\n"
        if anchor in raw:
            raw = raw.replace(anchor, insert_block + anchor, 1)
        else:
            raw = raw.rstrip() + "\n" + "\n".join(new_rows) + "\n"

    if notes_lines:
        anchor = "## Note per il Prossimo Sync"
        bullet_block = "\n".join(f"- {line}" for line in notes_lines)
        if anchor in raw:
            head, tail = raw.split(anchor, 1)
            raw = head + anchor + "\n" + bullet_block + "\n" + tail.lstrip("\n")

    registry_path.write_text(raw, encoding="utf-8")


def append_knowledge_log(vault_root: Path, today: str, summary_line: str) -> None:
    log_path = vault_root / "99 - Sistema/Log Conoscenza.md"
    if not log_path.is_file():
        return
    raw = log_path.read_text(encoding="utf-8", errors="ignore")
    entry = f"- **{today} — Sync Moodle IED (standalone):** {summary_line}"
    if entry not in raw:
        log_path.write_text(raw.rstrip() + "\n" + entry + "\n", encoding="utf-8")


def run_sync(vault_root: Path) -> dict[str, Any]:
    username, password = get_credentials(vault_root)
    if not username or not password:
        return {
            "ok": False,
            "needs_credentials": True,
            "error": "Credenziali LEARN IED non configurate nel Portachiavi macOS.",
        }

    registry_path = vault_root / "99 - Sistema/Sync Moodle IED.md"
    if not registry_path.is_file():
        return {"ok": False, "error": "File '99 - Sistema/Sync Moodle IED.md' mancante."}

    opener = build_opener()
    ok_login, login_err = moodle_login(opener, username, password)
    if not ok_login:
        return {
            "ok": False,
            "needs_credentials": True,
            "error": login_err,
        }

    courses, known_files, known_sha12 = parse_registry(registry_path)
    by_full_sha, by_12_sha, existing_att_names = scan_existing_attachments(vault_root)
    today = dt.date.today().strftime("%Y-%m-%d")

    imported: list[dict[str, Any]] = []
    skipped_dups: list[dict[str, str]] = []
    new_rows: list[str] = []
    errors: list[str] = []

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        for course in courses:
            cid = course["id"]
            course_url = course["url"]
            try:
                final_c_url, _, c_html = http_get_text(opener, course_url)
            except Exception as exc:
                errors.append(f"Corso {cid}: {exc}")
                continue

            found = extract_course_links(c_html, final_c_url)
            candidate_urls: list[str] = []
            for item in found["resources"]:
                candidate_urls.append(item["url"])
            for item in found["direct_files"]:
                candidate_urls.append(item["url"])

            for folder in found["folders"]:
                try:
                    f_url, _, f_html = http_get_text(opener, folder["url"])
                    for ff in extract_folder_files(f_html, f_url):
                        candidate_urls.append(ff["url"])
                except Exception as exc:
                    errors.append(f"Cartella '{folder['title']}' ({cid}): {exc}")

            seen_cands: set[str] = set()
            for cand_url in candidate_urls:
                if cand_url in seen_cands:
                    continue
                seen_cands.add(cand_url)

                # Quick filename heuristic if direct pluginfile URL matches already synced file
                if "pluginfile.php" in cand_url:
                    url_name = sanitize_filename(
                        urllib.parse.unquote(Path(urllib.parse.urlparse(cand_url).path).name)
                    )
                    if url_name in known_files and url_name in existing_att_names:
                        continue

                local_tmp, orig_name, dl_err = download_candidate(opener, cand_url, tmp_path)
                if dl_err:
                    errors.append(f"{course['name']}: {dl_err}")
                    continue
                if not local_tmp:
                    continue

                digest = hashlib.sha256(local_tmp.read_bytes()).hexdigest()
                sha12 = digest[:12]

                if digest in by_full_sha:
                    existing_rel = by_full_sha[digest]
                    if unicodedata.normalize("NFC", orig_name) not in known_files and sha12 not in known_sha12:
                        _, short_label, _, _ = course_area_and_short(course["name"], cid)
                        ext_up = Path(orig_name).suffix.lstrip(".").upper() or "FILE"
                        new_rows.append(
                            f"| {short_label} | [[{orig_name}]] | {ext_up} | `{sha12}` | {today} | Già presente (saltato) |"
                        )
                        known_files.add(unicodedata.normalize("NFC", orig_name))
                        known_sha12.add(sha12)
                    skipped_dups.append({"course_id": cid, "file": orig_name, "existing": existing_rel})
                    continue

                att_folder = vault_root / course["attachments_folder"]
                att_folder.mkdir(parents=True, exist_ok=True)
                dest_file = att_folder / orig_name
                if dest_file.exists():
                    stem = dest_file.stem
                    suffix = dest_file.suffix
                    dest_file = att_folder / f"{stem}_{sha12[:6]}{suffix}"
                shutil.copy2(local_tmp, dest_file)

                by_full_sha[digest] = str(dest_file.relative_to(vault_root))
                by_12_sha[sha12] = str(dest_file.relative_to(vault_root))
                existing_att_names.add(dest_file.name)

                note_path = create_material_note(vault_root, course, dest_file.name, dest_file, today)
                _, short_label, _, _ = course_area_and_short(course["name"], cid)
                ext_up = dest_file.suffix.lstrip(".").upper() or "FILE"
                new_rows.append(
                    f"| {short_label} | [[{dest_file.name}]] | {ext_up} | `{sha12}` | {today} | Importato |"
                )
                known_files.add(unicodedata.normalize("NFC", dest_file.name))
                known_sha12.add(sha12)
                imported.append(
                    {
                        "course_id": cid,
                        "course": course["name"],
                        "file": dest_file.name,
                        "sha12": sha12,
                        "attachment": str(dest_file.relative_to(vault_root)),
                        "note": str(note_path.relative_to(vault_root)),
                    }
                )

    note_lines: list[str] = []
    if imported:
        note_lines.append(
            f"Al {today} importati {len(imported)} nuovi materiali: "
            + ", ".join(f"`{i['file']}`" for i in imported)
            + "."
        )
    else:
        note_lines.append(f"Al {today} tutti i {len(courses)} corsi monitorati risultano già allineati.")

    update_registry_file(registry_path, today, new_rows, note_lines)
    if imported:
        append_knowledge_log(
            vault_root,
            today,
            f"Importati {len(imported)} nuovi materiali da LEARN IED: "
            + ", ".join(f"[[{Path(i['note']).stem}]]" for i in imported),
        )

    return {
        "ok": True,
        "synced_at": today,
        "courses_checked": len(courses),
        "imported": imported,
        "skipped_duplicates": len(skipped_dups),
        "errors": errors,
    }


def run_self_test() -> int:
    passed = 0
    login_html = '<form><input type="hidden" name="logintoken" value="tok_abc123"></form>'
    assert extract_logintoken(login_html) == "tok_abc123"
    passed += 1

    course_html = """
    <a href="/mod/resource/view.php?id=101">Slide Lezione 2</a>
    <a href="/mod/folder/view.php?id=202">Materiale didattico</a>
    <a href="https://learn.ied.it/pluginfile.php/99/mod_resource/content/1/Dispensa.pdf">Dispensa</a>
    """
    links = extract_course_links(course_html, f"{MOODLE_BASE}/course/view.php?id=6831")
    assert len(links["resources"]) == 1 and links["resources"][0]["url"].endswith("id=101")
    assert len(links["folders"]) == 1 and links["folders"][0]["url"].endswith("id=202")
    assert len(links["direct_files"]) == 1 and "forcedownload=1" in links["direct_files"][0]["url"]
    passed += 1

    folder_html = '<a href="/pluginfile.php/55/mod_folder/content/0/Lezione%202.pdf?forcedownload=1">Lezione 2.pdf</a>'
    fl = extract_folder_files(folder_html, f"{MOODLE_BASE}/mod/folder/view.php?id=202")
    assert len(fl) == 1 and "Lezione%202.pdf" in fl[0]["url"]
    passed += 1

    hdrs = {"Content-Disposition": "attachment; filename*=UTF-8''Lezione%202%20Diritto.pdf"}
    assert filename_from_headers(hdrs, f"{MOODLE_BASE}/pluginfile.php/x/y.pdf") == "Lezione 2 Diritto.pdf"
    passed += 1

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "99 - Sistema/Allegati/Diritto").mkdir(parents=True)
        (root / "03 - Risorse/Fonti").mkdir(parents=True)
        sample = root / "99 - Sistema/Allegati/Diritto/esistente.pdf"
        sample.write_bytes(b"pdf-bytes")
        by_full, _, names = scan_existing_attachments(root)
        assert hashlib.sha256(b"pdf-bytes").hexdigest() in by_full
        assert "esistente.pdf" in names

        pptx_path = root / "test.pptx"
        with zipfile.ZipFile(pptx_path, "w") as zf:
            zf.writestr(
                "ppt/slides/slide1.xml",
                '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
                'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
                "<p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>Articolo 21 Cost.</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:sld>",
            )
        bullets, _ = extract_pptx_summary_bullets(pptx_path)
        assert any("Articolo 21 Cost." in b for b in bullets)
    passed += 1

    print(f"sync_moodle_ied self-test: {passed}/5 PASS")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync LEARN IED (Moodle) con Second Brain.")
    parser.add_argument("--status", action="store_true", help="Mostra stato configurazione credenziali.")
    parser.add_argument("--sync", action="store_true", help="Esegue sincronizzazione completa dei corsi.")
    parser.add_argument("--self-test", action="store_true", help="Esegue test offline.")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()

    vault_root = resolve_vault_root()
    if args.status:
        print(json.dumps(get_credentials_status(vault_root), ensure_ascii=False))
        return 0

    if args.sync:
        res = run_sync(vault_root)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1

    parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
