# ---
# jupyter:
#   jupytext:
#     cell_metadata_filter: -all
#     notebook_metadata_filter: kernelspec,jupytext
#     text_representation:
#       extension: .py
#       format_name: percent
#       format_version: '1.3'
#       jupytext_version: 1.19.4
#   kernelspec:
#     display_name: dev
#     language: python
#     name: python3
# ---

# %% [markdown]
# # Build a model and size a pond for a design storm
#
# This notebook builds a small drainage system from scratch, drives it with NRCS
# (SCS) 24-hour design storms, and checks how a detention pond attenuates the peak.
# It uses:
#
# 1. `build_nrcs_hyetograph` and `write_rain_dat` for the design storms,
# 2. `SWMMInputGenerator` and `SWMMOptions` to write the `.inp`,
# 3. `run_swmm`, `SWMMResults`, and `read_report` to run the SWMM solver and read
#    its results,
# 4. `swmmer.plot` for the map and the long profile.

# %%
from __future__ import annotations

import tempfile
from pathlib import Path

import matplotlib.pyplot as plt

import swmmer
from swmmer import (
    Hyetograph,
    NodeAttr,
    SWMMInputGenerator,
    SWMMOptions,
    SWMMResults,
    SystemAttr,
    build_nrcs_hyetograph,
    read_report,
    run_swmm,
    write_rain_dat,
)

work = Path(tempfile.mkdtemp())
print(f"swmmer {swmmer.__version__}, SWMM solver {swmmer.solver_version()}")

# %% [markdown]
# ## 1. Design storms
#
# `build_nrcs_hyetograph` distributes a total depth over 24 hours with the NRCS
# Type II or Type III curve, in 6-minute steps by default. The same 100 mm falls in
# both; Type II packs more of it into the hour around noon.

# %%
storms = {kind: build_nrcs_hyetograph(100.0, storm_type=kind) for kind in ("II", "III")}

fig, ax = plt.subplots(figsize=(10, 3.5))
for kind, hyeto in storms.items():
    hours = [(t - hyeto.times[0]).total_seconds() / 3600 for t in hyeto.times]
    ax.step(hours, hyeto.intensity, where="post", label=f"Type {kind}")
ax.set_xlabel("time (hours)")
ax.set_ylabel(f"intensity ({storms['II'].rain_units.lower()}/hr)")
ax.set_title("100 mm, 24-hour NRCS design storms", fontweight="bold")
ax.legend()
ax.grid(visible=True, alpha=0.3)

# %% [markdown]
# ## 2. The model
#
# Three subcatchments drain to a chain of pipes that ends in a detention pond. A
# 0.3 m bottom orifice empties the pond to the outfall. Elements are dictionaries
# keyed by name; anything left out takes the defaults of the matching
# `*Defaults` class (`swmmer.SubcatchmentDefaults`, `swmmer.ConduitDefaults`, ...).
# The map needs coordinates for the nodes and polygons for the subcatchments.


# %%
def build_model(hyeto: Hyetograph, rain_file: Path) -> SWMMInputGenerator:
    """Build the drainage system driven by one design storm."""
    sub = {"raingage": "RG1", "perc_imperv": 60, "width": 200, "perc_slope": 2}
    return SWMMInputGenerator(
        title="Three subcatchments, three pipes, a detention pond",
        options=SWMMOptions.from_rain_data(
            hyeto.times, flow_units="CMS", flow_routing="DYNWAVE", report_step="00:05:00"
        ),
        raingages={"RG1": hyeto.raingage_props(rain_file)},
        subcatchments={
            "S1": {**sub, "outlet": "J1", "area": 4.0},
            "S2": {**sub, "outlet": "J2", "area": 6.0},
            "S3": {**sub, "outlet": "J3", "area": 5.0},
        },
        junctions={
            "J1": {"invert_elev": 104.0, "max_depth": 3.0},
            "J2": {"invert_elev": 102.5, "max_depth": 3.0},
            "J3": {"invert_elev": 101.0, "max_depth": 3.0},
        },
        storage={
            "SU1": {
                "invert_elev": 98.0,
                "max_depth": 3.0,
                "storage_curve": "FUNCTIONAL",
                "coefficient": 0,
                "exponent": 0,
                "constant": 6000,
            }
        },
        outfalls={"O1": {"invert_elev": 96.0}},
        conduits={
            "C1": {"inlet_node": "J1", "outlet_node": "J2", "length": 250},
            "C2": {"inlet_node": "J2", "outlet_node": "J3", "length": 250},
            "C3": {"inlet_node": "J3", "outlet_node": "SU1", "length": 200},
        },
        orifices={"OR1": {"inlet_node": "SU1", "outlet_node": "O1", "orifice_type": "BOTTOM"}},
        xsections={
            "C1": {"shape": "CIRCULAR", "geom1": 0.6},
            "C2": {"shape": "CIRCULAR", "geom1": 0.8},
            "C3": {"shape": "CIRCULAR", "geom1": 1.0},
            "OR1": {"shape": "CIRCULAR", "geom1": 0.3},
        },
        coordinates={
            "J1": {"x": 0, "y": 300},
            "J2": {"x": 250, "y": 300},
            "J3": {"x": 500, "y": 300},
            "SU1": {"x": 700, "y": 250},
            "O1": {"x": 850, "y": 250},
        },
        polygons={
            "S1": [(-100, 350), (100, 350), (100, 550), (-100, 550)],
            "S2": [(150, 350), (350, 350), (350, 600), (150, 600)],
            "S3": [(400, 350), (600, 350), (600, 575), (400, 575)],
        },
    )


models = {}
for kind, hyeto in storms.items():
    rain = write_rain_dat(hyeto, work / f"type{kind}.dat")
    models[kind] = build_model(hyeto, rain).generate(work / f"type{kind}.inp")

data = swmmer.plot.read_inp(models["II"])
fig, _ = swmmer.plot.plot_network(data, labels=True, title="The drainage system")

# %% [markdown]
# ## 3. Run both storms
#
# `run_swmm` returns the report and binary output paths, and raises if the solver
# reports an error. `read_report` reads the continuity errors from the report.

# %%
runs = {kind: run_swmm(inp) for kind, inp in models.items()}
for kind, (rpt, _) in runs.items():
    report = read_report(rpt)
    print(
        f"Type {kind}: runoff continuity {report.continuity['runoff_quantity']:+.2f}%,"
        f" flow routing continuity {report.continuity['flow_routing']:+.2f}%"
    )

# %% [markdown]
# ## 4. Pond attenuation
#
# The plots compare the pond's total inflow with its outflow through the orifice and
# show the pond depth. The orifice caps the release while the pond stores the
# difference.

# %%
fig, (flow_ax, depth_ax) = plt.subplots(2, 1, figsize=(10, 6), sharex=True)
for kind, (_, out) in runs.items():
    with SWMMResults(out) as res:
        t = res.times_hours
        inflow = res.node_series("SU1", NodeAttr.TOTAL_INFLOW)
        outflow = res.node_series("O1", NodeAttr.TOTAL_INFLOW)
        depth = res.node_series("SU1", NodeAttr.DEPTH)
    flow_ax.plot(t, inflow, label=f"Type {kind} inflow")
    flow_ax.plot(t, outflow, ls="--", label=f"Type {kind} outflow")
    depth_ax.plot(t, depth, label=f"Type {kind}")
    print(
        f"Type {kind}: peak inflow {inflow.max():.2f} m3/s, peak outflow {outflow.max():.2f}"
        f" m3/s ({1 - outflow.max() / inflow.max():.0%} lower), peak depth {depth.max():.2f} m"
    )
flow_ax.set_ylabel("flow (m3/s)")
flow_ax.set_title("Pond inflow and outflow", fontweight="bold")
flow_ax.legend(ncol=2)
flow_ax.grid(visible=True, alpha=0.3)
depth_ax.set_xlabel("time (hours)")
depth_ax.set_ylabel("pond depth (m)")
depth_ax.legend()
depth_ax.grid(visible=True, alpha=0.3)

# %% [markdown]
# ## 5. Long profile
#
# `plot_profile` draws the inverts, crowns, and ground from the headwater junction
# to the pond.

# %%
fig, _ = swmmer.plot.plot_profile(data, "J1", "SU1")

# %% [markdown]
# ## 6. System totals
#
# The system series (`SystemAttr`) give the runoff that reached the network and the
# flow that left it; their volumes are the area under each curve.

# %%
for kind, (_, out) in runs.items():
    with SWMMResults(out) as res:
        dt = (res.times_hours[1] - res.times_hours[0]) * 3600
        runoff = res.system_series(SystemAttr.RUNOFF).sum() * dt
        outfall = res.system_series(SystemAttr.OUTFALL_FLOW).sum() * dt
    print(f"Type {kind}: runoff {runoff:,.0f} m3, outfall volume {outfall:,.0f} m3")
