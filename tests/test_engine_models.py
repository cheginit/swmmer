"""Generated models run through the engine: SWMM must accept every section we write."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from swmmer import (
    NodeAttr,
    SWMMInputGenerator,
    SWMMOptions,
    SWMMResults,
    build_nrcs_hyetograph,
    run_swmm,
    write_rain_dat,
)
from swmmer.defaults import GroundwaterDefaults, ReportOptions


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
    rows = text.split("[TIMESERIES]")[1].split("\n[")[0].splitlines()
    assert [r.split() for r in rows if r.strip() and not r.startswith(";")] == [
        ["A", "01/01/2000", "06:30:00", "1.5"],
        ["B", "01/01/2000", "06:30", "2.5"],
    ]


def test_hyetograph_raingage_props_match_the_written_rain_file(tmp_path):
    hyeto = build_nrcs_hyetograph(100.0, dt_min=6)
    dat = write_rain_dat(hyeto, tmp_path / "rain.dat")
    props = hyeto.raingage_props(dat)
    assert props["interval"] == "0:06"
    rpt = run_model(build_model(raingages={"RG1": props}), tmp_path)
    assert report_value(rpt, "Total Precipitation") == pytest.approx(100.0, rel=1e-3)


def test_a_rain_file_gage_without_a_format_reads_intensities(tmp_path):
    hyeto = build_nrcs_hyetograph(100.0, dt_min=6)
    dat = write_rain_dat(hyeto, tmp_path / "rain.dat")
    gage = {"filename": str(dat), "station_id": hyeto.gage, "interval": "0:06", "rain_units": "MM"}
    rpt = run_model(build_model(raingages={"RG1": gage}), tmp_path)
    assert report_value(rpt, "Total Precipitation") == pytest.approx(100.0, rel=1e-3)


def test_default_groundwater_row_runs_in_the_engine(tmp_path):
    gen = build_model(
        raingages={"RG1": {"format": "INTENSITY", "interval": "0:06", "source": "TIMESERIES"}},
        timeseries={"RG1": [(datetime(2000, 1, 1), 0.0)]},
        aquifers={"AQ": {}},
        groundwater={"S1": {"aquifer": "AQ", "node": "J1", "esurf": 20}},
    )
    run_model(gen, tmp_path)


def test_groundwater_columns_stay_aligned_when_a_middle_one_is_set():
    row = GroundwaterDefaults().to_inp_row("S1", aquifer="AQ", node="J1", esurf=20, ebot=3)
    assert row.split()[10:] == ["*", "3", "*", "*"]


def _rain_free(**sections):
    return build_model(
        raingages={"RG1": {"format": "INTENSITY", "interval": "0:06", "source": "TIMESERIES"}},
        timeseries={"RG1": [(datetime(2000, 1, 1), 0.0)]},
        **sections,
    )


def test_tabular_outlet_runs_in_the_engine(tmp_path):
    gen = _rain_free(
        conduits={},
        xsections={},
        curves={"CRV": {"Type": "Rating", "X-Values": [0, 1, 2], "Y-Values": [0, 5, 10]}},
        outlets={
            "OL1": {
                "inlet_node": "J1",
                "outlet_node": "O1",
                "outlet_type": "TABULAR/DEPTH",
                "qcoeff": "CRV",
            }
        },
    )
    run_model(gen, tmp_path)


def _conduit_row(text):
    block = text.split("[CONDUITS]")[1].split("\n[", maxsplit=1)[0]
    return next(ln.split() for ln in block.splitlines() if ln.startswith("C1"))


def test_elevation_offsets_default_to_the_node_inverts(tmp_path):
    gen = _rain_free(
        options=SWMMOptions(
            start_date="01/01/2000", end_date="01/01/2000", link_offsets="ELEVATION"
        ),
        junctions={"J1": {"invert_elev": -5, "max_depth": 3}},
        outfalls={"O1": {"invert_elev": -5.5}},
    )
    rpt = run_model(gen, tmp_path)
    assert not re.search(r"WARNING 0[345]", rpt)
    text = gen.generate(tmp_path / "model.inp").read_text()
    assert _conduit_row(text)[5:7] == ["*", "*"]


def test_elevation_offsets_keep_caller_values(tmp_path):
    gen = _rain_free(
        options=SWMMOptions(
            start_date="01/01/2000", end_date="01/01/2000", link_offsets="ELEVATION"
        ),
        conduits={"C1": {"inlet_node": "J1", "outlet_node": "O1", "length": 100, "InOffset": 1}},
    )
    text = gen.generate(tmp_path / "model.inp").read_text()
    assert _conduit_row(text)[5:7] == ["1", "*"]


def _section_row(text, section, name):
    block = text.split(f"[{section}]")[1].split("\n[", maxsplit=1)[0]
    return next(ln.split() for ln in block.splitlines() if ln.startswith(name))


def test_weir_xsection_without_a_shape_takes_the_weir_type_shape(tmp_path):
    gen = _rain_free(
        conduits={},
        xsections={"W1": {"geom1": 1.0, "geom2": 1.0}},
        weirs={"W1": {"inlet_node": "J1", "outlet_node": "O1"}},
    )
    run_model(gen, tmp_path)
    text = gen.generate(tmp_path / "model.inp").read_text()
    assert _section_row(text, "XSECTIONS", "W1")[1] == "RECT_OPEN"


def test_a_link_without_a_cross_section_raises(tmp_path):
    gen = _rain_free(xsections={})
    with pytest.raises(ValueError, match=r"links without an xsections entry: \['C1'\]"):
        gen.generate(tmp_path / "model.inp")


def test_patterns_tags_dwf_and_map_sections_run_in_the_engine(tmp_path):
    gen = _rain_free(
        dwf={"J1": {"FLOW": {"Baseline": 1.0, "Patterns": "P1"}}},
        patterns={"P1": {"Type": "HOURLY", "Multipliers": [1.0] * 24}},
        tags={"J1": {"ElementType": "Node", "Tag": "inlet"}},
        coordinates={"J1": {"x": 0.0, "y": 0.0}, "O1": {"x": 100.0, "y": 0.0}},
        vertices={"C1": [(50.0, 5.0)]},
        polygons={"S1": [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0)]},
    )
    run_model(gen, tmp_path)


@pytest.mark.parametrize(
    ("section", "link", "column", "props"),
    [
        ("ORIFICES", "orifices", 4, {}),
        ("WEIRS", "weirs", 4, {}),
        ("OUTLETS", "outlets", 3, {"qcoeff": 1.0}),
    ],
)
def test_regulator_offsets_default_to_the_node_invert_in_elevation_mode(
    tmp_path, section, link, column, props
):
    gen = _rain_free(
        options=SWMMOptions(
            start_date="01/01/2000", end_date="01/01/2000", link_offsets="ELEVATION"
        ),
        junctions={"J1": {"invert_elev": -5, "max_depth": 3}},
        outfalls={"O1": {"invert_elev": -5.5}},
        conduits={},
        xsections={} if link == "outlets" else {"R1": {"geom1": 0.5, "geom2": 1.0}},
        **{link: {"R1": {"inlet_node": "J1", "outlet_node": "O1", **props}}},
    )
    rpt = run_model(gen, tmp_path)
    assert not re.search(r"WARNING 0[345]", rpt)
    text = gen.generate(tmp_path / "model.inp").read_text()
    assert _section_row(text, section, "R1")[column] == "*"
    given = {"orifices": "crest_height", "weirs": "crest_height", "outlets": "outflow_height"}
    gen = _rain_free(
        options=SWMMOptions(
            start_date="01/01/2000", end_date="01/01/2000", link_offsets="ELEVATION"
        ),
        junctions={"J1": {"invert_elev": -5, "max_depth": 3}},
        outfalls={"O1": {"invert_elev": -5.5}},
        conduits={},
        xsections={} if link == "outlets" else {"R1": {"geom1": 0.5, "geom2": 1.0}},
        **{link: {"R1": {"inlet_node": "J1", "outlet_node": "O1", given[link]: 2.0, **props}}},
    )
    text = gen.generate(tmp_path / "given.inp").read_text()
    assert _section_row(text, section, "R1")[column] == "2"


@pytest.mark.parametrize(
    "weir_type", ["TRANSVERSE", "SIDEFLOW", "ROADWAY", "V-NOTCH", "TRAPEZOIDAL"]
)
def test_weir_of_every_type_runs_in_the_engine(tmp_path, weir_type):
    xsection = {"geom1": 1.0, "geom2": 1.0, "geom3": 1.0, "geom4": 1.0}
    gen = _rain_free(
        conduits={},
        xsections={"W1": xsection},
        weirs={
            "W1": {
                "inlet_node": "J1",
                "outlet_node": "O1",
                "weir_type": weir_type,
                "end_coeff": 1.0,
            }
        },
    )
    run_model(gen, tmp_path)


def test_pump_without_a_curve_is_an_ideal_pump_in_the_engine(tmp_path):
    gen = _rain_free(
        conduits={},
        xsections={},
        pumps={"P1": {"inlet_node": "J1", "outlet_node": "O1"}},
    )
    run_model(gen, tmp_path)
    text = gen.generate(tmp_path / "model.inp").read_text()
    assert _section_row(text, "PUMPS", "P1")[1:4] == ["J1", "O1", "*"]


def test_lowercase_keywords_pick_the_matching_row_layout(tmp_path):
    hyeto = build_nrcs_hyetograph(100.0, dt_min=6)
    dat = write_rain_dat(hyeto, tmp_path / "rain.dat")
    gen = build_model(
        raingages={"RG1": {**hyeto.raingage_props(dat), "source": "file"}},
        conduits={},
        xsections={},
        curves={
            "CRV": {"Type": "Rating", "X-Values": [0, 1, 2], "Y-Values": [0, 5, 10]},
            "STO": {"Type": "Storage", "X-Values": [0, 3], "Y-Values": [10, 10]},
        },
        storage={
            "ST1": {
                "invert_elev": 9,
                "max_depth": 3,
                "storage_curve": "tabular",
                "coefficient": "STO",
            }
        },
        outlets={
            "OL1": {
                "inlet_node": "J1",
                "outlet_node": "O1",
                "outlet_type": "tabular/depth",
                "qcoeff": "CRV",
            }
        },
    )
    run_model(gen, tmp_path)


def test_storage_depth_follows_the_units_own_curve_in_si(tmp_path):
    # KINWAVE solves each storage unit's depth from its volume on that unit's own curve.
    a0, a1, a2 = 100.0, 200.0, 0.5  # area = a0 + a1 * depth ** a2, in m2
    gen = SWMMInputGenerator(
        options=SWMMOptions(
            flow_units="CMS",
            flow_routing="KINWAVE",
            start_date="01/01/2000",
            end_date="01/01/2000",
            end_time="03:00:00",
            report_step="00:30:00",
        ),
        junctions={"J1": {"invert_elev": 5, "max_depth": 2}},
        storage={
            "S0": {"invert_elev": 20, "max_depth": 5, "coefficient": 50, "exponent": 1},
            "S1": {
                "invert_elev": 10,
                "max_depth": 4,
                "init_depth": 3,
                "coefficient": a1,
                "exponent": a2,
                "constant": a0,
            },
        },
        outfalls={"O1": {"invert_elev": 0}},
        conduits={
            "C1": {"inlet_node": "S1", "outlet_node": "J1", "length": 100},
            "C2": {"inlet_node": "J1", "outlet_node": "O1", "length": 100},
        },
        xsections={"C1": {"geom1": 0.3}, "C2": {"geom1": 0.5}},
    )
    _, out = run_swmm(gen.generate(tmp_path / "storage.inp"))
    with SWMMResults(out) as res:
        depth = res.node_series("S1", NodeAttr.DEPTH)[0]
        volume = res.node_series("S1", NodeAttr.VOLUME)[0]
    assert a0 * depth + a1 / (a2 + 1) * depth ** (a2 + 1) == pytest.approx(volume, rel=1e-3)


def test_extra_sections_reach_the_engine(tmp_path):
    lid = {
        "LID_CONTROLS": "RB RB\nRB STORAGE 1.2 0.75 0.5 0\nRB DRAIN 1 0.5 0 6 0 0\n",
        "LID_USAGE": "S1 RB 10 1 1 0 25 1",
    }
    rpt = run_model(_rain_free(extra_sections=lid), tmp_path)
    assert "LID Performance Summary" in rpt
    assert "\n[LID_USAGE]\nS1 RB 10 1 1 0 25 1\n" in (tmp_path / "model.inp").read_text()


@pytest.mark.parametrize("name", ["OPTIONS", "Polygons", "xsections"])
def test_extra_sections_refuse_a_section_the_generator_writes(tmp_path, name):
    with pytest.raises(ValueError, match="writes itself"):
        build_model(extra_sections={name: "x"}).generate(tmp_path / "model.inp")


_CHANNEL = {"stations": [0, 2, 4, 6, 8, 10], "elevations": [2, 1, 0, 0, 1, 2]}


def test_irregular_conduit_with_a_transect_runs_in_the_engine(tmp_path):
    gen = _rain_free(
        xsections={"C1": {"shape": "IRREGULAR", "geom1": "T1"}},
        transects={"T1": {**_CHANNEL, "n_left": 0.05, "l_factor": 1.5, "w_factor": 1.2}},
    )
    run_model(gen, tmp_path)
    text = (tmp_path / "model.inp").read_text()
    # SWMM reads the factors from the eighth to tenth tokens, after two unused zeros.
    x1 = "X1 T1 6 0 10 0 0 1.5 1.2 0\n"
    assert f"NC 0.05 0.035 0.035\n{x1}GR 2 0  1 2  0 4  0 6  1 8\nGR 2 10\n" in text


def test_irregular_conduit_without_its_transect_raises(tmp_path):
    gen = _rain_free(xsections={"C1": {"shape": "IRREGULAR", "geom1": "T1"}})
    with pytest.raises(ValueError, match="T1"):
        gen.generate(tmp_path / "model.inp")


@pytest.mark.parametrize("props", [{}, {"stations": [0, 1], "elevations": [1]}])
def test_transect_needs_matching_stations_and_elevations(tmp_path, props):
    with pytest.raises(ValueError, match="at least two stations"):
        _rain_free(transects={"T1": props}).generate(tmp_path / "model.inp")


def test_a_transect_in_the_last_modeled_section_runs(tmp_path):
    # Upstream SWMM checks a transect only when the next section starts.
    gen = SWMMInputGenerator(
        options=SWMMOptions(start_date="01/01/2000", end_date="01/01/2000", end_time="06:00:00"),
        junctions={"J1": {"invert_elev": 10, "max_depth": 3}},
        outfalls={"O1": {"invert_elev": 9}},
        conduits={"C1": {"inlet_node": "J1", "outlet_node": "O1", "length": 100}},
        xsections={"C1": {"shape": "IRREGULAR", "geom1": "T1"}},
        transects={"T1": dict(_CHANNEL)},
    )
    run_model(gen, tmp_path)


def test_default_offsets_leave_the_outfall_depth_to_the_flow(tmp_path):
    # A positive offset is a drop to SWMM, which then sets a FREE outfall's depth to 0.
    gen = build_model(
        raingages={"RG1": {"format": "INTENSITY", "interval": "0:10", "source": "TIMESERIES"}},
        timeseries={"RG1": [("0:00", 0.0), ("0:10", 50.0), ("1:00", 50.0), ("1:10", 0.0)]},
    )
    _, out = run_swmm(gen.generate(tmp_path / "model.inp"))
    with SWMMResults(out) as res:
        assert res.node_series("O1", NodeAttr.DEPTH).max() > 0


def test_a_pollutant_inflow_without_a_type_runs_as_a_concentration(tmp_path):
    gen = build_model(
        raingages={"RG1": {"format": "INTENSITY", "interval": "0:06", "source": "TIMESERIES"}},
        pollutants={"TSS": {}},
        timeseries={"RG1": [(datetime(2000, 1, 1), 0.0)], "C": [("0:00", 10.0), ("6:00", 10.0)]},
        inflows={"J1": {"TSS": {"TimeSeries": "C"}}},
    )
    run_model(gen, tmp_path)
    row = _section_row((tmp_path / "model.inp").read_text(), "INFLOWS", "J1")
    assert row[:4] == ["J1", "TSS", "C", "CONCEN"]


def _node_concentration(gen: SWMMInputGenerator, tmp_path: Path) -> float:
    """Run ``gen`` and return P1's concentration at J1 in the last report period."""
    _, out = run_swmm(gen.generate(tmp_path / "model.inp"))
    with SWMMResults(out) as res:
        return float(res.node_series("J1", "P1")[-1])


def test_a_node_takes_a_flow_and_a_mass_inflow_together(tmp_path):
    # The model is in LPS: 0.5 mg/s mixed into 0.5 L/s is 1 mg/L.
    gen = _rain_free(
        pollutants={"P1": {}},
        inflows={"J1": {"FLOW": {"Baseline": 0.5}, "P1": {"Type": "MASS", "Baseline": 0.5}}},
    )
    assert _node_concentration(gen, tmp_path) == pytest.approx(1.0, rel=1e-3)


def test_a_node_takes_a_flow_and_a_pollutant_dwf_together(tmp_path):
    gen = _rain_free(
        pollutants={"P1": {}},
        dwf={"J1": {"FLOW": {"Baseline": 0.5}, "P1": {"Baseline": 2.0}}},
    )
    assert _node_concentration(gen, tmp_path) == pytest.approx(2.0, rel=1e-3)


def test_a_long_report_list_reaches_every_named_node(tmp_path):
    # SWMM reads at most 40 tokens per line.
    names = [f"J{i}" for i in range(1, 51)]
    junctions = {n: {"invert_elev": 60 - i, "max_depth": 3} for i, n in enumerate(names)}
    conduits = {
        f"C{i}": {"inlet_node": a, "outlet_node": b, "length": 10}
        for i, (a, b) in enumerate(zip(names, [*names[1:], "O1"]))
    }
    gen = _rain_free(
        junctions=junctions,
        outfalls={"O1": {"invert_elev": 5}},
        conduits=conduits,
        xsections={c: {"geom1": 0.5} for c in conduits},
        subcatchments={},
        report=ReportOptions(nodes=" ".join(names)),
    )
    _, out = run_swmm(gen.generate(tmp_path / "model.inp"))
    with SWMMResults(out) as res:
        assert res.node_names == names


def test_a_long_report_list_keeps_a_quoted_name_whole():
    names = [f"J{i}" for i in range(38)] + ['"J spaced"']
    lines = ReportOptions(nodes=" ".join(names)).to_inp_section().splitlines()
    nodes = [line for line in lines if line.startswith("NODES")]
    assert nodes == ["NODES                " + " ".join(names)]


def test_a_relative_rain_file_reaches_a_model_in_another_folder(tmp_path, monkeypatch):
    # SWMM reads a relative rain file from the .inp file's folder.
    monkeypatch.chdir(tmp_path)
    hyeto = build_nrcs_hyetograph(100.0, dt_min=6)
    (tmp_path / "job").mkdir()
    dat = write_rain_dat(hyeto, Path("job") / "rain.dat")
    gen = build_model(
        raingages={"RG1": hyeto.raingage_props(dat)},
        options=SWMMOptions.from_rain_data(hyeto.times, sim_tail_hours=2),
    )
    rpt = run_model(gen, tmp_path / "job")
    assert report_value(rpt, "Total Precipitation") > 0


def test_normal_flow_limited_none_runs(tmp_path):
    options = SWMMOptions(
        start_date="01/01/2000", end_date="01/02/2000", normal_flow_limited="NONE"
    )
    run_model(_rain_free(options=options), tmp_path)
