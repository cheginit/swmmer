"""Read the continuity errors, summary tables, and warnings of a SWMM report (``.rpt``).

Example::

    from swmmer import read_report, run_swmm

    rpt, _ = run_swmm("model.inp")
    report = read_report(rpt)
    report.continuity["flow_routing"]  # percent
    depth = report.tables["Node Depth Summary"]
    dict(zip(depth.names, depth.column(2)))  # node -> maximum depth
"""

from __future__ import annotations

__lazy_modules__ = ["numpy", "swmmer._paths"]

import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import numpy as np

from swmmer._paths import decode_name, decode_text, resolve_input_file

if TYPE_CHECKING:
    from pathlib import Path

    from numpy.typing import NDArray

_RULE = re.compile(rb"^\s*-{3,}\s*$")
_STARS = re.compile(rb"^\s*\*{3,}\s*$")
_TOKENS = re.compile(rb"\S+")
# Two fixed-width numbers that fill their fields, such as 9000.00120000.00.
_MERGED = re.compile(rb"(-?\d+\.\d{2})(-?\d+\.\d{2})|(-?\d+\.\d{3})(-?\d+\.\d{3})")
_ERROR_LINE = re.compile(rb"^\s*Continuity Error \(%\) \.+((?:\s+-?\d+\.\d+)+)\s*$")


def _cell_value(cell: str) -> float:
    """Parse a report cell: a number, or ``hr:min`` as hours.

    A balance error SWMM gives as a volume (``0.000 ltr``) and a velocity it caps
    (``>50.00``) are NaN.
    """
    if ":" in cell:
        hours, minutes = cell.split(":")
        return int(hours) + int(minutes) / 60
    if cell.startswith(">") or cell.endswith((" ltr", " gal")):
        return np.nan
    return float(cell)


@dataclass(frozen=True)
class ReportTable:
    """One summary table of a SWMM report, such as ``Node Depth Summary``.

    ``rows`` holds each row's cells after the element name, as printed; a
    ``days hr:min`` time is two cells, and a cell SWMM leaves blank, such as a
    weir's velocity in ``Link Flow Summary``, is None.  The header lines name the
    columns.
    """

    header: list[str]
    names: list[str]
    rows: list[list[str | None]]
    # Rows below the closing rule, such as ``System``: name -> cells.
    totals: dict[str, list[str | None]] = field(default_factory=dict)

    def column(self, index: int) -> NDArray[np.float64]:
        """Return cell ``index`` of every row as floats; an ``hr:min`` cell becomes hours.

        A blank cell becomes NaN.

        Raises
        ------
        ValueError
            If a cell in the column is not a number.

        """
        cells = [row[index] for row in self.rows]
        return np.array(
            [np.nan if cell is None else _cell_value(cell) for cell in cells], dtype=np.float64
        )


@dataclass(frozen=True)
class SWMMReport:
    """The parts of a SWMM report that :func:`read_report` reads."""

    # Percent continuity error of each quantity block: runoff_quantity, groundwater,
    # flow_routing.  Absent when the run skips that process.
    continuity: dict[str, float]
    # Percent continuity error of each pollutant, in the order of
    # SWMMResults.pollutant_names: runoff_quality and quality_routing.
    quality_continuity: dict[str, list[float]]
    tables: dict[str, ReportTable]
    warnings: list[str]


def _snake(title: str) -> str:
    """Turn ``Flow Routing Continuity`` into ``flow_routing``."""
    return "_".join(title.lower().split()[:-1])


def _text(line: bytes) -> str:
    return decode_text(line).strip()


def _starred(line: bytes) -> bool:
    """Whether ``line`` opens with a row of stars, as section banners do."""
    return line.lstrip().startswith(b"***")


def _continuity_errors(lines: list[bytes], start: int) -> list[float] | None:
    """Return the ``Continuity Error (%)`` values of the block that starts at ``start``."""
    for line in lines[start:]:
        if match := _ERROR_LINE.match(line):
            return [float(v) for v in match.group(1).split()]
        if _starred(line):
            break
    return None


def _tokens(line: bytes) -> list[tuple[int, int, bytes]]:
    """Split a row into ``(start, end, text)`` cells.

    Numbers that run together are split, and the unit SWMM prints at the end of a row
    after a node's balance error, when it gives the error as a volume, stays with its
    number.  The first cell, the element name, stays whole.
    """
    raw = list(_TOKENS.finditer(line))
    found: list[tuple[int, int, bytes]] = []
    for k, m in enumerate(raw):
        text = m.group()
        if k and (merged := _MERGED.fullmatch(text)):
            first, second = (part for part in merged.groups() if part is not None)
            middle = m.start() + len(first)
            found += [(m.start(), middle, first), (middle, m.end(), second)]
        elif (
            k == len(raw) - 1
            and text in {b"ltr", b"gal"}
            and len(found) > 1
            and found[-1][2][-1:].isdigit()
        ):
            start, end, number = found.pop()
            found.append((start, end, number + b" " + text))
        else:
            found.append((m.start(), m.end(), text))
    return found


def _ends(line: bytes, field: int) -> list[int]:
    """Return where each cell of ``line`` ends, as if its name fitted its field."""
    found = _tokens(line)
    shift = max(0, found[0][1] + 1 - field) if found and field else 0
    return [end - (shift if k else 0) for k, (_, end, _) in enumerate(found)]


def _cells(line: bytes, ends: list[int], field: int) -> list[str | None]:
    """Split a row and place each cell under the column of the table's fullest row.

    SWMM right-aligns numbers in fixed widths and leaves a cell blank where it does
    not apply, so a short row's cells end where the fullest row's do; the name
    stays first.
    """
    found = _tokens(line)
    if len(found) >= len(ends):
        return [decode_name(text) for _, _, text in found]
    cells: list[str | None] = [None] * len(ends)
    cells[0] = decode_name(found[0][2])
    row_ends = _ends(line, field)
    free = list(range(1, len(ends)))
    for i, (_, _, text) in enumerate(found[1:], start=1):
        # Leave a column for every cell still to place.
        still = len(found) - 1 - i
        column = min(free[: len(free) - still], key=lambda k: abs(ends[k] - row_ends[i]))
        cells[column] = decode_name(text)
        free = [k for k in free if k > column]
    return cells


def _read_table(lines: list[bytes], start: int) -> tuple[ReportTable, int] | None:
    """Read the table under the title at ``lines[start]``; return it and the line after it.

    Result tables put their header between two rules; input summaries put it above
    a single rule.  Returns None for a section without a dashed table, such as
    Analysis Options.
    """
    i = start + 2  # past the title's closing stars
    above: list[bytes] = []
    while i < len(lines) and not _RULE.match(lines[i]):
        if _starred(lines[i]):
            return None
        above.append(lines[i])
        i += 1
    if i == len(lines):
        return None  # a closing note such as "No conduits were surcharged."
    end = i + 1
    while end < len(lines) and lines[end].strip():
        end += 1
    block = lines[i + 1 : end]
    rules = [k for k, line in enumerate(block) if _RULE.match(line)]
    if rules:
        header, body = block[: rules[0]], block[rules[0] + 1 :]
    else:
        header, body = [line for line in above if line.strip()], block
    names: list[str] = []
    rows: list[list[str | None]] = []
    totals: dict[str, list[str | None]] = {}
    lines_in = [line for line in body if not _RULE.match(line)]
    # Where cells start after a name that fits its field; a longer name pushes its
    # row right by as much as it overruns.
    field = min(
        (found[1][0] for line in lines_in if len(found := _tokens(line)) > 1),
        default=0,
    )
    full = max(lines_in, key=lambda line: len(_tokens(line)), default=b"")
    ends = _ends(full, field)
    below_rule = False
    for line in body:
        if _RULE.match(line):
            below_rule = True
            continue
        cells = _cells(line, ends, field)
        if below_rule:
            totals[cells[0] or ""] = cells[1:]
        else:
            names.append(cells[0] or "")
            rows.append(cells[1:])
    return ReportTable([_text(line) for line in header], names, rows, totals), end


def read_report(path: str | Path) -> SWMMReport:
    """Read the continuity errors, summary tables, and warnings of a SWMM report.

    Parameters
    ----------
    path : str or Path
        The ``.rpt`` file that :func:`run_swmm` returns.

    Returns
    -------
    SWMMReport
        ``continuity`` maps each quantity block (``runoff_quantity``,
        ``groundwater``, ``flow_routing``) to its percent error, and
        ``quality_continuity`` maps ``runoff_quality`` and ``quality_routing`` to
        each pollutant's, in the order of ``SWMMResults.pollutant_names``.  ``tables`` maps each summary title to its rows, and
        ``warnings`` lists the WARNING lines.

    Raises
    ------
    FileNotFoundError
        If ``path`` does not exist.

    """
    lines = resolve_input_file(path, what="SWMM report file").read_bytes().splitlines()
    continuity: dict[str, float] = {}
    quality: dict[str, list[float]] = {}
    tables: dict[str, ReportTable] = {}
    warnings = [_text(line) for line in lines if line.lstrip().startswith(b"WARNING")]
    i = 1
    while i < len(lines) - 1:
        if not (_starred(lines[i - 1]) and _starred(lines[i + 1])):
            i += 1
            continue
        title = re.split(r"\s{2,}", _text(lines[i]))[0]
        if title.endswith("Continuity"):
            if (errors := _continuity_errors(lines, i + 2)) is not None:
                if "Quality" in title:
                    # Five pollutants per block, in [POLLUTANTS] order.  The banner's
                    # names are not read: SWMM prints one longer than 14 characters
                    # flush against the one before it.
                    quality.setdefault(_snake(title), []).extend(errors)
                else:
                    continuity[_snake(title)] = errors[0]
            i += 2
        elif _STARS.match(lines[i - 1]) and (parsed := _read_table(lines, i)):
            tables[title], i = parsed
        else:
            i += 2
    return SWMMReport(continuity, quality, tables, warnings)
