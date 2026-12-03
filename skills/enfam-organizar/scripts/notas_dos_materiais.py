#!/usr/bin/env python3
"""Cria a nota em Markdown de cada material de uma matéria e o índice no guia.

Uso:
    uv run --with pymupdf --with python-docx --with python-pptx \
        notas_dos_materiais.py "<pasta da matéria>" [--sigla PSG] [--data AAAA-MM-DD]

Para cada PDF, DOCX ou PPTX da pasta, grava ao lado uma nota de mesmo nome com
propriedades, ligação ao arquivo original e ao guia da disciplina, e o texto
integral com marca de página ou de slide. Nota que já existe não é reescrita.
Páginas sem camada de texto passam por OCR quando `pdftoppm` e `tesseract`
estiverem instalados. Ao fim, reescreve a seção "Notas dos materiais" do guia.
"""
from __future__ import annotations

import argparse
import datetime
import re
import shutil
import subprocess
import tempfile
import unicodedata
from pathlib import Path

ORDEM = {".pdf": 0, ".docx": 1, ".pptx": 2}
SECAO = "## Notas dos materiais"


def nfc(texto: str) -> str:
    return unicodedata.normalize("NFC", texto)


def limpa(texto: str) -> str:
    return re.sub(r"[ \t]+", " ", texto).strip()


def junta(linhas: list[str]) -> str:
    saida = ""
    for linha in linhas:
        linha = linha.strip()
        if not linha:
            continue
        if saida.endswith("-") and linha[:1].islower():
            saida = saida[:-1] + linha
        else:
            saida = f"{saida} {linha}" if saida else linha
    return limpa(saida)


COMUNS = frozenset(
    "de a o que e do da em um para é com não uma os no se na por mais as dos como ao das à seu sua ou "
    "the of and to in is that for la el en los del".split()
)


def legivel(texto: str) -> bool:
    """Texto corrido tem muitas palavras comuns; camada de texto embaralhada quase não tem."""
    palavras = re.findall(r"[^\W\d_]+", texto.lower())
    if len(texto.strip()) < 200:
        return True
    if len(palavras) < len(texto) / 40:
        return False
    return sum(1 for p in palavras if p in COMUNS) / max(1, len(palavras)) >= 0.08


def tem_ocr() -> bool:
    return bool(shutil.which("pdftoppm") and shutil.which("tesseract"))


def ocr(pdf: Path, indice: int, idioma: str) -> list[str]:
    with tempfile.TemporaryDirectory() as pasta:
        pagina = str(indice + 1)
        subprocess.run(
            ["pdftoppm", "-f", pagina, "-l", pagina, "-r", "200", "-png", str(pdf), f"{pasta}/p"],
            check=True,
            capture_output=True,
        )
        imagem = next(Path(pasta).glob("p*.png"))
        lido = subprocess.run(
            ["tesseract", str(imagem), "-", "-l", idioma, "--psm", "3"],
            capture_output=True,
            text=True,
            check=False,
        )
        return [junta(bloco.split("\n")) for bloco in lido.stdout.split("\n\n")]


def de_pdf(arquivo: Path, idioma: str) -> tuple[list[str], str]:
    import fitz

    documento = fitz.open(arquivo)
    amostra = min(len(documento), 8)
    letras = sum(len(documento[i].get_text().strip()) for i in range(amostra))
    modo = "ocr" if letras / max(1, amostra) < 80 and tem_ocr() else "texto"
    if modo == "texto" and tem_ocr():
        inicio = " ".join(documento[i].get_text() for i in range(amostra))
        if not legivel(inicio):
            modo = "ocr"  # fonte sem mapa de caracteres: a camada de texto sai embaralhada
    partes: list[str] = []
    for i in range(len(documento)):
        if modo == "ocr":
            paragrafos = ocr(arquivo, i, idioma)
        else:
            blocos = sorted(
                (b for b in documento[i].get_text("blocks") if b[6] == 0),
                key=lambda b: (round(b[1] / 8), b[0]),
            )
            paragrafos = [junta(b[4].split("\n")) for b in blocos]
        paragrafos = [p for p in paragrafos if p and not re.fullmatch(r"\d{1,4}", p)]
        if paragrafos:
            partes.append(f"**[p. {i + 1}]**")
            partes += paragrafos
    return partes, modo


def de_docx(arquivo: Path, _idioma: str) -> tuple[list[str], str]:
    import docx

    documento = docx.Document(arquivo)
    partes: list[str] = []
    for paragrafo in documento.paragraphs:
        texto = limpa(paragrafo.text)
        if not texto:
            continue
        estilo = (paragrafo.style.name or "").lower()
        partes.append(f"### {texto}" if estilo.startswith(("heading", "título", "titulo")) else texto)
    for tabela in documento.tables:
        for linha in tabela.rows:
            celulas = [limpa(c.text) for c in linha.cells]
            if any(celulas):
                partes.append(" | ".join(dict.fromkeys(celulas)))
    return partes, "texto"


def de_pptx(arquivo: Path, _idioma: str) -> tuple[list[str], str]:
    import pptx

    apresentacao = pptx.Presentation(arquivo)
    partes: list[str] = []
    for numero, slide in enumerate(apresentacao.slides, 1):
        partes.append(f"**[slide {numero}]**")
        for forma in slide.shapes:
            if forma.has_text_frame:
                for paragrafo in forma.text_frame.paragraphs:
                    texto = limpa("".join(r.text for r in paragrafo.runs))
                    if texto:
                        partes.append(texto)
            if getattr(forma, "has_table", False) and forma.has_table:
                for linha in forma.table.rows:
                    celulas = [limpa(c.text) for c in linha.cells]
                    if any(celulas):
                        partes.append(" | ".join(celulas))
    return partes, "texto"


LEITORES = {".pdf": de_pdf, ".docx": de_docx, ".pptx": de_pptx}


def classifica(nome: str) -> tuple[int | None, str, str]:
    """Devolve (aula, tipo, título) a partir do nome padronizado do arquivo."""
    achado = re.match(r"Aula (\d+) - (?:(\d\d) )?([^-]+?) - (.+)", nome)
    if achado:
        return int(achado[1]), achado[3].strip(), achado[4]
    if nome.startswith("00 - "):
        return None, "Disciplina", nome[5:]
    if " - " in nome:
        return None, nome.split(" - ")[0], nome
    return None, "Material", nome


def escreve_nota(nota: Path, arquivos: list[Path], sigla: str, guia: str, data: str, idioma: str) -> tuple[str, int]:
    principal = arquivos[0]
    partes, modo = LEITORES[principal.suffix.lower()](principal, idioma)
    aula, tipo, titulo = classifica(nota.stem)
    corpo = "\n\n".join(partes)
    palavras = len(corpo.split())
    originais = [nfc(a.name) for a in arquivos]
    linhas = [
        "---",
        "tipo: nota",
        'titulo: "' + titulo.replace('"', "'") + '"',
        "dominio: academico",
        'tags: ["#academico"]',
        f"disciplina: {sigla}",
    ]
    if aula is not None:
        linhas.append(f"aula: {aula}")
    linhas += [
        f'material: "{tipo}"',
        f"extracao: {modo}",
        f"criado: {data}",
        f"atualizado: {data}",
        "status: ativo",
        "fontes:",
        *[f'  - "[[{nome}]]"' for nome in originais],
        "---",
        "",
        f"# {titulo}",
        "",
        "Original: "
        + " · ".join(f"[[{nome}]]" for nome in originais)
        + f" · Disciplina: [[{guia}]]"
        + (f" · Aula {aula}" if aula is not None else "")
        + f" · {tipo}",
        "",
    ]
    if modo == "ocr":
        linhas += ["Texto obtido por OCR de páginas escaneadas. Confira no original antes de citar.", ""]
    if palavras < 30:
        linhas += ["O arquivo quase não tem texto extraível (imagens ou esquema visual). Abra o original.", ""]
    linhas += ["## Texto", ""]
    nota.write_text("\n".join(linhas) + corpo + "\n", encoding="utf-8")
    return modo, palavras


def indice(pasta: Path, guia: Path) -> int:
    grupos: dict[str, list[str]] = {}
    for nota in sorted(pasta.glob("*.md"), key=lambda p: nfc(p.name).casefold()):
        if nota == guia:
            continue
        if not any((pasta / (nota.stem + ext)).exists() for ext in ORDEM):
            continue
        aula, _tipo, _titulo = classifica(nfc(nota.stem))
        chave = f"Aula {aula}" if aula is not None else nfc(nota.stem).split(" - ")[0]
        grupos.setdefault(chave, []).append(f"- [[{nfc(nota.stem)}]]")

    def ordem(chave: str) -> tuple[int, int, str]:
        if chave == "00":
            return (0, 0, chave)
        achado = re.fullmatch(r"Aula (\d+)", chave)
        return (1, int(achado[1]), chave) if achado else (2, 0, chave)

    bloco = [SECAO, "", "Cada material tem uma nota de mesmo nome, com o texto integral e a ligação ao arquivo original.", ""]
    for chave in sorted(grupos, key=ordem):
        bloco += [f"### {'Disciplina' if chave == '00' else chave}", "", *grupos[chave], ""]
    texto = guia.read_text(encoding="utf-8") if guia.exists() else f"# {guia.stem}\n"
    if SECAO in texto:
        inicio = texto.index(SECAO)
        resto = texto[inicio + len(SECAO):]
        proxima = re.search(r"^## ", resto, flags=re.M)
        fim = inicio + len(SECAO) + (proxima.start() if proxima else len(resto))
        texto = texto[:inicio] + "\n".join(bloco) + ("\n" + texto[fim:] if proxima else "")
    else:
        texto = texto.rstrip() + "\n\n" + "\n".join(bloco)
    guia.write_text(texto.rstrip() + "\n", encoding="utf-8")
    return sum(len(v) for v in grupos.values())


def main() -> int:
    argumentos = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    argumentos.add_argument("pasta", type=Path, help="pasta da matéria")
    argumentos.add_argument("--sigla", help="sigla da disciplina; padrão: início do nome da pasta")
    argumentos.add_argument("--data", default=datetime.date.today().isoformat())
    argumentos.add_argument("--idioma", default="por", help="idioma do OCR (tesseract)")
    opcoes = argumentos.parse_args()
    pasta = opcoes.pasta.expanduser().resolve()
    if not pasta.is_dir():
        argumentos.error(f"pasta inexistente: {pasta}")
    sigla = opcoes.sigla or nfc(pasta.name).split(" - ")[0]
    guia = pasta / f"00 - Guia da disciplina {sigla}.md"

    grupos: dict[str, list[Path]] = {}
    for arquivo in pasta.iterdir():
        if arquivo.is_file() and arquivo.suffix.lower() in ORDEM:
            grupos.setdefault(nfc(arquivo.stem), []).append(arquivo)
    criadas = mantidas = falhas = 0
    for nome, arquivos in sorted(grupos.items()):
        nota = pasta / f"{nome}.md"
        if nota.exists():
            mantidas += 1
            continue
        arquivos.sort(key=lambda a: ORDEM[a.suffix.lower()])
        try:
            modo, palavras = escreve_nota(nota, arquivos, sigla, guia.stem, opcoes.data, opcoes.idioma)
        except Exception as erro:  # arquivo corrompido ou protegido: segue para o próximo
            falhas += 1
            print(f"FALHA\t{nome}\t{erro}")
            continue
        criadas += 1
        print(f"{modo}\t{palavras}\t{nome}")
    listadas = indice(pasta, guia)
    print(f"notas criadas: {criadas}; já existiam: {mantidas}; falhas: {falhas}; no índice: {listadas}")
    return 1 if falhas else 0


if __name__ == "__main__":
    raise SystemExit(main())
