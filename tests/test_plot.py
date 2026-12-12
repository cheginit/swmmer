"""Behavioral tests for swmmer.plot (parsing + matplotlib rendering)."""

from __future__ import annotations

import re
from pathlib import Path

import matplotlib as mpl
import pytest

mpl.use("Agg")  # headless, no display needed
import matplotlib.pyplot as plt

from swmmer import plot

_INP = Path(__file__).parent / "data" / "swmmer" / "test_example1.inp"


def test_read_inp_keeps_latin1_names_that_results_read(tmp_path):
    from swmmer import SWMMResults, run_swmm

    inp = tmp_path / "latin1.inp"
    text = re.sub(r"(?<!\S)23(?!\S)", "R\u00dcB", _INP.read_text())
    text = re.sub(r"(?<!\S)24(?!\S)", "R\u00d6B", text)
    inp.write_bytes(text.encode("latin-1"))
    data = plot.read_inp(inp)
    _, out = run_swmm(inp)
    with SWMMResults(out) as res:
        assert {"R\u00dcB", "R\u00d6B"} <= set(data.nodes)
        assert set(data.nodes) == set(res.node_names)


@pytest.mark.parametrize(
    "comment",
    [
        # A Latin-1 byte in a comment leaves the UTF-8 name on the same line alone.
        b"\xfc",
        # Latin-1 0x85 is a line break to str.splitlines, but not to SWMM.
        b"\x85100 200 300",
    ],
)
def test_read_inp_decodes_names_apart_from_comments(tmp_path, comment):
    inp = tmp_path / "mixed.inp"
    name = "Pr\u00e9".encode()
    inp.write_bytes(
        b"[JUNCTIONS]\n" + name + b" 0 1 ; " + comment + b"\n"
        b"[COORDINATES]\n" + name + b" 1 2 ; " + comment + b"\n"
    )
    data = plot.read_inp(inp)
    assert list(data.nodes) == ["Pr\u00e9"]


def test_read_inp_refuses_two_names_that_decode_alike(tmp_path):
    inp = tmp_path / "mixed.inp"
    # The UTF-8 and the Latin-1 bytes of one name.
    inp.write_bytes(b"[JUNCTIONS]\nPr\xc3\xa9 0 1\nPr\xe9 5 6\n")
    with pytest.raises(ValueError, match="decode to the name"):
        plot.read_inp(inp)


@pytest.fixture
def data() -> plot.InpData:
    return plot.read_inp(_INP)


def test_read_inp_geometry(data: plot.InpData):
    assert len(data.subcatchments) == 8
    assert len(data.nodes) == 14
    assert len(data.links) == 13
    # the single outfall (node 18) is typed and carries coordinates
    outfalls = [n for n, s in data.nodes.items() if s["node_type"] == "outfall"]
    assert outfalls == ["18"]
    node = data.nodes["18"]
    assert {"x", "y", "elevation", "node_type", "depth_max"} <= node.keys()
    # every conduit gets a polyline (its two end coordinates at least)
    assert all(len(link["vertices"]) >= 2 for link in data.links.values())
    # subcatchment polygons parsed from the [Polygons] section
    assert any(s["polygon"] for s in data.subcatchments.values())


def test_read_inp_accepts_str_path():
    assert plot.read_inp(str(_INP)).nodes


def test_read_inp_missing_file_raises(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        plot.read_inp(tmp_path / "nope.inp")


def test_plot_network_default(data: plot.InpData):
    fig, ax = plot.plot_network(data)
    assert isinstance(fig, plt.Figure)
    # subcatchment patches, conduit lines and node scatters are all drawn
    assert ax.collections
    assert ax.get_title()
    plt.close(fig)


def test_plot_network_accepts_path():
    fig, ax = plot.plot_network(_INP, labels=True, show_subcatchments=False)
    assert ax.collections
    plt.close(fig)


def test_plot_network_value_overlays_add_colorbars(data: plot.InpData):
    node_v = dict.fromkeys(data.nodes, 1.0)
    link_v = dict.fromkeys(data.links, 2.0)
    sub_v = dict.fromkeys(data.subcatchments, 3.0)
    fig, _ax = plot.plot_network(
        data, node_values=node_v, link_values=link_v, subcatch_values=sub_v
    )
    # each value overlay adds a colorbar axes, so the figure has extra axes
    assert len(fig.axes) > 1
    plt.close(fig)


def test_plot_network_reuses_given_ax(data: plot.InpData):
    fig, ax = plt.subplots()
    out_fig, out_ax = plot.plot_network(data, ax=ax)
    assert out_ax is ax
    assert out_fig is fig
    plt.close(fig)


def test_plot_profile(data: plot.InpData):
    outfall = next(n for n, s in data.nodes.items() if s["node_type"] == "outfall")
    downstream = {link["to_node"] for link in data.links.values()}
    headwater = next(
        link["from_node"] for link in data.links.values() if link["from_node"] not in downstream
    )
    fig, ax = plot.plot_profile(data, headwater, outfall)
    assert ax.lines  # ground / invert lines
    assert outfall in ax.get_title()
    plt.close(fig)


def test_plot_profile_no_path_raises(data: plot.InpData):
    with pytest.raises(ValueError, match="no downstream path"):
        plot.plot_profile(data, "18", "9")  # outfall has no downstream path to a headwater


def test_downstream_path_trivial(data: plot.InpData):
    assert plot._downstream_path(data, "18", "18") == ["18"]


_CHANNEL_INP = """\
[JUNCTIONS]
J1 10 3
[OUTFALLS]
O1 9 FREE
[CONDUITS]
C1 J1 O1 100 0.01 0 0
[XSECTIONS]
C1 IRREGULAR T1
[COORDINATES]
J1 0 0
O1 100 0
"""


def test_read_inp_skips_irregular_xsections(tmp_path: Path):
    inp = tmp_path / "channel.inp"
    inp.write_text(_CHANNEL_INP)
    data = plot.read_inp(inp)
    assert data.xsections == {}
    fig, _ = plot.plot_profile(data, "J1", "O1")
    plt.close(fig)


def test_plot_profile_names_nodes_without_coordinates(tmp_path: Path):
    inp = tmp_path / "nocoords.inp"
    inp.write_text(_CHANNEL_INP.replace("O1 100 0\n", "").replace("IRREGULAR T1", "CIRCULAR 1"))
    with pytest.raises(ValueError, match="O1"):
        plot.plot_profile(inp, "J1", "O1")


def test_read_inp_does_not_read_numeric_transect_or_street_ids_as_heights(tmp_path: Path):
    inp = tmp_path / "ids.inp"
    inp.write_text(
        _CHANNEL_INP.replace(
            "C1 IRREGULAR T1", "C1 IRREGULAR 101\nC2 STREET 5\nC3 CIRCULAR 1.5 0 0 0"
        )
    )
    assert plot.read_inp(inp).xsections == {"C3": {"shape": "CIRCULAR", "height": 1.5}}


def _two_node_inp(tmp_path, offsets, mode="DEPTH"):
    path = tmp_path / "pipe.inp"
    path.write_text(
        f"[OPTIONS]\nLINK_OFFSETS {mode}\n"
        "[JUNCTIONS]\nJ1 10 3\n[OUTFALLS]\nJ2 8 FREE NO\n"
        f"[CONDUITS]\nC1 J1 J2 100 0.01 {offsets}\n"
        "[XSECTIONS]\nC1 CIRCULAR 1 0 0 0 1\n"
        "[COORDINATES]\nJ1 0 0\nJ2 100 0\n"
    )
    return path


@pytest.mark.parametrize(
    ("offsets", "mode", "ends"),
    [("1 0.5", "DEPTH", [11.0, 8.5]), ("10.5 *", "ELEVATION", [10.5, 8.0])],
)
def test_profile_draws_pipes_at_their_offset_inverts(tmp_path, offsets, mode, ends):
    _, ax = plot.plot_profile(_two_node_inp(tmp_path, offsets, mode), "J1", "J2")
    line = next(ln for ln in ax.get_lines() if ln.get_label() == "pipe invert")
    assert list(line.get_ydata()) == ends
    plt.close("all")


def test_profile_draws_a_pump_at_its_node_inverts(tmp_path):
    path = tmp_path / "pump.inp"
    path.write_text(
        "[OPTIONS]\nLINK_OFFSETS ELEVATION\n"
        "[JUNCTIONS]\nJ 10 3\nW 9 3\n[OUTFALLS]\nO 8 FREE NO\n"
        "[CONDUITS]\nC J W 100 0.01 * *\n[PUMPS]\nP W O *\n"
        "[COORDINATES]\nJ 0 0\nW 100 0\nO 200 0\n"
    )
    _, ax = plot.plot_profile(path, "J", "O")
    # A pump has no offsets, so it runs between the node inverts.
    pipes = [
        ln.get_ydata()
        for ln in ax.get_lines()
        if ln.get_linestyle() == "-" and ln.get_color() == "k"
    ]
    assert [list(y) for y in pipes] == [[10.0, 9.0], [9.0, 8.0]]
    plt.close("all")


@pytest.mark.parametrize(("units", "height"), [("CMS", 11 * 0.0254), ("CFS", 11 / 12)])
def test_a_standard_arch_size_is_drawn_at_its_height(tmp_path, units, height):
    path = tmp_path / "arch.inp"
    path.write_text(
        f"[OPTIONS]\nFLOW_UNITS {units}\n[XSECTIONS]\nA ARCH 1 0 0 0\nB ARCH 1.5 2 0 0\n"
    )
    xsections = plot.read_inp(path).xsections
    assert xsections["A"]["height"] == pytest.approx(height)
    assert xsections["B"]["height"] == 1.5


def test_node_colors_share_one_scale(data: plot.InpData):
    values = {name: float(i) for i, name in enumerate(data.nodes)}
    _, ax = plot.plot_network(data, node_values=values)
    limits = {c.get_clim() for c in ax.collections if c.get_array() is not None}
    assert limits == {(0.0, float(len(values) - 1))}
    plt.close("all")


def test_read_inp_skips_inline_comments_and_joins_repeated_sections(tmp_path):
    path = tmp_path / "model.inp"
    path.write_text(
        "[JUNCTIONS]\nJ1 10 3 ; 7 7 7\n[COORDINATES]\nJ1 0 0\nJ2 1 1\n[JUNCTIONS]\nJ2 9 2\n"
    )
    data = plot.read_inp(path)
    assert set(data.nodes) == {"J1", "J2"}
    assert data.nodes["J1"]["depth_max"] == 3
