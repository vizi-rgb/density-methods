"""Registry of recordings used in experiments (see PLAN.md, section Nagrania)."""

from dataclasses import dataclass
from pathlib import Path

from common.paths import EXPERIMENTS_DIR

Point = tuple[int, int]


@dataclass(frozen=True)
class VideoSpec:
    name: str
    path: Path
    homography: Path
    polygon: list[Point] | None = None  # ROI (camera pixels)
    tripwire: tuple[Point, Point, Point] | None = None  # (p1, p2, inside_point)


def _spec(name: str, file: str, **kwargs) -> VideoSpec:
    folder = EXPERIMENTS_DIR / name
    return VideoSpec(name=name, path=folder / file, homography=folder / "homography.json", **kwargs)


VIDEOS: dict[str, VideoSpec] = {
    spec.name: spec
    for spec in [
        _spec(
            "walking_people",
            "walking_people.mp4",
            # ROI / tripwire as in lib/main.py
            polygon=[(250, 400), (250, 700), (600, 700), (600, 400)],
            tripwire=((412, 370), (1350, 400), (750, 750)),
        ),
        _spec("sk_fizyka", "sk_fizyka_426.mp4"),
        _spec("gm_fontanna", "gm_fontanna_426.mp4"),
        _spec("sk_golski", "sk_golski_426.mp4"),
    ]
}


def get_video(name: str) -> VideoSpec:
    if name not in VIDEOS:
        raise KeyError(f"Unknown video {name!r}; known: {sorted(VIDEOS)}")
    spec = VIDEOS[name]
    if not spec.path.exists():
        raise FileNotFoundError(spec.path)
    return spec
