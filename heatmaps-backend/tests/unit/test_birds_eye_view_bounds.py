import numpy as np
from core.helpers.camera_info import CameraInfo
from core.helpers.data_source_info import DataSourceInfo
from core.helpers.homography_file import compute_homography_matrix
from core.heatmap.birdseye.birds_eye_view_heatmap_builder import (
    BirdsEyeViewHeatmapBuilder,
)
from core.momentum.camera_to_world_mapper import CameraToWorldMapper

from app.config import Settings
from app.services.pipeline import resolve_output_dimensions

# 4K camera whose top ~300px rows lie above the horizon — used to produce a
# 3840x38518 birds-eye grid (libx264 "invalid width x height").
_HORIZON_CAMERA = [[1132, 1160], [1840, 612], [2456, 640], [2632, 1316]]
_HORIZON_WORLD = [[0, 0], [14, 0], [14, 7], [0, 6]]


def _grid(matrix, width, height):
    return (
        BirdsEyeViewHeatmapBuilder()
        .with_width(width)
        .with_height(height)
        .with_camera_to_world_mapper(CameraToWorldMapper(matrix))
        .build()
    )


def test_horizon_in_frame_grid_fits_source_resolution():
    matrix = compute_homography_matrix(_HORIZON_CAMERA, _HORIZON_WORLD)
    grid = _grid(matrix, 3840, 2160)

    assert 2 <= grid.width <= 3840 and grid.width % 2 == 0
    assert 2 <= grid.height <= 2160 and grid.height % 2 == 0

    # The calibration quad itself must land inside the grid, not clamped onto an edge.
    for x, y in _HORIZON_WORLD:
        gx = (x - grid.offset[0]) * grid.scale
        gy = (y - grid.offset[1]) * grid.scale
        assert 0 < gx < grid.width - 1
        assert 0 < gy < grid.height - 1


def test_resolve_output_dimensions_is_encodable():
    matrix = compute_homography_matrix(_HORIZON_CAMERA, _HORIZON_WORLD)
    metadata = DataSourceInfo(height=2160, width=3840, frames=10, fps=25)
    width, height = resolve_output_dimensions("world", metadata, matrix.tolist(), Settings())
    assert width <= 3840 and height <= 2160
    assert width % 2 == 0 and height % 2 == 0


def test_reference_camera_grid_within_frame():
    grid = _grid(CameraInfo().get_transformation_matrix(), 1920, 1080)
    assert grid.width <= 1920 and grid.height <= 1080
    assert np.isfinite(grid.scale) and grid.scale > 0
