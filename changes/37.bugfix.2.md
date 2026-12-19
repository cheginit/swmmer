A MASS inflow into an engine outfall with no inflow of its own is held until the
outfall's next discharge, and a hot start file carries held mass in an optional
`SWMM5-HELDMASS` block at its end, which EPA's reader ignores. At any other node with no
water, the engine leaves the mass out of its totals and writes
`WARNING 13: pollutant mass inflow not counted while no water flows to Node <ID>`
([cheginit/Stormwater-Management-Model#15](https://github.com/cheginit/Stormwater-Management-Model/pull/15)).
