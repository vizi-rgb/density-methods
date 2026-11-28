"""Compatibility test: offline (cache + conf filter + OfflineTracker) == model.track().

Track ids must match exactly; coordinates within `atol` px (default 1e-3: observed
differences are 1 float32 ULP, ~1.2e-4 px at x ~ 1000).

Compares, frame by frame, the tracked boxes (x1,y1,x2,y2,id,conf,cls) and the points that
StreamedYoloPredictionsAdapter yields from the real `model.track()` stream against the
offline reproduction. Must pass before trusting any sweep run from cache.
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

import numpy as np
from tqdm import tqdm

from core.adapter.predictions_adapter import StreamedYoloPredictionsAdapter

from common.detection_cache import DetectionCache
from common.paths import weights_path
from common.tracking import OfflineTracker, tracker_config, write_tracker_yaml
from common.videos import VideoSpec


def check(
    cache: DetectionCache, video: VideoSpec, conf: float, track_buffer: int, device: str = "cpu", atol: float = 1e-3
) -> dict[str, Any]:
    from models import YOLOModel

    p = cache.meta["params"]
    cfg = tracker_config(track_buffer=track_buffer)
    adapter = StreamedYoloPredictionsAdapter()

    # 1. live model.track(). Track ids come from a process-global counter
    # (BaseTrack._count), so live and offline must not run interleaved.
    model = YOLOModel(str(video.path))
    model.config["weights"] = weights_path(p["weights"])
    live_frames: list[tuple[bool, np.ndarray, list[tuple[float, float, int]]]] = []
    with tempfile.TemporaryDirectory() as tmp:
        yaml_path = write_tracker_yaml(cfg, Path(tmp) / "botsort.yaml")
        stream = model.run_tracking(
            show=False,
            stream=True,
            tracker_path=yaml_path,
            conf=conf,
            iou=p["iou"],
            imgsz=p["imgsz"],
            device=device,
            verbose=False,
        )
        for i, raw in enumerate(tqdm(stream, desc="model.track()", total=cache.n_frames, unit="fr")):
            live_points = [(pt.x, pt.y, int(pt.track_id)) for pt in adapter.to_predictions(raw).points]
            live_frames.append((bool(raw.boxes.is_track), raw.boxes.data.cpu().numpy(), live_points))
            if i + 1 >= cache.n_frames:
                break

    # 2. offline on cache (OfflineTracker resets the global id counter)
    offline = OfflineTracker(cfg, cache.orig_shape)
    mismatches: list[dict[str, Any]] = []
    max_box_diff = 0.0
    max_point_diff = 0.0
    n = len(live_frames)
    for i, (live_is_track, live, live_points) in enumerate(live_frames):
        ft = offline.update(cache.frame(i, conf))
        off_points = ft.points()
        problem = None
        if live_is_track != ft.is_track:
            problem = f"is_track live={live_is_track} offline={ft.is_track}"
        elif live.shape != ft.data.shape:
            problem = f"shape live={live.shape} offline={ft.data.shape}"
        else:
            if len(live):
                d = float(np.abs(live.astype(np.float64) - ft.data.astype(np.float64)).max())
                max_box_diff = max(max_box_diff, d)
                if ft.is_track and not np.array_equal(live[:, 4], ft.data[:, 4]):
                    problem = "track ids differ"
                elif d > atol:
                    problem = f"box diff {d:.6f}"
            if problem is None:
                if [q[2] for q in live_points] != [q[2] for q in off_points]:
                    problem = "point ids differ"
                elif live_points:
                    pdiff = max(abs(a[0] - b[0]) + abs(a[1] - b[1]) for a, b in zip(live_points, off_points))
                    max_point_diff = max(max_point_diff, pdiff)
                    if pdiff > atol:
                        problem = f"point diff {pdiff:.6f}"
        if problem:
            mismatches.append({"frame": i, "problem": problem})

    return {
        "passed": not mismatches and n == cache.n_frames,
        "frames_compared": n,
        "frames_in_cache": cache.n_frames,
        "conf": conf,
        "track_buffer": track_buffer,
        "max_abs_box_diff": max_box_diff,
        "max_abs_point_diff": max_point_diff,
        "mismatches": mismatches[:50],
        "mismatch_count": len(mismatches),
    }
