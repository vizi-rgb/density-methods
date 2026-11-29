"""Build one detection cache in a fresh process (clean peak RSS / timings per cache).

    uv run --project ../lib python common/build_cache.py --video gm_fontanna --imgsz 1920
"""

import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common import detection_cache  # noqa: E402
from common.videos import VideoSpec, get_video  # noqa: E402


def ensure_cache_subprocess(
    video: VideoSpec, weights: str, imgsz: int, iou: float, device: str, max_frames: int | None
) -> detection_cache.DetectionCache:
    """Loads the cache, building it first in a separate process if missing."""
    key = detection_cache.cache_key(video.name, weights, imgsz, detection_cache.CONF_MIN, iou, max_frames)
    cache = detection_cache.load(key)
    if cache is not None:
        return cache
    cmd = [sys.executable, str(Path(__file__).resolve()), "--video", video.name, "--weights", weights,
           "--imgsz", str(imgsz), "--iou", str(iou), "--device", device]
    if max_frames is not None:
        cmd += ["--max-frames", str(max_frames)]
    subprocess.run(cmd, check=True)
    cache = detection_cache.load(key)
    assert cache is not None, f"cache {key} not built"
    return cache


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--weights", default="yolo26n")
    ap.add_argument("--imgsz", type=int, required=True)
    ap.add_argument("--iou", type=float, default=detection_cache.DEFAULT_IOU)
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--max-frames", type=int, default=None)
    ap.add_argument("--rebuild", action="store_true")
    a = ap.parse_args()
    c = detection_cache.build_or_load(
        get_video(a.video), a.weights, a.imgsz, a.iou, detection_cache.CONF_MIN, a.device, a.max_frames, a.rebuild
    )
    t, m = c.meta["timing"], c.meta["memory"]
    print(f"cache {c.key}: {c.n_frames} fr, fps_yolo {t['fps_yolo']:.1f}, wall {t['total_s']:.0f}s, peak RSS {m['peak_rss_mb']:.0f} MB", flush=True)


if __name__ == "__main__":
    main()
