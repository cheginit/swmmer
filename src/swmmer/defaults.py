"""Default values for SWMM input file elements.

This module contains dataclasses with default values for all SWMM elements
including nodes, links, subcatchments, and other model components.

Each dataclass provides:
- Default values for all fields
- columns(): Class method returning column names for the INP section header
- to_inp_row(name, **overrides): Method to generate a formatted INP file row; an
  override key the row does not read raises TypeError

Every default is in SI units (m, m^2, mm, mm/hr, and the SI weir coefficient).
``SWMMInputGenerator`` converts them for models with US flow units.
"""

from __future__ import annotations

__lazy_modules__ = [
    "ast",
    "collections.abc",
    "datetime",
    "inspect",
    "itertools",
    "numpy",
    "pathlib",
    "re",
]

import ast
import functools
import inspect
import itertools
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar, Literal, Self, cast, get_args

import numpy as np

if TYPE_CHECKING:
    from _typeshed import DataclassInstance

# Type aliases for SWMM options
FlowUnits = Literal["CFS", "GPM", "MGD", "CMS", "LPS", "MLD"]
_US_FLOW_UNITS = frozenset(("CFS", "GPM", "MGD"))
InfiltrationType = Literal[
    "HORTON", "MODIFIED_HORTON", "GREEN_AMPT", "MODIFIED_GREEN_AMPT", "CURVE_NUMBER"
]
FlowRouting = Literal["STEADY", "KINWAVE", "DYNWAVE"]
LinkOffsets = Literal["DEPTH", "ELEVATION"]
InertialDamping = Literal["NONE", "PARTIAL", "FULL"]
NormalFlowLimited = Literal["SLOPE", "FROUDE", "BOTH", "NONE"]
ForceMainEquation = Literal["H-W", "D-W"]
SurchargeMethod = Literal["EXTRAN", "SLOT"]
YesNo = Literal["YES", "NO"]

# Element type literals
OutfallType = Literal["FREE", "NORMAL", "FIXED", "TIDAL", "TIMESERIES"]
StorageCurveType = Literal["FUNCTIONAL", "TABULAR"]
OrificeType = Literal["SIDE", "BOTTOM"]
WeirType = Literal["TRANSVERSE", "SIDEFLOW", "V-NOTCH", "TRAPEZOIDAL", "ROADWAY"]
PumpStatus = Literal["ON", "OFF"]
XSectionShape = Literal[
    "CIRCULAR",
    "FORCE_MAIN",
    "FILLED_CIRCULAR",
    "RECT_CLOSED",
    "RECT_OPEN",
    "TRAPEZOIDAL",
    "TRIANGULAR",
    "HORIZ_ELLIPSE",
    "VERT_ELLIPSE",
    "ARCH",
    "PARABOLIC",
    "POWER",
    "RECT_TRIANGULAR",
    "RECT_ROUND",
    "MODBASKETHANDLE",
    "EGG",
    "HORSESHOE",
    "GOTHIC",
    "CATENARY",
    "SEMIELLIPTICAL",
    "BASKETHANDLE",
    "SEMICIRCULAR",
    "IRREGULAR",
    "CUSTOM",
    "STREET",
]
RainFormat = Literal["INTENSITY", "VOLUME", "CUMULATIVE"]
RainSource = Literal["TIMESERIES", "FILE"]
RainUnits = Literal["IN", "MM"]
SubareaRouteTo = Literal["IMPERVIOUS", "PERVIOUS", "OUTLET"]
BuildupFunction = Literal["NONE", "POW", "EXP", "SAT"]
WashoffFunction = Literal["NONE", "EXP", "RC", "EMC"]
NormalizerType = Literal["AREA", "CURBLENGTH"]
InletType = Literal["GRATE", "CURB", "COMBINATION", "SLOTTED", "DROP_GRATE", "DROP_CURB", "CUSTOM"]
GrateType = Literal[
    "P_BAR-50",
    "P_BAR-50x100",
    "P_BAR-30",
    "CURVED_VANE",
    "TILT_BAR-45",
    "TILT_BAR-30",
    "RETICULINE",
    "GENERIC",
]
ThroatType = Literal["HORIZONTAL", "INCLINED", "VERTICAL"]
InletPlacement = Literal["AUTOMATIC", "ON_GRADE", "ON_SAG"]


class _MissingValueError(ValueError):
    """A row column resolved to None, NaN, or infinity."""


def _require(owner: str, name: str, data: dict[str, Any], *columns: str) -> None:
    """Raise ValueError naming the ``columns`` of ``data`` that hold None."""
    if missing := [column for column in columns if data[column] is None]:
        msg = f"{owner} {name!r} needs {', '.join(missing)}"
        raise ValueError(msg)


def _format_value(value: Any) -> str:
    """Format a value for INP file output; None and non-finite numbers raise.

    SWMM splits a row on whitespace, so an empty cell shifts every later column, and it
    reads ``nan`` as a number.
    """
    if value is None or (isinstance(value, (float, np.floating)) and not np.isfinite(value)):
        raise _MissingValueError(repr(value))
    if value == "":
        return ""
    if isinstance(value, (bool, np.bool_)):
        return "YES" if value else "NO"
    if isinstance(value, float):
        return f"{value:.10g}"
    return str(value)


@functools.cache
def _keys_read_by_rows() -> dict[str, frozenset[str]]:
    """Map each class to the override keys its ``to_inp_row`` reads, from this module's source.

    The source is the one list of keys, including those read only in some branches.
    """
    # shortcut: without the .py source (a frozen app), unknown keys pass unchecked.
    try:
        tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
    except OSError:
        return {}
    keys: dict[str, frozenset[str]] = {}
    for cls in tree.body:
        if not isinstance(cls, ast.ClassDef):
            continue
        for fn in cls.body:
            if isinstance(fn, ast.FunctionDef) and fn.name == "to_inp_row":
                keys[cls.name] = frozenset(
                    key.value
                    for call in ast.walk(fn)
                    if isinstance(call, ast.Call)
                    and isinstance(call.func, ast.Attribute)
                    and call.func.attr == "get"
                    and isinstance(call.func.value, ast.Name)
                    and call.func.value.id == "overrides"
                    and call.args
                    and isinstance(key := call.args[0], ast.Constant)
                    and isinstance(key.value, str)
                )
    return keys


def _reject_unknown_keys[R: Callable[..., str]](row: R) -> R:
    """Make ``row`` raise TypeError for an override key it never reads, as for a bad keyword.

    A column that resolves to None, NaN, or infinity raises ValueError naming the row.
    """
    owner = row.__qualname__.split(".")[0]
    # The row's own arguments after self, which a caller may also pass by keyword.
    formal = [
        p.name
        for p in inspect.signature(row).parameters.values()
        if p.kind is p.POSITIONAL_OR_KEYWORD
    ][1:]

    @functools.wraps(row)
    def checked(self: Any, *args: Any, **overrides: Any) -> str:
        ids = ", ".join(map(repr, [*args, *(overrides[p] for p in formal if p in overrides)]))
        known = _keys_read_by_rows().get(owner)
        if known is not None and (unknown := sorted(set(overrides) - known - set(formal))):
            msg = f"{owner} row {ids}: unknown override keys {unknown}"
            raise TypeError(msg)
        try:
            return row(self, *args, **overrides)
        except _MissingValueError as exc:
            msg = f"{owner} row {ids}: a column holds {exc}; SWMM needs a value"
            raise ValueError(msg) from None

    return cast("R", checked)


def _parse_swmm_datetime(date_str: str, time_str: str) -> datetime:
    """Parse a SWMM ``MM/DD/YYYY`` date and an ``H:MM[:SS]`` or decimal-hour time."""
    day = datetime.strptime(date_str, "%m/%d/%Y")  # noqa: DTZ007
    if ":" not in time_str:
        return day + timedelta(hours=float(time_str))
    hours, minutes, *seconds = time_str.split(":")
    return day + timedelta(
        hours=int(hours), minutes=int(minutes), seconds=int(seconds[0]) if seconds else 0
    )


# Allowed values of the enumerated OPTIONS fields, from the Literal aliases;
# SWMMOptions.__post_init__ checks them.
_OPTION_CHOICES: dict[str, tuple[str, ...]] = {
    "flow_units": get_args(FlowUnits),
    "infiltration": get_args(InfiltrationType),
    "flow_routing": get_args(FlowRouting),
    "link_offsets": get_args(LinkOffsets),
    "inertial_damping": get_args(InertialDamping),
    "normal_flow_limited": get_args(NormalFlowLimited),
    "force_main_equation": get_args(ForceMainEquation),
    "surcharge_method": get_args(SurchargeMethod),
}


@dataclass
class SWMMOptions:
    """SWMM simulation options with defaults.

    All parameters have sensible defaults and can be overridden as needed.
    Dates may be unset at construction time; ``from_rain_data`` fills them
    from the rain timeseries before INP generation.
    """

    flow_units: FlowUnits = "LPS"
    infiltration: InfiltrationType = "HORTON"
    flow_routing: FlowRouting = "DYNWAVE"
    link_offsets: LinkOffsets = "DEPTH"
    # In m/m; SWMM raises any flatter conduit slope to it, which steadies flat networks.
    # to_inp_section writes the percent SWMM reads.
    min_slope: float = 0.001
    allow_ponding: bool = False
    skip_steady_state: bool = False
    start_date: str | None = None
    start_time: str | None = None
    report_start_date: str | None = None
    report_start_time: str | None = None
    end_date: str | None = None
    end_time: str | None = None
    sweep_start: str = "01/01"
    sweep_end: str = "12/31"
    dry_days: int = 0
    report_step: str = "00:15:00"
    wet_step: str = "00:05:00"
    dry_step: str = "01:00:00"
    routing_step: str = "00:00:05"
    rule_step: str | None = "00:00:00"
    inertial_damping: InertialDamping = "PARTIAL"
    normal_flow_limited: NormalFlowLimited = "BOTH"
    force_main_equation: ForceMainEquation = "H-W"
    variable_step: float = 0.75
    # SWMM's default of 0: lengthening short conduits lets the step grow, but DYNWAVE then
    # iterates too little per step and continuity degrades.
    lengthening_step: float = 0.0
    # Junction surface area that steadies DYNWAVE at shallow manholes (SWMM manual A.5).
    # None leaves SWMM's 12.566 sq ft (1.167 m^2) in either unit system.
    min_surfarea: float | None = None
    # SWMM's default of 8 leaves "max trials exceeded" continuity errors at surcharged
    # junctions with parallel orifices and weirs.
    max_trials: int = 20
    head_tolerance: float = 0.0
    sys_flow_tol: float = 5.0
    lat_flow_tol: float = 5.0
    minimum_step: float = 0.5
    threads: int = 1
    # The Preissmann slot is more stable than SWMM's default EXTRAN when pipes surcharge,
    # above all on flat terrain.
    surcharge_method: SurchargeMethod | None = "SLOT"

    _field_to_swmm: ClassVar[dict[str, str]] = {
        "flow_units": "FLOW_UNITS",
        "infiltration": "INFILTRATION",
        "flow_routing": "FLOW_ROUTING",
        "link_offsets": "LINK_OFFSETS",
        "min_slope": "MIN_SLOPE",
        "allow_ponding": "ALLOW_PONDING",
        "skip_steady_state": "SKIP_STEADY_STATE",
        "start_date": "START_DATE",
        "start_time": "START_TIME",
        "report_start_date": "REPORT_START_DATE",
        "report_start_time": "REPORT_START_TIME",
        "end_date": "END_DATE",
        "end_time": "END_TIME",
        "sweep_start": "SWEEP_START",
        "sweep_end": "SWEEP_END",
        "dry_days": "DRY_DAYS",
        "report_step": "REPORT_STEP",
        "wet_step": "WET_STEP",
        "dry_step": "DRY_STEP",
        "routing_step": "ROUTING_STEP",
        "rule_step": "RULE_STEP",
        "inertial_damping": "INERTIAL_DAMPING",
        "normal_flow_limited": "NORMAL_FLOW_LIMITED",
        "force_main_equation": "FORCE_MAIN_EQUATION",
        "variable_step": "VARIABLE_STEP",
        "lengthening_step": "LENGTHENING_STEP",
        "min_surfarea": "MIN_SURFAREA",
        "max_trials": "MAX_TRIALS",
        "head_tolerance": "HEAD_TOLERANCE",
        "sys_flow_tol": "SYS_FLOW_TOL",
        "lat_flow_tol": "LAT_FLOW_TOL",
        "minimum_step": "MINIMUM_STEP",
        "threads": "THREADS",
        "surcharge_method": "SURCHARGE_METHOD",
    }

    def __post_init__(self) -> None:
        """Validate option choices and backfill default start/end times."""
        for fld, choices in _OPTION_CHOICES.items():
            value = getattr(self, fld)
            if value is not None and value not in choices:
                msg = f"{fld} must be one of {choices}, got {value!r}"
                raise ValueError(msg)
        if self.start_date is not None and self.start_time is None:
            self.start_time = "00:00:00"
        if self.end_date is not None and self.end_time is None:
            self.end_time = "23:59:00"
        if self.report_start_date is None:
            self.report_start_date = self.start_date
        if self.report_start_time is None:
            self.report_start_time = self.start_time

    @classmethod
    def from_rain_data(
        cls,
        times: Sequence[datetime],
        *,
        sim_tail_hours: float = 24.0,
        validate_overlap: bool = False,
        **kwargs: Any,
    ) -> Self:
        """Create SWMMOptions with the simulation window derived from rain timestamps.

        START defaults to the rain's first timestamp and END to the end of its last
        interval plus ``sim_tail_hours``, so the run covers the recession after the rain;
        any ``start_date``/``end_date`` in ``kwargs`` overrides (filled only when ``None``).

        Parameters
        ----------
        times : Sequence[datetime]
            Rain-gage timestamps (the hyetograph interval starts).  ``pandas``
            ``Timestamp`` objects are accepted, since they subclass ``datetime``.
        sim_tail_hours : float, default 24.0
            Hours to extend END past the end of the last rain interval.
        validate_overlap : bool, default False
            If True, raise when an explicit start/end window is supplied that does
            not overlap the rain (avoids silent zero-rain runs for a user-provided
            ``.dat``).  Keyword-only.
        **kwargs
            Override any default option values.

        Returns
        -------
        SWMMOptions
            Options with START/END (and report start) populated.

        Raises
        ------
        ValueError
            If ``times`` is empty, or ``validate_overlap`` and the explicit
            window misses the rain.

        """
        times = list(times)
        if not times:
            msg = "from_rain_data requires at least one rain timestamp; got an empty sequence."
            raise ValueError(msg)
        times.sort()
        rain_lo, rain_hi = times[0], times[-1]
        # Timestamps start intervals of the gage's recording step, the shortest gap
        # between them, since a gage may skip dry intervals.
        step = min((b - a for a, b in itertools.pairwise(times) if b > a), default=timedelta(0))
        rain_end = rain_hi + step
        start_dt = rain_lo
        end_dt = rain_end + timedelta(hours=sim_tail_hours)
        if end_dt <= start_dt:
            msg = "one rain timestamp with sim_tail_hours 0 leaves the run no length"
            raise ValueError(msg)
        window = ("start_date", "start_time", "end_date", "end_time")
        check = validate_overlap and any(kwargs.get(k) for k in window)

        defaults = {
            "start_date": start_dt.strftime("%m/%d/%Y"),
            "start_time": start_dt.strftime("%H:%M:%S"),
            "end_date": end_dt.strftime("%m/%d/%Y"),
            "end_time": end_dt.strftime("%H:%M:%S"),
        }
        # A time of day from the rain only goes with a date from the rain.
        from_rain = {k for k in defaults if kwargs.get(k) is None}
        kwargs.update(
            {
                k: v
                for k, v in defaults.items()
                if k in from_rain
                and (k.endswith("_date") or k.replace("_time", "_date") in from_rain)
            }
        )
        options = cls(**kwargs)
        if check:
            win_start = _parse_swmm_datetime(
                cast("str", options.start_date), cast("str", options.start_time)
            )
            win_end = _parse_swmm_datetime(
                cast("str", options.end_date), cast("str", options.end_time)
            )
            # A lone timestamp has no interval, so its rain falls at that instant.
            before = rain_end <= win_start if step else rain_hi < win_start
            if before or rain_lo >= win_end:
                msg = (
                    f"Rain data spans [{rain_lo}, {rain_end}] but the simulation window is "
                    f"[{win_start}, {win_end}], so the run would see no rain. Align the "
                    "start and end with the rain, or drop the overrides to derive them from it."
                )
                raise ValueError(msg)
        return options

    def to_inp_section(self) -> str:
        """Generate OPTIONS section content."""
        if self.start_date is None or self.end_date is None:
            msg = "Start and end dates must be set before rendering INP section."
            raise ValueError(msg)
        lines = []
        for py_name, swmm_name in self._field_to_swmm.items():
            value = getattr(self, py_name)
            if value is not None:
                if py_name == "min_slope":
                    value *= 100  # SWMM reads MIN_SLOPE in percent
                lines.append(f"{swmm_name:<20} {_format_value(value)}")
        return "\n".join(lines)


@dataclass
class EvaporationOptions:
    """SWMM evaporation options."""

    constant: float = 0.0
    dry_only: YesNo = "NO"

    def to_inp_section(self) -> str:
        """Generate EVAPORATION section content."""
        return f"CONSTANT             {self.constant}\nDRY_ONLY             {self.dry_only}"


@dataclass
class ReportOptions:
    """SWMM report options."""

    input_report: YesNo = "YES"
    controls: YesNo = "YES"
    # Accepts "ALL", "NONE", or a space-separated list of element IDs.
    subcatchments: str = "ALL"
    nodes: str = "ALL"
    links: str = "ALL"

    def to_inp_section(self) -> str:
        """Generate REPORT section content."""
        lines = [
            f"INPUT                {self.input_report}",
            f"CONTROLS             {self.controls}",
        ]
        for key, value in (
            ("SUBCATCHMENTS", self.subcatchments),
            ("NODES", self.nodes),
            ("LINKS", self.links),
        ):
            # A quoted name may hold spaces; SWMM reads it as one token.
            names = re.findall(r'"[^"]*"|\S+', value)
            # SWMM reads at most 40 tokens per line, the keyword included.
            lines.extend(
                f"{key:<20} {' '.join(names[i : i + 39])}" for i in range(0, len(names), 39)
            )
        return "\n".join(lines)


# --- Node Defaults ---


@dataclass
class JunctionDefaults:
    """Default values for junction nodes."""

    invert_elev: float = 0.0
    max_depth: float = 0.0
    init_depth: float = 0.0
    surcharge_depth: float = 0.0
    ponded_area: float = 0.0

    _columns: ClassVar[list[str]] = [
        "Name",
        "InvertElev",
        "MaxDepth",
        "InitDepth",
        "SurchargeDepth",
        "PondedArea",
    ]
    _widths: ClassVar[list[int]] = [16, 12, 12, 12, 16, 12]

    @classmethod
    def columns(cls) -> list[str]:
        """Return the ordered INP column headers for this section."""
        return cls._columns

    @_reject_unknown_keys
    def to_inp_row(self, name: str, **overrides: Any) -> str:
        """Generate INP file row for a junction."""
        data = {
            "InvertElev": overrides.get(
                "InvertElev", overrides.get("invert_elev", self.invert_elev)
            ),
            "MaxDepth": overrides.get("MaxDepth", overrides.get("max_depth", self.max_depth)),
            "InitDepth": overrides.get("InitDepth", overrides.get("init_depth", self.init_depth)),
            "SurchargeDepth": overrides.get(
                "SurchargeDepth", overrides.get("surcharge_depth", self.surcharge_depth)
            ),
            "PondedArea": overrides.get(
                "PondedArea", overrides.get("ponded_area", self.ponded_area)
            ),
        }
        w = self._widths
        return (
            f"{name:<{w[0]}} {_format_value(data['InvertElev']):<{w[1]}} "
            f"{_format_value(data['MaxDepth']):<{w[2]}} {_format_value(data['InitDepth']):<{w[3]}} "
            f"{_format_value(data['SurchargeDepth']):<{w[4]}} {_format_value(data['PondedArea'])}"
        )


@dataclass
class OutfallDefaults:
    """Default values for outfall nodes."""

    invert_elev: float = 0.0
    outfall_type: OutfallType = "FREE"
    stage_or_timeseries: str = ""
    tide_gate: YesNo = "NO"
    route_to: str = ""

    _columns: ClassVar[list[str]] = [
        "Name",
        "InvertElev",
        "OutfallType",
        "StageOrTimeseries",
        "TideGate",
        "RouteTo",
    ]
    _widths: ClassVar[list[int]] = [16, 10, 10, 16, 8, 16]

    @classmethod
    def columns(cls) -> list[str]:
        """Return the ordered INP column headers for this section."""
        return cls._columns

    @_reject_unknown_keys
    def to_inp_row(self, name: str, **overrides: Any) -> str:
        """Generate INP file row for an outfall."""
        data = {
            "InvertElev": overrides.get(
                "InvertElev", overrides.get("invert_elev", self.invert_elev)
            ),
            "OutfallType": overrides.get(
                "OutfallType", overrides.get("outfall_type", self.outfall_type)
            ),
            "StageOrTimeseries": overrides.get(
                "StageOrTimeseries", overrides.get("stage_or_timeseries", self.stage_or_timeseries)
            ),
            "TideGate": overrides.get("TideGate", overrides.get("tide_gate", self.tide_gate)),
            "RouteTo": overrides.get("RouteTo", overrides.get("route_to", self.route_to)),
        }
        if str(data["TideGate"]).upper() == "YES" and data["RouteTo"]:
            # SWMM reads the gate only as the row's last value (node.c outfall_readParams).
            msg = f"outfall {name!r}: SWMM ignores a tide gate on an outfall that routes to {data['RouteTo']!r}"
            raise ValueError(msg)
        w = self._widths
        return (
            f"{name:<{w[0]}} {_format_value(data['InvertElev']):<{w[1]}} "
            f"{data['OutfallType']:<{w[2]}} {data['StageOrTimeseries']:<{w[3]}} "
            f"{data['TideGate']:<{w[4]}} {data['RouteTo']}"
        ).rstrip()


@dataclass
class StorageDefaults:
    """Default values for storage units.

    ``max_depth`` and the area have no default.  A FUNCTIONAL unit's surface area is
    ``constant + coefficient * depth**exponent``, in m2 (ft2 for US flow units), so give
    ``constant`` for a constant area; a TABULAR unit names its curve in ``coefficient``.

    ``surcharge_depth`` is SWMM's SurDepth: the depth above ``max_depth``, in m (ft),
    that the unit can surcharge before it floods.  The optional trailing Green-Ampt
    columns (``psi``, ``ksat``, ``imd``) describe exfiltration through the storage
    bottom, used when a storage unit drains by percolation.  When ``ksat`` is positive,
    the row is extended with their values.
    """

    invert_elev: float = 0.0
    max_depth: float | None = None
    init_depth: float = 0.0
    storage_curve: StorageCurveType = "FUNCTIONAL"
    coefficient: float | str = 0.0
    exponent: float = 0.0
    constant: float = 0.0
    surcharge_depth: float = 0.0
    evap_frac: float = 0.0
    psi: float = 0.0  # Green-Ampt suction head (mm)
    ksat: float = 0.0  # Green-Ampt saturated conductivity (mm/hr)
    imd: float = 0.0  # Green-Ampt initial moisture deficit (dimensionless)

    _columns: ClassVar[list[str]] = [
        "Name",
        "InvertElev",
        "MaxDepth",
        "InitDepth",
        "StorageCurve",
        "Coefficient",
        "Exponent",
        "Constant",
        "SurDepth",
        "EvapFrac",
        "Psi",
        "Ksat",
        "IMD",
    ]
    _widths: ClassVar[list[int]] = [16, 8, 10, 10, 10, 8, 8, 8, 8, 8, 8, 8, 8]

    @classmethod
    def columns(cls) -> list[str]:
        """Return the ordered INP column headers for this section."""
        return cls._columns

    @_reject_unknown_keys
    def to_inp_row(self, name: str, **overrides: Any) -> str:
        """Generate INP file row for a storage unit.

        SWMM uses different field layouts depending on the curve type:
        - FUNCTIONAL: Name Elev MaxD InitD FUNCTIONAL Coeff Exp Const SurDepth Fevap (Psi Ksat IMD)
        - TABULAR:    Name Elev MaxD InitD TABULAR CurveName SurDepth Fevap (Psi Ksat IMD)

        The Green-Ampt tail (Psi/Ksat/IMD) is written only when ``ksat`` is
        positive.  A TABULAR unit takes its curve name from ``coefficient``.
        """
        data = {
            "InvertElev": overrides.get(
                "InvertElev", overrides.get("invert_elev", self.invert_elev)
            ),
            "MaxDepth": overrides.get("MaxDepth", overrides.get("max_depth", self.max_depth)),
            "InitDepth": overrides.get("InitDepth", overrides.get("init_depth", self.init_depth)),
            "StorageCurve": overrides.get(
                "StorageCurve", overrides.get("storage_curve", self.storage_curve)
            ),
            "Coefficient": overrides.get(
                "Coefficient", overrides.get("coefficient", self.coefficient)
            ),
            "Exponent": overrides.get("Exponent", overrides.get("exponent", self.exponent)),
            "Constant": overrides.get("Constant", overrides.get("constant", self.constant)),
            "SurDepth": overrides.get(
                "SurDepth", overrides.get("surcharge_depth", self.surcharge_depth)
            ),
            "EvapFrac": overrides.get("EvapFrac", overrides.get("evap_frac", self.evap_frac)),
            "Psi": overrides.get("Psi", overrides.get("psi", self.psi)),
            "Ksat": overrides.get("Ksat", overrides.get("ksat", self.ksat)),
            "IMD": overrides.get("IMD", overrides.get("imd", self.imd)),
        }
        _require("storage", name, data, "MaxDepth")
        w = self._widths
        common = (
            f"{name:<{w[0]}} {_format_value(data['InvertElev']):<{w[1]}} "
            f"{_format_value(data['MaxDepth']):<{w[2]}} {_format_value(data['InitDepth']):<{w[3]}} "
        )
        seepage_tail = ""
        if float(data["Ksat"]) > 0:
            seepage_tail = (
                f" {_format_value(data['Psi']):<{w[10]}} "
                f"{_format_value(data['Ksat']):<{w[11]}} "
                f"{_format_value(data['IMD'])}"
            )
        if str(data["StorageCurve"]).upper() == "TABULAR":
            if not isinstance(data["Coefficient"], str):
                msg = f"storage {name!r} is TABULAR: pass the curve name as coefficient"
                raise ValueError(msg)
            # TABULAR: CurveName replaces Coeff/Exp/Const
            return (
                f"{common}{data['StorageCurve']:<{w[4]}} {data['Coefficient']:<{w[5]}} "
                f"{_format_value(data['SurDepth']):<{w[8]}} "
                f"{_format_value(data['EvapFrac'])}{seepage_tail}"
            )
        _require("storage", name, data, "Coefficient", "Exponent", "Constant")
        if not float(data["Coefficient"]) and not float(data["Constant"]):
            msg = f"storage {name!r} has no area: give constant or coefficient"
            raise ValueError(msg)
        return (
            f"{common}{data['StorageCurve']:<{w[4]}} {_format_value(data['Coefficient']):<{w[5]}} "
            f"{_format_value(data['Exponent']):<{w[6]}} {_format_value(data['Constant']):<{w[7]}} "
            f"{_format_value(data['SurDepth']):<{w[8]}} "
            f"{_format_value(data['EvapFrac'])}{seepage_tail}"
        )


# --- Link Defaults ---


@dataclass
class ConduitDefaults:
    """Default values for conduit links.

    ``length``, in m (ft for US flow units), has no default; SWMM rejects a conduit
    whose length is 0.
    """

    length: float | None = None
    roughness: float = 0.01
    # SWMM's default: any positive offset is a drop, which SWMM routes as free fall.
    in_offset: float = 0.0  # m
    out_offset: float = 0.0  # m
    init_flow: float = 0.0
    max_flow: float = 0.0  # SWMM reads 0 as no limit

    _columns: ClassVar[list[str]] = [
        "Name",
        "InletNode",
        "OutletNode",
        "Length",
        "Roughness",
        "InOffset",
        "OutOffset",
        "InitFlow",
        "MaxFlow",
    ]
    _widths: ClassVar[list[int]] = [16, 16, 16, 10, 10, 10, 10, 10, 10]

    @classmethod
    def columns(cls) -> list[str]:
        """Return the ordered INP column headers for this section."""
        return cls._columns

    @_reject_unknown_keys
    def to_inp_row(self, name: str, **overrides: Any) -> str:
        """Generate INP file row for a conduit."""
        inlet = overrides.get("InletNode", overrides.get("inlet_node", ""))
        outlet = overrides.get("OutletNode", overrides.get("outlet_node", ""))
        data = {
            "Length": overrides.get("Length", overrides.get("length", self.length)),
            "Roughness": overrides.get("Roughness", overrides.get("roughness", self.roughness)),
            "InOffset": overrides.get("InOffset", overrides.get("in_offset", self.in_offset)),
            "OutOffset": overrides.get("OutOffset", overrides.get("out_offset", self.out_offset)),
            "InitFlow": overrides.get("InitFlow", overrides.get("init_flow", self.init_flow)),
            "MaxFlow": overrides.get("MaxFlow", overrides.get("max_flow", self.max_flow)),
        }
        _require("conduit", name, data, "Length")
        w = self._widths
        return (
            f"{name:<{w[0]}} {inlet:<{w[1]}} {outlet:<{w[2]}} "
            f"{_format_value(data['Length']):<{w[3]}} {_format_value(data['Roughness']):<{w[4]}} "
            f"{_format_value(data['InOffset']):<{w[5]}} {_format_value(data['OutOffset']):<{w[6]}} "
            f"{_format_value(data['InitFlow']):<{w[7]}} {_format_value(data['MaxFlow'])}"
        )


@dataclass
class PumpDefaults:
    """Default values for pump links."""

    init_status: PumpStatus = "ON"
    depth: float = 0.0
    shutoff_depth: float = 0.0

    _columns: ClassVar[list[str]] = [
        "Name",
        "InletNode",
        "OutletNode",
        "PumpCurve",
        "InitStatus",
        "Depth",
        "ShutoffDepth",
    ]
    _widths: ClassVar[list[int]] = [16, 16, 16, 16, 8, 8, 12]

    @classmethod
    def columns(cls) -> list[str]:
        """Return the ordered INP column headers for this section."""
        return cls._columns

    @_reject_unknown_keys
    def to_inp_row(self, name: str, **overrides: Any) -> str:
        """Generate INP file row for a pump."""
        inlet = overrides.get("InletNode", overrides.get("inlet_node", ""))
        outlet = overrides.get("OutletNode", overrides.get("outlet_node", ""))
        # An empty curve collapses the columns; * is SWMM's ideal pump.
        curve = overrides.get("PumpCurve", overrides.get("pump_curve"))
        curve = "*" if curve is None or curve == "" else curve
        data = {
            "InitStatus": overrides.get(
                "InitStatus", overrides.get("init_status", self.init_status)
            ),
            "Depth": overrides.get("Depth", overrides.get("depth", self.depth)),
            "ShutoffDepth": overrides.get(
                "ShutoffDepth", overrides.get("shutoff_depth", self.shutoff_depth)
            ),
        }
        w = self._widths
        return (
            f"{name:<{w[0]}} {inlet:<{w[1]}} {outlet:<{w[2]}} {curve:<{w[3]}} "
            f"{data['InitStatus']:<{w[4]}} {_format_value(data['Depth']):<{w[5]}} "
            f"{_format_value(data['ShutoffDepth'])}"
        )


@dataclass
class OrificeDefaults:
    """Default values for orifice links.

    ``flap_gate`` defaults to "NO", as in SWMM.  A gate blocks reverse flow and adds a
    head loss to forward flow, so set "YES" only for an orifice that has one.
    """

    orifice_type: OrificeType = "SIDE"
    crest_height: float = 0.0
    disch_coeff: float = 0.65
    flap_gate: YesNo = "NO"
    open_close_time: float = 0.0

    _columns: ClassVar[list[str]] = [
        "Name",
        "InletNode",
        "OutletNode",
        "OrificeType",
        "CrestHeight",
        "DischCoeff",
        "FlapGate",
        "OpenCloseTime",
    ]
    _widths: ClassVar[list[int]] = [16, 16, 16, 12, 10, 10, 8, 12]

    @classmethod
    def columns(cls) -> list[str]:
        """Return the ordered INP column headers for this section."""
        return cls._columns

    @_reject_unknown_keys
    def to_inp_row(self, name: str, **overrides: Any) -> str:
        """Generate INP file row for an orifice."""
        inlet = overrides.get("InletNode", overrides.get("inlet_node", ""))
        outlet = overrides.get("OutletNode", overrides.get("outlet_node", ""))
        data = {
            "OrificeType": overrides.get(
                "OrificeType", overrides.get("orifice_type", self.orifice_type)
            ),
            "CrestHeight": overrides.get(
                "CrestHeight", overrides.get("crest_height", self.crest_height)
            ),
            "DischCoeff": overrides.get(
                "DischCoeff", overrides.get("disch_coeff", self.disch_coeff)
            ),
            "FlapGate": overrides.get("FlapGate", overrides.get("flap_gate", self.flap_gate)),
            "OpenCloseTime": overrides.get(
                "OpenCloseTime", overrides.get("open_close_time", self.open_close_time)
            ),
        }
        w = self._widths
        return (
            f"{name:<{w[0]}} {inlet:<{w[1]}} {outlet:<{w[2]}} {data['OrificeType']:<{w[3]}} "
            f"{_format_value(data['CrestHeight']):<{w[4]}} {_format_value(data['DischCoeff']):<{w[5]}} "
            f"{data['FlapGate']:<{w[6]}} {_format_value(data['OpenCloseTime'])}"
        )


@dataclass
class WeirDefaults:
    """Default values for weir links.

    ``flap_gate`` defaults to "NO", as in SWMM.  A gate blocks reverse flow and adds a
    head loss to forward flow, so set "YES" only for a weir that has one.  SWMM ignores
    the gate of a ROADWAY weir.  A TRAPEZOIDAL weir's sloped sides pass flow only with a
    positive ``end_coeff``, which SWMM sets to 0 when it is left out.
    """

    weir_type: WeirType = "TRANSVERSE"
    crest_height: float = 0.0
    # SI sharp-crested transverse weir; US models get 3.33. Used when a weir sets none.
    disch_coeff: float = 1.84
    flap_gate: YesNo = "NO"
    end_con: float = 0.0
    end_coeff: float = 0.0
    # YES lets a weir flow as an orifice once water covers its opening; without it, a weir
    # drowned by a parallel orifice oscillates every step (SWMM Applications Manual 7.3).
    surcharge: YesNo = "YES"

    _columns: ClassVar[list[str]] = [
        "Name",
        "InletNode",
        "OutletNode",
        "WeirType",
        "CrestHeight",
        "DischCoeff",
        "FlapGate",
        "EndCon",
        "EndCoeff",
        "Surcharge",
    ]
    _widths: ClassVar[list[int]] = [16, 16, 16, 12, 10, 10, 8, 8, 10, 10]

    @classmethod
    def columns(cls) -> list[str]:
        """Return the ordered INP column headers for this section."""
        return cls._columns

    @_reject_unknown_keys
    def to_inp_row(self, name: str, **overrides: Any) -> str:
        """Generate INP file row for a weir."""
        inlet = overrides.get("InletNode", overrides.get("inlet_node", ""))
        outlet = overrides.get("OutletNode", overrides.get("outlet_node", ""))
        data = {
            "WeirType": overrides.get("WeirType", overrides.get("weir_type", self.weir_type)),
            "CrestHeight": overrides.get(
                "CrestHeight", overrides.get("crest_height", self.crest_height)
            ),
            "DischCoeff": overrides.get(
                "DischCoeff", overrides.get("disch_coeff", self.disch_coeff)
            ),
            "FlapGate": overrides.get("FlapGate", overrides.get("flap_gate", self.flap_gate)),
            "EndCon": overrides.get("EndCon", overrides.get("end_con", self.end_con)),
            "EndCoeff": overrides.get("EndCoeff", overrides.get("end_coeff", self.end_coeff)),
            "Surcharge": overrides.get("Surcharge", overrides.get("surcharge", self.surcharge)),
        }
        w = self._widths
        return (
            f"{name:<{w[0]}} {inlet:<{w[1]}} {outlet:<{w[2]}} {data['WeirType']:<{w[3]}} "
            f"{_format_value(data['CrestHeight']):<{w[4]}} {_format_value(data['DischCoeff']):<{w[5]}} "
            f"{data['FlapGate']:<{w[6]}} {_format_value(data['EndCon']):<{w[7]}} "
            f"{_format_value(data['EndCoeff']):<{w[8]}} {data['Surcharge']}"
        )


@dataclass
class OutletDefaults:
    """Default values for outlet links.

    ``qcoeff`` has no default: it is the coefficient of a FUNCTIONAL outlet, whose flow
    is ``qcoeff * head**qexpon``, or the rating curve name of a TABULAR one.
    """

    outflow_height: float = 0.0
    outlet_type: str = "FUNCTIONAL/DEPTH"
    qcoeff: float | str | None = None
    qexpon: float = 1.0
    flap_gate: YesNo = "NO"

    _columns: ClassVar[list[str]] = [
        "Name",
        "InletNode",
        "OutletNode",
        "OutflowHeight",
        "OutletType",
        "Qcoeff",
        "Qexpon",
        "FlapGate",
    ]
    _widths: ClassVar[list[int]] = [16, 16, 16, 10, 20, 10, 8, 8]

    @classmethod
    def columns(cls) -> list[str]:
        """Return the ordered INP column headers for this section."""
        return cls._columns

    @_reject_unknown_keys
    def to_inp_row(self, name: str, **overrides: Any) -> str:
        """Generate INP file row for an outlet."""
        inlet = overrides.get("InletNode", overrides.get("inlet_node", ""))
        outlet = overrides.get("OutletNode", overrides.get("outlet_node", ""))
        data = {
            "OutflowHeight": overrides.get(
                "OutflowHeight", overrides.get("outflow_height", self.outflow_height)
            ),
            "OutletType": overrides.get(
                "OutletType", overrides.get("outlet_type", self.outlet_type)
            ),
            "Qcoeff": overrides.get("Qcoeff", overrides.get("qcoeff", self.qcoeff)),
            "Qexpon": overrides.get("Qexpon", overrides.get("qexpon", self.qexpon)),
            "FlapGate": overrides.get("FlapGate", overrides.get("flap_gate", self.flap_gate)),
        }
        _require("outlet", name, data, "Qcoeff")
        w = self._widths
        head = (
            f"{name:<{w[0]}} {inlet:<{w[1]}} {outlet:<{w[2]}} "
            f"{_format_value(data['OutflowHeight']):<{w[3]}} {data['OutletType']:<{w[4]}} "
        )
        if str(data["OutletType"]).upper().startswith("TABULAR"):
            # TABULAR: Qcoeff holds the curve name and there is no exponent column.
            return f"{head}{data['Qcoeff']:<{w[5]}} {data['FlapGate']}"
        return (
            f"{head}{_format_value(data['Qcoeff']):<{w[5]}} "
            f"{_format_value(data['Qexpon']):<{w[6]}} {data['FlapGate']}"
        )


# Parameters each shape needs positive besides Geom1 (xsect.c xsect_setParams).
_SHAPE_NEEDS: dict[str, tuple[str, ...]] = {
    "FORCE_MAIN": ("Geom2",),
    "RECT_CLOSED": ("Geom2",),
    "RECT_OPEN": ("Geom2",),
    "RECT_TRIANGULAR": ("Geom2", "Geom3"),
    "RECT_ROUND": ("Geom2",),
    "MODBASKETHANDLE": ("Geom2",),
    "TRIANGULAR": ("Geom2",),
    "PARABOLIC": ("Geom2",),
    "POWER": ("Geom2", "Geom3"),
}


@dataclass
class XSectionDefaults:
    """Default values for cross-sections.

    ``geom1``, the full height or diameter in m (ft for US flow units), has no default,
    and shapes with a width or a second parameter need a positive ``geom2`` (see
    ``_SHAPE_NEEDS``).  An ARCH or ELLIPSE section with ``geom2`` 0 reads ``geom1`` as
    one of SWMM's standard size codes.  A STREET section names a ``[STREETS]`` design
    in ``geom1`` and takes nothing else: SWMM reads its roughness from the street, not
    the conduit, and its barrels as one.
    """

    shape: XSectionShape = "CIRCULAR"
    geom1: float | None = None
    geom2: float = 0.0
    geom3: float = 0.0
    geom4: float = 0.0
    barrels: int = 1
    culvert: str = ""

    _columns: ClassVar[list[str]] = [
        "Link",
        "Shape",
        "Geom1",
        "Geom2",
        "Geom3",
        "Geom4",
        "Barrels",
        "Culvert",
    ]
    _widths: ClassVar[list[int]] = [16, 12, 16, 10, 10, 10, 10, 10]

    @classmethod
    def columns(cls) -> list[str]:
        """Return the ordered INP column headers for this section."""
        return cls._columns

    @_reject_unknown_keys
    def to_inp_row(self, name: str, **overrides: Any) -> str:
        """Generate INP file row for a cross-section."""
        data = {
            "Shape": overrides.get("Shape", overrides.get("shape", self.shape)),
            "Geom1": overrides.get("Geom1", overrides.get("geom1", self.geom1)),
            "Geom2": overrides.get("Geom2", overrides.get("geom2", self.geom2)),
            "Geom3": overrides.get("Geom3", overrides.get("geom3", self.geom3)),
            "Geom4": overrides.get("Geom4", overrides.get("geom4", self.geom4)),
            "Barrels": overrides.get("Barrels", overrides.get("barrels", self.barrels)),
            "Culvert": overrides.get("Culvert", overrides.get("culvert", self.culvert)),
        }
        _require("cross-section", name, data, "Geom1", "Geom2", "Geom3", "Geom4")
        shape = str(data["Shape"]).upper()
        if shape == "STREET":
            ignored = [k for k in ("Geom2", "Geom3", "Geom4") if data[k] != 0]
            ignored += [k for k in ("Barrels", "Culvert") if data[k] not in (1, "")]
            if ignored:
                msg = f"STREET cross-section {name!r} takes only geom1; SWMM ignores {ignored}"
                raise ValueError(msg)
            w = self._widths
            return f"{name:<{w[0]}} {data['Shape']:<{w[1]}} {data['Geom1']}"
        if shape == "CUSTOM" and not isinstance(data["Geom2"], str):
            msg = f"CUSTOM cross-section {name!r} needs its shape curve name in geom2"
            raise ValueError(msg)
        if missing := [g for g in _SHAPE_NEEDS.get(shape, ()) if not float(data[g]) > 0]:
            msg = f"{shape} cross-section {name!r} needs a positive {', '.join(missing)}"
            raise ValueError(msg)
        if shape == "TRAPEZOIDAL" and not any(
            float(data[g]) > 0 for g in ("Geom2", "Geom3", "Geom4")
        ):
            msg = f"TRAPEZOIDAL cross-section {name!r} needs a bottom width or a side slope"
            raise ValueError(msg)
        w = self._widths
        return (
            f"{name:<{w[0]}} {data['Shape']:<{w[1]}} {_format_value(data['Geom1']):<{w[2]}} "
            f"{_format_value(data['Geom2']):<{w[3]}} {_format_value(data['Geom3']):<{w[4]}} "
            f"{_format_value(data['Geom4']):<{w[5]}} {_format_value(data['Barrels']):<{w[6]}} "
            f"{data['Culvert']}"
        ).rstrip()


@dataclass
class TransectDefaults:
    """Default values for an irregular-channel transect (``[TRANSECTS]``, HEC-2 format).

    Stations and elevations have no default: pass ``Stations`` and ``Elevations``, in
    model length units, from left to right.  The bank stations default to the first and
    last station, so the whole section is main channel, and the overbank roughness
    defaults to the channel's.
    """

    n_channel: float = 0.035
    n_left: float | None = None
    n_right: float | None = None
    x_left: float | None = None
    x_right: float | None = None
    l_factor: float = 0.0  # meander modifier; 0 means none
    w_factor: float = 0.0  # station width multiplier; 0 means none
    e_offset: float = 0.0  # added to every elevation

    @_reject_unknown_keys
    def to_inp_row(self, name: str, **overrides: Any) -> str:
        """Generate the NC, X1, and GR lines of one transect."""
        stations = [float(x) for x in overrides.get("Stations", overrides.get("stations", []))]
        elevations = [
            float(y) for y in overrides.get("Elevations", overrides.get("elevations", []))
        ]
        if len(stations) != len(elevations) or len(stations) < 2:
            msg = (
                f"transect {name!r} needs at least two stations, one elevation each:"
                f" got {len(stations)} stations and {len(elevations)} elevations"
            )
            raise ValueError(msg)
        n_channel = overrides.get("Nchannel", overrides.get("n_channel", self.n_channel))
        n_left = overrides.get("Nleft", overrides.get("n_left", self.n_left))
        n_right = overrides.get("Nright", overrides.get("n_right", self.n_right))
        x_left = overrides.get("Xleft", overrides.get("x_left", self.x_left))
        x_right = overrides.get("Xright", overrides.get("x_right", self.x_right))
        x1 = [
            name,
            len(stations),
            stations[0] if x_left is None else x_left,
            stations[-1] if x_right is None else x_right,
            0,
            0,
            overrides.get("Lfactor", overrides.get("l_factor", self.l_factor)),
            overrides.get("Wfactor", overrides.get("w_factor", self.w_factor)),
            overrides.get("Eoffset", overrides.get("e_offset", self.e_offset)),
        ]
        nc = [n_channel if n is None else n for n in (n_left, n_right)] + [n_channel]
        pairs = [f"{_format_value(y)} {_format_value(x)}" for x, y in zip(stations, elevations)]
        lines = [
            "NC " + " ".join(_format_value(n) for n in nc),
            "X1 " + " ".join(_format_value(v) for v in x1),
            # HEC-2 holds five elevation-station pairs per GR line.
            *("GR " + "  ".join(pairs[i : i + 5]) for i in range(0, len(pairs), 5)),
        ]
        return "\n".join(lines)


@dataclass
class StreetDefaults:
    """Default values for a street cross-section design (``[STREETS]``).

    A conduit's STREET cross-section names the design in ``geom1``.  The distance from
    curb to crown, the curb height, the cross slope (percent), and the roadway's
    Manning's n have no default.  The rest keep SWMM's defaults: no depressed gutter,
    two sides, and no backing.  A backing with a positive width needs a positive slope
    (percent) and Manning's n.  Lengths are in m, or ft for US flow units.
    """

    crown_width: float | None = None
    curb_height: float | None = None
    cross_slope: float | None = None
    roughness: float | None = None
    gutter_depression: float = 0.0
    gutter_width: float = 0.0
    sides: int = 2
    backing_width: float = 0.0
    backing_slope: float = 0.0
    backing_roughness: float = 0.0

    _columns: ClassVar[list[str]] = [
        "Name",
        "CrownWidth",
        "CurbHeight",
        "CrossSlope",
        "Roughness",
        "GutterDepression",
        "GutterWidth",
        "Sides",
        "BackingWidth",
        "BackingSlope",
        "BackingRoughness",
    ]
    _widths: ClassVar[list[int]] = [16, 10, 10, 10, 10, 10, 10, 6, 10, 10, 10]

    @classmethod
    def columns(cls) -> list[str]:
        """Return the ordered INP column headers for this section."""
        return cls._columns

    @_reject_unknown_keys
    def to_inp_row(self, name: str, **overrides: Any) -> str:
        """Generate INP file row for a street."""
        data = {
            "CrownWidth": overrides.get(
                "CrownWidth", overrides.get("crown_width", self.crown_width)
            ),
            "CurbHeight": overrides.get(
                "CurbHeight", overrides.get("curb_height", self.curb_height)
            ),
            "CrossSlope": overrides.get(
                "CrossSlope", overrides.get("cross_slope", self.cross_slope)
            ),
            "Roughness": overrides.get("Roughness", overrides.get("roughness", self.roughness)),
            "GutterDepression": overrides.get(
                "GutterDepression", overrides.get("gutter_depression", self.gutter_depression)
            ),
            "GutterWidth": overrides.get(
                "GutterWidth", overrides.get("gutter_width", self.gutter_width)
            ),
            "Sides": overrides.get("Sides", overrides.get("sides", self.sides)),
            "BackingWidth": overrides.get(
                "BackingWidth", overrides.get("backing_width", self.backing_width)
            ),
            "BackingSlope": overrides.get(
                "BackingSlope", overrides.get("backing_slope", self.backing_slope)
            ),
            "BackingRoughness": overrides.get(
                "BackingRoughness", overrides.get("backing_roughness", self.backing_roughness)
            ),
        }
        _require("street", name, data, "CrownWidth", "CurbHeight", "CrossSlope", "Roughness")
        w = self._widths
        cells = " ".join(f"{_format_value(v):<{k}}" for v, k in zip(data.values(), w[1:]))
        return f"{name:<{w[0]}} {cells}".rstrip()


# The keys each inlet type reads besides its type, in the order SWMM reads them.
_GRATE_KEYS = ("Length", "Width", "GrateType", "OpenArea", "SplashVelocity")
_GRATE_TYPES = get_args(GrateType)
_INLET_KEYS: dict[str, tuple[str, ...]] = {
    "GRATE": _GRATE_KEYS,
    "DROP_GRATE": _GRATE_KEYS,
    "CURB": ("Length", "Height", "ThroatType"),
    "DROP_CURB": ("Length", "Height"),
    "SLOTTED": ("Length", "Width"),
    "CUSTOM": ("Curve",),
    "COMBINATION": ("Grate", "Curb"),
}


@dataclass
class InletDefaults:
    """Default values for an inlet design (``[INLETS]``).

    ``inlet_type`` sets the keys a design takes, in m, or ft for US flow units:

    - GRATE and DROP_GRATE: ``length``, ``width``, and ``grate_type``.  A GENERIC grate
      also needs ``open_area``, the open fraction of the grate, and takes a
      ``splash_velocity`` (m/s or ft/s, default 0).
    - CURB: ``length``, ``height``, and ``throat_type`` (default VERTICAL).
    - DROP_CURB: ``length`` and ``height``.
    - SLOTTED: ``length`` and ``width``.
    - CUSTOM: ``curve``, a DIVERSION or RATING curve of captured flow.
    - COMBINATION: ``grate``, the keys of a GRATE design, and ``curb``, those of a CURB
      design, written as two lines under one name.

    ``[INLET_USAGE]`` places a GRATE, CURB, COMBINATION, or SLOTTED inlet in a STREET
    conduit, a drop inlet in a RECT_OPEN or TRAPEZOIDAL one, and a CUSTOM inlet in any
    conduit.

    The grate type check folds case the way Python does, so a non-ASCII look-alike of a
    keyword, such as GENERIC spelled with a dotless i (U+0131), passes here and SWMM
    refuses it with ERROR 205.
    """

    inlet_type: InletType | None = None
    length: float | None = None
    width: float | None = None
    height: float | None = None
    grate_type: GrateType | None = None
    open_area: float | None = None
    splash_velocity: float = 0.0
    throat_type: ThroatType = "VERTICAL"
    curve: str | None = None

    _columns: ClassVar[list[str]] = ["Name", "Type", "Parameters"]
    _widths: ClassVar[list[int]] = [16, 12, 10]

    @classmethod
    def columns(cls) -> list[str]:
        """Return the ordered INP column headers for this section."""
        return cls._columns

    @_reject_unknown_keys
    def to_inp_row(self, name: str, **overrides: Any) -> str:
        """Generate the INP line of an inlet design, or the two lines of a COMBINATION."""
        kind = str(overrides.get("InletType", overrides.get("inlet_type", self.inlet_type)))
        kind = kind.upper()
        if kind not in _INLET_KEYS:
            msg = f"inlet {name!r} has type {kind!r}; SWMM reads {list(_INLET_KEYS)}"
            raise ValueError(msg)
        given = {
            key if key[:1].isupper() else key.title().replace("_", "") for key in overrides
        } - {"InletType"}
        if unread := sorted(given - set(_INLET_KEYS[kind])):
            msg = f"{kind} inlet {name!r}: SWMM does not read {unread}"
            raise TypeError(msg)
        if kind == "COMBINATION":
            parts: dict[str, Any] = {
                "GRATE": overrides.get("Grate", overrides.get("grate")),
                "CURB": overrides.get("Curb", overrides.get("curb")),
            }
            if not all(isinstance(props, dict) for props in parts.values()):
                msg = f"COMBINATION inlet {name!r} needs a grate dict and a curb dict"
                raise ValueError(msg)
            return "\n".join(
                self.to_inp_row(name, InletType=part, **props) for part, props in parts.items()
            )
        data = {
            "Length": overrides.get("Length", overrides.get("length", self.length)),
            "Width": overrides.get("Width", overrides.get("width", self.width)),
            "Height": overrides.get("Height", overrides.get("height", self.height)),
            "GrateType": overrides.get("GrateType", overrides.get("grate_type", self.grate_type)),
            "OpenArea": overrides.get("OpenArea", overrides.get("open_area", self.open_area)),
            "SplashVelocity": overrides.get(
                "SplashVelocity", overrides.get("splash_velocity", self.splash_velocity)
            ),
            "ThroatType": overrides.get(
                "ThroatType", overrides.get("throat_type", self.throat_type)
            ),
            "Curve": overrides.get("Curve", overrides.get("curve", self.curve)),
        }
        columns = _INLET_KEYS[kind]
        grate = data["GrateType"]
        known = {t.upper() for t in _GRATE_TYPES}
        if columns == _GRATE_KEYS and grate is not None and str(grate).upper() not in known:
            msg = f"{kind} inlet {name!r}: grate type {grate!r} is not one of {_GRATE_TYPES}"
            raise ValueError(msg)
        if columns == _GRATE_KEYS and str(grate).upper() != "GENERIC":
            if ignored := sorted(given & {"OpenArea", "SplashVelocity"}):
                msg = f"{kind} inlet {name!r}: SWMM reads {ignored} only for a GENERIC grate"
                raise TypeError(msg)
            columns = columns[:3]
        _require(f"{kind} inlet", name, data, *columns)
        w = self._widths
        cells = " ".join(f"{_format_value(data[k]):<{w[2]}}" for k in columns)
        return f"{name:<{w[0]}} {kind:<{w[1]}} {cells}".rstrip()


_PLACEMENTS = get_args(InletPlacement)


@dataclass
class InletUsageDefaults:
    """Default values for the inlets placed in a conduit (``[INLET_USAGE]``).

    Rows are keyed by conduit.  ``inlet`` names an ``[INLETS]`` design and
    ``capture_node`` the node that receives the captured flow; neither has a default.
    The rest keep SWMM's defaults: one inlet, none of it clogged, no limit on the
    captured flow (``max_flow`` 0, in flow units), no local gutter depression (its
    height and width in m, or ft for US flow units), and AUTOMATIC placement, which
    SWMM sets on sag where the conduit's downstream node has no outflow link and on
    grade elsewhere.

    A divider as the capture node is found only when ``extra_sections`` holds it under
    the key ``"DIVIDERS"`` with an unquoted name; a lowercase key or a quoted name
    raises as an undefined capture node.
    """

    num_inlets: int = 1
    pct_clogged: float = 0.0
    max_flow: float = 0.0
    local_depression: float = 0.0
    local_width: float = 0.0
    placement: InletPlacement = "AUTOMATIC"

    _columns: ClassVar[list[str]] = [
        "Conduit",
        "Inlet",
        "CaptureNode",
        "NumInlets",
        "PctClogged",
        "MaxFlow",
        "LocalDepression",
        "LocalWidth",
        "Placement",
    ]
    _widths: ClassVar[list[int]] = [16, 16, 16, 10, 10, 10, 10, 10, 10]

    @classmethod
    def columns(cls) -> list[str]:
        """Return the ordered INP column headers for this section."""
        return cls._columns

    @_reject_unknown_keys
    def to_inp_row(self, name: str, **overrides: Any) -> str:
        """Generate INP file row for the inlets of conduit ``name``."""
        data = {
            "Inlet": overrides.get("Inlet", overrides.get("inlet")),
            "CaptureNode": overrides.get("CaptureNode", overrides.get("capture_node")),
            "NumInlets": overrides.get("NumInlets", overrides.get("num_inlets", self.num_inlets)),
            "PctClogged": overrides.get(
                "PctClogged", overrides.get("pct_clogged", self.pct_clogged)
            ),
            "MaxFlow": overrides.get("MaxFlow", overrides.get("max_flow", self.max_flow)),
            "LocalDepression": overrides.get(
                "LocalDepression", overrides.get("local_depression", self.local_depression)
            ),
            "LocalWidth": overrides.get(
                "LocalWidth", overrides.get("local_width", self.local_width)
            ),
            "Placement": overrides.get("Placement", overrides.get("placement", self.placement)),
        }
        _require("inlet usage", name, data, "Inlet", "CaptureNode")
        if str(data["Placement"]).upper() not in _PLACEMENTS:
            msg = (
                f"inlet usage {name!r}: placement {data['Placement']!r} is not one of {_PLACEMENTS}"
            )
            raise ValueError(msg)
        w = self._widths
        cells = " ".join(f"{_format_value(v):<{k}}" for v, k in zip(data.values(), w[1:]))
        return f"{name:<{w[0]}} {cells}".rstrip()


@dataclass
class LossDefaults:
    """Default values for link losses."""

    inlet: float = 0.0
    outlet: float = 0.0
    average: float = 0.0
    flap_gate: YesNo = "NO"
    seepage_rate: float = 0.0

    _columns: ClassVar[list[str]] = [
        "Link",
        "Inlet",
        "Outlet",
        "Average",
        "FlapGate",
        "SeepageRate",
    ]
    _widths: ClassVar[list[int]] = [16, 10, 10, 10, 10, 12]

    @classmethod
    def columns(cls) -> list[str]:
        """Return the ordered INP column headers for this section."""
        return cls._columns

    @_reject_unknown_keys
    def to_inp_row(self, name: str, **overrides: Any) -> str:
        """Generate INP file row for losses."""
        data = {
            "Inlet": overrides.get("Inlet", overrides.get("inlet", self.inlet)),
            "Outlet": overrides.get("Outlet", overrides.get("outlet", self.outlet)),
            "Average": overrides.get("Average", overrides.get("average", self.average)),
            "FlapGate": overrides.get("FlapGate", overrides.get("flap_gate", self.flap_gate)),
            "SeepageRate": overrides.get(
                "SeepageRate", overrides.get("seepage_rate", self.seepage_rate)
            ),
        }
        w = self._widths
        return (
            f"{name:<{w[0]}} {_format_value(data['Inlet']):<{w[1]}} {_format_value(data['Outlet']):<{w[2]}} "
            f"{_format_value(data['Average']):<{w[3]}} {data['FlapGate']:<{w[4]}} "
            f"{_format_value(data['SeepageRate'])}"
        )


# --- Subcatchment Defaults ---


@dataclass
class SubcatchmentDefaults:
    """Default values for subcatchments.

    Area, imperviousness, width, and slope have no default: SWMM routes no runoff from a
    subcatchment whose width or slope is 0.  Area is in hectares (acres for US flow
    units), width in m (ft), and ``perc_imperv`` and ``perc_slope`` in percent.
    """

    area: float | None = None
    perc_imperv: float | None = None
    width: float | None = None
    perc_slope: float | None = None
    curb_length: float = 0.0
    snow_pack: str = ""

    _columns: ClassVar[list[str]] = [
        "Name",
        "Raingage",
        "Outlet",
        "Area",
        "PercImperv",
        "Width",
        "PercSlope",
        "CurbLength",
        "SnowPack",
    ]
    _widths: ClassVar[list[int]] = [16, 16, 16, 8, 8, 8, 8, 8, 16]

    @classmethod
    def columns(cls) -> list[str]:
        """Return the ordered INP column headers for this section."""
        return cls._columns

    @_reject_unknown_keys
    def to_inp_row(self, name: str, **overrides: Any) -> str:
        """Generate INP file row for a subcatchment."""
        raingage = overrides.get("Raingage", overrides.get("raingage", ""))
        outlet = overrides.get("Outlet", overrides.get("outlet", ""))
        data = {
            "Area": overrides.get("Area", overrides.get("area", self.area)),
            "PercImperv": overrides.get(
                "PercImperv", overrides.get("perc_imperv", self.perc_imperv)
            ),
            "Width": overrides.get("Width", overrides.get("width", self.width)),
            "PercSlope": overrides.get("PercSlope", overrides.get("perc_slope", self.perc_slope)),
            "CurbLength": overrides.get(
                "CurbLength", overrides.get("curb_length", self.curb_length)
            ),
            "SnowPack": overrides.get("SnowPack", overrides.get("snow_pack", self.snow_pack)),
        }
        _require("subcatchment", name, data, "Area", "PercImperv", "Width", "PercSlope")
        w = self._widths
        return (
            f"{name:<{w[0]}} {raingage:<{w[1]}} {outlet:<{w[2]}} "
            f"{_format_value(data['Area']):<{w[3]}} {_format_value(data['PercImperv']):<{w[4]}} "
            f"{_format_value(data['Width']):<{w[5]}} {_format_value(data['PercSlope']):<{w[6]}} "
            f"{_format_value(data['CurbLength']):<{w[7]}} {data['SnowPack']}"
        ).rstrip()


@dataclass
class SubareaDefaults:
    """Default values for subareas.

    Depression storage is in mm; ``SWMMInputGenerator`` writes it in inches for
    US flow units (CFS/GPM/MGD). Manning's n is dimensionless.

    Defaults from SWMM 5 Reference Manual Vol. I, Table 4-2.
    """

    n_imperv: float = 0.015  # Manning's n for impervious (typical concrete/asphalt)
    n_perv: float = 0.15  # Manning's n for pervious (grass/turf)
    s_imperv: float = 1.27  # impervious depression storage (mm; 0.05 in)
    s_perv: float = 2.54  # pervious depression storage (mm; 0.1 in)
    pct_zero: float = 25.0  # percent of impervious with no depression storage
    route_to: SubareaRouteTo = "OUTLET"
    pct_routed: str = ""

    _columns: ClassVar[list[str]] = [
        "Name",
        "N-Imperv",
        "N-Perv",
        "S-Imperv",
        "S-Perv",
        "PctZero",
        "RouteTo",
        "PctRouted",
    ]
    _widths: ClassVar[list[int]] = [16, 10, 10, 10, 10, 10, 10, 10]

    @classmethod
    def columns(cls) -> list[str]:
        """Return the ordered INP column headers for this section."""
        return cls._columns

    @_reject_unknown_keys
    def to_inp_row(self, name: str, **overrides: Any) -> str:
        """Generate INP file row for a subarea."""
        data = {
            "N-Imperv": overrides.get("N-Imperv", overrides.get("n_imperv", self.n_imperv)),
            "N-Perv": overrides.get("N-Perv", overrides.get("n_perv", self.n_perv)),
            "S-Imperv": overrides.get("S-Imperv", overrides.get("s_imperv", self.s_imperv)),
            "S-Perv": overrides.get("S-Perv", overrides.get("s_perv", self.s_perv)),
            "PctZero": overrides.get("PctZero", overrides.get("pct_zero", self.pct_zero)),
            "RouteTo": overrides.get("RouteTo", overrides.get("route_to", self.route_to)),
            "PctRouted": overrides.get("PctRouted", overrides.get("pct_routed", self.pct_routed)),
        }
        w = self._widths
        return (
            f"{name:<{w[0]}} {_format_value(data['N-Imperv']):<{w[1]}} {_format_value(data['N-Perv']):<{w[2]}} "
            f"{_format_value(data['S-Imperv']):<{w[3]}} {_format_value(data['S-Perv']):<{w[4]}} "
            f"{_format_value(data['PctZero']):<{w[5]}} {data['RouteTo']:<{w[6]}} "
            f"{_format_value(data['PctRouted'])}"
        ).rstrip()


@dataclass
class InfiltrationHortonDefaults:
    """Default values for Horton infiltration.

    Rates are in mm/hr and max_infil in mm; ``SWMMInputGenerator`` writes them
    in in/hr and inches for US flow units (CFS/GPM/MGD).

    Defaults represent typical sandy/silty soils with moderate infiltration.
    Based on SWMM 5 Reference Manual Vol. I, Table 4-9.
    """

    max_rate: float = 76.2  # initial infiltration rate (mm/hr; 3 in/hr)
    min_rate: float = 12.7  # minimum steady-state rate (mm/hr; 0.5 in/hr)
    decay: float = 4.0  # decay constant (1/hr)
    dry_time: float = 7.0  # time to fully dry out (days)
    max_infil: float = 0.0  # maximum infiltration volume (mm; 0 = unlimited)

    _columns: ClassVar[list[str]] = [
        "Subcatchment",
        "MaxRate",
        "MinRate",
        "Decay",
        "DryTime",
        "MaxInfil",
    ]
    _widths: ClassVar[list[int]] = [16, 10, 10, 10, 10, 10]

    @classmethod
    def columns(cls) -> list[str]:
        """Return the ordered INP column headers for this section."""
        return cls._columns

    @_reject_unknown_keys
    def to_inp_row(self, name: str, **overrides: Any) -> str:
        """Generate INP file row for Horton infiltration."""
        data = {
            "MaxRate": overrides.get("MaxRate", overrides.get("max_rate", self.max_rate)),
            "MinRate": overrides.get("MinRate", overrides.get("min_rate", self.min_rate)),
            "Decay": overrides.get("Decay", overrides.get("decay", self.decay)),
            "DryTime": overrides.get("DryTime", overrides.get("dry_time", self.dry_time)),
            "MaxInfil": overrides.get("MaxInfil", overrides.get("max_infil", self.max_infil)),
        }
        w = self._widths
        return (
            f"{name:<{w[0]}} {_format_value(data['MaxRate']):<{w[1]}} {_format_value(data['MinRate']):<{w[2]}} "
            f"{_format_value(data['Decay']):<{w[3]}} {_format_value(data['DryTime']):<{w[4]}} "
            f"{_format_value(data['MaxInfil'])}"
        )


@dataclass
class InfiltrationGreenAmptDefaults:
    """Default values for Green-Ampt infiltration."""

    suction: float = 88.9  # mm (3.5 in)
    hyd_con: float = 12.7  # mm/hr (0.5 in/hr)
    imd_max: float = 0.25

    _columns: ClassVar[list[str]] = ["Subcatchment", "Suction", "HydCon", "IMDmax"]
    _widths: ClassVar[list[int]] = [16, 10, 10, 10]

    @classmethod
    def columns(cls) -> list[str]:
        """Return the ordered INP column headers for this section."""
        return cls._columns

    @_reject_unknown_keys
    def to_inp_row(self, name: str, **overrides: Any) -> str:
        """Generate INP file row for Green-Ampt infiltration."""
        data = {
            "Suction": overrides.get("Suction", overrides.get("suction", self.suction)),
            "HydCon": overrides.get("HydCon", overrides.get("hyd_con", self.hyd_con)),
            "IMDmax": overrides.get("IMDmax", overrides.get("imd_max", self.imd_max)),
        }
        w = self._widths
        return (
            f"{name:<{w[0]}} {_format_value(data['Suction']):<{w[1]}} "
            f"{_format_value(data['HydCon']):<{w[2]}} {_format_value(data['IMDmax'])}"
        )


@dataclass
class InfiltrationCurveNumberDefaults:
    """Default values for Curve Number infiltration."""

    curve_num: float = 75.0
    hyd_con: float = 12.7  # mm/hr (0.5 in/hr); SWMM 5.2 ignores it
    dry_time: float = 7.0

    _columns: ClassVar[list[str]] = ["Subcatchment", "CurveNum", "HydCon", "DryTime"]
    _widths: ClassVar[list[int]] = [16, 10, 10, 10]

    @classmethod
    def columns(cls) -> list[str]:
        """Return the ordered INP column headers for this section."""
        return cls._columns

    @_reject_unknown_keys
    def to_inp_row(self, name: str, **overrides: Any) -> str:
        """Generate INP file row for Curve Number infiltration."""
        data = {
            "CurveNum": overrides.get("CurveNum", overrides.get("curve_num", self.curve_num)),
            "HydCon": overrides.get("HydCon", overrides.get("hyd_con", self.hyd_con)),
            "DryTime": overrides.get("DryTime", overrides.get("dry_time", self.dry_time)),
        }
        w = self._widths
        return (
            f"{name:<{w[0]}} {_format_value(data['CurveNum']):<{w[1]}} "
            f"{_format_value(data['HydCon']):<{w[2]}} {_format_value(data['DryTime'])}"
        )


# --- Precipitation Defaults ---


@dataclass
class RaingageDefaults:
    """Default values for rain gages.

    Supports both FILE and TIMESERIES data sources:
    - FILE (default): Reads rainfall from external file
    - TIMESERIES: Uses time series defined in [TIMESERIES] section

    The default format is INTENSITY, which reads the files :func:`~swmmer.write_rain_dat`
    writes; ``Hyetograph.raingage_props`` builds their gage.

    For FILE source, provide: filename, station_id, rain_units
    For TIMESERIES source, provide: timeseries (name of the time series)
    ``rain_units`` (IN or MM, default MM) applies to a FILE source only.

    Example FILE usage:
        raingages={"RG1": {"filename": "rainfall.dat", "station_id": "12345", "rain_units": "MM"}}

    Example TIMESERIES usage:
        raingages={"RG1": {"source": "TIMESERIES", "timeseries": "TS1"}}
    """

    format: RainFormat = "INTENSITY"
    interval: str = "1:00"
    scf: float = 1.0
    source: RainSource = "FILE"
    # FILE source fields
    filename: str = ""
    station_id: str = ""
    rain_units: RainUnits | None = None
    # TIMESERIES source field
    timeseries: str = ""

    _columns: ClassVar[list[str]] = [
        "Name",
        "Format",
        "Interval",
        "SCF",
        "Source",
        "SourceName/File",
    ]
    _widths: ClassVar[list[int]] = [16, 9, 8, 8, 10, 20]

    @classmethod
    def columns(cls) -> list[str]:
        """Return the ordered INP column headers for this section."""
        return cls._columns

    @_reject_unknown_keys
    def to_inp_row(self, name: str, **overrides: Any) -> str:
        """Generate INP file row for a rain gage.

        For FILE source, outputs: Name Format Interval SCF FILE "filename" station_id units
        For TIMESERIES source, outputs: Name Format Interval SCF TIMESERIES series_name
        """
        data = {
            "Format": overrides.get("Format", overrides.get("format", self.format)),
            "Interval": overrides.get("Interval", overrides.get("interval", self.interval)),
            "SCF": overrides.get("SCF", overrides.get("scf", self.scf)),
            "Source": overrides.get("Source", overrides.get("source", self.source)),
        }
        w = self._widths
        base = (
            f"{name:<{w[0]}} {data['Format']:<{w[1]}} {data['Interval']:<{w[2]}} "
            f"{_format_value(data['SCF']):<{w[3]}} {data['Source']:<{w[4]}}"
        )

        if str(data["Source"]).upper() == "FILE":
            filename = overrides.get("filename", overrides.get("Filename", self.filename))
            station_id = overrides.get("station_id", overrides.get("StationID", self.station_id))
            rain_units = (
                overrides.get("rain_units", overrides.get("RainUnits", self.rain_units)) or "MM"
            )
            quoted_filename = f'"{filename}"' if not filename.startswith('"') else filename
            return f"{base} {quoted_filename}  {station_id} {rain_units}".rstrip()
        if self.rain_units is not None or {"rain_units", "RainUnits"} & set(overrides):
            msg = (
                f"rain gage {name!r} reads a time series, which SWMM takes in the model's "
                "units (in for US flow units, mm otherwise); drop rain_units"
            )
            raise ValueError(msg)
        ts_name = overrides.get(
            "timeseries",
            overrides.get("Timeseries", overrides.get("SourceName", self.timeseries or name)),
        )
        return f"{base} {ts_name}".rstrip()


# --- Inflow Defaults ---


@dataclass
class InflowDefaults:
    """Default values for external inflows."""

    constituent: str = "FLOW"
    time_series: str = '""'
    inflow_type: str = "FLOW"
    mfactor: float = 1.0
    sfactor: float = 1.0
    baseline: float = 0.0
    pattern: str = ""

    _columns: ClassVar[list[str]] = [
        "Node",
        "Constituent",
        "TimeSeries",
        "Type",
        "Mfactor",
        "Sfactor",
        "Baseline",
        "Pattern",
    ]
    _widths: ClassVar[list[int]] = [16, 16, 16, 8, 8, 8, 8, 16]

    @classmethod
    def columns(cls) -> list[str]:
        """Return the ordered INP column headers for this section."""
        return cls._columns

    @_reject_unknown_keys
    def to_inp_row(self, name: str, **overrides: Any) -> str:
        """Generate INP file row for an inflow."""
        data = {
            "Constituent": overrides.get(
                "Constituent", overrides.get("constituent", self.constituent)
            ),
            "TimeSeries": overrides.get(
                "TimeSeries", overrides.get("time_series", self.time_series)
            ),
            "Type": overrides.get("Type", overrides.get("inflow_type")),
            "Mfactor": overrides.get("Mfactor", overrides.get("mfactor", self.mfactor)),
            "Sfactor": overrides.get("Sfactor", overrides.get("sfactor", self.sfactor)),
            "Baseline": overrides.get("Baseline", overrides.get("baseline", self.baseline)),
            "Pattern": overrides.get("Pattern", overrides.get("pattern", self.pattern)),
        }
        if data["Type"] is None:
            # SWMM takes a pollutant inflow as a concentration and rejects FLOW for it.
            flow = str(data["Constituent"]).upper() == "FLOW"
            data["Type"] = "CONCEN" if not flow and self.inflow_type == "FLOW" else self.inflow_type
        w = self._widths
        return (
            f"{name:<{w[0]}} {data['Constituent']:<{w[1]}} {data['TimeSeries']:<{w[2]}} "
            f"{data['Type']:<{w[3]}} {_format_value(data['Mfactor']):<{w[4]}} "
            f"{_format_value(data['Sfactor']):<{w[5]}} {_format_value(data['Baseline']):<{w[6]}} "
            f"{data['Pattern']}"
        ).rstrip()


# --- Water Quality Defaults ---


@dataclass
class PollutantDefaults:
    """Default values for pollutants."""

    mass_units: str = "MG/L"
    rain_concen: float = 0.0
    gw_concen: float = 0.0
    ii_concen: float = 0.0
    decay_coeff: float = 0.0
    snow_only: YesNo = "NO"
    co_pollutant: str = "*"
    co_fraction: float = 0.0
    dwf_concen: float = 0.0
    init_concen: float = 0.0

    _columns: ClassVar[list[str]] = [
        "Name",
        "MassUnits",
        "RainConcen",
        "GWConcen",
        "IIConcen",
        "DecayCoeff",
        "SnowOnly",
        "CoPollutant",
        "CoFraction",
        "DWFConcen",
        "InitConcen",
    ]
    _widths: ClassVar[list[int]] = [16, 8, 10, 10, 10, 10, 8, 12, 10, 10, 10]

    @classmethod
    def columns(cls) -> list[str]:
        """Return the ordered INP column headers for this section."""
        return cls._columns

    @_reject_unknown_keys
    def to_inp_row(self, name: str, **overrides: Any) -> str:
        """Generate INP file row for a pollutant."""
        data = {
            "MassUnits": overrides.get("MassUnits", overrides.get("mass_units", self.mass_units)),
            "RainConcen": overrides.get(
                "RainConcen", overrides.get("rain_concen", self.rain_concen)
            ),
            "GWConcen": overrides.get("GWConcen", overrides.get("gw_concen", self.gw_concen)),
            "IIConcen": overrides.get("IIConcen", overrides.get("ii_concen", self.ii_concen)),
            "DecayCoeff": overrides.get(
                "DecayCoeff", overrides.get("decay_coeff", self.decay_coeff)
            ),
            "SnowOnly": overrides.get("SnowOnly", overrides.get("snow_only", self.snow_only)),
            "CoPollutant": overrides.get(
                "CoPollutant", overrides.get("co_pollutant", self.co_pollutant)
            ),
            "CoFraction": overrides.get(
                "CoFraction", overrides.get("co_fraction", self.co_fraction)
            ),
            "DWFConcen": overrides.get("DWFConcen", overrides.get("dwf_concen", self.dwf_concen)),
            "InitConcen": overrides.get(
                "InitConcen", overrides.get("init_concen", self.init_concen)
            ),
        }
        w = self._widths
        return (
            f"{name:<{w[0]}} {data['MassUnits']:<{w[1]}} {_format_value(data['RainConcen']):<{w[2]}} "
            f"{_format_value(data['GWConcen']):<{w[3]}} {_format_value(data['IIConcen']):<{w[4]}} "
            f"{_format_value(data['DecayCoeff']):<{w[5]}} {data['SnowOnly']:<{w[6]}} "
            f"{data['CoPollutant']:<{w[7]}} {_format_value(data['CoFraction']):<{w[8]}} "
            f"{_format_value(data['DWFConcen']):<{w[9]}} {_format_value(data['InitConcen'])}"
        )


@dataclass
class LanduseDefaults:
    """Default values for land uses."""

    cleaning_interval: float = 0.0
    fraction_available: float = 0.0
    last_cleaned: float = 0.0

    _columns: ClassVar[list[str]] = ["Name", "CleaningInterval", "FractionAvailable", "LastCleaned"]
    _widths: ClassVar[list[int]] = [16, 16, 16, 12]

    @classmethod
    def columns(cls) -> list[str]:
        """Return the ordered INP column headers for this section."""
        return cls._columns

    @_reject_unknown_keys
    def to_inp_row(self, name: str, **overrides: Any) -> str:
        """Generate INP file row for a land use."""
        data = {
            "CleaningInterval": overrides.get(
                "CleaningInterval", overrides.get("cleaning_interval", self.cleaning_interval)
            ),
            "FractionAvailable": overrides.get(
                "FractionAvailable", overrides.get("fraction_available", self.fraction_available)
            ),
            "LastCleaned": overrides.get(
                "LastCleaned", overrides.get("last_cleaned", self.last_cleaned)
            ),
        }
        w = self._widths
        return (
            f"{name:<{w[0]}} {_format_value(data['CleaningInterval']):<{w[1]}} "
            f"{_format_value(data['FractionAvailable']):<{w[2]}} {_format_value(data['LastCleaned'])}"
        )


@dataclass
class BuildupDefaults:
    """Default values for pollutant buildup."""

    function: BuildupFunction = "NONE"
    coeff1: float = 0.0
    coeff2: float = 0.0
    coeff3: float = 0.0
    normalizer: NormalizerType = "AREA"

    _columns: ClassVar[list[str]] = [
        "LandUse",
        "Pollutant",
        "Function",
        "Coeff1",
        "Coeff2",
        "Coeff3",
        "Normalizer",
    ]
    _widths: ClassVar[list[int]] = [16, 16, 10, 10, 10, 10, 10]

    @classmethod
    def columns(cls) -> list[str]:
        """Return the ordered INP column headers for this section."""
        return cls._columns

    @_reject_unknown_keys
    def to_inp_row(self, landuse: str, pollutant: str, **overrides: Any) -> str:
        """Generate INP file row for buildup."""
        data = {
            "Function": overrides.get("Function", overrides.get("function", self.function)),
            "Coeff1": overrides.get("Coeff1", overrides.get("coeff1", self.coeff1)),
            "Coeff2": overrides.get("Coeff2", overrides.get("coeff2", self.coeff2)),
            "Coeff3": overrides.get("Coeff3", overrides.get("coeff3", self.coeff3)),
            "Normalizer": overrides.get("Normalizer", overrides.get("normalizer", self.normalizer)),
        }
        w = self._widths
        return (
            f"{landuse:<{w[0]}} {pollutant:<{w[1]}} {data['Function']:<{w[2]}} "
            f"{_format_value(data['Coeff1']):<{w[3]}} {_format_value(data['Coeff2']):<{w[4]}} "
            f"{_format_value(data['Coeff3']):<{w[5]}} {data['Normalizer']}"
        )


@dataclass
class WashoffDefaults:
    """Default values for pollutant washoff."""

    function: WashoffFunction = "NONE"
    coeff1: float = 0.0
    coeff2: float = 0.0
    cleaning_effic: float = 0.0
    bmp_effic: float = 0.0

    _columns: ClassVar[list[str]] = [
        "LandUse",
        "Pollutant",
        "Function",
        "Coeff1",
        "Coeff2",
        "CleaningEffic",
        "BMPEffic",
    ]
    _widths: ClassVar[list[int]] = [16, 16, 10, 10, 10, 12, 10]

    @classmethod
    def columns(cls) -> list[str]:
        """Return the ordered INP column headers for this section."""
        return cls._columns

    @_reject_unknown_keys
    def to_inp_row(self, landuse: str, pollutant: str, **overrides: Any) -> str:
        """Generate INP file row for washoff."""
        data = {
            "Function": overrides.get("Function", overrides.get("function", self.function)),
            "Coeff1": overrides.get("Coeff1", overrides.get("coeff1", self.coeff1)),
            "Coeff2": overrides.get("Coeff2", overrides.get("coeff2", self.coeff2)),
            "CleaningEffic": overrides.get(
                "CleaningEffic", overrides.get("cleaning_effic", self.cleaning_effic)
            ),
            "BMPEffic": overrides.get("BMPEffic", overrides.get("bmp_effic", self.bmp_effic)),
        }
        w = self._widths
        return (
            f"{landuse:<{w[0]}} {pollutant:<{w[1]}} {data['Function']:<{w[2]}} "
            f"{_format_value(data['Coeff1']):<{w[3]}} {_format_value(data['Coeff2']):<{w[4]}} "
            f"{_format_value(data['CleaningEffic']):<{w[5]}} {_format_value(data['BMPEffic'])}"
        )


# --- Groundwater Defaults ---


@dataclass
class AquiferDefaults:
    """Default values for aquifers."""

    por: float = 0.5
    wp: float = 0.15
    fc: float = 0.30
    ksat: float = 2.54  # mm/hr (0.1 in/hr)
    kslope: float = 5.0
    tslope: float = 4.572  # m (15 ft); a length in the SWMM engine
    etu: float = 0.35
    ets: float = 4.2672  # m (14 ft)
    seep: float = 0.0508  # mm/hr (0.002 in/hr)
    ebot: float = 0.0
    egw: float = 3.048  # m (10 ft)
    umc: float = 0.30
    etupat: str = ""

    _columns: ClassVar[list[str]] = [
        "Name",
        "Por",
        "WP",
        "FC",
        "Ksat",
        "Kslope",
        "Tslope",
        "ETu",
        "ETs",
        "Seep",
        "Ebot",
        "Egw",
        "Umc",
        "ETupat",
    ]
    _widths: ClassVar[list[int]] = [16, 8, 8, 8, 8, 8, 8, 8, 8, 8, 8, 8, 8, 12]

    @classmethod
    def columns(cls) -> list[str]:
        """Return the ordered INP column headers for this section."""
        return cls._columns

    @_reject_unknown_keys
    def to_inp_row(self, name: str, **overrides: Any) -> str:
        """Generate INP file row for an aquifer."""
        data = {
            "Por": overrides.get("Por", overrides.get("por", self.por)),
            "WP": overrides.get("WP", overrides.get("wp", self.wp)),
            "FC": overrides.get("FC", overrides.get("fc", self.fc)),
            "Ksat": overrides.get("Ksat", overrides.get("ksat", self.ksat)),
            "Kslope": overrides.get("Kslope", overrides.get("kslope", self.kslope)),
            "Tslope": overrides.get("Tslope", overrides.get("tslope", self.tslope)),
            "ETu": overrides.get("ETu", overrides.get("etu", self.etu)),
            "ETs": overrides.get("ETs", overrides.get("ets", self.ets)),
            "Seep": overrides.get("Seep", overrides.get("seep", self.seep)),
            "Ebot": overrides.get("Ebot", overrides.get("ebot", self.ebot)),
            "Egw": overrides.get("Egw", overrides.get("egw", self.egw)),
            "Umc": overrides.get("Umc", overrides.get("umc", self.umc)),
            "ETupat": overrides.get("ETupat", overrides.get("etupat", self.etupat)),
        }
        w = self._widths
        return (
            f"{name:<{w[0]}} {_format_value(data['Por']):<{w[1]}} {_format_value(data['WP']):<{w[2]}} "
            f"{_format_value(data['FC']):<{w[3]}} {_format_value(data['Ksat']):<{w[4]}} "
            f"{_format_value(data['Kslope']):<{w[5]}} {_format_value(data['Tslope']):<{w[6]}} "
            f"{_format_value(data['ETu']):<{w[7]}} {_format_value(data['ETs']):<{w[8]}} "
            f"{_format_value(data['Seep']):<{w[9]}} {_format_value(data['Ebot']):<{w[10]}} "
            f"{_format_value(data['Egw']):<{w[11]}} {_format_value(data['Umc']):<{w[12]}} "
            f"{data['ETupat']}"
        ).rstrip()


@dataclass
class GroundwaterDefaults:
    """Default values for groundwater flow.

    ``esurf``, the ground surface elevation in m (ft for US flow units), has no
    default; SWMM rejects a water table above it.
    """

    aquifer: str = ""
    node: str = ""
    esurf: float | None = None
    a1: float = 0.0
    b1: float = 0.0
    a2: float = 0.0
    b2: float = 0.0
    a3: float = 0.0
    dsw: float = 0.0
    # "*" keeps the column in place so SWMM falls back to its own value.
    egwt: str = "*"
    ebot: str = "*"
    wgr: str = "*"
    umc: str = "*"

    _columns: ClassVar[list[str]] = [
        "Subcatchment",
        "Aquifer",
        "Node",
        "Esurf",
        "A1",
        "B1",
        "A2",
        "B2",
        "A3",
        "Dsw",
        "Egwt",
        "Ebot",
        "Wgr",
        "Umc",
    ]
    _widths: ClassVar[list[int]] = [16, 16, 16, 8, 8, 8, 8, 8, 8, 8, 8, 8, 8, 8]

    @classmethod
    def columns(cls) -> list[str]:
        """Return the ordered INP column headers for this section."""
        return cls._columns

    @_reject_unknown_keys
    def to_inp_row(self, name: str, **overrides: Any) -> str:
        """Generate INP file row for groundwater."""
        data = {
            "Aquifer": overrides.get("Aquifer", overrides.get("aquifer", self.aquifer)),
            "Node": overrides.get("Node", overrides.get("node", self.node)),
            "Esurf": overrides.get("Esurf", overrides.get("esurf", self.esurf)),
            "A1": overrides.get("A1", overrides.get("a1", self.a1)),
            "B1": overrides.get("B1", overrides.get("b1", self.b1)),
            "A2": overrides.get("A2", overrides.get("a2", self.a2)),
            "B2": overrides.get("B2", overrides.get("b2", self.b2)),
            "A3": overrides.get("A3", overrides.get("a3", self.a3)),
            "Dsw": overrides.get("Dsw", overrides.get("dsw", self.dsw)),
            "Egwt": overrides.get("Egwt", overrides.get("egwt", self.egwt)),
            "Ebot": overrides.get("Ebot", overrides.get("ebot", self.ebot)),
            "Wgr": overrides.get("Wgr", overrides.get("wgr", self.wgr)),
            "Umc": overrides.get("Umc", overrides.get("umc", self.umc)),
        }
        _require("groundwater", name, data, "Esurf")
        w = self._widths
        return (
            f"{name:<{w[0]}} {data['Aquifer']:<{w[1]}} {data['Node']:<{w[2]}} "
            f"{_format_value(data['Esurf']):<{w[3]}} {_format_value(data['A1']):<{w[4]}} "
            f"{_format_value(data['B1']):<{w[5]}} {_format_value(data['A2']):<{w[6]}} "
            f"{_format_value(data['B2']):<{w[7]}} {_format_value(data['A3']):<{w[8]}} "
            f"{_format_value(data['Dsw']):<{w[9]}} {data['Egwt']:<{w[10]}} "
            f"{data['Ebot']:<{w[11]}} {data['Wgr']:<{w[12]}} {data['Umc']}"
        ).rstrip()


# --- Coordinate Defaults ---


@dataclass
class CoordinateDefaults:
    """Default values for coordinates."""

    x: float = 0.0
    y: float = 0.0

    _columns: ClassVar[list[str]] = ["Name", "X", "Y"]
    _widths: ClassVar[list[int]] = [16, 18, 18]

    @classmethod
    def columns(cls) -> list[str]:
        """Return the ordered INP column headers for this section."""
        return cls._columns

    @_reject_unknown_keys
    def to_inp_row(self, name: str, **overrides: Any) -> str:
        """Generate INP file row for coordinates."""
        x = overrides.get("X", overrides.get("x", self.x))
        y = overrides.get("Y", overrides.get("y", self.y))
        w = self._widths
        # Shortest round-trip repr: projected coordinates keep full precision.
        return f"{name:<{w[0]}} {float(x)!r:<{w[1]}} {float(y)!r}"


_IN, _FT = 25.4, 0.3048
# Factor from each SI default to its US value: mm and mm/hr to in and in/hr, m to
# ft, m^2 to sq ft. A weir coefficient scales with the square root of length.
_SI_TO_US: dict[type, dict[str, float]] = {
    SubareaDefaults: {"s_imperv": 1 / _IN, "s_perv": 1 / _IN},
    InfiltrationHortonDefaults: {"max_rate": 1 / _IN, "min_rate": 1 / _IN, "max_infil": 1 / _IN},
    InfiltrationGreenAmptDefaults: {"suction": 1 / _IN, "hyd_con": 1 / _IN},
    InfiltrationCurveNumberDefaults: {"hyd_con": 1 / _IN},
    AquiferDefaults: {
        "ksat": 1 / _IN,
        "seep": 1 / _IN,
        "tslope": 1 / _FT,
        "ets": 1 / _FT,
        "ebot": 1 / _FT,
        "egw": 1 / _FT,
    },
    ConduitDefaults: {"in_offset": 1 / _FT, "out_offset": 1 / _FT},
    WeirDefaults: {"disch_coeff": 1 / _FT**0.5},
}


def defaults_in_flow_units[T: DataclassInstance](cls: type[T], flow_units: str) -> T:
    """Return ``cls``'s SI defaults, converted to US units for US flow units."""
    defaults = cls()
    if flow_units not in _US_FLOW_UNITS:
        return defaults
    scale = _SI_TO_US.get(cls, {})
    return replace(defaults, **{name: getattr(defaults, name) * k for name, k in scale.items()})
