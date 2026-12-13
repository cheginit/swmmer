"""Run a SWMM model and read its binary results.

Runs an EPA SWMM ``.inp`` with the ``runswmm`` engine bundled in the package
(or one on ``PATH``) and reads the binary ``.out`` directly from the EPA SWMM output C
library (``libswmm-output``) through :mod:`ctypes`, with no compiled Python bindings.
The series accessors return NumPy arrays aligned to :attr:`SWMMResults.times`.

Examples
--------
Results are exposed per element *by name*, so downstream code can pull only the
series it needs for a specific node or link::

    from swmmer import SWMMResults, SystemAttr, run_swmm

    rpt, out = run_swmm("model.inp")
    with SWMMResults(out) as res:
        t = res.times_hours                              # report-step time axis
        q = res.system_series(SystemAttr.OUTFALL_FLOW)   # total outfall discharge

"""

from __future__ import annotations

__lazy_modules__ = [
    "collections.abc",
    "ctypes",
    "importlib",
    "numpy",
    "pathlib",
    "re",
    "shutil",
    "subprocess",
    "swmmer._paths",
    "threading",
]

import ctypes as ct
import importlib
import re
import shutil
import subprocess
import threading
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta
from enum import IntEnum
from functools import cached_property
from pathlib import Path
from typing import IO, TYPE_CHECKING, Any, Self, cast

import numpy as np

from swmmer._paths import decode_name, prepare_output_file, resolve_input_file

if TYPE_CHECKING:
    from numpy.typing import NDArray

# SWMM stores dates as days since this epoch (the Delphi/Excel-1900 convention).
_SWMM_EPOCH = datetime(1899, 12, 30)  # noqa: DTZ001 - SWMM dates are naive/local


def _swmm_date_to_datetime(date_num: float) -> datetime:
    """Convert a SWMM date (days since :data:`_SWMM_EPOCH`) to a naive ``datetime``.

    The day fraction is rounded to whole seconds (SWMM's reporting resolution),
    avoiding the sub-second float drift a raw ``timedelta(days=date_num)`` incurs.
    """
    days = int(date_num)
    seconds = round((date_num - days) * 86400.0)
    return _SWMM_EPOCH + timedelta(days=days, seconds=seconds)


class NodeAttr(IntEnum):
    """Node result attributes (``SMO_nodeAttribute``)."""

    DEPTH = 0  # water depth above invert (ft or m)
    HEAD = 1  # hydraulic head / water-surface elevation (ft or m)
    VOLUME = 2  # stored and ponded volume (ft3 or m3)
    LATERAL_INFLOW = 3  # runoff + external inflow (flow units)
    TOTAL_INFLOW = 4  # lateral and upstream inflow (flow units)
    FLOODING = 5  # surface flooding / overflow (flow units)


class LinkAttr(IntEnum):
    """Link result attributes (``SMO_linkAttribute``)."""

    FLOW = 0  # flow rate (flow units)
    DEPTH = 1  # flow depth (ft or m)
    VELOCITY = 2  # flow velocity (ft/s or m/s)
    VOLUME = 3  # stored volume (ft3 or m3)
    CAPACITY = 4  # filled fraction of a conduit's area; the setting of other links


class SubcatchAttr(IntEnum):
    """Subcatchment result attributes (``SMO_subcatchAttribute``)."""

    RAINFALL = 0  # in/hr or mm/hr
    SNOW_DEPTH = 1  # in or mm
    EVAP_LOSS = 2  # in/day or mm/day
    INFIL_LOSS = 3  # in/hr or mm/hr
    RUNOFF = 4  # runoff flow (flow units)
    GW_OUTFLOW = 5  # flow units
    GW_ELEV = 6  # ft or m
    SOIL_MOISTURE = 7  # fraction


class SystemAttr(IntEnum):
    """System-wide result attributes (``SMO_systemAttribute``).

    Rainfall, snow depth, infiltration, and evaporation are averages over the area of
    all subcatchments.
    """

    AIR_TEMP = 0  # deg F or deg C
    RAINFALL = 1  # in/hr or mm/hr
    SNOW_DEPTH = 2  # in or mm
    EVAP_INFIL_LOSS = 3  # infiltration alone, in/hr or mm/hr
    RUNOFF = 4  # flow units
    DRY_WEATHER_INFLOW = 5  # flow units
    GROUNDWATER_INFLOW = 6  # flow units
    RDII_INFLOW = 7  # flow units
    DIRECT_INFLOW = 8  # flow units
    TOTAL_LATERAL_INFLOW = 9  # flow units
    FLOODING = 10  # total flooding across all nodes (flow units)
    OUTFALL_FLOW = 11  # flow leaving through outfalls and negative inflows (flow units)
    STORAGE = 12  # total stored volume (ft3 or m3)
    EVAP_RATE = 13  # in/day or mm/day
    POTENTIAL_EVAP_RATE = 14  # in/day or mm/day


# SMO_elementType
_SUBCATCH, _NODE, _LINK, _POLLUT = 0, 1, 2, 4
# SMO_time
_REPORT_STEP, _NUM_PERIODS = 0, 1
_SMO_FATAL = 400  # SMO_open frees the handle itself above this code

_FLOW_UNITS = ("CFS", "GPM", "MGD", "CMS", "LPS", "MLD")  # SMO_flowUnits order

# element_type -> (attribute enum, names property, snapshot C function).  System
# is handled separately (it has attributes but no named elements).
_ELEMENT_INFO: dict[str, tuple[type[IntEnum], str, str]] = {
    "subcatchment": (SubcatchAttr, "subcatchment_names", "SMO_getSubcatchAttribute"),
    "node": (NodeAttr, "node_names", "SMO_getNodeAttribute"),
    "link": (LinkAttr, "link_names", "SMO_getLinkAttribute"),
}


_ATTR_ENUMS: dict[str, type[IntEnum]] = {
    "subcatchment": SubcatchAttr,
    "node": NodeAttr,
    "link": LinkAttr,
    "system": SystemAttr,
}


def _require(module: str) -> Any:
    """Import an optional dependency, with an install hint if it is missing."""
    try:
        return importlib.import_module(module)
    except ImportError as exc:
        msg = f"this requires the optional dependency {module!r} (pip install swmmer[{module}])"
        raise ImportError(msg) from exc


def _bundled_engine() -> Path | None:
    """Locate the ``runswmm`` bundled in the installed package, if present.

    Handles both layouts: a regular wheel install (``_engine`` sits next to
    this module) and a scikit-build-core *editable* install (the engine is
    placed in site-packages while ``__file__`` redirects to the source tree, so
    it is resolved from the installed package RECORD instead).

    The ``_engine`` path filter is essential: the package also installs a
    ``runswmm`` console-script launcher, and matching it here would make the
    launcher run itself forever.
    """
    here = Path(__file__).resolve().parent / "_engine" / "bin"
    for name in ("runswmm", "runswmm.exe"):
        candidate = here / name
        if candidate.is_file():
            return candidate
    from importlib.metadata import PackageNotFoundError, files

    try:
        record = files("swmmer")
    except PackageNotFoundError:
        return None
    for entry in record or []:
        if entry.name in ("runswmm", "runswmm.exe") and "_engine" in entry.parts:
            located = Path(entry.locate())
            if located.is_file():
                return located
    return None


def _is_script(path: Path) -> bool:
    """Return whether ``path`` starts with a ``#!`` shebang."""
    with path.open("rb") as f:
        return f.read(2) == b"#!"


def find_engine() -> Path:
    """Locate the ``runswmm`` executable.

    Searches the engine bundled inside the installed package
    (``swmmer/_engine/bin``, built into the wheel by scikit-build-core) first,
    then falls back to ``PATH`` (e.g. a conda-provided engine).

    Returns
    -------
    Path
        Path to the ``runswmm`` executable.

    Raises
    ------
    FileNotFoundError
        If ``runswmm`` is neither bundled in the package nor on ``PATH``.

    """
    bundled = _bundled_engine()
    if bundled is not None:
        return bundled
    exe = shutil.which("runswmm")
    # On POSIX swmmer's own console-script launcher is a text script, never the engine.
    if exe is None or _is_script(Path(exe)):
        msg = "runswmm not found in the swmmer package (swmmer/_engine/bin) or on PATH"
        raise FileNotFoundError(msg)
    return Path(exe)


def _runswmm_cli() -> None:  # pyright: ignore[reportUnusedFunction]  # console-script entry point
    """Console-script shim: forward CLI args to the bundled ``runswmm`` engine.

    Installed as the ``runswmm`` entry point, which puts the engine inside the package
    on ``PATH``: ``runswmm model.inp model.rpt model.out``.
    """
    import sys

    # Never a PATH lookup: on Windows it can find this script's own binary launcher.
    engine = _bundled_engine()
    if engine is None:
        sys.exit("runswmm not found in the swmmer package (swmmer/_engine/bin)")
    proc = subprocess.run([str(engine), *sys.argv[1:]], check=False)  # noqa: S603
    sys.exit(proc.returncode)


def solver_version() -> str:
    """Return the version of the ``runswmm`` that :func:`find_engine` locates.

    The bundled solver adds swmmer's version as build metadata, for example
    ``5.2.4+swmmer.0.3.0``; EPA's and pyswmm's solvers report ``5.2.4`` alone.

    Returns
    -------
    str
        The solver's semantic version.

    Raises
    ------
    RuntimeError
        If ``runswmm --version`` prints no version.

    """
    engine = find_engine()
    out = subprocess.run(  # noqa: S603
        [str(engine), "--version"], capture_output=True, text=True, check=False
    ).stdout
    match = re.search(r"\bv(\S+) \(Build", out)
    if match is None:
        msg = f"{engine} --version printed no version: {out.strip()!r}"
        raise RuntimeError(msg)
    return match.group(1)


def find_output_lib(engine: Path | None = None) -> Path:
    """Locate the ``libswmm-output`` shared library.

    Parameters
    ----------
    engine : Path, optional
        Path to the ``runswmm`` executable; auto-located via :func:`find_engine`
        when omitted.  The library is looked up in ``../lib`` (Unix) and next to
        the engine (Windows) relative to it.

    Returns
    -------
    Path
        Path to the platform ``libswmm-output`` shared library.

    Raises
    ------
    FileNotFoundError
        If no matching library is found alongside the engine.

    """
    engine = engine or find_engine()
    # Unix installs the shared library under ../lib; Windows puts the DLL in the
    # runtime dir (bin/) next to runswmm.exe, so search both.
    search = (engine.parent.parent / "lib", engine.parent)
    for directory in search:
        for pattern in ("libswmm-output.dylib", "libswmm-output.so", "swmm-output.dll"):
            hits = list(directory.glob(pattern))
            if hits:
                return hits[0]
    locations = " or ".join(str(d) for d in search)
    msg = f"libswmm-output not found under {locations}"
    raise FileNotFoundError(msg)


def _run_with_progress(cmd: list[str], inp: Path) -> None:
    """Run the engine, mirroring its own progress percentage onto a tqdm bar.

    The ``runswmm`` engine already prints a live ``... Running [bar] NN.N%`` line
    (updated in place with carriage returns); this consumes that stream, parses
    the percent off each update, and drives a tqdm bar with it.  Requires the
    optional ``tqdm`` dependency.
    """
    import re

    _require("tqdm")  # explicit missing-dependency error (with install hint) before the run
    from tqdm.auto import tqdm  # tqdm.auto picks the notebook vs terminal widget

    with subprocess.Popen(  # noqa: S603 - engine path is resolved, args are file paths
        cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    ) as proc:
        # PIPE guarantees a stream; cast narrows Popen.stdout (IO | None) for the type checker.
        stdout = cast("IO[str]", proc.stdout)
        tail = ""  # rolling stdout tail, kept for the error message on failure
        try:
            with tqdm(total=100, bar_format="{percentage:3.0f}%|{bar}|") as bar:
                buf = ""
                # Per character, to split the progress line SWMM redraws with \r.
                for ch in iter(lambda: stdout.read(1), ""):
                    if ch in "\r\n":
                        match = re.search(r"([\d.]+)%", buf)
                        if match:
                            bar.n = float(match.group(1))
                            bar.refresh()
                        tail = (tail + buf + "\n")[-2000:]
                        buf = ""
                    else:
                        buf += ch
        except BaseException:
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()
            raise
    if proc.returncode != 0:
        msg = f"runswmm failed (rc={proc.returncode}) on {inp}\n{tail}"
        raise RuntimeError(msg)


def _raise_on_model_errors(inp: Path, rpt: Path, out: Path) -> None:
    """Raise when SWMM rejected the model (the engine still exits 0 in that case)."""
    import re

    errors = (
        re.findall(r"^\s*ERROR \d+.*$", rpt.read_text(errors="replace"), re.MULTILINE)
        if rpt.is_file()
        else []
    )
    if errors or not out.is_file():
        detail = "\n".join(line.strip() for line in errors) or "no output file was written"
        msg = f"SWMM rejected {inp}\n{detail}"
        raise RuntimeError(msg)


def _same_file(a: Path, b: Path) -> bool:
    """Return whether two paths name one file, by resolved path or inode."""
    if a.resolve() == b.resolve():
        return True
    return a.exists() and b.exists() and a.samefile(b)


def run_swmm(
    inp: str | Path,
    rpt: str | Path | None = None,
    out: str | Path | None = None,
    *,
    engine: str | Path | None = None,
    quiet: bool = True,
    progress_bar: bool = False,
) -> tuple[Path, Path]:
    """Run a SWMM input file with the ``runswmm`` engine.

    Parameters
    ----------
    inp : str or Path
        Path to the SWMM input (``.inp``) file.
    rpt : str or Path, optional
        Report-file path; defaults to ``inp`` with a ``.rpt`` suffix.
    out : str or Path, optional
        Binary-output path; defaults to ``inp`` with a ``.out`` suffix.
    engine : str or Path, optional
        Path to the ``runswmm`` executable; auto-located via :func:`find_engine`
        when omitted.
    quiet : bool, default True
        Capture the engine's stdout and stderr; False streams them.  Ignored
        when ``progress_bar`` is set (that path consumes stdout for the bar).
    progress_bar : bool, default False
        Show a tqdm progress bar driven by the engine's own progress output.
        Requires the optional ``tqdm`` dependency (``pip install swmmer[tqdm]``).

    Returns
    -------
    tuple of Path
        The ``(report, output)`` file paths.

    Raises
    ------
    FileNotFoundError
        If ``inp`` (or an explicit ``engine``) does not exist.
    IsADirectoryError
        If ``inp`` is a directory.
    ValueError
        If ``rpt`` or ``out`` is the same file as ``inp`` or the engine.
    RuntimeError
        If the engine exits with a non-zero return code, or SWMM reports
        ``ERROR`` lines for the model (the engine exits 0 then).  Any ``rpt`` and
        ``out`` left by an earlier run are deleted first.

    """
    inp = resolve_input_file(inp, what="SWMM input file")
    rpt = prepare_output_file(rpt or inp.with_suffix(".rpt"), what="SWMM report file")
    out = prepare_output_file(out or inp.with_suffix(".out"), what="SWMM output file")
    engine = resolve_input_file(engine, what="runswmm engine") if engine else find_engine()
    for outp, what in ((rpt, "report"), (out, "output")):
        for src in (inp, engine):
            if _same_file(outp, src):
                msg = f"the {what} path would overwrite {src}: {outp}"
                raise ValueError(msg)
    cmd = [str(engine), str(inp), str(rpt), str(out)]
    # A stale pair from an earlier run must not pass for this run's results.
    rpt.unlink(missing_ok=True)
    out.unlink(missing_ok=True)
    if progress_bar:
        _run_with_progress(cmd, inp)
    else:
        proc = subprocess.run(  # noqa: S603 - engine path is resolved, args are file paths
            cmd,
            check=False,
            stdout=subprocess.PIPE if quiet else None,
            stderr=subprocess.STDOUT if quiet else None,
            text=True,
        )
        if proc.returncode != 0:
            tail = (proc.stdout or "")[-2000:]
            msg = f"runswmm failed (rc={proc.returncode}) on {inp}\n{tail}"
            raise RuntimeError(msg)
    _raise_on_model_errors(inp, rpt, out)
    return rpt, out


class _Serialized:
    """Calls into a ``libswmm-output`` handle one at a time.

    Each call seeks and reads one shared file, so two threads interleaving inside the
    library read each other's records.
    """

    def __init__(self, lib: ct.CDLL) -> None:
        self._lib = lib
        self._lock = threading.Lock()

    def __getattr__(self, name: str) -> Callable[..., Any]:
        fn = getattr(self._lib, name)

        def call(*args: Any) -> Any:
            with self._lock:
                return fn(*args)

        call.__name__ = name
        return call


class SWMMResults:
    """Reader for a SWMM binary ``.out`` file via ``libswmm-output`` (ctypes).

    Open it as a context manager so the native file handle is always released.

    Parameters
    ----------
    out_path : str or Path
        Path to the SWMM binary output (``.out``) file.
    output_lib : str or Path, optional
        Path to the ``libswmm-output`` shared library; auto-located via
        :func:`find_output_lib` when omitted.

    Notes
    -----
    All result arrays are SWMM's native 32-bit float (``REAL4``); dates are its
    native 64-bit (``REAL8``).  Reads are lazy and stream from disk: no method
    loads the whole file, so an arbitrarily large ``.out`` reads in a few MB of
    RAM (one element series, or one period snapshot, at a time).  Two scale tips:
    prefer ``times_hours`` / ``times64`` over ``times`` for long runs (``times``
    builds one Python ``datetime`` per period); and for bulk extraction across
    many elements, iterate periods with the ``*_attribute`` snapshots, which read
    contiguously, since ``*_series`` makes one strided pass over the file per
    element.  The full ``elements x periods`` matrix can exhaust memory.

    Attributes
    ----------
    n_subcatch, n_node, n_link : int
        Element counts in the output file.
    flow_units : str
        Flow-unit label, one of ``CFS``/``GPM``/``MGD``/``CMS``/``LPS``/``MLD``.
    report_step : int
        Seconds between reporting periods.
    n_periods : int
        Number of reporting periods.
    start_date : datetime
        Origin of the output time axis as SWMM saves it: one ``report_step`` before
        the first reporting period, or two when the report start falls between
        report steps.

    Examples
    --------
    >>> with SWMMResults(out_path) as res:
    ...     series = res.node_series("J1", NodeAttr.TOTAL_INFLOW)

    """

    # -- internals -------------------------------------------------------
    @staticmethod
    def _bind(lib: ct.CDLL) -> None:
        """Declare ``argtypes`` for the ``libswmm-output`` functions used here."""
        p_int, p_float, p_char, p_double = (
            ct.POINTER(ct.c_int),
            ct.POINTER(ct.c_float),
            ct.POINTER(ct.c_char_p),
            ct.POINTER(ct.c_double),
        )
        lib.SMO_init.argtypes = [ct.POINTER(ct.c_void_p)]
        lib.SMO_open.argtypes = [ct.c_void_p, ct.c_char_p]
        lib.SMO_close.argtypes = [ct.c_void_p]
        lib.SMO_getProjectSize.argtypes = [ct.c_void_p, ct.POINTER(p_int), p_int]
        lib.SMO_getUnits.argtypes = [ct.c_void_p, ct.POINTER(p_int), p_int]
        lib.SMO_getTimes.argtypes = [ct.c_void_p, ct.c_int, p_int]
        lib.SMO_getStartDate.argtypes = [ct.c_void_p, ct.POINTER(ct.c_double)]
        lib.SMO_getElementName.argtypes = [ct.c_void_p, ct.c_int, ct.c_int, p_char, p_int]
        # (handle, elementIndex, attr, startPeriod, endPeriod, float**, int*)
        series_sig = [
            ct.c_void_p,
            ct.c_int,
            ct.c_int,
            ct.c_int,
            ct.c_int,
            ct.POINTER(p_float),
            p_int,
        ]
        lib.SMO_getNodeSeries.argtypes = series_sig
        lib.SMO_getLinkSeries.argtypes = series_sig
        lib.SMO_getSubcatchSeries.argtypes = series_sig
        lib.SMO_getSystemSeries.argtypes = [
            ct.c_void_p,
            ct.c_int,
            ct.c_int,
            ct.c_int,
            ct.POINTER(p_float),
            p_int,
        ]
        lib.SMO_getVersion.argtypes = [ct.c_void_p, p_int]
        lib.SMO_getDateSeries.argtypes = [
            ct.c_void_p,
            ct.c_int,
            ct.c_int,
            ct.POINTER(p_double),
            p_int,
        ]
        # (handle, periodIndex, attr or elementIndex, float**, int*), shared by the
        # attribute (all elements) and result (all attributes) calls.
        snapshot_sig = [ct.c_void_p, ct.c_int, ct.c_int, ct.POINTER(p_float), p_int]
        lib.SMO_getSubcatchAttribute.argtypes = snapshot_sig
        lib.SMO_getNodeAttribute.argtypes = snapshot_sig
        lib.SMO_getLinkAttribute.argtypes = snapshot_sig
        lib.SMO_getSubcatchResult.argtypes = snapshot_sig
        lib.SMO_getNodeResult.argtypes = snapshot_sig
        lib.SMO_getLinkResult.argtypes = snapshot_sig
        lib.SMO_getSystemResult.argtypes = snapshot_sig
        lib.SMO_freeMemory.argtypes = [ct.c_void_p]

    def _check(self, rc: int, what: str) -> None:
        """Raise ``RuntimeError`` when a ``libswmm-output`` call returns non-zero."""
        if rc != 0:
            msg = f"{what} failed (rc={rc}) for {self._path}"
            raise RuntimeError(msg)

    def _int_array(self, fn: Callable[..., int]) -> list[int]:
        """Call a function returning an ``int*``/length pair and copy it to a list."""
        arr, length = ct.POINTER(ct.c_int)(), ct.c_int()
        self._check(
            fn(self._handle, ct.byref(arr), ct.byref(length)), getattr(fn, "__name__", "fn")
        )
        vals = [int(arr[i]) for i in range(length.value)]
        self._lib.SMO_freeMemory(arr)
        return vals

    def __init__(self, out_path: str | Path, output_lib: str | Path | None = None) -> None:
        self._path = resolve_input_file(out_path, what="SWMM output (.out) file")
        lib_path = (
            resolve_input_file(output_lib, what="libswmm-output library")
            if output_lib
            else find_output_lib()
        )
        lib = ct.CDLL(str(lib_path))
        self._bind(lib)
        self._lib = _Serialized(lib)
        self._handle = ct.c_void_p()
        self._check(self._lib.SMO_init(ct.byref(self._handle)), "SMO_init")
        rc = self._lib.SMO_open(self._handle, str(self._path).encode())
        if rc > _SMO_FATAL:
            self._handle = None  # SMO_open already freed it
        self._check(rc, "SMO_open")
        sizes = self._int_array(self._lib.SMO_getProjectSize)
        self.n_subcatch, self.n_node, self.n_link = sizes[0], sizes[1], sizes[2]
        self._n_pollutants = sizes[4] if len(sizes) > 4 else 0
        units = self._int_array(self._lib.SMO_getUnits)
        self.flow_units = _FLOW_UNITS[units[1]] if len(units) > 1 else "?"
        step = ct.c_int()
        self._check(
            self._lib.SMO_getTimes(self._handle, _REPORT_STEP, ct.byref(step)), "SMO_getTimes"
        )
        self.report_step = step.value  # seconds between reporting periods
        nper = ct.c_int()
        self._check(
            self._lib.SMO_getTimes(self._handle, _NUM_PERIODS, ct.byref(nper)), "SMO_getTimes"
        )
        self.n_periods = nper.value
        date = ct.c_double()
        self._check(self._lib.SMO_getStartDate(self._handle, ct.byref(date)), "SMO_getStartDate")
        self._start_date_num = date.value  # SWMM date (days since epoch) of the time-axis origin
        self.start_date = _swmm_date_to_datetime(date.value)
        self._names: dict[int, dict[str, int]] = {}
        self._dates: NDArray[np.float64] | None = None

    def __del__(self) -> None:
        """Release the native handle of a reader that was never closed."""
        self.close()

    def close(self) -> None:
        """Close the native output-file handle (idempotent)."""
        handle = getattr(self, "_handle", None)
        self._handle = None
        if handle is not None and handle.value:
            self._lib.SMO_close(handle)

    def _require_open(self) -> None:
        """Raise ``ValueError`` when the native handle was released by :meth:`close`."""
        if getattr(self, "_handle", None) is None:
            msg = f"SWMMResults for {self._path} is closed"
            raise ValueError(msg)

    @property
    def version(self) -> int:
        """The SWMM engine version that wrote the output file."""
        self._require_open()
        ver = ct.c_int()
        self._check(self._lib.SMO_getVersion(self._handle, ct.byref(ver)), "SMO_getVersion")
        return ver.value

    def _name_index(self, element_type: int, count: int) -> dict[str, int]:
        """Build (and cache) the ``{element name: index}`` map for an element type."""
        self._require_open()
        if element_type not in self._names:
            mapping: dict[str, int] = {}
            for i in range(count):
                name_p, size = ct.c_char_p(), ct.c_int()
                self._check(
                    self._lib.SMO_getElementName(
                        self._handle, element_type, i, ct.byref(name_p), ct.byref(size)
                    ),
                    "SMO_getElementName",
                )
                name = decode_name(cast("bytes", name_p.value))
                self._lib.SMO_freeMemory(ct.cast(name_p, ct.c_void_p))
                if name in mapping:
                    msg = f"Two elements decode to the name {name!r}, one as UTF-8, one as Latin-1."
                    raise ValueError(msg)
                mapping[name] = i
            self._names[element_type] = mapping
        return self._names[element_type]

    def _to_array(self, arr: object, length: int) -> NDArray[np.float32]:
        """Copy a native ``float*``/length buffer into an owned ``float32`` array.

        SWMM stores results as 32-bit floats (``REAL4``), and this keeps them so.
        """
        vals = np.ctypeslib.as_array(arr, shape=(length,)).astype(np.float32)
        self._lib.SMO_freeMemory(arr)
        return vals

    def _value_array(
        self, fn: Callable[..., int], a: int, b: int, what: str
    ) -> NDArray[np.float32]:
        """Read a ``float*``/length result from a ``(handle, a, b, **out, *n)`` call."""
        self._require_open()
        arr, length = ct.POINTER(ct.c_float)(), ct.c_int()
        self._check(fn(self._handle, a, b, ct.byref(arr), ct.byref(length)), what)
        return self._to_array(arr, length.value)

    @cached_property
    def _system_size(self) -> int:
        """Return how many system results the file holds: 15 from SWMM 5.2, 14 from 5.1."""
        if self.n_periods == 0:
            return len(SystemAttr)
        return len(self._value_array(self._lib.SMO_getSystemResult, 0, 0, "SMO_getSystemResult"))

    def _check_attr(self, kind: str, attr: int | str) -> int:
        """Return ``attr`` as an int after checking it is valid for ``kind``.

        Valid values are the built-in attributes of the family plus, for
        subcatchments, nodes and links, one per pollutant, given by index or by
        name.  An enum member of a different family raises ``TypeError``.
        """
        enum = _ATTR_ENUMS[kind]
        if isinstance(attr, str):
            if kind == "system":
                msg = "system results hold no pollutant concentrations"
                raise TypeError(msg)
            index = self._name_index(_POLLUT, self._n_pollutants)
            if attr not in index:
                msg = f"pollutant {attr!r} not found in {self._path.name}"
                raise KeyError(msg)
            return len(enum) + index[attr]
        if isinstance(attr, IntEnum) and not isinstance(attr, enum):
            msg = f"{attr!r} is not a {kind} attribute ({enum.__name__})"
            raise TypeError(msg)
        size = self._system_size if kind == "system" else len(enum) + self._n_pollutants
        if not 0 <= int(attr) < size:
            msg = f"{kind} attribute {int(attr)} out of range [0, {size - 1}]"
            raise ValueError(msg)
        return int(attr)

    def _check_period(self, period: int) -> None:
        """Raise ``IndexError`` if ``period`` is not a valid reporting-period index."""
        if not 0 <= period < self.n_periods:
            msg = f"period {period} out of range [0, {self.n_periods - 1}]"
            raise IndexError(msg)

    def _date_nums(self) -> NDArray[np.float64]:
        """Return the per-period SWMM dates (days since epoch) read from the file (cached)."""
        if self._dates is None:
            self._require_open()
            if self.n_periods == 0:
                self._dates = np.empty(0, dtype=np.float64)
                return self._dates
            arr, length = ct.POINTER(ct.c_double)(), ct.c_int()
            self._check(
                self._lib.SMO_getDateSeries(
                    self._handle, 0, self.n_periods - 1, ct.byref(arr), ct.byref(length)
                ),
                "SMO_getDateSeries",
            )
            self._dates = np.ctypeslib.as_array(arr, shape=(length.value,)).astype(np.float64)
            self._lib.SMO_freeMemory(arr)
        return self._dates

    # -- time axis (cached; one native date read shared by all three) ----
    @cached_property
    def times_hours(self) -> NDArray[np.float64]:
        """Reporting times as hours from :attr:`start_date` (length ``n_periods``).

        Read from the file's stored per-period dates (``SMO_getDateSeries``).  Cached;
        prefer this or :attr:`times64` over :attr:`times` for long simulations.
        """
        hours = (self._date_nums() - self._start_date_num) * 24.0
        hours.flags.writeable = False  # cached, so shared by every caller
        return hours

    @cached_property
    def times64(self) -> NDArray[np.datetime64]:
        """Reporting timestamps as a ``datetime64[s]`` array (length ``n_periods``).

        The low-memory, vectorized alternative to :attr:`times`: 8 bytes per
        period, where :attr:`times` holds a Python :class:`~datetime.datetime` each.
        """
        seconds = np.rint(self._date_nums() * 86400.0).astype("int64")
        stamps = np.datetime64("1899-12-30", "s") + seconds.astype("timedelta64[s]")
        stamps.flags.writeable = False  # cached, so shared by every caller
        return stamps

    @cached_property
    def _datetimes(self) -> tuple[datetime, ...]:
        return tuple(_swmm_date_to_datetime(d) for d in self._date_nums().tolist())

    @property
    def times(self) -> list[datetime]:
        """Reporting timestamps as :class:`~datetime.datetime` objects.

        Read from the file's stored per-period dates (authoritative).  It holds one
        Python object per period; for long runs prefer :attr:`times_hours` or
        :attr:`times64`.

        Returns
        -------
        list of datetime
            One timestamp per reporting period.

        """
        return list(self._datetimes)

    # -- element names (cached; built once from the name index) ----------
    @property
    def node_names(self) -> list[str]:
        """Node names in the output file, in element order."""
        return list(self._name_index(_NODE, self.n_node))

    @property
    def link_names(self) -> list[str]:
        """Link names in the output file, in element order."""
        return list(self._name_index(_LINK, self.n_link))

    @property
    def subcatchment_names(self) -> list[str]:
        """Subcatchment names in the output file, in element order."""
        return list(self._name_index(_SUBCATCH, self.n_subcatch))

    @property
    def pollutant_names(self) -> list[str]:
        """Pollutant names in the output file, in the order of their result columns."""
        return list(self._name_index(_POLLUT, self._n_pollutants))

    def _series(
        self, fn: Callable[..., int], element_type: int, name: str, attr: int | str
    ) -> NDArray[np.float32]:
        """Read an element's attribute series by name via one of the ``*Series`` calls."""
        self._require_open()
        attr = self._check_attr(("subcatchment", "node", "link")[element_type], attr)
        index = self._name_index(
            element_type, getattr(self, ("n_subcatch", "n_node", "n_link")[element_type])
        )
        if name not in index:
            kind = ("subcatchment", "node", "link")[element_type]
            msg = f"{kind} {name!r} not found in {self._path.name}"
            raise KeyError(msg)
        arr, length = ct.POINTER(ct.c_float)(), ct.c_int()
        self._check(
            fn(
                self._handle,
                index[name],
                attr,
                0,
                self.n_periods - 1,
                ct.byref(arr),
                ct.byref(length),
            ),
            getattr(fn, "__name__", "series"),
        )
        return self._to_array(arr, length.value)

    # -- series by name --------------------------------------------------
    def node_series(self, name: str, attr: NodeAttr | str) -> NDArray[np.float32]:
        """Return the time series of an attribute for a node.

        Parameters
        ----------
        name : str
            Node name as written in the ``.inp``.
        attr : NodeAttr or str
            Result attribute to read, or a pollutant name for its concentration.

        Returns
        -------
        NDArray[np.float32]
            Series of length ``n_periods``.

        Raises
        ------
        KeyError
            If ``name`` is not a node in the output file.

        """
        return self._series(self._lib.SMO_getNodeSeries, _NODE, name, attr)

    def link_series(self, name: str, attr: LinkAttr | str) -> NDArray[np.float32]:
        """Return the time series of an attribute for a link.

        Parameters
        ----------
        name : str
            Link name as written in the ``.inp``.
        attr : LinkAttr or str
            Result attribute to read, or a pollutant name for its concentration.

        Returns
        -------
        NDArray[np.float32]
            Series of length ``n_periods``.

        Raises
        ------
        KeyError
            If ``name`` is not a link in the output file.

        """
        return self._series(self._lib.SMO_getLinkSeries, _LINK, name, attr)

    def subcatchment_series(self, name: str, attr: SubcatchAttr | str) -> NDArray[np.float32]:
        """Return the time series of an attribute for a subcatchment.

        Parameters
        ----------
        name : str
            Subcatchment name as written in the ``.inp``.
        attr : SubcatchAttr or str
            Result attribute to read, or a pollutant name for its concentration.

        Returns
        -------
        NDArray[np.float32]
            Series of length ``n_periods``.

        Raises
        ------
        KeyError
            If ``name`` is not a subcatchment in the output file.

        """
        return self._series(self._lib.SMO_getSubcatchSeries, _SUBCATCH, name, attr)

    def system_series(self, attr: SystemAttr) -> NDArray[np.float32]:
        """Return a system-wide attribute time series (e.g. total outfall flow).

        Parameters
        ----------
        attr : SystemAttr
            System-wide result attribute to read.

        Returns
        -------
        NDArray[np.float32]
            Series of length ``n_periods``.

        """
        self._require_open()
        arr, length = ct.POINTER(ct.c_float)(), ct.c_int()
        self._check(
            self._lib.SMO_getSystemSeries(
                self._handle,
                self._check_attr("system", attr),
                0,
                self.n_periods - 1,
                ct.byref(arr),
                ct.byref(length),
            ),
            "SMO_getSystemSeries",
        )
        return self._to_array(arr, length.value)

    # -- snapshots: one attribute, one period, all elements -------------
    # Returned arrays are aligned to the matching ``*_names`` ordering, so
    # ``dict(zip(res.node_names, res.node_attribute(attr, p)))`` maps name->value.
    def subcatchment_attribute(self, attr: SubcatchAttr | str, period: int) -> NDArray[np.float32]:
        """Every subcatchment's value of ``attr`` at reporting ``period``.

        Parameters
        ----------
        attr : SubcatchAttr or str
            Result attribute to read, or a pollutant name for its concentration.
        period : int
            Reporting-period index in ``[0, n_periods - 1]``.

        Returns
        -------
        NDArray[np.float32]
            One value per subcatchment, aligned to :attr:`subcatchment_names`.

        """
        self._check_period(period)
        return self._value_array(
            self._lib.SMO_getSubcatchAttribute,
            period,
            self._check_attr("subcatchment", attr),
            "SMO_getSubcatchAttribute",
        )

    def node_attribute(self, attr: NodeAttr | str, period: int) -> NDArray[np.float32]:
        """Every node's value of ``attr`` at reporting ``period`` (aligned to :attr:`node_names`).

        Parameters
        ----------
        attr : NodeAttr or str
            Result attribute to read, or a pollutant name for its concentration.
        period : int
            Reporting-period index in ``[0, n_periods - 1]``.

        Returns
        -------
        NDArray[np.float32]
            One value per node, aligned to :attr:`node_names`.

        """
        self._check_period(period)
        return self._value_array(
            self._lib.SMO_getNodeAttribute,
            period,
            self._check_attr("node", attr),
            "SMO_getNodeAttribute",
        )

    def link_attribute(self, attr: LinkAttr | str, period: int) -> NDArray[np.float32]:
        """Every link's value of ``attr`` at reporting ``period`` (aligned to :attr:`link_names`).

        Parameters
        ----------
        attr : LinkAttr or str
            Result attribute to read, or a pollutant name for its concentration.
        period : int
            Reporting-period index in ``[0, n_periods - 1]``.

        Returns
        -------
        NDArray[np.float32]
            One value per link, aligned to :attr:`link_names`.

        """
        self._check_period(period)
        return self._value_array(
            self._lib.SMO_getLinkAttribute,
            period,
            self._check_attr("link", attr),
            "SMO_getLinkAttribute",
        )

    # -- results: all attributes for one element at one period ----------
    def _element_result(
        self,
        fn: Callable[..., int],
        element_type: int,
        name: str,
        period: int,
        what: str,
    ) -> NDArray[np.float32]:
        """Resolve ``name`` to its index and read all of its attributes at ``period``."""
        self._check_period(period)
        index = self._name_index(
            element_type, getattr(self, ("n_subcatch", "n_node", "n_link")[element_type])
        )
        if name not in index:
            kind = ("subcatchment", "node", "link")[element_type]
            msg = f"{kind} {name!r} not found in {self._path.name}"
            raise KeyError(msg)
        return self._value_array(fn, period, index[name], what)

    def subcatchment_result(self, name: str, period: int) -> NDArray[np.float32]:
        """All attributes for one subcatchment at ``period`` (in :class:`SubcatchAttr` order).

        Parameters
        ----------
        name : str
            Subcatchment name.
        period : int
            Reporting-period index in ``[0, n_periods - 1]``.

        Returns
        -------
        NDArray[np.float32]
            One value per attribute (any pollutant concentrations follow the
            built-in attributes).

        """
        return self._element_result(
            self._lib.SMO_getSubcatchResult,
            _SUBCATCH,
            name,
            period,
            "SMO_getSubcatchResult",
        )

    def node_result(self, name: str, period: int) -> NDArray[np.float32]:
        """All attributes for one node at ``period`` (in :class:`NodeAttr` order).

        Parameters
        ----------
        name : str
            Node name.
        period : int
            Reporting-period index in ``[0, n_periods - 1]``.

        Returns
        -------
        NDArray[np.float32]
            One value per attribute (any pollutant concentrations follow the
            built-in attributes).

        """
        return self._element_result(
            self._lib.SMO_getNodeResult, _NODE, name, period, "SMO_getNodeResult"
        )

    def link_result(self, name: str, period: int) -> NDArray[np.float32]:
        """All attributes for one link at ``period`` (in :class:`LinkAttr` order).

        Parameters
        ----------
        name : str
            Link name.
        period : int
            Reporting-period index in ``[0, n_periods - 1]``.

        Returns
        -------
        NDArray[np.float32]
            One value per attribute (any pollutant concentrations follow the
            built-in attributes).

        """
        return self._element_result(
            self._lib.SMO_getLinkResult, _LINK, name, period, "SMO_getLinkResult"
        )

    def system_result(self, period: int) -> NDArray[np.float32]:
        """All system-wide attributes at ``period`` (in :class:`SystemAttr` order).

        Parameters
        ----------
        period : int
            Reporting-period index in ``[0, n_periods - 1]``.

        Returns
        -------
        NDArray[np.float32]
            One value per system attribute.

        """
        self._check_period(period)
        return self._value_array(self._lib.SMO_getSystemResult, period, 0, "SMO_getSystemResult")

    # -- convenience accessors ------------------------------------------
    def node_volume(self, node: str) -> NDArray[np.float32]:
        """Stored-volume series for a storage node.

        Parameters
        ----------
        node : str
            Storage-node name.

        Returns
        -------
        NDArray[np.float32]
            Stored volume per reporting period, in ft3 or m3 whatever the flow units.

        """
        return self.node_series(node, NodeAttr.VOLUME)

    def node_inflow(self, node: str) -> NDArray[np.float32]:
        """Total inflow (lateral + upstream) to a node.

        Parameters
        ----------
        node : str
            Node name.

        Returns
        -------
        NDArray[np.float32]
            Total inflow per reporting period (flow units).

        """
        return self.node_series(node, NodeAttr.TOTAL_INFLOW)

    def node_flooding(self, node: str) -> NDArray[np.float32]:
        """Surface flooding / overflow rate at a node.

        Parameters
        ----------
        node : str
            Node name.

        Returns
        -------
        NDArray[np.float32]
            Flooding rate per reporting period (flow units).

        """
        return self.node_series(node, NodeAttr.FLOODING)

    def link_flow(self, link: str) -> NDArray[np.float32]:
        """Flow rate through a link, e.g. a conduit, orifice, or weir.

        Parameters
        ----------
        link : str
            Link name.

        Returns
        -------
        NDArray[np.float32]
            Flow rate per reporting period (flow units).

        """
        return self.link_series(link, LinkAttr.FLOW)

    # -- export to pandas / xarray (optional dependencies) --------------
    def _panel(self, element_type: str, attr: int) -> tuple[list[str], NDArray[np.float32]]:
        """Build a ``(n_periods, n_elements)`` panel for one attribute via period snapshots.

        Reads one contiguous period record per call into a preallocated ``float32``
        array.
        """
        _, names_attr, fn_name = _ELEMENT_INFO[element_type]
        names: list[str] = getattr(self, names_attr)
        fn = getattr(self._lib, fn_name)
        out = np.empty((self.n_periods, len(names)), dtype=np.float32)
        for period in range(self.n_periods):
            out[period] = self._value_array(fn, period, attr, fn_name)
        return names, out

    def to_pandas(
        self,
        attr: NodeAttr | LinkAttr | SubcatchAttr | SystemAttr | str,
        element_type: str = "node",
    ) -> Any:
        """Tabulate one attribute as a pandas :class:`~pandas.DataFrame`.

        Requires the optional ``pandas`` dependency.  Materializes the full
        ``n_periods x n_elements`` panel in memory.

        Parameters
        ----------
        attr : NodeAttr | LinkAttr | SubcatchAttr | SystemAttr | str
            Result attribute to read (must match ``element_type``), or a pollutant
            name for its concentration.
        element_type : {"node", "link", "subcatchment", "system"}, default "node"
            Element class to tabulate.

        Returns
        -------
        pandas.DataFrame
            Index is :attr:`times64`; columns are the element names.  For
            ``"system"`` (no elements) the result is a single-column frame.

        """
        if element_type != "system" and element_type not in _ELEMENT_INFO:
            msg = f"element_type must be one of {(*_ELEMENT_INFO, 'system')}, got {element_type!r}"
            raise ValueError(msg)
        pd = _require("pandas")
        if element_type == "system":
            sys_attr = cast("SystemAttr", attr)
            series = self.system_series(sys_attr)
            return pd.DataFrame({sys_attr.name: series}, index=self.times64)
        names, panel = self._panel(element_type, self._check_attr(element_type, attr))
        return pd.DataFrame(panel, index=self.times64, columns=names)

    def to_xarray(
        self,
        element_type: str = "node",
        attrs: Sequence[NodeAttr | LinkAttr | SubcatchAttr | SystemAttr | str] | None = None,
    ) -> Any:
        """Export an element class as an xarray :class:`~xarray.Dataset`.

        Requires the optional ``xarray`` dependency.  One data variable per
        attribute over dims ``(time, <element_type>)``; materializes one panel
        per attribute in memory.

        Parameters
        ----------
        element_type : {"node", "link", "subcatchment", "system"}, default "node"
            Element class to export.
        attrs : sequence of attribute enums or pollutant names, optional
            Attributes to include; defaults to every attribute of ``element_type``.
            A pollutant name adds its concentration as a variable of that name.

        Returns
        -------
        xarray.Dataset
            ``coords`` are ``time`` (:attr:`times64`) and the element names.

        """
        if element_type != "system" and element_type not in _ELEMENT_INFO:
            msg = f"element_type must be one of {(*_ELEMENT_INFO, 'system')}, got {element_type!r}"
            raise ValueError(msg)
        xr = _require("xarray")
        if element_type == "system":
            every = [a for a in SystemAttr if a < self._system_size]
            chosen = every if attrs is None else list(attrs)
            data_vars = {}
            for a in chosen:
                series = self.system_series(cast("SystemAttr", a))
                data_vars[cast("SystemAttr", a).name] = ("time", series)
            return xr.Dataset(data_vars, coords={"time": self.times64})
        enum = _ELEMENT_INFO[element_type][0]
        chosen = list(enum) if attrs is None else list(attrs)
        names: list[str] = []
        data_vars = {}
        for a in chosen:
            names, panel = self._panel(element_type, self._check_attr(element_type, a))
            data_vars[a if isinstance(a, str) else a.name] = (["time", element_type], panel)
        return xr.Dataset(data_vars, coords={"time": self.times64, element_type: names})

    # -- context manager -------------------------------------------------
    def __enter__(self) -> Self:
        """Enter the context manager, returning the open handle."""
        return self

    def __exit__(self, *_exc: object) -> None:
        """Exit the context manager, closing the underlying SWMM handle."""
        self.close()
