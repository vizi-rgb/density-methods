"""E5: realism of speed in km/h (MomentumTracker.speed_km_per_h) on tracks.csv of a replay run.

lib (core/momentum/momentum.py): per update, raw = |world(history[0]) - world(current)| / (span /
fps) with history = up to N previous points of the track, then speed_km_h = median of the last N
raw values. Before 2026-12-03 span = len(history) (points, not frames): a track missing for k
frames (kept up to max_lost_frames) and found again got a span too short (NOTES §5). Since then
span = frame number difference.

This script recomputes both variants from tracks.csv ("speed_lib" = point span, the old lib;
"speed_fixed" = frame span, the current lib), checks which one matches speed_km_h of the run
(check_vs_points_span / check_vs_frame_span) and splits high speeds by cause: gap in the
window, bbox at the bottom frame edge (feet out of frame, point moves up the body), image y.

    cd experiments
    uv run --project ../lib python 05_e5_birdseye/speed.py results/05_e5_birdseye/<stamp>_views

Output: <run>/speed/{speed_points.csv, speed_summary.csv, speed_tracks.csv, plots/*.png}
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from common.videos import get_video  # noqa: E402
from core.helpers import DataSourceInfoReader  # noqa: E402

EDGE_PX = 5  # bbox bottom within this many px of the frame bottom = "at edge"
LIMITS = (20.0, 40.0)  # km/h: above a sprint pace / clearly impossible
WALK_RUN = (7.0,)  # km/h: per-track median above = running


def lib_speeds(t: pd.DataFrame, fps: float, n: int) -> pd.DataFrame:
    """Per point of one track (sorted by frame): lib speed, gap-corrected speed, window gap."""
    f = t["frame_idx"].to_numpy()
    x, y = t["world_x"].to_numpy(), t["world_y"].to_numpy()
    k = len(t)
    raw = np.full(k, np.nan)
    raw_fix = np.full(k, np.nan)
    span_pts = np.zeros(k, dtype=int)
    span_frames = np.zeros(k, dtype=int)
    for i in range(1, k):
        j = max(0, i - n)  # history[0]: deque maxlen n holds points i-n .. i-1
        cnt = i - j
        d = np.hypot(x[i] - x[j], y[i] - y[j])
        raw[i] = d / (cnt / fps) * 3.6
        raw_fix[i] = d / ((f[i] - f[j]) / fps) * 3.6
        span_pts[i], span_frames[i] = cnt, f[i] - f[j]
    med = pd.Series(raw).rolling(n, min_periods=1).median().to_numpy().copy()
    med_fix = pd.Series(raw_fix).rolling(n, min_periods=1).median().to_numpy().copy()
    med[0] = med_fix[0] = np.nan
    step = np.r_[np.nan, np.hypot(np.diff(x), np.diff(y)) / (np.diff(f) / fps) * 3.6]
    return pd.DataFrame({"speed_lib": med, "speed_fixed": med_fix, "raw_lib": raw, "raw_fixed": raw_fix,
                         "span_points": span_pts, "span_frames": span_frames, "step_km_h": step}, index=t.index)


def pct(mask: pd.Series) -> float:
    return 100.0 * float(mask.mean()) if len(mask) else float("nan")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_dir", type=Path)
    ap.add_argument("--config", default="views", help="replay subdir with tracks.csv")
    ap.add_argument("--n", type=int, default=15, help="momentum_buffer_size used in the run")
    args = ap.parse_args()
    out = args.run_dir / "speed"
    (out / "plots").mkdir(parents=True, exist_ok=True)

    points, summary, tracks = [], [], []
    for tracks_csv in sorted(args.run_dir.glob(f"*/{args.config}/tracks.csv")):
        name = tracks_csv.parents[1].name
        md = DataSourceInfoReader(get_video(name).path).read()
        fps, height = float(md.fps), md.height
        t = pd.read_csv(tracks_csv)
        t = t[t["track_id"] != 0].sort_values(["track_id", "frame_idx"])
        t = t.join(pd.concat([lib_speeds(g, fps, args.n) for _, g in t.groupby("track_id")]))
        t["video"] = name
        t["gap"] = t["span_frames"] > t["span_points"]
        t["at_edge"] = t["y2"] >= height - EDGE_PX
        t["img_y_rel"] = t["y2"] / height
        v = t[t["speed_km_h"].notna()].copy()
        check = float(np.nanmax(np.abs(v["speed_km_h"] - v["speed_lib"])))
        check_fix = float(np.nanmax(np.abs(v["speed_km_h"] - v["speed_fixed"])))

        tr = v.groupby("track_id").agg(n=("frame_idx", "size"), dur_s=("frame_idx", lambda s: (s.max() - s.min()) / fps),
                                       median_lib=("speed_km_h", "median"), median_fixed=("speed_fixed", "median"),
                                       p90_lib=("speed_km_h", lambda s: s.quantile(0.9)),
                                       max_lib=("speed_km_h", "max"), max_fixed=("speed_fixed", "max"),
                                       gap_pct=("gap", "mean"), edge_pct=("at_edge", "mean"))
        tr["video"] = name
        tracks.append(tr.reset_index())

        row = {"video": name, "fps": fps, "points": len(v), "check_vs_points_span": check, "check_vs_frame_span": check_fix}
        for col, tag in (("speed_km_h", "lib"), ("speed_fixed", "fixed")):
            q = v[col].quantile([0.5, 0.9, 0.99])
            row |= {f"{tag}_median": q[0.5], f"{tag}_p90": q[0.9], f"{tag}_p99": q[0.99], f"{tag}_max": v[col].max()}
            for lim in LIMITS:
                row[f"{tag}_gt{lim:g}_pct"] = pct(v[col] > lim)
        hi = v[v["speed_km_h"] > LIMITS[0]]
        row |= {"gap_pct_all": pct(v["gap"]), "gap_pct_of_gt20": pct(hi["gap"]),
                "edge_pct_all": pct(v["at_edge"]), "edge_pct_of_gt20": pct(hi["at_edge"]),
                "img_y_median_all": v["img_y_rel"].median(), "img_y_median_gt20": hi["img_y_rel"].median(),
                "step_p99": v["step_km_h"].quantile(0.99),
                "tracks": len(tr), "tracks_ge2s": int((tr["dur_s"] >= 2).sum()),
                "track_median_p50_ge2s": tr.loc[tr["dur_s"] >= 2, "median_fixed"].median(),
                "track_median_max_ge2s": tr.loc[tr["dur_s"] >= 2, "median_fixed"].max(),
                "tracks_running_ge2s": int(((tr["dur_s"] >= 2) & (tr["median_fixed"] > WALK_RUN[0])).sum())}
        summary.append(row)
        points.append(v)

        fig, axes = plt.subplots(1, 3, figsize=(16, 4.5))
        bins = np.arange(0, max(45, float(np.nanmax(v["speed_km_h"])) + 1), 1)
        axes[0].hist(v["speed_km_h"], bins=bins, alpha=0.6, label="lib")
        axes[0].hist(v["speed_fixed"], bins=bins, alpha=0.6, label="span in frames")
        axes[0].set(xlabel="speed [km/h]", ylabel="points", title=f"{name}: point speeds")
        axes[0].legend()
        tb = tr[tr["dur_s"] >= 2]
        axes[1].hist(tb["median_fixed"], bins=np.arange(0, 31, 1))
        axes[1].set(xlabel="track median speed [km/h]", ylabel="tracks", title="tracks >= 2 s")
        ybins = np.linspace(0, 1, 11)
        v["ybin"] = pd.cut(v["img_y_rel"], ybins)
        g = v.groupby("ybin", observed=True)["speed_km_h"]
        mids = [iv.mid for iv in g.median().index]
        axes[2].plot(mids, g.median().to_numpy(), "o-", label="median")
        axes[2].plot(mids, g.quantile(0.9).to_numpy(), "s-", label="p90")
        axes[2].set(xlabel="bbox bottom y / frame height (0 = top, far)", ylabel="speed [km/h]",
                    title="speed vs image position")
        axes[2].legend()
        fig.tight_layout()
        fig.savefig(out / "plots" / f"speed_{name}.png", dpi=110)
        plt.close(fig)
        print(f"  {name:15s} max |speed_km_h - recomputed|: point span {check:.2e}, frame span {check_fix:.2e}",
              flush=True)

    s = pd.DataFrame(summary)
    s.to_csv(out / "speed_summary.csv", index=False)
    pd.concat(tracks).to_csv(out / "speed_tracks.csv", index=False)
    pd.concat(points).drop(columns=["ybin"], errors="ignore").to_csv(out / "speed_points.csv", index=False)
    pd.set_option("display.width", 250)
    print(s.set_index("video").T.round(2).to_string())
    print(f"out: {out}")


if __name__ == "__main__":
    main()
