"""Detection cache: YOLO run ONCE per (video, weights, imgsz, iou, conf_min, frame range).

Stores every detection before the tracker (x1, y1, x2, y2, conf, cls; float32, exactly as
`result.boxes.data`), plus per-frame Ultralytics timings (`raw.speed`), wall time and RSS
of the run that produced the cache. A higher `conf` is a post-hoc filter `conf > c`, which
matches running YOLO with that conf: YOLO26 is end-to-end (no NMS) and Ultralytics keeps
`pred[pred[:, 4] > conf][:max_det]` from the same top-k head output.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from tqdm import tqdm

from common.paths import DET_CACHE_DIR, weights_path
from common.runinfo import env_info, git_info, peak_rss_mb, read_json, rss_mb, write_json
from common.videos import VideoSpec

CONF_MIN = 0.10
DEFAULT_IOU = 0.7
SPEED_KEYS = ("preprocess", "inference", "postprocess")


def cache_key(video: str, weights: str, imgsz: int, conf_min: float, iou: float, max_frames: int | None) -> str:
    frames = "all" if max_frames is None else f"f{max_frames}"
    return f"{video}_{weights}_imgsz{imgsz}_conf{conf_min:.2f}_iou{iou:.2f}_{frames}"


@dataclass
class DetectionCache:
    key: str
    meta: dict[str, Any]
    boxes: np.ndarray  # (N, 6) float32: x1, y1, x2, y2, conf, cls
    offsets: np.ndarray  # (F + 1,) int64, frame i = boxes[offsets[i]:offsets[i + 1]]
    speed_ms: np.ndarray  # (F, 3) preprocess / inference / postprocess
    wall_ms: np.ndarray  # (F,) wall time per frame incl. video decode
    rss_mb: np.ndarray  # (F,)
    names: dict[int, str] = field(default_factory=dict)

    @property
    def n_frames(self) -> int:
        return len(self.offsets) - 1

    @property
    def orig_shape(self) -> tuple[int, int]:
        return tuple(self.meta["orig_shape"])

    def frame(self, idx: int, conf: float | None = None) -> np.ndarray:
        dets = self.boxes[self.offsets[idx] : self.offsets[idx + 1]]
        if conf is not None and conf > self.meta["params"]["conf_min"]:
            dets = dets[dets[:, 4] > conf]  # same strict '>' as Ultralytics
        return dets


def _paths(key: str) -> tuple[Path, Path]:
    return DET_CACHE_DIR / f"{key}.npz", DET_CACHE_DIR / f"{key}.json"


def load(key: str) -> DetectionCache | None:
    npz_path, json_path = _paths(key)
    if not (npz_path.exists() and json_path.exists()):
        return None
    meta = read_json(json_path)
    data = np.load(npz_path)
    return DetectionCache(
        key=key,
        meta=meta,
        boxes=data["boxes"],
        offsets=data["offsets"],
        speed_ms=data["speed_ms"],
        wall_ms=data["wall_ms"],
        rss_mb=data["rss_mb"],
        names={int(k): v for k, v in meta["names"].items()},
    )


def build_or_load(
    video: VideoSpec,
    weights: str = "yolo26n",
    imgsz: int = 640,
    iou: float = DEFAULT_IOU,
    conf_min: float = CONF_MIN,
    device: str = "cpu",
    max_frames: int | None = None,
    rebuild: bool = False,
) -> DetectionCache:
    key = cache_key(video.name, weights, imgsz, conf_min, iou, max_frames)
    if not rebuild and (cached := load(key)) is not None:
        return cached

    from models import YOLOModel

    model = YOLOModel(str(video.path))
    model.config["weights"] = weights_path(weights)
    t_load = time.perf_counter()
    yolo = model._get_model()  # load weights outside of the measured loop
    load_s = time.perf_counter() - t_load

    stream = model.run_prediction(
        show=False, stream=True, conf=conf_min, iou=iou, imgsz=imgsz, device=device, verbose=False
    )
    boxes, counts, speed, wall, rss = [], [], [], [], []
    orig_shape = None
    t_start = t_prev = time.perf_counter()
    for i, raw in enumerate(tqdm(stream, desc=f"YOLO {key}", total=max_frames, unit="fr")):
        data = raw.boxes.data.cpu().numpy().astype(np.float32, copy=False)
        boxes.append(data)
        counts.append(len(data))
        speed.append([raw.speed.get(k) or 0.0 for k in SPEED_KEYS])
        now = time.perf_counter()
        wall.append((now - t_prev) * 1000)
        t_prev = now
        rss.append(rss_mb())
        orig_shape = raw.orig_shape
        if max_frames is not None and i + 1 >= max_frames:
            break
    total_s = time.perf_counter() - t_start

    offsets = np.concatenate([[0], np.cumsum(counts)]).astype(np.int64)
    speed_ms = np.asarray(speed, dtype=np.float64)
    wall_ms = np.asarray(wall, dtype=np.float64)
    n = len(counts)
    meta = {
        "key": key,
        "params": {
            "video": video.name,
            "video_path": video.path,
            "weights": weights,
            "weights_path": weights_path(weights),
            "imgsz": imgsz,
            "iou": iou,
            "conf_min": conf_min,
            "device": device,
            "max_frames": max_frames,
            "classes": model.config["classes"],
        },
        "orig_shape": list(orig_shape),
        "names": {int(k): v for k, v in yolo.names.items()},
        "frames": n,
        "detections_total": int(offsets[-1]),
        "timing": {
            "weights_load_s": load_s,
            "total_s": total_s,
            "fps_wall": n / total_s if total_s else None,
            "ms_mean": {k: float(speed_ms[:, j].mean()) for j, k in enumerate(SPEED_KEYS)},
            "ms_yolo_mean": float(speed_ms.sum(axis=1).mean()),
            "fps_yolo": 1000.0 / float(speed_ms.sum(axis=1).mean()),
            "wall_ms_mean": float(wall_ms.mean()),
        },
        "memory": {"peak_rss_mb": peak_rss_mb(), "rss_mb_max_sampled": float(max(rss))},
        "env": env_info(device),
        "git": git_info(),
    }
    npz_path, json_path = _paths(key)
    npz_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = npz_path.with_suffix(".tmp.npz")
    np.savez_compressed(
        tmp,
        boxes=np.concatenate(boxes) if boxes and offsets[-1] else np.zeros((0, 6), np.float32),
        offsets=offsets,
        speed_ms=speed_ms,
        wall_ms=wall_ms,
        rss_mb=np.asarray(rss, dtype=np.float64),
    )
    tmp.replace(npz_path)
    write_json(json_path, meta)
    return load(key)
