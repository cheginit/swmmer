The engine matches grate types exactly, so a `P_BAR-50x100` grate takes its own
splash-over curve where it took `P_BAR-50`'s, and a grate type followed by extra
characters stops with ERROR 205. An unknown placement keyword in `[INLET_USAGE]` stops
with ERROR 205 without reading past the engine's keyword list
([cheginit/Stormwater-Management-Model#9](https://github.com/cheginit/Stormwater-Management-Model/pull/9)).
