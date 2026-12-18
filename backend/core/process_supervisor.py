"""
Central Windows process supervisor & console-suppression utility for Saki.

Eliminates unwanted Windows console pop-ups across all backend, frontend, CLI,
TTS, Ollama, and shortcut launches while preserving rotating logs, port-conflict
detection, Saki-owned PID tracking, health monitoring, and graceful shutdown.
"""

from __future__ import annotations

import atexit
import ctypes
import ctypes.wintypes
import json
import logging
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from logging.handlers import RotatingFileHandler
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

try:
    import psutil
except ImportError:  # pragma: no cover - psutil is in requirements, guarded cleanly
    psutil = None  # type: ignore[assignment]


CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
CREATE_NEW_PROCESS_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
STARTF_USESHOWWINDOW = getattr(subprocess, "STARTF_USESHOWWINDOW", 0x00000001)
SW_HIDE = getattr(subprocess, "SW_HIDE", 0)
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_LOGS_DIR = os.path.join(PROJECT_ROOT, "data", "logs")
DEFAULT_PID_MANIFEST = os.path.join(DEFAULT_LOGS_DIR, "supervisor_pids.json")


def hidden_subprocess_kwargs(detached: bool = False) -> Dict[str, Any]:
    """
    Return OS-appropriate subprocess kwargs that suppress console windows cleanly.

    Important Windows invariant:
      CREATE_NO_WINDOW (0x08000000) and DETACHED_PROCESS (0x00000008) are mutually
      exclusive in Win32 CreateProcessW. Combining them breaks console suppression for
      detached processes (ollama serve, node, uvicorn). We therefore NEVER OR
      DETACHED_PROCESS onto CREATE_NO_WINDOW; when detached=True we combine
      CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP and apply STARTF_USESHOWWINDOW + SW_HIDE.
    """
    if os.name != "nt":
        return {"start_new_session": True} if detached else {}

    flags = CREATE_NO_WINDOW
    if detached:
        flags |= CREATE_NEW_PROCESS_GROUP

    si = subprocess.STARTUPINFO()
    si.dwFlags |= STARTF_USESHOWWINDOW
    si.wShowWindow = SW_HIDE
    return {"creationflags": flags, "startupinfo": si}


def setup_rotating_logger(
    name: str,
    log_path: str,
    max_bytes: int = 5 * 1024 * 1024,
    backup_count: int = 5,
) -> logging.Logger:
    """Create or retrieve a dedicated rotating file logger without console duplication."""
    os.makedirs(os.path.dirname(os.path.abspath(log_path)), exist_ok=True)
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False

    abs_target = os.path.abspath(log_path)
    for h in list(logger.handlers):
        if isinstance(h, RotatingFileHandler) and os.path.abspath(getattr(h, "baseFilename", "")) == abs_target:
            return logger

    for h in list(logger.handlers):
        logger.removeHandler(h)
        try:
            h.close()
        except Exception:
            pass

    handler = RotatingFileHandler(
        abs_target,
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    logger.addHandler(handler)
    return logger


def close_rotating_logger(logger: Optional[logging.Logger]) -> None:
    if not logger:
        return
    for h in list(logger.handlers):
        logger.removeHandler(h)
        try:
            h.flush()
            h.close()
        except Exception:
            pass


def start_pipe_log_pump(
    proc: Optional[subprocess.Popen],
    logger: logging.Logger,
    prefix: str = "",
) -> Optional[threading.Thread]:
    """Stream proc.stdout lines into a RotatingFileHandler logger in a daemon thread."""
    stdout = getattr(proc, "stdout", None)
    if proc is None or stdout is None or not hasattr(stdout, "readline"):
        return None

    def _pump() -> None:
        try:
            while True:
                line = stdout.readline()
                if not line:
                    break
                if isinstance(line, bytes):
                    text = line.decode("utf-8", errors="replace").rstrip("\r\n")
                else:
                    text = str(line).rstrip("\r\n")
                if text:
                    logger.info(f"{prefix}{text}" if prefix else text)
        except Exception:
            pass
        finally:
            try:
                stdout.close()
            except Exception:
                pass

    t = threading.Thread(target=_pump, name=f"saki-log-{logger.name}", daemon=True)
    t.start()
    return t


if os.name == "nt":
    class _JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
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

    class _IO_COUNTERS(ctypes.Structure):
        _fields_ = [
            ("ReadOperationCount", ctypes.c_uint64),
            ("WriteOperationCount", ctypes.c_uint64),
            ("OtherOperationCount", ctypes.c_uint64),
            ("ReadTransferCount", ctypes.c_uint64),
            ("WriteTransferCount", ctypes.c_uint64),
            ("OtherTransferCount", ctypes.c_uint64),
        ]

    class _JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", _JOBOBJECT_BASIC_LIMIT_INFORMATION),
            ("IoCounters", _IO_COUNTERS),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryLimit", ctypes.c_size_t),
            ("PeakJobMemoryLimit", ctypes.c_size_t),
        ]


class WindowsJobObject:
    """Binds child processes to a Windows Job Object with JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE."""

    def __init__(self) -> None:
        self.handle = None
        if os.name != "nt":
            return
        try:
            kernel32 = ctypes.windll.kernel32
            job = kernel32.CreateJobObjectW(None, None)
            if job:
                info = _JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
                info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
                res = kernel32.SetInformationJobObject(
                    job,
                    9,  # JobObjectExtendedLimitInformation
                    ctypes.byref(info),
                    ctypes.sizeof(info),
                )
                if res:
                    self.handle = job
        except Exception:
            self.handle = None

    def assign(self, proc: Optional[subprocess.Popen]) -> bool:
        pid = getattr(proc, "pid", None)
        if os.name != "nt" or not self.handle or not isinstance(pid, int) or pid <= 0:
            return False
        try:
            kernel32 = ctypes.windll.kernel32
            p_handle = kernel32.OpenProcess(0x1F0FFF, False, pid)
            if p_handle:
                ok = bool(kernel32.AssignProcessToJobObject(self.handle, p_handle))
                kernel32.CloseHandle(p_handle)
                return ok
        except Exception:
            pass
        return False

    def close(self) -> None:
        if os.name == "nt" and self.handle:
            try:
                ctypes.windll.kernel32.CloseHandle(self.handle)
            except Exception:
                pass
            self.handle = None


def resolve_next_command(mode: str, frontend_dir: str) -> List[str]:
    """
    Resolve Next.js startup command directly via node.exe when available so Windows
    never spawns an intermediate cmd.exe / npm.cmd console wrapper.
    """
    node_exe = shutil.which("node")
    next_bin = os.path.join(frontend_dir, "node_modules", "next", "dist", "bin", "next")
    if node_exe and os.path.isfile(next_bin):
        return [node_exe, next_bin, mode]

    npm_cmd = shutil.which("npm.cmd") or shutil.which("npm")
    if not npm_cmd and os.name == "nt":
        for cand in (
            r"C:\Program Files\nodejs\npm.cmd",
            os.path.expandvars(r"%APPDATA%\npm\npm.cmd"),
        ):
            if os.path.isfile(cand):
                npm_cmd = cand
                break
    return [npm_cmd or "npm", "run", mode]


def resolve_python_executable(root_dir: str = PROJECT_ROOT, gui: bool = False) -> str:
    scripts_dir = os.path.join(root_dir, "venv", "Scripts")
    if gui:
        pyw = os.path.join(scripts_dir, "pythonw.exe")
        if os.path.isfile(pyw):
            return pyw
    py = os.path.join(scripts_dir, "python.exe") if os.name == "nt" else os.path.join(root_dir, "venv", "bin", "python")
    if os.path.isfile(py):
        return py
    return sys.executable


def resolve_ollama_executable() -> Optional[str]:
    if os.name == "nt":
        candidate = os.path.expandvars(r"%LOCALAPPDATA%\Programs\Ollama\ollama.exe")
        if os.path.isfile(candidate):
            return candidate
    return shutil.which("ollama")


def is_http_ready(url: str, timeout: float = 1.0) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return 200 <= getattr(resp, "status", 0) < 500
    except Exception:
        return False


def is_port_accepting(port: int, hosts: Tuple[str, ...] = ("127.0.0.1", "::1")) -> bool:
    for host in hosts:
        family = socket.AF_INET6 if ":" in host else socket.AF_INET
        try:
            with socket.socket(family, socket.SOCK_STREAM) as s:
                s.settimeout(0.25)
                if s.connect_ex((host, port)) == 0:
                    return True
        except Exception:
            continue
    return False


def find_listening_pids(port: int) -> List[int]:
    """Identify local TCP LISTENING PIDs on `port` without spawning cmd.exe."""
    pids: List[int] = []
    if psutil is not None:
        try:
            for conn in psutil.net_connections(kind="inet"):
                if (
                    conn.status == psutil.CONN_LISTEN
                    and conn.laddr
                    and conn.laddr.port == port
                    and conn.pid
                    and conn.pid != os.getpid()
                ):
                    if conn.pid not in pids:
                        pids.append(conn.pid)
            return pids
        except Exception:
            pass

    if os.name == "nt":
        try:
            out = subprocess.check_output(
                ["netstat", "-ano", "-p", "TCP"],
                text=True,
                stderr=subprocess.DEVNULL,
                **hidden_subprocess_kwargs(),
            )
            pat = re.compile(rf"^\s*TCP\s+\S+:{port}\s+\S+\s+LISTENING\s+(\d+)\s*$", re.IGNORECASE)
            for line in out.splitlines():
                m = pat.match(line)
                if m:
                    pid = int(m.group(1))
                    if pid != os.getpid() and pid not in pids:
                        pids.append(pid)
        except Exception:
            pass
    return pids


def get_process_cmdline(pid: int) -> str:
    if psutil is not None:
        try:
            proc = psutil.Process(pid)
            cmd = proc.cmdline()
            if cmd:
                return " ".join(cmd)
            return proc.name() or ""
        except Exception:
            pass
    return ""


def is_saki_owned_cmdline(
    cmdline: str,
    root_dir: str = PROJECT_ROOT,
    expected_role: Optional[str] = None,
) -> bool:
    """Return True only if cmdline clearly belongs to Saki (never unrelated python/node/ollama)."""
    if not cmdline:
        return False
    low = cmdline.lower().replace("/", "\\")
    norm_root = os.path.abspath(root_dir).lower().replace("/", "\\")

    if "ollama" in low and (" serve" in low or low.endswith("ollama.exe")):
        return False

    if expected_role == "backend":
        return "uvicorn" in low and "backend.main:app" in low
    if expected_role == "frontend":
        return (norm_root in low and "next" in low) or ("\\saki\\frontend\\" in low and "next" in low)

    saki_markers = (
        "backend.main:app",
        "start_saki.py",
        "start_saki_desktop.py",
        os.path.join(norm_root, "frontend"),
    )
    return any(m in low for m in saki_markers)


class PidManifest:
    """Persists PIDs started directly by Saki so cleanup never touches unrelated processes."""

    def __init__(self, path: str = DEFAULT_PID_MANIFEST) -> None:
        self.path = path

    def load(self) -> Dict[str, Dict[str, Any]]:
        try:
            if os.path.isfile(self.path):
                with open(self.path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    return data
        except Exception:
            pass
        return {}

    def _save(self, data: Dict[str, Dict[str, Any]]) -> None:
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception:
            pass

    def register(self, service_name: str, pid: int, cmd: Sequence[str], port: Optional[int] = None) -> None:
        if not isinstance(pid, int) or pid <= 0:
            return
        data = self.load()
        data[service_name] = {
            "pid": pid,
            "cmd": " ".join(str(x) for x in cmd),
            "port": port,
            "started_at": time.time(),
            "supervisor_pid": os.getpid(),
        }
        self._save(data)

    def unregister(self, service_name: str) -> None:
        data = self.load()
        if service_name in data:
            data.pop(service_name, None)
            self._save(data)

    def tracked_pids(self) -> set:
        pids = set()
        for entry in self.load().values():
            pid = entry.get("pid") if isinstance(entry, dict) else None
            if isinstance(pid, int) and pid > 0:
                pids.add(pid)
        return pids


def terminate_process_tree(
    pid: int,
    *,
    only_if_saki_owned: bool = True,
    root_dir: str = PROJECT_ROOT,
    tracked_pids: Optional[Iterable[int]] = None,
    expected_role: Optional[str] = None,
    timeout: float = 2.5,
) -> bool:
    """
    Gracefully terminate a process and its child tree if it belongs to Saki.
    Returns True if terminated or already exited, False if skipped due to non-ownership.
    """
    if not isinstance(pid, int) or pid <= 0 or pid == os.getpid():
        return False

    tracked_set = set(tracked_pids or ())
    cmdline = get_process_cmdline(pid)
    if only_if_saki_owned and pid not in tracked_set:
        if not is_saki_owned_cmdline(cmdline, root_dir=root_dir, expected_role=expected_role):
            return False

    if psutil is not None:
        try:
            proc = psutil.Process(pid)
            children = proc.children(recursive=True)
            for child in children:
                try:
                    child.terminate()
                except Exception:
                    pass
            proc.terminate()
            _, alive = psutil.wait_procs([proc, *children], timeout=timeout)
            for p in alive:
                try:
                    p.kill()
                except Exception:
                    pass
            return True
        except psutil.NoSuchProcess:
            return True
        except Exception:
            pass

    if os.name == "nt":
        try:
            res = subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(pid)],
                capture_output=True,
                text=True,
                timeout=max(2.0, timeout),
                **hidden_subprocess_kwargs(),
            )
            return res.returncode == 0
        except Exception:
            return False
    return False


def create_windows_shortcut_silent(
    lnk_path: str,
    target_path: str,
    arguments: str = "",
    working_dir: str = PROJECT_ROOT,
    icon_path: str = "",
    description: str = "Launch Saki Companion",
    window_style: int = 7,
) -> bool:
    """
    Create or update a Windows .lnk shortcut via wscript.exe (GUI-subsystem script host)
    with CREATE_NO_WINDOW + SW_HIDE so neither PowerShell nor cmd.exe ever flashes.
    """
    if os.name != "nt":
        return False

    def _vbs_esc(val: str) -> str:
        return val.replace('"', '""')

    wscript_exe = shutil.which("wscript.exe") or os.path.join(
        os.environ.get("SystemRoot", r"C:\Windows"), "System32", "wscript.exe"
    )
    vbs_lines = [
        'Set sh = CreateObject("WScript.Shell")',
        f'Set sc = sh.CreateShortcut("{_vbs_esc(lnk_path)}")',
        f'sc.TargetPath = "{_vbs_esc(target_path)}"',
        f'sc.Arguments = "{_vbs_esc(arguments)}"',
        f'sc.WorkingDirectory = "{_vbs_esc(working_dir)}"',
        f'sc.WindowStyle = {int(window_style)}',
        f'sc.Description = "{_vbs_esc(description)}"',
    ]
    if icon_path and os.path.isfile(icon_path):
        vbs_lines.append(f'sc.IconLocation = "{_vbs_esc(icon_path)}"')
    vbs_lines.append("sc.Save")

    tmp_vbs = None
    try:
        os.makedirs(os.path.dirname(os.path.abspath(lnk_path)), exist_ok=True)
        with tempfile.NamedTemporaryFile("w", suffix=".vbs", delete=False, encoding="utf-8") as tf:
            tf.write("\n".join(vbs_lines) + "\n")
            tmp_vbs = tf.name
        res = subprocess.run(
            [wscript_exe, "//B", "//Nologo", tmp_vbs],
            capture_output=True,
            text=True,
            timeout=10.0,
            **hidden_subprocess_kwargs(),
        )
        return res.returncode == 0
    except Exception:
        return False
    finally:
        if tmp_vbs and os.path.isfile(tmp_vbs):
            try:
                os.remove(tmp_vbs)
            except Exception:
                pass


class SakiProcessSupervisor:
    """
    Unified service supervisor for Saki backend & frontend processes.

    Features:
      - Detects healthy pre-existing Saki services or foreign port conflicts before spawning duplicates.
      - Suppresses all Windows console pop-ups (CREATE_NO_WINDOW + SW_HIDE + Job Object).
      - Redirects child stdout/stderr into dedicated rotating log files under data/logs/.
      - Supports bounded health-check restarts and graceful shutdown of Saki-owned children only.
    """

    def __init__(
        self,
        root_dir: str = PROJECT_ROOT,
        logs_dir: str = DEFAULT_LOGS_DIR,
        backend_host: str = "127.0.0.1",
        backend_port: int = 8000,
        frontend_port: int = 3000,
    ) -> None:
        self.root_dir = os.path.abspath(root_dir)
        self.frontend_dir = os.path.join(self.root_dir, "frontend")
        self.logs_dir = os.path.abspath(logs_dir)
        os.makedirs(self.logs_dir, exist_ok=True)

        self.backend_host = backend_host
        self.backend_port = backend_port
        self.frontend_port = frontend_port

        self.manifest = PidManifest(os.path.join(self.logs_dir, "supervisor_pids.json"))
        self.job = WindowsJobObject()

        self.supervisor_logger = setup_rotating_logger(
            "saki.supervisor", os.path.join(self.logs_dir, "supervisor.log")
        )
        self.backend_logger = setup_rotating_logger(
            "saki.backend", os.path.join(self.logs_dir, "backend.log")
        )
        self.frontend_logger = setup_rotating_logger(
            "saki.frontend", os.path.join(self.logs_dir, "frontend.log")
        )

        self.backend_proc: Optional[subprocess.Popen] = None
        self.frontend_proc: Optional[subprocess.Popen] = None
        self.managed_procs: Dict[str, subprocess.Popen] = {}
        self.owned_pids: set = set()
        self._stop_event = threading.Event()
        self._log_threads: List[threading.Thread] = []
        self._atexit_registered = False

    def register_atexit(self) -> None:
        if not self._atexit_registered:
            atexit.register(self.stop_all)
            self._atexit_registered = True

    def clear_stale_port_if_owned(self, port: int, role: str) -> Tuple[bool, Optional[str]]:
        """
        Inspect listening PIDs on `port`. If owned by Saki, terminate cleanly;
        otherwise refuse to kill unrelated user processes and return conflict detail.
        """
        pids = find_listening_pids(port)
        if not pids and not is_port_accepting(port):
            return True, None

        tracked = self.manifest.tracked_pids() | self.owned_pids
        foreign: List[int] = []
        for pid in pids:
            ok = terminate_process_tree(
                pid,
                only_if_saki_owned=True,
                root_dir=self.root_dir,
                tracked_pids=tracked,
                expected_role=role,
            )
            if not ok:
                foreign.append(pid)

        if foreign:
            msg = f"Port {port} occupied by non-Saki PID(s) {foreign}; preserving unrelated processes."
            self.supervisor_logger.warning(msg)
            return False, msg

        deadline = time.time() + 3.0
        while time.time() < deadline and is_port_accepting(port):
            time.sleep(0.15)
        return (not is_port_accepting(port)), None if not is_port_accepting(port) else f"Port {port} still busy"

    def spawn_managed(
        self,
        service_name: str,
        cmd: Sequence[str],
        cwd: str,
        logger: logging.Logger,
        port: Optional[int] = None,
        detached: bool = False,
        env: Optional[Dict[str, str]] = None,
    ) -> subprocess.Popen:
        """Spawn a child process cleanly with hidden console, Job Object, PID manifest, and rotating logs."""
        kw = hidden_subprocess_kwargs(detached=detached)
        proc = subprocess.Popen(
            list(cmd),
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            **kw,
        )
        self.job.assign(proc)
        self.managed_procs[service_name] = proc
        if isinstance(getattr(proc, "pid", None), int) and proc.pid > 0:
            self.owned_pids.add(proc.pid)
            self.manifest.register(service_name, proc.pid, cmd, port=port)

        t = start_pipe_log_pump(proc, logger)
        if t is not None:
            self._log_threads.append(t)
        self.supervisor_logger.info(f"Started service={service_name} pid={getattr(proc, 'pid', None)} cmd={list(cmd)}")
        return proc

    def wait_http(self, url: str, timeout: float = 30.0) -> bool:
        deadline = time.time() + timeout
        while time.time() < deadline and not self._stop_event.is_set():
            if is_http_ready(url, timeout=1.0):
                return True
            time.sleep(0.25)
        return False

    def monitor_loop(
        self,
        restart_fn: Optional[Callable[[str], Optional[subprocess.Popen]]] = None,
        poll_interval: float = 2.0,
        max_restarts_per_service: int = 3,
    ) -> None:
        """Watch managed child processes and gracefully restart unexpected exits."""
        restart_counts: Dict[str, int] = {}
        while not self._stop_event.wait(poll_interval):
            for name, proc in list(self.managed_procs.items()):
                rc = proc.poll()
                if rc is None:
                    continue
                self.supervisor_logger.warning(f"Service '{name}' exited unexpectedly with code {rc}")
                self.manifest.unregister(name)
                if restart_fn is None:
                    continue
                cnt = restart_counts.get(name, 0)
                if cnt >= max_restarts_per_service:
                    self.supervisor_logger.error(f"Service '{name}' exceeded max_restarts={max_restarts_per_service}")
                    continue
                restart_counts[name] = cnt + 1
                new_proc = restart_fn(name)
                if new_proc is not None:
                    self.managed_procs[name] = new_proc

    def stop_all(self) -> None:
        """Gracefully terminate ONLY child processes spawned by Saki."""
        self._stop_event.set()
        tracked = set(self.owned_pids) | self.manifest.tracked_pids()
        for name, proc in list(self.managed_procs.items()):
            pid = getattr(proc, "pid", None)
            if proc.poll() is None and isinstance(pid, int) and pid > 0:
                self.supervisor_logger.info(f"Stopping managed service '{name}' (PID {pid})...")
                terminate_process_tree(
                    pid,
                    only_if_saki_owned=False,
                    root_dir=self.root_dir,
                    tracked_pids=tracked,
                )
            self.manifest.unregister(name)
        self.managed_procs.clear()
        self.backend_proc = None
        self.frontend_proc = None
        close_rotating_logger(self.backend_logger)
        close_rotating_logger(self.frontend_logger)
        close_rotating_logger(self.supervisor_logger)
        self.job.close()
