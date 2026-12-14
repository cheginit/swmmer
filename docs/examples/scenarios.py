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
# # Edit an existing model and compare scenarios
#
# `SWMMInputGenerator.from_inp` reads an existing `.inp` into the same dictionaries
# used to build a model, so a model can be edited in Python and written back. This
# notebook reads **EPA SWMM Example 1**, checks that writing it back changes nothing,
# then compares three what-if scenarios against the baseline.

# %%
from __future__ import annotations

import copy
import tempfile
from pathlib import Path

import matplotlib.pyplot as plt
import polars as pl

import swmmer
from swmmer import NodeAttr, SWMMInputGenerator, SWMMResults, SystemAttr, read_report, run_swmm

INP = Path("data/example1.inp")
work = Path(tempfile.mkdtemp())
print(f"swmmer {swmmer.__version__}, SWMM solver {swmmer.solver_version()}")

# %% [markdown]
# ## 1. Read the model
#
# Each section becomes a dictionary keyed by element name, with the section's
# column names as keys. Sections the generator does not model stay as text in
# `extra_sections` and are written back unchanged.

# %%
base = SWMMInputGenerator.from_inp(INP)
print(
    f"{len(base.subcatchments)} subcatchments, {len(base.junctions)} junctions,"
    f" {len(base.conduits)} conduits, pollutants {list(base.pollutants)}"
)
print("conduit 1:", base.conduits["1"])
print("its cross-section:", base.xsections["1"])
print("kept as text:", list(base.extra_sections))

# %% [markdown]
# ## 2. Writing it back changes nothing
#
# Running the original file and the one the generator writes gives the same binary
# output, byte for byte.

# %%
_, original_out = run_swmm(INP, rpt=work / "original.rpt", out=work / "original.out")
_, rewritten_out = run_swmm(base.generate(work / "baseline.inp"))
print("identical results:", original_out.read_bytes() == rewritten_out.read_bytes())

# %% [markdown]
# ## 3. Scenarios
#
# Each scenario is a deep copy of the baseline with one change:
#
# - **aged pipes**: Manning's n of every conduit up by 30%;
# - **upsized pipe**: the conduit that runs at capacity longest, from the report's
#   Conduit Surcharge Summary, 0.5 ft wider;
# - **more development**: imperviousness of every subcatchment up by 20 points.

# %%
surcharge = read_report(work / "original.rpt").tables["Conduit Surcharge Summary"]
limited = dict(zip(surcharge.names, surcharge.column(4), strict=True))
bottleneck = max(limited, key=limited.__getitem__)
print(f"conduit {bottleneck} is capacity limited for {limited[bottleneck]:.2f} h")

aged = copy.deepcopy(base)
for conduit in aged.conduits.values():
    conduit["Roughness"] *= 1.3

upsized = copy.deepcopy(base)
upsized.xsections[bottleneck]["Geom1"] += 0.5

developed = copy.deepcopy(base)
for sub in developed.subcatchments.values():
    sub["PercImperv"] = min(100.0, sub["PercImperv"] + 20)

scenarios = {
    "baseline": base,
    "aged pipes": aged,
    "upsized pipe": upsized,
    "more development": developed,
}
runs = {
    name: run_swmm(model.generate(work / f"{name.replace(' ', '_')}.inp"))
    for name, model in scenarios.items()
}

# %% [markdown]
# ## 4. Compare
#
# The table lists each scenario's peak outfall flow, from the binary output, and its
# total flood volume and continuity errors, from its report.

# %%
rows = {}
hydrographs = {}
for name, (rpt, out) in runs.items():
    report = read_report(rpt)
    floods = report.tables.get("Node Flooding Summary")
    with SWMMResults(out) as res:
        t, flow = res.times_hours, res.system_series(SystemAttr.OUTFALL_FLOW)
    hydrographs[name] = (t, flow)
    rows[name] = {
        "peak outfall flow (cfs)": float(flow.max()),
        "flood volume (10^6 gal)": float(floods.column(4).sum()) if floods else 0.0,
        "flooded nodes": len(floods.names) if floods else 0,
        "runoff continuity (%)": report.continuity["runoff_quantity"],
        "routing continuity (%)": report.continuity["flow_routing"],
    }

summary = pl.DataFrame([{"scenario": name, **row} for name, row in rows.items()])
summary.with_columns(pl.col(pl.Float64).round(3))

# %%
fig, ax = plt.subplots(figsize=(11, 4))
for name, (t, flow) in hydrographs.items():
    ax.plot(t, flow, lw=2 if name == "baseline" else 1.3, label=name)
ax.set_xlabel("time (hours)")
ax.set_ylabel("outfall flow (cfs)")
ax.set_title("Example 1: outfall hydrographs by scenario", fontweight="bold")
ax.legend()
ax.grid(visible=True, alpha=0.3)

# %% [markdown]
# ## 5. Where the change shows up
#
# `to_arrow` returns the series of one element type as one long table
# (`swmmer[arrow]`), and polars takes each node's peak depth from it. The rise in peak
# node depth from the baseline to the developed scenario shows which nodes the extra
# runoff reaches.

# %%
peak = {}
for name in ("baseline", "more development"):
    with SWMMResults(runs[name][1]) as res:
        nodes = pl.DataFrame(res.to_arrow("node", attrs=[NodeAttr.DEPTH]))
    peak[name] = nodes.group_by(pl.col("node").cast(pl.String)).agg(pl.col("DEPTH").max())
change = peak["baseline"].join(peak["more development"], on="node", suffix="_developed")
change.select("node", (pl.col("DEPTH_developed") - pl.col("DEPTH")).round(3).alias("rise")).sort(
    "rise", descending=True
).head(5)

# %% [markdown]
# More development raises the outfall peak and floods the most volume. Rougher
# pipes lower the outfall peak, but only because more water floods upstream, at
# two nodes. Widening the bottleneck removes the flooding, and the water that
# flooded before now reaches the outfall, so its peak rises. The continuity errors
# stay below 1% in every scenario, small next to the differences between scenarios.
