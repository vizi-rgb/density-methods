"""Run bookkeeping: git state, environment, memory, run directories, JSON I/O."""

import json
import platform
import resource
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import psutil

from common.paths import REPO_ROOT, RESULTS_DIR

_PROCESS = psutil.Process()


def rss_mb() -> float:
    return _PROCESS.memory_info().rss / 2**20


def peak_rss_mb() -> float:
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # macOS reports bytes, Linux kilobytes
    return peak / 2**20 if sys.platform == "darwin" else peak / 2**10


def _run(cmd: list[str]) -> str:
    try:
        return subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return ""


def git_info() -> dict[str, Any]:
    status = _run(["git", "status", "--porcelain"])
    return {
        "commit": _run(["git", "rev-parse", "HEAD"]),
        "branch": _run(["git", "rev-parse", "--abbrev-ref", "HEAD"]),
        "dirty": bool(status),
        "status_porcelain": status.splitlines(),
    }


def env_info(device: str | None = None) -> dict[str, Any]:
    import cv2
    import torch
    import ultralytics

    cpu = _run(["sysctl", "-n", "machdep.cpu.brand_string"]) if sys.platform == "darwin" else platform.processor()
    return {
        "platform": platform.platform(),
        "machine": platform.machine(),
        "cpu": cpu,
        "cpu_count": psutil.cpu_count(logical=True),
        "ram_gb": round(psutil.virtual_memory().total / 2**30, 1),
        "python": sys.version.split()[0],
        "torch": torch.__version__,
        "ultralytics": ultralytics.__version__,
        "opencv": cv2.__version__,
        "numpy": np.__version__,
        "device": device,
        "mps_available": bool(torch.backends.mps.is_available()),
    }


def _default(obj: Any) -> Any:
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        return float(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, (set, tuple)):
        return list(obj)
    raise TypeError(f"Not JSON serializable: {type(obj)}")


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, default=_default) + "\n")


def read_json(path: Path) -> Any:
    return json.loads(Path(path).read_text())


def make_run_dir(experiment: str, tag: str) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = RESULTS_DIR / experiment / f"{stamp}_{tag}"
    run_dir.mkdir(parents=True, exist_ok=False)
    return run_dir


def write_run_header(run_dir: Path, params: dict[str, Any], device: str | None) -> None:
    """params.json (all params + git + argv) and env.json — mandatory for every run."""
    write_json(
        run_dir / "params.json",
        {
            "params": params,
            "git": git_info(),
            "argv": sys.argv,
            "started_at": datetime.now().isoformat(timespec="seconds"),
        },
    )
    write_json(run_dir / "env.json", env_info(device))
