"""Coverage + behavioral tests for SWMMInputGenerator.generate across all sections."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

from swmmer import SWMMInputGenerator, SWMMOptions, plot

_SUBCATCHMENT = {"area": 1.0, "perc_imperv": 50.0, "width": 100.0, "perc_slope": 1.0}


def _full_generator() -> SWMMInputGenerator:
    """A generator with every simple section populated (empty props use defaults)."""
    return SWMMInputGenerator(
        title="Coverage Model",
        options=SWMMOptions(start_date="01/01/2000", end_date="01/02/2000"),
        raingages={"RG1": {}},
        subcatchments={"S1": _SUBCATCHMENT},
        subareas={"S1": {}},
        infiltration={"S1": {}},
        junctions={"J1": {}},
        outfalls={"O1": {}},
        storage={"ST1": {"max_depth": 3.0, "constant": 500.0}},
        conduits={"C1": {"length": 100.0}},
        pumps={"P1": {}},
        orifices={"OR1": {}},
        weirs={"W1": {}},
        outlets={"OL1": {"qcoeff": 1.0}},
        xsections={"C1": {"geom1": 1.0}, "OR1": {"geom1": 0.5}, "W1": {"geom1": 1.0, "geom2": 1.0}},
        losses={"C1": {}},
        inflows={"J1": {"FLOW": {}}},
        dwf={"J1": {"FLOW": {}}},
        pollutants={"TSS": {}},
        landuses={"L1": {}},
        aquifers={"A1": {}},
        groundwater={"S1": {"esurf": 20.0}},
        coverages={"S1": {"L1": 100.0}},
        loadings={"S1": {"TSS": 0.0}},
        buildup={"L1": {"TSS": {}}},
        washoff={"L1": {"TSS": {}}},
        coordinates={"J1": {"x": 0.0, "y": 0.0}, "O1": {"x": 100.0, "y": 0.0}},
        vertices={"C1": [(0.0, 0.0), (50.0, 10.0), (100.0, 0.0)]},
        polygons={"S1": [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0)]},
    )


def test_generate_writes_all_sections(tmp_path: Path):
    out = _full_generator().generate(tmp_path / "full.inp")
    text = out.read_text()
    for section in (
        "TITLE",
        "OPTIONS",
        "RAINGAGES",
        "SUBCATCHMENTS",
        "SUBAREAS",
        "INFILTRATION",
        "JUNCTIONS",
        "OUTFALLS",
        "STORAGE",
        "CONDUITS",
        "PUMPS",
        "ORIFICES",
        "WEIRS",
        "OUTLETS",
        "XSECTIONS",
        "LOSSES",
        "INFLOWS",
        "DWF",
        "POLLUTANTS",
        "LANDUSES",
        "COVERAGES",
        "LOADINGS",
        "BUILDUP",
        "WASHOFF",
        "AQUIFERS",
        "GROUNDWATER",
        "COORDINATES",
        "VERTICES",
        "Polygons",
    ):
        assert f"[{section}]" in text, f"missing [{section}]"
    assert "Coverage Model" in text


def test_generate_roundtrips_through_read_inp(tmp_path: Path):
    """A generated inp parses back to the same nodes/links via plot.read_inp."""
    out = _full_generator().generate(tmp_path / "rt.inp")
    data = plot.read_inp(out)
    assert set(data.nodes) == {"J1", "O1"}
    assert "C1" in data.links
    assert data.nodes["O1"]["node_type"] == "outfall"


def test_empty_generator_needs_dates(tmp_path: Path):
    """An OPTIONS section without dates is rejected (guards a common mistake)."""
    import pytest

    with pytest.raises(ValueError, match="dates"):
        SWMMInputGenerator().generate(tmp_path / "nodate.inp")


def test_generate_only_populates_nonempty_sections(tmp_path: Path):
    """Empty sections are skipped, so a minimal model has no CONDUITS block."""
    gen = SWMMInputGenerator(options=SWMMOptions(start_date="01/01/2000", end_date="01/01/2000"))
    text = gen.generate(tmp_path / "min.inp").read_text()
    assert "[JUNCTIONS]" not in text
    assert "[CONDUITS]" not in text
    assert "[OPTIONS]" in text


def test_xsections_follow_link_insertion_order(tmp_path: Path):
    """XSECTIONS rows list conduits, weirs, then orifices in insertion order under any hash seed."""
    conduits = {f"C{i}": {"length": 100.0} for i in range(50, 0, -1)}
    weirs = {"W2": {}, "W1": {}}
    orifices = {"OR2": {}, "OR1": {}}
    gen = SWMMInputGenerator(
        options=SWMMOptions(start_date="01/01/2000", end_date="01/01/2000"),
        conduits=conduits,
        weirs=weirs,
        orifices=orifices,
        xsections={name: {"geom1": 1.0, "geom2": 1.0} for name in [*conduits, *weirs, *orifices]},
    )
    block = gen.generate(tmp_path / "order.inp").read_text().split("[XSECTIONS]")[1].split("\n[")[0]
    rows = [
        line.split()[0] for line in block.splitlines() if line.strip() and not line.startswith(";")
    ]
    assert rows == [*conduits, *weirs, *orifices]


def _inp_rows(text: str, section: str) -> list[list[str]]:
    block = text.split(f"[{section}]")[1].split("\n[", maxsplit=1)[0]
    return [
        line.split() for line in block.splitlines() if line.strip() and not line.startswith(";")
    ]


def _unit_model(
    tmp_path: Path, infiltration: str = "HORTON", **kwargs
) -> dict[str, list[list[str]]]:
    """Rows of a one-subcatchment, one-weir model; ``kwargs`` go to SWMMOptions or the generator."""
    sections = {k: kwargs.pop(k) for k in ("subareas", "weirs") if k in kwargs}
    options = SWMMOptions(
        start_date="01/01/2000", end_date="01/01/2000", infiltration=infiltration, **kwargs
    )
    gen = SWMMInputGenerator(
        options=options,
        subcatchments={"S1": _SUBCATCHMENT},
        weirs=sections.get("weirs", {"W1": {"inlet_node": "J1", "outlet_node": "O1"}}),
        xsections={"W1": {"geom1": 1.0, "geom2": 1.0}},
        subareas=sections.get("subareas", {}),
    )
    text = gen.generate(tmp_path / "units.inp").read_text()
    return {s: _inp_rows(text, s) for s in ("OPTIONS", "SUBAREAS", "INFILTRATION", "WEIRS")}


@pytest.mark.parametrize(
    ("flow_units", "s_imperv_perv", "horton_rates", "weir_coeff"),
    [
        ("CFS", (0.05, 0.1), (3.0, 0.5), 3.3328),
        ("LPS", (1.27, 2.54), (76.2, 12.7), 1.84),
    ],
)
def test_unit_bearing_defaults_follow_flow_units(
    tmp_path: Path, flow_units, s_imperv_perv, horton_rates, weir_coeff
):
    """Inch-valued defaults become mm in SI models; SI-valued ones become US in US models."""
    rows = _unit_model(tmp_path, flow_units=flow_units)
    assert [float(v) for v in rows["SUBAREAS"][0][3:5]] == pytest.approx(s_imperv_perv)
    assert [float(v) for v in rows["INFILTRATION"][0][1:3]] == pytest.approx(horton_rates)
    assert float(rows["WEIRS"][0][5]) == pytest.approx(weir_coeff, abs=1e-4)
    # Unset, MIN_SURFAREA is left to SWMM, whose default is the same area in both systems.
    assert "MIN_SURFAREA" not in dict(row for row in rows["OPTIONS"] if len(row) == 2)


@pytest.mark.parametrize(
    ("infiltration", "columns", "si_values"),
    [("GREEN_AMPT", slice(1, 3), (88.9, 12.7)), ("CURVE_NUMBER", slice(2, 3), (12.7,))],
)
def test_si_models_get_infiltration_defaults_in_mm(
    tmp_path: Path, infiltration, columns, si_values
):
    rows = _unit_model(tmp_path, infiltration=infiltration, flow_units="LPS")
    assert [float(v) for v in rows["INFILTRATION"][0][columns]] == pytest.approx(si_values)


@pytest.mark.parametrize("flow_units", ["CFS", "LPS"])
def test_explicit_unit_values_are_written_as_given(tmp_path: Path, flow_units):
    rows = _unit_model(
        tmp_path,
        flow_units=flow_units,
        min_surfarea=2.0,
        subareas={"S1": {"s_imperv": 0.05}},
        weirs={"W1": {"inlet_node": "J1", "outlet_node": "O1", "disch_coeff": 2.5}},
    )
    assert float(rows["SUBAREAS"][0][3]) == pytest.approx(0.05)
    assert float(rows["WEIRS"][0][5]) == pytest.approx(2.5)
    assert float(dict(r for r in rows["OPTIONS"] if len(r) == 2)["MIN_SURFAREA"]) == pytest.approx(
        2.0
    )


@pytest.mark.parametrize(
    ("flow_units", "offsets", "aquifer"),
    [
        ("CFS", (0.0,) * 2, (0.1, 15.0, 14.0, 0.002, 10.0)),
        ("LPS", (0.0,) * 2, (2.54, 4.572, 4.2672, 0.0508, 3.048)),
    ],
)
def test_link_and_aquifer_defaults_follow_flow_units(tmp_path: Path, flow_units, offsets, aquifer):
    """SI-valued link placeholders and US-valued aquifer defaults match the model units."""
    gen = SWMMInputGenerator(
        options=SWMMOptions(start_date="01/01/2000", end_date="01/01/2000", flow_units=flow_units),
        junctions={"J1": {}},
        outfalls={"O1": {}},
        conduits={"C1": {"inlet_node": "J1", "outlet_node": "O1", "length": 100.0}},
        xsections={"C1": {"geom1": 0.5}},
        aquifers={"AQ": {}},
    )
    text = gen.generate(tmp_path / "placeholders.inp").read_text()
    cond, aq = _inp_rows(text, "CONDUITS")[0], _inp_rows(text, "AQUIFERS")[0]
    assert (float(cond[5]), float(cond[6])) == pytest.approx(offsets, rel=1e-5)
    assert [float(aq[i]) for i in (4, 6, 8, 9, 11)] == pytest.approx(aquifer, rel=1e-5)
    assert float(cond[8]) == 0  # MaxFlow 0 is SWMM's no limit in any flow units


# Nonzero numeric defaults that carry no length, area, depth, or rate unit.
_DIMENSIONLESS = {
    "SWMMOptions": {
        "min_slope",
        "variable_step",
        "max_trials",
        "sys_flow_tol",
        "lat_flow_tol",
        "minimum_step",
        "threads",
    },
    "AquiferDefaults": {"por", "wp", "fc", "kslope", "etu", "umc"},
    "ConduitDefaults": {"roughness"},
    "InfiltrationCurveNumberDefaults": {"curve_num", "dry_time"},
    "InfiltrationGreenAmptDefaults": {"imd_max"},
    "InfiltrationHortonDefaults": {"decay", "dry_time"},
    "InflowDefaults": {"mfactor", "sfactor"},
    "InletUsageDefaults": {"num_inlets"},
    "OrificeDefaults": {"disch_coeff"},
    "OutletDefaults": {"qexpon"},
    "RaingageDefaults": {"scf"},
    "StreetDefaults": {"sides"},
    "SubareaDefaults": {"n_imperv", "n_perv", "pct_zero"},
    "TransectDefaults": {"n_channel"},
    "XSectionDefaults": {"barrels"},
}


def test_every_dimensional_default_is_si_and_converted_for_us_models():
    """A new nonzero default must be declared dimensionless or get an SI-to-US factor."""
    import dataclasses
    import inspect

    import swmmer.defaults as d

    unclassified = []
    for name, cls in inspect.getmembers(d, inspect.isclass):
        if not dataclasses.is_dataclass(cls) or cls.__module__ != d.__name__:
            continue
        for f in dataclasses.fields(cls):
            value = f.default
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value == 0:
                continue
            if f.name not in d._SI_TO_US.get(cls, {}) and f.name not in _DIMENSIONLESS.get(
                name, ()
            ):
                unclassified.append(f"{name}.{f.name}")
    assert unclassified == []
    assert d.RaingageDefaults().to_inp_row("RG", filename="r.dat", station_id="S").endswith("MM")


def test_projected_coordinates_keep_full_precision(tmp_path: Path):
    ys = [4649776.25, 4649776.75, 4649777.0]
    gen = SWMMInputGenerator(
        options=SWMMOptions(start_date="01/01/2000", end_date="01/01/2000"),
        junctions={f"J{i}": {} for i in range(3)},
        coordinates={f"J{i}": {"x": 500123.456 + i, "y": y} for i, y in enumerate(ys)},
        vertices={"C1": [(500123.456, ys[0]), (500124.5, ys[1])]},
        polygons={"S1": [(500123.456, ys[0]), (500125.125, ys[2])]},
    )
    text = gen.generate(tmp_path / "utm.inp").read_text()
    coords = _inp_rows(text, "COORDINATES")
    assert [(float(x), float(y)) for _, x, y in coords] == [
        (500123.456 + i, y) for i, y in enumerate(ys)
    ]
    assert _inp_rows(text, "VERTICES") == [
        ["C1", "500123.456", "4649776.25"],
        ["C1", "500124.5", "4649776.75"],
    ]
    assert _inp_rows(text, "Polygons")[1] == ["S1", "500125.125", "4649777.0"]


def test_from_rain_data_takes_a_time_only_with_its_date_from_the_rain():
    from datetime import datetime

    rain = [datetime(2000, 1, 1, 6, 0), datetime(2000, 1, 1, 18, 0)]
    both = SWMMOptions.from_rain_data(rain)
    assert (both.start_date, both.start_time) == ("01/01/2000", "06:00:00")
    assert both.end_date is not None
    assert both.end_time is not None

    given = SWMMOptions.from_rain_data(rain, start_date="01/01/2000", end_date="01/01/2000")
    # The caller's dates keep the validated day window (00:00:00 to 23:59:00).
    assert (given.start_time, given.end_time) == ("00:00:00", "23:59:00")


def test_storage_surdepth_key_is_accepted():
    import swmmer.defaults as d

    row = d.StorageDefaults().to_inp_row("ST1", max_depth=3, constant=500, SurDepth=2.5)
    assert row.split()[8] == "2.5"


def test_unknown_override_key_raises(tmp_path: Path):
    gen = SWMMInputGenerator(
        options=SWMMOptions(start_date="01/01/2000", end_date="01/01/2000"),
        junctions={"J1": {"MaxDepht": 2.0}},
    )
    with pytest.raises(TypeError, match=r"JunctionDefaults row 'J1': unknown override keys"):
        gen.generate(tmp_path / "typo.inp")


@pytest.mark.parametrize(
    ("section", "name"),
    [("junctions", "J 1"), ("junctions", "J\t1"), ("junctions", ""), ("timeseries", "TS 1")],
)
def test_name_swmm_would_split_raises(tmp_path: Path, section: str, name: str):
    """SWMM splits fields on whitespace, so such a name would shift every later column."""
    gen = SWMMInputGenerator(
        options=SWMMOptions(start_date="01/01/2000", end_date="01/01/2000"), **{section: {name: {}}}
    )
    with pytest.raises(ValueError, match=f"{section} names must be non-empty"):
        gen.generate(tmp_path / "bad.inp")
    assert not (tmp_path / "bad.inp").exists()


@pytest.mark.parametrize(
    ("section", "entries"),
    [
        ("coverages", {"S1": {"LU 25 OTHER": 75}}),
        ("loadings", {"S1": {"T SS": 1}}),
        ("buildup", {"LU": {"T SS": {}}}),
        ("washoff", {"LU": {"T SS": {}}}),
    ],
)
def test_nested_name_swmm_would_split_raises(
    tmp_path: Path, section: str, entries: dict[str, object]
):
    """A split land use name in a coverage would add a second land use assignment."""
    gen = SWMMInputGenerator(
        options=SWMMOptions(start_date="01/01/2000", end_date="01/01/2000"), **{section: entries}
    )
    with pytest.raises(ValueError, match=f"{section} names must be non-empty"):
        gen.generate(tmp_path / "bad.inp")


def test_padded_nested_reference_is_accepted(tmp_path: Path):
    """Padding around a referenced land use still names it as one field."""
    gen = SWMMInputGenerator(
        options=SWMMOptions(start_date="01/01/2000", end_date="01/01/2000"),
        coverages={"S1": {" LU ": 75}},
    )
    assert gen.generate(tmp_path / "padded.inp").exists()


def test_name_with_a_space_swmm_keeps_is_accepted(tmp_path: Path):
    """SWMM splits only on space, tab, and line breaks, so a no-break space stays in the name."""
    name = "J" + chr(0xA0) + "1"
    gen = SWMMInputGenerator(
        options=SWMMOptions(start_date="01/01/2000", end_date="01/01/2000"),
        junctions={name: {}},
    )
    assert name in gen.generate(tmp_path / "nbsp.inp").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("section", "entries"),
    [
        ("dwf", {"J1": {"FLOW": {"BaselineFlow": 42}}}),
        ("curves", {"C1": {"Type": "PUMP1", "X": [0], "Y-Values": [1]}}),
        ("timeseries", {"TS1": {"Times": ["00:00"], "Value": [1]}}),
        ("patterns", {"P1": {"Multiplier": [1.0]}}),
        ("tags", {"J1": {"Tags": "x"}}),
        ("map_settings", {"Unit": "Meters"}),
    ],
)
def test_unknown_key_in_a_handwritten_section_raises(
    tmp_path: Path, section: str, entries: dict[str, object]
):
    gen = SWMMInputGenerator(
        options=SWMMOptions(start_date="01/01/2000", end_date="01/01/2000"),
        junctions={"J1": {}},
        **{section: entries},
    )
    with pytest.raises(TypeError, match=f"{section} .*: unknown keys"):
        gen.generate(tmp_path / "typo.inp")


@pytest.mark.parametrize("section", ["inflows", "dwf"])
@pytest.mark.parametrize("entry", [{"Constituent": "FLOW", "Baseline": 1.0}, {}])
def test_a_node_entry_without_constituent_keys_raises(
    tmp_path: Path, section: str, entry: dict[str, object]
):
    gen = SWMMInputGenerator(
        options=SWMMOptions(start_date="01/01/2000", end_date="01/01/2000"),
        junctions={"J1": {}},
        **{section: {"J1": entry}},
    )
    with pytest.raises(TypeError, match="keyed by node, then constituent"):
        gen.generate(tmp_path / "old.inp")


@pytest.mark.parametrize("section", ["subareas", "infiltration", "xsections"])
def test_entry_without_its_element_raises(tmp_path: Path, section: str):
    gen = SWMMInputGenerator(
        options=SWMMOptions(start_date="01/01/2000", end_date="01/01/2000"),
        **{section: {"X9": {}}},
    )
    with pytest.raises(ValueError, match=rf"{section} entries have no matching element: \['X9'\]"):
        gen.generate(tmp_path / "orphan.inp")


@pytest.mark.parametrize("section", ["pumps", "outlets"])
def test_xsection_of_a_pump_or_outlet_raises(tmp_path: Path, section: str):
    """SWMM gives these links no cross-section, so the entry would be dropped."""
    gen = SWMMInputGenerator(
        options=SWMMOptions(start_date="01/01/2000", end_date="01/01/2000"),
        junctions={"J1": {}, "J2": {}},
        xsections={"L1": {}},
        **{section: {"L1": {"InletNode": "J1", "OutletNode": "J2"}}},
    )
    with pytest.raises(
        ValueError, match=r"name pumps or outlets, which have no cross-section: \['L1'\]"
    ):
        gen.generate(tmp_path / "link.inp")


@pytest.mark.parametrize(
    ("section", "entries", "message"),
    [
        (
            "curves",
            {"C1": {"Type": "PUMP1", "X-Values": [0, 1], "Y-Values": [2]}},
            "2 X values but 1",
        ),
        ("timeseries", {"TS1": {"Times": ["00:00"], "Values": [1, 99]}}, "1 times but 2 values"),
    ],
)
def test_unequal_value_lists_raise(
    tmp_path: Path, section: str, entries: dict[str, object], message: str
):
    gen = SWMMInputGenerator(
        options=SWMMOptions(start_date="01/01/2000", end_date="01/01/2000"), **{section: entries}
    )
    with pytest.raises(ValueError, match=message):
        gen.generate(tmp_path / "unequal.inp")


def test_value_lists_may_be_iterators(tmp_path: Path):
    gen = SWMMInputGenerator(
        options=SWMMOptions(start_date="01/01/2000", end_date="01/01/2000"),
        curves={"C1": {"Type": "PUMP1", "X-Values": iter([0, 1]), "Y-Values": iter([1, 2])}},
        timeseries={"TS1": {"Times": iter(["00:00", "01:00"]), "Values": iter([1, 2])}},
    )
    lines = gen.generate(tmp_path / "iter.inp").read_text().splitlines()
    assert sum(line.startswith("C1 ") for line in lines) == 2
    assert sum(line.startswith("TS1 ") for line in lines) == 2


def test_key_read_in_another_branch_is_known():
    import swmmer.defaults as d

    row = d.RaingageDefaults().to_inp_row("RG1", source="TIMESERIES", filename="rain.dat")
    assert row.split()[-1] == "RG1"


def test_row_arguments_may_be_passed_by_keyword():
    import swmmer.defaults as d

    junction = d.JunctionDefaults()
    assert junction.to_inp_row(name="J1", MaxDepth=2) == junction.to_inp_row("J1", MaxDepth=2)
    buildup = d.BuildupDefaults()
    assert buildup.to_inp_row(landuse="LU", pollutant="TSS") == buildup.to_inp_row("LU", "TSS")
    with pytest.raises(TypeError, match=r"row 'J1': unknown override keys \['bogus'\]"):
        junction.to_inp_row(name="J1", bogus=1)


def test_every_row_builder_checks_its_keys():
    import swmmer.defaults as d

    builders = [c for c in vars(d).values() if isinstance(c, type) and "to_inp_row" in vars(c)]
    assert builders
    assert {c.__name__ for c in builders} == set(d._keys_read_by_rows())
    assert all(hasattr(c.to_inp_row, "__wrapped__") for c in builders)


def test_tabular_storage_needs_a_curve_name():
    import swmmer.defaults as d

    with pytest.raises(ValueError, match="curve name"):
        d.StorageDefaults().to_inp_row("ST1", max_depth=3, storage_curve="TABULAR")
    row = d.StorageDefaults().to_inp_row(
        "ST1", max_depth=3, storage_curve="TABULAR", coefficient="CRV"
    )
    assert row.split()[4:6] == ["TABULAR", "CRV"]


def test_numpy_bool_writes_yes_no():
    import numpy as np

    from swmmer.defaults import _format_value

    assert [_format_value(np.True_), _format_value(np.False_)] == ["YES", "NO"]


def test_floats_keep_ten_significant_digits():
    """A 0.5 mm drop between two inverts near 214 m survives to the INP text."""
    from swmmer.defaults import _format_value

    assert [_format_value(214.4567891), _format_value(214.4562891)] == [
        "214.4567891",
        "214.4562891",
    ]
    assert [_format_value(0.1), _format_value(6.63832e-05)] == ["0.1", "6.63832e-05"]


def test_inp_is_written_as_utf8_under_a_c_locale(tmp_path: Path):
    import os
    import subprocess
    import sys

    out = tmp_path / "utf8.inp"
    code = (
        "from swmmer import SWMMInputGenerator, SWMMOptions;"
        "SWMMInputGenerator(title='Se\\u00f1or model',"
        " options=SWMMOptions(start_date='01/01/2000', end_date='01/01/2000'))"
        f".generate({str(out)!r})"
    )
    env = {**os.environ, "LC_ALL": "C", "LANG": "C", "PYTHONUTF8": "0", "PYTHONCOERCECLOCALE": "0"}
    subprocess.run([sys.executable, "-c", code], env=env, check=True)
    assert "Se\u00f1or model" in out.read_bytes().decode("utf-8")


@pytest.mark.parametrize("key", ["pump_curve", "PumpCurve"])
def test_pump_curve_id_zero_is_kept(key):
    """A curve named 0 is a real curve; only a missing or empty one becomes SWMM's ideal pump."""
    from swmmer.defaults import PumpDefaults

    row = PumpDefaults().to_inp_row("P1", inlet_node="J1", outlet_node="O1", **{key: 0})
    assert row.split()[3] == "0"
    assert PumpDefaults().to_inp_row("P1", inlet_node="J1", outlet_node="O1").split()[3] == "*"


def test_failed_generate_keeps_the_existing_file(tmp_path: Path):
    target = tmp_path / "model.inp"
    target.write_text("previous model\n")
    gen = SWMMInputGenerator(
        options=SWMMOptions(start_date="01/01/2000", end_date="01/01/2000"),
        junctions={"J1": {}},
        dwf={"J1": {"FLOW": {"BaselineFlow": 1}}},
    )
    with pytest.raises(TypeError, match="unknown keys"):
        gen.generate(target)
    assert target.read_text() == "previous model\n"
    assert [p.name for p in tmp_path.iterdir()] == ["model.inp"]


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX file modes and symlinks")
def test_generate_writes_through_an_existing_link_and_keeps_its_mode(tmp_path: Path):
    real = tmp_path / "real.inp"
    real.write_text("previous model\n")
    real.chmod(0o600)
    link = tmp_path / "model.inp"
    link.symlink_to(real)
    SWMMInputGenerator(
        options=SWMMOptions(start_date="01/01/2000", end_date="01/01/2000")
    ).generate(link)
    assert link.is_symlink()
    assert "[OPTIONS]" in real.read_text()
    assert real.stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize("value", [None, float("nan"), np.float32("inf")])
def test_a_missing_value_in_a_row_raises(value):
    from swmmer.defaults import JunctionDefaults, TransectDefaults

    with pytest.raises(ValueError, match="JunctionDefaults row 'J'"):
        JunctionDefaults().to_inp_row("J", InvertElev=10, MaxDepth=value, PondedArea=200)
    if value is not None:  # a station list takes numbers only
        with pytest.raises(ValueError, match="TransectDefaults row 'T'"):
            TransectDefaults().to_inp_row("T", stations=[0, 1, 2], elevations=[1, value, 1])


def test_none_stays_where_a_row_gives_it_a_meaning():
    from swmmer.defaults import PumpDefaults, TransectDefaults

    pump = PumpDefaults().to_inp_row("P", inlet_node="J", outlet_node="O", pump_curve=None)
    assert pump.split()[3] == "*"  # an ideal pump
    transect = TransectDefaults().to_inp_row(
        "T", stations=[0, 1, 2], elevations=[1, 0, 1], x_left=None
    )
    assert transect.splitlines()[1].split()[3] == "0"  # the first station


def test_an_outfall_with_a_tide_gate_and_a_route_raises():
    from swmmer.defaults import OutfallDefaults

    with pytest.raises(ValueError, match="tide gate"):
        OutfallDefaults().to_inp_row("O", TideGate="YES", RouteTo="S1")
    assert OutfallDefaults().to_inp_row("O", TideGate="NO", RouteTo="S1").split()[-1] == "S1"


def test_storage_takes_a_surcharge_depth_and_refuses_a_ponded_area():
    from swmmer.defaults import StorageDefaults

    geometry = {"max_depth": 3, "constant": 500}
    row = StorageDefaults().to_inp_row("ST", surcharge_depth=1.5, **geometry)
    assert row.split()[8] == "1.5"
    # A junction's ponded_area is an area; a storage unit has none.
    with pytest.raises(TypeError, match="ponded_area"):
        StorageDefaults().to_inp_row("ST", ponded_area=1.5, **geometry)


def test_storage_needs_its_depth_and_area():
    from swmmer.defaults import StorageDefaults

    with pytest.raises(ValueError, match="storage 'P' needs MaxDepth"):
        StorageDefaults().to_inp_row("P", constant=200)
    with pytest.raises(ValueError, match="no area"):
        StorageDefaults().to_inp_row("P", max_depth=2)
    with pytest.raises(ValueError, match="needs Coefficient"):
        StorageDefaults().to_inp_row("P", max_depth=1, constant=5, coefficient=None)
    # A constant area adds nothing from the coefficient.
    row = StorageDefaults().to_inp_row("P", max_depth=2, constant=200).split()
    assert [float(v) for v in row[5:8]] == [0.0, 0.0, 200.0]


def test_weirs_and_orifices_have_no_flap_gate_by_default():
    from swmmer.defaults import OrificeDefaults, WeirDefaults

    ends = {"inlet_node": "J", "outlet_node": "O"}
    assert OrificeDefaults().to_inp_row("R", **ends).split()[6] == "NO"
    assert WeirDefaults().to_inp_row("W", **ends).split()[6] == "NO"


def test_a_subcatchment_without_slope_raises():
    from swmmer.defaults import SubcatchmentDefaults

    with pytest.raises(ValueError, match="subcatchment 'S' needs PercSlope"):
        SubcatchmentDefaults().to_inp_row("S", area=1, perc_imperv=0, width=100)


def test_a_cross_section_needs_the_dimensions_of_its_shape():
    from swmmer.defaults import XSectionDefaults

    with pytest.raises(ValueError, match="cross-section 'C' needs Geom1"):
        XSectionDefaults().to_inp_row("C")
    with pytest.raises(ValueError, match="RECT_OPEN cross-section 'C' needs a positive Geom2"):
        XSectionDefaults().to_inp_row("C", shape="RECT_OPEN", geom1=1)
    with pytest.raises(ValueError, match="bottom width or a side slope"):
        XSectionDefaults().to_inp_row("C", shape="TRAPEZOIDAL", geom1=1)
    with pytest.raises(ValueError, match="CUSTOM cross-section 'C' needs its shape curve"):
        XSectionDefaults().to_inp_row("C", shape="CUSTOM", geom1=1)
    with pytest.raises(ValueError, match="needs Geom2"):
        XSectionDefaults().to_inp_row("C", shape="RECT_OPEN", geom1=1, geom2=None)
    assert XSectionDefaults().to_inp_row("C", geom1=0.5).split()[1:3] == ["CIRCULAR", "0.5"]


def test_an_outlet_needs_its_coefficient():
    from swmmer.defaults import OutletDefaults, WeirDefaults

    ends = {"inlet_node": "J", "outlet_node": "O"}
    with pytest.raises(ValueError, match="outlet 'X' needs Qcoeff"):
        OutletDefaults().to_inp_row("X", **ends)
    # SWMM reads a TRAPEZOIDAL weir without EndCoeff as 0.
    assert WeirDefaults().to_inp_row("W", weir_type="TRAPEZOIDAL", **ends).split()[8] == "0"


def test_a_conduit_needs_its_length_and_groundwater_its_surface():
    from swmmer.defaults import ConduitDefaults, GroundwaterDefaults

    with pytest.raises(ValueError, match="conduit 'C' needs Length"):
        ConduitDefaults().to_inp_row("C", inlet_node="J", outlet_node="O")
    with pytest.raises(ValueError, match="groundwater 'S' needs Esurf"):
        GroundwaterDefaults().to_inp_row("S", aquifer="A", node="J")


def test_from_rain_data_runs_a_day_past_the_last_rain_interval():
    from datetime import datetime

    rain = [datetime(2000, 1, 1, 0, 0), datetime(2000, 1, 1, 0, 6)]
    options = SWMMOptions.from_rain_data(rain)
    assert (options.end_date, options.end_time) == ("01/02/2000", "00:12:00")


def test_from_rain_data_takes_the_recording_step_from_the_shortest_gap():
    from datetime import datetime

    rain = [datetime(2000, 1, 1, 0, 0), datetime(2000, 1, 1, 0, 15), datetime(2000, 1, 2)]
    options = SWMMOptions.from_rain_data(rain, sim_tail_hours=0)
    assert (options.end_date, options.end_time) == ("01/02/2000", "00:15:00")
    one = [datetime(2000, 1, 1)]
    covered = SWMMOptions.from_rain_data(one, end_date="01/02/2000", validate_overlap=True)
    assert covered.start_time == "00:00:00"
    with pytest.raises(ValueError, match="no length"):
        SWMMOptions.from_rain_data(one, sim_tail_hours=0)
    # SWMM takes H:MM and decimal hours.
    assert SWMMOptions.from_rain_data(rain[:2], start_time="00:00", validate_overlap=True)
    assert SWMMOptions.from_rain_data(rain[:2], start_time="0.1", validate_overlap=True)


def test_from_rain_data_checks_a_window_given_by_times_alone():
    from datetime import datetime

    rain = [datetime(2000, 1, 1, 0, 0), datetime(2000, 1, 1, 0, 6)]
    with pytest.raises(ValueError, match="no rain"):
        SWMMOptions.from_rain_data(
            rain, start_time="01:00:00", end_time="02:00:00", validate_overlap=True
        )


def test_a_timeseries_rain_gage_refuses_rain_units():
    from swmmer.defaults import RaingageDefaults

    with pytest.raises(ValueError, match="model's units"):
        RaingageDefaults().to_inp_row("RG", source="TIMESERIES", timeseries="TS", rain_units="MM")
    with pytest.raises(ValueError, match="model's units"):
        RaingageDefaults(rain_units="IN").to_inp_row("RG", source="TIMESERIES", timeseries="TS")
    assert RaingageDefaults().to_inp_row("RG", source="TIMESERIES", timeseries="TS").endswith("TS")


def test_a_losses_row_keeps_its_regulators_flap_gate(tmp_path: Path):
    gen = SWMMInputGenerator(
        options=SWMMOptions(start_date="01/01/2000", end_date="01/02/2000"),
        orifices={"R": {"inlet_node": "J", "outlet_node": "O", "flap_gate": "YES"}},
        xsections={"R": {"geom1": 0.3}},
        losses={"r": {"inlet": 0.1}},
    )
    rows = _inp_rows(gen.generate(tmp_path / "losses.inp").read_text(), "LOSSES")
    assert rows[0][4] == "YES"
