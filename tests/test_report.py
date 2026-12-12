"""Read continuity errors, summary tables, and warnings from SWMM reports."""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pytest

from swmmer import SWMMInputGenerator, SWMMOptions, SWMMResults, read_report, run_swmm

_EXAMPLE1 = Path(__file__).parent / "data" / "swmmer" / "test_example1.inp"

pytestmark = pytest.mark.usefixtures("engine")


@pytest.fixture(scope="module")
def report_path(tmp_path_factory):
    inp = tmp_path_factory.mktemp("report") / "ex1.inp"
    # INPUT YES adds the input summaries, which print their header above one rule.
    inp.write_text(_EXAMPLE1.read_text().replace("INPUT      NO", "INPUT      YES"))
    rpt, _ = run_swmm(inp)
    return rpt


def test_continuity_errors_match_the_report_lines(report_path):
    report = read_report(report_path)
    printed = re.findall(r"Continuity Error \(%\) \.+\s+(-?\d+\.\d+)", report_path.read_text())
    assert report.continuity == {
        "runoff_quantity": float(printed[0]),
        "flow_routing": float(printed[2]),
    }
    assert set(report.quality_continuity) == {"runoff_quality", "quality_routing"}
    assert len(report.quality_continuity["quality_routing"]) == 2


def test_every_summary_table_is_read(report_path):
    text = report_path.read_text()
    report = read_report(report_path)
    titles = re.findall(r"^\s+\*+\n\s+(\w[\w ]+ Summary)\n\s+\*+$", text, re.MULTILINE)
    with_tables = [t for t in titles if t != "Routing Time Step Summary"]
    assert list(report.tables) == with_tables
    assert len(report.tables["Node Summary"].names) == 14
    assert len(report.tables["Link Summary"].names) == 13


def _printed_row(text: str, title: str, name: str) -> list[str]:
    """The cells after ``name`` on its row of the table titled ``title``, as printed."""
    table = text[text.index(title) :]
    return re.search(rf"(?m)^\s+{name}\s+(.*)$", table).group(1).split()


def test_table_columns_read_as_numbers(report_path):
    # The engine's last digits differ between platforms, so the report is the reference.
    text = report_path.read_text()
    tables = read_report(report_path).tables
    depth = tables["Node Depth Summary"]
    row = depth.names.index("10")
    printed = _printed_row(text, "Node Depth Summary", "10")
    assert depth.rows[row] == printed
    assert depth.column(2)[row] == pytest.approx(float(printed[2]))
    # The hr:min cell of the time of the maximum, in hours.
    hours, minutes = printed[5].split(":")
    assert depth.column(5)[row] == pytest.approx(int(hours) + int(minutes) / 60)
    system = _printed_row(text, "Outfall Loading Summary", "System")
    assert tables["Outfall Loading Summary"].totals["System"] == system
    with pytest.raises(ValueError, match="could not convert"):
        depth.column(0)  # the node type


def test_warnings_are_listed(tmp_path):
    # Node 10 at node 9's elevation leaves conduit 1 flat.
    text = re.sub(r"(?m)^10 (\s+)995 ", r"10 \g<1>1000", _EXAMPLE1.read_text())
    inp = tmp_path / "flat.inp"
    inp.write_text(text)
    rpt, _ = run_swmm(inp)
    assert read_report(rpt).warnings == ["WARNING 04: minimum elevation drop used for Conduit 1"]


def test_quality_continuity_reads_every_pollutant(tmp_path):
    # Six pollutants print in two blocks of at most five, and a 20-character name
    # touches the banner's stars.
    text = _EXAMPLE1.read_text()
    tss = next(line for line in text.splitlines() if line.startswith("TSS "))
    names = ["TotalSuspendedSolids", "P3", "P4", "P5"]
    extra = "".join(tss.replace("TSS", name, 1) + "\n" for name in names)
    inp = tmp_path / "six.inp"
    inp.write_text(text.replace(tss + "\n", tss + "\n" + extra))
    rpt, out = run_swmm(inp)
    quality = read_report(rpt).quality_continuity
    printed = re.findall(r"(?m)^\s+Continuity Error \(%\) \.+(.*)$", rpt.read_text())
    routing = [float(v) for line in printed[-2:] for v in line.split()]
    assert quality["quality_routing"] == routing
    assert len(quality["runoff_quality"]) == 6
    with SWMMResults(out) as res:
        assert res.pollutant_names == ["TSS", *names, "Lead"]


def test_blank_cells_stay_in_their_columns(tmp_path):
    # SWMM leaves velocity and full flow blank for weirs and orifices; the depth ratio
    # stays in the last column for every link.
    nodes = {"J1": 10, "J2": 9.5, "J3": 9.2}
    gen = SWMMInputGenerator(
        options=SWMMOptions(start_date="01/01/2000", end_date="01/01/2000", end_time="06:00:00"),
        junctions={n: {"invert_elev": z, "max_depth": 3} for n, z in nodes.items()},
        outfalls={"O1": {"invert_elev": 9}},
        conduits={"C1": {"inlet_node": "J1", "outlet_node": "J2", "length": 100}},
        weirs={"W1": {"inlet_node": "J2", "outlet_node": "J3", "crest_height": 0.2}},
        orifices={"R1": {"inlet_node": "J3", "outlet_node": "O1"}},
        xsections={"C1": {"geom1": 0.5}, "W1": {"geom1": 0.5, "geom2": 1.0}, "R1": {"geom1": 0.3}},
    )
    rpt, _ = run_swmm(gen.generate(tmp_path / "mixed.inp"))
    report = read_report(rpt)
    flows = report.tables["Link Flow Summary"]
    weir = flows.rows[flows.names.index("W1")]
    assert weir[4] is None
    assert weir[5] is None
    assert weir[6] is not None
    assert len({len(row) for row in flows.rows}) == 1
    # The run ends with the note "No conduits were surcharged." and no table.
    assert "Conduit Surcharge Summary" not in report.tables


def test_a_long_name_keeps_its_row_in_columns(tmp_path):
    # SWMM pads names to 20 characters, so a longer one pushes its row right.
    long_name = "W" * 31
    nodes = {"J1": 10, "J2": 9.5, "J3": 9.2}
    gen = SWMMInputGenerator(
        options=SWMMOptions(start_date="01/01/2000", end_date="01/01/2000", end_time="06:00:00"),
        junctions={n: {"invert_elev": z, "max_depth": 3} for n, z in nodes.items()},
        outfalls={"O1": {"invert_elev": 9}},
        conduits={
            "C1": {"inlet_node": "J1", "outlet_node": "J2", "length": 100},
            "C2": {"inlet_node": "J3", "outlet_node": "O1", "length": 100},
        },
        weirs={long_name: {"inlet_node": "J2", "outlet_node": "J3", "crest_height": 0.2}},
        xsections={
            "C1": {"geom1": 0.5},
            "C2": {"geom1": 0.5},
            long_name: {"geom1": 0.5, "geom2": 1.0},
        },
    )
    rpt, _ = run_swmm(gen.generate(tmp_path / "long.inp"))
    flows = read_report(rpt).tables["Link Flow Summary"]
    weir = flows.rows[flows.names.index(long_name)]
    assert weir[0] == "WEIR"
    assert weir[4] is None
    assert weir[6] is not None


def test_a_balance_error_given_as_a_volume_stays_in_its_column(tmp_path):
    # J2 receives nothing, so SWMM prints its balance error in liters.
    gen = SWMMInputGenerator(
        options=SWMMOptions(start_date="01/01/2000", end_date="01/01/2000", end_time="06:00:00"),
        raingages={"R": {"interval": "0:15", "source": "TIMESERIES", "timeseries": "TS"}},
        timeseries={"TS": {"times": ["0:00", "1:00", "2:00"], "values": [20, 20, 0]}},
        subcatchments={
            "S": {"raingage": "R", "outlet": "J1", "area": 1, "perc_imperv": 50, "width": 100}
            | {"perc_slope": 1}
        },
        junctions={"J1": {"invert_elev": 10, "max_depth": 3}, "J2": {"invert_elev": 10.5}},
        outfalls={"O": {"invert_elev": 9}},
        conduits={
            "C1": {"inlet_node": "J1", "outlet_node": "O", "length": 100},
            "C2": {"inlet_node": "J2", "outlet_node": "J1", "length": 50},
        },
        xsections={"C1": {"geom1": 0.5}, "C2": {"geom1": 0.3}},
    )
    rpt, _ = run_swmm(gen.generate(tmp_path / "dead.inp"))
    table = read_report(rpt).tables["Node Inflow Summary"]
    live, dead = (table.rows[table.names.index(n)] for n in ("J1", "J2"))
    assert len(dead) == len(live)
    assert dead[-1] == "0.000 ltr"
    errors = table.column(len(live) - 1)
    assert np.isnan(errors[table.names.index("J2")])
    assert np.isfinite(errors[table.names.index("J1")])


def test_numbers_that_fill_their_fields_split():
    from swmmer.report import _tokens

    row = b"  J1                   JUNCTION   9000.00120000.00     0  01:15"
    assert [text for *_, text in _tokens(row)] == [
        b"J1",
        b"JUNCTION",
        b"9000.00",
        b"120000.00",
        b"0",
        b"01:15",
    ]
    assert _tokens(b"  1.002.00             JUNCTION   1.00")[0][2] == b"1.002.00"
    # A rain gage named gal, in the middle of a Subcatchment Summary row.
    gage = [text for *_, text in _tokens(b"  S1   1.00   100.00   50.00   1.0000   gal   J1")]
    assert gage[-2:] == [b"gal", b"J1"]
