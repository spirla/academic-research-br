"""Formatação de trabalho acadêmico no padrão ENFAM em .docx e conferência mecânica do arquivo.

O módulo usa somente a biblioteca padrão. Ele gera um .docx a partir de um
Markdown restrito, extrai parágrafos, estilos e notas de um .docx qualquer e
confere o que é mecanicamente verificável contra um perfil ENFAM versionado.
Não altera o texto do trabalho: a conversão preserva as palavras e a
conferência só registra achados.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
import unicodedata
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

SCHEMA_VERSION = 2
PLUGIN_ROOT = Path(__file__).resolve().parents[1]
PROFILES_PATH = (
    PLUGIN_ROOT / "skills" / "academico-formatacao-abnt" / "references" / "perfis-abnt-v1.json"
)
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
W = "{%s}" % W_NS

EXIT_OK = 0
EXIT_FINDINGS = 1
EXIT_INVALID = 2

MONTHS_PT = {
    "jan.", "fev.", "mar.", "abr.", "maio", "jun.", "jul.", "ago.", "set.", "out.", "nov.", "dez.",
}
MONTHS_WRONG = {
    "janeiro", "fevereiro", "março", "marco", "abril", "junho", "julho", "agosto", "setembro",
    "outubro", "novembro", "dezembro", "fev", "jan", "mar", "abr", "jun", "jul", "ago", "set",
    "out", "nov", "dez", "mai.", "maio.",
}
NAME_PARTICLES = {
    "de", "da", "do", "das", "dos", "del", "della", "di", "van", "von", "der", "den", "la", "le", "du",
}
YEAR_RE = r"(?:1[5-9]\d{2}|20\d{2}|\[?\d{3}-\??\]?|\[\d{4}\??\]|\[20--\?\]|s\. d\.)[a-z]?"


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def strip_accents(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value)
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def fold(value: str) -> str:
    """Chave de comparação sem acentos, caixa ou pontuação."""
    text = strip_accents(value).casefold()
    text = re.sub(r"[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def excerpt(text: str, limit: int = 140) -> str:
    compact = re.sub(r"\s+", " ", text).strip()
    return compact if len(compact) <= limit else compact[: limit - 3] + "..."


def write_new(path: Path, data: bytes, label: str) -> None:
    """Grava arquivo novo sem sobrescrever conteúdo existente."""
    if path.exists() or path.is_symlink():
        raise ValueError(f"{label} já existe e não será sobrescrito: {path}")
    if not path.parent.is_dir():
        raise ValueError(f"Pasta de destino inexistente para {label.lower()}: {path.parent}")
    try:
        with open(path, "xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
    except FileExistsError as exc:
        raise ValueError(f"{label} já existe e não será sobrescrito: {path}") from exc
    except OSError:
        path.unlink(missing_ok=True)
        raise


# ---------------------------------------------------------------------------
# Perfis


def load_profiles(path: Path | None = None) -> tuple[dict[str, Any], str]:
    source = path or PROFILES_PATH
    raw = source.read_bytes()
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Perfis ENFAM inválidos: {source}") from exc
    if data.get("schema_version") != SCHEMA_VERSION or not isinstance(data.get("perfis"), dict):
        raise ValueError(f"Perfis ENFAM com esquema não suportado: {source}")
    return data, sha256_bytes(raw)


SEVERITIES = {"erro", "alerta"}


def validate_rule(profile_name: str, rule_id: str, rule: dict[str, Any]) -> None:
    """Toda regra cita o documento ENFAM e o item; a NBR, quando houver, também com item."""
    source = rule.get("fonte")
    if rule.get("severidade") not in SEVERITIES:
        raise ValueError(f"Perfil {profile_name}, regra {rule_id}: severidade deve ser erro ou alerta.")
    if not isinstance(source, dict) or not source.get("documento") or not source.get("item"):
        raise ValueError(f"Perfil {profile_name}, regra {rule_id}: fonte sem documento ENFAM e item.")
    if not str(source["documento"]).startswith(("Edital ENFAM", "Diretrizes ENFAM")):
        raise ValueError(f"Perfil {profile_name}, regra {rule_id}: a fonte da regra é documento ENFAM, não {source['documento']}.")
    norm = rule.get("norma")
    if norm is not None and (not isinstance(norm, dict) or not norm.get("documento") or not norm.get("item")):
        raise ValueError(f"Perfil {profile_name}, regra {rule_id}: norma sem documento e item.")
    if rule.get("deteccao") not in {None, "indicio"}:
        raise ValueError(f"Perfil {profile_name}, regra {rule_id}: deteccao aceita somente indicio.")
    if not rule.get("texto"):
        raise ValueError(f"Perfil {profile_name}, regra {rule_id}: regra sem texto.")


def resolve_profile(data: dict[str, Any], profile_id: str) -> dict[str, Any]:
    profiles = data["perfis"]
    if profile_id not in profiles:
        raise ValueError(
            f"Perfil desconhecido: {profile_id}. Disponíveis: {', '.join(sorted(profiles))}"
        )
    chain: list[str] = []
    current: str | None = profile_id
    while current:
        if current in chain:
            raise ValueError(f"Herança circular de perfis: {' -> '.join(chain + [current])}")
        if current not in profiles:
            raise ValueError(f"Perfil herdado inexistente: {current}")
        chain.append(current)
        current = profiles[current].get("herda")
    resolved: dict[str, Any] = {"parametros": {}, "gerador": {}, "regras": {}}
    for name in reversed(chain):
        item = profiles[name]
        resolved["parametros"].update(item.get("parametros", {}))
        resolved["gerador"].update(item.get("gerador", {}))
        for rule_id in item.get("regras_removidas", []):
            resolved["regras"].pop(rule_id, None)
        for rule_id, rule in item.get("regras", {}).items():
            resolved["regras"][rule_id] = json.loads(json.dumps(rule))
        replacement = item.get("regras_fonte_substituida")
        if replacement:
            for rule in resolved["regras"].values():
                if rule["fonte"].get("documento") == replacement["de"]:
                    rule["fonte"]["documento"] = replacement["para"]
                    rule["fonte"]["item"] = replacement.get("itens", {}).get(rule["fonte"]["item"], rule["fonte"]["item"])
    for rule_id, rule in resolved["regras"].items():
        validate_rule(profile_id, rule_id, rule)
    resolved["id"] = profile_id
    resolved["criterios"] = data.get("criterios", [])
    resolved["descricao"] = profiles[profile_id].get("descricao", "")
    resolved["cadeia"] = chain
    return resolved


# ---------------------------------------------------------------------------
# Markdown restrito para .docx


INLINE_RE = re.compile(r"(\*\*\*.+?\*\*\*|\*\*.+?\*\*|\*[^*\s](?:[^*]*?[^*\s])?\*|\[\^[^\]\s]+\])")
FOOTNOTE_DEF_RE = re.compile(r"^\[\^([^\]\s]+)\]:\s*(.*)$")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
NUMBERED_RE = re.compile(r"^(\d+(?:\.\d+)*)(\s*[.)\-–—:]+)?(\s+)(\S.*)$")
MARKDOWN_LINK_RE = re.compile(r"(?<!!)\[[^\]^][^\]]*\]\([^)\s]+\)")
DESTAQUE_XML = {
    "negrito": "<w:b/><w:bCs/>",
    "italico": "<w:i/><w:iCs/>",
    "maiusculas": "<w:caps/>",
    "sublinhado": '<w:u w:val="single"/>',
}
DEFAULT_HEADING_HIGHLIGHT = {
    "1": ["negrito", "maiusculas"],
    "2": ["maiusculas"],
    "3": ["negrito"],
    "4": ["negrito", "italico"],
    "5": ["italico"],
}


def unnumbered_title_key(text: str) -> str:
    key = strip_accents(text).upper().strip()
    key = re.sub(r"\s+", " ", key)
    key = re.sub(r"\s*[—–-].*$", "", key) if key.startswith(("APENDICE ", "ANEXO ")) else key
    key = re.sub(r"^(APENDICE|ANEXO)\s+[A-Z]{1,2}$", r"\1", key)
    return key


def parse_inline(text: str) -> list[dict[str, Any]]:
    runs: list[dict[str, Any]] = []
    position = 0
    for match in INLINE_RE.finditer(text):
        if match.start() > position:
            runs.append({"text": text[position : match.start()]})
        token = match.group(0)
        if token.startswith("[^"):
            runs.append({"footnote": token[2:-1]})
        elif token.startswith("***"):
            runs.append({"text": token[3:-3], "bold": True, "italic": True})
        elif token.startswith("**"):
            runs.append({"text": token[2:-2], "bold": True})
        else:
            runs.append({"text": token[1:-1], "italic": True})
        position = match.end()
    if position < len(text):
        runs.append({"text": text[position:]})
    return [run for run in runs if run.get("text") or run.get("footnote")]


def plain_inline(text: str) -> str:
    return "".join(run.get("text", "") for run in parse_inline(text))


def parse_markdown(source: str, unnumbered: Iterable[str]) -> dict[str, Any]:
    unnumbered_keys = set(unnumbered)
    lines = source.replace("\r\n", "\n").split("\n")
    if lines and lines[0].strip() == "---":
        for index in range(1, len(lines)):
            if lines[index].strip() == "---":
                lines = lines[index + 1 :]
                break
    blocks: list[dict[str, Any]] = []
    footnotes: dict[str, str] = {}
    warnings: list[dict[str, Any]] = []
    buffer: list[str] = []
    quote: list[str] = []
    in_comment = False
    seen_title = False
    seen_section = False

    def flush_paragraph(line_number: int) -> None:
        if buffer:
            text = " ".join(part.strip() for part in buffer)
            role = "front" if seen_title and not seen_section else "body"
            if not seen_title:
                role = "front"
            if re.match(r"^\s*(?:[-*+]|\d+[.)])\s+", buffer[0]):
                warnings.append(
                    {"line": line_number, "kind": "list_as_paragraph", "text": excerpt(text)}
                )
            if buffer[0].lstrip().startswith("|"):
                warnings.append({"line": line_number, "kind": "table_unsupported", "text": excerpt(text)})
            blocks.append({"type": "paragraph", "role": role, "text": text})
            buffer.clear()

    def flush_quote() -> None:
        if quote:
            blocks.append({"type": "quote", "text": " ".join(part.strip() for part in quote)})
            quote.clear()

    for number, line in enumerate(lines, start=1):
        stripped = line.strip()
        if in_comment:
            if "-->" in stripped:
                in_comment = False
            continue
        if stripped.startswith("<!--"):
            flush_paragraph(number)
            flush_quote()
            in_comment = "-->" not in stripped
            continue
        if not stripped:
            flush_paragraph(number)
            flush_quote()
            continue
        footnote = FOOTNOTE_DEF_RE.match(stripped)
        if footnote:
            flush_paragraph(number)
            flush_quote()
            footnotes[footnote.group(1)] = footnote.group(2)
            continue
        heading = HEADING_RE.match(stripped)
        if heading:
            flush_paragraph(number)
            flush_quote()
            marks, title = len(heading.group(1)), heading.group(2)
            if marks == 1 and not seen_title:
                blocks.append({"type": "title", "text": title})
                seen_title = True
                continue
            seen_section = True
            plain = plain_inline(title)
            numbered = NUMBERED_RE.match(plain)
            if numbered:
                level = numbered.group(1).count(".") + 1
                blocks.append({"type": "heading", "level": level, "numbered": True, "text": title})
            elif unnumbered_title_key(plain) in unnumbered_keys:
                blocks.append({"type": "heading", "level": 1, "numbered": False, "centered": True, "text": title})
            else:
                blocks.append({"type": "heading", "level": max(1, marks - 1), "numbered": False, "text": title})
            continue
        if stripped.startswith(">"):
            flush_paragraph(number)
            quote.append(re.sub(r"^>\s?", "", stripped))
            continue
        if quote:
            flush_quote()
        buffer.append(stripped)
    flush_paragraph(len(lines))
    flush_quote()

    for index, candidate in enumerate(lines, start=1):
        for link in MARKDOWN_LINK_RE.finditer(candidate):
            warnings.append({"line": index, "kind": "markdown_link_literal", "text": link.group(0)})

    section = None
    for block in blocks:
        if block["type"] == "heading":
            section = unnumbered_title_key(plain_inline(block["text"])) if not block["numbered"] else "TEXTO"
            continue
        if block["type"] != "paragraph" or block["role"] == "front":
            continue
        if section in {"RESUMO", "ABSTRACT", "RESUMEN"}:
            block["role"] = "abstract"
        elif section == "REFERENCIAS":
            block["role"] = "reference"
    referenced = {
        run["footnote"]
        for block in blocks
        for run in parse_inline(block.get("text", ""))
        if run.get("footnote")
    }
    for missing in sorted(referenced - set(footnotes)):
        warnings.append({"kind": "footnote_without_definition", "id": missing})
    for orphan in sorted(set(footnotes) - referenced):
        warnings.append({"kind": "footnote_definition_unused", "id": orphan})
    return {"blocks": blocks, "footnotes": footnotes, "warnings": warnings}


def _rpr(run: dict[str, Any], size: int | None = None) -> str:
    parts = []
    if run.get("bold"):
        parts.append("<w:b/><w:bCs/>")
    if run.get("italic"):
        parts.append("<w:i/><w:iCs/>")
    if size:
        parts.append(f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>')
    return f"<w:rPr>{''.join(parts)}</w:rPr>" if parts else ""


def _runs_xml(text: str, footnote_ids: dict[str, int], size: int | None = None) -> str:
    output = []
    for run in parse_inline(text):
        if run.get("footnote"):
            number = footnote_ids[run["footnote"]]
            output.append(
                '<w:r><w:rPr><w:rStyle w:val="Refdenotaderodap"/></w:rPr>'
                f'<w:footnoteReference w:id="{number}"/></w:r>'
            )
            continue
        output.append(
            f"<w:r>{_rpr(run, size)}<w:t xml:space=\"preserve\">{escape(run['text'])}</w:t></w:r>"
        )
    return "".join(output)


def _paragraph_xml(style: str, runs: str, extra_ppr: str = "") -> str:
    return f'<w:p><w:pPr><w:pStyle w:val="{style}"/>{extra_ppr}</w:pPr>{runs}</w:p>'


def styles_xml(generator: dict[str, Any], params: dict[str, Any]) -> str:
    font = escape(generator.get("fonte") or "Arial")
    body = int(params.get("tamanho_corpo_meio_pontos") or 24)
    title = int(generator.get("tamanho_titulo_meio_pontos") or body)
    quote = int(params.get("tamanho_citacao_longa_meio_pontos") or generator.get("tamanho_citacao_longa_meio_pontos") or 20)
    notes = int(params.get("tamanho_notas_meio_pontos") or generator.get("tamanho_notas_meio_pontos") or 20)
    paging = int(generator.get("tamanho_paginacao_meio_pontos") or notes)
    first_line = int(params.get("recuo_primeira_linha_twips") or generator.get("recuo_primeira_linha_twips") or 709)
    line = int(params.get("entrelinha_corpo") or 360)
    quote_indent = int(params.get("recuo_citacao_longa_twips") or 2268)

    def paragraph_style(
        style_id: str, name: str, ppr: str, rpr: str = "", based: str = "Normal", extra: str = ""
    ) -> str:
        return (
            f'<w:style w:type="paragraph" w:styleId="{style_id}"><w:name w:val="{name}"/>'
            f'<w:basedOn w:val="{based}"/>{extra}<w:qFormat/><w:pPr>{ppr}</w:pPr><w:rPr>{rpr}</w:rPr></w:style>'
        )

    highlights = generator.get("destaque_titulos") or DEFAULT_HEADING_HIGHLIGHT
    heading_formats = {
        level: "".join(DESTAQUE_XML[kind] for kind in highlights.get(str(level), []))
        for level in range(1, 6)
    }
    headings = "".join(
        paragraph_style(
            f"Heading{level}",
            f"heading {level}",
            '<w:keepNext/><w:spacing w:before="360" w:after="360" w:line="%d" w:lineRule="auto"/>'
            '<w:ind w:firstLine="0"/><w:jc w:val="left"/><w:outlineLvl w:val="%d"/>' % (line, level - 1),
            heading_formats[level],
            extra='<w:next w:val="Normal"/>',
        )
        for level in range(1, 6)
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:styles xmlns:w="{W_NS}">'
        "<w:docDefaults><w:rPrDefault><w:rPr>"
        f'<w:rFonts w:ascii="{font}" w:hAnsi="{font}" w:eastAsia="{font}" w:cs="{font}"/>'
        f'<w:color w:val="000000"/><w:sz w:val="{body}"/><w:szCs w:val="{body}"/><w:lang w:val="pt-BR"/>'
        "</w:rPr></w:rPrDefault><w:pPrDefault><w:pPr>"
        f'<w:spacing w:before="0" w:after="0" w:line="{line}" w:lineRule="auto"/>'
        "</w:pPr></w:pPrDefault></w:docDefaults>"
        '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/>'
        f'<w:pPr><w:spacing w:before="0" w:after="0" w:line="{line}" w:lineRule="auto"/>'
        f'<w:ind w:firstLine="{first_line}"/><w:jc w:val="both"/></w:pPr><w:rPr/></w:style>'
        '<w:style w:type="character" w:default="1" w:styleId="Fontepargpadro"><w:name w:val="Default Paragraph Font"/></w:style>'
        + paragraph_style(
            "TituloArtigo",
            "Título do artigo",
            '<w:spacing w:after="240" w:line="240" w:lineRule="auto"/><w:ind w:firstLine="0"/><w:jc w:val="center"/>',
            f'<w:b/><w:bCs/><w:caps/><w:sz w:val="{title}"/><w:szCs w:val="{title}"/>',
        )
        + paragraph_style(
            "Autoria",
            "Autoria e natureza",
            '<w:spacing w:after="240" w:line="240" w:lineRule="auto"/><w:ind w:firstLine="0"/><w:jc w:val="right"/>',
        )
        + headings
        + paragraph_style(
            "TituloSemIndicativo",
            "Título sem indicativo numérico",
            f'<w:keepNext/><w:spacing w:before="360" w:after="360" w:line="{line}" w:lineRule="auto"/>'
            '<w:ind w:firstLine="0"/><w:jc w:val="center"/><w:outlineLvl w:val="0"/>',
            heading_formats[1],
        )
        + paragraph_style(
            "Resumo",
            "Resumo",
            f'<w:spacing w:after="240" w:line="{line}" w:lineRule="auto"/><w:ind w:firstLine="0"/><w:jc w:val="both"/>',
        )
        + paragraph_style(
            "CitacaoLonga",
            "Citação direta longa",
            f'<w:spacing w:before="240" w:after="240" w:line="240" w:lineRule="auto"/>'
            f'<w:ind w:left="{quote_indent}" w:firstLine="0"/><w:jc w:val="both"/>',
            f'<w:sz w:val="{quote}"/><w:szCs w:val="{quote}"/>',
        )
        + paragraph_style(
            "Referencia",
            "Referência",
            '<w:spacing w:after="0" w:line="240" w:lineRule="auto"/><w:ind w:left="0" w:firstLine="0"/><w:jc w:val="left"/>',
        )
        + paragraph_style(
            "Textodenotaderodap",
            "footnote text",
            '<w:spacing w:after="0" w:line="240" w:lineRule="auto"/><w:ind w:left="0" w:firstLine="0"/><w:jc w:val="both"/>',
            f'<w:sz w:val="{notes}"/><w:szCs w:val="{notes}"/>',
        )
        + paragraph_style(
            "Cabealho",
            "header",
            '<w:spacing w:after="0" w:line="240" w:lineRule="auto"/><w:ind w:firstLine="0"/><w:jc w:val="right"/>',
            f'<w:sz w:val="{paging}"/><w:szCs w:val="{paging}"/>',
        )
        + '<w:style w:type="character" w:styleId="Refdenotaderodap"><w:name w:val="footnote reference"/>'
        '<w:rPr><w:vertAlign w:val="superscript"/></w:rPr></w:style>'
        "</w:styles>"
    )


def build_docx_bytes(markdown: str, profile: dict[str, Any]) -> tuple[bytes, dict[str, Any]]:
    params = profile["parametros"]
    generator = profile["gerador"]
    parsed = parse_markdown(markdown, params.get("titulos_sem_indicativo", []))
    order: list[str] = []
    for block in parsed["blocks"]:
        for run in parse_inline(block.get("text", "")):
            if run.get("footnote") and run["footnote"] in parsed["footnotes"] and run["footnote"] not in order:
                order.append(run["footnote"])
    footnote_ids = {key: index for index, key in enumerate(order, start=1)}
    missing = [w["id"] for w in parsed["warnings"] if w["kind"] == "footnote_without_definition"]
    if missing:
        raise ValueError(f"Chamada de nota sem definição no Markdown: {', '.join(missing)}")

    body: list[str] = []
    previous_reference = False
    for block in parsed["blocks"]:
        kind = block["type"]
        if kind == "title":
            body.append(_paragraph_xml("TituloArtigo", _runs_xml(block["text"], footnote_ids)))
            previous_reference = False
        elif kind == "heading":
            style = "TituloSemIndicativo" if block.get("centered") else f"Heading{min(block['level'], 5)}"
            body.append(_paragraph_xml(style, _runs_xml(block["text"], footnote_ids)))
            previous_reference = False
        elif kind == "quote":
            body.append(_paragraph_xml("CitacaoLonga", _runs_xml(block["text"], footnote_ids)))
            previous_reference = False
        elif block["role"] == "reference":
            if previous_reference:
                body.append(_paragraph_xml("Referencia", ""))
            body.append(_paragraph_xml("Referencia", _runs_xml(block["text"], footnote_ids)))
            previous_reference = True
        elif block["role"] == "abstract":
            body.append(_paragraph_xml("Resumo", _runs_xml(block["text"], footnote_ids)))
            previous_reference = False
        elif block["role"] == "front":
            body.append(_paragraph_xml("Autoria", _runs_xml(block["text"], footnote_ids)))
            previous_reference = False
        else:
            body.append(_paragraph_xml("Normal", _runs_xml(block["text"], footnote_ids)))
            previous_reference = False

    width, height = params.get("pagina_twips") or [11906, 16838]
    margins = params.get("margens_twips") or {"top": 1701, "left": 1701, "bottom": 1134, "right": 1134}
    sect = (
        '<w:sectPr><w:headerReference w:type="default" r:id="rId4"/>'
        f'<w:pgSz w:w="{width}" w:h="{height}"/>'
        f'<w:pgMar w:top="{margins["top"]}" w:right="{margins["right"]}" w:bottom="{margins["bottom"]}" '
        f'w:left="{margins["left"]}" w:header="1134" w:footer="709" w:gutter="0"/></w:sectPr>'
    )
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:document xmlns:w="{W_NS}" xmlns:r="{R_NS}"><w:body>'
        + "".join(body)
        + sect
        + "</w:body></w:document>"
    )
    notes = [
        '<w:footnote w:type="separator" w:id="-1"><w:p><w:pPr><w:spacing w:after="0" w:line="240" w:lineRule="auto"/></w:pPr>'
        "<w:r><w:separator/></w:r></w:p></w:footnote>",
        '<w:footnote w:type="continuationSeparator" w:id="0"><w:p><w:pPr><w:spacing w:after="0" w:line="240" w:lineRule="auto"/></w:pPr>'
        "<w:r><w:continuationSeparator/></w:r></w:p></w:footnote>",
    ]
    for key in order:
        number = footnote_ids[key]
        notes.append(
            f'<w:footnote w:id="{number}"><w:p><w:pPr><w:pStyle w:val="Textodenotaderodap"/></w:pPr>'
            '<w:r><w:rPr><w:rStyle w:val="Refdenotaderodap"/></w:rPr><w:footnoteRef/></w:r>'
            '<w:r><w:t xml:space="preserve"> </w:t></w:r>'
            + _runs_xml(parsed["footnotes"][key], footnote_ids)
            + "</w:p></w:footnote>"
        )
    footnotes_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:footnotes xmlns:w="{W_NS}" xmlns:r="{R_NS}">' + "".join(notes) + "</w:footnotes>"
    )
    header_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:hdr xmlns:w="{W_NS}" xmlns:r="{R_NS}"><w:p><w:pPr><w:pStyle w:val="Cabealho"/></w:pPr>'
        '<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> PAGE </w:instrText></w:r>'
        '<w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>1</w:t></w:r>'
        '<w:r><w:fldChar w:fldCharType="end"/></w:r></w:p></w:hdr>'
    )
    settings_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:settings xmlns:w="{W_NS}"><w:defaultTabStop w:val="709"/>'
        '<w:footnotePr><w:footnote w:id="-1"/><w:footnote w:id="0"/></w:footnotePr>'
        '<w:compat><w:compatSetting w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word" w:val="15"/></w:compat>'
        "</w:settings>"
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
        '<Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>'
        '<Override PartName="/word/footnotes.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml"/>'
        '<Override PartName="/word/header1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"/>'
        "</Types>"
    )
    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        "</Relationships>"
    )
    document_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings" Target="settings.xml"/>'
        '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footnotes" Target="footnotes.xml"/>'
        '<Relationship Id="rId4" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/header" Target="header1.xml"/>'
        "</Relationships>"
    )
    parts = [
        ("[Content_Types].xml", content_types),
        ("_rels/.rels", root_rels),
        ("word/document.xml", document),
        ("word/_rels/document.xml.rels", document_rels),
        ("word/styles.xml", styles_xml(generator, params)),
        ("word/settings.xml", settings_xml),
        ("word/footnotes.xml", footnotes_xml),
        ("word/header1.xml", header_xml),
    ]
    import io

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in parts:
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, content.encode("utf-8"))
    return buffer.getvalue(), parsed


def markdown_plain_text(parsed: dict[str, Any]) -> str:
    pieces = [plain_inline(block["text"]) for block in parsed["blocks"]]
    used = []
    for block in parsed["blocks"]:
        for run in parse_inline(block.get("text", "")):
            if run.get("footnote") and run["footnote"] not in used:
                used.append(run["footnote"])
    pieces.extend(plain_inline(parsed["footnotes"][key]) for key in used if key in parsed["footnotes"])
    return normalize_for_fidelity(" ".join(pieces))


def normalize_for_fidelity(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text)).strip()


# ---------------------------------------------------------------------------
# Leitura do .docx


def _on(element: ET.Element | None) -> bool | None:
    if element is None:
        return None
    value = element.get(W + "val")
    return value not in {"0", "false", "off", "none"}


def _int(value: str | None) -> int | None:
    if value is None:
        return None
    try:
        return int(float(value))
    except ValueError:
        return None


def _ppr_values(ppr: ET.Element | None) -> dict[str, Any]:
    values: dict[str, Any] = {}
    if ppr is None:
        return values
    jc = ppr.find(W + "jc")
    if jc is not None:
        values["jc"] = jc.get(W + "val")
    ind = ppr.find(W + "ind")
    if ind is not None:
        left = ind.get(W + "left", ind.get(W + "start"))
        right = ind.get(W + "right", ind.get(W + "end"))
        if left is not None:
            values["ind_left"] = _int(left)
        if right is not None:
            values["ind_right"] = _int(right)
        if ind.get(W + "firstLine") is not None:
            values["ind_first"] = _int(ind.get(W + "firstLine"))
        if ind.get(W + "hanging") is not None:
            values["ind_first"] = -(_int(ind.get(W + "hanging")) or 0)
    spacing = ppr.find(W + "spacing")
    if spacing is not None:
        for attr, key in (("line", "line"), ("before", "before"), ("after", "after")):
            if spacing.get(W + attr) is not None:
                values[key] = _int(spacing.get(W + attr))
        if spacing.get(W + "lineRule") is not None:
            values["line_rule"] = spacing.get(W + "lineRule")
    outline = ppr.find(W + "outlineLvl")
    if outline is not None:
        values["outline"] = _int(outline.get(W + "val"))
    if ppr.find(W + "numPr") is not None:
        values["numbered_list"] = True
    return values


def _rpr_values(rpr: ET.Element | None, theme_fonts: dict[str, str]) -> dict[str, Any]:
    values: dict[str, Any] = {}
    if rpr is None:
        return values
    fonts = rpr.find(W + "rFonts")
    if fonts is not None:
        if fonts.get(W + "ascii"):
            values["font"] = fonts.get(W + "ascii")
        elif fonts.get(W + "asciiTheme"):
            theme = fonts.get(W + "asciiTheme", "")
            values["font"] = theme_fonts.get("major" if theme.startswith("major") else "minor", theme)
    size = rpr.find(W + "sz")
    if size is not None:
        values["size"] = _int(size.get(W + "val"))
    for tag, key in (("b", "bold"), ("i", "italic"), ("caps", "caps")):
        state = _on(rpr.find(W + tag))
        if state is not None:
            values[key] = state
    underline = rpr.find(W + "u")
    if underline is not None:
        values["underline"] = underline.get(W + "val", "single") != "none"
    color = rpr.find(W + "color")
    if color is not None:
        values["color"] = color.get(W + "val")
    vert = rpr.find(W + "vertAlign")
    if vert is not None:
        values["vert"] = vert.get(W + "val")
    style = rpr.find(W + "rStyle")
    if style is not None:
        values["rstyle"] = style.get(W + "val")
    return values


class DocxModel:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.raw = path.read_bytes()
        try:
            self.archive = zipfile.ZipFile(path)
        except zipfile.BadZipFile as exc:
            raise ValueError(f"Arquivo não é um .docx válido: {path}") from exc
        names = set(self.archive.namelist())
        if "word/document.xml" not in names:
            raise ValueError(f"Arquivo sem word/document.xml: {path}")
        self.names = names
        self.document = self._xml("word/document.xml")
        self.theme_fonts = self._theme_fonts()
        self.styles: dict[str, dict[str, Any]] = {}
        self.default_para_style: str | None = None
        self.default_ppr: dict[str, Any] = {}
        self.default_rpr: dict[str, Any] = {}
        self._load_styles()

    def _xml(self, name: str) -> ET.Element:
        try:
            return ET.fromstring(self.archive.read(name))
        except ET.ParseError as exc:
            raise ValueError(f"XML inválido em {name}") from exc

    def _theme_fonts(self) -> dict[str, str]:
        fonts: dict[str, str] = {}
        for name in self.names:
            if name.startswith("word/theme/") and name.endswith(".xml"):
                theme = self._xml(name)
                for kind in ("major", "minor"):
                    latin = theme.find(f".//{{{A_NS}}}{kind}Font/{{{A_NS}}}latin")
                    if latin is not None and latin.get("typeface"):
                        fonts[kind] = latin.get("typeface", "")
        return fonts

    def _load_styles(self) -> None:
        if "word/styles.xml" not in self.names:
            return
        root = self._xml("word/styles.xml")
        defaults = root.find(W + "docDefaults")
        if defaults is not None:
            self.default_ppr = _ppr_values(defaults.find(f"{W}pPrDefault/{W}pPr"))
            self.default_rpr = _rpr_values(defaults.find(f"{W}rPrDefault/{W}rPr"), self.theme_fonts)
        for style in root.findall(W + "style"):
            style_id = style.get(W + "styleId")
            if not style_id:
                continue
            name = style.find(W + "name")
            based = style.find(W + "basedOn")
            self.styles[style_id] = {
                "type": style.get(W + "type"),
                "name": (name.get(W + "val") if name is not None else style_id) or style_id,
                "based": based.get(W + "val") if based is not None else None,
                "ppr": _ppr_values(style.find(W + "pPr")),
                "rpr": _rpr_values(style.find(W + "rPr"), self.theme_fonts),
            }
            if style.get(W + "type") == "paragraph" and style.get(W + "default") == "1":
                self.default_para_style = style_id

    def style_chain(self, style_id: str | None) -> list[dict[str, Any]]:
        chain: list[dict[str, Any]] = []
        seen: set[str] = set()
        current = style_id
        while current and current in self.styles and current not in seen:
            seen.add(current)
            chain.append(self.styles[current])
            current = self.styles[current]["based"]
        return list(reversed(chain))

    def style_name(self, style_id: str | None) -> str:
        if style_id and style_id in self.styles:
            return str(self.styles[style_id]["name"])
        return style_id or ""

    def paragraph_props(self, paragraph: ET.Element) -> tuple[str | None, dict[str, Any], dict[str, Any]]:
        ppr = paragraph.find(W + "pPr")
        style_el = ppr.find(W + "pStyle") if ppr is not None else None
        style_id = style_el.get(W + "val") if style_el is not None else self.default_para_style
        props = dict(self.default_ppr)
        rprops = dict(self.default_rpr)
        for style in self.style_chain(style_id):
            props.update(style["ppr"])
            rprops.update(style["rpr"])
        props.update(_ppr_values(ppr))
        return style_id, props, rprops

    def run_props(self, run: ET.Element, base: dict[str, Any]) -> dict[str, Any]:
        props = dict(base)
        rpr = run.find(W + "rPr")
        direct = _rpr_values(rpr, self.theme_fonts)
        if direct.get("rstyle"):
            for style in self.style_chain(direct["rstyle"]):
                props.update(style["rpr"])
        props.update(direct)
        return props

    def paragraph_record(self, paragraph: ET.Element) -> dict[str, Any]:
        style_id, props, base_rpr = self.paragraph_props(paragraph)
        runs = []
        footnote_refs = []
        for run in paragraph.iter(W + "r"):
            if run.find(W + "footnoteReference") is not None:
                footnote_refs.append(run.find(W + "footnoteReference").get(W + "id"))
                continue
            text = "".join(
                (node.text or "") if node.tag == W + "t" else ("\t" if node.tag == W + "tab" else "")
                for node in run
                if node.tag in {W + "t", W + "tab"}
            )
            if not text:
                continue
            rp = self.run_props(run, base_rpr)
            runs.append(
                {
                    "text": text,
                    "font": rp.get("font"),
                    "size": rp.get("size"),
                    "bold": bool(rp.get("bold")),
                    "italic": bool(rp.get("italic")),
                    "underline": bool(rp.get("underline")),
                    "caps": bool(rp.get("caps")),
                    "color": rp.get("color"),
                }
            )
        text = "".join(run["text"] for run in runs)
        page_break = any(
            br.get(W + "type") == "page" for br in paragraph.iter(W + "br")
        ) or (paragraph.find(f"{W}pPr/{W}pageBreakBefore") is not None)
        return {
            "style_id": style_id,
            "style_name": self.style_name(style_id),
            "props": props,
            "base_rpr": base_rpr,
            "runs": runs,
            "text": text,
            "footnote_refs": footnote_refs,
            "page_break": page_break,
            "has_sect": paragraph.find(f"{W}pPr/{W}sectPr") is not None,
        }

    def body_paragraphs(self) -> list[dict[str, Any]]:
        body = self.document.find(W + "body")
        if body is None:
            return []
        records = []
        for element in body.iter(W + "p"):
            records.append(self.paragraph_record(element))
        return records

    def footnotes(self) -> list[dict[str, Any]]:
        if "word/footnotes.xml" not in self.names:
            return []
        root = self._xml("word/footnotes.xml")
        items = []
        for note in root.findall(W + "footnote"):
            if note.get(W + "type") in {"separator", "continuationSeparator", "continuationNotice"}:
                continue
            paragraphs = [self.paragraph_record(p) for p in note.findall(W + "p")]
            items.append(
                {
                    "id": note.get(W + "id"),
                    "paragraphs": paragraphs,
                    "text": " ".join(p["text"] for p in paragraphs).strip(),
                }
            )
        return items

    def sections(self) -> list[dict[str, Any]]:
        result = []
        for sect in self.document.iter(W + "sectPr"):
            size = sect.find(W + "pgSz")
            margins = sect.find(W + "pgMar")
            result.append(
                {
                    "width": _int(size.get(W + "w")) if size is not None else None,
                    "height": _int(size.get(W + "h")) if size is not None else None,
                    "orient": size.get(W + "orient") if size is not None else None,
                    "top": _int(margins.get(W + "top")) if margins is not None else None,
                    "bottom": _int(margins.get(W + "bottom")) if margins is not None else None,
                    "left": _int(margins.get(W + "left")) if margins is not None else None,
                    "right": _int(margins.get(W + "right")) if margins is not None else None,
                    "mirror": False,
                }
            )
        settings = self._xml("word/settings.xml") if "word/settings.xml" in self.names else None
        if settings is not None and settings.find(W + "mirrorMargins") is not None:
            for item in result:
                item["mirror"] = True
        return result

    def header_has_page_field(self) -> bool:
        for name in self.names:
            if re.match(r"word/(header|footer)\d*\.xml$", name):
                data = self.archive.read(name).decode("utf-8", errors="replace")
                if re.search(r"(instrText[^>]*>\s*PAGE\b|w:instr=\"\s*PAGE\b)", data):
                    return True
        return False

    def review_marks(self) -> dict[str, int]:
        data = self.archive.read("word/document.xml").decode("utf-8", errors="replace")
        return {
            "insercoes": len(re.findall(r"<w:ins\b", data)),
            "exclusoes": len(re.findall(r"<w:del\b", data)),
            "comentarios": len(re.findall(r"<w:commentRangeStart\b", data)),
        }

    def app_pages(self) -> int | None:
        if "docProps/app.xml" not in self.names:
            return None
        match = re.search(rb"<Pages>(\d+)</Pages>", self.archive.read("docProps/app.xml"))
        return int(match.group(1)) if match else None


# ---------------------------------------------------------------------------
# Classificação dos parágrafos


def dominant(runs: list[dict[str, Any]], key: str) -> Any:
    weights: dict[Any, int] = {}
    for run in runs:
        if not run["text"].strip():
            continue
        weights[run[key]] = weights.get(run[key], 0) + len(run["text"])
    if not weights:
        return None
    return max(weights.items(), key=lambda item: item[1])[0]


def heading_level(record: dict[str, Any]) -> int | None:
    outline = record["props"].get("outline")
    if outline is not None and 0 <= outline <= 8:
        return outline + 1
    name = (record["style_name"] or "").lower()
    match = re.search(r"(?:heading|t[íi]tulo)\s*(\d)", name)
    if match:
        return int(match.group(1))
    return None


QUOTE_STYLE_RE = re.compile(r"(quote|citac|\bcita\b|cita[cç]|citation)")


def is_quote_style(record: dict[str, Any]) -> bool:
    names = " ".join(fold(value) for value in (record.get("style_name") or "", record.get("style_id") or "") if value)
    return bool(QUOTE_STYLE_RE.search(names))


def classify(model: DocxModel, profile: dict[str, Any]) -> list[dict[str, Any]]:
    params = profile["parametros"]
    unnumbered = set(params.get("titulos_sem_indicativo", []))
    records = model.body_paragraphs()
    body_size = params.get("tamanho_corpo_meio_pontos") or 24
    zone = "front"
    seen_title = False
    output = []
    for index, record in enumerate(records, start=1):
        text = record["text"].strip()
        record["index"] = index
        size = dominant(record["runs"], "size") or record["base_rpr"].get("size")
        bold = dominant(record["runs"], "bold")
        left = record["props"].get("ind_left") or 0
        level = heading_level(record)
        key = unnumbered_title_key(text) if text else ""
        numbered = NUMBERED_RE.match(text) if text else None
        role = "empty"
        if not text:
            role = "empty"
        elif zone == "summary" and level is None and re.search(r"(\.{3,}|\D)\s*\d{1,4}$", text):
            role = "summary_entry"
        elif key in unnumbered and len(text) < 120:
            role = "unnumbered_title"
            zone = {"RESUMO": "abstract", "RESUMEN": "abstract", "ABSTRACT": "abstract", "REFERENCIAS": "references", "SUMARIO": "summary"}.get(key, "other")
        elif numbered and len(text) < 220 and (level is not None or (bold and zone != "summary")):
            role = "heading"
            zone = "text"
        elif level is not None and len(text) < 220:
            if not seen_title and zone == "front":
                role = "title"
                seen_title = True
            else:
                role = "heading"
                zone = "text" if zone not in {"references"} else zone
        elif zone == "front" and not seen_title:
            role = "title"
            seen_title = True
        elif zone == "front":
            role = "front"
        elif zone == "abstract":
            role = "keywords" if re.match(r"^(palavras chave|palavra chave|keywords|key words|palabras clave)\b", fold(text)) else "abstract"
        elif zone == "references":
            role = "reference"
        elif zone == "summary":
            role = "summary_entry"
        elif zone == "other":
            role = "appendix"
        elif is_quote_style(record) or (left >= 1134 and (size is None or size < body_size or left >= 1700)):
            role = "long_quote"
        else:
            role = "body"
        record["role"] = role
        record["zone"] = zone
        record["dominant_size"] = size
        record["dominant_font"] = dominant(record["runs"], "font") or record["base_rpr"].get("font")
        output.append(record)
    return output


# ---------------------------------------------------------------------------
# Citações e referências


PAREN_RE = re.compile(r"\(([^()]*\d{4}[^()]*|[^()]*\[\d{3}-\??\][^()]*|[^()]*s\. d\.[^()]*)\)")
NARRATIVE_RE = re.compile(r"\((\d{4}[a-z]?(?:\s*,\s*\d{4}[a-z]?)*)((?:\s*,\s*[^()]*?)?)\)")
YEAR_TOKEN_RE = re.compile(r"^\s*(\d{4}[a-z]?|\[\d{4}\??\]|\[\d{3}-\??\]|\[20--\?\]|s\. d\.)\s*$")
LOCATOR_RE = re.compile(r"\b(p\.|f\.|local\.|cap\.|art\.|slide|v\.|t\.|min|n\.º|§|inc\.|item)", re.I)


def is_sigla(name: str) -> bool:
    compact = name.replace(".", "").replace("-", "")
    return bool(re.fullmatch(r"[A-ZÀ-Ý0-9&]{2,8}", compact))


def smart_title(name: str) -> str:
    words = []
    for word in name.split():
        lowered = word.lower()
        words.append(lowered if lowered in NAME_PARTICLES else word[:1] + word[1:].lower())
    return " ".join(words)


def is_all_caps(name: str) -> bool:
    letters = [char for char in name if char.isalpha()]
    return len(letters) >= 2 and all(char.isupper() for char in letters)


def parse_parenthetical(content: str) -> list[dict[str, Any]]:
    """Divide o conteúdo de um parêntese em chamadas autor-data."""
    calls: list[dict[str, Any]] = []
    pending_authors: list[str] = []
    for segment in [part.strip() for part in content.split(";")]:
        if not segment:
            continue
        pieces = re.split(r"\s+apud\s+", segment)
        if len(pieces) > 1:
            original, consulted = pieces[0], pieces[-1]
            original_call = _segment_call(pending_authors, original)
            pending_authors = []
            consulted_call = _segment_call([], consulted)
            if original_call:
                original_call["apud_role"] = "original"
                calls.append(original_call)
            if consulted_call:
                consulted_call["apud_role"] = "consultada"
                calls.append(consulted_call)
            continue
        call = _segment_call(pending_authors, segment)
        if call is None:
            pending_authors.append(segment)
            continue
        pending_authors = []
        calls.append(call)
    return calls


def _segment_call(pending: list[str], segment: str) -> dict[str, Any] | None:
    parts = [part.strip() for part in segment.split(",")]
    year_positions = [i for i, part in enumerate(parts) if YEAR_TOKEN_RE.match(part)]
    if not year_positions or year_positions[0] == 0:
        if parts and YEAR_TOKEN_RE.match(parts[0]) and pending:
            year_positions = [0]
        else:
            return None
    first = year_positions[0]
    author = ", ".join(parts[:first]).strip()
    years = []
    cursor = first
    while cursor < len(parts) and YEAR_TOKEN_RE.match(parts[cursor]):
        years.append(parts[cursor].strip())
        cursor += 1
    locator = ", ".join(parts[cursor:]).strip()
    authors = [name.strip() for name in pending + ([author] if author else []) if name.strip()]
    if not authors:
        return None
    return {"authors": authors, "years": years, "locator": locator, "form": "parenthetical"}


def narrative_authors(prefix: str) -> list[str] | None:
    tail = prefix[-160:]
    tail = re.sub(r"\s+", " ", tail)
    name = r"[A-ZÀ-ÝŠŽČĆĐŁŢȘ][\w'’\-À-ÿ]*"
    connector = r"(?:\s+(?:de|da|do|dos|das|del|della|di|van|von|der|den|la|le|du))"
    person = rf"{name}(?:{connector}?\s+{name})*"
    pattern = re.compile(rf"({person}(?:(?:\s*,\s*|\s+e\s+|\s+and\s+|\s+&\s+){person})*)(\s+et\s+al\.)?\s*$")
    match = pattern.search(tail)
    if not match:
        return None
    group = match.group(1)
    authors = [item.strip() for item in re.split(r"\s*,\s*|\s+e\s+|\s+and\s+|\s+&\s+", group) if item.strip()]
    if match.group(2):
        authors[-1] = authors[-1] + " et al."
    return authors


def extract_citations(text: str) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []
    occupied: list[tuple[int, int]] = []
    for match in NARRATIVE_RE.finditer(text):
        authors = narrative_authors(text[: match.start()])
        if not authors:
            continue
        inner = match.group(1)
        years = [item.strip() for item in inner.split(",")]
        locator = match.group(2).strip().lstrip(",").strip()
        apud = re.search(r"apud\s+(.+)$", locator)
        call = {
            "authors": authors,
            "years": years,
            "locator": locator,
            "form": "narrative",
            "span": [match.start(), match.end()],
            "raw": excerpt(text[max(0, match.start() - 60) : match.end()], 200),
        }
        if apud:
            call["locator"] = locator[: apud.start()].strip().rstrip(",")
            call["apud_role"] = "original"
            calls.append(call)
            for nested in parse_parenthetical(apud.group(1)):
                nested.update({"form": "narrative", "apud_role": "consultada", "span": call["span"], "raw": call["raw"]})
                calls.append(nested)
        else:
            calls.append(call)
        occupied.append((match.start(), match.end()))
    for match in PAREN_RE.finditer(text):
        if any(start <= match.start() < end for start, end in occupied):
            continue
        content = match.group(1)
        parsed = parse_parenthetical(content)
        if not parsed:
            continue
        for call in parsed:
            call["span"] = [match.start(), match.end()]
            call["raw"] = excerpt(match.group(0), 200)
            call["group_size"] = len(parsed)
        if len(parsed) > 1:
            for call in parsed:
                call["group"] = [fold(re.sub(r"\s+et\s+al\.?$", "", c["authors"][0])) for c in parsed if c.get("apud_role") != "original"]
        calls.extend(parsed)
    return calls


def citation_key_candidates(author: str) -> list[str]:
    clean = re.sub(r"\s+et\s+al\.?$", "", author.strip())
    clean = re.sub(r"^[A-Z]\.\s+", "", clean)
    clean = re.sub(r",\s*[A-ZÀ-Ý][\w.]*$", "", clean)
    words = clean.split()
    candidates = []
    for start in range(len(words)):
        candidate = fold(" ".join(words[start:]))
        if candidate and candidate not in candidates and candidate not in NAME_PARTICLES:
            candidates.append(candidate)
    return candidates


def parse_reference(text: str) -> dict[str, Any]:
    head = re.sub(r"\s+", " ", text.strip())
    authors: list[str] = []
    person = False
    entry_by_title = False
    person_match = re.match(r"^([^.,;:()]+),\s", head)
    entity_match = re.match(r"^((?:[^\s.,;:()]+\s*)+?)(?:\s*\([^)]*\))?\.\s", head)
    if person_match and is_all_caps(person_match.group(1)):
        person = True
        authors.append(person_match.group(1).strip())
        window = re.split(r"\bet al\.|\.\s(?=[A-ZÀ-Ý]?[a-zà-ÿ])", head, maxsplit=1)[0]
        for other in re.findall(r";\s*([^.,;:()]+),", window):
            if is_all_caps(other):
                authors.append(other.strip())
    elif entity_match and is_all_caps(entity_match.group(1)):
        authors.append(entity_match.group(1).strip())
    else:
        caps = re.match(r"^((?:[A-ZÀ-ÝŠŽČĆĐŁŢȘ'’\-]{1,}\s+)*[A-ZÀ-ÝŠŽČĆĐŁŢȘ'’\-]{2,})(?=[\s:,])", head)
        if caps:
            entry_by_title = True
            authors.append(caps.group(1).strip())
        else:
            authors.append(re.split(r"[.,:]", head, maxsplit=1)[0].strip())
    bibliographic = re.split(r"\b(?:DOI:|Disponível em:)", head)[0]
    years = re.findall(r"(?<![\d/.-])((?:1[5-9]|20)\d{2}[a-z]?)(?!\d)", bibliographic)
    year = years[-1] if years else None
    return {
        "authors": authors,
        "first_author_key": fold(authors[0]) if authors else "",
        "person": person,
        "year": year,
        "entry_by_title": entry_by_title,
    }


def natural_key(text: str) -> list[Any]:
    return [(0, int(token), "") if token.isdigit() else (1, 0, token) for token in re.findall(r"\d+|\D+", text)]


# ---------------------------------------------------------------------------
# Conferência


class Findings:
    def __init__(self, profile: dict[str, Any]) -> None:
        self.profile = profile
        self.items: list[dict[str, Any]] = []
        self.counter = 0

    def enabled(self, rule_id: str) -> bool:
        return rule_id in self.profile["regras"]

    def add(
        self,
        rule_id: str,
        message: str,
        *,
        location: dict[str, Any] | None = None,
        expected: Any = None,
        observed: Any = None,
        link: str | None = None,
    ) -> None:
        rule = self.profile["regras"].get(rule_id)
        if rule is None:
            return
        self.counter += 1
        source = {"documento": rule["fonte"]["documento"], "item": rule["fonte"]["item"]}
        if rule.get("norma"):
            source["norma"] = dict(rule["norma"])
        source["texto"] = rule["texto"]
        indicio = rule.get("deteccao") == "indicio"
        item = {
            "id": f"abnt-{self.counter:03d}",
            "regra": rule_id,
            "severidade": "alerta" if indicio else rule["severidade"],
            "fonte": source,
            "mensagem": message,
            "local": location or {},
            "esperado": expected,
            "observado": observed,
        }
        if indicio:
            item["indicio"] = True
            item["severidade_da_regra"] = rule["severidade"]
        if link:
            item["vinculo"] = link
        self.items.append(item)


def location_of(record: dict[str, Any], section: str | None, part: str = "document") -> dict[str, Any]:
    return {
        "parte": part,
        "paragrafo": record.get("index"),
        "secao": section,
        "estilo": record.get("style_name"),
        "trecho": excerpt(record.get("text", "")),
    }


def cm(twips: int | None) -> float | None:
    return None if twips is None else round(twips / 566.93, 2)


def line_label(value: int | None, rule: str | None) -> str:
    if value is None:
        return "não definido"
    if rule in {"exact", "atLeast"}:
        return f"{rule} {value / 20:.1f} pt"
    return f"{value / 240:.2f} linhas"


def is_single(props: dict[str, Any]) -> bool:
    line = props.get("line")
    rule = props.get("line_rule") or "auto"
    if line is None:
        return True
    if rule == "auto":
        return line <= 276
    return line <= 300


def line_matches(props: dict[str, Any], expected: int, size_half: int | None) -> bool:
    """Entrelinha múltipla igual à esperada, ou exata/pelo menos equivalente ao múltiplo do tamanho da letra."""
    line = props.get("line")
    rule = props.get("line_rule") or "auto"
    if line is None:
        return expected <= 252
    if rule == "auto":
        return abs(line - expected) <= 12
    equivalent = expected * (size_half or 24) / 24
    return abs(line - equivalent) <= 20


HIGHLIGHT_LABELS = ("negrito", "itálico", "maiúsculas", "sublinhado")
ALINEA_RE = re.compile(r"^([a-z]{1,2})\)\s+(\S.*)$")
SUBALINEA_RE = re.compile(r"^[–—-]\s+\S")
SINGULAR_TITLE = {"APENDICES": "APENDICE", "ANEXOS": "ANEXO", "AGRADECIMENTO": "AGRADECIMENTOS"}
HIGHLIGHT_FLAGS = {"negrito": 0, "italico": 1, "maiusculas": 2, "sublinhado": 3}


def expected_highlight(kinds: Iterable[str]) -> tuple[bool, bool, bool, bool]:
    flags = [False, False, False, False]
    for kind in kinds:
        flags[HIGHLIGHT_FLAGS[kind]] = True
    return tuple(flags)  # type: ignore[return-value]
ABSTRACT_KEYS = ("RESUMO", "ABSTRACT", "RESUMEN")
FIRST_PERSON_RE = {
    "RESUMO": re.compile(r"\b(nós|nosso|nossa|nossos|nossas|eu|meu|minha|meus|minhas)\b", re.I),
    "RESUMEN": re.compile(r"\b(nosotros|nuestro|nuestra|nuestros|nuestras|yo|mi|mis)\b", re.I),
    "ABSTRACT": re.compile(r"\b(?:[Ww]e|[Oo]ur|[Oo]urs|[Uu]s|[Mm]y|I)\b"),
}
KEYWORDS_HEAD_RE = re.compile(r"^\s*(palavras[\s-]chave|keywords|key\s+words|palabras\s+clave)\s*(:)?", re.I)


def highlight_of(record: dict[str, Any], title_text: str | None = None) -> tuple[bool, bool, bool, bool]:
    runs = record["runs"]
    text = title_text if title_text is not None else record["text"]
    return (
        bool(dominant(runs, "bold")),
        bool(dominant(runs, "italic")),
        is_all_caps(text) or bool(dominant(runs, "caps")),
        bool(dominant(runs, "underline")),
    )


def highlight_labels(highlight: tuple[bool, ...]) -> list[str]:
    return [label for label, flag in zip(HIGHLIGHT_LABELS, highlight) if flag] or ["sem destaque"]


def alinea_letters(total: int) -> list[str]:
    alphabet = "abcdefghijklmnopqrstuvwxyz"
    return [alphabet[i] if i < 26 else alphabet[i - 26] * 2 for i in range(total)]


def run_check(model: DocxModel, profile: dict[str, Any]) -> dict[str, Any]:
    params = profile["parametros"]
    findings = Findings(profile)
    tolerance = int(params.get("tolerancia_twips") or 57)
    not_checked: list[str] = []

    # Página e margens.
    width, height = params.get("pagina_twips") or [11906, 16838]
    margins = params.get("margens_twips") or {}
    for number, section in enumerate(model.sections(), start=1):
        loc = {"parte": "document", "secao_documento": number}
        if section["width"] is None or abs(section["width"] - width) > tolerance or section["height"] is None or abs(section["height"] - height) > tolerance:
            findings.add("pagina_a4", "Tamanho de página diferente de A4.", location=loc, expected=[cm(width), cm(height)], observed=[cm(section["width"]), cm(section["height"])])
        for side in ("top", "left", "bottom", "right"):
            observed = section.get(side)
            target = margins.get(side)
            if target is None:
                continue
            if observed is None or abs(observed - target) > tolerance:
                findings.add("margens", f"Margem {side} fora do perfil.", location=loc, expected=f"{cm(target)} cm", observed=f"{cm(observed)} cm")
        if section["mirror"]:
            not_checked.append("Margens espelhadas (anverso e verso).")

    records = classify(model, profile)
    body_size = int(params.get("tamanho_corpo_meio_pontos") or 24)
    expected_font = params.get("fonte_corpo")
    body_line = int(params.get("entrelinha_corpo") or 240)
    body_line_label = f"{body_line / 240:.2f} linhas"
    body_alignment = params.get("alinhamento_corpo")
    free_alignment = set(params.get("titulos_sem_indicativo_alinhamento_nao_conferido") or [])
    section_name: str | None = None
    sections_seen: list[dict[str, Any]] = []
    reference_records: list[dict[str, Any]] = []
    quote_records: list[dict[str, Any]] = []
    abstract_blocks: dict[str, dict[str, Any]] = {}
    current_abstract: str | None = None
    headings: list[dict[str, Any]] = []

    for record in records:
        role = record["role"]
        text = record["text"]
        if role in {"heading", "unnumbered_title", "title"}:
            section_name = excerpt(text, 80)
        record["section"] = section_name
        for run in record["runs"]:
            color = (run.get("color") or "auto").lower()
            if run["text"].strip() and color not in {"auto", "000000", "windowtext"}:
                findings.add("cor_texto_preta", "Trecho com cor diferente de preto.", location=location_of(record, section_name), expected="preto", observed=run.get("color"))
                break
        if role == "unnumbered_title":
            key = unnumbered_title_key(text)
            sections_seen.append({"key": key, "record": record})
            if key not in free_alignment and record["props"].get("jc") not in {"center"}:
                findings.add("titulos_sem_indicativo_centralizados", "Título sem indicativo numérico não centralizado.", location=location_of(record, section_name), expected="center", observed=record["props"].get("jc") or "left")
            if key in ABSTRACT_KEYS:
                current_abstract = key
                abstract_blocks.setdefault(key, {"title": record, "paragraphs": [], "keywords": None})
            else:
                current_abstract = None
            continue
        if role == "heading":
            headings.append(record)
            current_abstract = None
            continue
        if role in {"abstract", "keywords"} and current_abstract:
            if role == "keywords":
                abstract_blocks[current_abstract]["keywords"] = record
            else:
                abstract_blocks[current_abstract]["paragraphs"].append(record)
            if not line_matches(record["props"], body_line, record["dominant_size"] or body_size):
                findings.add("entrelinha_texto", "Resumo ou palavras-chave com entrelinha diferente da do texto.", location=location_of(record, section_name), expected=body_line_label, observed=line_label(record["props"].get("line"), record["props"].get("line_rule")))
            if role == "abstract" and body_alignment and record["props"].get("jc") != body_alignment:
                findings.add("alinhamento_justificado", "Resumo sem alinhamento justificado.", location=location_of(record, section_name), expected="justificado", observed=record["props"].get("jc") or "left")
            continue
        if role == "reference":
            reference_records.append(record)
            continue
        if role == "long_quote":
            quote_records.append(record)
            continue
        if role != "body":
            continue
        if body_alignment and record["props"].get("jc") != body_alignment:
            findings.add("alinhamento_justificado", "Parágrafo do corpo sem alinhamento justificado.", location=location_of(record, section_name), expected="justificado", observed=record["props"].get("jc") or "left")
        size = record["dominant_size"]
        if size is not None and size != body_size:
            findings.add("tamanho_texto_12", "Parágrafo do corpo fora do tamanho do perfil.", location=location_of(record, section_name), expected=f"{body_size / 2:g} pt", observed=f"{size / 2:g} pt")
        if expected_font and record["dominant_font"] and fold(record["dominant_font"]) != fold(expected_font):
            findings.add("fonte_arial", "Parágrafo do corpo em fonte diferente da exigida.", location=location_of(record, section_name), expected=expected_font, observed=record["dominant_font"])
        if not line_matches(record["props"], body_line, size or body_size):
            findings.add("entrelinha_texto", "Entrelinha do corpo diferente da do perfil.", location=location_of(record, section_name), expected=body_line_label, observed=line_label(record["props"].get("line"), record["props"].get("line_rule")))
        first = params.get("recuo_primeira_linha_twips")
        if first is not None:
            observed = record["props"].get("ind_first") or 0
            if abs(observed - int(first)) > tolerance:
                findings.add("recuo_paragrafo", "Recuo de primeira linha diferente do perfil.", location=location_of(record, section_name), expected=f"{cm(int(first))} cm", observed=f"{cm(observed)} cm")
        for quoted in re.finditer(r"[“\"]([^”\"]{20,})[”\"]", text):
            chars_per_line = estimate_chars_per_line(model, record, size or body_size)
            lines = len(quoted.group(1)) / chars_per_line
            if lines > 3:
                findings.add("citacao_curta_extensao", "Citação entre aspas possivelmente com mais de três linhas.", location=location_of(record, section_name), expected="até 3 linhas", observed=f"cerca de {lines:.1f} linhas estimadas")
            if re.search(r"(?<!\[)(\.\.\.|…)(?!\])", quoted.group(1)):
                findings.add("supressao_colchetes", "Reticências sem colchetes dentro de citação direta.", location=location_of(record, section_name), expected="[...]", observed=excerpt(quoted.group(0), 80))

    # Citações longas.
    quote_indents = set()
    target = params.get("recuo_citacao_longa_twips")
    for record in quote_records:
        quote_section = record.get("section")
        left = record["props"].get("ind_left") or 0
        if left <= 0:
            findings.add("citacao_longa_recuo", "Citação longa sem recuo em relação à margem esquerda.", location=location_of(record, quote_section), expected="recuo padronizado", observed="0 cm")
        else:
            quote_indents.add(left)
            if target is not None and abs(left - int(target)) > tolerance:
                findings.add("citacao_longa_recuo_4cm", "Recuo da citação longa diferente de 4 cm.", location=location_of(record, quote_section), expected=f"{cm(int(target))} cm", observed=f"{cm(left)} cm")
        size = record["dominant_size"]
        wanted = params.get("tamanho_citacao_longa_meio_pontos")
        if wanted and size is not None and size != wanted:
            findings.add("citacao_longa_fonte", "Tamanho da citação longa diferente do perfil.", location=location_of(record, quote_section), expected=f"{wanted / 2:g} pt", observed=f"{size / 2:g} pt")
        if expected_font and record["dominant_font"] and fold(record["dominant_font"]) != fold(expected_font):
            findings.add("citacao_longa_fonte", "Citação longa em fonte diferente da exigida.", location=location_of(record, quote_section), expected=expected_font, observed=record["dominant_font"])
        if not is_single(record["props"]):
            findings.add("citacao_longa_espaco_simples", "Citação longa sem espaço simples.", location=location_of(record, quote_section), expected="simples", observed=line_label(record["props"].get("line"), record["props"].get("line_rule")))
        stripped = record["text"].strip()
        if stripped[:1] in {"“", '"'} and re.search(r"[”\"]\s*(\([^()]*\))?\.?$", stripped):
            findings.add("citacao_longa_sem_aspas", "Citação longa aberta e fechada por aspas.", location=location_of(record, quote_section), expected="sem aspas", observed=excerpt(stripped, 60))
        if re.search(r"(?<!\[)(\.\.\.|…)(?!\])", stripped):
            findings.add("supressao_colchetes", "Reticências sem colchetes em citação longa.", location=location_of(record, quote_section), expected="[...]")
    if len(quote_indents) > 1:
        findings.add("citacao_longa_recuo", "Citações longas com recuos diferentes entre si.", location={"parte": "document"}, expected="recuo padronizado", observed=sorted(cm(value) for value in quote_indents))
    small_sizes = {record["dominant_size"] for record in quote_records if record["dominant_size"]}

    # Notas de rodapé.
    notes = model.footnotes()
    note_sizes = set()
    for note in notes:
        for paragraph in note["paragraphs"]:
            if not paragraph["text"].strip():
                continue
            loc = {"parte": "footnotes", "nota": note["id"], "trecho": excerpt(note["text"])}
            size = dominant(paragraph["runs"], "size") or paragraph["base_rpr"].get("size")
            if size is not None:
                note_sizes.add(size)
            if size is not None and size >= body_size:
                findings.add("notas_fonte_menor", "Nota de rodapé sem fonte menor.", location=loc, expected=f"menor que {body_size / 2:g} pt", observed=f"{size / 2:g} pt")
            note_size = params.get("tamanho_notas_meio_pontos")
            if note_size and size is not None and size != note_size:
                findings.add("notas_tamanho", "Nota de rodapé fora do tamanho do perfil.", location=loc, expected=f"{note_size / 2:g} pt", observed=f"{size / 2:g} pt")
            if not is_single(paragraph["props"]):
                findings.add("notas_espaco_simples", "Nota de rodapé sem espaço simples.", location=loc, expected="simples", observed=line_label(paragraph["props"].get("line"), paragraph["props"].get("line_rule")))
        if extract_citations(note["text"]) or re.search(r"\b[A-ZÀ-Ý]{3,},\s+[A-ZÀ-Ý][^.]*\.\s.*\d{4}", note["text"]):
            findings.add("notas_explicativas", "Nota com chamada ou referência; conferir se é nota de referência.", location={"parte": "footnotes", "nota": note["id"], "trecho": excerpt(note["text"])})
    if small_sizes | note_sizes and len(small_sizes | note_sizes) > 1:
        findings.add("tamanho_menor_uniforme", "Citações longas e notas em tamanhos menores diferentes entre si.", location={"parte": "document"}, expected="tamanho menor e uniforme", observed=sorted(size / 2 for size in small_sizes | note_sizes))

    # Seções e alíneas.
    check_headings(findings, records, headings, sections_seen, params, tolerance, not_checked)
    check_alineas(findings, records)

    # Estrutura: elementos obrigatórios e ordem.
    check_structure(findings, records, headings, sections_seen, params)

    # Resumo e palavras-chave.
    check_abstracts(findings, abstract_blocks, params)

    # Referências.
    references = check_references(findings, reference_records, tolerance)
    check_blank_lines(findings, records)
    # Citações no corpo, citações longas e notas.
    cite_sources = [r for r in records if r["role"] in {"body", "long_quote"}]
    citation_report = check_citations(findings, cite_sources, notes, references)

    if not model.header_has_page_field():
        findings.add("paginacao", "Cabeçalho ou rodapé sem campo de paginação.", location={"parte": "header"}, expected="número de página no canto superior direito", observed="ausente")
    elif findings.enabled("paginacao"):
        not_checked.append("Posição do número de página no canto superior direito (Diretrizes ENFAM de dissertação v1.7, 3.7, b).")

    pages = estimate_pages(model, records, notes, params)
    if params.get("paginas_min") or params.get("paginas_max"):
        low, high = params.get("paginas_min"), params.get("paginas_max")
        observed_pages = pages["paginas_word"] or pages["estimativa"]
        if (low and observed_pages < low) or (high and observed_pages > high):
            findings.add("paginas_limite", "Número de páginas possivelmente fora do limite.", location={"parte": "document"}, expected=f"{low} a {high}", observed=pages)

    not_checked.extend(params.get("nao_conferidos") or [])
    not_checked.append("Renderização visual, quebras de página, viúvas e órfãs.")
    return {
        "findings": findings.items,
        "references": references,
        "citations": citation_report,
        "abstracts": {key: {"palavras": block.get("words"), "paragrafos": len(block["paragraphs"]), "palavras_chave": block["keywords"]["text"] if block["keywords"] else None} for key, block in abstract_blocks.items()},
        "pages": pages,
        "review_marks": model.review_marks(),
        "not_checked": not_checked,
        "roles": [{"paragrafo": r["index"], "papel": r["role"], "estilo": r["style_name"], "trecho": excerpt(r["text"], 80)} for r in records if r["text"].strip()],
    }


def check_headings(
    findings: Findings,
    records: list[dict[str, Any]],
    headings: list[dict[str, Any]],
    sections_seen: list[dict[str, Any]],
    params: dict[str, Any],
    tolerance: int,
    not_checked: list[str],
) -> None:
    previous: list[int] | None = []
    first_numbered = True
    seen_numbered = False
    by_level: dict[int, dict[tuple[bool, ...], list[dict[str, Any]]]] = {}
    depth = params.get("profundidade_maxima_secoes")
    for record in headings:
        text = record["text"].strip()
        match = NUMBERED_RE.match(text)
        section = excerpt(text, 80)
        location = location_of(record, section)
        if not match:
            if record["props"].get("numbered_list"):
                not_checked.append(f"Indicativo gerado pela numeração automática do Word no parágrafo {record['index']}.")
                seen_numbered = True
                first_numbered = False
                previous = None
            elif seen_numbered and record.get("zone") == "text":
                findings.add("numeracao_progressiva", "Título de seção sem indicativo numérico.", location=location, expected="indicativo numérico ou título sem indicativo previsto em 4.1, h", observed=excerpt(text, 60))
            continue
        seen_numbered = True
        indicator, sign, spacing, title_text = match.group(1), match.group(2), match.group(3), match.group(4)
        numbers = [int(part) for part in indicator.split(".")]
        if sign and sign.strip():
            findings.add("indicativo_sem_sinal", "Sinal entre o indicativo e o título da seção.", location=location, expected=f"{indicator} {excerpt(title_text, 40)}", observed=excerpt(text, 50))
        if spacing != " ":
            findings.add("titulo_apos_indicativo", "Indicativo e título separados por mais de um espaço ou por tabulação.", location=location, expected="um espaço", observed=repr(spacing))
        if record["props"].get("jc") in {"center", "right", "end", "distribute"} or (record["props"].get("ind_left") or 0) > tolerance:
            findings.add("titulo_apos_indicativo", "Título de seção não alinhado à margem esquerda.", location=location, expected="alinhado à esquerda", observed={"alinhamento": record["props"].get("jc"), "recuo_cm": cm(record["props"].get("ind_left"))})
        if first_numbered:
            if numbers != [1]:
                findings.add("numeracao_progressiva", "Primeira seção numerada não é 1.", location=location, expected="1", observed=indicator)
            if not fold(title_text).startswith("introdu"):
                findings.add("introducao_numerada", "A numeração não inicia na introdução.", location=location, expected="1 INTRODUÇÃO", observed=excerpt(text, 60))
            first_numbered = False
        elif previous is not None and not valid_successor(previous, numbers):
            findings.add("numeracao_progressiva", "Indicativo fora da sequência progressiva.", location=location, expected=f"sucessor de {'.'.join(map(str, previous))}", observed=indicator)
        if depth and len(numbers) > int(depth):
            findings.add("secoes_ate_quinaria", "Seção além da quinária.", location=location, expected=f"até {depth} níveis", observed=len(numbers))
        by_level.setdefault(len(numbers), {}).setdefault(highlight_of(record, title_text), []).append(record)
        previous = numbers

    # Destaque dos títulos: mapa fixo do perfil ou hierarquia distinta por nível.
    expected_map = params.get("destaque_titulos_esperado")
    dominant_by_level: dict[int, tuple[bool, ...]] = {}
    for level, groups in sorted(by_level.items()):
        main = max(groups.items(), key=lambda item: len(item[1]))[0]
        dominant_by_level[level] = main
        for highlight, members in groups.items():
            for record in members:
                location = location_of(record, excerpt(record["text"], 80))
                if expected_map is not None:
                    wanted = expected_highlight(expected_map.get(str(level), []))
                    if highlight != wanted:
                        findings.add("destaque_titulos_hierarquia", f"Título de seção de nível {level} com destaque diferente do exigido.", location=location, expected=highlight_labels(wanted), observed=highlight_labels(highlight))
                elif not any(highlight):
                    findings.add("destaque_titulos_hierarquia", f"Título de seção de nível {level} sem destaque tipográfico.", location=location, expected="maiúscula, negrito, itálico, sublinhado ou outro recurso", observed=["sem destaque"])
                elif highlight != main:
                    findings.add("destaque_titulos_hierarquia", f"Títulos de nível {level} com destaques diferentes entre si.", location=location, expected=highlight_labels(main), observed=highlight_labels(highlight))
    levels = sorted(dominant_by_level)
    for position, level in enumerate(levels):
        for other in levels[position + 1 :]:
            if expected_map is None and any(dominant_by_level[level]) and dominant_by_level[level] == dominant_by_level[other]:
                findings.add("destaque_titulos_hierarquia", "Seções de níveis diferentes com o mesmo destaque.", location={"parte": "document"}, expected="destaque distinto por nível", observed={str(level): highlight_labels(dominant_by_level[level]), str(other): highlight_labels(dominant_by_level[other])})
    if expected_map is not None:
        dominant_by_level[1] = expected_highlight(expected_map.get("1", []))
    if 1 in dominant_by_level:
        primary = dominant_by_level[1]
        for item in sections_seen:
            record = item["record"]
            highlight = highlight_of(record)
            if highlight != primary:
                findings.add("titulos_sem_indicativo_destaque", "Título sem indicativo com destaque diferente do das seções primárias.", location=location_of(record, excerpt(record["text"], 80)), expected=highlight_labels(primary), observed=highlight_labels(highlight))

    # Seção com texto (4.1, e).
    content_roles = {"body", "long_quote", "appendix"}
    for position, record in enumerate(records):
        if record["role"] != "heading":
            continue
        has_text = False
        for following in records[position + 1 :]:
            if following["role"] in {"heading", "unnumbered_title"}:
                break
            if following["role"] in content_roles and following["text"].strip():
                has_text = True
                break
        if not has_text:
            findings.add("secao_com_texto", "Seção sem texto próprio antes do título seguinte.", location=location_of(record, excerpt(record["text"], 80)), expected="texto relacionado à seção", observed="ausente")


def check_alineas(findings: Findings, records: list[dict[str, Any]]) -> None:
    group: list[tuple[dict[str, Any], re.Match[str]]] = []
    intro: dict[str, Any] | None = None
    last_body: dict[str, Any] | None = None

    def close() -> None:
        if not group or (group[0][1].group(1) != "a" and len(group) < 2):
            return
        letters = [match.group(1) for _, match in group]
        section = group[0][0].get("section")
        if letters != alinea_letters(len(group)):
            findings.add("alineas", "Alíneas fora da ordem alfabética.", location=location_of(group[0][0], section), expected=alinea_letters(len(group)), observed=letters)
        if intro is None or not intro["text"].rstrip().endswith(":"):
            findings.add("alineas", "Texto que antecede as alíneas sem dois-pontos ao final.", location=location_of(intro or group[0][0], section), expected="dois-pontos", observed=excerpt((intro or {}).get("text", "")[-30:], 40) or "ausente")
        for position, (record, match) in enumerate(group):
            content = match.group(2).strip()
            location = location_of(record, section)
            if content[:1].isupper():
                findings.add("alineas", "Texto da alínea iniciado por letra maiúscula.", location=location, expected="letra minúscula", observed=excerpt(content, 30))
            last = position == len(group) - 1
            ending = content[-1:]
            if last and ending not in {".", ":"}:
                findings.add("alineas", "Última alínea sem ponto final.", location=location, expected=".", observed=ending)
            if not last and ending not in {";", ":"}:
                findings.add("alineas", "Alínea sem ponto e vírgula ao final.", location=location, expected=";", observed=ending)

    for record in records:
        text = record["text"].strip()
        if record["role"] in {"heading", "unnumbered_title", "title"}:
            close()
            group, intro, last_body = [], None, None
            continue
        if record["role"] != "body" or not text:
            continue
        match = ALINEA_RE.match(text)
        if match:
            if not group:
                intro = last_body
            group.append((record, match))
            continue
        if group and SUBALINEA_RE.match(text):
            continue
        close()
        group = []
        last_body = record
    close()


def check_structure(
    findings: Findings,
    records: list[dict[str, Any]],
    headings: list[dict[str, Any]],
    sections_seen: list[dict[str, Any]],
    params: dict[str, Any],
) -> None:
    position: dict[str, int] = {}
    for item in sections_seen:
        position.setdefault(item["key"], item["record"]["index"])
    textual = [
        record["index"]
        for record in headings
        if NUMBERED_RE.match(record["text"].strip()) or record["props"].get("numbered_list")
    ]
    first_text = textual[0] if textual else None
    last_text = textual[-1] if textual else None
    document = {"parte": "document"}
    if params.get("exige_resumo") and "RESUMO" not in position:
        findings.add("resumo_presente", "Resumo no idioma do documento ausente.", location=document, expected="RESUMO", observed="ausente")
    if params.get("exige_abstract") and "ABSTRACT" not in position:
        findings.add("abstract_presente", "Resumo em inglês ausente.", location=document, expected="ABSTRACT", observed="ausente")
    if params.get("exige_sumario") and "SUMARIO" not in position:
        findings.add("sumario_presente", "Sumário ausente.", location=document, expected="SUMÁRIO", observed="ausente")
    if params.get("exige_referencias") and "REFERENCIAS" not in position:
        findings.add("referencias_presente", "Referências ausentes.", location=document, expected="REFERÊNCIAS", observed="ausente")
    resumo = position.get("RESUMO")
    for other in ("ABSTRACT", "RESUMEN"):
        if resumo is not None and other in position and position[other] < resumo:
            findings.add("ordem_elementos", "Resumo em outro idioma antes do resumo no idioma do documento.", location={"parte": "document", "paragrafo": position[other]}, expected=f"RESUMO antes de {other}", observed=f"{other} antes de RESUMO")
    if first_text is not None:
        for key in ABSTRACT_KEYS:
            if key in position and position[key] > first_text:
                findings.add("ordem_elementos", "Resumo depois do início do texto.", location={"parte": "document", "paragrafo": position[key]}, expected="resumos antes da primeira seção", observed=key)
    if last_text is not None and "REFERENCIAS" in position and position["REFERENCIAS"] < last_text:
        findings.add("ordem_elementos", "Referências antes do fim do texto.", location={"parte": "document", "paragrafo": position["REFERENCIAS"]}, expected="referências depois da última seção", observed="seção numerada depois de REFERÊNCIAS")
    order = params.get("ordem_pos_textuais") or []
    rank_of = {key: rank for rank, key in enumerate(order)}
    ranked = []
    for item in sections_seen:
        key = SINGULAR_TITLE.get(item["key"], item["key"])
        if key in rank_of:
            ranked.append((item["record"]["index"], rank_of[key], item["key"]))
    for (_, rank_before, key_before), (index, rank, key) in zip(ranked, ranked[1:]):
        if rank < rank_before:
            findings.add("ordem_elementos", "Elementos pós-textuais fora da ordem.", location={"parte": "document", "paragrafo": index}, expected=", ".join(order), observed=f"{key_before} antes de {key}")
    if "SUMARIO" in position:
        summary = position["SUMARIO"]
        late_pretextual = [key for key, index in position.items() if index > summary and (first_text is None or index < first_text) and key not in rank_of and SINGULAR_TITLE.get(key, key) not in rank_of]
        after_text = first_text is not None and summary > first_text
        if late_pretextual or after_text:
            findings.add("sumario_posicao", "Sumário não é o último elemento pré-textual.", location={"parte": "document", "paragrafo": summary}, expected="sumário depois dos demais pré-textuais e antes da introdução", observed=f"depois do sumário: {', '.join(late_pretextual)}" if late_pretextual else "depois do início do texto")


def check_abstracts(findings: Findings, abstract_blocks: dict[str, dict[str, Any]], params: dict[str, Any]) -> None:
    limits = params.get("resumo_palavras")
    keyword_limits = params.get("palavras_chave")
    for key, block in abstract_blocks.items():
        paragraphs = block["paragraphs"]
        words = sum(len(re.findall(r"\b[\wÀ-ÿ'’-]+\b", p["text"])) for p in paragraphs)
        block["words"] = words
        loc = location_of(block["title"], block["title"]["text"])
        if len(paragraphs) > 1:
            findings.add("resumo_paragrafo_unico", f"{key} com mais de um parágrafo.", location=loc, expected="parágrafo único", observed=len(paragraphs))
        for paragraph in paragraphs:
            if re.match(r"^\s*(?:[-*•–]|\d+[.)]|[a-z]\))\s+", paragraph["text"]):
                findings.add("resumo_paragrafo_unico", f"{key} com enumeração de tópicos.", location=location_of(paragraph, key), expected="frases em sequência", observed=excerpt(paragraph["text"], 40))
        if limits and paragraphs and not (limits[0] <= words <= limits[1]):
            findings.add("resumo_extensao", f"{key} fora do intervalo de palavras.", location=loc, expected=f"{limits[0]} a {limits[1]} palavras", observed=words)
        pattern = FIRST_PERSON_RE.get(key)
        if pattern:
            hits = sorted({match.group(0) for paragraph in paragraphs for match in pattern.finditer(paragraph["text"])})
            if hits:
                findings.add("resumo_terceira_pessoa", f"{key} com marca de primeira pessoa.", location=loc, expected="verbo na terceira pessoa", observed=hits)
        record = block["keywords"]
        if record is None:
            if params.get("exige_palavras_chave"):
                findings.add("palavras_chave", f"Palavras-chave ausentes logo abaixo do {key}.", location=loc, expected="Palavras-chave: termo; termo; termo.", observed="ausente")
            continue
        kw_loc = location_of(record, key)
        if paragraphs and paragraphs[-1]["index"] > record["index"]:
            findings.add("palavras_chave", "Palavras-chave antes do fim do resumo.", location=kw_loc, expected="logo abaixo do resumo", observed="resumo continua depois das palavras-chave")
        text = record["text"].strip()
        head = KEYWORDS_HEAD_RE.match(text)
        if not head or not head.group(2):
            findings.add("palavras_chave", "Expressão Palavras-chave sem dois-pontos.", location=kw_loc, expected="Palavras-chave:", observed=excerpt(text, 30))
        if head and findings.enabled("palavras_chave_negrito"):
            offset = len(record["text"]) - len(record["text"].lstrip())
            start, end = offset + head.start(1), offset + head.end(1)
            cursor = 0
            label_bold = True
            for run in record["runs"]:
                run_start, cursor = cursor, cursor + len(run["text"])
                if run_start < end and cursor > start and not run["bold"]:
                    label_bold = False
            if not label_bold:
                findings.add("palavras_chave_negrito", "Expressão Palavras-chave ou Keywords sem negrito.", location=kw_loc, expected="negrito", observed=head.group(1))
        content = text[head.end():].strip() if head else text
        terms = [term.strip() for term in re.split(r";", content.rstrip(".")) if term.strip()]
        if not content.endswith("."):
            findings.add("palavras_chave", "Palavras-chave sem ponto final.", location=kw_loc, expected="finalizadas por ponto", observed=excerpt(content[-30:], 40))
        if "," in content and ";" not in content:
            findings.add("palavras_chave", "Palavras-chave separadas por vírgula.", location=kw_loc, expected="ponto e vírgula", observed="vírgula")
        if keyword_limits and not (keyword_limits[0] <= len(terms) <= keyword_limits[1]):
            findings.add("palavras_chave_quantidade", "Quantidade de palavras-chave fora do intervalo.", location=kw_loc, expected=f"{keyword_limits[0]} a {keyword_limits[1]}", observed=len(terms))
        upper = [term for term in terms if term[:1].isupper()]
        if upper:
            findings.add("palavras_chave_minusculas", "Palavra-chave iniciada por maiúscula; manter a maiúscula só em substantivo próprio ou nome científico.", location=kw_loc, expected="inicial minúscula", observed=upper)


def valid_successor(previous: list[int], current: list[int]) -> bool:
    if not previous:
        return current == [1]
    if len(current) == len(previous) + 1:
        return current[:-1] == previous and current[-1] == 1
    if len(current) <= len(previous):
        prefix = previous[: len(current) - 1]
        return current[:-1] == prefix and current[-1] == previous[len(current) - 1] + 1
    return False


def estimate_chars_per_line(model: DocxModel, record: dict[str, Any], size_half: int) -> float:
    sections = model.sections()
    section = sections[-1] if sections else {}
    width = (section.get("width") or 11906) - (section.get("left") or 1701) - (section.get("right") or 1134)
    width -= (record["props"].get("ind_left") or 0) + (record["props"].get("ind_right") or 0)
    width_pt = max(width, 1000) / 20
    return max(width_pt / ((size_half / 2) * 0.5), 20.0)


def estimate_pages(model: DocxModel, records: list[dict[str, Any]], notes: list[dict[str, Any]], params: dict[str, Any]) -> dict[str, Any]:
    sections = model.sections()
    section = sections[-1] if sections else {}
    height_pt = ((section.get("height") or 16838) - (section.get("top") or 1701) - (section.get("bottom") or 1134)) / 20
    total = 0.0
    breaks = 0
    body_size = int(params.get("tamanho_corpo_meio_pontos") or 24)

    def paragraph_height(record: dict[str, Any]) -> float:
        size = record.get("dominant_size") or dominant(record["runs"], "size") or record["base_rpr"].get("size") or body_size
        props = record["props"]
        rule = props.get("line_rule") or "auto"
        line = props.get("line") or 240
        line_height = (line / 20) if rule in {"exact", "atLeast"} else (size / 2) * 1.15 * (line / 240)
        chars = estimate_chars_per_line(model, record, size)
        lines = max(1, math.ceil(len(record["text"]) / chars)) if record["text"] else 1
        return lines * line_height + ((props.get("before") or 0) + (props.get("after") or 0)) / 20

    for record in records:
        if record.get("page_break"):
            breaks += 1
        total += paragraph_height(record)
    for note in notes:
        for paragraph in note["paragraphs"]:
            paragraph["dominant_size"] = dominant(paragraph["runs"], "size")
            total += paragraph_height(paragraph)
    estimate = max(1, math.ceil(total / height_pt) + breaks)
    return {
        "estimativa": estimate,
        "paginas_word": model.app_pages(),
        "metodo": "soma de linhas estimadas (largura útil ÷ meia largura média do caractere) × altura de linha, dividida pela altura útil da página; o valor de docProps/app.xml só existe quando o Word salvou o arquivo",
    }


HIGHLIGHT_WHERE = "título do periódico no artigo; título do livro depois de In: na parte de obra; título da obra nos demais casos"
PERIODICAL_RE = re.compile(r"\.\s+([^.]+?),\s+[^,.]+,\s+(?:ano\s+\d|v\.\s*\d|n\.\s*\d|t\.\s*\d)")


def highlight_target(raw: str) -> tuple[int, int, str] | None:
    """Trecho em que o destaque deve cair: livro depois de In:, ou título do periódico."""
    in_match = re.search(r"\bIn:\s*", raw)
    if in_match:
        return in_match.end(), len(raw), "no título do livro, depois de In:, e não no título do capítulo"
    periodical = PERIODICAL_RE.search(raw)
    if periodical:
        return (
            periodical.start(1),
            periodical.end(1),
            f"no título do periódico ({periodical.group(1).strip()}), e não no título do artigo",
        )
    return None


def check_references(findings: Findings, records: list[dict[str, Any]], tolerance: int) -> list[dict[str, Any]]:
    entries = []
    highlight_kinds: dict[str, list[int]] = {}
    last_key: tuple[str, list[Any], str] | None = None
    for record in records:
        raw = record["text"]
        text = raw.strip()
        section = record.get("section")
        loc = location_of(record, section)
        if not is_single(record["props"]):
            findings.add("referencias_espaco_simples", "Referência sem espaço simples.", location=loc, expected="simples", observed=line_label(record["props"].get("line"), record["props"].get("line_rule")))
        if record["props"].get("jc") in {"both", "center", "right", "distribute", "end"}:
            findings.add("referencias_alinhadas_esquerda", "Referência não alinhada à esquerda.", location=loc, expected="left", observed=record["props"].get("jc"))
        first = record["props"].get("ind_first") or 0
        left = record["props"].get("ind_left") or 0
        if abs(first) > tolerance or abs(left) > tolerance:
            findings.add("referencias_alinhadas_esquerda", "Referência com recuo ou deslocamento.", location=loc, expected="sem recuo", observed={"esquerdo_cm": cm(left), "primeira_linha_cm": cm(first)})
        parsed = parse_reference(text)
        spans: list[tuple[int, int]] = []
        kinds_found: set[str] = set()
        cursor = 0
        for run in record["runs"]:
            start, cursor = cursor, cursor + len(run["text"])
            if not run["text"].strip():
                continue
            flags = [kind for kind, flag in (("negrito", run["bold"]), ("itálico", run["italic"]), ("sublinhado", run["underline"])) if flag]
            if flags:
                spans.append((start, cursor))
                kinds_found.update(flags)
        target = highlight_target(raw)
        if kinds_found:
            highlight_kinds.setdefault("+".join(sorted(kinds_found)), []).append(record["index"])
            if target and not any(start < target[1] and end > target[0] for start, end in spans):
                findings.add("referencias_destaque_local", "Destaque fora do lugar; ver destaque_em.", location={**loc, "destaque_em": target[2], "destacado": [excerpt(raw[start:end], 60) for start, end in spans]}, expected=HIGHLIGHT_WHERE)
        elif not parsed["entry_by_title"]:
            where = target[2] if target else "no elemento título, com o mesmo recurso em toda a lista"
            findings.add("referencias_destaque_ausente", "Referência sem destaque tipográfico; ver destaque_em.", location={**loc, "destaque_em": where}, expected=HIGHLIGHT_WHERE, observed="sem destaque")
        first_chunk = re.split(r"[,.]", text, maxsplit=1)[0]
        if first_chunk and not parsed["entry_by_title"] and not is_all_caps(first_chunk):
            findings.add("referencias_entrada_maiusculas", "Entrada da referência não está em maiúsculas.", location=loc, expected=first_chunk.upper(), observed=first_chunk)
        has_url = re.search(r"https?://|www\.", re.sub(r"DOI:\s*\S+", "", text))
        available = "Disponível em:" in text
        accessed = re.search(r"Acesso em:\s*(.+?)\.?\s*$", text)
        if has_url and not available:
            findings.add("referencias_online", "Endereço eletrônico sem a expressão Disponível em:.", location=loc, expected="Disponível em: <endereço>. Acesso em: <data>.")
        if (available or has_url) and not accessed:
            findings.add("referencias_online", "Documento online sem Acesso em: como último elemento.", location=loc, expected="Acesso em: d mmm. aaaa.")
        if accessed and not available:
            findings.add("referencias_online", "Acesso em: sem Disponível em:.", location=loc)
        if accessed:
            date = accessed.group(1).strip().rstrip(".")
            date_match = re.match(r"^(\d{1,2})\s+(\S+)\s+(\d{4})$", date)
            if not date_match or date_match.group(2) not in MONTHS_PT:
                findings.add("referencias_mes_abreviado", "Data de acesso fora do padrão com mês abreviado.", location=loc, expected="ex.: 16 set. 2026", observed=date)
        for token in re.findall(r"\b([a-zç]+\.?)\s+\d{4}\b", re.split(r"Acesso em:", text)[0]):
            if token in MONTHS_WRONG:
                findings.add("referencias_mes_abreviado", "Mês por extenso ou abreviado fora do Anexo A.", location=loc, observed=token)
        doi = re.search(r"DOI:\s*(\S+?)\.?(?:\s|$)", text)
        if doi:
            identifier = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", doi.group(1))
            doi_loc = {**loc, "doi": f"https://doi.org/{identifier}"}
            if not available:
                findings.add("referencias_doi_sem_acesso", "DOI sem Disponível em: e Acesso em:; se o artigo foi consultado online, acrescentar os dois elementos depois do DOI.", location=doi_loc, expected="DOI: https://doi.org/<identificador>. Disponível em: <endereço>. Acesso em: <data>.")
            if not doi.group(1).startswith(("https://doi.org/", "http://dx.doi.org/", "https://dx.doi.org/")):
                findings.add("referencias_doi_forma", "DOI sem a forma de endereço resolvível.", location=doi_loc, expected="DOI: https://doi.org/<identificador>", observed="DOI sem https://doi.org/")
        primary = parsed["first_author_key"]
        secondary = natural_key(fold(text))
        if last_key is not None:
            if primary < last_key[0]:
                findings.add("referencias_ordem_alfabetica", "Referência fora da ordem alfabética da entrada.", location=loc, expected=f"entrada igual ou posterior a: {last_key[0]}", observed=primary)
            elif primary == last_key[0] and secondary < last_key[1]:
                findings.add("referencias_ordem_mesmo_autor", "Sob a mesma entrada, referência fora da ordem alfabética dos elementos seguintes.", location=loc, expected=f"depois desta: {excerpt(text, 60)}", observed=f"antes desta: {last_key[2]}")
        last_key = (primary, secondary, excerpt(text, 60))
        entries.append({"paragrafo": record["index"], "autores": parsed["authors"], "chave": primary, "pessoa": parsed["person"], "ano": parsed["year"], "entrada_pelo_titulo": parsed["entry_by_title"], "siglas": sorted(reference_siglas(text, parsed)), "trecho": excerpt(text, 100)})
    if len(highlight_kinds) > 1:
        findings.add("referencias_destaque_uniforme", "Recurso tipográfico do título varia entre referências.", location={"parte": "document", "secao": "REFERÊNCIAS"}, observed=highlight_kinds)
    check_reference_letters(findings, entries)
    return entries


def reference_siglas(text: str, parsed: dict[str, Any]) -> set[str]:
    """Siglas pelas quais uma entidade pode ser chamada: a própria entrada, sigla entre parênteses na entrada e acrônimo."""
    if parsed["person"] or parsed["entry_by_title"]:
        return set()
    primary = parsed["first_author_key"]
    field = re.split(r"\.\s", text.strip(), maxsplit=1)[0]
    siglas: set[str] = set()
    entry = parsed["authors"][0] if parsed["authors"] else ""
    if " " not in entry.strip() and is_sigla(entry.strip()):
        siglas.add(fold(entry))
    for token in re.findall(r"\(([A-ZÀ-Ý]{2,8})\)", field):
        siglas.add(fold(token))
    acronym = "".join(word[0] for word in primary.split() if word not in NAME_PARTICLES and word != "e")
    if len(primary.split()) > 1 and len(acronym) >= 2:
        siglas.add(acronym)
    return siglas


def check_reference_letters(findings: Findings, entries: list[dict[str, Any]]) -> None:
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for entry in entries:
        if entry["ano"]:
            groups.setdefault((entry["chave"], re.sub(r"[a-z]$", "", entry["ano"])), []).append(entry)
    for (key, year), members in groups.items():
        if len(members) < 2:
            continue
        letters = [entry["ano"][len(year):] for entry in members]
        loc = {"parte": "document", "secao": "REFERÊNCIAS", "paragrafo": members[0]["paragrafo"], "trecho": members[0]["trecho"]}
        expected = [year + letter for letter in alinea_letters(len(members))]
        if letters != [letter for letter in alinea_letters(len(members))]:
            findings.add("mesmo_autor_mesmo_ano", "Referências da mesma autoria e ano sem letras minúsculas em ordem alfabética na sequência da lista.", location=loc, expected=expected, observed=[entry["ano"] for entry in members])


def check_blank_lines(findings: Findings, records: list[dict[str, Any]]) -> None:
    in_refs = False
    last_ref: dict[str, Any] | None = None
    gap_empty = False
    for record in records:
        if record["role"] == "unnumbered_title":
            in_refs = unnumbered_title_key(record["text"]) == "REFERENCIAS"
            last_ref = None
            continue
        if not in_refs:
            continue
        if record["role"] == "empty":
            gap_empty = True
            continue
        if record["role"] != "reference":
            continue
        if last_ref is not None:
            after = last_ref["props"].get("after") or 0
            before = record["props"].get("before") or 0
            if not gap_empty and after + before < 200:
                findings.add(
                    "referencias_linha_em_branco",
                    "Referências sem linha em branco entre si.",
                    location=location_of(record, "REFERÊNCIAS"),
                    expected="linha em branco de espaço simples",
                    observed=f"espaço entre parágrafos de {(after + before) / 20:g} pt",
                )
        last_ref = record
        gap_empty = False


def check_citations(
    findings: Findings,
    records: list[dict[str, Any]],
    notes: list[dict[str, Any]],
    references: list[dict[str, Any]],
) -> dict[str, Any]:
    ref_index: dict[str, list[dict[str, Any]]] = {}
    for entry in references:
        ref_index.setdefault(entry["chave"], []).append(entry)
    cited_refs: set[int] = set()
    usages: dict[tuple[str, str], set[str]] = {}
    all_calls = []
    missing_calls: list[dict[str, Any]] = []
    sources = [(record, "document", location_of(record, record.get("section"))) for record in records]
    for note in notes:
        pseudo = {"text": note["text"], "index": None, "style_name": "nota"}
        sources.append((pseudo, "footnotes", {"parte": "footnotes", "nota": note["id"], "trecho": excerpt(note["text"])}))
    for record, part, loc in sources:
        text = record["text"]
        calls = extract_citations(text)
        for call in calls:
            call_loc = dict(loc)
            call_loc["chamada"] = call.get("raw")
            first_author = call["authors"][0]
            matched_entry = None
            matched_key = None
            starts = range(len(call["authors"])) if call["form"] == "narrative" else range(1)
            for start in starts:
                for candidate in citation_key_candidates(call["authors"][start]):
                    if candidate in ref_index:
                        matched_key = candidate
                        break
                if matched_key:
                    call["authors"] = call["authors"][start:]
                    first_author = call["authors"][0]
                    break
            matched_by_sigla = False
            bare_first = re.sub(r"\s+et\s+al\.?$", "", first_author).strip()
            if not matched_key and is_sigla(bare_first):
                for key, entries in ref_index.items():
                    if any(fold(bare_first) in entry["siglas"] and not entry["pessoa"] for entry in entries):
                        matched_key = key
                        matched_by_sigla = True
                        break
            if call["form"] == "parenthetical":
                for position, name in enumerate(call["authors"]):
                    bare = re.sub(r"\s+et\s+al\.?$", "", name).strip()
                    if position == 0 and matched_key and not matched_by_sigla:
                        direct_entity = not any(entry["pessoa"] for entry in ref_index[matched_key])
                        sigla_use = direct_entity and " " not in bare and len(bare.replace(".", "")) <= 5
                    elif position == 0 and matched_by_sigla:
                        sigla_use = True
                    else:
                        sigla_use = is_sigla(bare) and len(bare.replace(".", "")) <= 5
                    if is_all_caps(bare) and not sigla_use:
                        findings.add("chamada_caixa", "Chamada autor-data em letras maiúsculas.", location=call_loc, expected=smart_title(bare), observed=bare)
                        break
            years = call["years"]
            if call.get("apud_role") == "original":
                all_calls.append({"autores": call["authors"], "anos": call["years"], "forma": call["form"], "apud": "original", "parte": part, "chamada": call.get("raw"), "referencia": None})
                if matched_key:
                    for year in years:
                        for entry in ref_index[matched_key]:
                            if entry["ano"] == year:
                                findings.add("apud_fonte_consultada", "A obra original de citação de citação consta das referências.", location=call_loc, expected="somente a fonte consultada", observed=entry["trecho"])
                continue
            base_key = matched_key or (citation_key_candidates(first_author) or [fold(first_author)])[-1]
            style = "et_al" if re.search(r"et\s+al\.?$", call["authors"][-1]) else ("todos" if len(call["authors"]) >= 4 else None)
            for year in years:
                if style:
                    usages.setdefault((base_key, re.sub(r"[a-z]$", "", year)), set()).add(style)
                entries = ref_index.get(matched_key, []) if matched_key else []
                exact = [entry for entry in entries if entry["ano"] == year]
                if exact:
                    matched_entry = exact[0]
                    cited_refs.update(entry["paragrafo"] for entry in exact)
                    if len(exact) > 1:
                        findings.add("mesmo_autor_mesmo_ano", "Mais de uma referência da mesma autoria e ano sem letra distintiva.", location=call_loc, expected=[year + "a", year + "b"], observed=[entry["trecho"] for entry in exact])
                else:
                    same_base = [entry for entry in entries if entry["ano"] and re.sub(r"[a-z]$", "", entry["ano"]) == year]
                    if same_base and len(same_base) > 1:
                        findings.add("mesmo_autor_mesmo_ano", "Chamada sem a letra que distingue obras do mesmo autor e ano.", location=call_loc, expected=[entry["ano"] for entry in same_base], observed=year)
                        cited_refs.update(entry["paragrafo"] for entry in same_base)
                    elif same_base:
                        findings.add("mesmo_autor_mesmo_ano", "Letra do ano diverge entre chamada e referência.", location=call_loc, expected=same_base[0]["ano"], observed=year)
                        cited_refs.add(same_base[0]["paragrafo"])
                    else:
                        missing_calls.append({"key": matched_key, "author": first_author, "year": year, "location": call_loc})
            base_years = [re.sub(r"[a-z]$", "", y) for y in years]
            if len(years) > 1 and base_years != sorted(base_years):
                findings.add("datas_ordem_cronologica", "Datas da mesma autoria fora da ordem cronológica.", location=call_loc, expected=sorted(years), observed=years)
            direct = False
            if call.get("span") and part == "document":
                before = text[max(0, call["span"][0] - 3) : call["span"][0]]
                after = text[call["span"][1] : call["span"][1] + 3]
                direct = bool(re.search(r"[”\"]\s*$", before)) or bool(re.match(r"^\s*[,:]?\s*[“\"]", after))
            if direct and not LOCATOR_RE.search(call.get("locator") or ""):
                findings.add("citacao_direta_localizador", "Citação direta sem página ou localizador; confirmar se a fonte é paginada.", location=call_loc, expected="p. ou localização", observed=call.get("raw"))
            all_calls.append({"autores": call["authors"], "anos": years, "forma": call["form"], "apud": call.get("apud_role"), "parte": part, "chamada": call.get("raw"), "referencia": matched_entry["paragrafo"] if matched_entry else None})
        by_span: dict[tuple[int, int], dict[str, list[dict[str, Any]]]] = {}
        for call in calls:
            if call["form"] != "parenthetical" or call.get("apud_role") == "original" or not call.get("span"):
                continue
            author_key = fold(re.sub(r"\s+et\s+al\.?$", "", ", ".join(call["authors"])))
            by_span.setdefault(tuple(call["span"]), {}).setdefault(author_key, []).append(call)
        for span_calls in by_span.values():
            for segments in span_calls.values():
                years = [year for segment in segments for year in segment["years"]]
                if len(segments) > 1 and len({re.sub(r"[a-z]$", "", year) for year in years}) > 1:
                    author = segments[0]["authors"][0] if len(segments[0]["authors"]) == 1 else "; ".join(segments[0]["authors"])
                    ordered = sorted(years, key=lambda value: (re.sub(r"[a-z]$", "", value), value))
                    findings.add(
                        "datas_mesma_autoria_reunidas",
                        "Mesma autoria repetida em segmentos separados da chamada; reunir as datas em ordem cronológica, separadas por vírgula.",
                        location={**loc, "chamada": segments[0].get("raw")},
                        expected=f"({author}, {', '.join(ordered)})",
                        observed=[f"{author}, {', '.join(segment['years'])}" + (f", {segment['locator']}" if segment.get("locator") else "") for segment in segments],
                    )
        groups = [call for call in calls if call.get("group") and call.get("apud_role") != "original"]
        seen_groups = set()
        for call in groups:
            identity = tuple(call["span"])
            if identity in seen_groups:
                continue
            seen_groups.add(identity)
            order = call["group"]
            if order != sorted(order):
                findings.add("chamadas_multiplas_ordem", "Chamadas múltiplas fora da ordem alfabética recomendada.", location={**loc, "chamada": call.get("raw")}, expected=sorted(order), observed=order)
    for (key, year), styles in usages.items():
        if len(styles) > 1:
            findings.add("et_al_uniforme", "A mesma obra aparece citada com et al. e com todos os autores.", location={"parte": "document", "obra": f"{key}, {year}"}, observed=sorted(styles))
    divergent: dict[int, list[tuple[str, str]]] = {}
    for missing in missing_calls:
        candidates = ref_index.get(missing["key"], []) if missing["key"] else []
        uncited = [entry for entry in candidates if entry["paragrafo"] not in cited_refs]
        if uncited:
            link = f"ano:{missing['key']}:{missing['year']}"
            findings.add(
                "chamada_sem_referencia",
                "Ano da chamada diverge do ano da referência de mesma autoria; conferir qual dos dois está correto.",
                location=missing["location"],
                expected=[f"{missing['author']}, {entry['ano']}" for entry in uncited],
                observed=f"{missing['author']}, {missing['year']}",
                link=link,
            )
            for entry in uncited:
                divergent.setdefault(entry["paragrafo"], []).append((missing["year"], link))
        elif candidates:
            findings.add("chamada_sem_referencia", "Chamada sem referência do mesmo ano; a mesma autoria tem referências de outros anos.", location=missing["location"], expected=f"{missing['author']}, {missing['year']}", observed=[entry["ano"] for entry in candidates])
        else:
            findings.add("chamada_sem_referencia", "Chamada sem referência correspondente (sobrenome e ano).", location=missing["location"], expected=f"{missing['author']}, {missing['year']}", observed="ausente na lista")
    for entry in references:
        if entry["paragrafo"] not in cited_refs:
            location = {"parte": "document", "paragrafo": entry["paragrafo"], "secao": "REFERÊNCIAS", "trecho": entry["trecho"]}
            if entry["paragrafo"] in divergent:
                for year, link in divergent[entry["paragrafo"]]:
                    findings.add("referencia_nao_citada", "Referência sem chamada do mesmo ano; há chamada de mesma autoria com ano diferente.", location=location, expected=entry["ano"], observed=year, link=link)
            else:
                findings.add("referencia_nao_citada", "Referência sem chamada localizada no texto.", location=location)
    return {"total_chamadas": len(all_calls), "chamadas": all_calls}


# ---------------------------------------------------------------------------
# Comandos


def command_build(args: argparse.Namespace) -> int:
    data, digest = load_profiles(Path(args.profiles) if args.profiles else None)
    profile = resolve_profile(data, args.profile)
    source = Path(args.input)
    markdown = source.read_text(encoding="utf-8")
    payload, parsed = build_docx_bytes(markdown, profile)
    destination = Path(args.output)
    write_new(destination, payload, "Documento .docx")
    model = DocxModel(destination)
    docx_text = normalize_for_fidelity(
        " ".join(
            [record["text"] for record in model.body_paragraphs() if record["text"].strip()]
            + [note["text"] for note in model.footnotes()]
        )
    )
    md_text = markdown_plain_text(parsed)
    result = {
        "schema_version": SCHEMA_VERSION,
        "operation": "abnt-build",
        "observed_at": now(),
        "profile": {"id": profile["id"], "ruleset_sha256": digest},
        "input": {"path": str(source), "sha256": sha256_bytes(source.read_bytes())},
        "output": {"path": str(destination), "sha256": sha256_bytes(payload), "bytes": len(payload)},
        "text_fidelity": {
            "equal": docx_text == md_text,
            "markdown_text_sha256": sha256_bytes(md_text.encode("utf-8")),
            "docx_text_sha256": sha256_bytes(docx_text.encode("utf-8")),
        },
        "warnings": parsed["warnings"],
        "limits": [
            "Conversão de Markdown restrito: títulos, parágrafos, citação longa por >, notas [^n], negrito e itálico.",
            "Tabelas, figuras, listas e sumário automático não são gerados; o texto não é alterado.",
            "Link Markdown [texto](endereço) sai literal no .docx; o aviso markdown_link_literal indica a linha.",
        ],
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return EXIT_OK if result["text_fidelity"]["equal"] else EXIT_INVALID


def consolidate(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Agrupa achados idênticos em locais diferentes, preservando todos os locais."""
    grouped: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for item in items:
        identity = json.dumps(
            [item["regra"], item["mensagem"], item["esperado"], item["observado"], item.get("vinculo")],
            ensure_ascii=False,
            sort_keys=True,
            default=str,
        )
        if identity not in grouped:
            grouped[identity] = dict(item, ocorrencias=1, locais=[item["local"]])
            order.append(identity)
        else:
            grouped[identity]["ocorrencias"] += 1
            grouped[identity]["locais"].append(item["local"])
    output = []
    links: dict[str, list[str]] = {}
    for number, identity in enumerate(order, start=1):
        item = grouped[identity]
        item["id"] = f"abnt-{number:03d}"
        if item["ocorrencias"] == 1:
            item.pop("locais")
        if item.get("vinculo"):
            links.setdefault(item["vinculo"], []).append(item["id"])
        output.append(item)
    for item in output:
        link = item.pop("vinculo", None)
        if link:
            related = [other for other in links[link] if other != item["id"]]
            if related:
                item["achados_relacionados"] = related
    return output


def command_check(args: argparse.Namespace) -> int:
    data, digest = load_profiles(Path(args.profiles) if args.profiles else None)
    profile = resolve_profile(data, args.profile)
    path = Path(args.docx)
    model = DocxModel(path)
    outcome = run_check(model, profile)
    items = consolidate(outcome["findings"])
    summary = {"erro": 0, "alerta": 0, "ocorrencias_erro": 0, "ocorrencias_alerta": 0}
    for item in items:
        summary[item["severidade"]] = summary.get(item["severidade"], 0) + 1
        summary["ocorrencias_" + item["severidade"]] = summary.get("ocorrencias_" + item["severidade"], 0) + item["ocorrencias"]
    report = {
        "schema_version": SCHEMA_VERSION,
        "operation": "abnt-check",
        "observed_at": now(),
        "profile": {
            "id": profile["id"],
            "cadeia": profile["cadeia"],
            "descricao": profile["descricao"],
            "criterios": profile["criterios"],
            "ruleset_id": data.get("ruleset_id"),
            "ruleset_version": data.get("ruleset_version"),
            "ruleset_sha256": digest,
        },
        "input": {"path": str(path), "sha256": sha256_bytes(model.raw), "bytes": len(model.raw)},
        "status": "com_erros" if summary["erro"] else ("com_alertas" if summary["alerta"] else "sem_achados"),
        "summary": summary,
        "findings": items,
        "estimates": {"paginas": outcome["pages"]},
        "file": {"marcas_de_revisao": outcome["review_marks"]},
        "references": outcome["references"],
        "citations": outcome["citations"],
        "abstracts": outcome["abstracts"],
        "paragraph_roles": outcome["roles"],
        "not_checked": sorted(set(outcome["not_checked"])),
        "sources_absent": data.get("ausentes_do_acervo", []),
        "limits": [
            "O script confere a estrutura do .docx; não renderiza páginas nem julga tipo de documento, pertinência ou fidelidade das citações.",
            "Alertas e achados com indicio pedem leitura humana ou da IA pelo roteiro manual; nenhum achado altera o arquivo.",
        ],
    }
    serialized = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.report:
        write_new(Path(args.report), serialized.encode("utf-8"), "Relatório")
    if args.quiet:
        print(json.dumps({"status": report["status"], "summary": summary, "report": args.report}, ensure_ascii=False))
    else:
        print(serialized, end="")
    return EXIT_FINDINGS if summary["erro"] else EXIT_OK


def command_extract(args: argparse.Namespace) -> int:
    data, _ = load_profiles(Path(args.profiles) if args.profiles else None)
    profile = resolve_profile(data, args.profile)
    path = Path(args.docx)
    model = DocxModel(path)
    records = classify(model, profile)
    lines = [f"# Leitura do arquivo formatado: {path.name}", "", f"SHA-256: {sha256_bytes(model.raw)}", ""]
    for record in records:
        if not record["text"].strip():
            continue
        size = record["dominant_size"]
        meta = f"[§{record['index']} | {record['role']} | {record['style_name']} | {size / 2 if size else '?'} pt]"
        lines.append(f"{meta} {record['text']}")
        lines.append("")
    notes = model.footnotes()
    if notes:
        lines.append("## Notas de rodapé")
        lines.append("")
        for note in notes:
            lines.append(f"[nota {note['id']}] {note['text']}")
            lines.append("")
    content = "\n".join(lines)
    if args.output:
        write_new(Path(args.output), content.encode("utf-8"), "Extração")
        print(json.dumps({"output": args.output, "paragraphs": sum(1 for r in records if r["text"].strip()), "footnotes": len(notes)}, ensure_ascii=False))
    else:
        print(content)
    return EXIT_OK


def register_commands(subparsers: Any, prefix: str) -> None:
    build = subparsers.add_parser(
        f"{prefix}build",
        description="Gera .docx no padrão ENFAM a partir de Markdown restrito, sem alterar o texto.",
    )
    build.add_argument("--input", required=True)
    build.add_argument("--output", required=True)
    build.add_argument("--profile", default="enfam-rejub")
    build.add_argument("--profiles")
    build.set_defaults(handler=command_build)

    check = subparsers.add_parser(
        f"{prefix}check",
        description="Confere mecanicamente um .docx contra um perfil ENFAM e emite JSON localizado.",
    )
    check.add_argument("--docx", required=True)
    check.add_argument("--profile", default="enfam-rejub")
    check.add_argument("--profiles")
    check.add_argument("--report")
    check.add_argument("--quiet", action="store_true")
    check.set_defaults(handler=command_check)

    extract = subparsers.add_parser(
        f"{prefix}extract",
        description="Extrai parágrafos numerados, papéis e notas do .docx para a leitura manual.",
    )
    extract.add_argument("--docx", required=True)
    extract.add_argument("--profile", default="enfam-rejub")
    extract.add_argument("--profiles")
    extract.add_argument("--output")
    extract.set_defaults(handler=command_extract)


def add_commands(subparsers: Any) -> None:
    register_commands(subparsers, "abnt-")


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description="Formatação e conferência de trabalho acadêmico no padrão ENFAM em .docx.")
    commands = root.add_subparsers(dest="command", required=True)
    register_commands(commands, "")
    return root


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        return int(args.handler(args))
    except (OSError, ValueError, KeyError) as error:
        print(f"erro: {error}", file=sys.stderr)
        return EXIT_INVALID


if __name__ == "__main__":
    raise SystemExit(main())
