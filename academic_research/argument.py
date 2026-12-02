"""Registro versionado de mapas argumentativos produzidos pela skill acadêmica."""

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


ARGUMENT_SCHEMA_VERSION = 1
ATTRIBUTIONS = {"researcher_observed", "model_proposal", "model_derived"}
CLAIM_TYPES = {"source_position", "interpretation", "result", "conclusion", "proposal"}
CHANGE_KINDS = {"question", "interpretation", "evidence", "researcher_decision"}
SUPPORT_STATES = {"direct", "partial", "contextual", "contrary", "not_checked"}
PAYLOAD_FIELDS = {
    "study_version",
    "supersedes",
    "change",
    "question",
    "design",
    "researcher_decisions",
    "intended_contribution",
    "claims",
    "literature_comparison",
    "objections",
    "sections",
    "intended_conclusion",
    "format",
}


def _required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Texto vazio ou inválido em {field}")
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


def _validate_statement(
    value: Any, field: str, events: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    expected = {"text", "attribution", "source_event_ids"}
    if not isinstance(value, dict) or set(value) != expected:
        raise ValueError(f"Atribuição inválida em {field}")
    text = _required_text(value["text"], f"{field}.text")
    attribution = value["attribution"]
    source_ids = value["source_event_ids"]
    if attribution not in ATTRIBUTIONS:
        raise ValueError(f"Atribuição inválida em {field}")
    if (
        not isinstance(source_ids, list)
        or not all(isinstance(item, str) and item for item in source_ids)
        or len(source_ids) != len(set(source_ids))
    ):
        raise ValueError(f"Eventos-fonte inválidos em {field}")
    unknown = set(source_ids) - set(events)
    if unknown:
        raise ValueError(f"Evento-fonte inexistente em {field}: {sorted(unknown)[0]}")
    if attribution == "researcher_observed":
        if not source_ids:
            raise ValueError(f"Atribuição ao pesquisador exige evento observado em {field}")
        if any(
            events[event_id].get("actor") != "pesquisador"
            or events[event_id].get("origin") != "observed"
            for event_id in source_ids
        ):
            raise ValueError(f"Atribuição ao pesquisador exige evento observado em {field}")
    return {
        "text": text,
        "attribution": attribution,
        "source_event_ids": source_ids,
    }


def _load_note(study_directory: Path, study_id: str, note_id: str) -> dict[str, Any]:
    _prefixed_uuid(note_id, "fichamento-", "note_id")
    note_path = study_directory / "fichamentos" / f"{note_id}.json"
    note = _load_json(note_path, "Fichamento")
    if not isinstance(note, dict):
        raise ValueError(f"Fichamento inválido: {note_id}")
    if note.get("schema_version") != 1:
        raise ValueError(f"Versão de fichamento não suportada: {note_id}")
    if note.get("study_id") != study_id or note.get("note_id") != note_id:
        raise ValueError(f"Identidade de fichamento inválida: {note_id}")
    source_id = note.get("source_id")
    source_hash = note.get("source_sha256")
    support = note.get("support")
    if (
        not isinstance(source_id, str)
        or not source_id
        or not isinstance(source_hash, str)
        or not source_hash
        or not isinstance(support, str)
        or support not in SUPPORT_STATES
    ):
        raise ValueError(f"Referência de fonte inválida no fichamento: {note_id}")
    _prefixed_uuid(source_id, "fonte-", f"{note_id}.source_id")
    metadata_path = study_directory / "fontes" / source_id / "metadata.json"
    metadata = _load_json(metadata_path, "Metadados da fonte")
    if (
        not isinstance(metadata, dict)
        or metadata.get("schema_version") != 1
        or metadata.get("study_id") != study_id
        or metadata.get("source_id") != source_id
        or metadata.get("content_sha256") != source_hash
    ):
        raise ValueError(f"Identidade da fonte diverge do fichamento: {note_id}")
    relative = metadata.get("stored_relative_path")
    if not isinstance(relative, str) or not relative:
        raise ValueError(f"Caminho da fonte inválido no fichamento: {note_id}")
    stored = study_directory / relative
    source_directory = study_directory / "fontes" / source_id
    if stored.is_symlink() or not stored.is_file() or stored.resolve().parent != source_directory.resolve():
        raise ValueError(f"Cópia da fonte inválida para o fichamento: {note_id}")
    if hashlib.sha256(stored.read_bytes()).hexdigest() != source_hash:
        raise ValueError(f"A fonte armazenada diverge do fichamento: {note_id}")
    return note


def _validate_evidence(
    value: Any,
    field: str,
    study_directory: Path,
    study_id: str,
    notes: dict[str, dict[str, Any]],
) -> dict[str, str]:
    expected = {"note_id", "source_id", "source_sha256", "support"}
    if not isinstance(value, dict) or set(value) != expected:
        raise ValueError(f"Referência de evidência inválida em {field}")
    reference = {
        key: _required_text(value[key], f"{field}.{key}") for key in sorted(expected)
    }
    note_id = reference["note_id"]
    note = notes.get(note_id)
    if note is None:
        note = _load_note(study_directory, study_id, note_id)
        notes[note_id] = note
    for key in ("source_id", "source_sha256", "support"):
        if reference[key] != note[key]:
            raise ValueError(f"A evidência não corresponde ao fichamento em {field}")
    return {
        "note_id": reference["note_id"],
        "source_id": reference["source_id"],
        "source_sha256": reference["source_sha256"],
        "support": reference["support"],
    }


def _validate_payload(
    payload: Any,
    study_directory: Path,
    record: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    if not isinstance(payload, dict) or set(payload) != PAYLOAD_FIELDS:
        raise ValueError("Mapa argumentativo não corresponde ao contrato público")
    version = payload["study_version"]
    if not isinstance(version, int) or isinstance(version, bool) or version != record["version"]:
        raise ValueError("O mapa não corresponde à versão atual do estudo")
    events = {
        item["id"]: item
        for item in record["events"]
        if isinstance(item, dict) and isinstance(item.get("id"), str)
    }
    validated: dict[str, Any] = {
        "study_version": version,
        "supersedes": payload["supersedes"],
        "question": _validate_statement(payload["question"], "question", events),
        "design": _validate_statement(payload["design"], "design", events),
        "intended_contribution": _validate_statement(
            payload["intended_contribution"], "intended_contribution", events
        ),
        "intended_conclusion": _validate_statement(
            payload["intended_conclusion"], "intended_conclusion", events
        ),
    }
    decisions = payload["researcher_decisions"]
    if not isinstance(decisions, list):
        raise ValueError("researcher_decisions deve ser uma lista")
    validated["researcher_decisions"] = [
        _validate_statement(item, f"researcher_decisions[{index}]", events)
        for index, item in enumerate(decisions)
    ]
    if any(item["attribution"] != "researcher_observed" for item in validated["researcher_decisions"]):
        raise ValueError("Decisão do pesquisador exige atribuição researcher_observed")

    notes: dict[str, dict[str, Any]] = {}
    claims = payload["claims"]
    if not isinstance(claims, list) or not claims:
        raise ValueError("O mapa exige ao menos uma afirmação")
    validated_claims: list[dict[str, Any]] = []
    claim_ids: set[str] = set()
    for index, claim in enumerate(claims):
        expected = {"claim_id", "claim_type", "statement", "evidence"}
        if not isinstance(claim, dict) or set(claim) != expected:
            raise ValueError(f"Afirmação inválida em claims[{index}]")
        claim_id = _required_text(claim["claim_id"], f"claims[{index}].claim_id")
        if claim_id in claim_ids:
            raise ValueError(f"Identificador de afirmação repetido: {claim_id}")
        claim_ids.add(claim_id)
        claim_type = claim["claim_type"]
        if claim_type not in CLAIM_TYPES:
            raise ValueError(f"Tipo de afirmação inválido: {claim_type}")
        evidence = claim["evidence"]
        if not isinstance(evidence, list):
            raise ValueError(f"Evidências inválidas em claims[{index}]")
        validated_claims.append(
            {
                "claim_id": claim_id,
                "claim_type": claim_type,
                "statement": _validate_statement(
                    claim["statement"], f"claims[{index}].statement", events
                ),
                "evidence": [
                    _validate_evidence(
                        item,
                        f"claims[{index}].evidence[{evidence_index}]",
                        study_directory,
                        record["study_id"],
                        notes,
                    )
                    for evidence_index, item in enumerate(evidence)
                ],
            }
        )
    validated["claims"] = validated_claims

    comparison = payload["literature_comparison"]
    comparison_fields = {
        "examined_note_ids",
        "positions_and_methods",
        "counterpoints_and_limits",
        "originality_status",
    }
    if not isinstance(comparison, dict) or set(comparison) != comparison_fields:
        raise ValueError("Comparação com a literatura inválida")
    examined = comparison["examined_note_ids"]
    if (
        not isinstance(examined, list)
        or not all(isinstance(item, str) and item for item in examined)
        or len(examined) != len(set(examined))
    ):
        raise ValueError("Lista de fichamentos examinados inválida")
    if comparison["originality_status"] != "not_certified":
        raise ValueError("O registro não aceita originalidade como certificada")
    for note_id in examined:
        if note_id not in notes:
            notes[note_id] = _load_note(
                study_directory, record["study_id"], note_id
            )
    validated["literature_comparison"] = {
        "examined_note_ids": examined,
        "positions_and_methods": _required_text(
            comparison["positions_and_methods"], "literature_comparison.positions_and_methods"
        ),
        "counterpoints_and_limits": _required_text(
            comparison["counterpoints_and_limits"],
            "literature_comparison.counterpoints_and_limits",
        ),
        "originality_status": "not_certified",
    }

    objections = payload["objections"]
    if not isinstance(objections, list) or not objections:
        raise ValueError("O mapa exige ao menos uma objeção ou alternativa")
    validated_objections: list[dict[str, Any]] = []
    objection_ids: set[str] = set()
    for index, objection in enumerate(objections):
        expected = {
            "objection_id",
            "best_alternative",
            "evidence",
            "effect_on_scope",
            "could_change_conclusion",
        }
        if not isinstance(objection, dict) or set(objection) != expected:
            raise ValueError(f"Objeção inválida em objections[{index}]")
        objection_id = _required_text(
            objection["objection_id"], f"objections[{index}].objection_id"
        )
        if objection_id in objection_ids:
            raise ValueError(f"Identificador de objeção repetido: {objection_id}")
        objection_ids.add(objection_id)
        evidence = objection["evidence"]
        if not isinstance(evidence, list):
            raise ValueError(f"Evidências inválidas em objections[{index}]")
        validated_objections.append(
            {
                "objection_id": objection_id,
                "best_alternative": _required_text(
                    objection["best_alternative"], f"objections[{index}].best_alternative"
                ),
                "evidence": [
                    _validate_evidence(
                        item,
                        f"objections[{index}].evidence[{evidence_index}]",
                        study_directory,
                        record["study_id"],
                        notes,
                    )
                    for evidence_index, item in enumerate(evidence)
                ],
                "effect_on_scope": _required_text(
                    objection["effect_on_scope"], f"objections[{index}].effect_on_scope"
                ),
                "could_change_conclusion": _required_text(
                    objection["could_change_conclusion"],
                    f"objections[{index}].could_change_conclusion",
                ),
            }
        )
    validated["objections"] = validated_objections
    if set(examined) != set(notes):
        raise ValueError("A comparação deve enumerar exatamente os fichamentos usados no mapa")

    sections = payload["sections"]
    if not isinstance(sections, list) or not sections:
        raise ValueError("O roteiro exige ao menos uma seção")
    section_ids: set[str] = set()
    validated_sections: list[dict[str, Any]] = []
    for index, section in enumerate(sections):
        expected = {
            "section_id",
            "function",
            "main_claim_id",
            "supporting_claim_ids",
            "development",
            "transition_to",
        }
        if not isinstance(section, dict) or set(section) != expected:
            raise ValueError(f"Seção inválida em sections[{index}]")
        section_id = _required_text(section["section_id"], f"sections[{index}].section_id")
        if section_id in section_ids:
            raise ValueError(f"Identificador de seção repetido: {section_id}")
        section_ids.add(section_id)
        supporting = section["supporting_claim_ids"]
        if not isinstance(supporting, list) or not all(item in claim_ids for item in supporting):
            raise ValueError(f"Afirmação de apoio inexistente em sections[{index}]")
        main_claim = section["main_claim_id"]
        if main_claim not in claim_ids:
            raise ValueError(f"Afirmação principal inexistente em sections[{index}]")
        transition = section["transition_to"]
        if transition is not None and not isinstance(transition, str):
            raise ValueError(f"Ligação inválida em sections[{index}]")
        validated_sections.append(
            {
                "section_id": section_id,
                "function": _required_text(section["function"], f"sections[{index}].function"),
                "main_claim_id": main_claim,
                "supporting_claim_ids": supporting,
                "development": _required_text(
                    section["development"], f"sections[{index}].development"
                ),
                "transition_to": transition,
            }
        )
    if any(
        section["transition_to"] is not None
        and section["transition_to"] not in section_ids
        for section in validated_sections
    ):
        raise ValueError("Ligação de seção aponta para seção inexistente")
    if not claim_ids.issubset(
        {
            claim_id
            for section in validated_sections
            for claim_id in [section["main_claim_id"], *section["supporting_claim_ids"]]
        }
    ):
        raise ValueError("Toda afirmação deve participar do roteiro")
    validated["sections"] = validated_sections

    format_value = payload["format"]
    if not isinstance(format_value, dict) or set(format_value) != {"kind", "rationale"}:
        raise ValueError("Formato do roteiro inválido")
    validated["format"] = {
        "kind": _required_text(format_value["kind"], "format.kind"),
        "rationale": _required_text(format_value["rationale"], "format.rationale"),
    }
    change = payload["change"]
    expected_change = {"kinds", "reason", "source_event_ids", "reopen_record_ids"}
    if not isinstance(change, dict) or set(change) != expected_change:
        raise ValueError("Descrição de mudança inválida")
    kinds = change["kinds"]
    source_event_ids = change["source_event_ids"]
    reopen_ids = change["reopen_record_ids"]
    if (
        not isinstance(kinds, list)
        or len(kinds) != len(set(kinds))
        or any(kind not in CHANGE_KINDS for kind in kinds)
    ):
        raise ValueError("Tipos de mudança inválidos")
    if (
        not isinstance(source_event_ids, list)
        or len(source_event_ids) != len(set(source_event_ids))
        or any(event_id not in events for event_id in source_event_ids)
    ):
        raise ValueError("Eventos-fonte da mudança são inválidos")
    if (
        not isinstance(reopen_ids, list)
        or len(reopen_ids) != len(set(reopen_ids))
        or not all(isinstance(item, str) and item for item in reopen_ids)
    ):
        raise ValueError("Registros reabertos inválidos")
    reason = change["reason"]
    if reason is not None:
        reason = _required_text(reason, "change.reason")
    validated["change"] = {
        "kinds": kinds,
        "reason": reason,
        "source_event_ids": source_event_ids,
        "reopen_record_ids": reopen_ids,
    }
    return validated, notes


def _write_json_exclusive(path: Path, value: dict[str, Any]) -> None:
    created = False
    try:
        with path.open("x", encoding="utf-8") as handle:
            created = True
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    except BaseException:
        if created:
            path.unlink(missing_ok=True)
        raise


def _load_registry(root: Path, study_id: str) -> dict[str, Any] | None:
    path = root / "registro.json"
    if not path.exists():
        return None
    registry = _load_json(path, "Registro de argumentos")
    if not isinstance(registry, dict):
        raise ValueError("Registro de argumentos inválido")
    required = {
        "schema_version",
        "study_id",
        "version",
        "current_argument_id",
        "history",
        "events",
        "notice",
    }
    if set(registry) != required or registry.get("schema_version") != ARGUMENT_SCHEMA_VERSION:
        raise ValueError("Registro de argumentos inválido")
    if registry.get("study_id") != study_id:
        raise ValueError("A identidade do registro de argumentos diverge do estudo")
    version = registry.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise ValueError("Versão do registro de argumentos inválida")
    history = registry.get("history")
    if not isinstance(history, list) or not history:
        raise ValueError("Histórico de argumentos inválido")
    history_fields = {
        "argument_id",
        "argument_version",
        "status",
        "study_version",
        "note_ids",
    }
    for index, item in enumerate(history):
        if not isinstance(item, dict) or set(item) != history_fields:
            raise ValueError("Histórico de argumentos inválido")
        _prefixed_uuid(item["argument_id"], "argumento-", f"history[{index}].argument_id")
        item_version = item["argument_version"]
        study_version = item["study_version"]
        note_ids = item["note_ids"]
        if (
            not isinstance(item_version, int)
            or isinstance(item_version, bool)
            or item_version != index + 1
            or not isinstance(study_version, int)
            or isinstance(study_version, bool)
            or study_version < 1
            or item["status"] not in {"active", "superseded"}
            or not isinstance(note_ids, list)
        ):
            raise ValueError("Histórico de argumentos inválido")
        for note_index, note_id in enumerate(note_ids):
            _prefixed_uuid(
                note_id,
                "fichamento-",
                f"history[{index}].note_ids[{note_index}]",
            )
    if not isinstance(registry.get("events"), list):
        raise ValueError("Eventos de argumentos inválidos")
    current_id = _prefixed_uuid(
        registry.get("current_argument_id"), "argumento-", "current_argument_id"
    )
    if (
        history[-1]["argument_id"] != current_id
        or history[-1]["status"] != "active"
        or any(item["status"] == "active" for item in history[:-1])
    ):
        raise ValueError("Argumento atual diverge do histórico")
    current_path = root / f"{current_id}.json"
    current = _load_json(current_path, "Argumento atual")
    if (
        not isinstance(current, dict)
        or current.get("study_id") != study_id
        or current.get("argument_id") != current_id
        or current.get("argument_version") != version
    ):
        raise ValueError("A identidade do argumento atual diverge do registro")
    snapshot_path = root / "versoes" / f"{version:06d}.json"
    snapshot = _load_json(snapshot_path, "Snapshot do registro de argumentos")
    if snapshot != registry:
        raise ValueError("O registro de argumentos diverge do snapshot correspondente")
    return registry


def _replace_json(path: Path, value: dict[str, Any]) -> None:
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}-", dir=path.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def command_argument_record(args: argparse.Namespace) -> None:
    workspace = Path(args.workspace).resolve()
    study_directory, record = load_record(workspace, args.study)
    payload = _load_json(Path(args.argument_file), "Mapa argumentativo")
    validated, notes = _validate_payload(payload, study_directory, record)
    root = study_directory / "argumentos"
    if root.is_symlink():
        raise ValueError("A pasta de argumentos não pode ser um link simbólico")
    root_created = not root.exists()
    root.mkdir(exist_ok=True)
    if not root.is_dir():
        raise ValueError("O destino de argumentos não é uma pasta")
    registry_path = root / "registro.json"
    versions = root / "versoes"
    if versions.is_symlink():
        raise ValueError("A pasta de versões de argumentos não pode ser um link simbólico")
    versions_created = not versions.exists()
    versions.mkdir(exist_ok=True)
    if not versions.is_dir():
        raise ValueError("O destino de versões de argumentos não é uma pasta")
    previous_registry = _load_registry(root, args.study)
    change = validated["change"]
    if previous_registry is None:
        if validated["supersedes"] is not None:
            raise ValueError("O primeiro mapa não pode indicar versão anterior")
        if (
            change["kinds"]
            or change["reason"] is not None
            or change["source_event_ids"]
            or change["reopen_record_ids"]
        ):
            raise ValueError("O primeiro mapa não pode declarar reabertura")
        argument_version = 1
        reopened: list[str] = []
    else:
        current_id = previous_registry["current_argument_id"]
        if validated["supersedes"] != current_id:
            raise ValueError("A revisão deve indicar o argumento atualmente ativo")
        if not change["kinds"] or change["reason"] is None:
            raise ValueError("A revisão exige tipos e fundamento da mudança")
        if current_id not in change["reopen_record_ids"]:
            raise ValueError("A revisão deve reabrir explicitamente o argumento afetado")
        known_argument_ids = {
            item.get("argument_id")
            for item in previous_registry["history"]
            if isinstance(item, dict)
        }
        unknown_reopened = set(change["reopen_record_ids"]) - known_argument_ids
        if unknown_reopened:
            raise ValueError("A reabertura contém argumento inexistente neste histórico")
        previous_note_ids = set(previous_registry["history"][-1]["note_ids"])
        if previous_note_ids != set(notes) and "evidence" not in change["kinds"]:
            raise ValueError("Mudança na base de fichamentos exige change kind evidence")
        if "researcher_decision" in change["kinds"]:
            study_events = {item["id"]: item for item in record["events"]}
            if not change["source_event_ids"] or any(
                study_events[event_id].get("actor") != "pesquisador"
                or study_events[event_id].get("origin") != "observed"
                for event_id in change["source_event_ids"]
            ):
                raise ValueError("Mudança por decisão exige evento observado do pesquisador")
        argument_version = previous_registry["version"] + 1
        reopened = list(change["reopen_record_ids"])
    argument_id = f"argumento-{uuid.uuid4()}"
    argument = {
        "schema_version": ARGUMENT_SCHEMA_VERSION,
        "study_id": args.study,
        "argument_id": argument_id,
        "argument_version": argument_version,
        **validated,
        "evidence_identity": [
            {
                "note_id": note_id,
                "source_id": note["source_id"],
                "source_sha256": note["source_sha256"],
                "support": note["support"],
            }
            for note_id, note in sorted(notes.items())
        ],
        "recorded_at": now(),
        "notice": (
            "Estrutura, identidades, versões e atribuições foram conferidas; o registro não "
            "certifica apoio semântico, qualidade científica, autoria ou originalidade."
        ),
    }
    recorded_event = {
        "event_id": f"evt-argumento-{uuid.uuid4()}",
        "kind": "argument_recorded",
        "argument_id": argument_id,
        "origin": "model_derived",
        "recorded_at": now(),
    }
    history_item = {
        "argument_id": argument_id,
        "argument_version": argument_version,
        "status": "active",
        "study_version": validated["study_version"],
        "note_ids": sorted(notes),
    }
    if previous_registry is None:
        history = [history_item]
        registry_events = [recorded_event]
    else:
        history = [
            {**item, "status": "superseded"}
            if item["argument_id"] == previous_registry["current_argument_id"]
            else item
            for item in previous_registry["history"]
        ]
        history.append(history_item)
        reopen_event = {
            "event_id": f"evt-reabertura-{uuid.uuid4()}",
            "kind": "dependent_reopened",
            "record_ids": reopened,
            "superseded_argument_id": previous_registry["current_argument_id"],
            "change_kinds": change["kinds"],
            "reason": change["reason"],
            "source_event_ids": change["source_event_ids"],
            "origin": "model_derived",
            "recorded_at": now(),
        }
        registry_events = [*previous_registry["events"], reopen_event, recorded_event]
    registry = {
        "schema_version": ARGUMENT_SCHEMA_VERSION,
        "study_id": args.study,
        "version": argument_version,
        "current_argument_id": argument_id,
        "history": history,
        "events": registry_events,
        "notice": (
            "O histórico registra operações e origens informadas; não certifica julgamento "
            "acadêmico nem autentica identidade humana."
        ),
    }
    argument_path = root / f"{argument_id}.json"
    snapshot_path = versions / f"{argument_version:06d}.json"
    created_paths: list[Path] = []
    try:
        _write_json_exclusive(argument_path, argument)
        created_paths.append(argument_path)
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
                "registry_version": argument_version,
                "reopened": reopened,
                "argument": argument,
            },
            ensure_ascii=False,
        )
    )


def add_commands(subparsers: Any) -> None:
    record = subparsers.add_parser(
        "argument-record",
        description="Registra um mapa argumentativo produzido e atribuído pela skill.",
    )
    record.add_argument("--workspace", required=True)
    record.add_argument("--study", required=True)
    record.add_argument("--argument-file", required=True)
    record.set_defaults(handler=command_argument_record)


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        description="Registra mapas argumentativos vinculados a fichamentos locais."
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
