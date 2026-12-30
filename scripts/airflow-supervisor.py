"""Foreground local Airflow components; skip wildcard-bound auxiliary log servers."""

import signal
import subprocess
import time
from pathlib import Path

airflow = str(Path(__file__).resolve().parents[1] / ".venv-airflow/bin/airflow")
commands = [
    [airflow, "api-server", "--host", "127.0.0.1", "--port", "8089"],
    [airflow, "scheduler", "--skip-serve-logs"],
    [airflow, "dag-processor"],
    [airflow, "triggerer", "--skip-serve-logs"],
]
children = []


def stop(signum, frame):
    raise KeyboardInterrupt


signal.signal(signal.SIGTERM, stop)
signal.signal(signal.SIGINT, stop)
try:
    for command in commands:
        children.append(subprocess.Popen(command))
    while True:
        for child in children:
            if child.poll() is not None:
                raise SystemExit(
                    f"Airflow component exited: {child.args[1]}; code={child.returncode}"
                )
        time.sleep(1)
except KeyboardInterrupt:
    pass
finally:
    for child in children:
        if child.poll() is None:
            child.terminate()
    for child in children:
        try:
            child.wait(timeout=10)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=5)
