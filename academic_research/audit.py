"""Fixa e registra a auditoria somente leitura de uma entrega acadêmica."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any


SCHEMA_VERSION = 1
SAFE_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,95}$")
CONSISTENCY_CHECKS = {
    "question_summary",
    "summary_argument",
    "argument_conclusion",
    "references_claims",
    "associated_materials",
}
CONSISTENCY_STATES = {"consistent", "concern", "not_examined"}
CHANGE_KINDS = {"local", "substantive", "new_evidence"}
CHANGE_DOMAINS = {
    "question",
    "summary",
    "argument",
    "thesis",
    "method",
    "central_evidence",
    "conclusion",
    "references",
    "format",
    "associated_material",
    "other",
}
SUBSTANTIVE_LENS_DOMAINS = {"thesis", "method", "central_evidence", "conclusion"}
REOPENING_TYPES = {"lens", "delivery"}
EDITORIAL_STATES = {"verified", "pending"}


class ReconciliationRequired(ValueError):
    def __init__(self, changed: list[str]) -> None:
        super().__init__("Artefatos da auditoria mudaram")
        self.details = {
            "status": "needs_reconciliation",
            "changed_artifacts": sorted(set(changed)),
            "proposal": (
                "Prepare novo pacote e reavalie somente as verificações afetadas; "
                "nenhuma entrada foi alterada."
            ),
        }


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Texto ausente ou vazio em {field}")
    return value


def safe_id(value: Any, field: str) -> str:
    text = required_text(value, field)
    if SAFE_ID.fullmatch(text) is None:
        raise ValueError(f"Identificador inválido em {field}: {text}")
    return text


def read_json(path: Path, label: str) -> tuple[dict[str, Any], bytes]:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{label} inexistente ou irregular: {path}")
    raw = path.read_bytes()
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{label} não é JSON UTF-8 válido") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{label} deve ser um objeto JSON")
    return value, raw


def fingerprint(path: Path, artifact_id: str) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Artefato inexistente ou irregular: {artifact_id}")
    raw = path.read_bytes()
    return {
        "artifact_id": artifact_id,
        "path": str(path.resolve()),
        "sha256": sha256(raw),
        "bytes": len(raw),
    }


def named_path(value: str) -> tuple[str, Path]:
    name, separator, raw_path = value.partition("=")
    if not separator:
        raise argparse.ArgumentTypeError("Use nome=CAMINHO")
    try:
        identifier = safe_id(name, "nome")
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc
    return identifier, Path(required_text(raw_path, "caminho"))


def write_exclusive(path: Path, content: bytes) -> None:
    if path.exists() or path.is_symlink():
        raise ValueError(f"Arquivo já existe e não será sobrescrito: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, staged_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    staged = Path(staged_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(staged, path)
        except FileExistsError as exc:
            raise ValueError(f"Arquivo já existe e não será sobrescrito: {path}") from exc
    finally:
        staged.unlink(missing_ok=True)


def require_output_outside_revision(path: Path, revision_directory: Path) -> None:
    if path.resolve().is_relative_to(revision_directory.resolve()):
        raise ValueError("Saída da auditoria não pode alterar a pasta da revisão lida")


def load_revision(directory: Path) -> tuple[dict[str, Any], list[dict[str, Any]], bytes]:
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("Revisão inexistente ou irregular")
    directory = directory.resolve()
    state, serialized = read_json(directory / "state.json", "Estado da revisão")
    if state.get("schema_version") != 1:
        raise ValueError("Schema da revisão não suportado")
    state_version = state.get("state_version")
    if not isinstance(state_version, int) or isinstance(state_version, bool):
        raise ValueError("Versão do estado da revisão inválida")
    snapshot = directory / "snapshots" / f"{state_version:06d}.json"
    if snapshot.is_symlink() or not snapshot.is_file() or snapshot.read_bytes() != serialized:
        raise ValueError("Estado da revisão diverge de seu snapshot")
    events_path = directory / "events.jsonl"
    if events_path.is_symlink() or not events_path.is_file():
        raise ValueError("Eventos da revisão inexistentes ou irregulares")
    try:
        events = [
            json.loads(line)
            for line in events_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("Eventos da revisão inválidos") from exc
    if not events or state.get("last_event_id") != events[-1].get("id"):
        raise ValueError("Histórico da revisão não corresponde ao estado")
    manuscript = state.get("manuscript")
    if not isinstance(manuscript, dict):
        raise ValueError("Revisão não identifica manuscrito ativo")
    active = directory / required_text(
        manuscript.get("relative_path"), "manuscript.relative_path"
    )
    if (
        active.is_symlink()
        or not active.resolve().is_relative_to(directory)
        or not active.is_file()
        or sha256(active.read_bytes()) != manuscript.get("sha256")
    ):
        raise ValueError("Versão ativa da revisão é inválida")
    return state, events, serialized


def load_prior_review(state: dict[str, Any]) -> tuple[dict[str, Any], bytes]:
    source = state.get("source")
    if not isinstance(source, dict):
        raise ValueError("Revisão não contém vínculo com o parecer anterior")
    roast_path = Path(required_text(source.get("roast_record_path"), "roast_record_path"))
    roast, raw = read_json(roast_path, "Registro do roast")
    if sha256(raw) != source.get("roast_record_sha256"):
        raise ValueError("Registro do roast diverge da revisão")
    if roast.get("review_id") != state.get("review_id"):
        raise ValueError("Parecer anterior pertence a outra revisão")
    return roast, raw


class HTMLInspection(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.elements = 0
        self.text_parts: list[str] = []
        self.hidden_depth = 0

    def handle_starttag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        del attrs
        self.elements += 1
        if tag.lower() in {"script", "style"}:
            self.hidden_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"script", "style"} and self.hidden_depth:
            self.hidden_depth -= 1

    def handle_data(self, data: str) -> None:
        if self.hidden_depth == 0 and data.strip():
            self.text_parts.append(data)


def inspect_format(format_id: str, artifact: dict[str, Any]) -> dict[str, Any]:
    if format_id != "html":
        return {
            "status": "not_inspected",
            "reason": "unsupported_format",
            "inspector": None,
            "inspected_artifact_id": None,
        }
    raw = Path(artifact["path"]).read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeError as exc:
        raise ValueError("HTML entregue não é UTF-8 válido") from exc
    parser = HTMLInspection()
    parser.feed(text)
    parser.close()
    visible = "".join(parser.text_parts)
    if parser.elements == 0 or not visible.strip():
        raise ValueError("HTML entregue não contém estrutura e texto inspecionáveis")
    return {
        "status": "inspected",
        "reason": None,
        "inspector": "stdlib.html.parser",
        "inspected_artifact_id": artifact["artifact_id"],
        "inspection_scope": "parsed_structure_and_extracted_visible_text",
        "limitation": "not_visual_rendering",
        "element_count": parser.elements,
        "visible_text_sha256": sha256(visible.encode("utf-8")),
    }


def validate_source_note(path: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    note, _ = read_json(path, "Fichamento")
    if note.get("schema_version") != 1:
        raise ValueError("Schema do fichamento não suportado")
    note_id = safe_id(note.get("note_id"), "note_id")
    safe_id(note.get("source_id"), "source_id")
    required_text(note.get("source_sha256"), "source_sha256")
    artifact = fingerprint(path, f"source-note-{note_id}")
    return artifact, {
        **artifact,
        "note_id": note_id,
        "source_id": note["source_id"],
        "support": note.get("support"),
        "origin": "ticket-03-source-note",
    }


def registered_operations(
    roast: dict[str, Any],
    events: list[dict[str, Any]],
    materials: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    operations: list[dict[str, Any]] = []
    report = roast.get("report")
    if isinstance(report, dict) and isinstance(report.get("execution"), dict):
        execution = report["execution"]
        operations.append(
            {
                "operation_id": f"roast-{roast['review_id']}",
                "kind": "adversarial_review",
                "origin": "recorded_roast_execution",
                "synthetic": bool(report.get("synthetic")),
                "model": execution.get("model"),
                "mode": execution.get("mode"),
            }
        )
    for event in events:
        if event.get("kind") not in {"change_proposal", "authorized_application"}:
            continue
        event_id = safe_id(event.get("id"), "revision.event.id")
        operations.append(
            {
                "operation_id": f"revision-{event_id}",
                "kind": event["kind"],
                "origin": event.get("origin"),
                "synthetic": bool(event.get("synthetic")),
                "model": None,
                "mode": "local_helper",
            }
        )
    for material in materials:
        role = material.get("role")
        if role not in {"analysis", "writing"}:
            continue
        document, _ = read_json(Path(material["path"]), f"Material {role}")
        if document.get("schema_version") != 1:
            raise ValueError(f"Material {role} não corresponde ao contrato registrado")
        if role == "analysis":
            operation_id = safe_id(document.get("result_id"), "analysis.result_id")
            execution = document.get("execution")
            if not isinstance(execution, dict):
                raise ValueError("Resultado de análise não contém execução registrada")
            operations.append(
                {
                    "operation_id": f"analysis-{operation_id}",
                    "kind": "academic_analysis",
                    "origin": "recorded_analysis_result",
                    "synthetic": (
                        document["synthetic"]
                        if isinstance(document.get("synthetic"), bool)
                        else None
                    ),
                    "model": None,
                    "mode": execution.get("status"),
                }
            )
        else:
            operation_id = safe_id(document.get("writing_id"), "writing.writing_id")
            assistance = document.get("ai_assistance")
            if not isinstance(assistance, dict):
                raise ValueError("Registro de escrita não contém assistência declarada")
            operations.append(
                {
                    "operation_id": f"writing-{operation_id}",
                    "kind": "academic_writing",
                    "origin": "recorded_writing_unit",
                    "synthetic": assistance.get("mode") == "synthetic_fixture",
                    "model": assistance.get("model"),
                    "mode": assistance.get("mode"),
                }
            )
    return operations


def prepare_packet(
    revision_directory: Path,
    delivery_path: Path,
    scope_record: Path | None,
    source_note_paths: list[Path],
    material_specs: list[tuple[str, Path]],
    format_specs: list[tuple[str, Path]],
    packet_file: Path,
) -> dict[str, Any]:
    state, events, serialized_state = load_revision(revision_directory)
    roast, roast_raw = load_prior_review(state)
    delivery = fingerprint(delivery_path, "delivery")
    if delivery["sha256"] != state["manuscript"]["sha256"]:
        raise ValueError("A entrega não corresponde à versão ativa da revisão")
    revision_directory = revision_directory.resolve()
    active_path = revision_directory / state["manuscript"]["relative_path"]
    artifacts: list[dict[str, Any]] = [delivery]
    scope: dict[str, Any] | None = None
    if scope_record is not None:
        scope_value, _ = read_json(scope_record, "Registro de escopo")
        if scope_value.get("schema_version") != 1:
            raise ValueError("Schema do escopo não suportado")
        scope = fingerprint(scope_record, "scope")
        artifacts.append(scope)

    source_notes: list[dict[str, Any]] = []
    note_ids: set[str] = set()
    for path in source_note_paths:
        artifact, note = validate_source_note(path)
        if note["note_id"] in note_ids:
            raise ValueError(f"Fichamento repetido: {note['note_id']}")
        note_ids.add(note["note_id"])
        artifacts.append(artifact)
        source_notes.append(note)

    materials: list[dict[str, Any]] = []
    material_ids: set[str] = set()
    for role, path in material_specs:
        if role in material_ids:
            raise ValueError(f"Material repetido: {role}")
        material_ids.add(role)
        artifact = fingerprint(path, f"material:{role}")
        artifacts.append(artifact)
        materials.append({**artifact, "role": role})

    formats: list[dict[str, Any]] = []
    format_ids: set[str] = set()
    for format_id, path in format_specs:
        if format_id in format_ids:
            raise ValueError(f"Formato repetido: {format_id}")
        format_ids.add(format_id)
        artifact = fingerprint(path, f"format:{format_id}")
        artifacts.append(artifact)
        formats.append(
            {
                **artifact,
                "format_id": format_id,
                "inspection": inspect_format(format_id, artifact),
            }
        )

    prior_artifacts = roast.get("artifacts")
    if not isinstance(prior_artifacts, dict) or "manuscript" not in prior_artifacts:
        raise ValueError("Roast anterior não identifica o manuscrito examinado")
    for prior_id, prior_artifact in prior_artifacts.items():
        safe_id(prior_id, "prior_review.artifact_id")
        if not isinstance(prior_artifact, dict):
            raise ValueError(f"Artefato inválido no roast anterior: {prior_id}")
        prior_fingerprint = fingerprint(
            Path(required_text(prior_artifact.get("path"), "prior_review.artifact.path")),
            f"prior-review:{prior_id}",
        )
        if (
            prior_fingerprint["sha256"] != prior_artifact.get("sha256")
            or prior_fingerprint["bytes"] != prior_artifact.get("bytes")
        ):
            raise ValueError(f"Artefato do roast anterior mudou: {prior_id}")
        artifacts.append(prior_fingerprint)
    artifact_ids = [item["artifact_id"] for item in artifacts]
    if len(artifact_ids) != len(set(artifact_ids)):
        raise ValueError("Identidade de artefato repetida no pacote")
    prior_manuscript = prior_artifacts["manuscript"]
    prior_lenses = []
    report = roast.get("report")
    if isinstance(report, dict) and isinstance(report.get("lenses"), list):
        prior_lenses = [
            safe_id(item.get("id"), "roast.lens.id")
            for item in report["lenses"]
            if isinstance(item, dict)
        ]
    packet = {
        "schema_version": SCHEMA_VERSION,
        "audit_id": f"audit-{uuid.uuid4()}",
        "prepared_at": now(),
        "revision": {
            "path": str(revision_directory),
            "revision_id": state.get("revision_id"),
            "state_version": state.get("state_version"),
            "state_sha256": sha256(serialized_state),
            "active_path": str(active_path.resolve()),
            "active_sha256": state["manuscript"]["sha256"],
        },
        "delivery": {
            **delivery,
            "revision_version": state["manuscript"]["version"],
            "revision_label": state["manuscript"]["label"],
        },
        "prior_review": {
            "review_id": state["review_id"],
            "record_path": state["source"]["roast_record_path"],
            "record_sha256": sha256(roast_raw),
            "manuscript_path": prior_manuscript["path"],
            "manuscript_sha256": prior_manuscript["sha256"],
            "manuscript_version": prior_manuscript["version"],
            "status": "historical_only",
        },
        "prior_lenses": prior_lenses,
        "scope": scope,
        "source_notes": source_notes,
        "materials": materials,
        "formats": formats,
        "artifacts": artifacts,
        "operations": registered_operations(roast, events, materials),
        "notice": (
            "O pacote fixa identidades e inspeções técnicas; não certifica consistência "
            "acadêmica, autoria humana, política editorial ou suficiência da reavaliação."
        ),
    }
    require_output_outside_revision(packet_file, revision_directory)
    write_exclusive(
        packet_file,
        json.dumps(packet, ensure_ascii=False, indent=2).encode("utf-8") + b"\n",
    )
    return packet


def verify_artifact(artifact: dict[str, Any]) -> bool:
    path = Path(required_text(artifact.get("path"), "artifact.path"))
    if path.is_symlink() or not path.is_file():
        return False
    raw = path.read_bytes()
    return sha256(raw) == artifact.get("sha256") and len(raw) == artifact.get("bytes")


def verify_packet_inputs(packet: dict[str, Any]) -> None:
    changed: list[str] = []
    artifacts = packet.get("artifacts")
    if not isinstance(artifacts, list):
        raise ValueError("Pacote não contém artefatos")
    for artifact in artifacts:
        if not isinstance(artifact, dict):
            raise ValueError("Pacote contém artefato inválido")
        artifact_id = required_text(artifact.get("artifact_id"), "artifact_id")
        if not verify_artifact(artifact):
            changed.append(artifact_id)
    revision = packet.get("revision")
    if not isinstance(revision, dict):
        raise ValueError("Pacote não contém revisão")
    try:
        state, _, serialized = load_revision(Path(revision["path"]))
    except (KeyError, ValueError):
        changed.append("revision")
    else:
        if (
            state.get("revision_id") != revision.get("revision_id")
            or state.get("state_version") != revision.get("state_version")
            or sha256(serialized) != revision.get("state_sha256")
            or state.get("manuscript", {}).get("sha256")
            != revision.get("active_sha256")
        ):
            changed.append("revision")
    prior = packet.get("prior_review")
    if not isinstance(prior, dict):
        raise ValueError("Pacote não contém parecer anterior")
    roast_path = Path(required_text(prior.get("record_path"), "prior_review.record_path"))
    if (
        roast_path.is_symlink()
        or not roast_path.is_file()
        or sha256(roast_path.read_bytes()) != prior.get("record_sha256")
    ):
        changed.append("prior_review")
    if changed:
        raise ReconciliationRequired(changed)


def artifact_references(packet: dict[str, Any]) -> set[str]:
    return {
        *(item["artifact_id"] for item in packet["artifacts"]),
        "prior-review:manuscript",
    }


def string_list(value: Any, field: str, *, allow_empty: bool = True) -> list[str]:
    if not isinstance(value, list) or not all(
        isinstance(item, str) and item.strip() for item in value
    ):
        raise ValueError(f"Lista textual inválida em {field}")
    if not allow_empty and not value:
        raise ValueError(f"Lista vazia em {field}")
    if len(value) != len(set(value)):
        raise ValueError(f"Itens repetidos em {field}")
    return value


def validate_assessment(
    assessment: dict[str, Any], packet: dict[str, Any]
) -> dict[str, Any]:
    expected = {
        "schema_version",
        "audit_id",
        "synthetic",
        "consistency",
        "changes",
        "reopenings",
        "editorial_requirements",
        "ai_use_declaration",
        "limitations",
    }
    if set(assessment) != expected or assessment.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Avaliação não corresponde ao contrato público")
    if assessment.get("audit_id") != packet.get("audit_id"):
        raise ValueError("Avaliação pertence a outro pacote")
    if not isinstance(assessment.get("synthetic"), bool):
        raise ValueError("synthetic deve ser booleano")
    refs = artifact_references(packet)
    consistency = assessment["consistency"]
    if not isinstance(consistency, list):
        raise ValueError("consistency deve ser lista")
    seen_checks: set[str] = set()
    for item in consistency:
        if not isinstance(item, dict) or set(item) != {
            "check_id",
            "status",
            "basis",
            "artifact_refs",
        }:
            raise ValueError("Verificação de consistência inválida")
        check_id = required_text(item["check_id"], "consistency.check_id")
        if check_id not in CONSISTENCY_CHECKS or check_id in seen_checks:
            raise ValueError(f"Verificação de consistência inválida: {check_id}")
        seen_checks.add(check_id)
        if item["status"] not in CONSISTENCY_STATES:
            raise ValueError(f"Estado de consistência inválido: {check_id}")
        required_text(item["basis"], "consistency.basis")
        item_refs = string_list(
            item["artifact_refs"], "consistency.artifact_refs", allow_empty=False
        )
        if not set(item_refs).issubset(refs):
            raise ValueError(f"Consistência referencia artefato inexistente: {check_id}")
    if seen_checks != CONSISTENCY_CHECKS:
        raise ValueError("Avaliação não cobre todas as relações de consistência")

    changes = assessment["changes"]
    if not isinstance(changes, list):
        raise ValueError("changes deve ser lista")
    change_ids: set[str] = set()
    required_reopening: set[str] = set()
    required_lens_reopening: set[str] = set()
    for change in changes:
        if not isinstance(change, dict) or set(change) != {
            "change_id",
            "kind",
            "domain",
            "description",
            "artifact_refs",
        }:
            raise ValueError("Mudança avaliada inválida")
        change_id = safe_id(change["change_id"], "change_id")
        if change_id in change_ids:
            raise ValueError(f"Mudança repetida: {change_id}")
        change_ids.add(change_id)
        if change["kind"] not in CHANGE_KINDS or change["domain"] not in CHANGE_DOMAINS:
            raise ValueError(f"Classificação de mudança inválida: {change_id}")
        required_text(change["description"], "change.description")
        change_refs = string_list(
            change["artifact_refs"], "change.artifact_refs", allow_empty=False
        )
        if not set(change_refs).issubset(refs):
            raise ValueError(f"Mudança referencia artefato inexistente: {change_id}")
        required_reopening.add(change_id)
        if (
            change["kind"] == "substantive"
            or change["domain"] in SUBSTANTIVE_LENS_DOMAINS
        ):
            required_lens_reopening.add(change_id)
    if (
        packet["delivery"]["sha256"]
        != packet["prior_review"]["manuscript_sha256"]
        and not changes
    ):
        raise ValueError("Versão entregue difere do roast, mas nenhuma mudança foi avaliada")

    reopenings = assessment["reopenings"]
    if not isinstance(reopenings, list):
        raise ValueError("reopenings deve ser lista")
    reopened_changes: set[str] = set()
    lens_reopened_changes: set[str] = set()
    reopening_ids: set[str] = set()
    delivery_targets = {item["role"] for item in packet["materials"]}
    delivery_targets.update({"delivery", "references", "associated_materials"})
    for reopening in reopenings:
        if not isinstance(reopening, dict) or set(reopening) != {
            "reopening_id",
            "change_ids",
            "target_type",
            "target_id",
            "basis",
        }:
            raise ValueError("Reabertura inválida")
        reopening_id = safe_id(reopening["reopening_id"], "reopening_id")
        if reopening_id in reopening_ids:
            raise ValueError(f"Reabertura repetida: {reopening_id}")
        reopening_ids.add(reopening_id)
        linked = set(
            string_list(
                reopening["change_ids"], "reopening.change_ids", allow_empty=False
            )
        )
        if not linked.issubset(change_ids):
            raise ValueError(f"Reabertura aponta mudança inexistente: {reopening_id}")
        target_type = reopening["target_type"]
        target_id = safe_id(reopening["target_id"], "reopening.target_id")
        if target_type not in REOPENING_TYPES:
            raise ValueError(f"Tipo de reabertura inválido: {reopening_id}")
        if target_type == "delivery" and target_id not in delivery_targets:
            raise ValueError(f"Entrega reaberta não consta do pacote: {target_id}")
        required_text(reopening["basis"], "reopening.basis")
        reopened_changes.update(linked)
        if target_type == "lens":
            lens_reopened_changes.update(linked)
    missing = required_reopening - reopened_changes
    if missing:
        raise ValueError(
            "Mudança substantiva ou nova evidência sem reabertura fundamentada: "
            + ", ".join(sorted(missing))
        )
    missing_lenses = required_lens_reopening - lens_reopened_changes
    if missing_lenses:
        raise ValueError(
            "Mudança substantiva exige ao menos uma lente fundamentada: "
            + ", ".join(sorted(missing_lenses))
        )

    requirements = assessment["editorial_requirements"]
    if not isinstance(requirements, list) or not requirements:
        raise ValueError(
            "editorial_requirements deve registrar requisito conferido ou pendente"
        )
    requirement_ids: set[str] = set()
    for requirement in requirements:
        if not isinstance(requirement, dict) or set(requirement) != {
            "requirement_id",
            "status",
            "description",
            "source",
            "checked_at",
            "scope",
        }:
            raise ValueError("Requisito editorial inválido")
        requirement_id = safe_id(requirement["requirement_id"], "requirement_id")
        if requirement_id in requirement_ids:
            raise ValueError(f"Requisito editorial repetido: {requirement_id}")
        requirement_ids.add(requirement_id)
        required_text(requirement["description"], "requirement.description")
        if requirement["status"] not in EDITORIAL_STATES:
            raise ValueError(f"Estado editorial inválido: {requirement_id}")
        fields = (requirement["source"], requirement["checked_at"], requirement["scope"])
        if requirement["status"] == "verified":
            for value, field in zip(fields, ("source", "checked_at", "scope")):
                required_text(value, f"requirement.{field}")
        else:
            for value, field in zip(fields, ("source", "checked_at", "scope")):
                if value is not None:
                    required_text(value, f"requirement.{field}")

    declaration = assessment["ai_use_declaration"]
    if not isinstance(declaration, dict) or set(declaration) != {
        "status",
        "text",
        "operation_refs",
    }:
        raise ValueError("Declaração de uso de IA inválida")
    if declaration["status"] not in {"draft", "pending", "not_required"}:
        raise ValueError("Estado da declaração de IA inválido")
    required_text(declaration["text"], "ai_use_declaration.text")
    operation_refs = string_list(
        declaration["operation_refs"], "ai_use_declaration.operation_refs"
    )
    known_operations = {item["operation_id"] for item in packet["operations"]}
    if not set(operation_refs).issubset(known_operations):
        raise ValueError("Declaração de IA referencia operação não registrada")
    string_list(assessment["limitations"], "limitations")
    return assessment


def knowledge_status(packet: dict[str, Any], assessment: dict[str, Any]) -> str:
    pending = bool(assessment["reopenings"])
    pending = pending or any(
        item["status"] != "consistent" for item in assessment["consistency"]
    )
    pending = pending or any(
        item["status"] == "pending" for item in assessment["editorial_requirements"]
    )
    pending = pending or assessment["ai_use_declaration"]["status"] == "pending"
    pending = pending or any(
        item["inspection"]["status"] != "inspected" for item in packet["formats"]
    )
    return "pending" if pending else "ready_for_researcher_review"


def render_markdown(record: dict[str, Any]) -> bytes:
    lines = [
        "# Auditoria final",
        "",
        f"- Auditoria: `{record['audit_id']}`",
        f"- Versão entregue: {record['delivery']['revision_version']}",
        f"- SHA-256 da entrega: `{record['delivery']['sha256']}`",
        f"- Estado técnico: `{record['status']['technical']}`",
        f"- Estado de conhecimento: `{record['status']['knowledge']}`",
        "- Parecer anterior: histórico; não vale como aprovação da versão entregue.",
        "",
        "## Consistência avaliada",
        "",
    ]
    for item in record["consistency"]:
        lines.append(f"- `{item['check_id']}` — `{item['status']}`: {item['basis']}")
    lines.extend(["", "## Reaberturas", ""])
    if record["reopenings"]:
        for item in record["reopenings"]:
            lines.append(
                f"- `{item['target_type']}:{item['target_id']}` — {item['basis']}"
            )
    else:
        lines.append("- Nenhuma reabertura registrada.")
    lines.extend(["", "## Formatos", ""])
    for item in record["formats"]:
        inspection = item["inspection"]
        lines.append(
            f"- `{item['format_id']}` — `{inspection['status']}`"
            + (f" ({inspection['reason']})" if inspection.get("reason") else "")
        )
    lines.extend(["", "## Requisitos editoriais", ""])
    for item in record["editorial_requirements"]:
        lines.append(
            f"- `{item['requirement_id']}` — `{item['status']}`: {item['description']}"
        )
    lines.extend(
        [
            "",
            "## Limites",
            "",
            *[f"- {item}" for item in record["limitations"]],
            "- A auditoria não publica, submete nem aplica novas mudanças.",
        ]
    )
    return ("\n".join(lines) + "\n").encode("utf-8")


def record_audit(
    packet_file: Path, assessment_file: Path, destination: Path
) -> dict[str, Any]:
    packet, packet_raw = read_json(packet_file, "Pacote de auditoria")
    if packet.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Schema do pacote de auditoria não suportado")
    verify_packet_inputs(packet)
    assessment, assessment_raw = read_json(assessment_file, "Avaliação")
    assessment = validate_assessment(assessment, packet)
    if destination.exists() or destination.is_symlink():
        raise ValueError("Destino da auditoria deve ser novo")
    require_output_outside_revision(destination, Path(packet["revision"]["path"]))
    prior_lenses = set(packet["prior_lenses"])
    reopenings = [
        {
            **item,
            "lens_history": (
                "previously_applied"
                if item["target_type"] == "lens" and item["target_id"] in prior_lenses
                else "new_for_current_change"
                if item["target_type"] == "lens"
                else None
            ),
        }
        for item in assessment["reopenings"]
    ]
    record = {
        "schema_version": SCHEMA_VERSION,
        "audit_id": packet["audit_id"],
        "recorded_at": now(),
        "synthetic": assessment["synthetic"],
        "packet_sha256": sha256(packet_raw),
        "assessment_sha256": sha256(assessment_raw),
        "revision": packet["revision"],
        "delivery": packet["delivery"],
        "prior_review": packet["prior_review"],
        "prior_lenses": packet["prior_lenses"],
        "scope": packet["scope"],
        "source_notes": packet["source_notes"],
        "materials": packet["materials"],
        "formats": packet["formats"],
        "artifacts": packet["artifacts"],
        "operations": packet["operations"],
        "consistency": assessment["consistency"],
        "changes": assessment["changes"],
        "reopenings": reopenings,
        "editorial_requirements": assessment["editorial_requirements"],
        "ai_use_declaration": assessment["ai_use_declaration"],
        "limitations": assessment["limitations"],
        "status": {
            "technical": "completed",
            "knowledge": knowledge_status(packet, assessment),
        },
        "notice": (
            "Identidades e estados técnicos conferidos. Consistência, pertinência das "
            "reaberturas e declaração são julgamentos registrados, não certificados."
        ),
    }
    destination = destination.resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    staged = destination.parent / f".{destination.name}-{uuid.uuid4()}.tmp"
    staged.mkdir()
    try:
        record_path = staged / "audit.json"
        report_path = staged / "audit.md"
        record_path.write_bytes(
            json.dumps(record, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
        )
        report_path.write_bytes(render_markdown(record))
        os.replace(staged, destination)
    except BaseException:
        shutil.rmtree(staged, ignore_errors=True)
        raise
    return {
        "audit_id": record["audit_id"],
        "record_path": str(destination / "audit.json"),
        "report_path": str(destination / "audit.md"),
        "status": record["status"],
        "notice": record["notice"],
    }


def resume_audit(record_path: Path) -> dict[str, Any]:
    record, _ = read_json(record_path, "Registro da auditoria")
    if record.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Schema do registro da auditoria não suportado")
    verify_packet_inputs(record)
    return record


def command_prepare(args: argparse.Namespace) -> None:
    packet = prepare_packet(
        Path(args.revision),
        Path(args.delivery),
        Path(args.scope_record) if args.scope_record else None,
        [Path(item) for item in args.source_note],
        args.material,
        args.format,
        Path(args.packet_file),
    )
    print(json.dumps(packet, ensure_ascii=False))


def command_record(args: argparse.Namespace) -> None:
    output = record_audit(
        Path(args.packet_file), Path(args.assessment_file), Path(args.destination)
    )
    print(json.dumps(output, ensure_ascii=False))


def command_resume(args: argparse.Namespace) -> None:
    print(json.dumps(resume_audit(Path(args.record)), ensure_ascii=False))


def register_commands(subparsers: Any, prefix: str) -> None:
    prepare = subparsers.add_parser(
        f"{prefix}prepare",
        description="Fixa a versão entregue e os materiais para auditoria somente leitura.",
    )
    prepare.add_argument("--revision", required=True)
    prepare.add_argument("--delivery", required=True)
    prepare.add_argument("--scope-record")
    prepare.add_argument("--source-note", action="append", default=[])
    prepare.add_argument("--material", action="append", type=named_path, default=[])
    prepare.add_argument("--format", action="append", type=named_path, default=[])
    prepare.add_argument("--packet-file", required=True)
    prepare.set_defaults(handler=command_prepare)

    record = subparsers.add_parser(
        f"{prefix}record",
        description="Registra julgamentos e reaberturas sem alterar a entrega.",
    )
    record.add_argument("--packet-file", required=True)
    record.add_argument("--assessment-file", required=True)
    record.add_argument("--destination", required=True)
    record.set_defaults(handler=command_record)

    resume = subparsers.add_parser(
        f"{prefix}resume", description="Retoma um registro de auditoria somente leitura."
    )
    resume.add_argument("--record", required=True)
    resume.set_defaults(handler=command_resume)


def add_commands(subparsers: Any) -> None:
    register_commands(subparsers, "audit-")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Audita uma versão entregue sem publicá-la ou modificá-la."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    register_commands(subparsers, "")
    return parser


def main() -> int:
    parser = build_parser()
    try:
        args = parser.parse_args()
        args.handler(args)
    except ReconciliationRequired as exc:
        print(json.dumps(exc.details, ensure_ascii=False), file=sys.stderr)
        return 3
    except (ValueError, OSError) as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
