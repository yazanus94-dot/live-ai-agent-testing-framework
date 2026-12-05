import os
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_cli_live_api_without_key_exits_clearly():
    env = os.environ.copy()
    env.pop("OPENAI_API_KEY", None)

    completed = subprocess.run(
        [sys.executable, "-m", "src.cli", "run", "--live-api"],
        cwd=PROJECT_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )

    output = completed.stdout + completed.stderr
    assert completed.returncode == 2
    assert "OPENAI_API_KEY" in output
    assert "LIVE API MODE" not in completed.stdout
    assert "MOCK MODE" not in completed.stdout
