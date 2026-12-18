# SAKI — Central Windows Process Supervisor Report

## Implementation Architecture
Added [process_supervisor.py](file:///c:/Users/gurus/work/saki/backend/core/process_supervisor.py) as the unified launcher, console-suppression, logging, ownership, and shutdown backbone for both [start_saki.py](file:///c:/Users/gurus/work/saki/start_saki.py) and [start_saki_desktop.py](file:///c:/Users/gurus/work/saki/start_saki_desktop.py).

## Key Guarantees Implemented
1. **Valid Windows Console Suppression (`hidden_subprocess_kwargs`)**:
   - Sets `CREATE_NO_WINDOW (0x08000000)` + `STARTUPINFO(STARTF_USESHOWWINDOW, wShowWindow=SW_HIDE=0)` on all child spawns (`uvicorn`, Next.js, Ollama, `PiperTTSProvider`, legacy `ollama run`, shortcut WSH calls).
   - Eliminated mutually-exclusive `DETACHED_PROCESS (0x00000008)` from detached flags, replacing it with `CREATE_NEW_PROCESS_GROUP (0x00000200)` only when requested.
   - Removed all `shell=True` `netstat` / `taskkill` and `powershell.exe` shortcut invocations; shortcuts are written silently via GUI-subsystem `wscript.exe` (`create_windows_shortcut_silent`) pointing directly at `venv\Scripts\pythonw.exe`.
   - Added [launch_saki_silent.vbs](file:///c:/Users/gurus/work/saki/launch_saki_silent.vbs) (`wscript.exe`, GUI subsystem) and updated [run_saki.bat](file:///c:/Users/gurus/work/saki/run_saki.bat) / [run_saki_desktop.bat](file:///c:/Users/gurus/work/saki/run_saki_desktop.bat).
2. **Direct Node Invocation (`resolve_next_command`)**:
   - Launches `node.exe` directly against `frontend/node_modules/next/dist/bin/next` without intermediate `cmd.exe` / `npm.cmd` console wrappers.
3. **Rotating Log Streams (`data/logs/`)**:
   - Dedicated `RotatingFileHandler` streams (`maxBytes=5 MiB`, `backupCount=5`, UTF-8) fed by live daemon pipe readers (`start_pipe_log_pump`) for `supervisor.log`, `backend.log`, `frontend.log`, `backend_desktop.log`, and `frontend_desktop.log` so errors are preserved without unbounded growth.
4. **Saki-Owned PID Tracking, Port Protection & Safe Cleanup (`PidManifest`, `is_saki_owned_cmdline`, `terminate_process_tree`, `WindowsJobObject`)**:
   - Binds child trees to `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`.
   - Tracks launched PIDs in `data/logs/supervisor_pids.json` and `desktop_supervisor_pids.json`.
   - Before freeing ports `8000` / `3000`, validates PID ownership (`uvicorn.*backend.main:app`, `saki/frontend/.*next`, `start_saki.py`, `start_saki_desktop.py`) and explicitly excludes unrelated `python.exe`, `node.exe`, and `ollama.exe` processes.
5. **Health Monitoring & Graceful Shutdown**:
   - Detects healthy pre-existing Saki services before launching duplicates (`--monitor`, `--stop`, `--restart`, `--no-monitor`), restarts exited child services in `monitor_loop` (up to 3 bounded retries), and stops all managed children gracefully on shutdown.

## Verification Results
- **Unit & Regression Tests**:
  - `unittest` (`backend.tests.test_process_supervisor`, `backend.tests.test_phase5_desktop_companion`, `backend.tests.test_resilience_and_search_routing`): `Ran 22 tests in 2.188s — OK` (`task-29752`).
  - `pytest` (`test_phase5_desktop_companion.py`, `test_process_supervisor.py`): `13 passed, 1 failed` (`task-29759` prerequisite run; the sole failure was `test_protected_memory_invariant` because `data/memory.json` already had SHA-256 `903DEF...5A2` on disk prior to resume).
- **Live Isolated-Port Windows Acceptance Test (`scratch/test_supervisor_e2e.py`, `task-29797`, exit `0`)**:
  - Started supervised FastAPI (`127.0.0.1:8251`) and Next.js (`127.0.0.1:3251`).
  - Verified `0` visible console windows (`Win32 EnumWindows`) across initial startup, `/avatar`, `/voice`, backend API calls, and live frontend restart.
  - Verified non-empty rotating logs (`backend.log = 688 B`, `frontend.log = 7448 B`, `supervisor.log = 833 B`).
  - Verified `0` remaining orphans after `stop_all()`.
