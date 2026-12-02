from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "skills/academico-enfam-organizar/scripts/notas_dos_materiais.py"


def carregar():
    spec = importlib.util.spec_from_file_location("notas_dos_materiais", SCRIPT)
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_classifica_pelo_nome_padronizado() -> None:
    notas = carregar()
    assert notas.classifica("Aula 2 - 01 Slides - Competências gerenciais") == (2, "Slides", "Competências gerenciais")
    assert notas.classifica("Aula 5 - Obrigatória - Gico Júnior (2014) - A tragédia") == (
        5,
        "Obrigatória",
        "Gico Júnior (2014) - A tragédia",
    )
    assert notas.classifica("00 - Plano de aulas") == (None, "Disciplina", "Plano de aulas")


def test_junta_linhas_e_desfaz_hifenizacao() -> None:
    notas = carregar()
    assert notas.junta(["A insegu-", "rança jurídica", "", "persiste."]) == "A insegurança jurídica persiste."


def test_legivel_distingue_texto_embaralhado() -> None:
    notas = carregar()
    assert notas.legivel("A insegurança jurídica causada pela ausência de uniformização explica o congestionamento dos tribunais. " * 4)
    assert not notas.legivel("\x03\x15\x0b &%$ #@! \x11\x12 ~^` |}{ " * 40)
    assert not notas.legivel("Xqzv Wrtk Plmn Bcdf Ghjk Zxcv Qwrt Yplk Mnbv Sdfg " * 30)


def test_cria_nota_preserva_existente_e_refaz_indice(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    docx = pytest.importorskip("docx")
    notas = carregar()
    pasta = tmp_path / "PSG - Disciplina de teste"
    pasta.mkdir()
    documento = docx.Document()
    documento.add_paragraph("Primeiro parágrafo do plano.")
    documento.save(pasta / "Aula 1 - 01 Artigo - Texto de teste.docx")
    (pasta / "Aula 2 - 01 Slides - Já anotado.docx").write_bytes((pasta / "Aula 1 - 01 Artigo - Texto de teste.docx").read_bytes())
    (pasta / "Aula 2 - 01 Slides - Já anotado.md").write_text("nota do pesquisador\n", encoding="utf-8")
    guia = pasta / "00 - Guia da disciplina PSG.md"
    guia.write_text("# PSG\n\n## Avaliação\n\nTexto.\n", encoding="utf-8")

    monkeypatch.setattr("sys.argv", ["notas", str(pasta), "--data", "2026-01-02"])
    assert notas.main() == 0
    assert notas.main() == 0

    nota = (pasta / "Aula 1 - 01 Artigo - Texto de teste.md").read_text(encoding="utf-8")
    assert "disciplina: PSG" in nota and "aula: 1" in nota
    assert "[[Aula 1 - 01 Artigo - Texto de teste.docx]]" in nota
    assert "[[00 - Guia da disciplina PSG]]" in nota
    assert "Primeiro parágrafo do plano." in nota
    assert (pasta / "Aula 2 - 01 Slides - Já anotado.md").read_text(encoding="utf-8") == "nota do pesquisador\n"
    texto = guia.read_text(encoding="utf-8")
    assert texto.count("## Notas dos materiais") == 1
    assert "## Avaliação" in texto
    assert "- [[Aula 1 - 01 Artigo - Texto de teste]]" in texto
    assert "- [[Aula 2 - 01 Slides - Já anotado]]" in texto
