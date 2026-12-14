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
# # Track pollutants from washoff, dry weather flow, and a point load
#
# **EPA SWMM Example 1** carries two pollutants, TSS and lead, that build up on two
# land uses and wash off with runoff. This notebook reads the water quality setup,
# runs it, and then adds two sources at the node immediately upstream of the outfall:
#
# - a dry weather flow of 0.5 cfs carrying 50 mg/L of TSS (`dwf`), and
# - a point load of lead of 1,000 µg/s (`inflows`, type MASS).
#
# Both sections are keyed by node, then constituent, so one node can take a flow
# and pollutant entries together. Because the added mass is known, the change in
# the outfall loads checks the run.

# %%
from __future__ import annotations

import copy
import tempfile
from pathlib import Path

import matplotlib.pyplot as plt

import swmmer
from swmmer import NodeAttr, SWMMInputGenerator, SWMMResults, read_report, run_swmm

INP = Path("data/example1.inp")
work = Path(tempfile.mkdtemp())
base = SWMMInputGenerator.from_inp(INP)
print(f"swmmer {swmmer.__version__}, SWMM solver {swmmer.solver_version()}")

# %% [markdown]
# ## 1. The water quality setup
#
# The cell prints the pollutants, the land uses that cover each subcatchment, and the
# buildup and washoff functions for each land use and pollutant.

# %%
print("pollutants:", {name: p["MassUnits"] for name, p in base.pollutants.items()})
print(
    "lead co-pollutant:",
    base.pollutants["Lead"]["CoPollutant"],
    base.pollutants["Lead"]["CoFraction"],
)
print("coverage of subcatchment 1 (%):", base.coverages["1"])
print("TSS buildup on residential land:", base.buildup["Residential"]["TSS"])
print("TSS washoff from residential land:", base.washoff["Residential"]["TSS"])

# %% [markdown]
# ## 2. Add the two sources
#
# The node that drains to the outfall gets the dry weather flow and the point
# load. It lies downstream of the one node that floods, so none of the added flow or
# mass is lost to flooding.

# %%
outfall = next(iter(base.outfalls))
node = next(c["InletNode"] for c in base.conduits.values() if c["OutletNode"] == outfall)
print(f"sources at node {node}, which drains to outfall {outfall}")

loaded = copy.deepcopy(base)
loaded.dwf = {node: {"FLOW": {"Baseline": 0.5}, "TSS": {"Baseline": 50.0}}}
loaded.inflows = {node: {"Lead": {"Type": "MASS", "Baseline": 1000.0}}}

runs = {
    "washoff only": run_swmm(base.generate(work / "base.inp")),
    "with sources": run_swmm(loaded.generate(work / "loaded.inp")),
}

# %% [markdown]
# ## 3. Pollutographs at the outfall
#
# `node_series` reads a pollutant's concentration by its name. The plot shows the TSS
# concentration at the outfall, with the outfall flow below.

# %%
fig, (conc_ax, flow_ax) = plt.subplots(2, 1, figsize=(11, 6), sharex=True)
for name, (_, out) in runs.items():
    with SWMMResults(out) as res:
        t = res.times_hours
        conc_ax.plot(t, res.node_series(outfall, "TSS"), label=name)
        flow_ax.plot(t, res.node_series(outfall, NodeAttr.TOTAL_INFLOW), label=name)
conc_ax.set_ylabel("TSS (mg/L)")
conc_ax.set_title(f"Outfall {outfall}", fontweight="bold")
conc_ax.legend()
conc_ax.grid(visible=True, alpha=0.3)
flow_ax.set_xlabel("time (hours)")
flow_ax.set_ylabel("flow (cfs)")
flow_ax.grid(visible=True, alpha=0.3)

# %% [markdown]
# ## 4. Loads and mass balance
#
# The report's Outfall Loading Summary gives the total load of each pollutant. The
# sources add a known mass over the run, so the difference between the two runs
# should match it:
#
# - TSS: $0.5\ \text{ft}^3/\text{s} \times 28.317\ \text{L/ft}^3 \times 50\ \text{mg/L}$
#   over the run;
# - lead: $1000\ \mu\text{g/s}$ over the run.

# %%
LB_PER_MG = 1 / 453_592.37
with SWMMResults(runs["with sources"][1]) as res:
    seconds = float(res.times_hours[-1]) * 3600  # the run length
expected = {
    "TSS": 0.5 * 28.317 * 50.0 * seconds * LB_PER_MG,
    "Lead": 1000.0 / 1000 * seconds * LB_PER_MG,
}

loads = {}
for name, (rpt, _) in runs.items():
    table = read_report(rpt).tables["Outfall Loading Summary"]
    loads[name] = {"TSS": table.column(4)[0], "Lead": table.column(5)[0]}
    errors = dict(zip(base.pollutants, read_report(rpt).quality_continuity["quality_routing"]))
    print(
        f"{name}: TSS {loads[name]['TSS']:.1f} lb, lead {loads[name]['Lead']:.3f} lb,"
        f" quality routing continuity {errors} %"
    )

for pollutant, mass in expected.items():
    added = loads["with sources"][pollutant] - loads["washoff only"][pollutant]
    print(f"{pollutant}: added {added:.3f} lb at the outfall, {mass:.3f} lb put in")

# %% [markdown]
# The outfall receives what the two sources put in, within 0.3%. The MASS load
# arrives in full because the bundled SWMM solver converts it to internal units
# once; pyswmm's SWMM 5.2.4 divides it by 28.317 L/ft³ twice, so the outfall gets 1/28.317 of
# it (fix 27 on the [SWMM solver fixes](../solver.md) page).
