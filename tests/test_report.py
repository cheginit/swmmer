"""Read continuity errors, summary tables, and warnings from SWMM reports."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from swmmer import SWMMResults, read_report, run_swmm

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
