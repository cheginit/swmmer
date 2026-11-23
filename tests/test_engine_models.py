"""Generated models run through the engine: SWMM must accept every section we write."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from swmmer import (
    SWMMInputGenerator,
    SWMMOptions,
    build_nrcs_hyetograph,
    run_swmm,
)


def build_model(**sections: Any) -> SWMMInputGenerator:
    """A one-subcatchment, one-conduit model; ``sections`` replace or add generator sections."""
    kwargs: dict[str, Any] = {
        "options": SWMMOptions(start_date="01/01/2000", end_date="01/02/2000", end_time="06:00:00"),
        "subcatchments": {
            "S1": {
                "raingage": "RG1",
                "outlet": "J1",
                "area": 1.0,
                "perc_imperv": 50,
                "width": 100,
                "perc_slope": 1,
            }
        },
        "junctions": {"J1": {"invert_elev": 10, "max_depth": 3}},
        "outfalls": {"O1": {"invert_elev": 9}},
        "conduits": {"C1": {"inlet_node": "J1", "outlet_node": "O1", "length": 100}},
        "xsections": {"C1": {"geom1": 0.5}},
    }
    kwargs.update(sections)
    return SWMMInputGenerator(**kwargs)


def run_model(gen: SWMMInputGenerator, tmp_path: Path) -> str:
    """Generate and run ``gen``; return the report text (raises when SWMM rejects it)."""
    rpt, _ = run_swmm(gen.generate(tmp_path / "model.inp"))
    return rpt.read_text()


def report_value(rpt: str, label: str, column: int = 1) -> float:
    """The ``column``-th numeric value on the report line starting with ``label``."""
    line = next(ln for ln in rpt.splitlines() if ln.strip().startswith(label))
    return float(re.findall(r"-?\d+\.\d+", line)[column])


def test_timeseries_with_datetime_rows_run_in_the_engine(tmp_path):
    hyeto = build_nrcs_hyetograph(100.0, dt_min=6)
    gen = build_model(
        raingages={"RG1": {"format": "INTENSITY", "interval": "0:06", "source": "TIMESERIES"}},
        timeseries={
            "RG1": {"times": hyeto.times, "values": hyeto.intensity.tolist()},
        },
    )
    rpt = run_model(gen, tmp_path)
    assert report_value(rpt, "Total Precipitation") == 100.0


def test_timeseries_list_rows_format_datetimes(tmp_path):
    from datetime import datetime

    gen = build_model(
        timeseries={
            "A": [(datetime(2000, 1, 1, 6, 30), 1.5)],
            "B": [("01/01/2000", "06:30", 2.5)],
        },
    )
    text = gen.generate(tmp_path / "ts.inp").read_text()
    rows = text.split("[TIMESERIES]")[1].splitlines()
    assert [r.split() for r in rows if r.strip() and not r.startswith(";")] == [
        ["A", "01/01/2000", "06:30:00", "1.5"],
        ["B", "01/01/2000", "06:30", "2.5"],
    ]
