import os
from pathlib import Path

ROOT = Path(os.getenv("TIPLOT_HOME") or Path(__file__).resolve().parents[1] / "local-data")
ROOT.mkdir(parents=True, exist_ok=True)


def directory(name):
    folder = ROOT / name
    folder.mkdir(exist_ok=True)
    return folder.as_posix() + "/"
