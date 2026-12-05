"""E6: our map without decay vs `ultralytics.solutions.Heatmap`, same detector and tracker.

System: E1 detection cache (imgsz 1280, conf 0.25, BoT-SORT L 30) -> E2 motion values ->
camera directional `all`, no decay, E4 visualisation (sigma 25 px, c_max 10, alpha 0.5, JET).
Ultralytics: `Heatmap.process(frame)` on every frame, its own `model.track()` with the same
weights / imgsz / conf / iou / tracker YAML; output = their overlay (`plot_im`).
Settings (author 2026-12-03, PLAN.md E6): colormap JET, region None, classes [0], conf 0.25,
iou 0.7, line_width 1, imgsz 1280 via `track_add_args` (no such field in SolutionConfig).

Their map: +2 inside the circle inscribed in each tracked bbox, no decay, min-max
normalisation every frame, 0.5/0.5 blend, overlay only in frames with tracks.

    cd experiments
    uv run --project ../lib python 06_e6_ultralytics/run.py
    # smoke: --videos walking_people --max-frames 60

Output: results/06_e6_ultralytics/<stamp>_compare/
  params.json env.json botsort_e6.yaml e6_summary.csv summary.json
  <video>/system/{per_frame.csv,tracks.csv,summary.json,maps_last.npz,frames/}
  <video>/ultralytics/{per_frame.csv,tracks.csv,summary.json,heatmap_last.npz,frames/ultralytics/<idx>.png}
  <video>/track_agreement.json       # their tracks vs our offline replay, frame by frame
  compare/<video>_<idx>.png          # system | Ultralytics, same frame
"""

import argparse
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from tqdm import tqdm  # noqa: E402
from ultralytics.solutions import Heatmap  # noqa: E402
from ultralytics.utils import LOGGER  # noqa: E402

from common import detection_cache  # noqa: E402
from common.build_cache import ensure_cache_subprocess  # noqa: E402
from common.frames import VisParams, grid, imwrite, map_dirname, parse_frame_list  # noqa: E402
from common.paths import weights_path  # noqa: E402
from common.pipeline import MapParams  # noqa: E402
from common.replay import ReplayConfig, flat_summary, run_config  # noqa: E402
from common.runinfo import make_run_dir, peak_rss_mb, rss_mb, write_json, write_run_header  # noqa: E402
from common.tracking import tracker_config, write_tracker_yaml  # noqa: E402
from common.videos import VIDEOS, get_video  # noqa: E402
from core.helpers import DataSourceInfoReader  # noqa: E402

EXPERIMENT = "06_e6_ultralytics"
E1 = {"imgsz": 1280, "conf": 0.25, "track_buffer": 30}  # PLAN.md "Wybrane wartości"
E2 = {"N": 15, "static_px": 10.0, "cluster_eps": 120.0}
E4 = {"sigma": 25.0, "fixed_max": 10.0, "alpha": 0.5}
SYSTEM_MAP = "camera/directional/all"
DEFAULT_VIDEOS = ["walking_people", "sk_fizyka", "gm_fontanna", "sk_golski"]


def run_ultralytics(video, args, tracker_yaml: Path, frames: list[int], n_frames: int, fps: float, out: Path) -> dict:
    hm = Heatmap(
        model=str(weights_path(args.weights)),
        colormap=cv2.COLORMAP_JET,
        region=None,
        classes=[0],
        conf=args.conf,
        iou=args.iou,
        tracker=str(tracker_yaml),
        device=args.device,
        line_width=1,
        show=False,
        show_conf=False,
        show_labels=False,
        verbose=False,
    )
    hm.track_add_args["imgsz"] = args.imgsz  # not a SolutionConfig field, passed straight to model.track()

    cap = cv2.VideoCapture(str(video.path))
    assert cap.isOpened(), video.path
    want = set(frames)
    rows, track_rows = [], []
    seen: set[int] = set()
    prev: set[int] = set()
    t_start = time.perf_counter()
    for i in tqdm(range(n_frames), desc=f"{video.name} ultralytics", unit="fr", leave=False):
        ok, im0 = cap.read()
        if not ok:
            raise RuntimeError(f"Could not read frame {i} from {video.path}")
        t0 = time.perf_counter()
        res = hm.process(im0)
        process_ms = (time.perf_counter() - t0) * 1000

        ids = [int(t) for t in hm.track_ids]
        for tid, box, conf in zip(ids, hm.boxes.tolist() if len(ids) else [], hm.confs):
            track_rows.append({"frame_idx": i, "track_id": tid, "conf": float(conf),
                               "x1": box[0], "y1": box[1], "x2": box[2], "y2": box[3]})
        idset = set(ids)
        speed = hm.tracks.speed if hm.tracks is not None else {}
        rows.append({
            "frame_idx": i,
            "t_s": i / fps,
            "n_det_or_tracks_raw": len(hm.track_data) if hm.track_data is not None else 0,
            "frame_is_tracked": bool(hm.track_data is not None and hm.track_data.is_track),
            "n_tracks": len(idset),
            "n_new_ids": len(idset - seen),
            "n_lost_ids": len(prev - idset),
            **{f"yolo_{k}_ms": float(v) for k, v in speed.items()},
            "process_ms": process_ms,
            "heatmap_sum": float(hm.heatmap[:, :, 0].sum()),
            "heatmap_max": float(hm.heatmap[:, :, 0].max()),
            "heatmap_nz_pct": float(100 * (hm.heatmap[:, :, 0] > 0).mean()),
            "rss_mb": rss_mb(),
        })
        seen |= idset
        prev = idset
        if i in want:
            imwrite(out / "frames" / "ultralytics" / f"{i}.png", res.plot_im)
    cap.release()
    total_s = time.perf_counter() - t_start

    out.mkdir(parents=True, exist_ok=True)
    pf = pd.DataFrame(rows)
    pf.to_csv(out / "per_frame.csv", index=False)
    tr = pd.DataFrame(track_rows, columns=["frame_idx", "track_id", "conf", "x1", "y1", "x2", "y2"])
    tr.to_csv(out / "tracks.csv", index=False)
    np.savez_compressed(out / "heatmap_last.npz", heatmap=hm.heatmap[:, :, 0])
    lengths = tr.groupby("track_id")["frame_idx"].agg(lambda s: (s.max() - s.min() + 1) / fps) if len(tr) else pd.Series()
    summary = {
        "frames": n_frames,
        "total_s": total_s,
        "fps_process": n_frames / total_s,
        "process_ms_mean": float(pf["process_ms"].mean()),
        "peak_rss_mb_process": peak_rss_mb(),
        "unique_track_ids": int(tr["track_id"].nunique()) if len(tr) else 0,
        "track_len_s_median": float(lengths.median()) if len(lengths) else None,
        "tracks_shorter_1s": int((lengths < 1.0).sum()) if len(lengths) else 0,
        "tracks_per_frame_mean": float(pf["n_tracks"].mean()),
        "frames_without_tracks": int((~pf["frame_is_tracked"]).sum()),
        "heatmap_sum_last": float(pf["heatmap_sum"].iloc[-1]),
        "heatmap_max_last": float(pf["heatmap_max"].iloc[-1]),
        "heatmap_nz_pct_last": float(pf["heatmap_nz_pct"].iloc[-1]),
    }
    write_json(out / "summary.json", summary)
    return summary


def track_agreement(system_dir: Path, ultra_dir: Path) -> dict:
    """Same tracks in both pipelines? (frame, id) sets and bbox difference on common pairs."""
    ours = pd.read_csv(system_dir / "tracks.csv")
    ours = ours[ours["track_id"] != 0][["frame_idx", "track_id", "x1", "y1", "x2", "y2"]]
    theirs = pd.read_csv(ultra_dir / "tracks.csv")[["frame_idx", "track_id", "x1", "y1", "x2", "y2"]]
    m = ours.merge(theirs, on=["frame_idx", "track_id"], how="outer", suffixes=("_sys", "_ul"), indicator=True)
    both = m[m["_merge"] == "both"]
    diff = np.abs(both[[f"{c}_sys" for c in "x1 y1 x2 y2".split()]].to_numpy()
                  - both[[f"{c}_ul" for c in "x1 y1 x2 y2".split()]].to_numpy())
    per_frame_sys = ours.groupby("frame_idx")["track_id"].apply(frozenset)
    per_frame_ul = theirs.groupby("frame_idx")["track_id"].apply(frozenset)
    frames = per_frame_sys.index.union(per_frame_ul.index)
    same = sum(per_frame_sys.get(f, frozenset()) == per_frame_ul.get(f, frozenset()) for f in frames)
    return {
        "pairs_system": len(ours),
        "pairs_ultralytics": len(theirs),
        "pairs_common": len(both),
        "pairs_only_system": int((m["_merge"] == "left_only").sum()),
        "pairs_only_ultralytics": int((m["_merge"] == "right_only").sum()),
        "frames_with_tracks": len(frames),
        "frames_same_id_set": int(same),
        "bbox_absdiff_px_max": float(diff.max()) if len(diff) else None,
        "bbox_absdiff_px_mean": float(diff.mean()) if len(diff) else None,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--videos", default=",".join(DEFAULT_VIDEOS))
    ap.add_argument("--imgsz", type=int, default=E1["imgsz"])
    ap.add_argument("--conf", type=float, default=E1["conf"])
    ap.add_argument("--track-buffer", type=int, default=E1["track_buffer"])
    ap.add_argument("--n", type=int, default=E2["N"])
    ap.add_argument("--static-px", type=float, default=E2["static_px"])
    ap.add_argument("--cluster-eps", type=float, default=E2["cluster_eps"])
    ap.add_argument("--sigma", type=float, default=E4["sigma"])
    ap.add_argument("--fixed-max", type=float, default=E4["fixed_max"])
    ap.add_argument("--weights", default="yolo26n")
    ap.add_argument("--iou", type=float, default=detection_cache.DEFAULT_IOU)
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--max-frames", type=int, default=None, help="smoke test: first N frames")
    ap.add_argument("--frames", default="last", help="saved frames (PLAN.md: maps without decay = last frame)")
    args = ap.parse_args()

    names = args.videos.split(",")
    bad = [v for v in names if v not in VIDEOS]
    assert not bad, bad
    videos = [get_video(v) for v in names]
    LOGGER.setLevel(logging.ERROR)  # Heatmap logs "No tracks found." on every frame without tracks

    run_dir = make_run_dir(EXPERIMENT, "compare" + (f"_f{args.max_frames}" if args.max_frames else ""))
    tcfg = tracker_config(track_buffer=args.track_buffer)
    tracker_yaml = write_tracker_yaml(tcfg, run_dir / "botsort_e6.yaml")
    map_params = MapParams(momentum_buffer_size=args.n, static_threshold=args.static_px,
                           cluster_eps=args.cluster_eps, half_life_time=None, views=("camera",),
                           types=("directional",))
    vis = VisParams(sigma=args.sigma, fixed_max=args.fixed_max, alpha=E4["alpha"], colormap=cv2.COLORMAP_JET)
    ultra_settings = {"colormap": "COLORMAP_JET", "region": None, "classes": [0], "conf": args.conf,
                      "iou": args.iou, "tracker": tracker_yaml, "imgsz (track_add_args)": args.imgsz,
                      "line_width": 1, "show_conf": False, "show_labels": False, "device": args.device}
    params = {**vars(args), "videos": names, "video_paths": {v.name: v.path for v in videos},
              "system_map": SYSTEM_MAP, "map_params": map_params.to_dict(), "vis": vars(vis),
              "tracker_cfg": tcfg, "ultralytics": ultra_settings}
    write_run_header(run_dir, params, args.device)
    print(f"run dir: {run_dir}")

    rows = []
    t_run = time.perf_counter()
    for video in videos:
        fps = float(DataSourceInfoReader(video.path).read().fps)
        cache = ensure_cache_subprocess(video, args.weights, args.imgsz, args.iou, args.device, args.max_frames)
        n = cache.n_frames
        frames = parse_frame_list(args.frames, n, fps)

        sys_dir = run_dir / video.name / "system"
        cfg = ReplayConfig(conf=args.conf, track_buffer=args.track_buffer, map_params=map_params, vis=vis,
                           save_frames=[], map_frames=frames, save_maps=[SYSTEM_MAP], save_yolo=False)
        sys_summary = run_config(cache, video, cfg, sys_dir, label=f"{video.name} system")

        ul_dir = run_dir / video.name / "ultralytics"
        ul_summary = run_ultralytics(video, args, tracker_yaml, frames, n, fps, ul_dir)

        agree = track_agreement(sys_dir, ul_dir)
        write_json(run_dir / video.name / "track_agreement.json", agree)

        d = map_dirname(SYSTEM_MAP)
        for idx in frames:
            a = cv2.imread(str(sys_dir / "frames" / d / f"{idx}.png"))
            b = cv2.imread(str(ul_dir / "frames" / "ultralytics" / f"{idx}.png"))
            t = f"t = {idx / fps:.1f} s (kl. {idx})"
            imwrite(run_dir / "compare" / f"{video.name}_{idx}.png",
                    grid([a, b], [f"system: directional all, bez zaniku, sigma {args.sigma:g} px, c_max {args.fixed_max:g}  {t}",
                                  f"Ultralytics Heatmap: JET, min-max co klatke  {t}"], ncols=2))

        rows.append({"video": video.name, "frames": n,
                     **{f"sys_{k}": v for k, v in flat_summary(sys_summary).items()},
                     **{f"ul_{k}": v for k, v in ul_summary.items()},
                     **{f"agree_{k}": v for k, v in agree.items()}})
        print(f"  {video.name:15s} ids sys/ul {flat_summary(sys_summary)['unique_ids']}/{ul_summary['unique_track_ids']}"
              f"  pairs common {agree['pairs_common']}/{agree['pairs_system']}/{agree['pairs_ultralytics']}"
              f"  same-id frames {agree['frames_same_id_set']}/{agree['frames_with_tracks']}"
              f"  bbox diff max {agree['bbox_absdiff_px_max']}"
              f"  ul fps {ul_summary['fps_process']:.1f}", flush=True)
        pd.DataFrame(rows).to_csv(run_dir / "e6_summary.csv", index=False)  # incremental

    write_json(run_dir / "summary.json", {"total_s": time.perf_counter() - t_run, "videos": len(rows)})
    print(f"run dir: {run_dir}")


if __name__ == "__main__":
    main()
