"""Registra decisões e aplica somente mudanças explicitamente autorizadas."""

from __future__ import annotations

import argparse
import copy
import difflib
import hashlib
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SCHEMA_VERSION = 1
DECISION_STATES = {
    "accept",
    "reject",
    "defer",
    "request_alternatives",
    "request_deeper",
    "no_change",
}
ASSOCIATED_SCOPES = {"bibliography", "attachment"}
SAFE_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")


class ReconciliationRequired(ValueError):
    def __init__(self, details: dict[str, Any]) -> None:
        super().__init__("A base da autorização mudou")
        self.details = details


class ApplicationFailed(OSError):
    def __init__(self, details: dict[str, Any]) -> None:
        super().__init__(details["message"])
        self.details = details


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Campo textual vazio ou inválido: {field}")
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


def write_exclusive(path: Path, content: bytes) -> None:
    if path.exists() or path.is_symlink():
        raise ValueError(f"Arquivo já existe e não será sobrescrito: {path}")
    with path.open("xb") as handle:
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())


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


def atomic_write(path: Path, content: bytes) -> None:
    staged = stage_bytes(path.parent, f".{path.name}-", content)
    try:
        os.replace(staged, path)
    finally:
        staged.unlink(missing_ok=True)


def validate_sha(value: Any, field: str) -> str:
    digest = required_text(value, field)
    if re.fullmatch(r"[0-9a-f]{64}", digest) is None:
        raise ValueError(f"SHA-256 inválido: {field}")
    return digest


def validate_roast_record(record: dict[str, Any], raw: bytes) -> dict[str, Any]:
    if record.get("schema_version") != 1:
        raise ValueError("Registro de roast usa schema não suportado")
    review_id = required_text(record.get("review_id"), "review_id")
    artifacts = record.get("artifacts")
    report = record.get("report")
    states = record.get("states")
    if not isinstance(artifacts, dict) or "manuscript" not in artifacts:
        raise ValueError("Registro de roast não contém manuscrito")
    if not isinstance(report, dict) or report.get("review_id") != review_id:
        raise ValueError("Parecer e registro de roast não correspondem")
    if not isinstance(states, dict) or states.get("report") != "recorded":
        raise ValueError("Parecer ainda não está registrado")
    findings = report.get("findings")
    if not isinstance(findings, list):
        raise ValueError("Parecer não contém lista de achados")
    finding_ids: list[str] = []
    for finding in findings:
        if not isinstance(finding, dict):
            raise ValueError("Parecer contém achado inválido")
        finding_id = safe_id(finding.get("finding_id"), "finding_id")
        if finding_id in finding_ids:
            raise ValueError(f"Achado repetido: {finding_id}")
        finding_ids.append(finding_id)

    verified_artifacts: dict[str, dict[str, Any]] = {}
    for artifact_id, artifact in artifacts.items():
        safe_id(artifact_id, "artifact_id")
        if not isinstance(artifact, dict) or artifact.get("artifact_id") != artifact_id:
            raise ValueError(f"Identidade inválida do artefato {artifact_id}")
        path = Path(required_text(artifact.get("path"), f"{artifact_id}.path"))
        expected_hash = validate_sha(artifact.get("sha256"), f"{artifact_id}.sha256")
        expected_size = artifact.get("bytes")
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Artefato do roast indisponível: {artifact_id}")
        content = path.read_bytes()
        if (
            not isinstance(expected_size, int)
            or isinstance(expected_size, bool)
            or len(content) != expected_size
            or sha256(content) != expected_hash
        ):
            raise ValueError(f"Artefato do roast mudou: {artifact_id}")
        verified_artifacts[artifact_id] = copy.deepcopy(artifact)
    manuscript = verified_artifacts["manuscript"]
    required_text(manuscript.get("version"), "manuscript.version")
    Path(manuscript["path"]).read_bytes().decode("utf-8")
    return {
        "review_id": review_id,
        "review_record_sha256": sha256(raw),
        "artifacts": verified_artifacts,
        "finding_ids": finding_ids,
    }


def initial_state(
    revision_id: str,
    roast_path: Path,
    verified: dict[str, Any],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    event_id = f"evt-{uuid.uuid4()}"
    manuscript = verified["artifacts"]["manuscript"]
    event = {
        "id": event_id,
        "kind": "revision_opened",
        "actor": "system",
        "origin": "observed_operation",
        "text": "Revisão aberta a partir de parecer e artefatos fixados.",
        "observed_at": now(),
        "review_id": verified["review_id"],
    }
    state = {
        "schema_version": SCHEMA_VERSION,
        "revision_id": revision_id,
        "state_version": 1,
        "status": "active",
        "review_id": verified["review_id"],
        "source": {
            "roast_record_path": str(roast_path.resolve()),
            "roast_record_sha256": verified["review_record_sha256"],
            "artifacts": verified["artifacts"],
        },
        "finding_ids": verified["finding_ids"],
        "manuscript": {
            "version": 1,
            "label": manuscript["version"],
            "sha256": manuscript["sha256"],
            "relative_path": "versions/000001.md",
            "source_path": manuscript["path"],
        },
        "decisions": [],
        "proposals": [],
        "authorizations": [],
        "applications": [],
        "last_event_id": event_id,
        "notice": (
            "Ator e origem registram a manifestação informada; não autenticam identidade "
            "humana nem convertem concordância em autorização de aplicar."
        ),
    }
    return state, [event]


def open_revision(roast_record: Path, destination: Path) -> dict[str, Any]:
    record, raw = read_json(roast_record, "Registro de roast")
    verified = validate_roast_record(record, raw)
    if destination.exists() or destination.is_symlink():
        raise ValueError("O destino da revisão deve ser novo")
    destination = destination.resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    staged = destination.parent / f".{destination.name}-{uuid.uuid4()}.tmp"
    staged.mkdir()
    try:
        for relative in ("snapshots", "versions", "proposals", "authorizations", "comparisons"):
            (staged / relative).mkdir()
        revision_id = f"revision-{uuid.uuid4()}"
        state, events = initial_state(revision_id, roast_record, verified)
        serialized = json.dumps(state, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
        event_lines = b"".join(
            json.dumps(item, ensure_ascii=False).encode("utf-8") + b"\n"
            for item in events
        )
        manuscript_source = Path(verified["artifacts"]["manuscript"]["path"])
        (staged / "review.json").write_bytes(raw)
        (staged / "versions" / "000001.md").write_bytes(
            manuscript_source.read_bytes()
        )
        (staged / "state.json").write_bytes(serialized)
        (staged / "events.jsonl").write_bytes(event_lines)
        (staged / "snapshots" / "000001.json").write_bytes(serialized)
        os.replace(staged, destination)
    except BaseException:
        shutil.rmtree(staged, ignore_errors=True)
        raise
    return {
        "revision_id": state["revision_id"],
        "review_id": state["review_id"],
        "revision": str(destination),
        "manuscript": state["manuscript"],
        "notice": state["notice"],
    }


def load_revision(directory: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    if directory.is_symlink():
        raise ValueError("A revisão não pode ser link simbólico")
    directory = directory.resolve()
    state_path = directory / "state.json"
    events_path = directory / "events.jsonl"
    if state_path.is_symlink() or events_path.is_symlink():
        raise ValueError("Estado e eventos não podem ser links simbólicos")
    try:
        serialized = state_path.read_bytes()
        state = json.loads(serialized.decode("utf-8"))
        events = [
            json.loads(line)
            for line in events_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("Estado ou eventos da revisão são inválidos") from exc
    if not isinstance(state, dict) or state.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Schema da revisão não suportado")
    state_version = state.get("state_version")
    if not isinstance(state_version, int) or isinstance(state_version, bool) or state_version < 1:
        raise ValueError("Versão do estado inválida")
    snapshot = directory / "snapshots" / f"{state_version:06d}.json"
    if snapshot.is_symlink() or not snapshot.is_file() or snapshot.read_bytes() != serialized:
        raise ValueError("Estado atual diverge de seu snapshot")
    if not events or state.get("last_event_id") != events[-1].get("id"):
        raise ValueError("Último evento da revisão é inválido")
    manuscript = state.get("manuscript")
    if not isinstance(manuscript, dict):
        raise ValueError("Estado do manuscrito inválido")
    manuscript_path = directory / required_text(
        manuscript.get("relative_path"), "manuscript.relative_path"
    )
    if (
        manuscript_path.is_symlink()
        or not manuscript_path.resolve().is_relative_to(directory)
        or not manuscript_path.is_file()
        or sha256(manuscript_path.read_bytes()) != manuscript.get("sha256")
    ):
        raise ValueError("Versão atual do manuscrito é inválida")
    return state, events


def persist_state(
    directory: Path, state: dict[str, Any], events: list[dict[str, Any]]
) -> None:
    previous_version = state["state_version"]
    next_version = previous_version + 1
    snapshot = directory / "snapshots" / f"{next_version:06d}.json"
    if snapshot.exists() or snapshot.is_symlink():
        raise ValueError(f"Snapshot {next_version} já existe; nada foi alterado")
    state_path = directory / "state.json"
    events_path = directory / "events.jsonl"
    previous_state = state_path.read_bytes()
    previous_events = events_path.read_bytes()
    state["state_version"] = next_version
    serialized = json.dumps(state, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
    event_lines = b"".join(
        json.dumps(item, ensure_ascii=False).encode("utf-8") + b"\n"
        for item in events
    )
    snapshot_created = False
    state_replaced = False
    events_replaced = False
    try:
        write_exclusive(snapshot, serialized)
        snapshot_created = True
        atomic_write(state_path, serialized)
        state_replaced = True
        atomic_write(events_path, event_lines)
        events_replaced = True
    except BaseException:
        if events_replaced:
            atomic_write(events_path, previous_events)
        if state_replaced:
            atomic_write(state_path, previous_state)
        if snapshot_created:
            snapshot.unlink(missing_ok=True)
        state["state_version"] = previous_version
        raise


def add_event(
    state: dict[str, Any],
    events: list[dict[str, Any]],
    *,
    kind: str,
    actor: str,
    origin: str,
    text: str,
    synthetic: bool,
    **details: Any,
) -> dict[str, Any]:
    event = {
        "id": f"evt-{uuid.uuid4()}",
        "kind": kind,
        "actor": actor,
        "origin": origin,
        "text": text,
        "observed_at": now(),
        "synthetic": synthetic,
        **details,
    }
    events.append(event)
    state["last_event_id"] = event["id"]
    return event


def record_decision(
    directory: Path,
    finding_id: str,
    decision_state: str,
    text: str,
    synthetic: bool,
) -> dict[str, Any]:
    directory = directory.resolve()
    state, events = load_revision(directory)
    if finding_id not in state["finding_ids"]:
        raise ValueError(f"Achado inexistente no parecer: {finding_id}")
    if decision_state not in DECISION_STATES:
        raise ValueError(f"Estado de decisão inválido: {decision_state}")
    decision_text = required_text(text, "text")
    event = add_event(
        state,
        events,
        kind="researcher_decision",
        actor="pesquisador",
        origin="reported_observation",
        text=decision_text,
        synthetic=synthetic,
        finding_id=finding_id,
        decision_state=decision_state,
    )
    decision = {
        "decision_event_id": event["id"],
        "finding_id": finding_id,
        "state": decision_state,
        "text": decision_text,
        "actor": "pesquisador",
        "origin": "reported_observation",
        "synthetic": synthetic,
        "recorded_at": event["observed_at"],
    }
    state["decisions"].append(decision)
    persist_state(directory, state, events)
    return {
        "revision_id": state["revision_id"],
        "decision_event_id": event["id"],
        "decision": decision,
        "manuscript": state["manuscript"],
        "notice": (
            "A decisão foi registrada sem aplicar mudança. A origem informada não "
            "autentica identidade humana."
        ),
    }


def validate_plan(
    plan: dict[str, Any], state: dict[str, Any], base: bytes
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    expected = {
        "schema_version",
        "review_id",
        "base_manuscript_version",
        "base_manuscript_sha256",
        "synthetic",
        "summary",
        "changes",
        "associated_writes",
    }
    if set(plan) != expected or plan.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Proposta não corresponde ao contrato público")
    if plan["review_id"] != state["review_id"]:
        raise ValueError("Proposta pertence a outro parecer")
    if (
        plan["base_manuscript_version"] != state["manuscript"]["version"]
        or plan["base_manuscript_sha256"] != state["manuscript"]["sha256"]
    ):
        raise ValueError("Proposta não corresponde à versão ativa do manuscrito")
    if not isinstance(plan["synthetic"], bool):
        raise ValueError("Campo synthetic inválido na proposta")
    required_text(plan["summary"], "summary")
    changes = plan["changes"]
    writes = plan["associated_writes"]
    if not isinstance(changes, list) or not isinstance(writes, list):
        raise ValueError("Mudanças e escritas associadas devem formar listas")
    if not changes and not writes:
        raise ValueError("Proposta vazia não cria objeto de alteração")
    change_ids: set[str] = set()
    intervals: list[tuple[int, int, str]] = []
    for index, change in enumerate(changes):
        expected_change = {
            "change_id",
            "finding_id",
            "start_byte",
            "end_byte",
            "replacement",
        }
        if not isinstance(change, dict) or set(change) != expected_change:
            raise ValueError(f"Mudança inválida na posição {index}")
        change_id = safe_id(change["change_id"], f"changes[{index}].change_id")
        if change_id in change_ids:
            raise ValueError(f"Mudança repetida: {change_id}")
        change_ids.add(change_id)
        if change["finding_id"] not in state["finding_ids"]:
            raise ValueError(f"Mudança aponta para achado inexistente: {change_id}")
        start = change["start_byte"]
        end = change["end_byte"]
        if (
            not isinstance(start, int)
            or isinstance(start, bool)
            or not isinstance(end, int)
            or isinstance(end, bool)
            or start < 0
            or end <= start
            or end > len(base)
        ):
            raise ValueError(f"Intervalo inválido na mudança {change_id}")
        if not isinstance(change["replacement"], str):
            raise ValueError(f"Substituição inválida na mudança {change_id}")
        intervals.append((start, end, change_id))
    intervals.sort()
    for previous, current in zip(intervals, intervals[1:]):
        if current[0] < previous[1]:
            raise ValueError(
                f"Mudanças sobrepostas: {previous[2]} e {current[2]}"
            )
    write_ids: set[str] = set()
    write_targets: set[tuple[str, str]] = set()
    for index, write in enumerate(writes):
        expected_write = {
            "write_id",
            "finding_id",
            "scope",
            "relative_path",
            "expected_sha256",
            "content",
        }
        if not isinstance(write, dict) or set(write) != expected_write:
            raise ValueError(f"Escrita associada inválida na posição {index}")
        write_id = safe_id(write["write_id"], f"associated_writes[{index}].write_id")
        if write_id in write_ids:
            raise ValueError(f"Escrita associada repetida: {write_id}")
        write_ids.add(write_id)
        if write["finding_id"] not in state["finding_ids"]:
            raise ValueError(f"Escrita aponta para achado inexistente: {write_id}")
        if write["scope"] not in ASSOCIATED_SCOPES:
            raise ValueError(f"Escopo associado inválido: {write_id}")
        relative = Path(required_text(write["relative_path"], f"{write_id}.relative_path"))
        if relative.is_absolute() or relative == Path(".") or ".." in relative.parts:
            raise ValueError(f"Caminho relativo inválido: {write_id}")
        target_key = (write["scope"], relative.as_posix())
        if target_key in write_targets:
            raise ValueError(f"Destino associado repetido: {write_id}")
        write_targets.add(target_key)
        expected_hash = write["expected_sha256"]
        if expected_hash is not None:
            validate_sha(expected_hash, f"{write_id}.expected_sha256")
        if not isinstance(write["content"], str):
            raise ValueError(f"Conteúdo associado inválido: {write_id}")
    return changes, writes


def record_proposal(directory: Path, proposal_file: Path) -> dict[str, Any]:
    directory = directory.resolve()
    state, events = load_revision(directory)
    plan, raw = read_json(proposal_file, "Proposta")
    base_path = directory / state["manuscript"]["relative_path"]
    changes, writes = validate_plan(plan, state, base_path.read_bytes())
    proposal_id = f"proposal-{uuid.uuid4()}"
    stored_path = directory / "proposals" / f"{proposal_id}.json"
    stored = {
        **plan,
        "proposal_id": proposal_id,
        "input_sha256": sha256(raw),
        "origin": "model_proposal",
        "recorded_at": now(),
    }
    write_exclusive(
        stored_path,
        json.dumps(stored, ensure_ascii=False, indent=2).encode("utf-8") + b"\n",
    )
    try:
        event = add_event(
            state,
            events,
            kind="change_proposal",
            actor="assistente",
            origin="model_proposal",
            text=plan["summary"],
            synthetic=plan["synthetic"],
            proposal_id=proposal_id,
            change_ids=[item["change_id"] for item in changes],
            associated_write_ids=[item["write_id"] for item in writes],
        )
        state["proposals"].append(
            {
                "proposal_id": proposal_id,
                "relative_path": str(stored_path.relative_to(directory)),
                "sha256": sha256(stored_path.read_bytes()),
                "event_id": event["id"],
                "base_manuscript_version": plan["base_manuscript_version"],
                "base_manuscript_sha256": plan["base_manuscript_sha256"],
                "status": "proposed",
            }
        )
        persist_state(directory, state, events)
    except BaseException:
        stored_path.unlink(missing_ok=True)
        raise
    return {
        "revision_id": state["revision_id"],
        "proposal_id": proposal_id,
        "proposal_event_id": event["id"],
        "status": "proposed",
        "notice": "A proposta não constitui decisão nem autorização de aplicar.",
    }


def stored_object(
    directory: Path, entry: dict[str, Any], label: str
) -> dict[str, Any]:
    path = directory / required_text(entry.get("relative_path"), f"{label}.relative_path")
    if (
        path.is_symlink()
        or not path.resolve().is_relative_to(directory)
        or not path.is_file()
        or sha256(path.read_bytes()) != entry.get("sha256")
    ):
        raise ValueError(f"{label} armazenado diverge de sua identidade")
    value, _ = read_json(path, label)
    return value


def latest_decisions(state: dict[str, Any]) -> dict[str, dict[str, Any]]:
    latest: dict[str, dict[str, Any]] = {}
    for decision in state["decisions"]:
        latest[decision["finding_id"]] = decision
    return latest


def validate_order(
    order: dict[str, Any],
    state: dict[str, Any],
    proposal: dict[str, Any],
) -> tuple[list[str], list[str], list[str]]:
    expected = {
        "schema_version",
        "review_id",
        "proposal_id",
        "base_manuscript_version",
        "base_manuscript_sha256",
        "change_ids",
        "associated_write_ids",
        "source_decision_event_ids",
    }
    if set(order) != expected or order.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Ordem não corresponde ao contrato público")
    if order["review_id"] != state["review_id"]:
        raise ValueError("Ordem pertence a outro parecer")
    if order["proposal_id"] != proposal["proposal_id"]:
        raise ValueError("Ordem pertence a outra proposta")
    proposal_base = (
        proposal["base_manuscript_version"],
        proposal["base_manuscript_sha256"],
    )
    order_base = (
        order["base_manuscript_version"],
        order["base_manuscript_sha256"],
    )
    if order_base != proposal_base:
        raise ValueError("Proposta pertence a outra versão do manuscrito")
    if (
        order["base_manuscript_version"] != state["manuscript"]["version"]
        or order["base_manuscript_sha256"] != state["manuscript"]["sha256"]
    ):
        raise ValueError("Ordem pertence a outra versão do manuscrito")
    change_ids = order["change_ids"]
    write_ids = order["associated_write_ids"]
    decision_ids = order["source_decision_event_ids"]
    for value, field in (
        (change_ids, "change_ids"),
        (write_ids, "associated_write_ids"),
        (decision_ids, "source_decision_event_ids"),
    ):
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise ValueError(f"Lista inválida em {field}")
        if len(value) != len(set(value)):
            raise ValueError(f"Itens repetidos em {field}")
    if not change_ids and not write_ids:
        raise ValueError("Ordem vazia não cria autorização de aplicação")
    changes = {item["change_id"]: item for item in proposal["changes"]}
    writes = {item["write_id"]: item for item in proposal["associated_writes"]}
    unknown_changes = set(change_ids) - set(changes)
    unknown_writes = set(write_ids) - set(writes)
    if unknown_changes or unknown_writes:
        unknown = sorted(unknown_changes | unknown_writes)[0]
        raise ValueError(f"Ordem aponta para alteração inexistente: {unknown}")
    selected = [changes[item] for item in change_ids] + [writes[item] for item in write_ids]
    findings = {item["finding_id"] for item in selected}
    latest = latest_decisions(state)
    required_decisions: set[str] = set()
    for finding_id in findings:
        decision = latest.get(finding_id)
        if decision is None or decision["state"] != "accept":
            raise ValueError(f"Achado não está aceito para autorização: {finding_id}")
        required_decisions.add(decision["decision_event_id"])
    if set(decision_ids) != required_decisions:
        raise ValueError("Ordem não referencia exatamente as decisões aceitas aplicáveis")
    return change_ids, write_ids, decision_ids


def record_authorization(
    directory: Path,
    order_file: Path,
    text: str,
    synthetic: bool,
) -> dict[str, Any]:
    directory = directory.resolve()
    state, events = load_revision(directory)
    order, raw = read_json(order_file, "Ordem")
    proposal_entry = next(
        (
            item
            for item in state["proposals"]
            if item["proposal_id"] == order.get("proposal_id")
        ),
        None,
    )
    if proposal_entry is None:
        raise ValueError("Proposta da ordem não está registrada")
    proposal = stored_object(directory, proposal_entry, "Proposta")
    change_ids, write_ids, decision_ids = validate_order(order, state, proposal)
    authorization_text = required_text(text, "text")
    event = add_event(
        state,
        events,
        kind="application_authorization",
        actor="pesquisador",
        origin="reported_observation",
        text=authorization_text,
        synthetic=synthetic,
        proposal_id=proposal["proposal_id"],
        change_ids=change_ids,
        associated_write_ids=write_ids,
        source_decision_event_ids=decision_ids,
    )
    stored_path = directory / "authorizations" / f"{event['id']}.json"
    authorization = {
        **order,
        "authorization_event_id": event["id"],
        "text": authorization_text,
        "actor": "pesquisador",
        "origin": "reported_observation",
        "synthetic": synthetic,
        "order_input_sha256": sha256(raw),
        "proposal_sha256": proposal_entry["sha256"],
        "review_record_sha256": state["source"]["roast_record_sha256"],
        "status": "authorized",
        "recorded_at": event["observed_at"],
    }
    write_exclusive(
        stored_path,
        json.dumps(authorization, ensure_ascii=False, indent=2).encode("utf-8")
        + b"\n",
    )
    try:
        state["authorizations"].append(
            {
                "authorization_event_id": event["id"],
                "relative_path": str(stored_path.relative_to(directory)),
                "sha256": sha256(stored_path.read_bytes()),
                "proposal_id": proposal["proposal_id"],
                "status": "authorized",
            }
        )
        persist_state(directory, state, events)
    except BaseException:
        stored_path.unlink(missing_ok=True)
        raise
    return {
        "revision_id": state["revision_id"],
        "authorization_event_id": event["id"],
        "status": "authorized",
        "change_ids": change_ids,
        "associated_write_ids": write_ids,
        "notice": (
            "A ordem foi registrada com alcance delimitado. Os campos de ator e origem "
            "não autenticam a pessoa que a manifestou."
        ),
    }


def associated_root_spec(value: str) -> tuple[str, Path]:
    scope, separator, raw_path = value.partition("=")
    if not separator or scope not in ASSOCIATED_SCOPES or not raw_path:
        raise argparse.ArgumentTypeError(
            "associated-root deve usar bibliography=CAMINHO ou attachment=CAMINHO"
        )
    return scope, Path(raw_path)


def verify_authorization_base(state: dict[str, Any]) -> None:
    changed: list[str] = []
    source = state["source"]
    roast_path = Path(source["roast_record_path"])
    if (
        roast_path.is_symlink()
        or not roast_path.is_file()
        or sha256(roast_path.read_bytes()) != source["roast_record_sha256"]
    ):
        changed.append("review_record")
    for artifact_id, artifact in source["artifacts"].items():
        path = Path(artifact["path"])
        if (
            path.is_symlink()
            or not path.is_file()
            or sha256(path.read_bytes()) != artifact["sha256"]
            or path.stat().st_size != artifact["bytes"]
        ):
            changed.append(artifact_id)
    if changed:
        raise ReconciliationRequired(
            {
                "status": "needs_reconciliation",
                "changed_artifacts": sorted(set(changed)),
                "proposal": (
                    "Prepare novo roast, decisões e ordem sobre a base atual; nenhuma "
                    "mudança foi aplicada."
                ),
            }
        )


def apply_changes(base: bytes, changes: list[dict[str, Any]]) -> bytes:
    result = base
    for change in sorted(changes, key=lambda item: item["start_byte"], reverse=True):
        result = (
            result[: change["start_byte"]]
            + change["replacement"].encode("utf-8")
            + result[change["end_byte"] :]
        )
    result.decode("utf-8")
    return result


def comparison(previous: bytes, current: bytes, old_version: int, new_version: int) -> bytes:
    lines = difflib.unified_diff(
        previous.decode("utf-8").splitlines(keepends=True),
        current.decode("utf-8").splitlines(keepends=True),
        fromfile=f"manuscrito-v{old_version}",
        tofile=f"manuscrito-v{new_version}",
    )
    return "".join(lines).encode("utf-8")


def target_for_write(
    write: dict[str, Any], roots: dict[str, Path]
) -> tuple[Path, bytes | None, bytes]:
    scope = write["scope"]
    if scope not in roots:
        raise ValueError(f"Falta raiz autorizada para o escopo {scope}")
    provided_root = roots[scope]
    if provided_root.is_symlink():
        raise ValueError(f"Raiz associada não pode ser link simbólico: {scope}")
    root = provided_root.resolve()
    relative = Path(write["relative_path"])
    target = root / relative
    if target.is_symlink() or not target.resolve().is_relative_to(root):
        raise ValueError(f"Escrita associada sai da raiz autorizada: {write['write_id']}")
    target = target.resolve()
    previous = target.read_bytes() if target.exists() and target.is_file() else None
    if target.exists() and not target.is_file():
        raise ValueError(f"Destino associado não é arquivo: {write['write_id']}")
    expected = write["expected_sha256"]
    if expected is None and previous is not None:
        raise ReconciliationRequired(
            {
                "status": "needs_reconciliation",
                "changed_artifacts": [write["write_id"]],
                "proposal": "O destino associado já existe; atualize a proposta e a ordem.",
            }
        )
    if expected is not None and (previous is None or sha256(previous) != expected):
        raise ReconciliationRequired(
            {
                "status": "needs_reconciliation",
                "changed_artifacts": [write["write_id"]],
                "proposal": "A escrita associada mudou; atualize a proposta e a ordem.",
            }
        )
    return target, previous, write["content"].encode("utf-8")


def validate_associated_targets(
    directory: Path,
    state: dict[str, Any],
    targets: list[tuple[str, Path]],
) -> None:
    protected = {
        Path(state["source"]["roast_record_path"]).resolve(),
        *(
            Path(artifact["path"]).resolve()
            for artifact in state["source"]["artifacts"].values()
        ),
    }
    seen: dict[Path, str] = {}
    for target_id, target in targets:
        resolved = target.resolve()
        if resolved.is_relative_to(directory) or resolved in protected:
            raise ValueError(
                f"Destino associado colide com artefato protegido: {target_id}"
            )
        previous_id = seen.get(resolved)
        if previous_id is not None:
            raise ValueError(
                "Escritas associadas apontam ao mesmo destino: "
                f"{previous_id}, {target_id}"
            )
        seen[resolved] = target_id


def record_failed_application(
    directory: Path,
    state: dict[str, Any],
    events: list[dict[str, Any]],
    authorization_id: str,
    message: str,
    completed: list[str],
) -> dict[str, Any]:
    failure = {
        "authorization_event_id": authorization_id,
        "status": "failed" if not completed else "partial",
        "message": message,
        "completed": completed,
        "resumable": True,
        "recorded_at": now(),
    }
    event = add_event(
        state,
        events,
        kind="application_failed",
        actor="system",
        origin="observed_operation",
        text="Aplicação falhou sem ser apresentada como concluída.",
        synthetic=False,
        **failure,
    )
    failure["event_id"] = event["id"]
    state["applications"].append(failure)
    persist_state(directory, state, events)
    return failure


def apply_authorization(
    directory: Path,
    authorization_id: str,
    root_specs: list[tuple[str, Path]],
) -> dict[str, Any]:
    directory = directory.resolve()
    state, events = load_revision(directory)
    authorization_entry = next(
        (
            item
            for item in state["authorizations"]
            if item["authorization_event_id"] == authorization_id
        ),
        None,
    )
    if authorization_entry is None:
        raise ValueError("Autorização inexistente na revisão")
    if authorization_entry["status"] != "authorized":
        raise ValueError("Autorização já foi aplicada ou deixou de estar ativa")
    authorization = stored_object(directory, authorization_entry, "Autorização")
    proposal_entry = next(
        (
            item
            for item in state["proposals"]
            if item["proposal_id"] == authorization["proposal_id"]
        ),
        None,
    )
    if proposal_entry is None:
        raise ValueError("Proposta autorizada não está registrada")
    proposal = stored_object(directory, proposal_entry, "Proposta")
    if (
        authorization["proposal_sha256"] != proposal_entry["sha256"]
        or authorization["review_record_sha256"]
        != state["source"]["roast_record_sha256"]
    ):
        raise ReconciliationRequired(
            {
                "status": "needs_reconciliation",
                "changed_artifacts": ["authorization_base"],
                "proposal": "A proposta ou o parecer diverge da base autorizada.",
            }
        )
    proposal_base = (
        proposal["base_manuscript_version"],
        proposal["base_manuscript_sha256"],
    )
    authorization_base = (
        authorization["base_manuscript_version"],
        authorization["base_manuscript_sha256"],
    )
    if proposal_base != authorization_base:
        raise ReconciliationRequired(
            {
                "status": "needs_reconciliation",
                "changed_artifacts": ["proposal_base"],
                "proposal": "A ordem não corresponde à base da proposta autorizada.",
            }
        )
    if (
        authorization["base_manuscript_version"] != state["manuscript"]["version"]
        or authorization["base_manuscript_sha256"] != state["manuscript"]["sha256"]
    ):
        raise ReconciliationRequired(
            {
                "status": "needs_reconciliation",
                "changed_artifacts": ["active_manuscript"],
                "proposal": "A versão ativa mudou; prepare nova proposta e ordem.",
            }
        )
    verify_authorization_base(state)

    changes_by_id = {item["change_id"]: item for item in proposal["changes"]}
    writes_by_id = {
        item["write_id"]: item for item in proposal["associated_writes"]
    }
    selected_changes = [
        changes_by_id[item] for item in authorization["change_ids"]
    ]
    selected_writes = [
        writes_by_id[item] for item in authorization["associated_write_ids"]
    ]
    latest = latest_decisions(state)
    for item in [*selected_changes, *selected_writes]:
        decision = latest.get(item["finding_id"])
        if (
            decision is None
            or decision["state"] != "accept"
            or decision["decision_event_id"]
            not in authorization["source_decision_event_ids"]
        ):
            raise ReconciliationRequired(
                {
                    "status": "needs_reconciliation",
                    "changed_artifacts": [item["finding_id"]],
                    "proposal": "A decisão atual não sustenta mais a ordem de aplicação.",
                }
            )

    roots: dict[str, Path] = {}
    for scope, path in root_specs:
        if scope in roots:
            raise ValueError(f"Raiz associada repetida: {scope}")
        roots[scope] = path
    current_path = directory / state["manuscript"]["relative_path"]
    previous_manuscript = current_path.read_bytes()
    new_manuscript = apply_changes(previous_manuscript, selected_changes)
    old_version = state["manuscript"]["version"]
    new_version = old_version + 1
    final_targets: list[tuple[str, Path, bytes | None, bytes]] = []
    manuscript_path: Path | None = None
    comparison_path: Path | None = None
    if selected_changes:
        manuscript_path = directory / "versions" / f"{new_version:06d}.md"
        comparison_path = (
            directory
            / "comparisons"
            / f"{old_version:06d}-{new_version:06d}.diff"
        )
        if manuscript_path.exists() or comparison_path.exists():
            raise ValueError("Arquivos da nova versão já existem; nada foi aplicado")
        final_targets.extend(
            [
                ("manuscript", manuscript_path, None, new_manuscript),
                (
                    "comparison",
                    comparison_path,
                    None,
                    comparison(
                        previous_manuscript,
                        new_manuscript,
                        old_version,
                        new_version,
                    ),
                ),
            ]
        )
    associated_results: list[dict[str, Any]] = []
    associated_targets: list[tuple[str, Path]] = []
    for write in selected_writes:
        target, previous, content = target_for_write(write, roots)
        associated_targets.append((write["write_id"], target))
        final_targets.append((write["write_id"], target, previous, content))
        associated_results.append(
            {
                "write_id": write["write_id"],
                "finding_id": write["finding_id"],
                "scope": write["scope"],
                "path": str(target),
                "previous_sha256": sha256(previous) if previous is not None else None,
                "new_sha256": sha256(content),
                "status": "applied",
            }
        )
    validate_associated_targets(directory, state, associated_targets)

    staged: list[tuple[str, Path, Path, bytes | None]] = []
    installed: list[tuple[str, Path, bytes | None]] = []
    original_state = copy.deepcopy(state)
    original_events = copy.deepcopy(events)
    try:
        for target_id, target, previous, content in final_targets:
            target.parent.mkdir(parents=True, exist_ok=True)
            staged_path = stage_bytes(
                target.parent, f".{target.name}.revision-", content
            )
            staged.append((target_id, staged_path, target, previous))
        for target_id, staged_path, target, previous in staged:
            os.replace(staged_path, target)
            installed.append((target_id, target, previous))

        application_event = add_event(
            state,
            events,
            kind="authorized_application",
            actor="system",
            origin="observed_operation",
            text="Conjunto delimitado pela ordem foi aplicado em nova versão local.",
            synthetic=authorization["synthetic"],
            authorization_event_id=authorization_id,
            proposal_id=proposal["proposal_id"],
            applied_change_ids=authorization["change_ids"],
            applied_associated_write_ids=authorization["associated_write_ids"],
        )
        if selected_changes and manuscript_path is not None:
            state["manuscript"] = {
                **state["manuscript"],
                "version": new_version,
                "label": f"revision-{new_version}",
                "sha256": sha256(new_manuscript),
                "relative_path": str(manuscript_path.relative_to(directory)),
            }
        authorization_entry["status"] = "applied"
        authorized_total = len(proposal["changes"]) + len(
            proposal["associated_writes"]
        )
        applied_total = len(selected_changes) + len(selected_writes)
        proposal_entry["status"] = (
            "applied" if applied_total == authorized_total else "partially_applied"
        )
        application = {
            "event_id": application_event["id"],
            "authorization_event_id": authorization_id,
            "status": "complete",
            "base_manuscript_version": old_version,
            "result_manuscript_version": new_version if selected_changes else old_version,
            "applied_change_ids": authorization["change_ids"],
            "applied_associated_write_ids": authorization["associated_write_ids"],
            "associated_writes": associated_results,
            "resumable": False,
            "recorded_at": application_event["observed_at"],
        }
        state["applications"].append(application)
        persist_state(directory, state, events)
    except Exception as exc:
        for _, staged_path, _, _ in staged:
            staged_path.unlink(missing_ok=True)
        residual: list[str] = []
        for target_id, target, previous in reversed(installed):
            try:
                if previous is None:
                    target.unlink(missing_ok=True)
                else:
                    atomic_write(target, previous)
            except OSError:
                residual.append(target_id)
        try:
            failure = record_failed_application(
                directory,
                original_state,
                original_events,
                authorization_id,
                str(exc),
                sorted(residual),
            )
        except Exception:
            failure = {
                "authorization_event_id": authorization_id,
                "status": "partial" if residual else "failed",
                "message": str(exc),
                "completed": sorted(residual),
                "resumable": True,
                "recorded": False,
            }
        raise ApplicationFailed(failure) from exc
    finally:
        for _, staged_path, _, _ in staged:
            staged_path.unlink(missing_ok=True)

    return {
        "revision_id": state["revision_id"],
        "status": "complete",
        "authorization_event_id": authorization_id,
        "manuscript_version": state["manuscript"]["version"],
        "manuscript_path": str(directory / state["manuscript"]["relative_path"]),
        "comparison_path": str(comparison_path) if comparison_path else None,
        "applied_change_ids": authorization["change_ids"],
        "applied_associated_write_ids": authorization["associated_write_ids"],
        "associated_writes": associated_results,
        "notice": (
            "Somente os IDs enumerados foram aplicados. O original e o histórico foram "
            "preservados; a nova versão ainda exige conferência do pesquisador."
        ),
    }


def command_open(args: argparse.Namespace) -> None:
    print(
        json.dumps(
            open_revision(Path(args.roast_record), Path(args.destination)),
            ensure_ascii=False,
        )
    )


def command_decide(args: argparse.Namespace) -> None:
    print(
        json.dumps(
            record_decision(
                Path(args.revision),
                args.finding_id,
                args.state,
                args.text,
                args.synthetic,
            ),
            ensure_ascii=False,
        )
    )


def command_propose(args: argparse.Namespace) -> None:
    print(
        json.dumps(
            record_proposal(Path(args.revision), Path(args.proposal_file)),
            ensure_ascii=False,
        )
    )


def command_authorize(args: argparse.Namespace) -> None:
    print(
        json.dumps(
            record_authorization(
                Path(args.revision),
                Path(args.order_file),
                args.text,
                args.synthetic,
            ),
            ensure_ascii=False,
        )
    )


def command_apply(args: argparse.Namespace) -> None:
    print(
        json.dumps(
            apply_authorization(
                Path(args.revision), args.authorization, args.associated_root
            ),
            ensure_ascii=False,
        )
    )


def command_resume(args: argparse.Namespace) -> None:
    state, events = load_revision(Path(args.revision))
    print(
        json.dumps(
            {
                "revision_id": state["revision_id"],
                "state": state,
                "events": events,
                "notice": state["notice"],
            },
            ensure_ascii=False,
        )
    )


def apply_mechanical_format(target: Path, plan_file: Path, output: Path) -> dict[str, Any]:
    """Produz um novo texto simples e recibo com diff, preservando o original."""
    target = target.absolute()
    if target.is_symlink() or not target.is_file():
        raise ValueError(f"Alvo mecânico inexistente ou irregular: {target}")
    output = output.absolute()
    if target.suffix.lower() != ".txt" or output.suffix.lower() != ".txt":
        raise ValueError("Formatação mecânica limitada a texto simples .txt")
    target = target.resolve()
    receipt_path = output.with_name(output.name + ".receipt.json")
    for destination in (output, receipt_path):
        if destination.resolve() == target or destination.exists() or destination.is_symlink():
            raise ValueError(f"Destino deve ser NOVO e distinto da fonte: {destination}")
    plan, plan_raw = read_json(plan_file, "Plano mecânico")
    expected = {
        "schema_version",
        "operation",
        "target_sha256",
        "formatted_text",
        "authorization",
    }
    if set(plan) != expected or plan.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Plano mecânico não corresponde ao contrato público")
    if plan["operation"] != "mechanical_format":
        raise ValueError("Plano mecânico declara operação incompatível")
    authorization = plan["authorization"]
    if (
        not isinstance(authorization, dict)
        or set(authorization) != {"scope", "text", "synthetic"}
        or authorization.get("scope") != "mechanical_format"
        or not isinstance(authorization.get("synthetic"), bool)
    ):
        raise ValueError("Autorização mecânica inválida ou fora do escopo")
    authorization_text = required_text(authorization.get("text"), "authorization.text")
    before = target.read_bytes()
    target_mode = stat.S_IMODE(target.stat().st_mode)
    if sha256(before) != validate_sha(plan["target_sha256"], "target_sha256"):
        raise ReconciliationRequired(
            {
                "status": "needs_reconciliation",
                "changed_artifacts": [str(target)],
                "message": "O alvo mecânico mudou depois da autorização.",
            }
        )
    try:
        original = before.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("Aplicação mecânica exige alvo textual UTF-8") from exc
    formatted = plan["formatted_text"]
    if not isinstance(formatted, str):
        raise ValueError("formatted_text deve ser texto")
    token_pattern = re.compile(r"\w+|[^\w\s]", re.UNICODE)
    if token_pattern.findall(original) != token_pattern.findall(formatted):
        raise ValueError(
            "Plano contém conteúdo não mecânico; literais, localizadores, remissões, qualificações e negações devem permanecer idênticos"
        )
    after = formatted.encode("utf-8")
    receipt = {
        "schema_version": 1,
        "application_id": f"mechanical-{uuid.uuid4()}",
        "applied": True,
        "operation": "mechanical_format",
        "target": str(target),
        "output": str(output),
        "receipt_path": str(receipt_path),
        "plan_sha256": sha256(plan_raw),
        "before_sha256": sha256(before),
        "after_sha256": sha256(after),
        "authorization_text": authorization_text,
        "synthetic": authorization["synthetic"],
        "roast_required": False,
        "diff": "".join(difflib.unified_diff(
            original.splitlines(keepends=True), formatted.splitlines(keepends=True),
            fromfile=str(target), tofile=str(output),
        )),
        "notice": "Original preservado; comparação de tokens em texto simples não certifica equivalência semântica.",
    }
    if target.read_bytes() != before:
        raise ValueError("A fonte mudou durante a preparação; nenhuma saída foi gravada")
    created: list[Path] = []
    try:
        for destination, content in (
            (output, after),
            (receipt_path, json.dumps(receipt, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"),
        ):
            with destination.open("xb") as handle:
                created.append(destination)
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
        os.chmod(output, target_mode)
    except BaseException:
        for destination in reversed(created):
            destination.unlink(missing_ok=True)
        raise
    return receipt


def command_mechanical_apply(args: argparse.Namespace) -> None:
    print(
        json.dumps(
            apply_mechanical_format(Path(args.target), Path(args.plan_file), Path(args.output)),
            ensure_ascii=False,
        )
    )


def add_open_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--roast-record", required=True)
    parser.add_argument("--destination", required=True)
    parser.set_defaults(handler=command_open)


def add_decide_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--revision", required=True)
    parser.add_argument("--finding-id", required=True)
    parser.add_argument("--state", choices=tuple(sorted(DECISION_STATES)), required=True)
    parser.add_argument("--text", required=True)
    parser.add_argument("--synthetic", action="store_true")
    parser.set_defaults(handler=command_decide)


def add_propose_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--revision", required=True)
    parser.add_argument("--proposal-file", required=True)
    parser.set_defaults(handler=command_propose)


def add_authorize_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--revision", required=True)
    parser.add_argument("--order-file", required=True)
    parser.add_argument("--text", required=True)
    parser.add_argument("--synthetic", action="store_true")
    parser.set_defaults(handler=command_authorize)


def add_apply_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--revision", required=True)
    parser.add_argument("--authorization", required=True)
    parser.add_argument(
        "--associated-root", action="append", type=associated_root_spec, default=[]
    )
    parser.set_defaults(handler=command_apply)


def add_resume_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--revision", required=True)
    parser.set_defaults(handler=command_resume)


def add_mechanical_apply_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--target", required=True)
    parser.add_argument("--plan-file", required=True)
    parser.add_argument("--output", required=True)
    parser.set_defaults(handler=command_mechanical_apply)


def add_commands(subparsers: Any) -> None:
    commands = (
        ("revision-open", "Abre revisão a partir de um parecer fixado.", add_open_arguments),
        ("revision-decide", "Registra manifestação por achado.", add_decide_arguments),
        ("revision-propose", "Registra proposta sem autorizá-la.", add_propose_arguments),
        ("revision-authorize", "Registra ordem delimitada de aplicação.", add_authorize_arguments),
        ("revision-apply", "Aplica somente a ordem registrada.", add_apply_arguments),
        ("revision-resume", "Mostra estado e histórico da revisão.", add_resume_arguments),
        (
            "revision-mechanical-apply",
            "Aplica formatação mecânica explicitamente autorizada sem exigir roast.",
            add_mechanical_apply_arguments,
        ),
    )
    for name, description, configure in commands:
        command = subparsers.add_parser(name, description=description)
        configure(command)


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        description="Registra decisões e aplica somente alterações autorizadas."
    )
    subparsers = root.add_subparsers(dest="command", required=True)
    commands = (
        ("open", add_open_arguments),
        ("decide", add_decide_arguments),
        ("propose", add_propose_arguments),
        ("authorize", add_authorize_arguments),
        ("apply", add_apply_arguments),
        ("resume", add_resume_arguments),
        ("mechanical-apply", add_mechanical_apply_arguments),
    )
    for name, configure in commands:
        command = subparsers.add_parser(name)
        configure(command)
    return root


def main() -> int:
    args = parser().parse_args()
    try:
        args.handler(args)
    except ReconciliationRequired as error:
        print(json.dumps(error.details, ensure_ascii=False), file=sys.stderr)
        return 3
    except ApplicationFailed as error:
        print(json.dumps(error.details, ensure_ascii=False), file=sys.stderr)
        return 4
    except (OSError, ValueError) as error:
        print(f"erro: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
