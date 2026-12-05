"""E3: decay. Sweep of half_life_time T½ on the E1 detection cache, E2 motion values.

Per frame: map *= 0.5 ** (1 / (T½ * fps)) before adding the new points (lib, apply_decay).
Evaluated by the author on map sequences at fixed time steps (PLAN.md, frame rule for maps
with decay): camera directional all / static / moving.

    cd experiments
    uv run --project ../lib python 03_e3_decay/run.py
    # smoke: --videos walking_people --max-frames 60

Output: results/03_e3_decay/<stamp>_half_life/
  params.json env.json e3_summary.csv summary.json
  <video>/<config>/{per_frame.csv,tracks.csv,summary.json,maps_last.npz,frames/,plots/}
  <video>/compare/<map>_<idx>.png     # all T½ side by side, same frame
  <video>/sequence/<map>.png          # rows T½, columns time (the main view for the author)
  plots/mass_<video>.png              # map mass in time per T½ (one panel per map)
"""

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2  # noqa: E402
import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from common import detection_cache  # noqa: E402
from common.build_cache import ensure_cache_subprocess  # noqa: E402
from common.frames import caption, compare_grid_from_dirs, imwrite, map_dirname, parse_frame_list  # noqa: E402
from common.pipeline import MapParams  # noqa: E402
from common.replay import ReplayConfig, flat_summary, run_config  # noqa: E402
from common.runinfo import make_run_dir, write_json, write_run_header  # noqa: E402
from common.videos import VIDEOS, get_video  # noqa: E402
from core.helpers import DataSourceInfoReader  # noqa: E402

EXPERIMENT = "03_e3_decay"
E1 = {"imgsz": 1280, "conf": 0.25, "track_buffer": 30}  # PLAN.md "Wybrane wartości"
E2 = {"N": 15, "static_px": 10.0, "cluster_eps": 120.0}
HALF_LIVES = "none,5,10,20"  # PLAN.md, E3 (author 2026-12-01)
MAPS = ["camera/directional/all", "camera/directional/static", "camera/directional/moving"]
DEFAULT_VIDEOS = ["walking_people", "sk_fizyka", "gm_fontanna", "sk_golski"]
SEQ_CELL_W = 640


def parse_half_lives(raw: str) -> list[float | None]:
    return [None if v.strip() in ("none", "0") else float(v) for v in raw.split(",")]


def hl_label(hl: float | None) -> str:
    return "hl_none" if hl is None else f"hl{hl:g}s"


def sequence_grid(cfg_dirs: dict[str, Path], rel_dir: str, frames: list[int], fps: float, out: Path) -> None:
    """Rows = configs, columns = time. Missing cells stay black."""
    rows = []
    for label, d in cfg_dirs.items():
        cells = []
        for idx in frames:
            p = d / "frames" / rel_dir / f"{idx}.png"
            img = cv2.imread(str(p)) if p.exists() else None
            if img is None:
                cells.append(None)
                continue
            h, w = img.shape[:2]
            img = cv2.resize(img, (SEQ_CELL_W, round(h * SEQ_CELL_W / w)), interpolation=cv2.INTER_AREA)
            cells.append(caption(img, f"{label}  t = {idx / fps:.1f} s (kl. {idx})", scale=0.55))
        ref = next((c for c in cells if c is not None), None)
        if ref is None:
            continue
        rows.append(np.hstack([c if c is not None else np.zeros_like(ref) for c in cells]))
    if rows:
        imwrite(out, np.vstack(rows))


def mass_plot(cfg_dirs: dict[str, Path], fps: float, frames: list[int], title: str, out: Path) -> None:
    fig, axes = plt.subplots(len(MAPS), 1, figsize=(11, 3.2 * len(MAPS)), sharex=True)
    for label, d in cfg_dirs.items():
        pf = pd.read_csv(d / "per_frame.csv")
        for ax, m in zip(axes, MAPS):
            ax.plot(pf["t_s"], pf[f"{m}:sum"], label=label)
    for ax, m in zip(axes, MAPS):
        for idx in frames:
            ax.axvline(idx / fps, color="grey", lw=0.6, ls=":")
        ax.set_ylabel("masa mapy"), ax.set_title(m), ax.grid(alpha=0.3)
        ax.set_ylim(bottom=0)
    axes[0].legend()
    axes[-1].set_xlabel("czas [s]  (linie kropkowane: zapisane klatki)")
    fig.suptitle(title)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(out, dpi=120)
    plt.close(fig)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--videos", default=",".join(DEFAULT_VIDEOS))
    ap.add_argument("--half-lives", default=HALF_LIVES, help="seconds, 'none' = no decay")
    ap.add_argument("--n", type=int, default=E2["N"])
    ap.add_argument("--static-px", type=float, default=E2["static_px"])
    ap.add_argument("--cluster-eps", type=float, default=E2["cluster_eps"])
    ap.add_argument("--imgsz", type=int, default=E1["imgsz"])
    ap.add_argument("--conf", type=float, default=E1["conf"])
    ap.add_argument("--track-buffer", type=int, default=E1["track_buffer"])
    ap.add_argument("--weights", default="yolo26n")
    ap.add_argument("--iou", type=float, default=detection_cache.DEFAULT_IOU)
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--max-frames", type=int, default=None, help="smoke test: first N frames")
    ap.add_argument("--map-frames", default="every_s:5,last", help="frames with map overlays (author 2026-12-01)")
    ap.add_argument("--stats-every", type=int, default=1)
    args = ap.parse_args()
    half_lives = parse_half_lives(args.half_lives)

    names = args.videos.split(",")
    bad = [v for v in names if v not in VIDEOS]
    assert not bad, bad
    videos = [get_video(v) for v in names]

    run_dir = make_run_dir(EXPERIMENT, "half_life" + (f"_f{args.max_frames}" if args.max_frames else ""))
    grid = [
        (
            hl_label(hl),
            MapParams(momentum_buffer_size=args.n, static_threshold=args.static_px, cluster_eps=args.cluster_eps,
                      half_life_time=hl, views=("camera",), types=("directional",)),
        )
        for hl in half_lives
    ]
    params = {**vars(args), "half_lives": half_lives, "videos": names, "video_paths": {v.name: v.path for v in videos},
              "configs": {label: p.to_dict() for label, p in grid}, "maps": MAPS}
    write_run_header(run_dir, params, args.device)
    print(f"run dir: {run_dir}")

    all_rows = []
    t_run = time.perf_counter()
    for video in videos:
        fps = float(DataSourceInfoReader(video.path).read().fps)
        cache = ensure_cache_subprocess(video, args.weights, args.imgsz, args.iou, args.device, args.max_frames)
        n = cache.n_frames
        map_frames = parse_frame_list(args.map_frames, n, fps)
        cfg_dirs: dict[str, Path] = {}
        for (label, mp), hl in zip(grid, half_lives):
            cfg = ReplayConfig(conf=args.conf, track_buffer=args.track_buffer, map_params=mp, save_frames=[],
                               map_frames=map_frames, save_maps=MAPS, save_yolo=False, stats_every=args.stats_every)
            out = run_dir / video.name / label
            summary = run_config(cache, video, cfg, out, label=label)
            pf = pd.read_csv(out / "per_frame.csv")
            row = {**flat_summary(summary), "half_life_s": hl,
                   "decay_factor": None if hl is None else 0.5 ** (1 / (hl * fps))}
            for m in MAPS:
                col = pf[f"{m}:sum"]
                key = map_dirname(m)
                row[f"{key}_sum_last"] = float(col.iloc[-1])
                row[f"{key}_sum_max"] = float(col.max())
                row[f"{key}_sum_mean_2nd_half"] = float(col.iloc[n // 2:].mean())
                row[f"{key}_nz_pct_last"] = float(pf[f"{m}:nz_pct"].iloc[-1])
                row[f"{key}_max_last"] = float(pf[f"{m}:max"].iloc[-1])
            all_rows.append(row)
            cfg_dirs[label] = out
            print(f"  {video.name:15s} {label:8s} mass all last {row['camera__directional__all_sum_last']:9.1f}"
                  f"  max {row['camera__directional__all_max_last']:6.2f}"
                  f"  nz {row['camera__directional__all_nz_pct_last']:5.2f}%", flush=True)

        for m in MAPS:
            d = map_dirname(m)
            for idx in map_frames:
                compare_grid_from_dirs(list(cfg_dirs.values()), list(cfg_dirs), f"{d}/{idx}.png",
                                       run_dir / video.name / "compare" / f"{d}_{idx}.png", ncols=2)
            sequence_grid(cfg_dirs, d, map_frames, fps, run_dir / video.name / "sequence" / f"{d}.png")
        mass_plot(cfg_dirs, fps, map_frames, f"{video.name}: masa mapy w czasie per T½",
                  run_dir / "plots" / f"mass_{video.name}.png")
        pd.DataFrame(all_rows).to_csv(run_dir / "e3_summary.csv", index=False)  # incremental

    pd.DataFrame(all_rows).to_csv(run_dir / "e3_summary.csv", index=False)
    write_json(run_dir / "summary.json", {"total_s": time.perf_counter() - t_run, "configs": len(all_rows)})
    print(f"run dir: {run_dir}")


if __name__ == "__main__":
    main()
