from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

_DEFAULT_COLOR = (94, 197, 34)
_OUTLINE_COLOR = (255, 255, 255)


class CalibrationPointsVisualizer:
    def __init__(
        self,
        points: list[tuple[int, int]],
        color: tuple[int, int, int] = _DEFAULT_COLOR,
        radius: int | None = None,
        thickness: int | None = None,
        font_scale: float | None = None,
    ) -> None:
        self.points = [(int(x), int(y)) for x, y in points]
        self.color = color
        self.radius = radius
        self.thickness = thickness
        self.font_scale = font_scale

    def draw(
        self,
        image: np.ndarray,
        save_path: str | Path | None = None,
    ) -> np.ndarray:
        overlay = image.copy()
        height, width = overlay.shape[:2]
        font = cv2.FONT_HERSHEY_SIMPLEX
        unit = max(min(width, height) / 1080, 0.5)
        radius = self.radius if self.radius is not None else round(12 * unit)
        thickness = self.thickness if self.thickness is not None else max(round(3 * unit), 1)
        font_scale = self.font_scale if self.font_scale is not None else 1.2 * unit

        for i, (x, y) in enumerate(self.points):
            cv2.circle(overlay, (x, y), radius, self.color, -1, cv2.LINE_AA)
            cv2.circle(overlay, (x, y), radius, _OUTLINE_COLOR, thickness, cv2.LINE_AA)

            label = str(i + 1)
            (text_w, text_h), _ = cv2.getTextSize(label, font, font_scale, thickness)
            text_x = x + radius + 4
            if text_x + text_w > width:
                text_x = x - radius - 4 - text_w
            text_y = y - radius - 4
            if text_y - text_h < 0:
                text_y = y + radius + 4 + text_h
            cv2.putText(
                overlay, label, (text_x, text_y), font, font_scale,
                _OUTLINE_COLOR, thickness + 2, cv2.LINE_AA,
            )
            cv2.putText(
                overlay, label, (text_x, text_y), font, font_scale,
                self.color, thickness, cv2.LINE_AA,
            )

        if save_path is not None:
            output_path = Path(save_path)
            if not cv2.imwrite(str(output_path), overlay):
                raise RuntimeError(f"Could not save overlay image to path: {output_path}")

        return overlay
