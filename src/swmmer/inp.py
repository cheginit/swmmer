"""Standalone SWMM Input File Generator.

This module generates SWMM input files (.inp) based on user-provided options,
with default values for any sections not specified.
"""

from __future__ import annotations

__lazy_modules__ = ["datetime", "io", "pathlib", "swmmer._paths", "swmmer.defaults"]

from dataclasses import dataclass, field, fields
from datetime import date, datetime, time
from io import StringIO
from pathlib import Path
from typing import TYPE_CHECKING, Any, Self

from swmmer._paths import prepare_output_file, resolve_input_file
from swmmer.defaults import (
    AquiferDefaults,
    BuildupDefaults,
    ConduitDefaults,
    CoordinateDefaults,
    EvaporationOptions,
    GroundwaterDefaults,
    InfiltrationCurveNumberDefaults,
    InfiltrationGreenAmptDefaults,
    InfiltrationHortonDefaults,
    InflowDefaults,
    InletDefaults,
    InletUsageDefaults,
    JunctionDefaults,
    LanduseDefaults,
    LossDefaults,
    OrificeDefaults,
    OutfallDefaults,
    OutletDefaults,
    PollutantDefaults,
    PumpDefaults,
    RaingageDefaults,
    ReportOptions,
    StorageDefaults,
    StreetDefaults,
    SubareaDefaults,
    SubcatchmentDefaults,
    SWMMOptions,
    TransectDefaults,
    WashoffDefaults,
    WeirDefaults,
    XSectionDefaults,
    defaults_in_flow_units,
)

if TYPE_CHECKING:
    from typing import TextIO

    from .defaults import InfiltrationType


def _reject_unknown(section: str, name: str, props: dict[str, Any], known: set[str]) -> None:
    """Raise TypeError for a key the section never reads, as the row builders do."""
    if unknown := sorted(set(props) - known):
        msg = f"{section} {name!r}: unknown keys {unknown}"
        raise TypeError(msg)


def _by_constituent(section: str, node: str, entries: Any) -> dict[str, dict[str, Any]]:
    """Return a node's rows by constituent; raise for the one-row-per-node shape."""
    if (
        not entries
        or not isinstance(entries, dict)
        or not all(isinstance(v, dict) for v in entries.values())
    ):
        msg = f"{section} {node!r}: {section} is keyed by node, then constituent, one dict each"
        raise TypeError(msg)
    for constituent, props in entries.items():
        if {"Constituent", "constituent"} & set(props):
            msg = f"{section} {node!r} {constituent!r}: the key names the constituent"
            raise TypeError(msg)
    return entries


def _ts_cell(value: Any) -> str:
    """Format a TIMESERIES date or time cell; datetimes become ``MM/DD/YYYY HH:MM:SS``."""
    if isinstance(value, datetime):
        return value.strftime("%m/%d/%Y %H:%M:%S")
    if isinstance(value, date):
        return value.strftime("%m/%d/%Y")
    if isinstance(value, time):
        return value.strftime("%H:%M:%S")
    return str(value)


def _write_section_header(f: TextIO, section_name: str, columns: list[str] | None = None) -> None:
    """Write a section header with optional column names."""
    f.write(f"\n[{section_name}]\n")
    if columns:
        # Format: ;;Name        Column1      Column2      Column3
        header_parts = [f";;{columns[0]}", *(f"{col}" for col in columns[1:])]
        f.write(" ".join(f"{part:<16}" for part in header_parts).rstrip() + "\n")


@dataclass
class SWMMInputGenerator:
    """Generator for SWMM input files (.inp).

    Allows users to specify any section data, with defaults provided for
    unspecified values.
    """

    title: str = "SWMM Model"
    options: SWMMOptions | None = None
    evaporation: EvaporationOptions | None = None
    report: ReportOptions | None = None

    # Precipitation
    raingages: dict[str, dict[str, Any]] = field(default_factory=dict)

    # Subcatchments
    subcatchments: dict[str, dict[str, Any]] = field(default_factory=dict)
    subareas: dict[str, dict[str, Any]] = field(default_factory=dict)
    infiltration: dict[str, dict[str, Any]] = field(default_factory=dict)

    # Nodes
    junctions: dict[str, dict[str, Any]] = field(default_factory=dict)
    outfalls: dict[str, dict[str, Any]] = field(default_factory=dict)
    storage: dict[str, dict[str, Any]] = field(default_factory=dict)

    # Links
    conduits: dict[str, dict[str, Any]] = field(default_factory=dict)
    pumps: dict[str, dict[str, Any]] = field(default_factory=dict)
    orifices: dict[str, dict[str, Any]] = field(default_factory=dict)
    weirs: dict[str, dict[str, Any]] = field(default_factory=dict)
    outlets: dict[str, dict[str, Any]] = field(default_factory=dict)
    xsections: dict[str, dict[str, Any]] = field(default_factory=dict)
    # Irregular channel shapes that IRREGULAR cross-sections name in Geom1.
    transects: dict[str, dict[str, Any]] = field(default_factory=dict)
    # Street designs that STREET cross-sections name in Geom1.
    streets: dict[str, dict[str, Any]] = field(default_factory=dict)
    # Inlet designs, and the inlet each conduit holds, keyed by conduit.
    inlets: dict[str, dict[str, Any]] = field(default_factory=dict)
    inlet_usage: dict[str, dict[str, Any]] = field(default_factory=dict)
    losses: dict[str, dict[str, Any]] = field(default_factory=dict)

    # Inflows, keyed by node, then constituent (FLOW or a pollutant).
    inflows: dict[str, dict[str, dict[str, Any]]] = field(default_factory=dict)
    dwf: dict[str, dict[str, dict[str, Any]]] = field(default_factory=dict)

    # Curves and time series
    curves: dict[str, dict[str, Any]] = field(default_factory=dict)
    timeseries: dict[str, Any] = field(default_factory=dict)
    patterns: dict[str, dict[str, Any]] = field(default_factory=dict)

    # Coordinates
    coordinates: dict[str, dict[str, float]] = field(default_factory=dict)
    vertices: dict[str, list[tuple[float, float]]] = field(default_factory=dict)
    polygons: dict[str, list[tuple[float, float]]] = field(default_factory=dict)

    # Tags
    tags: dict[str, dict[str, str]] = field(default_factory=dict)

    # Controls
    controls: str = ""

    # Water quality
    pollutants: dict[str, dict[str, Any]] = field(default_factory=dict)
    landuses: dict[str, dict[str, Any]] = field(default_factory=dict)
    coverages: dict[str, dict[str, float]] = field(default_factory=dict)
    loadings: dict[str, dict[str, float]] = field(default_factory=dict)
    buildup: dict[str, dict[str, dict[str, Any]]] = field(default_factory=dict)
    washoff: dict[str, dict[str, dict[str, Any]]] = field(default_factory=dict)

    # Groundwater
    aquifers: dict[str, dict[str, Any]] = field(default_factory=dict)
    groundwater: dict[str, dict[str, Any]] = field(default_factory=dict)

    # Map settings
    map_settings: dict[str, Any] = field(default_factory=dict)

    # Sections the generator does not model (LID_CONTROLS, FILES, ...): name -> section text.
    extra_sections: dict[str, str] = field(default_factory=dict)

    @classmethod
    def _modeled_sections(cls) -> frozenset[str]:
        """Return the sections the generator writes; each ``_write_<section>`` writes one."""
        return frozenset(
            name.removeprefix("_write_").upper()
            for name in vars(cls)
            if name.startswith("_write_") and name != "_write_extra_sections"
        )

    @classmethod
    def from_inp(cls, path: str | Path) -> Self:
        """Read a SWMM input file into a generator that writes the same model.

        Each section the generator models is read into its field, with numbers as
        floats; any other section (LID_CONTROLS, FILES, ...) goes to
        ``extra_sections`` as its text.  Comments are dropped.

        Parameters
        ----------
        path : str or Path
            The ``.inp`` file.

        Returns
        -------
        SWMMInputGenerator
            The model; :meth:`generate` writes it back.

        Raises
        ------
        FileNotFoundError
            If ``path`` does not exist.
        ValueError
            If the file holds data a modeled section cannot keep: an option,
            report, or evaporation keyword the generator does not write, a
            second row for one name, or a row with more values than the
            generator writes.  Writing such a model back would change it.

        """
        from swmmer._inp_reader import read_inp_sections

        data = resolve_input_file(path, what="SWMM input file").read_bytes()
        return cls(**read_inp_sections(data, cls._modeled_sections()))

    def _get_options(self) -> SWMMOptions:
        """Get options dataclass."""
        return self.options if self.options is not None else SWMMOptions()

    def _get_evaporation(self) -> EvaporationOptions:
        """Get evaporation options dataclass."""
        return self.evaporation if self.evaporation is not None else EvaporationOptions()

    def _get_report(self) -> ReportOptions:
        """Get report options dataclass."""
        return self.report if self.report is not None else ReportOptions()

    def _get_infiltration_type(self) -> InfiltrationType:
        """Get the infiltration type from options."""
        return self._get_options().infiltration

    def _get_infiltration_defaults(
        self,
    ) -> (
        InfiltrationHortonDefaults | InfiltrationGreenAmptDefaults | InfiltrationCurveNumberDefaults
    ):
        """Get default infiltration values based on type."""
        inf_type = self._get_infiltration_type()
        units = self._get_options().flow_units
        if inf_type in ("GREEN_AMPT", "MODIFIED_GREEN_AMPT"):
            return defaults_in_flow_units(InfiltrationGreenAmptDefaults, units)
        if inf_type == "CURVE_NUMBER":
            return defaults_in_flow_units(InfiltrationCurveNumberDefaults, units)
        return defaults_in_flow_units(InfiltrationHortonDefaults, units)

    def _write_title(self, f: TextIO) -> None:
        """Write TITLE section."""
        f.write("[TITLE]\n")
        f.write(";;Project Title/Notes\n")
        f.write(f"{self.title}\n")

    def _write_options(self, f: TextIO) -> None:
        """Write OPTIONS section."""
        f.write("\n[OPTIONS]\n")
        f.write(";;Option             Value\n")
        f.write(self._get_options().to_inp_section() + "\n")

    def _write_evaporation(self, f: TextIO) -> None:
        """Write EVAPORATION section."""
        f.write("\n[EVAPORATION]\n")
        f.write(";;Data Source    Parameters\n")
        f.write(";;-------------- ----------------\n")
        f.write(self._get_evaporation().to_inp_section() + "\n")

    def _write_report(self, f: TextIO) -> None:
        """Write REPORT section."""
        f.write("\n[REPORT]\n")
        f.write(";;Reporting Options\n")
        f.write(self._get_report().to_inp_section() + "\n")

    def _write_raingages(self, f: TextIO) -> None:
        """Write RAINGAGES section."""
        if not self.raingages:
            return
        defaults = RaingageDefaults()
        _write_section_header(f, "RAINGAGES", defaults.columns())
        f.writelines(
            defaults.to_inp_row(name, **props) + "\n" for name, props in self.raingages.items()
        )

    def _write_subcatchments(self, f: TextIO) -> None:
        """Write SUBCATCHMENTS section."""
        if not self.subcatchments:
            return
        defaults = SubcatchmentDefaults()
        _write_section_header(f, "SUBCATCHMENTS", defaults.columns())
        f.writelines(
            defaults.to_inp_row(name, **props) + "\n" for name, props in self.subcatchments.items()
        )

    def _write_subareas(self, f: TextIO) -> None:
        """Write SUBAREAS section."""
        if not self.subcatchments:
            return
        defaults = defaults_in_flow_units(SubareaDefaults, self._get_options().flow_units)
        _write_section_header(f, "SUBAREAS", defaults.columns())
        for name in self.subcatchments:
            props = self.subareas.get(name, {})
            f.write(defaults.to_inp_row(name, **props) + "\n")

    def _write_infiltration(self, f: TextIO) -> None:
        """Write INFILTRATION section."""
        if not self.subcatchments:
            return
        defaults = self._get_infiltration_defaults()
        _write_section_header(f, "INFILTRATION", defaults.columns())
        for name in self.subcatchments:
            props = self.infiltration.get(name, {})
            f.write(defaults.to_inp_row(name, **props) + "\n")

    def _write_junctions(self, f: TextIO) -> None:
        """Write JUNCTIONS section."""
        if not self.junctions:
            return
        defaults = JunctionDefaults()
        _write_section_header(f, "JUNCTIONS", defaults.columns())
        f.writelines(
            defaults.to_inp_row(name, **props) + "\n" for name, props in self.junctions.items()
        )

    def _write_outfalls(self, f: TextIO) -> None:
        """Write OUTFALLS section."""
        if not self.outfalls:
            return
        defaults = OutfallDefaults()
        _write_section_header(f, "OUTFALLS", defaults.columns())
        f.writelines(
            defaults.to_inp_row(name, **props) + "\n" for name, props in self.outfalls.items()
        )

    def _write_storage(self, f: TextIO) -> None:
        """Write STORAGE section."""
        if not self.storage:
            return
        defaults = StorageDefaults()
        _write_section_header(f, "STORAGE", defaults.columns())
        f.writelines(
            defaults.to_inp_row(name, **props) + "\n" for name, props in self.storage.items()
        )

    def _unset_offsets(self, props: dict[str, Any], *fields: str) -> dict[str, str]:
        """Return ``*`` for each unset offset field in ELEVATION mode.

        An offset default is a height above the invert; read as an elevation it
        would be wrong.
        """
        if self._get_options().link_offsets != "ELEVATION":
            return {}
        given = {k.lower().replace("_", "") for k in props}
        return {k: "*" for k in fields if k.replace("_", "") not in given}

    def _write_conduits(self, f: TextIO) -> None:
        """Write CONDUITS section."""
        if not self.conduits:
            return
        options = self._get_options()
        defaults = defaults_in_flow_units(ConduitDefaults, options.flow_units)
        _write_section_header(f, "CONDUITS", defaults.columns())
        f.writelines(
            defaults.to_inp_row(
                name, **self._unset_offsets(props, "in_offset", "out_offset"), **props
            )
            + "\n"
            for name, props in self.conduits.items()
        )

    def _write_pumps(self, f: TextIO) -> None:
        """Write PUMPS section."""
        if not self.pumps:
            return
        defaults = PumpDefaults()
        _write_section_header(f, "PUMPS", defaults.columns())
        f.writelines(
            defaults.to_inp_row(name, **props) + "\n" for name, props in self.pumps.items()
        )

    def _write_orifices(self, f: TextIO) -> None:
        """Write ORIFICES section."""
        if not self.orifices:
            return
        defaults = OrificeDefaults()
        _write_section_header(f, "ORIFICES", defaults.columns())
        f.writelines(
            defaults.to_inp_row(name, **self._unset_offsets(props, "crest_height"), **props) + "\n"
            for name, props in self.orifices.items()
        )

    def _write_weirs(self, f: TextIO) -> None:
        """Write WEIRS section."""
        if not self.weirs:
            return
        defaults = defaults_in_flow_units(WeirDefaults, self._get_options().flow_units)
        _write_section_header(f, "WEIRS", defaults.columns())
        f.writelines(
            defaults.to_inp_row(name, **self._unset_offsets(props, "crest_height"), **props) + "\n"
            for name, props in self.weirs.items()
        )

    def _write_outlets(self, f: TextIO) -> None:
        """Write OUTLETS section."""
        if not self.outlets:
            return
        defaults = OutletDefaults()
        _write_section_header(f, "OUTLETS", defaults.columns())
        f.writelines(
            defaults.to_inp_row(name, **self._unset_offsets(props, "outflow_height"), **props)
            + "\n"
            for name, props in self.outlets.items()
        )

    def _weir_shape(self, link: str) -> str:
        """Return the open shape SWMM requires for the weir type of ``link``."""
        w = self.weirs[link]
        wtype = str(w.get("WeirType", w.get("weir_type", WeirDefaults.weir_type))).upper()
        return {"V-NOTCH": "TRIANGULAR", "TRAPEZOIDAL": "TRAPEZOIDAL"}.get(wtype, "RECT_OPEN")

    def _write_xsections(self, f: TextIO) -> None:
        """Write XSECTIONS section."""
        # Insertion order, so the same model always writes the same file.
        all_links = dict.fromkeys([*self.conduits, *self.weirs, *self.orifices])
        if not all_links and not self.xsections:
            return
        if missing := [link for link in all_links if link not in self.xsections]:
            msg = f"links without an xsections entry: {missing}"
            raise ValueError(msg)
        defaults = XSectionDefaults()
        _write_section_header(f, "XSECTIONS", defaults.columns())
        for link in all_links:
            props = self.xsections[link]
            if link in self.weirs and not {"Shape", "shape"} & set(props):
                props = {"shape": self._weir_shape(link), **props}
            f.write(defaults.to_inp_row(link, **props) + "\n")

    def _write_transects(self, f: TextIO) -> None:
        """Write TRANSECTS section."""
        if not self.transects:
            return
        defaults = TransectDefaults()
        f.write("\n[TRANSECTS]\n;;Transect Data in HEC-2 format\n")
        f.writelines(
            defaults.to_inp_row(name, **props) + "\n" for name, props in self.transects.items()
        )

    def _write_streets(self, f: TextIO) -> None:
        """Write STREETS section."""
        if not self.streets:
            return
        defaults = StreetDefaults()
        _write_section_header(f, "STREETS", defaults.columns())
        f.writelines(
            defaults.to_inp_row(name, **props) + "\n" for name, props in self.streets.items()
        )

    def _write_inlets(self, f: TextIO) -> None:
        """Write INLETS section."""
        if not self.inlets:
            return
        defaults = InletDefaults()
        _write_section_header(f, "INLETS", defaults.columns())
        f.writelines(
            defaults.to_inp_row(name, **props) + "\n" for name, props in self.inlets.items()
        )

    def _write_inlet_usage(self, f: TextIO) -> None:
        """Write INLET_USAGE section."""
        if not self.inlet_usage:
            return
        defaults = InletUsageDefaults()
        _write_section_header(f, "INLET_USAGE", defaults.columns())
        f.writelines(
            defaults.to_inp_row(conduit, **props) + "\n"
            for conduit, props in self.inlet_usage.items()
        )

    def _write_losses(self, f: TextIO) -> None:
        """Write LOSSES section."""
        if not self.losses:
            return
        defaults = LossDefaults()
        # SWMM matches names in any case and keeps the flap gate of the last row it reads;
        # LOSSES comes after the regulators, so a row without a gate keeps the regulator's.
        gates = {
            name.upper(): props.get("FlapGate", props.get("flap_gate", "NO"))
            for section in (self.orifices, self.weirs, self.outlets)
            for name, props in section.items()
        }
        _write_section_header(f, "LOSSES", defaults.columns())
        for link, props in self.losses.items():
            if link.upper() in gates and not {"FlapGate", "flap_gate"} & set(props):
                props = {**props, "flap_gate": gates[link.upper()]}  # noqa: PLW2901
            f.write(defaults.to_inp_row(link, **props) + "\n")

    def _write_inflows(self, f: TextIO) -> None:
        """Write INFLOWS section."""
        if not self.inflows:
            return
        defaults = InflowDefaults()
        _write_section_header(f, "INFLOWS", defaults.columns())
        for node, constituents in self.inflows.items():
            f.writelines(
                defaults.to_inp_row(node, Constituent=constituent, **props) + "\n"
                for constituent, props in _by_constituent("inflows", node, constituents).items()
            )

    def _write_dwf(self, f: TextIO) -> None:
        """Write DWF section."""
        if not self.dwf:
            return
        f.write("\n[DWF]\n")
        f.write(";;Node           Constituent      Baseline   Patterns\n")
        for node, constituents in self.dwf.items():
            for constituent, props in _by_constituent("dwf", node, constituents).items():
                _reject_unknown("dwf", f"{node} {constituent}", props, {"Baseline", "Patterns"})
                baseline = props.get("Baseline", 0)
                patterns = props.get("Patterns", "")
                f.write(f"{node:<16} {constituent:<16} {baseline:<10} {patterns}".rstrip() + "\n")

    def _write_curves(self, f: TextIO) -> None:
        """Write CURVES section."""
        if not self.curves:
            return
        f.write("\n[CURVES]\n")
        f.write(";;Name           Type       X-Value    Y-Value\n")
        for name, props in self.curves.items():
            _reject_unknown(
                "curves", name, props, {"Type", "X-Values", "x_values", "Y-Values", "y_values"}
            )
            curve_type = props.get("Type", "")
            x_values = list(props.get("X-Values", props.get("x_values", [])))
            y_values = list(props.get("Y-Values", props.get("y_values", [])))
            if len(x_values) != len(y_values):
                msg = f"curve {name!r}: {len(x_values)} X values but {len(y_values)} Y values"
                raise ValueError(msg)
            for i, (x, y) in enumerate(zip(x_values, y_values)):
                if i == 0:
                    f.write(f"{name:<16} {curve_type:<10} {x:<10} {y}\n")
                else:
                    f.write(f"{name:<16} {'':<10} {x:<10} {y}\n")

    def _write_timeseries(self, f: TextIO) -> None:
        """Write TIMESERIES section."""
        if not self.timeseries:
            return
        f.write("\n[TIMESERIES]\n")
        f.write(";;Name           Date       Time       Value\n")
        for name, data in self.timeseries.items():
            if isinstance(data, dict):
                _reject_unknown(
                    "timeseries", name, data, {"File", "file", "Times", "times", "Values", "values"}
                )
                if "File" in data or "file" in data:
                    filename = data.get("File", data.get("file", ""))
                    f.write(f'{name:<16} FILE "{filename}"\n')
                    continue

                times = list(data.get("Times", data.get("times", [])))
                values = list(data.get("Values", data.get("values", [])))
                if len(times) != len(values):
                    msg = f"timeseries {name!r}: {len(times)} times but {len(values)} values"
                    raise ValueError(msg)
                f.writelines(f"{name:<20} {_ts_cell(t):<10} {v}\n" for t, v in zip(times, values))
            elif isinstance(data, list):
                for item in data:
                    if len(item) == 2:
                        t, v = item
                        f.write(f"{name:<20} {_ts_cell(t):<10} {v}\n")
                    else:
                        d, t, v = item
                        f.write(f"{name:<20} {_ts_cell(d):<10} {_ts_cell(t):<10} {v}\n")

    def _write_patterns(self, f: TextIO) -> None:
        """Write PATTERNS section."""
        if not self.patterns:
            return
        f.write("\n[PATTERNS]\n")
        f.write(";;Name           Type       Multipliers\n")
        for name, props in self.patterns.items():
            _reject_unknown("patterns", name, props, {"Type", "Multipliers"})
            pattern_type = props.get("Type", "HOURLY")
            multipliers: list[float] = props.get("Multipliers", [])
            if multipliers:
                mult_str = "  ".join(str(m) for m in multipliers[:6])
                f.write(f"{name:<16} {pattern_type:<10} {mult_str}".rstrip() + "\n")
                for i in range(6, len(multipliers), 6):
                    mult_str = "  ".join(str(m) for m in multipliers[i : i + 6])
                    f.write(f"{name:<16} {'':<10} {mult_str}".rstrip() + "\n")

    def _write_coordinates(self, f: TextIO) -> None:
        """Write COORDINATES section."""
        if not self.coordinates:
            return
        defaults = CoordinateDefaults()
        _write_section_header(f, "COORDINATES", defaults.columns())
        f.writelines(
            defaults.to_inp_row(name, **coords) + "\n" for name, coords in self.coordinates.items()
        )

    def _write_vertices(self, f: TextIO) -> None:
        """Write VERTICES section."""
        if not self.vertices:
            return
        defaults = CoordinateDefaults()
        _write_section_header(f, "VERTICES", defaults.columns())
        for link, vertex_list in self.vertices.items():
            f.writelines(defaults.to_inp_row(link, X=x, Y=y) + "\n" for x, y in vertex_list)

    def _write_polygons(self, f: TextIO) -> None:
        """Write Polygons section."""
        if not self.polygons:
            return
        defaults = CoordinateDefaults()
        _write_section_header(f, "Polygons", defaults.columns())
        for name, vertex_list in self.polygons.items():
            f.writelines(defaults.to_inp_row(name, X=x, Y=y) + "\n" for x, y in vertex_list)

    def _write_tags(self, f: TextIO) -> None:
        """Write TAGS section."""
        if not self.tags:
            return
        f.write("\n[TAGS]\n")
        for name, props in self.tags.items():
            _reject_unknown("tags", name, props, {"ElementType", "Tag"})
            elem_type = props.get("ElementType", "Node")
            tag = props.get("Tag", "")
            f.write(f"{elem_type:<10} {name:<16} {tag}".rstrip() + "\n")

    def _write_controls(self, f: TextIO) -> None:
        """Write CONTROLS section."""
        if not self.controls:
            return
        f.write("\n[CONTROLS]\n")
        f.write(self.controls)
        if not self.controls.endswith("\n"):
            f.write("\n")

    def _write_pollutants(self, f: TextIO) -> None:
        """Write POLLUTANTS section."""
        if not self.pollutants:
            return
        defaults = PollutantDefaults()
        _write_section_header(f, "POLLUTANTS", defaults.columns())
        f.writelines(
            defaults.to_inp_row(name, **props) + "\n" for name, props in self.pollutants.items()
        )

    def _write_landuses(self, f: TextIO) -> None:
        """Write LANDUSES section."""
        if not self.landuses:
            return
        defaults = LanduseDefaults()
        _write_section_header(f, "LANDUSES", defaults.columns())
        f.writelines(
            defaults.to_inp_row(name, **props) + "\n" for name, props in self.landuses.items()
        )

    def _write_coverages(self, f: TextIO) -> None:
        """Write COVERAGES section."""
        if not self.coverages:
            return
        f.write("\n[COVERAGES]\n")
        f.write(";;Subcatchment   Land Use         Percent\n")
        for subcatch, landuse_dict in self.coverages.items():
            f.writelines(
                f"{subcatch:<16} {landuse:<16} {percent}\n"
                for landuse, percent in landuse_dict.items()
            )

    def _write_loadings(self, f: TextIO) -> None:
        """Write LOADINGS section."""
        if not self.loadings:
            return
        f.write("\n[LOADINGS]\n")
        f.write(";;Subcatchment   Pollutant        Initial Buildup\n")
        for subcatch, pollutant_dict in self.loadings.items():
            f.writelines(
                f"{subcatch:<16} {pollutant:<16} {loading}\n"
                for pollutant, loading in pollutant_dict.items()
            )

    def _write_buildup(self, f: TextIO) -> None:
        """Write BUILDUP section."""
        if not self.buildup:
            return
        defaults = BuildupDefaults()
        _write_section_header(f, "BUILDUP", defaults.columns())
        for landuse, pollutant_dict in self.buildup.items():
            f.writelines(
                defaults.to_inp_row(landuse, pollutant, **props) + "\n"
                for pollutant, props in pollutant_dict.items()
            )

    def _write_washoff(self, f: TextIO) -> None:
        """Write WASHOFF section."""
        if not self.washoff:
            return
        defaults = WashoffDefaults()
        _write_section_header(f, "WASHOFF", defaults.columns())
        for landuse, pollutant_dict in self.washoff.items():
            f.writelines(
                defaults.to_inp_row(landuse, pollutant, **props) + "\n"
                for pollutant, props in pollutant_dict.items()
            )

    def _write_aquifers(self, f: TextIO) -> None:
        """Write AQUIFERS section."""
        if not self.aquifers:
            return
        defaults = defaults_in_flow_units(AquiferDefaults, self._get_options().flow_units)
        _write_section_header(f, "AQUIFERS", defaults.columns())
        f.writelines(
            defaults.to_inp_row(name, **props) + "\n" for name, props in self.aquifers.items()
        )

    def _write_groundwater(self, f: TextIO) -> None:
        """Write GROUNDWATER section."""
        if not self.groundwater:
            return
        defaults = GroundwaterDefaults()
        _write_section_header(f, "GROUNDWATER", defaults.columns())
        f.writelines(
            defaults.to_inp_row(subcatch, **props) + "\n"
            for subcatch, props in self.groundwater.items()
        )

    def _write_map(self, f: TextIO) -> None:
        """Write MAP section."""
        if not self.map_settings:
            return
        _reject_unknown("map_settings", "MAP", self.map_settings, {"DIMENSIONS", "Units"})
        f.write("\n[MAP]\n")
        if "DIMENSIONS" in self.map_settings:
            dims = self.map_settings["DIMENSIONS"]
            f.write(f"DIMENSIONS {dims[0]:.3f} {dims[1]:.3f} {dims[2]:.3f} {dims[3]:.3f}\n")
        if "Units" in self.map_settings:
            f.write(f"Units      {self.map_settings['Units']}\n")

    def _write_extra_sections(self, f: TextIO) -> None:
        """Write each extra section's text under its header, as given."""
        for name, text in self.extra_sections.items():
            f.write(f"\n[{name}]\n{text}")
            if not text.endswith("\n"):
                f.write("\n")

    def _check_parents(self) -> None:
        """Raise for an entry whose element is missing, since its section would drop it."""
        modeled = self._modeled_sections()
        if modeled := [name for name in self.extra_sections if name.upper() in modeled]:
            msg = f"extra_sections holds sections the generator writes itself: {modeled}"
            raise ValueError(msg)
        if no_shape := [name for name in self.xsections if name in {*self.pumps, *self.outlets}]:
            msg = (
                f"xsections entries name pumps or outlets, which have no cross-section: {no_shape}"
            )
            raise ValueError(msg)
        links = {*self.conduits, *self.orifices, *self.weirs}
        shapes = {
            link: str(props.get("Shape", props.get("shape", ""))).upper()
            for link, props in self.xsections.items()
        }
        for shape, designs, kind in (
            ("IRREGULAR", self.transects, "transects"),
            ("STREET", self.streets, "streets"),
        ):
            # SWMM matches names in any case.
            known = {str(name).upper() for name in designs}
            named = [
                str(props.get("Geom1", props.get("geom1")))
                for link, props in self.xsections.items()
                if shapes[link] == shape
            ]
            if missing := sorted(name for name in named if name.upper() not in known):
                msg = f"{shape} cross-sections name {kind} that are not defined: {missing}"
                raise ValueError(msg)
        if off_conduits := [
            link
            for link, shape in shapes.items()
            if shape == "STREET" and link in {*self.orifices, *self.weirs}
        ]:
            msg = f"STREET cross-sections belong to conduits only: {off_conduits}"
            raise ValueError(msg)
        for section, entries, parents in (
            ("subareas", self.subareas, self.subcatchments),
            ("infiltration", self.infiltration, self.subcatchments),
            ("xsections", self.xsections, links),
        ):
            if orphans := [name for name in entries if name not in parents]:
                msg = f"{section} entries have no matching element: {orphans}"
                raise ValueError(msg)

    def _check_inlets(self) -> None:
        """Raise for an inlet SWMM would refuse, or drop with only a warning.

        SWMM matches names in any case, so these lookups do too.
        """
        nodes = {str(n).upper() for n in (*self.junctions, *self.outfalls, *self.storage)}
        # Dividers stay text in extra_sections; a name opens each row.
        nodes |= {
            row[0].upper()
            for line in self.extra_sections.get("DIVIDERS", "").splitlines()
            if (row := line.split(";", 1)[0].split())
        }
        conduits = {str(c).upper() for c in self.conduits}
        xsections = {str(k).upper(): v for k, v in self.xsections.items()}
        curves = {str(k).upper(): v for k, v in self.curves.items()}
        types = {
            str(name).upper(): str(props.get("InletType", props.get("inlet_type"))).upper()
            for name, props in self.inlets.items()
        }
        usage: dict[str, tuple[Any, Any]] = {
            conduit: (
                props.get("Inlet", props.get("inlet")),
                props.get("CaptureNode", props.get("capture_node")),
            )
            for conduit, props in self.inlet_usage.items()
        }
        for kind, known, names in (
            ("links that are not conduits", conduits, list(usage)),
            ("inlets that are not defined", types, [i for i, _ in usage.values()]),
            ("capture nodes that are not defined", nodes, [n for _, n in usage.values()]),
        ):
            if missing := sorted({str(n) for n in names if str(n).upper() not in known}):
                msg = f"inlet_usage entries name {kind}: {missing}"
                raise ValueError(msg)
        misplaced = []
        for conduit, (inlet, _) in usage.items():
            xsect = xsections.get(conduit.upper(), {})
            shape = str(xsect.get("Shape", xsect.get("shape", XSectionDefaults.shape))).upper()
            kind = types[str(inlet).upper()]
            hosts = {"RECT_OPEN", "TRAPEZOIDAL"} if "DROP" in kind else {"STREET"}
            if kind != "CUSTOM" and shape not in hosts:
                misplaced.append(f"{kind} in {shape} {conduit}")
        if misplaced:
            msg = f"SWMM drops inlets whose conduit shape cannot hold them: {misplaced}"
            raise ValueError(msg)
        # Every CUSTOM curve must exist; SWMM checks its type only where the inlet is placed.
        placed = {str(inlet).upper() for inlet, _ in usage.values()}
        bad = []
        for name, props in self.inlets.items():
            curve = curves.get(str(props.get("Curve", props.get("curve"))).upper())
            if types[str(name).upper()] == "CUSTOM" and (
                curve is None
                or (
                    str(name).upper() in placed
                    and str(curve.get("Type")).upper() not in {"DIVERSION", "RATING"}
                )
            ):
                bad.append(name)
        if bad:
            msg = f"CUSTOM inlets need a curve, DIVERSION or RATING where placed: {bad}"
            raise ValueError(msg)

    def _check_names(self) -> None:
        """Raise for a name SWMM would not read as one field."""
        for section in fields(self):
            names = getattr(self, section.name)
            if section.name == "map_settings" or not isinstance(names, dict):
                continue
            if section.name in {"coverages", "loadings", "buildup", "washoff", "inflows", "dwf"}:
                # Their inner keys refer to land uses or pollutants, so padding is harmless.
                inner = (str(key).strip(" \t\n\r") for keys in names.values() for key in keys)
                names = [*names, *inner]
            # SWMM's token separators (SEPSTR in consts.h).
            bad = [n for n in names if not str(n) or any(c in " \t\n\r" for c in str(n))]
            if bad:
                msg = (
                    f"{section.name} names must be non-empty and contain no space, tab,"
                    f" or line break: {bad}"
                )
                raise ValueError(msg)

    def generate(self, filepath: str | Path) -> Path:
        """Generate a SWMM input file.

        Parameters
        ----------
        filepath : str | Path
            Path to the output .inp file

        Returns
        -------
        Path
            Path to the generated file

        Raises
        ------
        IsADirectoryError
            If ``filepath`` is an existing directory.
        OSError
            If the parent directory cannot be created.
        ValueError
            If an element name is empty or contains whitespace, a subarea,
            infiltration, or cross-section entry has no element, or
            ``extra_sections`` names a section the generator writes itself, an
            IRREGULAR cross-section names a transect that is not defined, or a STREET
            cross-section names a street that is not defined or belongs to an orifice
            or weir, or an inlet usage names a link that is not a conduit, an inlet or
            capture node that is not defined, or a conduit whose shape cannot hold its
            inlet, or a CUSTOM inlet lacks a DIVERSION or RATING curve.

        """
        self._check_names()
        self._check_parents()
        self._check_inlets()
        filepath = prepare_output_file(filepath, what="INP file")

        # Rendered in memory first, so an error leaves an existing file as it was.
        f = StringIO()
        self._write_title(f)
        self._write_options(f)
        self._write_evaporation(f)
        self._write_raingages(f)
        self._write_subcatchments(f)
        self._write_subareas(f)
        self._write_infiltration(f)
        self._write_junctions(f)
        self._write_outfalls(f)
        self._write_storage(f)
        self._write_conduits(f)
        self._write_pumps(f)
        self._write_orifices(f)
        self._write_weirs(f)
        self._write_outlets(f)
        self._write_xsections(f)
        self._write_transects(f)
        self._write_streets(f)
        self._write_inlets(f)
        self._write_inlet_usage(f)
        self._write_losses(f)
        self._write_inflows(f)
        self._write_dwf(f)
        self._write_curves(f)
        self._write_timeseries(f)
        self._write_patterns(f)
        self._write_pollutants(f)
        self._write_landuses(f)
        self._write_coverages(f)
        self._write_loadings(f)
        self._write_buildup(f)
        self._write_washoff(f)
        self._write_aquifers(f)
        self._write_groundwater(f)
        self._write_controls(f)
        self._write_extra_sections(f)
        self._write_tags(f)
        self._write_map(f)
        self._write_coordinates(f)
        self._write_vertices(f)
        self._write_polygons(f)
        # Last, as SWMM's own files have it: SWMM checks a transect when the next
        # section starts, so [TRANSECTS] must not end the file.
        self._write_report(f)
        filepath.write_text(f.getvalue(), encoding="utf-8")
        return filepath
