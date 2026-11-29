from functools import lru_cache
from pathlib import Path
from typing import Tuple

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    redis_url: str = "redis://localhost:6379/0"

    data_dir: Path = BACKEND_ROOT / "data"
    max_upload_mb: int = 1000

    cors_origins: list[str] = ["http://localhost:5173"]

    # job state kept in Redis (RQ job meta); how long a finished job's
    # state/output stays queryable via GET /api/heatmaps/{job_id}.
    job_ttl_seconds: int = 24 * 60 * 60

    # max runtime of one RQ job before the worker kills it (RQ default: 180s).
    job_timeout_seconds: int = 6 * 60 * 60

    # matches the values lib/main.py uses for its own reference pipeline run.
    momentum_buffer_size: int = 15
    default_max_lost_frames: int = 10
    heatmap_fixed_max: float = 3.0
    heatmap_alpha: float = 0.5
    heatmap_sigma: float = 25.0

    birdseye_display_scale: int = 1

    progress_update_every_n_frames: int = 10

    @property
    def videos_dir(self) -> Path:
        return self.data_dir / "videos"

    @property
    def jobs_dir(self) -> Path:
        return self.data_dir / "jobs"

    def get_visualizer_defaults(self) -> Tuple:
        return self.heatmap_fixed_max, self.heatmap_alpha, self.heatmap_sigma


@lru_cache
def get_settings() -> Settings:
    return Settings()
