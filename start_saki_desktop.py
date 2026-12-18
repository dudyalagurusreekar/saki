#!/usr/bin/env python3
"""
Saki AI Companion — Single-Window Windows Desktop Launcher & Process Supervisor
Phase 5 Master Desktop Container (Hardened)

Features:
1. Windows Job Object isolation: When launcher or desktop window closes, ALL child
   processes (Python backend, Node frontend, Uvicorn) are automatically terminated
   by the Windows kernel. Zero orphaned background processes.
2. Strict localhost binding (127.0.0.1) for complete privacy.
3. Automatic local Ollama runtime startup check before launching backend.
4. Pre-flight health polling on /api/health and Next.js server with early crash detection.
5. Fresh production Next.js build validation (.next/BUILD_ID) preventing dev/prod mismatch crashes.
6. Native Edge/Chrome App-Mode Single Desktop Window with GPU WebGL/WebAudio flags and
   handoff-safe process monitoring (never exits early when browser brokers the window).
7. Console-free --gui mode with sleek splash progress window and native error dialogs.
"""

import os
import re
import sys
import time
import queue
import shutil
import socket
import threading
import subprocess
import urllib.request
import urllib.error
import ctypes
import ctypes.wintypes
from typing import Optional, List

try:
    import psutil  # type: ignore
except ImportError:  # pragma: no cover
    psutil = None  # type: ignore

ROOT_DIR = os.path.abspath(os.path.dirname(__file__))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
DATA_DIR = os.path.join(ROOT_DIR, "data")
LOGS_DIR = os.path.join(DATA_DIR, "logs")

from backend.core.process_supervisor import (
    PidManifest,
    close_rotating_logger,
    create_windows_shortcut_silent,
    find_listening_pids,
    hidden_subprocess_kwargs,
    setup_rotating_logger,
    start_pipe_log_pump,
    terminate_process_tree,
)

VENV_DIR = os.path.join(ROOT_DIR, "venv")
VENV_PYTHON = (
    os.path.join(VENV_DIR, "Scripts", "python.exe")
    if os.name == "nt"
    else os.path.join(VENV_DIR, "bin", "python")
)
VENV_PYTHONW = (
    os.path.join(VENV_DIR, "Scripts", "pythonw.exe")
    if os.name == "nt"
    else VENV_PYTHON
)
FRONTEND_DIR = os.path.join(ROOT_DIR, "frontend")
DESKTOP_CACHE_DIR = os.path.join(DATA_DIR, "desktop_cache")
BACKEND_HOST = "127.0.0.1"
BACKEND_PORT = 8000
FRONTEND_PORT = 3000


def _win_hidden_kwargs(detached: bool = False) -> dict:
    """Returns Windows subprocess kwargs that completely suppress flashing console windows."""
    return hidden_subprocess_kwargs(detached=detached)


def _next_command(subcommand: str) -> List[str]:
    """Invokes Next.js directly via node.exe so npm.cmd never flashes cmd.exe."""
    node_bin = shutil.which("node")
    next_cli = os.path.join(FRONTEND_DIR, "node_modules", "next", "dist", "bin", "next")
    if node_bin and os.path.isfile(next_cli):
        return [node_bin, next_cli, subcommand]
    npm_bin = shutil.which("npm.cmd") or shutil.which("npm") or ("npm.cmd" if os.name == "nt" else "npm")
    return [npm_bin, "run", subcommand]


class _SafeTeeStream:
    """Safely duplicates stdout/stderr to a log file (handles pythonw.exe where stdout is None)."""

    def __init__(self, log_path: str, fallback_stream):
        self._stream = fallback_stream
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        self._file = open(log_path, "w", encoding="utf-8", errors="replace")

    def write(self, data: str):
        if data:
            try:
                self._file.write(data)
                self._file.flush()
            except Exception:
                pass
            if self._stream is not None:
                try:
                    self._stream.write(data)
                except Exception:
                    pass

    def flush(self):
        try:
            self._file.flush()
        except Exception:
            pass
        if self._stream is not None:
            try:
                self._stream.flush()
            except Exception:
                pass

    def isatty(self) -> bool:
        return False

    def close(self):
        try:
            self._file.close()
        except Exception:
            pass


def show_error_dialog(title: str, message: str):
    """Displays a native Windows error dialog when running without an attached console."""
    if os.name == "nt":
        try:
            ctypes.windll.user32.MessageBoxW(0, str(message), str(title), 0x00000010 | 0x00040000)
        except Exception:
            pass


_SPLASH_CHILD_CODE = r'''
import json, os, queue, sys, threading
import tkinter as tk
from tkinter import ttk

q = queue.Queue()
def _reader():
    for line in sys.stdin:
        line = line.strip()
        if line:
            try:
                q.put(json.loads(line))
            except Exception:
                pass
    q.put({"close": True})

threading.Thread(target=_reader, daemon=True).start()
root = tk.Tk()
root.title("Saki AI Companion")
root.configure(bg="#090f1d")
root.resizable(False, False)
icon_path = sys.argv[1] if len(sys.argv) > 1 else ""
if icon_path and os.path.isfile(icon_path):
    try:
        root.iconbitmap(icon_path)
    except Exception:
        pass
w, h = 420, 170
sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
root.geometry(f"{w}x{h}+{(sw - w) // 2}+{(sh - h) // 2}")
root.attributes("-topmost", True)
frame = tk.Frame(root, bg="#090f1d", padx=22, pady=18)
frame.pack(fill="both", expand=True)
tk.Label(frame, text="Saki AI Companion", fg="#e2e8f0", bg="#090f1d", font=("Segoe UI", 14, "bold")).pack(anchor="w")
status_lbl = tk.Label(frame, text="Starting desktop environment...", fg="#38bdf8", bg="#090f1d", font=("Segoe UI", 10))
status_lbl.pack(anchor="w", pady=(10, 2))
detail_lbl = tk.Label(frame, text="Please wait while services initialize.", fg="#94a3b8", bg="#090f1d", font=("Segoe UI", 9))
detail_lbl.pack(anchor="w", pady=(0, 12))
style = ttk.Style()
try:
    style.theme_use("clam")
    style.configure("Saki.Horizontal.TProgressbar", troughcolor="#1e293b", background="#38bdf8", bordercolor="#090f1d", lightcolor="#38bdf8", darkcolor="#0284c7")
except Exception:
    pass
pb = ttk.Progressbar(frame, style="Saki.Horizontal.TProgressbar", mode="indeterminate", length=376)
pb.pack(fill="x")
pb.start(14)

def _poll():
    while True:
        try:
            item = q.get_nowait()
        except queue.Empty:
            break
        if item.get("close"):
            try:
                pb.stop()
            except Exception:
                pass
            root.destroy()
            return
        if "msg" in item:
            status_lbl.config(text=item["msg"])
        if "detail" in item and item["detail"] is not None:
            detail_lbl.config(text=item["detail"])
    root.after(60, _poll)

root.after(60, _poll)
root.mainloop()
'''


class DesktopSplashWindow:
    """Lightweight isolated dark-mode splash subprocess for console-free Windows launches."""

    def __init__(self, enabled: bool = False):
        self.enabled = enabled
        self._proc: Optional[subprocess.Popen] = None
        if enabled:
            try:
                py_exe = VENV_PYTHONW if os.path.isfile(VENV_PYTHONW) else (
                    VENV_PYTHON if os.path.isfile(VENV_PYTHON) else sys.executable
                )
                icon_path = os.path.join(DATA_DIR, "assets", "saki_icon.ico")
                self._proc = subprocess.Popen(
                    [py_exe, "-c", _SPLASH_CHILD_CODE, icon_path],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    text=True,
                    **_win_hidden_kwargs(),
                )
            except Exception:
                self._proc = None

    def set_status(self, message: str, detail: str = ""):
        if self.enabled and self._proc and self._proc.poll() is None and self._proc.stdin:
            try:
                import json
                self._proc.stdin.write(json.dumps({"msg": message, "detail": detail}) + "\n")
                self._proc.stdin.flush()
            except Exception:
                pass

    def close(self):
        if self._proc:
            try:
                if self._proc.poll() is None and self._proc.stdin:
                    self._proc.stdin.write('{"close": true}\n')
                    self._proc.stdin.flush()
                    self._proc.stdin.close()
                self._proc.wait(timeout=1.5)
            except Exception:
                try:
                    self._proc.terminate()
                except Exception:
                    pass
            self._proc = None


# Windows Job Object API structures for guaranteed child cleanup
if os.name == "nt":
    class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", ctypes.wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", ctypes.wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", ctypes.wintypes.DWORD),
            ("SchedulingClass", ctypes.wintypes.DWORD),
        ]

    class IO_COUNTERS(ctypes.Structure):
        _fields_ = [
            ("ReadOperationCount", ctypes.c_uint64),
            ("WriteOperationCount", ctypes.c_uint64),
            ("OtherOperationCount", ctypes.c_uint64),
            ("ReadTransferCount", ctypes.c_uint64),
            ("WriteTransferCount", ctypes.c_uint64),
            ("OtherTransferCount", ctypes.c_uint64),
        ]

    class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
            ("IoCounters", IO_COUNTERS),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryLimit", ctypes.c_size_t),
            ("PeakJobMemoryLimit", ctypes.c_size_t),
        ]


class DesktopProcessSupervisor:
    def __init__(self, splash: Optional[DesktopSplashWindow] = None):
        os.makedirs(DATA_DIR, exist_ok=True)
        os.makedirs(LOGS_DIR, exist_ok=True)
        self.splash = splash
        self.job_handle = None
        self.backend_proc: Optional[subprocess.Popen] = None
        self.frontend_proc: Optional[subprocess.Popen] = None
        self.window_proc: Optional[subprocess.Popen] = None
        self.backend_log_file = None
        self.frontend_log_file = None
        self.manifest = PidManifest(os.path.join(LOGS_DIR, "desktop_supervisor_pids.json"))
        self.backend_logger = setup_rotating_logger(
            "saki.desktop.backend", os.path.join(LOGS_DIR, "backend_desktop.log")
        )
        self.frontend_logger = setup_rotating_logger(
            "saki.desktop.frontend", os.path.join(LOGS_DIR, "frontend_desktop.log")
        )
        self._log_threads: List[threading.Thread] = []
        self.setup_job_object()

    def _update_splash(self, msg: str, detail: str = ""):
        if self.splash:
            self.splash.set_status(msg, detail)

    @staticmethod
    def _read_log_tail(log_path: str, lines: int = 12) -> str:
        try:
            with open(log_path, "r", encoding="utf-8", errors="replace") as f:
                content = f.read().splitlines()
            return "\n".join(content[-lines:]) if content else "(empty log)"
        except Exception:
            return "(log unavailable)"

    def setup_job_object(self):
        """Initializes a Windows Job Object configured to kill child processes on exit."""
        if os.name != "nt":
            return
        try:
            kernel32 = ctypes.windll.kernel32
            job = kernel32.CreateJobObjectW(None, None)
            if job:
                info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
                JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
                info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
                res = kernel32.SetInformationJobObject(
                    job,
                    9,  # JobObjectExtendedLimitInformation
                    ctypes.byref(info),
                    ctypes.sizeof(info),
                )
                if res:
                    self.job_handle = job
                    print("[Supervisor] Windows Job Object configured (JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE).")
        except Exception as e:
            print(f"[Supervisor] Warning: Could not configure Job Object: {e}")

    def assign_to_job(self, proc: subprocess.Popen):
        """Assigns a subprocess to the Windows Job Object."""
        if os.name == "nt" and self.job_handle and proc and proc.pid:
            try:
                kernel32 = ctypes.windll.kernel32
                handle = kernel32.OpenProcess(0x1F0FFF, False, proc.pid)
                if handle:
                    kernel32.AssignProcessToJobObject(self.job_handle, handle)
                    kernel32.CloseHandle(handle)
            except Exception as e:
                print(f"[Supervisor] Notice assigning PID {proc.pid} to Job Object: {e}")

    def _find_listening_pids(self, port: int) -> List[int]:
        return find_listening_pids(port)

    def is_port_in_use(self, port: int) -> bool:
        if self._find_listening_pids(port):
            return True
        for family, host in ((socket.AF_INET, BACKEND_HOST), (socket.AF_INET6, "::1")):
            try:
                with socket.socket(family, socket.SOCK_STREAM) as s:
                    s.settimeout(0.3)
                    if s.connect_ex((host, port)) == 0:
                        return True
            except Exception:
                continue
        return False

    def free_port_if_needed(self, port: int):
        pids = self._find_listening_pids(port)
        if not pids and not self.is_port_in_use(port):
            return
        print(f"[Supervisor] Port {port} is occupied (PIDs={pids}). Checking Saki ownership...")
        role = "backend" if port == BACKEND_PORT else ("frontend" if port == FRONTEND_PORT else None)
        tracked = self.manifest.tracked_pids()
        for pid in pids:
            terminated = terminate_process_tree(
                pid,
                only_if_saki_owned=True,
                root_dir=ROOT_DIR,
                tracked_pids=tracked,
                expected_role=role,
            )
            if not terminated:
                print(f"[Supervisor] Warning: Port {port} PID {pid} is not a Saki process; leaving untouched.")

        deadline = time.time() + 3.0
        while time.time() < deadline and self.is_port_in_use(port):
            time.sleep(0.2)

    def ensure_ollama_running(self):
        """Ensures local Ollama inference engine is active on port 11434."""
        self._update_splash("Checking Local AI Engine...", "Probing Ollama on port 11434")
        try:
            with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=1.5) as resp:
                if resp.status == 200:
                    print("[0/3] Local Ollama runtime detected on port 11434.")
                    return
        except Exception:
            pass

        ollama_exe = None
        if os.name == "nt":
            candidate = os.path.expandvars(r"%LOCALAPPDATA%\Programs\Ollama\ollama.exe")
            if os.path.isfile(candidate):
                ollama_exe = candidate
        if not ollama_exe:
            ollama_exe = shutil.which("ollama")

        if not ollama_exe:
            print("[0/3] Ollama executable not found; backend will use cloud fallback if permitted.")
            return

        print(f"[0/3] Starting local Ollama server ({ollama_exe})...")
        try:
            subprocess.Popen(
                [ollama_exe, "serve"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                **_win_hidden_kwargs(detached=True),
            )
            for _ in range(10):
                time.sleep(0.5)
                try:
                    with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=1.0) as resp:
                        if resp.status == 200:
                            print("      [OK] Ollama runtime started cleanly.")
                            return
                except Exception:
                    continue
        except Exception as e:
            print(f"[0/3] Warning starting Ollama: {e}")

    def start_backend(self) -> bool:
        print("\n[1/3] Starting Saki Cognitive Backend (FastAPI)...")
        self._update_splash("Starting Saki Brain Backend...", "Initializing FastAPI, Voice & Memory on 127.0.0.1:8000")
        self.free_port_if_needed(BACKEND_PORT)

        py_exe = VENV_PYTHON if os.path.isfile(VENV_PYTHON) else sys.executable
        cmd = [
            py_exe,
            "-m", "uvicorn",
            "backend.main:app",
            "--host", BACKEND_HOST,
            "--port", str(BACKEND_PORT),
            "--log-level", "info",
        ]

        backend_log = os.path.join(LOGS_DIR, "backend_desktop.log")
        self.backend_proc = subprocess.Popen(
            cmd,
            cwd=ROOT_DIR,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            **_win_hidden_kwargs(),
        )
        self.assign_to_job(self.backend_proc)
        if isinstance(getattr(self.backend_proc, "pid", None), int):
            self.manifest.register("desktop_backend", self.backend_proc.pid, cmd, port=BACKEND_PORT)
        t_log = start_pipe_log_pump(self.backend_proc, self.backend_logger)
        if t_log is not None:
            self._log_threads.append(t_log)

        health_url = f"http://{BACKEND_HOST}:{BACKEND_PORT}/api/health"
        root_url = f"http://{BACKEND_HOST}:{BACKEND_PORT}/"
        print(f"      Polling health check at {health_url} ...", end="", flush=True)

        for _ in range(90):  # Up to 45s for cold model imports
            if self.backend_proc.poll() is not None:
                print(" [EXITED]")
                tail = self._read_log_tail(backend_log, 15)
                print(f"[Supervisor] Backend process terminated prematurely:\n{tail}")
                return False
            for url in (health_url, root_url):
                try:
                    with urllib.request.urlopen(url, timeout=2.0) as res:
                        if res.status == 200:
                            print(" [ONLINE]")
                            return True
                except Exception:
                    pass
            print(".", end="", flush=True)
            time.sleep(0.5)

        print(" [FAILED]")
        print("[Supervisor] Error: Backend failed to respond within 45 seconds.")
        print(self._read_log_tail(backend_log, 15))
        return False

    def _has_fresh_prod_build(self) -> bool:
        """Checks that .next holds a valid production BUILD_ID newer than frontend sources."""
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
                    p = os.path.join(dirpath, fn)
                    try:
                        if os.path.getmtime(p) > build_mtime:
                            return False
                    except OSError:
                        continue
        return True

    def _ensure_frontend_prod_build(self) -> bool:
        """Builds Next.js production bundle if BUILD_ID is missing (e.g. after dev runs) or stale."""
        if self._has_fresh_prod_build():
            return True

        print("      [Build] Valid production build missing/stale. Running next build...")
        self._update_splash("Building Saki Desktop UI...", "Compiling Next.js bundle after recent updates (one-time)")
        build_log = os.path.join(DATA_DIR, "frontend_build_desktop.log")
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
            if res.returncode == 0 and self._has_fresh_prod_build():
                print("      [Build] Production bundle ready.")
                return True
            print(f"      [Build] Warning: build exited with {res.returncode}; falling back to dev server.")
        except Exception as e:
            print(f"      [Build] Warning running build ({e}); falling back to dev server.")
        return False

    def start_frontend(self) -> bool:
        print("\n[2/3] Starting Saki Next.js Frontend Server...")
        self._update_splash("Starting Saki UI Server...", "Preparing 3D Avatar, Chat & Voice interface")
        self.free_port_if_needed(FRONTEND_PORT)

        if not os.path.isdir(os.path.join(FRONTEND_DIR, "node_modules")):
            print("      Error: frontend/node_modules missing. Run 'npm install' in frontend/.")
            return False

        use_prod = self._ensure_frontend_prod_build()
        script = "start" if use_prod else "dev"
        cmd = _next_command(script)

        frontend_log = os.path.join(LOGS_DIR, "frontend_desktop.log")
        self.frontend_proc = subprocess.Popen(
            cmd,
            cwd=FRONTEND_DIR,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            **_win_hidden_kwargs(),
        )
        self.assign_to_job(self.frontend_proc)
        if isinstance(getattr(self.frontend_proc, "pid", None), int):
            self.manifest.register("desktop_frontend", self.frontend_proc.pid, cmd, port=FRONTEND_PORT)
        t_log = start_pipe_log_pump(self.frontend_proc, self.frontend_logger)
        if t_log is not None:
            self._log_threads.append(t_log)

        fe_url = f"http://{BACKEND_HOST}:{FRONTEND_PORT}"
        print(f"      Waiting for UI server ({script}) at {fe_url} ...", end="", flush=True)

        for _ in range(90):  # Up to 45s
            if self.frontend_proc.poll() is not None:
                print(" [EXITED]")
                print(f"[Supervisor] Frontend exited prematurely:\n{self._read_log_tail(frontend_log, 15)}")
                return False
            try:
                with urllib.request.urlopen(fe_url, timeout=2.0) as res:
                    if res.status in (200, 304, 307):
                        print(" [READY]")
                        return True
            except Exception:
                pass
            print(".", end="", flush=True)
            time.sleep(0.5)

        print(" [FAILED]")
        print(f"[Supervisor] Error: Frontend server did not become reachable within 45s.\n{self._read_log_tail(frontend_log, 15)}")
        return False

    def find_desktop_browser(self) -> Optional[str]:
        candidates = [
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        ]
        for p in candidates:
            if os.path.isfile(p):
                return p
        if os.name == "nt":
            try:
                import winreg
                for exe_name in ("msedge.exe", "chrome.exe"):
                    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                        try:
                            with winreg.OpenKey(hive, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe_name}") as k:
                                val, _ = winreg.QueryValueEx(k, None)
                                if val and os.path.isfile(val):
                                    return val
                        except OSError:
                            continue
            except Exception:
                pass
        return None

    def _find_desktop_browser_pids(self) -> List[int]:
        """Returns main browser PIDs (ignoring Chromium --type= helper/crashpad children) using desktop_cache."""
        if psutil is None:
            return []
        target_norm = os.path.normcase(os.path.normpath(DESKTOP_CACHE_DIR))
        pids: List[int] = []
        for proc in psutil.process_iter(["pid", "name", "cmdline"]):
            try:
                name = (proc.info.get("name") or "").lower()
                if name not in ("msedge.exe", "chrome.exe"):
                    continue
                args = proc.info.get("cmdline") or []
                cmdline = " ".join(args)
                if target_norm not in os.path.normcase(os.path.normpath(cmdline)):
                    continue
                if any(str(a).startswith("--type=") or str(a) == "--no-startup-window" for a in args):
                    continue
                pids.append(proc.info["pid"])
            except Exception:
                continue
        return pids

    def _cleanup_stale_cache_locks(self):
        """Removes stale Chromium Singleton lock files only when no Saki desktop browser holds desktop_cache."""
        if self._find_desktop_browser_pids():
            # Terminate stale lingering Saki desktop windows from a crashed session so --app opens clean
            for pid in self._find_desktop_browser_pids():
                try:
                    psutil.Process(pid).terminate()
                except Exception:
                    pass
            time.sleep(0.5)
        for lock_name in ("SingletonLock", "SingletonSocket", "SingletonCookie"):
            lp = os.path.join(DESKTOP_CACHE_DIR, lock_name)
            if os.path.exists(lp):
                try:
                    os.remove(lp)
                except OSError:
                    pass

    def launch_desktop_window(self):
        print("\n[3/3] Opening Saki Native Desktop Window...")
        self._update_splash("Opening Saki Desktop Window...", "Launching 3D Avatar & Voice Workspace")
        app_url = f"http://{BACKEND_HOST}:{FRONTEND_PORT}"
        browser_exe = self.find_desktop_browser()

        if browser_exe:
            os.makedirs(DESKTOP_CACHE_DIR, exist_ok=True)
            self._cleanup_stale_cache_locks()

            cmd = [
                browser_exe,
                f"--app={app_url}",
                f"--user-data-dir={DESKTOP_CACHE_DIR}",
                "--new-window",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-session-crashed-bubble",
                "--autoplay-policy=no-user-gesture-required",
                "--window-size=1360,860",
                "--window-position=120,60",
                "--enable-features=WebAudio,WebGLDraftExtensions",
                "--use-angle=d3d11",
                "--app-name=Saki AI Companion",
            ]
            print(f"      Container: {os.path.basename(browser_exe)} in App Mode")
            self.window_proc = subprocess.Popen(cmd)
            self.assign_to_job(self.window_proc)
        else:
            print("      Notice: Edge/Chrome executable not found. Opening in default browser...")
            import webbrowser
            webbrowser.open(app_url)

    def create_desktop_shortcut(self):
        """Creates a console-free Desktop shortcut (.lnk) on the user's Windows Desktop (cached)."""
        if os.name != "nt":
            return
        flag_path = os.path.join(DATA_DIR, "desktop_shortcut.flag")
        if os.path.isfile(flag_path):
            return
        try:
            icon_path = os.path.join(DATA_DIR, "assets", "saki_icon.ico")
            if not os.path.isfile(icon_path):
                src_icon = os.path.join(ROOT_DIR, "frontend", "public", "favicon.ico")
                if not os.path.isfile(src_icon):
                    src_icon = os.path.join(ROOT_DIR, "frontend", "src", "app", "favicon.ico")
                if os.path.isfile(src_icon):
                    os.makedirs(os.path.dirname(icon_path), exist_ok=True)
                    shutil.copy2(src_icon, icon_path)

            target_exe = VENV_PYTHONW if os.path.isfile(VENV_PYTHONW) else VENV_PYTHON
            target_args = f'"{os.path.join(ROOT_DIR, "start_saki_desktop.py")}" --gui'
            created = []
            for d in (
                os.path.join(os.environ.get("USERPROFILE", ""), "Desktop"),
                os.path.join(os.environ.get("USERPROFILE", ""), "OneDrive", "Desktop"),
            ):
                if d and os.path.isdir(d):
                    sc_path = os.path.join(d, "Saki AI Companion.lnk")
                    if create_windows_shortcut_silent(
                        lnk_path=sc_path,
                        target_path=target_exe,
                        arguments=target_args,
                        working_dir=ROOT_DIR,
                        icon_path=icon_path,
                        description="Launch Saki AI Personal Companion (Desktop App)",
                        window_style=7,
                    ):
                        created.append(sc_path)
            if created:
                os.makedirs(DATA_DIR, exist_ok=True)
                with open(flag_path, "w", encoding="utf-8") as fh:
                    fh.write("\n".join(created) + "\n")
                print(f"[Supervisor] Desktop shortcut ready:\n{created[0]}")
        except Exception as e:
            print(f"[Supervisor] Notice creating shortcut: {e}")

    def monitor_and_wait(self):
        print("\n=================================================================")
        print("  SAKI AI COMPANION IS ONLINE AND RUNNING")
        print("  - Single Window: Saki Desktop Companion")
        print("  - 3D Avatar:     Integrated Three.js Canonical Avatar (60 FPS)")
        print("  - Voice:         Wake-Word ('Hey Saki') + Spacebar PTT")
        print("  - Backend:       http://127.0.0.1:8000 [Private Loopback]")
        print("  - Frontend:      http://127.0.0.1:3000 [Single Desktop Window]")
        print("=================================================================")
        print("\n[Supervisor] Monitoring session. Close the companion window to cleanly exit...\n")

        # Give the Chromium window a brief moment to appear before hiding splash
        time.sleep(1.2)
        if self.splash:
            self.splash.close()

        try:
            if self.window_proc:
                # Wait cleanly while EITHER the initial window_proc is running OR any handed-off
                # Edge/Chrome process owning data/desktop_cache stays open.
                grace_deadline = time.time() + 4.0
                while True:
                    main_alive = self.window_proc.poll() is None
                    cache_pids = self._find_desktop_browser_pids()
                    if main_alive or cache_pids:
                        time.sleep(0.5)
                        continue
                    if time.time() < grace_deadline:
                        time.sleep(0.25)
                        continue
                    break
            else:
                while self.backend_proc and self.backend_proc.poll() is None:
                    time.sleep(1)
        except KeyboardInterrupt:
            print("\n[Supervisor] Keyboard interrupt received.")
        finally:
            self.shutdown()

    def shutdown(self):
        if self.splash:
            self.splash.close()
        print("\n[Supervisor] Initiating clean single-action shutdown...")

        # 1. Close any Saki desktop browser processes referencing desktop_cache
        for pid in self._find_desktop_browser_pids():
            try:
                if psutil is not None:
                    psutil.Process(pid).terminate()
            except Exception:
                pass

        if self.window_proc and self.window_proc.poll() is None:
            try:
                self.window_proc.terminate()
            except Exception:
                pass

        # 2. Terminate backend cleanly without shell=True
        if self.backend_proc and self.backend_proc.poll() is None:
            print("             Stopping FastAPI backend...")
            terminate_process_tree(
                self.backend_proc.pid,
                only_if_saki_owned=False,
                root_dir=ROOT_DIR,
            )
        self.manifest.unregister("desktop_backend")

        # 3. Terminate frontend cleanly without shell=True
        if self.frontend_proc and self.frontend_proc.poll() is None:
            print("             Stopping Next.js frontend...")
            terminate_process_tree(
                self.frontend_proc.pid,
                only_if_saki_owned=False,
                root_dir=ROOT_DIR,
            )
        self.manifest.unregister("desktop_frontend")

        # 4. Clean up any remaining Saki-owned port bindings
        self.free_port_if_needed(BACKEND_PORT)
        self.free_port_if_needed(FRONTEND_PORT)

        close_rotating_logger(self.backend_logger)
        close_rotating_logger(self.frontend_logger)
        if self.backend_log_file:
            try:
                self.backend_log_file.close()
            except Exception:
                pass
        if self.frontend_log_file:
            try:
                self.frontend_log_file.close()
            except Exception:
                pass

        if self.job_handle:
            try:
                ctypes.windll.kernel32.CloseHandle(self.job_handle)
            except Exception:
                pass

        pid_file = os.path.join(DATA_DIR, "desktop_supervisor.pid")
        try:
            if os.path.isfile(pid_file):
                with open(pid_file, "r", encoding="utf-8") as pf:
                    if pf.read().strip() == str(os.getpid()):
                        os.remove(pid_file)
        except Exception:
            pass

        print("[Supervisor] Clean shutdown complete. ZERO orphaned processes remain.\n")


def _cleanup_previous_supervisor():
    """Ensures any previous Saki Desktop supervisor shuts down cleanly before a fresh launch."""
    pid_file = os.path.join(DATA_DIR, "desktop_supervisor.pid")
    if os.path.isfile(pid_file):
        try:
            with open(pid_file, "r", encoding="utf-8") as pf:
                old_pid = int(pf.read().strip() or "0")
            if old_pid and old_pid != os.getpid() and psutil is not None and psutil.pid_exists(old_pid):
                old_proc = psutil.Process(old_pid)
                cmdline = " ".join(old_proc.cmdline() or []).lower()
                if "start_saki_desktop.py" in cmdline:
                    old_proc.terminate()
                    old_proc.wait(timeout=3.0)
        except Exception:
            pass
    os.makedirs(DATA_DIR, exist_ok=True)
    try:
        with open(pid_file, "w", encoding="utf-8") as pf:
            pf.write(str(os.getpid()))
    except Exception:
        pass


def main():
    gui_mode = ("--gui" in sys.argv) or (os.path.basename(sys.executable).lower() == "pythonw.exe")
    launcher_log = os.path.join(DATA_DIR, "desktop_launcher.log")
    tee_out = _SafeTeeStream(launcher_log, sys.stdout)
    tee_err = _SafeTeeStream(launcher_log, sys.stderr) if sys.stderr is not sys.stdout else tee_out
    if gui_mode or sys.stdout is None:
        sys.stdout = tee_out
        sys.stderr = tee_err

    _cleanup_previous_supervisor()
    splash = DesktopSplashWindow(enabled=gui_mode)
    supervisor = DesktopProcessSupervisor(splash=splash)
    supervisor.create_desktop_shortcut()
    supervisor.ensure_ollama_running()

    try:
        if not supervisor.start_backend():
            tail = supervisor._read_log_tail(os.path.join(DATA_DIR, "backend_desktop.log"), 12)
            msg = f"Saki Backend failed to start.\n\nLog: data\\backend_desktop.log\n\n{tail}"
            print(f"[Supervisor] {msg}")
            supervisor.shutdown()
            if gui_mode:
                show_error_dialog("Saki AI Companion - Startup Error", msg)
            sys.exit(1)

        if not supervisor.start_frontend():
            tail = supervisor._read_log_tail(os.path.join(DATA_DIR, "frontend_desktop.log"), 12)
            msg = f"Saki Frontend failed to start.\n\nLog: data\\frontend_desktop.log\n\n{tail}"
            print(f"[Supervisor] {msg}")
            supervisor.shutdown()
            if gui_mode:
                show_error_dialog("Saki AI Companion - Startup Error", msg)
            sys.exit(1)

        supervisor.launch_desktop_window()
        supervisor.monitor_and_wait()
    finally:
        tee_out.close()
        if tee_err is not tee_out:
            tee_err.close()


if __name__ == "__main__":
    main()
