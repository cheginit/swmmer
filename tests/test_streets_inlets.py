"""SWMM 5.2 streets and inlets: [STREETS], STREET cross-sections, [INLETS], [INLET_USAGE]."""

from __future__ import annotations

from typing import Any

import pytest

from swmmer import SWMMInputGenerator, SWMMOptions, read_report, run_swmm

_ROAD = {
    "CrownWidth": 6.0,
    "CurbHeight": 0.15,
    "CrossSlope": 2.0,
    "Roughness": 0.016,
    "GutterDepression": 0.05,
    "GutterWidth": 0.6,
    "Sides": 1.0,
    "BackingWidth": 3.0,
    "BackingSlope": 4.0,
    "BackingRoughness": 0.03,
}


def _street_model(**sections: Any) -> SWMMInputGenerator:
    """Runoff from S1 onto street ST1, from surface node A1 to outfall B1."""
    kwargs: dict[str, Any] = {
        "options": SWMMOptions(start_date="01/01/2000", end_date="01/01/2000", end_time="03:00:00"),
        "raingages": {"RG1": {"format": "INTENSITY", "interval": "0:10", "source": "TIMESERIES"}},
        "timeseries": {"RG1": [("0:00", 0.0), ("0:10", 50.0), ("1:00", 50.0), ("1:10", 0.0)]},
        "subcatchments": {
            "S1": {
                "raingage": "RG1",
                "outlet": "A1",
                "area": 1.0,
                "perc_imperv": 90,
                "width": 100,
                "perc_slope": 1,
            }
        },
        "subareas": {"S1": {}},
        "infiltration": {"S1": {}},
        "junctions": {"A1": {"invert_elev": 10.0, "max_depth": 1.0}},
        "outfalls": {"B1": {"invert_elev": 9.5}},
        "conduits": {"ST1": {"inlet_node": "A1", "outlet_node": "B1", "length": 50.0}},
        "xsections": {"ST1": {"Shape": "STREET", "Geom1": "Road"}},
        "streets": {"Road": dict(_ROAD)},
    }
    kwargs.update(sections)
    return SWMMInputGenerator(**kwargs)


def _round_trip(gen: SWMMInputGenerator, tmp_path) -> tuple[SWMMInputGenerator, str]:
    """Read ``gen``'s file back; reading what that writes gives the same model and file."""
    first = gen.generate(tmp_path / "first.inp")
    read = SWMMInputGenerator.from_inp(first)
    second = read.generate(tmp_path / "second.inp")
    again = SWMMInputGenerator.from_inp(second)
    assert again == read
    assert second.read_text() == first.read_text()
    return read, first.read_text()


def test_a_street_conduit_runs_and_reports_its_flow(tmp_path):
    rpt, _ = run_swmm(_street_model().generate(tmp_path / "model.inp"))
    table = read_report(rpt).tables["Street Flow Summary"]
    assert table.names == ["ST1"]
    assert table.column(0)[0] > 0  # peak flow


def test_streets_round_trip(tmp_path):
    gen = _street_model(streets={"Road": dict(_ROAD), "Lane": {"CrownWidth": 3.0}})
    gen.streets["Lane"] |= {"CurbHeight": 0.1, "CrossSlope": 1.5, "Roughness": 0.015}
    read, text = _round_trip(gen, tmp_path)
    assert read.streets["Road"] == _ROAD
    assert read.xsections["ST1"] == {"Shape": "STREET", "Geom1": "Road"}
    assert "\nST1              STREET       Road\n" in text
    # Left out, the trailing columns take SWMM's defaults.
    assert read.streets["Lane"]["Sides"] == 2


def test_a_street_row_keeps_only_what_swmm_reads(tmp_path):
    model = tmp_path / "model.inp"
    model.write_text(
        _street_model()
        .generate(model)
        .read_text()
        .replace("STREET       Road", "STREET       Road 0 0 0 1")
    )
    assert SWMMInputGenerator.from_inp(model).xsections["ST1"] == {
        "Shape": "STREET",
        "Geom1": "Road",
    }


def test_a_street_name_matches_in_any_case(tmp_path):
    # SWMM matches names in any case.
    gen = _street_model(xsections={"ST1": {"Shape": "STREET", "Geom1": "ROAD"}})
    run_swmm(gen.generate(tmp_path / "model.inp"))


@pytest.mark.parametrize(
    ("sections", "match"),
    [
        ({"streets": {}}, r"STREET cross-sections name streets that are not defined: \['Road'\]"),
        (
            {
                "weirs": {"W1": {"inlet_node": "A1", "outlet_node": "B1"}},
                "xsections": {
                    "ST1": {"Shape": "STREET", "Geom1": "Road"},
                    "W1": {"Shape": "STREET", "Geom1": "Road"},
                },
            },
            r"STREET cross-sections belong to conduits only: \['W1'\]",
        ),
        (
            {"xsections": {"ST1": {"Shape": "STREET", "Geom1": "Road", "Barrels": 2}}},
            r"SWMM ignores \['Barrels'\]",
        ),
        ({"streets": {"Road": {"CrownWidth": 6.0}}}, "needs CurbHeight, CrossSlope, Roughness"),
    ],
)
def test_a_street_swmm_would_refuse_raises(tmp_path, sections, match):
    with pytest.raises(ValueError, match=match):
        _street_model(**sections).generate(tmp_path / "model.inp")
