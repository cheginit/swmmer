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
# # swmmer: run a model, plot it, analyze it
#
# An end-to-end tour of `swmmer` on the official **EPA SWMM Example 1** (a small urban
# catchment with 8 subcatchments draining a 13-node pipe network to one
# outfall). We:
#
# 1. draw the network straight from the `.inp`,
# 2. run the bundled SWMM solver,
# 3. read the binary `.out` results as NumPy arrays,
# 4. plot hyetograph/hydrographs and a pipe long-profile,
# 5. do a bit of analysis and overlay the results back on the map.
#
# Plotting uses `swmmer.plot` (matplotlib only, `pip install swmmer[plot]`).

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
# `swmmer.plot.read_inp` parses the geometry (coordinates, conduits, polygons)
# and `plot_network` draws subcatchments, pipes and nodes.

# %%
data = swmmer.plot.read_inp(INP)
print(f"{len(data.subcatchments)} subcatchments, {len(data.nodes)} nodes, {len(data.links)} links")

fig, _ = swmmer.plot.plot_network(data, labels=True, title="EPA SWMM Example 1")

# %% [markdown]
# ## 2. Run the model
#
# `run_swmm` invokes the bundled `runswmm` solver and returns the report and
# binary-output paths. We write outputs to a temp dir to keep the repo clean.

# %%
work = Path(tempfile.mkdtemp())
rpt, out = run_swmm(INP, rpt=work / "example1.rpt", out=work / "example1.out", progress_bar=True)
print("report:", rpt.name, "| output:", out.name)

# %% [markdown]
# ## 3. Read results
#
# `SWMMResults` reads the `.out` via the EPA C library. Series come back as
# NumPy arrays aligned to `times_hours`.

# %%
res = SWMMResults(out)
t = res.times_hours
print(f"{len(t)} report steps over {t[-1]:.1f} h")
print("nodes:", res.node_names[:5], "…")
print("links:", res.link_names[:5], "…")

# %% [markdown]
# ## 4a. System hyetograph + hydrograph
#
# System-wide series (`SystemAttr`): rainfall on top (as a hyetograph), total
# outfall discharge and total flooding below.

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
# Any node/link/subcatchment series by name. Here: runoff from the largest
# subcatchment and flow in the busiest conduit (picked by peak).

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
# `plot_profile` walks the pipe network downstream from a headwater to the
# outfall and draws the invert / crown / ground long-section.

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
# Peak flow per conduit, and the flood volume of each node from the report, which
# the solver sums over every routing step; the reporting-step series above would
# miss a short flood. `to_arrow` gives a long table of time, element, and attributes
# that polars, pandas, or DuckDB read (`swmmer[arrow]`); polars summarizes it here.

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
# Color the pipes by peak flow and the nodes by peak flooding, the same map
# from step 1, now telling us *where* the system is stressed.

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

# %% [markdown]
# That's the whole loop: build/read a model, run the solver, and turn the
# binary output into plots and numbers, with NumPy as the only hard dependency.

# %%
res.close()
