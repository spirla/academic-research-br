from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

FILLER = (
    "O registro {k} do acervo sintético descreve uma etapa ordinária do trâmite, "
    "sem dado novo para a análise."
)

SECOES = {
    "1. Introdução": [
        "Os pedidos de cooperação entre tribunais vizinhos demoram, em média, oito meses para serem cumpridos.",
        "O problema deste artigo é saber se a comunicação direta entre juízes reduz esse prazo.",
        "A tese sustentada é que a comunicação direta reduz o prazo quando existe um ponto de contato designado.",
    ],
    "2. Método": [
        "A pesquisa examinou 240 pedidos enviados entre 2018 e 2022 por três tribunais regionais.",
        "Cada pedido foi classificado segundo a via de transmissão, direta ou por autoridade cen-\ntral, e segundo o tempo de cumprimento.",
        "Ponto de contato é o juiz designado pelo tribunal para receber e encaminhar pedidos estrangeiros.",
    ],
    "3. Resultados": [
        "Os pedidos transmitidos diretamente foram cumpridos em quatro meses, metade do prazo da via central.",
        "A diferença desaparece nos tri­bunais sem ponto de contato designado.",
        "Pode parecer arriscado multiplicar os canais de comunicação entre tribunais.",
        "No entanto, os dados mostram que os canais diretos não aumentaram os pedidos devolvidos por erro formal.",
        "A autora reconhece que a amostra cobre apenas três tribunais e não permite generalizar para todo o país.",
    ],
    "4. Conclusão": [
        "A comunicação direta reduz o prazo de cumprimento quando o tribunal designa um ponto de contato.",
        "Sem essa designação, a via direta não apresenta vantagem sobre a autoridade central.",
        "Os tribunais deveriam designar pontos de contato antes de ampliar a comunicação direta.",
        "Novas pesquisas precisam medir o efeito da tradução dos pedidos sobre o prazo.",
    ],
}

COMENTARIOS = [
    "Silva parte do prazo médio de oito meses para cumprir pedidos entre tribunais vizinhos.",
    "A autora formula o problema como efeito da comunicação direta entre juízes sobre o prazo.",
    "A tese condiciona a redução do prazo à existência de um ponto de contato designado.",
    "O corpus reúne 240 pedidos de três tribunais regionais, de 2018 a 2022.",
    "Silva classifica cada pedido pela via de transmissão e pelo tempo que levou para ser cumprido.",
    "A autora define ponto de contato como o juiz designado para receber pedidos estrangeiros.",
    "O primeiro achado mostra que a via direta cumpre o pedido em quatro meses.",
    "Sem ponto de contato, a vantagem de prazo some.",
    "Silva antecipa a objeção de que canais múltiplos gerariam desordem.",
    "A autora responde à objeção com a taxa estável de pedidos devolvidos por erro formal.",
    "Silva limita o alcance do achado aos três tribunais examinados.",
    "Silva retoma a tese, agora apoiada nos prazos medidos.",
    "Silva registra o limite da conclusão nos tribunais sem designação.",
    "A autora recomenda designar pontos de contato antes de ampliar a via direta.",
    "Silva aponta a tradução dos pedidos como variável ainda não medida.",
]

SINTESE = [
    "Silva parte de uma demora conhecida [1]. Os pedidos entre tribunais vizinhos levam, em média, oito meses "
    "para serem cumpridos [1]. A autora pergunta se o contato direto entre juízes encurta esse prazo [2]. A resposta "
    "que ela sustenta tem uma condição [3]. A via direta encurta o prazo quando o tribunal designa um ponto de "
    "contato [3]. Ponto de contato é o juiz que recebe e encaminha os pedidos estrangeiros [6]. Sem essa pessoa, a "
    "pergunta fica sem a peça que explica o resultado [3, 6]. Por isso a autora define o termo antes de apresentar "
    "os dados [6]. O leitor chega aos números sabendo que a figura do juiz designado decide o caso [3]. Tudo o que "
    "vem depois mede o prazo com e sem esse juiz [7, 8].",
    "Silva examina 240 pedidos de três tribunais regionais, enviados de 2018 a 2022 [4]. Ela separa cada pedido "
    "pela via de transmissão e pelo tempo que levou [5]. Os pedidos da via direta foram cumpridos em quatro "
    "meses [7]. Esse prazo é metade do prazo da via central [7]. A vantagem some nos tribunais que não têm ponto de "
    "contato [8]. A autora enfrenta a objeção de que muitos canais trariam desordem [9]. Ela mostra que os pedidos "
    "devolvidos por erro formal não aumentaram [10]. A própria autora limita o alcance dos dados aos três "
    "tribunais [11]. Os números não autorizam, nas palavras dela, uma regra para todo o país [11]. Quem lê os trechos "
    "vê o prazo cair só onde há juiz designado [7, 8].",
    "Silva conclui que a via direta reduz o prazo quando existe ponto de contato [12]. Sem o juiz designado, a via "
    "direta não supera a autoridade central [13]. Daí vem a recomendação da autora aos tribunais [14]. Eles devem "
    "designar pontos de contato antes de ampliar o contato direto [14]. A autora deixa uma pergunta aberta sobre "
    "a tradução dos pedidos [15]. Ela entende que novas pesquisas precisam medir quanto a tradução pesa no prazo [15]. "
    "O fecho traz uma regra prática e um limite claro [14, 15]. A regra vale para tribunais com juiz designado [12, 14]. O "
    "limite está na amostra pequena e na variável ainda não medida [11, 15]. Nada no fecho vai além do que os dados "
    "de prazo mostram [12].",
]


def fonte_sintetica() -> str:
    partes = [
        "<!-- page: 11 -->",
        "11",
        "Revista Sintética de Estudos Judiciais",
        "Resumo: Este resumo sintético descreve o artigo em poucas linhas e não deve sustentar citação alguma.",
        "Palavras-chave: cooperação; tribunais.",
        "",
    ]
    k = 0
    for pagina, (titulo, frases) in enumerate(SECOES.items(), start=11):
        if pagina > 11:
            partes += [f"<!-- page: {pagina} -->", str(pagina)]
        partes.append(titulo)
        for i, frase in enumerate(frases):
            partes.append(frase)
            if not (titulo == "3. Resultados" and i == 2):
                for _ in range(5):
                    k += 1
                    partes.append(FILLER.format(k=k))
        for _ in range(4):
            k += 1
            partes.append(FILLER.format(k=k))
    return "\n".join(partes) + "\n"


def citacoes() -> list[tuple[str, int]]:
    saida = []
    for pagina, frases in enumerate(SECOES.values(), start=11):
        for frase in frases:
            limpa = frase.replace("cen-\ntral", "central").replace("­", "")
            saida.append((limpa, pagina))
    return saida


def montar_ficha(fonte: Path, **mudancas: Any) -> str:
    sha = hashlib.sha256(fonte.read_bytes()).hexdigest()
    trechos = mudancas.get("trechos", citacoes())
    comentarios = mudancas.get("comentarios", COMENTARIOS)
    sintese = mudancas.get("sintese", SINTESE)
    leitura = mudancas.get(
        "leitura",
        [
            "leitura_integral:",
            f"  fonte_sha256: {mudancas.get('sha', sha)}",
            "  resultado: acrescimos",
            "  conferido: \"Leitura corrida das quatro seções conferiu ponderações, passos do argumento e a conclusão contra os trechos escolhidos.\"",
            "  acrescimos:",
            "    - \"10 | a autora responde logo em seguida à objeção do trecho 9\"",
        ],
    )
    cabeca = [
        "---",
        "id: silva-2024-comunicacao-direta",
        'referencia: "SILVA, A. Comunicação direta entre tribunais. *Revista Sintética de Estudos Judiciais*, v. 1, n. 1, p. 11-14, 2024."',
        'titulo_curto: "Comunicação direta entre tribunais"',
        f"fonte: {mudancas.get('fonte_rel', '../../fontes/silva-2024.md')}",
        f"acesso: {mudancas.get('acesso', 'full_text')}",
        "deslocamento_pagina: 0",
        "secoes:",
        *[f'  - "{s}"' for s in mudancas.get("secoes", list(SECOES))],
        *mudancas.get("extra", []),
        *leitura,
        "---",
        "",
    ]
    corpo: list[str] = []
    for i, (texto, pagina) in enumerate(trechos):
        corpo += [f"> {texto} (SILVA, 2024, p. {pagina})", ""]
        if i < len(comentarios):
            corpo += [comentarios[i], ""]
    if sintese is not None:
        corpo += ["## Síntese", ""]
        for paragrafo in sintese:
            corpo += [paragrafo, ""]
    return "\n".join(cabeca + corpo)


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "academic_research", *args],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


@pytest.fixture()
def caso(tmp_path: Path) -> dict[str, Path]:
    fontes = tmp_path / "fontes"
    fichas = tmp_path / "fichamentos" / "obras"
    fontes.mkdir()
    fichas.mkdir(parents=True)
    fonte = fontes / "silva-2024.md"
    fonte.write_text(fonte_sintetica(), encoding="utf-8")
    ficha = fichas / "silva-2024.md"
    ficha.write_text(montar_ficha(fonte), encoding="utf-8")
    return {"raiz": tmp_path, "fonte": fonte, "ficha": ficha}


def check(ficha: Path, *extra: str) -> tuple[int, dict[str, Any]]:
    result = run_cli("fichamento-check", str(ficha), "--json", *extra)
    assert result.returncode in {0, 1}, result.stderr
    return result.returncode, json.loads(result.stdout)


def falhas(relatorio: dict[str, Any], gate: str | None = None) -> list[str]:
    return [
        a["mensagem"]
        for a in relatorio["achados"]
        if a["nivel"] == "FAIL" and (gate is None or a["gate"] == gate)
    ]


def test_ficha_completa_passa_em_todos_os_gates(caso: dict[str, Path]) -> None:
    codigo, relatorio = check(caso["ficha"])
    assert codigo == 0, falhas(relatorio)
    assert relatorio["trechos"] == 15
    assert relatorio["secoes"]["com_trecho"] == 4
    assert relatorio["acrescimos_leitura_integral"] == 1
    assert set(relatorio["gates"]) == {
        "estrutura", "acesso", "verbatim", "traducao", "palavra-partida", "cobertura",
        "leitura-integral", "prosa", "clareza-final",
    }


def test_hifen_de_translineacao_e_hifen_suave_casam_com_a_palavra_inteira(caso: dict[str, Path]) -> None:
    _, relatorio = check(caso["ficha"], "--gate", "verbatim")
    assert not falhas(relatorio)
    texto = caso["ficha"].read_text(encoding="utf-8").replace("autoridade central, e", "autoridade cen[...]tral, e")
    caso["ficha"].write_text(texto, encoding="utf-8")
    _, relatorio = check(caso["ficha"], "--gate", "verbatim")
    assert any("supressão dentro de palavra" in m for m in falhas(relatorio))


def test_ficha_com_menos_de_quinze_trechos_passa_sem_quota(caso: dict[str, Path]) -> None:
    trechos = citacoes()
    caso["ficha"].write_text(
        montar_ficha(caso["fonte"], trechos=trechos[:4], comentarios=COMENTARIOS[:4], leitura=[
            "leitura_integral:",
            f"  fonte_sha256: {hashlib.sha256(caso['fonte'].read_bytes()).hexdigest()}",
            "  resultado: sem_acrescimos",
            '  conferido: "Leitura corrida das quatro seções conferiu ponderações, passos do argumento e a conclusão contra os trechos escolhidos."',
        ]),
        encoding="utf-8",
    )
    codigo, relatorio = check(caso["ficha"], "--gate", "verbatim")
    assert codigo == 0, falhas(relatorio)


def test_ficha_sem_trecho_reprova(caso: dict[str, Path]) -> None:
    _gravar(caso, trechos=[], comentarios=[])
    codigo, relatorio = check(caso["ficha"], "--gate", "verbatim")
    assert codigo == 1
    assert any("ao menos um trecho citável" in m for m in falhas(relatorio))


def test_resumo_nunca_sustenta_trecho(caso: dict[str, Path]) -> None:
    trechos = [("Este resumo sintético descreve o artigo em poucas linhas e não deve sustentar citação alguma.", 11)] + citacoes()
    comentarios = ["Silva resume o artigo em poucas linhas."] + COMENTARIOS
    caso["ficha"].write_text(montar_ficha(caso["fonte"], trechos=trechos, comentarios=comentarios), encoding="utf-8")
    codigo, relatorio = check(caso["ficha"])
    assert codigo == 1
    assert any("resumo do texto" in m for m in falhas(relatorio, "acesso"))
    assert any("antes da primeira seção" in m for m in falhas(relatorio, "cobertura"))


def test_acesso_exige_texto_integral_e_fonte_curta_vira_alerta_com_evidencia(
    caso: dict[str, Path], tmp_path: Path
) -> None:
    caso["ficha"].write_text(montar_ficha(caso["fonte"], acesso="abstract"), encoding="utf-8")
    _, relatorio = check(caso["ficha"], "--gate", "acesso")
    assert any("acesso deve ser full_text" in m for m in falhas(relatorio))
    curta = tmp_path / "fontes" / "curta.md"
    curta.write_text(
        "<!-- page: 1 -->\n1. Texto integral\n"
        + "A decisão curta preserva a ressalva e a conclusão delimitada. " * 35,
        encoding="utf-8",
    )
    caso["ficha"].write_text(
        montar_ficha(
            curta,
            fonte_rel="../../fontes/curta.md",
            secoes=["1. Texto integral"],
        ),
        encoding="utf-8",
    )
    _, relatorio = check(caso["ficha"], "--gate", "acesso")
    assert not falhas(relatorio)
    assert any(
        a["nivel"] == "WARN" and "menos que 1000" in a["mensagem"]
        for a in relatorio["achados"]
    )


def test_acesso_aceita_abstract_declarado_quando_ha_secoes_do_corpo(caso: dict[str, Path]) -> None:
    fonte = caso["fonte"].read_text(encoding="utf-8").replace(
        "Resumo: Este resumo sintético",
        "Abstract\nEste resumo sintético",
        1,
    )
    caso["fonte"].write_text(fonte, encoding="utf-8")
    caso["ficha"].write_text(
        montar_ficha(
            caso["fonte"],
            secoes=["Abstract", *SECOES],
            extra=[
                "ausencias:",
                '  - "Abstract | resumo usado somente para triagem; o fichamento começa no corpo integral"',
            ],
        ),
        encoding="utf-8",
    )

    _, relatorio = check(caso["ficha"], "--gate", "acesso")
    assert not falhas(relatorio)


def test_rotulo_full_text_nao_basta_para_resumo_longo(caso: dict[str, Path], tmp_path: Path) -> None:
    resumo = tmp_path / "fontes" / "resumo-longo.md"
    resumo.write_text(
        "<!-- page: 1 -->\nResumo: "
        + "Este resumo repete apenas uma descrição de triagem sem corpo integral. " * 130,
        encoding="utf-8",
    )
    caso["ficha"].write_text(
        montar_ficha(
            resumo,
            fonte_rel="../../fontes/resumo-longo.md",
            secoes=["Resumo"],
        ),
        encoding="utf-8",
    )
    _, relatorio = check(caso["ficha"], "--gate", "acesso")
    assert any("evidência observável de completude" in m for m in falhas(relatorio))


def test_cobertura_exige_trecho_ou_ausencia_justificada_por_secao(caso: dict[str, Path]) -> None:
    trechos = [t for t in citacoes() if t[1] != 12]
    comentarios = [c for c, t in zip(COMENTARIOS, citacoes()) if t[1] != 12]
    comentarios[7] = "A autora responde à objeção com a taxa estável de pedidos devolvidos por erro formal."
    extra_trechos = [
        ("O registro 40 do acervo sintético descreve uma etapa ordinária do trâmite, sem dado novo para a análise.", 13),
        ("O registro 41 do acervo sintético descreve uma etapa ordinária do trâmite, sem dado novo para a análise.", 13),
        ("O registro 42 do acervo sintético descreve uma etapa ordinária do trâmite, sem dado novo para a análise.", 13),
    ]
    leitura = [
        "leitura_integral:",
        f"  fonte_sha256: {hashlib.sha256(caso['fonte'].read_bytes()).hexdigest()}",
        "  resultado: sem_acrescimos",
        '  conferido: "Leitura corrida das quatro seções conferiu ponderações, passos do argumento e a conclusão contra os trechos escolhidos."',
    ]
    todos = sorted(trechos + extra_trechos, key=lambda t: caso["fonte"].read_text(encoding="utf-8").find(t[0][:30]))
    coment = ["Silva descreve uma etapa ordinária do trâmite." if "registro 4" in t[0] else comentarios.pop(0) for t in todos]
    caso["ficha"].write_text(montar_ficha(caso["fonte"], trechos=todos, comentarios=coment, leitura=leitura), encoding="utf-8")
    _, relatorio = check(caso["ficha"], "--gate", "cobertura")
    assert any("seção sem trecho e sem ausência justificada: 2. Método" in m for m in falhas(relatorio))
    caso["ficha"].write_text(
        montar_ficha(
            caso["fonte"], trechos=todos, comentarios=coment, leitura=leitura,
            extra=["ausencias:", '  - "2. Método | seção só descreve a coleta, sem passo próprio do argumento"'],
        ),
        encoding="utf-8",
    )
    _, relatorio = check(caso["ficha"], "--gate", "cobertura")
    assert not falhas(relatorio)


def test_secoes_sao_obrigatorias_e_localizadas_na_ordem(caso: dict[str, Path]) -> None:
    caso["ficha"].write_text(montar_ficha(caso["fonte"], secoes=[]), encoding="utf-8")
    _, relatorio = check(caso["ficha"], "--gate", "cobertura")
    assert any("declare em 'secoes'" in m for m in falhas(relatorio))
    caso["ficha"].write_text(montar_ficha(caso["fonte"], secoes=["2. Método", "1. Introdução"]), encoding="utf-8")
    _, relatorio = check(caso["ficha"], "--gate", "cobertura")
    assert any("na ordem declarada: 1. Introdução" in m for m in falhas(relatorio))


def test_pagina_da_chamada_ordem_e_comentario_maior(caso: dict[str, Path]) -> None:
    trechos = citacoes()
    trechos[0] = (trechos[0][0], 12)
    trechos[3], trechos[4] = trechos[4], trechos[3]
    comentarios = list(COMENTARIOS)
    comentarios[3], comentarios[4] = comentarios[4], comentarios[3]
    comentarios[7] = "Sem ponto de contato designado pelo tribunal, a vantagem de prazo da via direta some por completo."
    caso["ficha"].write_text(montar_ficha(caso["fonte"], trechos=trechos, comentarios=comentarios), encoding="utf-8")
    _, relatorio = check(caso["ficha"], "--gate", "verbatim")
    mensagens = falhas(relatorio)
    assert any("chamada indica p. 12, mas o trecho está na p. 11" in m for m in mensagens)
    assert any("fora da ordem do texto" in m for m in mensagens)
    assert any("comentário maior que o trecho" in m for m in mensagens)


def test_trecho_que_atravessa_pagina_e_texto_inexistente(caso: dict[str, Path]) -> None:
    fonte = caso["fonte"].read_text(encoding="utf-8")
    fonte = fonte.replace(
        "Novas pesquisas precisam medir o efeito",
        "Novas pesquisas precisam7\n7 Nota sintética de rodapé sobre a tradução dos pedidos.\n"
        "<!-- page: 15 -->\n15\nmedir o efeito",
    )
    caso["fonte"].write_text(fonte, encoding="utf-8")
    trechos = citacoes()
    trechos[1] = ("O problema deste artigo é saber se a tradução reduz esse prazo.", 11)
    caso["ficha"].write_text(montar_ficha(caso["fonte"], trechos=trechos), encoding="utf-8")
    _, relatorio = check(caso["ficha"], "--gate", "verbatim")
    mensagens = falhas(relatorio)
    assert any("não confere com a fonte" in m for m in mensagens)
    assert any("chamada indica p. 14, mas o trecho está na p. 14-15" in m for m in mensagens)
    trechos = citacoes()
    trechos[-1] = (trechos[-1][0], "14-15")
    caso["ficha"].write_text(montar_ficha(caso["fonte"], trechos=trechos), encoding="utf-8")
    _, relatorio = check(caso["ficha"], "--gate", "verbatim")
    assert not falhas(relatorio)
    trechos[-2] = (trechos[-2][0], "14-15")
    caso["ficha"].write_text(montar_ficha(caso["fonte"], trechos=trechos), encoding="utf-8")
    _, relatorio = check(caso["ficha"], "--gate", "verbatim")
    assert any("chamada indica p. 14-15, mas o trecho está na p. 14" in m for m in falhas(relatorio))


def test_ponderacao_do_autor_entra_junto_ou_tem_motivo(caso: dict[str, Path]) -> None:
    trechos = [t for t in citacoes() if not t[0].startswith("No entanto")]
    comentarios = [c for c in COMENTARIOS if not c.startswith("A autora responde")]
    trechos.insert(0, ("Os pedidos de cooperação entre tribunais vizinhos demoram, em média, oito meses para serem cumpridos.", 11))
    leitura = [
        "leitura_integral:",
        f"  fonte_sha256: {hashlib.sha256(caso['fonte'].read_bytes()).hexdigest()}",
        "  resultado: sem_acrescimos",
        '  conferido: "Leitura corrida das quatro seções conferiu ponderações, passos do argumento e a conclusão contra os trechos escolhidos."',
    ]
    caso["ficha"].write_text(montar_ficha(caso["fonte"], trechos=trechos[1:], comentarios=comentarios, leitura=leitura), encoding="utf-8")
    _, relatorio = check(caso["ficha"], "--gate", "leitura-integral")
    assert any("abre uma concessão do autor" in m and "No entanto" in m for m in falhas(relatorio))
    leitura.append("  ponderacoes_fora:")
    leitura.append('    - "9 | teste sintético que só verifica o registro do motivo"')
    caso["ficha"].write_text(montar_ficha(caso["fonte"], trechos=trechos[1:], comentarios=comentarios, leitura=leitura), encoding="utf-8")
    _, relatorio = check(caso["ficha"], "--gate", "leitura-integral")
    assert any("precisa de motivo específico ligado à continuação" in m for m in falhas(relatorio))
    leitura[-1] = (
        '    - "9 | Pedidos devolvidos por erro formal já contemplados no comentário."'
    )
    caso["ficha"].write_text(montar_ficha(caso["fonte"], trechos=trechos[1:], comentarios=comentarios, leitura=leitura), encoding="utf-8")
    _, relatorio = check(caso["ficha"], "--gate", "leitura-integral")
    assert not falhas(relatorio)


def test_leitura_integral_ligada_aos_bytes_e_com_acrescimo_valido(caso: dict[str, Path]) -> None:
    caso["ficha"].write_text(montar_ficha(caso["fonte"], sha="0" * 64), encoding="utf-8")
    _, relatorio = check(caso["ficha"], "--gate", "leitura-integral")
    assert any("não corresponde aos bytes" in m for m in falhas(relatorio))
    caso["ficha"].write_text(montar_ficha(caso["fonte"], leitura=[]), encoding="utf-8")
    _, relatorio = check(caso["ficha"], "--gate", "leitura-integral")
    assert any("registre a leitura integral" in m for m in falhas(relatorio))
    sha = hashlib.sha256(caso["fonte"].read_bytes()).hexdigest()
    caso["ficha"].write_text(
        montar_ficha(caso["fonte"], leitura=[
            "leitura_integral:", f"  fonte_sha256: {sha}", "  resultado: acrescimos", '  conferido: ""', "  acrescimos:", '    - "99 | trecho que não existe no arquivo"',
        ]),
        encoding="utf-8",
    )
    _, relatorio = check(caso["ficha"], "--gate", "leitura-integral")
    mensagens = falhas(relatorio)
    assert any("descrever o que a leitura verificou" in m for m in mensagens)
    assert any("sem número de trecho válido" in m for m in mensagens)


def test_releitura_e_local_apos_conferencia_mas_fonte_nova_invalida_amplo(
    caso: dict[str, Path],
) -> None:
    texto = caso["ficha"].read_text(encoding="utf-8")
    caso["ficha"].write_text(
        texto.replace(COMENTARIOS[0], "Silva delimita o prazo médio observado entre os tribunais."),
        encoding="utf-8",
    )
    _, relatorio = check(caso["ficha"], "--gate", "leitura-integral")
    assert not falhas(relatorio)

    caso["fonte"].write_text(
        caso["fonte"].read_text(encoding="utf-8") + "Nova ressalva estrutural da fonte.\n",
        encoding="utf-8",
    )
    _, relatorio = check(caso["ficha"], "--gate", "leitura-integral")
    assert any("não corresponde aos bytes" in m for m in falhas(relatorio))


def test_prosa_veda_ligacao_ao_artigo_e_avaliacao_do_autor(caso: dict[str, Path]) -> None:
    comentarios = list(COMENTARIOS)
    comentarios[2] = "A tese corrobora nossa hipótese sobre o ponto de contato."
    comentarios[6] = "Silva mostra, com razão, a via direta em quatro meses."
    caso["ficha"].write_text(montar_ficha(caso["fonte"], comentarios=comentarios), encoding="utf-8")
    _, relatorio = check(caso["ficha"], "--gate", "prosa")
    mensagens = falhas(relatorio)
    assert any("liga o autor a outro trabalho" in m for m in mensagens)
    assert any("avalia o autor" in m for m in mensagens)


def test_sintese_tem_tres_paragrafos_claros_sem_numero_inventado(caso: dict[str, Path]) -> None:
    caso["ficha"].write_text(montar_ficha(caso["fonte"], sintese=SINTESE[:2]), encoding="utf-8")
    _, relatorio = check(caso["ficha"], "--gate", "clareza-final")
    assert any(
        a["nivel"] == "WARN" and "2 parágrafos" in a["mensagem"]
        for a in relatorio["achados"]
    )
    sintese = list(SINTESE)
    sintese[1] = sintese[1].replace("240 pedidos", "250 pedidos")
    sintese[2] = "A conclusão " + sintese[2]
    caso["ficha"].write_text(montar_ficha(caso["fonte"], sintese=sintese), encoding="utf-8")
    _, relatorio = check(caso["ficha"], "--gate", "clareza-final")
    mensagens = falhas(relatorio)
    assert any("número 250" in m for m in mensagens)
    assert any("substantivo abstrato" in m for m in mensagens)
    caso["ficha"].write_text(montar_ficha(caso["fonte"], sintese=None), encoding="utf-8")
    _, relatorio = check(caso["ficha"], "--gate", "clareza-final")
    assert any("falta '## Síntese'" in m for m in falhas(relatorio))


def test_metricas_numericas_da_sintese_sao_alertas_sem_relaxar_remissoes(
    caso: dict[str, Path],
) -> None:
    longa = (
        "A autora mantém uma conclusão delimitada porque a amostra cobre somente três tribunais e "
        "não permite generalizar o resultado para todo o país, ainda que o prazo observado tenha "
        "diminuído quando existia um ponto de contato formalmente designado [11]."
    )
    _gravar(caso, sintese=[longa, "A autora preserva a ressalva da amostra [11]."])
    _, relatorio = check(caso["ficha"], "--gate", "clareza-final")
    numericos = [
        a
        for a in relatorio["achados"]
        if any(chave in a["mensagem"] for chave in ("parágrafos", "palavras;", "frase de", "média de"))
    ]
    assert numericos and all(a["nivel"] == "WARN" for a in numericos)

    _gravar(caso, sintese=[longa.replace(" [11]", ""), "A autora preserva a ressalva da amostra [11]."])
    _, relatorio = check(caso["ficha"], "--gate", "clareza-final")
    assert any("frase sem remissão" in m for m in falhas(relatorio))


def test_sintese_vazia_reprova_e_nominalizacao_densa_so_adverte(caso: dict[str, Path]) -> None:
    _gravar(caso, sintese=[])
    codigo, relatorio = check(caso["ficha"], "--gate", "clareza-final")
    assert codigo == 1
    assert any("síntese vazia" in m for m in falhas(relatorio))

    _gravar(caso, sintese=["Silva condiciona a comunicação à designação [3]."])
    codigo, relatorio = check(caso["ficha"], "--gate", "clareza-final")
    assert codigo == 0, falhas(relatorio)
    achados = [a for a in relatorio["achados"] if "nominalização densa" in a["mensagem"]]
    assert achados and all(a["nivel"] == "WARN" for a in achados)


def test_abertura_antiga_antes_do_primeiro_trecho_reprova(caso: dict[str, Path]) -> None:
    texto = caso["ficha"].read_text(encoding="utf-8")
    texto = texto.replace("\n---\n\n> ", "\n---\n\nSilva parte da demora dos pedidos.\n\n> ", 1)
    caso["ficha"].write_text(texto, encoding="utf-8")
    codigo, relatorio = check(caso["ficha"])
    assert codigo == 1
    assert any("prosa antes do primeiro trecho" in m for m in falhas(relatorio, "estrutura"))


def test_palavra_partida_por_espaco(caso: dict[str, Path]) -> None:
    fonte = caso["fonte"].read_text(encoding="utf-8")
    caso["fonte"].write_text(fonte.replace("entre tribunais vizinhos", "entre tribu nais vizinhos", 1), encoding="utf-8")
    trechos = citacoes()
    trechos[0] = (trechos[0][0].replace("tribunais", "tribu nais"), 11)
    caso["ficha"].write_text(montar_ficha(caso["fonte"], trechos=trechos), encoding="utf-8")
    _, relatorio = check(caso["ficha"], "--gate", "palavra-partida")
    assert any("«tribu nais» deveria ser «tribunais»" in m for m in falhas(relatorio))


def test_docx_abnt_gerado_sem_dependencia_externa(caso: dict[str, Path]) -> None:
    result = run_cli("fichamento-docx", str(caso["ficha"]))
    assert result.returncode == 0, result.stderr
    saida = json.loads(result.stdout)
    assert saida["trechos"] == 15 and saida["paragrafos_sintese"] == 3
    assert Path(saida["docx"]).stat().st_mode & 0o044
    with zipfile.ZipFile(saida["docx"]) as pacote:
        documento = pacote.read("word/document.xml").decode("utf-8")
    assert "FICHAMENTO" in documento and "SÍNTESE" in documento
    assert 'w:left="2268"' in documento
    assert "(SILVA, 2024, p. 11)" in documento
    assert "[1]" not in documento and "juízes encurta esse prazo." in documento
    assert "RASCUNHO" not in documento
    again = run_cli("fichamento-docx", str(caso["ficha"]))
    assert again.returncode == 2 and "--substituir" in again.stderr
    assert run_cli("fichamento-docx", str(caso["ficha"]), "--substituir").returncode == 0


def open_study(workspace: Path) -> str:
    result = run_cli("open", "--workspace", str(workspace), "--idea", "Caso sintético de fichamento de reconstrução.")
    assert result.returncode == 0, result.stderr
    return str(json.loads(result.stdout)["study_id"])


def add_source(workspace: Path, study: str, path: Path, work: str, access: str) -> dict[str, Any]:
    result = run_cli(
        "source-add", "--workspace", str(workspace), "--study", study, "--file", str(path),
        "--work-id", work, "--title", f"Obra {work}", "--language", "pt", "--access", access,
    )
    assert result.returncode == 0, result.stderr
    return dict(json.loads(result.stdout)["source"])


def test_registro_grava_um_fichamento_de_reconstrucao_por_trecho(caso: dict[str, Path]) -> None:
    workspace = caso["raiz"]
    study = open_study(workspace)
    fonte = add_source(workspace, study, caso["fonte"], "silva-2024", "full_text")
    modo_original = caso["ficha"].stat().st_mode & 0o777
    result = run_cli("fichamento-register", "--workspace", str(workspace), "--study", study, "--ficha", str(caso["ficha"]))
    assert result.returncode == 0, result.stderr
    saida = json.loads(result.stdout)
    assert len(saida["note_ids"]) == 15
    notas = workspace / "estudos" / study / "fichamentos"
    primeira = json.loads((notas / f"{saida['note_ids'][0]}.json").read_text(encoding="utf-8"))
    assert primeira["purpose"] == "author_reconstruction"
    assert primeira["support"] == "direct"
    assert primeira["claim"] == COMENTARIOS[0]
    assert primeira["reconstruction"] == {
        "document_id": "silva-2024-comunicacao-direta",
        "sequence": 1,
        "section": "1. Introdução",
        "page": "11",
        "added_in_full_reading": False,
    }
    assert primeira["field_origins"]["claim"] == "model_derived"
    quinta = json.loads((notas / f"{saida['note_ids'][4]}.json").read_text(encoding="utf-8"))
    assert "cen-\ntral" in quinta["passage"]["text"]
    assert quinta["passage"]["end_line"] == quinta["passage"]["start_line"] + 1
    decima = json.loads((notas / f"{saida['note_ids'][9]}.json").read_text(encoding="utf-8"))
    assert decima["reconstruction"]["added_in_full_reading"] is True
    texto = caso["ficha"].read_text(encoding="utf-8")
    assert caso["ficha"].stat().st_mode & 0o777 == modo_original
    assert f"source_id: {fonte['source_id']}" in texto
    assert all(n in texto for n in saida["note_ids"])
    assert run_cli("fichamento-check", str(caso["ficha"])).returncode == 0

    repetido = run_cli("fichamento-register", "--workspace", str(workspace), "--study", study, "--ficha", str(caso["ficha"]))
    assert repetido.returncode == 2 and "--substituir" in repetido.stderr
    nova = run_cli("fichamento-register", "--workspace", str(workspace), "--study", study, "--ficha", str(caso["ficha"]), "--substituir")
    assert nova.returncode == 0, nova.stderr
    texto = caso["ficha"].read_text(encoding="utf-8")
    assert "note_ids_anteriores:" in texto and saida["note_ids"][0] in texto
    assert len(list(notas.glob("*.json"))) == 30


def test_registro_recusa_fonte_so_com_resumo_e_gates_reprovados(caso: dict[str, Path]) -> None:
    workspace = caso["raiz"]
    study = open_study(workspace)
    add_source(workspace, study, caso["fonte"], "silva-2024", "abstract")
    result = run_cli("fichamento-register", "--workspace", str(workspace), "--study", study, "--ficha", str(caso["ficha"]))
    assert result.returncode == 2
    assert "resumo ou excerto não é fichado" in result.stderr
    assert not (workspace / "estudos" / study / "fichamentos").exists()
    sem_remissao = [SINTESE[0].replace(" [1]", "", 1)]
    caso["ficha"].write_text(montar_ficha(caso["fonte"], sintese=sem_remissao), encoding="utf-8")
    reprovada = run_cli("fichamento-register", "--workspace", str(workspace), "--study", study, "--ficha", str(caso["ficha"]))
    assert reprovada.returncode == 1 and "nenhum fichamento foi registrado" in reprovada.stderr


def nota_payload(fonte: dict[str, Any], **mudancas: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "source_id": fonte["source_id"],
        "source_sha256": fonte["content_sha256"],
        "purpose": "author_reconstruction",
        "reconstruction": {
            "document_id": "silva-2024", "sequence": 1, "section": "1. Introdução", "page": "11",
            "added_in_full_reading": False,
        },
        "claim": COMENTARIOS[0],
        "support": "direct",
        "passage": {"text": citacoes()[0][0], "start_line": 8, "end_line": 8},
        "source_position": COMENTARIOS[0],
        "interpretation": "Sem interpretação própria.",
        "hypothesis": None,
        "assessment": {
            "relevance": {"status": "not_examined", "text": "Não examinada."},
            "method": {"status": "not_examined", "text": "Não examinado."},
            "limitations": {"status": "not_examined", "text": "Não examinados."},
            "quality_status": "provisional",
        },
    }
    payload.update(mudancas)
    return payload


def test_contrato_de_source_note_para_reconstrucao(caso: dict[str, Path], tmp_path: Path) -> None:
    workspace = caso["raiz"]
    study = open_study(workspace)
    integral = add_source(workspace, study, caso["fonte"], "silva-2024", "full_text")
    resumo_path = tmp_path / "resumo.md"
    resumo_path.write_text("Os pedidos de cooperação entre tribunais vizinhos demoram, em média, oito meses para serem cumpridos.\n", encoding="utf-8")
    resumo = add_source(workspace, study, resumo_path, "silva-resumo", "abstract")
    arquivo = tmp_path / "nota.json"

    def registrar(payload: dict[str, Any]) -> subprocess.CompletedProcess[str]:
        arquivo.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return run_cli("source-note", "--workspace", str(workspace), "--study", study, "--note-file", str(arquivo))

    ok = registrar(nota_payload(integral))
    assert ok.returncode == 0, ok.stderr
    assert json.loads(ok.stdout)["note"]["notice"].startswith("O localizador literal foi conferido; claim descreve o passo")

    sem_integral = nota_payload(resumo, passage={"text": citacoes()[0][0], "start_line": 1, "end_line": 1})
    recusado = registrar(sem_integral)
    assert recusado.returncode == 2 and "exige texto integral" in recusado.stderr

    assert "apoio direct" in registrar(nota_payload(integral, support="partial")).stderr
    assert "não registra hipótese" in registrar(nota_payload(integral, hypothesis="Talvez.")).stderr
    avaliado = nota_payload(integral)
    avaliado["assessment"]["relevance"] = {"status": "examined", "text": "Útil ao artigo."}
    assert "pertinência ao artigo" in registrar(avaliado).stderr
    sem_bloco = nota_payload(integral)
    del sem_bloco["reconstruction"]
    assert "exige o bloco reconstruction" in registrar(sem_bloco).stderr
    misturado = nota_payload(integral, purpose="claim_examination")
    assert "somente ao fichamento de reconstrução" in registrar(misturado).stderr

    legado = nota_payload(integral)
    del legado["purpose"], legado["reconstruction"]
    legado["support"] = "partial"
    antigo = registrar(legado)
    assert antigo.returncode == 0, antigo.stderr
    nota = json.loads(antigo.stdout)["note"]
    assert "purpose" not in nota and "reconstruction" not in nota
    assert set(nota["field_origins"]) == {"passage", "source_position", "interpretation", "hypothesis", "assessment"}


def test_escrita_recusa_fichamento_sem_texto_integral_como_apoio(caso: dict[str, Path], tmp_path: Path) -> None:
    from academic_research import writing

    workspace = caso["raiz"]
    study = open_study(workspace)
    resumo_path = tmp_path / "resumo.md"
    resumo_path.write_text("Os pedidos entre tribunais vizinhos demoram oito meses.\n", encoding="utf-8")
    resumo = add_source(workspace, study, resumo_path, "silva-resumo", "abstract")
    integral = add_source(workspace, study, caso["fonte"], "silva-2024", "full_text")
    notas: dict[str, str] = {}
    for rotulo, fonte, passagem in (
        ("resumo", resumo, {"text": "Os pedidos entre tribunais vizinhos demoram oito meses.", "start_line": 1, "end_line": 1}),
        ("integral", integral, {"text": citacoes()[0][0], "start_line": 8, "end_line": 8}),
    ):
        payload = nota_payload(fonte, passage=passagem, support="partial")
        del payload["purpose"], payload["reconstruction"]
        arquivo = tmp_path / f"{rotulo}.json"
        arquivo.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        result = run_cli("source-note", "--workspace", str(workspace), "--study", study, "--note-file", str(arquivo))
        assert result.returncode == 0, result.stderr
        notas[rotulo] = json.loads(result.stdout)["note"]["note_id"]
    study_directory = workspace / "estudos" / study

    def uso(rotulo: str) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
        nota = json.loads((study_directory / "fichamentos" / f"{notas[rotulo]}.json").read_text(encoding="utf-8"))
        referencia = {k: nota[k] for k in ("note_id", "source_id", "source_sha256", "support")}
        usos = [{
            "use_id": "uso-1", "claim_id": "a1", "citation_id": "ref-1", **referencia,
            "locator": {"start_line": nota["passage"]["start_line"], "end_line": nota["passage"]["end_line"]},
        }]
        return usos, {"a1": {"claim_id": "a1", "evidence": [referencia]}}

    usos, claims = uso("integral")
    assert writing._validate_evidence_uses(usos, ["a1"], claims, study_directory, study, {})[0]["note_id"] == notas["integral"]
    usos, claims = uso("resumo")
    with pytest.raises(ValueError, match="sem texto integral não sustenta afirmação"):
        writing._validate_evidence_uses(usos, ["a1"], claims, study_directory, study, {})


def test_lote_relata_cada_obra_e_lista_pendencias_sem_texto_integral(caso: dict[str, Path], tmp_path: Path) -> None:
    workspace = caso["raiz"]
    study = open_study(workspace)
    add_source(workspace, study, caso["fonte"], "silva-2024", "full_text")
    resumo_path = tmp_path / "resumo.md"
    resumo_path.write_text("Resumo de outra obra, sem texto integral.\n", encoding="utf-8")
    add_source(workspace, study, resumo_path, "souza-2023", "abstract")
    outra = tmp_path / "fontes" / "costa-2022.md"
    outra.write_text(fonte_sintetica().replace("Revista Sintética", "Revista Paralela"), encoding="utf-8")
    add_source(workspace, study, outra, "costa-2022", "full_text")

    antes = run_cli("fichamento-batch", "--workspace", str(workspace), "--study", study, "--json")
    assert antes.returncode == 0, antes.stderr
    estados = {o["work_id"]: o["status"] for o in json.loads(antes.stdout)["obras"]}
    assert estados == {"silva-2024": "ficha_sem_registro", "souza-2023": "pendente_sem_texto_integral", "costa-2022": "a_fichar"}

    assert run_cli("fichamento-register", "--workspace", str(workspace), "--study", study, "--ficha", str(caso["ficha"])).returncode == 0
    relatorio_path = tmp_path / "relatorios" / "lote.json"
    depois = run_cli("fichamento-batch", "--workspace", str(workspace), "--study", study, "--output", str(relatorio_path))
    assert depois.returncode == 0, depois.stderr
    relatorio = json.loads(relatorio_path.read_text(encoding="utf-8"))
    silva = next(o for o in relatorio["obras"] if o["work_id"] == "silva-2024")
    assert silva["status"] == "fichada"
    assert silva["trechos"] == 15 and silva["note_ids"] == 15
    assert silva["secoes"]["com_trecho"] == 4
    assert relatorio["totais"] == {"fichada": 1, "pendente_sem_texto_integral": 1, "a_fichar": 1}
    assert run_cli("fichamento-batch", "--workspace", str(workspace), "--study", study, "--output", str(relatorio_path)).returncode == 2


@pytest.mark.skipif(not shutil.which("pdftotext") or not shutil.which("pdfinfo"), reason="pdftotext indisponível")
def test_conversao_local_grava_marcas_de_pagina_e_nao_sobrescreve(tmp_path: Path) -> None:
    pdf = PROJECT_ROOT / "examples" / "corpus" / "textual-pt-en.pdf"
    destino = tmp_path / "convertido.md"
    result = run_cli("fichamento-convert", "--pdf", str(pdf), "--output", str(destino), "--page-offset", "10")
    assert result.returncode == 0, result.stderr
    texto = destino.read_text(encoding="utf-8")
    assert "<!-- page: 11 -->" in texto
    assert run_cli("fichamento-convert", "--pdf", str(pdf), "--output", str(destino)).returncode == 2


def test_hifen_suave_na_quebra_e_chamada_de_nota_colada() -> None:
    from academic_research.fichamento import FonteIndexada

    fonte = FonteIndexada(
        "<!-- page: 3 -->\nEn la crimi\u00ad\n\u00adnalidad digital, la cooperación en Internet7, mejora"
        " “siempre que sea similar”31. Fin del texto.\n"
        "7 Nota sobre Internet.\n31 Nota sobre la similitud.\n"
    )
    assert fonte.localizar(["En la criminalidad digital, la cooperación en Internet, mejora “siempre que sea similar”."])
    assert fonte.localizar(["la cooperación en Internet7, mejora"])
    assert fonte.localizar(["En la criminalidad digital, la cooperación en Internet, empeora"]) is None
    assert fonte.pagina(20) == 3


def test_chamada_de_nota_so_sai_quando_a_nota_existe_na_pagina() -> None:
    from academic_research.fichamento import FonteIndexada

    texto = (
        "<!-- page: 3 -->\nEl G7, la Web3, la COVID19, Pérez 2020a y el Internet7, según la nota.\n"
        "7 Nota de rodapé real.\n"
    )
    fonte = FonteIndexada(texto)
    assert fonte.localizar(["El G7, la Web3, la COVID19, Pérez 2020a y el Internet, según la nota."])
    for mutilado in ("El G, la Web3", "la Web, la COVID19", "la COVID, Pérez", "Pérez a y el"):
        assert fonte.localizar([mutilado]) is None, mutilado
    sem_nota = FonteIndexada("<!-- page: 3 -->\nEl Internet7, según la nota.\n")
    assert sem_nota.localizar(["El Internet, según la nota."]) is None


def test_rodape_academico_numerado_com_ponto_sai_do_corpo() -> None:
    from academic_research.fichamento import FonteIndexada

    fonte = FonteIndexada(
        "## Página 5\n"
        "<!-- pdf-page:5; extraction:text_layer -->\n"
        "A confiança não deve ser cega.3 A ressalva continua.4\n"
        "   3. Referência bibliográfica da primeira afirmação.\n"
        "   4. Referência bibliográfica da ressalva.\n"
    )

    assert fonte.localizar(["A confiança não deve ser cega. A ressalva continua."])
    assert "Referência bibliográfica" not in fonte.texto_corpo()


def test_titulo_tecnico_de_pagina_nao_interrompe_frase() -> None:
    from academic_research.fichamento import FonteIndexada

    fonte = FonteIndexada(
        "## Página 5\n"
        "<!-- pdf-page:5; extraction:text_layer -->\n"
        "A cooperação liga órgãos públicos\n"
        "## Página 6\n"
        "<!-- pdf-page:6; extraction:text_layer -->\n"
        "responsáveis por relações exteriores.\n"
    )

    assert fonte.localizar(["A cooperação liga órgãos públicos responsáveis por relações exteriores."])
    assert "## Página" not in fonte.texto_corpo()


def test_continuacao_bibliografica_sem_numero_sai_antes_do_rodape_seguinte() -> None:
    from academic_research.fichamento import FonteIndexada

    fonte = FonteIndexada(
        "## Página 5\n"
        "<!-- pdf-page:5; extraction:text_layer -->\n"
        "Contexto anterior.27\n"
        "   27. Council Regulation, O.J. 2003, L 50/1.\n"
        "## Página 6\n"
        "<!-- pdf-page:6; extraction:text_layer -->\n"
        "A regra aplica-se.28\n\n"
        "Repealed by Regulation (EU) No. 604/2013, O.J. 2013, L 180/31.\n"
        "   28. Referência da regra.\n"
        "## Página 7\n"
        "<!-- pdf-page:7; extraction:text_layer -->\n"
        "A ressalva limita a regra.\n"
    )

    assert fonte.localizar(["A regra aplica-se. A ressalva limita a regra."])
    assert "Repealed by Regulation" not in fonte.texto_corpo()


def test_paragrafo_de_corpo_com_duas_referencias_legais_nao_vira_rodape() -> None:
    from academic_research.fichamento import FonteIndexada

    fonte = FonteIndexada(
        "## Página 5\n"
        "<!-- pdf-page:5; extraction:text_layer -->\n"
        "Contexto anterior.27\n"
        "   27. Council Regulation, O.J. 2003, L 50/1.\n"
        "## Página 6\n"
        "<!-- pdf-page:6; extraction:text_layer -->\n"
        "A regra aplica-se.28\n\n"
        "Regulation (EU) No. 604/2013 and Directive 2013/32 protect different interests.\n"
        "   28. Referência da regra.\n"
    )

    assert "protect different interests" in fonte.texto_corpo()


# ------------------------------------------------------ casos adversariais


def _gravar(caso: dict[str, Path], fonte: str | None = None, **mudancas: Any) -> None:
    if fonte is not None:
        caso["fonte"].write_text(fonte, encoding="utf-8")
    caso["ficha"].write_text(montar_ficha(caso["fonte"], **mudancas), encoding="utf-8")


def test_palavra_partida_ignora_palavra_funcional_e_flexao(caso: dict[str, Path]) -> None:
    from collections import Counter

    from academic_research.fichamento import par_partido

    contagem = Counter({"cuál": 1, "es": 9, "cuáles": 4, "tribu": 1, "nais": 1, "tribunais": 5, "tribunal": 6, "tribunales": 3})
    assert not par_partido("cuál", "es", contagem)
    assert not par_partido("tribunal", "es", contagem)
    assert par_partido("tribu", "nais", contagem)
    fonte = caso["fonte"].read_text(encoding="utf-8").replace(
        "O problema deste artigo é saber", "O problema deste artigo é saber cuál es", 1
    ) + "Cuáles cuáles cuáles cuáles.\n"
    trechos = citacoes()
    trechos[1] = (trechos[1][0].replace("é saber", "é saber cuál es"), 11)
    _gravar(caso, fonte, trechos=trechos)
    _, relatorio = check(caso["ficha"], "--gate", "palavra-partida")
    assert not falhas(relatorio)


def test_verbatim_so_junta_pedacos_que_o_gate_de_palavra_partida_reconhece(caso: dict[str, Path]) -> None:
    fonte = caso["fonte"].read_text(encoding="utf-8")
    fonte = fonte.replace("para serem cumpridos.", "para serem cumpridos, sino accountabi lity de um modo geral.", 1)
    fonte += "A accountability aparece aqui. Outra accountability. Mais accountability.\n"
    base = citacoes()
    original = base[0][0].replace("para serem cumpridos.", "para serem cumpridos, sino accountabi lity de um modo geral.")
    for texto, esperado in (
        (original.replace("accountabi lity", "accountability"), True),
        (original.replace("sino", "si no"), False),
        (original.replace("de um modo", "de ummodo"), False),
    ):
        trechos = list(base)
        trechos[0] = (texto, 11)
        _gravar(caso, fonte, trechos=trechos)
        _, relatorio = check(caso["ficha"], "--gate", "verbatim")
        confere = not any("não confere com a fonte" in m for m in falhas(relatorio))
        assert confere is esperado, texto


def test_supressao_exige_seis_palavras_e_recusa_negacao(caso: dict[str, Path]) -> None:
    trechos = citacoes()
    trechos[12] = ("Sem essa designação, a via direta [...] apresenta vantagem sobre a autoridade central.", 14)
    _gravar(caso, trechos=trechos)
    _, relatorio = check(caso["ficha"], "--gate", "verbatim")
    assert any("apaga só a negação «não»" in m for m in falhas(relatorio))
    trechos[12] = ("Sem essa designação, a via [...] vantagem sobre a autoridade central.", 14)
    _gravar(caso, trechos=trechos)
    _, relatorio = check(caso["ficha"], "--gate", "verbatim")
    assert any("o vão mínimo é de 6 palavras" in m for m in falhas(relatorio))
    trechos[12] = ("Sem essa designação, [...] sobre a autoridade central.", 14)
    _gravar(caso, trechos=trechos)
    _, relatorio = check(caso["ficha"], "--gate", "verbatim")
    assert not [m for m in falhas(relatorio) if "supressão" in m]


PONDERACOES = [
    ("es", "Sin perjuicio de que el texto de la propuesta sea tecnológicamente neutro, hace referencia a la supervisión humana.", True),
    ("es", "Si bien la doctrina la ha criticado, la orden se mantiene.", True),
    ("es", "Aunque la doctrina la ha criticado, la orden se mantiene.", True),
    ("es", "En cambio, la práctica muestra lo contrario.", True),
    ("es", "Pese a ello, la práctica muestra lo contrario.", True),
    ("es", "Empero, la práctica muestra lo contrario.", True),
    ("pt", "Não obstante, a prática mostra o contrário.", True),
    ("pt", "Embora a doutrina a critique, a ordem se mantém.", True),
    ("pt", "Ainda que a doutrina a critique, a ordem se mantém.", True),
    ("pt", "Sem prejuízo disso, a prática mostra o contrário.", True),
    ("pt", "Em contrapartida, a prática mostra o contrário.", True),
    ("pt", "Isso, contudo, não vale para os casos urgentes.", True),
    ("en", "The data, however, show the opposite.", True),
    ("en", "Although scholars criticise it, the order stands.", True),
    ("en", "This does not mean, though, that it works in urgent cases.", True),
    ("en", "Still, the practice shows otherwise.", True),
    ("en", "Admittedly, the practice shows otherwise.", True),
    ("en", "In contrast, the practice shows otherwise.", True),
    ("en", "Notwithstanding this, the practice shows otherwise.", True),
    ("it", "Ciononostante, la prassi mostra il contrario.", True),
    ("it", "Sebbene la dottrina lo critichi, l'ordine resta.", True),
    ("it", "Ma la prassi mostra il contrario.", True),
    ("it", "Va detto, tuttavia, che la prassi mostra il contrario.", True),
    ("it", "Nondimeno, la prassi mostra il contrario.", True),
    ("it", "Al contrario, la prassi mostra il contrario.", True),
    ("de", "Allerdings zeigt die Praxis das Gegenteil.", True),
    ("de", "Obwohl die Lehre sie kritisiert, bleibt sie bestehen.", True),
    ("de", "Die Praxis zeigt jedoch das Gegenteil.", True),
    ("de", "Doch die Praxis zeigt das Gegenteil.", True),
    ("de", "Gleichwohl zeigt die Praxis das Gegenteil.", True),
    ("de", "Zwar ist sie wirksam, aber nicht in Eilfällen.", True),
    ("fr", "Toutefois, la pratique montre le contraire.", True),
    ("fr", "Bien que la doctrine la critique, elle demeure.", True),
    ("fr", "Mais la pratique montre le contraire.", True),
    ("fr", "En revanche, la pratique montre le contraire.", True),
    ("fr", "Il n'en reste pas moins que la pratique montre le contraire.", True),
    ("fr", "Certes, elle est efficace, mais pas dans l'urgence.", True),
    ("es", "Pero, además, consideramos importante la garantía.", False),
    ("es", "Por otra parte, la propuesta crea un Centro europeo.", False),
    ("en", "Yet another example is the joint team.", False),
    ("pt", "Por outro lado, a proposta cria também um Centro europeu.", False),
    ("es", "Este es un dato descriptivo. No obstante, la práctica muestra lo contrario.", True),
]


@pytest.mark.parametrize("idioma,seguinte,esperado", PONDERACOES)
def test_ponderacao_por_idioma_nas_duas_frases_seguintes(idioma: str, seguinte: str, esperado: bool) -> None:
    from academic_research.fichamento import FonteIndexada, ponderacao_na_continuacao

    trecho = "La orden es eficaz."
    fonte = FonteIndexada(f"<!-- page: 1 -->\n{trecho} {seguinte}\n")
    local = fonte.localizar([trecho])
    frases = [f["texto"] for f in fonte.continuacao(local["fim"])]
    assert bool(ponderacao_na_continuacao(frases, idioma, trecho)) is esperado


def test_continuacao_pula_nota_de_rodape_e_cabecalho_ate_a_pagina_seguinte() -> None:
    from academic_research.fichamento import FonteIndexada, ponderacao_na_continuacao

    fonte = FonteIndexada(
        "<!-- page: 1 -->\n1\nRevista Sintética\nA ordem é eficaz em todos os casos examinados.7\n"
        "7 Nota de rodapé longa sobre outro assunto, sem ressalva alguma.\n"
        "<!-- page: 2 -->\n2\nRevista Sintética\nEste é um dado descritivo do acervo. No entanto, a prática mostra o contrário.\n"
    )
    local = fonte.localizar(["A ordem é eficaz em todos os casos examinados."])
    frases = [f["texto"] for f in fonte.continuacao(local["fim"])]
    assert frases == ["Este é um dado descritivo do acervo.", "No entanto, a prática mostra o contrário."]
    assert ponderacao_na_continuacao(frases, "pt")


def test_cobertura_avisa_lacuna_de_paginas_e_reprova_titulo_numerado_e_item_do_sumario(caso: dict[str, Path]) -> None:
    fonte = caso["fonte"].read_text(encoding="utf-8")
    extra = "".join(
        f"<!-- page: {p} -->\n{p}\n" + "\n".join(f"{nome} anexo, " + FILLER.format(k=900 + i) for i in range(6)) + "\n"
        for p, nome in ((15, "Primeiro"), (16, "Segundo"), (17, "Terceiro"))
    )
    _gravar(caso, fonte + extra)
    _, relatorio = check(caso["ficha"], "--gate", "cobertura")
    assert not falhas(relatorio)
    avisos = [a["mensagem"] for a in relatorio["achados"] if a["nivel"] == "WARN"]
    assert any("páginas 15 a 17 sem trecho" in m and "avalie" in m for m in avisos)
    assert not any("selecione trechos" in m for m in avisos)
    _gravar(caso, extra=["ausencias:", '  - "pp. 15-17 | registros sintéticos do acervo, sem passo do argumento"'])
    _, relatorio = check(caso["ficha"], "--gate", "cobertura")
    assert not falhas(relatorio)
    assert not any("páginas 15 a 17 sem trecho" in a["mensagem"] for a in relatorio["achados"])

    fonte = caso["fonte"].read_text(encoding="utf-8")
    fonte = fonte.replace("2. Método\n", "2. Método\n2.1. Coleta dos pedidos\n", 1)
    fonte = fonte.replace("Resumo:", "Sumário: 1. Introdução 2. Método 3. Resultados 4. Conclusão 5. Anexos\nResumo:", 1)
    ausencia = ["ausencias:", '  - "pp. 15-17 | registros sintéticos do acervo, sem passo do argumento"']
    _gravar(caso, fonte, extra=ausencia)
    _, relatorio = check(caso["ficha"], "--gate", "cobertura")
    mensagens = falhas(relatorio)
    assert any("título numerado fora de 'secoes': «2.1. Coleta dos pedidos»" in m for m in mensagens)
    assert any("o sumário da fonte traz «5. Anexos" in m for m in mensagens)
    _gravar(caso, extra=ausencia + ["nao_titulos:", '  - "2.1. Coleta | enumeração interna do método, sem parte própria"'])
    _, relatorio = check(caso["ficha"], "--gate", "cobertura")
    assert not any("2.1" in m for m in falhas(relatorio))


def test_titulo_numerado_ignora_nota_paragrafo_dispositivo_cabecalho_e_pagina_ausente(caso: dict[str, Path]) -> None:
    fonte = caso["fonte"].read_text(encoding="utf-8")
    longa = (
        "14 Em 29 de outubro de 2009, os recorrentes pediram ao tribunal a reabertura do processo de cobrança "
        "de dívida, tendo requerido\na anulação da referida sentença e a reapreciação da causa."
    )
    insercoes = "\n".join([
        "3. Ver o relatório anual do tribunal regional, v. 2, p. 14.",
        longa,
        "4 O artigo 1.o deste regulamento prevê:",
    ])
    fonte = fonte.replace("2. Método\n", "2. Método\n" + insercoes + "\n", 1)
    for pagina in (12, 13, 14):
        fonte = fonte.replace(f"<!-- page: {pagina} -->\n{pagina}\n", f"<!-- page: {pagina} -->\n{pagina}\n{pagina + 9} REVISTA SINTÉTICA DE ESTUDOS JUDICIAIS\n", 1)
    fonte += "".join(
        f"<!-- page: {p} -->\n{p}\n" + FILLER.format(k=950 + p * 10) + f"\n{p - 8}. {campo}\n\n"
        + "\n".join(FILLER.format(k=951 + p * 10 + i) for i in range(6)) + "\n"
        for p, campo in ((15, "Identificação do tribunal requerente"), (16, "Partes e representantes"), (17, "Ato a praticar"))
    )
    ausencia = ["ausencias:", '  - "pp. 15-17 | formulário anexo, sem passo do argumento"']
    _gravar(caso, fonte, extra=ausencia)
    _, relatorio = check(caso["ficha"], "--gate", "cobertura")
    assert not any("título numerado" in m for m in falhas(relatorio)), falhas(relatorio)
    _gravar(caso, fonte)
    _, relatorio = check(caso["ficha"], "--gate", "cobertura")
    assert any("título numerado fora de 'secoes': «7. Identificação do tribunal requerente»" in m for m in falhas(relatorio))


def test_sintese_exige_remissao_valida_por_frase(caso: dict[str, Path]) -> None:
    sintese = list(SINTESE)
    sintese[0] = sintese[0].replace("Silva parte de uma demora conhecida [1].", "Silva parte de uma demora conhecida.")
    sintese[1] = sintese[1].replace("três tribunais regionais, enviados de 2018 a 2022 [4].", "três tribunais regionais, enviados de 2018 a 2022 [5].")
    sintese[2] = sintese[2].replace("[12].", "[99].", 1)
    _gravar(caso, sintese=sintese)
    _, relatorio = check(caso["ficha"], "--gate", "clareza-final")
    mensagens = falhas(relatorio)
    assert any("frase sem remissão" in m and "demora conhecida" in m for m in mensagens)
    assert any("número 240 sem trecho citado" in m and "trecho 4" in m for m in mensagens)
    assert any("remissão a trecho inexistente (99)" in m for m in mensagens)


def test_acrescimo_motivado_pela_sintese_reprova(caso: dict[str, Path]) -> None:
    sha = hashlib.sha256(caso["fonte"].read_bytes()).hexdigest()
    _gravar(caso, leitura=[
        "leitura_integral:", f"  fonte_sha256: {sha}", "  resultado: acrescimos",
        '  conferido: "Leitura corrida das quatro seções conferiu ponderações, passos do argumento e a conclusão contra os trechos escolhidos."',
        "  acrescimos:", '    - "10 | a síntese falava da objeção sem trecho que a sustentasse"',
    ])
    _, relatorio = check(caso["ficha"], "--gate", "leitura-integral")
    assert any("motivado pela síntese" in m for m in falhas(relatorio))


def test_prosa_le_o_texto_bruto_e_nao_marca_homografo(caso: dict[str, Path]) -> None:
    comentarios = list(COMENTARIOS)
    comentarios[0] = "Silva parte do prazo médio, \"o que defendemos no artigo\", de oito meses."
    comentarios[1] = "A autora pergunta se o artigo 5 dos pais critica a pratica."
    _gravar(caso, comentarios=comentarios)
    _, relatorio = check(caso["ficha"], "--gate", "prosa")
    mensagens = falhas(relatorio)
    assert any("liga o autor a outro trabalho: defendemos" in m for m in mensagens)
    assert not any("sem acento" in m for m in mensagens)
    assert not any("o artigo" in m for m in mensagens)


def test_comentario_com_dado_do_autor_fora_do_trecho_avisa(caso: dict[str, Path]) -> None:
    comentarios = list(COMENTARIOS)
    comentarios[0] = "Silva parte do prazo de oito meses, depois de examinar 240 pedidos."
    _gravar(caso, comentarios=comentarios)
    _, relatorio = check(caso["ficha"], "--gate", "verbatim")
    assert any(a["nivel"] == "WARN" and "«240»" in a["mensagem"] for a in relatorio["achados"])


def test_docx_recusa_gates_vermelhos_salvo_rascunho_marcado(caso: dict[str, Path]) -> None:
    _gravar(caso, sintese=[SINTESE[0].replace(" [1]", "", 1)])
    recusado = run_cli("fichamento-docx", str(caso["ficha"]))
    assert recusado.returncode == 2 and "--ignorar-gates" in recusado.stderr
    rascunho = run_cli("fichamento-docx", str(caso["ficha"]), "--ignorar-gates")
    assert rascunho.returncode == 0, rascunho.stderr
    saida = json.loads(rascunho.stdout)
    assert saida["gates"] == "reprovados" and saida["docx"].endswith(" - RASCUNHO.docx")
    with zipfile.ZipFile(saida["docx"]) as pacote:
        assert "RASCUNHO COM" in pacote.read("word/document.xml").decode("utf-8")


def test_lote_marca_ficha_alterada_depois_do_registro(caso: dict[str, Path]) -> None:
    workspace = caso["raiz"]
    study = open_study(workspace)
    add_source(workspace, study, caso["fonte"], "silva-2024", "full_text")
    assert run_cli("fichamento-register", "--workspace", str(workspace), "--study", study, "--ficha", str(caso["ficha"])).returncode == 0
    texto = caso["ficha"].read_text(encoding="utf-8")
    assert "conteudo_sha256:" in texto
    caso["ficha"].write_text(texto.replace(COMENTARIOS[0], "Silva nega que exista prazo médio de oito meses."), encoding="utf-8")
    relatorio = json.loads(run_cli("fichamento-batch", "--workspace", str(workspace), "--study", study, "--json").stdout)
    assert relatorio["obras"][0]["status"] == "ficha_alterada_apos_registro"


def test_full_text_exige_evidencia_observavel(caso: dict[str, Path], tmp_path: Path) -> None:
    from academic_research import writing

    workspace = caso["raiz"]
    study = open_study(workspace)
    resumo = tmp_path / "resumo.md"
    resumo.write_text("Os pedidos entre tribunais vizinhos demoram oito meses.\n" * 3, encoding="utf-8")

    def adicionar(caminho: Path, obra: str, acesso: str) -> subprocess.CompletedProcess[str]:
        return run_cli(
            "source-add", "--workspace", str(workspace), "--study", study, "--file", str(caminho),
            "--work-id", obra, "--title", "Obra", "--language", "pt", "--access", acesso,
        )

    curto = adicionar(resumo, "obra-x", "full_text")
    assert curto.returncode == 2 and "evidência observável" in curto.stderr
    assert adicionar(resumo, "obra-x", "abstract").returncode == 0
    relabel = adicionar(resumo, "obra-y", "full_text")
    assert relabel.returncode == 2 and "já estão registrados como abstract" in relabel.stderr

    integral = add_source(workspace, study, caso["fonte"], "silva-2024", "full_text")
    assert integral["access"]["evidence"]["kind"] == "observed_extent"
    payload = nota_payload(integral, support="partial")
    del payload["purpose"], payload["reconstruction"]
    arquivo = tmp_path / "nota.json"
    arquivo.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    nota = json.loads(run_cli("source-note", "--workspace", str(workspace), "--study", study, "--note-file", str(arquivo)).stdout)["note"]
    study_directory = workspace / "estudos" / study
    metadata_path = study_directory / "fontes" / integral["source_id"] / "metadata.json"
    legado = json.loads(metadata_path.read_text(encoding="utf-8"))
    del legado["access"]["evidence"]
    metadata_path.write_text(json.dumps(legado, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    referencia = {k: nota[k] for k in ("note_id", "source_id", "source_sha256", "support")}
    usos = [{"use_id": "u1", "claim_id": "a1", "citation_id": "ref-1", **referencia, "locator": {"start_line": 8, "end_line": 8}}]
    with pytest.raises(ValueError, match="sem evidência observável registrada"):
        writing._validate_evidence_uses(usos, ["a1"], {"a1": {"claim_id": "a1", "evidence": [referencia]}}, study_directory, study, {})
    batch = json.loads(run_cli("fichamento-batch", "--workspace", str(workspace), "--study", study, "--json").stdout)
    silva = next(o for o in batch["obras"] if o["work_id"] == "silva-2024")
    assert silva["status"] == "pendente_sem_texto_integral" and "sem evidência" in silva["motivo"]
    de_novo = add_source(workspace, study, caso["fonte"], "silva-2024", "full_text")
    assert de_novo["access"]["evidence"]["kind"] == "observed_extent"
    assert writing._validate_evidence_uses(usos, ["a1"], {"a1": {"claim_id": "a1", "evidence": [referencia]}}, study_directory, study, {})


def com_traducoes(ficha: str, traducoes: list[str | None]) -> str:
    """Põe a linha 'Tradução:' logo abaixo de cada citação, antes do comentário."""
    linhas = ficha.split("\n")
    saida: list[str] = []
    n = 0
    for i, linha in enumerate(linhas):
        saida.append(linha)
        if linha.startswith("> "):
            traducao = traducoes[n] if n < len(traducoes) else None
            n += 1
            if traducao is not None:
                saida += ["", f"Tradução: {traducao}"]
    return "\n".join(saida)


def traducoes_fieis() -> list[str | None]:
    # A fonte sintética é portuguesa; com idioma declarado estrangeiro, a "tradução"
    # repete o sentido com os mesmos números e nomes do original.
    return [texto for texto, _ in citacoes()]


def test_trecho_em_lingua_estrangeira_exige_traducao_logo_abaixo(caso: dict[str, Path]) -> None:
    caso["ficha"].write_text(montar_ficha(caso["fonte"], extra=["idioma: en"]), encoding="utf-8")
    _, relatorio = check(caso["ficha"], "--gate", "traducao")
    sem = [m for m in falhas(relatorio, "traducao") if "sem tradução" in m]
    assert len(sem) == 15

    caso["ficha"].write_text(com_traducoes(montar_ficha(caso["fonte"], extra=["idioma: en"]), traducoes_fieis()), encoding="utf-8")
    codigo, relatorio = check(caso["ficha"], "--gate", "estrutura,verbatim,traducao,prosa,clareza-final")
    assert codigo == 0, falhas(relatorio)

    caso["ficha"].write_text(com_traducoes(montar_ficha(caso["fonte"]), traducoes_fieis()[:1]), encoding="utf-8")
    _, relatorio = check(caso["ficha"], "--gate", "traducao")
    assert any("tradução em ficha de fonte em português" in m for m in falhas(relatorio, "traducao"))


def test_traducao_vazia_fora_do_lugar_ou_colada_reprova(caso: dict[str, Path]) -> None:
    base = montar_ficha(caso["fonte"], extra=["idioma: es"])
    traducoes = traducoes_fieis()
    traducoes[0] = ""
    texto = com_traducoes(base, traducoes)
    comentario = COMENTARIOS[1]
    texto = texto.replace(comentario + "\n", comentario + "\n\nTradução: tradução depois do comentário.\n", 1)
    texto = texto.replace("---\n\n> ", "---\n\nTradução: antes de qualquer trecho.\n\n> ", 1)
    caso["ficha"].write_text(texto, encoding="utf-8")
    _, relatorio = check(caso["ficha"], "--gate", "traducao")
    mensagens = falhas(relatorio, "traducao")
    assert "tradução vazia" in mensagens
    assert any("depois do comentário do trecho 2" in m for m in mensagens)
    assert any("antes do primeiro trecho" in m for m in mensagens)

    colada = com_traducoes(base, traducoes_fieis()).replace("(SILVA, 2024, p. 11)\n\nTradução:", "(SILVA, 2024, p. 11)\nTradução:", 1)
    caso["ficha"].write_text(colada, encoding="utf-8")
    _, relatorio = check(caso["ficha"], "--gate", "estrutura")
    assert any("citação e tradução precisam de uma linha em branco" in m for m in falhas(relatorio, "estrutura"))


def test_traducao_nao_passa_pelo_verbatim_nem_introduz_numero_ou_nome(caso: dict[str, Path]) -> None:
    traducoes = traducoes_fieis()
    traducoes[0] = (
        "Cooperation requests between neighbouring courts take, on average, eight months to be fulfilled, "
        "a delay that the author treats as the starting point of the whole inquiry into direct communication."
    )
    traducoes[3] = "The research examined 240 requests sent between 2018 and 2023 by three regional courts."
    traducoes[6] = "Directly transmitted requests were fulfilled in four months, as Silva reports."
    caso["ficha"].write_text(com_traducoes(montar_ficha(caso["fonte"], extra=["idioma: en"]), traducoes), encoding="utf-8")
    _, relatorio = check(caso["ficha"], "--gate", "verbatim,traducao")
    assert not falhas(relatorio, "verbatim")
    mensagens = falhas(relatorio, "traducao")
    assert any("número «2023»" in m for m in mensagens)
    assert not any("«240»" in m or "«2018»" in m for m in mensagens)
    assert any("«Silva»" in m for m in mensagens)
    assert len(mensagens) == 2


def test_docx_poe_traducao_abaixo_da_citacao_em_italico(caso: dict[str, Path]) -> None:
    traducoes = traducoes_fieis()
    traducoes[0] = "Tradução sintética do primeiro trecho, sem aspas."
    caso["ficha"].write_text(com_traducoes(montar_ficha(caso["fonte"], extra=["idioma: en"]), traducoes), encoding="utf-8")
    result = run_cli("fichamento-docx", str(caso["ficha"]), "--ignorar-gates")
    assert result.returncode == 0, result.stderr
    with zipfile.ZipFile(json.loads(result.stdout)["docx"]) as pacote:
        documento = pacote.read("word/document.xml").decode("utf-8")
    citacao = documento.index("(SILVA, 2024, p. 11)")
    traducao = documento.index("Tradução sintética do primeiro trecho, sem aspas.")
    comentario = documento.index(COMENTARIOS[0])
    assert citacao < traducao < comentario
    paragrafo = documento[documento.rindex("<w:p>", 0, traducao) : traducao]
    assert 'w:left="2268"' in paragrafo and "<w:i/>" in paragrafo and 'w:sz w:val="20"' in paragrafo
    assert "“Tradução sintética" not in documento and "Tradução:" not in documento


def test_registro_guarda_traducao_sem_alterar_a_passagem(caso: dict[str, Path]) -> None:
    workspace = caso["raiz"]
    study = open_study(workspace)
    add_source(workspace, study, caso["fonte"], "silva-2024", "full_text")
    traducoes = traducoes_fieis()
    caso["ficha"].write_text(com_traducoes(montar_ficha(caso["fonte"], extra=["idioma: en"]), traducoes), encoding="utf-8")
    result = run_cli("fichamento-register", "--workspace", str(workspace), "--study", study, "--ficha", str(caso["ficha"]))
    assert result.returncode == 0, result.stderr
    note_ids = json.loads(result.stdout)["note_ids"]
    notas = workspace / "estudos" / study / "fichamentos"
    primeira = json.loads((notas / f"{note_ids[0]}.json").read_text(encoding="utf-8"))
    assert primeira["reconstruction"]["translation"] == traducoes[0]
    assert primeira["passage"]["text"] == citacoes()[0][0]

    texto = caso["ficha"].read_text(encoding="utf-8").replace(f"Tradução: {traducoes[0]}", "Tradução: Outra versão fiel do primeiro trecho.", 1)
    caso["ficha"].write_text(texto, encoding="utf-8")
    lote = run_cli("fichamento-batch", "--workspace", str(workspace), "--study", study, "--fichas", str(caso["ficha"].parent), "--json")
    assert "ficha_alterada_apos_registro" in lote.stdout, lote.stdout + lote.stderr


def test_conferencia_descritiva_curta_preserva_exigencia_de_leitura(caso):
    texto = caso["ficha"].read_text()
    antigo = "Leitura corrida das quatro seções conferiu ponderações, passos do argumento e a conclusão contra os trechos escolhidos."
    caso["ficha"].write_text(texto.replace(antigo, "Argumento e ressalvas conferidos integralmente."))
    _, relatorio = check(caso["ficha"], "--gate", "leitura-integral")
    assert not falhas(relatorio)
    caso["ficha"].write_text(caso["ficha"].read_text().replace("Argumento e ressalvas conferidos integralmente.", ""))
    _, relatorio = check(caso["ficha"], "--gate", "leitura-integral")
    assert any("descrever" in m for m in falhas(relatorio))
