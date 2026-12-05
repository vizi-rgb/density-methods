import json
from os import PathLike
from pathlib import Path

import cv2
import numpy as np

POINT_COUNT = 4
FILE_VERSION = 1


def _parse_points(value, field: str) -> np.ndarray:
    try:
        pts = np.asarray(value, dtype=np.float32)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field!r} must be a list of [x, y] number pairs") from exc
    if pts.shape != (POINT_COUNT, 2):
        raise ValueError(
            f"{field!r} must contain exactly {POINT_COUNT} [x, y] points, got shape {pts.shape}"
        )
    if not np.all(np.isfinite(pts)):
        raise ValueError(f"{field!r} contains non-finite values")
    return pts


def load_homography_points(path: str | PathLike) -> tuple[np.ndarray, np.ndarray]:
    try:
        data = json.loads(Path(path).read_text())
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path} is not valid JSON") from exc
    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a JSON object")
    camera_pts = _parse_points(data.get("camera_points"), "camera_points")
    real_world_pts = _parse_points(data.get("real_world_points"), "real_world_points")
    return camera_pts, real_world_pts


def save_homography_points(
    path: str | PathLike,
    camera_pts,
    real_world_pts,
    image_size: tuple[int, int] | None = None,
) -> None:
    camera = _parse_points(camera_pts, "camera_points")
    real_world = _parse_points(real_world_pts, "real_world_points")
    data = {
        "version": FILE_VERSION,
        "image_size": (
            {"width": int(image_size[0]), "height": int(image_size[1])} if image_size else None
        ),
        "camera_points": camera.tolist(),
        "real_world_points": real_world.tolist(),
    }
    Path(path).write_text(json.dumps(data, indent=2))


def compute_homography_matrix(camera_pts, real_world_pts) -> np.ndarray:
    return cv2.getPerspectiveTransform(
        _parse_points(camera_pts, "camera_points"),
        _parse_points(real_world_pts, "real_world_points"),
    )


def load_homography_matrix(path: str | PathLike) -> np.ndarray:
    return compute_homography_matrix(*load_homography_points(path))
