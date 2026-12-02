"""Fichamento de reconstrução: gates, Word ABNT, registro no estudo e lote.

O fichamento reconstrói o texto do autor pelas palavras dele. Trechos literais,
na ordem do texto, com um comentário curto cada, permitem a quem lê só os
trechos reconstruir o trabalho inteiro. Depois da seleção vem a leitura integral
em uma passada, cujo resultado fica registrado no próprio arquivo, e só então os
três parágrafos de síntese, cada frase com remissão aos trechos que a sustentam.

O módulo usa somente a biblioteca padrão. Ele não escolhe trechos nem escreve
comentários: confere o que é mecanicamente verificável no arquivo que a skill
produziu, monta o Word e grava cada trecho como fichamento do estudo.
"""

from __future__ import annotations

import argparse
import bisect
import collections
import functools
import hashlib
import json
import math
import os
import re
from collections import Counter
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from xml.sax.saxutils import escape

TITULO_PALAVRAS_CURTO = 12
TITULO_PALAVRAS_ISOLADO = 20
TITULO_REPETIDO = 3
LARGURA_DE_PARAGRAFO = 0.8
VAO_MAXIMO = 220
VAO_MINIMO_PALAVRAS = 6
TITULO_SINTESE = "## Síntese"
PREFIXO_TRADUCAO = "Tradução:"
LINHA_TRADUCAO = re.compile(r"^Tradução:[ \t]*(.*)\Z", re.S)
PARAGRAFOS_SINTESE = 3
PALAVRAS_SINTESE = (90, 160)
MIN_PALAVRAS_FONTE = 1000
LACUNA_PAGINAS = 3
PALAVRAS_PAGINA_DE_CORPO = 40
TETO_FRASE = 26
TETO_MEDIA = 20
PALAVRAS_POR_NOMINALIZACAO = 12
FREQ_JUNTO = 3
FREQ_RARO = 2

# Palavras funcionais frequentes: par em que um dos pedaços é uma delas não é
# palavra partida (`cuál es` não é `cuáles`, `de mais` não é `demais`).
FUNCIONAIS = {
    "a", "à", "ao", "aos", "as", "às", "o", "os", "e", "é", "em", "no", "na", "nos", "nas", "do", "da",
    "dos", "das", "de", "um", "uma", "se", "que", "com", "por", "para", "mas", "ou", "já", "só",
    "es", "el", "la", "lo", "los", "las", "en", "un", "una", "y", "del", "al", "le", "su", "sus", "ha",
    "son", "con", "sin", "ni", "si", "is", "in", "of", "to", "the", "an", "and", "or", "at", "be", "by",
    "it", "on", "are", "was", "has", "as", "di", "il", "gli", "che", "per", "non", "della", "ed",
    "der", "die", "das", "den", "dem", "des", "und", "ist", "im", "zu", "ein", "eine", "nicht", "von",
    "mit", "les", "des", "du", "et", "est", "une", "qui", "ne", "pas", "ce", "au", "aux",
}
# Terminação que, colada a palavra já frequente, forma a flexão dela.
SUFIXOS_FLEXAO = {"s", "es", "os", "as", "a", "o", "e", "en", "er", "n", "ns", "is", "em", "el"}
NEGACOES = {"no", "não", "nao", "nem", "not", "nicht", "kein", "keine", "keinen", "keiner", "ne", "non", "ni", "pas"}

INVISIVEIS = {
    "­": "hífen suave",
    "﻿": "BOM",
    "​": "espaço de largura zero",
    "‌": "separador de largura zero",
    "‍": "ligador de largura zero",
    "⁠": "ligador de palavra",
}
MARCA_PAGINA = re.compile(r"<!--\s*(?:page:\s*(\d+)|pdf-page:\s*(\d+))[^>]*-->")
COMENTARIO_HTML = re.compile(r"<!--.*?-->", re.S)
CHAMADA = re.compile(r"\s*\(([^()]*\d{4}[a-z]?[^()]*)\)\s*$")
PAGINA_CHAMADA = re.compile(r"\bp\.\s*(\d+)(?:\s*[-–]\s*(\d+))?")
FECHO_ABERTO = re.compile(
    r"\b(em|de|do|da|dos|das|no|na|para|por|com|que|e|ou|ao|entre|sobre|sem|"
    r"el|la|los|las|en|del|y|con|of|the|to|and|in|for|with)$",
    re.I,
)
RESUMO_INICIO = re.compile(
    r"^\s*(?:#+\s*)?(resumo|resumen|abstract|riassunto|zusammenfassung|résumé|summary)\b\s*[:.\-–—]?",
    re.I,
)
RESUMO_FIM = re.compile(
    r"^\s*(?:#+\s*)?(palavras-chave|palavras chave|palabras clave|keywords|key words|parole chiave|"
    r"schlüsselwörter|mots-clés|sumário|sumario|summary of contents)\b",
    re.I,
)
TITULO_PAGINA = re.compile(r"^\s*#+\s*P[áa]gina\s+\d+\s*$", re.I | re.M)
NOTA_RODAPE = re.compile(r"^[ \t]*(\d{1,3})(?:[.)])?[ \t]+\S")
CHAMADA_COLADA = re.compile(r"(?:(?<=[^\W\d_])|(?<=[”’\"»).,;:]))(\d{1,3})(?!\w)")
PISTA_CONTINUACAO_NOTA = re.compile(
    r"\b(?:Regulation|Directive)\s*(?:\([A-Z]{2}\))?\s*(?:No\.?\s*)?\d|"
    r"\bCases?\s+[CT]-?\d|\bjudgment of\s+\d|\bparas?\.\s*\d|"
    r"(?:O\.J\.|op\. cit\.|supra note|EU:C:|Appl\. No\.|Ibid\.)|\bdoi\b|https?://",
    re.I,
)
INICIO_CONTINUACAO_NOTA = re.compile(
    r"^\s*(?:(?:Repealed|Amended|Replaced|Inserted|Modified)\s+by\b|"
    r"(?:See|Cf\.?|Compare|But see|For)\b|(?:Ibid\.|Id\.))",
    re.I,
)
TITULO_NUMERADO = re.compile(
    r"^[ \t#>*]*(\d+(?:\.\d+)*)(\.?)[ \t]+([A-ZÁÉÍÓÚÂÊÔÃÕÀÇÑ¿¡«“\"][^\n]*)$", re.M
)
SUMARIO = re.compile(
    r"^[ \t#*]*(sum[aá]rio|contents|table of contents|sommaire|inhaltsverzeichnis|indice|índice)[ \t]*(:|$)",
    re.I | re.M,
)
ITEM_SUMARIO = re.compile(r"(?:^|(?<=\s))(\d{1,2}(?:\.\d+)*)\.?\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÀÇÑ¿¡])")
INTERVALO_PAGINAS = re.compile(r"^\s*p{1,2}\.\s*(\d+)(?:\s*[-–]\s*(\d+))?\s*$", re.I)
REMISSAO = re.compile(r"\s*\[(\d+(?:\s*,\s*\d+)*)\]")
REMISSAO_FINAL = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\][.!?…][\"”’»)]*$")
FIM_DE_FRASE = re.compile(
    r"(?<=[.!?…])[\"”’»)]*\s+(?=[¿¡\"“«(]?[A-ZÁÉÍÓÚÂÊÎÔÛÃÕÀÈÌÒÙÇÑÄËÏÖÜ])"
)

# Ponderação do autor na continuação do trecho, por idioma. `forte` vale em
# qualquer posição das duas frases seguintes; `inicio`, só na abertura de uma
# delas; `pares`, quando o primeiro termo aparece e o segundo vem depois.
PONDERACAO: dict[str, dict[str, Any]] = {
    "pt": {
        "forte": [
            r"no entanto", r"entretanto", r"contudo", r"todavia", r"porém", r"não obstante", r"embora",
            r"ainda que", r"ainda assim", r"apesar d(?:e|o|a|os|as|isso|isto)", r"sem prejuízo",
            r"em contrapartida", r"ao contrário", r"pelo contrário", r"mesmo assim", r"conquanto",
            r"se bem que",
        ],
        "inicio": [r"mas(?!\s+(?:também|ainda)\b)", r"só que"],
        "pares": [(r"por um lado", r"por outro")],
    },
    "es": {
        "forte": [
            r"sin embargo", r"no obstante", r"empero", r"con todo(?=\s*,)", r"aun así", r"aunque", r"si bien",
            r"pese a", r"a pesar de", r"sin perjuicio de", r"en cambio", r"por el contrario", r"al contrario",
            r"ahora bien", r"ello no obsta",
        ],
        "inicio": [r"pero(?!,?\s+(?:además|también|asimismo)\b)"],
        "pares": [(r"por un lado", r"por otro|por otra")],
    },
    "en": {
        "forte": [
            r"however", r"nevertheless", r"nonetheless", r"notwithstanding", r"although", r"even though",
            r"(?<=,)\s*though", r"though(?=\s*,)", r"in contrast", r"by contrast", r"on the contrary",
            r"on the other hand", r"that said", r"even so", r"admittedly", r"despite", r"in spite of",
            r"conversely", r"whereas",
        ],
        "inicio": [r"but", r"yet(?!\s+(?:another|more|again|further|other)\b)", r"still(?=\s*,)"],
        "pares": [(r"on the one hand", r"on the other")],
    },
    "it": {
        "forte": [
            r"tuttavia", r"ciononostante", r"nondimeno", r"nonostante", r"sebbene", r"benché", r"malgrado",
            r"al contrario", r"invece", r"eppure", r"però",
        ],
        "inicio": [r"ma"],
        "pares": [(r"da un lato", r"dall['’]altro")],
    },
    "de": {
        "forte": [
            r"jedoch", r"allerdings", r"dennoch", r"gleichwohl", r"obwohl", r"obgleich", r"trotzdem",
            r"hingegen", r"nichtsdestotrotz", r"demgegenüber", r"wenngleich",
        ],
        "inicio": [r"aber", r"doch"],
        "pares": [(r"zwar", r"aber|doch|jedoch"), (r"einerseits", r"andererseits")],
    },
    "fr": {
        "forte": [
            r"cependant", r"toutefois", r"néanmoins", r"pourtant", r"bien que", r"quoique", r"en revanche",
            r"au contraire", r"par contre", r"il n['’]en reste pas moins", r"malgré", r"nonobstant",
            r"cela dit",
        ],
        "inicio": [r"mais"],
        "pares": [(r"certes", r"mais"), (r"d['’]une part", r"d['’]autre part")],
    },
}
PONDERACAO_CONCESSIVA = re.compile(
    r"\b(pudiera parecer|podría parecer|poderia parecer|pode parecer|puede parecer|cabría pensar|"
    r"might seem|may seem|could seem|it may appear|at first sight|à primeira vista|a primera vista|"
    r"potrebbe sembrare|si potrebbe pensare|on pourrait penser|il pourrait sembler|man könnte meinen)\b",
    re.I,
)
PALAVRAS_IDIOMA = {
    "pt": {"não", "uma", "com", "para", "os", "do", "da", "dos", "das", "ao", "pelo", "pela", "em", "são"},
    "es": {"el", "los", "las", "del", "con", "para", "por", "una", "es", "y", "al", "se", "como"},
    "en": {"the", "and", "of", "to", "is", "that", "with", "for", "which", "are", "this"},
    "it": {"il", "della", "che", "per", "non", "gli", "delle", "sono", "è", "nel", "di"},
    "de": {"der", "die", "und", "das", "nicht", "ist", "zu", "mit", "den", "auf", "sich"},
    "fr": {"le", "les", "des", "est", "une", "pour", "dans", "pas", "du", "et", "au"},
}
PALAVRA_TOKEN = re.compile(r"[A-Za-zÀ-ÿ]+")

# Régua de prosa. Resumo executável do guia de clichês do vault do pesquisador
# (02 - Magistratura/plugin-gabinete/skills/gabinete-escrever-prosa/referencias/
# cliches.md), preservado como estava no prosa_gate.py da skill de origem, com
# as famílias próprias do fichamento de reconstrução ao fim.
VETO = [
    r"\bmultifacetad[oa]s?\b", r"\bcrucia(l|is)\b", r"\bvita(l|is)\b", r"\bimperativ[oa]s?\b",
    r"\binestim[aá]ve(l|is)\b", r"\binovador(a|es|as)?\b", r"\brevolucion[aá]ri[oa]s?\b",
    r"\bdisruptiv[oa]s?\b", r"\btransformador(a|es|as)?\b", r"\bhol[ií]stic[oa]s?\b",
    r"\bsinergi[ae]s?\b", r"\bparadigm[aá]tic[oa]s?\b", r"\bem [uú]ltima an[aá]lise\b",
    r"\bem conclus[aã]o\b", r"\bem s[ií]ntese\b", r"\bvale ressaltar\b", r"\bvale registrar\b",
    r"\b[eé] importante (destacar|notar|ressaltar|lembrar)\b", r"\bcumpre salientar\b",
    r"\boutrossim\b", r"\bademais\b", r"\bnesse diapas[aã]o\b", r"\bdestarte\b",
    r"\bmergulh(ar|a|am|ando)\b", r"\bdesvend(ar|a|am|ando)\b", r"\bnaveg(ar|a|am|ando)\b",
    r"\bno mundo de hoje\b", r"\bno cen[aá]rio atual\b", r"\bhoje em dia\b", r"\bjornada\b",
    r"\btape[cç]aria\b", r"\bsinfonia\b", r"\becossistema\b", r"\bmosaico\b",
    r"\borquestr(a|am|ar|ando|ada|ado)\b", r"\bpipeline\b", r"\bframework\b", r"\btrade-?off\b",
    r"\bgranularidade\b", r"\bescal[aá]ve(l|is)\b", r"\bgovern(a|am|ar|ando|ado|ada)\b",
    r"\bmerece (registro|aten[cç][aã]o|cuidado)\b", r"\bpouco explorad[oa]\b", r"\bmenos comentad[oa]\b",
    r"\bn[aã]o [eé] apenas\b", r"\bn[aã]o se trata (apenas|s[oó]|somente)\b",
    r"\bmais do que .{3,40}, [eé]\b",
]
FIXAS = [
    r"\b(direito|direitos|garantia|garantias|liberdade|liberdades|norma|normas|lei|leis|princípio|"
    r"princípios|valor|valores)\s+fundamenta(l|is)\b",
    r"\bfundamenta(l|is)\s+(do\s+)?(processo|trabalho|homem)\b",
    r"\b(funç(ão|ões)|element[oa]s?|serviç[oa]s?)\s+essencia(l|is)\b",
    r"\bessencia(l|is)\s+à\s+Justiça\b",
]
TETO = [
    r"\bfundamenta(l|is)\b", r"\bessencia(l|is)\b", r"\bdecisiv[oa]s?\b", r"\babrangente\b",
    r"\brobust[oa]s?\b", r"\bpanorama\b", r"\bparadigma\b", r"\bnotáve(l|is)\b",
    r"\bem suma\b", r"\bem resumo\b", r"\bpor fim\b", r"\bcom efeito\b", r"\bnesse sentido\b",
]
CONTRASTE = [
    r", e n[aã]o\b", r", e sim\b", r", mas sim\b", r"\bn[aã]o [eé] [^.;]{1,40}, (e sim|mas)\b",
    r"\btampouco\b",
]
INGLES = [
    r"\b(the|however|relying|findings|approach|which|through|while|between|whether|among|into|"
    r"their|these|those|thus|also|such|from|both)\b",
    r"\b\w+ing-(se|em|do|da|no|na)\b",
]
SEM_ACENTO = [
    r"\b(nao|sao|entao|tambem|ja|voce|atraves|orgao|orgaos|decisao|decisoes|"
    r"juridico|juridica|politica|politico|judiciario|judiciaria|apos|alem|porem|proximo|proxima|"
    r"tres|codigo|metodo|metodos|tecnica|tecnicas|"
    r"proprio|propria|hipotese|hipoteses|numeros|indice|indices|logica|"
    r"unico|unica|conclusao|introducao|secao|secoes|razao|razoes|questao|questoes|funcao|funcoes|"
    r"relacao|relacoes|opiniao|opinioes|tendencia|"
    r"dificil|possivel|impossivel|responsavel|responsaveis|variavel|variaveis|nivel|niveis)\b"
]
ID_NO = r"\(\s*n[A-Za-z_]*\d*(\s*[,:a-zA-Z0-9_ ]*)?\)"
# O comentário descreve o passo do autor; não o liga a outro trabalho nem o julga.
LIGACAO_TRABALHO = [
    r"\b(este|neste|nesse|deste|desse|nosso|nossa|o presente|do presente) (artigo|trabalho|estudo|pesquisa|capítulo|dissertação)\b",
    r"\bartigo em elaboração\b", r"\b(o|a|do|da|ao|à) pesquisador(a)?\b",
    r"\bpara (a|esta|nossa|minha) (pesquisa|tese|hipótese)\b",
    r"\b[uú]til para (o|a|este|esta|nosso|nossa)\b",
    r"\b(corrobora|confirma|refor[cç]a|sustenta) (a|nossa|esta|minha) (tese|hipótese)\b",
    r"\b(defendemos|sustentamos|propomos)\b", r"\bnosso argumento\b", r"\bnossa tese\b",
    r"\bo artigo\b(?!\s+\d)",
]
AVALIACAO = [
    r"\bcom raz[aã]o\b", r"\bacertadamente\b", r"\bequivocadamente\b", r"\bcorretamente\b",
    r"\b(o autor|a autora|os autores|as autoras) (acerta|acertam|erra|erram|se equivoca|se equivocam)\b",
    r"\b(tem|t[eê]m) raz[aã]o\b", r"\bconvincente(s)?\b", r"\bbrilhante(s)?\b",
    r"\bmerit[oó]ri[oa]\b", r"\bprecis[ao] (an[aá]lise|leitura)\b",
]
META_TRECHO = [r"\b(este|esse|o|neste|nesse|a|esta|essa|nesta|nessa) (trecho|passagem|cita[cç][aã]o)\b"]

TECNICOS_BASE = {
    "accountability", "acessibilidade", "independência", "governança", "produtividade",
    "vitaliciamento", "litigiosidade", "jurisdicionados", "videoconferência", "conciliação",
    "mediação", "construto", "construtos", "institucional", "socioeconômica", "vulnerabilidade",
    "constitucional", "magistrados", "magistrado", "judiciário", "comarca", "comarcas", "sentença",
    "sentenças", "processual", "processuais", "precedente", "repetitivo", "repetitivos",
    "corregedoria", "corregedorias", "quantitativo", "quantitativa", "quantitativos",
    "quantitativas", "qualitativo", "qualitativa", "qualitativos", "qualitativas",
    "digitalização", "empírico", "empírica", "empíricos", "empíricas", "capital jurídico",
    "recurso comum", "interoperabilidade", "reconhecimento mútuo", "cooperação judiciária",
}
REBUSCADO = {
    "hiato": "diferença, distância", "alarga": "aumenta", "alargar": "aumentar",
    "reiterado": "repetido", "reiterada": "repetida", "reiteradamente": "de novo, sempre",
    "elide": "afasta", "obsta": "impede", "enseja": "permite, dá causa a", "prescinde": "dispensa",
    "carece": "não tem, falta", "cinge": "limita", "avulta": "cresce, salta aos olhos",
    "exsurge": "aparece, surge", "denota": "mostra", "perfaz": "soma, completa",
    "malgrado": "apesar de", "conquanto": "embora", "porquanto": "porque",
    "outrossim": "além disso", "ademais": "além disso", "destarte": "assim",
    "consectário": "consequência", "escorreito": "correto", "hodierno": "atual",
    "verbi gratia": "por exemplo", "supedâneo": "apoio, base", "desiderato": "objetivo",
    "mister": "necessário", "amiúde": "com frequência", "sói": "costuma",
    "atinente": "sobre, relativo a", "concernente": "sobre", "no bojo": "dentro de, em",
    "no âmbito": "em", "em sede de": "em", "de per si": "por si", "a fortiori": "com mais razão",
    "ab initio": "desde o começo", "in casu": "no caso", "quando do": "quando",
    "posto que": "embora", "eis que": "porque", "tão somente": "só", "por meio do qual": "que",
    "no sentido de que": "que", "no tocante a": "sobre", "no que tange": "sobre",
    "com espeque": "com base", "à guisa de": "como", "por derradeiro": "por último",
}
NOMINALIZACAO = [r"\b\w+ção\b", r"\b\w+ções\b", r"\b\w+mento\b", r"\b\w+dade\b", r"\b\w+ância\b", r"\b\w+ência\b"]
ABERTURA_ABSTRATA = re.compile(
    r"^(A |O |As |Os )?(conclusão|tese|ideia|questão|análise|discussão|abordagem|perspectiva|síntese|texto|capítulo|artigo)\b"
)


class FichaInvalida(ValueError):
    """Arquivo de fichamento ou fonte fora do formato aceito."""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# --------------------------------------------------------------- frontmatter


def _escalar(bruto: str) -> str:
    valor = bruto.strip()
    if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in "\"'":
        interno = valor[1:-1]
        if valor[0] == '"':
            interno = interno.replace('\\"', '"').replace("\\\\", "\\")
        return interno
    return valor


def ler_frontmatter(texto: str) -> tuple[dict[str, Any], str, int]:
    """Lê o subconjunto de YAML usado no fichamento.

    Aceita `chave: valor`, lista de itens `- valor` sob uma chave e um nível de
    subchaves com valor ou lista. Devolve os dados, o corpo e a linha em que o
    corpo começa.
    """
    if not texto.startswith("---\n"):
        raise FichaInvalida("frontmatter ausente: o arquivo deve abrir com ---")
    fim = texto.find("\n---\n", 3)
    if fim < 0:
        if texto.rstrip().endswith("\n---"):
            fim = texto.rstrip().rfind("\n---")
        else:
            raise FichaInvalida("frontmatter sem fechamento ---")
    bloco = texto[4:fim]
    corpo = texto[fim + 5 :]
    linha_corpo = bloco.count("\n") + 3
    dados: dict[str, Any] = {}
    topo: str | None = None
    sub: str | None = None
    recuo_sub = 0
    for numero, linha in enumerate(bloco.split("\n"), start=2):
        if not linha.strip():
            continue
        recuo = len(linha) - len(linha.lstrip(" "))
        conteudo = linha.strip()
        if recuo == 0:
            chave, sep, resto = conteudo.partition(":")
            if not sep or not chave.strip():
                raise FichaInvalida(f"frontmatter, linha {numero}: esperava chave: valor")
            chave = chave.strip()
            if resto.strip():
                dados[chave] = _escalar(resto)
                topo = None
            else:
                dados[chave] = None
                topo, sub = chave, None
            continue
        if topo is None:
            raise FichaInvalida(f"frontmatter, linha {numero}: recuo sem chave de abertura")
        if conteudo.startswith("- ") or conteudo == "-":
            item = _escalar(conteudo[1:])
            if sub is not None and recuo > recuo_sub:
                dados[topo][sub].append(item)
            else:
                if dados[topo] is None:
                    dados[topo] = []
                if not isinstance(dados[topo], list):
                    raise FichaInvalida(f"frontmatter, linha {numero}: lista misturada com subchaves em {topo}")
                dados[topo].append(item)
                sub = None
            continue
        chave, sep, resto = conteudo.partition(":")
        if not sep:
            raise FichaInvalida(f"frontmatter, linha {numero}: esperava subchave: valor")
        if dados[topo] is None:
            dados[topo] = {}
        if not isinstance(dados[topo], dict):
            raise FichaInvalida(f"frontmatter, linha {numero}: subchave misturada com lista em {topo}")
        chave = chave.strip()
        if resto.strip():
            dados[topo][chave] = _escalar(resto)
            sub = None
        else:
            dados[topo][chave] = []
            sub, recuo_sub = chave, recuo
    return dados, corpo, linha_corpo


def _yaml_texto(valor: str) -> str:
    if re.fullmatch(r"[A-Za-z0-9_.:\-]+", valor):
        return valor
    return '"' + valor.replace("\\", "\\\\").replace('"', '\\"') + '"'


def substituir_bloco(texto: str, chave: str, linhas: list[str]) -> str:
    """Troca ou acrescenta uma chave de topo do frontmatter, preservando o resto."""
    fim = texto.find("\n---\n", 3)
    cabeca = texto[4:fim].split("\n")
    saida: list[str] = []
    pulando = False
    for linha in cabeca:
        if linha and not linha.startswith(" "):
            pulando = linha.split(":", 1)[0].strip() == chave
        if not pulando:
            saida.append(linha)
    while saida and not saida[-1].strip():
        saida.pop()
    saida.extend(linhas)
    return "---\n" + "\n".join(saida) + texto[fim:]


def _lista(valor: Any) -> list[str]:
    if valor is None:
        return []
    if isinstance(valor, list):
        return [str(item) for item in valor if str(item).strip()]
    if isinstance(valor, str):
        return [item.strip() for item in valor.split(",") if item.strip()]
    raise FichaInvalida("valor de lista inválido no frontmatter")


# ------------------------------------------------------------------- arquivo


def ler_ficha(caminho: Path) -> dict[str, Any]:
    texto = caminho.read_text(encoding="utf-8")
    meta, corpo, linha_corpo = ler_frontmatter(texto)
    for campo in ("id", "referencia", "titulo_curto", "fonte"):
        if not isinstance(meta.get(campo), str) or not meta[campo].strip():
            raise FichaInvalida(f"falta '{campo}' no frontmatter")
    blocos: list[tuple[int, str]] = []
    atual: list[str] = []
    inicio = 0
    for deslocamento, conteudo_linha in enumerate(corpo.split("\n")):
        if conteudo_linha.strip():
            if not atual:
                inicio = linha_corpo + deslocamento
            atual.append(conteudo_linha)
        elif atual:
            blocos.append((inicio, "\n".join(atual).strip()))
            atual = []
    if atual:
        blocos.append((inicio, "\n".join(atual).strip()))

    trechos: list[dict[str, Any]] = []
    sintese: list[dict[str, Any]] | None = None
    estrutura: list[tuple[int, str]] = []
    traducoes_fora: list[tuple[int, str]] = []
    for numero_linha, bloco in blocos:
        linha = numero_linha
        if sintese is not None:
            if LINHA_TRADUCAO.match(bloco):
                traducoes_fora.append((linha, "tradução depois de '## Síntese'; ela fica logo abaixo da citação que traduz"))
            elif bloco.startswith(">") or bloco.startswith("#"):
                estrutura.append((linha, "depois de '## Síntese' só entram os parágrafos finais"))
            else:
                sintese.append({"linha": linha, "texto": " ".join(bloco.split())})
            continue
        if bloco == TITULO_SINTESE:
            sintese = []
            continue
        if bloco.startswith(">"):
            partes = bloco.split("\n")
            if any(parte.lstrip().startswith(PREFIXO_TRADUCAO) for parte in partes):
                estrutura.append((linha, "citação e tradução precisam de uma linha em branco entre elas"))
            elif any(not parte.lstrip().startswith(">") for parte in partes):
                estrutura.append((linha, "citação e comentário precisam de uma linha em branco entre eles"))
            conteudo = " ".join(re.sub(r"^\s*>\s?", "", parte).strip() for parte in partes).strip()
            chamada = CHAMADA.search(conteudo)
            trechos.append(
                {
                    "n": len(trechos) + 1,
                    "linha": linha,
                    "texto": conteudo[: chamada.start()].strip() if chamada else conteudo,
                    "chamada": chamada.group(1).strip() if chamada else None,
                    "comentario": None,
                    "linha_comentario": None,
                    "traducao": None,
                    "linha_traducao": None,
                }
            )
            continue
        traducao = LINHA_TRADUCAO.match(bloco)
        if traducao:
            if not trechos:
                traducoes_fora.append((linha, "tradução antes do primeiro trecho; ela fica logo abaixo da citação que traduz"))
            elif trechos[-1]["comentario"] is not None:
                traducoes_fora.append(
                    (linha, f"tradução depois do comentário do trecho {trechos[-1]['n']}; ela fica logo abaixo da citação, antes do comentário")
                )
            elif trechos[-1]["traducao"] is not None:
                traducoes_fora.append((linha, f"segunda tradução do trecho {trechos[-1]['n']}; a tradução é uma só"))
            else:
                trechos[-1]["traducao"] = " ".join(traducao.group(1).split())
                trechos[-1]["linha_traducao"] = linha
            continue
        if bloco.startswith("#"):
            estrutura.append((linha, f"título interno não previsto: {bloco[:40]}; só '## Síntese' é aceito"))
            continue
        if not trechos:
            estrutura.append((linha, "prosa antes do primeiro trecho; o fichamento abre pelo primeiro trecho"))
            continue
        if trechos[-1]["comentario"] is not None:
            estrutura.append((linha, f"segundo parágrafo depois do trecho {trechos[-1]['n']}; o comentário é um só"))
            continue
        trechos[-1]["comentario"] = " ".join(bloco.split())
        trechos[-1]["linha_comentario"] = linha
    return {
        "caminho": caminho,
        "texto": texto,
        "meta": meta,
        "trechos": trechos,
        "sintese": sintese,
        "estrutura": estrutura,
        "traducoes_fora": traducoes_fora,
    }


def resolver_fonte(ficha: dict[str, Any], fonte: str | None = None) -> Path:
    bruto = fonte or ficha["meta"]["fonte"]
    caminho = Path(bruto).expanduser()
    if not caminho.is_absolute():
        caminho = (ficha["caminho"].resolve().parent / caminho).resolve()
    if not caminho.is_file():
        raise FichaInvalida(f"fonte inexistente: {caminho}")
    return caminho


# ------------------------------------------------------------ fonte indexada


def _eh_palavra(caractere: str) -> bool:
    return caractere.isalnum() or caractere == "_"


def _unidades(bruto: str) -> list[tuple[str, int, int]]:
    """Caracteres normalizados em NFC, cada um com o intervalo que ocupa no texto cru."""
    saida: list[tuple[str, int, int]] = []
    i, total = 0, len(bruto)
    while i < total:
        if bruto[i] == "\u00ad":
            # Hífen suave no fim da linha é translineação: some com a quebra.
            i += 1
            while i < total and (bruto[i].isspace() or bruto[i] == "\u00ad"):
                i += 1
            continue
        j = i + 1
        while j < total and unicodedata.combining(bruto[j]):
            j += 1
        for caractere in unicodedata.normalize("NFC", bruto[i:j]):
            if caractere not in INVISIVEIS:
                saida.append((caractere, i, j))
        i = j
    return saida


def _colapsar(unidades: list[tuple[str, int, int]]) -> list[tuple[str, int, int]]:
    saida: list[tuple[str, int, int]] = []
    for caractere, inicio, fim in unidades:
        if caractere.isspace():
            if saida and saida[-1][0] == " ":
                saida[-1] = (" ", saida[-1][1], fim)
            else:
                saida.append((" ", inicio, fim))
        else:
            saida.append((caractere, inicio, fim))
    return saida


def _hifen(unidades: list[tuple[str, int, int]], manter: bool) -> list[tuple[str, int, int]]:
    """Hífen de translineação: `me- diation` vira `mediation` ou `me-diation`."""
    saida: list[tuple[str, int, int]] = []
    k, total = 0, len(unidades)
    while k < total:
        caractere = unidades[k][0]
        if (
            caractere == "-"
            and k + 2 < total
            and unidades[k + 1][0] == " "
            and saida
            and _eh_palavra(saida[-1][0])
            and _eh_palavra(unidades[k + 2][0])
        ):
            if manter:
                saida.append(unidades[k])
            k += 2
            continue
        saida.append(unidades[k])
        k += 1
    return saida


FECHO_ANTES_DE_NOTA = set("”’\"»)")


def _sem_chamada_de_nota(
    unidades: list[tuple[str, int, int]],
    nota_existe: Callable[[int, int], bool] | None = None,
    tokens: collections.Counter[str] | None = None,
) -> list[tuple[str, int, int]]:
    """Chamada de nota colada à palavra (`Internet7,`, `”31.`) sai da leitura.

    Só sai o número que corresponde a nota de rodapé existente na mesma página;
    sigla ou token alfanumérico (`G7`, `Web3`, `COVID19`, `2020a`) fica. Sigla
    em maiúsculas seguida de número só perde o número quando aparece sozinha em
    outro ponto da fonte e a forma com número é única (`UE47`).
    """
    saida: list[tuple[str, int, int]] = []
    k, total = 0, len(unidades)
    while k < total:
        caractere = unidades[k][0]
        colada = saida and (
            saida[-1][0].isalpha()
            or saida[-1][0] in FECHO_ANTES_DE_NOTA
            or (saida[-1][0] in ".,;:" and len(saida) > 1 and (saida[-2][0].isalpha() or saida[-2][0] in FECHO_ANTES_DE_NOTA))
        )
        if caractere.isdigit() and colada:
            fim = k
            while fim < total and unidades[fim][0].isdigit():
                fim += 1
            if fim - k <= 3 and (fim == total or not unidades[fim][0].isalnum()):
                numero = int("".join(u[0] for u in unidades[k:fim]))
                letras = ""
                j = len(saida) - 1
                while j >= 0 and saida[j][0].isalpha():
                    letras = saida[j][0] + letras
                    j -= 1
                digitos = "".join(u[0] for u in unidades[k:fim])
                sigla = bool(letras) and letras.isupper() and len(letras) <= 6
                if sigla and tokens is not None and tokens[letras] > 0 and tokens[letras + digitos] < 2:
                    sigla = False
                if nota_existe is not None and not sigla and nota_existe(unidades[k][1], numero):
                    k = fim
                    continue
        saida.append(unidades[k])
        k += 1
    return saida


def normalizar(texto: str, sem_espaco: bool = False) -> str:
    texto = unicodedata.normalize("NFC", texto)
    for caractere in INVISIVEIS:
        texto = texto.replace(caractere, "")
    texto = re.sub(r"\s+", " ", texto).strip()
    return texto.replace(" ", "") if sem_espaco else texto


def par_partido(a: str, b: str, contagem: collections.Counter[str]) -> bool:
    """Par de pedaços que a extração separou com um espaço (`accountabi lity`).

    O par é suspeito quando a junção é palavra frequente no dicionário e um dos
    pedaços é raro. Não conta quando um pedaço é palavra funcional (`cuál es`)
    nem quando a junção é a flexão de uma palavra já frequente (`tribunal es`).
    """
    if not (a.isalpha() and b.isalpha() and a.islower() and b.islower()):
        return False
    primeiro, segundo = a.lower(), b.lower()
    if primeiro in FUNCIONAIS or segundo in FUNCIONAIS:
        return False
    if segundo in SUFIXOS_FLEXAO and contagem[primeiro] > FREQ_RARO:
        return False
    junto = primeiro + segundo
    return contagem[junto] >= FREQ_JUNTO and min(contagem[primeiro], contagem[segundo]) <= FREQ_RARO


def _reparar_partidas(unidades: list[tuple[str, int, int]], contagem: collections.Counter[str]) -> list[tuple[str, int, int]]:
    """Tira o espaço só entre pedaços que o gate de palavra partida reconhece."""
    tokens: list[tuple[int, int]] = []
    k, total = 0, len(unidades)
    while k < total:
        if unidades[k][0].isalpha():
            inicio = k
            while k < total and unidades[k][0].isalpha():
                k += 1
            tokens.append((inicio, k))
        else:
            k += 1
    remover: set[int] = set()
    for (a0, a1), (b0, b1) in zip(tokens, tokens[1:]):
        if b0 == a1 + 1 and unidades[a1][0] == " ":
            a = "".join(u[0] for u in unidades[a0:a1])
            b = "".join(u[0] for u in unidades[b0:b1])
            if par_partido(a, b, contagem):
                remover.add(a1)
    return [u for i, u in enumerate(unidades) if i not in remover]


def detectar_idioma(texto: str) -> str:
    contagem = collections.Counter(w.lower() for w in re.findall(r"[^\W\d_]+", texto[:40000]))
    pontos = {idioma: sum(contagem[p] for p in lista) for idioma, lista in PALAVRAS_IDIOMA.items()}
    return max(pontos, key=lambda idioma: pontos[idioma])


@functools.lru_cache(maxsize=None)
def _rx(padrao: str) -> re.Pattern[str]:
    return re.compile(rf"(?<!\w)(?:{padrao})(?!\w)", re.I)


def ponderacao_na_continuacao(frases: list[str], idioma: str, fim_do_trecho: str = "") -> tuple[int, int, str] | None:
    """Primeira ponderação do autor nas frases seguintes ao trecho.

    Devolve o índice da frase, a posição do marcador nela e o marcador. Um par
    aberto no trecho (`por un lado`) e fechado na continuação também conta.
    """
    regras = PONDERACAO.get(idioma) or PONDERACAO["pt"]
    achados: list[tuple[int, int, str]] = []
    for i, frase in enumerate(frases):
        for padrao in regras["forte"]:
            m = _rx(padrao).search(frase)
            if m:
                achados.append((i, m.start(), m.group(0).strip()))
        abertura = re.match(r"[\s\"“«(¿¡]*", frase)
        resto = frase[abertura.end() if abertura else 0 :]
        for padrao in regras["inicio"]:
            m = _rx(padrao).match(resto)
            if m:
                achados.append((i, (abertura.end() if abertura else 0), m.group(0).strip()))
    corrido = " ".join(frases)
    deslocamentos = []
    posicao = 0
    for frase in frases:
        deslocamentos.append(posicao)
        posicao += len(frase) + 1
    for primeiro, segundo in regras["pares"]:
        m1 = _rx(primeiro).search(corrido)
        if m1:
            m2 = _rx(segundo).search(corrido, m1.end())
            alvo = m2 or m1
        elif _rx(primeiro).search(fim_do_trecho):
            alvo = _rx(segundo).search(corrido)
        else:
            alvo = None
        if alvo:
            i = bisect.bisect_right(deslocamentos, alvo.start()) - 1
            achados.append((i, alvo.start() - deslocamentos[i], alvo.group(0).strip()))
    return min(achados) if achados else None


class FonteIndexada:
    """Texto-fonte com as leituras que a conversão do PDF autoriza.

    Leituras do texto inteiro: hífen de translineação juntado ou mantido (o hífen
    suave seguido de quebra de linha é sempre juntado), texto cru e texto sem a
    chamada de nota colada à palavra. Leituras do corpo: as mesmas sem marca de
    página, cabeçalho corrido e notas de rodapé, o que junta a frase que
    atravessa a página. Leitura reparada: sem o espaço entre os pedaços que o
    gate de palavra partida reconhece. Em todas, a sequência de caracteres tem de
    bater inteira e na ordem. Cada caractere aponta para o intervalo do texto cru
    de onde veio, o que devolve a passagem literal e as linhas da cópia armazenada.
    """

    def __init__(self, bruto: str, vocabulario_corpus: collections.Counter[str] | None = None) -> None:
        self.bruto = bruto
        self.inicios_linha = [0] + [m.end() for m in re.finditer(r"\n", bruto)]
        self.marcas = [(m.start(), int(m.group(1) or m.group(2))) for m in MARCA_PAGINA.finditer(bruto)]
        self._posicoes_marcas = [posicao for posicao, _ in self.marcas]
        self.vocabulario = vocabulario_corpus if vocabulario_corpus is not None else collections.Counter(
            w.lower() for w in PALAVRA_TOKEN.findall(bruto)
        )
        self._tokens = collections.Counter(re.findall(r"[^\W\d_]+\d*", bruto))
        self.ruido = bytearray(len(bruto))
        self.notas_por_pagina: dict[int, set[int]] = collections.defaultdict(set)
        self._marcar_ruido()

        brutas = _unidades(bruto)
        base = _colapsar(brutas)
        corpo = _colapsar([u for u in brutas if not self.ruido[u[1]]])
        juntado = _hifen(base, manter=False)
        corpo_juntado = _hifen(corpo, manter=False)
        self.leituras: list[tuple[str, str, list[tuple[str, int, int]], list[int]]] = []
        vistas: set[str] = set()
        for nome, unidades in (
            ("juntado", juntado),
            ("mantido", _hifen(base, manter=True)),
            ("cru", base),
            ("juntado-sem-nota", _sem_chamada_de_nota(juntado, self.nota_existe, self._tokens)),
            ("corpo-juntado", corpo_juntado),
            ("corpo-mantido", _hifen(corpo, manter=True)),
            ("corpo-juntado-sem-nota", _sem_chamada_de_nota(corpo_juntado, self.nota_existe, self._tokens)),
            ("juntado-reparado", _reparar_partidas(juntado, self.vocabulario)),
            ("corpo-juntado-reparado", _reparar_partidas(_sem_chamada_de_nota(corpo_juntado, self.nota_existe, self._tokens), self.vocabulario)),
        ):
            corrido = "".join(u[0] for u in unidades)
            if nome == "corpo-juntado-sem-nota":
                self._continuacao = (corrido, unidades, [u[1] for u in unidades])
            if corrido in vistas:
                continue
            vistas.add(corrido)
            self.leituras.append((nome, corrido, unidades, [u[1] for u in unidades]))
        self.paginas = self._paginas()

    # ------------------------------------------------------------ ruído
    def _indice_pagina(self, deslocamento: int) -> int:
        return bisect.bisect_right(self._posicoes_marcas, deslocamento) - 1

    def nota_existe(self, deslocamento: int, numero: int) -> bool:
        return numero in self.notas_por_pagina.get(self._indice_pagina(deslocamento), set())

    def _linhas(self, inicio: int, fim: int) -> list[tuple[int, int, str]]:
        saida = []
        i = bisect.bisect_right(self.inicios_linha, inicio) - 1
        while i < len(self.inicios_linha) and self.inicios_linha[i] < fim:
            a = self.inicios_linha[i]
            b = self.inicios_linha[i + 1] if i + 1 < len(self.inicios_linha) else len(self.bruto)
            saida.append((a, min(b, fim), self.bruto[a:b].rstrip("\n")))
            i += 1
        return saida

    def _marcar(self, inicio: int, fim: int) -> None:
        self.ruido[inicio:fim] = b"\x01" * (fim - inicio)

    def _marcar_ruido(self) -> None:
        for m in COMENTARIO_HTML.finditer(self.bruto):
            self._marcar(m.start(), m.end())
        for m in TITULO_PAGINA.finditer(self.bruto):
            self._marcar(m.start(), m.end())
        limites = [0] + self._posicoes_marcas + [len(self.bruto)]
        regioes = [(limites[i], limites[i + 1], i - 1) for i in range(len(limites) - 1) if limites[i] < limites[i + 1]]
        chave = lambda linha: re.sub(r"\d+", "#", normalizar(linha).casefold())  # noqa: E731
        topo: collections.Counter[str] = collections.Counter()
        for inicio, fim, indice in regioes:
            if indice < 0:
                continue
            vistos = set()
            for _a, _b, texto in [l for l in self._linhas(inicio, fim) if l[2].strip() and not MARCA_PAGINA.search(l[2])][:3]:
                vistos.add(chave(texto))
            topo.update(vistos)
        cabecalhos = {k for k, n in topo.items() if n >= 2 and len(k) <= 160}
        paginas: list[tuple[list[tuple[int, int, str]], bool, str | None]] = []
        for inicio, fim, indice in regioes:
            linhas = self._linhas(inicio, fim)
            corpo: list[tuple[int, int, str]] = []
            abertura = indice >= 0
            textos_de_cabecalho = 0
            for a, b, texto in linhas:
                if not texto.strip() or MARCA_PAGINA.fullmatch(texto.strip()):
                    if abertura:
                        self._marcar(a, b)
                    continue
                if abertura and re.fullmatch(r"\s*\d{1,4}\s*", texto):
                    self._marcar(a, b)
                    continue
                if abertura and textos_de_cabecalho < 2 and chave(texto) in cabecalhos:
                    textos_de_cabecalho += 1
                    self._marcar(a, b)
                    continue
                abertura = False
                corpo.append((a, b, texto))
            chamadas: set[int] = set()
            rodape: int | None = None
            for posicao, (a, b, texto) in enumerate(corpo):
                nota = NOTA_RODAPE.match(texto)
                if posicao and nota and int(nota.group(1)) in chamadas:
                    rodape = posicao
                    break
                chamadas.update(int(n) for n in CHAMADA_COLADA.findall(texto))
            if rodape is not None:
                # A última nota da página anterior pode continuar, já com uma
                # frase nova, imediatamente antes das notas numeradas desta
                # página. Pontuação final na página anterior não basta para
                # classificá-la como encerrada; duas pistas bibliográficas
                # evitam retirar um parágrafo normal do corpo.
                if paginas and paginas[-1][1] and rodape:
                    inicio_continuacao = rodape - 1
                    while inicio_continuacao > 0:
                        anterior = corpo[inicio_continuacao - 1]
                        atual = corpo[inicio_continuacao]
                        # O fim anterior já inclui sua quebra; uma linha vazia
                        # deixa ao menos outra quebra no vão até a linha atual.
                        if "\n" in self.bruto[anterior[1] : atual[0]]:
                            break
                        inicio_continuacao -= 1
                    candidato = " ".join(t for _a, _b, t in corpo[inicio_continuacao:rodape])
                    if INICIO_CONTINUACAO_NOTA.search(candidato) and len(PISTA_CONTINUACAO_NOTA.findall(candidato)) >= 2:
                        for a, b, _texto in corpo[inicio_continuacao:rodape]:
                            self._marcar(a, b)
                for a, b, texto in corpo[rodape:]:
                    self._marcar(a, b)
                    nota = NOTA_RODAPE.match(texto)
                    if nota:
                        self.notas_por_pagina[indice].add(int(nota.group(1)))
                ultima_nota = corpo[-1][2].rstrip()
                corpo = corpo[:rodape]
            else:
                ultima_nota = None
            for a, b, texto in reversed(corpo):
                if re.fullmatch(r"\s*\d{1,4}\s*", texto):
                    self._marcar(a, b)
                    continue
                break
            paginas.append((corpo, rodape is not None, ultima_nota))
        # Nota que continua da página anterior fica entre o corpo e a primeira
        # nota numerada, sem número. Linhas mais longas que as do corpo, logo
        # acima da primeira nota, saem quando a nota anterior ficou aberta.
        tamanhos = sorted(len(t) for corpo, _r, _u in paginas for a, b, t in corpo if t.strip() and not self.ruido[a])
        if not tamanhos:
            return
        limiar = tamanhos[min(len(tamanhos) - 1, int(len(tamanhos) * 0.95))]
        aberta = False
        for corpo, tem_rodape, ultima_nota in paginas:
            if tem_rodape and aberta and corpo:
                j = len(corpo) - 1
                if j >= 1 and len(corpo[j][2]) <= limiar and len(corpo[j - 1][2]) > limiar:
                    self._marcar(corpo[j][0], corpo[j][1])
                    j -= 1
                while j >= 0 and len(corpo[j][2]) > limiar:
                    self._marcar(corpo[j][0], corpo[j][1])
                    j -= 1
            if tem_rodape:
                aberta = bool(ultima_nota) and not re.search(r"[.!?)\]»”\"]\s*$", ultima_nota or "")

    def _paginas(self) -> list[dict[str, int]]:
        saida = []
        for i, (posicao, numero) in enumerate(self.marcas):
            fim = self.marcas[i + 1][0] if i + 1 < len(self.marcas) else len(self.bruto)
            texto = "".join(c for c, r in zip(self.bruto[posicao:fim], self.ruido[posicao:fim]) if not r)
            saida.append({"numero": numero, "inicio": posicao, "fim": fim, "palavras": len(PALAVRA_TOKEN.findall(texto))})
        return saida

    def texto_corpo(self, inicio: int = 0, fim: int | None = None) -> str:
        fim = len(self.bruto) if fim is None else fim
        return "".join(c for c, r in zip(self.bruto[inicio:fim], self.ruido[inicio:fim]) if not r)

    # ------------------------------------------------------- localização
    def localizar(self, pedacos: list[str], a_partir: int = 0) -> dict[str, Any] | None:
        for tentativa in (a_partir, 0) if a_partir else (0,):
            for nome, corrido, unidades, inicios in self.leituras:
                alvos = [normalizar(p) for p in pedacos if normalizar(p)]
                if not alvos:
                    return None
                posicao = bisect.bisect_left(inicios, tentativa)
                spans: list[tuple[int, int]] = []
                for alvo in alvos:
                    achou = corrido.find(alvo, posicao)
                    if achou < 0:
                        break
                    spans.append((achou, achou + len(alvo)))
                    posicao = achou + len(alvo)
                if len(spans) == len(alvos):
                    primeiro, ultimo = spans[0][0], spans[-1][1]
                    return {
                        "leitura": nome,
                        "inicio": unidades[primeiro][1],
                        "fim": unidades[ultimo - 1][2],
                        "vao": (ultimo - primeiro) - sum(len(a) for a in alvos),
                        "vaos": [corrido[a[1] : b[0]] for a, b in zip(spans, spans[1:])],
                    }
        return None

    def localizar_titulo(self, titulo: str, a_partir: int) -> int | None:
        """Início cru de um título de parte, preferindo a ocorrência em início de linha."""
        nome, corrido, unidades, inicios = self.leituras[0]
        alvo = normalizar(titulo)
        if not alvo:
            return None
        posicao = bisect.bisect_left(inicios, a_partir)
        primeira: int | None = None
        while True:
            achou = corrido.find(alvo, posicao)
            if achou < 0:
                return primeira
            inicio = unidades[achou][1]
            if primeira is None:
                primeira = inicio
            antes = self.bruto[self.bruto.rfind("\n", 0, inicio) + 1 : inicio]
            if not antes.strip(" \t#>*"):
                return inicio
            posicao = achou + 1

    def pagina(self, deslocamento: int) -> int | None:
        if not self.marcas:
            return None
        indice = self._indice_pagina(deslocamento)
        if indice < 0:
            primeira = self.marcas[0][1]
            return primeira - 1 if primeira > 1 else None
        return self.marcas[indice][1]

    def atravessa_pagina(self, inicio: int, fim: int) -> bool:
        indice = bisect.bisect_right(self._posicoes_marcas, inicio)
        return indice < len(self._posicoes_marcas) and self._posicoes_marcas[indice] < fim

    def linha(self, deslocamento: int) -> int:
        return bisect.bisect_right(self.inicios_linha, deslocamento)

    def regioes_de_resumo(self) -> list[tuple[int, int]]:
        regioes: list[tuple[int, int]] = []
        linhas = self.bruto.split("\n")
        i = 0
        while i < len(linhas):
            if RESUMO_INICIO.match(linhas[i]):
                inicio = self.inicios_linha[i]
                j = i + 1
                while j < len(linhas) and j < i + 60:
                    atual = linhas[j]
                    if (
                        not atual.strip()
                        or RESUMO_FIM.match(atual)
                        or RESUMO_INICIO.match(atual)
                        or MARCA_PAGINA.search(atual)
                    ):
                        break
                    j += 1
                fim = self.inicios_linha[j] if j < len(linhas) else len(self.bruto)
                regioes.append((inicio, fim))
                i = j
                continue
            i += 1
        return regioes

    def sumario(self) -> tuple[tuple[int, int] | None, list[tuple[str, str]]]:
        """Bloco `Sumario:`/`Sumário:`/`Contents` da fonte e seus itens numerados."""
        m = SUMARIO.search(self.bruto)
        if not m:
            return None, []
        linhas = self._linhas(m.start(), len(self.bruto))
        partes = [self.bruto[m.end() : linhas[0][1]].strip()]
        fim = linhas[0][1]
        for a, b, texto in linhas[1:25]:
            if not texto.strip() or MARCA_PAGINA.search(texto) or RESUMO_INICIO.match(texto) or RESUMO_FIM.match(texto):
                break
            partes.append(texto)
            fim = b
        bloco = normalizar(re.sub(r"­\s*", "", "\n".join(partes)))
        marcas = [x for x in ITEM_SUMARIO.finditer(bloco) if int(x.group(1).split(".")[0]) <= 50]
        itens = []
        for i, item in enumerate(marcas):
            texto = bloco[item.end() : marcas[i + 1].start() if i + 1 < len(marcas) else len(bloco)].strip()
            itens.append((item.group(1), texto))
        return (m.start(), fim), itens

    def continuacao(self, fim: int, quantas: int = 2) -> list[dict[str, Any]]:
        """Frases do corpo logo depois do trecho, sem nota de rodapé nem cabeçalho corrido.

        Cada frase leva o texto e o deslocamento cru de cada caractere, o que
        permite saber se outro trecho a cobre, inclusive na página seguinte.
        """
        corrido, unidades, inicios = self._continuacao
        k = bisect.bisect_left(inicios, fim)
        janela = corrido[k : k + 2500]
        salto = re.match(r"[\s.,;:!?…)\]”’\"»]*", janela)
        base = k + (salto.end() if salto else 0)
        janela = corrido[base : base + 2500]
        frases: list[dict[str, Any]] = []
        comeco = 0
        cortes = [m.start() for m in FIM_DE_FRASE.finditer(janela)] + [len(janela)]
        for corte in cortes:
            texto = janela[comeco:corte].strip()
            if texto:
                deslocamento = comeco + (len(janela[comeco:corte]) - len(janela[comeco:corte].lstrip()))
                frases.append(
                    {
                        "texto": texto,
                        "crus": [unidades[base + deslocamento + j][1] for j in range(len(texto))],
                    }
                )
            if len(frases) >= quantas:
                break
            proximo = re.match(r"[\"”’»)]*\s*", janela[corte:])
            comeco = corte + (proximo.end() if proximo else 0)
        return frases

    def frase_seguinte(self, fim: int) -> tuple[str, int]:
        frases = self.continuacao(fim, 1)
        if not frases:
            return "", fim
        return frases[0]["texto"], frases[0]["crus"][0]


def palavras(texto: str) -> list[str]:
    return [p for p in texto.split() if re.search(r"\w", p)]


def _achado(nivel: str, gate: str, local: str, mensagem: str) -> dict[str, str]:
    return {"nivel": nivel, "gate": gate, "local": local, "mensagem": mensagem}


def _numero_motivo(item: str) -> tuple[int | None, str]:
    numero, sep, motivo = item.partition("|")
    if not sep or not numero.strip().isdigit():
        return None, item
    return int(numero.strip()), motivo.strip()


# --------------------------------------------------------------------- gates


def vocabulario(raiz: Path) -> collections.Counter[str]:
    contagem: collections.Counter[str] = collections.Counter()
    arquivos = [raiz] if raiz.is_file() else sorted(raiz.rglob("*.md"))
    for arquivo in arquivos:
        try:
            contagem.update(w.lower() for w in PALAVRA_TOKEN.findall(arquivo.read_text(encoding="utf-8")))
        except (OSError, UnicodeDecodeError):
            continue
    return contagem


def _paginas_da_chamada(chamada: str | None) -> tuple[int, int] | None:
    achou = PAGINA_CHAMADA.search(chamada or "")
    if not achou:
        return None
    inicio = int(achou.group(1))
    return inicio, int(achou.group(2)) if achou.group(2) else inicio


def preparar(ficha: dict[str, Any], fonte: Path, corpus: Path | None = None) -> dict[str, Any]:
    dados = fonte.read_bytes()
    try:
        bruto = dados.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise FichaInvalida("a fonte não é UTF-8 válido") from exc
    bruto = bruto.replace("\r\n", "\n").replace("\r", "\n")
    raiz = corpus or fonte.parent
    contagem = vocabulario(raiz)
    if raiz.resolve() not in fonte.resolve().parents and raiz.resolve() != fonte.resolve():
        contagem.update(w.lower() for w in PALAVRA_TOKEN.findall(bruto))
    indice = FonteIndexada(bruto, contagem)
    meta = ficha["meta"]
    try:
        deslocamento = int(str(meta.get("deslocamento_pagina", "0")).strip() or "0")
    except ValueError as exc:
        raise FichaInvalida("deslocamento_pagina deve ser inteiro") from exc
    idioma = str(meta.get("idioma") or "").strip().lower() or detectar_idioma(indice.texto_corpo())
    anterior = 0
    for trecho in ficha["trechos"]:
        pedacos = [p.strip() for p in re.split(r"\[\.\.\.\]|\[…\]", trecho["texto"]) if p.strip()]
        local = indice.localizar(pedacos, anterior) if pedacos else None
        trecho["pedacos"] = pedacos
        trecho["local"] = local
        trecho["pagina_impressa"] = trecho["pagina_final"] = None
        if local:
            anterior = local["inicio"]
            pagina = indice.pagina(local["inicio"])
            final = indice.pagina(max(local["fim"] - 1, local["inicio"]))
            if pagina is not None:
                trecho["pagina_impressa"] = pagina + deslocamento
                trecho["pagina_final"] = (final if final is not None else pagina) + deslocamento
    return {
        "ficha": ficha,
        "fonte": fonte,
        "fonte_sha256": sha256_bytes(dados),
        "indice": indice,
        "deslocamento": deslocamento,
        "idioma": idioma,
        "vocabulario": contagem,
    }


def gate_estrutura(ctx: dict[str, Any]) -> list[dict[str, str]]:
    return [_achado("FAIL", "estrutura", f"l.{linha}", mensagem) for linha, mensagem in ctx["ficha"]["estrutura"]]


def _completude_observavel(ctx: dict[str, Any]) -> bool:
    """Confere sinais locais de que a fonte rotulada integral tem corpo e proveniência.

    A extensão é apenas heurística. A evidência forte disponível neste formato é
    o hash da leitura integral ligado aos bytes atuais e ao menos uma seção do
    corpo localizada fora do resumo.
    """
    meta = ctx["ficha"]["meta"]
    leitura = meta.get("leitura_integral")
    if not isinstance(leitura, dict) or leitura.get("fonte_sha256") != ctx["fonte_sha256"]:
        return False
    titulos = _lista(meta.get("secoes"))
    if not titulos:
        return False
    indice: FonteIndexada = ctx["indice"]
    regioes = indice.regioes_de_resumo()
    posicao = 0
    encontrou_corpo = False
    for titulo in titulos:
        localizada = indice.localizar_titulo(titulo, posicao)
        if localizada is None:
            return False
        posicao = localizada + 1
        if RESUMO_INICIO.match(titulo):
            continue
        if any(inicio <= localizada < fim for inicio, fim in regioes):
            return False
        encontrou_corpo = True
    return encontrou_corpo


def gate_acesso(ctx: dict[str, Any]) -> list[dict[str, str]]:
    achados: list[dict[str, str]] = []
    meta = ctx["ficha"]["meta"]
    if meta.get("acesso") != "full_text":
        achados.append(
            _achado(
                "FAIL", "acesso", "frontmatter",
                "acesso deve ser full_text; fonte só com resumo ou excerto não é fichada, serve à triagem",
            )
        )
    corpo = COMENTARIO_HTML.sub(" ", ctx["indice"].bruto)
    total = len(PALAVRA_TOKEN.findall(corpo))
    completude = _completude_observavel(ctx)
    if meta.get("acesso") == "full_text" and not completude:
        achados.append(
            _achado(
                "FAIL",
                "acesso",
                "fonte",
                "o rótulo full_text exige evidência observável de completude: hash da leitura integral atual e seção do corpo localizada fora do resumo",
            )
        )
    if total < MIN_PALAVRAS_FONTE:
        achados.append(
            _achado(
                "WARN" if completude else "FAIL", "acesso", "fonte",
                f"a fonte tem {total} palavras, menos que {MIN_PALAVRAS_FONTE}; confira a completude pela procedência e pela leitura integral, pois extensão isolada não prova resumo",
            )
        )
    regioes = ctx["indice"].regioes_de_resumo()
    for trecho in ctx["ficha"]["trechos"]:
        local = trecho["local"]
        if local and any(inicio <= local["inicio"] < fim for inicio, fim in regioes):
            achados.append(
                _achado(
                    "FAIL", "acesso", f"trecho {trecho['n']} (l.{trecho['linha']})",
                    "trecho tirado do resumo do texto; o resumo não sustenta citação",
                )
            )
    return achados


def _termos_do_comentario(comentario: str) -> list[str]:
    """Números e nomes próprios do comentário, fora da primeira palavra."""
    termos = re.findall(r"\b\d[\d./-]*\d\b|\b\d\b", comentario)
    for m in re.finditer(r"(?<=\s)([A-ZÁÉÍÓÚÂÊÔÃÕÇÑ][\wÀ-ÿ]{2,})", comentario):
        termos.append(m.group(1))
    return list(dict.fromkeys(termos))


def gate_verbatim(ctx: dict[str, Any]) -> list[dict[str, str]]:
    achados: list[dict[str, str]] = []
    indice: FonteIndexada = ctx["indice"]
    trechos = ctx["ficha"]["trechos"]
    referencia = (ctx["ficha"]["meta"].get("referencia") or "").casefold()
    anterior: dict[str, Any] | None = None
    for trecho in trechos:
        local_txt = f"trecho {trecho['n']} (l.{trecho['linha']})"
        texto = trecho["texto"]
        if not trecho["chamada"]:
            achados.append(_achado("FAIL", "verbatim", local_txt, "sem chamada ABNT (SOBRENOME, ano, p. N) ao fim"))
        for caractere, nome in INVISIVEIS.items():
            if caractere in texto:
                achados.append(_achado("FAIL", "verbatim", local_txt, f"caractere invisível ({nome})"))
        if re.search(r"\w\[(\.\.\.|…)\]\w", texto):
            achados.append(_achado("FAIL", "verbatim", local_txt, "supressão dentro de palavra"))
        limpo = texto.strip().lstrip("\"“‘'(¿¡")
        if limpo[:1].islower():
            achados.append(_achado("FAIL", "verbatim", local_txt, f"abre no meio da frase: {texto[:60]}"))
        final = texto.rstrip(" \"”’')")
        if final.endswith("-") or FECHO_ABERTO.search(final):
            achados.append(_achado("FAIL", "verbatim", local_txt, f"fecha no meio da frase: ...{texto[-60:]}"))
        local = trecho["local"]
        if local is None:
            achados.append(_achado("FAIL", "verbatim", local_txt, f"não confere com a fonte: {texto[:70]}"))
        else:
            if len(trecho["pedacos"]) > 1 and local["vao"] > VAO_MAXIMO:
                achados.append(
                    _achado("FAIL", "verbatim", local_txt, f"supressão [...] salta {local['vao']} caracteres (teto {VAO_MAXIMO})")
                )
            for vao in local["vaos"]:
                omitidas = PALAVRA_TOKEN.findall(vao)
                baixas = {w.lower() for w in omitidas}
                if omitidas and baixas <= NEGACOES:
                    achados.append(
                        _achado("FAIL", "verbatim", local_txt, f"a supressão [...] apaga só a negação «{' '.join(omitidas)}» e inverte o autor")
                    )
                elif len(omitidas) < VAO_MINIMO_PALAVRAS:
                    achados.append(
                        _achado(
                            "FAIL", "verbatim", local_txt,
                            f"supressão [...] omite {len(omitidas)} palavra(s) («{' '.join(omitidas)}»); o vão mínimo é de {VAO_MINIMO_PALAVRAS} palavras",
                        )
                    )
                elif baixas & NEGACOES:
                    achados.append(
                        _achado("WARN", "verbatim", local_txt, f"a supressão [...] omite negação ({', '.join(sorted(baixas & NEGACOES))}); confira se o corte inverte o autor")
                    )
            if anterior and anterior["local"]:
                if local["inicio"] < anterior["local"]["inicio"]:
                    achados.append(_achado("FAIL", "verbatim", local_txt, f"fora da ordem do texto (vem antes do trecho {anterior['n']})"))
                elif local["inicio"] < anterior["local"]["fim"]:
                    achados.append(_achado("FAIL", "verbatim", local_txt, f"sobrepõe o trecho {anterior['n']}"))
            pagina, final_pagina = trecho["pagina_impressa"], trecho["pagina_final"]
            chamada = _paginas_da_chamada(trecho["chamada"])
            if pagina is not None:
                esperado = f"p. {pagina}" if pagina == final_pagina else f"p. {pagina}-{final_pagina}"
                if chamada is None:
                    achados.append(_achado("FAIL", "verbatim", local_txt, f"chamada sem página; o trecho está na {esperado}"))
                elif chamada != (pagina, final_pagina):
                    achados.append(
                        _achado(
                            "FAIL", "verbatim", local_txt,
                            f"chamada indica {PAGINA_CHAMADA.search(trecho['chamada'] or '').group(0)}, mas o trecho está na {esperado}",
                        )
                    )
            if trecho["comentario"]:
                trecho_baixo = normalizar(texto).casefold()
                inicio, fim = local["inicio"], local["fim"]
                fora = (indice.texto_corpo(0, inicio) + " " + indice.texto_corpo(fim)).casefold()
                for termo in _termos_do_comentario(trecho["comentario"]):
                    chave = termo.casefold()
                    padrao = rf"(?<!\w){re.escape(chave)}(?!\w)"
                    if re.search(padrao, trecho_baixo) or re.search(padrao, referencia):
                        continue
                    if re.search(padrao, fora):
                        achados.append(
                            _achado(
                                "WARN", "verbatim", local_txt,
                                f"o comentário traz «{termo}», que não está no trecho e aparece na fonte fora dele; conteúdo do autor entra por trecho",
                            )
                        )
        if trecho["comentario"] is None:
            achados.append(_achado("FAIL", "verbatim", local_txt, "trecho sem comentário"))
        elif len(palavras(trecho["comentario"])) > len(palavras(texto)):
            achados.append(
                _achado(
                    "FAIL", "verbatim", local_txt,
                    f"comentário maior que o trecho ({len(palavras(trecho['comentario']))} contra {len(palavras(texto))} palavras)",
                )
            )
        anterior = trecho
    if not indice.marcas:
        achados.append(_achado("WARN", "verbatim", "fonte", "fonte sem marcas de página; a página das chamadas não foi conferida"))
    if not trechos:
        achados.append(_achado("FAIL", "verbatim", "arquivo", "o fichamento exige ao menos um trecho citável"))
    return achados


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn").casefold()


def fonte_em_portugues(idioma: str) -> bool:
    return idioma.strip().lower().replace("_", "-").split("-")[0] in {"pt", "por"}


def gate_traducao(ctx: dict[str, Any]) -> list[dict[str, str]]:
    """Tradução logo abaixo do trecho de fonte em língua estrangeira.

    A tradução não passa pelo verbatim, não conta como citação e fica fora da
    régua do comentário. Ela não traz número nem nome próprio ausente do original.
    """
    ficha = ctx["ficha"]
    idioma = ctx["idioma"]
    estrangeira = not fonte_em_portugues(idioma)
    achados = [_achado("FAIL", "traducao", f"l.{linha}", mensagem) for linha, mensagem in ficha["traducoes_fora"]]
    indice: FonteIndexada = ctx["indice"]
    referencia = _sem_acento(ficha["meta"].get("referencia") or "")
    for trecho in ficha["trechos"]:
        local_txt = f"trecho {trecho['n']} (l.{trecho['linha']})"
        traducao = trecho["traducao"]
        if not estrangeira:
            if traducao is not None:
                achados.append(
                    _achado("FAIL", "traducao", local_txt, f"tradução em ficha de fonte em português (idioma {idioma}); retire a linha {PREFIXO_TRADUCAO}")
                )
            continue
        if traducao is None:
            achados.append(
                _achado(
                    "FAIL", "traducao", local_txt,
                    f"trecho em língua estrangeira ({idioma}) sem tradução; a linha '{PREFIXO_TRADUCAO} ...' vem logo abaixo da citação",
                )
            )
            continue
        if not palavras(traducao):
            achados.append(_achado("FAIL", "traducao", local_txt, "tradução vazia"))
            continue
        original = trecho["texto"]
        digitos_original = {re.sub(r"\D", "", n) for n in re.findall(r"\d[\d.,]*", original)}
        for numero in re.findall(r"\d[\d.,]*\d|\d", traducao):
            if re.sub(r"\D", "", numero) not in digitos_original:
                achados.append(
                    _achado("FAIL", "traducao", local_txt, f"a tradução traz o número «{numero}», ausente do original")
                )
        tokens_original = {_sem_acento(t) for t in PALAVRA_TOKEN.findall(original)}
        prefixos = {t[:4] for t in tokens_original if len(t) >= 4}
        fora = ""
        if trecho["local"]:
            fora = _sem_acento(indice.texto_corpo(0, trecho["local"]["inicio"]) + " " + indice.texto_corpo(trecho["local"]["fim"]))
        for m in re.finditer(r"(?<![.!?:]\s)(?<=\s)([A-ZÁÉÍÓÚÂÊÔÃÕÀÇÑ][\wÀ-ÿ]{2,})", traducao):
            nome = m.group(1)
            chave = _sem_acento(nome)
            if chave in tokens_original:
                continue
            padrao = rf"(?<!\w){re.escape(chave)}(?!\w)"
            if re.search(padrao, referencia) or re.search(padrao, fora):
                achados.append(
                    _achado(
                        "FAIL", "traducao", local_txt,
                        f"a tradução traz «{nome}», ausente do original e presente na fonte ou na referência fora do trecho",
                    )
                )
            elif len(chave) < 4 or chave[:4] not in prefixos:
                achados.append(
                    _achado(
                        "WARN", "traducao", local_txt,
                        f"a tradução traz «{nome}», sem correspondente visível no original; confira se traduz nome do trecho",
                    )
                )
    return achados


def gate_palavra_partida(ctx: dict[str, Any]) -> list[dict[str, str]]:
    """Palavra que a extração partiu com um espaço, sem hífen: `accountabi lity`.

    O verbatim não pega o defeito, porque a fonte o tem igual. O corpus serve de
    dicionário; com uma fonte só, a palavra que aparece uma vez passa. Aponte o
    corpus para a pasta com todas as fontes convertidas.
    """
    contagem = ctx["vocabulario"]
    achados: list[dict[str, str]] = []
    for trecho in ctx["ficha"]["trechos"]:
        tokens = PALAVRA_TOKEN.findall(trecho["texto"])
        for a, b in zip(tokens, tokens[1:]):
            if par_partido(a, b, contagem):
                junto = (a + b).lower()
                achados.append(
                    _achado(
                        "FAIL", "palavra-partida", f"trecho {trecho['n']} (l.{trecho['linha']})",
                        f"«{a} {b}» deveria ser «{junto}» (frequência {contagem[a.lower()]}/{contagem[b.lower()]} contra {contagem[junto]})",
                    )
                )
    return achados


def secoes(ctx: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Localiza as partes declaradas e distribui os trechos entre elas."""
    meta = ctx["ficha"]["meta"]
    indice: FonteIndexada = ctx["indice"]
    achados: list[dict[str, str]] = []
    declaradas = _lista(meta.get("secoes"))
    posicao = 0
    if isinstance(meta.get("inicio_corpo"), str) and meta["inicio_corpo"].strip():
        inicio_corpo = indice.localizar_titulo(meta["inicio_corpo"], 0)
        if inicio_corpo is None:
            achados.append(_achado("FAIL", "cobertura", "frontmatter", "inicio_corpo não encontrado na fonte"))
        else:
            posicao = inicio_corpo
    partes: list[dict[str, Any]] = []
    for titulo in declaradas:
        inicio = indice.localizar_titulo(titulo, posicao)
        if inicio is None:
            achados.append(_achado("FAIL", "cobertura", "frontmatter", f"seção não encontrada na fonte, na ordem declarada: {titulo[:70]}"))
            continue
        partes.append({"titulo": titulo, "inicio": inicio, "trechos": []})
        posicao = inicio + 1
    for i, parte in enumerate(partes):
        parte["fim"] = partes[i + 1]["inicio"] if i + 1 < len(partes) else len(indice.bruto)
    for trecho in ctx["ficha"]["trechos"]:
        trecho["secao"] = None
        if not trecho["local"]:
            continue
        for parte in partes:
            if parte["inicio"] <= trecho["local"]["inicio"] < parte["fim"]:
                parte["trechos"].append(trecho["n"])
                trecho["secao"] = parte["titulo"]
                break
    return partes, achados


def _chave_titulo(texto: str) -> str:
    return "".join(c for c in normalizar(texto).casefold() if c.isalpha())[:25]


def _rotulo(texto: str) -> str | None:
    m = re.match(r"\s*(\d+(?:\.\d+)*)\.?\s", normalizar(texto) + " ")
    return m.group(1) if m else None


def _declarado(rotulo: str, texto: str, titulos: list[str]) -> bool:
    if rotulo in {_rotulo(t) for t in titulos}:
        return True
    chave = _chave_titulo(texto)
    return bool(chave) and any(
        _chave_titulo(re.sub(r"^\s*\d+(?:\.\d+)*\.?\s*", "", t)).startswith(chave[:15])
        or chave.startswith(_chave_titulo(re.sub(r"^\s*\d+(?:\.\d+)*\.?\s*", "", t))[:15] or "\0")
        for t in titulos
    )


def _linha_de_titulo(bruto: str, fim_da_linha: int, linha: str, texto: str, largura: int) -> bool:
    """Linha numerada com forma de título, e não de nota, parágrafo numerado ou dispositivo.

    Nota de rodapé, parágrafo numerado de acórdão e número de dispositivo
    terminam em pontuação de frase ou ocupam a largura da linha e continuam na
    linha seguinte. Título é curto e não termina em ponto, dois-pontos, ponto e
    vírgula ou vírgula.
    """
    conteudo = normalizar(texto).strip()
    if not conteudo or conteudo[-1] in ".:;,":
        return False
    seguinte = bruto[fim_da_linha + 1 :].split("\n", 1)[0].strip()
    isolada = not seguinte or seguinte.startswith(("<!--", "#"))
    if not isolada and largura and len(linha) >= LARGURA_DE_PARAGRAFO * largura:
        return False
    quantidade = len(conteudo.split())
    if quantidade <= TITULO_PALAVRAS_CURTO:
        return True
    return isolada and quantidade <= TITULO_PALAVRAS_ISOLADO


def _largura_de_linha(bruto: str) -> int:
    """Largura típica da linha cheia do corpo (percentil 90 das linhas com seis palavras ou mais)."""
    tamanhos = sorted(len(normalizar(l).strip()) for l in bruto.split("\n") if len(l.split()) >= 6)
    return tamanhos[int(len(tamanhos) * 0.9)] if tamanhos else 0


def gate_cobertura(ctx: dict[str, Any]) -> list[dict[str, str]]:
    meta = ctx["ficha"]["meta"]
    indice: FonteIndexada = ctx["indice"]
    declaradas_lista = _lista(meta.get("secoes"))
    if not declaradas_lista:
        return [
            _achado(
                "FAIL", "cobertura", "frontmatter",
                "declare em 'secoes' o título literal de cada parte do texto, na ordem; a cobertura é medida por elas",
            )
        ]
    partes, achados = secoes(ctx)
    ausencias: dict[str, str] = {}
    intervalos: list[tuple[int, int, str]] = []
    for item in _lista(meta.get("ausencias")):
        titulo, sep, motivo = item.partition("|")
        if not sep or len(palavras(motivo)) < 3:
            achados.append(_achado("FAIL", "cobertura", "frontmatter", f"ausência sem motivo no formato 'título | motivo' ou 'pp. N-M | motivo': {item[:60]}"))
            continue
        intervalo = INTERVALO_PAGINAS.match(titulo)
        if intervalo:
            inicio = int(intervalo.group(1))
            intervalos.append((inicio, int(intervalo.group(2) or inicio), motivo.strip()))
            continue
        ausencias[normalizar(titulo).casefold()] = motivo.strip()
    conhecidas = {normalizar(p["titulo"]).casefold() for p in partes}
    for chave in ausencias:
        if chave not in conhecidas:
            achados.append(_achado("FAIL", "cobertura", "frontmatter", f"ausência aponta para seção não declarada: {chave[:60]}"))
    for parte in partes:
        chave = normalizar(parte["titulo"]).casefold()
        if not parte["trechos"] and chave not in ausencias:
            achados.append(
                _achado("FAIL", "cobertura", "fonte", f"seção sem trecho e sem ausência justificada: {parte['titulo'][:70]}")
            )
        if parte["trechos"] and chave in ausencias:
            achados.append(_achado("WARN", "cobertura", "frontmatter", f"ausência declarada para seção que tem trecho: {parte['titulo'][:60]}"))
    if partes:
        for trecho in ctx["ficha"]["trechos"]:
            if trecho["local"] and trecho["local"]["inicio"] < partes[0]["inicio"]:
                achados.append(
                    _achado(
                        "FAIL", "cobertura", f"trecho {trecho['n']} (l.{trecho['linha']})",
                        "trecho antes da primeira seção declarada (título, resumo ou palavras-chave)",
                    )
                )

    # Títulos numerados da fonte e itens do sumário que não estão em `secoes`.
    nao_titulos = []
    for item in _lista(meta.get("nao_titulos")):
        comeco, sep, motivo = item.partition("|")
        if not sep or len(palavras(motivo)) < 3:
            achados.append(_achado("FAIL", "cobertura", "frontmatter", f"nao_titulos sem 'começo da linha | motivo': {item[:60]}"))
            continue
        nao_titulos.append(normalizar(comeco).casefold())
    regiao_sumario, itens_sumario = indice.sumario()
    excluidas = indice.regioes_de_resumo() + ([regiao_sumario] if regiao_sumario else [])
    for rotulo, texto in itens_sumario:
        if not _declarado(rotulo, texto, declaradas_lista):
            achados.append(
                _achado("FAIL", "cobertura", "fonte", f"o sumário da fonte traz «{rotulo}. {texto[:60]}», que não está em 'secoes'")
            )
    vistos: set[str] = set()
    numeradas = list(TITULO_NUMERADO.finditer(indice.bruto))
    repeticoes = Counter(normalizar(m.group(3)).strip().casefold() for m in numeradas)
    largura = _largura_de_linha(indice.bruto)
    partes_ausentes = [p for p in partes if normalizar(p["titulo"]).casefold() in ausencias]
    for m in numeradas:
        posicao = m.start(1)
        linha = normalizar(m.group(0))
        if indice.ruido[posicao] or any(a <= posicao < b for a, b in excluidas):
            continue
        if any(p["inicio"] <= posicao < p["fim"] for p in partes_ausentes):
            continue
        pagina = indice.pagina(posicao)
        if pagina is not None and any(a <= pagina + ctx["deslocamento"] <= b for a, b, _ in intervalos):
            continue
        rotulo, ponto, texto = m.group(1), m.group(2), m.group(3)
        if repeticoes[normalizar(texto).strip().casefold()] >= TITULO_REPETIDO:
            continue
        if not ponto and "." not in rotulo:
            if len(linha) > 100 or linha.endswith(".") or int(rotulo) > 50:
                continue
        if not _linha_de_titulo(indice.bruto, m.end(), linha, texto, largura):
            continue
        if any(linha.casefold().startswith(n) for n in nao_titulos) or _declarado(rotulo, texto, declaradas_lista):
            continue
        if rotulo in vistos:
            continue
        vistos.add(rotulo)
        achados.append(
            _achado(
                "FAIL", "cobertura", f"fonte, l.{indice.linha(posicao)}",
                f"título numerado fora de 'secoes': «{linha[:70]}»; declare a parte ou, se for enumeração do autor, registre em nao_titulos",
            )
        )
    titulos_fonte = [
        linha.strip("# ").strip()
        for linha in indice.bruto.split("\n")
        if linha.startswith("#") and not TITULO_PAGINA.match(linha)
    ]
    declaradas = [normalizar(p["titulo"]).casefold() for p in partes]
    for titulo in titulos_fonte:
        chave = normalizar(titulo).casefold()
        if chave and not any(chave in d or d in chave for d in declaradas):
            achados.append(_achado("WARN", "cobertura", "fonte", f"título Markdown da fonte fora das seções declaradas: {titulo[:60]}"))

    # Lacuna de páginas de corpo sem trecho, inclusive no começo e no fim.
    if partes and indice.marcas:
        desloc = ctx["deslocamento"]
        cobertas: set[int] = set()
        for t in ctx["ficha"]["trechos"]:
            if t["pagina_impressa"] is not None:
                cobertas.update(range(t["pagina_impressa"], (t["pagina_final"] or t["pagina_impressa"]) + 1))
        ausentes = [p for p in partes if normalizar(p["titulo"]).casefold() in ausencias]
        primeira = indice.pagina(partes[0]["inicio"])
        corrida: list[int] = []

        def fechar() -> None:
            if len(corrida) >= LACUNA_PAGINAS:
                achados.append(
                    _achado(
                        "WARN", "cobertura", "fonte",
                        f"páginas {corrida[0]} a {corrida[-1]} sem trecho; avalie se a seleção ainda permite reconstruir integralmente o argumento e, se a ausência for deliberada, registre-a em 'ausencias' como 'pp. {corrida[0]}-{corrida[-1]} | motivo'",
                    )
                )

        for pagina in indice.paginas:
            numero = pagina["numero"] + desloc
            if primeira is None or pagina["numero"] < primeira:
                continue
            if pagina["palavras"] < PALAVRAS_PAGINA_DE_CORPO:
                continue
            justificada = any(a <= numero <= b for a, b, _ in intervalos) or any(
                p["inicio"] <= pagina["inicio"] and pagina["fim"] <= p["fim"] for p in ausentes
            )
            if numero in cobertas or justificada:
                fechar()
                corrida = []
            else:
                corrida.append(numero)
        fechar()
    return achados


def gate_leitura_integral(ctx: dict[str, Any]) -> list[dict[str, str]]:
    meta = ctx["ficha"]["meta"]
    trechos = ctx["ficha"]["trechos"]
    bloco = meta.get("leitura_integral")
    achados: list[dict[str, str]] = []
    if not isinstance(bloco, dict):
        return [
            _achado(
                "FAIL", "leitura-integral", "frontmatter",
                "registre a leitura integral em uma passada: fonte_sha256, resultado, conferido e acrescimos",
            )
        ]
    if bloco.get("fonte_sha256") != ctx["fonte_sha256"]:
        achados.append(
            _achado("FAIL", "leitura-integral", "frontmatter", "fonte_sha256 da leitura integral não corresponde aos bytes da fonte conferida")
        )
    resultado = bloco.get("resultado")
    if resultado not in {"acrescimos", "sem_acrescimos"}:
        achados.append(_achado("FAIL", "leitura-integral", "frontmatter", "resultado deve ser acrescimos ou sem_acrescimos"))
    conferido = bloco.get("conferido")
    if not isinstance(conferido, str) or not palavras(conferido):
        achados.append(
            _achado("FAIL", "leitura-integral", "frontmatter", "conferido precisa descrever o que a leitura verificou")
        )
    acrescimos = _lista(bloco.get("acrescimos"))
    vistos: set[int] = set()
    for item in acrescimos:
        numero, motivo = _numero_motivo(item)
        if numero is None or not 1 <= numero <= len(trechos):
            achados.append(_achado("FAIL", "leitura-integral", "frontmatter", f"acréscimo sem número de trecho válido: {item[:60]}"))
            continue
        if numero in vistos:
            achados.append(_achado("FAIL", "leitura-integral", "frontmatter", f"acréscimo repetido: trecho {numero}"))
        vistos.add(numero)
        if len(palavras(motivo)) < 4:
            achados.append(_achado("FAIL", "leitura-integral", "frontmatter", f"acréscimo {numero} sem o motivo"))
        if re.search(r"s[ií]ntese", motivo, re.I):
            achados.append(
                _achado(
                    "FAIL", "leitura-integral", "frontmatter",
                    f"acréscimo {numero} motivado pela síntese; a leitura integral vem antes da síntese e acrescenta pelo que falta ao raciocínio do autor",
                )
            )
    if resultado == "acrescimos" and not acrescimos:
        achados.append(_achado("FAIL", "leitura-integral", "frontmatter", "resultado acrescimos sem nenhum acréscimo listado"))
    if resultado == "sem_acrescimos" and acrescimos:
        achados.append(_achado("FAIL", "leitura-integral", "frontmatter", "resultado sem_acrescimos com acréscimos listados"))

    fora: dict[int, str] = {}
    for item in _lista(bloco.get("ponderacoes_fora")):
        numero, motivo = _numero_motivo(item)
        if numero is None:
            achados.append(_achado("FAIL", "leitura-integral", "frontmatter", f"ponderação fora sem 'número | motivo': {item[:60]}"))
            continue
        fora[numero] = motivo
    indice: FonteIndexada = ctx["indice"]
    for trecho in trechos:
        local = trecho["local"]
        if not local:
            continue
        local_txt = f"trecho {trecho['n']} (l.{trecho['linha']})"
        frases = indice.continuacao(local["fim"], 2)
        seguintes = [t["local"]["inicio"] for t in trechos if t["local"] and t["local"]["inicio"] >= local["fim"]]
        if seguintes:
            frases = [f for f in frases if f["crus"][0] < min(seguintes)]
        frases_trecho = [f for f in FIM_DE_FRASE.split(normalizar(trecho["texto"])) if f]
        ultima = frases_trecho[-1] if frases_trecho else ""
        gatilho: str | None = None
        cobre: int | None = None
        continuacao = ""
        if PONDERACAO_CONCESSIVA.search(ultima) and frases:
            gatilho = "o trecho abre uma concessão do autor"
            cobre = frases[0]["crus"][0]
            continuacao = frases[0]["texto"]
        else:
            achado = ponderacao_na_continuacao([f["texto"] for f in frases], ctx["idioma"], ultima)
            if achado:
                i, pos, marcador = achado
                gatilho = f"a continuação do trecho traz ponderação do autor («{marcador}»)"
                cobre = frases[i]["crus"][min(pos, len(frases[i]["crus"]) - 1)]
                continuacao = frases[i]["texto"]
        if not gatilho:
            continue
        if any(t["local"] and t["local"]["inicio"] <= cobre < t["local"]["fim"] for t in trechos):
            continue
        motivo = fora.get(trecho["n"])
        if motivo is None:
            achados.append(
                _achado(
                    "FAIL", "leitura-integral", local_txt,
                    f"{gatilho}; leia a continuação e inclua-a em trecho, ou registre em ponderacoes_fora por que ela não muda o sentido: «{continuacao[:140]}»",
                )
            )
            continue
        citadas = {w.casefold() for w in re.findall(r"[^\W\d_]{4,}", continuacao)}
        no_motivo = {w.casefold() for w in re.findall(r"[^\W\d_]{4,}", motivo)}
        if not palavras(motivo) or not citadas & no_motivo:
            achados.append(
                _achado(
                    "FAIL", "leitura-integral", local_txt,
                    f"ponderacoes_fora do trecho {trecho['n']} precisa de motivo específico ligado à continuação: «{continuacao[:100]}»",
                )
            )
    return achados


def _prosa_propria(ctx: dict[str, Any]) -> list[tuple[str, str]]:
    blocos: list[tuple[str, str]] = []
    for trecho in ctx["ficha"]["trechos"]:
        if trecho["comentario"]:
            blocos.append((f"comentário {trecho['n']} (l.{trecho['linha_comentario']})", trecho["comentario"]))
    for i, paragrafo in enumerate(ctx["ficha"]["sintese"] or [], start=1):
        blocos.append((f"síntese ¶{i} (l.{paragrafo['linha']})", REMISSAO.sub("", paragrafo["texto"])))
    return blocos


def _sem_estrangeiro(texto: str) -> str:
    """Tira da régua o termo em itálico e o que vem entre aspas: são do autor."""
    texto = re.sub(r"\*[^*]+\*", " ", texto)
    return re.sub(r"[“\"«‘][^”\"»’]*[”\"»’]", " ", texto)


def gate_prosa(ctx: dict[str, Any]) -> list[dict[str, str]]:
    achados: list[dict[str, str]] = []
    blocos = _prosa_propria(ctx)
    total = len(blocos)
    teto_suave = max(2, total // 13)
    soma_teto = 0
    contrastes: list[tuple[str, str]] = []
    for local, texto in blocos:
        baixo = texto.lower()
        livre = _sem_estrangeiro(texto).lower()
        isentos = [(m.start(), m.end()) for rx in FIXAS for m in re.finditer(rx, baixo, re.I)]
        for rx in VETO:
            for m in re.finditer(rx, baixo):
                achados.append(_achado("FAIL", "prosa", local, f"clichê vetado: {m.group(0)}"))
        for rx in TETO:
            for m in re.finditer(rx, baixo):
                if any(a <= m.start() and m.end() <= b for a, b in isentos):
                    continue
                soma_teto += 1
                achados.append(_achado("WARN", "prosa", local, f"termo de teto: {m.group(0)}"))
        for rx in INGLES:
            for m in re.finditer(rx, livre):
                achados.append(_achado("FAIL", "prosa", local, f"inglês na prosa própria: {m.group(0)}"))
        for rx in SEM_ACENTO:
            for m in re.finditer(rx, livre):
                achados.append(_achado("FAIL", "prosa", local, f"palavra sem acento: {m.group(0)}"))
        for m in re.finditer(ID_NO, texto):
            achados.append(_achado("FAIL", "prosa", local, f"id de nó vazado: {m.group(0)}"))
        if re.search(r"[\U0001F300-\U0001FAFF☀-➿]", texto):
            achados.append(_achado("FAIL", "prosa", local, "emoji"))
        for rx in LIGACAO_TRABALHO:
            for m in re.finditer(rx, baixo):
                achados.append(
                    _achado("FAIL", "prosa", local, f"liga o autor a outro trabalho: {m.group(0)}; descreva só o passo do autor")
                )
        for rx in AVALIACAO:
            for m in re.finditer(rx, baixo):
                achados.append(_achado("FAIL", "prosa", local, f"avalia o autor: {m.group(0)}; o fichamento descreve, não julga"))
        for rx in META_TRECHO:
            for m in re.finditer(rx, livre):
                achados.append(_achado("WARN", "prosa", local, f"sujeito é o trecho ({m.group(0)}); prefira o autor como sujeito"))
        for rx in CONTRASTE:
            for m in re.finditer(rx, baixo):
                contrastes.append((local, m.group(0)))
    if soma_teto > teto_suave:
        achados.append(_achado("FAIL", "prosa", "arquivo", f"{soma_teto} termos de teto; o arquivo admite {teto_suave}"))
    for local, trecho in contrastes:
        nivel = "WARN" if len(contrastes) <= teto_suave else "FAIL"
        achados.append(_achado(nivel, "prosa", local, f"negação de contraste: {trecho}"))
    dois_pontos = travessoes = 0
    for local, texto in blocos:
        corpo = texto.rstrip()
        c = len([m for m in re.finditer(r":(?!\s*$)", corpo) if not re.match(r"\s*[\"“'\d\-–—(«]", corpo[m.end() : m.end() + 3])])
        d = len(re.findall(r"\s[—–]\s", corpo))
        dois_pontos += c
        travessoes += d
        if c and d:
            achados.append(_achado("FAIL", "prosa", local, "dois-pontos e travessão no mesmo parágrafo"))
        elif c > 1:
            achados.append(_achado("FAIL", "prosa", local, "dois-pontos repetido no parágrafo"))
        elif d > 1:
            achados.append(_achado("FAIL", "prosa", local, "travessão repetido no parágrafo"))
    teto = max(1, math.ceil(total / 3))
    if dois_pontos + travessoes > teto:
        achados.append(
            _achado("FAIL", "prosa", "arquivo", f"{dois_pontos} dois-pontos e {travessoes} travessões em {total} parágrafos (teto {teto})")
        )
    return achados


def sem_remissoes(texto: str) -> str:
    return REMISSAO.sub("", texto)


def gate_clareza_final(ctx: dict[str, Any]) -> list[dict[str, str]]:
    """Os três parágrafos finais: resumo entrelaçado, com remissão aos trechos, que se entende na primeira leitura."""
    ficha = ctx["ficha"]
    meta = ficha["meta"]
    sintese = ficha["sintese"]
    if sintese is None:
        return [_achado("FAIL", "clareza-final", "arquivo", f"falta '{TITULO_SINTESE}' com os três parágrafos finais")]
    if not sintese:
        return [_achado("FAIL", "clareza-final", "síntese", "síntese vazia; escreva a síntese sustentada pelos trechos")]
    achados: list[dict[str, str]] = []
    if len(sintese) != PARAGRAFOS_SINTESE:
        achados.append(_achado("WARN", "clareza-final", "síntese", f"{len(sintese)} parágrafos; o perfil editorial recomenda {PARAGRAFOS_SINTESE}"))
    tecnicos = TECNICOS_BASE | {t.lower() for t in _lista(meta.get("tecnicos"))}
    trechos = ficha["trechos"]
    numeros_por_trecho = {t["n"]: set(re.findall(r"\d+", t["texto"])) for t in trechos}
    base_nomes = normalizar(" ".join([t["texto"] for t in trechos] + [meta.get("referencia", "")])).casefold()
    minimo, maximo = PALAVRAS_SINTESE
    for i, paragrafo in enumerate(sintese, start=1):
        original = paragrafo["texto"]
        texto = sem_remissoes(original)
        local = f"síntese ¶{i} (l.{paragrafo['linha']})"
        baixo = texto.lower()
        total = len(palavras(texto))
        if not minimo <= total <= maximo:
            achados.append(_achado("WARN", "clareza-final", local, f"{total} palavras; o perfil editorial recomenda de {minimo} a {maximo}"))
        frases_originais = [f.strip() for f in re.split(r"(?<=[.!?])\s+", original) if f.strip()]
        frases = [sem_remissoes(f) for f in frases_originais]
        tamanhos = [len(palavras(f)) for f in frases]
        if tamanhos and max(tamanhos) > TETO_FRASE:
            achados.append(
                _achado("WARN", "clareza-final", local, f"frase de {max(tamanhos)} palavras (referência editorial {TETO_FRASE}): {frases[tamanhos.index(max(tamanhos))][:80]}")
            )
        if tamanhos and sum(tamanhos) / len(tamanhos) > TETO_MEDIA:
            achados.append(_achado("WARN", "clareza-final", local, f"média de {sum(tamanhos) / len(tamanhos):.0f} palavras por frase (referência editorial {TETO_MEDIA})"))
        for termo, troca in REBUSCADO.items():
            if re.search(rf"\b{re.escape(termo)}\b", baixo):
                achados.append(_achado("FAIL", "clareza-final", local, f"rebuscamento: '{termo}'; no lugar, {troca}"))
        for palavra in re.findall(r"\b\w{14,}\b", texto):
            if palavra.lower() not in tecnicos:
                achados.append(_achado("WARN", "clareza-final", local, f"palavra longa: {palavra}; cabe uma mais curta?"))
        nominais = sum(len(re.findall(rx, baixo)) for rx in NOMINALIZACAO)
        if total and nominais > total / PALAVRAS_POR_NOMINALIZACAO:
            achados.append(
                _achado(
                    "WARN", "clareza-final", local,
                    f"nominalização densa: {nominais} em {total} palavras (referência editorial {total // PALAVRAS_POR_NOMINALIZACAO}); avalie substituir substantivo por verbo",
                )
            )
        if ABERTURA_ABSTRATA.match(texto):
            achados.append(_achado("FAIL", "clareza-final", local, "abre em substantivo abstrato; abra com o autor como sujeito"))
        for frase_original, frase in zip(frases_originais, frases):
            remissao = REMISSAO_FINAL.search(frase_original)
            if not remissao:
                achados.append(
                    _achado("FAIL", "clareza-final", local, f"frase sem remissão aos trechos que a sustentam, no formato [12] ou [12, 14] antes do ponto: {frase[:80]}")
                )
                citados = set(numeros_por_trecho)
            else:
                citados = {int(n) for n in re.findall(r"\d+", remissao.group(1))}
                inexistentes = sorted(n for n in citados if n not in numeros_por_trecho)
                if inexistentes:
                    achados.append(
                        _achado("FAIL", "clareza-final", local, f"remissão a trecho inexistente ({', '.join(map(str, inexistentes))}): {frase[:70]}")
                    )
            for numero in re.findall(r"\d+", frase):
                if any(numero in numeros_por_trecho.get(n, set()) for n in citados):
                    continue
                onde = [str(n) for n, numeros in numeros_por_trecho.items() if numero in numeros]
                complemento = f"; está no trecho {', '.join(onde)}, que a frase não cita" if onde else "; não aparece em trecho algum"
                achados.append(_achado("FAIL", "clareza-final", local, f"número {numero} sem trecho citado que o traga{complemento}"))
            for nome in re.findall(r"(?<=\s)([A-ZÁÉÍÓÚÂÊÔÃÕÇ][\wÀ-ÿ\-]{3,})", frase):
                if normalizar(nome).casefold() not in base_nomes:
                    achados.append(_achado("WARN", "clareza-final", local, f"nome próprio sem trecho que o sustente: {nome}"))
    return achados


GATES = ("estrutura", "acesso", "verbatim", "traducao", "palavra-partida", "cobertura", "leitura-integral", "prosa", "clareza-final")


def conferir(ficha_caminho: Path, fonte: str | None = None, corpus: Path | None = None, somente: set[str] | None = None) -> dict[str, Any]:
    ficha = ler_ficha(ficha_caminho)
    ctx = preparar(ficha, resolver_fonte(ficha, fonte), corpus)
    achados: list[dict[str, str]] = []
    for nome in GATES:
        if somente and nome not in somente:
            continue
        if nome == "estrutura":
            achados += gate_estrutura(ctx)
        elif nome == "acesso":
            achados += gate_acesso(ctx)
        elif nome == "verbatim":
            achados += gate_verbatim(ctx)
        elif nome == "traducao":
            achados += gate_traducao(ctx)
        elif nome == "palavra-partida":
            achados += gate_palavra_partida(ctx)
        elif nome == "cobertura":
            achados += gate_cobertura(ctx)
        elif nome == "leitura-integral":
            achados += gate_leitura_integral(ctx)
        elif nome == "prosa":
            achados += gate_prosa(ctx)
        elif nome == "clareza-final":
            achados += gate_clareza_final(ctx)
    partes, _ = secoes(ctx) if _lista(ficha["meta"].get("secoes")) else ([], [])
    ausencias = len(_lista(ficha["meta"].get("ausencias")))
    leitura = ficha["meta"].get("leitura_integral")
    acrescimos = len(_lista(leitura.get("acrescimos"))) if isinstance(leitura, dict) else 0
    resumo_gates = {
        nome: {
            "falhas": sum(1 for a in achados if a["gate"] == nome and a["nivel"] == "FAIL"),
            "avisos": sum(1 for a in achados if a["gate"] == nome and a["nivel"] == "WARN"),
        }
        for nome in GATES
        if not somente or nome in somente
    }
    return {
        "ficha": str(ficha_caminho),
        "fonte": str(ctx["fonte"]),
        "fonte_sha256": ctx["fonte_sha256"],
        "id": ficha["meta"]["id"],
        "trechos": len(ficha["trechos"]),
        "secoes": {
            "declaradas": len(_lista(ficha["meta"].get("secoes"))),
            "localizadas": len(partes),
            "com_trecho": sum(1 for p in partes if p["trechos"]),
            "ausencias_justificadas": ausencias,
            "distribuicao": [{"secao": p["titulo"], "trechos": p["trechos"]} for p in partes],
        },
        "acrescimos_leitura_integral": acrescimos,
        "gates": resumo_gates,
        "achados": achados,
        "passed": not any(a["nivel"] == "FAIL" for a in achados),
        "_ctx": ctx,
    }


def _publico(resultado: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in resultado.items() if not k.startswith("_")}


def command_check(args: argparse.Namespace) -> int:
    somente = {g.strip() for g in args.gate.split(",")} if args.gate else None
    if somente and not somente <= set(GATES):
        raise ValueError(f"gate desconhecido; use {', '.join(GATES)}")
    resultado = conferir(Path(args.ficha), args.fonte, Path(args.corpus) if args.corpus else None, somente)
    if args.json:
        print(json.dumps(_publico(resultado), ensure_ascii=False, indent=2))
    else:
        for achado in resultado["achados"]:
            print(f"[{achado['nivel']}] {achado['gate']}: {achado['local']}: {achado['mensagem']}")
        for nome, conta in resultado["gates"].items():
            print(f"gate={nome} falhas={conta['falhas']} avisos={conta['avisos']}")
        s = resultado["secoes"]
        print(
            f"trechos={resultado['trechos']} secoes={s['com_trecho']}/{s['declaradas']} "
            f"ausencias={s['ausencias_justificadas']} acrescimos={resultado['acrescimos_leitura_integral']} "
            f"passed={resultado['passed']}"
        )
    return 0 if resultado["passed"] else 1


# ---------------------------------------------------------------------- Word


def _runs(texto: str, tamanho: int, negrito: bool = False, italico: bool = False) -> str:
    saida = []
    for i, parte in enumerate(re.split(r"\*([^*]+)\*", texto)):
        if not parte:
            continue
        propriedades = (
            '<w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:cs="Arial" w:eastAsia="Arial"/>'
            + ("<w:b/><w:bCs/>" if negrito else "")
            + ("<w:i/><w:iCs/>" if italico or i % 2 else "")
            + f'<w:sz w:val="{tamanho * 2}"/><w:szCs w:val="{tamanho * 2}"/>'
        )
        saida.append(f'<w:r><w:rPr>{propriedades}</w:rPr><w:t xml:space="preserve">{escape(parte)}</w:t></w:r>')
    return "".join(saida)


def _paragrafo(texto: str, *, tamanho: int = 12, negrito: bool = False, alinhamento: str = "both",
               recuo_esquerdo: int = 0, primeira_linha: int = 0, linha: int = 240, antes: int = 0,
               depois: int = 0, borda: bool = False, manter: bool = False, italico: bool = False) -> str:
    ppr = []
    if manter:
        ppr.append("<w:keepNext/>")
    if borda:
        ppr.append('<w:pBdr><w:bottom w:val="single" w:sz="6" w:space="6" w:color="808080"/></w:pBdr>')
    ppr.append(f'<w:spacing w:before="{antes}" w:after="{depois}" w:line="{linha}" w:lineRule="auto"/>')
    if recuo_esquerdo or primeira_linha:
        ppr.append(f'<w:ind w:left="{recuo_esquerdo}" w:firstLine="{primeira_linha}"/>')
    ppr.append(f'<w:jc w:val="{alinhamento}"/>')
    return f"<w:p><w:pPr>{''.join(ppr)}</w:pPr>{_runs(texto, tamanho, negrito, italico)}</w:p>"


def _cabecalho(ficha_caminho: Path, arg: str | None) -> tuple[list[str], list[tuple[str, str]]]:
    caminho = Path(arg) if arg else ficha_caminho.resolve().parent / "cabecalho.json"
    if not caminho.is_file():
        if arg:
            raise FichaInvalida(f"cabeçalho inexistente: {caminho}")
        return [], []
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    return [str(x) for x in dados.get("linhas", [])], [(str(r), str(v)) for r, v in dados.get("campos", [])]


def montar_docx(
    ficha_caminho: Path,
    destino: Path | None,
    cabecalho: str | None,
    substituir: bool,
    corpus: Path | None = None,
    ignorar_gates: bool = False,
) -> dict[str, Any]:
    """Word ABNT: A4, margens 3/3/2/2 cm, Arial 12, entrelinha 1,5, recuo 1,25 cm.

    Citação longa pela NBR 10520: recuo de 4 cm, Arial 10, entrelinha simples,
    sem aspas. A tradução do trecho em língua estrangeira sai logo abaixo, com o
    mesmo recuo e corpo, em itálico e sem aspas. O cabeçalho, a palavra FICHAMENTO e a referência com filete saem
    daqui; o Markdown não os repete. A remissão da síntese aos trechos fica fora
    do Word. Ficha com gate reprovado só vira Word com `ignorar_gates`, e o
    documento sai marcado como rascunho.
    """
    ficha = ler_ficha(ficha_caminho)
    if ficha["estrutura"]:
        raise FichaInvalida("estrutura inválida; rode fichamento-check antes de montar o Word")
    resultado = conferir(ficha_caminho, None, corpus)
    falhas = [a for a in resultado["achados"] if a["nivel"] == "FAIL"]
    if falhas and not ignorar_gates:
        raise FichaInvalida(
            f"{len(falhas)} reprovação(ões) nos gates; corrija e rode fichamento-check até exit 0, "
            "ou use --ignorar-gates para um rascunho marcado"
        )
    meta = ficha["meta"]
    linhas, campos = _cabecalho(ficha_caminho, cabecalho)
    corpo: list[str] = []
    if falhas:
        corpo.append(
            _paragrafo(
                f"RASCUNHO COM {len(falhas)} REPROVAÇÃO(ÕES) NOS GATES. NÃO É FICHAMENTO CONFERIDO.",
                tamanho=12, negrito=True, alinhamento="center", depois=240,
            )
        )
    for linha in linhas:
        corpo.append(_paragrafo(linha, tamanho=11, negrito=True, alinhamento="center"))
    if linhas and campos:
        corpo.append(_paragrafo("", tamanho=11))
    for rotulo, valor in campos:
        corpo.append(
            "<w:p><w:pPr><w:spacing w:before=\"0\" w:after=\"0\" w:line=\"240\" w:lineRule=\"auto\"/></w:pPr>"
            + _runs(f"{rotulo}: ", 11, True)
            + _runs(valor, 11)
            + "</w:p>"
        )
    corpo.append(_paragrafo("FICHAMENTO", tamanho=13, negrito=True, alinhamento="center", antes=480 if (linhas or campos) else 0, depois=360))
    corpo.append(_paragrafo(meta["referencia"], depois=280, borda=True))
    for trecho in ficha["trechos"]:
        chamada = f" ({trecho['chamada']})" if trecho["chamada"] else ""
        traducao = trecho.get("traducao")
        corpo.append(
            _paragrafo(trecho["texto"] + chamada, tamanho=10, recuo_esquerdo=2268, antes=200, depois=60 if traducao else 200, manter=bool(traducao))
        )
        if traducao:
            corpo.append(_paragrafo(traducao, tamanho=10, recuo_esquerdo=2268, depois=200, italico=True))
        if trecho["comentario"]:
            corpo.append(_paragrafo(trecho["comentario"], primeira_linha=709, linha=360, depois=120))
    if ficha["sintese"] is not None:
        corpo.append(_paragrafo("SÍNTESE", negrito=True, alinhamento="left", antes=360, depois=120, manter=True))
        for paragrafo in ficha["sintese"]:
            corpo.append(_paragrafo(sem_remissoes(paragrafo["texto"]), primeira_linha=709, linha=360, depois=120))
    secao = (
        '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
        '<w:pgMar w:top="1701" w:right="1134" w:bottom="1134" w:left="1701" w:header="709" w:footer="709" w:gutter="0"/>'
        "</w:sectPr>"
    )
    documento = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f"<w:body>{''.join(corpo)}{secao}</w:body></w:document>"
    )
    estilos = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:cs="Arial" w:eastAsia="Arial"/>'
        '<w:sz w:val="24"/><w:szCs w:val="24"/><w:lang w:val="pt-BR"/></w:rPr></w:rPrDefault>'
        '<w:pPrDefault><w:pPr><w:spacing w:after="0" w:line="240" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>'
        '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
        "</w:styles>"
    )
    tipos = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
        "</Types>"
    )
    relacoes = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        "</Relationships>"
    )
    relacoes_documento = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        "</Relationships>"
    )
    pasta = destino or ficha_caminho.resolve().parent / "docx"
    titulo = re.sub(r'[\\/:*?"<>|]', "-", meta["titulo_curto"]).strip()
    saida = pasta / f"Fichamento - {titulo}{' - RASCUNHO' if falhas else ''}.docx"
    if saida.exists() and not substituir:
        raise FichaInvalida(f"destino já existe: {saida}; use --substituir para gerar de novo")
    pasta.mkdir(parents=True, exist_ok=True)
    descritor, temporario = tempfile.mkstemp(prefix=".fichamento-", suffix=".docx", dir=pasta)
    os.close(descritor)
    try:
        with zipfile.ZipFile(temporario, "w", zipfile.ZIP_DEFLATED) as pacote:
            pacote.writestr("[Content_Types].xml", tipos)
            pacote.writestr("_rels/.rels", relacoes)
            pacote.writestr("word/document.xml", documento)
            pacote.writestr("word/styles.xml", estilos)
            pacote.writestr("word/_rels/document.xml.rels", relacoes_documento)
        mascara = os.umask(0)
        os.umask(mascara)
        os.chmod(temporario, 0o666 & ~mascara)
        os.replace(temporario, saida)
    finally:
        Path(temporario).unlink(missing_ok=True)
    dados = saida.read_bytes()
    return {
        "docx": str(saida),
        "sha256": sha256_bytes(dados),
        "trechos": len(ficha["trechos"]),
        "comentarios": sum(1 for t in ficha["trechos"] if t["comentario"]),
        "paragrafos_sintese": len(ficha["sintese"] or []),
        "gates": "reprovados" if falhas else "verdes",
    }


def command_docx(args: argparse.Namespace) -> int:
    resultado = montar_docx(
        Path(args.ficha), Path(args.output) if args.output else None, args.cabecalho, args.substituir,
        Path(args.corpus) if args.corpus else None, args.ignorar_gates,
    )
    print(json.dumps(resultado, ensure_ascii=False))
    return 0


# ------------------------------------------------------------------ registro


def conteudo_sha256(ficha: dict[str, Any]) -> str:
    """Hash de trechos, chamadas, traduções, comentários e síntese, sem o frontmatter."""
    conteudo = {
        "trechos": [
            {"texto": t["texto"], "chamada": t["chamada"], "comentario": t["comentario"]}
            | ({"traducao": t["traducao"]} if t.get("traducao") is not None else {})
            for t in ficha["trechos"]
        ],
        "sintese": [p["texto"] for p in ficha["sintese"] or []],
    }
    return sha256_bytes(json.dumps(conteudo, ensure_ascii=False, sort_keys=True).encode("utf-8"))


INTERPRETACAO = (
    "Sem interpretação própria: o fichamento de reconstrução descreve o passo do raciocínio do autor, "
    "sem avaliá-lo nem ligá-lo a outro trabalho."
)
AVALIACAO_RECONSTRUCAO = {
    "relevance": {
        "status": "not_examined",
        "text": "Seleção guiada pelo raciocínio do autor; pertinência a afirmação de outro trabalho não examinada.",
    },
    "method": {"status": "not_examined", "text": "O passo descrito não avalia o método do autor."},
    "limitations": {
        "status": "not_examined",
        "text": "Limites não avaliados neste registro; as ressalvas do próprio autor entram como trechos.",
    },
    "quality_status": "provisional",
}


def command_register(args: argparse.Namespace) -> int:
    from academic_research import sources
    from academic_research.__main__ import load_record

    ficha_caminho = Path(args.ficha)
    resultado = conferir(ficha_caminho, None, Path(args.corpus) if args.corpus else None)
    if not resultado["passed"]:
        for achado in resultado["achados"]:
            if achado["nivel"] == "FAIL":
                print(f"[FAIL] {achado['gate']}: {achado['local']}: {achado['mensagem']}", file=sys.stderr)
        print("erro: gates reprovados; nenhum fichamento foi registrado", file=sys.stderr)
        return 1
    ctx = resultado["_ctx"]
    ficha = ctx["ficha"]
    meta = ficha["meta"]
    workspace = Path(args.workspace)
    study_directory, _ = load_record(workspace.resolve(), args.study)
    fontes = sources._load_sources(study_directory, args.study)
    if args.source_id:
        fonte = next((f for f in fontes if f["source_id"] == args.source_id), None)
        if fonte is None:
            raise ValueError("Fonte informada inexistente neste estudo")
    else:
        candidatas = [f for f in fontes if f["content_sha256"] == ctx["fonte_sha256"]]
        if len(candidatas) != 1:
            raise ValueError(
                "Informe --source-id: nenhuma ou mais de uma fonte do estudo tem os mesmos bytes da fonte conferida"
            )
        fonte = candidatas[0]
    if fonte["content_sha256"] != ctx["fonte_sha256"]:
        raise ValueError("O fichamento foi conferido contra outros bytes; confira-o contra a cópia armazenada da fonte")
    if fonte["access"]["scope"] != "full_text":
        raise ValueError("A fonte está registrada sem texto integral; resumo ou excerto não é fichado")
    problema = sources.full_text_evidence_problem(fonte)
    if problema:
        raise ValueError(problema)
    registro = meta.get("registro")
    anteriores: list[str] = []
    if isinstance(registro, dict) and _lista(registro.get("note_ids")):
        if not args.substituir:
            raise ValueError("O arquivo já está registrado; use --substituir para registrar a nova versão")
        anteriores = _lista(registro.get("note_ids_anteriores")) + _lista(registro.get("note_ids"))
    armazenada = (study_directory / fonte["stored_relative_path"]).read_text(encoding="utf-8")
    acrescimos = {
        _numero_motivo(item)[0]
        for item in _lista((meta.get("leitura_integral") or {}).get("acrescimos"))
    }
    indice_armazenado = FonteIndexada(armazenada)
    payloads: list[dict[str, Any]] = []
    anterior = 0
    for trecho in ficha["trechos"]:
        local = indice_armazenado.localizar(trecho["pedacos"], anterior)
        if local is None:
            raise ValueError(f"Trecho {trecho['n']} não localizado na cópia armazenada")
        anterior = local["inicio"]
        literal = armazenada[local["inicio"] : local["fim"]]
        passagem = {
            "text": literal,
            "start_line": indice_armazenado.linha(local["inicio"]),
            "end_line": indice_armazenado.linha(max(local["fim"] - 1, local["inicio"])),
        }
        sources._validated_passage(passagem, armazenada)
        pagina = trecho["pagina_impressa"]
        if pagina is not None and trecho.get("pagina_final") not in (None, pagina):
            pagina = f"{pagina}-{trecho['pagina_final']}"
        payloads.append(
            {
                "source_id": fonte["source_id"],
                "source_sha256": fonte["content_sha256"],
                "purpose": "author_reconstruction",
                "reconstruction": {
                    "document_id": meta["id"],
                    "sequence": trecho["n"],
                    "section": trecho.get("secao") or "não localizada",
                    "page": str(pagina) if pagina is not None else None,
                    "added_in_full_reading": trecho["n"] in acrescimos,
                }
                | ({"translation": trecho["traducao"]} if trecho.get("traducao") else {}),
                "claim": trecho["comentario"],
                "support": "direct",
                "passage": passagem,
                "source_position": trecho["comentario"],
                "interpretation": INTERPRETACAO,
                "hypothesis": None,
                "assessment": json.loads(json.dumps(AVALIACAO_RECONSTRUCAO)),
            }
        )
    note_ids: list[str] = []
    for payload in payloads:
        try:
            note = sources.record_note(workspace, args.study, payload)
        except (OSError, ValueError) as exc:
            raise ValueError(
                f"Registro interrompido no trecho {payload['reconstruction']['sequence']}: {exc}; "
                f"já gravados: {', '.join(note_ids) or 'nenhum'}"
            ) from exc
        note_ids.append(note["note_id"])
    bloco = [
        "registro:",
        f"  study_id: {args.study}",
        f"  source_id: {fonte['source_id']}",
        f"  source_sha256: {fonte['content_sha256']}",
        f"  conteudo_sha256: {conteudo_sha256(ficha)}",
        f"  registrado_em: {_yaml_texto(now())}",
        "  note_ids:",
        *[f"    - {n}" for n in note_ids],
    ]
    if anteriores:
        bloco += ["  note_ids_anteriores:", *[f"    - {n}" for n in anteriores]]
    novo = substituir_bloco(ficha["texto"], "registro", bloco)
    descritor, temporario = tempfile.mkstemp(prefix=".ficha-", suffix=".md", dir=ficha_caminho.resolve().parent)
    with os.fdopen(descritor, "w", encoding="utf-8") as handle:
        handle.write(novo)
    shutil.copymode(ficha_caminho, temporario)
    os.replace(temporario, ficha_caminho)
    print(
        json.dumps(
            {
                "document_id": meta["id"],
                "ficha": str(ficha_caminho),
                "study_id": args.study,
                "source_id": fonte["source_id"],
                "note_ids": note_ids,
                "note_ids_anteriores": anteriores,
                "notice": "Cada trecho virou um fichamento de reconstrução; o registro confere localizador e acesso, não a leitura.",
            },
            ensure_ascii=False,
        )
    )
    return 0


# ---------------------------------------------------------------------- lote


def _fichas(pasta: Path) -> list[Path]:
    if not pasta.is_dir():
        return []
    return sorted(p for p in pasta.glob("*.md") if p.is_file() and not p.name.startswith("."))


def _alterada_apos_registro(
    ficha: dict[str, Any], registro: dict[str, Any], study_directory: Path, note_ids: list[str]
) -> str | None:
    """Diz por que a ficha mudou depois do registro, ou None quando não mudou."""
    gravado = registro.get("conteudo_sha256")
    if gravado:
        if gravado != conteudo_sha256(ficha):
            return "trechos, comentários ou síntese mudaram depois do registro; registre de novo com --substituir"
        return None
    for trecho, note_id in zip(ficha["trechos"], note_ids):
        nota = json.loads((study_directory / "fichamentos" / f"{note_id}.json").read_text(encoding="utf-8"))
        reconstrucao = nota.get("reconstruction") or {}
        if nota.get("claim") != trecho["comentario"] or reconstrucao.get("sequence") != trecho["n"]:
            return f"o comentário do trecho {trecho['n']} diverge do fichamento gravado; registre de novo com --substituir"
    return None


def command_batch(args: argparse.Namespace) -> int:
    from academic_research import sources
    from academic_research.__main__ import load_record

    workspace = Path(args.workspace).resolve()
    study_directory, _ = load_record(workspace, args.study)
    fontes = sources._load_sources(study_directory, args.study)
    por_id = {f["source_id"]: f for f in fontes}
    pasta = Path(args.fichas) if args.fichas else workspace / "fichamentos" / "obras"
    fichas: dict[str, tuple[Path, dict[str, Any]]] = {}
    por_hash: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for fonte in fontes:
        por_hash[fonte["content_sha256"]].append(fonte)
    invalidas: list[dict[str, str]] = []
    for caminho in _fichas(pasta):
        try:
            ficha = ler_ficha(caminho)
            registro_ficha = ficha["meta"].get("registro")
            source_id: str | None = registro_ficha.get("source_id") if isinstance(registro_ficha, dict) else None
            if not source_id:
                digest = sha256_bytes(resolver_fonte(ficha).read_bytes())
                candidatas = por_hash.get(digest, [])
                source_id = candidatas[0]["source_id"] if len(candidatas) == 1 else None
            if source_id:
                fichas[source_id] = (caminho, ficha)
            else:
                invalidas.append({"ficha": str(caminho), "motivo": "fonte da ficha não corresponde a fonte do estudo"})
        except (OSError, ValueError) as exc:
            invalidas.append({"ficha": str(caminho), "motivo": str(exc)})

    obras: list[dict[str, Any]] = []
    manifesto = study_directory / "corpus" / "manifest.json"
    if manifesto.is_file():
        from academic_research import corpus as corpus_modulo

        dados = corpus_modulo.load_manifest(study_directory, args.study)
        for item in dados["items"]:
            registro = item.get("source_registration") or {}
            registrada = registro.get("source_id") if registro.get("status") == "registered" else None
            obras.append(
                {
                    "work_id": item["work_id"],
                    "version_id": item.get("version_id"),
                    "title": item.get("title"),
                    "origem": "manifesto do corpus",
                    "source_ids": [registrada] if registrada in por_id else [],
                    "motivo_sem_fonte": None
                    if registrada in por_id
                    else f"sem Markdown cadastrado (pdf: {item.get('pdf', {}).get('status')}, markdown: {item.get('markdown', {}).get('status')})",
                }
            )
    else:
        agrupadas: dict[str, list[dict[str, Any]]] = collections.OrderedDict()
        for fonte in sorted(fontes, key=lambda f: f["access"]["observed_at"]):
            agrupadas.setdefault(fonte["work_id"], []).append(fonte)
        for work_id, lista in agrupadas.items():
            obras.append(
                {
                    "work_id": work_id,
                    "version_id": None,
                    "title": lista[-1]["title"],
                    "origem": "fontes registradas no estudo",
                    "source_ids": [f["source_id"] for f in lista],
                    "motivo_sem_fonte": None,
                }
            )

    relatorio: list[dict[str, Any]] = []
    for obra in obras:
        rotuladas = [por_id[s] for s in obra["source_ids"] if por_id[s]["access"]["scope"] == "full_text"]
        integrais = [f for f in rotuladas if not sources.full_text_evidence_problem(f)]
        linha: dict[str, Any] = {k: obra[k] for k in ("work_id", "version_id", "title", "origem")}
        if not integrais:
            escopos = sorted({por_id[s]["access"]["scope"] for s in obra["source_ids"]})
            linha["status"] = "pendente_sem_texto_integral"
            if rotuladas:
                linha["motivo"] = sources.full_text_evidence_problem(rotuladas[-1])
            else:
                linha["motivo"] = obra["motivo_sem_fonte"] or f"somente {', '.join(escopos)}; resumo e excerto não são fichados"
            relatorio.append(linha)
            continue
        escolhida = next((f for f in integrais if f["source_id"] in fichas), integrais[-1])
        linha["source_id"] = escolhida["source_id"]
        if escolhida["source_id"] not in fichas:
            linha["status"] = "a_fichar"
            relatorio.append(linha)
            continue
        caminho, ficha = fichas[escolhida["source_id"]]
        linha["ficha"] = str(caminho)
        try:
            resultado = conferir(caminho, None, Path(args.corpus) if args.corpus else None)
        except (OSError, ValueError) as exc:
            linha["status"] = "ficha_reprovada"
            linha["falhas"] = [str(exc)]
            relatorio.append(linha)
            continue
        linha["trechos"] = resultado["trechos"]
        linha["secoes"] = {k: v for k, v in resultado["secoes"].items() if k != "distribuicao"}
        linha["acrescimos_leitura_integral"] = resultado["acrescimos_leitura_integral"]
        registro = ficha["meta"].get("registro")
        note_ids = _lista(registro.get("note_ids")) if isinstance(registro, dict) else []
        existentes = [n for n in note_ids if (study_directory / "fichamentos" / f"{n}.json").is_file()]
        linha["note_ids"] = len(existentes)
        if not resultado["passed"]:
            linha["status"] = "ficha_reprovada"
            linha["falhas"] = [f"{a['gate']}: {a['mensagem']}" for a in resultado["achados"] if a["nivel"] == "FAIL"][:8]
        elif not note_ids or len(existentes) != len(note_ids) or len(note_ids) != resultado["trechos"]:
            linha["status"] = "ficha_sem_registro"
        else:
            alterada = _alterada_apos_registro(ficha, registro, study_directory, note_ids)
            linha["status"] = "ficha_alterada_apos_registro" if alterada else "fichada"
            if alterada:
                linha["motivo"] = alterada
            if not (isinstance(registro, dict) and registro.get("conteudo_sha256")):
                linha["registro_sem_hash_de_conteudo"] = True
        relatorio.append(linha)

    contagem = collections.Counter(linha["status"] for linha in relatorio)
    saida = {
        "schema_version": 1,
        "study_id": args.study,
        "gerado_em": now(),
        "fichas": str(pasta),
        "totais": dict(contagem),
        "obras": relatorio,
        "fichas_sem_obra": invalidas,
        "notice": "Relatório estrutural do lote; não certifica leitura, seleção ou fidelidade semântica.",
    }
    if args.output:
        destino = Path(args.output)
        if destino.exists():
            raise ValueError(f"Relatório preexistente não é sobrescrito: {destino}")
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.json:
        print(json.dumps(saida, ensure_ascii=False, indent=2))
    else:
        for linha in relatorio:
            extra = ""
            if "trechos" in linha:
                s = linha["secoes"]
                extra = f" trechos={linha['trechos']} secoes={s['com_trecho']}/{s['declaradas']} acrescimos={linha['acrescimos_leitura_integral']}"
            detalhe = f" ({linha['motivo']})" if linha.get("motivo") else ""
            print(f"{linha['status']:<28} {linha['work_id']}{extra}{detalhe}")
        print(" ".join(f"{k}={v}" for k, v in sorted(contagem.items())) or "nenhuma obra")
    return 0


# ------------------------------------------------------------------ conversão


def command_convert(args: argparse.Namespace) -> int:
    pdf = Path(args.pdf)
    destino = Path(args.output)
    if not pdf.is_file():
        raise ValueError(f"PDF inexistente: {pdf}")
    if destino.exists():
        raise ValueError(f"Destino preexistente não é sobrescrito: {destino}")
    pdfinfo = shutil.which("pdfinfo")
    pdftotext = shutil.which("pdftotext")
    if not pdfinfo or not pdftotext:
        raise ValueError("pdfinfo e pdftotext são necessários; sem eles, use a ingestão do corpus")
    info = subprocess.run([pdfinfo, str(pdf)], capture_output=True, text=True, check=False)
    paginas = re.search(r"^Pages:\s+(\d+)", info.stdout, re.M)
    if info.returncode != 0 or not paginas:
        raise ValueError(f"pdfinfo não abriu o PDF: {info.stderr.strip()}")
    versao = subprocess.run([pdftotext, "-v"], capture_output=True, text=True, check=False)
    rotulo = (versao.stderr or versao.stdout).strip().splitlines()[0] if (versao.stderr or versao.stdout).strip() else "pdftotext"
    dados = pdf.read_bytes()
    partes = [f"<!-- fonte: {pdf.name}; sha256: {sha256_bytes(dados)}; conversor: {rotulo}; deslocamento de página: {args.page_offset} -->", ""]
    vazias: list[int] = []
    for pagina in range(1, int(paginas.group(1)) + 1):
        feito = subprocess.run(
            [pdftotext, "-f", str(pagina), "-l", str(pagina), "-enc", "UTF-8", str(pdf), "-"],
            capture_output=True, check=False,
        )
        if feito.returncode != 0:
            raise ValueError(f"pdftotext falhou na página {pagina}")
        texto = feito.stdout.decode("utf-8", errors="replace").replace("\f", "").rstrip()
        if not texto.strip():
            vazias.append(pagina + args.page_offset)
        partes += [f"<!-- page: {pagina + args.page_offset} -->", texto, ""]
    destino.parent.mkdir(parents=True, exist_ok=True)
    with destino.open("x", encoding="utf-8") as handle:
        handle.write("\n".join(partes))
    print(
        json.dumps(
            {
                "markdown": str(destino),
                "paginas": int(paginas.group(1)),
                "paginas_sem_texto": vazias,
                "pdf_sha256": sha256_bytes(dados),
                "notice": "Confira no PDF o número impresso de cada página e as passagens citadas.",
            },
            ensure_ascii=False,
        )
    )
    return 0


# ------------------------------------------------------------------------ CLI


def add_commands(subparsers: Any) -> None:
    check = subparsers.add_parser("fichamento-check", description="Roda os gates do fichamento de reconstrução.")
    check.add_argument("ficha")
    check.add_argument("--fonte")
    check.add_argument("--corpus", help="pasta com as fontes convertidas, dicionário da palavra partida")
    check.add_argument("--gate", help=f"subconjunto separado por vírgula: {', '.join(GATES)}")
    check.add_argument("--json", action="store_true")
    check.set_defaults(handler=command_check)

    docx = subparsers.add_parser("fichamento-docx", description="Monta o Word ABNT do fichamento.")
    docx.add_argument("ficha")
    docx.add_argument("-o", "--output", help="pasta de saída; padrão docx/ ao lado do arquivo")
    docx.add_argument("--cabecalho")
    docx.add_argument("--substituir", action="store_true")
    docx.add_argument("--corpus", help="pasta com as fontes convertidas, dicionário da palavra partida")
    docx.add_argument("--ignorar-gates", action="store_true", help="gera rascunho marcado mesmo com gate reprovado")
    docx.set_defaults(handler=command_docx)

    register = subparsers.add_parser(
        "fichamento-register", description="Grava cada trecho como fichamento de reconstrução do estudo."
    )
    register.add_argument("--workspace", required=True)
    register.add_argument("--study", required=True)
    register.add_argument("--ficha", required=True)
    register.add_argument("--source-id")
    register.add_argument("--corpus")
    register.add_argument("--substituir", action="store_true")
    register.set_defaults(handler=command_register)

    batch = subparsers.add_parser("fichamento-batch", description="Relata o fichamento da base selecionada, obra por obra.")
    batch.add_argument("--workspace", required=True)
    batch.add_argument("--study", required=True)
    batch.add_argument("--fichas", help="pasta dos arquivos de fichamento; padrão fichamentos/obras no workspace")
    batch.add_argument("--corpus")
    batch.add_argument("--output")
    batch.add_argument("--json", action="store_true")
    batch.set_defaults(handler=command_batch)

    convert = subparsers.add_parser("fichamento-convert", description="Converte PDF local em Markdown com marcas de página.")
    convert.add_argument("--pdf", required=True)
    convert.add_argument("--output", required=True)
    convert.add_argument("--page-offset", type=int, default=0, help="soma à página do PDF para chegar à página impressa")
    convert.set_defaults(handler=command_convert)


def parser() -> argparse.ArgumentParser:
    raiz = argparse.ArgumentParser(description="Fichamento de reconstrução do texto do autor.")
    add_commands(raiz.add_subparsers(dest="command", required=True))
    return raiz


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        resultado = args.handler(args)
    except (OSError, ValueError) as error:
        print(f"erro: {error}", file=sys.stderr)
        return 2
    return resultado if isinstance(resultado, int) else 0


if __name__ == "__main__":
    raise SystemExit(main())
