# Changelog

All notable changes to this project will be documented in this file. The format is based
on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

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
- Do not resolve swmmer's own launcher as the engine on PATH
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
