from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from .gcode import RasterSettings, _laser_power, _load_grid


@dataclass(frozen=True, slots=True)
class DepthModel:
    watts: float = 10.0
    spot_mm: float = 0.1
    coefficient: float = 0.005  # mm per J/mm^2 above threshold; uncalibrated default
    threshold_fluence: float = 2.0  # J/mm^2; uncalibrated default

    def validate(self) -> None:
        if self.watts <= 0 or self.spot_mm <= 0:
            raise ValueError("Laser power and spot size must be positive.")
        if self.coefficient < 0 or self.threshold_fluence < 0:
            raise ValueError("Depth coefficient and threshold must not be negative.")


@dataclass(frozen=True, slots=True)
class DepthMap:
    width_mm: float
    height_mm: float
    rows: list[list[float]]  # rows[0] is the top edge of the artwork
    max_depth_mm: float


def depth_map(
    image_source: str | Path | Image.Image,
    settings: RasterSettings,
    model: DepthModel,
    max_cells: int | None = None,
    solid: bool = False,
) -> DepthMap:
    settings.validate()
    model.validate()
    grayscale, width_pixels, height_pixels = _load_grid(image_source, settings)
    if max_cells is not None:
        scale = min(1.0, max_cells / max(width_pixels, height_pixels))
        if scale < 1.0:
            size = (max(1, round(width_pixels * scale)), max(1, round(height_pixels * scale)))
            grayscale = grayscale.resize(size, Image.Resampling.BOX)

    pixels = grayscale.load()
    width_cells, height_cells = grayscale.size
    feed_mm_per_second = settings.feed_rate / 60
    rows: list[list[float]] = []
    max_depth = 0.0
    for row in range(height_cells):
        values: list[float] = []
        for column in range(width_cells):
            power = _laser_power(pixels[column, row], settings)
            depth = 0.0
            if power > 0:
                watts = model.watts if solid else model.watts * power / settings.maximum_power
                fluence = watts / (feed_mm_per_second * model.spot_mm)
                depth = model.coefficient * max(0.0, fluence - model.threshold_fluence) * settings.passes
            depth = round(depth, 3)
            max_depth = max(max_depth, depth)
            values.append(depth)
        rows.append(values)
    return DepthMap(settings.width_mm, settings.height_mm, rows, max_depth)
