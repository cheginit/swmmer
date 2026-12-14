# Changelog

All notable changes to this project will be documented in this file. The format is based
on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.3.0] - 2026-12-14

### Added

- Export results as a long-format Arrow table with `to_arrow`, which polars, pandas, and
    DuckDB read by @cheginit
- Return the bundled solver's version with `solver_version` by @cheginit
- Report the bundled solver's version with SWMMer's as build metadata, such as
    `5.2.4+swmmer.0.3.0` by @cheginit
- Read and write one [DWF] row per node and constituent (**breaking**) by @cheginit
- Read and write one [INFLOWS] row per node and constituent (**breaking**) by @cheginit
- Read potential evaporation from SWMM 5.2 result files by @cheginit
- Read an INP file into SWMMInputGenerator by @cheginit
- Read continuity errors, summary tables, and warnings from SWMM reports by @cheginit
- Read pollutant results by pollutant name by @cheginit
- Write [TRANSECTS] for IRREGULAR cross-sections by @cheginit
- Write SWMM sections the generator does not model from text by @cheginit

### Changed

- Build the bundled engine from the
    [cheginit fork](https://github.com/cheginit/Stormwater-Management-Model) of pyswmm's
    SWMM 5.2.4 engine, whose fixes below change results for models that use those
    features by @cheginit
- Raise RuntimeError for a hyetograph that loses depth by @cheginit
- Ship the wheel smoketest and its Example 1 model in the sdist, so a package built from
    the sdist can run Example 1 by @cheginit

### Removed

- `SWMMResults.to_pandas` and `to_xarray`, and the `pandas` and `xarray` extras, for
    `to_arrow` and the `arrow` extra (**breaking**) by @cheginit

### Fixed

- Take the engine's full hydraulic radius of steel and structural plate arch pipes from
    published tables, and compute a custom arch's from its shape, which had run 16% high
    to 4% low by @cheginit in
    [cheginit/Stormwater-Management-Model#8](https://github.com/cheginit/Stormwater-Management-Model/pull/8)
- Run only the bundled solver from the `runswmm` command, which on Windows could find
    its own launcher on `PATH` and start itself again
- Start engine snow melt values at zero, which gave NaN runoff for a zero-area snow
    surface in some Linux runs by @cheginit in
    [cheginit/Stormwater-Management-Model#4](https://github.com/cheginit/Stormwater-Management-Model/pull/4)
- Route engine flow in models with nodes but no links, and let surcharged storage whose
    links give no head response, such as a flat outlet rating, drain by @cheginit in
    [cheginit/Stormwater-Management-Model#4](https://github.com/cheginit/Stormwater-Management-Model/pull/4)
- Keep the engine's input directory within its buffer, so a relative input path no
    longer aborts a fortified Linux build by @cheginit in
    [cheginit/Stormwater-Management-Model#4](https://github.com/cheginit/Stormwater-Management-Model/pull/4)
- Fix engine MASS external inflows from `[INFLOWS]`, which were 28.317 times too small
    by @cheginit in
    [cheginit/Stormwater-Management-Model#3](https://github.com/cheginit/Stormwater-Management-Model/pull/3)
- Fix engine routing of adverse conduits, weir dividers in flow units other than CFS and
    CMS, tidal outfalls, overflow at flood onset, EXTRAN outlets draining surcharged
    storage, and the variable step of full SLOT conduits, and keep the last second of a
    run by @cheginit in
    [cheginit/Stormwater-Management-Model#2](https://github.com/cheginit/Stormwater-Management-Model/pull/2)
- Fix engine storage volume below a curve's first depth and above a one-entry curve,
    exfiltration bank area above the peak depth, and conduit seepage per barrel by
    @cheginit in
    [cheginit/Stormwater-Management-Model#2](https://github.com/cheginit/Stormwater-Management-Model/pull/2)
- Fix engine full-section geometry of RECT_ROUND bottoms and force mains, and the slope
    factor of mitered culvert inlets by @cheginit in
    [cheginit/Stormwater-Management-Model#2](https://github.com/cheginit/Stormwater-Management-Model/pull/2)
- Fix engine CN recovery while water ponds, pollutant mass in ponded water that dries
    out or evaporates, and system runoff of chained subcatchments by @cheginit in
    [cheginit/Stormwater-Management-Model#2](https://github.com/cheginit/Stormwater-Management-Model/pull/2)
- Skip outfalls and show object 0 in the engine report's stability tables by @cheginit
    in
    [cheginit/Stormwater-Management-Model#2](https://github.com/cheginit/Stormwater-Management-Model/pull/2)
- Fix engine exfiltration areas of analytical and paraboloid storage and the area past a
    shrinking storage curve's last point by @cheginit in
    [cheginit/Stormwater-Management-Model#1](https://github.com/cheginit/Stormwater-Management-Model/pull/1)
- Read every engine transect when [TRANSECTS] ends the file, is split, or is followed by
    an empty one, and keep the channel roughness for a later NC line of zeros by
    @cheginit in
    [cheginit/Stormwater-Management-Model#1](https://github.com/cheginit/Stormwater-Management-Model/pull/1)
- Draw standard arch and ellipse sizes at their heights in profiles by @cheginit
- Accept storm durations that are not whole hours by @cheginit
- Read volume balance errors and run-together numbers in SWMM reports by @cheginit
- Keep a regulator's flap gate when its losses row leaves it out by @cheginit
- Refuse rain units on a timeseries rain gage by @cheginit
- Nest NRCS storms shorter than a day in the 24-hour curve (**breaking**) by @cheginit
- Refuse rain file times that have seconds by @cheginit
- Run from_rain_data a day past the end of the rain (**breaking**) by @cheginit
- Require conduit length and groundwater surface elevation by @cheginit
- Require the outlet coefficient (**breaking**) by @cheginit
- Require a cross-section for every conduit, orifice, and weir (**breaking**) by
    @cheginit
- Name the storage SurDepth column surcharge_depth (**breaking**) by @cheginit
- Require storage depth and area (**breaking**) by @cheginit
- Require subcatchment area, imperviousness, width, and slope (**breaking**) by
    @cheginit
- Default NRCS design storms to Type II (**breaking**) by @cheginit
- Default rain gage format to INTENSITY (**breaking**) by @cheginit
- Default weir and orifice flap gates to NO, as SWMM does (**breaking**) by @cheginit
- Draw each profile pipe at its end inverts by @cheginit
- Color every node type on the one scale of the node colorbar by @cheginit
- Drop inline comments and keep repeated sections in read_inp by @cheginit
- Accept NORMAL_FLOW_LIMITED NONE, which SWMM 5.2 reads by @cheginit
- Convert the default storage coefficient by its exponent in US models by @cheginit
- Write the rain file path from raingage_props as an absolute path (**breaking**) by
    @cheginit
- Keep cached result names and times safe from a caller's changes by @cheginit
- Serialize libswmm-output calls on one SWMMResults by @cheginit
- Split REPORT element lists into lines SWMM reads whole by @cheginit
- Raise for an outfall with both a tide gate and a route-to subcatchment by @cheginit
- Write a pollutant inflow without a type as a concentration by @cheginit
- Default conduit offsets to 0, as SWMM does (**breaking**) by @cheginit
- Raise for a None, NaN, or infinite value in an INP row by @cheginit
- Write [REPORT] last so a transect never ends the file by @cheginit in
    [#9](https://github.com/cheginit/swmmer/pull/9)
- Read hyphenated timeseries dates and options in any case by @cheginit
- Refuse INP files the generator would write back differently by @cheginit
- Read omitted flap gates and a lone storage seepage value as SWMM does by @cheginit
- Keep blank report cells in their columns and skip closing notes by @cheginit
- Update the SWMM engine for storage depths under SI flow units by @cheginit in
    [#8](https://github.com/cheginit/swmmer/pull/8)
- Read INP geometry names the way the results reader does by @cheginit in
    [#5](https://github.com/cheginit/swmmer/pull/5)
- Write MIN_SLOPE in percent so the default floor is 0.001 m/m (**breaking**) by
    @cheginit
- Read element names that are not UTF-8 by @cheginit
- Write INP numbers with ten significant digits by @cheginit in
    [#4](https://github.com/cheginit/swmmer/pull/4)

## [0.2.0] - 2026-12-01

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

### merge

- PR #2 from cheginit/fix/fable-review by @cheginit in
    [#2](https://github.com/cheginit/swmmer/pull/2)

## [0.1.2] - 2026-07-10

### Added

- **run**: Add an optional progress bar to run_swmm

### merge

- PR #1 from cheginit/feat/progressbar-and-macos-openmp by @cheginit in
    [#1](https://github.com/cheginit/swmmer/pull/1)

### New Contributors

- @cheginit made their first contribution in
    [#1](https://github.com/cheginit/swmmer/pull/1)

## [0.1.1] - 2026-07-02

### Fixed

- Re-sign macOS wheel dylibs after delocate

## [0.1.0] - 2026-07-02

### Added

- Numpy-only toolkit for SWMM file and engine I/O

### Changed

- Move smoketest into tests, harden wheel build

### New Contributors

- @ made their first contribution

[0.1.1]: https://github.com/cheginit/swmmer/compare/v0.1.0...v0.1.1
[0.1.2]: https://github.com/cheginit/swmmer/compare/v0.1.1...v0.1.2
[0.2.0]: https://github.com/cheginit/swmmer/compare/v0.1.2...v0.2.0
[0.3.0]: https://github.com/cheginit/swmmer/compare/v0.2.0...v0.3.0
