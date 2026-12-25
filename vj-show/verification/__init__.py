"""The acceptance test of the VJ show. vj-show/verify.py starts it."""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]              # the vj-show folder under test: a frozen copy in a run
REPO = Path(os.environ.get("VJ_REPO", HERE.parent))     # the repository: .venv, .work, the playback lock
PYTHON = REPO / ".venv" / "bin" / "python"
WORK = REPO / ".work" / "verify"

for folder in (HERE, HERE / "tools", HERE.parent / "mmv-core" / "scripts"):
    sys.path.insert(0, str(folder))
