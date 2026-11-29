"""E1: detection and tracking sweeps (imgsz -> conf -> track_buffer), one parameter at a time.

Each sweep varies one parameter, the others are fixed (base values or values chosen in the
previous E1 step, passed via --imgsz / --conf / --track-buffer). YOLO runs once per
(video, imgsz) into the detection cache (conf_min 0.10); conf is a cache filter and
track_buffer (= L) is BoT-SORT offline (validated against model.track() in E0). A missing
cache is built in a separate process, so its fps / peak RSS belong to that imgsz only.

    cd experiments
    uv run --project ../lib python 01_e1_detection/run.py --sweep imgsz
    uv run --project ../lib python 01_e1_detection/run.py --sweep conf --imgsz <chosen>
    uv run --project ../lib python 01_e1_detection/run.py --sweep track_buffer --imgsz <..> --conf <..>
    # smoke: --videos walking_people --max-frames 30

Output: results/01_e1_detection/<stamp>_<sweep>/
  params.json env.json e1_summary.csv summary.json
  <video>/<config>/{per_frame.csv,tracks.csv,summary.json,maps_last.npz,frames/,plots/}
  <video>/compare/<map>_<idx>.png      # configs side by side, same frame
  plots/<video>_*.png                  # configs compared (detections, tracks, lengths, fps)
"""

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from common import detection_cache  # noqa: E402
from common.build_cache import ensure_cache_subprocess  # noqa: E402
from core.helpers import DataSourceInfoReader  # noqa: E402
from common.frames import compare_grid_from_dirs, map_dirname, parse_frame_list  # noqa: E402
from common.replay import ReplayConfig, flat_summary, run_config  # noqa: E402
from common.runinfo import make_run_dir, write_json, write_run_header  # noqa: E402
from common.videos import VIDEOS, get_video  # noqa: E402

EXPERIMENT = "01_e1_detection"
SWEEP_VALUES = {  # PLAN.md, E1 (decisions 2026-11-28)
    "imgsz": [640, 960, 1280, 1920],
    "conf": [0.10, 0.15, 0.25, 0.40],
    "track_buffer": [1, 5, 10, 20, 30],
}
BASE = {"imgsz": 640, "conf": 0.25, "track_buffer": 30}
DEFAULT_MAPS = [
    "camera/directional/all",
    "birdseye/directional/all",
    "camera/speed/slow",
    "camera/speed/fast",
    "camera/cluster/2",
]
DEFAULT_VIDEOS = ["walking_people", "sk_fizyka", "gm_fontanna", "sk_golski"]


def config_label(imgsz: int, conf: float, tb: int) -> str:
    return f"imgsz{imgsz}_conf{conf:.2f}_tb{tb}"


def parse_values(sweep: str, raw: str | None) -> list:
    if raw is None:
        return SWEEP_VALUES[sweep]
    cast = float if sweep == "conf" else int
    return [cast(v) for v in raw.split(",")]


def compare_plots(rows: pd.DataFrame, cfg_dirs: dict[str, Path], video: str, sweep: str, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    labels = list(cfg_dirs)
    per_frame = {lab: pd.read_csv(d / "per_frame.csv", usecols=["t_s", "n_det", "n_tracks"]) for lab, d in cfg_dirs.items()}

    fig, axes = plt.subplots(2, 1, figsize=(11, 7), sharex=True)
    for lab, df in per_frame.items():
        axes[0].plot(df["t_s"], df["n_det"], label=lab, lw=1)
        axes[1].plot(df["t_s"], df["n_tracks"], label=lab, lw=1)
    axes[0].set_ylabel("detekcje / klatkę"), axes[1].set_ylabel("tracki z ID / klatkę")
    axes[1].set_xlabel("czas [s]"), axes[0].legend(fontsize=7), axes[0].grid(alpha=0.3), axes[1].grid(alpha=0.3)
    axes[0].set_title(f"{video}: sweep {sweep}")
    fig.tight_layout(), fig.savefig(out / f"{video}_det_tracks.png", dpi=120), plt.close(fig)

    fps = rows["fps_video"].iloc[0]
    lengths = []
    for lab, d in cfg_dirs.items():
        t = pd.read_csv(d / "tracks.csv", usecols=["track_id"])
        t = t[t["track_id"] != 0]
        lengths.append((t.groupby("track_id").size() / fps).to_numpy())
    fig, ax = plt.subplots(figsize=(max(6, 1.6 * len(labels)), 4))
    ax.boxplot(lengths, showfliers=True)
    ax.set_xticks(range(1, len(labels) + 1), labels, rotation=20, fontsize=8)
    ax.axhline(1.0, color="r", ls="--", lw=0.8)
    ax.set_ylabel("długość tracka [s]"), ax.set_title(f"{video}: długości tracków")
    fig.tight_layout(), fig.savefig(out / f"{video}_track_lengths.png", dpi=120), plt.close(fig)

    fig, axes = plt.subplots(1, 3, figsize=(14, 4))
    x = np.arange(len(rows))
    axes[0].bar(x, rows["unique_ids"]), axes[0].set_title("unikalne track_id")
    axes[1].bar(x, rows["tracks_lt_1s_pct"]), axes[1].set_title("tracki < 1 s [%]")
    axes[2].bar(x, rows["fps_yolo"]), axes[2].set_title("fps YOLO (cache run)")
    for ax in axes:
        ax.set_xticks(x, rows["label"], rotation=30, fontsize=7, ha="right"), ax.grid(alpha=0.3, axis="y")
    fig.suptitle(f"{video}: sweep {sweep}")
    fig.tight_layout(), fig.savefig(out / f"{video}_bars.png", dpi=120), plt.close(fig)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sweep", required=True, choices=sorted(SWEEP_VALUES))
    ap.add_argument("--values", default=None, help="comma list, default = PLAN.md values")
    ap.add_argument("--videos", default=",".join(DEFAULT_VIDEOS))
    ap.add_argument("--imgsz", type=int, default=BASE["imgsz"])
    ap.add_argument("--conf", type=float, default=BASE["conf"])
    ap.add_argument("--track-buffer", type=int, default=BASE["track_buffer"])
    ap.add_argument("--weights", default="yolo26n")
    ap.add_argument("--iou", type=float, default=detection_cache.DEFAULT_IOU)
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--max-frames", type=int, default=None, help="smoke test: first N frames")
    ap.add_argument("--yolo-frames", default="every_s:5,last", help="frames with YOLO boxes (raw.plot())")
    ap.add_argument("--map-frames", default="last", help="frames with map overlays (no decay -> last)")
    ap.add_argument("--maps", default=",".join(DEFAULT_MAPS), help="'all' or comma list of map names")
    ap.add_argument("--stats-every", type=int, default=1)
    ap.add_argument("--no-fuse-score", action="store_true",
                    help="tracker override fuse_score=False (botsort.yaml untouched); revives BYTE second stage")
    args = ap.parse_args()

    values = parse_values(args.sweep, args.values)
    videos = [get_video(v) for v in args.videos.split(",")]
    bad = [v for v in args.videos.split(",") if v not in VIDEOS]
    assert not bad, bad

    tracker_overrides = {"fuse_score": False} if args.no_fuse_score else {}
    tag = args.sweep + ("_nofuse" if args.no_fuse_score else "") + (f"_f{args.max_frames}" if args.max_frames else "")
    run_dir = make_run_dir(EXPERIMENT, tag)
    params = {**vars(args), "values": values, "videos": [v.name for v in videos], "base": BASE}
    params["video_paths"] = {v.name: v.path for v in videos}
    write_run_header(run_dir, params, args.device)
    print(f"run dir: {run_dir}")

    all_rows = []
    t_run = time.perf_counter()
    for video in videos:
        video_fps = DataSourceInfoReader(video.path).read().fps
        cfg_dirs: dict[str, Path] = {}
        rows = []
        for value in values:
            imgsz = value if args.sweep == "imgsz" else args.imgsz
            conf = value if args.sweep == "conf" else args.conf
            tb = value if args.sweep == "track_buffer" else args.track_buffer

            cache = ensure_cache_subprocess(video, args.weights, imgsz, args.iou, args.device, args.max_frames)
            n = cache.n_frames
            label = config_label(imgsz, conf, tb)
            cfg = ReplayConfig(
                conf=conf,
                track_buffer=tb,
                tracker_overrides=tracker_overrides,
                save_frames=parse_frame_list(args.yolo_frames, n, video_fps),
                map_frames=parse_frame_list(args.map_frames, n, video_fps),
                save_maps=None if args.maps == "all" else args.maps.split(","),
                stats_every=args.stats_every,
            )
            out = run_dir / video.name / label
            summary = run_config(cache, video, cfg, out, label=label)
            row = {**flat_summary(summary), "sweep": args.sweep, "value": value, "fps_video": summary["fps_video"]}
            rows.append(row)
            cfg_dirs[label] = out
            t = summary["tracks"]
            print(
                f"  {video.name:15s} {label:28s} det/fr {summary['detections']['per_frame']['mean']:5.1f} "
                f"tracks/fr {t['per_frame']['mean']:5.1f} ids {t['unique_ids']:4d} <1s {t['shorter_than_1s_pct'] or 0:5.1f}% "
                f"fps_yolo {summary['fps']['yolo_only']:6.1f}",
                flush=True,
            )

        # compare grids: same frame, all configs side by side
        labels = list(cfg_dirs)
        dirs = list(cfg_dirs.values())
        last = max(parse_frame_list("last", n))
        maps = [] if args.maps == "all" else args.maps.split(",")
        for name in maps:
            compare_grid_from_dirs(dirs, labels, f"{map_dirname(name)}/{last}.png",
                                   run_dir / video.name / "compare" / f"{map_dirname(name)}_{last}.png", ncols=2)
        for idx in parse_frame_list(args.yolo_frames, n, video_fps):
            compare_grid_from_dirs(dirs, labels, f"yolo/{idx}.png",
                                   run_dir / video.name / "compare" / f"yolo_{idx}.png", ncols=2)

        df = pd.DataFrame(rows)
        compare_plots(df, cfg_dirs, video.name, args.sweep, run_dir / "plots")
        all_rows.extend(rows)
        pd.DataFrame(all_rows).to_csv(run_dir / "e1_summary.csv", index=False)  # incremental

    summary_df = pd.DataFrame(all_rows)
    summary_df.to_csv(run_dir / "e1_summary.csv", index=False)
    write_json(run_dir / "summary.json", {"total_s": time.perf_counter() - t_run, "configs": len(all_rows)})
    cols = ["video", "label", "det_per_frame_mean", "tracks_per_frame_mean", "unique_ids", "track_len_median_s",
            "tracks_lt_1s_pct", "tracks_with_gaps", "untracked_frames", "fps_yolo", "peak_rss_mb_cache_run"]
    with pd.option_context("display.width", 200, "display.max_columns", 20, "display.float_format", "{:.2f}".format):
        print(summary_df[cols].to_string(index=False))
    print(f"run dir: {run_dir}")


if __name__ == "__main__":
    main()
