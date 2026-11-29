import json

import cv2
import numpy as np
import pytest
from core.helpers.camera_info import CameraInfo
from core.helpers.homography_file import (
    compute_homography_matrix,
    load_homography_matrix,
    load_homography_points,
    save_homography_points,
)

_REF = CameraInfo()


def test_round_trip(tmp_path):
    path = tmp_path / "homography.json"
    save_homography_points(path, _REF.camera_pts, _REF.real_world_pts, image_size=(1920, 1080))

    data = json.loads(path.read_text())
    assert data["version"] == 1
    assert data["image_size"] == {"width": 1920, "height": 1080}

    camera, world = load_homography_points(path)
    np.testing.assert_allclose(camera, _REF.camera_pts)
    np.testing.assert_allclose(world, _REF.real_world_pts)


def test_matrix_maps_camera_to_world(tmp_path):
    path = tmp_path / "homography.json"
    save_homography_points(path, _REF.camera_pts, _REF.real_world_pts)

    matrix = load_homography_matrix(path)
    np.testing.assert_allclose(matrix, _REF.get_transformation_matrix(), rtol=1e-6)
    mapped = cv2.perspectiveTransform(_REF.camera_pts.reshape(-1, 1, 2), matrix).reshape(-1, 2)
    np.testing.assert_allclose(mapped, _REF.real_world_pts, atol=1e-3)


def test_frontend_style_file(tmp_path):
    path = tmp_path / "homography.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "image_size": None,
                "camera_points": _REF.camera_pts.tolist(),
                "real_world_points": _REF.real_world_pts.tolist(),
            }
        )
    )
    np.testing.assert_allclose(
        CameraInfo.from_json(path).get_transformation_matrix(),
        compute_homography_matrix(_REF.camera_pts, _REF.real_world_pts),
    )


@pytest.mark.parametrize(
    "content",
    [
        "not json",
        json.dumps([1, 2]),
        json.dumps({"camera_points": [[0, 0]] * 3, "real_world_points": [[0, 0]] * 4}),
        json.dumps({"camera_points": [["a", 0]] * 4, "real_world_points": [[0, 0]] * 4}),
        json.dumps({"camera_points": [[0, 0]] * 4}),
    ],
)
def test_invalid_file_raises(tmp_path, content):
    path = tmp_path / "homography.json"
    path.write_text(content)
    with pytest.raises(ValueError):
        load_homography_points(path)
