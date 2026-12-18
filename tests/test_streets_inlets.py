"""SWMM 5.2 streets and inlets: [STREETS], STREET cross-sections, [INLETS], [INLET_USAGE]."""

from __future__ import annotations

from typing import Any

import pytest

from swmmer import NodeAttr, SWMMInputGenerator, SWMMOptions, SWMMResults, read_report, run_swmm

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


_DESIGNS: dict[str, dict[str, Any]] = {
    "Grate": {"InletType": "GRATE", "Length": 0.6, "Width": 0.6, "GrateType": "P_BAR-50"},
    "Generic": {
        "InletType": "GRATE",
        "Length": 0.6,
        "Width": 0.6,
        "GrateType": "GENERIC",
        "OpenArea": 0.5,
        "SplashVelocity": 1.2,
    },
    "Curb": {"InletType": "CURB", "Length": 1.5, "Height": 0.1, "ThroatType": "INCLINED"},
    "Combo": {
        "InletType": "COMBINATION",
        "Grate": {"Length": 0.6, "Width": 0.6, "GrateType": "CURVED_VANE"},
        "Curb": {"Length": 1.5, "Height": 0.1, "ThroatType": "HORIZONTAL"},
    },
    "Slot": {"InletType": "SLOTTED", "Length": 3.0, "Width": 0.05},
    "DropGrate": {
        "InletType": "DROP_GRATE",
        "Length": 0.6,
        "Width": 0.6,
        "GrateType": "RETICULINE",
    },
    "DropCurb": {"InletType": "DROP_CURB", "Length": 1.0, "Height": 0.1},
    "Custom": {"InletType": "CUSTOM", "Curve": "Half"},
}
_CHANNEL = {"Shape": "TRAPEZOIDAL", "Geom1": 0.5, "Geom2": 0.5, "Geom3": 2.0, "Geom4": 2.0}


def _inlet_model() -> SWMMInputGenerator:
    """One conduit per inlet design: a street, or a channel for drop inlets.

    Each runs from surface node A_<design> to junction B_<design>, which drains by pipe
    P_<design> to outfall D_<design>.  The inlet sends what it captures to outfall
    C_<design>.
    """
    base = _street_model()
    gen = _street_model(
        subcatchments={},
        subareas={},
        infiltration={},
        junctions={},
        outfalls={},
        conduits={},
        xsections={},
        inlets={name: dict(props) for name, props in _DESIGNS.items()},
        curves={"Half": {"Type": "DIVERSION", "X-Values": [0.0, 1000.0], "Y-Values": [0.0, 500.0]}},
    )
    for name, design in _DESIGNS.items():
        gen.subcatchments[f"S_{name}"] = {**base.subcatchments["S1"], "outlet": f"A_{name}"}
        gen.subareas[f"S_{name}"] = {}
        gen.infiltration[f"S_{name}"] = {}
        gen.junctions |= {
            f"A_{name}": dict(base.junctions["A1"]),
            f"B_{name}": {"invert_elev": 9.5, "max_depth": 1.0},
        }
        gen.outfalls |= {f"C_{name}": {"invert_elev": 5.0}, f"D_{name}": {"invert_elev": 9.0}}
        gen.conduits |= {
            name: {"inlet_node": f"A_{name}", "outlet_node": f"B_{name}", "length": 50.0},
            f"P_{name}": {"inlet_node": f"B_{name}", "outlet_node": f"D_{name}", "length": 50.0},
        }
        drop = design["InletType"].startswith("DROP")
        gen.xsections[name] = dict(_CHANNEL) if drop else {"Shape": "STREET", "Geom1": "Road"}
        gen.xsections[f"P_{name}"] = {"geom1": 0.6}
        gen.inlet_usage[name] = {
            "Inlet": name,
            "CaptureNode": f"C_{name}",
            "NumInlets": 2.0,
            "PctClogged": 10.0,
            "MaxFlow": 0.0,
            "LocalDepression": 0.02,
            "LocalWidth": 0.6,
            "Placement": "ON_GRADE",
        }
    gen.inlet_usage["Grate"]["Placement"] = "ON_SAG"
    gen.inlet_usage["Generic"]["Placement"] = "AUTOMATIC"
    return gen


def test_every_inlet_type_runs_and_captures_flow(tmp_path):
    rpt, out = run_swmm(_inlet_model().generate(tmp_path / "model.inp"))
    with SWMMResults(out) as res:
        captured = {
            name: res.node_series(f"C_{name}", NodeAttr.TOTAL_INFLOW).max() for name in _DESIGNS
        }
    assert all(flow > 0 for flow in captured.values()), captured
    report = read_report(rpt)
    assert abs(report.continuity["flow_routing"]) < 1
    # SWMM reports capture for inlets in street conduits.
    table = report.tables["Street Flow Summary"]
    capture = dict(zip(table.names, table.column(6)))  # peak flow capture, percent
    assert set(capture) == {"Grate", "Generic", "Curb", "Combo", "Slot", "Custom"}
    assert all(0 < pct < 100 for pct in capture.values()), capture


def test_an_inlet_on_a_street_ending_at_an_outfall_keeps_continuity(tmp_path):
    gen = _street_model(
        outfalls={"B1": {"invert_elev": 9.5}, "C1": {"invert_elev": 5.0}},
        inlets={"Grate": dict(_DESIGNS["Grate"])},
        inlet_usage={"ST1": {"Inlet": "Grate", "CaptureNode": "C1"}},
    )
    report = read_report(run_swmm(gen.generate(tmp_path / "model.inp"))[0])
    assert abs(report.continuity["flow_routing"]) < 1
    assert 0 < report.tables["Street Flow Summary"].column(6)[0] < 100


def test_inlets_round_trip(tmp_path):
    gen = _inlet_model()
    read, text = _round_trip(gen, tmp_path)
    assert read.inlets == _DESIGNS
    assert read.inlet_usage == gen.inlet_usage
    # A COMBINATION is a GRATE and a CURB line under one name.
    assert "\nCombo            GRATE        0.6        0.6        CURVED_VANE\n" in text
    assert "\nCombo            CURB         1.5        0.1        HORIZONTAL\n" in text


def test_inlet_rows_keep_only_what_swmm_reads(tmp_path):
    model = tmp_path / "model.inp"
    text = _inlet_model().generate(model).read_text()
    model.write_text(
        text.replace("CURVED_VANE", "CURVED_VANE 0.5 2").replace(
            "DropCurb         DROP_CURB    1          0.1", "DropCurb DROP_CURB 1 0.1 VERTICAL"
        )
    )
    read = SWMMInputGenerator.from_inp(model)
    assert read.inlets["Combo"] == _DESIGNS["Combo"]
    assert read.inlets["DropCurb"] == _DESIGNS["DropCurb"]


@pytest.mark.parametrize(
    ("rows", "match"),
    [
        ("G GRATE 1 1 P_BAR-50\nG GRATE 1 1 P_BAR-30", "lists 'G' GRATE twice"),
        ("G GRATE 1 1 P_BAR-50\nG SLOTTED 1 1", "only GRATE and CURB combine"),
        ("G GUTTER 1 1", "has type 'GUTTER'"),
    ],
)
def test_inlet_rows_the_generator_cannot_hold_raise(tmp_path, rows, match):
    model = tmp_path / "model.inp"
    model.write_text(_street_model().generate(model).read_text() + f"\n[INLETS]\n{rows}\n")
    with pytest.raises(ValueError, match=match):
        SWMMInputGenerator.from_inp(model)


def _misuse(change: Any) -> SWMMInputGenerator:
    gen = _inlet_model()
    change(gen)
    return gen


@pytest.mark.parametrize(
    ("change", "match"),
    [
        (
            lambda g: g.inlet_usage["Grate"].update(Inlet="Nope"),
            r"inlet_usage entries name inlets that are not defined: \['Nope'\]",
        ),
        (
            lambda g: g.inlet_usage["Grate"].update(CaptureNode="Nowhere"),
            r"capture nodes that are not defined: \['Nowhere'\]",
        ),
        (
            lambda g: g.inlet_usage.update(X9={"Inlet": "Grate", "CaptureNode": "C_Grate"}),
            r"links that are not conduits: \['X9'\]",
        ),
        (
            lambda g: g.xsections.update(Grate=dict(_CHANNEL)),
            r"conduit shape cannot hold them: \['GRATE in TRAPEZOIDAL Grate'\]",
        ),
        (
            lambda g: g.xsections.update(DropCurb={"Shape": "STREET", "Geom1": "Road"}),
            r"\['DROP_CURB in STREET DropCurb'\]",
        ),
        (
            lambda g: g.curves["Half"].update(Type="STORAGE"),
            r"CUSTOM inlets need a curve, DIVERSION or RATING where placed: \['Custom'\]",
        ),
        (
            lambda g: g.inlets["Custom"].update(Curve="Nope") or g.inlet_usage.pop("Custom"),
            r"need a curve, DIVERSION or RATING where placed: \['Custom'\]",
        ),
        (lambda g: g.inlets["Grate"].update(Height=0.1), r"SWMM does not read \['Height'\]"),
        (lambda g: g.inlets["Grate"].update(OpenArea=0.5), "only for a GENERIC grate"),
        (lambda g: g.inlets["Generic"].update(GrateType="GENERIC_2"), "grate type 'GENERIC_2'"),
        (lambda g: g.inlets["Generic"].pop("OpenArea"), "needs OpenArea"),
        (lambda g: g.inlets["Combo"].pop("Curb"), "needs a grate dict and a curb dict"),
        (lambda g: g.inlets["Grate"].update(InletType="GUTTER"), "has type 'GUTTER'"),
        (lambda g: g.inlet_usage["Grate"].update(Placement="AUTO"), "placement 'AUTO'"),
    ],
)
def test_an_inlet_swmm_would_refuse_or_drop_raises(tmp_path, change, match):
    with pytest.raises((TypeError, ValueError), match=match):
        _misuse(change).generate(tmp_path / "model.inp")


def test_an_unplaced_custom_inlet_may_name_any_curve(tmp_path):
    # SWMM checks a CUSTOM inlet's curve type only where the inlet is placed.
    gen = _inlet_model()
    gen.curves["Half"]["Type"] = "STORAGE"
    del gen.inlet_usage["Custom"]
    run_swmm(gen.generate(tmp_path / "model.inp"))


def test_names_match_in_any_case(tmp_path):
    # SWMM matches names in any case, so the engine runs these references.
    gen = _inlet_model()
    gen.xsections["Grate"]["Geom1"] = "ROAD"
    gen.inlet_usage["grate"] = gen.inlet_usage.pop("Grate")
    gen.inlet_usage["grate"] |= {"Inlet": "GRATE", "CaptureNode": "c_grate"}
    gen.inlets["Custom"]["Curve"] = "half"
    rpt, _ = run_swmm(gen.generate(tmp_path / "model.inp"))
    capture = read_report(rpt).tables["Street Flow Summary"]
    assert dict(zip(capture.names, capture.column(6)))["Grate"] > 0


def test_grate_types_match_whole_and_in_any_case(tmp_path):
    def captured(grate_type: str) -> float:
        gen = _inlet_model()
        gen.inlets["Grate"] |= {"Length": 0.3, "Width": 0.3, "GrateType": grate_type}
        gen.inlet_usage["Grate"]["Placement"] = "ON_GRADE"  # splash-over depends on the type
        rpt, _ = run_swmm(gen.generate(tmp_path / f"{grate_type}.inp"))
        table = read_report(rpt).tables["Street Flow Summary"]
        return dict(zip(table.names, table.column(6)))["Grate"]

    assert captured("P_BAR-50X100") != captured("P_BAR-50")
    model = tmp_path / "model.inp"
    model.write_text(_inlet_model().generate(model).read_text().replace("GENERIC ", "generic "))
    read = SWMMInputGenerator.from_inp(model)
    assert read.inlets["Generic"] == {**_DESIGNS["Generic"], "GrateType": "generic"}
    run_swmm(read.generate(tmp_path / "again.inp"))
