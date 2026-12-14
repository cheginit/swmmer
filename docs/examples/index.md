# Examples

Each notebook runs EPA SWMM models with the bundled SWMM solver and shows one part of
what SWMMer does.

To run the notebooks locally, install the dev environment and execute them:

```bash
pixi install -e dev
pixi r nb-run
```

<div class="grid cards" markdown>

- [![Run, plot, and analyze a SWMM model](images/example.png){ loading=lazy }](example.md "Run, plot, and analyze a SWMM model")
    **Run, plot, and analyze a SWMM model**: read EPA Example 1, run it, plot the
    network, hydrographs, and a long profile, and map the results.

- [![Build a model and size a pond for a design storm](images/design_storm.png){ loading=lazy }](design_storm.md "Build a model and size a pond for a design storm")
    **Build a model and size a pond for a design storm**: write a model from scratch,
    drive it with NRCS Type II and III storms, and check the pond's attenuation.

- [![Edit an existing model and compare scenarios](images/scenarios.png){ loading=lazy }](scenarios.md "Edit an existing model and compare scenarios")
    **Edit an existing model and compare scenarios**: read an `.inp`, write it back
    unchanged, and compare aged pipes, an upsized pipe, and more development.

- [![Track pollutants from washoff, dry weather flow, and a point load](images/water_quality.png){ loading=lazy }](water_quality.md "Track pollutants from washoff, dry weather flow, and a point load")
    **Track pollutants from washoff, dry weather flow, and a point load**: add a dry
    weather flow and a point load at one node, plot pollutographs, and check the outfall
    loads against the added mass.

</div>
