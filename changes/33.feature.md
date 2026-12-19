`SWMMInputGenerator` reads and writes SWMM 5.2 streets: the `[STREETS]` section, through
`streets` and `StreetDefaults`, and STREET cross-sections, whose Geom1 names a street.
It refuses a STREET cross-section on an orifice or weir or one naming an undefined
street, and street values SWMM would refuse or ignore.
