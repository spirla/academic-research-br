from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills/enfam-organizar/scripts/ligar_disciplinas.py"


def carregar():
    spec = importlib.util.spec_from_file_location("ligar_disciplinas", SCRIPT)
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def curso(tmp_path: Path) -> Path:
    for sigla in ("AAA", "BBB"):
        pasta = tmp_path / f"{sigla} - Disciplina"
        pasta.mkdir()
        (pasta / f"00 - Guia da disciplina {sigla}.md").write_text(
            f"---\ntipo: nota\n---\n\n# {sigla}\n\n- [[Aula 1 - 01 Slides - Tema {sigla}]]\n", encoding="utf-8"
        )
        (pasta / f"Aula 1 - 01 Slides - Tema {sigla}.md").write_text(
            f"---\ntipo: nota\n---\n\nDisciplina: [[00 - Guia da disciplina {sigla}]]\n", encoding="utf-8"
        )
    (tmp_path / "moc-curso.md").write_text(
        "---\ntipo: moc\n---\n\n[[00 - Guia da disciplina AAA]] e [[00 - Guia da disciplina BBB]]\n", encoding="utf-8"
    )
    return tmp_path


def test_liga_cada_guia_ao_indice_e_aos_outros(tmp_path: Path) -> None:
    ligar = carregar()
    raiz = curso(tmp_path)
    todos = ligar.guias(raiz)
    indice = ligar.acha_indice(raiz, None)
    assert list(todos) == ["AAA", "BBB"] and indice is not None
    for sigla, guia in todos.items():
        assert ligar.liga_guia(guia, ligar.linha_de_ligacao(sigla, todos, indice))
    texto = todos["AAA"].read_text(encoding="utf-8")
    assert "Índice do curso: [[moc-curso]]. Outras disciplinas do curso: [[00 - Guia da disciplina BBB|BBB]]." in texto
    assert texto.index("# AAA") < texto.index("Índice do curso")
    assert ligar.confere(raiz, todos, indice) == {}


def test_religar_nao_duplica_e_atualiza_a_linha(tmp_path: Path) -> None:
    ligar = carregar()
    raiz = curso(tmp_path)
    todos = ligar.guias(raiz)
    indice = ligar.acha_indice(raiz, None)
    guia = todos["AAA"]
    linha = ligar.linha_de_ligacao("AAA", todos, indice)
    assert ligar.liga_guia(guia, linha)
    assert not ligar.liga_guia(guia, linha)
    nova = raiz / "CCC - Disciplina"
    nova.mkdir()
    (nova / "00 - Guia da disciplina CCC.md").write_text("# CCC\n", encoding="utf-8")
    todos = ligar.guias(raiz)
    assert ligar.liga_guia(guia, ligar.linha_de_ligacao("AAA", todos, indice))
    texto = guia.read_text(encoding="utf-8")
    assert texto.count("Índice do curso:") == 1
    assert "[[00 - Guia da disciplina BBB|BBB]] e [[00 - Guia da disciplina CCC|CCC]]" in texto


def test_confere_aponta_as_pendencias(tmp_path: Path) -> None:
    ligar = carregar()
    raiz = curso(tmp_path)
    pasta = raiz / "AAA - Disciplina"
    (pasta / "Aula 2 - Anotações.md").write_text("Sem propriedades, cita [[nota que não existe]].\n", encoding="utf-8")
    (pasta / "Aula 3 - Artigo.pdf (2026-12-02 19:48:42 +0000)").write_bytes(b"%PDF")
    (raiz / "moc-curso.md").write_text("---\ntipo: moc\n---\n\n[[00 - Guia da disciplina AAA]]\n", encoding="utf-8")
    todos = ligar.guias(raiz)
    pendencias = ligar.confere(raiz, todos, ligar.acha_indice(raiz, None))
    assert pendencias["link sem destino"] == ["AAA - Disciplina/Aula 2 - Anotações.md → nota que não existe"]
    assert pendencias["nota sem propriedades"] == ["AAA - Disciplina/Aula 2 - Anotações.md"]
    assert "AAA - Disciplina/Aula 2 - Anotações.md" in pendencias["nota sem link de entrada"]
    assert pendencias["guia fora do índice"][0].startswith("BBB:")
    assert "extensão não reconhecida" in pendencias["nome de arquivo quebrado"][0]
