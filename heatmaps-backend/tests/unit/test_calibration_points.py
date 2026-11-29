import json

import numpy as np
from core.heatmap.visualizer.calibration_points_visualizer import (
    CalibrationPointsVisualizer,
)
from core.helpers.camera_info import CameraInfo
from core.helpers.data_source_info import DataSourceInfo

from app.config import Settings
from app.services.pipeline import _calibration_points_visualizer, resolve_output_dimensions
from app.services.storage import calibration_path, load_calibration, save_calibration

_MATRIX = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
_CAMERA = [[0, 0], [0, 100], [100, 100], [100, 0]]
_WORLD = [[0, 0], [0, 5], [5, 5], [5, 0]]


def _metadata() -> DataSourceInfo:
    return DataSourceInfo(width=1920, height=1080, fps=25, frames=10)


def test_load_calibration_reads_new_format(tmp_path) -> None:
    settings = Settings(data_dir=tmp_path)
    calibration_path(settings, "v").parent.mkdir(parents=True)
    save_calibration(settings, "v", _MATRIX, _CAMERA, _WORLD)

    assert load_calibration(settings, "v") == (_MATRIX, _WORLD)


def test_load_calibration_reads_legacy_matrix_only_file(tmp_path) -> None:
    settings = Settings(data_dir=tmp_path)
    path = calibration_path(settings, "v")
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(_MATRIX))

    assert load_calibration(settings, "v") == (_MATRIX, None)


def test_load_calibration_missing_is_none(tmp_path) -> None:
    assert load_calibration(Settings(data_dir=tmp_path), "nope") is None


def test_calibration_points_land_inside_output_frame_in_world_order() -> None:
    camera_info = CameraInfo()
    matrix = camera_info.get_transformation_matrix().tolist()
    settings = Settings(birdseye_display_scale=2)
    width, height = resolve_output_dimensions("world", _metadata(), matrix, settings)

    points = _calibration_points_visualizer(
        _metadata(), matrix, camera_info.real_world_pts.tolist(), settings
    ).points

    assert len(points) == 4
    for x, y in points:
        assert 0 <= x < width and 0 <= y < height
    # World (0,0)/(0,6)/(15,6)/(15,0): x and y grow with world x and y.
    p1, p2, p3, p4 = points
    assert p1[0] < p4[0] and p2[0] < p3[0]
    assert p1[1] < p2[1] and p4[1] < p3[1]


def test_visualizer_draws_points_without_mutating_input() -> None:
    image = np.zeros((100, 100, 3), dtype=np.uint8)
    out = CalibrationPointsVisualizer([(10, 10), (90, 90)]).draw(image)

    assert not image.any()
    assert out[10, 10].tolist() == [94, 197, 34]
    assert out[90, 90].tolist() == [94, 197, 34]
    # No connecting line between points.
    assert not out[50, 50].any()
