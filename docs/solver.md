---
title: SWMM solver fixes
---

# SWMM solver fixes

SWMMer bundles a SWMM 5.2.4 solver built from the
[cheginit fork](https://github.com/cheginit/Stormwater-Management-Model) of
[Open Water Analytics' SWMM](https://github.com/pyswmm/Stormwater-Management-Model), the
solver behind pyswmm ("pyswmm" below). This page lists every change in the fork that can
make a result differ from pyswmm's SWMM 5.2.4, so you know which models give different
numbers and why.

Each fix comes with a regression test in the fork's `tests/solver` that fails without
its fix and passes with it. An entry gives the defect, the relation the fix follows with
its manual reference in brackets (see [References](#references)), and the test's result
without the fix ("pyswmm") and with it ("fork"). The pull requests hold the full diffs
and tests.

## Lineage

1. **pyswmm SWMM 5.2.4**, tag
    [`OWA_v5.2.4`](https://github.com/pyswmm/Stormwater-Management-Model/releases/tag/OWA_v5.2.4)
    (September 2023).
1. **pyswmm `develop`**, which the fork builds on. Beyond the 5.2.4 release it adds one
    change that alters results ([storage depth solve](#storage-depth-solve)) and
    toolkit and build changes that do not.
1. **The fork's `develop`**, which adds fixes 1 to 45 below. SWMMer 0.3.0 ships commit
    [`66d90ba`](https://github.com/cheginit/Stormwater-Management-Model/commit/66d90ba),
    with fixes 1 to 32. SWMMer's `main` builds commit
    [`287c784`](https://github.com/cheginit/Stormwater-Management-Model/commit/287c784),
    with all 45, and no SWMMer release ships fixes 33 to 45 yet.

None of the fork's fixes is in a pyswmm or EPA release yet. Where an upstream issue
reports the defect, the entry links it.

The bundled solver adds SWMMer's version to its own as build metadata, for example
`5.2.4+swmmer.0.3.0`, in the report header and in `runswmm --version`. EPA's and
pyswmm's solvers report `5.2.4` alone.

## What to expect

Each fix changes results only for models with the features in the third column. Across
pyswmm's regression suite of 34 models (`swmm-nrtestsuite` v3.3.0), the fork gives the
same binary output as pyswmm's solver for 30; `extran_6`, `Example_4`, and `rain_garden`
change through fixes 5 and 19, and `user2` through fix 32. Report text changes in 21 of
the models, through fixes 1, 5, 8, and 17, and in `user3` also through fix 36. Fixes 33
to 45 change no binary output in the suite, and fixes 38 to 45 change no report text.

| #   | Fix                                      | Your model is affected if it has                                                               | PR                                                                   |
| --- | ---------------------------------------- | ---------------------------------------------------------------------------------------------- | -------------------------------------------------------------------- |
| 1   | Adverse conduits reversed twice          | dynamic wave and a conduit drawn uphill                                                        | [#2](https://github.com/cheginit/Stormwater-Management-Model/pull/2) |
| 2   | Weir divider flow units                  | a WEIR divider in flow units other than CFS or CMS, or with equal minimum and full weir flows  | [#2](https://github.com/cheginit/Stormwater-Management-Model/pull/2) |
| 3   | Tidal outfall time                       | a TIDAL outfall                                                                                | [#2](https://github.com/cheginit/Stormwater-Management-Model/pull/2) |
| 4   | Run duration loses a second              | a duration that rounding puts just below a second                                              | [#2](https://github.com/cheginit/Stormwater-Management-Model/pull/2) |
| 5   | Overflow at flood onset                  | dynamic wave and nodes that flood                                                              | [#2](https://github.com/cheginit/Stormwater-Management-Model/pull/2) |
| 6   | Outlets in the surcharged head update    | EXTRAN surcharge and an outlet at a surcharged node                                            | [#2](https://github.com/cheginit/Stormwater-Management-Model/pull/2) |
| 7   | Variable step of full SLOT conduits      | SLOT surcharge, variable step, and full conduits                                               | [#2](https://github.com/cheginit/Stormwater-Management-Model/pull/2) |
| 8   | Stability tables in the report           | dynamic wave (report and node statistics only)                                                 | [#2](https://github.com/cheginit/Stormwater-Management-Model/pull/2) |
| 9   | RECT_ROUND hydraulic radius              | RECT_ROUND conduits flowing in their rounded bottom                                            | [#2](https://github.com/cheginit/Stormwater-Management-Model/pull/2) |
| 10  | Force main full section factor           | FORCE_MAIN conduits                                                                            | [#2](https://github.com/cheginit/Stormwater-Management-Model/pull/2) |
| 11  | Mitered culvert slope term               | culvert codes 5, 37, or 46                                                                     | [#2](https://github.com/cheginit/Stormwater-Management-Model/pull/2) |
| 12  | Last transect at the end of the file     | `[TRANSECTS]` as the last section of the input                                                 | [#1](https://github.com/cheginit/Stormwater-Management-Model/pull/1) |
| 13  | Transects finished twice                 | an empty `[TRANSECTS]` after the last transect                                                 | [#1](https://github.com/cheginit/Stormwater-Management-Model/pull/1) |
| 14  | Split `[TRANSECTS]` sections             | transects split over more than one section                                                     | [#1](https://github.com/cheginit/Stormwater-Management-Model/pull/1) |
| 15  | Roughness after a meander factor         | an `NC` line with a zero channel value after a meandering transect                             | [#1](https://github.com/cheginit/Stormwater-Management-Model/pull/1) |
| 16  | Curve Number inter-event time            | CURVE_NUMBER infiltration and ponded water                                                     | [#2](https://github.com/cheginit/Stormwater-Management-Model/pull/2) |
| 17  | Dried-out pollutant mass                 | pollutants and nodes or links that dry out                                                     | [#2](https://github.com/cheginit/Stormwater-Management-Model/pull/2) |
| 18  | Pollutant in evaporating ponded water    | pollutants in rain or runon and surface evaporation                                            | [#2](https://github.com/cheginit/Stormwater-Management-Model/pull/2) |
| 19  | Chained subcatchment runoff              | runoff routed to another subcatchment or LID drains                                            | [#2](https://github.com/cheginit/Stormwater-Management-Model/pull/2) |
| 20  | Storage curve starting above zero depth  | a TABULAR storage curve whose first depth is above 0                                           | [#2](https://github.com/cheginit/Stormwater-Management-Model/pull/2) |
| 21  | One-entry storage curve                  | a TABULAR storage curve with one entry                                                         | [#2](https://github.com/cheginit/Stormwater-Management-Model/pull/2) |
| 22  | Area past a shrinking curve's last entry | a storage curve whose area falls at its end                                                    | [#1](https://github.com/cheginit/Stormwater-Management-Model/pull/1) |
| 23  | SI bottom area of analytical storage     | SI units, storage seepage, and an analytical shape                                             | [#1](https://github.com/cheginit/Stormwater-Management-Model/pull/1) |
| 24  | Paraboloid storage seepage               | PARABOLOID storage with seepage                                                                | [#1](https://github.com/cheginit/Stormwater-Management-Model/pull/1) |
| 25  | Exfiltration bank area above the peak    | storage seepage and a curve whose area falls                                                   | [#2](https://github.com/cheginit/Stormwater-Management-Model/pull/2) |
| 26  | Conduit losses with several barrels      | dynamic wave, several barrels, and conduit seepage or evaporation                              | [#2](https://github.com/cheginit/Stormwater-Management-Model/pull/2) |
| 27  | MASS inflows converted twice             | a MASS inflow in `[INFLOWS]`                                                                   | [#3](https://github.com/cheginit/Stormwater-Management-Model/pull/3) |
| 28  | Snowpack melt values start unset         | snow on a subcatchment with a zero-area snow surface                                           | [#4](https://github.com/cheginit/Stormwater-Management-Model/pull/4) |
| 29  | Models without links                     | nodes but no links                                                                             | [#4](https://github.com/cheginit/Stormwater-Management-Model/pull/4) |
| 30  | Surcharged storage without head response | EXTRAN surcharge and storage whose links give no head response, such as a flat outlet rating   | [#4](https://github.com/cheginit/Stormwater-Management-Model/pull/4) |
| 31  | Input directory buffer                   | a relative input path on a fortified Linux build, or an input path over 260 characters         | [#4](https://github.com/cheginit/Stormwater-Management-Model/pull/4) |
| 32  | Arch pipe full hydraulic radius          | ARCH conduits with a steel or structural plate size code (18 to 102) or a custom rise and span | [#8](https://github.com/cheginit/Stormwater-Management-Model/pull/8) |
| 33  | Grate types matched by prefix            | a `P_BAR-50x100` grate inlet                                                                   | [#9](https://github.com/cheginit/Stormwater-Management-Model/pull/9) |
| 34  | Unterminated inlet placement list        | an unknown placement keyword in `[INLET_USAGE]`                                                | [#9](https://github.com/cheginit/Stormwater-Management-Model/pull/9) |
| 35  | Outfall that also loses flow laterally   | dynamic wave and an outfall with inflow and a lateral outflow, such as an inlet's bypass node  | [#9](https://github.com/cheginit/Stormwater-Management-Model/pull/9) |
| 36  | Reverse outfall inflow as discharge      | an outfall whose stage drives flow back into the network                                       | [#9](https://github.com/cheginit/Stormwater-Management-Model/pull/9) |
| 37  | Skipped steps drop reverse inflow        | `SKIP_STEADY_STATE` and an outfall whose stage drives flow back into the network               | [#9](https://github.com/cheginit/Stormwater-Management-Model/pull/9) |
| 38  | Outfall backflow quality                 | pollutants and an outfall whose stage drives flow back into the network                        | [#10][pr10]                                                          |
| 39  | Outfall backflow in interface files      | `SAVE OUTFLOWS` and an outfall whose stage drives flow back into the network                   | [#10][pr10]                                                          |
| 40  | Kinematic wave outfall withdrawal        | kinematic wave and an outfall that loses more flow laterally than it receives (report only)    | [#16][pr16]                                                          |
| 41  | Quality net of lateral withdrawals       | pollutants and a negative lateral flow, or a dynamic wave bypass node with other inflow        | [#12][pr12]                                                          |
| 42  | Mass into standing water dropped         | a MASS inflow at a node that holds water but has no inflow                                     | [#14][pr14]                                                          |
| 43  | Mass into a dry node dropped             | a MASS inflow at a node or outfall with no water                                               | [#15][pr15]                                                          |
| 44  | Non-finite input numbers                 | `nan`, `inf`, or an overflowing number such as `1e400` in the input file                       | [#17][pr17]                                                          |
| 45  | Hot start runoff buildup                 | a hot start file of a model with two or more pollutants and a land use                         | [#18][pr18]                                                          |

## Flow routing

**1. Adverse conduits reversed twice** (`toposort.c`, `flowrout.c`;
[USEPA#240](https://github.com/USEPA/Stormwater-Management-Model/issues/240)). Under
dynamic wave, `conduit_validate` reverses a conduit drawn uphill once at input: it swaps
the end nodes and sets `direction = -1`. Link sorting and the layout check then applied
`direction < 0` again, counted the outflow at the wrong node, and stopped valid networks
that have a pump with ERROR 134. Test: two models that differ only in the drawn
direction of C1. pyswmm: the uphill twin stops with ERROR 134. fork: both run, with the
same J1 peak depth (0.4465 ft) and continuity error.

**2. Weir divider flow in the wrong units** (`node.c`). While the inflow $Q_{in}$ lies
between $q_{min}$ and the full weir flow $q_{max} = C_w H_w^{1.5}$, the diverted flow is
$Q_{div} = q_{max} f^{1.5}$ with $f = (Q_{in} - q_{min})/(q_{max} - q_{min})$ \[V2 Eq
4-11\]; above $q_{max}$ the weir is surcharged and $Q_{div} = q_{max}\sqrt{f}$. $C_w$ is
a coefficient for flow in cfs, typically 2.65 to 3.10 per foot [UM]. pyswmm divided the
weir term by the flow-unit factor, so the diverted share changed with the model's flow
units. The fork converts from cfs (US) or cms (SI), as weir links do. A divider with
$q_{min} \ge q_{max}$ leaves $f$ undefined and now stops with ERROR 137; pyswmm accepted
$q_{min} = q_{max}$. Test: $q_{min} = 0$ and $Q_{in} = q_{max}/2$, so the diverted share
is $0.5^{1.5}/0.5 = 0.7071$. pyswmm: 0.7071 in CFS and 0.5685 in MGD. fork: 0.7071 in
both.

**3. Tidal outfall read at elapsed time** (`node.c`). A TIDAL curve gives stage against
the hour of the day [V2 §2.1.2]. pyswmm read it at the elapsed hours plus the curve's
first abscissa, which shifts the tide by the start time and by the first entry. The fork
reads it at $x = 24\,\mathrm{frac}(t_{start} + t)$, with $t$ in days. Test: curves whose
stage equals the hour, read at 12:00. A run starting at 06:00: pyswmm 6.0, fork 12.0. A
curve whose first entry is hour 6: pyswmm 18.0, fork 12.0.

**4. Run duration loses its last second** (`project.c`, `toolkit.c`). Dates are stored
as fractional days, so $86400\,(t_{end} - t_{start})$ for 13 minutes evaluates just
below 780 s, and `floor` drops a second and with it the last report period. The fork
adds 1 ms before `floor`, in the input reader and in both toolkit date setters. Test: an
end time of 00:13 with a 1 min report step gives pyswmm 12 periods and fork 13. A
toolkit end time of 00:15 gives pyswmm 14 and fork 15.
[USEPA PR #237](https://github.com/USEPA/Stormwater-Management-Model/pull/237) proposes
the same tolerance. pyswmm's two-term formula comes from pyswmm PR #219, also proposed
to EPA as
[USEPA PR #151](https://github.com/USEPA/Stormwater-Management-Model/pull/151); it
shortens fewer runs than 5.2.4's but still some, as the 13-minute test shows.

**5. Overflow overcounted at flood onset** (`dynwave.c`). On the step a non-ponding node
first fills, pyswmm booked the step's whole net inflow $dV$ as overflow, though part of
it filled the node. Conservation of the node's volume gives
$Q_{ovfl} = \max(0,\ V^t + dV - V_{full})/\Delta t$, which reduces to the net inflow of
[V2 Eq 3-29] once the node is full. Test: a storage unit that floods. Flow continuity
error: pyswmm -7.58%, fork 0.000%.

**6. Outlets missing from the surcharged head update under EXTRAN** (`link.c`;
[USEPA#210](https://github.com/USEPA/Stormwater-Management-Model/issues/210)). A
surcharged node's head changes by $\Delta H = -\sum Q / \sum \partial Q/\partial H$ over
its links [V2 Eq 3-26, 3-28]. Orifices and weirs supply $\partial Q/\partial H$; outlets
supplied none, so their term was missing from the sum, and a node drained only by
outlets had a zero denominator and kept its head. The fork uses
$\partial Q/\partial h = a b h^{b-1}$ for the rating $Q = a h^b$ [V2 Eq 6-33], or the
curve's slope for a tabular rating. Test: a closed storage unit in a CMS model drained
by an outlet. Tabular rating: pyswmm -241.4% continuity error and 3.00 m final depth
(the unit's full depth), fork 2.37% and 0.00003 m. Functional rating: pyswmm -347.6%,
fork 2.95%. The reporter of USEPA#210 describes an outlet that throttles the flow to at
most 0.4 m³/s, a rating flat at the surcharged head, so $\partial Q/\partial h = 0$
there; fix 30 covers that case.

**7. Full conduits do not limit the variable step under SLOT** (`dynwave.c`;
[USEPA#247](https://github.com/USEPA/Stormwater-Management-Model/issues/247)). The
Courant limit is $\Delta t \le C_r L/(|U| + c)$ with $c = \sqrt{gA/W}$ \[V2 Eq 3-30,
3-31\]. pyswmm evaluates it through the Froude number and skips conduits with
$Fr \le 0.01$; a full closed conduit returns $Fr = 0$, so surcharged networks ran at the
largest step. With a Preissmann slot of width $w$, the pressure wave speed is
$c = \sqrt{gA/w}$ [V2A Eq 1], and the fork applies Eq 3-30 with this $c$ to full closed
conduits, taking $w$ from the narrower end. Test: 10 m pipes surcharged past 1.78 D,
where $w = 0.01$ m, $A = 0.795$ m², $c = 27.9$ m/s, and
$\Delta t = 0.75 \cdot 10\ \text{m}/(|U| + c) = 0.267$ s. pyswmm: mean step 4.41 s,
continuity error -9430%, J1 peak 37.4 m. fork: mean step 0.267 s, -0.084%, 2.07 m. Fixed
steps of 0.1 to 1 s give -0.08% and 2.08 m.

**8. Stability tables in the report** (`dynwave.c`, `report.c`;
[USEPA#238](https://github.com/USEPA/Stormwater-Management-Model/issues/238)). Outfalls
are not iterated for convergence but were listed as nonconverging, and both tables
tested `index <= 0`, which hid node 0 and link 0. Hydraulics do not change; the report
tables and the nonconverged counts in node statistics do. Test: pyswmm lists outfall O1
as nonconverging and prints "All links are stable." for an unstable link 0. fork lists
J1 without O1, and lists link C1.
[USEPA PR #239](https://github.com/USEPA/Stormwater-Management-Model/pull/239) proposes
the same change.

## Cross-section geometry

**9. RECT_ROUND hydraulic radius** (`xsect.c`). Below its arc the bottom is a circular
segment with $A = \tfrac{r^2}{2}(\theta - \sin\theta)$ and $P = r\theta$, so
$R = \tfrac{r}{2}(1 - \sin\theta/\theta)$ with $\theta = 2\cos^{-1}(1 - y/r)$. \[V2
Table 5-11\] typesets this as $0.5r(1 - \sin\phi)/\phi$, and the code followed that
misreading. Test: a segment of 1 ft radius flowing 0.5 ft deep at $S = 0.002$ and
$n = 0.013$ carries 1.3859 cfs by Manning's equation. With that inflow the normal depth
is pyswmm 0.7816 ft, fork 0.5000 ft.

**10. Force main full section factor** (`xsect.c`). The full-flow section factor of a
circular pipe is $\Psi_{full} = A_{full} R_{full}^{2/3}$ [V2 Table 5-4]. FORCE_MAIN used
the Hazen-Williams exponent 0.63, which belongs only in its friction slope [V2 §7.3.1],
and set $\Psi_{max}/\Psi_{full}$ to 1.06949; the fork uses 1.08, the CIRCULAR value \[V2
Fig 5-3\]. Test: kinematic wave, equal diameter, slope, and $n$. pyswmm: FORCE_MAIN
carries 11.884 cfs against 11.295 cfs for CIRCULAR. fork: equal.

**11. Mitered culvert slope term** (`culvert.c`). Submerged inlet control is
$HW/D = c\,[Q/(A D^{0.5})]^2 + Y + K_s S$, with $K_s = -0.5$, or $+0.7$ for mitered
inlets [V2 Eq 7-46; HDS-5]. The code stores the term with the opposite sign and had
$-7.0\,S$ for the mitered codes 5, 37, and 46, ten times too large. Test: code 5
($c = 0.0463$, $Y = 0.75$), $D = 2$ ft, $HW = 5$ ft, and $S = 0.05$ solve to $Q = 27.04$
cfs. pyswmm 24.43, fork 27.04.

**32. Arch pipe full hydraulic radius** (`xsect.dat`, `xsect.c`). All but one of the
steel pipe-arch and structural plate size codes 18 to 102 tabulated
$R_{full} = 0.2991 \times$ rise, whatever the span, and a custom arch used the same
formula. The published radii of these sizes run from 0.258 to 0.313 times the rise
[OH-CDSS Figs 4 to 7; OR-HM Tables B-2, B-3], so the tabulated values were 16% high
(code 18) to 4% low (code 44), and 14 codes exceeded $\sqrt{A/(4\pi)}$, the largest
radius any section of area $A$ can have. The fork takes codes 18 to 102 from the
published tables and computes a custom arch's radius as its area, $0.7879 \times$ rise
$\times$ span, over the perimeter of SWMM's arch shape. Applied to the standard sizes,
that rule gives their published radii with no bias and a median error of 1.1%, up to 7%
for single sizes. The concrete codes 1 to 17 are unchanged. Test: every size code
reports its published radius to the report's two decimals. Codes 18, 30, 45, and 79
report 0.28, 0.67, 1.29, and 2.68 ft (pyswmm 0.32, 0.77, 1.37, and 2.79). A custom arch
with the rise and span of code 18 reports 0.30 ft, within its bound of 0.31 ft (pyswmm
0.32).

## Transects

**12. Last transect at the end of the file** (`input.c`). The reader finishes the last
transect of a `[TRANSECTS]` section (its roughness and geometry tables) when the next
section header arrives. With `[TRANSECTS]` as the last section no header follows, so the
last transect stayed unfinished. Test: a model that ends with `[TRANSECTS]`. pyswmm
stops with ERROR 113 (roughness) and 119 (cross-section). fork runs.

**13. Transects finished twice** (`input.c`, `transect.c`). Finishing a transect a
second time scales its main channel roughness by the meander factor again and adds its
end stations again. pyswmm finishes the last transect at every section header that
follows `[TRANSECTS]`, so an empty `[TRANSECTS]` between the last transect and the next
section finishes it twice; fix 12's end-of-file step would do the same for an empty
`[TRANSECTS]` at the end of the file. The fork skips a transect already finished. Test:
with an empty `[TRANSECTS]` at the end of the file, the maximum velocities in two
channels equal those of the same model with one `[TRANSECTS]` section. The test covers
the end-of-file case only.

**14. Split `[TRANSECTS]` sections** (`input.c`). When a section header ended a
`[TRANSECTS]` section, the reader finished the transect at the index of the file's last
transect (the count from the first pass) and left the one just read unfinished. Test:
transects split over two sections give the same maximum velocities as one section.

**15. Roughness after a meander factor** (`transect.c`). A zero on an `NC` line keeps
the previous roughness [UM], and finishing a meandering transect scales its main channel
roughness to $n\sqrt{m}$ for meander modifier $m$. pyswmm kept the scaled value as the
previous one, so a later transect whose `NC` line gives 0 for the main channel inherited
$n\sqrt{m}$ in place of $n$. Test: roughness inherited through zeros equals the same
roughness given explicitly.

## Runoff and water quality

**16. Curve Number inter-event time stops while water is ponded** (`infil.c`;
[USEPA#206](https://github.com/USEPA/Stormwater-Management-Model/issues/206)). Dry time
$T$ accumulates whenever no rain falls, and when rain returns after $T \ge T_r$ a new
event starts, with cumulative rainfall and infiltration reset [V1 §4.5.2, §4.5.3].
pyswmm advanced $T$ only when no water was ponded, so a wet surface never started a new
event. Test: two identical storms a week apart on CN 95. Infiltration in the day after
storm 2 starts: pyswmm 0, fork 131.107, equal to storm 1. On the model posted in the
issue (CN 86 and 87, two 24 h storms six days apart, no evaporation), CN 87 infiltrates
37.57 mm on pyswmm against 81.49 mm for CN 86; on the fork it infiltrates 75.15 mm.

**17. Dried-out pollutant mass booked twice** (`massbal.c`). When a node or link dries
out, routing books its remaining pollutant mass $w$ as final storage. Routing totals use
the trapezoidal rule, so step totals are added at both half-step updates; $w$ is a mass,
and on that path it was added twice. The fork adds it once to the run total. Test: a
unit that dries by evaporation. Quality continuity error: pyswmm -99.56%, fork 0.22%.

**18. Evaporating ponded water destroys its pollutant** (`surfqual.c`, `subcatch.c`).
Pollutant from rain and runon mixes completely into ponded water, and evaporation
removes water but not mass, so the ponded concentration rises [V3 Eq 4-11]. pyswmm set
the end-of-step ponded mass to $c V_{end}$ and lost the mass in the evaporated water.
The fork keeps it: $W_{end} = c V_{end} + \min(c V_{evap},\ \max(0, W - c V_{end}))$,
where $W$ is the mass left after infiltration and runoff, and the cap stops evaporation
from returning mass they removed. Test: a pond of 10 mg/L rain that only evaporates must
reach $c = 10\,V_{rain}/(V_{rain} - V_{evap}) = 54.35$ mg/L. pyswmm 10.00, fork 54.34.
Its runoff quality continuity error: pyswmm 100%, fork 0%.

**19. Chained subcatchment runoff counted twice** (`output.c`, `stats.c`, `lid.c`).
Runoff sent to another subcatchment becomes that subcatchment's runon [V1 §3.6] and
leaves the system in its runoff, so summing every subcatchment's runoff counts it twice.
System runoff now sums the subcatchments that discharge to a node or to themselves, plus
LID drain flow sent to a node; the report's peak system runoff follows the same rule
without the LID drain flow. Test: system runoff against what reaches the network, summed
over report periods in cfs. A two-subcatchment chain against outfall inflow 24.34:
pyswmm 36.45, fork 24.31. An LID drain sent to a node against node lateral inflow 24.31:
pyswmm 29.77, fork 24.30.

## Storage and seepage

**20. Storage curve whose first depth is above zero** (`table.c`). Such a curve has zero
area at the unit's base [V2A §3.3], so the area rises linearly to the first point and
the volume below it is $a_1 y_1/2$. `table_getStorageDepth` counts this volume but
`table_getStorageVolume` started at 0, so the two were not inverses and routing lost
mass. Test: points (2 ft, 100 ft²) and (4 ft, 200 ft²) give
$V = 100 + 100(d - 2) + 25(d - 2)^2$ ft³. pyswmm 1004.96 ft³ against the expected
1104.96, fork 1104.96. Flow continuity error: pyswmm 9.05%, fork 0.000%.

**21. One-entry storage curve** (`table.c`). A curve with one entry (depth 0, area
$a_1$) describes a prism, $V = a_1 y$, since the curve extends from its end to the
unit's maximum depth [V2A §3.3]. pyswmm returned zero volume above the entry. Test: 100
ft² at depth 0. pyswmm $V = 0$, fork $V = 100\,d = 994.9$ ft³. Flow continuity error:
pyswmm 73.6%, fork 0.000%.

**22. Surface area past a shrinking storage curve's last entry** (`table.c`, `node.c`).
[pyswmm#245](https://github.com/pyswmm/Stormwater-Management-Model/issues/245) reports
that extrapolating a curve whose area falls at its end gives a negative volume. 5.2.4
already stops the volume where the extrapolated area reaches zero: beyond that depth
$V = V_n + a_n^2/(2|s|)$, with $y_n$, $a_n$, and $V_n$ the last entry's depth, area, and
volume, and $s$ the last segment's slope. The surface area lookup did not follow that
rule: it held $a_n$. Depth and volume then disagreed, and routing lost mass. The fork
extrapolates the area as $\max(0,\ a_n + s(y - y_n))$, which matches the volume. Test: a
tapered curve filled past its last entry. Flow continuity error: pyswmm 2.057%, fork
0.001%. The issue's other proposals are not in the fork: letting a closed curve's
maximum depth override the node's, and warning when a curve is shallower than the node.

**23. SI bottom area of analytical storage** (`exfil.c`). Seepage from FUNCTIONAL,
CYLINDRICAL, CONICAL, and PYRAMIDAL storage reads the bottom area from the shape's
coefficients, which are in user units. pyswmm used an SI area in m² as ft², so the
bottom area was 10.76 times too small. Test: under SI units, FUNCTIONAL and PYRAMIDAL
units lose the same water as a TABULAR curve of the same area, and CYLINDRICAL and
CONICAL units the same as a circular TABULAR curve.

**24. Paraboloid storage seepage** (`exfil.c`). PARABOLOID storage had no bottom or bank
area set for seepage, so it lost no water. Test: a PARABOLOID unit loses the same water
as a TABULAR curve of the same shape.

**25. Exfiltration bank area above the curve's peak** (`exfil.c`;
[USEPA#167](https://github.com/USEPA/Stormwater-Management-Model/issues/167)). Side
seepage uses $A_{side} = \min\{A(Y), A(d_{max})\} - A_{btm}$, where $d_{max}$ is the
depth where the sloped sides end, and above $d_{max}$ the whole side is wetted \[V2 Eq
7-17, 7-18, Fig 7-1\]. For a curve whose area falls past its peak, the minimum shrank
the wetted bank as the water rose. The fork holds $A_{side} = A(d_{max}) - A_{btm}$
above $d_{max}$, which equals Eq 7-18 for every curve whose area does not decrease.
Test: a constant seepage rate, a curve (0, 100), (2, 200), (4, 100) in ft and ft², 3 ft
deep. The seepage area is 200 ft², so the loss must equal that of a 200 ft² prism
(8.333). pyswmm 6.293, fork 8.333.

**26. Conduit losses with several barrels** (`link.c`). Seepage over a step cannot
exceed the water in the conduit, $q_L \le \bar A/\Delta t$ per unit length \[V2 Eq 7-6,
7-7\], and the solver caps evaporation and seepage together. It computes the loss rate
for one barrel, but under dynamic wave it capped that rate with the volume of all
barrels, so a barrel could lose more water than it held and its volume oscillated. The
fork caps it with $V/(N\Delta t)$ for $N$ barrels. Test: two barrels with twice the
inflow of one must hold twice its volume. pyswmm 1065.4 ft³ against 2 × 5.45, fork 70.24
= 2 × 35.12.
[USEPA PR #234](https://github.com/USEPA/Stormwater-Management-Model/pull/234) proposes
the same cap.

## External inflows

**27. MASS inflows converted twice** (`inflow.c`). A MASS external inflow gives a load
$W$ in the pollutant's mass units per second [UM], and the solver carries loads as
concentration times flow, (mass/L)(ft³/s), so the load is divided once by 28.317 L/ft³.
pyswmm divided it in the `[INFLOWS]` reader and again in `inflow_validate`, which
`inflow_setExtInflow` calls, so every MASS inflow read from an input file was 28.317
times too small. Test: 28.317 mg/s into a steady 1 cfs dry weather flow must mix to
$C = W/(Q \cdot 28.317\ \text{L/ft}^3) = 1$ mg/L. pyswmm 0.0353 mg/L, fork 1.000 mg/L.

## Snow, routing, and file paths

**28. Snowpack melt values start unset** (`snow.c`; reported in
[USEPA PR #237](https://github.com/USEPA/Stormwater-Management-Model/pull/237)). The
snow pack comes from `malloc`, and `snow_initSnowpack` set every per-surface field
except the melt value `imelt`, which only plowing writes and only on a surface with
area. A zero-area surface (a fully impervious subcatchment, or no plowable area) added
leftover memory to its net precipitation every step. The fork starts it at zero. Test: a
fully impervious subcatchment with no plowable area, run on clean memory and with every
new heap block filled with NaN (glibc only). pyswmm: NaN runoff continuity error on
filled memory against 1e-6% on clean memory; fork: equal finite values.

**29. Models without links** (`routing.c`;
[USEPA#149](https://github.com/USEPA/Stormwater-Management-Model/issues/149)). Flow
routing ran only when a model had links, so in a model of nodes alone (an infiltration
basin fed by an external inflow) node inflow, storage, and seepage were booked and never
computed. The fork routes when there is at least one node or link, as EPA's 5.3 branch
does. Test: a storage unit fed 1 cfs for an hour, with seepage and an unconnected
outfall. Flow continuity error: pyswmm 100%, fork 1e-6%.

**30. Surcharged storage without head response** (`dynwave.c`;
[USEPA#210](https://github.com/USEPA/Stormwater-Management-Model/issues/210),
[USEPA#149](https://github.com/USEPA/Stormwater-Management-Model/issues/149)). The
surcharged head update $\Delta H = -\sum Q / \sum \partial Q/\partial H$ \[V2 Eq 3-26,
3-28\] has a zero denominator when the node's links give no flow change with head. An
outlet whose rating is flat at the surcharged depth is one such link, and the head
stayed put. Following EPA's 5.3 branch, a surcharged storage unit with
$\sum \partial Q/\partial H = 0$ updates its depth from its volume and surface area, as
an unsurcharged node does. Test: the closed storage model of fix 6 with a rating flat at
0.4 m³/s above 1 m. pyswmm: -177.5% continuity error and stuck at its 3 m full depth;
fork: 1e-6% and 0.00003 m.

**31. Input directory buffer** (`swmm5.c`; noted in
[USEPA PR #237](https://github.com/USEPA/Stormwater-Management-Model/pull/237)).
`getAbsolutePath` stores the input file's directory in a 261-byte buffer. For a relative
path it called `realpath` on that buffer, which needs `PATH_MAX`, so a `_FORTIFY_SOURCE`
build aborted on every relative path; for an absolute path it copied the whole path,
past the buffer's end when the path is longer than 260 characters. The fork resolves
into a `PATH_MAX` buffer and copies at most the buffer's size. Tests: a relative path
opens, and a 411-character path is rejected. On a fortified Linux build pyswmm aborts on
the relative path; under AddressSanitizer it writes past the buffer on the long one; the
fork passes both.

## Inlets

**33. Grate types matched by prefix** (`inlet.c`). An on-grade grate captures the
frontal flow at $R_f = 1 - 0.09\,(V - V_o)$ when the gutter velocity $V$ exceeds the
grate's splash-over velocity $V_o$ [HEC-22 Eq 4-18], and SWMM takes $V_o$ from a curve
of grate length for each grate type [HEC-22 Chart 5B]. pyswmm matched the type keyword
by prefix, and `P_BAR-50` comes before `P_BAR-50x100` in its list, so every
`P_BAR-50x100` grate took the `P_BAR-50` curve: $V_o$ = 4.08 ft/s for a 0.5 ft grate
against 1.90 ft/s. The fork matches the keyword exactly, so a grate type followed by
extra characters now stops with ERROR 205. Test: two identical streets whose grates
differ only in type, at a street velocity of 3.22 ft/s. pyswmm: both grates capture the
same flow. fork: the `P_BAR-50x100` grate captures 73.9% of the street flow against
92.4% for `P_BAR-50`.

**34. Unterminated inlet placement list** (`inlet.c`). The keyword lookup walks a list
until a null entry, and the placement list (`AUTOMATIC`, `ON_GRADE`, `ON_SAG`) had none,
so an unknown placement keyword in `[INLET_USAGE]` read the memory past the list. Where
that memory starts with a zero, as in the builds tested, the model still stops with
ERROR 205. The fork ends the list with a null entry. Test: placement `BOGUS` must stop
with ERROR 205. Under AddressSanitizer, pyswmm: a global-buffer-overflow read in the
lookup; fork: ERROR 205.

## Outfalls

**35. Outfall that also loses flow laterally** (`node.c`, `routing.c`). The flow leaving
through an outfall is its inflow less its outflow. Under dynamic wave a negative lateral
flow is booked as node outflow, and an inlet takes its captured flow from the node at
the end of its street this way. When that node was an outfall with inflow, pyswmm
counted nothing as leaving the system, while the outfall loading summary and the volume
routed onto a subcatchment took the full inflow; the same case dropped the reverse
inflow of an outfall with a lateral inflow while its conduit flows backward. The fork
books the net flow, as kinematic wave routing already did. Test: a street ending at
outfall B1 whose grate captures to outfall C1. pyswmm: the outfalls report 1.92 times
the inflow and the flow continuity error is 4.3%; fork: the inflow within 1% and -0.14%.
A FIXED outfall with a 0.5 cfs external inflow that draws 5 cfs back in: pyswmm -896.6%,
fork -0.04%.

**36. Outfall reverse inflow reported as discharge** (`node.c`, `stats.c`, `massbal.c`,
`iface.c`). When an outfall's stage drives flow back into the network, pyswmm kept that
flow as the outfall's inflow, so the outfall loading summary, the node inflow summary,
and the routing interface file written by `SAVE OUTFLOWS` counted it as discharge. The
fork counts neither discharge nor inflow at an outfall while it draws flow back in. The
node total inflow in the binary output and from the toolkit's instantaneous node result
still shows the reverse flow's magnitude, as in pyswmm. Test: a FIXED outfall whose
stage is 3 ft above its junction's invert, feeding 5.03 cfs into the network. pyswmm:
1668 discharge periods, 36,215 ft³ of node inflow, and 5.04 cfs in each interface file
row; fork: none. In the regression suite, `user3`'s FIXED outfall SAUBOUT draws flow
back in 47 of 359 report periods, and its loading drops from 61.867 to 61.838 million
liters.

**37. Skipped steps drop an outfall's reverse inflow** (`routing.c`). With
`SKIP_STEADY_STATE`, a skipped step reuses the last step's node flows, and pyswmm
recomputed an outfall's boundary flow from the inflow it had already rewritten, which
gave zero, so the reverse inflow of every skipped step was left out of the mass balance.
The fork routes every step while an outfall draws flow back in. Test: the model of fix
36 with steady-state skipping. Flow continuity error: pyswmm -99.1%, fork -0.041%.

**38. Outfall backflow ignores its concentration inflow** (`qualrout.c`, `routing.c`).
Flow an outfall draws back in is an external inflow for water quality: it carries the
outfall's CONCEN inflow, even with no FLOW inflow [UM], which models saltwater or
contaminant intrusion. EPA added this in Build 5.0.014, and Build 5.0.015 counted
backflow in the outfall's total inflow, which left the branch that applies the
concentration unable to run. In pyswmm, backflow carries the outfall's last
concentration, and the mass it brings in is never booked. The fork gives backflow the
outfall's CONCEN inflow, or for a pollutant without one, the outfall's current
concentration, mixes it with the outfall's other inflow after any treatment there, and
books its mass as external inflow. Test: junction J1 takes 2 cfs at 100 mg/L of TSS and
NH3 and drains to TIMESERIES outfall O1, whose stage rises above J1 for 2 of 4 hours and
which has a TSS CONCEN of 500 mg/L. pyswmm: the reversed conduit carries 100 mg/L TSS
and the quality continuity error is -151.3% for both pollutants; fork: 500 mg/L TSS, 100
mg/L NH3, and 0.069% and -0.023%. With O1 also taking 1 cfs of dry weather flow at 100
mg/L, the fork's conduit carries 433.9 mg/L, the conservative mix.

**39. Outfall backflow missing from interface files** (`iface.c`). A routing interface
file holds the flows discharged at a model's outfalls [UM], and the reader takes a
negative flow as a withdrawal at the receiving node, at that node's concentration.
pyswmm wrote an outfall's backflow as positive discharge, and fix 36 alone writes zero;
the fork writes it as negative discharge, so the receiving model loses the water the
first model drew back in. Test: the model of fix 36 writes -5.04 cfs in each interface
file row after the start, where pyswmm wrote 5.04. In a 6-hour model that draws 0.995
ac-ft back in, a receiving model with 10 cfs of base flow takes 6.152 ac-ft of external
inflow in pyswmm, 5.157 with zero rows, and 4.162 in the fork, with flow continuity
errors under 0.05%. A receiving node holding no water cannot supply the withdrawal, and
its flow continuity error then reads -1.0e9%.

**40. Kinematic wave outfall withdrawal reported as negative discharge** (`node.c`).
Under kinematic wave and steady flow routing, an outfall that loses more flow laterally
than it receives keeps a negative node inflow, through a negative inflow at the outfall
or a street ending there whose inlet captures more than arrives. pyswmm added that
inflow to the outfall loading summary and the node inflow totals as negative discharge.
The fork counts no discharge while the outfall loses more than it receives, as fix 36
does under dynamic wave for an outfall drawing flow back in. The binary output keeps the
negative node inflow, so only report text changes. Test: outfall O1 receives 1 cfs at
100 mg/L of TSS for 3 h, then loses more than it receives for 1 h. Total inflow and TSS
load: pyswmm 7178 ft³ and 33.5 lb; fork 10,800 ft³ and 67.2 lb, the values for 3 h at 1
cfs and 100 mg/L.

## Water quality routing

**41. Quality routed on flow net of lateral withdrawals** (`qualrout.c`, `routing.c`,
`inlet.c`, `lid.c`). Water leaving a node by any path, a lateral withdrawal included,
carries the node's concentration. EPA's 5.2.1 and later, pyswmm included, divided the
pollutant mass flowing into a node by its flow after lateral withdrawals: under
kinematic wave that flow is net of them, and under dynamic wave it nets them against
positive lateral inflow. A node losing flow to a negative external inflow, DWF, runoff,
groundwater, RDII, LID drain, or interface file flow, or an inlet's bypass node that
also takes other inflow, then showed a raised concentration, and the withdrawn water
carried the wrong mass or none. EPA's 5.2.0 built the inflow from its parts. The fork
divides by the inflow before withdrawals and books each withdrawal at the node's
concentration. Tests, with 100 mg/L of TSS in every inflow: a kinematic wave junction
losing 1 of its 2 cfs, pyswmm 200 mg/L and a -99.75% quality continuity error, fork 100
mg/L and 0.05%; a dynamic wave bypass node with 3 cfs of other inflow, pyswmm 158.6 mg/L
and -58.46%, fork 100 mg/L and -0.05%; a dynamic wave node with 2 cfs of DWF and a -1
cfs inflow, pyswmm 133 mg/L, fork 100 mg/L.

**42. Pollutant mass into standing water dropped** (`qualrout.c`). A MASS inflow into a
storage unit, or into any node holding water, while no water flows in was booked as
external inflow and then dropped, since the mixing step returns the old concentration
whenever inflow is zero. The fork mixes the mass into the standing water. A node holds
water above SWMM's dry threshold of 1 L. Test: a storage unit holding 2000 ft³ takes
28.317 mg/s of TSS and no water for 2 h, so after 1.5 h it holds $28.317 \times 5400$ mg
in $2000 \times 28.317$ L, or 2.7 mg/L. pyswmm 0 mg/L, fork 2.7 mg/L. Quality continuity
error: pyswmm +49.8%, fork -0.16%.

**43. Pollutant mass into a node with no water dropped** (`qualrout.c`, `massbal.c`,
`stats.c`, `node.c`, `hotstart.c`). A MASS inflow into a node holding no water was
booked as external inflow and then dropped. The fork treats outfalls and other nodes
apart:

- An outfall with no inflow of its own, also while it draws flow back in, holds the mass
    and books it as discharged at its next discharge, in the mass balance, the outfall
    load, and the load it routes onto a subcatchment. Held mass counts as stored mass. A
    hot start file carries it in an optional `SWMM5-HELDMASS` block at its end, written
    only when an outfall holds mass, so other files stay byte-identical. EPA's reader
    ignores the block. The fork looks for the block where the model's outfall and
    pollutant counts place it, so a truncated block, or one written by a model with
    other counts, is ignored and its held mass is lost; a block found there with a wrong
    outfall count or an invalid value stops the run with ERROR 335.
- At any other node with no water, the mass is taken back out of the external inflow
    total, and the report gives
    `WARNING 13: pollutant mass inflow not counted while no water flows to Node <ID>`
    once per node. Holding the mass there was tried: released into the next wet step, it
    put tens of thousands of mg/L into the front of the arriving flow, and the
    continuity error swung from -868% to +24% with the routing step.

Tests: a junction taking 28.317 mg/s of TSS and no water for 2 h, quality continuity
error pyswmm +49.6%, fork -0.27% with the warning; an outfall with a MASS inflow that
draws flow back in for 2 h, pyswmm +7.15%, fork +0.08%; an outfall that holds 1 h of
mass when its run saves a hot start file discharges it in the next run with that run's
own load, 0.449 lb in all, at 0.000%.

A sharp first flush can show a quality continuity error with no defect behind it. Water
the routing creates or loses at the front of flow arriving at a dry junction carries the
concentration of that moment, so the flow continuity error turns into a quality error
weighted by when the dirty water arrives. Quality routing also moves link mass at the
previous step's concentration, a lag that shrinks with the routing step. A 36 s pulse of
500 mg/L ahead of 50 mg/L into a dry junction gives -2.30% under dynamic wave with a 5 s
step and -1.84% with a 1 s step, against a flow continuity error of -0.18%. Read a
quality continuity error against the flow error weighted by the concentration at the
time, and use a short routing step for sharp first flushes.

## Input and hot start files

**44. Non-finite numbers in the input file** (`input.c`). The input reader parsed
numbers with `strtod`, which reads `inf`, `nan`, and overflowing values such as `1e400`
as non-finite values, and a model holding one ran to `nan` and `Inf` results. The fork
refuses them in every field read through that parser, so each stops with
`ERROR 211: invalid number`. SWMMer's input generator already refuses a non-finite value
in the rows it builds. Test: `nan`, `1e400`, and `-inf` in three fields. pyswmm runs;
fork stops with an ERROR 211 line for each.

**45. Hot start files misread runoff buildup** (`hotstart.c`;
[USEPA#136](https://github.com/USEPA/Stormwater-Management-Model/issues/136)). A hot
start file holds each subcatchment's pollutant buildup. pyswmm wrote as many values for
each pollutant's buildup as there are pollutants, where the reader takes one, so for a
model with two or more pollutants and any land use, every state read after the first
subcatchment's buildup came from the wrong bytes, node and link states included. The
fork ports EPA's fix, commit `f89ea176`, which is in EPA's `develop` and 5.3 branch.
Files that pyswmm, EPA's 5.2 releases, or SWMMer 0.3.0 saved for such models are still
misread and need to be saved again. Test: restart a model from another run's state 1056
steps in and compare node depths right after the start with the saved ones. pyswmm: off
by up to 6.1e30; fork: by 5.8e-8.

## Storage depth solve

pyswmm's `develop` branch has one result-changing fix that its 5.2.4 release lacks,
[pyswmm#430](https://github.com/pyswmm/Stormwater-Management-Model/pull/430) (`node.c`).
CONICAL and PYRAMIDAL storage, and FUNCTIONAL storage outside its closed forms (a zero
constant, a zero exponent, or an exponent of 1 with a positive coefficient), find depth
from volume by Newton iteration. The iteration evaluated the geometry of the node at the
storage unit's index instead of its own node index, and under SI units it passed a depth
in meters to functions that expect feet. The fork carries this fix, so for these units
under SI flow units, or when a unit's storage index differs from its node index, it
differs from the 5.2.4 release and matches pyswmm's `develop`.

## EPA's unreleased 5.3 work

EPA's `bug_fixes` branch (commit `b8863c2`, 2025-04-10), the head of its 5.3.0 release
pull request
([USEPA PR #179](https://github.com/USEPA/Stormwater-Management-Model/pull/179)), has
none of the fork's fixes 1 to 27 except two (code reading; the branch was not built);
fixes 29 and 30 port two of its changes. For fix 4 it adopts pyswmm's two-term duration
formula without the tolerance, so some runs still lose their last second. For the outlet
case of fix 6 it takes a different route: a surcharged storage unit whose links give no
head response uses the surface-area update. It has no MASS inflow defect (fix 27), since
it converts the load once.

The branch also makes changes that neither pyswmm 5.2.4 nor the fork has. Each changes
results for the models it names:

- the Modified Horton cap on cumulative infiltration
    ([#59](https://github.com/USEPA/Stormwater-Management-Model/issues/59),
    [#158](https://github.com/USEPA/Stormwater-Management-Model/issues/158));
- the depth of a FREE or NORMAL outfall below an offset conduit
    ([#154](https://github.com/USEPA/Stormwater-Management-Model/issues/154));
- Manning's constant 1.486 in place of 1.49
    ([#70](https://github.com/USEPA/Stormwater-Management-Model/issues/70));
- custom elliptical pipe geometry
    ([#144](https://github.com/USEPA/Stormwater-Management-Model/issues/144));
- rain on a covered rain barrel
    ([#166](https://github.com/USEPA/Stormwater-Management-Model/issues/166));
- the maximum node depth written when results are averaged
    ([#188](https://github.com/USEPA/Stormwater-Management-Model/issues/188)).

## Known issues not yet fixed

- A surcharged junction, as opposed to a storage unit, whose links give no head
    response, such as one drained only by an outlet with a flat rating, still keeps its
    head under EXTRAN; fix 30 covers storage units, as EPA's 5.3 branch does.
- The SLOT step limit runs about 3 times stricter than needed in the test of fix 7, and
    the slot wave speed limit skips a conduit full at one end only.
- Dynamic wave conduit seepage larger than the inflow gives a 92 to 97% continuity
    error, even with one barrel
    ([USEPA#216](https://github.com/USEPA/Stormwater-Management-Model/issues/216)).
- Backflow through a conduit that holds water leaves a fixed pollutant mass unbooked,
    about the conduit's volume times the gap between the boundary's and the network's
    concentration. In a test model it is 4.7 lb, a quality continuity error of 0.76%,
    0.45%, and 0.16% for 1, 2, and 6 h of backflow. The mechanism is not yet found.
- Routing totals weight each step's rates over half of it and half of the next step, so
    a MASS inflow pulse confined to one step where the step size changes is booked
    differently from what moves.
- Fix 43 takes the mass it leaves uncounted off the external inflow total, even when a
    runoff or LID drain flow too small to count as water brought it.
- A node that is both one inlet's bypass node and another's capture node keeps one inlet
    flag, which can skip the capture node's overflow correction. This comes from reading
    the code and is not yet confirmed by a run.
- Under kinematic wave, an inlet that captures and returns flow in the same step nets
    the two, which is approximate when the street's and the sewer's concentrations
    differ.
- `START_DRY_DAYS` in `[OPTIONS]`, routing interface files, and climate files are read
    with `atof` or `sscanf`, which fix 44 leaves as they are, so they still accept
    non-finite numbers.
- A routing interface file's negative flow, as fix 39 writes for backflow, is booked as
    negative external inflow. A receiving node that holds no water cannot supply it, and
    the flow continuity error then reads about -1.0e9%.
- `NODESTATS` in `[REPORT]`, a keyword SWMM 5.2 means to ignore, matches `NODE` by
    prefix, so `NODESTATS YES` stops the run with ERROR 209 for an undefined object
    `YES`.
- The SI header of the Street Flow Summary leaves out the word `Count` above the inlet
    count column.

## References

- [V1] Rossman, L. A., and W. C. Huber (2016). *Storm Water Management Model Reference
    Manual, Volume I: Hydrology (Revised)*. EPA/600/R-15/162A.
- [V2] Rossman, L. A. (2017). *Storm Water Management Model Reference Manual, Volume II:
    Hydraulics*. EPA/600/R-17/111.
- [V2A] Rossman, L. A., and M. A. Simon (2022). *Addendum to the Storm Water Management
    Model Reference Manual, Volume II: Hydraulics*. U.S. EPA.
- [V3] Rossman, L. A., and W. C. Huber (2016). *Storm Water Management Model Reference
    Manual, Volume III: Water Quality*. EPA/600/R-16/093.
- [UM] Rossman, L. A., and M. A. Simon (2022). *Storm Water Management Model User's
    Manual, Version 5.2*. EPA/600/R-22/030.
- [HEC-22] Brown, S. A., J. D. Schall, J. L. Morris, C. L. Doherty, S. M. Stein, and J.
    C. Warner (2009, revised 2013). *Urban Drainage Design Manual*, Hydraulic
    Engineering Circular No. 22, 3rd ed. FHWA-NHI-10-009.
- [HDS-5] Schall, J. D., P. L. Thompson, S. M. Zerges, R. T. Kilgore, and J. L. Morris
    (2012). *Hydraulic Design of Highway Culverts*, 3rd ed. FHWA-HIF-12-026.
- [OH-CDSS] Ohio Department of Transportation. *Culvert Design Support System*, Figures
    4 to 7: corrugated metal and structural plate pipe-arch properties.
- [OR-HM] Oregon Department of Transportation (2014). *Hydraulics Manual*, Chapter 8,
    Appendix B: hydraulic properties of conduits.

[pr10]: https://github.com/cheginit/Stormwater-Management-Model/pull/10
[pr12]: https://github.com/cheginit/Stormwater-Management-Model/pull/12
[pr14]: https://github.com/cheginit/Stormwater-Management-Model/pull/14
[pr15]: https://github.com/cheginit/Stormwater-Management-Model/pull/15
[pr16]: https://github.com/cheginit/Stormwater-Management-Model/pull/16
[pr17]: https://github.com/cheginit/Stormwater-Management-Model/pull/17
[pr18]: https://github.com/cheginit/Stormwater-Management-Model/pull/18
