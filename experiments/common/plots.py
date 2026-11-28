"""Standard side-data plots of a run (PNG to plots/, never plt.show())."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402


def _save(fig, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def standard_plots(per_frame: pd.DataFrame, tracks: pd.DataFrame, track_lengths: pd.Series, out_dir: Path, fps: float) -> None:
    t = per_frame["t_s"]

    fig, ax = plt.subplots(figsize=(10, 4))
    ax.plot(t, per_frame["n_det"], label="detekcje YOLO (po conf)")
    ax.plot(t, per_frame["n_tracks"], label="tracki z ID")
    ax.set_xlabel("czas [s]"), ax.set_ylabel("liczba"), ax.legend(), ax.grid(alpha=0.3)
    _save(fig, out_dir / "detections_tracks_per_frame.png")

    fig, ax = plt.subplots(figsize=(10, 4))
    cols = [c for c in ["yolo_preprocess_ms", "yolo_inference_ms", "yolo_postprocess_ms", "tracker_ms", "momentum_ms", "heatmaps_ms", "draw_ms"] if c in per_frame]
    ax.stackplot(t, *[per_frame[c].fillna(0) for c in cols], labels=cols)
    ax.set_xlabel("czas [s]"), ax.set_ylabel("ms / klatkę"), ax.legend(fontsize=7, loc="upper right"), ax.grid(alpha=0.3)
    _save(fig, out_dir / "frame_time.png")

    fig, ax = plt.subplots(figsize=(10, 4))
    ax.plot(t, per_frame["rss_mb_yolo_run"], label="RSS run YOLO (cache)")
    ax.plot(t, per_frame["rss_mb_replay"], label="RSS replay")
    ax.set_xlabel("czas [s]"), ax.set_ylabel("MB"), ax.legend(), ax.grid(alpha=0.3)
    _save(fig, out_dir / "rss.png")

    fig, ax = plt.subplots(figsize=(7, 4))
    if len(tracks):
        ax.hist(tracks["conf"], bins=np.linspace(0, 1, 41))
    for x in (0.1, 0.3, 0.4):
        ax.axvline(x, color="k", ls="--", lw=0.8)
    ax.set_xlabel("conf (punkty z trackami)"), ax.set_ylabel("liczba")
    _save(fig, out_dir / "conf_hist.png")

    fig, ax = plt.subplots(figsize=(7, 4))
    if len(track_lengths):
        ax.hist(track_lengths / fps, bins=40)
    ax.axvline(1.0, color="r", ls="--", lw=0.8, label="1 s")
    ax.set_xlabel("długość tracka [s] (liczba klatek z ID / fps)"), ax.set_ylabel("liczba tracków"), ax.legend()
    _save(fig, out_dir / "track_length_hist.png")

    fig, ax = plt.subplots(figsize=(7, 4))
    speeds = tracks["speed_km_h"].dropna() if "speed_km_h" in tracks else pd.Series(dtype=float)
    speeds = speeds[np.isfinite(speeds)]
    if len(speeds):
        ax.hist(speeds.clip(upper=30), bins=60)
    for x in (2.0, 3.5):
        ax.axvline(x, color="k", ls="--", lw=0.8)
    ax.set_xlabel("prędkość [km/h] (mediana z bufora N, obcięte do 30)"), ax.set_ylabel("liczba punktów")
    _save(fig, out_dir / "speed_hist.png")
