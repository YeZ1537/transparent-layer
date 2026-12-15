"""Weighted least-squares recovery of one normal-blended transparent layer."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from .colors import RGB, clamp_byte, rgb_to_hex

Sample = tuple[RGB, RGB, float]


@dataclass(frozen=True)
class LayerSolution:
    rgb: RGB
    hex_color: str
    opacity: float          # 0..1, 1 = fully opaque
    transparency: int       # 0..100, 100 = fully transparent
    error: float            # weighted sum of squared channel errors


def _weighted_origin(rgb_samples: Sequence[tuple[RGB, float]]) -> RGB:
    total = sum(weight for _, weight in rgb_samples) or 1.0
    return tuple(
        clamp_byte(sum(rgb[channel] * weight for rgb, weight in rgb_samples) / total)
        for channel in range(3)
    )  # type: ignore[return-value]


def _fit_for_opacity(samples: Sequence[Sample], opacity: float) -> tuple[float, RGB]:
    """Optimal layer colour and weighted SSE for a fixed opacity."""
    total_weight = sum(weight for _, _, weight in samples)
    if opacity <= 1e-12:
        originals = [(original, weight) for original, _, weight in samples]
        color = _weighted_origin(originals)
        error = sum(
            weight
            * sum((composite[c] - original[c]) ** 2 for c in range(3))
            for original, composite, weight in samples
        )
        return error, color

    numerators = [0.0, 0.0, 0.0]
    for original, composite, weight in samples:
        for channel in range(3):
            numerators[channel] += weight * (
                composite[channel] - (1.0 - opacity) * original[channel]
            )
    denominator = opacity * total_weight
    color = tuple(
        clamp_byte(value / denominator) for value in numerators
    )  # type: ignore[assignment]

    error = 0.0
    for original, composite, weight in samples:
        for channel in range(3):
            predicted = opacity * color[channel] + (1.0 - opacity) * original[channel]
            error += weight * (composite[channel] - predicted) ** 2
    return error, color


def _exact_single_sample(original: RGB, composite: RGB) -> tuple[float, RGB]:
    """One pair is underdetermined; choose the most transparent exact fit."""
    if original == composite:
        return 0.0, original

    minimum_opacity = 0.0
    for old, new in zip(original, composite):
        if new > old:
            minimum_opacity = max(minimum_opacity, (new - old) / max(1, 255 - old))
        elif new < old:
            minimum_opacity = max(minimum_opacity, (old - new) / max(1, old))
    minimum_opacity = min(1.0, max(1e-9, minimum_opacity))
    color = tuple(
        clamp_byte((new - (1.0 - minimum_opacity) * old) / minimum_opacity)
        for old, new in zip(original, composite)
    )
    return minimum_opacity, color  # type: ignore[return-value]


def solve_layer(samples: Sequence[Sample]) -> LayerSolution | None:
    samples = [
        (tuple(map(int, original)), tuple(map(int, composite)), float(weight))
        for original, composite, weight in samples
        if weight > 0
    ]
    if not samples:
        return None

    if len(samples) == 1:
        original, composite, _ = samples[0]
        opacity, color = _exact_single_sample(original, composite)
        error = sum(
            (opacity * color[c] + (1.0 - opacity) * original[c] - composite[c]) ** 2
            for c in range(3)
        )
    else:
        best_opacity = 0.0
        best_error = float("inf")
        best_color: RGB = (0, 0, 0)

        # A fine global scan is cheap (the number of colour groups is small)
        # and avoids the clipping-related local minima of the closed form.
        steps = 1000
        for index in range(steps + 1):
            opacity = index / steps
            error, color = _fit_for_opacity(samples, opacity)
            if error < best_error - 1e-9:
                best_error, best_opacity, best_color = error, opacity, color

        # Golden-section refinement around the best grid point.
        low = max(0.0, best_opacity - 1.0 / steps)
        high = min(1.0, best_opacity + 1.0 / steps)
        ratio = (5**0.5 - 1) / 2
        c = high - ratio * (high - low)
        d = low + ratio * (high - low)
        err_c, color_c = _fit_for_opacity(samples, c)
        err_d, color_d = _fit_for_opacity(samples, d)
        for _ in range(60):
            if err_c < err_d:
                high, d, err_d, color_d = d, c, err_c, color_c
                c = high - ratio * (high - low)
                err_c, color_c = _fit_for_opacity(samples, c)
            else:
                low, c, err_c, color_c = c, d, err_d, color_d
                d = low + ratio * (high - low)
                err_d, color_d = _fit_for_opacity(samples, d)
        opacity = (low + high) / 2.0
        error, color = _fit_for_opacity(samples, opacity)
        if error <= best_error:
            best_opacity, best_color, best_error = opacity, color, error
        else:
            opacity, color = best_opacity, best_color

    transparency = int(round((1.0 - opacity) * 100.0))
    transparency = max(0, min(100, transparency))
    color = tuple(clamp_byte(channel) for channel in color)  # type: ignore[assignment]
    return LayerSolution(
        rgb=color,
        hex_color=rgb_to_hex(color),
        opacity=opacity,
        transparency=transparency,
        error=error,
    )
