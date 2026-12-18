# SWMMer: lightweight SWMM I/O and solver runner

A `numpy`-only toolkit for EPA SWMM file and solver I/O.

SWMMer builds a SWMM `.inp`, runs the SWMM solver that ships inside the wheel, and reads
the binary `.out` results through the EPA `libswmm-output` C library with `ctypes`.

The bundled SWMM solver is a fork of
[Open Water Analytics' SWMM](https://github.com/pyswmm/Stormwater-Management-Model) with
additional fixes; the [SWMM solver fixes](https://cheginit.github.io/swmmer/solver/)
page lists them.

## Capabilities

- **Write input files.** `SWMMInputGenerator`, together with typed element defaults
    (junctions, conduits, subcatchments, storage, transects, streets, inlets, and more),
    assembles a valid `.inp`. Sections it does not model, such as LID controls or
    hot-start files, go in `extra_sections` as text.
- **Read input files.** `SWMMInputGenerator.from_inp` reads an existing `.inp` into a
    generator, so a model can be edited and written back.
- **Build design storms.** `build_nrcs_hyetograph` distributes a total depth into an
    NRCS (SCS) Type II or Type III hyetograph, and `write_rain_dat` writes the SWMM rain
    file.
- **Run the SWMM solver.** `run_swmm` runs the bundled `runswmm` executable, which is
    also installed as a `runswmm` command.
- **Read results.** `SWMMResults` reads the binary `.out` and returns NumPy arrays by
    element name and attribute (`NodeAttr`, `LinkAttr`, `SubcatchAttr`, `SystemAttr`, or
    a pollutant name). `to_arrow` returns a long-format Arrow table that polars, pandas,
    and DuckDB read, and `read_report` reads the continuity errors, summary tables, and
    warnings of the `.rpt`.
- **Plot.** `swmmer.plot` draws the network map and a longitudinal profile with
    `matplotlib`, and can color elements by any result (peak flow, flooding, and so on).

## Installation

```console
pip install swmmer
```

The SWMM solver (`runswmm` and `libswmm-output`) is compiled from source and bundled
inside the wheel, so `pip install swmmer` is self-contained on Linux, macOS, and
Windows.

Optional extras:

```console
pip install "swmmer[plot]"   # matplotlib, for swmmer.plot
pip install "swmmer[arrow]"  # pyarrow, for SWMMResults.to_arrow()
pip install "swmmer[tqdm]"   # tqdm, for run_swmm(progress_bar=True)
```

## Usage

Build a design storm and write it as a SWMM rain file:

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

Model dual drainage with SWMM 5.2 streets and inlets: a conduit with a STREET
cross-section carries the surface flow, and its inlet sends what it captures to a node
of the pipe network. The report's `Street Flow Summary` gives each inlet's capture:

```python
model.streets["Road"] = {
    "CrownWidth": 6.0,
    "CurbHeight": 0.15,
    "CrossSlope": 2.0,
    "Roughness": 0.016,
}
model.xsections["ST1"] = {"Shape": "STREET", "Geom1": "Road"}  # ST1 is a conduit
model.inlets["Grate"] = {"InletType": "GRATE", "Length": 0.6, "Width": 0.6, "GrateType": "P_BAR-50"}
model.inlet_usage["ST1"] = {"Inlet": "Grate", "CaptureNode": "MH1", "NumInlets": 2}

rpt, _ = run_swmm(model.generate("model_inlets.inp"))
streets = read_report(rpt).tables["Street Flow Summary"]
dict(zip(streets.names, streets.column(6)))  # conduit -> peak flow capture, percent
```

Plot the network (requires the `plot` extra):

```python
import swmmer

fig, ax = swmmer.plot.plot_network("model.inp", labels=True)
```

The EPA SWMM Example 1 network and its system response, both produced with SWMMer:

![SWMMer network map of EPA SWMM Example 1](https://raw.githubusercontent.com/cheginit/swmmer/main/docs/examples/images/network.png)

![system hyetograph and hydrograph for EPA SWMM Example 1](https://raw.githubusercontent.com/cheginit/swmmer/main/docs/examples/images/system_response.png)

The [example notebooks](https://cheginit.github.io/swmmer/examples/) cover the full
workflow: running and plotting a model, building one for a design storm, comparing
scenarios, and tracking water quality.

## Contributing

Contributions are welcome. See
[CONTRIBUTING.md](https://github.com/cheginit/swmmer/blob/main/CONTRIBUTING.md) for the
development setup and conventions.

## License

BSD 3-Clause License. See
[LICENSE](https://github.com/cheginit/swmmer/blob/main/LICENSE) for details.
