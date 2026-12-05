"""E7: performance in three isolated phases, 4K (SK Golski) and Full HD (walking_people).

  detect  YOLO + BoT-SORT on the video, no cache. Per frame: next() on the Ultralytics predict
          stream (decode + preprocess + inference + postprocess, split from raw.speed; decode/other
          = wall - raw.speed sum) and the tracker (OfflineTracker == model.track(), E0) separately.
  vis     rendering + PNG writing of ONE map per view and frame (camera directional/all,
          birds-eye directional/all), maps computed from the detection cache outside the
          measurement. Per-map time ~constant (blur + colormap + overlay on a fixed-size image), so
          N maps ~ N x per-map. PNG deleted after the frame (outside the measurement), the last
          frame of rep 1 is kept.
  algo    our algorithms only: detections + tracks from the cache (tracker run before the loop),
          no rendering, no writing. One variant per process (own MomentumTracker), see ALGO_VARIANTS.
          The directional class always computes all 6 buckets (up/down/left/right/static/all),
          by design: the operator switches filters without losing context. So "directional all"
          = cost of all directional maps, not of "all" alone.

Each (phase, video, variant, rep) runs in a fresh process under `/usr/bin/time -l` (peak memory =
maximum resident set size). Not measured: weights load, predictor setup/warmup (one predict on the
first frame before the loop), cache load, tracker pre-run (algo), video decode (vis), file deletion.

Values: E1 (imgsz 1280, conf 0.25, L 30), E2 (N 15, static 10 px, cluster_eps 120 px), no decay
unless the variant says so, E4 camera sigma 25 / c_max 10, E5 birds-eye sigma 0.1 m / c_max 5.

    cd experiments
    uv run --project ../lib python 07_e7_performance/run.py                       # all phases, 3 reps
    uv run --project ../lib python 07_e7_performance/run.py --phases algo --variants cam_cluster,all
    # smoke: --reps 1 --max-frames 30 --pause 0

Output: results/07_e7_performance/<stamp>_<tag>/
  params.json env.json summary.json
  e7_<phase>_runs.csv     1 row = 1 process (rep)
  e7_<phase>_table.csv    mean ± std over reps per (video, variant)
  plots/<phase>.png
  <phase>/<video>/<variant>/rep<k>/{per_frame.csv,summary.json,time_l.txt[,frames/]}
"""

from __future__ import annotations

import argparse
import re
import subprocess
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
from tqdm import tqdm  # noqa: E402

from common.build_cache import ensure_cache_subprocess  # noqa: E402
from common.detection_cache import DEFAULT_IOU, SPEED_KEYS  # noqa: E402
from common.frames import MapRenderer, VisParams, imwrite, map_dirname  # noqa: E402
from common.paths import weights_path  # noqa: E402
from common.pipeline import HeatmapSuite, MapParams, birdseye_scale  # noqa: E402
from common.runinfo import make_run_dir, peak_rss_mb, read_json, rss_mb, write_json, write_run_header  # noqa: E402
from common.tracking import OfflineTracker, tracker_config  # noqa: E402
from common.videos import VIDEOS, get_video  # noqa: E402
from core.heatmap.logic.logic import HeatmapLogic  # noqa: E402
from core.helpers import DataSourceInfoReader  # noqa: E402

EXPERIMENT = "07_e7_performance"
DEFAULT_VIDEOS = ["walking_people", "sk_golski"]  # Full HD + 4K (author 2026-12-04)
PHASES = ("detect", "vis", "algo")
INF = float("inf")
FAST10 = (("fast10", 10.0, INF),)  # speed >= 10 km/h (SpeedFilter: min <= v <= max)

# variant -> MapParams overrides (+ "logic": per-frame composition). Author 2026-12-04.
ALGO_VARIANTS: dict[str, dict] = {
    "momentum": dict(types=()),  # MomentumTracker only, no map
    "cam_directional": dict(views=("camera",), types=("directional",)),
    "bev_directional": dict(views=("birdseye",), types=("directional",)),
    "cam_speed10": dict(views=("camera",), types=("speed",), speed_filters=FAST10),
    "bev_speed10": dict(views=("birdseye",), types=("speed",), speed_filters=FAST10),
    "cam_cluster": dict(views=("camera",), types=("cluster",)),
    "bev_cluster": dict(views=("birdseye",), types=("cluster",)),
    "cam_directional_decay10": dict(views=("camera",), types=("directional",), half_life_time=10.0),
    "cam_logic_up_and_speed10": dict(views=("camera",), types=("directional", "speed"), speed_filters=FAST10,
                                     logic=True),
    # everything the system computes for a PW (roi/tripwire skipped: PW has none), both views,
    # speed filters of the system (slow <= 2, fast >= 3.5 km/h)
    "all": dict(types=("directional", "speed", "cluster")),
}
ALGO_LABELS = {
    "momentum": "sam MomentumTracker",
    "cam_directional": "kamera: directional (6 map)",
    "bev_directional": "z góry: directional (6 map)",
    "cam_speed10": "kamera: prędkość ≥ 10 km/h",
    "bev_speed10": "z góry: prędkość ≥ 10 km/h",
    "cam_cluster": "kamera: grupy (DBSCAN)",
    "bev_cluster": "z góry: grupy (DBSCAN)",
    "cam_directional_decay10": "kamera: directional, T½ 10 s",
    "cam_logic_up_and_speed10": "kamera: up AND ≥ 10 km/h",
    "all": "wszystkie mapy, oba widoki",
}
VIS_MAPS = ("camera/directional/all", "birdseye/directional/all")

# categorical slots 1-5 (validated, light surface)
C = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac")


# -- shared ------------------------------------------------------------------------------
def map_params(args: argparse.Namespace, **over) -> MapParams:
    over = {k: v for k, v in over.items() if k != "logic"}
    return MapParams(momentum_buffer_size=args.n, max_lost_frames=args.track_buffer,
                     static_threshold=args.static_px, cluster_eps=args.cluster_eps, **over)


def metadata(video):
    md = DataSourceInfoReader(video.path).read()
    assert md.fps, f"fps unknown for {video.path}"
    return md


def load_cache(args, video):
    return ensure_cache_subprocess(video, args.weights, args.imgsz, args.iou, args.device, None)


def describe(df: pd.DataFrame, cols: list[str]) -> dict:
    return {
        "mean": {c: float(df[c].mean()) for c in cols},
        "std": {c: float(df[c].std()) for c in cols},
        "median": {c: float(df[c].median()) for c in cols},
        "p95": {c: float(df[c].quantile(0.95)) for c in cols},
    }


def finish(out: Path, df: pd.DataFrame, cols: list[str], extra: dict, loop_s: float) -> None:
    df.to_csv(out / "per_frame.csv", index=False)
    n = len(df)
    write_json(out / "summary.json", {
        **extra,
        "frames": n,
        "loop_s": loop_s,
        "ms_per_frame": describe(df, cols),
        "memory": {"peak_rss_mb_getrusage": peak_rss_mb(), "rss_mb_max_sampled": float(df["rss_mb"].max())},
    })


# -- phase: detect -----------------------------------------------------------------------
def worker_detect(args, video, out: Path) -> None:
    from models import YOLOModel

    md = metadata(video)
    t = time.perf_counter()
    model = YOLOModel(str(video.path))
    model.config["weights"] = weights_path(args.weights)
    model._get_model()
    cap = cv2.VideoCapture(str(video.path))
    ok, first = cap.read()
    cap.release()
    assert ok, f"cannot read {video.path}"
    det_kw = dict(conf=args.conf, iou=args.iou, imgsz=args.imgsz, device=args.device, verbose=False)
    model.run_prediction(show=False, stream=False, source=first, **det_kw)  # predictor setup + warmup
    setup_s = time.perf_counter() - t
    tracker = OfflineTracker(tracker_config(track_buffer=args.track_buffer), (md.height, md.width))

    it = iter(model.run_prediction(show=False, stream=True, **det_kw))
    limit = args.max_frames or 10**9
    rows = []
    pbar = tqdm(total=min(limit, md.frames), desc=f"detect {video.name} rep{args.rep}", unit="fr")
    t_loop = time.perf_counter()
    while len(rows) < limit:
        t0 = time.perf_counter()
        try:
            raw = next(it)
        except StopIteration:
            break
        t1 = time.perf_counter()
        dets = raw.boxes.data.cpu().numpy().astype(np.float32, copy=False)
        ft = tracker.update(dets)
        t2 = time.perf_counter()
        rows.append({
            "frame_idx": len(rows), "n_det": len(dets), "n_tracks": int(np.sum(ft.ids != 0)),
            "yolo_ms": (t1 - t0) * 1000,
            **{f"yolo_{k}_ms": float(raw.speed.get(k) or 0.0) for k in SPEED_KEYS},
            "tracking_ms": (t2 - t1) * 1000,
            "frame_ms": (t2 - t0) * 1000,
            "rss_mb": rss_mb(),
        })
        pbar.update()
    loop_s = time.perf_counter() - t_loop
    pbar.close()
    df = pd.DataFrame(rows)
    df["yolo_decode_other_ms"] = df["yolo_ms"] - df[[f"yolo_{k}_ms" for k in SPEED_KEYS]].sum(axis=1)
    cols = ["frame_ms", "yolo_ms", *[f"yolo_{k}_ms" for k in SPEED_KEYS], "yolo_decode_other_ms", "tracking_ms"]
    finish(out, df, cols, {"phase": "detect", "video": video.name, "rep": args.rep, "setup_s_not_measured": setup_s,
                           "resolution": [md.width, md.height], "first_frame_ms": float(df["frame_ms"].iloc[0])},
           loop_s)


# -- phase: vis --------------------------------------------------------------------------
def worker_vis(args, video, out: Path) -> None:
    md = metadata(video)
    cache = load_cache(args, video)
    n = min(cache.n_frames, args.max_frames or 10**9)
    tracker = OfflineTracker(tracker_config(track_buffer=args.track_buffer), cache.orig_shape)
    suite = HeatmapSuite(md, video, map_params(args, types=("directional",)))
    scale = birdseye_scale(suite)
    rend = {
        "camera": MapRenderer(VisParams(sigma=args.cam_sigma, fixed_max=args.cam_cmax)),
        "birdseye": MapRenderer(VisParams(sigma=args.bev_sigma_m * scale, fixed_max=args.bev_cmax)),
    }
    layer = {l.view: l for l in suite.layers}
    cap = cv2.VideoCapture(str(video.path))
    tmp = out / "_tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    rows, pending = [], []
    t_loop = time.perf_counter()
    for i in tqdm(range(n), desc=f"vis {video.name} rep{args.rep}", unit="fr"):
        for p in pending:
            p.unlink(missing_ok=True)
        pending = []
        ok, image = cap.read()
        if not ok:
            raise RuntimeError(f"Could not read frame {i} from {video.path}")
        suite.step(tracker.update(cache.frame(i, args.conf)).points())  # not measured

        row = {"frame_idx": i}
        for name in VIS_MAPS:
            view = name.split("/", 1)[0]
            hm = layer[view].heatmap.get_heatmap()["all"]
            t0 = time.perf_counter()
            img = rend[view].render(name, hm, image if view == "camera" else None, None)
            t1 = time.perf_counter()
            path = tmp / f"{map_dirname(name)}_{i}.png"
            imwrite(path, img)
            t2 = time.perf_counter()
            row[f"vis_{view}_ms"] = (t1 - t0) * 1000
            row[f"write_{view}_ms"] = (t2 - t1) * 1000
            row[f"png_{view}_kb"] = path.stat().st_size / 1024
            pending.append(path)
        row["rss_mb"] = rss_mb()
        rows.append(row)
    loop_s = time.perf_counter() - t_loop
    cap.release()
    for p in pending:  # keep the last frame of rep 1
        if args.keep:
            name = p.name.rsplit(f"_{n - 1}.png", 1)[0]
            dst = out / "frames" / name / f"{n - 1}.png"
            dst.parent.mkdir(parents=True, exist_ok=True)
            p.replace(dst)
        else:
            p.unlink(missing_ok=True)
    tmp.rmdir()
    df = pd.DataFrame(rows)
    cols = [f"{s}_{v}_ms" for v in ("camera", "birdseye") for s in ("vis", "write")] + \
           [f"png_{v}_kb" for v in ("camera", "birdseye")]
    finish(out, df, cols, {"phase": "vis", "video": video.name, "rep": args.rep, "maps": list(VIS_MAPS),
                           "resolution": [md.width, md.height], "birdseye_px_per_m": scale,
                           "shapes": {v: list(l.shape) for v, l in layer.items()}}, loop_s)


# -- phase: algo -------------------------------------------------------------------------
def worker_algo(args, video, out: Path) -> None:
    variant = ALGO_VARIANTS[args.variant]
    md = metadata(video)
    cache = load_cache(args, video)
    n = min(cache.n_frames, args.max_frames or 10**9)
    tracker = OfflineTracker(tracker_config(track_buffer=args.track_buffer), cache.orig_shape)
    frames = [tracker.update(cache.frame(i, args.conf)).points() for i in range(n)]  # before the loop
    suite = HeatmapSuite(md, video, map_params(args, **variant))
    logic = variant.get("logic", False)
    if logic:
        dir_l = next(l for l in suite.layers if l.type == "directional")
        spd_l = next(l for l in suite.layers if l.type == "speed")
        zeros = np.zeros(spd_l.shape, dtype=np.float32)

    rows = []
    t_loop = time.perf_counter()
    for i in tqdm(range(n), desc=f"algo {args.variant} {video.name} rep{args.rep}", unit="fr"):
        pts = frames[i]
        t0 = time.perf_counter()
        _, st = suite.step(pts)
        t1 = time.perf_counter()
        maps = [l.heatmap.get_heatmap() for l in suite.layers]
        t2 = time.perf_counter()
        if logic:
            HeatmapLogic(dir_l.heatmap.get_heatmap()["up"]).and_(spd_l.heatmap.get_heatmap().get("fast10", zeros)).result()
        t3 = time.perf_counter()
        rows.append({
            "frame_idx": i, "n_points": len(pts),
            "momentum_ms": st.momentum_ms, "heatmaps_ms": st.heatmaps_ms,
            "get_ms": (t2 - t1) * 1000, "logic_ms": (t3 - t2) * 1000,
            "algo_ms": (t3 - t0) * 1000,
            "rss_mb": rss_mb(),
        })
    loop_s = time.perf_counter() - t_loop
    del maps
    maps_mb = sum(a.nbytes for l in suite.layers for a in l.heatmap.get_heatmap().values()) / 2**20
    df = pd.DataFrame(rows)
    cols = ["algo_ms", "momentum_ms", "heatmaps_ms", "get_ms", "logic_ms"]
    corr = float(df["algo_ms"].corr(df["n_points"])) if df["n_points"].std() > 0 else None
    finish(out, df, cols, {"phase": "algo", "video": video.name, "rep": args.rep, "variant": args.variant,
                           "variant_params": suite.params.to_dict(), "logic": logic,
                           "layers": [f"{l.view}/{l.type}" for l in suite.layers],
                           "maps_mb": maps_mb, "resolution": [md.width, md.height],
                           "corr_algo_ms_vs_points": corr,
                           "grid_shapes": {k: list(v) for k, v in suite.grid_shapes().items()}}, loop_s)


# -- orchestrator ------------------------------------------------------------------------
def parse_time_l(path: Path) -> dict[str, float]:
    text = path.read_text()
    m = re.search(r"(\d+)\s+maximum resident set size", text)
    real = re.search(r"([\d,\.]+)\s+real", text)
    return {
        "max_rss_mb_time_l": int(m.group(1)) / 2**20 if m else float("nan"),  # macOS: bytes
        "real_s_time_l": float(real.group(1).replace(",", ".")) if real else float("nan"),
    }


PASS_ARGS = ("weights", "imgsz", "conf", "iou", "device", "track_buffer", "n", "static_px", "cluster_eps",
             "cam_sigma", "cam_cmax", "bev_sigma_m", "bev_cmax")


def worker_cmd(args, phase: str, video: str, variant: str, rep: int, out: Path) -> list[str]:
    cmd = ["/usr/bin/time", "-l", "-o", str(out / "time_l.txt"), sys.executable, str(Path(__file__).resolve()),
           "--worker", "--phase-one", phase, "--video", video, "--variant", variant, "--rep", str(rep),
           "--out-dir", str(out)]
    for k in PASS_ARGS:
        cmd += [f"--{k.replace('_', '-')}", str(getattr(args, k))]
    if args.max_frames:
        cmd += ["--max-frames", str(args.max_frames)]
    if rep == 1:
        cmd.append("--keep")
    return cmd


def run_row(s: dict, tl: dict, variant: str) -> dict:
    mean = s["ms_per_frame"]["mean"]
    row = {"phase": s["phase"], "video": s["video"], "variant": variant, "rep": s["rep"], "frames": s["frames"],
           "resolution": f"{s['resolution'][0]}x{s['resolution'][1]}", "loop_s": s["loop_s"],
           **{f"{c}": v for c, v in mean.items()},
           **{f"{c}_p95": v for c, v in s["ms_per_frame"]["p95"].items()}}
    if s["phase"] == "detect":
        row["fps_loop"] = s["frames"] / s["loop_s"]
        row["fps_yolo"] = 1000 / mean["yolo_ms"]
        row["fps_yolo_tracking"] = 1000 / mean["frame_ms"]
    if s["phase"] == "algo":
        row["fps_algo"] = 1000 / mean["algo_ms"] if mean["algo_ms"] else None
        row["maps_mb"] = s["maps_mb"]
        row["corr_algo_ms_vs_points"] = s["corr_algo_ms_vs_points"]
    row.update(tl)
    row["peak_rss_mb_getrusage"] = s["memory"]["peak_rss_mb_getrusage"]
    return row


def aggregate(runs: pd.DataFrame) -> pd.DataFrame:
    keys = ["video", "variant"]
    num = [c for c in runs.columns if c not in (*keys, "phase", "rep", "resolution", "frames")
           and pd.api.types.is_numeric_dtype(runs[c])]
    g = runs.groupby(keys, sort=False)
    out = g[["resolution", "frames"]].first()
    out["reps"] = g.size()
    for c in num:
        out[f"{c}_mean"] = g[c].mean()
        out[f"{c}_std"] = g[c].std(ddof=1)
    return out.reset_index()


def _bar_label(ax, y, x, sd, fmt="{:.1f}"):
    txt = fmt.format(x) + (f" ± {fmt.format(sd)}" if np.isfinite(sd) else "")
    ax.text(x, y, "  " + txt, va="center", fontsize=7.5, color="#191919")


def _style(ax, xlabel, title):
    ax.set_xlabel(xlabel)
    ax.grid(axis="x", alpha=0.3, lw=0.5)
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_title(title, fontsize=10)


def plot_grouped(table: pd.DataFrame, rows: list[tuple[str, str, str]], path: Path, title: str, xlabel: str,
                 log: bool = False) -> None:
    """rows = (label, variant, column); one bar per video (series), horizontal."""
    videos = list(dict.fromkeys(table["video"]))
    fig, ax = plt.subplots(figsize=(10, 0.55 * len(rows) * len(videos) + 1.6))
    h = 0.8 / len(videos)
    ys = np.arange(len(rows))[::-1]
    for k, v in enumerate(videos):
        sub = table[table["video"] == v].set_index("variant")
        res = sub["resolution"].iloc[0] if len(sub) else ""
        for y, (_, variant, col) in zip(ys, rows):
            if variant not in sub.index:
                continue
            x, sd = sub.loc[variant, f"{col}_mean"], sub.loc[variant, f"{col}_std"]
            yy = y + 0.4 - h * (k + 0.5)
            ax.barh(yy, x, height=h * 0.9, color=C[k], edgecolor="white", linewidth=2,
                    label=f"{v} ({res})" if y == ys[0] else None)
            _bar_label(ax, yy, x, sd)
    ax.set_yticks(ys, [r[0] for r in rows])
    if log:
        ax.set_xscale("log")
    else:
        ax.set_xlim(0, ax.get_xlim()[1] * 1.25)
    _style(ax, xlabel, title)
    ax.legend(fontsize=8, frameon=False, loc="lower right")
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=130)
    plt.close(fig)


def plot_detect(table: pd.DataFrame, path: Path) -> None:
    parts = [("yolo_decode_other_ms", "dekodowanie + reszta"), ("yolo_preprocess_ms", "preprocess"),
             ("yolo_inference_ms", "inference"), ("yolo_postprocess_ms", "postprocess"),
             ("tracking_ms", "tracking (BoT-SORT)")]
    fig, ax = plt.subplots(figsize=(10, 0.9 * len(table) + 1.8))
    y = np.arange(len(table))[::-1]
    left = np.zeros(len(table))
    for (col, label), color in zip(parts, C):
        w = table[f"{col}_mean"].to_numpy()
        ax.barh(y, w, left=left, color=color, edgecolor="white", linewidth=2, height=0.6, label=label)
        left += w
    for yi, total, fps, sd in zip(y, left, table["fps_yolo_tracking_mean"], table["fps_yolo_tracking_std"]):
        ax.text(total, yi, f"  {total:.1f} ms ({fps:.1f}" + (f" ± {sd:.1f}" if np.isfinite(sd) else "") + " fps)",
                va="center", fontsize=8, color="#191919")
    ax.set_yticks(y, [f"{v} ({r})" for v, r in zip(table["video"], table["resolution"])])
    ax.set_xlim(0, left.max() * 1.4)
    _style(ax, "średni czas na klatkę [ms]", "E7 detekcja + tracking")
    ax.legend(fontsize=8, frameon=False, ncols=3, loc="upper center", bbox_to_anchor=(0.5, -0.25))
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=130)
    plt.close(fig)


def report(phase: str, table: pd.DataFrame, run_dir: Path) -> None:
    def pm(r, c, f="{:.1f}"):
        sd = r[f"{c}_std"]
        return f.format(r[f"{c}_mean"]) + ("" if not np.isfinite(sd) else " ± " + f.format(sd))

    print(f"\n== {phase} (ms/frame, mean ± std over reps) ==")
    for _, r in table.iterrows():
        rss = pm(r, "max_rss_mb_time_l", "{:.0f}")
        if phase == "detect":
            print(f"  {r['video']:15s} yolo {pm(r, 'yolo_ms')} (inf {pm(r, 'yolo_inference_ms')}, decode+other "
                  f"{pm(r, 'yolo_decode_other_ms')})  tracking {pm(r, 'tracking_ms', '{:.2f}')}  "
                  f"fps {pm(r, 'fps_yolo_tracking')}  RSS {rss} MB")
        elif phase == "vis":
            print(f"  {r['video']:15s} camera vis {pm(r, 'vis_camera_ms')} write {pm(r, 'write_camera_ms')} "
                  f"({r['png_camera_kb_mean'] / 1024:.1f} MB)  birdseye vis {pm(r, 'vis_birdseye_ms')} "
                  f"write {pm(r, 'write_birdseye_ms')}  RSS {rss} MB")
        else:
            print(f"  {r['video']:15s} {r['variant']:26s} {pm(r, 'algo_ms', '{:.2f}')}  "
                  f"(momentum {pm(r, 'momentum_ms', '{:.2f}')}, maps {pm(r, 'heatmaps_ms', '{:.2f}')}, "
                  f"logic {pm(r, 'logic_ms', '{:.2f}')})  maps {r['maps_mb_mean']:.0f} MB  RSS {rss} MB")

    plots = run_dir / "plots"
    if phase == "detect":
        plot_detect(table, plots / "detect.png")
    elif phase == "vis":
        rows = [(f"{a} {b}", "-", f"{s}_{v}_ms") for v, b in (("camera", "kamera"), ("birdseye", "z góry"))
                for s, a in (("vis", "rysowanie"), ("write", "zapis PNG"))]
        plot_grouped(table, rows, plots / "vis.png", "E7 wizualizacja i zapis: jedna mapa", "ms na mapę")
    else:
        variants = [v for v in ALGO_VARIANTS if v in set(table["variant"])]
        rows = [(ALGO_LABELS[v], v, "algo_ms") for v in variants]
        plot_grouped(table, rows, plots / "algo.png", "E7 algorytmy (bez detekcji, wizualizacji, zapisu)",
                     "ms na klatkę (skala log)", log=True)


def orchestrate(args: argparse.Namespace) -> None:
    phases = args.phases.split(",")
    videos = [get_video(v) for v in args.videos.split(",")]
    variants = args.variants.split(",") if args.variants else list(ALGO_VARIANTS)
    unknown = set(variants) - set(ALGO_VARIANTS)
    assert not unknown, f"unknown variants {unknown}"
    if {"vis", "algo"} & set(phases):  # build missing caches before any measurement
        for v in videos:
            load_cache(args, v)

    tag = "_".join(phases) + (f"_f{args.max_frames}" if args.max_frames else "")
    run_dir = make_run_dir(EXPERIMENT, tag)
    write_run_header(run_dir, {**vars(args), "videos": [v.name for v in videos],
                               "video_paths": {v.name: v.path for v in videos},
                               "algo_variants": {k: {kk: str(vv) for kk, vv in ALGO_VARIANTS[k].items()}
                                                 for k in variants}}, args.device)
    print(f"run dir: {run_dir}", flush=True)
    jobs = [(p, v.name, var) for p in phases for v in videos for var in (variants if p == "algo" else ["-"])]
    t_run = time.perf_counter()
    n_total, done = len(jobs) * args.reps, 0
    for phase in phases:
        rows = []
        for _, video, variant in [j for j in jobs if j[0] == phase]:
            for rep in range(1, args.reps + 1):
                out = run_dir / phase / video / variant.replace("-", "default") / f"rep{rep}"
                out.mkdir(parents=True, exist_ok=True)
                subprocess.run(worker_cmd(args, phase, video, variant, rep, out), check=True)
                rows.append(run_row(read_json(out / "summary.json"), parse_time_l(out / "time_l.txt"), variant))
                pd.DataFrame(rows).to_csv(run_dir / f"e7_{phase}_runs.csv", index=False)  # incremental
                done += 1
                print(f"  [{done}/{n_total}] {phase} {video} {variant} rep{rep} done "
                      f"({(time.perf_counter() - t_run) / 60:.1f} min)", flush=True)
                if args.pause and done < n_total:
                    time.sleep(args.pause)
        table = aggregate(pd.DataFrame(rows))
        table.to_csv(run_dir / f"e7_{phase}_table.csv", index=False)
        report(phase, table, run_dir)
    write_json(run_dir / "summary.json", {"total_s": time.perf_counter() - t_run, "processes": n_total})
    print(f"\nrun dir: {run_dir}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--phases", default=",".join(PHASES))
    ap.add_argument("--videos", default=",".join(DEFAULT_VIDEOS), help=f"comma list of {sorted(VIDEOS)}")
    ap.add_argument("--variants", default=None, help=f"algo variants, default all: {list(ALGO_VARIANTS)}")
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--pause", type=float, default=5.0, help="seconds between processes (cool-down)")
    ap.add_argument("--max-frames", type=int, default=None)
    # detection / tracking (E1)
    ap.add_argument("--weights", default="yolo26n")
    ap.add_argument("--imgsz", type=int, default=1280)
    ap.add_argument("--conf", type=float, default=0.25)
    ap.add_argument("--iou", type=float, default=DEFAULT_IOU)
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--track-buffer", type=int, default=30)
    # maps (E2)
    ap.add_argument("--n", type=int, default=15)
    ap.add_argument("--static-px", type=float, default=10.0)
    ap.add_argument("--cluster-eps", type=float, default=120.0)
    # rendering (E4, E5)
    ap.add_argument("--cam-sigma", type=float, default=25.0)
    ap.add_argument("--cam-cmax", type=float, default=10.0)
    ap.add_argument("--bev-sigma-m", type=float, default=0.1)
    ap.add_argument("--bev-cmax", type=float, default=5.0)
    # worker (internal)
    ap.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--phase-one", help=argparse.SUPPRESS)
    ap.add_argument("--video", help=argparse.SUPPRESS)
    ap.add_argument("--variant", default="-", help=argparse.SUPPRESS)
    ap.add_argument("--rep", type=int, default=1, help=argparse.SUPPRESS)
    ap.add_argument("--out-dir", help=argparse.SUPPRESS)
    ap.add_argument("--keep", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args()
    if not args.worker:
        return orchestrate(args)
    video, out = get_video(args.video), Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    {"detect": worker_detect, "vis": worker_vis, "algo": worker_algo}[args.phase_one](args, video, out)


if __name__ == "__main__":
    main()
