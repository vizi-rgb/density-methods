from __future__ import annotations

import dataclasses
from typing import List, Sequence, Tuple, TYPE_CHECKING

import numpy as np

from core.momentum.domain import TrackedPoint, TrackUpdate, WorldPoint

if TYPE_CHECKING:
    from core.heatmap.birdseye.birds_eye_view_heatmap_builder import BirdsEyeViewHeatmapBuilder

_BOUNDS_SAMPLES_X = 65
_BOUNDS_SAMPLES_Y = 37


class BirdsEyeViewHeatmap:
    """Shared geometry + world-to-grid projection base for the birds-eye-view heatmap
    types. Not a heatmap type on its own — it has no bucket state or handle()."""

    def __init__(self, builder: "BirdsEyeViewHeatmapBuilder"):
        self.camera_to_world_mapper = builder.camera_to_world_mapper
        self.granularity = builder.granularity

        min_corner, max_corner = self._visible_world_bounds(
            builder.width, builder.height, builder.horizon_margin
        )
        world_width = max(max_corner[0] - min_corner[0], 1e-6)
        world_height = max(max_corner[1] - min_corner[1], 1e-6)

        self.scale = min(builder.width / world_width, builder.height / world_height)
        self.offset = (min_corner[0], min_corner[1])
        self.width = 2 * max(int(world_width * self.scale / 2), 1)
        self.height = 2 * max(int(world_height * self.scale / 2), 1)

    def _visible_world_bounds(
        self, width: int, height: int, horizon_margin: float
    ) -> tuple[np.ndarray, np.ndarray]:
        M = np.asarray(self.camera_to_world_mapper.M, dtype=np.float64)
        xs, ys = np.meshgrid(
            np.linspace(0, width, _BOUNDS_SAMPLES_X),
            np.linspace(0, height, _BOUNDS_SAMPLES_Y),
        )
        pixels = np.stack([xs.ravel(), ys.ravel(), np.ones(xs.size)], axis=1)
        projected = pixels @ M.T
        w = projected[:, 2] * np.sign(np.array([width / 2, height, 1.0]) @ M[2])

        valid = w > 0
        if not valid.any():
            raise ValueError("Calibration maps the whole frame beyond the horizon.")
        valid &= w >= horizon_margin * w[valid].max()

        world = projected[valid, :2] / projected[valid, 2:3]
        return world.min(axis=0), world.max(axis=0)

    def _project_point(self, point: WorldPoint | None) -> TrackedPoint | None:
        if point is None:
            return None

        grid_x = round((point.x - self.offset[0]) * self.scale)
        grid_y = round((point.y - self.offset[1]) * self.scale)
        grid_x = min(max(grid_x, 0), self.width - 1)
        grid_y = min(max(grid_y, 0), self.height - 1)
        return TrackedPoint(grid_x, grid_y)

    def project_world_points(
        self, points: Sequence[tuple[float, float]]
    ) -> list[TrackedPoint]:
        return [self._project_point(WorldPoint(float(x), float(y))) for x, y in points]

    def _project_segments(
        self, segments: List[Tuple[WorldPoint, WorldPoint]]
    ) -> List[Tuple[TrackedPoint, TrackedPoint]]:
        return [(self._project_point(p1), self._project_point(p2)) for p1, p2 in segments]

    def _project_update(self, update: TrackUpdate) -> TrackUpdate:
        return dataclasses.replace(
            update,
            first_point=self._project_point(update.first_point_world),
            last_point=self._project_point(update.last_point_world),
            current_point=self._project_point(update.current_point_world),
            direction_label=update.direction_label_world,
            processed_segments=self._project_segments(update.processed_segments_world),
        )

    def _project_polygon(self, pixel_points: list[tuple[int, int]]) -> list[tuple[int, int]]:
        world_points = self.camera_to_world_mapper.map_batch(pixel_points)
        return [self._project_point(point) for point in world_points]
