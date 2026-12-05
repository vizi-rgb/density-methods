"""E5: birds-eye view. Sweeps on the E1 detection cache with E1-E4 values.

--sweep sigma          sigma [m] x c_max on the final birds-eye map directional/all (no decay).
                       The birds-eye grid is fitted to the frame size, so its scale [px/m] differs
                       per video (calibration + horizon_margin); sigma is given in metres and
                       converted to grid px per video. Camera reference (sigma 25 px, c_max 10)
                       rendered next to it. Speed distribution (km/h) per video in the summary.
--sweep views          camera vs birds-eye side by side for every map type and bucket (one replay,
                       all types, both views). Rendering = chosen values: camera sigma 25 px /
                       c_max 10 (E4), birds-eye sigma 0.1 m / c_max 5 (E5); group maps ("cluster")
                       camera c_max 3 (as assessed in E2), birds-eye sigma 0.1 m / c_max 1 (author,
                       E5). Mass birds-eye / camera per map in the summary (moving tracks are
                       drawn as 1 px lines, so mass = path length in map px, not point count;
                       birds-eye directions are world axes with world_static_threshold).

cluster_eps_meters dropped (author 2026-12-03): the sweep (run 20261203-211114_cluster_eps_m)
added nothing; birds-eye group maps keep the lib default 1.0 m. See README.

    cd experiments
    uv run --project ../lib python 05_e5_birdseye/run.py --sweep sigma
    uv run --project ../lib python 05_e5_birdseye/run.py --sweep views
    # smoke: --videos walking_people --max-frames 60

Output: results/05_e5_birdseye/<stamp>_<sweep>/
  params.json env.json e5_summary.csv summary.json
  <video>/<config>/{per_frame.csv,tracks.csv,summary.json,maps_last.npz,plots/}   # replay
  <video>/<config>/frames/<map>/<variant>.png
  <video>/compare/<map>.png        # sigma: rows sigma, columns c_max
  <video>/views/<type>.png         # views: rows buckets, columns camera | birds-eye
  <video>/camera_ref/<map>.png     # same map in the camera view (E4 values)
"""

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from common import detection_cache  # noqa: E402
from common.build_cache import ensure_cache_subprocess  # noqa: E402
from common.frames import (  # noqa: E402
    MapRenderer,
    SequentialFrameReader,
    VisParams,
    grid,
    imwrite,
    map_dirname,
    render_stats,
)
from common.pipeline import HeatmapSuite, MapParams, birdseye_scale  # noqa: E402
from common.replay import ReplayConfig, flat_summary, run_config  # noqa: E402
from common.runinfo import make_run_dir, write_json, write_run_header  # noqa: E402
from common.videos import VIDEOS, get_video  # noqa: E402
from core.helpers import DataSourceInfoReader  # noqa: E402

EXPERIMENT = "05_e5_birdseye"
E1 = {"imgsz": 1280, "conf": 0.25, "track_buffer": 30}  # PLAN.md "Wybrane wartości"
E2 = {"N": 15, "static_px": 10.0, "cluster_eps": 120.0}
E4 = {"sigma": 25.0, "c_max": 10.0}  # camera view
E5 = {"sigma_m": 0.1, "c_max": 5.0}  # birds-eye view (author 2026-12-03)
SWEEPS = {  # PLAN.md, E5
    "sigma": {"sigma_m": "0.1,0.25,0.5,1.0", "cmax": "5,10,20"},
    "views": {},
}
DEFAULT_VIDEOS = ["walking_people", "sk_fizyka", "gm_fontanna", "sk_golski"]
CELL_W = 800


def floats(raw: str) -> list[float]:
    return [float(v) for v in raw.split(",")]


def last_frame(video_path: Path, idx: int) -> np.ndarray:
    reader = SequentialFrameReader(video_path, [idx])
    img = None
    try:
        for _ in range(idx + 1):
            img = reader.next()
    finally:
        reader.close()
    if img is None:
        raise RuntimeError(f"Could not read frame {idx} from {video_path}")
    return img


def speed_stats(tracks_csv: Path) -> dict[str, float]:
    t = pd.read_csv(tracks_csv)
    s = t.loc[t["track_id"] != 0, "speed_km_h"].to_numpy(dtype=float)
    s = s[np.isfinite(s)]
    if not len(s):
        return {}
    q = np.percentile(s, [10, 50, 90, 99])
    return {"speed_p10": q[0], "speed_median": q[1], "speed_p90": q[2], "speed_p99": q[3], "speed_max": s.max(),
            "speed_gt_20_pct": 100 * (s > 20).mean(), "speed_gt_40_pct": 100 * (s > 40).mean()}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sweep", default="sigma", choices=sorted(SWEEPS))
    ap.add_argument("--videos", default=",".join(DEFAULT_VIDEOS))
    ap.add_argument("--sigma-m-values", default=SWEEPS["sigma"]["sigma_m"])
    ap.add_argument("--cmax-values", default=SWEEPS["sigma"]["cmax"])
    ap.add_argument("--cam-sigma", type=float, default=E4["sigma"])
    ap.add_argument("--cam-cmax", type=float, default=E4["c_max"])
    ap.add_argument("--bev-sigma-m", type=float, default=E5["sigma_m"], help="views sweep")
    ap.add_argument("--bev-cmax", type=float, default=E5["c_max"], help="views sweep")
    ap.add_argument("--cluster-cam-cmax", type=float, default=3.0, help="views sweep: camera group maps (E2 render)")
    ap.add_argument("--cluster-bev-cmax", type=float, default=1.0, help="views sweep: birds-eye group maps (author E5)")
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
    sigmas_m, cmaxes = floats(args.sigma_m_values), floats(args.cmax_values)

    names = args.videos.split(",")
    bad = [v for v in names if v not in VIDEOS]
    assert not bad, bad
    videos = [get_video(v) for v in names]
    if args.sweep == "views":
        run_views(args, names, videos)
        return

    def mp(**kw) -> MapParams:
        return MapParams(momentum_buffer_size=args.n, static_threshold=args.static_px, cluster_eps=args.cluster_eps,
                         views=("camera", "birdseye"), **kw)

    grid_cfg = [("base", mp(types=("directional",)))]
    maps = ["birdseye/directional/all"]

    run_dir = make_run_dir(EXPERIMENT, args.sweep + (f"_f{args.max_frames}" if args.max_frames else ""))
    params = {**vars(args), "videos": names, "video_paths": {v.name: v.path for v in videos},
              "configs": {label: p.to_dict() for label, p in grid_cfg}, "maps": maps}
    write_run_header(run_dir, params, args.device)
    print(f"run dir: {run_dir}")

    rows = []
    t_run = time.perf_counter()
    for video in videos:
        md = DataSourceInfoReader(video.path).read()
        cache = ensure_cache_subprocess(video, args.weights, args.imgsz, args.iou, args.device, args.max_frames)
        n = cache.n_frames
        image = last_frame(video.path, n - 1)
        scale = birdseye_scale(HeatmapSuite(md, video, grid_cfg[0][1]))
        cam_renderer = MapRenderer(VisParams(sigma=args.cam_sigma, fixed_max=args.cam_cmax))
        cells: dict[str, list[tuple[np.ndarray, str]]] = {m: [] for m in maps}

        for label, p in grid_cfg:
            out = run_dir / video.name / label
            cfg = ReplayConfig(conf=args.conf, track_buffer=args.track_buffer, map_params=p, save_frames=[],
                               map_frames=[], save_yolo=False, stats_every=args.stats_every)
            summary = run_config(cache, video, cfg, out, label=label)
            base = {**flat_summary(summary), **speed_stats(out / "tracks.csv"), "grid_px_per_m": scale,
                    "grid_shape": summary["grid_shapes"].get("birdseye/" + p.types[0])}
            last = np.load(out / "maps_last.npz")

            for m in maps:
                hm = last[map_dirname(m)]
                cam_name = m.replace("birdseye/", "camera/", 1)
                imwrite(run_dir / video.name / "camera_ref" / f"{map_dirname(cam_name)}_{label}.png",
                        cam_renderer.render(cam_name, last[map_dirname(cam_name)], image))
                for sigma_m, cmax in [(s, c) for s in sigmas_m for c in cmaxes]:
                    sigma_px = sigma_m * scale
                    img = MapRenderer(VisParams(sigma=sigma_px, fixed_max=cmax)).render(m, hm, None)
                    tag = f"sigma{sigma_m:g}m_cmax{cmax:g}"
                    imwrite(out / "frames" / map_dirname(m) / f"{tag}.png", img)
                    st = render_stats(hm, sigma_px, cmax)
                    rows.append({**base, "map": m, "sigma_m": sigma_m,
                                 "sigma_px": sigma_px, "c_max": cmax, "map_sum": float(hm.sum(dtype=np.float64)),
                                 "map_max": float(hm.max()), **st})
                    cap = f"{label}  sigma {sigma_m:g} m ({sigma_px:.0f} px)  c_max {cmax:g}  sat {st['saturated_of_lit_pct']:.1f}%"
                    cells[m].append((img, cap))
            print(f"  {video.name:15s} {label:8s} grid {base['grid_shape']} {scale:.1f} px/m  "
                  f"speed median {base.get('speed_median', float('nan')):.1f} km/h, p90 {base.get('speed_p90', float('nan')):.1f}",
                  flush=True)

        for m, cs in cells.items():
            imwrite(run_dir / video.name / "compare" / f"{map_dirname(m)}.png",
                    grid([c[0] for c in cs], [c[1] for c in cs], ncols=len(cmaxes), cell_width=CELL_W))
        pd.DataFrame(rows).to_csv(run_dir / "e5_summary.csv", index=False)  # incremental

    df = pd.DataFrame(rows)
    df.to_csv(run_dir / "e5_summary.csv", index=False)
    write_json(run_dir / "summary.json", {"total_s": time.perf_counter() - t_run, "renders": len(rows)})
    print(f"run dir: {run_dir}")


def run_views(args: argparse.Namespace, names: list[str], videos: list) -> None:
    """Camera vs birds-eye for every map type: one replay, all types, both views, last frame."""
    p = MapParams(momentum_buffer_size=args.n, static_threshold=args.static_px, cluster_eps=args.cluster_eps,
                  views=("camera", "birdseye"))
    run_dir = make_run_dir(EXPERIMENT, "views" + (f"_f{args.max_frames}" if args.max_frames else ""))
    write_run_header(run_dir, {**vars(args), "videos": names, "video_paths": {v.name: v.path for v in videos},
                               "configs": {"views": p.to_dict()}}, args.device)
    print(f"run dir: {run_dir}")

    rows = []
    t_run = time.perf_counter()
    for video in videos:
        md = DataSourceInfoReader(video.path).read()
        cache = ensure_cache_subprocess(video, args.weights, args.imgsz, args.iou, args.device, args.max_frames)
        n = cache.n_frames
        image = last_frame(video.path, n - 1)
        suite = HeatmapSuite(md, video, p)  # geometry only: scale, overlays, map names
        scale = birdseye_scale(suite)
        out = run_dir / video.name / "views"
        cfg = ReplayConfig(conf=args.conf, track_buffer=args.track_buffer, map_params=p, save_frames=[],
                           map_frames=[], save_yolo=False, stats_every=args.stats_every)
        summary = run_config(cache, video, cfg, out, label="views")
        base = {**flat_summary(summary), **speed_stats(out / "tracks.csv"), "grid_px_per_m": scale}
        last = np.load(out / "maps_last.npz")

        by_type: dict[str, list[tuple[np.ndarray, str]]] = {}
        for cam_name in [m for m in suite.map_names() if m.startswith("camera/")]:
            kind = cam_name.split("/")[1]
            bev_name = cam_name.replace("camera/", "birdseye/", 1)
            cam_cmax = args.cluster_cam_cmax if kind == "cluster" else args.cam_cmax
            bev_cmax = args.cluster_bev_cmax if kind == "cluster" else args.bev_cmax
            bev_sigma_px = args.bev_sigma_m * scale
            pair = []
            for name, sigma, cmax, img_in in ((cam_name, args.cam_sigma, cam_cmax, image),
                                              (bev_name, bev_sigma_px, bev_cmax, None)):
                hm = last[map_dirname(name)]
                img = MapRenderer(VisParams(sigma=sigma, fixed_max=cmax)).render(name, hm, img_in,
                                                                                 suite.overlay_for(name))
                imwrite(out / "frames" / f"{map_dirname(name)}.png", img)
                st = render_stats(hm, sigma, cmax)
                mass = float(hm.sum(dtype=np.float64))
                rows.append({**base, "map": name, "view": name.split("/")[0], "type": kind,
                             "bucket": name.split("/", 2)[2], "sigma_px": sigma, "c_max": cmax,
                             "map_sum": mass, "map_max": float(hm.max()), **st})
                sig = f"{sigma:g} px" if img_in is not None else f"{args.bev_sigma_m:g} m ({sigma:.0f} px)"
                pair.append((img, f"{name}\nsigma {sig}  c_max {cmax:g}  mass {mass:.0f}  sat {st['saturated_of_lit_pct']:.1f}%"))
            by_type.setdefault(kind, []).extend(pair)
            cam_sum, bev_sum = rows[-2]["map_sum"], rows[-1]["map_sum"]
            rows[-1]["bev_to_cam_mass"] = rows[-2]["bev_to_cam_mass"] = bev_sum / cam_sum if cam_sum else np.nan

        for kind, cells in by_type.items():
            imwrite(run_dir / video.name / "views" / f"{kind}.png",
                    grid([c[0] for c in cells], [c[1] for c in cells], ncols=2, cell_width=CELL_W))
        print(f"  {video.name:15s} types {sorted(by_type)}  {scale:.1f} px/m", flush=True)
        pd.DataFrame(rows).to_csv(run_dir / "e5_summary.csv", index=False)  # incremental

    df = pd.DataFrame(rows)
    df.to_csv(run_dir / "e5_summary.csv", index=False)
    write_json(run_dir / "summary.json", {"total_s": time.perf_counter() - t_run, "renders": len(rows)})
    piv = df[df.view == "camera"].pivot_table(index=["type", "bucket"], columns="video", values="bev_to_cam_mass")
    print("\nmass birds-eye / camera (rows map, columns video):")
    print(piv.round(3).to_string())
    print(f"run dir: {run_dir}")


if __name__ == "__main__":
    main()
