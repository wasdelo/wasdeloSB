#!/usr/bin/env python3
"""Workspace-scoped lifecycle manager for wasdelo brain OS."""

from __future__ import annotations

import json
import os
import select
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

HOST = os.environ.get("WASDELO_UI_HOST", "127.0.0.1")
PORT = int(os.environ.get("WASDELO_UI_PORT", "4321"))
VAULT_ROOT = Path(__file__).resolve().parents[2]
BRAIN_OS_DIR = VAULT_ROOT / ".agents/brain-os"
RUNTIME_DIR = Path(os.environ.get("WASDELO_UI_DATA_DIR", str(BRAIN_OS_DIR / ".runtime")))
PID_FILE = RUNTIME_DIR / "server.pid"
HEARTBEAT_FILE = RUNTIME_DIR / "workspace_heartbeat"
PAUSED_FILE = RUNTIME_DIR / "paused"
LOG_FILE = RUNTIME_DIR / "server.log"
AGENT_ENV_FILE = RUNTIME_DIR / "agent_env.json"


def drain_hook_stdin() -> None:
    try:
        if sys.stdin.isatty():
            return
        ready, _, _ = select.select([sys.stdin], [], [], 0.05)
        if ready:
            sys.stdin.read()
    except Exception:
        pass


def ensure_runtime_dir() -> None:
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(RUNTIME_DIR, 0o700)


def is_port_open(host: str = HOST, port: int = PORT, timeout: float = 0.2) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def read_pid() -> int | None:
    try:
        if not PID_FILE.is_file():
            return None
        raw = PID_FILE.read_text(encoding="utf-8").strip()
        return int(raw) if raw.isdigit() else None
    except OSError:
        return None


def pid_alive(pid: int | None) -> bool:
    if pid is None or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def touch_heartbeat() -> None:
    ensure_runtime_dir()
    HEARTBEAT_FILE.write_text(str(time.time()), encoding="utf-8")
    os.chmod(HEARTBEAT_FILE, 0o600)


def sync_agent_env() -> None:
    ls_addr = os.environ.get("ANTIGRAVITY_LS_ADDRESS", "").strip()
    if not ls_addr:
        return
    ensure_runtime_dir()
    payload: dict[str, str] = {
        "ANTIGRAVITY_LS_ADDRESS": ls_addr,
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    csrf = os.environ.get("ANTIGRAVITY_CSRF_TOKEN", "").strip()
    if csrf:
        payload["ANTIGRAVITY_CSRF_TOKEN"] = csrf
    proj = os.environ.get("ANTIGRAVITY_PROJECT_ID", "").strip()
    if proj:
        payload["ANTIGRAVITY_PROJECT_ID"] = proj
    AGENT_ENV_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    os.chmod(AGENT_ENV_FILE, 0o600)


def start_server_detached() -> None:
    if is_port_open():
        return
    server_script = BRAIN_OS_DIR / "server.py"
    if not server_script.is_file():
        return
    ensure_runtime_dir()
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
    env.update(
        {
            "SECOND_BRAIN_VAULT": str(VAULT_ROOT),
            "WASDELO_UI_HOST": HOST,
            "WASDELO_UI_PORT": str(PORT),
            "WASDELO_UI_DATA_DIR": str(RUNTIME_DIR),
            "WASDELO_IDLE_TIMEOUT": os.environ.get("WASDELO_IDLE_TIMEOUT", "900"),
        }
    )
    log_fh = LOG_FILE.open("a", encoding="utf-8")
    try:
        os.chmod(LOG_FILE, 0o600)
    except OSError:
        pass
    try:
        subprocess.Popen(
            [sys.executable, str(server_script)],
            cwd=str(VAULT_ROOT),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=log_fh,
            stderr=log_fh,
            close_fds=True,
            start_new_session=True,
        )
        deadline = time.time() + 1.5
        while time.time() < deadline:
            if is_port_open():
                break
            time.sleep(0.1)
    finally:
        log_fh.close()


def cmd_ensure() -> int:
    try:
        PAUSED_FILE.unlink(missing_ok=True)
        touch_heartbeat()
        sync_agent_env()
        start_server_detached()
    except Exception:
        pass
    print("{}")
    return 0


def cmd_touch() -> int:
    try:
        touch_heartbeat()
        sync_agent_env()
        if not PAUSED_FILE.exists() and not is_port_open():
            start_server_detached()
    except Exception:
        pass
    print("{}")
    return 0


def cmd_stop(hook_mode: bool = False) -> int:
    ensure_runtime_dir()
    PAUSED_FILE.write_text(time.strftime("%Y-%m-%d %H:%M:%S"), encoding="utf-8")
    os.chmod(PAUSED_FILE, 0o600)

    pid = read_pid()
    stopped = False
    if pid_alive(pid):
        try:
            os.kill(pid, signal.SIGTERM)
            deadline = time.time() + 2.0
            while time.time() < deadline:
                if not pid_alive(pid):
                    break
                time.sleep(0.1)
            stopped = not pid_alive(pid)
        except OSError:
            stopped = False
    elif not is_port_open():
        stopped = True

    if not pid_alive(pid):
        PID_FILE.unlink(missing_ok=True)

    if hook_mode:
        print("{}")
    else:
        state = "stopped" if not is_port_open() else f"still running (pid={pid})"
        print(json.dumps({"ok": stopped or not is_port_open(), "status": state, "paused": True}))
    return 0


def cmd_status() -> int:
    pid = read_pid()
    alive = pid_alive(pid)
    port_up = is_port_open()
    paused = PAUSED_FILE.exists()
    if port_up:
        msg = f"running pid={pid or 'unknown'} port={PORT}"
    elif alive:
        msg = f"starting pid={pid}"
    else:
        msg = "stopped"
    if paused:
        msg += " (paused)"
    print(msg)
    return 0


def main() -> int:
    args = sys.argv[1:]
    hook_mode = "--hook" in args
    cmd = next((a for a in args if not a.startswith("-")), "status")

    if cmd in ("ensure", "touch"):
        drain_hook_stdin()
        try:
            return cmd_ensure() if cmd == "ensure" else cmd_touch()
        except Exception:
            print("{}")
            return 0
    if cmd == "stop":
        return cmd_stop(hook_mode=hook_mode)
    if cmd == "status":
        return cmd_status()

    print(f"Uso: {Path(__file__).name} [ensure|touch|stop|status]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
