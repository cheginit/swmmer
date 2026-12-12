# SWMMer: lightweight SWMM I/O and engine runner

A `numpy`-only toolkit for EPA SWMM file and engine I/O.

`swmmer` builds a SWMM `.inp`, runs the EPA SWMM engine (bundled inside the wheel, so no
external dependencies are needed), and reads the binary `.out` results directly through
the EPA `libswmm-output` C library via `ctypes`. `numpy` is the only required
dependency.

The EPA SWMM Example 1 network and its system response, both produced with `swmmer`:

![swmmer network map of EPA SWMM Example 1](https://raw.githubusercontent.com/cheginit/swmmer/main/docs/examples/images/network.png)

![system hyetograph and hydrograph for EPA SWMM Example 1](https://raw.githubusercontent.com/cheginit/swmmer/main/docs/examples/images/system_response.png)

## Capabilities

- **Write input files.** `SWMMInputGenerator`, together with typed element defaults
    (junctions, conduits, subcatchments, storage, transects, and more), assembles a
    valid `.inp`. Sections it does not model, such as LID controls or hot-start files,
    go in `extra_sections` as text.
- **Read input files.** `SWMMInputGenerator.from_inp` reads an existing `.inp` into a
    generator, so a model can be edited and written back.
- **Build design storms.** `build_nrcs_hyetograph` distributes a total depth into an
    NRCS (SCS) Type II or Type III hyetograph, and `write_rain_dat` writes the SWMM rain
    file.
- **Run the engine.** `run_swmm` invokes the bundled `runswmm` executable (also exposed
    as a `runswmm` command line tool). The engine is compiled into the wheel, so there
    is nothing to install separately.
- **Read results.** `SWMMResults` reads the binary `.out` and returns NumPy arrays by
    element name and attribute (`NodeAttr`, `LinkAttr`, `SubcatchAttr`, `SystemAttr`, or
    a pollutant name), with optional `to_pandas` and `to_xarray` converters.
    `read_report` reads the continuity errors, summary tables, and warnings of the
    `.rpt`.
- **Plot.** `swmmer.plot` draws the network map and a longitudinal profile with
    `matplotlib`, and can color elements by any result (peak flow, flooding, and so on).

## Installation

```console
pip install swmmer
```

The SWMM engine (`runswmm` and `libswmm-output`) is compiled from source and bundled
inside the wheel, so `pip install swmmer` is self-contained on Linux, macOS, and
Windows. Its source is the
[cheginit fork](https://github.com/cheginit/Stormwater-Management-Model) of pyswmm's
SWMM 5.2.4 engine, which carries storage, routing, geometry, and mass balance fixes that
no upstream release has yet. Models that use those features can give results that differ
from pyswmm's SWMM 5.2.4; the
[engine changes](https://cheginit.github.io/swmmer/engine/) page lists each fix and what
it changes.

Optional extras:

```console
pip install "swmmer[plot]"           # matplotlib, for swmmer.plot
pip install "swmmer[pandas,xarray]"  # SWMMResults.to_pandas() / to_xarray()
```

## Usage

Build a design storm and write it as a SWMM rain file (pure and offline):

```python
from swmmer import build_nrcs_hyetograph, write_rain_dat

hyeto = build_nrcs_hyetograph(150.0, storm_type="III", duration="24-hr")
write_rain_dat(hyeto, "rain.dat")
raingages = {"RG1": hyeto.raingage_props("rain.dat")}  # matches the written file
```

Run a model and read results by element name:

```python
from swmmer import SWMMResults, SystemAttr, run_swmm

rpt, out = run_swmm("model.inp")
with SWMMResults(out) as res:
    t = res.times_hours
    q = res.system_series(SystemAttr.OUTFALL_FLOW)
```

Check a run's continuity errors and edit an existing model:

```python
from swmmer import SWMMInputGenerator, read_report

report = read_report(rpt)
assert abs(report.continuity["flow_routing"]) < 1.0  # percent

model = SWMMInputGenerator.from_inp("model.inp")
model.conduits["C1"]["Roughness"] = 0.015
model.generate("model_rough.inp")
```

Plot the network (requires the `plot` extra):

```python
import swmmer

fig, ax = swmmer.plot.plot_network("model.inp", labels=True)
```

The example notebook in the [documentation](https://cheginit.github.io/swmmer) walks
through the full workflow: run a model, plot the network, draw hydrographs and a
profile, then analyze the results.

## Contributing

Contributions are welcome. Please see
[CONTRIBUTING.md](https://github.com/cheginit/swmmer/blob/main/CONTRIBUTING.md) for
details.

## License

BSD 3-Clause License. See
[LICENSE](https://github.com/cheginit/swmmer/blob/main/LICENSE) for details.
