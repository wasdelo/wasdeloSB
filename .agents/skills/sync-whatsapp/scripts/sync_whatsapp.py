#!/usr/bin/env python3
"""Sincronizza i gruppi WhatsApp monitorati via WAHA Docker con il Second Brain (sola lettura + SHA-256)."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


VAULT_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_WAHA_URL = "http://127.0.0.1:3000"
DEFAULT_SESSION = "default"
DEFAULT_WEBHOOK_URL = "http://host.docker.internal:4321/api/whatsapp/webhook"
WRITE_LOCK = threading.Lock()

NOISE_EXACT = {
    "ok",
    "okay",
    "oki",
    "va bene",
    "vabene",
    "grazie",
    "grazie mille",
    "grz",
    "prego",
    "si",
    "sì",
    "no",
    "perfetto",
    "top",
    "grande",
    "ciao",
    "ciao a tutti",
    "buongiorno",
    "buonasera",
    "buonanotte",
    "a dopo",
    "a domani",
    "a lunedì",
    "presente",
    "confermo",
    "fatto",
    "ricevuto",
    "bene",
    "ottimo",
    "esatto",
    "vero",
    "lol",
    "ahah",
    "ahahah",
    "haha",
    "hahaha",
    "boh",
    "non so",
    "scusa",
    "scusate",
    "figo",
    "bello",
    "daje",
}

NOISE_SUBTYPES = {
    "revoked",
    "e2e_notification",
    "notification_template",
    "gp2",
    "ciphertext",
    "call_log",
    "protocol",
    "reaction",
}

MIME_EXT_FALLBACK = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "application/pdf": ".pdf",
    "audio/ogg": ".ogg",
    "audio/mpeg": ".mp3",
    "audio/mp4": ".m4a",
    "video/mp4": ".mp4",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": ".pptx",
}


def vault_paths(vault_root: Path) -> dict[str, Path]:
    return {
        "wa_dir": vault_root / "03 - Risorse/WhatsApp",
        "attach_base": vault_root / "99 - Sistema/Allegati",
        "wa_attach_dir": vault_root / "99 - Sistema/Allegati/WhatsApp",
        "registry": vault_root / "99 - Sistema/Sync WhatsApp.md",
        "config": vault_root / ".agents/brain-os/.runtime/whatsapp.json",
    }


def sanitize_filename(name: str, max_len: int = 80) -> str:
    cleaned = unicodedata.normalize("NFC", name or "gruppo")
    cleaned = re.sub(r"[\x00-\x1f]", "", cleaned)
    cleaned = re.sub(r'[:/\\?*<>|"\[\]#]', "_", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    if len(cleaned) > max_len:
        cleaned = cleaned[:max_len].rstrip(" .")
    return cleaned or "gruppo"


def unique_path(directory: Path, stem: str, suffix: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    cand = directory / f"{stem}{suffix}"
    if not cand.exists():
        return cand
    idx = 2
    while True:
        cand = directory / f"{stem} ({idx}){suffix}"
        if not cand.exists():
            return cand
        idx += 1


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def index_existing_hashes(attach_base: Path) -> dict[str, Path]:
    hashes: dict[str, Path] = {}
    if not attach_base.is_dir():
        return hashes
    for p in attach_base.rglob("*"):
        if not p.is_file() or p.name.startswith("."):
            continue
        try:
            hashes[sha256_file(p)] = p
        except OSError:
            continue
    return hashes


def _find_docker_bin() -> str | None:
    for cand in (
        shutil.which("docker"),
        "/Applications/Docker.app/Contents/Resources/bin/docker",
        "/usr/local/bin/docker",
        "/opt/homebrew/bin/docker",
    ):
        if cand and Path(cand).is_file():
            return cand
    return None


def bootstrap_api_key_from_docker(container_name: str = "waha") -> str:
    docker_bin = _find_docker_bin()
    if not docker_bin:
        return ""
    try:
        res = subprocess.run(
            [docker_bin, "inspect", container_name, "--format", "{{range .Config.Env}}{{.}}\n{{end}}"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if res.returncode != 0:
            return ""
        for ln in res.stdout.splitlines():
            if ln.startswith("WHATSAPP_API_KEY="):
                return ln.split("=", 1)[1].strip()
            if ln.startswith("WAHA_API_KEY="):
                return ln.split("=", 1)[1].strip()
    except Exception:
        return ""
    return ""


def load_config(vault_root: Path = VAULT_ROOT, bootstrap_docker: bool = True) -> dict[str, Any]:
    cfg_path = vault_paths(vault_root)["config"]
    cfg: dict[str, Any] = {
        "base_url": DEFAULT_WAHA_URL,
        "session": DEFAULT_SESSION,
        "api_key": "",
        "monitored_groups": [],
        "webhook_url": DEFAULT_WEBHOOK_URL,
        "ignore_noise": True,
    }
    if cfg_path.is_file():
        try:
            loaded = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                cfg.update(loaded)
        except Exception:
            pass
    if not cfg.get("api_key") and bootstrap_docker:
        detected = bootstrap_api_key_from_docker()
        if detected:
            cfg["api_key"] = detected
            save_config(vault_root, cfg)
    if not isinstance(cfg.get("monitored_groups"), list):
        cfg["monitored_groups"] = []
    return cfg


def save_config(vault_root: Path, cfg: dict[str, Any]) -> None:
    cfg_path = vault_paths(vault_root)["config"]
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(cfg_path.parent, 0o700)
    tmp = cfg_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(cfg_path)


def _direct_opener() -> urllib.request.OpenerDirector:
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _waha_request(
    cfg: dict[str, Any],
    method: str,
    path: str,
    payload: dict[str, Any] | None = None,
    accept: str = "application/json",
    timeout: int = 12,
) -> tuple[int, bytes, str]:
    base = str(cfg.get("base_url") or DEFAULT_WAHA_URL).rstrip("/")
    url = f"{base}{path}"
    headers: dict[str, str] = {"Accept": accept}
    api_key = str(cfg.get("api_key") or "").strip()
    if api_key:
        headers["X-Api-Key"] = api_key
    data_bytes: bytes | None = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data_bytes = json.dumps(payload).encode("utf-8")

    req = urllib.request.Request(url, data=data_bytes, headers=headers, method=method)
    opener = _direct_opener()
    try:
        with opener.open(req, timeout=timeout) as resp:
            ctype = resp.headers.get("Content-Type", "")
            return int(resp.status), resp.read(), ctype
    except urllib.error.HTTPError as exc:
        body = exc.read() if exc.fp else b""
        return int(exc.code), body, exc.headers.get("Content-Type", "") if exc.headers else ""


def get_session_status(cfg: dict[str, Any]) -> dict[str, Any]:
    session = urllib.parse.quote(str(cfg.get("session") or DEFAULT_SESSION), safe="")
    try:
        code, body, _ = _waha_request(cfg, "GET", f"/api/sessions/{session}", timeout=5)
        if code == 404:
            return {"waha_reachable": True, "session_status": "STOPPED", "me": None, "error": ""}
        if code == 401:
            return {
                "waha_reachable": True,
                "session_status": "UNAUTHORIZED",
                "me": None,
                "error": "API Key WAHA non valida o mancante.",
            }
        if code >= 400:
            return {
                "waha_reachable": True,
                "session_status": "ERROR",
                "me": None,
                "error": body.decode("utf-8", errors="ignore")[:240],
            }
        obj = json.loads(body.decode("utf-8", errors="ignore") or "{}")
        return {
            "waha_reachable": True,
            "session_status": str(obj.get("status") or "STOPPED"),
            "me": obj.get("me"),
            "error": "",
        }
    except Exception as exc:
        return {"waha_reachable": False, "session_status": "OFFLINE", "me": None, "error": str(exc)}


def init_or_start_session(cfg: dict[str, Any]) -> dict[str, Any]:
    session_name = str(cfg.get("session") or DEFAULT_SESSION)
    session_enc = urllib.parse.quote(session_name, safe="")
    webhook_url = str(cfg.get("webhook_url") or DEFAULT_WEBHOOK_URL)
    session_config = {
        "noweb": {"store": {"enabled": True, "fullSync": False}},
        "webhooks": [
            {
                "url": webhook_url,
                "events": ["message", "session.status"],
            }
        ],
    }

    current = get_session_status(cfg)
    if not current["waha_reachable"]:
        return current
    if current["session_status"] == "UNAUTHORIZED":
        return current

    code, body, _ = _waha_request(cfg, "GET", f"/api/sessions/{session_enc}", timeout=5)
    if code == 404:
        c2, b2, _ = _waha_request(
            cfg,
            "POST",
            "/api/sessions",
            payload={"name": session_name, "start": True, "config": session_config},
            timeout=15,
        )
        if c2 >= 400:
            return {
                "waha_reachable": True,
                "session_status": "ERROR",
                "me": None,
                "error": b2.decode("utf-8", errors="ignore")[:300],
            }
    else:
        _waha_request(
            cfg,
            "PUT",
            f"/api/sessions/{session_enc}",
            payload={"config": session_config},
            timeout=10,
        )
        st = current["session_status"]
        if st not in ("WORKING", "SCAN_QR_CODE", "STARTING"):
            _waha_request(cfg, "POST", f"/api/sessions/{session_enc}/start", payload={}, timeout=15)

    return get_session_status(cfg)


def fetch_qr_png(cfg: dict[str, Any]) -> tuple[bytes | None, str]:
    session_enc = urllib.parse.quote(str(cfg.get("session") or DEFAULT_SESSION), safe="")
    try:
        code, body, ctype = _waha_request(
            cfg, "GET", f"/api/{session_enc}/auth/qr", accept="image/png", timeout=8
        )
        if code == 200 and (ctype.startswith("image/") or body.startswith(b"\x89PNG")):
            return body, ""
        msg = body.decode("utf-8", errors="ignore")[:240] if body else f"HTTP {code}"
        return None, msg
    except Exception as exc:
        return None, str(exc)


def _extract_group_record(raw: dict[str, Any], monitored_ids: set[str]) -> dict[str, Any] | None:
    gid = str(raw.get("id") or raw.get("JID") or raw.get("chatId") or "").strip()
    if isinstance(raw.get("id"), dict):
        gid = str(raw["id"].get("_serialized") or raw["id"].get("user") or "").strip()
    if not gid or not gid.endswith("@g.us"):
        return None
    name = str(
        raw.get("subject")
        or raw.get("name")
        or raw.get("Name")
        or raw.get("groupMetadata", {}).get("subject")
        or gid
    ).strip()
    parts = raw.get("participants") or raw.get("Participants") or raw.get("groupMetadata", {}).get("participants")
    pcount = len(parts) if isinstance(parts, list) else int(raw.get("participantsCount") or 0)
    return {
        "id": gid,
        "name": unicodedata.normalize("NFC", name),
        "participants_count": pcount,
        "monitored": gid in monitored_ids,
    }


def list_groups(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    session_enc = urllib.parse.quote(str(cfg.get("session") or DEFAULT_SESSION), safe="")
    monitored_ids = {
        str(g.get("id") or "").strip()
        for g in (cfg.get("monitored_groups") or [])
        if isinstance(g, dict) and g.get("id")
    }
    found: dict[str, dict[str, Any]] = {}

    for endpoint in (f"/api/{session_enc}/groups", f"/api/{session_enc}/chats"):
        try:
            code, body, _ = _waha_request(cfg, "GET", endpoint, timeout=12)
            if code != 200:
                continue
            items = json.loads(body.decode("utf-8", errors="ignore") or "[]")
            if isinstance(items, dict):
                items = items.get("groups") or items.get("chats") or list(items.values())
            if not isinstance(items, list):
                continue
            for item in items:
                if isinstance(item, dict):
                    rec = _extract_group_record(item, monitored_ids)
                    if rec and rec["id"] not in found:
                        found[rec["id"]] = rec
            if found:
                break
        except Exception:
            continue

    return sorted(found.values(), key=lambda g: (not g["monitored"], g["name"].lower()))


def fetch_group_messages(cfg: dict[str, Any], chat_id: str, limit: int = 100) -> list[dict[str, Any]]:
    session_enc = urllib.parse.quote(str(cfg.get("session") or DEFAULT_SESSION), safe="")
    chat_enc = urllib.parse.quote(chat_id, safe="")
    endpoints = [
        f"/api/{session_enc}/chats/{chat_enc}/messages?limit={int(limit)}&downloadMedia=true",
        f"/api/{session_enc}/chats/{chat_enc}/messages?limit={int(limit)}",
        f"/api/messages?session={session_enc}&chatId={chat_enc}&limit={int(limit)}",
    ]
    for ep in endpoints:
        try:
            code, body, _ = _waha_request(cfg, "GET", ep, timeout=15)
            if code != 200:
                continue
            data = json.loads(body.decode("utf-8", errors="ignore") or "[]")
            if isinstance(data, dict):
                data = data.get("messages") or data.get("items") or []
            if isinstance(data, list):
                return [m for m in data if isinstance(m, dict)]
        except Exception:
            continue
    return []


def extract_urls(text: str) -> list[str]:
    seen: set[str] = set()
    urls: list[str] = []
    for raw in re.findall(r"https?://[^\s<>\"')]+", text or ""):
        clean = raw.rstrip(".,;:!?")
        if clean and clean not in seen:
            seen.add(clean)
            urls.append(clean)
    return urls


def is_noise_message(body: str, has_media: bool, urls: list[str], subtype: str = "") -> bool:
    if (subtype or "").lower() in NOISE_SUBTYPES:
        return True
    if has_media or urls:
        return False
    stripped = (body or "").strip()
    if not stripped:
        return True
    # Pure emoji / punctuation check
    alnum = re.sub(r"[^\w]+", "", stripped, flags=re.UNICODE)
    if not alnum:
        return True
    norm = re.sub(r"[.!?,;:~…]+", "", stripped.lower()).strip()
    norm = re.sub(r"\s+", " ", norm)
    if norm in NOISE_EXACT or len(norm) <= 2:
        return True
    return False


def classify_message(body: str, has_media: bool, urls: list[str]) -> str:
    low = (body or "").lower()
    if any(
        kw in low
        for kw in (
            "scadenz",
            "entro",
            "esame",
            "consegna",
            "aula",
            "lezione",
            "appello",
            "orario",
            "spostat",
            "annullat",
            "cambiato",
            "ricord",
            "prof",
            "moodle",
        )
    ):
        return "Avvisi & Scadenze"
    if urls:
        return "Materiali & Link"
    if has_media:
        return "Media & Allegati"
    return "Discussione"


def _format_timestamp(raw_ts: Any) -> tuple[str, str, str]:
    ts_num = None
    if isinstance(raw_ts, (int, float)) and raw_ts > 0:
        ts_num = float(raw_ts)
        if ts_num > 1e12:
            ts_num /= 1000.0
    elif isinstance(raw_ts, str) and raw_ts.strip().isdigit():
        ts_num = float(raw_ts.strip())
        if ts_num > 1e12:
            ts_num /= 1000.0

    if ts_num is not None:
        d = dt.datetime.fromtimestamp(ts_num)
    else:
        d = dt.datetime.now()
    return d.strftime("%Y-%m-%d"), d.strftime("%H:%M"), d.strftime("%Y-%m-%d %H:%M")


def _extract_message_fields(msg: dict[str, Any], default_chat_id: str = "") -> dict[str, Any]:
    data_obj = msg.get("_data") if isinstance(msg.get("_data"), dict) else {}
    info_obj = data_obj.get("Info") if isinstance(data_obj.get("Info"), dict) else {}

    from_me = bool(msg.get("fromMe") or info_obj.get("IsFromMe"))
    chat_id = str(msg.get("chatId") or "").strip()
    if not chat_id.endswith("@g.us"):
        frm = str(msg.get("from") or "").strip()
        to = str(msg.get("to") or "").strip()
        if frm.endswith("@g.us"):
            chat_id = frm
        elif to.endswith("@g.us"):
            chat_id = to
        else:
            chat_id = default_chat_id

    body = str(msg.get("body") or msg.get("text") or msg.get("caption") or "").strip()
    raw_ts = msg.get("timestamp") or info_obj.get("Timestamp")
    date_day, time_hm, date_full = _format_timestamp(raw_ts)

    push_name = str(
        msg.get("notifyName")
        or msg.get("pushName")
        or data_obj.get("pushName")
        or info_obj.get("PushName")
        or ""
    ).strip()
    participant = str(msg.get("participant") or info_obj.get("Sender") or msg.get("from") or "").strip()
    if from_me:
        sender = "Tu (wasdelo)"
    elif push_name:
        sender = push_name
    elif participant:
        handle = participant.split("@", 1)[0]
        sender = f"Partecipante ·{handle[-4:]}" if len(handle) > 4 else f"Partecipante {handle}"
    else:
        sender = "Partecipante"

    media = msg.get("media") if isinstance(msg.get("media"), dict) else {}
    media_url = str(media.get("url") or msg.get("mediaUrl") or "").strip()
    has_media = bool(msg.get("hasMedia") or media_url)
    subtype = str(msg.get("type") or msg.get("subtype") or "")

    msg_id = str(msg.get("id") or info_obj.get("ID") or "").strip()
    if not msg_id:
        digest = sha256_bytes(f"{chat_id}|{date_full}|{sender}|{body}".encode("utf-8"))[:16]
        msg_id = f"wa_{digest}"

    return {
        "id": msg_id,
        "chat_id": chat_id,
        "from_me": from_me,
        "sender": unicodedata.normalize("NFC", sender),
        "body": unicodedata.normalize("NFC", body),
        "date_day": date_day,
        "time_hm": time_hm,
        "date_full": date_full,
        "has_media": has_media,
        "media_url": media_url,
        "media_filename": str(media.get("filename") or "").strip(),
        "media_mimetype": str(media.get("mimetype") or "").strip(),
        "subtype": subtype,
    }


def _rewrite_media_url(cfg: dict[str, Any], media_url: str) -> str:
    base = str(cfg.get("base_url") or DEFAULT_WAHA_URL).rstrip("/")
    if media_url.startswith("/"):
        return f"{base}{media_url}"
    parsed = urllib.parse.urlparse(media_url)
    if parsed.hostname in ("localhost", "127.0.0.1", "0.0.0.0", "waha"):
        base_p = urllib.parse.urlparse(base)
        return urllib.parse.urlunparse(parsed._replace(scheme=base_p.scheme, netloc=base_p.netloc))
    return media_url


def _download_waha_media(
    cfg: dict[str, Any],
    fields: dict[str, Any],
    wa_attach_dir: Path,
    hash_map: dict[str, Path],
) -> tuple[str | None, bool]:
    media_url = fields.get("media_url") or ""
    if not media_url:
        return None, False
    resolved_url = _rewrite_media_url(cfg, media_url)
    headers: dict[str, str] = {}
    api_key = str(cfg.get("api_key") or "").strip()
    if api_key:
        headers["X-Api-Key"] = api_key
    req = urllib.request.Request(resolved_url, headers=headers)
    try:
        with _direct_opener().open(req, timeout=15) as resp:
            if resp.status != 200:
                return None, False
            content = resp.read()
            ctype = (fields.get("media_mimetype") or resp.headers.get("Content-Type", "")).split(";")[0].strip().lower()
    except Exception:
        return None, False

    if not content:
        return None, False
    digest = sha256_bytes(content)
    if digest in hash_map:
        return hash_map[digest].name, False

    raw_name = fields.get("media_filename") or Path(urllib.parse.urlparse(resolved_url).path).name
    clean = sanitize_filename(raw_name, max_len=64) if raw_name else f"wa_{fields['date_day'].replace('-', '')}"
    ext = Path(clean).suffix.lower()
    if not ext or len(ext) > 6:
        ext = MIME_EXT_FALLBACK.get(ctype) or mimetypes.guess_extension(ctype) or ".bin"
    stem = Path(clean).stem if Path(clean).suffix else clean
    dest = unique_path(wa_attach_dir, stem, ext)
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    tmp.write_bytes(content)
    tmp.replace(dest)
    hash_map[digest] = dest
    return dest.name, True


def read_registry(registry_path: Path) -> dict[str, dict[str, str]]:
    records: dict[str, dict[str, str]] = {}
    if not registry_path.is_file():
        return records
    for line in registry_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        if not line.startswith("|"):
            continue
        parts = [c.strip() for c in line.strip("|").split("|")]
        if len(parts) < 7:
            continue
        msg_id = parts[0].strip("`")
        if not msg_id or msg_id in ("Message ID", "---") or set(msg_id) <= {"-"}:
            continue
        records[msg_id] = {
            "id": msg_id,
            "date": parts[1],
            "group": parts[2],
            "sender": parts[3],
            "category": parts[4],
            "status": parts[5],
            "detail": parts[6],
        }
    return records


def write_registry(
    registry_path: Path,
    records: dict[str, dict[str, str]],
    cfg: dict[str, Any],
    synced_at: str,
) -> None:
    registry_path.parent.mkdir(parents=True, exist_ok=True)
    imported = sum(1 for r in records.values() if r.get("status") == "importato")
    ignored = len(records) - imported
    groups_summary = ", ".join(
        str(g.get("name") or g.get("id"))
        for g in (cfg.get("monitored_groups") or [])
        if isinstance(g, dict)
    )

    lines = [
        "---",
        "tipo: sistema",
        f'ultimo_sync: "{synced_at}"',
        f"totale_importati: {imported}",
        f"totale_ignorati: {ignored}",
        f'gruppi_monitorati: {json.dumps(groups_summary, ensure_ascii=False)}',
        "tags:",
        "  - sistema/whatsapp",
        "  - stato/attivo",
        "---",
        "",
        "# 💬 Sync WhatsApp",
        "",
        f"- **Ultimo sync:** {synced_at}",
        f"- **Messaggi importati:** {imported} · **Filtrati (rumore):** {ignored}",
        f"- **Gruppi monitorati:** {groups_summary or 'Nessuno selezionato'}",
        "",
        "| Message ID | Data | Gruppo | Mittente | Categoria | Stato | Nota / Dettaglio |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in sorted(records.values(), key=lambda x: x.get("date", ""), reverse=True)[:400]:
        safe_cells = [str(r.get(k, "")).replace("|", "·").replace("\n", " ").strip() for k in ("id", "date", "group", "sender", "category", "status", "detail")]
        lines.append(
            f"| `{safe_cells[0]}` | {safe_cells[1]} | {safe_cells[2]} | {safe_cells[3]} | {safe_cells[4]} | {safe_cells[5]} | {safe_cells[6]} |"
        )
    lines.append("")
    tmp = registry_path.with_suffix(".md.tmp")
    tmp.write_text("\n".join(lines), encoding="utf-8")
    tmp.replace(registry_path)


def _append_message_to_daily_note(
    wa_dir: Path,
    group_name: str,
    fields: dict[str, Any],
    category: str,
    urls: list[str],
    att_name: str | None,
) -> Path:
    wa_dir.mkdir(parents=True, exist_ok=True)
    safe_group = sanitize_filename(group_name, max_len=64)
    note_path = wa_dir / f"{fields['date_day']} - {safe_group}.md"

    block_lines = [
        f"### {fields['time_hm']} — {fields['sender']} · *{category}*",
    ]
    if fields["body"]:
        block_lines.append(fields["body"])
    if urls:
        block_lines.append("- **Link:** " + " · ".join(urls))
    if att_name:
        block_lines.append(f"- **Allegato:** [[{att_name}]]")
    block_lines.append("")
    block = "\n".join(block_lines)

    if not note_path.is_file():
        header = [
            "---",
            "tipo: whatsapp",
            f'gruppo: {json.dumps(group_name, ensure_ascii=False)}',
            f'chat_id: {json.dumps(fields["chat_id"])}',
            f'data: "{fields["date_day"]}"',
            "messaggi_salvati: 1",
            "tags:",
            "  - fonte/whatsapp",
            "  - area/master-ied",
            "---",
            "",
            f"# 💬 {group_name} — {fields['date_day']}",
            "",
            "## 📝 Messaggi Rilevanti",
            "",
            block,
            "## 🔗 Collegamenti",
            "- [[Sync WhatsApp]]",
            "- [[Home]]",
            "",
        ]
        content = "\n".join(header)
    else:
        raw = note_path.read_text(encoding="utf-8", errors="ignore")
        # Increment messaggi_salvati in frontmatter
        m_cnt = re.search(r"^messaggi_salvati:\s*(\d+)\s*$", raw, re.MULTILINE)
        if m_cnt:
            next_cnt = int(m_cnt.group(1)) + 1
            raw = raw[: m_cnt.start(1)] + str(next_cnt) + raw[m_cnt.end(1) :]
        marker = "## 🔗 Collegamenti"
        idx = raw.find(marker)
        if idx != -1:
            before = raw[:idx].rstrip("\n")
            after = raw[idx:]
            content = f"{before}\n\n{block}\n{after}"
        else:
            content = raw.rstrip("\n") + f"\n\n{block}\n## 🔗 Collegamenti\n- [[Sync WhatsApp]]\n- [[Home]]\n"

    tmp = note_path.with_suffix(".md.tmp")
    tmp.write_text(content, encoding="utf-8")
    tmp.replace(note_path)
    return note_path


def _process_single_message(
    vault_root: Path,
    cfg: dict[str, Any],
    msg: dict[str, Any],
    group_name: str,
    chat_id: str,
    records: dict[str, dict[str, str]],
    hash_map: dict[str, Path],
) -> tuple[str, dict[str, Any] | None, bool]:
    paths = vault_paths(vault_root)
    fields = _extract_message_fields(msg, default_chat_id=chat_id)
    msg_id = fields["id"]
    if msg_id in records:
        return "duplicate", None, False

    urls = extract_urls(fields["body"])
    ignore_noise = bool(cfg.get("ignore_noise", True))
    if ignore_noise and is_noise_message(fields["body"], fields["has_media"], urls, fields["subtype"]):
        records[msg_id] = {
            "id": msg_id,
            "date": fields["date_full"],
            "group": group_name,
            "sender": fields["sender"],
            "category": "Rumore",
            "status": "ignorato",
            "detail": (fields["body"][:40] or fields["subtype"] or "vuoto"),
        }
        return "skipped", {"id": msg_id, "reason": "noise"}, False

    att_name: str | None = None
    att_saved = False
    if fields["has_media"] and fields["media_url"]:
        att_name, att_saved = _download_waha_media(cfg, fields, paths["wa_attach_dir"], hash_map)

    category = classify_message(fields["body"], fields["has_media"], urls)
    note_path = _append_message_to_daily_note(paths["wa_dir"], group_name, fields, category, urls, att_name)
    rel_note = unicodedata.normalize("NFC", str(note_path.relative_to(vault_root)))
    detail = f"[[{note_path.stem}]]" + (f" (+{att_name})" if att_name else "")
    records[msg_id] = {
        "id": msg_id,
        "date": fields["date_full"],
        "group": group_name,
        "sender": fields["sender"],
        "category": category,
        "status": "importato",
        "detail": detail,
    }
    return (
        "imported",
        {
            "id": msg_id,
            "date": fields["date_full"],
            "group": group_name,
            "sender": fields["sender"],
            "category": category,
            "path": rel_note,
            "attachment": att_name,
        },
        att_saved,
    )


def sync_monitored_groups(
    vault_root: Path = VAULT_ROOT,
    cfg: dict[str, Any] | None = None,
    limit: int = 100,
) -> dict[str, Any]:
    cfg = cfg if cfg is not None else load_config(vault_root)
    monitored = [
        g for g in (cfg.get("monitored_groups") or []) if isinstance(g, dict) and g.get("id")
    ]
    paths = vault_paths(vault_root)

    with WRITE_LOCK:
        records = read_registry(paths["registry"])
        hash_map = index_existing_hashes(paths["attach_base"])
        new_imported: list[dict[str, Any]] = []
        new_skipped: list[dict[str, Any]] = []
        attachments_saved = 0

        for grp in monitored:
            cid = str(grp["id"])
            gname = str(grp.get("name") or cid)
            msgs = fetch_group_messages(cfg, cid, limit=limit)
            # Process oldest-first so daily notes stay chronological
            msgs_sorted = sorted(msgs, key=lambda m: float(m.get("timestamp") or 0))
            for m in msgs_sorted:
                outcome, info, saved = _process_single_message(
                    vault_root, cfg, m, gname, cid, records, hash_map
                )
                if outcome == "imported" and info:
                    new_imported.append(info)
                elif outcome == "skipped" and info:
                    new_skipped.append(info)
                if saved:
                    attachments_saved += 1

        synced_at = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
        write_registry(paths["registry"], records, cfg, synced_at)
        total_imp = sum(1 for r in records.values() if r.get("status") == "importato")
        total_ign = len(records) - total_imp

    return {
        "ok": True,
        "synced_at": synced_at,
        "new_imported": new_imported,
        "new_skipped": new_skipped,
        "attachments_saved": attachments_saved,
        "total_imported": total_imp,
        "total_ignored": total_ign,
        "registry": "99 - Sistema/Sync WhatsApp.md",
    }


def ingest_webhook_event(
    vault_root: Path,
    cfg: dict[str, Any],
    event_payload: dict[str, Any],
) -> dict[str, Any]:
    event_name = str(event_payload.get("event") or "").strip()
    if event_name != "message":
        return {"ok": True, "ignored": True, "reason": f"event={event_name}"}

    msg = event_payload.get("payload")
    if not isinstance(msg, dict):
        return {"ok": True, "ignored": True, "reason": "missing_payload"}

    fields = _extract_message_fields(msg)
    chat_id = fields["chat_id"]
    monitored_map = {
        str(g.get("id")): str(g.get("name") or g.get("id"))
        for g in (cfg.get("monitored_groups") or [])
        if isinstance(g, dict) and g.get("id")
    }
    if chat_id not in monitored_map:
        return {"ok": True, "ignored": True, "reason": "unmonitored_chat"}

    paths = vault_paths(vault_root)
    with WRITE_LOCK:
        records = read_registry(paths["registry"])
        hash_map = index_existing_hashes(paths["attach_base"])
        outcome, info, saved = _process_single_message(
            vault_root, cfg, msg, monitored_map[chat_id], chat_id, records, hash_map
        )
        synced_at = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
        if outcome in ("imported", "skipped"):
            write_registry(paths["registry"], records, cfg, synced_at)

    return {
        "ok": True,
        "outcome": outcome,
        "item": info,
        "attachment_saved": saved,
    }


def run_self_test() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "MockVault"
        (root / "99 - Sistema/Allegati/Altro").mkdir(parents=True, exist_ok=True)
        existing_att = root / "99 - Sistema/Allegati/Altro/slide.pdf"
        existing_bytes = b"%PDF-1.4 existing"
        existing_att.write_bytes(existing_bytes)

        cfg = {
            "base_url": "http://127.0.0.1:3000",
            "session": "default",
            "api_key": "secret-test",
            "monitored_groups": [{"id": "12036300112233@g.us", "name": "Master IED 26/27"}],
            "ignore_noise": True,
        }
        save_config(root, cfg)
        loaded = load_config(root, bootstrap_docker=False)
        assert loaded["monitored_groups"][0]["name"] == "Master IED 26/27"

        assert is_noise_message("ok", False, []) is True
        assert is_noise_message("👍👍", False, []) is True
        assert is_noise_message("", False, []) is True
        assert is_noise_message("Ok https://learn.ied.it/course", False, ["https://learn.ied.it/course"]) is False
        assert is_noise_message("", True, []) is False

        paths = vault_paths(root)
        records = read_registry(paths["registry"])
        hash_map = index_existing_hashes(paths["attach_base"])

        msg_noise = {"id": "m0", "from": "12036300112233@g.us", "timestamp": 1797340800, "body": "Grazie!"}
        msg_link = {
            "id": "m1",
            "from": "12036300112233@g.us",
            "notifyName": "Giulia",
            "timestamp": 1797340900,
            "body": "Ragazzi domani aula B1.6 ore 9, link drive: https://example.com/deck",
        }
        msg_dup_check = {
            "id": "m1",
            "from": "12036300112233@g.us",
            "timestamp": 1797340900,
            "body": "Duplicato",
        }

        out0, _, _ = _process_single_message(root, cfg, msg_noise, "Master IED 26/27", "12036300112233@g.us", records, hash_map)
        out1, info1, _ = _process_single_message(root, cfg, msg_link, "Master IED 26/27", "12036300112233@g.us", records, hash_map)
        out2, _, _ = _process_single_message(root, cfg, msg_dup_check, "Master IED 26/27", "12036300112233@g.us", records, hash_map)
        assert out0 == "skipped" and out1 == "imported" and out2 == "duplicate"
        assert info1["category"] == "Avvisi & Scadenze"
        write_registry(paths["registry"], records, cfg, "2026-12-15 17:30")

        # Test webhook ingestion for same monitored group + ignoring unmonitored group
        wh_ignored = ingest_webhook_event(
            root, cfg, {"event": "message", "payload": {"id": "m_other", "from": "999999@g.us", "body": "Link https://x.test"}}
        )
        assert wh_ignored["ignored"] is True
        wh_ok = ingest_webhook_event(
            root,
            cfg,
            {
                "event": "message",
                "payload": {
                    "id": "m2",
                    "from": "12036300112233@g.us",
                    "notifyName": "Marco",
                    "timestamp": 1797344500,
                    "body": "Slide caricate: https://learn.ied.it/mod/resource",
                },
            },
        )
        assert wh_ok["outcome"] == "imported"
        note_files = list(paths["wa_dir"].glob("*.md"))
        assert len(note_files) == 1
        note_txt = note_files[0].read_text(encoding="utf-8")
        assert "messaggi_salvati: 2" in note_txt and "Giulia" in note_txt and "Marco" in note_txt

        # Verify attachment dedup dictionary matches existing file hash
        assert sha256_bytes(existing_bytes) in hash_map

    print("sync_whatsapp self-test: PASS")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Bridge WAHA WhatsApp per il Second Brain di wasdelo.")
    parser.add_argument("--init-session", action="store_true", help="Inizializza/avvia la sessione default su WAHA con webhook.")
    parser.add_argument("--status", action="store_true", help="Stampa lo stato della sessione WAHA (senza credenziali).")
    parser.add_argument("--list-groups", action="store_true", help="Elenca i gruppi WhatsApp disponibili.")
    parser.add_argument("--set-groups", type=str, default="", help="Imposta i gruppi monitorati (JSON list).")
    parser.add_argument("--sync", action="store_true", help="Sincronizza i messaggi dei gruppi monitorati.")
    parser.add_argument("--limit", type=int, default=100, help="Messaggi recenti per gruppo (default 100).")
    parser.add_argument("--self-test", action="store_true", help="Esegue i test offline.")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()

    cfg = load_config(VAULT_ROOT, bootstrap_docker=True)

    if args.init_session:
        res = init_or_start_session(cfg)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("waha_reachable") else 1

    if args.status:
        res = get_session_status(cfg)
        res["monitored_groups"] = cfg.get("monitored_groups", [])
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if args.list_groups:
        print(json.dumps({"groups": list_groups(cfg)}, ensure_ascii=False, indent=2))
        return 0

    if args.set_groups:
        raw_groups = json.loads(args.set_groups)
        cleaned = [
            {"id": str(g["id"]).strip(), "name": str(g.get("name") or g["id"]).strip()}
            for g in raw_groups
            if isinstance(g, dict) and g.get("id")
        ]
        cfg["monitored_groups"] = cleaned
        save_config(VAULT_ROOT, cfg)
        print(json.dumps({"ok": True, "monitored_groups": cleaned}, ensure_ascii=False, indent=2))
        return 0

    if args.sync:
        res = sync_monitored_groups(VAULT_ROOT, cfg, limit=max(1, args.limit))
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
