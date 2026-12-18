# SAKI — DESKTOP STARTUP, SANDBOX & ONEDRIVE REPORT

## 1. Why Desktop Launch & Terminal Behavior Differed

1. **Agent Terminal Sandbox vs. Host Windows Desktop**:
   - Inside this assistant's Windows terminal sandbox (`BypassSandbox: false`), outbound/local TCP sockets are blocked (`PermissionError: [WinError 10013]`), and access outside the workspace (such as `C:\Users\gurus\OneDrive\Desktop`) is restricted by sandbox filesystem ACLs.
   - Any server launched inside the sandbox cannot be reached by host Chrome/Edge browsers or subsequent commands.
   - Outside the sandbox (normal PowerShell or double-clicking the desktop shortcut / `run_saki_desktop.bat`), Windows allows localhost ports (`11434`, `8000`, `3000`), OneDrive Desktop `.lnk` resolution, Edge/Chrome app mode, and live hardware mic/speaker devices normally.

2. **OneDrive Desktop Shortcut Behavior (`start_saki_desktop.py`)**:
   - `DesktopProcessSupervisor.create_desktop_shortcut()` enumerates:
     - `[Environment]::GetFolderPath('Desktop')`
     - `$env:USERPROFILE\Desktop`
     - `$env:USERPROFILE\OneDrive\Desktop`
   - For each existing folder, it creates `Saki AI Companion.lnk` targeting `c:\Users\gurus\work\saki\run_saki_desktop.bat` with `WorkingDirectory = c:\Users\gurus\work\saki` and `WindowStyle = 7` (minimized console handoff to `venv\Scripts\pythonw.exe start_saki_desktop.py --gui`).
   - Because project files, `venv\`, `.next\`, and `data\` live in `c:\Users\gurus\work\saki` rather than inside `OneDrive\`, OneDrive placeholder/file-locking issues cannot corrupt `venv` or `.next` during runtime, while the OneDrive-synced desktop folder still receives a working shortcut once run outside the sandbox.

---

## 2. Hardening Confirmed in `start_saki_desktop.py` & `run_saki_desktop.bat`

- **Single-Action Windows Job Object Isolation**: `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` tears down FastAPI + Next.js child processes automatically on exit.
- **Process Hygiene**: `_cleanup_previous_supervisor()` via `data\desktop_supervisor.pid`, IPv4+IPv6 port cleanup (`free_port_if_needed`), and `--type=`-filtered Edge/Chrome `--user-data-dir=data\desktop_cache` PID tracking (`_find_desktop_browser_pids()`).
- **GUI Splash Safety**: `DesktopSplashWindow` runs via a child process so Tkinter `Tcl_AsyncDelete` errors cannot crash the supervisor thread.
- **Fresh Prod Build Verification**: `_has_fresh_prod_build()` validates `frontend\.next\BUILD_ID` and source mtimes before starting `next start`.
- **Automatic Local Ollama Check**: `ensure_ollama_running()` probes local Ollama and starts `ollama serve` detached if needed on the host.

---

## 3. Verification Status

- **Unit Tests (`TestDesktopLauncherHardening` in `backend/tests/test_resilience_and_search_routing.py`, run in `task-26356`)**:
  - `test_frontend_prod_build_detection_rejects_dev_dot_next_without_build_id`: **PASSED**
  - `test_desktop_browser_pid_filter_ignores_crashpad_subprocesses`: **PASSED**
  - `test_ensure_ollama_running_launches_detached_when_unreachable`: **PASSED**
- **Frontend Production Build (`task-26335`)**: `npm --prefix frontend run build` exited `0`, leaving a fresh `.next` build ready for `run_saki_desktop.bat`.
- **Full `backend\tests` Suite (`task-26324`)**: `282 passed, 8 failed` (all 8 failures are legacy SHA-256 assertions expecting historical `ae8220a3...` on `data/memory.json` instead of live `23e6e8e7...`).
- **Host Double-Click Launch of `OneDrive\Desktop\Saki AI Companion.lnk`**: `NOT VERIFIED` from inside the restricted sandbox; verify directly on Windows desktop outside the assistant sandbox.
