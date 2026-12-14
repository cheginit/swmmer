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
# # Run, plot, and analyze a SWMM model
#
# This notebook runs **EPA SWMM Example 1**, a small urban catchment whose 8
# subcatchments drain a 13-node pipe network to one outfall. It:
#
# 1. draws the network from the `.inp`,
# 2. runs the bundled SWMM solver,
# 3. reads the binary `.out` results as NumPy arrays,
# 4. plots the hyetograph, hydrographs, and a long profile of the pipes,
# 5. summarizes the results and colors the map by them.
#
# The plots need the `plot` extra (`pip install swmmer[plot]`).

# %%
from __future__ import annotations

import tempfile
from pathlib import Path

import matplotlib.pyplot as plt
import polars as pl

import swmmer
from swmmer import (
    LinkAttr,
    NodeAttr,
    SubcatchAttr,
    SWMMResults,
    SystemAttr,
    read_report,
    run_swmm,
)

INP = Path("data/example1.inp")
print(f"swmmer {swmmer.__version__}, SWMM solver {swmmer.solver_version()}")

# %% [markdown]
# ## 1. The network, before running anything
#
# `swmmer.plot.read_inp` parses the geometry (coordinates, conduits, and polygons),
# and `plot_network` draws the subcatchments, pipes, and nodes.

# %%
data = swmmer.plot.read_inp(INP)
print(f"{len(data.subcatchments)} subcatchments, {len(data.nodes)} nodes, {len(data.links)} links")

fig, _ = swmmer.plot.plot_network(data, labels=True, title="EPA SWMM Example 1")

# %% [markdown]
# ## 2. Run the model
#
# `run_swmm` runs the bundled `runswmm` solver and returns the paths of the report and
# the binary output, which go to a temporary folder here.

# %%
work = Path(tempfile.mkdtemp())
rpt, out = run_swmm(INP, rpt=work / "example1.rpt", out=work / "example1.out", progress_bar=True)
print("report:", rpt.name, "| output:", out.name)

# %% [markdown]
# ## 3. Read results
#
# `SWMMResults` reads the `.out` through the EPA C library. Each series is a NumPy
# array aligned with `times_hours`.

# %%
res = SWMMResults(out)
t = res.times_hours
print(f"{len(t)} report steps over {t[-1]:.1f} h")
print("nodes:", res.node_names[:5], "…")
print("links:", res.link_names[:5], "…")

# %% [markdown]
# ## 4a. System hyetograph and hydrograph
#
# The system series (`SystemAttr`) give the rainfall, plotted on top as a hyetograph,
# and the total outfall discharge and total flooding, plotted below.

# %%
rain = res.system_series(SystemAttr.RAINFALL)
outflow = res.system_series(SystemAttr.OUTFALL_FLOW)
flooding = res.system_series(SystemAttr.FLOODING)

fig, (top, bot) = plt.subplots(2, 1, figsize=(11, 6), sharex=True, height_ratios=[1, 2])
top.bar(t, rain, width=t[1] - t[0], color="#3498db")
top.invert_yaxis()
top.set_ylabel("rainfall\n(in/hr)")
top.set_title("Example 1: system response", fontweight="bold")
bot.plot(t, outflow, color="#e74c3c", lw=2, label="outfall flow")
bot.plot(t, flooding, color="#f39c12", lw=2, ls="--", label="flooding")
bot.set_xlabel("time (hours)")
bot.set_ylabel("flow (cfs)")
bot.legend()
bot.grid(visible=True, alpha=0.3)

# %% [markdown]
# ## 4b. Per-element hydrographs
#
# `node_series`, `link_series`, and `subcatchment_series` read one element's series by
# name. The plots show the runoff from the largest subcatchment and the flow in the
# conduit with the highest peak.

# %%
peak_flow = {name: float(res.link_series(name, LinkAttr.FLOW).max()) for name in res.link_names}
busiest = max(peak_flow, key=peak_flow.__getitem__)
big_sub = max(
    res.subcatchment_names, key=lambda s: float(data.subcatchments.get(s, {}).get("area", 0.0))
)

fig, ax = plt.subplots(figsize=(11, 4))
ax.plot(
    t, res.subcatchment_series(big_sub, SubcatchAttr.RUNOFF), label=f"runoff at subcatch {big_sub}"
)
ax.plot(t, res.link_series(busiest, LinkAttr.FLOW), label=f"flow in conduit {busiest}")
ax.set_xlabel("time (hours)")
ax.set_ylabel("flow (cfs)")
ax.set_title("Subcatchment runoff vs. conduit flow", fontweight="bold")
ax.legend()
ax.grid(visible=True, alpha=0.3)

# %% [markdown]
# ## 5. Longitudinal profile
#
# `plot_profile` follows the pipes downstream from a headwater junction to the outfall
# and draws the inverts, crowns, and ground.

# %%
outfall = next(n for n, s in data.nodes.items() if s["node_type"] == "outfall")
downstream = {link["to_node"] for link in data.links.values()}
headwater = next(
    link["from_node"] for link in data.links.values() if link["from_node"] not in downstream
)

fig, _ = swmmer.plot.plot_profile(data, headwater, outfall)

# %% [markdown]
# ## 6. Analysis
#
# The peak flow of each conduit comes from the binary output. The flood volume of each
# node comes from the report, which sums every routing step, so it catches a short flood
# that the reporting-step series above would miss. `to_arrow` gives a long table of
# time, element, and attributes that polars, pandas, or DuckDB read (`swmmer[arrow]`);
# polars summarizes it here.

# %%
floods = read_report(rpt).tables.get("Node Flooding Summary")
flood_vol = dict(zip(floods.names, floods.column(4).tolist(), strict=True)) if floods else {}

print(f"peak system outfall flow : {outflow.max():.2f} cfs")
print(f"busiest conduit          : {busiest} at {peak_flow[busiest]:.2f} cfs")
print(f"flood volume (10^6 gal)  : {flood_vol or 'none'}")

flows = pl.DataFrame(res.to_arrow("link", attrs=[LinkAttr.FLOW]))
flows.group_by("link", maintain_order=True).agg(
    pl.col("FLOW").max().alias("max"), pl.col("FLOW").mean().alias("mean")
).head(5)

# %% [markdown]
# ## 7. Overlay results on the map
#
# The map from step 1, with pipes colored by peak flow and nodes by peak flooding,
# shows where the system is stressed.

# %%
node_peak_flood = {n: float(res.node_series(n, NodeAttr.FLOODING).max()) for n in res.node_names}
fig, _ = swmmer.plot.plot_network(
    data,
    link_values=peak_flow,
    node_values=node_peak_flood,
    show_subcatchments=False,
    cmap="plasma",
    title="Peak conduit flow (lines) & node flooding (points)",
)

# %%
res.close()
