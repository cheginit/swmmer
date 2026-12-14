"""``run_swmm`` / ``SWMMResults`` behavior on bad models and closed readers."""

from __future__ import annotations

import ctypes
import gc
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from swmmer import (
    LinkAttr,
    NodeAttr,
    SWMMOptions,
    SWMMResults,
    SystemAttr,
    find_engine,
    run,
    run_swmm,
    solver_version,
)

_EXAMPLE1 = Path(__file__).parent / "data" / "swmmer" / "test_example1.inp"


@pytest.fixture
def good_inp(tmp_path):
    inp = tmp_path / "good.inp"
    inp.write_text(_EXAMPLE1.read_text())
    return inp


@pytest.fixture
def bad_inp(tmp_path):
    inp = tmp_path / "bad.inp"
    inp.write_text(_EXAMPLE1.read_text().replace("CIRCULAR", "BOGUS", 1))
    return inp


def test_run_swmm_raises_on_model_error(bad_inp):
    with pytest.raises(RuntimeError, match="ERROR 205"):
        run_swmm(bad_inp)


def test_solver_version_names_the_swmmer_build():
    assert re.fullmatch(r"\d+\.\d+\.\d+\+swmmer\.[0-9A-Za-z.-]+", solver_version())


def test_report_names_the_swmmer_build(good_inp):
    rpt, _ = run_swmm(good_inp)
    assert re.search(r"\(Build \d+\.\d+\.\d+\+swmmer\.[0-9A-Za-z.-]+\)", rpt.read_text())


def test_run_swmm_drops_stale_output(good_inp, bad_inp):
    _rpt, out = run_swmm(good_inp, out=bad_inp.with_suffix(".out"), rpt=bad_inp.with_suffix(".rpt"))
    assert out.is_file()
    with pytest.raises(RuntimeError, match="ERROR 205"):
        run_swmm(bad_inp)
    assert not out.exists()


@pytest.mark.parametrize("progress_bar", [False, True])
def test_run_swmm_ok_returns_existing_files(good_inp, progress_bar):
    if progress_bar:
        pytest.importorskip("tqdm")
    rpt, out = run_swmm(good_inp, progress_bar=progress_bar)
    assert rpt.is_file()
    assert out.is_file()


def test_results_raise_after_close(good_inp):
    _, out = run_swmm(good_inp)
    with SWMMResults(out) as res:
        pass
    calls = [
        lambda: res.node_series("J1", NodeAttr.DEPTH),
        lambda: res.system_series(SystemAttr.RUNOFF),
        lambda: res.node_attribute(NodeAttr.DEPTH, 0),
        lambda: res.node_names,
        lambda: res.times,
        lambda: res.version,
    ]
    for call in calls:
        with pytest.raises(ValueError, match="closed"):
            call()


def test_find_engine_ignores_script_launcher_on_path(tmp_path, monkeypatch):
    # Windows finds a program on PATH only by an extension in PATHEXT.
    launcher = tmp_path / ("runswmm.exe" if sys.platform == "win32" else "runswmm")
    launcher.write_text("#!/usr/bin/env python\n")
    launcher.chmod(0o755)
    monkeypatch.setattr(run, "_bundled_engine", lambda: None)
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(FileNotFoundError, match="runswmm not found"):
        find_engine()
    launcher.write_bytes(b"\xcf\xfa\xed\xfe binary")
    assert find_engine() == launcher


def test_runswmm_script_runs_only_the_bundled_engine(tmp_path, monkeypatch):
    # On Windows the script's own launcher is a binary that a PATH lookup finds.
    launcher = tmp_path / "runswmm.exe"
    launcher.write_bytes(b"MZ launcher")
    monkeypatch.setattr(run, "_bundled_engine", lambda: None)
    monkeypatch.setattr(run.shutil, "which", lambda _: str(launcher))
    calls = []
    monkeypatch.setattr(run.subprocess, "run", lambda *args, **_: calls.append(args))
    with pytest.raises(SystemExit, match="runswmm not found"):
        run._runswmm_cli()
    assert calls == []


def test_results_check_times_return_codes(good_inp, monkeypatch):
    _, out = run_swmm(good_inp)
    real = ctypes.CDLL

    class FailingTimes:
        def __init__(self, path):
            self._lib = real(path)

        def __getattr__(self, name):
            return (lambda *_: 5) if name == "SMO_getTimes" else getattr(self._lib, name)

    monkeypatch.setattr(ctypes, "CDLL", FailingTimes)
    with pytest.raises(RuntimeError, match="SMO_getTimes"):
        SWMMResults(out)


def test_results_without_periods_have_empty_time_axis(good_inp):
    _, out = run_swmm(good_inp)
    with SWMMResults(out) as res:
        res.n_periods = 0
        assert res.times == []


def test_results_reject_invalid_attributes(good_inp):
    _, out = run_swmm(good_inp)
    with SWMMResults(out) as res:
        with pytest.raises(ValueError, match="out of range"):
            res.node_series(res.node_names[0], 99)
        with pytest.raises(ValueError, match="out of range"):
            res.system_series(99)
        with pytest.raises(TypeError, match="not a node attribute"):
            res.node_attribute(LinkAttr.CAPACITY, 0)
        with pytest.raises(TypeError, match="not a node attribute"):
            res.to_arrow("node", attrs=[LinkAttr.CAPACITY])
        with pytest.raises(TypeError, match="not a node attribute"):
            res.node_series(res.node_names[0], LinkAttr.FLOW)
        with pytest.raises(TypeError, match="not a link attribute"):
            res.link_series(res.link_names[0], NodeAttr.TOTAL_INFLOW)
        with pytest.raises(TypeError, match="not a subcatchment attribute"):
            res.subcatchment_series(res.subcatchment_names[0], NodeAttr.TOTAL_INFLOW)
        # Pollutant concentrations follow the built-in attributes.
        assert res.node_series(res.node_names[0], len(NodeAttr)).shape == (res.n_periods,)


def test_unclosed_results_release_their_handle(good_inp, monkeypatch):
    _, out = run_swmm(good_inp)
    real = ctypes.CDLL
    closed = []

    class CountingClose:
        def __init__(self, path):
            self._lib = real(path)

        def __getattr__(self, name):
            if name == "SMO_close":
                return lambda *a: closed.append(a)
            return getattr(self._lib, name)

    monkeypatch.setattr(ctypes, "CDLL", CountingClose)
    res = SWMMResults(out)
    del res
    gc.collect()
    assert len(closed) == 1


def test_time_axis_starts_one_report_step_after_start_date(tmp_path):
    inp = tmp_path / "late_report.inp"
    inp.write_text(
        _EXAMPLE1.read_text().replace(
            "REPORT_START_TIME    00:00:00", "REPORT_START_TIME    06:00:00"
        )
    )
    _, out = run_swmm(inp)
    with SWMMResults(out) as res:
        assert res.times[0] - res.start_date == timedelta(seconds=res.report_step)
        assert res.times_hours[0] == pytest.approx(res.report_step / 3600, abs=1e-3)
        assert res.start_date != datetime(1998, 1, 1)


@pytest.mark.parametrize("victim", ["inp", "engine"])
@pytest.mark.parametrize("target", ["rpt", "out"])
@pytest.mark.parametrize("link", [False, True])
def test_run_swmm_rejects_output_aliasing_input_or_engine(good_inp, tmp_path, victim, target, link):
    fake_engine = tmp_path / "engine"  # a stand-in, so a regression cannot delete the real one
    fake_engine.write_bytes(b"x")
    protected = {"inp": good_inp, "engine": fake_engine}[victim]
    path = protected
    if link:
        path = tmp_path / "alias"
        path.symlink_to(protected)
    with pytest.raises(ValueError, match="would overwrite"):
        run_swmm(good_inp, engine=fake_engine, **{target: path})
    assert good_inp.exists()
    assert fake_engine.exists()


def test_progress_run_stops_the_engine_when_interrupted(monkeypatch):
    import subprocess
    import sys

    pytest.importorskip("tqdm")
    children = []

    class Recording(subprocess.Popen):
        def __init__(self, _cmd, **kw):
            code = "import time; print('5%', flush=True); time.sleep(60)"
            super().__init__([sys.executable, "-c", code], **kw)
            children.append(self)

    class Bar:
        def __init__(self, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def refresh(self):
            raise KeyboardInterrupt

    monkeypatch.setattr(subprocess, "Popen", Recording)
    monkeypatch.setattr("tqdm.auto.tqdm", Bar)
    with pytest.raises(KeyboardInterrupt):
        run._run_with_progress(["engine"], Path("model.inp"))
    assert children[0].poll() is not None


def test_results_read_latin1_element_names(tmp_path):
    inp = tmp_path / "latin1.inp"
    # Node 23 becomes a non-ASCII name; the engine copies the file's bytes to the output.
    text = re.sub(r"(?<!\S)23(?!\S)", "R\u00dcB_23", _EXAMPLE1.read_text())
    inp.write_bytes(text.encode("latin-1"))
    _, out = run_swmm(inp)
    with SWMMResults(out) as res:
        assert "R\u00dcB_23" in res.node_names
        assert res.node_series("R\u00dcB_23", NodeAttr.DEPTH).size > 0
        assert res.node_series("24", NodeAttr.DEPTH).size > 0


def test_results_refuse_two_names_that_decode_alike(tmp_path):
    inp = tmp_path / "mixed.inp"
    # Node 23 gets the Latin-1 bytes of a name and node 24 the UTF-8 bytes of the same name.
    text = re.sub(r"(?<!\S)23(?!\S)", "Pr\u00e9", _EXAMPLE1.read_text())
    text = re.sub(r"(?<!\S)24(?!\S)", "Pr\u00c3\u00a9", text)
    inp.write_bytes(text.encode("latin-1"))
    _, out = run_swmm(inp)
    with SWMMResults(out) as res, pytest.raises(ValueError, match="decode to the name"):
        res.node_names


def _min_slope_line() -> str:
    section = SWMMOptions(start_date="01/01/1998", end_date="01/02/1998").to_inp_section()
    return next(ln for ln in section.splitlines() if ln.startswith("MIN_SLOPE"))


def test_min_slope_is_written_in_percent():
    assert _min_slope_line().split() == ["MIN_SLOPE", "0.1"]


def test_engine_applies_the_min_slope_floor(tmp_path):
    # Node 10 at the elevation of node 9 makes conduit 1 flat; the 0.001 m/m floor is 0.1 %.
    text = _EXAMPLE1.read_text().replace("MIN_SLOPE            0\n", _min_slope_line() + "\n")
    text = re.sub(r"(?m)^10 (\s+)995 ", r"10 \g<1>1000", text).replace(
        "INPUT      NO", "INPUT      YES"
    )
    inp = tmp_path / "flat.inp"
    inp.write_text(text)
    rpt, _ = run_swmm(inp)
    rows = [ln.split() for ln in rpt.read_text().splitlines() if "CONDUIT" in ln]
    assert float(next(r for r in rows if r[0] == "1")[5]) >= 0.1
