#!/usr/bin/env python3
"""
Saki AI All-in-One Browser Launcher
Starts Ollama (if available), FastAPI backend (127.0.0.1:8000), and Next.js frontend
(127.0.0.1:3000) silently in the background with zero flashing terminal windows,
waits for health readiness, and opens Saki directly in the user's web browser.
"""

import os
import re
import signal
import sys
import time
import shutil
import socket
import subprocess
import urllib.request
import webbrowser

try:
    import psutil  # type: ignore
except ImportError:  # pragma: no cover
    psutil = None  # type: ignore

from backend.core.process_supervisor import (
    SakiProcessSupervisor,
    create_windows_shortcut_silent,
    find_listening_pids,
    hidden_subprocess_kwargs,
    terminate_process_tree,
)

ROOT_DIR = os.path.abspath(os.path.dirname(__file__))
DATA_DIR = os.path.join(ROOT_DIR, "data")
LOGS_DIR = os.path.join(DATA_DIR, "logs")
VENV_DIR = os.path.join(ROOT_DIR, "venv")
VENV_PYTHON = (
    os.path.join(VENV_DIR, "Scripts", "python.exe")
    if os.name == "nt"
    else os.path.join(VENV_DIR, "bin", "python")
)
VENV_PYTHONW = os.path.join(VENV_DIR, "Scripts", "pythonw.exe")
FRONTEND_DIR = os.path.join(ROOT_DIR, "frontend")
NODE_MODULES = os.path.join(FRONTEND_DIR, "node_modules")
BACKEND_HOST = "127.0.0.1"
BACKEND_PORT = 8000
FRONTEND_PORT = 3000
APP_URL = f"http://localhost:{FRONTEND_PORT}"


def _win_hidden_kwargs(detached: bool = False) -> dict:
    """Returns Windows subprocess kwargs that suppress console windows cleanly."""
    return hidden_subprocess_kwargs(detached=detached)


def _safe_print(msg: str) -> None:
    try:
        if sys.stdout is not None:
            print(msg, flush=True)
    except Exception:
        pass


def check_and_setup_venv():
    if not os.path.exists(VENV_DIR) or not os.path.exists(VENV_PYTHON):
        _safe_print("[*] Virtual environment 'venv' not found. Creating venv...")
        kw = _win_hidden_kwargs()
        subprocess.run([sys.executable, "-m", "venv", VENV_DIR], check=True, **kw)
        _safe_print("[*] Installing Python requirements...")
        subprocess.run([VENV_PYTHON, "-m", "pip", "install", "--upgrade", "pip"], check=True, **kw)
        subprocess.run(
            [VENV_PYTHON, "-m", "pip", "install", "-r", os.path.join(ROOT_DIR, "requirements.txt")],
            check=True,
            **kw,
        )


def check_and_setup_frontend():
    if not os.path.exists(NODE_MODULES):
        _safe_print("[*] Frontend node_modules not found. Running npm install...")
        npm_cmd = shutil.which("npm.cmd") or shutil.which("npm") or ("npm.cmd" if os.name == "nt" else "npm")
        subprocess.run([npm_cmd, "install"], cwd=FRONTEND_DIR, check=True, **_win_hidden_kwargs())


def _is_http_ready(url: str, timeout: float = 1.5) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return resp.status in (200, 304, 307)
    except Exception:
        return False


def _is_port_in_use(port: int, timeout: float = 0.08) -> bool:
    for family, host in ((socket.AF_INET, BACKEND_HOST), (socket.AF_INET6, "::1")):
        try:
            with socket.socket(family, socket.SOCK_STREAM) as s:
                s.settimeout(timeout)
                rc = s.connect_ex((host, port))
                if rc == 0:
                    return True
                if rc == 10013:  # WinError 10013 WSAEACCES in restricted sandbox -> let HTTP check decide
                    return True
        except PermissionError:
            return True
        except Exception:
            continue
    return False


def _free_port_if_needed(port: int, role: str | None = None) -> None:
    pids = find_listening_pids(port)
    for pid in pids:
        terminate_process_tree(
            pid,
            only_if_saki_owned=True,
            root_dir=ROOT_DIR,
            expected_role=role,
        )


def _has_fresh_prod_build() -> bool:
    dot_next = os.path.join(FRONTEND_DIR, ".next")
    build_id = os.path.join(dot_next, "BUILD_ID")
    prerender = os.path.join(dot_next, "prerender-manifest.json")
    if not (os.path.isfile(build_id) and os.path.isfile(prerender)):
        return False
    build_mtime = os.path.getmtime(build_id)
    for rel in ("next.config.ts", "package.json"):
        cfg = os.path.join(FRONTEND_DIR, rel)
        if os.path.isfile(cfg) and os.path.getmtime(cfg) > build_mtime:
            return False
    src_dir = os.path.join(FRONTEND_DIR, "src")
    if os.path.isdir(src_dir):
        for dirpath, _, filenames in os.walk(src_dir):
            for fn in filenames:
                try:
                    if os.path.getmtime(os.path.join(dirpath, fn)) > build_mtime:
                        return False
                except OSError:
                    continue
    return True


def _next_command(subcommand: str) -> list[str]:
    """Invokes Next.js directly via node.exe when available to avoid cmd.exe/npm.cmd terminal flashes."""
    node_exe = shutil.which("node")
    next_bin = os.path.join(FRONTEND_DIR, "node_modules", "next", "dist", "bin", "next")
    if node_exe and os.path.isfile(next_bin):
        args = [node_exe, next_bin, subcommand]
        if subcommand in ("start", "dev"):
            args.extend(["-H", BACKEND_HOST, "-p", str(FRONTEND_PORT)])
        return args
    npm_bin = "npm.cmd" if os.name == "nt" else "npm"
    return [npm_bin, "run", subcommand]


def _ensure_frontend_prod_build() -> bool:
    if _has_fresh_prod_build():
        return True
    os.makedirs(DATA_DIR, exist_ok=True)
    build_log = os.path.join(DATA_DIR, "frontend_build.log")
    try:
        with open(build_log, "w", encoding="utf-8", errors="replace") as bf:
            res = subprocess.run(
                _next_command("build"),
                cwd=FRONTEND_DIR,
                stdout=bf,
                stderr=bf,
                timeout=180,
                **_win_hidden_kwargs(),
            )
        return res.returncode == 0 and _has_fresh_prod_build()
    except Exception:
        return False


def check_ollama_service():
    """Ensure local Ollama runtime is started silently in background without blocking UI startup."""
    if _is_port_in_use(11434) and _is_http_ready("http://127.0.0.1:11434/api/tags", timeout=0.6):
        _safe_print("[OK] Local Ollama runtime detected on port 11434.")
        return

    local_ollama = (
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Ollama\ollama.exe")
        if os.name == "nt"
        else shutil.which("ollama")
    )
    if os.name == "nt" and local_ollama and os.path.isfile(local_ollama):
        _safe_print("[*] Starting Ollama local model runtime silently in background...")
        try:
            subprocess.Popen(
                [local_ollama, "serve"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                **_win_hidden_kwargs(detached=True),
            )
        except Exception as exc:
            _safe_print(f"[!] Could not auto-start Ollama ({exc}); Gemini/fallback will be used if configured.")
    else:
        _safe_print("[!] Ollama not detected on port 11434; Gemini/fallback provider will be used if configured.")


def _refresh_desktop_shortcut() -> None:
    """Updates Desktop shortcut silently once via wscript.exe (never flashes PowerShell or cmd.exe)."""
    if os.name != "nt":
        return
    flag_file = os.path.join(DATA_DIR, "browser_shortcut.flag")
    force_refresh = "--refresh-shortcut" in sys.argv
    if not force_refresh and os.path.isfile(flag_file):
        try:
            with open(flag_file, "r", encoding="utf-8") as ff:
                if ff.read().strip() == ROOT_DIR:
                    return
        except Exception:
            pass
    try:
        icon_path = os.path.join(DATA_DIR, "assets", "saki_icon.ico")
        target_exe = VENV_PYTHONW if os.path.isfile(VENV_PYTHONW) else VENV_PYTHON
        target_args = f'"{os.path.join(ROOT_DIR, "start_saki.py")}" --monitor'
        candidates = []
        for cand in (
            os.path.join(os.environ.get("USERPROFILE", ""), "Desktop"),
            os.path.join(os.environ.get("USERPROFILE", ""), "OneDrive", "Desktop"),
        ):
            if cand and os.path.isdir(cand) and cand not in candidates:
                candidates.append(cand)
        created_any = False
        for d in candidates:
            lnk_path = os.path.join(d, "Saki AI Companion.lnk")
            if create_windows_shortcut_silent(
                lnk_path=lnk_path,
                target_path=target_exe,
                arguments=target_args,
                working_dir=ROOT_DIR,
                icon_path=icon_path,
                description="Launch Saki AI in Browser (Popup-Free Supervised Services)",
                window_style=7,
            ):
                created_any = True
        if created_any:
            os.makedirs(DATA_DIR, exist_ok=True)
            with open(flag_file, "w", encoding="utf-8") as ff:
                ff.write(ROOT_DIR)
    except Exception:
        pass


def stop_managed_services() -> None:
    """Gracefully stop any Saki-owned services recorded in the supervisor PID manifest."""
    sup = SakiProcessSupervisor(
        root_dir=ROOT_DIR,
        logs_dir=LOGS_DIR,
        backend_host=BACKEND_HOST,
        backend_port=BACKEND_PORT,
        frontend_port=FRONTEND_PORT,
    )
    tracked = sup.manifest.tracked_pids()
    for name, meta in list(sup.manifest.load().items()):
        pid = meta.get("pid") if isinstance(meta, dict) else None
        if isinstance(pid, int) and pid > 0:
            terminate_process_tree(
                pid,
                only_if_saki_owned=False,
                root_dir=ROOT_DIR,
                tracked_pids=tracked,
            )
        sup.manifest.unregister(name)
    sup.clear_stale_port_if_owned(BACKEND_PORT, "backend")
    sup.clear_stale_port_if_owned(FRONTEND_PORT, "frontend")


def launch_all():
    if "--stop" in sys.argv:
        stop_managed_services()
        return

    console_mode = "--console" in sys.argv
    force_restart = "--restart" in sys.argv
    monitor_mode = ("--monitor" in sys.argv or console_mode) and ("--no-monitor" not in sys.argv)
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(LOGS_DIR, exist_ok=True)

    _safe_print("\n[*] Launching Saki AI (Browser Mode)...")
    check_ollama_service()

    backend_url = f"http://{BACKEND_HOST}:{BACKEND_PORT}/"
    frontend_url = f"http://{BACKEND_HOST}:{FRONTEND_PORT}"

    # Fast reuse if both services are already healthy and --restart wasn't requested
    if not force_restart and not console_mode:
        if (
            _is_port_in_use(BACKEND_PORT)
            and _is_port_in_use(FRONTEND_PORT)
            and _is_http_ready(backend_url, timeout=0.6)
            and _is_http_ready(frontend_url, timeout=0.6)
        ):
            _safe_print("[OK] Saki backend and frontend are already running cleanly. Opening browser...")
            webbrowser.open(APP_URL)
            _refresh_desktop_shortcut()
            return

    sup = SakiProcessSupervisor(
        root_dir=ROOT_DIR,
        logs_dir=LOGS_DIR,
        backend_host=BACKEND_HOST,
        backend_port=BACKEND_PORT,
        frontend_port=FRONTEND_PORT,
    )
    if monitor_mode:
        sup.register_atexit()

    def _start_backend_service():
        cmd = [VENV_PYTHON, "-m", "uvicorn", "backend.main:app", "--host", BACKEND_HOST, "--port", str(BACKEND_PORT)]
        proc = sup.spawn_managed(
            "backend",
            cmd,
            cwd=ROOT_DIR,
            logger=sup.backend_logger,
            port=BACKEND_PORT,
            detached=(not monitor_mode),
        )
        sup.backend_proc = proc
        return proc

    def _start_frontend_service():
        use_prod = _ensure_frontend_prod_build()
        fe_script = "start" if use_prod else "dev"
        proc = sup.spawn_managed(
            "frontend",
            _next_command(fe_script),
            cwd=FRONTEND_DIR,
            logger=sup.frontend_logger,
            port=FRONTEND_PORT,
            detached=(not monitor_mode),
        )
        sup.frontend_proc = proc
        return proc

    be_needed = force_restart or console_mode or not (_is_port_in_use(BACKEND_PORT) and _is_http_ready(backend_url, timeout=0.6))
    fe_needed = force_restart or console_mode or not (_is_port_in_use(FRONTEND_PORT) and _is_http_ready(frontend_url, timeout=0.6))

    if be_needed:
        ok, err_msg = sup.clear_stale_port_if_owned(BACKEND_PORT, "backend")
        if not ok:
            _safe_print(f"[!] {err_msg}")
            return
        _start_backend_service()

    if fe_needed:
        ok, err_msg = sup.clear_stale_port_if_owned(FRONTEND_PORT, "frontend")
        if not ok:
            _safe_print(f"[!] {err_msg}")
            sup.stop_all()
            return
        _start_frontend_service()

    # Wait concurrently until both services are listening cleanly
    for _ in range(180):
        be_ok = _is_port_in_use(BACKEND_PORT) and _is_http_ready(backend_url, timeout=0.5)
        fe_ok = _is_port_in_use(FRONTEND_PORT) and _is_http_ready(frontend_url, timeout=0.5)
        if be_ok and fe_ok:
            break
        time.sleep(0.2)

    _safe_print(f"[*] Opening Saki AI in your browser at {APP_URL} ...")
    webbrowser.open(APP_URL)
    _refresh_desktop_shortcut()

    if not monitor_mode or not (be_needed or fe_needed):
        return

    def _restart_service(name: str):
        if name == "backend":
            sup.clear_stale_port_if_owned(BACKEND_PORT, "backend")
            return _start_backend_service()
        if name == "frontend":
            sup.clear_stale_port_if_owned(FRONTEND_PORT, "frontend")
            return _start_frontend_service()
        return None

    def _handle_sig(*_args):
        sup.stop_all()

    for sig_name in ("SIGINT", "SIGTERM"):
        sig = getattr(signal, sig_name, None)
        if sig is not None:
            try:
                signal.signal(sig, _handle_sig)
            except Exception:
                pass

    try:
        sup.monitor_loop(restart_fn=_restart_service, poll_interval=2.0, max_restarts_per_service=3)
    except KeyboardInterrupt:
        pass
    finally:
        sup.stop_all()


if __name__ == "__main__":
    check_and_setup_venv()
    check_and_setup_frontend()
    launch_all()
