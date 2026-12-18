"""Parse a SWMM ``.inp`` file into :class:`SWMMInputGenerator` arguments.

Each modeled section maps its columns onto the keys the row builders read, so
writing the result back gives the same model.  Sections the generator does not
model go to ``extra_sections`` as text.  Data a modeled section cannot hold
raises ``ValueError`` (an unknown option, a second inflow on a node), since
writing the model without it would change it.
"""

from __future__ import annotations

__lazy_modules__ = ["collections", "dataclasses", "swmmer._paths", "swmmer.defaults"]

import dataclasses
import re
from collections import defaultdict
from typing import TYPE_CHECKING, Any

from swmmer._paths import decode_name, decode_text
from swmmer.defaults import EvaporationOptions, ReportOptions, SWMMOptions

if TYPE_CHECKING:
    from collections.abc import Callable

_Row = list[str]
_TOKEN = re.compile(rb'"[^"]*"|[^\s"]+')

# Columns after the element name, in file order; a name ending in "$" stays text.
_COLUMNS: dict[str, list[str]] = {
    "SUBCATCHMENTS": [
        "Raingage$",
        "Outlet$",
        "Area",
        "PercImperv",
        "Width",
        "PercSlope",
        "CurbLength",
        "SnowPack$",
    ],
    "SUBAREAS": ["N-Imperv", "N-Perv", "S-Imperv", "S-Perv", "PctZero", "RouteTo$", "PctRouted"],
    "JUNCTIONS": ["InvertElev", "MaxDepth", "InitDepth", "SurchargeDepth", "PondedArea"],
    "CONDUITS": [
        "InletNode$",
        "OutletNode$",
        "Length",
        "Roughness",
        "InOffset",
        "OutOffset",
        "InitFlow",
        "MaxFlow",
    ],
    "PUMPS": ["InletNode$", "OutletNode$", "PumpCurve$", "InitStatus$", "Depth", "ShutoffDepth"],
    "ORIFICES": [
        "InletNode$",
        "OutletNode$",
        "OrificeType$",
        "CrestHeight",
        "DischCoeff",
        "FlapGate$",
        "OpenCloseTime",
    ],
    "WEIRS": [
        "InletNode$",
        "OutletNode$",
        "WeirType$",
        "CrestHeight",
        "DischCoeff",
        "FlapGate$",
        "EndCon",
        "EndCoeff",
        "Surcharge$",
    ],
    "LOSSES": ["Inlet", "Outlet", "Average", "FlapGate$", "SeepageRate"],
    "INFLOWS": [
        "TimeSeries$",
        "Type$",
        "Mfactor",
        "Sfactor",
        "Baseline",
        "Pattern$",
    ],
    "POLLUTANTS": [
        "MassUnits$",
        "RainConcen",
        "GWConcen",
        "IIConcen",
        "DecayCoeff",
        "SnowOnly$",
        "CoPollutant$",
        "CoFraction",
        "DWFConcen",
        "InitConcen",
    ],
    "LANDUSES": ["CleaningInterval", "FractionAvailable", "LastCleaned"],
    "AQUIFERS": [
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
        "ETupat$",
    ],
    "GROUNDWATER": [
        "Aquifer$",
        "Node$",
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
    ],
    "COORDINATES": ["X", "Y"],
    "STREETS": [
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
    ],
    "INLET_USAGE": [
        "Inlet$",
        "CaptureNode$",
        "NumInlets",
        "PctClogged",
        "MaxFlow",
        "LocalDepression",
        "LocalWidth",
        "Placement$",
    ],
}
_GRATE = ["Length", "Width", "GrateType$", "OpenArea", "SplashVelocity"]
_INLET_COLUMNS = {
    "GRATE": _GRATE,
    "DROP_GRATE": _GRATE,
    "CURB": ["Length", "Height", "ThroatType$"],
    "DROP_CURB": ["Length", "Height"],
    "SLOTTED": ["Length", "Width"],
    "CUSTOM": ["Curve$"],
}
_INFILTRATION_COLUMNS = {
    "HORTON": ["MaxRate", "MinRate", "Decay", "DryTime", "MaxInfil"],
    "GREEN_AMPT": ["Suction", "HydCon", "IMDmax"],
    "CURVE_NUMBER": ["CurveNum", "HydCon", "DryTime"],
}
_STORAGE_HEAD = ["InvertElev", "MaxDepth", "InitDepth", "StorageCurve$"]
# SWMM separates a date's parts with / or -, as in 01/31/2000, 2000-01-31, or JAN-31-2000.
_DATE = re.compile(r"^\w+[-/]\w+[-/]\w+$")
_NODE_SECTIONS = ("JUNCTIONS", "OUTFALLS", "STORAGE", "DIVIDERS")
_LINK_SECTIONS = ("CONDUITS", "PUMPS", "ORIFICES", "WEIRS", "OUTLETS")
_SEEPAGE = ["Psi", "Ksat", "IMD"]


def _value(token: str) -> float | str:
    """Return ``token`` as a float when it reads as one, else as written."""
    try:
        return float(token)
    except ValueError:
        return token


def _numeric(token: str) -> bool:
    return isinstance(_value(token), float)


def _unquote(token: str) -> str:
    """Drop a token's quotes, as SWMM does.

    ``""`` stays, since it marks an empty column, and so do the quotes around text with
    whitespace, which the generator writes as given and only quotes keep together.
    """
    inner = token[1:-1]
    quoted = len(token) > 2 and token[0] == token[-1] == '"'
    return inner if quoted and not any(c.isspace() for c in inner) else token


def _path(token: str) -> str:
    """Return a file name without its quotes; the generator quotes file names itself."""
    return token[1:-1] if len(token) >= 2 and token[0] == token[-1] == '"' else token


def _add(out: dict[str, Any], section: str, name: str, props: Any) -> None:
    if name in out:
        msg = f"[{section}] lists {name!r} twice; the generator keeps one row per name"
        raise ValueError(msg)
    out[name] = props


def _props(section: str, name: str, cells: list[str], columns: list[str]) -> dict[str, Any]:
    """Map ``cells`` onto ``columns``; raise when the row holds more values than columns."""
    if len(cells) > len(columns):
        msg = f"[{section}] {name!r} has {len(cells)} values; the generator writes {len(columns)}"
        raise ValueError(msg)
    return {
        col.removesuffix("$"): cell if col.endswith("$") else _value(cell)
        for col, cell in zip(columns, cells)
    }


def _sections(data: bytes) -> tuple[dict[str, list[_Row]], dict[str, list[str]], list[str]]:
    """Split ``.inp`` bytes into rows of tokens, raw lines, and the order of headers.

    Text from ``;`` to the end of a line is a comment, as SWMM reads it.  Each token
    decodes on its own, as ``SWMMResults`` decodes each element name.
    """
    rows: dict[str, list[_Row]] = defaultdict(list)
    raw: dict[str, list[str]] = defaultdict(list)
    seen: dict[str, bytes] = {}
    order: list[str] = []
    current = ""
    for line in data.splitlines():
        stripped = line.strip()
        if header := re.match(rb"^\[(\w+)\]", stripped):
            current = header.group(1).decode().upper()
            order.append(current)
            rows[current]
            raw[current]
            continue
        if not current:
            continue
        raw[current].append(decode_text(line))
        tokens: _Row = []
        for token in _TOKEN.findall(line.split(b";", 1)[0]):
            decoded = decode_name(token)
            text = _unquote(decoded)
            unquoted = token[1:-1] if text != decoded else token
            # Two different byte strings, one UTF-8 and one Latin-1, that read alike.
            # The title is free text, so it holds no names.
            if current != "TITLE" and seen.setdefault(text, unquoted) != unquoted:
                msg = f"two names in the file decode to {text!r}, one as UTF-8, one as Latin-1"
                raise ValueError(msg)
            tokens.append(text)
        if tokens:
            rows[current].append(tokens)
    return rows, raw, order


def _keyed(section: str, rows: list[_Row], columns: list[str]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for name, *cells in rows:
        _add(out, section, name, _props(section, name, cells, columns))
    return out


def _infiltration(rows: list[_Row], method: str) -> dict[str, dict[str, Any]]:
    methods = {"HORTON", "MODIFIED_HORTON", "GREEN_AMPT", "MODIFIED_GREEN_AMPT", "CURVE_NUMBER"}
    for name, *cells in rows:
        if cells and cells[-1].upper() in methods:
            msg = f"[INFILTRATION] {name!r} sets its own method; the generator writes one for all"
            raise ValueError(msg)
    return _keyed("INFILTRATION", rows, _INFILTRATION_COLUMNS[method])


def _inflows(rows: list[_Row]) -> dict[str, dict[str, dict[str, Any]]]:
    out: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for row in rows:
        if len(row) < 3:
            msg = f"[INFLOWS] {row[0]!r} needs a constituent and a time series"
            raise ValueError(msg)
        node, constituent, *cells = row
        if constituent in out[node]:
            msg = f"[INFLOWS] lists {node!r} {constituent!r} twice; the generator keeps one row"
            raise ValueError(msg)
        props = _props("INFLOWS", f"{node} {constituent}", cells, _COLUMNS["INFLOWS"])
        # SWMM reads a pollutant inflow without a type as a concentration.
        if constituent.upper() != "FLOW":
            props.setdefault("Type", "CONCEN")
        out[node][constituent] = props
    return dict(out)


def _options(rows: list[_Row]) -> SWMMOptions:
    """Build SWMMOptions from [OPTIONS]; an option the file leaves out stays SWMM's default."""
    names = SWMMOptions._field_to_swmm  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]
    to_field = {swmm: py for py, swmm in names.items()}
    types = {f.name: str(f.type) for f in dataclasses.fields(SWMMOptions)}
    # An absent option stays None and goes unwritten, so SWMM applies its default; the
    # generator reads these three, so they take SWMM's defaults here.
    kwargs: dict[str, Any] = dict.fromkeys(names)
    kwargs.update(flow_units="CFS", infiltration="HORTON", link_offsets="DEPTH")
    absent = (
        set(names)
        - {to_field.get(key.upper(), "") for key, *_ in rows}
        - {"flow_units", "infiltration", "link_offsets"}
    )
    for key, *values in rows:
        field = to_field.get(key.upper())
        if field is None or len(values) != 1:
            msg = f"[OPTIONS] {' '.join([key, *values])!r} is not an option SWMMOptions writes"
            raise ValueError(msg)
        value = values[0]
        kind = types[field]
        if kind == "bool":
            kwargs[field] = value.upper() == "YES"
        elif kind.startswith(("float", "int")):
            number = float(value)
            kwargs[field] = (
                int(number) if kind.startswith("int") and number.is_integer() else number
            )
        elif field in {"flow_units", "infiltration", "flow_routing", "link_offsets"} or (
            field
            in {
                "inertial_damping",
                "normal_flow_limited",
                "surcharge_method",
                "force_main_equation",
            }
        ):
            kwargs[field] = value.upper()
        else:
            kwargs[field] = value
    if kwargs["min_slope"] is not None:
        kwargs["min_slope"] /= 100  # SWMM reads MIN_SLOPE in percent
    options = SWMMOptions(**kwargs)
    # SWMMOptions fills in dates and times the file leaves to SWMM (an END_TIME of
    # 23:59 where SWMM reads midnight), so clear them again.
    for field in absent:
        setattr(options, field, None)
    return options


def _evaporation(rows: list[_Row]) -> EvaporationOptions:
    values = {key.upper(): rest for key, *rest in rows}
    if unknown := sorted(set(values) - {"CONSTANT", "DRY_ONLY"}):
        msg = f"[EVAPORATION] {unknown} is not supported; EvaporationOptions writes CONSTANT"
        raise ValueError(msg)
    return EvaporationOptions(
        constant=float(values.get("CONSTANT", ["0"])[0]),
        dry_only=values.get("DRY_ONLY", ["NO"])[0].upper(),  # pyright: ignore[reportArgumentType]
    )


def _report(rows: list[_Row]) -> ReportOptions:
    fields = {"INPUT": "input_report", "CONTROLS": "controls"}
    lists = {"SUBCATCHMENTS": "subcatchments", "NODES": "nodes", "LINKS": "links"}
    # A report the file does not configure stays SWMM's: no input summary, no elements.
    kwargs: dict[str, str] = {"input_report": "NO", "controls": "NO"}
    kwargs |= dict.fromkeys(lists.values(), "NONE")
    named: dict[str, list[str]] = defaultdict(list)
    for key, *values in rows:
        key = key.upper()  # noqa: PLW2901
        if key in fields and len(values) == 1:
            kwargs[fields[key]] = values[0].upper()
        elif key in lists:
            named[lists[key]].extend(values)
        else:
            msg = f"[REPORT] {key!r} is not supported by ReportOptions"
            raise ValueError(msg)
    for field, names in named.items():
        kwargs[field] = " ".join(names)
    return ReportOptions(**kwargs)  # pyright: ignore[reportArgumentType]


def _raingages(rows: list[_Row]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for name, fmt, interval, scf, source, *rest in rows:
        props: dict[str, Any] = {
            "Format": fmt.upper(),
            "Interval": interval,
            "SCF": _value(scf),
            "Source": source.upper(),
        }
        wanted = 3 if source.upper() == "FILE" else 1
        if len(rest) != wanted:
            msg = (
                f"[RAINGAGES] {name!r} has {len(rest)} source values; the generator writes {wanted}"
            )
            raise ValueError(msg)
        if source.upper() == "FILE":
            props |= {"filename": _path(rest[0]), "station_id": rest[1], "rain_units": rest[2]}
        else:
            props["timeseries"] = rest[0]
        _add(out, "RAINGAGES", name, props)
    return out


def _outfalls(rows: list[_Row]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for name, elev, kind, *rest in rows:
        stage = rest.pop(0) if kind.upper() in {"FIXED", "TIDAL", "TIMESERIES"} else ""
        props = {
            "InvertElev": _value(elev),
            "OutfallType": kind.upper(),
            "StageOrTimeseries": stage,
        }
        _add(
            out, "OUTFALLS", name, props | _props("OUTFALLS", name, rest, ["TideGate$", "RouteTo$"])
        )
    return out


def _storage(rows: list[_Row]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for name, *cells in rows:
        shape = cells[3].upper() if len(cells) > 3 else ""
        if shape == "TABULAR":
            tail = ["Coefficient$", "SurDepth", "EvapFrac", *_SEEPAGE]
        elif shape == "FUNCTIONAL":
            tail = ["Coefficient", "Exponent", "Constant", "SurDepth", "EvapFrac", *_SEEPAGE]
        else:
            msg = f"[STORAGE] {name!r} has shape {shape!r}; the generator writes FUNCTIONAL or TABULAR"
            raise ValueError(msg)
        props = _props("STORAGE", name, cells, _STORAGE_HEAD + tail)
        if len(cells) == len(_STORAGE_HEAD) + len(tail) - 2:
            # SWMM reads one seepage value as Ksat (exfil.c).
            props["Ksat"] = props.pop("Psi")
        _add(out, "STORAGE", name, props)
    return out


def _outlets(rows: list[_Row]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    head = ["InletNode$", "OutletNode$", "OutflowHeight", "OutletType$"]
    for name, *cells in rows:
        tabular = len(cells) > 3 and cells[3].upper().startswith("TABULAR")
        tail = ["Qcoeff$", "FlapGate$"] if tabular else ["Qcoeff", "Qexpon", "FlapGate$"]
        _add(out, "OUTLETS", name, _props("OUTLETS", name, cells, head + tail))
    return out


def _xsections(rows: list[_Row]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for name, shape, *cells in rows:
        kind = shape.upper()
        if kind == "STREET":
            # SWMM reads only the street's name, so the rest of the row is dropped.
            cells = cells[:1]  # noqa: PLW2901
            columns = ["Geom1$"]
        elif kind == "IRREGULAR":
            # Geom1 names the transect; SWMM ignores the rest of the row.
            columns = ["Geom1$", "Geom2", "Geom3", "Geom4", "Barrels", "Culvert$"]
        elif kind == "CUSTOM":
            columns = ["Geom1", "Geom2$", "Geom3", "Geom4", "Barrels", "Culvert$"]
        else:
            columns = ["Geom1", "Geom2", "Geom3", "Geom4", "Barrels", "Culvert$"]
        _add(out, "XSECTIONS", name, {"Shape": kind} | _props("XSECTIONS", name, cells, columns))
    return out


def _transects(rows: list[_Row]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    n = {"Nleft": 0.0, "Nright": 0.0, "Nchannel": 0.0}
    current: dict[str, Any] = {}
    for kind, *cells in rows:
        values = [float(c) for c in cells] if kind.upper() != "X1" else cells
        if kind.upper() == "NC":
            # A zero keeps the previous NC line's value.
            n = {k: v or n[k] for k, v in zip(n, values, strict=True)}
        elif kind.upper() == "X1":
            name, _nsta, x_left, x_right, *rest = cells
            # Two unused zeros, then the factors SWMM reads from the eighth to tenth tokens.
            factors = [float(v) for v in rest[2:5]]
            current = {
                **n,
                "Xleft": float(x_left),
                "Xright": float(x_right),
                **dict(zip(["Lfactor", "Wfactor", "Eoffset"], factors)),
                "Stations": [],
                "Elevations": [],
            }
            _add(out, "TRANSECTS", name, current)
        elif kind.upper() == "GR":
            current["Elevations"].extend(values[0::2])
            current["Stations"].extend(values[1::2])
    return out


def _inlets(rows: list[_Row]) -> dict[str, dict[str, Any]]:
    """Read inlet designs; a GRATE and a CURB line under one name make a COMBINATION."""
    lines: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for name, kind, *cells in rows:
        kind = kind.upper()  # noqa: PLW2901
        if kind not in _INLET_COLUMNS:
            msg = f"[INLETS] {name!r} has type {kind!r}, which SWMM does not read"
            raise ValueError(msg)
        if kind in lines[name]:
            msg = f"[INLETS] lists {name!r} {kind} twice; SWMM keeps the last"
            raise ValueError(msg)
        columns = _INLET_COLUMNS[kind]
        if columns is _GRATE and "".join(cells[2:3]).upper() != "GENERIC":
            columns = columns[:3]
        # SWMM ignores the values after those it reads, so they are dropped.
        lines[name][kind] = _props("INLETS", name, cells[: len(columns)], columns)
    out: dict[str, dict[str, Any]] = {}
    for name, parts in lines.items():
        if parts.keys() == {"GRATE", "CURB"}:
            out[name] = {"InletType": "COMBINATION", "Grate": parts["GRATE"], "Curb": parts["CURB"]}
        elif len(parts) == 1:
            ((kind, props),) = parts.items()
            out[name] = {"InletType": kind, **props}
        else:
            msg = f"[INLETS] {name!r} has {sorted(parts)} lines; only GRATE and CURB combine"
            raise ValueError(msg)
    return out


def _curves(rows: list[_Row]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for name, *cells in rows:
        if name not in out:
            out[name] = {"Type": cells[0].upper(), "X-Values": [], "Y-Values": []}
        if cells and not _numeric(cells[0]):
            cells = cells[1:]  # noqa: PLW2901 - the type, on the first or every line
        out[name]["X-Values"].extend(float(c) for c in cells[0::2])
        out[name]["Y-Values"].extend(float(c) for c in cells[1::2])
    return out


def _timeseries(rows: list[_Row]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name, *cells in rows:
        if cells and cells[0].upper() == "FILE":
            out[name] = {"File": _path(cells[1])}
            continue
        points: list[tuple[Any, ...]] = out.setdefault(name, [])
        date = ""
        rest = cells
        while rest:
            if _DATE.match(rest[0]):
                date, *rest = rest
            time, value, *rest = rest
            points.append((date, time, float(value)) if date else (time, float(value)))
    return out


def _patterns(rows: list[_Row]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for name, *cells in rows:
        if name not in out:
            out[name] = {"Type": cells[0].upper(), "Multipliers": []}
        if cells and not _numeric(cells[0]):
            cells = cells[1:]  # noqa: PLW2901 - the type, on the first or every line
        out[name]["Multipliers"].extend(float(c) for c in cells)
    return out


def _dwf(rows: list[_Row]) -> dict[str, dict[str, dict[str, Any]]]:
    out: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for node, constituent, baseline, *patterns in rows:
        if constituent in out[node]:
            msg = f"[DWF] lists {node!r} {constituent!r} twice; the generator keeps one row"
            raise ValueError(msg)
        out[node][constituent] = {"Baseline": _value(baseline), "Patterns": " ".join(patterns)}
    return dict(out)


def _nested(section: str, rows: list[_Row]) -> dict[str, dict[str, float]]:
    """Read COVERAGES or LOADINGS: element, then (name, value) pairs."""
    out: dict[str, dict[str, float]] = defaultdict(dict)
    for name, *cells in rows:
        if len(cells) % 2:
            msg = f"[{section}] {name!r} has an unpaired value"
            raise ValueError(msg)
        out[name] |= {key: float(v) for key, v in zip(cells[0::2], cells[1::2])}
    return dict(out)


def _by_landuse(section: str, rows: list[_Row], columns: list[str]) -> dict[str, Any]:
    out: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for landuse, pollutant, *cells in rows:
        out[landuse][pollutant] = _props(section, f"{landuse} {pollutant}", cells, columns)
    return dict(out)


def _polylines(rows: list[_Row]) -> dict[str, list[tuple[float, float]]]:
    out: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for name, x, y in rows:
        out[name].append((float(x), float(y)))
    return dict(out)


def _tags(rows: list[_Row]) -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    for kind, name, *tag in rows:
        if name in out:
            msg = f"[TAGS] tags {name!r} twice; the generator keeps one tag per name"
            raise ValueError(msg)
        out[name] = {"ElementType": kind, "Tag": " ".join(tag)}
    return out


def _map(rows: list[_Row]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, *cells in rows:
        if key.upper() == "DIMENSIONS":
            out["DIMENSIONS"] = [float(c) for c in cells]
        elif key.upper() == "UNITS":
            out["Units"] = cells[0]
    return out


def _check_hotstart_order(rows: dict[str, list[_Row]], order: list[str]) -> None:
    """Raise when a hot start file would restore other nodes or links than it saved.

    SWMM numbers nodes and links in section order and a hot start file restores them
    by number; the generator writes its own section order.
    """
    files = rows.get("FILES", [])
    if not any(row[0].upper() == "USE" and row[1].upper() == "HOTSTART" for row in files):
        return
    for kinds in (_NODE_SECTIONS, _LINK_SECTIONS):
        in_file = [section for section in order if section in kinds]
        if in_file != [section for section in kinds if section in rows]:
            msg = (
                f"a hot start file restores {in_file} by number, in an order the generator changes"
            )
            raise ValueError(msg)


def _complete(kwargs: dict[str, Any]) -> None:
    """Raise for subcatchments whose parameters SWMM leaves at zero."""
    for section in ("subareas", "infiltration"):
        if missing := sorted(set(kwargs.get("subcatchments", {})) - set(kwargs.get(section, {}))):
            # SWMM leaves the parameters zero; the generator would write its defaults.
            msg = f"subcatchments {missing} have no [{section.upper()}] row"
            raise ValueError(msg)


def read_inp_sections(data: bytes, modeled: frozenset[str]) -> dict[str, Any]:
    """Return :class:`SWMMInputGenerator` keyword arguments for the model in ``data``.

    ``modeled`` names the sections the generator writes; every other section goes
    to ``extra_sections`` as its text.
    """
    rows, raw, order = _sections(data)
    options = _options(rows.get("OPTIONS", []))
    infiltration = options.infiltration.removeprefix("MODIFIED_")
    readers: dict[str, tuple[str, Callable[[list[_Row]], Any]]] = {
        "OPTIONS": ("options", lambda _: options),
        "EVAPORATION": ("evaporation", _evaporation),
        "REPORT": ("report", _report),
        "RAINGAGES": ("raingages", _raingages),
        "INFILTRATION": ("infiltration", lambda r: _infiltration(r, infiltration)),
        "INFLOWS": ("inflows", _inflows),
        "OUTFALLS": ("outfalls", _outfalls),
        "STORAGE": ("storage", _storage),
        "OUTLETS": ("outlets", _outlets),
        "XSECTIONS": ("xsections", _xsections),
        "TRANSECTS": ("transects", _transects),
        "INLETS": ("inlets", _inlets),
        "DWF": ("dwf", _dwf),
        "CURVES": ("curves", _curves),
        "TIMESERIES": ("timeseries", _timeseries),
        "PATTERNS": ("patterns", _patterns),
        "COVERAGES": ("coverages", lambda r: _nested("COVERAGES", r)),
        "LOADINGS": ("loadings", lambda r: _nested("LOADINGS", r)),
        "BUILDUP": (
            "buildup",
            lambda r: _by_landuse(
                "BUILDUP", r, ["Function$", "Coeff1", "Coeff2", "Coeff3", "Normalizer$"]
            ),
        ),
        "WASHOFF": (
            "washoff",
            lambda r: _by_landuse(
                "WASHOFF", r, ["Function$", "Coeff1", "Coeff2", "CleaningEffic", "BMPEffic"]
            ),
        ),
        "VERTICES": ("vertices", _polylines),
        "POLYGONS": ("polygons", _polylines),
        "TAGS": ("tags", _tags),
        "MAP": ("map_settings", _map),
    }
    readers |= {
        section: (section.lower(), lambda r, s=section: _keyed(s, r, _COLUMNS[s]))
        for section in _COLUMNS
        if section != "INFLOWS"
    }
    _check_hotstart_order(rows, order)
    # A file without [REPORT] gets SWMM's report, which differs from ReportOptions().
    kwargs: dict[str, Any] = {"options": options, "report": _report([]), "extra_sections": {}}
    for section in rows:
        if section == "TITLE":
            kwargs["title"] = "\n".join(
                line.strip() for line in raw[section] if line.strip() and not line.startswith(";;")
            )
        elif section == "CONTROLS":
            kwargs["controls"] = "".join(f"{line}\n" for line in raw[section] if line.strip())
        elif section in readers:
            field, reader = readers[section]
            kwargs[field] = reader(rows[section])
        elif section not in modeled:
            kwargs["extra_sections"][section] = "".join(
                f"{line}\n" for line in raw[section] if line.strip()
            )
        else:
            msg = f"no reader for [{section}]"
            raise NotImplementedError(msg)
    _complete(kwargs)
    return kwargs
