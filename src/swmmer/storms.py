"""Synthetic NRCS (SCS) design-storm hyetographs.

Distributes a total rainfall depth (e.g. the NOAA Atlas 14 24-hour point
estimate) into a rainfall time series using the standard SCS dimensionless
cumulative rainfall distributions, and writes it as a SWMM ``.dat`` rain file
(``Format=INTENSITY``).  It works offline: the caller looks up the depth and
passes it as a number.

NRCS rainfall-distribution type (NRCS TR-55, Appendix B):

* **Type II**: most of the continental US.
* **Type III**: Gulf of Mexico and Atlantic coastal areas, including the
  Florida peninsula, where tropical systems drop large 24-hour totals.

Florida-focused models should use **Type III**; the type is configurable.

The dimensionless cumulative fractions are the classic TP-149 / TR-55 24-hour
ordinates (Type II reaches 0.663 of the 24-hour depth by hour 12).  NEH-630's hour-12 value of 0.476 belongs to a
different published table.
"""

from __future__ import annotations

__lazy_modules__ = ["datetime", "numpy", "pathlib", "swmmer._paths"]

from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Literal

import numpy as np

from swmmer._paths import prepare_output_file

if TYPE_CHECKING:
    from numpy.typing import NDArray

StormType = Literal["II", "III"]

_MM_PER_IN = 25.4

# (hour, cumulative fraction Pt/P24); monotone, 0 at t=0, 1 at t=24h.
_SCS_24H: dict[str, list[tuple[float, float]]] = {
    "II": [
        (0.0, 0.000),
        (1.0, 0.011),
        (2.0, 0.022),
        (3.0, 0.035),
        (4.0, 0.048),
        (5.0, 0.063),
        (6.0, 0.080),
        (7.0, 0.099),
        (8.0, 0.120),
        (9.0, 0.147),
        (10.0, 0.181),
        (11.0, 0.235),
        (11.5, 0.283),
        (11.75, 0.357),
        (12.0, 0.663),
        (12.5, 0.735),
        (13.0, 0.772),
        (14.0, 0.820),
        (15.0, 0.854),
        (16.0, 0.880),
        (18.0, 0.921),
        (20.0, 0.952),
        (22.0, 0.977),
        (24.0, 1.000),
    ],
    "III": [
        (0.0, 0.000),
        (1.0, 0.010),
        (2.0, 0.020),
        (3.0, 0.031),
        (4.0, 0.043),
        (5.0, 0.057),
        (6.0, 0.072),
        (7.0, 0.089),
        (8.0, 0.115),
        (9.0, 0.148),
        (10.0, 0.189),
        (11.0, 0.250),
        (11.5, 0.298),
        (11.75, 0.339),
        (12.0, 0.500),
        (12.5, 0.702),
        (13.0, 0.751),
        (14.0, 0.811),
        (15.0, 0.849),
        (16.0, 0.886),
        (18.0, 0.927),
        (20.0, 0.957),
        (22.0, 0.980),
        (24.0, 1.000),
    ],
}


@dataclass(frozen=True)
class Hyetograph:
    """A rain-gage hyetograph: interval-start times and per-interval intensities.

    Attributes
    ----------
    times : list[datetime]
        Interval-start timestamps, length ``n + 1`` (the last marks the storm end).
    intensity : NDArray[np.float64]
        Rainfall intensity per interval in depth-unit/hour, length ``n + 1``; the
        last value is ``0.0`` so rainfall stops cleanly.
    gage : int
        Rain-gage id written to the ``.dat`` (default ``1``).
    rain_units : {"MM", "IN"}
        Depth unit of ``intensity`` (per hour).

    """

    times: list[datetime]
    intensity: NDArray[np.float64]
    gage: int = 1
    rain_units: Literal["IN", "MM"] = "MM"

    def raingage_props(self, filename: str | Path) -> dict[str, str]:
        """Return the ``raingages`` entry that reads the ``.dat`` from :func:`write_rain_dat`.

        Parameters
        ----------
        filename : str or Path
            Path of the written ``.dat`` file, relative to the working directory or
            absolute.  It is written as an absolute path, since SWMM reads a relative
            one from the ``.inp`` file's folder.

        Returns
        -------
        dict
            INTENSITY format, the interval of this hyetograph, FILE source, the
            file, the station id, and the rain units.

        Raises
        ------
        ValueError
            If the time step is not a whole number of minutes.

        """
        seconds = (self.times[1] - self.times[0]).total_seconds()
        if seconds % 60:
            msg = f"time step must be a whole number of minutes, got {seconds} s"
            raise ValueError(msg)
        minutes = int(seconds // 60)
        return {
            "format": "INTENSITY",
            "interval": f"{minutes // 60}:{minutes % 60:02d}",
            "source": "FILE",
            "filename": str(Path(filename).resolve()),
            "station_id": str(self.gage),
            "rain_units": self.rain_units,
        }


def _coerce_start(start: str | datetime | None) -> datetime:
    """Resolve the storm anchor: ``None`` -> 2000-01-01, ISO string, or datetime."""
    if start is None:
        return datetime(2000, 1, 1)  # noqa: DTZ001 - SWMM dates are naive/local
    if isinstance(start, datetime):
        return start
    try:
        return datetime.fromisoformat(start)
    except (ValueError, TypeError) as exc:
        msg = (
            f"start must be a datetime or ISO-8601 string (e.g. '2000-01-01 00:00'), got {start!r}"
        )
        raise ValueError(msg) from exc


def duration_hours(duration: str) -> float:
    """Parse an Atlas-14 duration label into hours.

    Parameters
    ----------
    duration : str
        Label such as ``"24-hr"``, ``"60-min"``, or ``"6-hr"``.

    Returns
    -------
    float
        The duration in hours.

    Raises
    ------
    ValueError
        If the label is unrecognized.

    """
    value, _, unit = duration.partition("-")
    try:
        hours = float(value)
    except ValueError:
        msg = f"Unrecognized duration label: {duration!r}"
        raise ValueError(msg) from None
    if unit.startswith("min"):
        return hours / 60.0
    if unit.startswith(("hr", "hour")):
        return hours
    if unit.startswith("day"):
        return hours * 24.0
    msg = f"Unrecognized duration label: {duration!r}"
    raise ValueError(msg)


def build_nrcs_hyetograph(
    total_depth_mm: float,
    *,
    storm_type: StormType = "II",
    duration: str = "24-hr",
    dt_min: int = 6,
    start: str | datetime | None = None,
    rain_dat_unit: Literal["IN", "MM"] = "MM",
) -> Hyetograph:
    """Distribute a total depth into an SCS design-storm hyetograph.

    The SCS Type II/III curves are defined over a 24-hour storm.  A shorter storm is
    the most intense part of that curve with its duration, rescaled to the total
    depth, so it nests in the 24-hour storm; a longer one stretches the curve.

    Parameters
    ----------
    total_depth_mm : float
        Total storm depth (mm), e.g. the Atlas-14 point estimate.
    storm_type : {"II", "III"}, default "II"
        SCS distribution: ``"II"`` (national) or ``"III"`` (coastal / Florida).
    duration : str, default "24-hr"
        Storm-duration label, such as ``"6-hr"``.
    dt_min : int, default 6
        Hyetograph time step (minutes); must divide the duration.
    start : str or datetime, optional
        Anchor for the series (ISO string or datetime); defaults to 2000-01-01.
    rain_dat_unit : {"MM", "IN"}, default "MM"
        Units for the returned intensities.

    Returns
    -------
    Hyetograph
        Interval-start times and INTENSITY (depth-unit/hour) per interval, with a
        trailing zero so rainfall stops cleanly.  The total depth is conserved.

    Raises
    ------
    ValueError
        If ``storm_type`` is invalid or ``dt_min`` does not divide the duration.

    """
    if storm_type not in _SCS_24H:
        msg = f"storm_type must be 'II' or 'III', got {storm_type!r}"
        raise ValueError(msg)
    if rain_dat_unit not in ("MM", "IN"):
        msg = f"rain_dat_unit must be 'MM' or 'IN', got {rain_dat_unit!r}"
        raise ValueError(msg)
    if not np.isfinite(total_depth_mm) or total_depth_mm < 0:
        msg = f"total_depth_mm must be a finite, non-negative number, got {total_depth_mm!r}"
        raise ValueError(msg)
    start_dt = _coerce_start(start)
    dur_h = duration_hours(duration)
    dur_min = dur_h * 60.0
    if int(dt_min) != dt_min:
        msg = f"dt_min must be a whole number of minutes, got {dt_min!r}"
        raise ValueError(msg)
    n = round(dur_min / dt_min) if dt_min > 0 else 0
    if dt_min <= 0 or abs(n * dt_min - dur_min) > 1e-6:
        msg = (
            f"timestep_min ({dt_min}) must be a positive divisor of the storm duration "
            f"({dur_min:g} min); e.g. 5, 6, 10, 15 for a 24-hr storm"
        )
        raise ValueError(msg)

    curve_h = np.array([h for h, _ in _SCS_24H[storm_type]])
    curve_f = np.array([f for _, f in _SCS_24H[storm_type]])

    depth_unit = total_depth_mm if rain_dat_unit == "MM" else total_depth_mm / _MM_PER_IN
    # linspace lands the last edge exactly on dur_h (no float drift); since dt_min
    # divides dur_min, the step is exactly dt_min minutes.
    edges_h = np.linspace(0.0, dur_h, n + 1)
    if dur_h < 24.0:
        # The curve is piecewise linear, so its wettest window starts where an end
        # meets a tabulated hour.
        starts = np.clip(np.concatenate([curve_h, curve_h - dur_h]), 0.0, 24.0 - dur_h)
        wet = np.interp(starts + dur_h, curve_h, curve_f) - np.interp(starts, curve_h, curve_f)
        frac = np.interp(starts[np.argmax(wet)] + edges_h, curve_h, curve_f)
        frac = (frac - frac[0]) / (frac[-1] - frac[0])
    else:
        frac = np.interp(edges_h, curve_h / 24.0 * dur_h, curve_f)
    cum = frac * depth_unit  # cumulative depth
    incr = np.diff(cum)  # per-interval depth (>= 0; curve is monotone)
    intensity = incr / (dt_min / 60.0)  # depth-unit per hour

    total = float(incr.sum())
    if not np.isclose(total, depth_unit, rtol=1e-9, atol=1e-9):
        msg = f"hyetograph depth {total} != target {depth_unit}; distribution is non-conserving"
        raise RuntimeError(msg)

    # One row per interval start, plus a trailing zero at the storm end.
    times = [start_dt + timedelta(minutes=dt_min * i) for i in range(n + 1)]
    values = np.concatenate([intensity, [0.0]]).astype(np.float64)
    return Hyetograph(times=times, intensity=values, rain_units=rain_dat_unit)


def write_rain_dat(hyeto: Hyetograph, path: str | Path, *, comment: str = "") -> Path:
    """Write a hyetograph to a SWMM ``.dat`` rain file (``gage Y M D H M value``).

    Parameters
    ----------
    hyeto : Hyetograph
        The hyetograph to write.
    path : str or Path
        Output ``.dat`` path.
    comment : str, optional
        Header comment line (written as ``;comment``).

    Returns
    -------
    Path
        The written file path.

    Notes
    -----
    The file holds intensities.  Build its gage with ``Hyetograph.raingage_props``.

    Raises
    ------
    ValueError
        If a time has seconds, which the file's minute resolution would drop.
    IsADirectoryError
        If ``path`` is an existing directory.
    OSError
        If the parent directory cannot be created.

    """
    if odd := [t for t in hyeto.times if t.second or t.microsecond]:
        msg = f"rain file times are whole minutes; {odd[0]} has seconds"
        raise ValueError(msg)
    path = prepare_output_file(path, what="rain .dat file")
    lines = [f";{comment}"] if comment else []
    lines.extend(
        f"{hyeto.gage}   {t:%Y %m %d %H %M}    {v:.6f}"
        for t, v in zip(hyeto.times, hyeto.intensity.tolist(), strict=True)
    )
    path.write_text("\n".join(lines) + "\n")
    return path
