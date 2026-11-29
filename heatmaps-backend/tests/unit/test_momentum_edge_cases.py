import numpy as np

from core.momentum.camera_to_world_mapper import CameraToWorldMapper
from core.momentum.domain import TrackedPoint
from core.momentum.momentum import MomentumTracker


def test_map_batch_empty_returns_empty_list():
    mapper = CameraToWorldMapper(np.eye(3, dtype=np.float32))
    assert mapper.map_batch([]) == []


def test_update_batch_empty_frame_with_mapper():
    mapper = CameraToWorldMapper(np.eye(3, dtype=np.float32))
    tracker = MomentumTracker(fps=20, momentum_buffer_size=15, max_lost_frames=30, camera_world_mapper=mapper)
    assert tracker.update_batch([], []) == []
    assert tracker.flush_lost_tracks_buffers(set()) == []


def test_untracked_id_zero_is_never_flushed_as_lost():
    # Tracker returned no confirmed tracks -> adapter yields points with track_id 0.
    tracker = MomentumTracker(fps=20, momentum_buffer_size=15, max_lost_frames=2)
    tracker.update_batch([0], [TrackedPoint(1, 1)])
    tracker.flush_lost_tracks_buffers({0})
    for _ in range(5):
        tracker.update_batch([], [])
        assert tracker.flush_lost_tracks_buffers(set()) == []
