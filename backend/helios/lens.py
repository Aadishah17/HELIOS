"""Shadow inversion on a level ground plane. No image or EXIF enters this module."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from functools import cache
from itertools import combinations
from math import asin, atan2, cos, degrees, dist, radians, sin

import cv2
import numpy as np
import numpy.typing as npt

from .geo import in_area
from .models import LOCAL, Calibration, Candidate, LensInput, LensResult, Problem
from .solar import geometric_angles

type Matrix = npt.NDArray[np.float64]
# One second of Earth rotation is 0.00418°. Allow for orbital motion and rounding.
MAX_SKY_RATE = 0.0045
ANGLE_FLOOR = 0.02


@dataclass(frozen=True)
class Measurement:
    length: float
    bearing: float | None
    rms: float | None = None
    holdout: float | None = None


def circular(a: float, b: float) -> float:
    return abs((a - b + 180) % 360 - 180)


def check_spread(points: Matrix, minimum: float) -> None:
    diameter = float(np.linalg.norm(np.ptp(points, axis=0)))
    if (
        diameter < minimum
        or np.linalg.svd(points - points.mean(0), compute_uv=False)[1] < 0.04 * diameter
    ):
        raise Problem(
            "DEGENERATE_PLANE", "Spread the ground controls across a wider two-dimensional area."
        )
    if any(dist(a, b) < diameter * 0.01 for a, b in combinations(points, 2)):
        raise Problem("DUPLICATE_POINT", "Separate nearly coincident calibration points.")
    if len(points) == 4:
        for a, b, c in combinations(points, 3):
            if abs(np.linalg.det([b - a, c - a])) < 0.01 * diameter**2:
                raise Problem("COLLINEAR", "Use four corners with no three points on one line.")
    else:
        # A line plus one stray point cannot constrain a 2D projective frame.
        for i in range(len(points)):
            part = np.delete(points, i, axis=0)
            if np.linalg.svd(part - part.mean(0), compute_uv=False)[1] < 0.02 * diameter:
                raise Problem("COLLINEAR", "Move the control points away from a single line.")


def transform(matrix: Matrix, points: Matrix) -> Matrix:
    projected = np.column_stack((points, np.ones(len(points)))) @ matrix.T
    scale = projected[:, 2]
    if (
        not np.isfinite(projected).all()
        or np.any(scale * scale[0] <= 0)
        or min(abs(scale)) < 0.03 * max(abs(scale))
    ):
        raise Problem(
            "HORIZON", "Check corner order and mark all points on the same side of the horizon."
        )
    return np.asarray(projected[:, :2] / scale[:, None], dtype=np.float64)


def calibrate(cal: Calibration) -> Measurement:
    pixels = np.array([p.pixel for p in cal.controls], dtype=np.float64)
    ground = np.array([p.ground for p in cal.controls], dtype=np.float64)
    check_spread(pixels, 30)
    check_spread(ground, 0.1)
    if dist(cal.base, cal.tip) < 3 or (cal.top is not None and dist(cal.base, cal.top) < 3):
        raise Problem("SHORT_MARK", "Mark a distinct base, top and shadow tip.")
    objects = [cal.base, cal.tip]
    if cal.check:
        if any(
            dist(c.pixel, cal.check.pixel) < 3 or dist(c.ground, cal.check.ground) < 0.01
            for c in cal.controls
        ):
            raise Problem("REUSED_CHECK", "Use a separate measured ground point for verification.")
        objects.append(cal.check.pixel)
    hull = cv2.convexHull(pixels.astype(np.float32))
    for mark in objects:
        if cv2.pointPolygonTest(hull, mark, True) < -0.25 * np.linalg.norm(np.ptp(pixels, axis=0)):
            raise Problem(
                "OUTSIDE_MAT", "Place the ground controls around the object and the shadow."
            )
    try:
        # All controls contribute. No silent rejection of an annotated point.
        h, _ = cv2.findHomography(pixels, ground, method=0)
        if h is None or np.linalg.cond(h) > 1e10:
            raise Problem(
                "DEGENERATE_PLANE", "Check the spacing and clockwise order of the corners."
            )
        mapped = transform(np.asarray(h, dtype=np.float64), np.vstack((pixels, objects)))
        reverse = transform(np.linalg.inv(h), ground)
    except (np.linalg.LinAlgError, cv2.error) as exc:
        raise Problem("DEGENERATE_PLANE", "Calibrate again using all four corners.") from exc
    residual = np.linalg.norm(reverse - pixels, axis=1)
    rms = float(np.sqrt(np.mean(residual**2)))
    if rms > 3 or max(residual) > 6:
        raise Problem(
            "REPROJECTION",
            "Corner errors exceed 3 px RMS or 6 px individually. Check each correspondence.",
        )
    holdout = None
    if cal.check:
        holdout = dist(mapped[-1], cal.check.ground)
        if holdout > max(0.02, 0.02 * float(np.linalg.norm(np.ptp(ground, axis=0)))):
            raise Problem(
                "CHECK_FAILED",
                "The independent ground point failed. Check its position and measured coordinates.",
            )
    dx, dy = mapped[len(pixels) + 1] - mapped[len(pixels)]
    length = float(np.hypot(dx, dy))
    if not 0.02 <= length <= 1000:
        raise Problem("BAD_LENGTH", "Use a shadow between 2 cm and 1,000 m long.")
    bearing = (degrees(atan2(dx, dy)) + cal.north_deg) % 360 if cal.north_deg is not None else None
    return Measurement(length, bearing, rms, holdout)


def match_day(
    day: date,
    request: LensInput,
    measurement: Measurement,
    altitude: float,
    low: float,
    high: float,
) -> list[Candidate]:
    """Bound the Sun's spherical displacement before pruning. Keep whole matching seconds."""
    midnight = datetime.combine(day, time.min, LOCAL)
    bearing = measurement.bearing
    tolerance = request.bearing_tolerance_deg
    intervals: list[tuple[int, int]] = []

    @cache
    def sample(second: int) -> tuple[float, float, float]:
        az, h = geometric_angles(midnight + timedelta(seconds=second), request.location)
        direction = (az + 180) % 360
        return h, direction, circular(bearing, direction) if bearing is not None else 0.0

    def visit(start: int, end: int) -> None:
        mid = (start + end) // 2
        h, _, difference = sample(mid)
        radius = MAX_SKY_RATE * (end - mid)
        if h + radius < low or h - radius > high or h + radius <= 0:
            return
        swing = 0.0
        if bearing is not None and radius:
            # Near the zenith an arbitrarily small shift can reverse a bearing.
            swing = (
                180.0
                if abs(h) + radius >= 90
                else degrees(asin(min(1.0, sin(radians(radius)) / cos(radians(h)))))
            )
        if difference - swing > tolerance:
            return
        if (
            h - radius > 0
            and low <= h - radius
            and h + radius <= high
            and difference + swing <= tolerance
        ):
            if intervals and intervals[-1][1] + 1 == start:
                intervals[-1] = (intervals[-1][0], end)
            else:
                intervals.append((start, end))
        elif start < end:
            visit(start, mid)
            visit(mid + 1, end)

    def cost(second: int) -> float:
        h, _, difference = sample(second)
        return ((h - altitude) / max(ANGLE_FLOOR, (high - low) / 2)) ** 2 + (
            difference / tolerance
        ) ** 2

    visit(0, 86399)
    result = []
    for start, end in intervals:
        coarse = min([*range(start, end, 60), end], key=cost)
        best = min(range(max(start, coarse - 60), min(end, coarse + 60) + 1), key=cost)
        h, direction, difference = sample(best)
        result.append(
            Candidate(
                start=midnight + timedelta(seconds=start),
                end=midnight + timedelta(seconds=end),
                time=midnight + timedelta(seconds=best),
                shadow_bearing_deg=direction,
                elevation_deg=h,
                altitude_residual_deg=abs(h - altitude),
                bearing_residual_deg=difference if bearing is not None else None,
            )
        )
    sample.cache_clear()
    return result


def estimate(request: LensInput) -> LensResult:
    if request.calibration:
        measurement = calibrate(request.calibration)
    elif request.length_m is not None:
        measurement = Measurement(request.length_m, request.bearing_deg)
    else:
        raise Problem("MISSING_LENGTH", "Measure the ground length or calibrate the photograph.")
    height, length, tol = request.height_m, measurement.length, request.uncertainty_m
    altitude = degrees(atan2(height, length))
    low = min(altitude - ANGLE_FLOOR, degrees(atan2(max(0.0, height - tol), length + tol)))
    high = max(altitude + ANGLE_FLOOR, degrees(atan2(height + tol, max(0.0, length - tol))))
    candidates = []
    end = request.end_date or request.date
    for i in range(1 + (end - request.date).days):
        candidates.extend(
            match_day(request.date + timedelta(days=i), request, measurement, altitude, low, high)
        )
    notes = [
        "Level ground and a vertical object assumed. Length and height use the stated ± error, with a 0.02° angle floor."
    ]
    if measurement.bearing is None:
        notes.append("No true bearing supplied. Morning and afternoon can give the same length.")
    if altitude > 89:
        notes.append(
            "The Sun is almost overhead. A tiny error in the shadow tip can strongly change the bearing."
        )
    if request.calibration and measurement.holdout is None:
        notes.append("No independent ground check. Fitted corners alone cannot establish accuracy.")
    if not candidates:
        notes.append("No plausible match. Check the date, true north and measurements.")
    if len(candidates) > 1:
        notes.append("Several times fit. Choose a window to reconstruct.")
    if not in_area(request.location):
        notes.append("Outside the mapped area. Twin shows a reference neighbourhood.")
    return LensResult(
        altitude_deg=altitude,
        length_m=length,
        bearing_deg=measurement.bearing,
        reprojection_error_px=measurement.rms,
        check_error_m=measurement.holdout,
        candidates=candidates,
        in_area=in_area(request.location),
        explanation=" ".join(notes),
    )
