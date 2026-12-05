"""E4: visualization. sigma x c_max (fixed_max) grid on the final camera map directional/all.

The raw map is computed once per (video, T½) with the values chosen in E1-E3 and saved
(maps_last.npz); each (sigma, c_max) is only a re-render with lib HeatmapVisualizer on the
last frame of the recording (frame rule for maps without decay; T½ 10 s = "routes" use case
from E3, author 2026-12-03).

HeatmapVisualizer: blur(map, sigma) / (c_max * peak of a blurred 1 px line) * 255, clipped.
So c_max = number of overlapping 1 px traces that reach full colour, independent of sigma.

    cd experiments
    uv run --project ../lib python 04_e4_visualization/run.py
    # smoke: --videos walking_people --max-frames 60

Output: results/04_e4_visualization/<stamp>_sigma_cmax/
  params.json env.json e4_summary.csv summary.json
  <video>/<hl>/{per_frame.csv,tracks.csv,summary.json,maps_last.npz,plots/}  # replay
  <video>/<hl>/frames/sigma<s>_cmax<c>.png                                     # re-renders
  <video>/compare/<hl>.png      # rows sigma, columns c_max (the main view for the author)
"""

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from common import detection_cache  # noqa: E402
from common.build_cache import ensure_cache_subprocess  # noqa: E402
from common.frames import SequentialFrameReader, grid, imwrite, map_dirname, render_stats  # noqa: E402
from common.pipeline import MapParams  # noqa: E402
from common.replay import ReplayConfig, flat_summary, run_config  # noqa: E402
from common.runinfo import make_run_dir, write_json, write_run_header  # noqa: E402
from common.videos import VIDEOS, get_video  # noqa: E402
from core.heatmap.visualizer.heatmap_visualizer import HeatmapVisualizer  # noqa: E402

EXPERIMENT = "04_e4_visualization"
E1 = {"imgsz": 1280, "conf": 0.25, "track_buffer": 30}  # PLAN.md "Wybrane wartości"
E2 = {"N": 15, "static_px": 10.0, "cluster_eps": 120.0}
SIGMAS = "5,15,25,40"  # PLAN.md, E4 (author 2026-12-03)
CMAXES = "3,5,10,20,50"
HALF_LIVES = "none,10"
MAP = "camera/directional/all"
ALPHA = 0.5
DEFAULT_VIDEOS = ["walking_people", "sk_fizyka", "gm_fontanna", "sk_golski"]
CELL_W = 800


def floats(raw: str) -> list[float]:
    return [float(v) for v in raw.split(",")]


def hl_label(hl: float | None) -> str:
    return "hl_none" if hl is None else f"hl{hl:g}s"


def last_frame(video_path: Path, idx: int) -> np.ndarray:
    reader = SequentialFrameReader(video_path, [idx])
    try:
        for _ in range(idx + 1):
            img = reader.next()
    finally:
        reader.close()
    if img is None:
        raise RuntimeError(f"Could not read frame {idx} from {video_path}")
    return img


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--videos", default=",".join(DEFAULT_VIDEOS))
    ap.add_argument("--sigmas", default=SIGMAS)
    ap.add_argument("--cmaxes", default=CMAXES)
    ap.add_argument("--half-lives", default=HALF_LIVES, help="seconds, 'none' = no decay")
    ap.add_argument("--alpha", type=float, default=ALPHA)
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
    ap.add_argument("--stats-every", type=int, default=1)
    args = ap.parse_args()
    sigmas, cmaxes = floats(args.sigmas), floats(args.cmaxes)
    half_lives = [None if v.strip() in ("none", "0") else float(v) for v in args.half_lives.split(",")]

    names = args.videos.split(",")
    bad = [v for v in names if v not in VIDEOS]
    assert not bad, bad
    videos = [get_video(v) for v in names]

    run_dir = make_run_dir(EXPERIMENT, "sigma_cmax" + (f"_f{args.max_frames}" if args.max_frames else ""))
    map_params = {
        hl_label(hl): MapParams(momentum_buffer_size=args.n, static_threshold=args.static_px,
                                cluster_eps=args.cluster_eps, half_life_time=hl, views=("camera",),
                                types=("directional",))
        for hl in half_lives
    }
    params = {**vars(args), "sigmas": sigmas, "cmaxes": cmaxes, "half_lives": half_lives, "map": MAP,
              "videos": names, "video_paths": {v.name: v.path for v in videos},
              "configs": {k: p.to_dict() for k, p in map_params.items()}}
    write_run_header(run_dir, params, args.device)
    print(f"run dir: {run_dir}")

    rows = []
    t_run = time.perf_counter()
    for video in videos:
        cache = ensure_cache_subprocess(video, args.weights, args.imgsz, args.iou, args.device, args.max_frames)
        n = cache.n_frames
        image = last_frame(video.path, n - 1)
        for hl, (label, mp) in zip(half_lives, map_params.items()):
            out = run_dir / video.name / label
            cfg = ReplayConfig(conf=args.conf, track_buffer=args.track_buffer, map_params=mp, save_frames=[],
                               map_frames=[], save_yolo=False, stats_every=args.stats_every)
            summary = run_config(cache, video, cfg, out, label=label)
            base = flat_summary(summary)
            hm = np.load(out / "maps_last.npz")[map_dirname(MAP)]
            images, captions = [], []
            for sigma in sigmas:
                for cmax in cmaxes:
                    vis = HeatmapVisualizer(cmax, args.alpha, sigma)  # new per sigma/shape (kernel peak cache)
                    img = vis.draw(hm, image)
                    imwrite(out / "frames" / f"sigma{sigma:g}_cmax{cmax:g}.png", img)
                    st = render_stats(hm, sigma, cmax)
                    rows.append({**base, "half_life_s": hl, "sigma": sigma, "c_max": cmax, "frame_idx": n - 1,
                                 "map_sum": float(hm.sum(dtype=np.float64)), "map_max": float(hm.max()), **st})
                    images.append(img)
                    captions.append(f"{label}  sigma {sigma:g}  c_max {cmax:g}  sat {st['saturated_of_lit_pct']:.1f}%")
            imwrite(run_dir / video.name / "compare" / f"{label}.png",
                    grid(images, captions, ncols=len(cmaxes), cell_width=CELL_W))
            print(f"  {video.name:15s} {label:8s} map max {hm.max():7.2f}  done", flush=True)
        pd.DataFrame(rows).to_csv(run_dir / "e4_summary.csv", index=False)  # incremental

    df = pd.DataFrame(rows)
    df.to_csv(run_dir / "e4_summary.csv", index=False)
    write_json(run_dir / "summary.json", {"total_s": time.perf_counter() - t_run, "renders": len(rows)})
    pivot = df.pivot_table(index=["video", "label", "sigma"], columns="c_max", values="saturated_of_lit_pct")
    print("\n% saturated of lit pixels (rows sigma, columns c_max):")
    print(pivot.round(1).to_string())
    print(f"run dir: {run_dir}")


if __name__ == "__main__":
    main()
