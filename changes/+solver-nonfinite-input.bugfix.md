The engine stops with `ERROR 211: invalid number` on `nan`, `inf`, or an overflowing
number such as `1e400` in an input file's numeric fields other than `START_DRY_DAYS`,
where it ran to `nan` results
([cheginit/Stormwater-Management-Model#17](https://github.com/cheginit/Stormwater-Management-Model/pull/17)).
