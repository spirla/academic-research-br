from __future__ import annotations

import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Callable

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROFILES = PROJECT_ROOT / "skills" / "academico-formatacao-abnt" / "references" / "perfis-abnt-v1.json"

CONFORME = """# CONFIANÇA E COOPERAÇÃO JUDICIÁRIA: UM ESTUDO SINTÉTICO

Pesquisador Sintético

Artigo sintético para teste.

## RESUMO

{resumo}

**Palavras-chave:** confiança; cooperação; tribunais.

## ABSTRACT

{abstract}

**Keywords:** trust; cooperation; courts.

## SUMÁRIO

1 INTRODUÇÃO

2 DESENVOLVIMENTO

## 1 INTRODUÇÃO

A cooperação direta depende de confiança entre sistemas (Silva, 2019, p. 3). Segundo Souza e Lima (2020), a rede reduz custos de coordenação.[^1]

## 2 DESENVOLVIMENTO

A seção examina a confiança entre sistemas judiciais.

### 2.1 Confiança

A confiança é tratada como condição de eficácia (Brasil, 2018; Silva, 2019).

> A cooperação judiciária direta não dispensa a confiança recíproca entre as autoridades envolvidas, que precisam aceitar os atos umas das outras sem reexame integral, sob pena de a via direta perder a utilidade que a justifica e retornar ao modelo das autoridades centrais (Souza; Lima, 2020, p. 45).

## REFERÊNCIAS

BRASIL. Lei nº 13.709, de 14 de agosto de 2018. **Lei Geral de Proteção de Dados Pessoais**. Brasília, DF: Presidência da República, [2018]. Disponível em: https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709.htm. Acesso em: 16 set. 2026.

SILVA, Ana. **Cooperação judiciária**. São Paulo: Editora Sintética, 2019.

SOUZA, Beatriz; LIMA, Carlos. **Redes judiciais**. Rio de Janeiro: Editora Sintética, 2020.

[^1]: Nota explicativa sintética sobre a rede.
"""

SEGUNDA_CITACAO = "\n\n> Outra passagem longa sobre cooperação judiciária direta, com extensão suficiente para ser apresentada em bloco recuado, em espaço simples e com letra menor que a do texto, conforme a norma de citações vigente e o perfil de destino escolhido pelo pesquisador (Silva, 2019, p. 8)."


def palavras(total: int, palavra: str = "texto") -> str:
    return " ".join([palavra] * (total - 1)) + " final."


def artigo(**changes: str) -> str:
    text = CONFORME.replace("{resumo}", palavras(120)).replace("{abstract}", palavras(120, "text"))
    for old, new in changes.items():
        assert old in text, old
        text = text.replace(old, new)
    return text


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "academic_research.abnt_docx", *args],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def build_result(tmp_path: Path, markdown: str, name: str = "artigo", profile: str = "enfam-rejub") -> tuple[Path, dict]:
    source = tmp_path / f"{name}.md"
    source.write_text(markdown, encoding="utf-8")
    output = tmp_path / f"{name}.docx"
    result = run("build", "--input", str(source), "--output", str(output), "--profile", profile)
    assert result.returncode == 0, result.stderr + result.stdout
    payload = json.loads(result.stdout)
    assert payload["text_fidelity"]["equal"] is True
    return output, payload


def build(tmp_path: Path, markdown: str, name: str = "artigo", profile: str = "enfam-rejub") -> Path:
    return build_result(tmp_path, markdown, name, profile)[0]


def check(docx: Path, profile: str = "enfam-rejub", *extra: str) -> tuple[int, dict]:
    result = run("check", "--docx", str(docx), "--profile", profile, *extra)
    assert result.returncode in {0, 1}, result.stderr
    return result.returncode, json.loads(result.stdout)


def rules(report: dict, severity: str | None = None) -> set[str]:
    return {
        item["regra"]
        for item in report["findings"]
        if severity is None or item["severidade"] == severity
    }


def findings(report: dict, rule: str) -> list[dict]:
    return [item for item in report["findings"] if item["regra"] == rule]


def mutate(docx: Path, part: str, change: Callable[[str], str], name: str) -> Path:
    target = docx.with_name(name)
    with zipfile.ZipFile(docx) as source, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as sink:
        for item in source.infolist():
            data = source.read(item.filename)
            if item.filename == part:
                data = change(data.decode("utf-8")).encode("utf-8")
            sink.writestr(item, data)
    return target


EDITAL_14 = "Edital ENFAM 14/2026"
EDITAL_13 = "Edital ENFAM 13/2026"
DIRETRIZES = "Diretrizes ENFAM de dissertação v1.7"


def dissertacao() -> str:
    return artigo(
        **{
            "**Palavras-chave:** confiança; cooperação; tribunais.": "**Palavras-chave:** confiança; cooperação; tribunais; redes.",
            "**Keywords:** trust; cooperation; courts.": "**Keywords:** trust; cooperation; courts; networks.",
        }
    ).replace(palavras(120), palavras(200)).replace(palavras(120, "text"), palavras(200, "text"))


def test_artigo_conforme_passa_sem_erros_e_preserva_texto(tmp_path: Path) -> None:
    docx = build(tmp_path, artigo())
    code, report = check(docx)
    assert code == 0, [item for item in report["findings"] if item["severidade"] == "erro"]
    assert report["summary"]["erro"] == 0
    assert report["input"]["sha256"]
    assert report["profile"]["ruleset_sha256"]
    assert report["profile"]["id"] == "enfam-rejub"
    assert any("documento ENFAM" in line for line in report["profile"]["criterios"])
    assert "hierarquia" not in report["profile"]
    assert report["citations"]["total_chamadas"] >= 4
    assert {entry["chave"] for entry in report["references"]} == {"brasil", "silva", "souza"}
    assert report["abstracts"]["RESUMO"]["palavras"] == 120
    assert report["abstracts"]["RESUMO"]["paragrafos"] == 1
    assert any("NBR 6027" in item for item in report["sources_absent"])
    paginas = findings(report, "paginas_limite")[0]
    assert paginas["severidade"] == "alerta" and paginas["indicio"] is True and paginas["severidade_da_regra"] == "erro"
    assert paginas["fonte"]["documento"] == EDITAL_14 and paginas["fonte"]["item"] == "2.3.1"
    assert report["file"]["marcas_de_revisao"] == {"insercoes": 0, "exclusoes": 0, "comentarios": 0}


def test_perfis_somente_enfam_com_fonte_enfam_em_cada_regra() -> None:
    data = json.loads(PROFILES.read_text(encoding="utf-8"))
    assert set(data["perfis"]) == {"enfam-rejub", "enfam-coletanea", "enfam-dissertacao"}
    raw = PROFILES.read_text(encoding="utf-8")
    for removed in ("abnt-artigo", "\"aplicacao\"", "analogica", "\"hierarquia\"", "prevalece sobre o destino"):
        assert removed not in raw
    for profile in data["perfis"].values():
        for rule in profile.get("regras", {}).values():
            assert rule["fonte"]["documento"].startswith(("Edital ENFAM", "Diretrizes ENFAM"))
            assert rule["severidade"] in {"erro", "alerta"}
            if "norma" in rule:
                assert rule["norma"]["documento"].startswith("NBR ") and rule["norma"]["item"]
    rejub = data["perfis"]["enfam-rejub"]
    assert all("NBR 14724" not in json.dumps(rule, ensure_ascii=False) for rule in rejub["regras"].values())
    assert rejub["parametros"]["entrelinha_corpo"] == 360
    assert data["perfis"]["enfam-dissertacao"]["parametros"]["entrelinha_corpo"] == 360


def test_perfil_com_regra_sem_fonte_enfam_e_recusado(tmp_path: Path) -> None:
    docx = build(tmp_path, artigo())
    data = json.loads(PROFILES.read_text(encoding="utf-8"))
    data["perfis"]["enfam-rejub"]["regras"]["chamada_caixa"]["fonte"] = {"documento": "NBR 10520:2023", "item": "6.1.1.1"}
    invalid = tmp_path / "perfis-invalidos.json"
    invalid.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    result = run("check", "--docx", str(docx), "--profile", "enfam-rejub", "--profiles", str(invalid))
    assert result.returncode == 2
    assert "documento ENFAM" in result.stderr
    removed = run("check", "--docx", str(docx), "--profile", "abnt-artigo")
    assert removed.returncode == 2 and "Perfil desconhecido" in removed.stderr


def test_build_nao_sobrescreve_destino(tmp_path: Path) -> None:
    source = tmp_path / "a.md"
    source.write_text(artigo(), encoding="utf-8")
    output = tmp_path / "a.docx"
    output.write_bytes(b"original")
    result = run("build", "--input", str(source), "--output", str(output))
    assert result.returncode == 2
    assert "não será sobrescrito" in result.stderr
    assert output.read_bytes() == b"original"


def test_relatorio_nao_sobrescreve_e_localiza_achado(tmp_path: Path) -> None:
    docx = build(tmp_path, artigo(**{"(Silva, 2019, p. 3)": "(SILVA, 2019, p. 3)"}))
    report_path = tmp_path / "relatorio.json"
    first = run("check", "--docx", str(docx), "--profile", "enfam-rejub", "--report", str(report_path), "--quiet")
    assert first.returncode == 1
    saved = json.loads(report_path.read_text(encoding="utf-8"))
    finding = next(item for item in saved["findings"] if item["regra"] == "chamada_caixa")
    assert finding["local"]["paragrafo"] > 0
    assert "SILVA" in finding["local"]["chamada"]
    assert finding["esperado"] == "Silva"
    assert finding["fonte"]["documento"] == EDITAL_14 and finding["fonte"]["item"] == "2.3.4.2, a"
    assert finding["fonte"]["norma"] == {"documento": "NBR 10520:2023", "item": "6.1.1.1 e 6.1.1.2"}
    second = run("check", "--docx", str(docx), "--report", str(report_path))
    assert second.returncode == 2
    assert json.loads(report_path.read_text(encoding="utf-8")) == saved


def test_caixa_alta_viola_a_chamada_mas_sigla_passa(tmp_path: Path) -> None:
    docx = build(
        tmp_path,
        artigo(**{"(Brasil, 2018; Silva, 2019)": "(BRASIL, 2018; IBGE, 2019)"})
        .replace("SILVA, Ana. **Cooperação judiciária**. São Paulo: Editora Sintética, 2019.",
                 "INSTITUTO BRASILEIRO DE GEOGRAFIA E ESTATÍSTICA. **Censo sintético**. Rio de Janeiro: IBGE, 2019.\n\nSILVA, Ana. **Cooperação judiciária**. São Paulo: Editora Sintética, 2019."),
    )
    _, report = check(docx)
    caixa = findings(report, "chamada_caixa")
    assert [item["observado"] for item in caixa] == ["BRASIL"]
    assert caixa[0]["severidade"] == "erro"
    _, dissert = check(docx, "enfam-dissertacao")
    assert findings(dissert, "chamada_caixa")[0]["fonte"]["documento"] == DIRETRIZES
    assert findings(dissert, "chamada_caixa")[0]["fonte"]["item"] == "3.9.1, a e c"


def test_chamada_sem_referencia_e_referencia_nao_citada(tmp_path: Path) -> None:
    docx = build(tmp_path, artigo(**{"(Silva, 2019, p. 3)": "(Pereira, 2021, p. 3)", "(Brasil, 2018; Silva, 2019)": "(Brasil, 2018)"}))
    code, report = check(docx)
    assert code == 1
    missing = findings(report, "chamada_sem_referencia")
    assert missing and missing[0]["esperado"] == "Pereira, 2021"
    unused = findings(report, "referencia_nao_citada")
    assert unused and unused[0]["severidade"] == "erro"
    assert unused[0]["fonte"]["documento"] == EDITAL_14 and unused[0]["fonte"]["item"] == "2.3.5.1, b"
    assert "norma" not in unused[0]["fonte"]
    assert "SILVA" in unused[0]["local"]["trecho"]
    _, coletanea = check(docx, "enfam-coletanea")
    assert findings(coletanea, "referencia_nao_citada")[0]["fonte"]["documento"] == EDITAL_13


def test_divergencia_de_ano_liga_chamada_e_referencia(tmp_path: Path) -> None:
    docx = build(tmp_path, artigo(**{"(Silva, 2019, p. 3)": "(Silva, 2018, p. 3)", "(Brasil, 2018; Silva, 2019)": "(Brasil, 2018; Silva, 2018)"}))
    _, report = check(docx)
    call = findings(report, "chamada_sem_referencia")
    unused = findings(report, "referencia_nao_citada")
    assert len(call) == 1 and len(unused) == 1
    assert "diverge" in call[0]["mensagem"]
    assert call[0]["esperado"] == ["Silva, 2019"] and call[0]["observado"] == "Silva, 2018"
    assert call[0]["ocorrencias"] == 2
    assert call[0]["achados_relacionados"] == [unused[0]["id"]]
    assert unused[0]["achados_relacionados"] == [call[0]["id"]]
    assert "ano diferente" in unused[0]["mensagem"]


def test_apud_exige_somente_fonte_consultada(tmp_path: Path) -> None:
    docx = build(tmp_path, artigo(**{"(Silva, 2019, p. 3)": "(Freire, 1994, p. 13 apud Silva, 2019, p. 3)"}))
    _, report = check(docx)
    assert "chamada_sem_referencia" not in rules(report)
    calls = report["citations"]["chamadas"]
    assert any(call["apud"] == "original" and call["autores"] == ["Freire"] for call in calls)
    assert any(call["apud"] == "consultada" and call["referencia"] for call in calls)


def test_mesmo_autor_mesmo_ano_exige_letras(tmp_path: Path) -> None:
    markdown = artigo().replace(
        "SOUZA, Beatriz; LIMA, Carlos.",
        "SILVA, Ana. **Tribunais em rede**. São Paulo: Editora Sintética, 2019.\n\nSOUZA, Beatriz; LIMA, Carlos.",
    )
    docx = build(tmp_path, markdown)
    _, report = check(docx)
    found = findings(report, "mesmo_autor_mesmo_ano")
    assert found and all(item["severidade"] == "erro" for item in found)
    assert found[0]["fonte"]["norma"]["item"] == "6.1.6"
    assert any(item["esperado"] == ["2019a", "2019b"] for item in found)


def test_datas_da_mesma_autoria_em_segmentos_separados(tmp_path: Path) -> None:
    markdown = artigo(**{"(Brasil, 2018; Silva, 2019)": "(Brasil, 2018; Silva, 2021; Silva, 2019)"}).replace(
        "SOUZA, Beatriz; LIMA, Carlos.",
        "SILVA, Ana. **Tribunais em rede**. São Paulo: Editora Sintética, 2021.\n\nSOUZA, Beatriz; LIMA, Carlos.",
    )
    docx = build(tmp_path, markdown)
    _, report = check(docx)
    item = findings(report, "datas_mesma_autoria_reunidas")[0]
    assert item["severidade"] == "alerta" and item["indicio"] is True and item["severidade_da_regra"] == "erro"
    assert item["fonte"]["norma"]["item"] == "6.1.7"
    assert item["esperado"] == "(Silva, 2019, 2021)"
    assert "reunir as datas" in item["mensagem"]


def test_referencias_ordem_online_mes_e_destaque(tmp_path: Path) -> None:
    markdown = artigo().replace(
        "SILVA, Ana. **Cooperação judiciária**. São Paulo: Editora Sintética, 2019.\n\nSOUZA, Beatriz; LIMA, Carlos. **Redes judiciais**. Rio de Janeiro: Editora Sintética, 2020.",
        "SOUZA, Beatriz; LIMA, Carlos. *Redes judiciais*. Rio de Janeiro: Editora Sintética, 2020. Disponível em: https://exemplo.org/redes. Acesso em: 16 setembro 2026.\n\nSILVA, Ana. Cooperação judiciária. São Paulo: Editora Sintética, 2019. https://exemplo.org/silva",
    )
    docx = build(tmp_path, markdown)
    _, report = check(docx)
    found = rules(report)
    assert {"referencias_ordem_alfabetica", "referencias_online", "referencias_mes_abreviado", "referencias_destaque_uniforme", "referencias_destaque_ausente"} <= found
    ordem = findings(report, "referencias_ordem_alfabetica")[0]
    assert ordem["fonte"]["item"] == "2.3.5.1, a" and ordem["fonte"]["norma"]["item"] == "9.1"
    assert findings(report, "referencias_destaque_ausente")[0]["severidade"] == "erro"


def test_referencias_doi_entidade_letras_e_lugar_do_destaque(tmp_path: Path) -> None:
    referencias = "\n\n".join(
        [
            "AKUTSU, L.; GUIMARÃES, T. A. **Governança judicial**: proposta de modelo. Revista de Administração Pública, Rio de Janeiro, v. 49, n. 4, p. 937-958, 2015. DOI: 10.1590/0034-7612116774.",
            "BRASIL. Lei nº 13.709, de 14 de agosto de 2018. **Lei Geral de Proteção de Dados Pessoais**. Brasília, DF: Presidência da República, [2018]. Disponível em: https://www.planalto.gov.br/l13709.htm. Acesso em: 16 set. 2026.",
            "LIČKOVÁ, M. **Mutual recognition**. In: IGLESIAS SÁNCHEZ, S. (ed.). Fundamental rights. Cambridge: Cambridge University Press, 2021. p. 179-191.",
            "SILVA, Ana. **Cooperação judiciária**. São Paulo: Editora Sintética, 2019.",
            "SOUZA, Beatriz; LIMA, Carlos. **Redes judiciais**. Rio de Janeiro: Editora Sintética, 2020.",
            "UNIÃO EUROPEIA. Versão consolidada do Tratado. **Jornal Oficial da União Europeia**, Luxemburgo, C 202, 7 jun. 2016. Disponível em: https://eur-lex.europa.eu/legal-content/PT/TXT/?uri=CELEX:12016E/TXT. Acesso em: 16 set. 2026.",
            "UNIÃO EUROPEIA. Regulamento (UE) 2020/1783. **Jornal Oficial da União Europeia**, Luxemburgo, L 405, p. 1, 2 dez. 2020. Disponível em: https://eur-lex.europa.eu/legal-content/PT/TXT/?uri=CELEX:32020R1783. Acesso em: 16 set. 2026.",
            "UNIÃO EUROPEIA. Regulamento (UE) 2020/1784. **Jornal Oficial da União Europeia**, Luxemburgo, L 405, p. 40, 2 dez. 2020. Disponível em: https://eur-lex.europa.eu/legal-content/PT/TXT/?uri=CELEX:32020R1784. Acesso em: 16 set. 2026.",
        ]
    )
    markdown = artigo(**{"(Brasil, 2018; Silva, 2019)": "(Akutsu; Guimarães, 2015; Brasil, 2018; Ličková, 2021; Silva, 2019; UE, 2016)"})
    markdown = re.sub(r"## REFERÊNCIAS\n\n.*?\n\n\[\^1\]", "## REFERÊNCIAS\n\n" + referencias.replace("\\", "\\\\") + "\n\n[^1]", markdown, flags=re.S)
    docx = build(tmp_path, markdown)
    _, report = check(docx)
    ordem = findings(report, "referencias_ordem_mesmo_autor")
    assert ordem and ordem[0]["severidade"] == "erro" and ordem[0]["fonte"]["norma"]["item"] == "9.1"
    letras = findings(report, "mesmo_autor_mesmo_ano")
    assert any(item["esperado"] == ["2020a", "2020b"] for item in letras)
    local = findings(report, "referencias_destaque_local")
    places = " ".join(place["destaque_em"] for item in local for place in item.get("locais", [item["local"]]))
    assert "título do periódico (Revista de Administração Pública)" in places
    assert "título do livro, depois de In:" in places
    assert "título do periódico no artigo" in local[0]["esperado"]
    assert local[0]["severidade"] == "alerta" and "exemplos" in local[0]["fonte"]["norma"]["item"]
    forma = findings(report, "referencias_doi_forma")[0]
    assert forma["esperado"] == "DOI: https://doi.org/<identificador>"
    acesso = findings(report, "referencias_doi_sem_acesso")[0]
    assert "Disponível em:" in acesso["mensagem"] and acesso["local"]["doi"] == "https://doi.org/10.1590/0034-7612116774"
    assert acesso["indicio"] is True
    uniao = next(entry for entry in report["references"] if entry["chave"] == "uniao europeia")
    assert uniao["siglas"] == ["ue"]
    assert "chamada_sem_referencia" not in rules(report)


def test_formato_de_pagina_fonte_e_citacao_longa_mutados(tmp_path: Path) -> None:
    docx = build(tmp_path, artigo())
    wrong_margin = mutate(docx, "word/document.xml", lambda xml: xml.replace('w:left="1701"', 'w:left="1134"'), "margem.docx")
    _, report = check(wrong_margin)
    margin = findings(report, "margens")[0]
    assert margin["esperado"] == "3.0 cm" and margin["observado"] == "2.0 cm"
    assert margin["severidade"] == "erro" and margin["fonte"] == {"documento": EDITAL_14, "item": "2.3.1", "texto": margin["fonte"]["texto"]}
    _, dissert = check(wrong_margin, "enfam-dissertacao")
    assert findings(dissert, "margens")[0]["fonte"]["documento"] == DIRETRIZES
    assert findings(dissert, "margens")[0]["severidade"] == "erro"

    def styles(xml: str) -> str:
        xml = xml.replace('w:ascii="Arial" w:hAnsi="Arial"', 'w:ascii="Times New Roman" w:hAnsi="Times New Roman"')
        xml = re.sub(r'(w:styleId="CitacaoLonga".*?)<w:ind w:left="2268"', r'\1<w:ind w:left="1134"', xml, flags=re.S)
        xml = re.sub(r'(w:styleId="CitacaoLonga".*?)w:line="240"', r'\1w:line="360"', xml, flags=re.S)
        return xml

    mutated = mutate(docx, "word/styles.xml", styles, "estilos.docx")
    code, report = check(mutated)
    assert code == 1
    assert {"fonte_arial", "citacao_longa_recuo_4cm", "citacao_longa_espaco_simples", "citacao_longa_fonte"} <= rules(report, "erro")
    quote = findings(report, "citacao_longa_recuo_4cm")[0]
    assert quote["esperado"] == "4.0 cm"
    assert quote["local"]["estilo"] == "Citação direta longa"
    assert quote["fonte"]["documento"] == EDITAL_14 and quote["fonte"]["item"] == "2.3.1"


def test_recuo_da_citacao_longa_padronizado_e_4cm(tmp_path: Path) -> None:
    docx = build(tmp_path, artigo().replace("(Souza; Lima, 2020, p. 45).", "(Souza; Lima, 2020, p. 45)." + SEGUNDA_CITACAO))
    padronizado = mutate(docx, "word/styles.xml", lambda xml: xml.replace('<w:ind w:left="2268"', '<w:ind w:left="1701"'), "padronizado.docx")
    _, report = check(padronizado)
    assert "citacao_longa_recuo" not in rules(report)
    quatro = findings(report, "citacao_longa_recuo_4cm")
    assert quatro and quatro[0]["severidade"] == "erro" and quatro[0]["ocorrencias"] == 2

    desigual = mutate(
        docx,
        "word/document.xml",
        lambda xml: xml.replace('<w:pStyle w:val="CitacaoLonga"/>', '<w:pStyle w:val="CitacaoLonga"/><w:ind w:left="1134" w:firstLine="0"/>', 1),
        "desigual.docx",
    )
    _, report = check(desigual)
    erro = [item for item in findings(report, "citacao_longa_recuo") if item["mensagem"] == "Citações longas com recuos diferentes entre si."]
    assert erro and erro[0]["severidade"] == "erro" and erro[0]["fonte"]["norma"]["item"] == "7.1.1"

    sem_recuo = mutate(
        docx,
        "word/document.xml",
        lambda xml: xml.replace('<w:pStyle w:val="CitacaoLonga"/>', '<w:pStyle w:val="CitacaoLonga"/><w:ind w:left="0" w:firstLine="0"/>', 1),
        "sem-recuo.docx",
    )
    _, report = check(sem_recuo)
    assert any(item["mensagem"].startswith("Citação longa sem recuo") and item["severidade"] == "erro" for item in findings(report, "citacao_longa_recuo"))


def test_citacao_longa_reconhecida_pelo_nome_do_estilo(tmp_path: Path) -> None:
    docx = build(tmp_path, artigo())
    renamed = mutate(docx, "word/document.xml", lambda xml: xml.replace('w:val="CitacaoLonga"', 'w:val="Estilo7"'), "renomeado.docx")

    def styles(xml: str) -> str:
        xml = xml.replace('w:styleId="CitacaoLonga"', 'w:styleId="Estilo7"').replace('<w:name w:val="Citação direta longa"/>', '<w:name w:val="Quote"/>')
        return xml.replace('<w:ind w:left="2268" w:firstLine="0"/>', '<w:ind w:left="0" w:firstLine="0"/>')

    mutated = mutate(renamed, "word/styles.xml", styles, "quote.docx")
    _, report = check(mutated)
    roles = {item["papel"] for item in report["paragraph_roles"] if item["estilo"] == "Quote"}
    assert roles == {"long_quote"}
    assert findings(report, "citacao_longa_recuo")[0]["local"]["estilo"] == "Quote"


def test_referencias_sem_linha_em_branco(tmp_path: Path) -> None:
    docx = build(tmp_path, artigo())
    mutated = mutate(
        docx,
        "word/document.xml",
        lambda xml: xml.replace('<w:p><w:pPr><w:pStyle w:val="Referencia"/></w:pPr></w:p>', ""),
        "sem-linha.docx",
    )
    _, report = check(mutated)
    blank = findings(report, "referencias_linha_em_branco")[0]
    assert blank["ocorrencias"] == 2
    assert blank["fonte"]["documento"] == EDITAL_14 and blank["fonte"]["norma"] == {"documento": "NBR 6023:2025", "item": "6.3"}
    assert "10 pt" in blank["fonte"]["texto"]
    espacado = mutate(
        mutated,
        "word/styles.xml",
        lambda xml: xml.replace('<w:spacing w:after="0" w:line="240" w:lineRule="auto"/><w:ind w:left="0" w:firstLine="0"/><w:jc w:val="left"/>', '<w:spacing w:after="240" w:line="240" w:lineRule="auto"/><w:ind w:left="0" w:firstLine="0"/><w:jc w:val="left"/>'),
        "espacado.docx",
    )
    _, report = check(espacado)
    assert "referencias_linha_em_branco" not in rules(report)


def test_resumo_em_entrelinha_1_5_nos_tres_perfis(tmp_path: Path) -> None:
    docx = build(tmp_path, artigo())
    with zipfile.ZipFile(docx) as archive:
        styles = archive.read("word/styles.xml").decode("utf-8")
    assert re.search(r'w:styleId="Resumo".*?w:line="360"', styles, flags=re.S)
    simples = mutate(docx, "word/styles.xml", lambda xml: re.sub(r'(w:styleId="Resumo".*?)w:line="360"', r'\1w:line="240"', xml, flags=re.S), "resumo-simples.docx")
    for profile, source in (("enfam-rejub", EDITAL_14), ("enfam-coletanea", EDITAL_13), ("enfam-dissertacao", DIRETRIZES)):
        _, report = check(simples, profile)
        resumo = [item for item in findings(report, "entrelinha_texto") if item["mensagem"].startswith("Resumo")]
        assert resumo and resumo[0]["severidade"] == "erro" and resumo[0]["ocorrencias"] == 4, profile
        assert resumo[0]["esperado"] == "1.50 linhas" and resumo[0]["fonte"]["documento"] == source
    exata = mutate(docx, "word/styles.xml", lambda xml: xml.replace('w:line="360" w:lineRule="auto"', 'w:line="360" w:lineRule="exact"'), "exata.docx")
    _, report = check(exata)
    assert "entrelinha_texto" not in rules(report)
    curta = mutate(docx, "word/styles.xml", lambda xml: xml.replace('w:line="360" w:lineRule="auto"', 'w:line="300" w:lineRule="atLeast"'), "curta.docx")
    _, report = check(curta)
    assert "entrelinha_texto" in rules(report, "erro")


def test_numeracao_resumo_palavras_chave_e_sumario(tmp_path: Path) -> None:
    markdown = artigo(
        **{
            "## 2 DESENVOLVIMENTO": "## 3. DESENVOLVIMENTO",
            "### 2.1 Confiança": "### 3.2 Confiança",
            "**Palavras-chave:** confiança; cooperação; tribunais.": "**Palavras-chave:** confiança, cooperação",
            "## SUMÁRIO\n\n1 INTRODUÇÃO\n\n2 DESENVOLVIMENTO\n\n": "",
        }
    ).replace(palavras(120), palavras(60))
    docx = build(tmp_path, markdown)
    _, report = check(docx)
    found = rules(report)
    assert {"numeracao_progressiva", "indicativo_sem_sinal", "resumo_extensao", "palavras_chave", "palavras_chave_quantidade", "sumario_presente"} <= found
    sinal = findings(report, "indicativo_sem_sinal")[0]
    assert sinal["fonte"]["norma"]["documento"] == "NBR 6024:2012" and sinal["fonte"]["norma"]["item"] == "4.1, d"
    assert findings(report, "resumo_extensao")[0]["severidade"] == "erro"
    _, coletanea = check(docx, "enfam-coletanea")
    extensao = findings(coletanea, "resumo_extensao")
    assert extensao and extensao[0]["severidade"] == "alerta"
    assert extensao[0]["fonte"]["documento"] == EDITAL_13 and extensao[0]["fonte"]["norma"]["item"] == "4.1.8, b"
    assert "palavras_chave_quantidade" not in rules(coletanea)
    sumario = findings(coletanea, "sumario_presente")[0]
    assert sumario["fonte"] == {"documento": EDITAL_13, "item": "2.3.3.3", "texto": sumario["fonte"]["texto"]}


def test_secoes_numeradas_e_destaque_hierarquico(tmp_path: Path) -> None:
    markdown = artigo(
        **{
            "## 2 DESENVOLVIMENTO\n\nA seção examina a confiança entre sistemas judiciais.\n\n": "## 2 - DESENVOLVIMENTO\n\n",
            "### 2.1 Confiança": "### 2.1 Confiança\n\nTexto.\n\n#### 2.1.1 Nível três\n\nTexto.\n\n##### 2.1.1.1 Nível quatro\n\nTexto.\n\n###### 2.1.1.1.1 Nível cinco\n\nTexto.\n\n###### 2.1.1.1.1.1 Nível seis\n\nTexto.\n\n## Considerações\n\nTexto sem indicativo.\n\nMais",
        }
    )
    docx = build(tmp_path, markdown)
    _, report = check(docx)
    assert findings(report, "indicativo_sem_sinal")[0]["severidade"] == "erro"
    assert findings(report, "secao_com_texto")[0]["local"]["trecho"].startswith("2 - DESENVOLVIMENTO")
    assert findings(report, "secoes_ate_quinaria")[0]["fonte"]["item"] == "2.3.4.2"
    assert any(item["mensagem"] == "Título de seção sem indicativo numérico." for item in findings(report, "numeracao_progressiva"))
    assert any(item["mensagem"] == "Seções de níveis diferentes com o mesmo destaque." for item in findings(report, "destaque_titulos_hierarquia"))


def test_numeracao_automatica_do_word_nao_derruba_sequencia(tmp_path: Path) -> None:
    docx = build(tmp_path, artigo())
    heading = '<w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t xml:space="preserve">2 DESENVOLVIMENTO'
    automatica = mutate(
        docx,
        "word/document.xml",
        lambda xml: xml.replace(heading, '<w:pStyle w:val="Heading1"/><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr><w:r><w:t xml:space="preserve">DESENVOLVIMENTO'),
        "automatica.docx",
    )
    _, report = check(automatica)
    assert "numeracao_progressiva" not in rules(report)
    assert any("numeração automática" in item for item in report["not_checked"])
    sem_indicativo = mutate(docx, "word/document.xml", lambda xml: xml.replace(heading, heading.replace("2 DESENVOLVIMENTO", "DESENVOLVIMENTO")), "sem-indicativo.docx")
    _, report = check(sem_indicativo)
    assert any(item["mensagem"] == "Título de seção sem indicativo numérico." and item["severidade"] == "erro" for item in findings(report, "numeracao_progressiva"))


def test_resumo_e_palavras_chave(tmp_path: Path) -> None:
    markdown = artigo(
        **{
            "**Palavras-chave:** confiança; cooperação; tribunais.": "Palavras-chave confiança; Cooperação; tribunais",
        }
    ).replace(palavras(120), "Nós examinamos a rede. " + palavras(40) + "\n\n" + palavras(40), 1)
    docx = build(tmp_path, markdown)
    _, report = check(docx, "enfam-coletanea")
    assert findings(report, "resumo_paragrafo_unico")[0]["severidade"] == "erro"
    terceira = findings(report, "resumo_terceira_pessoa")[0]
    assert terceira["observado"] == ["Nós"] and terceira["severidade"] == "alerta"
    extensao = findings(report, "resumo_extensao")[0]
    assert extensao["severidade"] == "alerta" and extensao["fonte"]["norma"]["item"] == "4.1.8, b"
    mensagens = {item["mensagem"] for item in findings(report, "palavras_chave")}
    assert {"Expressão Palavras-chave sem dois-pontos.", "Palavras-chave sem ponto final."} <= mensagens
    minusculas = findings(report, "palavras_chave_minusculas")[0]
    assert minusculas["observado"] == ["Cooperação"] and minusculas["indicio"] is True


def test_estrutura_e_ordem_dos_elementos(tmp_path: Path) -> None:
    resumo = "## RESUMO\n\n{resumo}\n\n**Palavras-chave:** confiança; cooperação; tribunais.\n\n"
    abstract = "## ABSTRACT\n\n{abstract}\n\n**Keywords:** trust; cooperation; courts.\n\n"
    markdown = CONFORME.replace(resumo + abstract, abstract + resumo).replace("{resumo}", palavras(120)).replace("{abstract}", palavras(120, "text"))
    markdown = markdown.replace("## SUMÁRIO\n\n1 INTRODUÇÃO\n\n2 DESENVOLVIMENTO\n\n", "")
    markdown = markdown.replace("# CONFIANÇA E COOPERAÇÃO JUDICIÁRIA: UM ESTUDO SINTÉTICO\n\nPesquisador Sintético\n\nArtigo sintético para teste.\n\n", "# CONFIANÇA E COOPERAÇÃO JUDICIÁRIA: UM ESTUDO SINTÉTICO\n\nPesquisador Sintético\n\nArtigo sintético para teste.\n\n## SUMÁRIO\n\n1 INTRODUÇÃO\n\n2 DESENVOLVIMENTO\n\n")
    docx = build(tmp_path, markdown)
    _, report = check(docx)
    ordem = findings(report, "ordem_elementos")[0]
    assert ordem["mensagem"] == "Resumo em outro idioma antes do resumo no idioma do documento."
    assert ordem["fonte"]["norma"]["documento"] == "NBR 6022:2018"
    assert "sumario_posicao" not in rules(report)
    _, dissert = check(docx, "enfam-dissertacao")
    posicao = findings(dissert, "sumario_posicao")[0]
    assert posicao["severidade"] == "erro" and posicao["fonte"]["item"] == "2.1.13, a"


def test_alineas_pela_nbr_6024(tmp_path: Path) -> None:
    markdown = artigo(**{"A seção examina a confiança entre sistemas judiciais.": "A seção examina dois pontos\n\na) Primeiro ponto;\n\nc) segundo ponto"})
    docx = build(tmp_path, markdown)
    _, report = check(docx)
    mensagens = {item["mensagem"] for item in findings(report, "alineas")}
    assert {
        "Alíneas fora da ordem alfabética.",
        "Texto que antecede as alíneas sem dois-pontos ao final.",
        "Texto da alínea iniciado por letra maiúscula.",
        "Última alínea sem ponto final.",
    } <= mensagens


def test_nao_conferidos_do_edital_e_aviso_de_link_markdown(tmp_path: Path) -> None:
    docx, payload = build_result(tmp_path, artigo(**{"a rede reduz custos": "a [rede](https://exemplo.org/rede) reduz custos"}))
    links = [warning for warning in payload["warnings"] if warning["kind"] == "markdown_link_literal"]
    assert links and links[0]["text"] == "[rede](https://exemplo.org/rede)"
    _, report = check(docx)
    joined = " ".join(report["not_checked"])
    assert "Título em português e em inglês" in joined and "cinco linhas" in joined and "ORCID" in joined
    _, dissert = check(docx, "enfam-dissertacao")
    joined = " ".join(dissert["not_checked"])
    assert "Capa, folha de rosto" in joined and "3.7, l" in joined


def test_dissertacao_pelas_diretrizes_da_enfam(tmp_path: Path) -> None:
    docx = build(tmp_path, dissertacao(), "dissertacao", "enfam-dissertacao")
    code, report = check(docx, "enfam-dissertacao")
    assert code == 0, [item for item in report["findings"] if item["severidade"] == "erro"]
    assert "tamanho_menor_uniforme" not in rules(report)
    assert "paginas_limite" not in rules(report)
    with zipfile.ZipFile(docx) as archive:
        styles = archive.read("word/styles.xml").decode("utf-8")
    assert re.search(r'w:styleId="Normal".*?w:firstLine="1134"', styles, flags=re.S)
    assert re.search(r'w:styleId="CitacaoLonga".*?w:sz w:val="22"', styles, flags=re.S)

    artigo_docx = build(tmp_path, dissertacao(), "artigo-rejub", "enfam-rejub")
    _, report = check(artigo_docx, "enfam-dissertacao")
    found = rules(report, "erro")
    assert {"recuo_paragrafo", "citacao_longa_fonte", "destaque_titulos_hierarquia"} <= found
    destaque = findings(report, "destaque_titulos_hierarquia")[0]
    assert destaque["fonte"] == {"documento": DIRETRIZES, "item": "3.7, h", "texto": destaque["fonte"]["texto"]}
    assert destaque["esperado"] == ["negrito"] and destaque["observado"] == ["maiúsculas"]
    assert findings(report, "citacao_longa_fonte")[0]["esperado"] == "11 pt"

    torto = mutate(docx, "word/styles.xml", lambda xml: re.sub(r'(w:styleId="Normal".*?)<w:jc w:val="both"/>', r"\1", xml, count=1, flags=re.S), "sem-justificado.docx")
    _, report = check(torto, "enfam-dissertacao")
    justificado = findings(report, "alinhamento_justificado")[0]
    assert justificado["severidade"] == "erro" and justificado["fonte"]["item"] == "3.6"

    rotulo = mutate(docx, "word/document.xml", lambda xml: xml.replace("<w:rPr><w:b/><w:bCs/></w:rPr><w:t xml:space=\"preserve\">Palavras-chave:", "<w:t xml:space=\"preserve\">Palavras-chave:"), "rotulo.docx")
    _, report = check(rotulo, "enfam-dissertacao")
    assert findings(report, "palavras_chave_negrito")[0]["fonte"]["item"] == "2.1.7, d, e 2.1.8, c"
    tres = build(tmp_path, dissertacao().replace("tribunais; redes.", "tribunais."), "tres", "enfam-dissertacao")
    _, report = check(tres, "enfam-dissertacao")
    assert findings(report, "palavras_chave_quantidade")[0]["esperado"] == "4 a 4"


def test_dissertacao_aceita_terciaria_e_quinaria_com_o_mesmo_destaque(tmp_path: Path) -> None:
    markdown = dissertacao().replace(
        "### 2.1 Confiança",
        "### 2.1 Confiança\n\nTexto.\n\n#### 2.1.1 Nível três\n\nTexto.\n\n##### 2.1.1.1 Nível quatro\n\nTexto.\n\n###### 2.1.1.1.1 Nível cinco\n\nTexto.\n\n### 2.2 Retorno",
    )
    docx = build(tmp_path, markdown, "niveis", "enfam-dissertacao")
    _, report = check(docx, "enfam-dissertacao")
    assert "destaque_titulos_hierarquia" not in rules(report)
    _, rejub = check(docx)
    assert any(item["mensagem"] == "Seções de níveis diferentes com o mesmo destaque." for item in findings(rejub, "destaque_titulos_hierarquia"))


def test_citacao_curta_longa_e_reticencias(tmp_path: Path) -> None:
    longa = "palavra " * 70
    docx = build(tmp_path, artigo(**{"(Silva, 2019, p. 3).": f"(Silva, 2019, p. 3). Silva (2019, p. 4) afirma que \"{longa}... fim\"."}))
    _, report = check(docx)
    assert {"citacao_curta_extensao", "supressao_colchetes"} <= rules(report, "alerta")
    assert all(item.get("indicio") for item in findings(report, "citacao_curta_extensao"))


def test_extracao_numera_paragrafos_para_leitura_manual(tmp_path: Path) -> None:
    docx = build(tmp_path, artigo())
    output = tmp_path / "leitura.md"
    result = run("extract", "--docx", str(docx), "--profile", "enfam-rejub", "--output", str(output))
    assert result.returncode == 0, result.stderr
    content = output.read_text(encoding="utf-8")
    assert "| long_quote | Citação direta longa | 10.0 pt]" in content
    assert "| reference | Referência | 12.0 pt] SILVA, Ana." in content
    assert "[nota 1] Nota explicativa sintética sobre a rede." in content


def test_wrapper_central_expoe_comandos_abnt(tmp_path: Path) -> None:
    docx = build(tmp_path, artigo())
    result = subprocess.run(
        [sys.executable, str(PROJECT_ROOT / "scripts" / "academic-research"), "abnt-check", "--docx", str(docx), "--profile", "enfam-rejub", "--quiet"],
        cwd=tmp_path,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["status"] in {"sem_achados", "com_alertas"}


def test_entrada_invalida_devolve_codigo_2(tmp_path: Path) -> None:
    fake = tmp_path / "falso.docx"
    fake.write_text("não é zip", encoding="utf-8")
    result = run("check", "--docx", str(fake))
    assert result.returncode == 2
    assert "não é um .docx válido" in result.stderr
    unknown = run("check", "--docx", str(fake), "--profile", "inexistente")
    assert unknown.returncode == 2


def test_entrada_de_sumario_com_pagina_nao_abre_secao(tmp_path: Path) -> None:
    markdown = artigo(**{"2 DESENVOLVIMENTO\n\n## 1 INTRODUÇÃO": "2 DESENVOLVIMENTO 3\n\nREFERÊNCIAS 5\n\nAPÊNDICE A – Instrumento de coleta 6\n\n## 1 INTRODUÇÃO"})
    docx = build(tmp_path, markdown)
    _, report = check(docx)
    assert "ordem_elementos" not in rules(report)
    papeis = {item["trecho"]: item["papel"] for item in report["paragraph_roles"]}
    assert papeis["APÊNDICE A – Instrumento de coleta 6"] == "summary_entry"
