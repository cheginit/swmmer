"""Read INP files into SWMMInputGenerator and write the same model back."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest

from swmmer import SWMMInputGenerator, run_swmm
from swmmer.defaults import OrificeDefaults, WeirDefaults

_EXAMPLE1 = Path(__file__).parent / "data" / "swmmer" / "test_example1.inp"
_ENGINE_MODELS = (
    Path(__file__).parents[1] / "extern" / "Stormwater-Management-Model" / "tests" / "solver"
)
# Models the reader refuses, with the reason, and ones that need another run's hot start.
_REFUSED = {
    "link_constantinflow.inp": "has 11 values",
    "storage_exfil_si.inp": "the generator writes FUNCTIONAL or TABULAR",
}
_NOT_STANDALONE = {"Simulation3.inp", "fx-quality_outfall_held_mass_use.inp"}
# Models the engine rejects on purpose, with the error each raises.
_ENGINE_REJECTS = {
    "fx-nodes_weir_divider_dynwave.inp": "ERROR 137",
    "fx-nodes_weir_divider_equal_flows.inp": "ERROR 137",
    "fx-nodes_weir_divider_gpm_equal_flows.inp": "ERROR 137",
}
# Models the generator reads but refuses to write, with the reason.
_WRITE_REFUSED = {
    "fx-inlet_placement_unknown.inp": "placement 'BOGUS'",
    "fx-input_nonfinite_numbers.inp": "a column holds nan",
}


def _engine_models() -> list[Path]:
    return sorted(
        p
        for p in _ENGINE_MODELS.rglob("*.inp")
        if p.name not in {*_REFUSED, *_NOT_STANDALONE, *_ENGINE_REJECTS, *_WRITE_REFUSED}
    )


def _copy(model: Path, tmp_path: Path) -> Path:
    """Copy the model's folder, so files it names by relative path come along."""
    shutil.copytree(model.parent, tmp_path, dirs_exist_ok=True)
    return tmp_path / model.name


@pytest.mark.usefixtures("engine")
@pytest.mark.parametrize(
    "model", [_EXAMPLE1, *_engine_models()], ids=lambda p: f"{p.parent.name}/{p.name}"
)
def test_a_read_model_writes_back_to_the_same_results(model, tmp_path, monkeypatch):
    # SWMM opens files such as an LID report from the working directory.
    monkeypatch.chdir(tmp_path)
    original = _copy(model, tmp_path)
    copy = SWMMInputGenerator.from_inp(original).generate(tmp_path / "roundtrip.inp")
    _, out_original = run_swmm(original)
    _, out_copy = run_swmm(copy)
    assert out_copy.read_bytes() == out_original.read_bytes()
    # Reading the written file again writes it unchanged.
    again = SWMMInputGenerator.from_inp(copy).generate(tmp_path / "again.inp")
    assert again.read_text() == copy.read_text()


@pytest.mark.usefixtures("engine")
@pytest.mark.parametrize(("name", "error"), _ENGINE_REJECTS.items())
def test_a_model_the_engine_rejects_is_still_rejected_once_written(name, error, tmp_path):
    model = next(_ENGINE_MODELS.rglob(name), None)
    if model is None:
        pytest.skip("the engine submodule is not checked out")
    copy = SWMMInputGenerator.from_inp(model).generate(tmp_path / "roundtrip.inp")
    with pytest.raises(RuntimeError, match=error):
        run_swmm(copy)


@pytest.mark.parametrize(("name", "reason"), _WRITE_REFUSED.items())
def test_a_model_the_generator_would_not_write_raises(name, reason, tmp_path):
    model = next(_ENGINE_MODELS.rglob(name), None)
    if model is None:
        pytest.skip("the engine submodule is not checked out")
    with pytest.raises(ValueError, match=reason):
        SWMMInputGenerator.from_inp(model).generate(tmp_path / "roundtrip.inp")


def test_engine_models_are_found():
    if not _ENGINE_MODELS.is_dir():
        pytest.skip("the engine submodule is not checked out")
    assert len(_engine_models()) >= 20


@pytest.mark.parametrize(("name", "reason"), _REFUSED.items())
def test_data_the_generator_cannot_hold_raises(name, reason):
    model = next(_ENGINE_MODELS.rglob(name), None)
    if model is None:
        pytest.skip("the engine submodule is not checked out")
    with pytest.raises(ValueError, match=reason):
        SWMMInputGenerator.from_inp(model)


def test_unknown_option_raises(tmp_path):
    model = tmp_path / "model.inp"
    model.write_text(
        _EXAMPLE1.read_text().replace("[OPTIONS]\n", "[OPTIONS]\nIGNORE_RAINFALL YES\n")
    )
    with pytest.raises(ValueError, match="IGNORE_RAINFALL"):
        SWMMInputGenerator.from_inp(model)


def test_comments_and_latin1_names_are_read(tmp_path):
    text = re.sub(r"(?<!\S)23(?!\S)", "R\u00dcB", _EXAMPLE1.read_text())
    # An inline comment on the junction row, holding a byte of its own.
    text = re.sub(r"(?m)^(R\u00dcB .*)$", "\\1 ; note \u00e9", text, count=1)
    model = tmp_path / "model.inp"
    model.write_bytes(text.encode("latin-1"))
    gen = SWMMInputGenerator.from_inp(model)
    original = SWMMInputGenerator.from_inp(_EXAMPLE1)
    assert gen.junctions["R\u00dcB"] == original.junctions["23"]
    ends = {(c["InletNode"], c["OutletNode"]) for c in gen.conduits.values()}
    assert any("R\u00dcB" in pair for pair in ends)


def test_transects_and_quoted_files_round_trip(tmp_path):
    gen = SWMMInputGenerator(
        options=SWMMInputGenerator.from_inp(_EXAMPLE1).options,
        conduits={"C1": {"InletNode": "J1", "OutletNode": "O1", "Length": 100.0}},
        xsections={"C1": {"Shape": "IRREGULAR", "Geom1": "T1"}},
        transects={
            "T1": {
                "Nleft": 0.05,
                "Nright": 0.05,
                "Nchannel": 0.03,
                "Xleft": 2.0,
                "Xright": 8.0,
                "Lfactor": 1.5,
                "Wfactor": 1.2,
                "Eoffset": 0.5,
                "Stations": [0.0, 2.0, 4.0, 6.0, 8.0, 10.0],
                "Elevations": [2.0, 1.0, 0.0, 0.0, 1.0, 2.0],
            }
        },
        timeseries={"TS1": {"File": "rain series.dat"}},
    )
    read = SWMMInputGenerator.from_inp(gen.generate(tmp_path / "model.inp"))
    assert read.transects["T1"] == gen.transects["T1"]
    assert read.timeseries == {"TS1": {"File": "rain series.dat"}}


def _model(tmp_path: Path, text: str | bytes) -> Path:
    path = tmp_path / "model.inp"
    path.write_bytes(text.encode("latin-1") if isinstance(text, str) else text)
    return path


def test_two_names_that_decode_alike_raise(tmp_path):
    model = _model(tmp_path, b"[OUTFALLS]\nPr\xc3\xa9 1 FREE NO\nPr\xe9 2 FREE NO\n")
    with pytest.raises(ValueError, match="decode to"):
        SWMMInputGenerator.from_inp(model)


@pytest.mark.parametrize(
    "text",
    [
        "[OUTFALLS]\nO1 1 FREE NO\nO1 2 FREE NO\n",
        "[INFLOWS]\nJ TSS TS\nJ TSS TS2\n",
        "[DWF]\nJ FLOW 1\nJ FLOW 2\n",
    ],
)
def test_a_repeated_name_raises(tmp_path, text):
    with pytest.raises(ValueError, match="twice"):
        SWMMInputGenerator.from_inp(_model(tmp_path, text))


def test_a_node_reads_one_inflow_per_constituent(tmp_path):
    text = '[INFLOWS]\nJ FLOW "" FLOW 1.0 1.0 2.5\nJ TSS TS MASS 0.5\n'
    gen = SWMMInputGenerator.from_inp(_model(tmp_path, text))
    assert gen.inflows["J"]["FLOW"]["Baseline"] == 2.5
    assert gen.inflows["J"]["TSS"] == {"TimeSeries": "TS", "Type": "MASS", "Mfactor": 0.5}


def test_a_node_reads_one_dwf_per_constituent(tmp_path):
    gen = SWMMInputGenerator.from_inp(_model(tmp_path, "[DWF]\nJ FLOW 1.0 P1\nJ TSS 10\n"))
    assert gen.dwf["J"] == {
        "FLOW": {"Baseline": 1.0, "Patterns": "P1"},
        "TSS": {"Baseline": 10.0, "Patterns": ""},
    }


def test_quoted_names_match_unquoted_ones(tmp_path):
    text = '[CONDUITS]\nC J1 O1 100 0.01 0 0\n[XSECTIONS]\n"C" CIRCULAR 1 0 0 0\n'
    gen = SWMMInputGenerator.from_inp(_model(tmp_path, text))
    assert set(gen.xsections) == {"C"}


def test_passthrough_text_decodes_names_as_modeled_sections_do(tmp_path):
    text = b"[DIVIDERS]\nPr\xc3\xa9 0 C1 CUTOFF 0 ; \xe9\n[CONDUITS]\nC1 Pr\xc3\xa9 O1 1 0.01 0 0\n"
    gen = SWMMInputGenerator.from_inp(_model(tmp_path, text))
    assert gen.conduits["C1"]["InletNode"] == "Pr\u00e9"
    assert gen.extra_sections["DIVIDERS"].startswith("Pr\u00e9 0 C1 CUTOFF 0 ; \u00e9")


def test_an_option_left_to_swmm_stays_unwritten(tmp_path):
    text = "[OPTIONS]\nSTART_DATE 01/01/2020\nEND_DATE 01/02/2020\n"
    gen = SWMMInputGenerator.from_inp(_model(tmp_path, text))
    written = gen.generate(tmp_path / "out.inp").read_text()
    assert "END_TIME" not in written
    assert "SURCHARGE_METHOD" not in written


@pytest.mark.parametrize(
    ("text", "match"),
    [
        ("[RAINGAGES]\nG INTENSITY 1:00 1 FILE rain.dat 1 IN 01/02/2000\n", "source values"),
        ("[INFILTRATION]\nS 3 0.5 0.2 GREEN_AMPT\n", "its own method"),
    ],
)
def test_rows_the_generator_cannot_write_raise(tmp_path, text, match):
    with pytest.raises(ValueError, match=match):
        SWMMInputGenerator.from_inp(_model(tmp_path, text))


def test_a_pollutant_inflow_without_a_type_is_a_concentration(tmp_path):
    gen = SWMMInputGenerator.from_inp(_model(tmp_path, "[INFLOWS]\nJ TSS TS\n"))
    assert gen.inflows["J"]["TSS"]["Type"] == "CONCEN"


def test_a_quoted_name_collides_like_an_unquoted_one(tmp_path):
    model = _model(tmp_path, b'[TIMESERIES]\n"Pr\xc3\xa9" 0:00 1\nPr\xe9 1:00 2\n')
    with pytest.raises(ValueError, match="decode to"):
        SWMMInputGenerator.from_inp(model)


def test_the_title_may_mix_encodings(tmp_path):
    gen = SWMMInputGenerator.from_inp(_model(tmp_path, b"[TITLE]\nPr\xc3\xa9 Pr\xe9\n"))
    assert gen.title == "Pr\u00e9 Pr\u00e9"


def test_a_quoted_name_with_a_space_keeps_its_quotes(tmp_path):
    text = b"[OPTIONS]\nSTART_DATE 01/01/2000\nEND_DATE 01/02/2000\n"
    text += b'[DIVIDERS]\n"J A" 0 C CUTOFF 0\n[CONDUITS]\nC "J A" O 100 .01 0 0\n'
    text += b"[XSECTIONS]\nC CIRCULAR 1\n"
    gen = SWMMInputGenerator.from_inp(_model(tmp_path, text))
    assert gen.conduits["C"]["InletNode"] == '"J A"'
    row = next(
        line
        for line in gen.generate(tmp_path / "out.inp").read_text().splitlines()
        if line.startswith("C ")
    )
    assert row.split()[1:3] == ['"J', 'A"']


def test_passthrough_text_decodes_a_quoted_name_as_one_token(tmp_path):
    name = b'"Pr\xc3\xa9 \xe9"'
    text = b"[DIVIDERS]\n" + name + b" 0 C CUTOFF 0\n[CONDUITS]\nC " + name + b" O 100 .01 0 0\n"
    gen = SWMMInputGenerator.from_inp(_model(tmp_path, text))
    inlet = gen.conduits["C"]["InletNode"]
    assert gen.extra_sections["DIVIDERS"].startswith(inlet + " ")


def test_omitted_flap_gates_stay_open(tmp_path):
    text = "[ORIFICES]\nR J O SIDE 0 0.65\n[WEIRS]\nW J O TRANSVERSE 1 1.84\n"
    gen = SWMMInputGenerator.from_inp(_model(tmp_path, text))
    assert OrificeDefaults().to_inp_row("R", **gen.orifices["R"]).split()[6] == "NO"
    assert WeirDefaults().to_inp_row("W", **gen.weirs["W"]).split()[6] == "NO"


def test_one_storage_seepage_value_is_ksat(tmp_path):
    gen = SWMMInputGenerator.from_inp(
        _model(tmp_path, "[STORAGE]\nP 0 3 1 FUNCTIONAL 0 0 500 0 0 12.7\n")
    )
    assert gen.storage["P"]["Ksat"] == 12.7
    assert "Psi" not in gen.storage["P"]


def test_a_subcatchment_without_infiltration_raises(tmp_path):
    text = "[SUBCATCHMENTS]\nS R J 1 50 10 1\n[SUBAREAS]\nS 0.01 0.1 1 2 25 OUTLET\n"
    with pytest.raises(ValueError, match="INFILTRATION"):
        SWMMInputGenerator.from_inp(_model(tmp_path, text))


@pytest.mark.parametrize(
    "nodes",
    [
        "[OUTFALLS]\nO 0 FREE NO\n[JUNCTIONS]\nJ 1 2\n",
        "[JUNCTIONS]\nJ1 1 2\n[OUTFALLS]\nO 0 FREE NO\n[JUNCTIONS]\nJ2 1 2\n",
    ],
)
def test_a_hot_start_with_another_node_order_raises(tmp_path, nodes):
    text = "[FILES]\nUSE HOTSTART hot.hsf\n" + nodes
    with pytest.raises(ValueError, match="hot start"):
        SWMMInputGenerator.from_inp(_model(tmp_path, text))


def test_a_hyphenated_date_reads_as_a_date(tmp_path):
    gen = SWMMInputGenerator.from_inp(_model(tmp_path, "[TIMESERIES]\nTS 2000-01-31 0:15 1.5\n"))
    assert gen.timeseries["TS"] == [("2000-01-31", "0:15", 1.5)]


def test_options_read_any_case(tmp_path):
    gen = SWMMInputGenerator.from_inp(_model(tmp_path, "[OPTIONS]\nFORCE_MAIN_EQUATION d-w\n"))
    assert gen.options.force_main_equation == "D-W"
