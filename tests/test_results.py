"""Coverage tests for SWMMResults accessors not exercised by the e2e suite."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from swmmer import (
    LinkAttr,
    NodeAttr,
    SubcatchAttr,
    SWMMResults,
    SystemAttr,
    run_swmm,
)

_OUT = Path(__file__).parent / "data" / "swmmer" / "test_example1.out"


pytestmark = pytest.mark.usefixtures("engine")


@pytest.fixture
def res():
    with SWMMResults(_OUT) as r:
        yield r


def test_time_axes_aligned(res: SWMMResults):
    n = len(res.times_hours)
    assert n > 0
    assert len(res.times) == n
    assert len(res.times64) == n
    assert res.times_hours[0] < res.times_hours[-1]


def test_named_node_and_link_helpers(res: SWMMResults):
    node = res.node_names[0]
    link = res.link_names[0]
    shape = res.times_hours.shape
    assert res.node_volume(node).shape == shape
    assert res.node_inflow(node).shape == shape
    assert res.node_flooding(node).shape == shape
    assert res.link_flow(link).shape == shape


def test_subcatchment_series(res: SWMMResults):
    sub = res.subcatchment_names[0]
    series = res.subcatchment_series(sub, SubcatchAttr.RUNOFF)
    assert series.shape == res.times_hours.shape
    assert (series >= 0).all()


def test_snapshot_readers(res: SWMMResults):
    """Single-period snapshots across all elements / all attributes."""
    assert res.node_attribute(NodeAttr.DEPTH, 0).shape == (len(res.node_names),)
    assert res.link_attribute(LinkAttr.FLOW, 0).shape == (len(res.link_names),)
    # per-element, all-attributes vectors at a period
    assert res.node_result(res.node_names[0], 0).size > 0
    assert res.link_result(res.link_names[0], 0).size > 0
    assert res.system_result(0).size > 0


def test_to_pandas_link_and_subcatchment(res: SWMMResults):
    pd = pytest.importorskip("pandas")
    df_link = res.to_pandas(LinkAttr.FLOW, element_type="link")
    assert list(df_link.columns) == res.link_names
    assert len(df_link) == len(res.times64)
    df_sub = res.to_pandas(SubcatchAttr.RUNOFF, element_type="subcatchment")
    assert isinstance(df_sub, pd.DataFrame)
    assert len(df_sub) == len(res.times64)


def test_to_pandas_rejects_bad_element_type(res: SWMMResults):
    with pytest.raises(ValueError, match="element_type"):
        res.to_pandas(NodeAttr.DEPTH, element_type="bogus")


def test_to_xarray_system_and_subcatchment(res: SWMMResults):
    pytest.importorskip("xarray")
    ds_sys = res.to_xarray("system")
    assert ds_sys.sizes
    ds_sub = res.to_xarray("subcatchment")
    assert ds_sub.sizes


def test_failed_open_does_not_double_free():
    inp = Path(__file__).parent / "data" / "swmmer" / "test_example1.inp"
    code = (
        "import sys\n"
        "from swmmer import SWMMResults\n"
        "try:\n"
        f"    SWMMResults({str(inp)!r})\n"
        "except RuntimeError:\n"
        "    sys.exit(0)\n"
        "sys.exit(3)\n"
    )
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert r.returncode == 0, r.stderr


def test_pollutants_are_read_by_name(res: SWMMResults):
    assert res.pollutant_names == ["TSS", "Lead"]
    lead = len(NodeAttr) + 1
    assert (res.node_series("9", "Lead") == res.node_series("9", lead)).all()
    assert res.node_series("9", "TSS").max() > 0
    assert res.link_series("1", "TSS").shape == (res.n_periods,)
    snapshot = res.subcatchment_attribute("TSS", res.n_periods - 1)
    assert snapshot.shape == (res.n_subcatch,)
    assert list(res.to_pandas("Lead", "link").columns) == res.link_names
    assert "TSS" in res.to_xarray("node", attrs=[NodeAttr.DEPTH, "TSS"]).data_vars


def test_unknown_pollutant_raises_key_error(res: SWMMResults):
    with pytest.raises(KeyError, match="Copper"):
        res.node_series("9", "Copper")


def test_system_results_take_no_pollutant(res: SWMMResults):
    with pytest.raises(TypeError, match="pollutant"):
        res.to_pandas("TSS", "system")
    with pytest.raises(TypeError, match="pollutant"):
        res.to_xarray("system", attrs=["TSS"])


def test_threads_reading_one_file_get_their_own_series(res: SWMMResults):
    import threading

    reference = {name: res.node_series(name, NodeAttr.HEAD) for name in res.node_names}
    wrong: list[str] = []

    def read():
        for _ in range(3):
            wrong.extend(
                name
                for name, series in reference.items()
                if not (res.node_series(name, NodeAttr.HEAD) == series).all()
            )

    threads = [threading.Thread(target=read) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert wrong == []


def test_changing_a_returned_list_leaves_the_results_alone(res: SWMMResults):
    res.node_names.sort()
    res.times.clear()
    assert res.to_pandas(NodeAttr.HEAD)["10"].iloc[0] == res.node_series("10", NodeAttr.HEAD)[0]
    assert len(res.times) == res.n_periods
    with pytest.raises(ValueError, match="read-only"):
        res.times_hours[0] = 1.0


def test_system_results_include_potential_evaporation(res: SWMMResults, tmp_path):
    # The fixture comes from SWMM 5.1, which saves 14 system results; 5.2 saves 15.
    with pytest.raises(ValueError, match="out of range"):
        res.system_series(SystemAttr.POTENTIAL_EVAP_RATE)
    inp = tmp_path / "ex1.inp"
    inp.write_text((Path(__file__).parent / "data" / "swmmer" / "test_example1.inp").read_text())
    _, out = run_swmm(inp)
    with SWMMResults(out) as fresh:
        assert len(fresh.system_result(0)) == len(SystemAttr)
        assert fresh.system_series(SystemAttr.POTENTIAL_EVAP_RATE).shape == (fresh.n_periods,)
