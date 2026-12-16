"""Run the web and optional Studio workers as one service. Let the host supervise restarts."""

import os
import signal
import subprocess
import sys
import time


def run():
    os.umask(0o077)
    from tablecall.store import Store

    Store()  # Initialize the key and WAL before the independent processes start.
    procs = []
    stopped = False

    def stop(sig, frame):
        nonlocal stopped
        stopped = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        commands = [
            [
                "uvicorn",
                "tablecall.app:create_app",
                "--factory",
                "--no-access-log",
                "--host",
                "0.0.0.0",
                "--port",
                os.getenv("PORT", "3000"),
            ]
        ]
        if os.getenv("STUDIO_ENABLED") == "yes":
            commands.append(["studio", "serve"])
        for args in commands:
            procs.append(subprocess.Popen([sys.executable, "-m", *args], start_new_session=True))
        while not stopped:
            if any(child.poll() is not None for child in procs):
                return 1
            time.sleep(0.5)
        return 0
    finally:
        for child in procs:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGTERM)
        for child in procs:
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait()


if __name__ == "__main__":
    sys.exit(run())
