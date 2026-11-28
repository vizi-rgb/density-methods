from pathlib import Path

from project_root import PROJECT_ROOT  # = lib/

EXPERIMENTS_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = EXPERIMENTS_DIR.parent
RESULTS_DIR = EXPERIMENTS_DIR / "results"
DET_CACHE_DIR = RESULTS_DIR / "_cache" / "det"
WEIGHTS_DIR = PROJECT_ROOT / "data" / "weights"


def weights_path(weights: str) -> Path:
    path = WEIGHTS_DIR / f"{weights}.pt"
    if not path.exists():
        raise FileNotFoundError(f"Weights not found: {path}")
    return path
