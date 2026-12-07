"""``tests/e2e_server.py`` sets the environment of the process-wide config before importing the
application, so its module-level imports must not load ``semant_demo.config`` (#937)."""
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]


def test_importing_the_e2e_server_does_not_create_the_config():
    loaded = subprocess.run(
        [sys.executable, "-c", "import sys, tests.e2e_server; print('semant_demo.config' in sys.modules)"],
        cwd=BACKEND, capture_output=True, text=True, check=True).stdout.strip()
    assert loaded == "False"
