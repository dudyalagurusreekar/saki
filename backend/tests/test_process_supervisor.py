import ctypes
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest

from backend.core.process_supervisor import (
    CREATE_NO_WINDOW,
    SakiProcessSupervisor,
    hidden_subprocess_kwargs,
    is_saki_owned_cmdline,
    terminate_process_tree,
)

DETACHED_PROCESS = getattr(subprocess, "DETACHED_PROCESS", 0x00000008)


def _visible_windows_for_pids(target_pids: set) -> list[int]:
    """Enumerate visible top-level Win32 HWNDs belonging to any PID in target_pids."""
    if os.name != "nt" or not target_pids:
        return []
    user32 = ctypes.windll.user32
    found: list[int] = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def _cb(hwnd, _lparam):
        if user32.IsWindowVisible(hwnd):
            pid = ctypes.c_ulong()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value in target_pids:
                found.append(int(hwnd))
        return True

    user32.EnumWindows(_cb, 0)
    return found


class TestWindowsProcessSupervisor(unittest.TestCase):
    def test_hidden_kwargs_never_combines_detached_process_with_create_no_window(self):
        import start_saki
        import start_saki_desktop

        for fn in (hidden_subprocess_kwargs, start_saki._win_hidden_kwargs, start_saki_desktop._win_hidden_kwargs):
            kw_fg = fn(detached=False)
            kw_bg = fn(detached=True)
            if os.name == "nt":
                self.assertEqual(kw_fg["creationflags"], CREATE_NO_WINDOW)
                self.assertTrue(bool(kw_bg["creationflags"] & CREATE_NO_WINDOW))
                self.assertFalse(bool(kw_bg["creationflags"] & DETACHED_PROCESS))
                self.assertEqual(kw_fg["startupinfo"].wShowWindow, 0)
                self.assertEqual(kw_bg["startupinfo"].wShowWindow, 0)

    def test_saki_ownership_filter_protects_unrelated_python_node_and_ollama(self):
        root = r"C:\Users\gurus\work\saki"
        self.assertTrue(is_saki_owned_cmdline(r'"python.exe" -m uvicorn backend.main:app --port 8000', root, "backend"))
        self.assertTrue(
            is_saki_owned_cmdline(r'"node.exe" "C:\Users\gurus\work\saki\frontend\node_modules\next\dist\bin\next" start', root, "frontend")
        )
        self.assertFalse(is_saki_owned_cmdline(r'"C:\Local\Ollama\ollama.exe" serve', root))
        self.assertFalse(is_saki_owned_cmdline(r'"python.exe" -m http.server 8000', root, "backend"))
        self.assertFalse(is_saki_owned_cmdline(r'"node.exe" "C:\other\project\server.js"', root, "frontend"))

    def test_live_hidden_spawn_rotating_log_restart_and_graceful_shutdown_without_killing_unrelated(self):
        unrelated = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(20)"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            **hidden_subprocess_kwargs(),
        )
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                logs_dir = os.path.join(tmpdir, "logs")
                sup = SakiProcessSupervisor(root_dir=tmpdir, logs_dir=logs_dir)
                restarted_flag = {"count": 0}

                try:
                    # 1. Spawn a real short-lived worker -> exits -> monitor restarts it once
                    child_code = "import sys, time; print('SAKI_SUP_CHILD_READY', flush=True); time.sleep(0.25 if len(sys.argv)==1 else 20)"
                    proc1 = sup.spawn_managed(
                        "demo_worker",
                        [sys.executable, "-c", child_code],
                        cwd=tmpdir,
                        logger=sup.backend_logger,
                    )
                    self.assertIn(proc1.pid, sup.owned_pids)
                    self.assertIn(proc1.pid, sup.manifest.tracked_pids())
                    time.sleep(0.15)
                    self.assertEqual(_visible_windows_for_pids({proc1.pid}), [])

                    def _restart(name: str):
                        if name == "demo_worker" and restarted_flag["count"] == 0:
                            restarted_flag["count"] += 1
                            p = sup.spawn_managed(
                                "demo_worker",
                                [sys.executable, "-c", child_code, "stay"],
                                cwd=tmpdir,
                                logger=sup.backend_logger,
                            )
                            sup._stop_event.set()
                            return p
                        return None

                    t = threading.Thread(
                        target=lambda: sup.monitor_loop(restart_fn=_restart, poll_interval=0.15, max_restarts_per_service=2),
                        daemon=True,
                    )
                    t.start()
                    t.join(timeout=5.0)
                    self.assertEqual(restarted_flag["count"], 1)

                    # Ownership guard must NEVER kill unrelated process
                    self.assertFalse(
                        terminate_process_tree(unrelated.pid, only_if_saki_owned=True, root_dir=tmpdir, expected_role="backend")
                    )
                    self.assertIsNone(unrelated.poll())

                    time.sleep(0.15)
                finally:
                    sup.stop_all()

                # Rotating logs must contain child output & supervisor events
                be_log = os.path.join(logs_dir, "backend.log")
                sup_log = os.path.join(logs_dir, "supervisor.log")
                self.assertTrue(os.path.isfile(be_log))
                self.assertTrue(os.path.isfile(sup_log))
                with open(be_log, "r", encoding="utf-8") as f:
                    self.assertIn("SAKI_SUP_CHILD_READY", f.read())

                # Unrelated sibling process MUST still be alive!
                self.assertIsNone(unrelated.poll())
        finally:
            if unrelated.poll() is None:
                unrelated.terminate()
                unrelated.wait(timeout=3.0)


if __name__ == "__main__":
    unittest.main()
