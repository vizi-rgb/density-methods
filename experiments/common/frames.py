"""Frame output: sequential video reader, YOLO plot (= raw.plot()), heatmap overlays, grids."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
import torch
from ultralytics.engine.results import Results

from core.heatmap import BirdsEyeViewVisualizer, HeatmapVisualizer, RoiVisualizer, TripwireVisualizer

from common.tracking import FrameTracks


def parse_frame_list(spec: str, n_frames: int, fps: float | None = None) -> list[int]:
    """'last' | '100,300,last' | 'every:50' (frames) | 'every_s:2' (seconds) + combos via ','."""
    out: set[int] = set()
    for part in filter(None, (s.strip() for s in spec.split(","))):
        if part == "last":
            out.add(n_frames - 1)
        elif part.startswith("every:"):
            step = int(part.split(":", 1)[1])
            out.update(range(step - 1, n_frames, step))
        elif part.startswith("every_s:"):
            assert fps, "every_s needs fps"
            step = max(1, round(float(part.split(":", 1)[1]) * fps))
            out.update(range(step - 1, n_frames, step))
        else:
            idx = int(part)
            if 0 <= idx < n_frames:
                out.add(idx)
    return sorted(out)


class SequentialFrameReader:
    """Reads only wanted frames; must be advanced frame by frame (no seeking)."""

    def __init__(self, path: Path, wanted: list[int]):
        self.cap = cv2.VideoCapture(str(path))
        if not self.cap.isOpened():
            raise RuntimeError(f"Cannot open {path}")
        self.wanted = set(wanted)
        self.last_wanted = max(wanted) if wanted else -1
        self.pos = 0

    def next(self) -> np.ndarray | None:
        """Advance one frame; returns the image if that frame index is wanted."""
        idx = self.pos
        self.pos += 1
        if idx > self.last_wanted:
            return None
        if idx in self.wanted:
            ok, img = self.cap.read()
            return img if ok else None
        self.cap.grab()
        return None

    def close(self) -> None:
        self.cap.release()


def yolo_plot(image: np.ndarray, tracks: FrameTracks, names: dict[int, str]) -> np.ndarray:
    """Exactly what `raw.plot()` draws for a tracked result (boxes, conf, track_id)."""
    res = Results(orig_img=image, path="", names=names, boxes=torch.as_tensor(tracks.data))
    return res.plot()


@dataclass
class VisParams:
    """Baseline = PLAN.md (sigma 25, fixed_max 3, alpha 0.5, JET)."""

    sigma: float = 25.0
    fixed_max: float = 3.0
    alpha: float = 0.5
    colormap: int = cv2.COLORMAP_JET


class MapRenderer:
    """One visualizer per (view/type) shape: HeatmapVisualizer caches its kernel peak per shape."""

    def __init__(self, vis: VisParams):
        self.vis = vis
        self._cache: dict[tuple[str, tuple[int, int]], object] = {}

    def _visualizer(self, view: str, shape: tuple[int, int]):
        key = (view, shape)
        if key not in self._cache:
            cls = BirdsEyeViewVisualizer if view == "birdseye" else HeatmapVisualizer
            self._cache[key] = cls(self.vis.fixed_max, self.vis.alpha, self.vis.sigma, self.vis.colormap)
        return self._cache[key]

    def render(self, name: str, heatmap: np.ndarray, image: np.ndarray | None, overlay=None) -> np.ndarray:
        view = name.split("/", 1)[0]
        vis = self._visualizer(view, heatmap.shape)
        img = vis.draw(heatmap, None if view == "birdseye" else image)
        if overlay is not None:
            kind, geom = overlay
            img = RoiVisualizer(geom).draw(img) if kind == "roi" else TripwireVisualizer(*geom).draw(img)
        return img


def map_dirname(name: str) -> str:
    return name.replace("/", "__").replace("->", "_to_")


def caption(img: np.ndarray, text: str, scale: float | None = None) -> np.ndarray:
    """Adds a black caption bar above the image."""
    h, w = img.shape[:2]
    scale = scale or max(0.6, w / 1600)
    thick = max(1, round(scale * 2))
    lines = text.split("\n")
    (_, th), _ = cv2.getTextSize("Ag", cv2.FONT_HERSHEY_SIMPLEX, scale, thick)
    bar_h = int(th * 1.8 * len(lines) + th)
    bar = np.zeros((bar_h, w, 3), dtype=np.uint8)
    for i, line in enumerate(lines):
        y = int(th * 1.4 + i * th * 1.8)
        cv2.putText(bar, line, (10, y), cv2.FONT_HERSHEY_SIMPLEX, scale, (255, 255, 255), thick, cv2.LINE_AA)
    return np.vstack([bar, img])


def grid(images: list[np.ndarray], labels: list[str], ncols: int | None = None, cell_width: int = 960) -> np.ndarray:
    """Variants side by side (same frame, N configs), each with its caption."""
    assert images and len(images) == len(labels)
    ncols = ncols or min(len(images), 3)
    cells = []
    for img, label in zip(images, labels):
        h, w = img.shape[:2]
        resized = cv2.resize(img, (cell_width, round(h * cell_width / w)), interpolation=cv2.INTER_AREA)
        cells.append(caption(resized, label, scale=0.7))
    cell_h = max(c.shape[0] for c in cells)
    cells = [np.vstack([c, np.zeros((cell_h - c.shape[0], cell_width, 3), np.uint8)]) for c in cells]
    while len(cells) % ncols:
        cells.append(np.zeros_like(cells[0]))
    rows = [np.hstack(cells[i : i + ncols]) for i in range(0, len(cells), ncols)]
    return np.vstack(rows)


def imwrite(path: Path, img: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(path), img):
        raise RuntimeError(f"Could not write {path}")


def compare_grid_from_dirs(
    config_dirs: list[Path], labels: list[str], rel_path: str, out_path: Path, ncols: int | None = None
) -> bool:
    """Builds compare/<...>.png from <config>/frames/<rel_path> of several configs."""
    images, used = [], []
    for d, label in zip(config_dirs, labels):
        p = d / "frames" / rel_path
        if p.exists():
            images.append(cv2.imread(str(p)))
            used.append(label)
    if not images:
        return False
    imwrite(out_path, grid(images, used, ncols))
    return True


def render_stats(hm: np.ndarray, sigma: float, fixed_max: float) -> dict[str, float]:
    """Colour-index stats (0-255) with the HeatmapVisualizer normalisation (blur / (c_max * line peak))."""
    vis = HeatmapVisualizer(fixed_max, 0.5, sigma)
    blurred = cv2.GaussianBlur(hm.astype(np.float32), (0, 0), sigmaX=sigma)
    peak = vis._get_peak_gaussian_kernel_value(blurred)
    norm = np.clip(blurred / (fixed_max * peak) * 255.0, 0, 255).astype(np.uint8)
    lit = norm > 0
    sat = norm == 255
    return {
        "lit_pct": 100 * lit.mean(),  # any colour above the bottom of the colormap
        "ge50pct_pct": 100 * (norm >= 128).mean(),  # upper half of the colormap (green-yellow-red)
        "saturated_pct": 100 * sat.mean(),  # 255 = top of colormap (dark red)
        "saturated_of_lit_pct": 100 * sat.sum() / lit.sum() if lit.any() else 0.0,
        "norm_p99_of_lit": float(np.percentile(norm[lit], 99)) if lit.any() else 0.0,
    }
