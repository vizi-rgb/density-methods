"""Heatmap pipeline replay: one MomentumTracker + every map type, camera and birds-eye.

Per-frame order as lib/main.py and heatmaps-backend pipeline: decay -> clamp -> momentum
update -> handle -> flush lost tracks (directional/speed only; roi/tripwire/cluster have no
flush). Map names: "<view>/<type>/<bucket>", e.g. "camera/directional/all",
"birdseye/speed/fast".
"""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np

from core.adapter.domain import Point
from core.heatmap import (
    ClusterBirdsEyeViewHeatmapBuilder,
    DirectionalBirdsEyeViewHeatmapBuilder,
    DirectionalHeatmapBuilder,
    RoiBirdsEyeViewHeatmapBuilder,
    RoiHeatmapBuilder,
    SpeedBirdsEyeViewHeatmapBuilder,
    SpeedHeatmapBuilder,
    TripwireBirdsEyeViewHeatmapBuilder,
    TripwireHeatmapBuilder,
)
from core.heatmap.clusters.cluster_heatmap_builder import ClusterHeatmapBuilder
from core.heatmap.speed.speed_filter import SpeedFilter
from core.helpers.data_source_info import DataSourceInfo
from core.helpers.homography_file import load_homography_matrix
from core.helpers.point import PointUtil
from core.momentum.camera_to_world_mapper import CameraToWorldMapper
from core.momentum.domain import TrackUpdate
from core.momentum.momentum import MomentumTracker

from common.videos import VideoSpec

DIRECTIONS = ("up", "down", "left", "right", "static", "all")
MOVING = ("up", "down", "left", "right")  # derived bucket "moving" = sum of these (not in lib)
REGION_BUCKETS = ("inside", "outside", "inside->outside", "outside->inside")
ALL_TYPES = ("directional", "speed", "cluster", "roi", "tripwire")
ALL_VIEWS = ("camera", "birdseye")


@dataclass
class MapParams:
    """Baseline values = PLAN.md 'Wartości bazowe' (system.tex)."""

    momentum_buffer_size: int = 15  # N
    max_lost_frames: int = 30  # L (= track_buffer)
    static_threshold: float = 5.0  # px over the N-frame window below which a track is "static"
    world_static_threshold: float = 0.05  # m, same for birds-eye (direction_label_world)
    half_life_time: float | None = None  # T½ [s], None = no decay
    speed_filters: tuple[tuple[str, float, float], ...] = (("slow", 0.0, 2.0), ("fast", 3.5, float("inf")))
    cluster_eps: float = 80.0  # px
    cluster_eps_meters: float = 1.0  # m
    cluster_sizes: tuple[str, ...] = ("2", "3")
    views: tuple[str, ...] = ALL_VIEWS
    types: tuple[str, ...] = ALL_TYPES

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["speed_filters"] = [[n, lo, None if hi == float("inf") else hi] for n, lo, hi in self.speed_filters]
        return d


@dataclass
class _Layer:
    view: str
    type: str
    heatmap: Any
    buckets: tuple[str, ...]
    flush: bool
    shape: tuple[int, int]
    overlay: tuple[str, Any] | None = None  # ("roi", polygon) | ("tripwire", (p1, p2))


@dataclass
class StepTiming:
    momentum_ms: float = 0.0
    heatmaps_ms: float = 0.0


@dataclass
class HeatmapSuite:
    metadata: DataSourceInfo
    video: VideoSpec
    params: MapParams = field(default_factory=MapParams)

    def __post_init__(self) -> None:
        md, p = self.metadata, self.params
        assert md.fps, f"fps unknown for {self.video.path}"
        self.mapper = CameraToWorldMapper(load_homography_matrix(self.video.homography))
        self.momentum = MomentumTracker(
            md.fps,
            p.momentum_buffer_size,
            p.max_lost_frames,
            self.mapper,
            static_threshold=p.static_threshold,
            world_static_threshold=p.world_static_threshold,
        )
        self.layers: list[_Layer] = []
        for view in p.views:
            for kind in p.types:
                layer = self._build(view, kind)
                if layer is not None:
                    self.layers.append(layer)

    # -- construction ------------------------------------------------------------------
    def _base(self, builder, view: str):
        md, p = self.metadata, self.params
        b = (
            builder.with_height(md.height)
            .with_width(md.width)
            .with_frames(md.frames)
            .with_fps(md.fps)
            .with_momentum_buffer_size(p.momentum_buffer_size)
            .with_max_lost_frames(p.max_lost_frames)
        )
        if view == "birdseye":
            b = b.with_camera_to_world_mapper(self.mapper)
        if p.half_life_time is not None:
            b = b.with_half_life_time(p.half_life_time)
        return b

    def _speed_filters(self) -> list[SpeedFilter]:
        return [
            SpeedFilter(name=n, min_speed=lo, max_speed=hi, get_speed_function=lambda u: u.speed_km_per_h)
            for n, lo, hi in self.params.speed_filters
        ]

    def _build(self, view: str, kind: str) -> _Layer | None:
        bev = view == "birdseye"
        p, v = self.params, self.video
        if kind == "directional":
            hm = self._base(DirectionalBirdsEyeViewHeatmapBuilder() if bev else DirectionalHeatmapBuilder(), view).build()
            return self._layer(view, kind, hm, DIRECTIONS, flush=True)
        if kind == "speed":
            b = self._base(SpeedBirdsEyeViewHeatmapBuilder() if bev else SpeedHeatmapBuilder(), view)
            for f in self._speed_filters():
                b = b.with_speed_filter(f)
            return self._layer(view, kind, b.build(), tuple(n for n, _, _ in p.speed_filters), flush=True)
        if kind == "cluster":
            if bev:
                b = self._base(ClusterBirdsEyeViewHeatmapBuilder(), view).with_cluster_eps_meters(p.cluster_eps_meters)
            else:
                b = self._base(ClusterHeatmapBuilder(), view).with_cluster_eps(p.cluster_eps)
            return self._layer(view, kind, b.build(), p.cluster_sizes, flush=False)
        if kind == "roi":
            if v.polygon is None:
                return None
            b = self._base(RoiBirdsEyeViewHeatmapBuilder() if bev else RoiHeatmapBuilder(), view).with_polygon(v.polygon)
            hm = b.build()
            return self._layer(view, kind, hm, REGION_BUCKETS, flush=False, overlay=("roi", hm.get_polygon()))
        if kind == "tripwire":
            if v.tripwire is None:
                return None
            b = self._base(TripwireBirdsEyeViewHeatmapBuilder() if bev else TripwireHeatmapBuilder(), view)
            hm = b.with_tripwire(*v.tripwire).build()
            return self._layer(view, kind, hm, REGION_BUCKETS, flush=False, overlay=("tripwire", hm.get_tripwire()))
        raise ValueError(f"Unknown map type {kind!r}")

    def _layer(self, view, kind, hm, buckets, flush, overlay=None) -> _Layer:
        if view == "birdseye":
            shape = (hm.height, hm.width)
        else:
            shape = (self.metadata.height, self.metadata.width)
        return _Layer(view, kind, hm, tuple(buckets), flush, shape, overlay)

    # -- per frame ---------------------------------------------------------------------
    def step(self, points: list[tuple[float, float, int]]) -> tuple[list[TrackUpdate], StepTiming]:
        md = self.metadata
        timing = StepTiming()

        t0 = time.perf_counter()
        for layer in self.layers:
            layer.heatmap.apply_decay()
        t1 = time.perf_counter()

        adapter_points = [Point(x, y, tid) for x, y, tid in points]
        clamped = PointUtil.clamp_points_to_heatmap_points(adapter_points, md.width, md.height)
        updates = self.momentum.update_batch([pt.track_id for pt in adapter_points], clamped)
        t2 = time.perf_counter()

        for layer in self.layers:
            layer.heatmap.handle(updates)
        t3 = time.perf_counter()

        lost = self.momentum.flush_lost_tracks_buffers({pt.track_id for pt in adapter_points})
        t4 = time.perf_counter()

        if lost:
            for layer in self.layers:
                if layer.flush:
                    layer.heatmap.execute_track_update_batch(lost)
        t5 = time.perf_counter()

        timing.momentum_ms = ((t2 - t1) + (t4 - t3)) * 1000
        timing.heatmaps_ms = ((t1 - t0) + (t3 - t2) + (t5 - t4)) * 1000
        return updates, timing

    def maps(self) -> dict[str, np.ndarray]:
        out: dict[str, np.ndarray] = {}
        for layer in self.layers:
            buckets = layer.heatmap.get_heatmap()
            for bucket in layer.buckets:
                arr = buckets.get(bucket)
                out[f"{layer.view}/{layer.type}/{bucket}"] = (
                    arr if arr is not None else np.zeros(layer.shape, dtype=np.float32)
                )
            if layer.type == "directional":
                prefix = f"{layer.view}/{layer.type}"
                out[f"{prefix}/moving"] = sum(out[f"{prefix}/{b}"] for b in MOVING)
        return out

    def overlay_for(self, map_name: str) -> tuple[str, Any] | None:
        view, kind, _ = map_name.split("/", 2)
        for layer in self.layers:
            if layer.view == view and layer.type == kind:
                return layer.overlay
        return None

    def map_names(self) -> list[str]:
        names = []
        for l in self.layers:
            names += [f"{l.view}/{l.type}/{b}" for b in l.buckets]
            if l.type == "directional":
                names.append(f"{l.view}/{l.type}/moving")
        return names

    def grid_shapes(self) -> dict[str, tuple[int, int]]:
        return {f"{l.view}/{l.type}": l.shape for l in self.layers}


def birdseye_scale(suite: HeatmapSuite) -> float:
    """Grid px per metre of the birds-eye layers (same geometry for every type)."""
    for layer in suite.layers:
        if layer.view != "birdseye":
            continue
        for obj in (layer.heatmap, getattr(layer.heatmap, "_inner", None)):
            if obj is not None and hasattr(obj, "scale"):
                return float(obj.scale)
    raise RuntimeError("no birds-eye layer with a scale")


def map_stats(maps: dict[str, np.ndarray]) -> dict[str, float]:
    """Mass, max and % non-zero pixels per raw map (before blur / colormap)."""
    stats: dict[str, float] = {}
    for name, arr in maps.items():
        stats[f"{name}:sum"] = float(arr.sum(dtype=np.float64))
        stats[f"{name}:max"] = float(arr.max()) if arr.size else 0.0
        stats[f"{name}:nz_pct"] = 100.0 * np.count_nonzero(arr) / arr.size if arr.size else 0.0
    return stats
