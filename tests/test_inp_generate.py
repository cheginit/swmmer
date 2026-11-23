"""Coverage + behavioral tests for SWMMInputGenerator.generate across all sections."""

from __future__ import annotations

from pathlib import Path

import pytest

from swmmer import SWMMInputGenerator, SWMMOptions, plot


def _full_generator() -> SWMMInputGenerator:
    """A generator with every simple section populated (empty props use defaults)."""
    return SWMMInputGenerator(
        title="Coverage Model",
        options=SWMMOptions(start_date="01/01/2000", end_date="01/02/2000"),
        raingages={"RG1": {}},
        subcatchments={"S1": {}},
        subareas={"S1": {}},
        infiltration={"S1": {}},
        junctions={"J1": {}},
        outfalls={"O1": {}},
        storage={"ST1": {}},
        conduits={"C1": {}},
        pumps={"P1": {}},
        orifices={"OR1": {}},
        weirs={"W1": {}},
        outlets={"OL1": {}},
        xsections={"C1": {}},
        losses={"C1": {}},
        inflows={"J1": {}},
        dwf={"J1": {}},
        pollutants={"TSS": {}},
        landuses={"L1": {}},
        aquifers={"A1": {}},
        groundwater={"S1": {}},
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
    conduits = {f"C{i}": {} for i in range(50, 0, -1)}
    weirs = {"W2": {}, "W1": {}}
    orifices = {"OR2": {}, "OR1": {}}
    gen = SWMMInputGenerator(
        options=SWMMOptions(start_date="01/01/2000", end_date="01/01/2000"),
        conduits=conduits,
        weirs=weirs,
        orifices=orifices,
    )
    block = gen.generate(tmp_path / "order.inp").read_text().split("[XSECTIONS]")[1].split("\n[")[0]
    rows = [
        line.split()[0] for line in block.splitlines() if line.strip() and not line.startswith(";")
    ]
    assert rows == [*conduits, *weirs, *orifices]


def _section_rows(text: str, section: str) -> list[list[str]]:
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
        subcatchments={"S1": {}},
        weirs=sections.get("weirs", {"W1": {"inlet_node": "J1", "outlet_node": "O1"}}),
        subareas=sections.get("subareas", {}),
    )
    text = gen.generate(tmp_path / "units.inp").read_text()
    return {s: _section_rows(text, s) for s in ("OPTIONS", "SUBAREAS", "INFILTRATION", "WEIRS")}


@pytest.mark.parametrize(
    ("flow_units", "s_imperv_perv", "horton_rates", "weir_coeff", "min_surfarea"),
    [
        ("CFS", (0.05, 0.1), (3.0, 0.5), 3.3328, 12.566),
        ("LPS", (1.27, 2.54), (76.2, 12.7), 1.84, 1.167),
    ],
)
def test_unit_bearing_defaults_follow_flow_units(
    tmp_path: Path, flow_units, s_imperv_perv, horton_rates, weir_coeff, min_surfarea
):
    """Inch-valued defaults become mm in SI models; SI-valued ones become US in US models."""
    rows = _unit_model(tmp_path, flow_units=flow_units)
    assert [float(v) for v in rows["SUBAREAS"][0][3:5]] == pytest.approx(s_imperv_perv)
    assert [float(v) for v in rows["INFILTRATION"][0][1:3]] == pytest.approx(horton_rates)
    assert float(rows["WEIRS"][0][5]) == pytest.approx(weir_coeff, abs=1e-4)
    options = dict(row for row in rows["OPTIONS"] if len(row) == 2)
    assert float(options["MIN_SURFAREA"]) == pytest.approx(min_surfarea)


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
