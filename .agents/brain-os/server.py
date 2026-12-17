#!/usr/bin/env python3
"""wasdelo brain OS — Local Control Panel sidecar for wasdelo's Second Brain."""

from __future__ import annotations

import base64
import datetime as dt
import hashlib
import html
import importlib.util
import json
import mimetypes
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import uuid
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any


HOST = os.environ.get("WASDELO_UI_HOST", "127.0.0.1")
PORT = int(os.environ.get("WASDELO_UI_PORT", "4321"))
DEFAULT_VAULT = Path(__file__).resolve().parents[2]
VAULT_ROOT = Path(
    os.environ.get("SECOND_BRAIN_VAULT", str(DEFAULT_VAULT))
).resolve()
DATA_DIR = Path(
    os.environ.get(
        "WASDELO_UI_DATA_DIR",
        os.environ.get(
            "ANTIGRAVITY_EXECUTABLE_DATA_DIR",
            str(Path(__file__).resolve().parent / ".runtime"),
        ),
    )
)
STATE_FILE = DATA_DIR / "state.json"
PID_FILE = DATA_DIR / "server.pid"
HEARTBEAT_FILE = DATA_DIR / "workspace_heartbeat"
PAUSED_FILE = DATA_DIR / "paused"
AGENT_ENV_FILE = DATA_DIR / "agent_env.json"
IDLE_TIMEOUT_SEC = int(os.environ.get("WASDELO_IDLE_TIMEOUT", "900"))
BRAIN_DIR = Path.home() / ".gemini/antigravity/brain"
STATIC_DIR = Path(__file__).resolve().parent / "static"
FFMPEG_BIN = Path.home() / ".local/bin/ffmpeg"
SIPS_BIN = Path("/usr/bin/sips")
MAX_BODY_BYTES = 60 * 1024 * 1024

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif", ".gif", ".bmp", ".tif", ".tiff"}
CONVERT_IMG_EXTS = {".heic", ".heif", ".tif", ".tiff"}
AUDIO_EXTS = {".m4a", ".mp3", ".webm", ".wav", ".ogg", ".aac"}
WIKILINK_RE = re.compile(r"\[\[([^\[\]|#]+)(?:#[^\[\]|]+)?(?:\|([^\[\]]+))?\]\]")

STATE_LOCK = threading.Lock()
GIT_LOCK = threading.Lock()
JOBS: dict[str, dict[str, Any]] = {}
LAST_ACTIVITY_TS = time.time()

COURSE_DEST_MAP = {
    "Marketing Culturale": "Fondamenti di Marketing Culturale",
    "Diritto dell'Informazione": "Diritto dell'Informazione e della Comunicazione Digitale",
    "Metodologia Progettuale": "Metodologia Progettuale della Comunicazione Visiva",
    "Storia della Comunicazione Sociale": "Elementi di Storia della Comunicazione Sociale",
}


def now_iso() -> str:
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def today_iso() -> str:
    return dt.date.today().strftime("%Y-%m-%d")


def sanitize_filename(name: str) -> str:
    cleaned = unicodedata.normalize("NFC", name or "allegato")
    cleaned = re.sub(r"[\x00-\x1f]", "", cleaned)
    cleaned = re.sub(r'[:/\\?*<>|"]', "_", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned or "allegato"


def make_slug(text: str, default: str = "Nota WebUI") -> str:
    s = unicodedata.normalize("NFC", text or default)
    s = re.sub(r"[\r\n]+", " ", s)
    s = re.sub(r'[:/\\?*<>|"#\[\]`]', " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) > 54:
        s = s[:54].rstrip()
    return s or default


def safe_vault_path(vault_root: Path, rel_path: str) -> Path | None:
    if not rel_path:
        return None
    normalized = unicodedata.normalize("NFC", rel_path).strip().lstrip("/")
    if not normalized or "\x00" in normalized:
        return None
    parts = Path(normalized).parts
    if any(part in ("", ".", "..") or part.startswith(".") for part in parts):
        return None
    try:
        candidate = (vault_root / normalized).resolve()
        root_resolved = vault_root.resolve()
        if not candidate.is_relative_to(root_resolved) or candidate == root_resolved:
            return None
        return candidate
    except OSError:
        return None


def unique_dest_path(directory: Path, filename: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    p = Path(filename)
    stem, ext = p.stem, p.suffix
    candidate = directory / filename
    idx = 1
    while candidate.exists():
        candidate = directory / f"{stem} ({idx}){ext}"
        idx += 1
    return candidate


def sha256_file(path: Path) -> str | None:
    try:
        h = hashlib.sha256()
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


def find_duplicate_attachment(vault_root: Path, target_hex: str) -> str | None:
    att_root = vault_root / "99 - Sistema/Allegati"
    if not att_root.is_dir():
        return None
    for item in sorted(att_root.rglob("*")):
        if any(part.startswith(".") for part in item.relative_to(vault_root).parts):
            continue
        if not item.is_file():
            continue
        digest = sha256_file(item)
        if digest and digest == target_hex:
            return unicodedata.normalize("NFC", str(item.relative_to(vault_root)))
    return None


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    if not text.startswith("---"):
        return {}, text
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return {}, text

    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        return {}, text

    meta: dict[str, Any] = {}
    current_list_key: str | None = None
    for raw_line in lines[1:end_idx]:
        line = raw_line.rstrip("\r\n")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        list_match = re.match(r"^\s*-\s+(.*)$", line)
        if list_match and current_list_key:
            val = list_match.group(1).strip().strip('"').strip("'")
            meta.setdefault(current_list_key, []).append(val)
            continue
        kv_match = re.match(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$", line)
        if kv_match:
            key, val = kv_match.group(1), kv_match.group(2).strip()
            if val == "":
                meta[key] = []
                current_list_key = key
            else:
                current_list_key = None
                if (val.startswith('"') and val.endswith('"')) or (
                    val.startswith("'") and val.endswith("'")
                ):
                    val = val[1:-1]
                meta[key] = val

    body = "".join(lines[end_idx + 1 :])
    return meta, body


def extract_title(body: str, fallback: str) -> str:
    for line in body.splitlines():
        m = re.match(r"^#\s+(.+)$", line.strip())
        if m:
            return m.group(1).strip()
    return fallback


def extract_excerpt(body: str, max_len: int = 160) -> str:
    for line in body.splitlines():
        s = line.strip()
        if not s or s.startswith("#") or s.startswith("---") or s.startswith("![["):
            continue
        s = re.sub(r"^>\s*(\[![^\]]+\]\s*)?", "", s)
        s = re.sub(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]", lambda m: m.group(2) or m.group(1), s)
        s = re.sub(r"[`*_]", "", s).strip()
        if s:
            return (s[:max_len] + "…") if len(s) > max_len else s
    return ""


def extract_wikilinks(text: str) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for match in WIKILINK_RE.finditer(text):
        target = unicodedata.normalize("NFC", match.group(1).strip())
        if target and target not in seen:
            seen.add(target)
            ordered.append(target)
    return ordered


def load_state() -> dict[str, Any]:
    default = {"active_conversation_id": "", "jobs": []}
    if not STATE_FILE.is_file():
        return default
    try:
        obj = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        if isinstance(obj, dict):
            obj.setdefault("active_conversation_id", "")
            obj.setdefault("jobs", [])
            return obj
    except Exception:
        pass
    return default


def save_state_unlocked(state: dict[str, Any]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(DATA_DIR, 0o700)
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(STATE_FILE)


def mark_activity() -> float:
    global LAST_ACTIVITY_TS
    now = time.time()
    with STATE_LOCK:
        LAST_ACTIVITY_TS = now
    return now


def effective_last_activity(heartbeat_file: Path | None = None) -> float:
    hb = heartbeat_file if heartbeat_file is not None else HEARTBEAT_FILE
    with STATE_LOCK:
        ts = LAST_ACTIVITY_TS
    try:
        if hb.is_file():
            ts = max(ts, hb.stat().st_mtime)
    except OSError:
        pass
    return ts


def has_running_jobs() -> bool:
    with STATE_LOCK:
        return any(j.get("status") == "running" for j in JOBS.values())


def write_pid_file() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(DATA_DIR, 0o700)
    tmp = PID_FILE.with_suffix(".tmp")
    tmp.write_text(str(os.getpid()), encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(PID_FILE)


def remove_pid_file() -> None:
    try:
        if PID_FILE.is_file() and PID_FILE.read_text(encoding="utf-8").strip() == str(os.getpid()):
            PID_FILE.unlink(missing_ok=True)
    except OSError:
        pass


def idle_watchdog(server: ThreadingHTTPServer, stop_event: threading.Event) -> None:
    if IDLE_TIMEOUT_SEC <= 0:
        return
    while not stop_event.wait(15.0):
        if has_running_jobs():
            mark_activity()
            continue
        idle_for = time.time() - effective_last_activity()
        if idle_for >= IDLE_TIMEOUT_SEC:
            print(
                "[wasdelo brain OS] Idle timeout reached; shutting down cleanly.",
                file=sys.stderr,
                flush=True,
            )
            server.shutdown()
            return


def init_jobs_from_state() -> None:
    with STATE_LOCK:
        state = load_state()
        for job in state.get("jobs", [])[-30:]:
            if isinstance(job, dict) and job.get("id"):
                if job.get("status") == "running":
                    job["status"] = "interrupted"
                JOBS[job["id"]] = job


def persist_job(job: dict[str, Any]) -> None:
    with STATE_LOCK:
        JOBS[job["id"]] = dict(job)
        state = load_state()
        ordered = sorted(JOBS.values(), key=lambda x: x.get("started_ts", 0))[-30:]
        state["jobs"] = ordered
        save_state_unlocked(state)


def find_agentapi() -> str | None:
    for entry in (os.environ.get("PATH") or "").split(":"):
        if not entry:
            continue
        cand = Path(entry) / "agentapi"
        if cand.is_file() and os.access(cand, os.X_OK):
            return str(cand)
    fallback = Path.home() / ".gemini/antigravity/bin/agentapi"
    if fallback.is_file() and os.access(fallback, os.X_OK):
        return str(fallback)
    return None


def is_telegram_running() -> bool:
    try:
        res = subprocess.run(
            ["/usr/bin/pgrep", "-f", "telegram-second-brain/bot.pl"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=2,
        )
        return res.returncode == 0
    except Exception:
        return False


def transcript_path_for(conv_id: str) -> Path | None:
    if not conv_id:
        return None
    full = BRAIN_DIR / conv_id / ".system_generated/logs/transcript_full.jsonl"
    if full.is_file():
        return full
    compact = BRAIN_DIR / conv_id / ".system_generated/logs/transcript.jsonl"
    if compact.is_file():
        return compact
    return None


def get_max_step_index(conv_id: str) -> int:
    path = transcript_path_for(conv_id)
    if not path:
        return -1
    max_idx = -1
    try:
        with path.open("r", encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(obj, dict) and isinstance(obj.get("step_index"), int):
                    max_idx = max(max_idx, obj["step_index"])
    except OSError:
        pass
    return max_idx


def extract_latest_reply(path: Path, min_step_idx: int) -> tuple[str | None, int, int]:
    reply: str | None = None
    reply_idx = -1
    max_idx = -1
    try:
        with path.open("r", encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(obj, dict):
                    continue
                idx = obj.get("step_index")
                if isinstance(idx, int):
                    max_idx = max(max_idx, idx)
                if (
                    obj.get("type") == "PLANNER_RESPONSE"
                    and isinstance(idx, int)
                    and idx > min_step_idx
                    and obj.get("status") == "DONE"
                ):
                    tc = obj.get("tool_calls")
                    if isinstance(tc, list) and len(tc) > 0:
                        continue
                    content = obj.get("content")
                    if isinstance(content, str) and content.strip():
                        reply = content
                        reply_idx = idx
    except OSError:
        pass
    return reply, reply_idx, max_idx


def load_antigravity_env() -> dict[str, str]:
    env = os.environ.copy()
    try:
        if AGENT_ENV_FILE.is_file():
            raw = json.loads(AGENT_ENV_FILE.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for key in (
                    "ANTIGRAVITY_LS_ADDRESS",
                    "ANTIGRAVITY_CSRF_TOKEN",
                    "ANTIGRAVITY_PROJECT_ID",
                ):
                    val = raw.get(key)
                    if isinstance(val, str) and val.strip():
                        env[key] = val.strip()
    except Exception:
        pass
    return env


def get_conversation_run_state(conv_id: str) -> str | None:
    env = load_antigravity_env()
    ls_addr = env.get("ANTIGRAVITY_LS_ADDRESS", "")
    csrf = env.get("ANTIGRAVITY_CSRF_TOKEN", "")
    if not ls_addr or not csrf or not conv_id:
        return None
    url = f"http://{ls_addr}/product.v1.ConversationService/GetConversation"
    payload = json.dumps({"conversationId": conv_id}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Connect-Protocol-Version": "1",
            "x-antigravity-csrf-token": csrf,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=3) as resp:
            raw = resp.read().decode("utf-8", errors="ignore")
        obj = json.loads(raw)
        rs = (obj.get("conversation") or {}).get("state", {}).get("runState") or (
            obj.get("state") or {}
        ).get("runState")
        if isinstance(rs, str) and rs:
            return rs
        m = re.search(r'"runState"\s*:\s*"([^"]+)"', raw)
        return m.group(1) if m else None
    except Exception:
        return None


def dispatch_agent_job(prompt: str, label: str, kind: str) -> dict[str, Any]:
    job_id = str(uuid.uuid4())[:8]
    started_ts = time.time()
    job: dict[str, Any] = {
        "id": job_id,
        "kind": kind,
        "label": label,
        "status": "running",
        "started_at": now_iso(),
        "started_ts": started_ts,
        "finished_at": None,
        "elapsed": 0,
        "conversation_id": "",
        "reply": "",
        "error": "",
    }
    agentapi = find_agentapi()
    if not agentapi:
        job["status"] = "error"
        job["error"] = "agentapi non trovato nel sistema."
        job["finished_at"] = now_iso()
        persist_job(job)
        return job

    persist_job(job)

    def worker() -> None:
        env = load_antigravity_env()
        if not env.get("ANTIGRAVITY_LS_ADDRESS"):
            job["status"] = "error"
            job["error"] = (
                "Antigravity non risulta collegato a questo workspace: apri Antigravity sul Second Brain "
                "(oppure esegui /sync-moodle in chat) per usare le azioni AI."
            )
            job["finished_at"] = now_iso()
            job["elapsed"] = round(time.time() - started_ts, 1)
            persist_job(job)
            return

        conv_id = ""
        prev_step_idx = -1
        with STATE_LOCK:
            state = load_state()
            conv_id = state.get("active_conversation_id") or ""

        sent = False
        if conv_id:
            prev_step_idx = get_max_step_index(conv_id)
            res = subprocess.run(
                [agentapi, "send-message", "--as-user", conv_id, prompt],
                capture_output=True,
                text=True,
                env=env,
            )
            if res.returncode == 0:
                sent = True
            else:
                conv_id = ""

        if not sent:
            res = subprocess.run(
                [agentapi, "new-conversation", "--title=wasdelo brain OS", prompt],
                capture_output=True,
                text=True,
                env=env,
            )
            if res.returncode != 0:
                job["status"] = "error"
                job["error"] = f"agentapi fallito ({res.returncode}): {res.stderr.strip() or res.stdout.strip()}"
                job["finished_at"] = now_iso()
                job["elapsed"] = round(time.time() - started_ts, 1)
                persist_job(job)
                return
            out = f"{res.stdout}\n{res.stderr}"
            m = re.search(r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})", out, re.I)
            if not m:
                job["status"] = "error"
                job["error"] = f"Impossibile leggere conversationId: {out.strip()}"
                job["finished_at"] = now_iso()
                job["elapsed"] = round(time.time() - started_ts, 1)
                persist_job(job)
                return
            conv_id = m.group(1).lower()
            prev_step_idx = -1
            with STATE_LOCK:
                state = load_state()
                state["active_conversation_id"] = conv_id
                save_state_unlocked(state)

        job["conversation_id"] = conv_id
        persist_job(job)

        timeout_sec = 360
        last_seen_idx = -1
        stable_since = 0.0
        while (time.time() - started_ts) < timeout_sec:
            time.sleep(1.5)
            tpath = transcript_path_for(conv_id)
            reply, reply_idx, max_idx = (
                extract_latest_reply(tpath, prev_step_idx) if tpath else (None, -1, -1)
            )
            run_state = get_conversation_run_state(conv_id)
            elapsed = time.time() - started_ts
            job["elapsed"] = round(elapsed, 1)

            if reply and run_state and "IDLE" in run_state.upper() and elapsed >= 2:
                job["status"] = "done"
                job["reply"] = reply
                job["finished_at"] = now_iso()
                persist_job(job)
                return

            if (
                reply
                and reply_idx >= 0
                and reply_idx == max_idx
                and (not run_state or "RUNNING" not in run_state.upper())
            ):
                if reply_idx != last_seen_idx:
                    last_seen_idx = reply_idx
                    stable_since = time.time()
                elif (time.time() - stable_since) >= 2.0:
                    job["status"] = "done"
                    job["reply"] = reply
                    job["finished_at"] = now_iso()
                    persist_job(job)
                    return
            else:
                last_seen_idx = -1

            if run_state and "IDLE" in run_state.upper() and elapsed >= 8 and not reply:
                job["status"] = "done"
                job["reply"] = f"Operazione completata in Antigravity (sessione {conv_id})."
                job["finished_at"] = now_iso()
                persist_job(job)
                return

        job["status"] = "timeout"
        job["reply"] = (
            f"L'agente sta ancora lavorando sulla richiesta in Antigravity (sessione {conv_id})."
        )
        job["finished_at"] = now_iso()
        persist_job(job)

    threading.Thread(target=worker, daemon=True).start()
    return job


def _subprocess_clean_env() -> dict[str, str]:
    env = dict(os.environ)
    for k in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        v = env.get(k, "")
        if "127.0.0.1" in v or "localhost" in v.lower():
            env.pop(k, None)
    for k in (
        "SSL_CERT_FILE",
        "SSL_CERT_DIR",
        "CURL_CA_BUNDLE",
        "REQUESTS_CA_BUNDLE",
    ):
        v = env.get(k, "")
        if v and ("proxy_cert" in v or "exebox-cert" in v or not Path(v).exists()):
            env.pop(k, None)
    env["SECOND_BRAIN_VAULT"] = str(VAULT_ROOT)
    env["WASDELO_UI_DATA_DIR"] = str(DATA_DIR)
    return env


def run_native_job(label: str, kind: str, fn: Any) -> dict[str, Any]:
    job_id = str(uuid.uuid4())[:8]
    started_ts = time.time()
    job: dict[str, Any] = {
        "id": job_id,
        "kind": kind,
        "label": label,
        "status": "running",
        "started_at": now_iso(),
        "started_ts": started_ts,
        "finished_at": None,
        "elapsed": 0,
        "conversation_id": "",
        "reply": "",
        "error": "",
    }
    persist_job(job)

    def worker() -> None:
        try:
            res = fn() or {}
            job["elapsed"] = round(time.time() - started_ts, 1)
            job["finished_at"] = now_iso()
            if res.get("ok"):
                job["status"] = "done"
                job["reply"] = str(res.get("reply") or "Operazione completata.")
            else:
                job["status"] = "error"
                job["error"] = str(res.get("error") or "Errore durante l'esecuzione.")
                if res.get("needs_credentials"):
                    job["needs_credentials"] = True
        except Exception as exc:
            job["elapsed"] = round(time.time() - started_ts, 1)
            job["finished_at"] = now_iso()
            job["status"] = "error"
            job["error"] = str(exc)
        persist_job(job)

    threading.Thread(target=worker, daemon=True).start()
    return job


def scan_vault(vault_root: Path) -> dict[str, Any]:
    notes: list[dict[str, Any]] = []
    attachments: list[dict[str, Any]] = []
    stem_map: dict[str, str] = {}

    if not vault_root.is_dir():
        return {
            "notes": [],
            "attachments": [],
            "stem_map": {},
            "courses": [],
            "moodle_last_sync": "",
            "mail_last_sync": "",
        }

    for path in sorted(vault_root.rglob("*")):
        rel_obj = path.relative_to(vault_root)
        if any(part.startswith(".") for part in rel_obj.parts):
            continue
        if not path.is_file():
            continue

        rel = unicodedata.normalize("NFC", str(rel_obj))
        stat = path.stat()
        mtime = stat.st_mtime
        mtime_str = dt.datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M")
        ext = path.suffix.lower()

        if ext == ".md":
            raw = path.read_text(encoding="utf-8", errors="ignore")
            meta, body = parse_frontmatter(raw)
            title = extract_title(body, path.stem)
            excerpt = extract_excerpt(body)
            wikilinks = extract_wikilinks(raw)
            stem_nfc = unicodedata.normalize("NFC", path.stem)
            stem_map.setdefault(stem_nfc, rel)

            if rel.startswith("03 - Risorse/Fonti/Corso - "):
                category = "courses"
            elif rel.startswith("03 - Risorse/Fonti/Appunti a mano - "):
                category = "handwritten"
            elif rel.startswith("03 - Risorse/Fonti/Lezione "):
                category = "lessons"
            elif rel.startswith("03 - Risorse/Note Atomiche/"):
                category = "atomic"
            elif rel.startswith("01 - Progetti/") and path.name != "Indice Progetti.md":
                category = "projects"
            elif rel.startswith("00 - Inbox/"):
                category = "inbox"
            elif rel.startswith("05 - Daily/"):
                category = "daily"
            elif rel.startswith("02 - Aree/"):
                category = "areas"
            elif rel.startswith("03 - Risorse/Mail IED/"):
                category = "mail"
            elif rel.startswith("03 - Risorse/WhatsApp/"):
                category = "whatsapp"
            elif rel.startswith("03 - Risorse/Fonti/"):
                category = "sources"
            else:
                category = "system"

            notes.append(
                {
                    "type": "note",
                    "category": category,
                    "path": rel,
                    "name": path.name,
                    "stem": stem_nfc,
                    "title": title,
                    "excerpt": excerpt,
                    "meta": meta,
                    "tags": meta.get("tags", []) if isinstance(meta.get("tags"), list) else [],
                    "wikilinks": wikilinks,
                    "mtime": mtime,
                    "mtime_str": mtime_str,
                    "size": stat.st_size,
                }
            )
        else:
            name_nfc = unicodedata.normalize("NFC", path.name)
            if rel.startswith("99 - Sistema/Allegati/"):
                stem_map.setdefault(name_nfc, rel)
            else:
                stem_map.setdefault(name_nfc, rel)

            kind = "other"
            if ext == ".pdf":
                kind = "pdfs"
            elif ext in AUDIO_EXTS or rel.startswith("99 - Sistema/Allegati/Registrazioni/"):
                kind = "recordings"
            elif ext in IMAGE_EXTS:
                kind = "images"

            attachments.append(
                {
                    "type": "attachment",
                    "category": kind,
                    "path": rel,
                    "name": name_nfc,
                    "title": path.stem,
                    "ext": ext,
                    "folder": str(rel_obj.parent),
                    "mtime": mtime,
                    "mtime_str": mtime_str,
                    "size": stat.st_size,
                }
            )

    notes_by_stem = {n["stem"]: n for n in notes}
    pdfs_by_name = {a["name"]: a for a in attachments if a["category"] == "pdfs"}

    courses_summary: list[dict[str, Any]] = []
    for c in [n for n in notes if n["category"] == "courses"]:
        links = c["wikilinks"]
        linked_lessons = [
            {"title": notes_by_stem[l]["title"], "path": notes_by_stem[l]["path"]}
            for l in links
            if l in notes_by_stem and notes_by_stem[l]["category"] == "lessons"
        ]
        linked_handwritten = [
            {"title": notes_by_stem[l]["title"], "path": notes_by_stem[l]["path"]}
            for l in links
            if l in notes_by_stem and notes_by_stem[l]["category"] == "handwritten"
        ]
        linked_atomic = [
            {"title": notes_by_stem[l]["title"], "path": notes_by_stem[l]["path"]}
            for l in links
            if l in notes_by_stem and notes_by_stem[l]["category"] == "atomic"
        ]
        linked_pdfs = [
            {"title": pdfs_by_name[l]["name"], "path": pdfs_by_name[l]["path"]}
            for l in links
            if l in pdfs_by_name
        ]
        schema_pdf = next(
            (p for p in linked_pdfs if "schema" in p["title"].lower()), None
        )
        courses_summary.append(
            {
                "title": c["title"].replace("Corso — ", ""),
                "stem": c["stem"],
                "path": c["path"],
                "docente": c["meta"].get("docente_o_piattaforma", ""),
                "modulo": c["meta"].get("modulo", ""),
                "moodle_url": c["meta"].get("moodle_url", ""),
                "lessons": linked_lessons,
                "handwritten": linked_handwritten,
                "atomic": linked_atomic,
                "pdfs": linked_pdfs,
                "schema_pdf": schema_pdf,
            }
        )

    moodle_note = notes_by_stem.get("Sync Moodle IED")
    moodle_last_sync = (
        str(moodle_note["meta"].get("ultimo_sync", "")) if moodle_note else ""
    )
    mail_note = notes_by_stem.get("Sync Mail IED")
    mail_last_sync = (
        str(mail_note["meta"].get("ultimo_sync", "")) if mail_note else ""
    )

    return {
        "notes": notes,
        "attachments": attachments,
        "stem_map": stem_map,
        "courses": courses_summary,
        "moodle_last_sync": moodle_last_sync,
        "mail_last_sync": mail_last_sync,
    }


def maybe_convert_image(tmp_path: Path, clean_name: str) -> tuple[Path, str]:
    ext = Path(clean_name).suffix.lower()
    if ext not in CONVERT_IMG_EXTS or not SIPS_BIN.is_file():
        return tmp_path, clean_name
    stem = Path(clean_name).stem
    out_name = f"{stem}.jpg"
    out_path = tmp_path.with_name(f"{tmp_path.stem}_conv.jpg")
    res = subprocess.run(
        [str(SIPS_BIN), "-s", "format", "jpeg", "-s", "formatOptions", "90", str(tmp_path), "--out", str(out_path)],
        capture_output=True,
        text=True,
    )
    if res.returncode == 0 and out_path.is_file() and out_path.stat().st_size > 0:
        tmp_path.unlink(missing_ok=True)
        return out_path, out_name
    out_path.unlink(missing_ok=True)
    return tmp_path, clean_name


def maybe_transcode_audio(tmp_path: Path, clean_name: str) -> tuple[Path, str]:
    ext = Path(clean_name).suffix.lower()
    if ext == ".m4a" or not FFMPEG_BIN.is_file():
        return tmp_path, clean_name
    stem = Path(clean_name).stem
    out_name = f"{stem}.m4a"
    out_path = tmp_path.with_name(f"{tmp_path.stem}_conv.m4a")
    res = subprocess.run(
        [str(FFMPEG_BIN), "-y", "-i", str(tmp_path), "-c:a", "aac", "-b:a", "96k", "-ac", "1", str(out_path)],
        capture_output=True,
        text=True,
    )
    if res.returncode == 0 and out_path.is_file() and out_path.stat().st_size > 0:
        tmp_path.unlink(missing_ok=True)
        return out_path, out_name
    out_path.unlink(missing_ok=True)
    return tmp_path, clean_name


def create_inbox_capture_note(
    vault_root: Path,
    title: str,
    body_text: str,
    attachment_names: list[str] | None = None,
    source_tag: str = "fonte/web-ui",
) -> str:
    inbox_dir = vault_root / "00 - Inbox"
    inbox_dir.mkdir(parents=True, exist_ok=True)
    ts_prefix = dt.datetime.now().strftime("%Y-%m-%d_%H%M")
    slug = make_slug(title, "Cattura WebUI")
    note_path = unique_dest_path(inbox_dir, f"{ts_prefix} - {slug}.md")
    lines = [
        "---",
        "tipo: inbox",
        "stato: bozza",
        f"creato: {today_iso()}",
        "tags:",
        f"  - {source_tag}",
        "  - stato/da-distillare",
        "---",
        "",
        f"# {title}",
        "",
    ]
    if attachment_names:
        lines.append("## Allegati")
        for att in attachment_names:
            lines.append(f"- ![[{att}]]")
        lines.append("")
    lines.append("## Contenuto")
    lines.append(body_text.strip() if body_text.strip() else "*(cattura rapida da wasdelo brain OS)*")
    lines.append("")
    note_path.write_text("\n".join(lines), encoding="utf-8")
    return unicodedata.normalize("NFC", str(note_path.relative_to(vault_root)))


def save_or_append_daily(vault_root: Path, title: str, body_text: str) -> str:
    daily_dir = vault_root / "05 - Daily"
    daily_dir.mkdir(parents=True, exist_ok=True)
    day = today_iso()
    daily_path = daily_dir / f"{day}.md"
    entry = f"\n- **{title}** ({dt.datetime.now().strftime('%H:%M')}): {body_text.strip()}" if body_text.strip() else f"\n- **{title}** ({dt.datetime.now().strftime('%H:%M')})"

    if daily_path.is_file():
        existing = daily_path.read_text(encoding="utf-8")
        if "## 📝 Note e catture del giorno" in existing:
            updated = existing.rstrip() + entry + "\n"
        else:
            updated = existing.rstrip() + "\n\n## 📝 Note e catture del giorno" + entry + "\n"
        daily_path.write_text(updated, encoding="utf-8")
    else:
        content = "\n".join(
            [
                "---",
                "tipo: daily",
                f"data: {day}",
                "tags:",
                "  - daily",
                "---",
                "",
                f"# Daily — {day}",
                "",
                "## 🎯 Priorità di oggi",
                "- [ ] ",
                "",
                "## 📝 Note e catture del giorno",
                entry.lstrip("\n"),
                "",
            ]
        )
        daily_path.write_text(content, encoding="utf-8")
    return unicodedata.normalize("NFC", str(daily_path.relative_to(vault_root)))


def build_overview_payload(vault_root: Path) -> dict[str, Any]:
    index = scan_vault(vault_root)
    notes = index["notes"]
    atts = index["attachments"]

    counts = {
        "courses": len(index["courses"]),
        "lessons": sum(1 for n in notes if n["category"] == "lessons"),
        "handwritten": sum(1 for n in notes if n["category"] == "handwritten"),
        "atomic": sum(1 for n in notes if n["category"] == "atomic"),
        "mail": sum(1 for n in notes if n["category"] == "mail"),
        "whatsapp": sum(1 for n in notes if n["category"] == "whatsapp"),
        "projects": sum(1 for n in notes if n["category"] == "projects"),
        "inbox": sum(1 for n in notes if n["category"] == "inbox"),
        "daily": sum(1 for n in notes if n["category"] == "daily"),
        "pdfs": sum(1 for a in atts if a["category"] == "pdfs"),
        "recordings": sum(1 for a in atts if a["category"] == "recordings"),
    }

    recent_notes = sorted(notes, key=lambda n: n["mtime"], reverse=True)[:12]
    recent_atts = sorted(atts, key=lambda a: a["mtime"], reverse=True)[:8]
    projects = [
        {
            "title": n["title"],
            "path": n["path"],
            "excerpt": n["excerpt"],
            "scadenza": n["meta"].get("scadenza", ""),
            "stato": n["meta"].get("stato", ""),
            "mtime_str": n["mtime_str"],
        }
        for n in notes
        if n["category"] == "projects"
    ]

    with STATE_LOCK:
        jobs = sorted(JOBS.values(), key=lambda x: x.get("started_ts", 0), reverse=True)[:15]

    today = today_iso()
    review_due_cnt = 0
    for n in notes:
        if n["category"] == "atomic":
            nxt = str(n["meta"].get("prossimo_ripasso") or "").strip()
            if not nxt or nxt <= today:
                review_due_cnt += 1
    counts["review_due"] = review_due_cnt

    return {
        "brand": "wasdelo brain OS",
        "vault_root": str(vault_root),
        "today": today_iso(),
        "counts": counts,
        "courses": index["courses"],
        "projects": projects,
        "recent_notes": [
            {
                "title": n["title"],
                "path": n["path"],
                "category": n["category"],
                "excerpt": n["excerpt"],
                "mtime_str": n["mtime_str"],
            }
            for n in recent_notes
        ],
        "recent_attachments": [
            {
                "title": a["name"],
                "path": a["path"],
                "category": a["category"],
                "mtime_str": a["mtime_str"],
                "size": a["size"],
            }
            for a in recent_atts
        ],
        "moodle_last_sync": index["moodle_last_sync"],
        "mail_last_sync": index["mail_last_sync"],
        "github": build_github_summary(vault_root),
        "system": {
            "ai_connected": bool(find_agentapi()),
            "telegram_running": is_telegram_running(),
            "whatsapp": get_whatsapp_quick_status(vault_root),
            "ffmpeg_available": FFMPEG_BIN.is_file(),
            "sips_available": SIPS_BIN.is_file(),
        },
        "jobs": jobs,
    }


def append_knowledge_log(vault_root: Path, kind: str, title: str, detail: str) -> None:
    log_path = vault_root / "99 - Sistema/Log Conoscenza.md"
    if not log_path.is_file():
        return
    try:
        existing = log_path.read_text(encoding="utf-8")
        entry = f"\n## [{today_iso()}] {kind} | {title}\n- {detail.strip()}\n"
        log_path.write_text(existing.rstrip() + "\n" + entry, encoding="utf-8")
    except OSError:
        pass


def parse_atomic_sections(body: str) -> tuple[str, str, str]:
    one_liner = ""
    m_one = re.search(r">\s*\*\*In una frase:\*\*\s*(.+)", body)
    if m_one:
        one_liner = m_one.group(1).strip()

    def get_section(heading: str) -> str:
        pat = re.compile(rf"^##\s+{re.escape(heading)}\s*$([\s\S]*?)(?=^##\s+|\Z)", re.MULTILINE)
        m = pat.search(body)
        if not m:
            return ""
        txt = m.group(1).strip()
        txt = re.sub(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]", lambda x: x.group(2) or x.group(1), txt)
        return txt[:2200]

    return one_liner, get_section("Spiegazione"), get_section("Esempio")


def infer_course_label(meta: dict[str, Any], raw: str) -> str:
    hay = f"{meta.get('fonte', '')} {' '.join(meta.get('tags', []))} {raw[:600]}".lower()
    if "bastianetto" in hay or "storia-comunicazione" in hay or "notizia e comunicato" in hay:
        return "Storia Com. Sociale (Bastianetto)"
    if "salvini" in hay or "diritto" in hay or "cost." in hay or "oblio" in hay or "dsa" in hay:
        return "Diritto Informazione (Salvini)"
    if "loreto" in hay or "metodologia-progettuale" in hay or "brand" in hay:
        return "Metodologia Progettuale (Di Loreto)"
    if "tartaglia" in hay or "marketing-culturale" in hay or "tektolog" in hay or "abduzione" in hay or "egemonia" in hay or "borg" in hay or "bogdanov" in hay or "bourdieu" in hay or "biopolit" in hay:
        return "Marketing Culturale (Tartaglia)"
    return "Sistema & Metodo"


def build_review_payload(vault_root: Path) -> dict[str, Any]:
    today = today_iso()
    atomic_dir = vault_root / "03 - Risorse/Note Atomiche"
    cards: list[dict[str, Any]] = []
    if atomic_dir.is_dir():
        for path in sorted(atomic_dir.glob("*.md")):
            rel = unicodedata.normalize("NFC", str(path.relative_to(vault_root)))
            raw = path.read_text(encoding="utf-8", errors="ignore")
            meta, body = parse_frontmatter(raw)
            title = extract_title(body, path.stem)
            one_liner, explanation, example = parse_atomic_sections(body)
            last_rev = str(meta.get("ultima_revisione") or "").strip()
            next_rev = str(meta.get("prossimo_ripasso") or "").strip()
            try:
                interval = int(meta.get("intervallo_giorni") or 1)
            except (ValueError, TypeError):
                interval = 1
            try:
                mastery = int(meta.get("padronanza") or 0)
            except (ValueError, TypeError):
                mastery = 0
            due = not next_rev or next_rev <= today
            cards.append(
                {
                    "path": rel,
                    "title": title,
                    "course": infer_course_label(meta, raw),
                    "one_liner": one_liner,
                    "explanation": explanation,
                    "example": example,
                    "tags": meta.get("tags") if isinstance(meta.get("tags"), list) else [],
                    "ultima_revisione": last_rev,
                    "prossimo_ripasso": next_rev or today,
                    "intervallo_giorni": interval,
                    "padronanza": mastery,
                    "due": due,
                }
            )
    cards.sort(key=lambda c: (not c["due"], c["padronanza"], c["prossimo_ripasso"], c["title"]))
    due_count = sum(1 for c in cards if c["due"])
    avg_mastery = round(sum(c["padronanza"] for c in cards) / len(cards), 1) if cards else 0.0
    return {
        "today": today,
        "total": len(cards),
        "due_count": due_count,
        "avg_mastery": avg_mastery,
        "cards": cards,
    }


def update_atomic_srs_fields(note_path: Path, rating: str) -> dict[str, Any]:
    raw = note_path.read_text(encoding="utf-8")
    meta, _ = parse_frontmatter(raw)
    try:
        old_interval = int(meta.get("intervallo_giorni") or 1)
    except (ValueError, TypeError):
        old_interval = 1
    try:
        old_mastery = int(meta.get("padronanza") or 0)
    except (ValueError, TypeError):
        old_mastery = 0

    if rating == "again":
        new_interval, new_mastery = 1, max(0, old_mastery - 1)
    elif rating == "hard":
        new_interval, new_mastery = max(2, round(old_interval * 1.3)), min(5, max(1, old_mastery))
    elif rating == "easy":
        new_interval, new_mastery = max(6, round(old_interval * 2.8)), min(5, max(3, old_mastery + 2))
    else:
        new_interval, new_mastery = max(3, round(old_interval * 2.0)), min(5, old_mastery + 1)

    today = dt.date.today()
    today_s = today.strftime("%Y-%m-%d")
    next_s = (today + dt.timedelta(days=new_interval)).strftime("%Y-%m-%d")

    lines = raw.splitlines(keepends=True)
    end_idx = next((i for i in range(1, len(lines)) if lines[i].strip() in ("---", "...")), None)
    if end_idx is None:
        raise ValueError("Frontmatter YAML mancante nella nota atomica")

    nl = "\r\n" if lines[0].endswith("\r\n") else "\n"
    updates = {
        "ultima_revisione": today_s,
        "prossimo_ripasso": next_s,
        "intervallo_giorni": str(new_interval),
        "padronanza": str(new_mastery),
    }
    seen_keys: set[str] = set()
    new_fm: list[str] = []
    for line in lines[1:end_idx]:
        matched = False
        for k, v in updates.items():
            if re.match(rf"^{k}\s*:", line):
                new_fm.append(f"{k}: {v}{nl}")
                seen_keys.add(k)
                matched = True
                break
        if not matched:
            new_fm.append(line)

    missing = [f"{k}: {v}{nl}" for k, v in updates.items() if k not in seen_keys]
    if missing:
        tag_idx = next((i for i, l in enumerate(new_fm) if l.startswith("tags:")), len(new_fm))
        new_fm = new_fm[:tag_idx] + missing + new_fm[tag_idx:]

    note_path.write_text("".join([lines[0], *new_fm, *lines[end_idx:]]), encoding="utf-8")
    return {
        "ultima_revisione": today_s,
        "prossimo_ripasso": next_s,
        "intervallo_giorni": new_interval,
        "padronanza": new_mastery,
    }


COURSE_GRAPH_PALETTE = [
    "#6366f1",
    "#ec4899",
    "#06b6d4",
    "#f59e0b",
    "#10b981",
    "#a855f7",
]
COURSE_OWNED_CATEGORIES = {"lessons", "handwritten", "sources", "atomic"}


def _course_cluster_id(stem: str) -> str:
    ascii_stem = unicodedata.normalize("NFKD", stem).encode("ascii", "ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_stem).strip("-")
    return slug or "corso"


def _short_course_label(title: str) -> str:
    clean = re.sub(r"^Corso\s*[—-]\s*", "", (title or "").strip()).strip()
    if len(clean) <= 28:
        return clean or "Corso"
    words = clean.split()
    acc: list[str] = []
    for w in words:
        cand = " ".join(acc + [w])
        if len(cand) > 26 and acc:
            break
        acc.append(w)
    return " ".join(acc) + "…"


def _safe_int(val: Any, default: int = 0) -> int:
    if isinstance(val, int) and not isinstance(val, bool):
        return val
    s = str(val or "").strip()
    try:
        return int(s)
    except ValueError:
        return default


def build_graph_payload(vault_root: Path) -> dict[str, Any]:
    index = scan_vault(vault_root)
    stem_map = index["stem_map"]
    valid_notes = [
        n
        for n in index["notes"]
        if not n["path"].startswith("99 - Sistema/Template/")
    ]
    note_by_path = {n["path"]: n for n in valid_notes}
    valid_paths = set(note_by_path.keys())

    # 1. Build dynamic course clusters from Corso - *.md hubs
    course_notes = sorted(
        [n for n in valid_notes if n["category"] == "courses"],
        key=lambda x: x["title"].lower(),
    )
    clusters: list[dict[str, Any]] = []
    course_meta_by_id: dict[str, dict[str, Any]] = {}
    path_courses: dict[str, list[str]] = {p: [] for p in valid_paths}

    def _add_course(p: str, cid: str) -> None:
        if cid and cid not in path_courses[p]:
            path_courses[p].append(cid)

    for idx_c, cn in enumerate(course_notes):
        cid = _course_cluster_id(cn["stem"])
        full_label = re.sub(r"^Corso\s*[—-]\s*", "", cn["title"]).strip() or cn["title"]
        color = COURSE_GRAPH_PALETTE[idx_c % len(COURSE_GRAPH_PALETTE)]
        c_info = {
            "id": cid,
            "label": full_label,
            "short_label": _short_course_label(cn["title"]),
            "color": color,
            "course_path": cn["path"],
        }
        clusters.append(c_info)
        course_meta_by_id[cid] = c_info
        _add_course(cn["path"], cid)

        # 1-hop from course hub to its owned lessons/handwritten/sources/atomic/projects
        for target_stem in cn["wikilinks"]:
            tgt = stem_map.get(target_stem)
            if tgt and tgt in valid_paths:
                tgt_cat = note_by_path[tgt]["category"]
                if tgt_cat in COURSE_OWNED_CATEGORIES or tgt_cat == "projects":
                    _add_course(tgt, cid)

    # 2. Reverse link & meta["fonte"] propagation (course -> lessons/handwritten -> atomic)
    for n in valid_notes:
        p = n["path"]
        cat = n["category"]
        if cat in COURSE_OWNED_CATEGORIES or cat == "projects":
            for target_stem in n["wikilinks"]:
                tgt = stem_map.get(target_stem)
                if tgt and tgt in valid_paths and note_by_path[tgt]["category"] == "courses":
                    for cid in path_courses[tgt]:
                        _add_course(p, cid)
            meta = n["meta"]
            fonte_raw = str(meta.get("fonte") or "")
            if fonte_raw:
                for fs in extract_wikilinks(fonte_raw):
                    ftgt = stem_map.get(fs)
                    if ftgt and ftgt in valid_paths:
                        for cid in path_courses.get(ftgt, []):
                            _add_course(p, cid)
            corso_raw = str(meta.get("corso") or "")
            if corso_raw:
                for cs in extract_wikilinks(corso_raw):
                    ctgt = stem_map.get(cs)
                    if ctgt and ctgt in valid_paths:
                        for cid in path_courses.get(ctgt, []):
                            _add_course(p, cid)

    # 3. Propagate from lessons/handwritten/sources to atomic notes they link to
    for n in valid_notes:
        if n["category"] in ("lessons", "handwritten", "sources"):
            src_courses = path_courses.get(n["path"], [])
            if not src_courses:
                continue
            for target_stem in n["wikilinks"]:
                tgt = stem_map.get(target_stem)
                if tgt and tgt in valid_paths and note_by_path[tgt]["category"] == "atomic":
                    for cid in src_courses:
                        _add_course(tgt, cid)

    # 4. Edges & degree
    edge_set: set[tuple[str, str]] = set()
    degree: dict[str, int] = {p: 0 for p in valid_paths}
    for n in valid_notes:
        src = n["path"]
        for target_stem in n["wikilinks"]:
            tgt = stem_map.get(target_stem)
            if tgt and tgt in valid_paths and tgt != src:
                pair = tuple(sorted((src, tgt)))
                if pair not in edge_set:
                    edge_set.add(pair)
                    degree[src] = degree.get(src, 0) + 1
                    degree[tgt] = degree.get(tgt, 0) + 1

    today = today_iso()
    primary_course: dict[str, str] = {}
    is_noise_map: dict[str, bool] = {}
    for p in valid_paths:
        cat = note_by_path[p]["category"]
        noise = cat in ("mail", "system", "whatsapp")
        is_noise_map[p] = noise
        c_list = [] if noise else path_courses.get(p, [])
        primary_course[p] = c_list[0] if c_list else "trasversale"

    edges: list[dict[str, Any]] = []
    bridge_by_edge: set[str] = set()
    cross_course_edges = 0
    for a, b in sorted(edge_set):
        ca = primary_course.get(a, "trasversale")
        cb = primary_course.get(b, "trasversale")
        cross = (
            ca != "trasversale"
            and cb != "trasversale"
            and ca != cb
            and not is_noise_map[a]
            and not is_noise_map[b]
        )
        if cross:
            cross_course_edges += 1
            bridge_by_edge.add(a)
            bridge_by_edge.add(b)
        edges.append({"source": a, "target": b, "cross_course": cross})

    nodes: list[dict[str, Any]] = []
    mail_nodes = 0
    system_nodes = 0
    bridge_nodes = 0
    for n in valid_notes:
        p = n["path"]
        cat = n["category"]
        noise = is_noise_map[p]
        if cat == "mail":
            mail_nodes += 1
        elif cat in ("system", "whatsapp"):
            system_nodes += 1
        c_list = [] if noise else path_courses.get(p, [])
        cid = primary_course[p]
        c_label = (
            "Sistema / Mail"
            if noise
            else course_meta_by_id[cid]["short_label"]
            if cid in course_meta_by_id
            else "Trasversale"
        )
        is_bridge = (not noise) and (len(c_list) >= 2 or p in bridge_by_edge)
        if is_bridge:
            bridge_nodes += 1

        meta = n["meta"]
        if cat == "atomic":
            pad = max(0, _safe_int(meta.get("padronanza"), 0))
            pross = str(meta.get("prossimo_ripasso") or "").strip()
            due = (not pross) or (pross <= today)
        else:
            pad = None
            pross = ""
            due = False

        nodes.append(
            {
                "id": p,
                "stem": n["stem"],
                "label": n["title"],
                "path": p,
                "category": cat,
                "is_noise": noise,
                "degree": degree.get(p, 0),
                "tags": n["tags"],
                "excerpt": n["excerpt"],
                "course_id": cid,
                "course_label": c_label,
                "courses": c_list,
                "is_bridge": is_bridge,
                "stato": str(meta.get("stato") or ""),
                "padronanza": pad,
                "prossimo_ripasso": pross,
                "due": due,
            }
        )

    # Count nodes per cluster (knowledge only)
    for c_info in clusters:
        cid = c_info["id"]
        c_info["node_count"] = sum(
            1 for nd in nodes if not nd["is_noise"] and nd["course_id"] == cid
        )

    return {
        "nodes": nodes,
        "edges": edges,
        "clusters": clusters,
        "stats": {
            "total_nodes": len(nodes),
            "knowledge_nodes": len(nodes) - mail_nodes - system_nodes,
            "mail_nodes": mail_nodes,
            "system_nodes": system_nodes,
            "total_edges": len(edges),
            "cross_course_edges": cross_course_edges,
            "bridge_nodes": bridge_nodes,
        },
    }


def _append_wikilink_to_note(note_path: Path, target_stem: str) -> bool:
    raw = note_path.read_text(encoding="utf-8", errors="ignore")
    norm_stem = unicodedata.normalize("NFC", target_stem).strip()
    if not norm_stem:
        return False
    if norm_stem in extract_wikilinks(raw):
        return False

    link_line = f"- [[{norm_stem}]]"
    heading_re = re.compile(r"^##\s+(?:🔗\s*)?Collegamenti\b[^\n]*$", re.IGNORECASE | re.MULTILINE)
    m = heading_re.search(raw)
    if m:
        sec_start = m.end()
        tail = raw[sec_start:]
        next_sec = re.search(r"^(?:##\s+|---\s*$)", tail, re.MULTILINE)
        insert_at = sec_start + (next_sec.start() if next_sec else len(tail))
        before = raw[:insert_at].rstrip("\r\n")
        after = raw[insert_at:].lstrip("\r\n")
        updated = f"{before}\n{link_line}\n" + (f"\n{after}" if after else "")
    else:
        updated = raw.rstrip("\r\n") + f"\n\n## 🔗 Collegamenti\n{link_line}\n"

    tmp = note_path.with_suffix(".md.tmp")
    tmp.write_text(updated, encoding="utf-8")
    tmp.replace(note_path)
    return True


def add_bidirectional_wikilink(
    vault_root: Path, source_rel: str, target_rel: str
) -> dict[str, Any]:
    src_rel = unicodedata.normalize("NFC", (source_rel or "").strip())
    tgt_rel = unicodedata.normalize("NFC", (target_rel or "").strip())
    if not src_rel or not tgt_rel or src_rel == tgt_rel:
        raise ValueError("Seleziona due note diverse da collegare")

    for r in (src_rel, tgt_rel):
        if r.startswith("99 - Sistema/Template/") or r.startswith("03 - Risorse/Mail IED/"):
            raise ValueError("Non è possibile collegare template o email importate")

    src_path = safe_vault_path(vault_root, src_rel)
    tgt_path = safe_vault_path(vault_root, tgt_rel)
    if (
        not src_path
        or not tgt_path
        or not src_path.is_file()
        or not tgt_path.is_file()
        or src_path.suffix.lower() != ".md"
        or tgt_path.suffix.lower() != ".md"
    ):
        raise ValueError("Una delle due note non è valida o non esiste")

    src_stem = unicodedata.normalize("NFC", src_path.stem)
    tgt_stem = unicodedata.normalize("NFC", tgt_path.stem)

    added_fwd = _append_wikilink_to_note(src_path, tgt_stem)
    added_bwd = _append_wikilink_to_note(tgt_path, src_stem)
    if added_fwd or added_bwd:
        append_knowledge_log(
            vault_root,
            "graph-link",
            f"[[{src_stem}]] ↔ [[{tgt_stem}]]",
            "Collegamento bidirezionale creato dal Grafo dei Concetti.",
        )

    return {
        "ok": True,
        "source_path": src_rel,
        "target_path": tgt_rel,
        "source_stem": src_stem,
        "target_stem": tgt_stem,
        "added_forward": added_fwd,
        "added_backward": added_bwd,
        "already_linked": not (added_fwd or added_bwd),
        "graph": build_graph_payload(vault_root),
    }


def run_vault_lint(vault_root: Path) -> dict[str, Any]:
    lint_script = vault_root / ".agents/skills/lint-vault/scripts/lint_vault.py"
    if not lint_script.is_file():
        return {"error": "Script lint_vault.py non trovato", "health_score": 0, "summary": {}}
    spec = importlib.util.spec_from_file_location("wbo_lint_vault", str(lint_script))
    if spec is None or spec.loader is None:
        return {"error": "Impossibile caricare lint_vault.py", "health_score": 0, "summary": {}}
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.lint_vault(vault_root)


_WA_MODULE_CACHE: Any = None
_WA_MODULE_LOCK = threading.Lock()
_MOODLE_MODULE_CACHE: Any = None
_MOODLE_MODULE_LOCK = threading.Lock()
_SCHEMA_MODULE_CACHE: Any = None
_SCHEMA_MODULE_LOCK = threading.Lock()


def load_schema_module(vault_root: Path) -> Any:
    global _SCHEMA_MODULE_CACHE
    with _SCHEMA_MODULE_LOCK:
        if _SCHEMA_MODULE_CACHE is not None:
            return _SCHEMA_MODULE_CACHE
        schema_script = vault_root / ".agents/brain-os/generate_course_schemas.py"
        if not schema_script.is_file():
            raise FileNotFoundError("Script generate_course_schemas.py non trovato")
        spec = importlib.util.spec_from_file_location("wbo_generate_course_schemas", str(schema_script))
        if spec is None or spec.loader is None:
            raise RuntimeError("Impossibile caricare generate_course_schemas.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _SCHEMA_MODULE_CACHE = mod
        return mod


def load_moodle_module(vault_root: Path) -> Any:
    global _MOODLE_MODULE_CACHE
    with _MOODLE_MODULE_LOCK:
        if _MOODLE_MODULE_CACHE is not None:
            return _MOODLE_MODULE_CACHE
        moodle_script = vault_root / ".agents/skills/sync-moodle/scripts/sync_moodle_ied.py"
        if not moodle_script.is_file():
            raise FileNotFoundError("Script sync_moodle_ied.py non trovato")
        spec = importlib.util.spec_from_file_location("wbo_sync_moodle", str(moodle_script))
        if spec is None or spec.loader is None:
            raise RuntimeError("Impossibile caricare sync_moodle_ied.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _MOODLE_MODULE_CACHE = mod
        return mod


def load_whatsapp_module(vault_root: Path) -> Any:
    global _WA_MODULE_CACHE
    with _WA_MODULE_LOCK:
        if _WA_MODULE_CACHE is not None:
            return _WA_MODULE_CACHE
        wa_script = vault_root / ".agents/skills/sync-whatsapp/scripts/sync_whatsapp.py"
        if not wa_script.is_file():
            raise FileNotFoundError("Script sync_whatsapp.py non trovato")
        spec = importlib.util.spec_from_file_location("wbo_sync_whatsapp", str(wa_script))
        if spec is None or spec.loader is None:
            raise RuntimeError("Impossibile caricare sync_whatsapp.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _WA_MODULE_CACHE = mod
        return mod


def get_whatsapp_quick_status(vault_root: Path) -> dict[str, Any]:
    try:
        mod = load_whatsapp_module(vault_root)
        cfg = mod.load_config(vault_root, bootstrap_docker=False)
        st = mod.get_session_status(cfg)
        if st.get("session_status") == "UNAUTHORIZED":
            cfg = mod.load_config(vault_root, bootstrap_docker=True)
            st = mod.get_session_status(cfg)
        return {
            "reachable": bool(st.get("waha_reachable")),
            "status": str(st.get("session_status") or "OFFLINE"),
        }
    except Exception:
        return {"reachable": False, "status": "OFFLINE"}


def build_whatsapp_status_payload(vault_root: Path) -> dict[str, Any]:
    mod = load_whatsapp_module(vault_root)
    cfg = mod.load_config(vault_root, bootstrap_docker=True)
    status = mod.get_session_status(cfg)

    reg_path = vault_root / "99 - Sistema/Sync WhatsApp.md"
    last_sync = ""
    total_imported = 0
    total_ignored = 0
    if reg_path.is_file():
        meta, _ = parse_frontmatter(reg_path.read_text(encoding="utf-8", errors="ignore"))
        last_sync = str(meta.get("ultimo_sync") or "")
        total_imported = _safe_int(meta.get("totale_importati"), 0)
        total_ignored = _safe_int(meta.get("totale_ignorati"), 0)

    index = scan_vault(vault_root)
    wa_notes = sorted(
        [n for n in index["notes"] if n["category"] == "whatsapp"],
        key=lambda x: (str(x["meta"].get("data") or ""), x["mtime"]),
        reverse=True,
    )
    notes_list = [
        {
            "title": n["title"],
            "path": n["path"],
            "gruppo": str(n["meta"].get("gruppo") or ""),
            "data": str(n["meta"].get("data") or ""),
            "messaggi_salvati": _safe_int(n["meta"].get("messaggi_salvati"), 0),
            "excerpt": n["excerpt"],
            "mtime_str": n["mtime_str"],
        }
        for n in wa_notes[:80]
    ]

    return {
        "waha_reachable": status["waha_reachable"],
        "session_status": status["session_status"],
        "me": status.get("me"),
        "error": status.get("error", ""),
        "monitored_groups": cfg.get("monitored_groups", []),
        "ignore_noise": bool(cfg.get("ignore_noise", False)),
        "full_sync": True,
        "last_sync": last_sync,
        "total_imported": total_imported,
        "total_ignored": total_ignored,
        "notes": notes_list,
    }


def save_structured_vault_note(
    vault_root: Path,
    title: str,
    body_text: str,
    target_kind: str = "fonti",
    source_tag: str = "fonte/ricerca",
) -> str:
    clean_title = (title or "").strip() or f"Nota AI {dt.datetime.now().strftime('%d-%m %H%M')}"
    slug = make_slug(clean_title, "Nota AI")
    if target_kind == "atomic":
        dest_dir = vault_root / "03 - Risorse/Note Atomiche"
        note_path = unique_dest_path(dest_dir, f"{slug}.md")
        content = "\n".join(
            [
                "---",
                "tipo: atomica",
                "stato: bozza",
                'area: "[[MOC - Informatica e AI]]"',
                'fonte: "[[wasdelo brain OS]]"',
                f"creato: {today_iso()}",
                'ultima_revisione: ""',
                f"prossimo_ripasso: {today_iso()}",
                "intervallo_giorni: 1",
                "padronanza: 0",
                "tags:",
                "  - stato/bozza",
                f"  - {source_tag}",
                "---",
                "",
                f"# {clean_title}",
                "",
                body_text.strip(),
                "",
                "## 🔗 Collegamenti",
                "- **Contesto / MOC:** [[MOC - Informatica e AI]]",
                "- **Origine:** [[wasdelo brain OS]]",
                "",
            ]
        )
    elif target_kind == "inbox":
        return create_inbox_capture_note(
            vault_root, title=clean_title, body_text=body_text, source_tag=source_tag
        )
    else:
        dest_dir = vault_root / "03 - Risorse/Fonti"
        note_path = unique_dest_path(dest_dir, f"{slug}.md")
        content = "\n".join(
            [
                "---",
                "tipo: fonte",
                "stato: in-corso",
                'area: "[[MOC - Informatica e AI]]"',
                f"creato: {today_iso()}",
                "tags:",
                f"  - {source_tag}",
                "  - stato/da-distillare",
                "---",
                "",
                f"# {clean_title}",
                "",
                body_text.strip(),
                "",
                "## 🔗 Collegamenti",
                "- Area: [[MOC - Informatica e AI]]",
                "- Origine: [[wasdelo brain OS]]",
                "",
            ]
        )
    dest_dir.mkdir(parents=True, exist_ok=True)
    note_path.write_text(content, encoding="utf-8")
    return unicodedata.normalize("NFC", str(note_path.relative_to(vault_root)))


def fetch_url_title(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    fallback = parsed.netloc or "Fonte Web"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (wasdelo-brain-os/1.0)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if "html" not in ctype and "text" not in ctype:
                return Path(parsed.path).name or fallback
            chunk = resp.read(65536).decode("utf-8", errors="ignore")
        m = re.search(r"<title[^>]*>([\s\S]*?)</title>", chunk, re.I)
        if m:
            title = re.sub(r"\s+", " ", html.unescape(m.group(1))).strip()
            if title:
                return title[:120]
    except Exception:
        pass
    return fallback


def _git_env(env_extra: dict[str, str] | None = None) -> dict[str, str]:
    env = dict(os.environ)
    for k in ("RPC_PROXY_DEST_OVERRIDE", "RPC_PROXY_HEADER_AS_EXTENSION"):
        env.pop(k, None)
    for k in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        v = env.get(k, "")
        if "127.0.0.1" in v or "localhost" in v.lower():
            env.pop(k, None)
    for k in (
        "SSL_CERT_FILE",
        "SSL_CERT_DIR",
        "CURL_CA_BUNDLE",
        "GIT_SSL_CAINFO",
        "GIT_SSL_CAPATH",
        "REQUESTS_CA_BUNDLE",
        "NODE_EXTRA_CA_CERTS",
        "AWS_CA_BUNDLE",
        "PIP_CERT",
        "GRPC_DEFAULT_SSL_ROOTS_FILE_PATH",
        "npm_config_cafile",
    ):
        v = env.get(k, "")
        if v and (
            "proxy_cert" in v
            or "exebox-cert" in v
            or "/var/folders/" in v
            or "/tmp/" in v
            or not Path(v).exists()
        ):
            env.pop(k, None)
    env["GIT_TERMINAL_PROMPT"] = "0"
    path_parts = env.get("PATH", "").split(":") if env.get("PATH") else []
    for req_dir in ("/usr/bin", "/usr/local/bin", "/opt/homebrew/bin"):
        if req_dir not in path_parts:
            path_parts.append(req_dir)
    env["PATH"] = ":".join(path_parts)
    if env_extra:
        env.update(env_extra)
    return env


def run_git(
    vault_root: Path,
    args: list[str],
    input_text: str | None = None,
    env_extra: dict[str, str] | None = None,
    timeout: int = 30,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(vault_root),
        input=input_text,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        env=_git_env(env_extra),
        timeout=timeout,
    )


def _scrub_secrets(text: str) -> str:
    return re.sub(r"(ghp_|github_pat_)[A-Za-z0-9_]+", "[REDACTED]", text or "")


def _clean_github_remote(raw_url: str) -> tuple[str, str]:
    url = (raw_url or "").strip()
    if not url:
        return "", ""
    m_ssh = re.match(r"^git@github\.com:([^/]+/[^/]+?)(?:\.git)?$", url)
    if m_ssh:
        slug = m_ssh.group(1)
        return f"https://github.com/{slug}", slug
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme in ("http", "https") and host:
        path = parsed.path.lstrip("/")
        if path.endswith(".git"):
            path = path[:-4]
        return f"https://{host}/{path}", path
    return "", ""


def _parse_status_z(raw_z: str) -> list[dict[str, str]]:
    if not raw_z:
        return []
    tokens = raw_z.split("\x00")
    changes: list[dict[str, str]] = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        i += 1
        if len(tok) < 4:
            continue
        xy = tok[:2]
        rel = unicodedata.normalize("NFC", tok[3:])
        if "R" in xy or "C" in xy:
            if i < len(tokens):
                i += 1
        if xy == "??" or "A" in xy:
            label = "Nuovo"
        elif "D" in xy:
            label = "Rimosso"
        elif "R" in xy:
            label = "Rinominato"
        else:
            label = "Modificato"
        changes.append({"code": xy, "label": label, "path": rel})
    return changes


def _parse_shortstat_line(line: str) -> str:
    s = line.strip()
    if not s:
        return ""
    files_m = re.search(r"(\d+)\s+files?\s+changed", s)
    ins_m = re.search(r"(\d+)\s+insertions?\(\+\)", s)
    del_m = re.search(r"(\d+)\s+deletions?\(-\)", s)
    parts: list[str] = []
    if files_m:
        parts.append(f"{files_m.group(1)} file")
    if ins_m:
        parts.append(f"+{ins_m.group(1)}")
    if del_m:
        parts.append(f"-{del_m.group(1)}")
    return " · ".join(parts)


def build_github_summary(vault_root: Path) -> dict[str, Any]:
    if not (vault_root / ".git").exists():
        return {
            "is_repo": False,
            "branch": "",
            "repo_slug": "",
            "repo_url": "",
            "version_count": 0,
            "pending_count": 0,
            "ahead_count": 0,
            "synced": False,
        }
    branch_res = run_git(vault_root, ["rev-parse", "--abbrev-ref", "HEAD"])
    branch = branch_res.stdout.strip() if branch_res.returncode == 0 else "main"
    remote_res = run_git(vault_root, ["remote", "get-url", "origin"])
    repo_url, repo_slug = _clean_github_remote(
        remote_res.stdout if remote_res.returncode == 0 else ""
    )
    cnt_res = run_git(vault_root, ["rev-list", "--count", "HEAD"])
    version_count = int(cnt_res.stdout.strip()) if cnt_res.returncode == 0 and cnt_res.stdout.strip().isdigit() else 0
    st_res = run_git(vault_root, ["status", "--porcelain=v1", "-z", "-uall"])
    pending_count = len(_parse_status_z(st_res.stdout)) if st_res.returncode == 0 else 0

    ahead_count = 0
    if repo_url:
        up_res = run_git(vault_root, ["rev-parse", "--verify", f"origin/{branch}"])
        if up_res.returncode == 0:
            ah_res = run_git(vault_root, ["rev-list", "--count", f"origin/{branch}..HEAD"])
            if ah_res.returncode == 0 and ah_res.stdout.strip().isdigit():
                ahead_count = int(ah_res.stdout.strip())
        else:
            ahead_count = version_count

    return {
        "is_repo": True,
        "branch": branch,
        "repo_slug": repo_slug,
        "repo_url": repo_url,
        "version_count": version_count,
        "pending_count": pending_count,
        "ahead_count": ahead_count,
        "synced": bool(repo_url) and pending_count == 0 and ahead_count == 0,
    }


def build_github_payload(vault_root: Path, limit: int = 50) -> dict[str, Any]:
    summary = build_github_summary(vault_root)
    if not summary["is_repo"]:
        return {**summary, "changes": [], "versions": []}

    branch = summary["branch"]
    repo_url = summary["repo_url"]
    st_res = run_git(vault_root, ["status", "--porcelain=v1", "-z", "-uall"])
    changes = _parse_status_z(st_res.stdout) if st_res.returncode == 0 else []

    unpushed: set[str] = set()
    if repo_url:
        up_res = run_git(vault_root, ["rev-parse", "--verify", f"origin/{branch}"])
        if up_res.returncode == 0:
            ah_res = run_git(vault_root, ["rev-list", f"origin/{branch}..HEAD"])
            if ah_res.returncode == 0:
                unpushed = {ln.strip() for ln in ah_res.stdout.splitlines() if ln.strip()}
        else:
            all_res = run_git(vault_root, ["rev-list", "HEAD"])
            if all_res.returncode == 0:
                unpushed = {ln.strip() for ln in all_res.stdout.splitlines() if ln.strip()}

    head_res = run_git(vault_root, ["rev-parse", "HEAD"])
    head_sha = head_res.stdout.strip() if head_res.returncode == 0 else ""

    log_res = run_git(
        vault_root,
        [
            "log",
            "--no-color",
            f"-n{limit}",
            "--shortstat",
            "--format=COMMIT%x1f%H%x1f%h%x1f%s%x1f%aI%x1f%ar%x1f%an",
        ],
    )
    versions: list[dict[str, Any]] = []
    if log_res.returncode == 0 and log_res.stdout.strip():
        cur: dict[str, Any] | None = None
        for line in log_res.stdout.splitlines():
            if line.startswith("COMMIT\x1f"):
                if cur is not None:
                    versions.append(cur)
                parts = line.split("\x1f")
                sha = parts[1] if len(parts) > 1 else ""
                short_sha = parts[2] if len(parts) > 2 else sha[:7]
                title = parts[3] if len(parts) > 3 else ""
                date_iso = parts[4] if len(parts) > 4 else ""
                rel_time = parts[5] if len(parts) > 5 else ""
                author = parts[6] if len(parts) > 6 else ""
                date_fmt = date_iso[:16].replace("T", " ") if len(date_iso) >= 16 else date_iso
                cur = {
                    "hash": sha,
                    "short_hash": short_sha,
                    "title": title,
                    "date_iso": date_iso,
                    "date_fmt": date_fmt,
                    "relative_time": rel_time,
                    "author": author,
                    "pushed": bool(repo_url) and (sha not in unpushed),
                    "is_head": sha == head_sha,
                    "stats": "",
                    "commit_url": f"{repo_url}/commit/{sha}" if repo_url else "",
                }
            elif cur is not None and "changed" in line:
                cur["stats"] = _parse_shortstat_line(line)
        if cur is not None:
            versions.append(cur)

    return {
        **summary,
        "pending_count": len(changes),
        "ahead_count": len(unpushed),
        "synced": bool(repo_url) and len(changes) == 0 and len(unpushed) == 0,
        "changes": changes,
        "versions": versions,
    }


def push_current_version(vault_root: Path, message: str = "") -> dict[str, Any]:
    if not (vault_root / ".git").exists():
        raise RuntimeError("Questo vault non è un repository Git.")
    clean_msg = re.sub(r"[\r\n]+", " ", message or "").strip()[:140]
    if not clean_msg:
        clean_msg = f"Backup Second Brain — {dt.datetime.now().strftime('%Y-%m-%d %H:%M')}"

    with GIT_LOCK:
        branch_res = run_git(vault_root, ["rev-parse", "--abbrev-ref", "HEAD"])
        branch = branch_res.stdout.strip() if branch_res.returncode == 0 else "main"
        st_res = run_git(vault_root, ["status", "--porcelain=v1", "-z", "-uall"])
        if st_res.returncode != 0:
            raise RuntimeError(_scrub_secrets(st_res.stderr or "Errore git status"))
        dirty = bool(_parse_status_z(st_res.stdout))

        committed = False
        if dirty:
            add_res = run_git(vault_root, ["add", "-A"])
            if add_res.returncode != 0:
                raise RuntimeError(_scrub_secrets(add_res.stderr or "Errore git add"))
            cm_res = run_git(vault_root, ["commit", "-m", clean_msg])
            if cm_res.returncode != 0:
                raise RuntimeError(_scrub_secrets(cm_res.stderr or cm_res.stdout or "Errore git commit"))
            committed = True

        ahead = 0
        up_res = run_git(vault_root, ["rev-parse", "--verify", f"origin/{branch}"])
        if up_res.returncode == 0:
            ah_res = run_git(vault_root, ["rev-list", "--count", f"origin/{branch}..HEAD"])
            if ah_res.returncode == 0 and ah_res.stdout.strip().isdigit():
                ahead = int(ah_res.stdout.strip())
        else:
            ahead = 1

        if not committed and ahead == 0:
            return {
                "ok": True,
                "nothing_to_push": True,
                "message": "Nessuna modifica da caricare: GitHub è già aggiornato.",
                "github": build_github_payload(vault_root),
            }

        push_res = run_git(vault_root, ["push", "-u", "origin", branch], timeout=60)
        if push_res.returncode != 0:
            err = _scrub_secrets(push_res.stderr or push_res.stdout or "Errore durante git push")
            raise RuntimeError(err.strip() or "Errore durante git push")

    append_knowledge_log(
        vault_root,
        "backup",
        f"Sync GitHub ({clean_msg})" if committed else "Push versioni locali su GitHub",
        f"Caricata versione corrente su branch `{branch}` da `wasdelo brain OS`.",
    )
    return {
        "ok": True,
        "nothing_to_push": False,
        "committed": committed,
        "pushed": True,
        "commit_title": clean_msg,
        "github": build_github_payload(vault_root),
    }


def rename_git_version(
    vault_root: Path,
    target_sha: str,
    new_title: str,
    push_remote: bool = True,
) -> dict[str, Any]:
    sha = (target_sha or "").strip().lower()
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise RuntimeError("Hash commit non valido.")
    clean_title = re.sub(r"[\r\n]+", " ", new_title or "").strip()[:140]
    if not clean_title:
        raise RuntimeError("Inserisci un titolo valido per la versione.")

    with GIT_LOCK:
        anc = run_git(vault_root, ["merge-base", "--is-ancestor", sha, "HEAD"])
        if anc.returncode != 0:
            raise RuntimeError("Commit non trovato nella cronologia corrente.")

        branch_res = run_git(vault_root, ["rev-parse", "--abbrev-ref", "HEAD"])
        branch = branch_res.stdout.strip() if branch_res.returncode == 0 else "main"
        if not branch or branch == "HEAD":
            raise RuntimeError("Impossibile rinominare su HEAD scollegato.")

        old_head_res = run_git(vault_root, ["rev-parse", "HEAD"])
        old_head = old_head_res.stdout.strip()

        desc_res = run_git(vault_root, ["rev-list", "--reverse", f"{sha}..{old_head}"])
        if desc_res.returncode != 0:
            raise RuntimeError(_scrub_secrets(desc_res.stderr or "Errore lettura cronologia"))
        chain = [sha] + [ln.strip() for ln in desc_res.stdout.splitlines() if ln.strip()]

        par_res = run_git(vault_root, ["show", "-s", "--format=%P", sha])
        first_parents = par_res.stdout.strip().split()
        if len(first_parents) > 1:
            raise RuntimeError("La rinomina non è supportata sui merge commit.")
        cur_parent: str | None = first_parents[0] if first_parents else None

        for cur_sha in chain:
            pcheck = run_git(vault_root, ["show", "-s", "--format=%P", cur_sha])
            if len(pcheck.stdout.strip().split()) > 1:
                raise RuntimeError("La cronologia successiva contiene un merge commit.")

            meta_res = run_git(
                vault_root,
                [
                    "show",
                    "-s",
                    "--format=%T%x1f%an%x1f%ae%x1f%aI%x1f%cn%x1f%ce%x1f%cI%x1f%B",
                    cur_sha,
                ],
            )
            if meta_res.returncode != 0:
                raise RuntimeError(_scrub_secrets(meta_res.stderr or "Errore lettura metadati commit"))
            parts = meta_res.stdout.split("\x1f", 7)
            if len(parts) < 8:
                raise RuntimeError("Metadati commit incompleti.")
            tree_sha, an, ae, a_date, cn, ce, c_date, orig_body = parts
            msg_to_use = f"{clean_title}\n" if cur_sha == sha else orig_body

            ct_args = ["commit-tree", tree_sha]
            if cur_parent:
                ct_args.extend(["-p", cur_parent])
            ct_env = {
                "GIT_AUTHOR_NAME": an,
                "GIT_AUTHOR_EMAIL": ae,
                "GIT_AUTHOR_DATE": a_date,
                "GIT_COMMITTER_NAME": cn,
                "GIT_COMMITTER_EMAIL": ce,
                "GIT_COMMITTER_DATE": c_date,
            }
            ct_res = run_git(vault_root, ct_args, input_text=msg_to_use, env_extra=ct_env)
            if ct_res.returncode != 0:
                raise RuntimeError(_scrub_secrets(ct_res.stderr or "Errore riscrittura commit"))
            cur_parent = ct_res.stdout.strip()

        new_tip = cur_parent or old_head
        upd_res = run_git(vault_root, ["update-ref", f"refs/heads/{branch}", new_tip, old_head])
        if upd_res.returncode != 0:
            raise RuntimeError(_scrub_secrets(upd_res.stderr or "Errore aggiornamento branch"))

        if push_remote:
            push_res = run_git(
                vault_root,
                ["push", "--force-with-lease", "origin", branch],
                timeout=60,
            )
            if push_res.returncode != 0:
                run_git(vault_root, ["update-ref", f"refs/heads/{branch}", old_head, new_tip])
                err = _scrub_secrets(push_res.stderr or push_res.stdout or "Errore aggiornamento GitHub")
                raise RuntimeError(err.strip() or "Errore aggiornamento GitHub")

    return {
        "ok": True,
        "old_hash": sha,
        "new_head": new_tip,
        "title": clean_title,
        "github": build_github_payload(vault_root),
    }


def parse_mail_note(vault_root: Path, path: Path, stem_map: dict[str, str]) -> dict[str, Any]:
    raw = path.read_text(encoding="utf-8", errors="ignore")
    meta, body = parse_frontmatter(raw)
    rel = unicodedata.normalize("NFC", str(path.relative_to(vault_root)))
    title = extract_title(body, path.stem)
    if title.startswith("✉️ "):
        title = title[len("✉️ ") :].strip()
    elif title.startswith("✉️"):
        title = title[len("✉️") :].strip()

    m_content = re.search(
        r"^##\s+📄\s+Contenuto\s*$([\s\S]*?)(?=^##\s+|\Z)", body, re.MULTILINE
    )
    content = m_content.group(1).strip() if m_content else body.strip()
    snippet = re.sub(r"\s+", " ", content).strip()
    if len(snippet) > 140:
        snippet = snippet[:139].rstrip() + "…"

    m_att = re.search(
        r"^##\s+📎\s+Allegati\s*$([\s\S]*?)(?=^##\s+|\Z)", body, re.MULTILINE
    )
    attachments: list[dict[str, Any]] = []
    if m_att:
        seen_att: set[str] = set()
        for fn in extract_wikilinks(m_att.group(1)):
            nfc_fn = unicodedata.normalize("NFC", fn)
            if nfc_fn in seen_att:
                continue
            seen_att.add(nfc_fn)
            att_rel = stem_map.get(nfc_fn, "")
            if not att_rel:
                fallback = vault_root / "99 - Sistema/Allegati/Mail IED" / nfc_fn
                if fallback.is_file():
                    att_rel = unicodedata.normalize("NFC", str(fallback.relative_to(vault_root)))
            if att_rel:
                ext = Path(att_rel).suffix.lower()
                attachments.append(
                    {
                        "name": nfc_fn,
                        "path": att_rel,
                        "is_pdf": ext == ".pdf",
                        "is_image": ext in IMAGE_EXTS,
                    }
                )

    stato = str(meta.get("stato") or "da-leggere").strip().lower()
    if stato not in ("letta", "da-leggere"):
        stato = "da-leggere"

    return {
        "path": rel,
        "message_id": str(meta.get("message_id") or ""),
        "subject": title,
        "sender": str(meta.get("mittente") or ""),
        "date": str(meta.get("data") or ""),
        "category": str(meta.get("categoria") or "Generale"),
        "stato": stato,
        "tags": meta.get("tags") if isinstance(meta.get("tags"), list) else [],
        "snippet": snippet,
        "content": content,
        "attachments": attachments,
    }


def build_mail_payload(vault_root: Path) -> dict[str, Any]:
    index = scan_vault(vault_root)
    mail_dir = vault_root / "03 - Risorse/Mail IED"
    messages: list[dict[str, Any]] = []
    if mail_dir.is_dir():
        for p in sorted(mail_dir.glob("*.md")):
            messages.append(parse_mail_note(vault_root, p, index["stem_map"]))
    messages.sort(key=lambda m: (m["date"], m["path"]), reverse=True)
    unread = sum(1 for m in messages if m["stato"] == "da-leggere")
    categories = sorted({m["category"] for m in messages if m["category"]})
    with STATE_LOCK:
        sync_running = any(
            j.get("kind") == "mail-sync" and j.get("status") == "running"
            for j in JOBS.values()
        )
    return {
        "last_sync": index.get("mail_last_sync") or "",
        "total": len(messages),
        "unread": unread,
        "categories": categories,
        "sync_running": sync_running,
        "messages": messages,
    }


def update_mail_status(note_path: Path, new_status: str) -> str:
    if new_status not in ("letta", "da-leggere"):
        raise ValueError("Stato email non valido.")
    raw = note_path.read_text(encoding="utf-8")
    if raw.startswith("---\n"):
        end_idx = raw.find("\n---", 3)
        if end_idx != -1:
            fm = raw[:end_idx]
            rest = raw[end_idx:]
            if re.search(r"(?m)^stato:\s*.*$", fm):
                fm = re.sub(r"(?m)^stato:\s*.*$", f"stato: {new_status}", fm, count=1)
            else:
                fm = fm.rstrip() + f"\nstato: {new_status}"
            note_path.write_text(fm + rest, encoding="utf-8")
            return new_status
    note_path.write_text(f"---\nstato: {new_status}\n---\n\n" + raw, encoding="utf-8")
    return new_status


def build_items_payload(vault_root: Path, category: str, query: str) -> list[dict[str, Any]]:
    index = scan_vault(vault_root)
    q = query.strip().lower()
    items: list[dict[str, Any]] = []

    if category in ("pdfs", "recordings", "images"):
        pool = [a for a in index["attachments"] if a["category"] == category]
        for a in sorted(pool, key=lambda x: x["mtime"], reverse=True):
            if q and q not in a["name"].lower() and q not in a["path"].lower():
                continue
            items.append(
                {
                    "type": "attachment",
                    "category": a["category"],
                    "title": a["name"],
                    "path": a["path"],
                    "excerpt": a["folder"],
                    "mtime_str": a["mtime_str"],
                    "size": a["size"],
                    "ext": a["ext"],
                }
            )
        return items[:120]

    for n in sorted(index["notes"], key=lambda x: x["mtime"], reverse=True):
        if category and category != "all" and n["category"] != category:
            continue
        if q:
            hay = f"{n['title']} {n['path']} {n['excerpt']} {' '.join(n['tags'])}".lower()
            if q not in hay:
                continue
        items.append(
            {
                "type": "note",
                "category": n["category"],
                "title": n["title"],
                "path": n["path"],
                "excerpt": n["excerpt"],
                "tags": n["tags"],
                "mtime_str": n["mtime_str"],
            }
        )

    if category == "all" and q:
        for a in sorted(index["attachments"], key=lambda x: x["mtime"], reverse=True):
            if q in a["name"].lower() or q in a["path"].lower():
                items.append(
                    {
                        "type": "attachment",
                        "category": a["category"],
                        "title": a["name"],
                        "path": a["path"],
                        "excerpt": a["folder"],
                        "mtime_str": a["mtime_str"],
                        "size": a["size"],
                        "ext": a["ext"],
                    }
                )
    return items[:150]


class BrainRequestHandler(BaseHTTPRequestHandler):
    server_version = "wasdelo-brain-os/1.0"

    def log_message(self, format: str, *args: Any) -> None:
        return

    def send_json(self, payload: Any, status: int = 200) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def read_json_body(self) -> dict[str, Any] | None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.send_json({"error": "Content-Length non valido"}, 400)
            return None
        if length <= 0 or length > MAX_BODY_BYTES:
            self.send_json({"error": f"Payload troppo grande o vuoto ({length} bytes)"}, 413)
            return None
        raw = self.rfile.read(length)
        try:
            obj = json.loads(raw.decode("utf-8"))
            if not isinstance(obj, dict):
                raise ValueError("JSON object expected")
            return obj
        except Exception as exc:
            self.send_json({"error": f"JSON non valido: {exc}"}, 400)
            return None

    def serve_static(self, rel: str) -> None:
        target = (STATIC_DIR / rel).resolve()
        if not target.is_relative_to(STATIC_DIR.resolve()) or not target.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        mime, _ = mimetypes.guess_type(str(target))
        data = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{mime or 'application/octet-stream'}; charset=utf-8" if (mime or "").startswith("text/") or mime == "application/javascript" else (mime or "application/octet-stream"))
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def serve_vault_file(self, rel_path: str) -> None:
        target = safe_vault_path(VAULT_ROOT, rel_path)
        if not target or not target.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        mime, _ = mimetypes.guess_type(str(target))
        if target.suffix.lower() == ".m4a":
            mime = "audio/mp4"
        elif target.suffix.lower() == ".webm":
            mime = "audio/webm"
        mime = mime or "application/octet-stream"

        total_size = target.stat().st_size
        range_hdr = self.headers.get("Range")
        if range_hdr and range_hdr.startswith("bytes="):
            m = re.match(r"bytes=(\d*)-(\d*)", range_hdr)
            if m:
                start = int(m.group(1)) if m.group(1) else 0
                end = int(m.group(2)) if m.group(2) else total_size - 1
                end = min(end, total_size - 1)
                if start <= end < total_size:
                    chunk_len = end - start + 1
                    self.send_response(HTTPStatus.PARTIAL_CONTENT)
                    self.send_header("Content-Type", mime)
                    self.send_header("Accept-Ranges", "bytes")
                    self.send_header("Content-Range", f"bytes {start}-{end}/{total_size}")
                    self.send_header("Content-Length", str(chunk_len))
                    self.end_headers()
                    with target.open("rb") as fh:
                        fh.seek(start)
                        self.wfile.write(fh.read(chunk_len))
                    return

        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mime)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(total_size))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        with target.open("rb") as fh:
            shutil.copyfileobj(fh, self.wfile)

    def do_GET(self) -> None:
        mark_activity()
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path in ("/", "/index.html"):
            self.serve_static("index.html")
        elif path.startswith("/static/"):
            self.serve_static(path[len("/static/") :])
        elif path == "/api/ping":
            self.send_json({"ok": True, "pid": os.getpid(), "idle_timeout": IDLE_TIMEOUT_SEC})
        elif path == "/api/overview":
            self.send_json(build_overview_payload(VAULT_ROOT))
        elif path == "/api/items":
            cat = qs.get("category", ["all"])[0]
            q = qs.get("q", [""])[0]
            self.send_json({"items": build_items_payload(VAULT_ROOT, cat, q)})
        elif path == "/api/note":
            rel = qs.get("path", [""])[0]
            target = safe_vault_path(VAULT_ROOT, rel)
            if not target or not target.is_file() or target.suffix.lower() != ".md":
                self.send_json({"error": "Nota non trovata"}, 404)
                return
            raw = target.read_text(encoding="utf-8", errors="ignore")
            meta, body = parse_frontmatter(raw)
            index = scan_vault(VAULT_ROOT)
            links = extract_wikilinks(raw)
            resolved = {
                l: index["stem_map"][l] for l in links if l in index["stem_map"]
            }
            obsidian_uri = (
                "obsidian://open?vault="
                + urllib.parse.quote("Second Brain")
                + "&file="
                + urllib.parse.quote(rel)
            )
            self.send_json(
                {
                    "path": rel,
                    "title": extract_title(body, target.stem),
                    "meta": meta,
                    "body": body,
                    "resolved_links": resolved,
                    "obsidian_uri": obsidian_uri,
                    "mtime_str": dt.datetime.fromtimestamp(target.stat().st_mtime).strftime(
                        "%Y-%m-%d %H:%M"
                    ),
                }
            )
        elif path == "/api/file":
            rel = qs.get("path", [""])[0]
            self.serve_vault_file(rel)
        elif path == "/api/review":
            self.send_json(build_review_payload(VAULT_ROOT))
        elif path == "/api/graph":
            self.send_json(build_graph_payload(VAULT_ROOT))
        elif path == "/api/lint":
            self.send_json(run_vault_lint(VAULT_ROOT))
        elif path == "/api/github":
            self.send_json(build_github_payload(VAULT_ROOT))
        elif path == "/api/mail":
            self.send_json(build_mail_payload(VAULT_ROOT))
        elif path == "/api/whatsapp/status":
            try:
                self.send_json(build_whatsapp_status_payload(VAULT_ROOT))
            except Exception as exc:
                self.send_json({"waha_reachable": False, "session_status": "ERROR", "error": str(exc)}, 500)
        elif path == "/api/whatsapp/qr":
            try:
                mod = load_whatsapp_module(VAULT_ROOT)
                cfg = mod.load_config(VAULT_ROOT, bootstrap_docker=True)
                png_bytes, err = mod.fetch_qr_png(cfg)
                if not png_bytes:
                    self.send_json({"error": err or "QR non disponibile"}, 404)
                    return
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(png_bytes)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(png_bytes)
            except Exception as exc:
                self.send_json({"error": str(exc)}, 500)
        elif path == "/api/whatsapp/groups":
            try:
                mod = load_whatsapp_module(VAULT_ROOT)
                cfg = mod.load_config(VAULT_ROOT, bootstrap_docker=True)
                self.send_json({"ok": True, "groups": mod.list_groups(cfg)})
            except Exception as exc:
                self.send_json({"error": str(exc)}, 500)
        elif path == "/api/moodle/credentials":
            try:
                mod = load_moodle_module(VAULT_ROOT)
                self.send_json(mod.get_credentials_status(VAULT_ROOT))
            except Exception as exc:
                self.send_json({"configured": False, "username": "", "error": str(exc)}, 500)
        elif path == "/api/jobs":
            with STATE_LOCK:
                jobs = sorted(JOBS.values(), key=lambda x: x.get("started_ts", 0), reverse=True)[:20]
            self.send_json({"jobs": jobs})
        elif path.startswith("/api/jobs/"):
            jid = path[len("/api/jobs/") :]
            with STATE_LOCK:
                job = JOBS.get(jid)
            if not job:
                self.send_json({"error": "Job non trovato"}, 404)
            else:
                self.send_json(job)
        else:
            self.send_error(HTTPStatus.NOT_FOUND)

    def do_DELETE(self) -> None:
        mark_activity()
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/moodle/credentials":
            try:
                mod = load_moodle_module(VAULT_ROOT)
                self.send_json(mod.delete_credentials(VAULT_ROOT))
            except Exception as exc:
                self.send_json({"error": str(exc)}, 500)
        else:
            self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        mark_activity()
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        if path == "/api/actions/shutdown":
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            os.chmod(DATA_DIR, 0o700)
            PAUSED_FILE.write_text(now_iso(), encoding="utf-8")
            os.chmod(PAUSED_FILE, 0o600)
            self.send_json({"ok": True, "stopping": True})
            threading.Timer(0.2, self.server.shutdown).start()
            return

        data = self.read_json_body()
        if data is None:
            return

        if path == "/api/upload":
            self.handle_upload(data)
        elif path == "/api/recordings":
            self.handle_recording(data)
        elif path == "/api/quick-note":
            self.handle_quick_note(data)
        elif path == "/api/moodle/credentials":
            try:
                mod = load_moodle_module(VAULT_ROOT)
                res = mod.save_credentials(
                    VAULT_ROOT,
                    str(data.get("username") or ""),
                    str(data.get("password") or ""),
                )
                self.send_json(res)
            except ValueError as exc:
                self.send_json({"error": str(exc)}, 400)
            except Exception as exc:
                self.send_json({"error": str(exc)}, 500)
        elif path == "/api/actions/moodle-sync":
            try:
                mod = load_moodle_module(VAULT_ROOT)
                creds_status = mod.get_credentials_status(VAULT_ROOT)
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 500)
                return
            if not creds_status.get("configured"):
                self.send_json(
                    {
                        "ok": False,
                        "needs_credentials": True,
                        "error": "Inserisci le credenziali LEARN IED per avviare il sync automatico.",
                    }
                )
                return

            def _do_moodle_sync() -> dict[str, Any]:
                script = VAULT_ROOT / ".agents/skills/sync-moodle/scripts/sync_moodle_ied.py"
                proc = subprocess.run(
                    [sys.executable, str(script), "--sync"],
                    cwd=str(VAULT_ROOT),
                    capture_output=True,
                    text=True,
                    env=_subprocess_clean_env(),
                    timeout=240,
                )
                raw = (proc.stdout or "").strip()
                try:
                    out = json.loads(raw) if raw else {}
                except json.JSONDecodeError:
                    out = {}
                if not out.get("ok"):
                    return {
                        "ok": False,
                        "needs_credentials": bool(out.get("needs_credentials")),
                        "error": out.get("error") or proc.stderr.strip() or raw or f"Sync Moodle fallito ({proc.returncode})",
                    }
                imp = out.get("imported") or []
                errs = out.get("errors") or []
                if imp:
                    files_str = ", ".join(f"{x['file']} (corso {x['course_id']})" for x in imp)
                    reply = f"Sync Moodle IED ({out.get('synced_at')}): importati {len(imp)} nuovi file ({files_str}). Saltati {out.get('skipped_duplicates', 0)} duplicati."
                else:
                    reply = f"Sync Moodle IED ({out.get('synced_at')}): tutti i {out.get('courses_checked', 4)} corsi monitorati sono già allineati (0 nuovi file, {out.get('skipped_duplicates', 0)} duplicati saltati)."
                if errs:
                    reply += " Avvisi: " + "; ".join(errs[:3])
                return {"ok": True, "reply": reply}

            job = run_native_job("Sync Moodle IED", "moodle-sync", _do_moodle_sync)
            self.send_json({"ok": True, "job": job})
        elif path == "/api/actions/mail-sync":
            def _do_mail_sync() -> dict[str, Any]:
                script = VAULT_ROOT / ".agents/skills/sync-mail-ied/scripts/sync_mail_ied.py"
                if not script.is_file():
                    return {"ok": False, "error": "Script sync_mail_ied.py non trovato."}
                proc = subprocess.run(
                    [sys.executable, str(script), "--json"],
                    cwd=str(VAULT_ROOT),
                    capture_output=True,
                    text=True,
                    env=_subprocess_clean_env(),
                    timeout=180,
                )
                raw = (proc.stdout or "").strip()
                if proc.returncode != 0 and not raw.startswith("{"):
                    return {"ok": False, "error": proc.stderr.strip() or raw or f"Sync Mail fallito ({proc.returncode})"}
                try:
                    out = json.loads(raw)
                except json.JSONDecodeError:
                    return {"ok": False, "error": proc.stderr.strip() or raw or "Output non valido da sync_mail_ied.py"}
                new_imp = out.get("new_imported") or []
                att_n = out.get("attachments_saved", 0)
                if new_imp:
                    log_path = VAULT_ROOT / "99 - Sistema/Log Conoscenza.md"
                    if log_path.is_file():
                        today = dt.date.today().strftime("%Y-%m-%d")
                        entry = f"- **{today} — Sync Mail IED:** importate {len(new_imp)} nuove email ({att_n} allegati)."
                        cur_log = log_path.read_text(encoding="utf-8", errors="ignore")
                        if entry not in cur_log:
                            log_path.write_text(cur_log.rstrip() + "\n" + entry + "\n", encoding="utf-8")
                    reply = f"Sync Mail IED ({out.get('synced_at')}): importate {len(new_imp)} nuove email e {att_n} allegati."
                else:
                    reply = f"Sync Mail IED ({out.get('synced_at')}): nessuna nuova email ({out.get('new_skipped', 0)} filtrate, {out.get('total_imported', 0)} totali)."
                return {"ok": True, "reply": reply}

            job = run_native_job("Sync Mail IED", "mail-sync", _do_mail_sync)
            self.send_json({"ok": True, "job": job})
        elif path == "/api/actions/update-schemas":
            course_filter = str(data.get("course") or "").strip()
            label = (
                f"Aggiorna Schema PDF ({course_filter.replace('Corso - ', '')})"
                if course_filter
                else "Aggiorna Schemi PDF Corsi"
            )

            def _do_update_schemas() -> dict[str, Any]:
                script = VAULT_ROOT / ".agents/brain-os/generate_course_schemas.py"
                if not script.is_file():
                    return {"ok": False, "error": "Script generate_course_schemas.py non trovato."}
                cmd = [sys.executable, str(script), "--json"]
                if course_filter:
                    cmd.extend(["--course", course_filter])
                else:
                    cmd.append("--all")
                proc = subprocess.run(
                    cmd,
                    cwd=str(VAULT_ROOT),
                    capture_output=True,
                    text=True,
                    env=_subprocess_clean_env(),
                    timeout=240,
                )
                raw = (proc.stdout or "").strip()
                try:
                    out = json.loads(raw) if raw else {}
                except json.JSONDecodeError:
                    out = {}
                if not out.get("ok"):
                    errs = out.get("errors") or []
                    err_msg = "; ".join(errs) if errs else (proc.stderr.strip() or raw or f"Generazione schemi fallita ({proc.returncode})")
                    return {"ok": False, "error": err_msg}
                schemas = out.get("schemas") or []
                summary = ", ".join(
                    f"{s['pdf_name']} ({round(s['size_bytes'] / 1024)} KB)"
                    for s in schemas
                )
                reply = f"Aggiornati {len(schemas)} schemi PDF al {out.get('date_it')}: {summary}."
                return {"ok": True, "reply": reply}

            job = run_native_job(label, "update-schemas", _do_update_schemas)
            self.send_json({"ok": True, "job": job})
        elif path == "/api/actions/open-obsidian":
            rel = (data.get("path") or "").strip()
            uri = f"obsidian://open?vault={urllib.parse.quote('Second Brain')}"
            if rel and safe_vault_path(VAULT_ROOT, rel):
                uri += f"&file={urllib.parse.quote(rel)}"
            subprocess.Popen(["/usr/bin/open", uri])
            self.send_json({"ok": True, "uri": uri})
        elif path == "/api/actions/reveal-finder":
            rel = (data.get("path") or "").strip()
            target = safe_vault_path(VAULT_ROOT, rel)
            if not target or not target.exists():
                self.send_json({"error": "Percorso non valido"}, 400)
                return
            subprocess.Popen(["/usr/bin/open", "-R", str(target)])
            self.send_json({"ok": True})
        elif path == "/api/chat":
            self.handle_chat(data)
        elif path == "/api/review/grade":
            self.handle_review_grade(data)
        elif path in ("/api/actions/lint", "/api/actions/lint-vault"):
            def _do_lint_vault() -> dict[str, Any]:
                rep = run_vault_lint(VAULT_ROOT)
                if rep.get("error"):
                    return {"ok": False, "error": str(rep["error"])}
                s = rep.get("summary") or {}
                reply = (
                    f"Lint Vault completato: Salute {rep.get('health_score', 0)}/100 · "
                    f"YAML errori: {s.get('yaml_errors', 0)} · Wikilink rotti: {s.get('broken_wikilinks', 0)} · "
                    f"Orfane: {s.get('orphan_notes', 0)} · Da distillare: {s.get('pending_distillation', 0)}."
                )
                return {"ok": True, "reply": reply}

            job = run_native_job("Lint Vault", "lint-ai", _do_lint_vault)
            self.send_json({"ok": True, "job": job})
        elif path == "/api/actions/graph-bridges":
            prompt = (
                "Analizza il grafo concettuale del Second Brain (Note Atomiche in `03 - Risorse/Note Atomiche/`, "
                "lezioni e corsi in `03 - Risorse/Fonti/` e progetti attivi in `01 - Progetti/`): "
                "individua 3–5 ponti concettuali concreti tra corsi diversi del Master IED o verso il Project Work "
                "che oggi non sono ancora collegati tramite `[[wikilink]]`. "
                "Spiega a wasdelo perché ciascun ponte è utile per esami o progettazione e chiedi quali collegamenti desidera applicare."
            )
            job = dispatch_agent_job(prompt, "Ponti Concettuali AI", "graph-bridges")
            self.send_json({"ok": True, "job": job})
        elif path == "/api/graph/link":
            self.handle_graph_link(data)
        elif path == "/api/actions/save-reply":
            self.handle_save_reply(data)
        elif path == "/api/capture-url":
            self.handle_capture_url(data)
        elif path == "/api/github/push":
            self.handle_github_push(data)
        elif path == "/api/github/rename":
            self.handle_github_rename(data)
        elif path == "/api/mail/mark-read":
            self.handle_mail_mark_read(data)
        elif path == "/api/whatsapp/start":
            self.handle_whatsapp_start()
        elif path == "/api/whatsapp/resync-history":
            self.handle_whatsapp_resync_history()
        elif path == "/api/whatsapp/settings":
            self.handle_whatsapp_settings(data)
        elif path == "/api/whatsapp/groups":
            self.handle_whatsapp_groups(data)
        elif path == "/api/whatsapp/sync":
            self.handle_whatsapp_sync()
        elif path == "/api/whatsapp/import-export":
            self.handle_whatsapp_import_export(data)
        elif path == "/api/whatsapp/catalog-ai":
            self.handle_whatsapp_catalog_ai()
        elif path == "/api/whatsapp/webhook":
            self.handle_whatsapp_webhook(data)
        else:
            self.send_error(HTTPStatus.NOT_FOUND)

    def handle_upload(self, data: dict[str, Any]) -> None:
        files = data.get("files") or []
        if not isinstance(files, list) or not files:
            self.send_json({"error": "Nessun file ricevuto"}, 400)
            return

        mode = data.get("mode", "ai")
        dest_key = data.get("destination", "auto")
        caption = (data.get("caption") or "").strip()

        sub_folder = COURSE_DEST_MAP.get(dest_key, "WebUI")
        dest_dir = VAULT_ROOT / "99 - Sistema/Allegati" / sub_folder
        DATA_DIR.mkdir(parents=True, exist_ok=True)

        saved: list[dict[str, Any]] = []
        all_images = True
        for item in files:
            orig_name = sanitize_filename(item.get("name") or "allegato")
            b64 = item.get("content_base64") or ""
            if "," in b64 and b64.startswith("data:"):
                b64 = b64.split(",", 1)[1]
            try:
                raw_bytes = base64.b64decode(b64)
            except Exception:
                self.send_json({"error": f"Base64 non valido per {orig_name}"}, 400)
                return

            tmp = DATA_DIR / f"tmp_up_{uuid.uuid4().hex[:8]}_{orig_name}"
            tmp.write_bytes(raw_bytes)
            ext = tmp.suffix.lower()
            if ext in IMAGE_EXTS:
                tmp, orig_name = maybe_convert_image(tmp, orig_name)
            else:
                all_images = False

            digest = sha256_file(tmp) or ""
            dup_rel = find_duplicate_attachment(VAULT_ROOT, digest) if digest else None
            if dup_rel:
                tmp.unlink(missing_ok=True)
                saved.append(
                    {
                        "name": Path(dup_rel).name,
                        "rel": dup_rel,
                        "duplicate": True,
                        "is_image": Path(dup_rel).suffix.lower() in IMAGE_EXTS,
                    }
                )
            else:
                final_path = unique_dest_path(dest_dir, orig_name)
                shutil.move(str(tmp), str(final_path))
                rel = unicodedata.normalize("NFC", str(final_path.relative_to(VAULT_ROOT)))
                saved.append(
                    {
                        "name": final_path.name,
                        "rel": rel,
                        "duplicate": False,
                        "is_image": final_path.suffix.lower() in IMAGE_EXTS,
                    }
                )

        if mode == "save":
            title = caption or (
                saved[0]["name"] if len(saved) == 1 else f"Caricamento {len(saved)} file"
            )
            note_rel = create_inbox_capture_note(
                VAULT_ROOT,
                title=title,
                body_text=caption or f"File caricati da wasdelo brain OS ({sub_folder}).",
                attachment_names=[s["name"] for s in saved],
            )
            self.send_json({"ok": True, "mode": "save", "saved": saved, "note_path": note_rel})
            return

        file_list = "\n".join(f"- `{s['rel']}`" for s in saved)
        hint_line = f"\n- **Contesto/Destinazione indicata da wasdelo:** {dest_key}" if dest_key != "auto" else ""
        cap_line = f"\n- **Nota aggiunta da wasdelo:** {caption}" if caption else ""

        if all_images:
            prompt = (
                f"wasdelo ha caricato {len(saved)} foto di appunti da wasdelo brain OS:\n{file_list}"
                f"{hint_line}{cap_line}\n\n"
                "Leggi e applica rigorosamente `.agents/skills/trascrivi-appunti-mano/SKILL.md`: "
                "trascrivi visivamente ogni pagina con `read_file`, riconosci materia/corso per ciascuna pagina, "
                "crea le note ordinate nel Second Brain, aggiorna `Corso - *.md`, lezioni e `MOC - *.md`, "
                "e rispondi in italiano a wasdelo con il riepilogo completo delle note create."
            )
            label = f"Catalogazione AI ({len(saved)} foto appunti)"
        else:
            prompt = (
                f"wasdelo ha caricato {len(saved)} file da wasdelo brain OS:\n{file_list}"
                f"{hint_line}{cap_line}\n\n"
                "Segui `.agents/skills/cattura-nota/SKILL.md`: ispeziona i file nel vault, "
                "crea la nota strutturata nella cartella corretta (Corso/Fonte, Progetto o Inbox), "
                "collega la nota corso e la MOC pertinente, senza mai eliminare file esistenti, "
                "e rispondi in italiano a wasdelo con il riepilogo."
            )
            label = f"Catalogazione AI ({len(saved)} file)"

        job = dispatch_agent_job(prompt, label, "upload-ai")
        self.send_json({"ok": True, "mode": "ai", "saved": saved, "job": job})

    def handle_recording(self, data: dict[str, Any]) -> None:
        b64 = data.get("audio_base64") or ""
        if "," in b64 and b64.startswith("data:"):
            b64 = b64.split(",", 1)[1]
        if not b64:
            self.send_json({"error": "Audio vuoto"}, 400)
            return
        try:
            audio_bytes = base64.b64decode(b64)
        except Exception:
            self.send_json({"error": "Audio base64 non valido"}, 400)
            return

        course = (data.get("course") or "Auto-rileva").strip()
        title = (data.get("title") or "").strip() or f"Registrazione Lezione {dt.datetime.now().strftime('%d/%m %H:%M')}"
        duration_sec = int(data.get("duration_sec") or 0)
        transcribe_ai = bool(data.get("transcribe_ai", True))
        orig_name = sanitize_filename(
            data.get("name") or f"lezione_{dt.datetime.now().strftime('%Y%m%d_%H%M%S')}.webm"
        )

        DATA_DIR.mkdir(parents=True, exist_ok=True)
        tmp = DATA_DIR / f"tmp_rec_{uuid.uuid4().hex[:8]}_{orig_name}"
        tmp.write_bytes(audio_bytes)
        tmp, final_name = maybe_transcode_audio(tmp, orig_name)

        rec_dir = VAULT_ROOT / "99 - Sistema/Allegati/Registrazioni"
        final_audio = unique_dest_path(rec_dir, final_name)
        shutil.move(str(tmp), str(final_audio))
        audio_rel = unicodedata.normalize("NFC", str(final_audio.relative_to(VAULT_ROOT)))

        mins, secs = divmod(duration_sec, 60)
        inbox_body = (
            f"- **Corso indicato:** {course}\n"
            f"- **Durata:** {mins:02d}:{secs:02d}\n"
            "- **Stato:** audio salvato da wasdelo brain OS\n"
        )
        note_rel = create_inbox_capture_note(
            VAULT_ROOT,
            title=title,
            body_text=inbox_body,
            attachment_names=[final_audio.name],
            source_tag="fonte/registrazione-lezione",
        )

        if not transcribe_ai:
            self.send_json(
                {
                    "ok": True,
                    "audio_path": audio_rel,
                    "note_path": note_rel,
                    "job": None,
                }
            )
            return

        prompt = (
            f"wasdelo ha registrato l'audio di una lezione tramite wasdelo brain OS:\n"
            f"- **File audio:** `{audio_rel}`\n"
            f"- **Titolo provvisorio:** {title}\n"
            f"- **Corso indicato:** {course}\n"
            f"- **Durata:** {mins:02d}:{secs:02d}\n"
            f"- **Nota bozza in Inbox:** `{note_rel}`\n\n"
            "Usa `read_file` sul file audio per ascoltarlo e trascriverne in modo fedele e strutturato i contenuti: "
            "identifica o conferma il corso corrispondente nel vault, crea una nota lezione completa in "
            "`03 - Risorse/Fonti/` (usando `Template - Nota Corso o Lezione`, includendo l'embed `![["
            + final_audio.name
            + "]]`, concetti chiave, esempi e domande Active Recall), aggiorna `Corso - *.md` e la `MOC - *.md` "
            "senza eliminare la nota bozza, e rispondi in italiano a wasdelo con il riepilogo della lezione."
        )
        job = dispatch_agent_job(prompt, f"Trascrizione audio: {title}", "recording-ai")
        self.send_json(
            {
                "ok": True,
                "audio_path": audio_rel,
                "note_path": note_rel,
                "job": job,
            }
        )

    def handle_quick_note(self, data: dict[str, Any]) -> None:
        title = (data.get("title") or "").strip() or f"Appunto rapido {dt.datetime.now().strftime('%H:%M')}"
        body = (data.get("body") or "").strip()
        target = data.get("target", "inbox")
        if target == "daily":
            rel = save_or_append_daily(VAULT_ROOT, title, body)
        else:
            rel = create_inbox_capture_note(VAULT_ROOT, title, body)
        self.send_json({"ok": True, "path": rel})

    def handle_chat(self, data: dict[str, Any]) -> None:
        preset = (data.get("preset") or "").strip()
        prompt = (data.get("prompt") or "").strip()

        if preset == "quiz":
            prompt = (
                "Usa `.agents/skills/sintesi-studio/SKILL.md`: genera per wasdelo un breve quiz Active Recall "
                "di 5 domande ragionate e pratiche tratte dai 4 corsi attivi del Master (Bastianetto, Salvini, "
                "Di Loreto, Tartaglia) usando solo note e Note Atomiche reali nel vault, lasciando le risposte "
                "nascoste in fondo sotto forma di riepilogo verificabile."
            )
            label = "Quiz Active Recall (4 corsi)"
        elif preset == "distill":
            prompt = (
                "Controlla `00 - Inbox/` e le fonti ancora marcate `stato/da-distillare`, proponi o esegui la "
                "distillazione secondo `.agents/skills/distilla-e-collega/SKILL.md` e rispondi in italiano a wasdelo."
            )
            label = "Distillazione Inbox & Fonti"
        elif preset == "summary":
            prompt = (
                "Fai un briefing di studio sintetico per wasdelo sullo stato aggiornato del Second Brain "
                "(4 corsi, progetti attivi, Inbox da smistare e priorità consigliate oggi)."
            )
            label = "Briefing Second Brain"
        else:
            if not prompt:
                self.send_json({"error": "Inserisci un messaggio o comando"}, 400)
                return
            label = prompt[:48] + ("…" if len(prompt) > 48 else "")

        full_prompt = (
            f"Richiesta inviata da wasdelo tramite l'interfaccia locale `wasdelo brain OS`:\n\n{prompt}\n\n"
            "Rispondi in italiano rivolgendoti sempre a wasdelo, usando wikilink `[[Nome Nota]]` chiari."
        )
        job = dispatch_agent_job(full_prompt, label, "chat")
        self.send_json({"ok": True, "job": job})

    def handle_review_grade(self, data: dict[str, Any]) -> None:
        rel = (data.get("path") or "").strip()
        rating = (data.get("rating") or "good").strip().lower()
        if rating not in ("again", "hard", "good", "easy"):
            self.send_json({"error": "Valutazione SRS non valida"}, 400)
            return
        target = safe_vault_path(VAULT_ROOT, rel)
        if not target or not target.is_file() or not rel.startswith("03 - Risorse/Note Atomiche/"):
            self.send_json({"error": "Nota atomica non trovata"}, 404)
            return
        updated = update_atomic_srs_fields(target, rating)
        payload = build_review_payload(VAULT_ROOT)
        self.send_json(
            {
                "ok": True,
                "path": rel,
                "updated": updated,
                "due_count": payload["due_count"],
                "avg_mastery": payload["avg_mastery"],
            }
        )

    def handle_save_reply(self, data: dict[str, Any]) -> None:
        job_id = (data.get("job_id") or "").strip()
        reply_text = (data.get("content") or "").strip()
        title = (data.get("title") or "").strip()
        target_kind = (data.get("target") or "fonti").strip().lower()
        if target_kind not in ("fonti", "inbox", "atomic"):
            target_kind = "fonti"

        if job_id and not reply_text:
            with STATE_LOCK:
                job = JOBS.get(job_id)
            if job:
                reply_text = (job.get("reply") or "").strip()
                if not title:
                    title = (job.get("label") or "").strip()

        if not reply_text:
            self.send_json({"error": "Contenuto da salvare vuoto"}, 400)
            return

        rel = save_structured_vault_note(
            VAULT_ROOT,
            title=title or "Sintesi Console AI",
            body_text=reply_text,
            target_kind=target_kind,
            source_tag="fonte/query-to-wiki",
        )
        append_knowledge_log(
            VAULT_ROOT,
            "query",
            Path(rel).stem,
            f"Salvata risposta AI da `wasdelo brain OS` in `[[{Path(rel).stem}]]`.",
        )
        self.send_json({"ok": True, "path": rel})

    def handle_capture_url(self, data: dict[str, Any]) -> None:
        url = (data.get("url") or "").strip()
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            self.send_json({"error": "Inserisci un URL valido (http:// o https://)"}, 400)
            return
        mode = data.get("mode", "ai")
        dest_key = data.get("destination", "auto")
        note_hint = (data.get("note") or "").strip()

        if mode == "save":
            page_title = fetch_url_title(url)
            body = f"- **URL:** {url}\n"
            if note_hint:
                body += f"- **Contesto wasdelo:** {note_hint}\n"
            if dest_key != "auto":
                body += f"- **Destinazione indicata:** {dest_key}\n"
            rel = create_inbox_capture_note(
                VAULT_ROOT,
                title=page_title,
                body_text=body,
                source_tag="fonte/web-clip",
            )
            append_knowledge_log(
                VAULT_ROOT,
                "capture",
                page_title,
                f"Catturato URL `{url}` in `[[{Path(rel).stem}]]`.",
            )
            self.send_json({"ok": True, "mode": "save", "path": rel, "title": page_title})
            return

        hint_line = f"\n- **Corso / destinazione suggerita:** {dest_key}" if dest_key != "auto" else ""
        note_line = f"\n- **Nota di wasdelo:** {note_hint}" if note_hint else ""
        prompt = (
            f"wasdelo ha catturato questo URL da `wasdelo brain OS`:\n- **URL:** {url}{hint_line}{note_line}\n\n"
            "Leggi il contenuto della pagina tramite gli strumenti web disponibili (`tavily_extract` o `web_fetch`), "
            "poi applica `.agents/skills/cattura-nota/SKILL.md`: crea una nota chiara e fedele in `03 - Risorse/Fonti/` "
            "(o `00 - Inbox/` se non accessibile), collegala alla MOC e al corso pertinenti, "
            "aggiorna `99 - Sistema/Log Conoscenza.md` e rispondi in italiano a wasdelo."
        )
        job = dispatch_agent_job(prompt, f"Cattura URL: {parsed.netloc}", "capture-url")
        self.send_json({"ok": True, "mode": "ai", "job": job})

    def handle_github_push(self, data: dict[str, Any]) -> None:
        msg = str(data.get("message") or "")
        try:
            res = push_current_version(VAULT_ROOT, msg)
            self.send_json(res)
        except Exception as exc:
            self.send_json({"error": _scrub_secrets(str(exc))}, 400)

    def handle_github_rename(self, data: dict[str, Any]) -> None:
        sha = str(data.get("hash") or "")
        title = str(data.get("title") or "")
        try:
            res = rename_git_version(VAULT_ROOT, sha, title, push_remote=True)
            self.send_json(res)
        except Exception as exc:
            self.send_json({"error": _scrub_secrets(str(exc))}, 400)

    def handle_mail_mark_read(self, data: dict[str, Any]) -> None:
        rel = (data.get("path") or "").strip()
        new_status = (data.get("status") or "letta").strip().lower()
        target = safe_vault_path(VAULT_ROOT, rel)
        if not target or not target.is_file() or not rel.startswith("03 - Risorse/Mail IED/"):
            self.send_json({"error": "Nota email non trovata"}, 404)
            return
        try:
            updated = update_mail_status(target, new_status)
            payload = build_mail_payload(VAULT_ROOT)
            self.send_json(
                {
                    "ok": True,
                    "path": rel,
                    "stato": updated,
                    "unread": payload["unread"],
                }
            )
        except Exception as exc:
            self.send_json({"error": str(exc)}, 400)

    def handle_graph_link(self, data: dict[str, Any]) -> None:
        source_path = (data.get("source_path") or "").strip()
        target_path = (data.get("target_path") or "").strip()
        try:
            res = add_bidirectional_wikilink(VAULT_ROOT, source_path, target_path)
            self.send_json(res)
        except Exception as exc:
            self.send_json({"error": str(exc)}, 400)

    def handle_whatsapp_start(self) -> None:
        try:
            mod = load_whatsapp_module(VAULT_ROOT)
            cfg = mod.load_config(VAULT_ROOT, bootstrap_docker=True)
            mod.init_or_start_session(cfg)
            self.send_json(build_whatsapp_status_payload(VAULT_ROOT))
        except Exception as exc:
            self.send_json({"error": str(exc)}, 500)

    def handle_whatsapp_groups(self, data: dict[str, Any]) -> None:
        raw_groups = data.get("groups") or []
        if not isinstance(raw_groups, list):
            self.send_json({"error": "Formato gruppi non valido"}, 400)
            return
        try:
            mod = load_whatsapp_module(VAULT_ROOT)
            cfg = mod.load_config(VAULT_ROOT, bootstrap_docker=True)
            cleaned = [
                {"id": str(g["id"]).strip(), "name": str(g.get("name") or g["id"]).strip()}
                for g in raw_groups
                if isinstance(g, dict) and g.get("id")
            ]
            cfg["monitored_groups"] = cleaned
            mod.save_config(VAULT_ROOT, cfg)
            self.send_json({"ok": True, "monitored_groups": cleaned, "status": build_whatsapp_status_payload(VAULT_ROOT)})
        except Exception as exc:
            self.send_json({"error": str(exc)}, 400)

    def handle_whatsapp_sync(self) -> None:
        try:
            mod = load_whatsapp_module(VAULT_ROOT)
            cfg = mod.load_config(VAULT_ROOT, bootstrap_docker=True)
            res = mod.sync_monitored_groups(VAULT_ROOT, cfg, limit=0)
            res["status"] = build_whatsapp_status_payload(VAULT_ROOT)
            self.send_json(res)
        except Exception as exc:
            self.send_json({"error": str(exc)}, 500)

    def handle_whatsapp_resync_history(self) -> None:
        try:
            mod = load_whatsapp_module(VAULT_ROOT)
            cfg = mod.load_config(VAULT_ROOT, bootstrap_docker=True)
            mod.resync_full_history(cfg)
            self.send_json(build_whatsapp_status_payload(VAULT_ROOT))
        except Exception as exc:
            self.send_json({"error": str(exc)}, 500)

    def handle_whatsapp_settings(self, data: dict[str, Any]) -> None:
        try:
            mod = load_whatsapp_module(VAULT_ROOT)
            cfg = mod.load_config(VAULT_ROOT, bootstrap_docker=True)
            cfg["ignore_noise"] = bool(data.get("ignore_noise"))
            mod.save_config(VAULT_ROOT, cfg)
            self.send_json({"ok": True, "status": build_whatsapp_status_payload(VAULT_ROOT)})
        except Exception as exc:
            self.send_json({"error": str(exc)}, 400)

    def handle_whatsapp_import_export(self, data: dict[str, Any]) -> None:
        filename = str(data.get("filename") or "chat.txt").strip()
        b64_raw = str(data.get("content_b64") or "").strip()
        if not b64_raw:
            self.send_json({"error": "Contenuto file mancante."}, 400)
            return
        if "," in b64_raw and b64_raw.startswith("data:"):
            b64_raw = b64_raw.split(",", 1)[1]
        try:
            raw_bytes = base64.b64decode(b64_raw, validate=False)
            mod = load_whatsapp_module(VAULT_ROOT)
            cfg = mod.load_config(VAULT_ROOT, bootstrap_docker=True)
            mon = cfg.get("monitored_groups") or []
            gname = str(data.get("group_name") or (mon[0].get("name") if mon else "")).strip()
            gid = str(data.get("group_id") or (mon[0].get("id") if mon else "")).strip()
            res = mod.import_whatsapp_export(VAULT_ROOT, cfg, gname, gid, filename, raw_bytes)
            res["status"] = build_whatsapp_status_payload(VAULT_ROOT)
            self.send_json(res)
        except Exception as exc:
            self.send_json({"error": str(exc)}, 400)

    def handle_whatsapp_catalog_ai(self) -> None:
        prompt = (
            "Analizza i messaggi recenti importati dai gruppi WhatsApp in `03 - Risorse/WhatsApp/` "
            "seguendo `.agents/skills/sync-whatsapp/SKILL.md`: estrai scadenze, date di lezione, link utili, "
            "PDF allegati o spunti importanti per i corsi in `03 - Risorse/Fonti/` o i progetti in `01 - Progetti/`, "
            "aggiorna le note pertinenti senza esporre numeri privati su GitHub, "
            "registra un breve riepilogo in `99 - Sistema/Log Conoscenza.md` e rispondi in italiano a wasdelo."
        )
        job = dispatch_agent_job(prompt, "Cataloga WhatsApp AI", "whatsapp-ai")
        self.send_json({"ok": True, "job": job})

    def handle_whatsapp_webhook(self, data: Any) -> None:
        if not isinstance(data, dict):
            self.send_json({"ok": True, "ignored": True})
            return
        try:
            mod = load_whatsapp_module(VAULT_ROOT)
            cfg = mod.load_config(VAULT_ROOT, bootstrap_docker=False)
            res = mod.ingest_webhook_event(VAULT_ROOT, cfg, data)
            self.send_json(res)
        except Exception as exc:
            self.send_json({"ok": False, "error": str(exc)}, 200)


def run_self_test() -> int:
    passed = 0
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "MockVault"
        for d in [
            "00 - Inbox",
            "01 - Progetti",
            "02 - Aree/Comunicazione",
            "03 - Risorse/Fonti",
            "03 - Risorse/Note Atomiche",
            "05 - Daily",
            "99 - Sistema/Allegati/Test",
        ]:
            (root / d).mkdir(parents=True, exist_ok=True)
        (root / ".obsidian").mkdir(exist_ok=True)
        (root / ".obsidian/secret.md").write_text("hidden", encoding="utf-8")

        (root / "99 - Sistema/Sync Moodle IED.md").write_text(
            "---\ntipo: sistema\nultimo_sync: 2026-12-07\n---\n\n# Sync Moodle\n",
            encoding="utf-8",
        )
        (root / "03 - Risorse/Fonti/Corso - Test.md").write_text(
            "---\ntipo: corso\ndocente_o_piattaforma: \"Prof Test\"\n---\n\n# Corso — Test\n- [[Nota Test]]\n- [[Schema.pdf]]\n",
            encoding="utf-8",
        )
        (root / "03 - Risorse/Note Atomiche/Nota Test.md").write_text(
            "---\ntipo: atomica\ntags:\n  - stato/bozza\n---\n\n# Nota Test\nContenuto di test.\n",
            encoding="utf-8",
        )
        pdf = root / "99 - Sistema/Allegati/Test/Schema.pdf"
        pdf.write_bytes(b"%PDF-1.4 mock content")

        assert safe_vault_path(root, "../etc/passwd") is None, "traversal allowed"
        assert safe_vault_path(root, ".obsidian/secret.md") is None, "dotfile allowed"
        assert safe_vault_path(root, "03 - Risorse/Note Atomiche/Nota Test.md") is not None
        passed += 1

        assert sanitize_filename('a:b/c\\d?"e.pdf') == "a_b_c_d__e.pdf"
        passed += 1

        idx = scan_vault(root)
        assert idx["moodle_last_sync"] == "2026-12-07", f"sync mismatch: {idx['moodle_last_sync']}"
        assert len(idx["courses"]) == 1 and idx["courses"][0]["schema_pdf"]["title"] == "Schema.pdf"
        assert "Nota Test" in idx["stem_map"] and "Schema.pdf" in idx["stem_map"]
        assert not any(".obsidian" in n["path"] for n in idx["notes"])
        passed += 1

        digest = sha256_file(pdf)
        assert digest and find_duplicate_attachment(root, digest) == "99 - Sistema/Allegati/Test/Schema.pdf"
        passed += 1

        rel_inbox = create_inbox_capture_note(root, "Prova Inbox", "Testo nota", ["Schema.pdf"])
        assert (root / rel_inbox).is_file()
        rel_daily = save_or_append_daily(root, "Task 1", "Dettaglio")
        assert (root / rel_daily).is_file() and "Task 1" in (root / rel_daily).read_text(encoding="utf-8")
        passed += 1

        before = mark_activity()
        hb = root / ".runtime_hb"
        hb.write_text("hb", encoding="utf-8")
        future_ts = before + 30.0
        os.utime(hb, (future_ts, future_ts))
        assert effective_last_activity(hb) >= future_ts - 1.0
        passed += 1

        (root / "99 - Sistema/Log Conoscenza.md").write_text(
            "---\ntipo: sistema\n---\n\n# Log\n", encoding="utf-8"
        )
        atomic_file = root / "03 - Risorse/Note Atomiche/Nota Test.md"
        srs_res = update_atomic_srs_fields(atomic_file, "good")
        assert srs_res["intervallo_giorni"] == 3 and srs_res["padronanza"] == 1
        rev = build_review_payload(root)
        assert rev["total"] == 1 and rev["cards"][0]["padronanza"] == 1
        passed += 1

        graph = build_graph_payload(root)
        assert len(graph["nodes"]) >= 2 and any(
            e["source"].endswith("Corso - Test.md") or e["target"].endswith("Corso - Test.md")
            for e in graph["edges"]
        )
        assert len(graph["clusters"]) == 1
        assert graph["stats"]["knowledge_nodes"] >= 2
        nota_node = next(n for n in graph["nodes"] if n["path"].endswith("Nota Test.md"))
        assert nota_node["course_id"] == graph["clusters"][0]["id"]
        assert nota_node["padronanza"] == 1
        passed += 1

        saved_rel = save_structured_vault_note(root, "Risposta Test", "Contenuto utile", "fonti")
        append_knowledge_log(root, "query", "Risposta Test", "Salvata in test")
        assert (root / saved_rel).is_file()
        assert "Risposta Test" in (root / "99 - Sistema/Log Conoscenza.md").read_text(encoding="utf-8")
        passed += 1

        git_dir = Path(tmp) / "MockGitVault"
        git_dir.mkdir(parents=True, exist_ok=True)
        run_git(git_dir, ["init", "-b", "main"])
        run_git(git_dir, ["config", "user.name", "wasdelo"])
        run_git(git_dir, ["config", "user.email", "wasdelo@users.noreply.github.com"])
        (git_dir / "Nota1.md").write_text("# Uno\n", encoding="utf-8")
        run_git(git_dir, ["add", "-A"])
        run_git(git_dir, ["commit", "-m", "Versione 1"])
        first_sha = run_git(git_dir, ["rev-parse", "HEAD"]).stdout.strip()
        (git_dir / "Nota2.md").write_text("# Due\n", encoding="utf-8")
        run_git(git_dir, ["add", "-A"])
        run_git(git_dir, ["commit", "-m", "Versione 2"])
        gh_before = build_github_payload(git_dir)
        assert gh_before["is_repo"] and gh_before["version_count"] == 2 and gh_before["pending_count"] == 0
        rename_git_version(git_dir, first_sha, "Versione 1 Rinominata", push_remote=False)
        gh_after = build_github_payload(git_dir)
        assert gh_after["version_count"] == 2 and gh_after["pending_count"] == 0
        assert gh_after["versions"][-1]["title"] == "Versione 1 Rinominata"
        assert gh_after["versions"][0]["title"] == "Versione 2"

        saved_env = {
            k: os.environ.get(k)
            for k in ("HTTPS_PROXY", "HTTP_PROXY", "GIT_SSL_CAINFO", "CURL_CA_BUNDLE")
        }
        try:
            os.environ["HTTPS_PROXY"] = "http://127.0.0.1:51167"
            os.environ["HTTP_PROXY"] = "http://proxy.example.com:8080"
            os.environ["GIT_SSL_CAINFO"] = "/var/folders/x/T/proxy_cert_123.pem"
            os.environ["CURL_CA_BUNDLE"] = "/tmp/exebox-cert-999.crt"
            cleaned_env = _git_env()
            assert "HTTPS_PROXY" not in cleaned_env
            assert "GIT_SSL_CAINFO" not in cleaned_env
            assert "CURL_CA_BUNDLE" not in cleaned_env
            assert cleaned_env.get("HTTP_PROXY") == "http://proxy.example.com:8080"
        finally:
            for k, old_val in saved_env.items():
                if old_val is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = old_val
        passed += 1

        mail_dir = root / "03 - Risorse/Mail IED"
        mail_dir.mkdir(parents=True, exist_ok=True)
        mail_note = mail_dir / "2026-12-10 - Test Mail.md"
        mail_note.write_text(
            '---\ntipo: mail-ied\nmessage_id: "abc123"\nmittente: "Staff IED"\n'
            'data: "2026-12-10 09:44"\ncategoria: "Eventi & Workshop"\nstato: da-leggere\n---\n\n'
            '# ✉️ Test Mail\n\n## 📄 Contenuto\n\nTesto della comunicazione.\n\n'
            '## 📎 Allegati\n\n- [[Schema.pdf]]\n',
            encoding="utf-8",
        )
        mail_payload = build_mail_payload(root)
        assert mail_payload["total"] == 1 and mail_payload["unread"] == 1
        assert mail_payload["messages"][0]["attachments"][0]["is_pdf"] is True
        update_mail_status(mail_note, "letta")
        assert build_mail_payload(root)["unread"] == 0
        passed += 1

        corso2 = root / "03 - Risorse/Fonti/Corso - Secondo.md"
        corso2.write_text("---\ntipo: corso\n---\n\n# Corso — Secondo\n", encoding="utf-8")
        link_res = add_bidirectional_wikilink(
            root,
            "03 - Risorse/Note Atomiche/Nota Test.md",
            "03 - Risorse/Fonti/Corso - Secondo.md",
        )
        assert link_res["added_forward"] is True and link_res["added_backward"] is True
        assert link_res["already_linked"] is False
        assert "[[Corso - Secondo]]" in atomic_file.read_text(encoding="utf-8")
        assert "[[Nota Test]]" in corso2.read_text(encoding="utf-8")
        assert link_res["graph"]["stats"]["cross_course_edges"] >= 1
        link_again = add_bidirectional_wikilink(
            root,
            "03 - Risorse/Note Atomiche/Nota Test.md",
            "03 - Risorse/Fonti/Corso - Secondo.md",
        )
        assert link_again["already_linked"] is True
        passed += 1

        wa_dir = root / "03 - Risorse/WhatsApp"
        wa_dir.mkdir(parents=True, exist_ok=True)
        wa_note = wa_dir / "2026-12-15 - Gruppo Master.md"
        wa_note.write_text(
            '---\ntipo: whatsapp\ngruppo: "Gruppo Master"\ndata: "2026-12-15"\n'
            'messaggi_salvati: 2\ntags:\n  - fonte/whatsapp\n---\n\n# 💬 Gruppo Master — 2026-12-15\n\nContenuto test.\n',
            encoding="utf-8",
        )
        wa_idx = scan_vault(root)
        assert any(n["category"] == "whatsapp" and n["path"].endswith("Gruppo Master.md") for n in wa_idx["notes"])
        wa_graph = build_graph_payload(root)
        wa_gnode = next(n for n in wa_graph["nodes"] if n["path"].endswith("Gruppo Master.md"))
        assert wa_gnode["is_noise"] is True
        passed += 1

        native_job = run_native_job("Test Native", "lint-ai", lambda: {"ok": True, "reply": "ok-native"})
        for _ in range(25):
            if JOBS.get(native_job["id"], {}).get("status") != "running":
                break
            time.sleep(0.05)
        assert JOBS[native_job["id"]]["status"] == "done"
        assert JOBS[native_job["id"]]["reply"] == "ok-native"
        passed += 1

        wa_mod = load_whatsapp_module(VAULT_ROOT)
        assert callable(getattr(wa_mod, "resync_full_history", None))
        assert callable(getattr(wa_mod, "import_whatsapp_export", None))

        schema_mod = load_schema_module(VAULT_ROOT)
        assert callable(getattr(schema_mod, "generate_schemas", None))
        schema_course = schema_mod.collect_course_bundle(
            root / "03 - Risorse/Fonti/Corso - Test.md", root
        )
        assert "<title>Schema Riassuntivo" in schema_mod.render_course_html(schema_course)
        passed += 1

    print(f"wasdelo brain OS self-test: {passed}/15 PASS")
    return 0


def main() -> int:
    if "--self-test" in sys.argv:
        return run_self_test()

    init_jobs_from_state()
    ThreadingHTTPServer.allow_reuse_address = True
    server = ThreadingHTTPServer((HOST, PORT), BrainRequestHandler)
    stop_event = threading.Event()
    write_pid_file()

    def handle_signal(_signum: int, _frame: Any) -> None:
        stop_event.set()
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)
    threading.Thread(target=idle_watchdog, args=(server, stop_event), daemon=True).start()

    print(
        f"[wasdelo brain OS] Listening on http://{HOST}:{PORT} (vault: {VAULT_ROOT}, idle_timeout: {IDLE_TIMEOUT_SEC}s)",
        file=sys.stderr,
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop_event.set()
        server.server_close()
        remove_pid_file()
    return 0


if __name__ == "__main__":
    sys.exit(main())
