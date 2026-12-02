"""Registro local de fontes e fichamentos vinculados a um estudo."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import uuid
from pathlib import Path
from typing import Any

from academic_research.__main__ import load_record, nonempty_text, now


SOURCE_SCHEMA_VERSION = 1
NOTE_SCHEMA_VERSION = 1
SUPPORTED_SUFFIXES = {".txt": "text", ".md": "markdown", ".markdown": "markdown"}
SUPPORT_STATES = {"direct", "partial", "contextual", "contrary", "not_checked"}
NOTE_PURPOSES = {"claim_examination", "author_reconstruction"}
RECONSTRUCTION_FIELDS = {"document_id", "sequence", "section", "page", "added_in_full_reading"}
SOURCE_FIELDS = {
    "schema_version",
    "study_id",
    "source_id",
    "work_id",
    "title",
    "language",
    "format",
    "variant",
    "input_filename",
    "stored_relative_path",
    "content_sha256",
    "access",
    "extraction",
    "notice",
}
OPTIONAL_SOURCE_FIELDS = {"derivation"}
ACCESS_FIELDS = {"scope", "observed_at", "read_bytes", "unicode_characters", "line_count"}
FULL_TEXT_MIN_WORDS = 1000
FULL_TEXT_MIN_PAGE_MARKERS = 3
EVIDENCE_KINDS = {"corpus_pdf_markdown", "observed_extent"}
PAGE_MARKER = re.compile(r"<!--\s*(?:page|pdf-page):\s*(\d+)[^>]*-->")
HTML_COMMENT = re.compile(r"<!--.*?-->", re.S)
WORD = re.compile(r"[^\W\d_]+")


def full_text_evidence(text: str, derivation: dict[str, Any] | None) -> dict[str, Any]:
    """Evidência observável de texto integral, gravada em access.evidence.

    Vale o vínculo ao corpus (PDF preservado e Markdown derivado sem página
    vazia) ou a extensão observada no próprio arquivo: palavras e páginas
    marcadas acima do mínimo. O rótulo full_text sozinho não basta.
    """
    words = len(WORD.findall(HTML_COMMENT.sub(" ", text)))
    pages = len(set(PAGE_MARKER.findall(text)))
    if derivation is not None:
        empty = derivation.get("diagnostics", {}).get("empty_pages_after_conversion")
        if empty == 0:
            return {
                "kind": "corpus_pdf_markdown",
                "pdf_relative_path": derivation["source_artifact"],
                "pdf_sha256": derivation["source_sha256"],
                "conversion_profile_sha256": derivation["conversion_profile_sha256"],
                "empty_pages_after_conversion": 0,
                "words": words,
                "page_markers": pages,
            }
    if words >= FULL_TEXT_MIN_WORDS and pages >= FULL_TEXT_MIN_PAGE_MARKERS:
        return {
            "kind": "observed_extent",
            "words": words,
            "page_markers": pages,
            "minimum_words": FULL_TEXT_MIN_WORDS,
            "minimum_page_markers": FULL_TEXT_MIN_PAGE_MARKERS,
        }
    raise ValueError(
        "--access full_text exige evidência observável de texto integral: Markdown do corpus derivado do PDF "
        f"sem página vazia, ou ao menos {FULL_TEXT_MIN_WORDS} palavras e {FULL_TEXT_MIN_PAGE_MARKERS} páginas "
        f"marcadas com <!-- page: N -->; o arquivo tem {words} palavras e {pages} páginas marcadas. "
        "Registre como abstract ou excerpt"
    )


def full_text_evidence_problem(source: dict[str, Any]) -> str | None:
    """Motivo pelo qual a fonte não vale como texto integral, ou None."""
    access = source.get("access") or {}
    if access.get("scope") != "full_text":
        return "a fonte está registrada sem texto integral; resumo e excerto servem à triagem"
    evidence = access.get("evidence")
    if not isinstance(evidence, dict) or evidence.get("kind") not in EVIDENCE_KINDS:
        return (
            f"a fonte {source.get('source_id')} tem o rótulo full_text sem evidência observável registrada "
            "(registro anterior à exigência); rode source-add de novo com os mesmos argumentos para conferir "
            "e gravar a evidência"
        )
    return None


def _source_root(study_directory: Path) -> Path:
    root = study_directory / "fontes"
    if root.is_symlink():
        raise ValueError("A pasta de fontes não pode ser um link simbólico")
    root.mkdir(exist_ok=True)
    if not root.is_dir():
        raise ValueError("O destino de fontes não é uma pasta")
    return root


def _read_supported_source(path: Path) -> tuple[bytes, str, str]:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Fonte local ausente ou inválida: {path}")
    source_format = SUPPORTED_SUFFIXES.get(path.suffix.lower())
    if source_format is None:
        raise ValueError("Formato não suportado; forneça texto UTF-8 (.txt) ou Markdown (.md/.markdown)")
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("A fonte não é texto UTF-8 válido; nenhuma extração foi registrada") from exc
    if not text.strip():
        raise ValueError("A fonte local não pode estar vazia")
    return raw, text, source_format


def _validate_source_metadata(metadata: Any, directory_name: str, study_id: str) -> None:
    if (
        not isinstance(metadata, dict)
        or not SOURCE_FIELDS.issubset(metadata)
        or set(metadata) - SOURCE_FIELDS != (OPTIONAL_SOURCE_FIELDS if "derivation" in metadata else set())
    ):
        raise ValueError(f"Metadados inválidos para {directory_name}")
    text_fields = (
        "study_id",
        "source_id",
        "work_id",
        "title",
        "language",
        "format",
        "input_filename",
        "stored_relative_path",
        "content_sha256",
        "notice",
    )
    if any(not isinstance(metadata[field], str) or not metadata[field].strip() for field in text_fields):
        raise ValueError(f"Metadados inválidos para {directory_name}")
    if metadata["schema_version"] != SOURCE_SCHEMA_VERSION:
        raise ValueError(f"Versão de fonte não suportada em {directory_name}")
    if metadata["study_id"] != study_id or metadata["source_id"] != directory_name:
        raise ValueError(f"Identidade de fonte inválida em {directory_name}")
    if metadata["format"] not in {"text", "markdown"}:
        raise ValueError(f"Formato registrado inválido em {directory_name}")
    digest = metadata["content_sha256"]
    if len(digest) != 64 or any(character not in "0123456789abcdef" for character in digest):
        raise ValueError(f"Hash registrado inválido em {directory_name}")

    variant = metadata["variant"]
    if not isinstance(variant, dict) or set(variant) != {"kind", "related_source_id"}:
        raise ValueError(f"Relação de versão inválida em {directory_name}")
    kind = variant["kind"]
    related = variant["related_source_id"]
    if kind not in {"original", "version", "translation"}:
        raise ValueError(f"Relação de versão inválida em {directory_name}")
    if kind == "original" and related is not None:
        raise ValueError(f"Relação de versão inválida em {directory_name}")
    if kind != "original" and (not isinstance(related, str) or not related):
        raise ValueError(f"Relação de versão inválida em {directory_name}")

    access = metadata["access"]
    if not isinstance(access, dict) or set(access) not in (ACCESS_FIELDS, ACCESS_FIELDS | {"evidence"}):
        raise ValueError(f"Acesso registrado inválido em {directory_name}")
    if "evidence" in access and (
        access.get("scope") != "full_text"
        or not isinstance(access["evidence"], dict)
        or access["evidence"].get("kind") not in EVIDENCE_KINDS
    ):
        raise ValueError(f"Evidência de acesso inválida em {directory_name}")
    if access["scope"] not in {"full_text", "abstract", "excerpt"}:
        raise ValueError(f"Acesso registrado inválido em {directory_name}")
    if not isinstance(access["observed_at"], str) or not access["observed_at"]:
        raise ValueError(f"Acesso registrado inválido em {directory_name}")
    for field in ("read_bytes", "unicode_characters", "line_count"):
        value = access[field]
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ValueError(f"Acesso registrado inválido em {directory_name}")

    extraction = metadata["extraction"]
    extraction_fields = {"status", "encoding", "locator_scheme", "limitations"}
    if not isinstance(extraction, dict) or set(extraction) != extraction_fields:
        raise ValueError(f"Extração registrada inválida em {directory_name}")
    if (
        extraction["status"] != "available"
        or extraction["encoding"] != "utf-8"
        or extraction["locator_scheme"] != "line"
        or not isinstance(extraction["limitations"], dict)
        or set(extraction["limitations"]) != {"ocr", "tables", "pagination"}
    ):
        raise ValueError(f"Extração registrada inválida em {directory_name}")

    derivation = metadata.get("derivation")
    if derivation is not None:
        expected = {
            "kind",
            "source_artifact",
            "source_sha256",
            "conversion_profile_sha256",
            "diagnostics",
        }
        if not isinstance(derivation, dict) or set(derivation) != expected:
            raise ValueError(f"Derivação inválida em {directory_name}")
        if derivation.get("kind") != "pdf_to_markdown":
            raise ValueError(f"Derivação inválida em {directory_name}")
        for field in ("source_artifact", "source_sha256", "conversion_profile_sha256"):
            if not isinstance(derivation.get(field), str) or not derivation[field]:
                raise ValueError(f"Derivação inválida em {directory_name}")
        if not isinstance(derivation.get("diagnostics"), dict):
            raise ValueError(f"Derivação inválida em {directory_name}")


def _load_sources(study_directory: Path, study_id: str) -> list[dict[str, Any]]:
    root = _source_root(study_directory)
    sources: list[dict[str, Any]] = []
    for directory in sorted(root.glob("fonte-*")):
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError("Entrada inválida na pasta de fontes")
        metadata_path = directory / "metadata.json"
        if metadata_path.is_symlink() or not metadata_path.is_file():
            raise ValueError(f"Metadados ausentes para {directory.name}")
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"Metadados inválidos para {directory.name}") from exc
        _validate_source_metadata(metadata, directory.name, study_id)
        relative = metadata["stored_relative_path"]
        stored_path = study_directory / relative
        if (
            stored_path.is_symlink()
            or not stored_path.is_file()
            or stored_path.resolve().parent != directory.resolve()
        ):
            raise ValueError(f"Original armazenado inválido em {directory.name}")
        digest = metadata.get("content_sha256")
        if digest != hashlib.sha256(stored_path.read_bytes()).hexdigest():
            raise ValueError(f"O original armazenado diverge do hash em {directory.name}")
        sources.append(metadata)
    return sources


def command_source_add(args: argparse.Namespace) -> None:
    study_directory, _ = load_record(Path(args.workspace).resolve(), args.study)
    provided_path = Path(args.file)
    raw, text, source_format = _read_supported_source(provided_path)
    input_path = provided_path.resolve()
    root = _source_root(study_directory)
    sources = _load_sources(study_directory, args.study)
    related: dict[str, Any] | None = None
    if args.variant == "original":
        if args.related_source is not None:
            raise ValueError("Uma fonte original não recebe --related-source")
    else:
        if args.related_source is None:
            raise ValueError("Versão ou tradução exige --related-source")
        related = next(
            (item for item in sources if item["source_id"] == args.related_source), None
        )
        if related is None:
            raise ValueError("Fonte relacionada inexistente neste estudo")
        if related["work_id"] != args.work_id:
            raise ValueError("Versão ou tradução deve conservar o work_id da obra relacionada")

    digest = hashlib.sha256(raw).hexdigest()
    derivation = getattr(args, "_corpus_derivation", None)
    evidence = None
    if args.access == "full_text":
        for source in sources:
            if source["content_sha256"] == digest and source["access"]["scope"] in {"abstract", "excerpt"}:
                raise ValueError(
                    f"Os mesmos bytes já estão registrados como {source['access']['scope']} em {source['source_id']}; "
                    "resumo ou excerto não passa a texto integral por novo rótulo"
                )
        evidence = full_text_evidence(text, derivation)
    identity = {
        "work_id": args.work_id,
        "title": args.title,
        "language": args.language,
        "content_sha256": digest,
        "access_scope": args.access,
        "variant_kind": args.variant,
        "related_source_id": args.related_source,
        "derivation": getattr(args, "_corpus_derivation", None),
    }
    for source in sources:
        existing_identity = {
            "work_id": source["work_id"],
            "title": source["title"],
            "language": source["language"],
            "content_sha256": source["content_sha256"],
            "access_scope": source["access"]["scope"],
            "variant_kind": source["variant"]["kind"],
            "related_source_id": source["variant"]["related_source_id"],
            "derivation": source.get("derivation"),
        }
        if existing_identity == identity:
            evidence_added = False
            if evidence is not None and "evidence" not in source["access"]:
                source["access"]["evidence"] = evidence
                metadata_path = root / source["source_id"] / "metadata.json"
                metadata_path.write_text(json.dumps(source, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                evidence_added = True
            print(json.dumps({"created": False, "evidence_added": evidence_added, "source": source}, ensure_ascii=False))
            return

    source_id = f"fonte-{uuid.uuid4()}"
    source_directory = root / source_id
    source_directory.mkdir()
    stored_name = f"original{input_path.suffix.lower()}"
    stored_path = source_directory / stored_name
    metadata_path = source_directory / "metadata.json"
    relative_path = stored_path.relative_to(study_directory).as_posix()
    extraction = getattr(args, "_corpus_extraction", None)
    if extraction is None:
        extraction = {
            "status": "available",
            "encoding": "utf-8",
            "locator_scheme": "line",
            "limitations": {
                "ocr": "not_performed",
                "tables": "structure_not_validated",
                "pagination": "source_pages_unavailable; use stored line locators",
            },
        }
    metadata: dict[str, Any] = {
        "schema_version": SOURCE_SCHEMA_VERSION,
        "study_id": args.study,
        "source_id": source_id,
        "work_id": args.work_id,
        "title": args.title,
        "language": args.language,
        "format": source_format,
        "variant": {"kind": args.variant, "related_source_id": args.related_source},
        "input_filename": input_path.name,
        "stored_relative_path": relative_path,
        "content_sha256": digest,
        "access": {
            "scope": args.access,
            "observed_at": now(),
            "read_bytes": len(raw),
            "unicode_characters": len(text),
            "line_count": len(text.splitlines()),
        },
        "extraction": extraction,
        "notice": (
            "Estrutura e identidade registradas; o JSON não certifica qualidade, "
            "apoio semântico, autoria, originalidade ou validade científica."
        ),
    }
    if evidence is not None:
        metadata["access"]["evidence"] = evidence
    if derivation is not None:
        metadata["derivation"] = derivation
    try:
        stored_path.write_bytes(raw)
        metadata_path.write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    except BaseException:
        metadata_path.unlink(missing_ok=True)
        stored_path.unlink(missing_ok=True)
        source_directory.rmdir()
        raise
    print(json.dumps({"created": True, "source": metadata}, ensure_ascii=False))


def _required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Texto ausente ou vazio em {field}")
    return value


def _assessment_item(value: Any, field: str) -> dict[str, str]:
    if not isinstance(value, dict) or set(value) != {"status", "text"}:
        raise ValueError(f"Avaliação inválida em assessment.{field}")
    status = value["status"]
    if not isinstance(status, str) or status not in {"examined", "not_examined"}:
        raise ValueError(f"Estado inválido em assessment.{field}")
    return {"status": status, "text": _required_text(value["text"], f"assessment.{field}.text")}


def _validated_assessment(value: Any, access_scope: str) -> dict[str, Any]:
    expected = {"relevance", "method", "limitations", "quality_status"}
    if not isinstance(value, dict) or set(value) != expected:
        raise ValueError("Assessment deve separar pertinência, método, limites e estado de qualidade")
    quality_status = value["quality_status"]
    if not isinstance(quality_status, str) or quality_status not in {"provisional", "assessed"}:
        raise ValueError("Estado de qualidade inválido")
    if access_scope != "full_text" and quality_status != "provisional":
        raise ValueError("Qualidade deve permanecer provisória sem acesso ao texto integral")
    return {
        "relevance": _assessment_item(value["relevance"], "relevance"),
        "method": _assessment_item(value["method"], "method"),
        "limitations": _assessment_item(value["limitations"], "limitations"),
        "quality_status": quality_status,
    }


def _validated_passage(value: Any, stored_text: str) -> dict[str, Any] | None:
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != {"text", "start_line", "end_line"}:
        raise ValueError("Passagem deve conter texto e intervalo de linhas")
    literal = _required_text(value["text"], "passage.text")
    start = value["start_line"]
    end = value["end_line"]
    if (
        not isinstance(start, int)
        or isinstance(start, bool)
        or not isinstance(end, int)
        or isinstance(end, bool)
        or start < 1
        or end < start
    ):
        raise ValueError("Intervalo de linhas inválido")
    lines = stored_text.splitlines()
    if end > len(lines):
        raise ValueError("Localizador excede a extensão da fonte armazenada")
    located = "\n".join(lines[start - 1 : end])
    if literal not in located:
        raise ValueError("Trecho literal não ocorre no intervalo informado da fonte armazenada")
    return {
        "text": literal,
        "start_line": start,
        "end_line": end,
        "locator_status": "verified_against_ingested_text",
    }


def _load_note_payload(path: Path) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Arquivo de fichamento ausente ou inválido: {path}")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Arquivo de fichamento deve ser JSON UTF-8 válido") from exc
    return validate_note_payload(payload)


def _validated_purpose(payload: dict[str, Any]) -> str:
    purpose = payload.get("purpose", "claim_examination")
    if not isinstance(purpose, str) or purpose not in NOTE_PURPOSES:
        raise ValueError("Propósito de fichamento inválido")
    if purpose == "claim_examination" and "reconstruction" in payload:
        raise ValueError("O bloco reconstruction pertence somente ao fichamento de reconstrução")
    if purpose == "author_reconstruction" and "reconstruction" not in payload:
        raise ValueError("Fichamento de reconstrução exige o bloco reconstruction")
    return purpose


def _validated_reconstruction(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) not in (RECONSTRUCTION_FIELDS, RECONSTRUCTION_FIELDS | {"translation"}):
        raise ValueError("Bloco reconstruction inválido")
    sequence = value["sequence"]
    if not isinstance(sequence, int) or isinstance(sequence, bool) or sequence < 1:
        raise ValueError("Sequência inválida em reconstruction.sequence")
    page = value["page"]
    if page is not None:
        page = _required_text(page, "reconstruction.page")
    added = value["added_in_full_reading"]
    if not isinstance(added, bool):
        raise ValueError("reconstruction.added_in_full_reading deve ser booleano")
    validated = {
        "document_id": _required_text(value["document_id"], "reconstruction.document_id"),
        "sequence": sequence,
        "section": _required_text(value["section"], "reconstruction.section"),
        "page": page,
        "added_in_full_reading": added,
    }
    if "translation" in value:
        # Tradução do trecho em língua estrangeira; a passagem continua literal no original.
        validated["translation"] = _required_text(value["translation"], "reconstruction.translation")
    return validated


def command_source_note(args: argparse.Namespace) -> None:
    payload = _load_note_payload(Path(args.note_file))
    note = record_note(Path(args.workspace), args.study, payload)
    print(json.dumps({"created": True, "note": note}, ensure_ascii=False))


def validate_note_payload(payload: Any) -> dict[str, Any]:
    """Confere a forma pública do fichamento antes de ler estudo ou fonte."""
    expected = {
        "source_id",
        "source_sha256",
        "claim",
        "support",
        "passage",
        "source_position",
        "interpretation",
        "hypothesis",
        "assessment",
    }
    if not isinstance(payload, dict):
        raise ValueError("Fichamento não corresponde ao contrato público")
    keys = set(payload)
    if keys != expected and keys != expected | {"purpose"} and keys != expected | {"purpose", "reconstruction"}:
        raise ValueError("Fichamento não corresponde ao contrato público")
    return payload


def record_note(workspace: Path, study_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Valida e grava um fichamento; devolve o registro imutável criado."""
    payload = validate_note_payload(payload)
    study_directory, _ = load_record(workspace.resolve(), study_id)
    sources = _load_sources(study_directory, study_id)
    args = argparse.Namespace(study=study_id)
    source_id = _required_text(payload["source_id"], "source_id")
    source = next((item for item in sources if item["source_id"] == source_id), None)
    if source is None:
        raise ValueError("Fonte do fichamento inexistente neste estudo")
    source_sha256 = _required_text(payload["source_sha256"], "source_sha256")
    if source_sha256 != source["content_sha256"]:
        raise ValueError("O fichamento não corresponde à versão armazenada da fonte")
    support = payload["support"]
    if not isinstance(support, str) or support not in SUPPORT_STATES:
        raise ValueError("Estado de apoio inválido")
    stored_path = study_directory / source["stored_relative_path"]
    stored_text = stored_path.read_text(encoding="utf-8")
    passage = _validated_passage(payload["passage"], stored_text)
    if passage is None and support != "not_checked":
        raise ValueError("Apoio diferente de not_checked exige passagem localizada")
    hypothesis = payload["hypothesis"]
    if hypothesis is not None:
        hypothesis = _required_text(hypothesis, "hypothesis")
    purpose = _validated_purpose(payload)
    reconstruction = None
    if purpose == "author_reconstruction":
        # O fichamento de reconstrução descreve o passo do raciocínio do autor.
        # Resumo e excerto servem só à triagem: não sustentam essa reconstrução.
        if source["access"]["scope"] != "full_text":
            raise ValueError(
                "Fichamento de reconstrução exige texto integral; fonte com resumo ou excerto não é fichada"
            )
        problem = full_text_evidence_problem(source)
        if problem:
            raise ValueError(f"Fichamento de reconstrução exige texto integral comprovado: {problem}")
        if passage is None or support != "direct":
            raise ValueError(
                "Fichamento de reconstrução exige passagem literal localizada e apoio direct ao passo descrito"
            )
        if hypothesis is not None:
            raise ValueError("Fichamento de reconstrução não registra hipótese sobre o artigo")
        if isinstance(payload["assessment"], dict) and isinstance(
            payload["assessment"].get("relevance"), dict
        ) and payload["assessment"]["relevance"].get("status") != "not_examined":
            raise ValueError(
                "Fichamento de reconstrução não examina pertinência ao artigo; use relevance not_examined"
            )
        reconstruction = _validated_reconstruction(payload["reconstruction"])
    if purpose == "author_reconstruction":
        notice = (
            "O localizador literal foi conferido; claim descreve o passo do raciocínio do autor "
            "e o apoio direct qualifica somente essa atribuição, não afirmação do artigo; "
            "o JSON não certifica a leitura."
        )
    elif passage is None:
        notice = (
            "Nenhuma passagem foi conferida; o apoio permanece not_checked; "
            "interpretação e avaliação são julgamentos acadêmicos registrados, "
            "não certificados pelo JSON."
        )
    else:
        notice = (
            "O localizador literal foi conferido; apoio, interpretação e avaliação são "
            "julgamentos acadêmicos registrados, não certificados pelo JSON."
        )
    note_id = f"fichamento-{uuid.uuid4()}"
    note: dict[str, Any] = {
        "schema_version": NOTE_SCHEMA_VERSION,
        "study_id": args.study,
        "note_id": note_id,
        "source_id": source_id,
        "source_sha256": source_sha256,
        "source_reference": {
            "work_id": source["work_id"],
            "title": source["title"],
            "language": source["language"],
            "stored_relative_path": source["stored_relative_path"],
            "access": source["access"],
        },
        "claim": _required_text(payload["claim"], "claim"),
        "support": support,
        "passage": passage,
        "source_position": _required_text(payload["source_position"], "source_position"),
        "interpretation": _required_text(payload["interpretation"], "interpretation"),
        "hypothesis": hypothesis,
        "assessment": _validated_assessment(payload["assessment"], source["access"]["scope"]),
        "field_origins": {
            "passage": "source_literal",
            "source_position": "model_derived",
            "interpretation": "model_derived",
            "hypothesis": "model_proposal",
            "assessment": "model_derived",
        },
        "recorded_at": now(),
        "notice": notice,
    }
    if "purpose" in payload:
        note["purpose"] = purpose
    if reconstruction is not None:
        note["reconstruction"] = reconstruction
        note["field_origins"]["claim"] = "model_derived"
        note["field_origins"]["reconstruction"] = "model_derived"
    notes_directory = study_directory / "fichamentos"
    if notes_directory.is_symlink():
        raise ValueError("A pasta de fichamentos não pode ser um link simbólico")
    notes_directory.mkdir(exist_ok=True)
    if not notes_directory.is_dir():
        raise ValueError("O destino de fichamentos não é uma pasta")
    note_path = notes_directory / f"{note_id}.json"
    with note_path.open("x", encoding="utf-8") as handle:
        json.dump(note, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    return note


def add_commands(subparsers: Any) -> None:
    addition = subparsers.add_parser(
        "source-add", description="Preserva uma fonte local de texto ou Markdown no estudo."
    )
    addition.add_argument("--workspace", required=True)
    addition.add_argument("--study", required=True)
    addition.add_argument("--file", required=True)
    addition.add_argument("--work-id", required=True, type=nonempty_text)
    addition.add_argument("--title", required=True, type=nonempty_text)
    addition.add_argument("--language", required=True, type=nonempty_text)
    addition.add_argument("--access", choices=("full_text", "abstract", "excerpt"), required=True)
    addition.add_argument(
        "--variant", choices=("original", "version", "translation"), default="original"
    )
    addition.add_argument("--related-source")
    addition.set_defaults(handler=command_source_add)

    note = subparsers.add_parser(
        "source-note", description="Registra um fichamento produzido sobre uma fonte preservada."
    )
    note.add_argument("--workspace", required=True)
    note.add_argument("--study", required=True)
    note.add_argument("--note-file", required=True)
    note.set_defaults(handler=command_source_note)


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description="Registra fontes e fichamentos locais por estudo.")
    commands = root.add_subparsers(dest="command", required=True)
    add_commands(commands)
    return root


def main() -> int:
    args = parser().parse_args()
    try:
        args.handler(args)
    except (OSError, ValueError) as error:
        print(f"erro: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
