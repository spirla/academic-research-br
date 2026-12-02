"""Política de modelos declarada pelo pesquisador no registro do estudo."""

from __future__ import annotations

import copy
import re
from typing import Any


DECISION_KIND = "model_policy_decision"
ROLES = ("conductor", "reviewer")
IDENTIFIER = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")

# Um modelo por host, em dois níveis de esforço. A política fixa o esforço de cada
# papel; o modelo é o do host em que a operação roda. Nenhum host usa o modelo do outro
# por substituição silenciosa.
HOST_MODEL = "modelo-do-host"
HOST_MODELS: dict[str, str] = {"codex": "gpt-6-astra", "claude-code": "claude-opus-5-5"}
HOST_NAMES: dict[str, str] = {"codex": "Codex", "claude-code": "Claude Code"}

PROFILE_ID = "academico-intelectual-v2"
# Perfis anteriores continuam legíveis para conferir registros antigos, mas não
# abrem pedido, discussão ou pacote novo.
RETIRED_PROFILE_IDS = ("academico-intelectual-v1",)

# Padrão do plugin quando o estudo não registra decisão própria.
DEFAULT_POLICY: dict[str, dict[str, str]] = {
    "conductor": {"model": HOST_MODEL, "effort": "high"},
    "reviewer": {"model": HOST_MODEL, "effort": "high"},
}
# Padrão até a versão 1.1.1. Só confere discussões e pacotes abertos sob ele.
LEGACY_DEFAULT_POLICY: dict[str, dict[str, str]] = {
    "conductor": {"model": "gpt-5.6-sol", "effort": "high"},
    "reviewer": {"model": "gpt-6-astra", "effort": "high"},
}

PROFILE_ROLES: dict[str, dict[str, str]] = {
    "main": {"model": HOST_MODEL, "effort": "high"},
    "review": {"model": HOST_MODEL, "effort": "high"},
    "worker": {"model": HOST_MODEL, "effort": "high"},
    "mechanical": {"model": HOST_MODEL, "effort": "low"},
    "escalation": {"model": HOST_MODEL, "effort": "high"},
}
RETIRED_PROFILE_ROLES: dict[str, dict[str, dict[str, str]]] = {
    "academico-intelectual-v1": {
        "main": {"model": "gpt-6-astra", "effort": "high"},
        "review": {"model": "gpt-6-astra", "effort": "high"},
        "worker": {"model": "gpt-5.6-sol", "effort": "high"},
        "decisive_worker": {"model": "gpt-6-astra", "effort": "high"},
        "mechanical": {"model": "gpt-5.6-luna", "effort": "xhigh"},
        "escalation": {"model": "gpt-6-astra", "effort": "xhigh"},
        "max": {"model": "gpt-6-astra", "effort": "max"},
    }
}
PROFILE_CONTROLS: dict[str, int] = {
    "max_creations": 4,
    "max_dispatches": 8,
    "max_active": 2,
    "max_depth": 1,
    "max_corrections_per_unit": 1,
    "max_main_corrections": 2,
    "reserved_review_creations": 1,
    "reserved_review_dispatches": 2,
}


def validate_policy(value: Any) -> dict[str, dict[str, str]]:
    if not isinstance(value, dict) or set(value) != set(ROLES):
        raise ValueError("A política de modelos deve declarar conductor e reviewer")
    policy: dict[str, dict[str, str]] = {}
    for role in ROLES:
        actor = value[role]
        if not isinstance(actor, dict) or set(actor) != {"model", "effort"}:
            raise ValueError(f"Política de modelos inválida para {role}")
        for field in ("model", "effort"):
            item = actor[field]
            if not isinstance(item, str) or IDENTIFIER.fullmatch(item) is None:
                raise ValueError(f"Identificador inválido em {role}.{field}: {item!r}")
        policy[role] = {"model": actor["model"], "effort": actor["effort"]}
    return policy


def matches(actor: dict[str, Any], model: Any, effort: Any) -> bool:
    """Confere modelo e esforço executados contra um papel da política."""
    if not isinstance(model, str) or effort != actor.get("effort"):
        return False
    if actor.get("model") == HOST_MODEL:
        return model in HOST_MODELS.values()
    return model == actor.get("model")


def label(actor: dict[str, Any]) -> str:
    model = actor["model"]
    if model == HOST_MODEL:
        hosts = ", ".join(f"{name} no {HOST_NAMES[host]}" for host, name in HOST_MODELS.items())
        model = f"modelo do host ({hosts})"
    return f"{model}/{actor['effort']}"


def policy_event(record: dict[str, Any]) -> dict[str, Any] | None:
    events = record.get("events")
    if not isinstance(events, list):
        raise ValueError("Eventos do estudo inválidos")
    for item in reversed(events):
        if isinstance(item, dict) and item.get("kind") == DECISION_KIND:
            return item
    return None


def profile_policy(
    approved_mechanical_classes: list[str] | tuple[str, ...] = (),
    profile_id: str = PROFILE_ID,
) -> dict[str, Any]:
    """Materializa o perfil sem declarar que algum modelo foi executado."""
    if profile_id == PROFILE_ID:
        roles = copy.deepcopy(PROFILE_ROLES)
    elif profile_id in RETIRED_PROFILE_ROLES:
        roles = copy.deepcopy(RETIRED_PROFILE_ROLES[profile_id])
    else:
        raise ValueError(f"Perfil de modelos não suportado: {profile_id}")
    approved: list[str] = []
    for item in approved_mechanical_classes:
        if not isinstance(item, str) or IDENTIFIER.fullmatch(item) is None:
            raise ValueError(f"Classe mecânica inválida: {item!r}")
        if item not in approved:
            approved.append(item)
    policy = {
        "schema_version": 3 if profile_id == PROFILE_ID else 2,
        "profile_id": profile_id,
        "conductor": copy.deepcopy(roles["main"]),
        "reviewer": copy.deepcopy(roles["review"]),
        "roles": roles,
        "matrix": [
            {"role": role, **assignment} for role, assignment in roles.items()
        ],
        "controls": copy.deepcopy(PROFILE_CONTROLS),
        "approved_mechanical_classes": approved,
    }
    if profile_id == PROFILE_ID:
        policy["host_models"] = copy.deepcopy(HOST_MODELS)
    # O perfil retirado é materializado exatamente como foi gravado, para que
    # snapshots antigos continuem conferíveis.
    return policy


def require_active(policy: dict[str, Any]) -> dict[str, Any]:
    """Recusa perfil retirado para operação nova; o registro antigo continua legível."""
    if policy.get("profile_id") in RETIRED_PROFILE_IDS:
        raise ValueError(
            f"O perfil {policy['profile_id']} foi retirado: registre nova decisão do "
            f"pesquisador com --profile {PROFILE_ID} antes de abrir operação nova"
        )
    return policy


def validate_assignment(
    policy: dict[str, Any],
    *,
    role: str,
    model: str,
    effort: str,
    attempt: str = "initial",
    escalation: bool = False,
    mechanical_class: str | None = None,
    pilot: bool = False,
) -> None:
    """Valida a configuração solicitada; não seleciona nem substitui modelos."""
    require_active(policy)
    if policy.get("profile_id") != PROFILE_ID:
        raise ValueError(f"O ledger exige ativação explícita do perfil {PROFILE_ID}")
    expected = policy.get("roles", {}).get(role)
    if expected is None:
        raise ValueError(f"Papel fora da matriz do perfil: {role}")
    if not matches(expected, model, effort):
        raise ValueError(
            f"Configuração fora da matriz para {role}: solicitado {model}/{effort}; "
            f"autorizado {label(expected)}"
        )
    if role == "mechanical":
        approved = policy.get("approved_mechanical_classes", [])
        if not pilot and mechanical_class not in approved:
            raise ValueError("Trabalho em low exige piloto ou classe mecânica aprovada")
        if mechanical_class is None:
            raise ValueError("Trabalho mecânico exige identificação da classe")
    elif pilot or mechanical_class is not None:
        raise ValueError("Piloto e classe mecânica só se aplicam ao papel mechanical")
    if role == "escalation":
        if attempt != "correction" or not escalation:
            raise ValueError("A escalada para high só existe como tentativa corretiva")
    elif escalation:
        raise ValueError("A marca de escalada exige o papel escalation")


def effective_policy(record: dict[str, Any]) -> dict[str, Any]:
    """Devolve a última decisão registrada no estudo ou o padrão do plugin."""
    item = policy_event(record)
    if item is None:
        return {**copy.deepcopy(DEFAULT_POLICY), "source": {"kind": "plugin_default"}}
    if item.get("actor") != "pesquisador" or item.get("origin") != "observed":
        raise ValueError("Política de modelos exige decisão observada do pesquisador")
    event_id = item.get("id")
    text = item.get("text")
    if not isinstance(event_id, str) or not isinstance(text, str) or not text.strip():
        raise ValueError("Decisão de política de modelos sem identidade ou texto literal")
    source = {
        "kind": "researcher_decision",
        "event_id": event_id,
        "observed_at": item.get("observed_at"),
    }
    profile_id = item.get("profile_id")
    if profile_id is not None:
        return {
            **profile_policy(item.get("approved_mechanical_classes", []), profile_id),
            "source": source,
        }
    return {**validate_policy(item.get("policy")), "source": source}


def active_policy(record: dict[str, Any]) -> dict[str, Any]:
    """Política para abrir operação nova: a efetiva, desde que não seja perfil retirado."""
    return require_active(effective_policy(record))


def legacy_default_policy() -> dict[str, Any]:
    return {**copy.deepcopy(LEGACY_DEFAULT_POLICY), "source": {"kind": "plugin_default"}}


def fixed_at_snapshot(record: dict[str, Any], stored: Any) -> bool:
    """Confere a política guardada contra o snapshot, aceitando o padrão anterior à 1.2."""
    current = effective_policy(record)
    if stored == current:
        return True
    return current.get("source") == {"kind": "plugin_default"} and stored == legacy_default_policy()
