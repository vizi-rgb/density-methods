"""E5: homography calibration points drawn on a camera frame (figure for sec:eksp-nagrania).

For each recording: the quadrilateral spanned by the four `camera_points` of
`<recording>/homography.json`, vertices numbered 1..4 in file order and labelled
with their `real_world_points` in meters (project frame: (0; 0) = top-left corner
of the calibration area, x to the right, y down; for PW the EPSG:2180 axes were
swapped by the author when entering the points, so x/y match this frame).

    cd experiments
    uv run --project ../lib python 05_e5_birdseye/calibration.py              # all PW
    uv run --project ../lib python 05_e5_birdseye/calibration.py --frame 300 --videos sk_golski

If `<recording>/geoportal.png` exists (Geoportal screenshot, north up, the
calibration quadrilateral measured as a red polygon), its red polygon corners are
detected, matched to `real_world_points` by the best similarity transform
(rotation + scale + shift, no reflection; works because the project frame equals
north-up map axes: x east, y south) and numbered 1..4 like on the camera frame.
The map is cropped to 16:9 around the polygon and put next to the camera frame.

Output: results/05_e5_birdseye/<stamp>_calibration/
  <video>.png                  frame + quadrilateral + labelled vertices
  <video>_raw.png              the same frame without overlay
  <video>_geoportal.png        Geoportal crop with numbered vertices
  <video>_geoportal_raw.png    the same crop without numbers
  <video>_pair.png             camera frame | Geoportal crop, same height
  points.csv                   1 row = 1 vertex (camera x/y, world x/y, Geoportal x/y)
  geoportal_fit.csv            per video: m/px of the map, RMS fit residual [m]
"""

import itertools

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from common.runinfo import make_run_dir, write_json, write_run_header  # noqa: E402
from common.videos import get_video  # noqa: E402
from core.helpers.homography_file import load_homography_points  # noqa: E402
from core.heatmap.visualizer.calibration_points_visualizer import CalibrationPointsVisualizer  # noqa: E402

PW_VIDEOS = ["sk_fizyka", "gm_fontanna", "sk_golski"]

# Same green as CalibrationPointsVisualizer / frontend PerspectiveCalibrator (#22c55e), BGR.
COLOR = (94, 197, 34)
OUTLINE = (255, 255, 255)
FONT = cv2.FONT_HERSHEY_SIMPLEX


def fmt_num(v: float) -> str:
    """Polish decimal comma, no trailing zeros: 8.2 -> '8,2', 14.0 -> '14'."""
    return f"{v:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def read_frame(path: Path, idx: int) -> np.ndarray:
    cap = cv2.VideoCapture(str(path))
    cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
    ok, frame = cap.read()
    cap.release()
    if not ok:
        raise RuntimeError(f"Could not read frame {idx} of {path}")
    return frame


def put_label(img, text, org, scale, thickness, pad, box_alpha=0.65):
    """Text on a semi-transparent dark box, readable on grass, trees and asphalt."""
    (tw, th), base = cv2.getTextSize(text, FONT, scale, thickness)
    x, y = org
    x0, y0, x1, y1 = x - pad, y - th - pad, x + tw + pad, y + base + pad
    h, w = img.shape[:2]
    x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, w), min(y1, h)
    roi = img[y0:y1, x0:x1]
    img[y0:y1, x0:x1] = (roi * (1 - box_alpha)).astype(np.uint8)
    cv2.putText(img, text, org, FONT, scale, COLOR, thickness, cv2.LINE_AA)


def draw_calibration(frame: np.ndarray, cam: np.ndarray, world: np.ndarray, fill_alpha: float) -> np.ndarray:
    h, w = frame.shape[:2]
    unit = max(min(w, h) / 1080, 0.5)
    radius = round(12 * unit)
    thickness = max(round(3 * unit), 1)
    scale = 1.2 * unit

    out = frame.copy()
    poly = np.round(cam).astype(np.int32).reshape(-1, 1, 2)
    if fill_alpha > 0:
        fill = out.copy()
        cv2.fillPoly(fill, [poly], COLOR)
        out = cv2.addWeighted(fill, fill_alpha, out, 1 - fill_alpha, 0)
    cv2.polylines(out, [poly], isClosed=True, color=OUTLINE, thickness=thickness + 2, lineType=cv2.LINE_AA)
    cv2.polylines(out, [poly], isClosed=True, color=COLOR, thickness=thickness, lineType=cv2.LINE_AA)

    for i, ((x, y), (wx, wy)) in enumerate(zip(np.round(cam).astype(int), world)):
        cv2.circle(out, (x, y), radius, COLOR, -1, cv2.LINE_AA)
        cv2.circle(out, (x, y), radius, OUTLINE, thickness, cv2.LINE_AA)

        label = f"{i + 1}: ({fmt_num(wx)}; {fmt_num(wy)}) m"
        (tw, th), _ = cv2.getTextSize(label, FONT, scale, thickness)
        # Up-right of the point, flipped back inside the frame at the edges
        # (same placement rule as CalibrationPointsVisualizer).
        pad = round(6 * unit)
        gap = radius + pad + 4
        tx = x + gap
        if tx + tw + pad > w:
            tx = x - gap - tw
        ty = y - gap
        if ty - th - pad < 0:
            ty = y + gap + th
        put_label(out, label, (int(tx), int(ty)), scale, thickness, pad)
    return out


def detect_red_polygon(img: np.ndarray) -> np.ndarray:
    """Corners (4, 2) of the red measurement polygon drawn by Geoportal.

    Red line pixels (labels split the lines into segments, the orange location
    marker is excluded by the green channel) -> convex hull -> 4-vertex polygon."""
    b, g, r = (img[..., i].astype(int) for i in range(3))
    mask = ((r > 170) & (g < 90) & (b < 90)).astype(np.uint8)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(mask)
    keep = [i for i in range(1, n) if stats[i, cv2.CC_STAT_AREA] >= 15]
    pts = np.column_stack(np.nonzero(np.isin(lab, keep)))[:, ::-1].astype(np.int32)
    hull = cv2.convexHull(pts)
    peri = cv2.arcLength(hull, True)
    for eps in np.linspace(0.005, 0.1, 60):
        approx = cv2.approxPolyDP(hull, eps * peri, True)
        if len(approx) == 4:
            return approx.reshape(4, 2).astype(np.float64)
    raise RuntimeError("Red polygon with 4 corners not found")


def match_to_world(corners: np.ndarray, world: np.ndarray) -> tuple[np.ndarray, float, float]:
    """Order map corners like `world` (best similarity fit over all permutations).

    Returns (ordered corners, m per px, RMS residual in meters)."""
    best = None
    for perm in itertools.permutations(range(4)):
        px = corners[list(perm)]
        m, _ = cv2.estimateAffinePartial2D(world.astype(np.float32), px.astype(np.float32), method=cv2.LMEDS)
        if m is None or np.linalg.det(m[:, :2]) <= 0:  # no reflection
            continue
        pred = world @ m[:, :2].T + m[:, 2]
        scale = float(np.sqrt(np.linalg.det(m[:, :2])))  # px per m
        rms_m = float(np.sqrt(((pred - px) ** 2).sum(1).mean())) / scale
        if best is None or rms_m < best[2]:
            best = (px, 1.0 / scale, rms_m)
    if best is None:
        raise RuntimeError("No orientation-preserving match")
    return best


def crop_16_9(img: np.ndarray, pts: np.ndarray, margin: float) -> tuple[np.ndarray, tuple[int, int]]:
    h, w = img.shape[:2]
    (x0, y0), (x1, y1) = pts.min(0), pts.max(0)
    cw = max(x1 - x0, (y1 - y0) * 16 / 9) * margin
    cw = min(cw, w, h * 16 / 9)
    ch = cw * 9 / 16
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    left = int(round(np.clip(cx - cw / 2, 0, w - cw)))
    top = int(round(np.clip(cy - ch / 2, 0, h - ch)))
    return img[top : top + int(round(ch)), left : left + int(round(cw))], (left, top)


def side_by_side(a: np.ndarray, b: np.ndarray, gap: int = 16) -> np.ndarray:
    """a scaled down to b's height (never upscale the map screenshot)."""
    h = b.shape[0]
    a = cv2.resize(a, (round(a.shape[1] * h / a.shape[0]), h), interpolation=cv2.INTER_AREA)
    sep = np.full((h, gap, 3), 255, np.uint8)
    return np.hstack([a, sep, b])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--videos", default=",".join(PW_VIDEOS))
    ap.add_argument("--frame", type=int, default=0, help="frame index to draw on")
    ap.add_argument("--fill-alpha", type=float, default=0.2, help="quadrilateral fill opacity, 0 = outline only")
    ap.add_argument("--crop-margin", type=float, default=1.8, help="Geoportal crop size / polygon bbox size")
    args = ap.parse_args()

    videos = [v.strip() for v in args.videos.split(",") if v.strip()]
    run_dir = make_run_dir("05_e5_birdseye", "calibration")
    write_run_header(run_dir, vars(args), device=None)

    rows, fits = [], []
    for name in videos:
        spec = get_video(name)
        cam, world = load_homography_points(spec.homography)
        frame = read_frame(spec.path, args.frame)
        overlay = draw_calibration(frame, cam, world, args.fill_alpha)
        cv2.imwrite(str(run_dir / f"{name}_raw.png"), frame)
        cv2.imwrite(str(run_dir / f"{name}.png"), overlay)
        geo_px = np.full((4, 2), np.nan)

        geo_path = spec.homography.parent / "geoportal.png"
        if geo_path.exists():
            geo = cv2.imread(str(geo_path))
            geo_px, m_per_px, rms_m = match_to_world(detect_red_polygon(geo), world.astype(np.float64))
            marked = CalibrationPointsVisualizer([tuple(p) for p in np.round(geo_px).astype(int)]).draw(geo)
            crop_raw, (left, top) = crop_16_9(geo, geo_px, args.crop_margin)
            crop = marked[top : top + crop_raw.shape[0], left : left + crop_raw.shape[1]]
            cv2.imwrite(str(run_dir / f"{name}_geoportal_raw.png"), crop_raw)
            cv2.imwrite(str(run_dir / f"{name}_geoportal.png"), crop)
            cv2.imwrite(str(run_dir / f"{name}_pair.png"), side_by_side(overlay, crop))
            fits.append(dict(video=name, geoportal=str(geo_path), m_per_px=m_per_px, rms_m=rms_m,
                             crop_left=left, crop_top=top, crop_w=crop_raw.shape[1], crop_h=crop_raw.shape[0]))
            print(f"{name}: Geoportal {m_per_px:.4f} m/px, fit RMS {rms_m:.2f} m, crop {crop_raw.shape[1]}x{crop_raw.shape[0]}")

        for i, ((cx, cy), (wx, wy), (gx, gy)) in enumerate(zip(cam, world, geo_px)):
            rows.append(dict(video=name, idx=i + 1, cam_x=float(cx), cam_y=float(cy), world_x_m=float(wx),
                             world_y_m=float(wy), geoportal_x=float(gx), geoportal_y=float(gy)))
        print(f"{name}: frame {args.frame}, {frame.shape[1]}x{frame.shape[0]}")

    pd.DataFrame(rows).to_csv(run_dir / "points.csv", index=False)
    if fits:
        pd.DataFrame(fits).to_csv(run_dir / "geoportal_fit.csv", index=False)
    write_json(run_dir / "summary.json", {"videos": videos, "frame": args.frame})
    print(f"run dir: {run_dir}")


if __name__ == "__main__":
    main()
