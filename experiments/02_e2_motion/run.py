"""E2: motion features. Sweeps on the E1 detection cache (imgsz 1280, conf 0.25, L 30).

--sweep static      grid N (momentum_buffer_size) x static threshold [px]. A track is "static"
                    when it moved less than the threshold over the last N frames. Evaluated by
                    the author on the final camera maps: directional/static vs directional/moving
                    (moving = up + down + left + right, derived in common/pipeline.py).
--sweep cluster_eps DBSCAN eps [px] for group maps "2", "3" (N, threshold = --n / --static-px).

    cd experiments
    uv run --project ../lib python 02_e2_motion/run.py --sweep static
    uv run --project ../lib python 02_e2_motion/run.py --sweep cluster_eps --n <..> --static-px <..>
    # smoke: --videos walking_people --max-frames 60

Output: results/02_e2_motion/<stamp>_<sweep>/
  params.json env.json e2_summary.csv summary.json
  <video>/<config>/{per_frame.csv,tracks.csv,summary.json,maps_last.npz,frames/,plots/}
  <video>/compare/<map>_<idx>.png   # all configs, same frame; static sweep: rows N, columns threshold
"""

import argparse
import itertools
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd  # noqa: E402

from common import detection_cache  # noqa: E402
from common.build_cache import ensure_cache_subprocess  # noqa: E402
from common.frames import compare_grid_from_dirs, map_dirname, parse_frame_list  # noqa: E402
from common.pipeline import MapParams  # noqa: E402
from common.replay import ReplayConfig, flat_summary, run_config  # noqa: E402
from common.runinfo import make_run_dir, write_json, write_run_header  # noqa: E402
from common.videos import VIDEOS, get_video  # noqa: E402
from core.helpers import DataSourceInfoReader  # noqa: E402

EXPERIMENT = "02_e2_motion"
E1 = {"imgsz": 1280, "conf": 0.25, "track_buffer": 30}  # PLAN.md "Wybrane wartości"
SWEEPS = {  # PLAN.md, E2 (decisions 2026-11-29)
    "static": {"N": [5, 10, 15, 30], "static_px": [2.0, 5.0, 10.0]},
    "cluster_eps": {"cluster_eps": [40.0, 80.0, 120.0]},
}
MAPS = {
    "static": ["camera/directional/static", "camera/directional/moving"],
    "cluster_eps": ["camera/cluster/2", "camera/cluster/3"],
}
TYPES = {"static": ("directional",), "cluster_eps": ("cluster",)}
DEFAULT_VIDEOS = ["walking_people", "sk_fizyka", "gm_fontanna", "sk_golski"]


def floats(raw: str) -> list[float]:
    return [float(v) for v in raw.split(",")]


def configs(args) -> list[tuple[str, MapParams]]:
    types = TYPES[args.sweep]
    if args.sweep == "static":
        out = []
        for n, px in itertools.product(args.n_values, args.px_values):
            p = MapParams(momentum_buffer_size=n, static_threshold=px, views=("camera",), types=types)
            out.append((f"N{n}_static{px:g}px", p))
        return out
    return [
        (
            f"eps{eps:g}px",
            MapParams(momentum_buffer_size=args.n, static_threshold=args.static_px, cluster_eps=eps,
                      cluster_sizes=tuple(args.cluster_sizes), views=("camera",), types=types),
        )
        for eps in args.eps_values
    ]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sweep", required=True, choices=sorted(SWEEPS))
    ap.add_argument("--videos", default=",".join(DEFAULT_VIDEOS))
    ap.add_argument("--n-values", default=",".join(map(str, SWEEPS["static"]["N"])))
    ap.add_argument("--px-values", default=",".join(f"{v:g}" for v in SWEEPS["static"]["static_px"]))
    ap.add_argument("--eps-values", default=",".join(f"{v:g}" for v in SWEEPS["cluster_eps"]["cluster_eps"]))
    ap.add_argument("--n", type=int, default=15, help="N for cluster_eps sweep")
    ap.add_argument("--static-px", type=float, default=5.0, help="static threshold for cluster_eps sweep")
    ap.add_argument("--cluster-sizes", default="2,3", help="cluster_eps sweep: group sizes (exact) to map")
    ap.add_argument("--imgsz", type=int, default=E1["imgsz"])
    ap.add_argument("--conf", type=float, default=E1["conf"])
    ap.add_argument("--track-buffer", type=int, default=E1["track_buffer"])
    ap.add_argument("--weights", default="yolo26n")
    ap.add_argument("--iou", type=float, default=detection_cache.DEFAULT_IOU)
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--max-frames", type=int, default=None, help="smoke test: first N frames")
    ap.add_argument("--map-frames", default="last", help="frames with map overlays (no decay -> last)")
    ap.add_argument("--stats-every", type=int, default=1)
    args = ap.parse_args()
    args.n_values = [int(v) for v in args.n_values.split(",")]
    args.px_values = floats(args.px_values)
    args.eps_values = floats(args.eps_values)
    args.cluster_sizes = args.cluster_sizes.split(",")
    MAPS["cluster_eps"] = [f"camera/cluster/{k}" for k in args.cluster_sizes]

    names = args.videos.split(",")
    bad = [v for v in names if v not in VIDEOS]
    assert not bad, bad
    videos = [get_video(v) for v in names]

    tag = args.sweep + (f"_f{args.max_frames}" if args.max_frames else "")
    if args.sweep == "cluster_eps" and args.cluster_sizes != ["2", "3"]:
        tag += "_sizes" + "-".join(args.cluster_sizes)
    run_dir = make_run_dir(EXPERIMENT, tag)
    grid = configs(args)
    params = {**vars(args), "videos": names, "video_paths": {v.name: v.path for v in videos},
              "configs": {label: p.to_dict() for label, p in grid}, "maps": MAPS[args.sweep]}
    write_run_header(run_dir, params, args.device)
    print(f"run dir: {run_dir}")

    ncols = len(args.px_values) if args.sweep == "static" else len(grid)
    all_rows = []
    t_run = time.perf_counter()
    for video in videos:
        fps = DataSourceInfoReader(video.path).read().fps
        cache = ensure_cache_subprocess(video, args.weights, args.imgsz, args.iou, args.device, args.max_frames)
        n = cache.n_frames
        map_frames = parse_frame_list(args.map_frames, n, fps)
        cfg_dirs: dict[str, Path] = {}
        for label, mp in grid:
            cfg = ReplayConfig(
                conf=args.conf,
                track_buffer=args.track_buffer,
                map_params=mp,
                save_frames=[],
                map_frames=map_frames,
                save_maps=MAPS[args.sweep],
                save_yolo=False,
                stats_every=args.stats_every,
            )
            out = run_dir / video.name / label
            summary = run_config(cache, video, cfg, out, label=label)
            ml = summary["maps_last"]
            row = {**flat_summary(summary), "static_px": mp.static_threshold, "cluster_eps": mp.cluster_eps}
            for m in MAPS[args.sweep]:
                row[f"{map_dirname(m)}_sum"] = ml.get(m, {}).get("sum")
            if args.sweep == "static":
                st, mv = ml["camera/directional/static"]["sum"], ml["camera/directional/moving"]["sum"]
                row["static_share_pct"] = 100 * st / (st + mv) if st + mv else None
                extra = f"static share {row['static_share_pct'] or 0:5.1f}%"
            else:
                extra = " ".join(f"{m.rsplit('/', 1)[1]}:{row[f'{map_dirname(m)}_sum']:.0f}" for m in MAPS[args.sweep])
            all_rows.append(row)
            cfg_dirs[label] = out
            print(f"  {video.name:15s} {label:22s} N = {mp.momentum_buffer_size / fps:.2f} s  {extra}", flush=True)

        for m in MAPS[args.sweep]:
            for idx in map_frames:
                compare_grid_from_dirs(list(cfg_dirs.values()), list(cfg_dirs), f"{map_dirname(m)}/{idx}.png",
                                       run_dir / video.name / "compare" / f"{map_dirname(m)}_{idx}.png", ncols=ncols)
        pd.DataFrame(all_rows).to_csv(run_dir / "e2_summary.csv", index=False)  # incremental

    df = pd.DataFrame(all_rows)
    df.to_csv(run_dir / "e2_summary.csv", index=False)
    write_json(run_dir / "summary.json", {"total_s": time.perf_counter() - t_run, "configs": len(all_rows)})
    print(f"run dir: {run_dir}")


if __name__ == "__main__":
    main()
