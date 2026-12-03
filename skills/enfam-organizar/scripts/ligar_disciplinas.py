#!/usr/bin/env python3
"""Liga as disciplinas de um curso entre si e confere o catálogo das notas.

Uso:
    python3 ligar_disciplinas.py "<pasta do curso>" [--indice "<nota de índice>"] [--so-conferir]

A pasta do curso é a que contém uma pasta por disciplina, cada uma com o seu
`00 - Guia da disciplina <SIGLA>.md`. O script grava em cada guia, logo abaixo
do título, a linha que aponta para o índice do curso e para os outros guias, e
depois confere o conjunto: link sem destino, nota sem link de entrada, nota sem
propriedades, guia ausente do índice e arquivo com nome quebrado. Sai com 1 se
sobrar pendência.
"""
from __future__ import annotations

import argparse
import re
import unicodedata
from pathlib import Path

GUIA = re.compile(r"00 - Guia da disciplina (.+)\.md")
LINK = re.compile(r"!?\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|[^\]]*)?\]\]")
MARCAS = ("Índice do curso:", "Outras disciplinas")
EXTENSOES = frozenset(
    ".md .pdf .docx .doc .pptx .ppt .xlsx .xls .csv .txt .html .jpg .jpeg .png .gif .svg .mp3 .mp4 .m4a .zip .canvas .base".split()
)


def nfc(texto: str) -> str:
    return unicodedata.normalize("NFC", texto)


def arquivos(curso: Path) -> list[Path]:
    return [
        a
        for a in curso.rglob("*")
        if a.is_file() and not any(p.startswith(".") for p in a.relative_to(curso).parts)
    ]


def guias(curso: Path) -> dict[str, Path]:
    achados: dict[str, Path] = {}
    for pasta in sorted(curso.iterdir(), key=lambda p: nfc(p.name).casefold()):
        if not pasta.is_dir():
            continue
        for nota in pasta.glob("00 - Guia da disciplina *.md"):
            achado = GUIA.fullmatch(nfc(nota.name))
            if achado:
                achados[achado[1]] = nota
    return achados


def acha_indice(curso: Path, pedido: str | None) -> Path | None:
    if pedido:
        nota = Path(pedido).expanduser()
        nota = nota if nota.is_absolute() else curso / nota
        return nota if nota.exists() else None
    candidatos = sorted(curso.glob("moc-*.md")) + sorted(curso.glob("00 - *ndice*.md"))
    return candidatos[0] if candidatos else None


def linha_de_ligacao(sigla: str, todos: dict[str, Path], indice: Path | None) -> str:
    outros = [f"[[{nfc(g.stem)}|{s}]]" for s, g in todos.items() if s != sigla]
    partes = []
    if indice is not None:
        partes.append(f"Índice do curso: [[{nfc(indice.stem)}]].")
    if outros:
        lista = outros[0] if len(outros) == 1 else ", ".join(outros[:-1]) + " e " + outros[-1]
        partes.append(f"Outras disciplinas do curso: {lista}.")
    return " ".join(partes)


def liga_guia(guia: Path, linha: str) -> bool:
    """Grava a linha de ligação abaixo do título; devolve True se o arquivo mudou."""
    texto = guia.read_text(encoding="utf-8")
    linhas = texto.split("\n")
    antigas = [i for i, atual in enumerate(linhas) if atual.startswith(MARCAS)]
    if antigas:
        if linhas[antigas[0]] == linha and len(antigas) == 1:
            return False
        for i in reversed(antigas[1:]):
            del linhas[i]
        if linha:
            linhas[antigas[0]] = linha
        else:
            del linhas[antigas[0]]
    elif linha:
        titulo = next((i for i, atual in enumerate(linhas) if atual.startswith("# ")), None)
        if titulo is None:
            fim = linhas.index("---", 1) + 1 if linhas and linhas[0] == "---" and "---" in linhas[1:] else 0
            linhas[fim:fim] = ["", linha] if fim else [linha, ""]
        else:
            linhas[titulo + 1 : titulo + 1] = ["", linha]
    else:
        return False
    guia.write_text("\n".join(linhas), encoding="utf-8")
    return True


def confere(curso: Path, todos: dict[str, Path], indice: Path | None) -> dict[str, list[str]]:
    lista = arquivos(curso)
    notas = [a for a in lista if a.suffix == ".md"]
    nomes: set[str] = set()
    for a in lista:
        nomes.add(nfc(a.name))
        if a.suffix == ".md":
            nomes.add(nfc(a.stem))
    entradas: dict[str, int] = {}
    pendencias: dict[str, list[str]] = {
        "link sem destino": [],
        "nota sem link de entrada": [],
        "nota sem propriedades": [],
        "guia fora do índice": [],
        "nome de arquivo quebrado": [],
    }
    saidas: dict[Path, set[str]] = {}
    for nota in notas:
        texto = nota.read_text(encoding="utf-8", errors="replace")
        if not texto.startswith("---\n"):
            pendencias["nota sem propriedades"].append(str(nota.relative_to(curso)))
        alvos = {nfc(a.strip()).split("/")[-1] for a in LINK.findall(texto)}
        saidas[nota] = alvos
        for alvo in alvos:
            if alvo in nomes or f"{alvo}.md" in nomes:
                entradas[alvo.removesuffix(".md")] = entradas.get(alvo.removesuffix(".md"), 0) + 1
            else:
                pendencias["link sem destino"].append(f"{nota.relative_to(curso)} → {alvo}")
    for nota in notas:
        if nota != indice and not entradas.get(nfc(nota.stem)):
            pendencias["nota sem link de entrada"].append(str(nota.relative_to(curso)))
    if indice is not None:
        for sigla, guia in todos.items():
            if nfc(guia.stem) not in saidas.get(indice, set()):
                pendencias["guia fora do índice"].append(f"{sigla}: falta [[{nfc(guia.stem)}]] em {indice.name}")
    for a in lista:
        if a.suffix.lower() not in EXTENSOES:
            pendencias["nome de arquivo quebrado"].append(f"{a.relative_to(curso)} (extensão não reconhecida)")
        elif a.name != nfc(a.name):
            pendencias["nome de arquivo quebrado"].append(f"{a.relative_to(curso)} (acentuação decomposta)")
    return {k: v for k, v in pendencias.items() if v}


def main() -> int:
    argumentos = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    argumentos.add_argument("curso", type=Path, help="pasta do curso, com uma pasta por disciplina")
    argumentos.add_argument("--indice", help="nota de índice do curso; padrão: moc-*.md na pasta do curso")
    argumentos.add_argument("--so-conferir", action="store_true", help="não altera os guias")
    opcoes = argumentos.parse_args()
    curso = opcoes.curso.expanduser().resolve()
    if not curso.is_dir():
        argumentos.error(f"pasta inexistente: {curso}")
    todos = guias(curso)
    if not todos:
        argumentos.error("nenhum guia de disciplina encontrado nas subpastas")
    indice = acha_indice(curso, opcoes.indice)
    if not opcoes.so_conferir:
        for sigla, guia in todos.items():
            if liga_guia(guia, linha_de_ligacao(sigla, todos, indice)):
                print(f"ligado\t{sigla}")
    pendencias = confere(curso, todos, indice)
    print(f"disciplinas: {', '.join(todos)}; índice: {indice.name if indice else 'não encontrado'}")
    for tipo, itens in pendencias.items():
        print(f"\n{tipo} ({len(itens)})")
        for item in itens:
            print(f"  {item}")
    if not pendencias:
        print("sem pendências")
    return 1 if pendencias else 0


if __name__ == "__main__":
    raise SystemExit(main())
