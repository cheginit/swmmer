`SWMMInputGenerator` reads and writes `[INLETS]` and `[INLET_USAGE]`, through `inlets`,
`inlet_usage`, `InletDefaults`, and `InletUsageDefaults`, for every inlet type: GRATE,
CURB, COMBINATION, SLOTTED, DROP_GRATE, DROP_CURB, and CUSTOM. It checks that each usage
row names a conduit, an inlet, and a capture node, and refuses an inlet whose conduit
shape cannot hold it, which SWMM drops with WARNING 12, and values SWMM does not read.
