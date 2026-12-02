"""Registro local de unidades argumentativas redigidas, editadas ou traduzidas."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any

from academic_research.__main__ import load_record, now


WRITING_SCHEMA_VERSION = 1
OPERATIONS = {"draft", "edit", "translate"}
AUTHORIZED_CHANGES = {"drafting", "language_edit", "translation"}
OPERATION_SCOPE = {
    "draft": "drafting",
    "edit": "language_edit",
    "translate": "translation",
}
SUPPORT_STATES = {"direct", "partial", "contextual", "contrary", "not_checked"}
PROPOSAL_KINDS = {"thesis", "method", "result", "conclusion"}
MEANING_STATES = {"aligned", "pending_evidence", "substantive_change_proposed"}
INPUT_FIELDS = {
    "schema_version",
    "study_version",
    "argument",
    "unit_key",
    "operation",
    "supersedes",
    "translation_of",
    "section",
    "adjacent_context",
    "editorial_scope",
    "language",
    "text",
    "claim_ids",
    "evidence_uses",
    "results",
    "bibliography",
    "pending_citations",
    "technical_terms",
    "qualifications",
    "substantive_proposals",
    "meaning_review",
    "comparison",
    "roast_application",
    "ai_assistance",
}


def _required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Texto vazio ou inválido em {field}")
    return value


def _optional_text(value: Any, field: str) -> str | None:
    if value is None:
        return None
    return _required_text(value, field)


def _integer(value: Any, field: str, minimum: int = 1) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        raise ValueError(f"Inteiro inválido em {field}")
    return value


def _prefixed_uuid(value: Any, prefix: str, field: str) -> str:
    if not isinstance(value, str) or not value.startswith(prefix):
        raise ValueError(f"Identificador inválido em {field}")
    raw = value.removeprefix(prefix)
    try:
        parsed = uuid.UUID(raw)
    except ValueError as exc:
        raise ValueError(f"Identificador inválido em {field}") from exc
    if str(parsed) != raw:
        raise ValueError(f"Identificador inválido em {field}")
    return value


def _load_json(path: Path, label: str) -> Any:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{label} ausente ou inválido: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{label} deve ser JSON UTF-8 válido") from exc


def _valid_sha256(value: Any, field: str) -> str:
    text = _required_text(value, field)
    if len(text) != 64 or any(character not in "0123456789abcdef" for character in text):
        raise ValueError(f"SHA-256 inválido em {field}")
    return text


def _load_note(
    study_directory: Path, study_id: str, note_id: str
) -> dict[str, Any]:
    _prefixed_uuid(note_id, "fichamento-", "note_id")
    note = _load_json(study_directory / "fichamentos" / f"{note_id}.json", "Fichamento")
    if not isinstance(note, dict):
        raise ValueError(f"Fichamento inválido: {note_id}")
    if (
        note.get("schema_version") != 1
        or note.get("study_id") != study_id
        or note.get("note_id") != note_id
    ):
        raise ValueError(f"Identidade de fichamento inválida: {note_id}")
    source_id = _prefixed_uuid(note.get("source_id"), "fonte-", f"{note_id}.source_id")
    source_hash = _valid_sha256(note.get("source_sha256"), f"{note_id}.source_sha256")
    if note.get("support") not in SUPPORT_STATES:
        raise ValueError(f"Estado de apoio inválido no fichamento: {note_id}")
    reference = note.get("source_reference")
    reference_fields = {"work_id", "title", "language", "stored_relative_path", "access"}
    if not isinstance(reference, dict) or set(reference) != reference_fields:
        raise ValueError(f"Referência de fonte inválida no fichamento: {note_id}")
    for field in ("work_id", "title", "language", "stored_relative_path"):
        _required_text(reference[field], f"{note_id}.source_reference.{field}")
    passage = note.get("passage")
    passage_fields = {"text", "start_line", "end_line", "locator_status"}
    if not isinstance(passage, dict) or set(passage) != passage_fields:
        raise ValueError(f"Passagem inválida no fichamento: {note_id}")
    start_line = _integer(passage["start_line"], f"{note_id}.passage.start_line")
    end_line = _integer(passage["end_line"], f"{note_id}.passage.end_line")
    if end_line < start_line:
        raise ValueError(f"Passagem inválida no fichamento: {note_id}")
    metadata = _load_json(
        study_directory / "fontes" / source_id / "metadata.json",
        "Metadados da fonte",
    )
    if (
        not isinstance(metadata, dict)
        or metadata.get("schema_version") != 1
        or metadata.get("study_id") != study_id
        or metadata.get("source_id") != source_id
        or metadata.get("content_sha256") != source_hash
        or metadata.get("stored_relative_path") != reference["stored_relative_path"]
        or metadata.get("work_id") != reference["work_id"]
        or metadata.get("title") != reference["title"]
        or metadata.get("language") != reference["language"]
        or not isinstance(metadata.get("access"), dict)
        or not isinstance(reference["access"], dict)
        or metadata["access"].get("scope") != reference["access"].get("scope")
    ):
        raise ValueError(f"Identidade da fonte diverge do fichamento: {note_id}")
    stored = study_directory / reference["stored_relative_path"]
    source_directory = study_directory / "fontes" / source_id
    if (
        stored.is_symlink()
        or not stored.is_file()
        or stored.resolve().parent != source_directory.resolve()
        or hashlib.sha256(stored.read_bytes()).hexdigest() != source_hash
    ):
        raise ValueError(f"Cópia da fonte diverge do fichamento: {note_id}")
    return note


def _load_active_argument(
    study_directory: Path, study_id: str, study_version: int
) -> tuple[dict[str, Any], dict[str, Any]]:
    root = study_directory / "argumentos"
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Pasta de argumentos ausente ou inválida")
    registry = _load_json(root / "registro.json", "Registro de argumentos")
    required = {
        "schema_version",
        "study_id",
        "version",
        "current_argument_id",
        "history",
        "events",
        "notice",
    }
    if (
        not isinstance(registry, dict)
        or set(registry) != required
        or registry.get("schema_version") != 1
        or registry.get("study_id") != study_id
    ):
        raise ValueError("Registro de argumentos inválido")
    version = _integer(registry.get("version"), "argumentos.version")
    current_id = _prefixed_uuid(
        registry.get("current_argument_id"), "argumento-", "argumentos.current_argument_id"
    )
    snapshot = _load_json(
        root / "versoes" / f"{version:06d}.json",
        "Snapshot do registro de argumentos",
    )
    if snapshot != registry:
        raise ValueError("O registro de argumentos diverge de seu snapshot")
    argument = _load_json(root / f"{current_id}.json", "Argumento ativo")
    if (
        not isinstance(argument, dict)
        or argument.get("schema_version") != 1
        or argument.get("study_id") != study_id
        or argument.get("study_version") != study_version
        or argument.get("argument_id") != current_id
        or argument.get("argument_version") != version
        or not isinstance(argument.get("claims"), list)
        or not isinstance(argument.get("sections"), list)
    ):
        raise ValueError("Identidade ou versão do argumento ativo inválida")
    return registry, argument


def _validate_argument_reference(value: Any, argument: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != {"argument_id", "argument_version"}:
        raise ValueError("Referência ao argumento inválida")
    if (
        value["argument_id"] != argument["argument_id"]
        or value["argument_version"] != argument["argument_version"]
    ):
        raise ValueError("A unidade deve usar o argumento atualmente ativo")
    return {
        "argument_id": value["argument_id"],
        "argument_version": value["argument_version"],
    }


def _validate_section(value: Any, argument: dict[str, Any], unit_key: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("Referência à seção inválida")
    section = next(
        (
            item
            for item in argument["sections"]
            if isinstance(item, dict) and item.get("section_id") == unit_key
        ),
        None,
    )
    if section is None or value != section:
        raise ValueError("A função da unidade diverge do roteiro argumentativo ativo")
    return value


def _validate_scope(value: Any, operation: str) -> dict[str, Any]:
    fields = {
        "requested_operation",
        "authorized_changes",
        "substantive_changes",
        "roast_findings",
    }
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError("Escopo editorial inválido")
    changes = value["authorized_changes"]
    if (
        value["requested_operation"] != operation
        or not isinstance(changes, list)
        or len(changes) != len(set(changes))
        or any(item not in AUTHORIZED_CHANGES for item in changes)
        or OPERATION_SCOPE[operation] not in changes
        or value["substantive_changes"] != "proposals_only"
        or value["roast_findings"] != "route_to_ticket_12"
    ):
        raise ValueError("A operação excede ou contradiz o escopo editorial informado")
    return value


def _validate_language(value: Any, operation: str) -> dict[str, str]:
    if not isinstance(value, dict) or set(value) != {"source", "target"}:
        raise ValueError("Relação de idioma inválida")
    source = _required_text(value["source"], "language.source")
    target = _required_text(value["target"], "language.target")
    if operation == "translate" and source == target:
        raise ValueError("Tradução exige idiomas de origem e destino distintos")
    if operation != "translate" and source != target:
        raise ValueError("Rascunho ou edição não pode declarar tradução")
    return {"source": source, "target": target}


def _claims(argument: dict[str, Any]) -> dict[str, dict[str, Any]]:
    claims: dict[str, dict[str, Any]] = {}
    for item in argument["claims"]:
        if not isinstance(item, dict):
            raise ValueError("Afirmação inválida no argumento ativo")
        claim_id = _required_text(item.get("claim_id"), "argument.claim_id")
        if claim_id in claims or not isinstance(item.get("evidence"), list):
            raise ValueError("Afirmação inválida no argumento ativo")
        claims[claim_id] = item
    return claims


def _validate_claim_ids(
    value: Any, claims: dict[str, dict[str, Any]], section: dict[str, Any]
) -> list[str]:
    if (
        not isinstance(value, list)
        or not value
        or not all(isinstance(item, str) and item in claims for item in value)
        or len(value) != len(set(value))
        or section["main_claim_id"] not in value
    ):
        raise ValueError("Afirmações da unidade são inválidas")
    return value


def _validate_evidence_uses(
    value: Any,
    claim_ids: list[str],
    claims: dict[str, dict[str, Any]],
    study_directory: Path,
    study_id: str,
    notes: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    fields = {
        "use_id",
        "claim_id",
        "citation_id",
        "note_id",
        "source_id",
        "source_sha256",
        "support",
        "locator",
    }
    if not isinstance(value, list):
        raise ValueError("Usos de evidência devem formar uma lista")
    validated: list[dict[str, Any]] = []
    use_ids: set[str] = set()
    for index, item in enumerate(value):
        if not isinstance(item, dict) or set(item) != fields:
            raise ValueError(f"Uso de evidência inválido em evidence_uses[{index}]")
        use_id = _required_text(item["use_id"], f"evidence_uses[{index}].use_id")
        if use_id in use_ids:
            raise ValueError(f"Uso de evidência repetido: {use_id}")
        use_ids.add(use_id)
        claim_id = item["claim_id"]
        if claim_id not in claim_ids:
            raise ValueError(f"Afirmação inexistente em evidence_uses[{index}]")
        citation_id = _required_text(
            item["citation_id"], f"evidence_uses[{index}].citation_id"
        )
        note_id = _required_text(item["note_id"], f"evidence_uses[{index}].note_id")
        note = notes.get(note_id)
        if note is None:
            note = _load_note(study_directory, study_id, note_id)
            notes[note_id] = note
        identity = {
            "note_id": note["note_id"],
            "source_id": note["source_id"],
            "source_sha256": note["source_sha256"],
            "support": note["support"],
        }
        if any(item[field] != expected for field, expected in identity.items()):
            raise ValueError(f"A evidência diverge do fichamento em evidence_uses[{index}]")
        # Resumo e excerto servem à triagem; a afirmação escrita só se apoia em
        # passagem de texto integral. O restante vai para pending_citations.
        if note["source_reference"]["access"].get("scope") != "full_text":
            raise ValueError(
                f"Fichamento sem texto integral não sustenta afirmação em evidence_uses[{index}]; "
                "registre a necessidade em pending_citations"
            )
        # O rótulo não basta: a fonte precisa da evidência observável de texto
        # integral gravada em access.evidence.
        from academic_research.sources import full_text_evidence_problem

        source_metadata = _load_json(
            study_directory / "fontes" / note["source_id"] / "metadata.json", "Metadados da fonte"
        )
        problem = full_text_evidence_problem(source_metadata if isinstance(source_metadata, dict) else {})
        if problem:
            raise ValueError(
                f"Fichamento sem texto integral comprovado não sustenta afirmação em evidence_uses[{index}]: "
                f"{problem}; enquanto isso, registre a necessidade em pending_citations"
            )
        claim_evidence = claims[claim_id]["evidence"]
        if not any(
            isinstance(reference, dict)
            and all(reference.get(field) == expected for field, expected in identity.items())
            for reference in claim_evidence
        ):
            raise ValueError(f"A evidência não sustenta a relação registrada para {claim_id}")
        locator = item["locator"]
        if not isinstance(locator, dict) or set(locator) != {"start_line", "end_line"}:
            raise ValueError(f"Localizador inválido em evidence_uses[{index}]")
        start_line = _integer(locator["start_line"], f"evidence_uses[{index}].start_line")
        end_line = _integer(locator["end_line"], f"evidence_uses[{index}].end_line")
        passage = note["passage"]
        if start_line != passage["start_line"] or end_line != passage["end_line"]:
            raise ValueError(f"Localizador diverge do fichamento em evidence_uses[{index}]")
        validated.append(
            {
                "use_id": use_id,
                "claim_id": claim_id,
                "citation_id": citation_id,
                **identity,
                "locator": {"start_line": start_line, "end_line": end_line},
            }
        )
    return validated


def _validate_bibliography(
    value: Any,
    evidence_uses: list[dict[str, Any]],
    study_directory: Path,
    study_id: str,
    notes: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    fields = {
        "citation_id",
        "note_id",
        "source_id",
        "source_sha256",
        "work_id",
        "title",
        "language",
    }
    if not isinstance(value, list):
        raise ValueError("Bibliografia deve formar uma lista")
    validated: list[dict[str, Any]] = []
    citation_ids: set[str] = set()
    note_ids: set[str] = set()
    for index, item in enumerate(value):
        if not isinstance(item, dict) or set(item) != fields:
            raise ValueError(f"Referência inválida em bibliography[{index}]")
        citation_id = _required_text(item["citation_id"], f"bibliography[{index}].citation_id")
        note_id = _required_text(item["note_id"], f"bibliography[{index}].note_id")
        if citation_id in citation_ids or note_id in note_ids:
            raise ValueError("Referência bibliográfica repetida")
        citation_ids.add(citation_id)
        note_ids.add(note_id)
        note = notes.get(note_id)
        if note is None:
            note = _load_note(study_directory, study_id, note_id)
            notes[note_id] = note
        reference = note["source_reference"]
        expected = {
            "citation_id": citation_id,
            "note_id": note_id,
            "source_id": note["source_id"],
            "source_sha256": note["source_sha256"],
            "work_id": reference["work_id"],
            "title": reference["title"],
            "language": reference["language"],
        }
        if item != expected:
            raise ValueError(f"A bibliografia diverge do fichamento em bibliography[{index}]")
        validated.append(expected)
    used_citations = {item["citation_id"] for item in evidence_uses}
    if citation_ids != used_citations:
        raise ValueError("A bibliografia deve corresponder exatamente às evidências citadas")
    evidence_by_citation: dict[str, tuple[str, str, str]] = {}
    for use in evidence_uses:
        identity = (use["note_id"], use["source_id"], use["source_sha256"])
        previous_identity = evidence_by_citation.setdefault(use["citation_id"], identity)
        if previous_identity != identity:
            raise ValueError("Um citation_id não pode apontar para evidências distintas")
    for reference in validated:
        identity = (
            reference["note_id"],
            reference["source_id"],
            reference["source_sha256"],
        )
        if evidence_by_citation[reference["citation_id"]] != identity:
            raise ValueError(
                "O citation_id da bibliografia diverge da identidade da evidência citada"
            )
    return validated


def _validate_results(
    value: Any, study_directory: Path
) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise ValueError("Resultados devem formar uma lista")
    validated: list[dict[str, Any]] = []
    result_ids: set[str] = set()
    for index, item in enumerate(value):
        if not isinstance(item, dict) or set(item) != {"result_id", "statement", "artifact"}:
            raise ValueError(f"Resultado inválido em results[{index}]")
        result_id = _required_text(item["result_id"], f"results[{index}].result_id")
        if result_id in result_ids:
            raise ValueError(f"Resultado repetido: {result_id}")
        result_ids.add(result_id)
        statement = _required_text(item["statement"], f"results[{index}].statement")
        artifact = item["artifact"]
        if not isinstance(artifact, dict) or set(artifact) != {
            "relative_path",
            "sha256",
            "version",
        }:
            raise ValueError(f"Proveniência inválida em results[{index}]")
        relative = _required_text(
            artifact["relative_path"], f"results[{index}].artifact.relative_path"
        )
        path = study_directory / relative
        if (
            Path(relative).is_absolute()
            or path.is_symlink()
            or not path.is_file()
            or not path.resolve().is_relative_to(study_directory.resolve())
        ):
            raise ValueError(f"Artefato de resultado ausente ou inválido: {relative}")
        digest = _valid_sha256(artifact["sha256"], f"results[{index}].artifact.sha256")
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"O resultado diverge do hash registrado: {result_id}")
        validated.append(
            {
                "result_id": result_id,
                "statement": statement,
                "artifact": {
                    "relative_path": relative,
                    "sha256": digest,
                    "version": _required_text(
                        artifact["version"], f"results[{index}].artifact.version"
                    ),
                },
            }
        )
    return validated


def _validate_pending(value: Any, claim_ids: list[str]) -> list[dict[str, str]]:
    fields = {"pending_id", "claim_id", "need", "reason", "status"}
    if not isinstance(value, list):
        raise ValueError("Pendências de citação devem formar uma lista")
    validated: list[dict[str, str]] = []
    pending_ids: set[str] = set()
    for index, item in enumerate(value):
        if not isinstance(item, dict) or set(item) != fields:
            raise ValueError(f"Pendência inválida em pending_citations[{index}]")
        pending_id = _required_text(
            item["pending_id"], f"pending_citations[{index}].pending_id"
        )
        if pending_id in pending_ids or item["claim_id"] not in claim_ids:
            raise ValueError(f"Pendência inválida em pending_citations[{index}]")
        pending_ids.add(pending_id)
        if item["status"] != "pending":
            raise ValueError("Fonte insuficiente ou ausente deve permanecer como pendência")
        validated.append(
            {
                "pending_id": pending_id,
                "claim_id": item["claim_id"],
                "need": _required_text(item["need"], f"pending_citations[{index}].need"),
                "reason": _required_text(
                    item["reason"], f"pending_citations[{index}].reason"
                ),
                "status": "pending",
            }
        )
    return validated


def _validate_technical_terms(value: Any, language: dict[str, str]) -> list[dict[str, str]]:
    fields = {
        "term_id",
        "source_text",
        "source_language",
        "rendered_text",
        "target_language",
    }
    if not isinstance(value, list):
        raise ValueError("Termos técnicos devem formar uma lista")
    validated: list[dict[str, str]] = []
    term_ids: set[str] = set()
    for index, item in enumerate(value):
        if not isinstance(item, dict) or set(item) != fields:
            raise ValueError(f"Termo técnico inválido em technical_terms[{index}]")
        term_id = _required_text(item["term_id"], f"technical_terms[{index}].term_id")
        if term_id in term_ids:
            raise ValueError(f"Termo técnico repetido: {term_id}")
        term_ids.add(term_id)
        if (
            item["source_language"] != language["source"]
            or item["target_language"] != language["target"]
        ):
            raise ValueError(f"Idioma do termo técnico inválido em technical_terms[{index}]")
        validated.append(
            {
                "term_id": term_id,
                "source_text": _required_text(
                    item["source_text"], f"technical_terms[{index}].source_text"
                ),
                "source_language": item["source_language"],
                "rendered_text": _required_text(
                    item["rendered_text"], f"technical_terms[{index}].rendered_text"
                ),
                "target_language": item["target_language"],
            }
        )
    return validated


def _validate_qualifications(
    value: Any, claim_ids: list[str]
) -> list[dict[str, str]]:
    fields = {"qualification_id", "claim_id", "text"}
    if not isinstance(value, list):
        raise ValueError("Qualificações devem formar uma lista")
    validated: list[dict[str, str]] = []
    qualification_ids: set[str] = set()
    for index, item in enumerate(value):
        if not isinstance(item, dict) or set(item) != fields:
            raise ValueError(f"Qualificação inválida em qualifications[{index}]")
        qualification_id = _required_text(
            item["qualification_id"], f"qualifications[{index}].qualification_id"
        )
        if qualification_id in qualification_ids or item["claim_id"] not in claim_ids:
            raise ValueError(f"Qualificação inválida em qualifications[{index}]")
        qualification_ids.add(qualification_id)
        validated.append(
            {
                "qualification_id": qualification_id,
                "claim_id": item["claim_id"],
                "text": _required_text(item["text"], f"qualifications[{index}].text"),
            }
        )
    return validated


def _validate_proposals(value: Any) -> list[dict[str, Any]]:
    fields = {
        "proposal_id",
        "kind",
        "description",
        "proposed_text",
        "reason",
        "status",
        "applied",
    }
    if not isinstance(value, list):
        raise ValueError("Propostas substantivas devem formar uma lista")
    validated: list[dict[str, Any]] = []
    proposal_ids: set[str] = set()
    for index, item in enumerate(value):
        if not isinstance(item, dict) or set(item) != fields:
            raise ValueError(f"Proposta inválida em substantive_proposals[{index}]")
        proposal_id = _required_text(
            item["proposal_id"], f"substantive_proposals[{index}].proposal_id"
        )
        if proposal_id in proposal_ids or item["kind"] not in PROPOSAL_KINDS:
            raise ValueError(f"Proposta inválida em substantive_proposals[{index}]")
        proposal_ids.add(proposal_id)
        if item["status"] != "awaiting_researcher_decision" or item["applied"] is not False:
            raise ValueError("Mudança substantiva deve permanecer como proposta não aplicada")
        validated.append(
            {
                "proposal_id": proposal_id,
                "kind": item["kind"],
                "description": _required_text(
                    item["description"], f"substantive_proposals[{index}].description"
                ),
                "proposed_text": _required_text(
                    item["proposed_text"], f"substantive_proposals[{index}].proposed_text"
                ),
                "reason": _required_text(
                    item["reason"], f"substantive_proposals[{index}].reason"
                ),
                "status": "awaiting_researcher_decision",
                "applied": False,
            }
        )
    return validated


def _validate_meaning_review(
    value: Any,
    pending: list[dict[str, str]],
    proposals: list[dict[str, Any]],
) -> dict[str, str]:
    if not isinstance(value, dict) or set(value) != {"status", "assessment"}:
        raise ValueError("Revisão de significado inválida")
    status = value["status"]
    if status not in MEANING_STATES:
        raise ValueError("Estado da revisão de significado inválido")
    expected = (
        "substantive_change_proposed"
        if proposals
        else "pending_evidence"
        if pending
        else "aligned"
    )
    if status != expected:
        raise ValueError("O estado da revisão não corresponde às propostas e pendências")
    return {
        "status": status,
        "assessment": _required_text(value["assessment"], "meaning_review.assessment"),
    }


def _validate_roast_application(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != {"requested", "finding_ids"}:
        raise ValueError("Pedido de aplicação de roast inválido")
    finding_ids = value["finding_ids"]
    if not isinstance(finding_ids, list) or not all(
        isinstance(item, str) and item for item in finding_ids
    ):
        raise ValueError("Achados de roast inválidos")
    if value["requested"] is not False or finding_ids:
        raise ValueError(
            "A escrita não aplica achados de roast; encaminhe decisões e autorização ao ticket 12"
        )
    return {"requested": False, "finding_ids": []}


def _validate_ai_assistance(value: Any, operation: str) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != {
        "mode",
        "model",
        "session_id",
        "operation",
    }:
        raise ValueError("Registro de assistência de IA inválido")
    mode = value["mode"]
    if value["operation"] != operation or mode not in {
        "synthetic_fixture",
        "observed_assistance",
    }:
        raise ValueError("Registro de assistência de IA inválido")
    if mode == "synthetic_fixture":
        if value["model"] is not None or value["session_id"] is not None:
            raise ValueError("Fixture sintético não declara modelo ou sessão")
    else:
        _required_text(value["model"], "ai_assistance.model")
        if value["session_id"] is not None:
            _required_text(value["session_id"], "ai_assistance.session_id")
    return value


def _validate_comparison(
    value: Any,
    operation: str,
    basis_writing_id: str | None,
    proposals: list[dict[str, Any]],
) -> dict[str, str] | None:
    if operation == "draft":
        if value is not None:
            raise ValueError("Primeiro rascunho não recebe comparação anterior")
        return None
    fields = {"basis_writing_id", "summary", "meaning_status"}
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError("Comparação entre versões inválida")
    expected_status = "substantive_change_proposed" if proposals else "preserved"
    if value["basis_writing_id"] != basis_writing_id or value["meaning_status"] != expected_status:
        raise ValueError("Comparação não corresponde à relação entre versões")
    return {
        "basis_writing_id": value["basis_writing_id"],
        "summary": _required_text(value["summary"], "comparison.summary"),
        "meaning_status": value["meaning_status"],
    }


def _validate_payload(
    payload: Any,
    study_directory: Path,
    study_id: str,
    study_record: dict[str, Any],
    argument: dict[str, Any],
) -> dict[str, Any]:
    if not isinstance(payload, dict) or set(payload) != INPUT_FIELDS:
        raise ValueError("Unidade de escrita não corresponde ao contrato público")
    if payload["schema_version"] != WRITING_SCHEMA_VERSION:
        raise ValueError("Versão de unidade de escrita não suportada")
    study_version = _integer(payload["study_version"], "study_version")
    if study_version != study_record["version"]:
        raise ValueError("A unidade não corresponde à versão atual do estudo")
    operation = payload["operation"]
    if operation not in OPERATIONS:
        raise ValueError("Operação de escrita inválida")
    unit_key = _required_text(payload["unit_key"], "unit_key")
    argument_reference = _validate_argument_reference(payload["argument"], argument)
    section = _validate_section(payload["section"], argument, unit_key)
    adjacent = payload["adjacent_context"]
    if not isinstance(adjacent, dict) or set(adjacent) != {"before", "after"}:
        raise ValueError("Contexto adjacente inválido")
    context = {
        "before": _optional_text(adjacent["before"], "adjacent_context.before"),
        "after": _optional_text(adjacent["after"], "adjacent_context.after"),
    }
    scope = _validate_scope(payload["editorial_scope"], operation)
    language = _validate_language(payload["language"], operation)
    claims = _claims(argument)
    claim_ids = _validate_claim_ids(payload["claim_ids"], claims, section)
    notes: dict[str, dict[str, Any]] = {}
    evidence_uses = _validate_evidence_uses(
        payload["evidence_uses"],
        claim_ids,
        claims,
        study_directory,
        study_id,
        notes,
    )
    bibliography = _validate_bibliography(
        payload["bibliography"], evidence_uses, study_directory, study_id, notes
    )
    results = _validate_results(payload["results"], study_directory)
    pending = _validate_pending(payload["pending_citations"], claim_ids)
    technical_terms = _validate_technical_terms(payload["technical_terms"], language)
    qualifications = _validate_qualifications(payload["qualifications"], claim_ids)
    proposals = _validate_proposals(payload["substantive_proposals"])
    meaning_review = _validate_meaning_review(payload["meaning_review"], pending, proposals)
    roast_application = _validate_roast_application(payload["roast_application"])
    ai_assistance = _validate_ai_assistance(payload["ai_assistance"], operation)
    supersedes = payload["supersedes"]
    translation_of = payload["translation_of"]
    if supersedes is not None:
        supersedes = _prefixed_uuid(supersedes, "escrita-", "supersedes")
    if translation_of is not None:
        translation_of = _prefixed_uuid(translation_of, "escrita-", "translation_of")
    basis = supersedes if operation == "edit" else translation_of
    comparison = _validate_comparison(
        payload["comparison"], operation, basis, proposals
    )
    return {
        "schema_version": WRITING_SCHEMA_VERSION,
        "study_version": study_version,
        "argument": argument_reference,
        "unit_key": unit_key,
        "operation": operation,
        "supersedes": supersedes,
        "translation_of": translation_of,
        "section": section,
        "adjacent_context": context,
        "editorial_scope": scope,
        "language": language,
        "text": _required_text(payload["text"], "text"),
        "claim_ids": claim_ids,
        "evidence_uses": evidence_uses,
        "results": results,
        "bibliography": bibliography,
        "pending_citations": pending,
        "technical_terms": technical_terms,
        "qualifications": qualifications,
        "substantive_proposals": proposals,
        "meaning_review": meaning_review,
        "comparison": comparison,
        "roast_application": roast_application,
        "ai_assistance": ai_assistance,
    }


def _writing_root(study_directory: Path, *, create: bool) -> Path | None:
    root = study_directory / "escrita"
    if root.is_symlink():
        raise ValueError("A pasta de escrita não pode ser um link simbólico")
    if not root.exists():
        if not create:
            return None
        root.mkdir()
    if not root.is_dir():
        raise ValueError("O destino de escrita não é uma pasta")
    return root


def _load_writing_registry(
    study_directory: Path, study_id: str
) -> tuple[Path | None, dict[str, Any] | None]:
    root = _writing_root(study_directory, create=False)
    if root is None:
        return None, None
    registry = _load_json(root / "registro.json", "Registro de escrita")
    fields = {
        "schema_version",
        "study_id",
        "version",
        "current_by_unit",
        "history",
        "notice",
    }
    if (
        not isinstance(registry, dict)
        or set(registry) != fields
        or registry.get("schema_version") != WRITING_SCHEMA_VERSION
        or registry.get("study_id") != study_id
    ):
        raise ValueError("Registro de escrita inválido")
    version = _integer(registry.get("version"), "registro.version")
    history = registry.get("history")
    if not isinstance(history, list) or len(history) != version:
        raise ValueError("Histórico de escrita inválido")
    history_ids: set[str] = set()
    history_fields = {
        "writing_id",
        "record_version",
        "unit_key",
        "operation",
        "target_language",
        "argument_id",
        "argument_version",
    }
    for index, item in enumerate(history):
        if not isinstance(item, dict) or set(item) != history_fields:
            raise ValueError("Histórico de escrita inválido")
        writing_id = _prefixed_uuid(
            item["writing_id"], "escrita-", f"history[{index}].writing_id"
        )
        if writing_id in history_ids or item["record_version"] != index + 1:
            raise ValueError("Histórico de escrita inválido")
        history_ids.add(writing_id)
        stored = _load_json(root / f"{writing_id}.json", "Unidade de escrita")
        if (
            not isinstance(stored, dict)
            or stored.get("study_id") != study_id
            or stored.get("writing_id") != writing_id
            or stored.get("record_version") != index + 1
            or stored.get("unit_key") != item["unit_key"]
            or stored.get("operation") != item["operation"]
            or stored.get("language", {}).get("target") != item["target_language"]
            or stored.get("argument", {}).get("argument_id") != item["argument_id"]
            or stored.get("argument", {}).get("argument_version")
            != item["argument_version"]
        ):
            raise ValueError("Unidade armazenada diverge do histórico")
    current = registry.get("current_by_unit")
    if not isinstance(current, dict):
        raise ValueError("Índice atual de escrita inválido")
    for unit_key, languages in current.items():
        if not isinstance(unit_key, str) or not unit_key or not isinstance(languages, dict):
            raise ValueError("Índice atual de escrita inválido")
        for language, writing_id in languages.items():
            if (
                not isinstance(language, str)
                or not language
                or writing_id not in history_ids
            ):
                raise ValueError("Índice atual de escrita inválido")
            stored = _load_json(root / f"{writing_id}.json", "Unidade atual de escrita")
            if (
                stored.get("unit_key") != unit_key
                or stored.get("language", {}).get("target") != language
            ):
                raise ValueError("Índice atual de escrita diverge do histórico")
    snapshot = _load_json(
        root / "versoes" / f"{version:06d}.json", "Snapshot do registro de escrita"
    )
    if snapshot != registry:
        raise ValueError("O registro de escrita diverge de seu snapshot")
    return root, registry


def _load_writing(root: Path, writing_id: str) -> dict[str, Any]:
    value = _load_json(root / f"{writing_id}.json", "Unidade anterior")
    if not isinstance(value, dict) or value.get("writing_id") != writing_id:
        raise ValueError("Unidade anterior inválida")
    return value


def _identity_map(items: list[dict[str, Any]], id_field: str, fields: tuple[str, ...]) -> dict[str, tuple[Any, ...]]:
    return {item[id_field]: tuple(item[field] for field in fields) for item in items}


def _validate_preservation(
    validated: dict[str, Any],
    root: Path | None,
    registry: dict[str, Any] | None,
) -> None:
    operation = validated["operation"]
    unit_key = validated["unit_key"]
    source_language = validated["language"]["source"]
    target_language = validated["language"]["target"]
    current = registry["current_by_unit"] if registry is not None else {}
    unit_current = current.get(unit_key, {})
    if operation == "draft":
        if validated["supersedes"] is not None or validated["translation_of"] is not None:
            raise ValueError("Primeiro rascunho não recebe predecessor ou original")
        if target_language in unit_current:
            raise ValueError("Já existe unidade atual neste idioma; use edição")
        return
    if root is None or registry is None:
        raise ValueError("Edição ou tradução exige unidade anterior")
    if operation == "edit":
        predecessor_id = validated["supersedes"]
        if predecessor_id is None or validated["translation_of"] is not None:
            raise ValueError("Edição exige somente o predecessor atual")
        if unit_current.get(target_language) != predecessor_id:
            raise ValueError("A edição deve partir da unidade atual no mesmo idioma")
    else:
        predecessor_id = validated["translation_of"]
        if predecessor_id is None or validated["supersedes"] is not None:
            raise ValueError("Tradução exige somente a unidade original")
        if unit_current.get(source_language) != predecessor_id:
            raise ValueError("A tradução deve partir da unidade atual no idioma de origem")
        if target_language in unit_current:
            raise ValueError("Já existe tradução atual nesse idioma; use edição")
    previous = _load_writing(root, predecessor_id)
    if (
        previous.get("unit_key") != unit_key
        or previous.get("argument") != validated["argument"]
        or previous.get("section") != validated["section"]
        or previous.get("claim_ids") != validated["claim_ids"]
    ):
        raise ValueError("A unidade anterior pertence a outro roteiro ou versão")
    for field in ("evidence_uses", "results", "bibliography"):
        if previous.get(field) != validated[field]:
            raise ValueError(f"A operação deve preservar {field}")
    previous_pending = _identity_map(
        previous["pending_citations"], "pending_id", ("claim_id", "status")
    )
    current_pending = _identity_map(
        validated["pending_citations"], "pending_id", ("claim_id", "status")
    )
    if previous_pending != current_pending:
        raise ValueError("A operação deve preservar as pendências de citação")
    previous_qualifications = _identity_map(
        previous["qualifications"], "qualification_id", ("claim_id",)
    )
    current_qualifications = _identity_map(
        validated["qualifications"], "qualification_id", ("claim_id",)
    )
    if previous_qualifications != current_qualifications:
        raise ValueError("A operação deve preservar as qualificações identificadas")
    if operation == "edit":
        if previous.get("technical_terms") != validated["technical_terms"]:
            raise ValueError("A edição deve preservar os termos técnicos registrados")
    else:
        previous_terms = {
            item["term_id"]: (
                item["rendered_text"],
                item["target_language"],
            )
            for item in previous["technical_terms"]
        }
        translated_terms = {
            item["term_id"]: (item["source_text"], item["source_language"])
            for item in validated["technical_terms"]
        }
        if previous_terms != translated_terms:
            raise ValueError("A tradução deve mapear todos os termos técnicos do original")


def _write_json_exclusive(path: Path, value: dict[str, Any]) -> None:
    created = False
    try:
        with path.open("x", encoding="utf-8") as handle:
            created = True
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        if created:
            path.unlink(missing_ok=True)
        raise


def _replace_json(path: Path, value: dict[str, Any]) -> None:
    descriptor, name = tempfile.mkstemp(prefix=f".{path.name}-", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def command_writing_record(args: argparse.Namespace) -> None:
    workspace = Path(args.workspace).resolve()
    study_directory, study_record = load_record(workspace, args.study)
    study_version = _integer(study_record["version"], "registro.version")
    _, argument = _load_active_argument(study_directory, args.study, study_version)
    payload = _load_json(Path(args.writing_file), "Unidade de escrita")
    validated = _validate_payload(
        payload, study_directory, args.study, study_record, argument
    )
    existing_root, previous_registry = _load_writing_registry(
        study_directory, args.study
    )
    _validate_preservation(validated, existing_root, previous_registry)

    root = _writing_root(study_directory, create=True)
    assert root is not None
    versions = root / "versoes"
    root_created = existing_root is None
    if versions.is_symlink():
        raise ValueError("A pasta de versões de escrita não pode ser um link simbólico")
    versions_created = not versions.exists()
    versions.mkdir(exist_ok=True)
    if not versions.is_dir():
        raise ValueError("O destino de versões de escrita não é uma pasta")

    next_version = previous_registry["version"] + 1 if previous_registry else 1
    writing_id = f"escrita-{uuid.uuid4()}"
    writing = {
        **validated,
        "study_id": args.study,
        "writing_id": writing_id,
        "record_version": next_version,
        "recorded_at": now(),
        "notice": (
            "Estrutura, identidades, versões e estados foram conferidos; o registro não "
            "certifica apoio semântico, preservação de sentido, autoria ou adequação científica."
        ),
    }
    history = list(previous_registry["history"]) if previous_registry else []
    history.append(
        {
            "writing_id": writing_id,
            "record_version": next_version,
            "unit_key": validated["unit_key"],
            "operation": validated["operation"],
            "target_language": validated["language"]["target"],
            "argument_id": validated["argument"]["argument_id"],
            "argument_version": validated["argument"]["argument_version"],
        }
    )
    current_by_unit = {
        unit: dict(languages)
        for unit, languages in (
            previous_registry["current_by_unit"].items() if previous_registry else []
        )
    }
    current_by_unit.setdefault(validated["unit_key"], {})[
        validated["language"]["target"]
    ] = writing_id
    registry = {
        "schema_version": WRITING_SCHEMA_VERSION,
        "study_id": args.study,
        "version": next_version,
        "current_by_unit": current_by_unit,
        "history": history,
        "notice": (
            "O histórico conserva unidades e relações declaradas; decisões substantivas "
            "permanecem propostas até manifestação e autorização próprias do pesquisador."
        ),
    }
    writing_path = root / f"{writing_id}.json"
    snapshot_path = versions / f"{next_version:06d}.json"
    registry_path = root / "registro.json"
    created_paths: list[Path] = []
    try:
        _write_json_exclusive(writing_path, writing)
        created_paths.append(writing_path)
        _write_json_exclusive(snapshot_path, registry)
        created_paths.append(snapshot_path)
        _replace_json(registry_path, registry)
    except BaseException:
        for created_path in reversed(created_paths):
            created_path.unlink(missing_ok=True)
        if versions_created:
            try:
                versions.rmdir()
            except OSError:
                pass
        if root_created:
            try:
                root.rmdir()
            except OSError:
                pass
        raise
    print(
        json.dumps(
            {
                "created": True,
                "registry_version": next_version,
                "writing": writing,
            },
            ensure_ascii=False,
        )
    )


def add_commands(subparsers: Any) -> None:
    record = subparsers.add_parser(
        "writing-record",
        description="Registra uma unidade argumentativa produzida pela skill de escrita.",
    )
    record.add_argument("--workspace", required=True)
    record.add_argument("--study", required=True)
    record.add_argument("--writing-file", required=True)
    record.set_defaults(handler=command_writing_record)


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        description="Registra rascunhos, edições e traduções vinculados ao argumento ativo."
    )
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
