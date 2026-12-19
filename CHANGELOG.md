# What's New

The changes in each release, by kind. towncrier builds each release's section from the
news fragments that pull requests add to `changes/`. This project follows
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

<!-- towncrier release notes start -->

## v0.4.0 (2026-12-19)

This release reads and writes SWMM 5.2 streets and inlets: `[STREETS]`, STREET
cross-sections, `[INLETS]`, and `[INLET_USAGE]`, which `from_inp` no longer keeps in
`extra_sections`. The bundled engine moves to the cheginit fork's commit `287c784`,
whose fixes 33 to 45 change results for grate inlets, outfalls that draw flow back in,
pollutant routing at nodes with lateral withdrawals or MASS inflows, and hot start files
of models with two or more pollutants and a land use; the
[SWMM solver fixes](https://cheginit.github.io/swmmer/solver/) page lists each with the
models it affects. Hot start files that such models saved with SWMMer 0.3.0 or earlier
need to be saved again.

### New Features

- `SWMMInputGenerator` reads and writes `[INLETS]` and `[INLET_USAGE]`, through
    `inlets`, `inlet_usage`, `InletDefaults`, and `InletUsageDefaults`, for every inlet
    type: GRATE, CURB, COMBINATION, SLOTTED, DROP_GRATE, DROP_CURB, and CUSTOM. It
    checks that each usage row names a conduit, an inlet, and a capture node, and
    refuses an inlet whose conduit shape cannot hold it, which SWMM drops with WARNING
    12, and values SWMM does not read ([#33](https://github.com/cheginit/swmmer/pull/33)).
- `SWMMInputGenerator` reads and writes SWMM 5.2 streets: the `[STREETS]` section,
    through `streets` and `StreetDefaults`, and STREET cross-sections, whose Geom1 names
    a street. It refuses a STREET cross-section on an orifice or weir or one naming an
    undefined street, and street values SWMM would refuse or ignore
    ([#33](https://github.com/cheginit/swmmer/pull/33)).

### Breaking Changes

- `SWMMInputGenerator.from_inp` reads `[STREETS]`, `[INLETS]`, and `[INLET_USAGE]` into
    `streets`, `inlets`, and `inlet_usage`, where it kept them as text in
    `extra_sections`, and the generator raises `ValueError` when `extra_sections` names
    one of these sections. Move such text into the new attributes
    ([#33](https://github.com/cheginit/swmmer/pull/33)).

### Bug Fixes

- Flow an outfall draws back in carries the outfall's CONCEN inflow, or its current
    concentration for a pollutant without one, and its pollutant mass is booked as
    external inflow. The routing interface file written by `SAVE OUTFLOWS` holds that
    backflow as negative discharge
    ([cheginit/Stormwater-Management-Model#10](https://github.com/cheginit/Stormwater-Management-Model/pull/10))
    ([#32](https://github.com/cheginit/swmmer/pull/32)).
- The engine matches grate types exactly, so a `P_BAR-50x100` grate takes its own
    splash-over curve where it took `P_BAR-50`'s, and a grate type followed by extra
    characters stops with ERROR 205. An unknown placement keyword in `[INLET_USAGE]`
    stops with ERROR 205 without reading past the engine's keyword list
    ([cheginit/Stormwater-Management-Model#9](https://github.com/cheginit/Stormwater-Management-Model/pull/9))
    ([#32](https://github.com/cheginit/swmmer/pull/32)).
- Engine outfalls report the flow that leaves the system. Under dynamic wave, an outfall
    that also loses flow laterally, such as the node at the end of a street whose inlet
    captures flow, discharges its net flow. Flow an outfall draws back into the network
    counts as neither discharge nor inflow, also on steps that `SKIP_STEADY_STATE`
    skips; the node total inflow in the binary output still shows its magnitude
    ([cheginit/Stormwater-Management-Model#9](https://github.com/cheginit/Stormwater-Management-Model/pull/9))
    ([#32](https://github.com/cheginit/swmmer/pull/32)).
- Under kinematic wave, an engine outfall that loses more flow laterally than it
    receives no longer reports negative discharge in the outfall loading summary and
    node inflow totals; the binary output is unchanged
    ([cheginit/Stormwater-Management-Model#16](https://github.com/cheginit/Stormwater-Management-Model/pull/16))
    ([#37](https://github.com/cheginit/swmmer/pull/37)).
- A MASS inflow into an engine outfall with no inflow of its own is held until the
    outfall's next discharge, and a hot start file carries held mass in an optional
    `SWMM5-HELDMASS` block at its end, which EPA's reader ignores. At any other node
    with no water, the engine leaves the mass out of its totals and writes
    `WARNING 13: pollutant mass inflow not counted while no water flows to Node <ID>`
    ([cheginit/Stormwater-Management-Model#15](https://github.com/cheginit/Stormwater-Management-Model/pull/15))
    ([#37](https://github.com/cheginit/swmmer/pull/37)).
- A MASS inflow into an engine node that holds water but has no inflow mixes into that
    water, where the engine dropped it
    ([cheginit/Stormwater-Management-Model#14](https://github.com/cheginit/Stormwater-Management-Model/pull/14))
    ([#37](https://github.com/cheginit/swmmer/pull/37)).
- Engine hot start files of models with two or more pollutants and a land use hold one
    buildup value per pollutant, so their node and link states read back correctly. Such
    files saved by SWMMer 0.3.0 or earlier are still misread and need to be saved again
    ([cheginit/Stormwater-Management-Model#18](https://github.com/cheginit/Stormwater-Management-Model/pull/18))
    ([#37](https://github.com/cheginit/swmmer/pull/37)).
- The engine routes a node's water quality on its inflow before lateral withdrawals,
    which leave at the node's concentration. Concentrations and quality continuity
    change for models with negative lateral flows and for dynamic wave inlets whose
    bypass node takes other inflow: a kinematic wave junction losing half its flow at
    100 mg/L read 200 mg/L
    ([cheginit/Stormwater-Management-Model#12](https://github.com/cheginit/Stormwater-Management-Model/pull/12))
    ([#37](https://github.com/cheginit/swmmer/pull/37)).
- The engine stops with `ERROR 211: invalid number` on `nan`, `inf`, or an overflowing
    number such as `1e400` in an input file's numeric fields other than
    `START_DRY_DAYS`, where it ran to `nan` results
    ([cheginit/Stormwater-Management-Model#17](https://github.com/cheginit/Stormwater-Management-Model/pull/17))
    ([#37](https://github.com/cheginit/swmmer/pull/37)).

### Documentation

- The solver page lists more known engine issues, and the inlet row builders note two
    limits of their checks ([#36](https://github.com/cheginit/swmmer/pull/36)).

### Internal Changes

- The changelog is built from news fragments with towncrier, and the website shows it as
    What's New ([#31](https://github.com/cheginit/swmmer/pull/31)).

## v0.3.0 (2026-12-14)

This release adds `SWMMInputGenerator.from_inp`, which reads an INP file into a
generator, and `read_report`, which reads a SWMM report. `SWMMResults.to_arrow` exports
results as one long-format Arrow table and replaces `to_pandas` and `to_xarray`. The
bundled engine is now built from the cheginit fork of pyswmm's SWMM 5.2.4, whose fixes
change results for models that use the features they touch. Several values SWMM needs
are now required, and several defaults now match SWMM's; Breaking Changes lists them.

### New Features

- `SWMMInputGenerator.from_inp` reads an INP file into a generator. It refuses a file
    the generator would write back differently.
- `read_report` reads continuity errors, summary tables, and warnings from SWMM reports,
    including volume balance errors, run-together numbers, and blank cells, and skips
    closing notes.
- `SWMMResults.to_arrow` exports results as a long-format Arrow table, which polars,
    pandas, and DuckDB read. It comes with the `arrow` extra.
- `solver_version` returns the bundled solver's version with SWMMer's as build metadata,
    such as `5.2.4+swmmer.0.3.0`.
- `SWMMResults` reads potential evaporation from SWMM 5.2 result files.
- Pollutant results are read by pollutant name.
- The generator writes [TRANSECTS] for IRREGULAR cross-sections.
- `SWMMInputGenerator.extra_sections` writes SWMM sections the generator does not model
    from their text.

### Breaking Changes

- [DWF] and [INFLOWS] are read and written as one row per node and constituent.
- `SWMMResults.to_pandas` and `to_xarray`, and the `pandas` and `xarray` extras, are
    removed. Use `to_arrow` and the `arrow` extra.
- These values are required: subcatchment area, imperviousness, width, and slope;
    storage depth and area; the outlet coefficient; and a cross-section for every
    conduit, orifice, and weir.
- Conduit offsets default to 0 and weir and orifice flap gates to NO, as SWMM does.
- Rain gages default to the INTENSITY format, and NRCS design storms to Type II.
- The storage SurDepth column is named `surcharge_depth`.
- NRCS storms shorter than a day are nested in the 24-hour curve.
- `SWMMOptions.from_rain_data` runs the model a day past the end of the rain.
- `Hyetograph.raingage_props` writes the rain file path as an absolute path.
- MIN_SLOPE is written in percent, so the default floor is 0.001 m/m.

### Bug Fixes

- The bundled engine is built from the
    [cheginit fork](https://github.com/cheginit/Stormwater-Management-Model) of pyswmm's
    SWMM 5.2.4 engine. Its fixes below change results for models that use those
    features.
- The engine takes the full hydraulic radius of steel and structural plate arch pipes
    from published tables and computes a custom arch's from its shape. It had run 16%
    high to 4% low
    ([cheginit/Stormwater-Management-Model#8](https://github.com/cheginit/Stormwater-Management-Model/pull/8)).
- Engine snow melt values start at zero. They gave NaN runoff for a zero-area snow
    surface in some Linux runs
    ([cheginit/Stormwater-Management-Model#4](https://github.com/cheginit/Stormwater-Management-Model/pull/4)).
- The engine routes flow in models with nodes but no links, and surcharged storage whose
    links give no head response, such as a flat outlet rating, drains
    ([cheginit/Stormwater-Management-Model#4](https://github.com/cheginit/Stormwater-Management-Model/pull/4)).
- The engine keeps its input directory within its buffer, so a relative input path no
    longer aborts a fortified Linux build
    ([cheginit/Stormwater-Management-Model#4](https://github.com/cheginit/Stormwater-Management-Model/pull/4)).
- Engine MASS external inflows from [INFLOWS] were 28.317 times too small and are fixed
    ([cheginit/Stormwater-Management-Model#3](https://github.com/cheginit/Stormwater-Management-Model/pull/3)).
- Engine routing is fixed for adverse conduits, weir dividers in flow units other than
    CFS and CMS, tidal outfalls, overflow at flood onset, EXTRAN outlets draining
    surcharged storage, and the variable step of full SLOT conduits, and a run keeps its
    last second
    ([cheginit/Stormwater-Management-Model#2](https://github.com/cheginit/Stormwater-Management-Model/pull/2)).
- Engine storage volume is fixed below a curve's first depth and above a one-entry
    curve, as are exfiltration bank area above the peak depth and conduit seepage per
    barrel
    ([cheginit/Stormwater-Management-Model#2](https://github.com/cheginit/Stormwater-Management-Model/pull/2)).
- Engine full-section geometry of RECT_ROUND bottoms and force mains, and the slope
    factor of mitered culvert inlets, are fixed
    ([cheginit/Stormwater-Management-Model#2](https://github.com/cheginit/Stormwater-Management-Model/pull/2)).
- Engine CN recovery while water ponds, pollutant mass in ponded water that dries out or
    evaporates, and system runoff of chained subcatchments are fixed
    ([cheginit/Stormwater-Management-Model#2](https://github.com/cheginit/Stormwater-Management-Model/pull/2)).
- The engine report's stability tables skip outfalls and show object 0
    ([cheginit/Stormwater-Management-Model#2](https://github.com/cheginit/Stormwater-Management-Model/pull/2)).
- Engine exfiltration areas of analytical and paraboloid storage, and the area past a
    shrinking storage curve's last point, are fixed
    ([cheginit/Stormwater-Management-Model#1](https://github.com/cheginit/Stormwater-Management-Model/pull/1)).
- The engine reads every transect when [TRANSECTS] ends the file, is split, or is
    followed by an empty one, and keeps the channel roughness for a later NC line of
    zeros
    ([cheginit/Stormwater-Management-Model#1](https://github.com/cheginit/Stormwater-Management-Model/pull/1)).
- The bundled engine is updated for storage depths under SI flow units
    ([#8](https://github.com/cheginit/swmmer/pull/8)).
- The `runswmm` command runs only the bundled solver. On Windows it could find its own
    launcher on `PATH` and start itself again.
- A hyetograph that loses depth raises `RuntimeError`.
- Profiles draw standard arch and ellipse sizes at their heights, and each pipe at its
    end inverts.
- Every node type is colored on the one scale of the node colorbar.
- Storm durations that are not whole hours are accepted.
- Conduit length and groundwater surface elevation are required.
- A regulator keeps its flap gate when its losses row leaves it out.
- A timeseries rain gage refuses rain units, and a rain file refuses times that have
    seconds.
- An outfall with both a tide gate and a route-to subcatchment raises.
- A None, NaN, or infinite value in an INP row raises.
- A pollutant inflow without a type is written as a concentration.
- The default storage coefficient is converted by its exponent in US models.
- NORMAL_FLOW_LIMITED NONE, which SWMM 5.2 reads, is accepted.
- REPORT element lists are split into lines SWMM reads whole.
- [REPORT] is written last, so a transect never ends the file
    ([#9](https://github.com/cheginit/swmmer/pull/9)).
- INP numbers are written with ten significant digits
    ([#4](https://github.com/cheginit/swmmer/pull/4)).
- `read_inp` drops inline comments and keeps repeated sections.
- Hyphenated timeseries dates and options are read in any case.
- Omitted flap gates and a lone storage seepage value are read as SWMM does.
- INP geometry names are read the way the results reader reads them
    ([#5](https://github.com/cheginit/swmmer/pull/5)).
- Element names that are not UTF-8 are read.
- Cached result names and times are safe from a caller's changes.
- Calls into libswmm-output on one `SWMMResults` are serialized.

### Internal Changes

- The sdist ships the wheel smoketest and its Example 1 model, so a package built from
    the sdist can run Example 1.

## v0.2.0 (2026-12-01)

### Added

- Raise for a subarea, infiltration, or cross-section entry without its element
- Raise for an unknown key in the DWF, curve, timeseries, pattern, tag, and map entries
- Reject element names that are empty or contain whitespace
- Raise TypeError for an override key a row does not read

### Fixed

- Accept padding around a land use or pollutant a water quality entry refers to
- Raise for a cross-section entry of a pump or outlet, which SWMM gives none
- Keep the existing INP when generate fails partway
- Check the land use and pollutant names nested in water quality entries
- Accept iterators for curve and timeseries values
- Raise when a curve or timeseries has value lists of different lengths
- Reject a name only for the separators SWMM splits on
- Accept a row builder's own arguments by keyword
- Keep a pump curve named 0 and use * only when the curve is missing
- Stop the engine child when a progress run is interrupted
- Do not read a transect or street id as a cross-section height
- Match TABULAR and FILE keywords case-insensitively
- Write * for a pump without a curve
- Pick the default weir cross-section by weir type, also for empty entries
- Write * for unset regulator offsets in ELEVATION mode
- Reject a wrong-family attribute in the named series accessors
- Default the rain gage format to VOLUME again
- Refuse an rpt or out path that is the input or the engine
- Never free the output handle twice after a failed open
- Bundle the env libomp with the engine instead of an absolute rpath
- Reject fractional minutes and bad duration labels, keep small rain intensities
- Write numpy booleans as YES/NO and the INP as UTF-8
- Accept SurDepth for storage, require a TABULAR curve name, correct the Green-Ampt doc
- Read INP files with IRREGULAR cross-sections and name nodes missing from a profile
- Take the rain time of day only when the date also comes from the rain
- Give weirs without a cross-section a RECT_OPEN default
- Leave unset conduit offsets to SWMM when link offsets are ELEVATION
- Omit the exponent column of TABULAR outlets
- Write placeholders for the optional groundwater columns
- Default the rain gage to INTENSITY and add Hyetograph.raingage_props
- Format datetime cells in TIMESERIES rows
- Write coordinates, vertices, and polygons with full precision
- Close an unclosed SWMMResults when it is garbage collected
- Reject out-of-range and wrong-family result attributes
- Check the time-axis return codes when opening results
- Do not resolve SWMMer's own launcher as the engine on PATH
- Raise ValueError when SWMMResults is used after close
- Raise when SWMM rejects the model and drop stale run outputs
- Build the engine with Xcode clang on macOS and one build tree per env
- State every default in SI and convert only for US models
- Convert the remaining dimensional defaults and leave MIN_SURFAREA to SWMM
- Write unit-bearing defaults in the model flow units
- Write XSECTIONS rows in link insertion order

## v0.1.2 (2026-07-10)

### Added

- **run**: Add an optional progress bar to run_swmm

## v0.1.1 (2026-07-02)

### Fixed

- Re-sign macOS wheel dylibs after delocate

## v0.1.0 (2026-07-02)

### Added

- Numpy-only toolkit for SWMM file and engine I/O

### Changed

- Move smoketest into tests, harden wheel build
