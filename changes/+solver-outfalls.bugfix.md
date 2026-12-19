Engine outfalls report the flow that leaves the system. Under dynamic wave, an outfall
that also loses flow laterally, such as the node at the end of a street whose inlet
captures flow, discharges its net flow. Flow an outfall draws back into the network
counts as neither discharge nor inflow, also on steps that `SKIP_STEADY_STATE` skips;
the node total inflow in the binary output still shows its magnitude
([cheginit/Stormwater-Management-Model#9](https://github.com/cheginit/Stormwater-Management-Model/pull/9)).
