"""E0: infrastructure check (smoke test + compatibility test of the detection cache).

1. builds (or loads) the detection cache for (video, imgsz) with conf_min = 0.10,
2. compatibility test: offline (cache + conf filter + BoT-SORT offline) == model.track(),
3. replays one baseline config with all maps and writes the full run layout.

    cd experiments
    uv run --project ../lib python 00_e0_infra/run.py --video walking_people --max-frames 50
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common import compat, detection_cache  # noqa: E402
from common.frames import parse_frame_list  # noqa: E402
from common.replay import ReplayConfig, flat_summary, run_config  # noqa: E402
from common.runinfo import make_run_dir, write_json, write_run_header  # noqa: E402
from common.videos import VIDEOS, get_video  # noqa: E402

import pandas as pd  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--video", default="walking_people", choices=sorted(VIDEOS))
    ap.add_argument("--weights", default="yolo26n")
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--iou", type=float, default=detection_cache.DEFAULT_IOU)
    ap.add_argument("--conf", type=float, default=0.25)
    ap.add_argument("--track-buffer", type=int, default=30)
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--max-frames", type=int, default=None, help="smoke test: first N frames")
    ap.add_argument("--save-frames", default="every:25,last")
    ap.add_argument("--save-maps", default=None, help="comma list of map names, default all")
    ap.add_argument("--skip-compat", action="store_true")
    ap.add_argument("--rebuild-cache", action="store_true")
    args = ap.parse_args()

    video = get_video(args.video)
    tag = f"{video.name}_imgsz{args.imgsz}" + (f"_f{args.max_frames}" if args.max_frames else "")
    run_dir = make_run_dir("00_e0_infra", tag)
    write_run_header(run_dir, {**vars(args), "video_path": video.path, "homography": video.homography}, args.device)

    cache = detection_cache.build_or_load(
        video, args.weights, args.imgsz, args.iou, detection_cache.CONF_MIN, args.device, args.max_frames, args.rebuild_cache
    )
    print(f"cache: {cache.key} frames={cache.n_frames} dets={len(cache.boxes)} fps_yolo={cache.meta['timing']['fps_yolo']:.1f}")

    if not args.skip_compat:
        result = compat.check(cache, video, args.conf, args.track_buffer, args.device)
        write_json(run_dir / "compat.json", result)
        print(
            f"compat: passed={result['passed']} frames={result['frames_compared']}/{result['frames_in_cache']} "
            f"mismatches={result['mismatch_count']} max_box_diff={result['max_abs_box_diff']:.2e} "
            f"max_point_diff={result['max_abs_point_diff']:.2e}"
        )
        if not result["passed"]:
            print("  first mismatches:", result["mismatches"][:5])

    cfg = ReplayConfig(
        conf=args.conf,
        track_buffer=args.track_buffer,
        save_frames=parse_frame_list(args.save_frames, cache.n_frames),
        save_maps=args.save_maps.split(",") if args.save_maps else None,
    )
    label = f"imgsz{args.imgsz}_conf{args.conf}_tb{args.track_buffer}"
    summary = run_config(cache, video, cfg, run_dir / label, label=label)
    pd.DataFrame([flat_summary(summary)]).to_csv(run_dir / "metrics.csv", index=False)
    write_json(run_dir / "summary.json", summary)

    t = summary["tracks"]
    print(
        f"replay: {summary['frames']} fr in {summary['time']['replay_total_s']:.1f}s | "
        f"det/fr {summary['detections']['per_frame']['mean']:.1f} | tracks/fr {t['per_frame']['mean']:.1f} | "
        f"ids {t['unique_ids']} | <1s {t['shorter_than_1s']} | fps yolo {summary['fps']['yolo_only']:.1f} "
        f"ours {summary['fps']['ours_only'] or 0:.1f} est {summary['fps']['pipeline_estimate']:.1f}"
    )
    print(f"run dir: {run_dir}")


if __name__ == "__main__":
    main()
