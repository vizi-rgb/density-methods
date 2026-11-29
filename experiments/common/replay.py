"""One configuration = cached detections -> conf filter -> BoT-SORT offline -> all maps.

Writes into `out_dir` (= results/<exp>/<run>/<config>/):
  per_frame.csv, tracks.csv, summary.json, maps_last.npz,
  frames/yolo/<idx>.png, frames/<map>/<idx>.png, plots/*.png
YOLO timings / RSS come from the run that built the cache (CLAUDE.md), tracker and our
modules are measured here.
"""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from tqdm import tqdm

from core.helpers import DataSourceInfoReader
from core.helpers.data_source_info import DataSourceInfo

from common.detection_cache import SPEED_KEYS, DetectionCache
from common.frames import MapRenderer, SequentialFrameReader, VisParams, imwrite, map_dirname, yolo_plot
from common.pipeline import HeatmapSuite, MapParams, map_stats
from common.plots import standard_plots
from common.runinfo import peak_rss_mb, rss_mb, write_json
from common.tracking import OfflineTracker, tracker_config
from common.videos import VideoSpec


@dataclass
class ReplayConfig:
    conf: float = 0.25
    track_buffer: int = 30
    tracker_overrides: dict[str, Any] = field(default_factory=dict)  # extra botsort.yaml overrides (e.g. fuse_score)
    map_params: MapParams = field(default_factory=MapParams)  # max_lost_frames forced = track_buffer
    vis: VisParams = field(default_factory=VisParams)
    save_frames: list[int] = field(default_factory=list)  # YOLO frames (+ maps if map_frames is None)
    map_frames: list[int] | None = None  # frames with map overlays; None = save_frames
    save_maps: list[str] | None = None  # None = all maps
    save_yolo: bool = True
    stats_every: int = 1
    save_last_maps: bool = True

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["map_params"] = self.map_params.to_dict()
        return d


def _metadata(video: VideoSpec) -> DataSourceInfo:
    md = DataSourceInfoReader(video.path).read()
    assert md.fps, f"fps unknown for {video.path}"
    return md


def _summary_stats(values: np.ndarray) -> dict[str, float | None]:
    if len(values) == 0:
        return {"min": None, "median": None, "p90": None, "max": None, "mean": None}
    return {
        "min": float(np.min(values)),
        "median": float(np.median(values)),
        "p90": float(np.percentile(values, 90)),
        "max": float(np.max(values)),
        "mean": float(np.mean(values)),
    }


def run_config(cache: DetectionCache, video: VideoSpec, cfg: ReplayConfig, out_dir: Path, label: str = "") -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    n = cache.n_frames
    md = _metadata(video)
    fps = float(md.fps)

    cfg.map_params.max_lost_frames = cfg.track_buffer  # L = track_buffer (PLAN.md E1)
    tcfg = tracker_config(track_buffer=cfg.track_buffer, **cfg.tracker_overrides)
    tracker = OfflineTracker(tcfg, cache.orig_shape)
    suite = HeatmapSuite(md, video, cfg.map_params)
    renderer = MapRenderer(cfg.vis)
    yolo_set = set(cfg.save_frames) if cfg.save_yolo else set()
    map_set = set(cfg.save_frames if cfg.map_frames is None else cfg.map_frames)
    save_set = yolo_set | map_set
    save_maps = suite.map_names() if cfg.save_maps is None else [m for m in cfg.save_maps if m in suite.map_names()]
    reader = SequentialFrameReader(video.path, sorted(save_set)) if save_set else None

    hi, lo, new = tcfg["track_high_thresh"], tcfg["track_low_thresh"], tcfg["new_track_thresh"]
    rows: list[dict[str, Any]] = []
    track_rows: list[dict[str, Any]] = []
    prev_ids: set[int] = set()
    seen_ids: set[int] = set()
    t_start = time.perf_counter()

    for i in tqdm(range(n), desc=label or out_dir.name, unit="fr", leave=False):
        image = reader.next() if reader else None
        dets = cache.frame(i, cfg.conf)

        t0 = time.perf_counter()
        ft = tracker.update(dets)
        tracker_ms = (time.perf_counter() - t0) * 1000

        points = ft.points()
        updates, timing = suite.step(points)

        ids = set(int(x) for x in ft.ids if x != 0)
        dconf = dets[:, 4]
        wh = dets[:, 2:4] - dets[:, 0:2]
        row: dict[str, Any] = {
            "frame_idx": i,
            "t_s": i / fps,
            "n_det": len(dets),
            f"n_det_conf_lt_{hi}": int(np.sum(dconf < hi)),
            f"n_det_conf_gt_{lo}_lt_{hi}": int(np.sum((dconf > lo) & (dconf < hi))),
            f"n_det_conf_{hi}_{new}": int(np.sum((dconf >= hi) & (dconf < new))),
            f"n_det_conf_ge_{new}": int(np.sum(dconf >= new)),
            "conf_min": float(dconf.min()) if len(dets) else np.nan,
            "conf_mean": float(dconf.mean()) if len(dets) else np.nan,
            "conf_max": float(dconf.max()) if len(dets) else np.nan,
            "bbox_w_mean": float(wh[:, 0].mean()) if len(dets) else np.nan,
            "bbox_h_mean": float(wh[:, 1].mean()) if len(dets) else np.nan,
            "bbox_area_mean": float((wh[:, 0] * wh[:, 1]).mean()) if len(dets) else np.nan,
            "frame_is_tracked": ft.is_track,
            "n_tracks": len(ids),
            "n_untracked_points": int(np.sum(ft.ids == 0)),
            "n_new_ids": len(ids - seen_ids),
            "n_lost_ids": len(prev_ids - ids),
            **{f"yolo_{k}_ms": float(cache.speed_ms[i, j]) for j, k in enumerate(SPEED_KEYS)},
            "yolo_wall_ms": float(cache.wall_ms[i]),
            "tracker_ms": tracker_ms,
            "momentum_ms": timing.momentum_ms,
            "heatmaps_ms": timing.heatmaps_ms,
            "draw_ms": 0.0,
            "rss_mb_yolo_run": float(cache.rss_mb[i]),
        }
        seen_ids |= ids
        prev_ids = ids

        for (x, y, tid), conf, xyxy, upd in zip(points, ft.conf, ft.xyxy, updates):
            track_rows.append(
                {
                    "frame_idx": i,
                    "track_id": tid,
                    "x": x,
                    "y": y,
                    "conf": float(conf),
                    "x1": float(xyxy[0]),
                    "y1": float(xyxy[1]),
                    "x2": float(xyxy[2]),
                    "y2": float(xyxy[3]),
                    "speed_km_h": upd.speed_km_per_h,
                    "speed_px_s": upd.speed_px_per_s,
                    "direction": upd.direction_label,
                    "direction_world": upd.direction_label_world,
                    "world_x": float(upd.current_point_world.x) if upd.current_point_world else np.nan,
                    "world_y": float(upd.current_point_world.y) if upd.current_point_world else np.nan,
                }
            )

        need_stats = cfg.stats_every > 0 and (i % cfg.stats_every == 0 or i == n - 1)
        if need_stats or i in map_set:
            maps = suite.maps()
        if need_stats:
            row.update(map_stats(maps))

        if i in save_set:
            t_draw = time.perf_counter()
            if image is None:
                raise RuntimeError(f"Could not read frame {i} from {video.path}")
            if i in yolo_set:
                imwrite(out_dir / "frames" / "yolo" / f"{i}.png", yolo_plot(image, ft, cache.names))
            if i in map_set:
                for name in save_maps:
                    img = renderer.render(name, maps[name], image, suite.overlay_for(name))
                    imwrite(out_dir / "frames" / map_dirname(name) / f"{i}.png", img)
            row["draw_ms"] = (time.perf_counter() - t_draw) * 1000

        row["rss_mb_replay"] = rss_mb()
        rows.append(row)

    total_s = time.perf_counter() - t_start
    if reader:
        reader.close()

    final_maps = suite.maps()
    if cfg.save_last_maps:
        np.savez_compressed(out_dir / "maps_last.npz", **{map_dirname(k): v for k, v in final_maps.items()})

    per_frame = pd.DataFrame(rows)
    per_frame.to_csv(out_dir / "per_frame.csv", index=False)
    tracks = pd.DataFrame(track_rows)
    tracks.to_csv(out_dir / "tracks.csv", index=False)

    tracked = tracks[tracks["track_id"] != 0] if len(tracks) else tracks
    lengths = tracked.groupby("track_id").size() if len(tracked) else pd.Series(dtype=int)
    spans = (tracked.groupby("track_id")["frame_idx"].agg(lambda s: s.max() - s.min() + 1)) if len(tracked) else pd.Series(dtype=int)
    gaps = (spans - lengths) if len(tracked) else pd.Series(dtype=int)
    speeds = tracked["speed_km_h"].dropna().to_numpy(dtype=float) if len(tracked) else np.array([])
    speeds = speeds[np.isfinite(speeds)]

    yolo_ms = cache.speed_ms.sum(axis=1)
    ours_ms = per_frame[["momentum_ms", "heatmaps_ms", "draw_ms"]].sum(axis=1)
    pipe_ms = yolo_ms + per_frame["tracker_ms"].to_numpy() + ours_ms.to_numpy()
    summary = {
        "label": label,
        "video": video.name,
        "cache_key": cache.key,
        "detector": {k: cache.meta["params"][k] for k in ("weights", "imgsz", "iou", "conf_min", "device")},
        "config": cfg.to_dict(),
        "tracker_cfg": tcfg,
        "frames": n,
        "fps_video": fps,
        "time": {
            "replay_total_s": total_s,
            "yolo_total_s_cache_run": float(yolo_ms.sum() / 1000),
            "yolo_wall_total_s_cache_run": cache.meta["timing"]["total_s"],
            "tracker_total_s": float(per_frame["tracker_ms"].sum() / 1000),
            "ours_total_s": float(ours_ms.sum() / 1000),
        },
        "fps": {
            "yolo_only": float(1000 / yolo_ms.mean()) if n else None,
            "tracker_only": float(1000 / per_frame["tracker_ms"].mean()) if n else None,
            "ours_only": float(1000 / ours_ms.mean()) if n and ours_ms.mean() > 0 else None,
            "pipeline_estimate": float(1000 / pipe_ms.mean()) if n else None,
            "note": "yolo z runu cache (raw.speed); tracker + nasze moduły z replay; draw tylko dla zapisanych klatek",
        },
        "memory": {
            # getrusage peak is per PROCESS (monotonic): if several caches were built in one
            # process it includes the earlier ones. Sampled max RSS is per cache build.
            "peak_rss_mb_cache_run_process": cache.meta["memory"]["peak_rss_mb"],
            "rss_mb_max_sampled_cache_run": cache.meta["memory"]["rss_mb_max_sampled"],
            "peak_rss_mb_replay_process": peak_rss_mb(),
        },
        "detections": {
            "per_frame": _summary_stats(per_frame["n_det"].to_numpy()),
            "total": int(per_frame["n_det"].sum()),
        },
        "tracks": {
            "unique_ids": int(len(lengths)),
            "per_frame": _summary_stats(per_frame["n_tracks"].to_numpy()),
            "length_frames": _summary_stats(lengths.to_numpy()),
            "length_s": _summary_stats(lengths.to_numpy() / fps),
            "shorter_than_1s": int((lengths < fps).sum()),
            "shorter_than_1s_pct": float(100 * (lengths < fps).mean()) if len(lengths) else None,
            "tracks_with_gaps": int((gaps > 0).sum()),
            "gap_frames_total": int(gaps.sum()) if len(gaps) else 0,
            "untracked_frames": int((~per_frame["frame_is_tracked"]).sum()),
            "untracked_points": int(per_frame["n_untracked_points"].sum()),
        },
        "speed_km_h": _summary_stats(speeds),
        "maps_last": {
            name: {"sum": float(a.sum(dtype=np.float64)), "max": float(a.max()), "nz_pct": 100 * np.count_nonzero(a) / a.size}
            for name, a in final_maps.items()
        },
        "grid_shapes": {k: list(v) for k, v in suite.grid_shapes().items()},
    }
    write_json(out_dir / "summary.json", summary)
    standard_plots(per_frame, tracked, lengths, out_dir / "plots", fps)
    return summary


def flat_summary(summary: dict[str, Any]) -> dict[str, Any]:
    """One row for <exp>_summary.csv."""
    c = summary["config"]
    t = summary["tracks"]
    return {
        "label": summary["label"],
        "video": summary["video"],
        "cache_key": summary["cache_key"],
        "weights": summary.get("detector", {}).get("weights"),
        "imgsz": summary.get("detector", {}).get("imgsz"),
        "conf": c["conf"],
        "track_buffer": c["track_buffer"],
        "N": c["map_params"]["momentum_buffer_size"],
        "frames": summary["frames"],
        "det_per_frame_mean": summary["detections"]["per_frame"]["mean"],
        "det_per_frame_max": summary["detections"]["per_frame"]["max"],
        "tracks_per_frame_mean": t["per_frame"]["mean"],
        "unique_ids": t["unique_ids"],
        "track_len_median_s": t["length_s"]["median"],
        "track_len_p90_s": t["length_s"]["p90"],
        "tracks_lt_1s": t["shorter_than_1s"],
        "tracks_lt_1s_pct": t["shorter_than_1s_pct"],
        "tracks_with_gaps": t["tracks_with_gaps"],
        "untracked_frames": t["untracked_frames"],
        "speed_median_km_h": summary["speed_km_h"]["median"],
        "untracked_points": t["untracked_points"],
        "fps_yolo": summary["fps"]["yolo_only"],
        "fps_pipeline_est": summary["fps"]["pipeline_estimate"],
        "peak_rss_mb_cache_run": summary["memory"]["peak_rss_mb_cache_run_process"],
        "map_all_cam_sum": summary["maps_last"].get("camera/directional/all", {}).get("sum"),
        "map_all_cam_nz_pct": summary["maps_last"].get("camera/directional/all", {}).get("nz_pct"),
    }
