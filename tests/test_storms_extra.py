"""Behavioral tests for the NRCS hyetograph builder and duration parsing."""

from __future__ import annotations

from datetime import datetime

import numpy as np
import pytest

from swmmer import build_nrcs_hyetograph, duration_hours, write_rain_dat


@pytest.mark.parametrize(
    ("label", "hours"),
    [("5-min", 5 / 60), ("30-min", 0.5), ("2-hr", 2.0), ("6-hour", 6.0), ("1-day", 24.0)],
)
def test_duration_hours_units(label: str, hours: float):
    assert duration_hours(label) == pytest.approx(hours)


def test_duration_hours_unrecognized_unit():
    with pytest.raises(ValueError, match="Unrecognized duration label"):
        duration_hours("5-widgets")


def test_hyetograph_conserves_and_terminates():
    hyeto = build_nrcs_hyetograph(150.0, storm_type="II", duration="24-hr", dt_min=6)
    assert len(hyeto.times) == len(hyeto.intensity)
    assert (hyeto.intensity >= 0).all()
    assert hyeto.intensity[-1] == 0.0  # rain stops cleanly
    assert hyeto.intensity.sum() * 6 / 60 == pytest.approx(150.0)


def test_hyetograph_accepts_datetime_start():
    start = datetime(2021, 6, 1, 12, 0)
    hyeto = build_nrcs_hyetograph(100.0, start=start)
    assert hyeto.times[0] == start


def test_hyetograph_inch_unit_scales_depth():
    mm = build_nrcs_hyetograph(254.0, rain_dat_unit="MM")
    inch = build_nrcs_hyetograph(254.0, rain_dat_unit="IN")  # 254 mm -> 10 in of depth
    assert inch.intensity.max() == pytest.approx(mm.intensity.max() / 25.4, rel=1e-6)


def test_hyetograph_rejects_indivisible_timestep():
    with pytest.raises(ValueError, match="divisor"):
        build_nrcs_hyetograph(100.0, duration="24-hr", dt_min=7)  # 1440 / 7 is not integer


def test_hyetograph_non_24h_duration_is_stretched():
    hyeto = build_nrcs_hyetograph(50.0, duration="12-hr", dt_min=6)
    span_h = (hyeto.times[-1] - hyeto.times[0]).total_seconds() / 3600.0
    assert span_h == pytest.approx(12.0)


def test_duration_hours_rejects_a_label_without_a_number():
    with pytest.raises(ValueError, match="Unrecognized duration label"):
        duration_hours("-24-hr")


def test_hyetograph_rejects_fractional_minutes():
    with pytest.raises(ValueError, match="whole number of minutes"):
        build_nrcs_hyetograph(100.0, dt_min=2.5)


def test_rain_dat_keeps_small_intensities(tmp_path):
    hyeto = build_nrcs_hyetograph(0.004)
    dat = write_rain_dat(hyeto, tmp_path / "tiny.dat")
    written = [float(line.split()[-1]) for line in dat.read_text().splitlines()]
    dt_h = 6 / 60
    assert sum(written) * dt_h == pytest.approx(0.004, rel=1e-3)


def test_the_default_storm_is_type_ii():
    default = build_nrcs_hyetograph(100.0)
    type_ii = build_nrcs_hyetograph(100.0, storm_type="II")
    assert np.array_equal(default.intensity, type_ii.intensity)


def test_a_rain_file_refuses_times_with_seconds(tmp_path):
    hyeto = build_nrcs_hyetograph(10.0, start=datetime(2000, 1, 1, 0, 0, 30))
    with pytest.raises(ValueError, match="whole minutes"):
        write_rain_dat(hyeto, tmp_path / "rain.dat")


def test_a_duration_in_minutes_divides_into_its_steps():
    hyeto = build_nrcs_hyetograph(100.0, duration="125-min", dt_min=5)
    assert len(hyeto.intensity) == 26  # 25 steps and the closing zero


def test_a_six_hour_storm_is_the_wettest_six_hours_of_the_day():
    # The wettest 6 h of the Type II curve hold 70.7% of the day's depth and peak at
    # 0.122 of it in 6 minutes: 100 mm / 0.707 * 0.122 / 0.1 h = 173 mm/h.
    hyeto = build_nrcs_hyetograph(100.0, storm_type="II", duration="6-hr", dt_min=6)
    assert hyeto.intensity.max() == pytest.approx(173.1, abs=0.1)
    assert hyeto.intensity.sum() * 0.1 == pytest.approx(100.0)
