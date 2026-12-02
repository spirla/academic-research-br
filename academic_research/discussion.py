"""Registro de grilling e debate sem gerar falas ou editar fontes."""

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
from pathlib import Path
from typing import Any

try:
    from academic_research import model_policy
except ModuleNotFoundError:  # execução pelo próprio caminho do arquivo
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from academic_research import model_policy


SCHEMA_VERSION = 1
DISCUSSION_KINDS = {"grilling", "debate"}
EVIDENCE_SCOPES = {"idea_only", "single_source", "closed_corpus", "open_research"}
SAFE_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,95}$")
EVENT_KINDS = {
    "assistant_question",
    "researcher_response",
    "position",
    "objection",
    "best_response",
    "change_of_view",
    "dissent",
    "open_question",
    "summary",
    "suspend",
    "resume",
    "close",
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
        raise ValueError(f"{label} deve ser objeto JSON")
    return value, raw


def stage_bytes(directory: Path, prefix: str, content: bytes) -> Path:
    descriptor, name = tempfile.mkstemp(prefix=prefix, dir=directory)
    staged = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        staged.unlink(missing_ok=True)
        raise
    return staged


def load_study(path: Path) -> tuple[dict[str, Any], bytes, dict[str, Any] | None]:
    record, raw = read_json(path, "Registro do estudo")
    if record.get("schema_version") != 1:
        raise ValueError("Schema do estudo não suportado")
    study_id = safe_id(record.get("study_id"), "study_id")
    if path.name != "registro.json" or path.parent.name != study_id:
        raise ValueError("Caminho e identidade do estudo não correspondem")
    version = record.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise ValueError("Versão do estudo inválida")
    snapshot = path.parent / "versoes" / f"{version:06d}.json"
    if snapshot.is_symlink() or not snapshot.is_file() or snapshot.read_bytes() != raw:
        raise ValueError("Registro do estudo diverge de seu snapshot")
    events = record.get("events")
    if not isinstance(events, list):
        raise ValueError("Eventos do estudo inválidos")
    question: dict[str, Any] | None = None
    for item in reversed(events):
        if not isinstance(item, dict):
            raise ValueError("Evento inválido no estudo")
        if item.get("kind") in {"human_response", "waiver"}:
            break
        if item.get("kind") == "assistant_question":
            question = {
                "id": item.get("id"),
                "text": item.get("text"),
                "actor": item.get("actor"),
                "origin": item.get("origin"),
            }
            break
    return record, raw, question


def study_artifact_manifest(study_directory: Path) -> list[dict[str, Any]]:
    manifest: list[dict[str, Any]] = []
    for path in sorted(study_directory.rglob("*")):
        relative = path.relative_to(study_directory)
        if relative == Path("registro.json") or relative.parts[0] == "versoes":
            continue
        if path.is_symlink():
            manifest.append({"path": relative.as_posix(), "status": "symlink"})
        elif path.is_file():
            raw = path.read_bytes()
            manifest.append(
                {
                    "path": relative.as_posix(),
                    "status": "file",
                    "sha256": sha256(raw),
                    "bytes": len(raw),
                }
            )
    return manifest


def evidence_receipt(path_value: Any, field: str) -> dict[str, Any] | None:
    if path_value is None:
        return None
    path = Path(required_text(path_value, field))
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Evidência de execução indisponível em {field}")
    raw = path.read_bytes()
    return {
        "path": str(path.resolve()),
        "sha256": sha256(raw),
        "bytes": len(raw),
    }


def validate_execution(path: Path, policy: dict[str, Any]) -> dict[str, Any]:
    execution, _ = read_json(path, "Metadados de execução")
    if set(execution) != {"schema_version", "synthetic", "conductor", "participants"}:
        raise ValueError("Metadados de execução não correspondem ao contrato")
    if execution.get("schema_version") != SCHEMA_VERSION or not isinstance(
        execution.get("synthetic"), bool
    ):
        raise ValueError("Schema ou marca sintética de execução inválidos")
    conductor = execution["conductor"]
    if not isinstance(conductor, dict):
        raise ValueError("Conductor inválido")
    expected_actor = {
        "model",
        "effort",
        "session_id",
        "read_only",
        "transport_status",
        "evidence_path",
    }
    if set(conductor) != expected_actor:
        raise ValueError("Metadados do conductor inválidos")
    status = conductor["transport_status"]
    observed_sessions: set[str] = set()
    if status == "observed":
        if (
            not model_policy.matches(policy["conductor"], conductor["model"], conductor["effort"])
            or not isinstance(conductor["session_id"], str)
            or not conductor["session_id"].strip()
        ):
            raise ValueError(
                "Condução observada não corresponde à política vigente do estudo "
                f"({model_policy.label(policy['conductor'])})"
            )
        conductor["evidence"] = evidence_receipt(
            conductor["evidence_path"], "conductor.evidence_path"
        )
        if conductor["evidence"] is None:
            raise ValueError("Condução observada exige evidência de transporte")
        observed_sessions.add(conductor["session_id"])
    elif status == "not_executed_fixture" and execution["synthetic"]:
        if any(
            conductor[item] is not None
            for item in ("model", "effort", "session_id", "evidence_path")
        ):
            raise ValueError("Fixture não executada não pode alegar modelo ou sessão")
        conductor["evidence"] = None
    else:
        raise ValueError("Estado de transporte do conductor inválido")
    if not isinstance(conductor["read_only"], bool):
        raise ValueError("read_only do conductor deve ser booleano")

    participants = execution["participants"]
    if not isinstance(participants, list) or not participants:
        raise ValueError("A discussão precisa identificar participantes")
    participant_ids: set[str] = set()
    validated: list[dict[str, Any]] = []
    for participant in participants:
        if not isinstance(participant, dict) or set(participant) != expected_actor | {
            "participant_id",
            "label",
            "role",
            "context_kind",
        }:
            raise ValueError("Participante inválido")
        participant_id = safe_id(participant["participant_id"], "participant_id")
        if participant_id in participant_ids:
            raise ValueError(f"Participante repetido: {participant_id}")
        participant_ids.add(participant_id)
        required_text(participant["label"], "participant.label")
        required_text(participant["role"], "participant.role")
        if not isinstance(participant["read_only"], bool):
            raise ValueError("read_only do participante deve ser booleano")
        context_kind = participant["context_kind"]
        transport = participant["transport_status"]
        item = dict(participant)
        if context_kind == "simulated_role":
            if transport != "simulated" or any(
                participant[name] is not None
                for name in ("model", "effort", "session_id", "evidence_path")
            ):
                raise ValueError("Papel simulado não pode alegar modelo ou sessão independente")
            item["evidence"] = None
        elif context_kind == "independent_context":
            reviewer = policy["reviewer"]
            if not model_policy.matches(reviewer, participant["model"], participant["effort"]):
                raise ValueError(
                    "Contexto independente deve seguir a política vigente do estudo "
                    f"({model_policy.label(reviewer)})"
                )
            if participant["read_only"] is not True:
                raise ValueError("Contexto independente deve ser somente leitura")
            if transport == "observed":
                observed_session = required_text(
                    participant["session_id"], "participant.session_id"
                )
                if observed_session in observed_sessions:
                    raise ValueError("Contextos observados não podem repetir session_id")
                observed_sessions.add(observed_session)
            elif transport == "unavailable":
                if participant["session_id"] is not None:
                    raise ValueError("Transporte indisponível não possui sessão")
            else:
                raise ValueError("Estado de transporte independente inválido")
            item["evidence"] = evidence_receipt(
                participant["evidence_path"], "participant.evidence_path"
            )
            if item["evidence"] is None:
                raise ValueError("Contexto independente exige evidência de transporte")
        else:
            raise ValueError("Tipo de contexto do participante inválido")
        validated.append(item)
    return {
        "schema_version": SCHEMA_VERSION,
        "synthetic": execution["synthetic"],
        "conductor": conductor,
        "participants": validated,
        "notice": (
            "Metadados e recibos são rastreáveis, mas não autenticam autoria nem "
            "certificam que uma execução ocorreu como descrita."
        ),
    }


def validate_evidence(
    note_paths: list[Path], study_directory: Path
) -> list[dict[str, Any]]:
    evidence: list[dict[str, Any]] = []
    note_ids: set[str] = set()
    study_directory = study_directory.resolve()
    for path in note_paths:
        note, raw = read_json(path, "Fichamento")
        if note.get("schema_version") != 1:
            raise ValueError("Schema do fichamento não suportado")
        if not path.resolve().is_relative_to(study_directory / "fichamentos"):
            raise ValueError("Fichamento não pertence ao estudo da discussão")
        note_id = safe_id(note.get("note_id"), "note_id")
        if path.stem != note_id or note_id in note_ids:
            raise ValueError(f"Identidade de fichamento inválida ou repetida: {note_id}")
        note_ids.add(note_id)
        source_id = safe_id(note.get("source_id"), "source_id")
        source_sha = required_text(note.get("source_sha256"), "source_sha256")
        if re.fullmatch(r"[0-9a-f]{64}", source_sha) is None:
            raise ValueError(f"Hash de fonte inválido no fichamento {note_id}")
        reference = note.get("source_reference")
        if not isinstance(reference, dict):
            raise ValueError(f"Referência da fonte ausente no fichamento {note_id}")
        relative = Path(
            required_text(
                reference.get("stored_relative_path"),
                "source_reference.stored_relative_path",
            )
        )
        source_path = study_directory / relative
        if (
            source_path.is_symlink()
            or not source_path.resolve().is_relative_to(study_directory)
            or not source_path.is_file()
        ):
            raise ValueError(f"Fonte armazenada inválida para {note_id}")
        source_raw = source_path.read_bytes()
        if sha256(source_raw) != source_sha:
            raise ValueError(f"Fonte armazenada mudou para {note_id}")
        passage = note.get("passage")
        if passage is not None:
            if not isinstance(passage, dict) or passage.get("locator_status") != (
                "verified_against_ingested_text"
            ):
                raise ValueError(f"Passagem não conferida no fichamento {note_id}")
            text = required_text(passage.get("text"), "passage.text")
            start = passage.get("start_line")
            end = passage.get("end_line")
            if (
                not isinstance(start, int)
                or isinstance(start, bool)
                or not isinstance(end, int)
                or isinstance(end, bool)
                or start < 1
                or end < start
            ):
                raise ValueError(f"Localizador inválido no fichamento {note_id}")
            try:
                lines = source_raw.decode("utf-8").splitlines()
            except UnicodeError as exc:
                raise ValueError(f"Fonte do fichamento {note_id} não é UTF-8") from exc
            if end > len(lines) or text not in "\n".join(lines[start - 1 : end]):
                raise ValueError(f"Passagem não ocorre no localizador de {note_id}")
        elif note.get("support") != "not_checked":
            raise ValueError(f"Apoio sem passagem conferida no fichamento {note_id}")
        evidence.append(
            {
                "note_id": note_id,
                "note_path": str(path.resolve()),
                "note_sha256": sha256(raw),
                "source_id": source_id,
                "source_path": str(source_path.resolve()),
                "source_sha256": source_sha,
                "support": note.get("support"),
                "passage": passage,
                "notice": (
                    "Hash e localizador conferidos; apoio e interpretação continuam "
                    "julgamentos acadêmicos do fichamento."
                ),
            }
        )
    return evidence


def initial_state(
    study_path: Path,
    study: dict[str, Any],
    study_raw: bytes,
    study_question: dict[str, Any] | None,
    kind: str,
    evidence_scope: str,
    object_text: str,
    object_version: str | None,
    execution: dict[str, Any],
    policy: dict[str, Any],
    evidence: list[dict[str, Any]],
) -> dict[str, Any]:
    session_id = f"discussion-{uuid.uuid4()}"
    opened_event = {
        "id": f"event-{uuid.uuid4()}",
        "kind": "discussion_opened",
        "actor": "system",
        "origin": "observed_operation",
        "text": "Discussão aberta com objeto, contexto e execução identificados.",
        "observed_at": now(),
        "synthetic": execution["synthetic"],
        "participant_id": None,
        "reply_to": None,
        "source_refs": [],
        "relation_refs": [],
    }
    opening_snapshot = (
        study_path.parent / "versoes" / f"{study['version']:06d}.json"
    ).resolve()
    return {
        "schema_version": SCHEMA_VERSION,
        "session_id": session_id,
        "version": 1,
        "kind": kind,
        "evidence_scope": evidence_scope,
        "empirical_status": (
            "not_assessed_without_sources"
            if evidence_scope == "idea_only"
            else "research_open_not_completed"
            if evidence_scope == "open_research"
            else "bounded_by_registered_evidence"
        ),
        "object": {"text": object_text, "version": object_version},
        "study": {
            "study_id": study["study_id"],
            "record_path": str(study_path.resolve()),
            "record_sha256": sha256(study_raw),
            "record_version": study["version"],
            "opening_snapshot_path": str(opening_snapshot),
            "opening_snapshot_sha256": sha256(study_raw),
            "opening_artifact_manifest": study_artifact_manifest(study_path.parent),
        },
        "study_context": {
            "idea": study.get("idea"),
            "open_question": study_question,
            "event_ids": [item.get("id") for item in study["events"]],
            "events": study["events"],
            "notice": "Contexto importado; não é nova fala nem transcrição reconstruída.",
        },
        "evidence": evidence,
        "execution": execution,
        "model_policy": policy,
        "events": [opened_event],
        "status": "active",
        "opened_at": now(),
        "notice": (
            "O registro conserva conteúdo informado; campos de ator, papel e origem não "
            "autenticam pessoas, autoria ou execução de modelo."
        ),
    }


def open_discussion(
    study_record: Path,
    kind: str,
    evidence_scope: str,
    object_text: str,
    object_version: str | None,
    source_note_paths: list[Path],
    execution_file: Path,
    destination: Path,
) -> dict[str, Any]:
    if kind not in DISCUSSION_KINDS or evidence_scope not in EVIDENCE_SCOPES:
        raise ValueError("Tipo ou contexto de evidência inválido")
    study, study_raw, question = load_study(study_record)
    policy = model_policy.active_policy(study)
    execution = validate_execution(execution_file, policy)
    evidence = validate_evidence(source_note_paths, study_record.parent)
    if evidence_scope == "idea_only" and evidence:
        raise ValueError("Ideia sem fontes não recebe fichamentos")
    if evidence_scope == "single_source" and len(evidence) != 1:
        raise ValueError("Fonte única exige exatamente um fichamento")
    if evidence_scope == "closed_corpus" and len(evidence) < 2:
        raise ValueError("Corpus delimitado exige ao menos dois fichamentos")
    if destination.exists() or destination.is_symlink():
        raise ValueError("Destino da discussão deve ser novo")
    destination = destination.resolve()
    if destination.is_relative_to(study_record.parent.resolve()):
        raise ValueError("Discussão não pode escrever dentro do estudo lido")
    destination.parent.mkdir(parents=True, exist_ok=True)
    staged = destination.parent / f".{destination.name}-{uuid.uuid4()}.tmp"
    staged.mkdir()
    try:
        (staged / "versions").mkdir()
        state = initial_state(
            study_record,
            study,
            study_raw,
            question,
            kind,
            evidence_scope,
            required_text(object_text, "object"),
            object_version,
            execution,
            policy,
            evidence,
        )
        serialized = json.dumps(state, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
        (staged / "state.json").write_bytes(serialized)
        (staged / "versions" / "000001.json").write_bytes(serialized)
        os.replace(staged, destination)
    except BaseException:
        shutil.rmtree(staged, ignore_errors=True)
        raise
    return {
        "session_id": state["session_id"],
        "session": str(destination),
        "status": state["status"],
        "evidence_scope": evidence_scope,
        "notice": state["notice"],
    }


def load_session(directory: Path) -> dict[str, Any]:
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("Sessão inexistente ou irregular")
    directory = directory.resolve()
    state, raw = read_json(directory / "state.json", "Estado da discussão")
    if state.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Schema da discussão não suportado")
    version = state.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise ValueError("Versão da discussão inválida")
    snapshot = directory / "versions" / f"{version:06d}.json"
    if snapshot.is_symlink() or not snapshot.is_file() or snapshot.read_bytes() != raw:
        raise ValueError("Estado da discussão diverge do snapshot")
    verify_inputs(state)
    return state


def verify_inputs(state: dict[str, Any]) -> None:
    study = state.get("study")
    if not isinstance(study, dict):
        raise ValueError("Vínculo do estudo inválido")
    snapshot_path = Path(
        required_text(
            study.get("opening_snapshot_path"), "study.opening_snapshot_path"
        )
    )
    if (
        snapshot_path.is_symlink()
        or not snapshot_path.is_file()
        or sha256(snapshot_path.read_bytes()) != study.get("opening_snapshot_sha256")
    ):
        raise ValueError("Snapshot de abertura do estudo mudou ou desapareceu")
    if "model_policy" in state:
        opening = json.loads(snapshot_path.read_bytes().decode("utf-8"))
        if not model_policy.fixed_at_snapshot(opening, state["model_policy"]):
            raise ValueError("Política de modelos da discussão diverge do snapshot de abertura")
    for item in state.get("evidence", []):
        if not isinstance(item, dict):
            raise ValueError("Evidência registrada inválida")
        note_path = Path(required_text(item.get("note_path"), "evidence.note_path"))
        source_path = Path(required_text(item.get("source_path"), "evidence.source_path"))
        if (
            note_path.is_symlink()
            or not note_path.is_file()
            or sha256(note_path.read_bytes()) != item.get("note_sha256")
        ):
            raise ValueError(f"Fichamento mudou: {item.get('note_id')}")
        if (
            source_path.is_symlink()
            or not source_path.is_file()
            or sha256(source_path.read_bytes()) != item.get("source_sha256")
        ):
            raise ValueError(f"Fonte mudou: {item.get('source_id')}")
    execution = state.get("execution")
    if not isinstance(execution, dict):
        raise ValueError("Metadados de execução inválidos")
    actors = [execution.get("conductor"), *execution.get("participants", [])]
    for actor in actors:
        if not isinstance(actor, dict):
            raise ValueError("Participante registrado inválido")
        receipt = actor.get("evidence")
        if receipt is None:
            continue
        if not isinstance(receipt, dict):
            raise ValueError("Evidência de transporte inválida")
        path = Path(required_text(receipt.get("path"), "execution.evidence.path"))
        if (
            path.is_symlink()
            or not path.is_file()
            or sha256(path.read_bytes()) != receipt.get("sha256")
            or path.stat().st_size != receipt.get("bytes")
        ):
            raise ValueError("Evidência de transporte mudou")


def inspect_study_progress(state: dict[str, Any]) -> dict[str, Any]:
    study = state["study"]
    opening_version = study["record_version"]
    record_path = Path(study["record_path"])
    try:
        current, _, _ = load_study(record_path)
        current_version: int | None = current["version"]
        current_manifest = study_artifact_manifest(record_path.parent)
    except (ValueError, OSError):
        return {
            "opening_version": opening_version,
            "current_version": None,
            "status": "current_record_unavailable",
            "reconciliation": "required_before_current_scope_is_used",
            "notice": (
                "A discussão histórica permanece legível pelo snapshot de abertura, "
                "mas o estado atual do estudo não pôde ser conferido."
            ),
        }
    changed_artifacts = current_manifest != study["opening_artifact_manifest"]
    if current_version == opening_version and not changed_artifacts:
        return {
            "opening_version": opening_version,
            "current_version": current_version,
            "status": "unchanged",
            "reconciliation": "not_required",
            "notice": "O estudo permanece na versão e nos artefatos da abertura.",
        }
    if current_version >= opening_version:
        return {
            "opening_version": opening_version,
            "current_version": current_version,
            "status": "advanced",
            "reconciliation": "required_if_scope_or_object_affected",
            "notice": (
                "O estudo avançou após a abertura; a discussão preserva o snapshot "
                "histórico e não trata essa versão como atual."
            ),
        }
    return {
        "opening_version": opening_version,
        "current_version": current_version,
        "status": "diverged",
        "reconciliation": "required_before_current_scope_is_used",
        "notice": (
            "A versão atual do estudo antecede a abertura; use o histórico e reconcilie "
            "o vínculo antes de tratar a discussão como contexto atual."
        ),
    }


def pending_question(state: dict[str, Any]) -> dict[str, Any] | None:
    answered = {
        item["reply_to"]
        for item in state["events"]
        if item["kind"] == "researcher_response"
    }
    for item in reversed(state["events"]):
        if item["kind"] == "assistant_question" and item["id"] not in answered:
            return item
    imported = state.get("study_context", {}).get("open_question")
    if isinstance(imported, dict) and imported.get("id") not in answered:
        return imported
    return None


def string_list(value: Any, field: str) -> list[str]:
    if not isinstance(value, list) or not all(
        isinstance(item, str) and item.strip() for item in value
    ):
        raise ValueError(f"Lista textual inválida em {field}")
    if len(value) != len(set(value)):
        raise ValueError(f"Itens repetidos em {field}")
    return value


def validate_event(payload: dict[str, Any], state: dict[str, Any]) -> dict[str, Any]:
    expected = {
        "schema_version",
        "session_id",
        "synthetic",
        "kind",
        "actor",
        "origin",
        "text",
        "participant_id",
        "reply_to",
        "source_refs",
        "relation_refs",
    }
    if set(payload) != expected or payload.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Evento não corresponde ao contrato público")
    if payload["session_id"] != state["session_id"]:
        raise ValueError("Evento pertence a outra discussão")
    if not isinstance(payload["synthetic"], bool):
        raise ValueError("synthetic deve ser booleano")
    kind = payload["kind"]
    if kind not in EVENT_KINDS:
        raise ValueError(f"Tipo de evento inválido: {kind}")
    text = required_text(payload["text"], "event.text")
    source_refs = string_list(payload["source_refs"], "source_refs")
    relation_refs = string_list(payload["relation_refs"], "relation_refs")
    known_sources = {item["note_id"] for item in state["evidence"]}
    if not set(source_refs).issubset(known_sources):
        raise ValueError("Evento referencia fonte ou fichamento não registrado")
    participant_id = payload["participant_id"]
    if payload["actor"] not in {"researcher", "assistant", "participant", "system"}:
        raise ValueError("Ator do evento inválido")
    participants = {
        item["participant_id"]: item
        for item in state["execution"]["participants"]
    }
    if participant_id is not None and participant_id not in participants:
        raise ValueError("Evento referencia participante inexistente")
    if participant_id is not None:
        participant = participants[participant_id]
        if (
            participant["context_kind"] == "independent_context"
            and participant["transport_status"] == "unavailable"
        ):
            raise ValueError(
                "Contexto independente indisponível não pode receber contribuição"
            )
    known_events = {item["id"]: item for item in state["events"]}
    if kind == "assistant_question":
        if state["kind"] != "grilling" or payload["actor"] != "assistant":
            raise ValueError("Pergunta do assistente pertence ao grilling")
        if payload["origin"] != "model_derived" or participant_id is None:
            raise ValueError("Pergunta precisa de origem e participante observáveis")
        if pending_question(state) is not None:
            raise ValueError("Responda ou suspenda a pergunta aberta antes de registrar outra")
    elif kind == "researcher_response":
        if payload["actor"] != "researcher" or payload["origin"] != "reported_observation":
            raise ValueError("Resposta do pesquisador precisa ser manifestação registrada")
        pending = pending_question(state)
        if pending is None or payload["reply_to"] != pending["id"]:
            raise ValueError("Resposta não corresponde à pergunta aberta")
    elif kind in {"suspend", "resume"}:
        if payload["actor"] != "researcher" or payload["origin"] != "reported_observation":
            raise ValueError("Mudança de estado exige manifestação registrada")
    elif kind == "close":
        researcher_close = (
            payload["actor"] == "researcher"
            and payload["origin"] == "reported_observation"
        )
        model_close = (
            payload["actor"] == "assistant"
            and payload["origin"] == "model_derived"
            and participant_id is None
            and bool(relation_refs)
        )
        if not researcher_close and not model_close:
            raise ValueError(
                "Encerramento exige manifestação registrada ou julgamento derivado "
                "rastreável"
            )
    else:
        if payload["origin"] not in {"model_derived", "reported_observation"}:
            raise ValueError("Origem do evento acadêmico inválida")
        if kind not in {"open_question", "summary"} and participant_id is None:
            raise ValueError("Evento acadêmico exige participante")
        if kind in {
            "position",
            "objection",
            "best_response",
            "change_of_view",
            "dissent",
        } and state["kind"] != "debate":
            raise ValueError(f"Evento {kind} pertence ao debate")
    if kind != "researcher_response" and payload["reply_to"] is not None:
        raise ValueError("reply_to inválido")
    if any(item not in known_events for item in relation_refs):
        raise ValueError("Evento referencia relação inexistente")
    if kind == "position" and relation_refs:
        raise ValueError("Posição inicial não referencia objeção anterior")
    if kind == "objection" and (
        len(relation_refs) != 1
        or known_events[relation_refs[0]]["kind"] not in {"position", "best_response"}
    ):
        raise ValueError("Objeção deve confrontar uma posição ou melhor resposta")
    if kind == "best_response" and (
        len(relation_refs) != 1
        or known_events[relation_refs[0]]["kind"] != "objection"
    ):
        raise ValueError("Melhor resposta deve apontar para uma objeção")
    if kind == "change_of_view" and len(relation_refs) != 1:
        raise ValueError("Mudança de entendimento deve apontar ao evento revisto")
    if kind == "dissent" and len(relation_refs) < 2:
        raise ValueError("Dissenso deve apontar às posições preservadas")
    if kind == "summary" and not relation_refs:
        raise ValueError("Síntese derivada deve apontar aos eventos usados")
    if kind in {"position", "objection", "best_response", "change_of_view", "dissent"}:
        if payload["actor"] != "participant":
            raise ValueError("Evento de debate deve identificar ator participante")
    if kind == "summary" and (
        payload["actor"] != "assistant" or payload["origin"] != "model_derived"
    ):
        raise ValueError("Síntese deve permanecer derivada do assistente")
    return {
        **payload,
        "id": f"event-{uuid.uuid4()}",
        "text": text,
        "source_refs": source_refs,
        "relation_refs": relation_refs,
        "observed_at": now(),
    }


def save_session(directory: Path, state: dict[str, Any]) -> None:
    directory = directory.resolve()
    previous_version = state["version"]
    next_version = previous_version + 1
    snapshot = directory / "versions" / f"{next_version:06d}.json"
    if snapshot.exists() or snapshot.is_symlink():
        raise ValueError("Snapshot seguinte já existe; nada foi alterado")
    state["version"] = next_version
    serialized = json.dumps(state, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
    staged_snapshot = stage_bytes(directory / "versions", ".snapshot-", serialized)
    try:
        staged_state = stage_bytes(directory, ".state-", serialized)
    except BaseException:
        staged_snapshot.unlink(missing_ok=True)
        state["version"] = previous_version
        raise
    snapshot_linked = False
    try:
        os.link(staged_snapshot, snapshot)
        snapshot_linked = True
        os.replace(staged_state, directory / "state.json")
    except BaseException:
        if snapshot_linked:
            snapshot.unlink(missing_ok=True)
        state["version"] = previous_version
        raise
    finally:
        staged_snapshot.unlink(missing_ok=True)
        staged_state.unlink(missing_ok=True)


def record_event(directory: Path, event_file: Path) -> dict[str, Any]:
    directory = directory.resolve()
    state = load_session(directory)
    progress = inspect_study_progress(state)
    if state["status"] == "closed":
        raise ValueError("Discussão encerrada não recebe novos eventos")
    payload, _ = read_json(event_file, "Evento")
    event = validate_event(payload, state)
    if state["status"] == "suspended" and event["kind"] != "resume":
        raise ValueError("Registre a retomada antes de continuar a discussão")
    state["events"].append(event)
    if event["kind"] == "suspend":
        state["status"] = "suspended"
    elif event["kind"] == "resume":
        state["status"] = "active"
    elif event["kind"] == "close":
        state["status"] = "closed"
    save_session(directory, state)
    return {
        "session_id": state["session_id"],
        "event_id": event["id"],
        "kind": event["kind"],
        "status": state["status"],
        "version": state["version"],
        "study_progress": progress,
        "notice": state["notice"],
    }


def resume_discussion(directory: Path) -> dict[str, Any]:
    state = load_session(directory)
    return {
        "state": state,
        "study_progress": inspect_study_progress(state),
        "open_question": pending_question(state),
        "dissents": [item for item in state["events"] if item["kind"] == "dissent"],
        "notice": state["notice"],
    }


def command_open(args: argparse.Namespace) -> None:
    output = open_discussion(
        Path(args.study_record),
        args.kind,
        args.evidence_scope,
        args.object,
        args.object_version,
        [Path(item) for item in args.source_note],
        Path(args.execution_file),
        Path(args.destination),
    )
    print(json.dumps(output, ensure_ascii=False))


def command_record(args: argparse.Namespace) -> None:
    print(
        json.dumps(
            record_event(Path(args.session), Path(args.event_file)), ensure_ascii=False
        )
    )


def command_resume(args: argparse.Namespace) -> None:
    print(json.dumps(resume_discussion(Path(args.session)), ensure_ascii=False))


def register_commands(subparsers: Any, prefix: str) -> None:
    opening = subparsers.add_parser(
        f"{prefix}open", description="Abre grilling ou debate com contexto declarado."
    )
    opening.add_argument("--study-record", required=True)
    opening.add_argument("--kind", choices=sorted(DISCUSSION_KINDS), required=True)
    opening.add_argument(
        "--evidence-scope", choices=sorted(EVIDENCE_SCOPES), required=True
    )
    opening.add_argument("--object", required=True)
    opening.add_argument("--object-version")
    opening.add_argument("--source-note", action="append", default=[])
    opening.add_argument("--execution-file", required=True)
    opening.add_argument("--destination", required=True)
    opening.set_defaults(handler=command_open)

    record = subparsers.add_parser(
        f"{prefix}record", description="Registra um evento efetivamente ocorrido."
    )
    record.add_argument("--session", required=True)
    record.add_argument("--event-file", required=True)
    record.set_defaults(handler=command_record)

    resume = subparsers.add_parser(
        f"{prefix}resume", description="Retoma estado, pergunta e dissensos registrados."
    )
    resume.add_argument("--session", required=True)
    resume.set_defaults(handler=command_resume)


def add_commands(subparsers: Any) -> None:
    register_commands(subparsers, "discussion-")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Registra grilling e debate sem gerar conteúdo acadêmico."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    register_commands(subparsers, "")
    return parser


def main() -> int:
    try:
        args = build_parser().parse_args()
        args.handler(args)
    except (ValueError, OSError) as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
