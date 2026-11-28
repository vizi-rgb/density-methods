"""BoT-SORT offline on cached detections, reproducing `model.track()` frame by frame.

Mirrors `ultralytics/trackers/track.py::on_predict_postprocess_end`:
`det = result.boxes.cpu().numpy()` -> `tracker.update(det, img)` -> if any tracks,
`result = result[idx]; result.update(boxes=tracks[:, :-1])` (which clips to the image);
if no tracks, the result keeps the raw (untracked) detections. The image is only used by
GMC / ReID, both off in lib/config/botsort.yaml (`gmc_method: none`, `with_reid: False`),
so it is passed as None.

Ultralytics builds the tracker with `frame_rate=30` regardless of the video fps, so
`max_time_lost == track_buffer` frames.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import yaml
from ultralytics.engine.results import Boxes
from ultralytics.trackers.track import TRACKER_MAP
from ultralytics.utils import IterableSimpleNamespace

from config.config_loader import ConfigLoader, TrackerConfig

ULTRALYTICS_FRAME_RATE = 30


def tracker_config(**overrides: Any) -> dict[str, Any]:
    """lib/config/botsort.yaml + overrides (file itself is never modified)."""
    cfg = dict(ConfigLoader.load_tracker_config(TrackerConfig.BOTSORT))
    unknown = set(overrides) - set(cfg)
    if unknown:
        raise KeyError(f"Unknown tracker params: {sorted(unknown)}")
    cfg.update(overrides)
    if cfg.get("gmc_method") not in {"none", "None", None} or cfg.get("with_reid"):
        raise ValueError("Offline tracking requires gmc_method: none and with_reid: False")
    return cfg


def write_tracker_yaml(cfg: dict[str, Any], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(cfg, sort_keys=False))
    return path


@dataclass
class FrameTracks:
    """What the pipeline sees for one frame (= `raw.boxes` after tracking)."""

    data: np.ndarray  # tracked: (M, 7) x1,y1,x2,y2,id,conf,cls (float32); untracked: (K, 6) raw detections
    is_track: bool

    @property
    def xyxy(self) -> np.ndarray:
        return self.data[:, :4]

    @property
    def ids(self) -> np.ndarray:
        return self.data[:, 4].astype(int) if self.is_track else np.zeros(len(self.data), dtype=int)

    @property
    def conf(self) -> np.ndarray:
        return self.data[:, 5] if self.is_track else self.data[:, 4]

    def points(self) -> list[tuple[float, float, int]]:
        """(x, y, track_id) as StreamedYoloPredictionsAdapter: bbox bottom-centre, id 0 if untracked."""
        xyxy = self.xyxy
        x = (xyxy[:, 0] + xyxy[:, 2]) / 2
        y = (xyxy[:, 1] + xyxy[:, 3]) / 2
        h = xyxy[:, 3] - xyxy[:, 1]
        # float32 math as torch xyxy2xywh, then python-float math as the adapter (tolist())
        return [(float(xi), float(yi) + float(hi) / 2, int(i)) for xi, yi, hi, i in zip(x, y, h, self.ids)]


class OfflineTracker:
    def __init__(self, cfg: dict[str, Any], orig_shape: tuple[int, int]):
        self.cfg = cfg
        self.orig_shape = orig_shape
        self.tracker = TRACKER_MAP[cfg["tracker_type"]](
            args=IterableSimpleNamespace(**cfg), frame_rate=ULTRALYTICS_FRAME_RATE
        )
        self.tracker.reset()  # also resets the global track-id counter (fresh process == id 1)

    def update(self, dets: np.ndarray) -> FrameTracks:
        boxes = Boxes(dets.copy(), self.orig_shape)
        tracks = self.tracker.update(boxes, None, None)
        if len(tracks) == 0:
            return FrameTracks(dets.astype(np.float32), is_track=False)
        data = np.asarray(tracks[:, :-1], dtype=np.float32).copy()  # tracker returns float32
        h, w = self.orig_shape
        data[:, [0, 2]] = data[:, [0, 2]].clip(0, w)  # Results.update -> ops.clip_boxes
        data[:, [1, 3]] = data[:, [1, 3]].clip(0, h)
        return FrameTracks(data, is_track=True)
