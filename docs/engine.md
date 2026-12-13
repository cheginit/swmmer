---
title: Engine changes
---

# Engine changes

swmmer bundles a SWMM 5.2.4 engine built from the
[cheginit fork](https://github.com/cheginit/Stormwater-Management-Model) of
[pyswmm's engine](https://github.com/pyswmm/Stormwater-Management-Model). This page
lists every change in the fork that can make a result differ from pyswmm's SWMM 5.2.4,
so you know which models give different numbers and why.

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
1. **The fork's `develop`**, which adds the 27 fixes below. swmmer 0.3.0 ships commit
    [`eae565e`](https://github.com/cheginit/Stormwater-Management-Model/commit/eae565e).

None of the fork's fixes is in a pyswmm or EPA release yet. Where an upstream issue
reports the defect, the entry links it.

## What to expect

Each fix changes results only for models with the features in the third column. Across
pyswmm's regression suite of 34 models (`swmm-nrtestsuite` v3.3.0), the fork gives the
same binary output as pyswmm's engine for 31; `extran_6`, `Example_4`, and `rain_garden`
change through fixes 5 and 19. Report text changes in 21 of the models, through fixes 1,
5, 8, and 17.

| #   | Fix                                      | Your model is affected if it has                                                              | PR  |
| --- | ---------------------------------------- | --------------------------------------------------------------------------------------------- | --- |
| 1   | Adverse conduits reversed twice          | dynamic wave and a conduit drawn uphill                                                       | #2  |
| 2   | Weir divider flow units                  | a WEIR divider in flow units other than CFS or CMS, or with equal minimum and full weir flows | #2  |
| 3   | Tidal outfall time                       | a TIDAL outfall                                                                               | #2  |
| 4   | Run duration loses a second              | a duration that rounding puts just below a second                                             | #2  |
| 5   | Overflow at flood onset                  | dynamic wave and nodes that flood                                                             | #2  |
| 6   | Outlets in the surcharged head update    | EXTRAN surcharge and an outlet at a surcharged node                                           | #2  |
| 7   | Variable step of full SLOT conduits      | SLOT surcharge, variable step, and full conduits                                              | #2  |
| 8   | Stability tables in the report           | dynamic wave (report and node statistics only)                                                | #2  |
| 9   | RECT_ROUND hydraulic radius              | RECT_ROUND conduits flowing in their rounded bottom                                           | #2  |
| 10  | Force main full section factor           | FORCE_MAIN conduits                                                                           | #2  |
| 11  | Mitered culvert slope term               | culvert codes 5, 37, or 46                                                                    | #2  |
| 12  | Last transect at the end of the file     | `[TRANSECTS]` as the last section of the input                                                | #1  |
| 13  | Transects finished twice                 | an empty `[TRANSECTS]` after the last transect                                                | #1  |
| 14  | Split `[TRANSECTS]` sections             | transects split over more than one section                                                    | #1  |
| 15  | Roughness after a meander factor         | an `NC` line with a zero channel value after a meandering transect                            | #1  |
| 16  | Curve Number inter-event time            | CURVE_NUMBER infiltration and ponded water                                                    | #2  |
| 17  | Dried-out pollutant mass                 | pollutants and nodes or links that dry out                                                    | #2  |
| 18  | Pollutant in evaporating ponded water    | pollutants in rain or runon and surface evaporation                                           | #2  |
| 19  | Chained subcatchment runoff              | runoff routed to another subcatchment or LID drains                                           | #2  |
| 20  | Storage curve starting above zero depth  | a TABULAR storage curve whose first depth is above 0                                          | #2  |
| 21  | One-entry storage curve                  | a TABULAR storage curve with one entry                                                        | #2  |
| 22  | Area past a shrinking curve's last entry | a storage curve whose area falls at its end                                                   | #1  |
| 23  | SI bottom area of analytical storage     | SI units, storage seepage, and an analytical shape                                            | #1  |
| 24  | Paraboloid storage seepage               | PARABOLOID storage with seepage                                                               | #1  |
| 25  | Exfiltration bank area above the peak    | storage seepage and a curve whose area falls                                                  | #2  |
| 26  | Conduit losses with several barrels      | dynamic wave, several barrels, and conduit seepage or evaporation                             | #2  |
| 27  | MASS inflows converted twice             | a MASS inflow in `[INFLOWS]`                                                                  | #3  |

PR #1 is
[cheginit/Stormwater-Management-Model#1](https://github.com/cheginit/Stormwater-Management-Model/pull/1),
PR #2 is
[cheginit/Stormwater-Management-Model#2](https://github.com/cheginit/Stormwater-Management-Model/pull/2),
and PR #3 is
[cheginit/Stormwater-Management-Model#3](https://github.com/cheginit/Stormwater-Management-Model/pull/3).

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
fork 2.95%. This does not resolve the case reported in USEPA#210. Its reporter describes
an outlet that throttles the flow to at most 0.4 m³/s, which is a rating flat at the
surcharged head, so $\partial Q/\partial h = 0$ and the head still sticks. The same test
model with a rating flat at 0.4 m³/s gives -177.5% on both pyswmm and the fork; a rating
that rises only to 0.41 m³/s at 30 m gives 4.6% on the fork.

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
7-7\], and the engine caps evaporation and seepage together. It computes the loss rate
for one barrel, but under dynamic wave it capped that rate with the volume of all
barrels, so a barrel could lose more water than it held and its volume oscillated. The
fork caps it with $V/(N\Delta t)$ for $N$ barrels. Test: two barrels with twice the
inflow of one must hold twice its volume. pyswmm 1065.4 ft³ against 2 × 5.45, fork 70.24
= 2 × 35.12.
[USEPA PR #234](https://github.com/USEPA/Stormwater-Management-Model/pull/234) proposes
the same cap.

## External inflows

**27. MASS inflows converted twice** (`inflow.c`). A MASS external inflow gives a load
$W$ in the pollutant's mass units per second [UM], and the engine carries loads as
concentration times flow, (mass/L)(ft³/s), so the load is divided once by 28.317 L/ft³.
pyswmm divided it in the `[INFLOWS]` reader and again in `inflow_validate`, which
`inflow_setExtInflow` calls, so every MASS inflow read from an input file was 28.317
times too small. Test: 28.317 mg/s into a steady 1 cfs dry weather flow must mix to
$C = W/(Q \cdot 28.317\ \text{L/ft}^3) = 1$ mg/L. pyswmm 0.0353 mg/L, fork 1.000 mg/L.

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
none of the fork's 27 fixes except two (code reading; the branch was not built). For fix
4 it adopts pyswmm's two-term duration formula without the tolerance, so some runs still
lose their last second. For the outlet case of fix 6 it takes a different route: a
surcharged storage unit whose links give no head response uses the surface-area update.
It has no MASS inflow defect (fix 27), since it converts the load once.

The branch also makes changes that neither pyswmm 5.2.4 nor the fork has, each of which
changes results for the models it names: the Modified Horton cap on cumulative
infiltration ([#59](https://github.com/USEPA/Stormwater-Management-Model/issues/59),
[#158](https://github.com/USEPA/Stormwater-Management-Model/issues/158)), the depth of a
FREE or NORMAL outfall below an offset conduit
([#154](https://github.com/USEPA/Stormwater-Management-Model/issues/154)), routing in a
model without links
([#149](https://github.com/USEPA/Stormwater-Management-Model/issues/149)), Manning's
constant 1.486 in place of 1.49
([#70](https://github.com/USEPA/Stormwater-Management-Model/issues/70)), custom
elliptical pipe geometry
([#144](https://github.com/USEPA/Stormwater-Management-Model/issues/144)), rain on a
covered rain barrel
([#166](https://github.com/USEPA/Stormwater-Management-Model/issues/166)), and the
maximum node depth written when results are averaged
([#188](https://github.com/USEPA/Stormwater-Management-Model/issues/188)).

## Known issues not yet fixed

- A flat outlet rating curve ($\partial Q/\partial h = 0$), such as the throttled outlet
    in [USEPA#210](https://github.com/USEPA/Stormwater-Management-Model/issues/210),
    still keeps a surcharged node's head under EXTRAN (fix 6). EPA's 5.3 work branch
    falls back to the surface-area update when a surcharged storage unit has no
    head-dependent outflow, which would cover this case (code reading).
- A model with nodes but no links skips flow routing altogether
    ([USEPA#149](https://github.com/USEPA/Stormwater-Management-Model/issues/149)). A
    storage unit fed 1 cfs for an hour, with seepage and an unconnected outfall, books
    0.083 acre-ft of inflow and never stores or exfiltrates it: a 100% continuity error.
    EPA's 5.3 work branch routes such models.
- The SLOT step limit runs about 3 times stricter than needed in the test of fix 7, and
    the slot wave speed limit skips a conduit full at one end only.
- Dynamic wave conduit seepage larger than the inflow gives a 92 to 97% continuity
    error, even with one barrel
    ([USEPA#216](https://github.com/USEPA/Stormwater-Management-Model/issues/216)).
- 14 of the 102 arch pipe size codes (18 to 21, 23, 32 to 35, 45 to 48, and 79) tabulate
    a full hydraulic radius above $\sqrt{A/(4\pi)}$, the largest any section of area $A$
    can have, by up to 7% after allowing for rounding in the table. Correcting them
    needs the published table.
- Snowpack melt values (`imelt`) are never initialized: `snow_initSnowpack` sets every
    other field of a snowpack that comes from `malloc`. With a zero-area snow surface
    the melt term reads leftover memory;
    [USEPA PR #237](https://github.com/USEPA/Stormwater-Management-Model/pull/237)
    reports NaN runoff in about 2% of Linux runs and none on macOS, where new blocks
    come zeroed.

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
- [HDS-5] Schall, J. D., P. L. Thompson, S. M. Zerges, R. T. Kilgore, and J. L. Morris
    (2012). *Hydraulic Design of Highway Culverts*, 3rd ed. FHWA-HIF-12-026.
