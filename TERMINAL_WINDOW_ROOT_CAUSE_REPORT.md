# SAKI — Terminal Window Pop-Up Root Cause Report

## Audited Process-Launching Locations
Scanned all active Python, TypeScript/TSX, Batch, CMD, and VBScript sources (excluding `venv`, `node_modules`, `.next`, `.git`, backups) for `subprocess`, `Popen`, `os.system`, `child_process`, `spawn`, `exec`, `powershell`, `cmd.exe`, `CREATE_NO_WINDOW`, `DETACHED_PROCESS`, `shell=True`, and `start`:

- `start_saki.py`
- `start_saki_desktop.py`
- `run_saki.bat`, `run_saki_desktop.bat`, `run_saki_3d.bat`, `run_saki_v2.bat`, `view_saki_3d.bat`
- `chat.py`, `proactive.py`
- `backend/services/tts_service.py` (`PiperTTSProvider.synthesize`)
- `frontend/src/**` (confirmed zero Node `child_process` / `spawn` / `exec` calls)

## Actual Sources of Visible Windows Terminal Pop-Ups
1. **Invalid Win32 Flag Combination (`CREATE_NO_WINDOW | DETACHED_PROCESS`)**
   - `start_saki.py:44-48` and `start_saki_desktop.py:63-65` combined `CREATE_NO_WINDOW (0x08000000)` with `DETACHED_PROCESS (0x00000008)` inside `_win_hidden_kwargs(detached=True)`.
   - On Windows `CreateProcessW`, `CREATE_NO_WINDOW` and `DETACHED_PROCESS` are mutually exclusive creation flags, breaking reliable console suppression for detached launches (`ollama serve`, Uvicorn backend, Next.js frontend).
2. **`shell=True` `netstat` and `taskkill` Spawns**
   - `start_saki.py:121, 144, 147` and `start_saki_desktop.py:369, 411, 414, 839, 849` invoked `cmd.exe /c netstat -ano` and `cmd.exe /c taskkill /F /T /PID <pid>` via `shell=True`.
   - Each call allocated a nested `cmd.exe` intermediate shell process and risked terminating non-Saki processes when ports were inspected without ownership checks.
3. **PowerShell Shortcut Creation & `.bat` Shortcut Target**
   - `start_saki.py:270-275` and `start_saki_desktop.py:758-763` spawned `powershell -NoProfile -WindowStyle Hidden ...` and wrote Desktop `.lnk` files targeting `run_saki.bat` / `run_saki_desktop.bat` (which themselves run inside `cmd.exe`).
4. **Unsuppressed `subprocess.run` / `Popen` Calls**
   - `start_saki.py:66-79` (`check_and_setup_venv`, `check_and_setup_frontend`) and `start_saki.py:314-318` lacked `_win_hidden_kwargs()`.
   - `chat.py:78, 162` and `proactive.py:95` executed `subprocess.run(["ollama", "run", ...])` on Windows with default console flags (allocating visible consoles whenever triggered from a non-console GUI host like `pythonw.exe`).
   - `backend/services/tts_service.py:516-523` (`PiperTTSProvider.synthesize`) set `CREATE_NO_WINDOW` without `STARTUPINFO(STARTF_USESHOWWINDOW, wShowWindow=SW_HIDE)`.
5. **Unbounded Non-Rotating Logs & Missing Central Supervisor in `start_saki.py`**
   - `start_saki.py` previously opened `data/backend.log` and `data/frontend.log` in truncated `"w"` mode, never closed/rotated logs cleanly, never tracked owned PIDs or Windows Job Objects, and could exit without supervising or gracefully stopping managed services.
6. **Batch `start "Title"` Console Spawns (`run_saki.bat`, `run_saki_desktop.bat`)**
   - Clicking `run_saki.bat` / `run_saki_desktop.bat` opened `cmd.exe` and the `:DESKTOP_APP` branch used `start "Saki AI Desktop Companion" "venv\Scripts\pythonw.exe" ...`.

## Remediation Mapping
All items above have been consolidated onto [process_supervisor.py](file:///c:/Users/gurus/work/saki/backend/core/process_supervisor.py), [launch_saki_silent.vbs](file:///c:/Users/gurus/work/saki/launch_saki_silent.vbs), and updated call sites in [start_saki.py](file:///c:/Users/gurus/work/saki/start_saki.py), [start_saki_desktop.py](file:///c:/Users/gurus/work/saki/start_saki_desktop.py), [chat.py](file:///c:/Users/gurus/work/saki/chat.py), [proactive.py](file:///c:/Users/gurus/work/saki/proactive.py), [tts_service.py](file:///c:/Users/gurus/work/saki/backend/services/tts_service.py), [run_saki.bat](file:///c:/Users/gurus/work/saki/run_saki.bat), and [run_saki_desktop.bat](file:///c:/Users/gurus/work/saki/run_saki_desktop.bat).
