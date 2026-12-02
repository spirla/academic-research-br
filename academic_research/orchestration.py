"""Ledger persistente para contabilizar orquestração; não executa modelos."""

from __future__ import annotations

import copy
import fcntl
import hashlib
import json
import os
import re
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

from academic_research.model_policy import (
    PROFILE_CONTROLS,
    PROFILE_ID,
    active_policy,
    validate_assignment,
)


LEDGER_SCHEMA_VERSION = 1
DEFAULT_TTL_SECONDS = 900
REQUEST_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,127}$")
SHA256 = re.compile(r"^[0-9a-f]{64}$")
FINAL_STATUSES = {"completed", "failed", "failed_creation", "expired", "cancelled"}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def timestamp(value: datetime | None = None) -> str:
    return (value or utc_now()).isoformat(timespec="seconds")


def orchestration_event(kind: str, text: str, **details: Any) -> dict[str, Any]:
    return {
        "id": f"evt-{uuid.uuid4()}",
        "kind": kind,
        "actor": "assistente",
        "origin": "system_observed",
        "text": text,
        "observed_at": timestamp(),
        **details,
    }


@contextmanager
def study_lock(directory: Path) -> Iterator[None]:
    """Serializa mutações do registro sem criar um diário paralelo."""
    path = directory / ".orchestration.lock"
    if path.is_symlink():
        raise ValueError("O lock de orquestração não pode ser um link simbólico")
    descriptor = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield
    finally:
        fcntl.flock(descriptor, fcntl.LOCK_UN)
        os.close(descriptor)


def ledger(record: dict[str, Any], *, create: bool = False) -> dict[str, Any]:
    value = record.get("orchestration")
    if value is None:
        if not create:
            raise ValueError("O estudo ainda não possui ledger de orquestração")
        value = {"schema_version": LEDGER_SCHEMA_VERSION, "requests": {}}
        record["orchestration"] = value
    if not isinstance(value, dict) or value.get("schema_version") != LEDGER_SCHEMA_VERSION:
        raise ValueError("Ledger de orquestração inválido ou incompatível")
    if not isinstance(value.get("requests"), dict):
        raise ValueError("Pedidos do ledger de orquestração inválidos")
    return value


def request(record: dict[str, Any], request_id: str) -> dict[str, Any]:
    item = ledger(record)["requests"].get(request_id)
    if not isinstance(item, dict):
        raise ValueError(f"Pedido de orquestração inexistente: {request_id}")
    return item


def start_request(
    record: dict[str, Any],
    *,
    request_id: str,
    coverage: str,
    mode: str,
    review_required: bool,
) -> tuple[dict[str, Any], bool]:
    if REQUEST_ID.fullmatch(request_id) is None:
        raise ValueError(f"Identificador de pedido inválido: {request_id}")
    if coverage not in {"exact", "partial", "unavailable"}:
        raise ValueError(f"Cobertura de capacidade inválida: {coverage}")
    if mode not in {"autonomous", "supervised"}:
        raise ValueError(f"Modo de orquestração inválido: {mode}")
    if mode == "autonomous":
        raise ValueError(
            "Delegação autônoma está desabilitada: esta versão não implementa "
            "adaptador com controle real de ferramentas nativas"
        )
    store = ledger(record, create=True)
    requested_spec = {
        "coverage": coverage,
        "mode": mode,
        "review_required": review_required,
    }
    existing = store["requests"].get(request_id)
    if existing is not None:
        if any(existing.get(key) != value for key, value in requested_spec.items()):
            raise ValueError("O request_id já existe com configuração diferente")
        return copy.deepcopy(existing), False
    policy = active_policy(record)
    if policy.get("profile_id") != PROFILE_ID:
        raise ValueError(f"Ative explicitamente o perfil {PROFILE_ID} antes do ledger")
    item: dict[str, Any] = {
        "schema_version": 1,
        "request_id": request_id,
        **requested_spec,
        "profile_id": policy["profile_id"],
        "policy_snapshot": copy.deepcopy(policy),
        "autonomous_enabled": False,
        "capability_claim": {
            "coverage": coverage,
            "source": "operator_declared",
            "native_dispatch_control": "not_implemented",
        },
        "concurrency_control": {
            "atomic_reservations": "study_file_lock",
            "other_record_writers": "immutable_snapshot_optimistic_conflict",
            "limitation": (
                "Escritores externos ao lock não são interceptados: conflitos falham "
                "pela versão imutável e não são mesclados ou repetidos automaticamente."
            ),
        },
        "created_at": timestamp(),
        "limits": copy.deepcopy(PROFILE_CONTROLS),
        "counters": {
            "creations": 0,
            "dispatches": 0,
            "active": 0,
            "main_corrections": 0,
        },
        "review_usage": {"creations": 0, "dispatches": 0, "phases": []},
        "units": {},
        "operations": {},
    }
    store["requests"][request_id] = item
    record["events"].append(
        orchestration_event(
            "orchestration_request_started",
            "Pedido de orquestração registrado para contabilização.",
            request_id=request_id,
            coverage=coverage,
            mode=mode,
        )
    )
    return copy.deepcopy(item), True


def _fingerprint(spec: dict[str, Any]) -> str:
    payload = json.dumps(spec, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _validate_text(value: str, field: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} não pode ser vazio")


def reserve(
    record: dict[str, Any],
    *,
    request_id: str,
    operation_id: str,
    kind: str,
    unit_id: str,
    role: str,
    model: str,
    effort: str,
    input_hash: str,
    delivery: str,
    agent_id: str | None,
    attempt: str,
    depth: int,
    ttl_seconds: int | None,
    escalation: bool,
    mechanical_class: str | None,
    pilot: bool,
    review_phase: str | None,
) -> tuple[dict[str, Any], bool]:
    item = request(record, request_id)
    if item["mode"] == "autonomous":
        raise ValueError("Delegação autônoma desabilitada nesta versão")
    for value, field in ((operation_id, "operation_id"), (unit_id, "unit"), (delivery, "delivery")):
        _validate_text(value, field)
    if REQUEST_ID.fullmatch(operation_id) is None or REQUEST_ID.fullmatch(unit_id) is None:
        raise ValueError("operation_id e unit devem usar identificadores estáveis")
    if kind not in {"create", "dispatch", "main-correction"}:
        raise ValueError(f"Tipo de reserva inválido: {kind}")
    if attempt not in {"initial", "correction"}:
        raise ValueError(f"Tentativa inválida: {attempt}")
    if depth != 1:
        raise ValueError("A profundidade máxima de delegação é 1")
    if ttl_seconds is not None and ttl_seconds < 0:
        raise ValueError("O prazo não pode ser negativo")
    if SHA256.fullmatch(input_hash) is None:
        raise ValueError("input_hash deve ser um SHA-256 hexadecimal")
    if kind == "main-correction":
        if role != "main" or attempt != "correction":
            raise ValueError("Correção do principal exige role=main e attempt=correction")
        if agent_id is not None:
            raise ValueError("Correção do principal não recebe agent_id")
    elif not agent_id or REQUEST_ID.fullmatch(agent_id) is None:
        raise ValueError("Reserva delegada exige agent_id estável")

    existing = item["operations"].get(operation_id)
    if ttl_seconds is None:
        if existing is not None:
            effective_ttl_seconds = existing.get("ttl_seconds")
        elif role == "review":
            effective_ttl_seconds = None
        else:
            effective_ttl_seconds = DEFAULT_TTL_SECONDS
    else:
        effective_ttl_seconds = ttl_seconds

    spec = {
        "kind": kind,
        "unit_id": unit_id,
        "role": role,
        "model": model,
        "effort": effort,
        "input_hash": input_hash,
        "delivery": delivery,
        "agent_id": agent_id,
        "attempt": attempt,
        "depth": depth,
        "ttl_seconds": effective_ttl_seconds,
        "escalation": escalation,
        "mechanical_class": mechanical_class,
        "pilot": pilot,
        "review_phase": review_phase,
    }
    fingerprint = _fingerprint(spec)
    if existing is not None:
        if existing.get("fingerprint") != fingerprint:
            raise ValueError("operation_id já reservado com parâmetros diferentes; reconcilie em vez de reenviar")
        return copy.deepcopy(existing), False

    validate_assignment(
        item["policy_snapshot"],
        role=role,
        model=model,
        effort=effort,
        attempt=attempt,
        escalation=escalation,
        mechanical_class=mechanical_class,
        pilot=pilot,
    )
    is_review = role == "review"
    if is_review:
        if not item["review_required"]:
            raise ValueError("O pedido não declarou necessidade de revisão independente")
        if review_phase not in {"review", "recheck"}:
            raise ValueError("Revisão exige phase=review ou phase=recheck")
        if review_phase in item["review_usage"]["phases"]:
            raise ValueError(f"A fase de revisão {review_phase} já foi reservada")
    elif review_phase is not None:
        raise ValueError("review_phase só se aplica ao papel review")

    units = item["units"]
    unit = units.setdefault(unit_id, {"unit_id": unit_id, "attempts": {}})
    attempts = unit["attempts"]
    if attempt in attempts:
        raise ValueError(f"A unidade {unit_id} já consumiu a tentativa {attempt}")
    if attempt == "correction" and "initial" not in attempts:
        raise ValueError("Correção exige produção inicial previamente reservada")
    if attempt == "correction" and item["operations"][attempts["initial"]]["status"] not in {
        "completed", "failed", "failed_creation"
    }:
        raise ValueError("Correção exige encerramento conclusivo da tentativa inicial")
    initial_role = (
        item["operations"][attempts["initial"]]["role"] if attempt == "correction" else None
    )
    if initial_role == "mechanical" and role == "mechanical":
        raise ValueError(
            "Trabalho em low com falha é refeito em high (escalation ou correção do "
            "principal), não repetido no mesmo nível"
        )
    if role == "escalation" and initial_role != "mechanical":
        raise ValueError("A escalada refaz em high uma unidade iniciada em low")
    if escalation and unit.get("escalation_operation_id") is not None:
        raise ValueError("A unidade já consumiu sua única escalada")

    counters = item["counters"]
    limits = item["limits"]
    creation_cost = 1 if kind == "create" else 0
    dispatch_cost = 1 if kind in {"create", "dispatch"} else 0
    if dispatch_cost:
        previous = [op for op in item["operations"].values() if op["agent_id"] == agent_id]
        if any((op["role"] == "review") != is_review for op in previous):
            raise ValueError("Identidade produtora e revisora devem ser independentes")
        if any(op.get("active_charged") for op in previous):
            raise ValueError("O agente ainda possui operação ativa ou pendente de reconciliação")
        if kind == "create" and previous:
            raise ValueError("O agent_id já foi utilizado; use dispatch para retomar")
        if kind == "dispatch" and not any(
            op["kind"] == "create" and op["status"] in {"completed", "failed"}
            for op in previous
        ):
            raise ValueError("Dispatch exige criação anterior concluída para o mesmo agente")
    if kind == "main-correction" and counters["main_corrections"] >= limits["max_main_corrections"]:
        raise ValueError("O pedido esgotou as duas correções do principal")
    if dispatch_cost and counters["active"] >= limits["max_active"]:
        raise ValueError("O pedido já possui dois agentes delegados ativos")

    remaining_review_creations = 0
    remaining_review_dispatches = 0
    if item["review_required"]:
        remaining_review_creations = max(
            0, limits["reserved_review_creations"] - item["review_usage"]["creations"]
        )
        remaining_review_dispatches = max(
            0, limits["reserved_review_dispatches"] - item["review_usage"]["dispatches"]
        )
    creation_ceiling = limits["max_creations"] - (0 if is_review else remaining_review_creations)
    dispatch_ceiling = limits["max_dispatches"] - (0 if is_review else remaining_review_dispatches)
    if counters["creations"] + creation_cost > creation_ceiling:
        suffix = " preservando a reserva de revisão" if remaining_review_creations and not is_review else ""
        raise ValueError(f"O pedido esgotou o teto de criações{suffix}")
    if counters["dispatches"] + dispatch_cost > dispatch_ceiling:
        suffix = " preservando a reserva de revisão" if remaining_review_dispatches and not is_review else ""
        raise ValueError(f"O pedido esgotou o teto de acionamentos{suffix}")

    reserved_at = utc_now()
    operation = {
        "operation_id": operation_id,
        "fingerprint": fingerprint,
        **spec,
        "status": "reserved",
        "reserved_at": timestamp(reserved_at),
        "expires_at": (
            None
            if effective_ttl_seconds is None
            else timestamp(reserved_at + timedelta(seconds=effective_ttl_seconds))
        ),
        "active_charged": bool(dispatch_cost),
        "settlement": None,
    }
    item["operations"][operation_id] = operation
    attempts[attempt] = operation_id
    if escalation:
        unit["escalation_operation_id"] = operation_id
    counters["creations"] += creation_cost
    counters["dispatches"] += dispatch_cost
    counters["active"] += dispatch_cost
    counters["main_corrections"] += int(kind == "main-correction")
    if is_review:
        item["review_usage"]["creations"] += creation_cost
        item["review_usage"]["dispatches"] += dispatch_cost
        item["review_usage"]["phases"].append(review_phase)
    record["events"].append(
        orchestration_event(
            "orchestration_reserved",
            "Cota reservada antes de eventual despacho externo.",
            request_id=request_id,
            operation_id=operation_id,
            unit_id=unit_id,
        )
    )
    return copy.deepcopy(operation), True


def _settle_operation(
    record: dict[str, Any],
    item: dict[str, Any],
    operation: dict[str, Any],
    *,
    outcome: str,
    reason: str,
    reconciliation: bool,
    transport_status: str | None,
    observed_model: str | None,
    observed_effort: str | None,
    session_id: str | None,
    verification_gaps: list[str],
) -> tuple[dict[str, Any], bool]:
    allowed = {
        "started",
        "completed",
        "failed",
        "failed_creation",
        "ambiguous",
        "expired",
        "cancelled",
    }
    if outcome not in allowed:
        raise ValueError(f"Resultado de operação inválido: {outcome}")
    if outcome == "failed_creation" and operation["kind"] != "create":
        raise ValueError("failed_creation só se aplica a uma tentativa de criação")
    if (observed_model is None) != (observed_effort is None):
        raise ValueError("Modelo e esforço observados devem ser informados juntos")
    if observed_model is not None and (
        observed_model != operation["model"] or observed_effort != operation["effort"]
    ):
        raise ValueError(
            "Execução observada diverge da configuração reservada; substituição silenciosa é proibida"
        )
    if transport_status is None:
        transport_status = "observed" if observed_model is not None else "unverified"
    if transport_status not in {"observed", "unavailable", "unverified", "ambiguous"}:
        raise ValueError(f"Estado de transporte inválido: {transport_status}")
    if transport_status == "observed" and observed_model is None:
        raise ValueError("Transporte observed exige modelo e esforço efetivamente observados")
    if transport_status == "ambiguous" and outcome != "ambiguous":
        raise ValueError("Transporte ambíguo exige resultado ambiguous e reconciliação")
    if session_id:
        if operation.get("observed_session_id") not in {None, session_id}:
            raise ValueError("Sessão observada diverge do recibo anterior")
        for other in item["operations"].values():
            other_session = other.get("observed_session_id") or (
                (other.get("settlement") or {}).get("transport", {}).get("session_id")
            )
            if other_session == session_id and (other["role"] == "review") != (operation["role"] == "review"):
                raise ValueError("Sessão produtora e revisora devem ser independentes")
    gaps = list(dict.fromkeys(verification_gaps))
    if observed_model is None and not gaps:
        gaps.append("transport_execution_not_observed")
    receipt = {
        "outcome": outcome,
        "reason": reason,
        "reconciliation": reconciliation,
        "transport": {
            "status": transport_status,
            "requested": {"model": operation["model"], "effort": operation["effort"]},
            "observed": {"model": observed_model, "effort": observed_effort} if observed_model is not None else None,
            "session_id": session_id,
            "verification_gaps": sorted(gaps),
        },
    }
    current = operation["status"]
    if current in FINAL_STATUSES:
        if current == outcome:
            previous_receipt = {key: value for key, value in operation["settlement"].items() if key != "observed_at"}
            if previous_receipt == receipt:
                return copy.deepcopy(operation), False
            raise ValueError("Recibo final conflitante; somente repetição equivalente é idempotente")
        raise ValueError(f"A operação já terminou como {current}")
    if reconciliation:
        if current != "reconciliation_required":
            raise ValueError("A operação não possui recibo ambíguo para reconciliar")
        if outcome in {"ambiguous", "expired"}:
            raise ValueError("Reconciliação exige resultado conclusivo")
    elif current == "reconciliation_required":
        raise ValueError("Recibo ambíguo exige orchestration-reconcile")

    new_status = "reconciliation_required" if outcome in {"ambiguous", "expired"} else outcome
    operation["status"] = new_status
    operation["settlement"] = {**receipt, "observed_at": timestamp()}
    if session_id:
        operation["observed_session_id"] = session_id
    if new_status in FINAL_STATUSES and operation.get("active_charged"):
        item["counters"]["active"] -= 1
        operation["active_charged"] = False
    event_kind = "orchestration_reconciled" if reconciliation else "orchestration_settled"
    record["events"].append(
        orchestration_event(
            event_kind,
            "Resultado da reserva registrado; nenhuma ferramenta nativa foi executada pelo ledger.",
            request_id=item["request_id"],
            operation_id=operation["operation_id"],
            outcome=outcome,
        )
    )
    return copy.deepcopy(operation), True


def settle(
    record: dict[str, Any],
    *,
    request_id: str,
    operation_id: str,
    outcome: str,
    reason: str,
    transport_status: str | None = None,
    observed_model: str | None = None,
    observed_effort: str | None = None,
    session_id: str | None = None,
    verification_gaps: list[str] | None = None,
) -> tuple[dict[str, Any], bool]:
    _validate_text(reason, "reason")
    item = request(record, request_id)
    operation = item["operations"].get(operation_id)
    if not isinstance(operation, dict):
        raise ValueError(f"Operação inexistente: {operation_id}")
    return _settle_operation(
        record,
        item,
        operation,
        outcome=outcome,
        reason=reason,
        reconciliation=False,
        transport_status=transport_status,
        observed_model=observed_model,
        observed_effort=observed_effort,
        session_id=session_id,
        verification_gaps=verification_gaps or [],
    )


def reconcile(
    record: dict[str, Any],
    *,
    request_id: str,
    operation_id: str,
    outcome: str,
    reason: str,
    transport_status: str | None = None,
    observed_model: str | None = None,
    observed_effort: str | None = None,
    session_id: str | None = None,
    verification_gaps: list[str] | None = None,
) -> tuple[dict[str, Any], bool]:
    _validate_text(reason, "reason")
    item = request(record, request_id)
    operation = item["operations"].get(operation_id)
    if not isinstance(operation, dict):
        raise ValueError(f"Operação inexistente: {operation_id}")
    return _settle_operation(
        record,
        item,
        operation,
        outcome=outcome,
        reason=reason,
        reconciliation=True,
        transport_status=transport_status,
        observed_model=observed_model,
        observed_effort=observed_effort,
        session_id=session_id,
        verification_gaps=verification_gaps or [],
    )


def expire(
    record: dict[str, Any], *, request_id: str, observed_at: datetime | None = None
) -> tuple[list[str], bool]:
    item = request(record, request_id)
    instant = observed_at or utc_now()
    expired: list[str] = []
    for operation in item["operations"].values():
        if operation["status"] in FINAL_STATUSES or operation["status"] == "reconciliation_required":
            continue
        expires_at = operation.get("expires_at")
        if expires_at is None:
            continue
        deadline = datetime.fromisoformat(expires_at)
        if deadline <= instant:
            _settle_operation(
                record,
                item,
                operation,
                outcome="expired",
                reason="Prazo da reserva expirado.",
                reconciliation=False,
                transport_status="unverified",
                observed_model=None,
                observed_effort=None,
                session_id=None,
                verification_gaps=["deadline_expired_before_verified_settlement"],
            )
            expired.append(operation["operation_id"])
    return expired, bool(expired)
