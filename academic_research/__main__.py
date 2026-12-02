"""CLI para registrar o percurso inicial de um estudo, sem simular diálogo."""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from academic_research.model_policy import (
    DECISION_KIND,
    PROFILE_ID,
    RETIRED_PROFILE_IDS,
    effective_policy,
    policy_event,
    validate_policy,
)
from academic_research.model_policy import label as model_label
from academic_research import orchestration

SCHEMA_VERSION = 1
SUMMARY_FIELDS = (
    "decisions",
    "proposals",
    "rival_hypotheses",
    "open_questions",
)


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def nonempty_text(value: str) -> str:
    if not value.strip():
        raise argparse.ArgumentTypeError("o texto não pode ser vazio")
    return value


def event(
    kind: str, text: str, *, actor: str, origin: str, **details: str
) -> dict[str, str]:
    item = {
        "id": f"evt-{uuid.uuid4()}",
        "kind": kind,
        "actor": actor,
        "origin": origin,
        "text": text,
        "observed_at": now(),
    }
    item.update(details)
    return item


def study_path(workspace: Path, study_id: str) -> Path:
    prefix = "estudo-"
    if not study_id.startswith(prefix):
        raise ValueError(f"identificador de estudo inválido: {study_id}")
    try:
        parsed = uuid.UUID(study_id.removeprefix(prefix))
    except ValueError as exc:
        raise ValueError(f"identificador de estudo inválido: {study_id}") from exc
    if str(parsed) != study_id.removeprefix(prefix):
        raise ValueError(f"identificador de estudo inválido: {study_id}")

    studies = (workspace / "estudos").resolve()
    candidate = studies / study_id
    if candidate.resolve().parent != studies:
        raise ValueError("O estudo informado está fora da pasta de estudos")
    return candidate


def load_record(workspace: Path, study_id: str) -> tuple[Path, dict[str, Any]]:
    directory = study_path(workspace, study_id)
    path = directory / "registro.json"
    if not path.is_file():
        raise ValueError(f"Estudo inexistente: {study_id}")
    if path.is_symlink() or path.resolve().parent != directory.resolve():
        raise ValueError("O registro do estudo aponta para fora de sua pasta")
    try:
        serialized = path.read_text(encoding="utf-8")
        record = json.loads(serialized)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Registro inválido para o estudo: {study_id}") from exc
    if record.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Versão de registro não suportada")
    if record.get("study_id") != study_id:
        raise ValueError("A identidade interna do registro não corresponde à pasta do estudo")
    version = record.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise ValueError("Versão atual do registro inválida")
    if not isinstance(record.get("events"), list):
        raise ValueError("Lista de eventos do registro inválida")
    versions = directory / "versoes"
    if versions.is_symlink() or not versions.is_dir():
        raise ValueError("Pasta de versões do estudo inválida")
    snapshot = versions / f"{version:06d}.json"
    if snapshot.is_symlink() or not snapshot.is_file():
        raise ValueError("Snapshot da versão atual ausente ou inválido")
    if snapshot.read_text(encoding="utf-8") != serialized:
        raise ValueError("O registro atual diverge do snapshot imutável correspondente")
    return directory, record


def open_question_event(record: dict[str, Any]) -> dict[str, str] | None:
    for item in reversed(record["events"]):
        if item["kind"] in {"human_response", "waiver"}:
            return None
        if item["kind"] == "assistant_question":
            return item
    return None


def open_question(record: dict[str, Any]) -> str | None:
    item = open_question_event(record)
    return item["text"] if item else None


def quote_markdown(text: str) -> list[str]:
    return [f"> {line}" if line else ">" for line in text.splitlines()]


def render_summary_items(items: list[dict[str, Any]]) -> list[str]:
    if not items:
        return ["- Nenhum item registrado."]
    lines = []
    for item in items:
        sources = ", ".join(f"`{item_id}`" for item_id in item["source_event_ids"])
        suffix = f" Fontes do resumo: {sources}." if sources else " Sem evento-fonte associado."
        lines.append(f"- {item['text']}{suffix}")
    return lines


def render_model_policy(record: dict[str, Any]) -> list[str]:
    policy = effective_policy(record)
    conductor, reviewer = policy["conductor"], policy["reviewer"]
    lines = [
        f"- Condução: `{model_label(conductor)}`.",
        f"- Revisão independente e somente leitura: `{model_label(reviewer)}`.",
    ]
    if policy.get("profile_id") in RETIRED_PROFILE_IDS:
        lines.append(
            f"- Perfil `{policy['profile_id']}` retirado: vale para ler o histórico; "
            "operação nova exige nova decisão do pesquisador."
        )
    item = policy_event(record)
    if item is None:
        lines.append("- Origem: padrão do plugin; nenhuma decisão registrada neste estudo.")
    else:
        lines.extend(
            [
                f"- Origem: decisão do pesquisador `{item['id']}`, com a manifestação literal:",
                "",
                *quote_markdown(item["text"]),
            ]
        )
    return lines


def render_scope(record: dict[str, Any]) -> str:
    question = open_question(record) or "Nenhuma pergunta aberta registrada."
    summary = record["derived_summary"]
    tasks = record["tasks"]
    task_lines = ["- Nenhuma tarefa delimitada."]
    if tasks:
        task = tasks[0]
        dependencies = ", ".join(task["dependencies"]) or "nenhuma"
        task_lines = [
            f"- ID: `{task['id']}`",
            f"- Estado: {task['status']}",
            f"- Entrega: {task['delivery']}",
            f"- Dependências: {dependencies}",
        ]
    lines = [
        "<!-- Arquivo gerado pelo auxiliar academic-research. Edite notas-pesquisador.md para conteúdo manual. -->",
        "# Escopo em construção",
        "",
        f"- Estudo: `{record['study_id']}`",
        f"- Modalidade: {record['mode']}",
        f"- Estado: {record['status']}",
        f"- Versão do registro: {record['version']}",
        "",
        "## Ideia literal registrada",
        "",
        *quote_markdown(record["idea"]),
        "",
        "## Pergunta aberta",
        "",
        question,
        "",
        "## Decisões atribuídas ao pesquisador",
        "",
        *render_summary_items(summary["decisions"]),
        "",
        "## Política de modelos",
        "",
        *render_model_policy(record),
        "",
        "## Propostas da IA",
        "",
        *render_summary_items(summary["proposals"]),
        "",
        "## Hipóteses rivais",
        "",
        *render_summary_items(summary["rival_hypotheses"]),
        "",
        "## Pendências",
        "",
        *render_summary_items(summary["open_questions"]),
        "",
        "## Próxima tarefa",
        "",
        *task_lines,
        "",
        "## Limite do registro",
        "",
        "As marcações de ator e origem descrevem o evento informado ao auxiliar; não autenticam identidade humana. "
        "O resumo é derivado e não certifica autoria, compreensão, originalidade, validade científica ou aprovação.",
        "",
    ]
    return "\n".join(lines)


def stage_text(directory: Path, prefix: str, content: str) -> Path:
    descriptor, name = tempfile.mkstemp(prefix=prefix, dir=directory)
    path = Path(name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return path


def restore_file(path: Path, previous: bytes | None) -> None:
    if previous is None:
        path.unlink(missing_ok=True)
        return
    staged = stage_text(path.parent, f".{path.name}.rollback-", previous.decode("utf-8"))
    os.replace(staged, path)


def save_record(directory: Path, record: dict[str, Any]) -> None:
    next_version = record["version"] + 1
    versions = directory / "versoes"
    if versions.is_symlink():
        raise ValueError("A pasta de versões não pode ser um link simbólico")
    versions.mkdir(exist_ok=True)
    snapshot = versions / f"{next_version:06d}.json"
    if snapshot.exists():
        raise ValueError(
            f"A versão {next_version} já existe; o registro atual não foi alterado"
        )
    projection = directory / "escopo.md"
    if projection.is_symlink():
        raise ValueError("A projeção escopo.md não pode ser um link simbólico")
    current = directory / "registro.json"
    writable_bits = stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH
    if current.exists() and not current.stat().st_mode & writable_bits:
        raise ValueError("O registro atual não permite escrita; nenhuma versão foi criada")
    if projection.exists() and not projection.stat().st_mode & writable_bits:
        raise ValueError("A projeção atual não permite escrita; nenhuma versão foi criada")
    if current.exists() and not current.is_file():
        raise ValueError("O registro atual não é um arquivo regular")
    if projection.exists() and not projection.is_file():
        raise ValueError("A projeção atual não é um arquivo regular")

    previous_version = record["version"]
    previous_current = current.read_bytes() if current.exists() else None
    previous_projection = projection.read_bytes() if projection.exists() else None
    record["version"] = next_version
    serialized = json.dumps(record, ensure_ascii=False, indent=2) + "\n"
    rendered = render_scope(record)
    staged_current = stage_text(directory, ".registro-", serialized)
    try:
        staged_projection = stage_text(directory, ".escopo-", rendered)
    except BaseException:
        staged_current.unlink(missing_ok=True)
        record["version"] = previous_version
        raise
    snapshot_created = False
    current_replaced = False
    projection_replaced = False
    try:
        with snapshot.open("x", encoding="utf-8") as handle:
            snapshot_created = True
            handle.write(serialized)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(staged_current, current)
        current_replaced = True
        os.replace(staged_projection, projection)
        projection_replaced = True
    except BaseException:
        record["version"] = previous_version
        try:
            if projection_replaced:
                restore_file(projection, previous_projection)
            if current_replaced:
                restore_file(current, previous_current)
        finally:
            if snapshot_created:
                snapshot.unlink(missing_ok=True)
            staged_current.unlink(missing_ok=True)
            staged_projection.unlink(missing_ok=True)
        raise
    finally:
        staged_current.unlink(missing_ok=True)
        staged_projection.unlink(missing_ok=True)


def resume_context(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "idea_literal": record["idea"],
        "events": record["events"],
        "responses": [
            item for item in record["events"] if item["kind"] == "human_response"
        ],
        "derived_summary": record["derived_summary"],
        "tasks": record["tasks"],
    }


def output(record: dict[str, Any]) -> None:
    print(
        json.dumps(
            {
                "study_id": record["study_id"],
                "mode": record["mode"],
                "version": record["version"],
                "next_question": open_question(record),
                "status": record["status"],
                "model_policy": effective_policy(record),
                "context": resume_context(record),
                **(
                    {"orchestration": record["orchestration"]}
                    if "orchestration" in record
                    else {}
                ),
                "notice": "O registro não certifica autoria, compreensão, originalidade ou aprovação.",
            },
            ensure_ascii=False,
        )
    )


def command_open(args: argparse.Namespace) -> None:
    workspace = Path(args.workspace).resolve()
    study_id = f"estudo-{uuid.uuid4()}"
    directory = study_path(workspace, study_id)
    directory.mkdir(parents=True, exist_ok=False)
    (directory / "notas-pesquisador.md").write_text(
        "# Notas do pesquisador\n\n"
        "Este arquivo não é regenerado pelo auxiliar. O pesquisador pode manter aqui "
        "anotações que não pertencem à projeção automática `escopo.md`.\n",
        encoding="utf-8",
    )
    record: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "study_id": study_id,
        "mode": args.mode,
        "status": "em_andamento",
        "version": 0,
        "idea": args.idea,
        "events": [event("human_input", args.idea, actor="pesquisador", origin="observed")],
        "derived_summary": {
            "kind": "derived_summary",
            "origin": "model_derived",
            "source_event_id": None,
            "notice": "Não substitui eventos observados nem declara decisões do pesquisador.",
            "decisions": [],
            "proposals": [],
            "rival_hypotheses": [],
            "open_questions": [],
        },
        "tasks": [
            {
                "id": "delimitar-escopo",
                "status": "em_andamento",
                "delivery": "Registrar escopo inicial e a próxima pergunta pertinente.",
                "dependencies": [],
            }
        ],
    }
    if args.question:
        record["events"].append(
            event("assistant_question", args.question, actor="assistente", origin="model_proposal")
        )
    save_record(directory, record)
    output(record)


def append_event(args: argparse.Namespace, kind: str, actor: str, origin: str) -> None:
    directory, record = load_record(Path(args.workspace).resolve(), args.study)
    question = open_question_event(record)
    if kind == "assistant_question" and question:
        raise ValueError("Já existe uma pergunta aberta; registre a resposta ou a dispensa antes de outra pergunta")
    if kind == "human_response" and not question:
        raise ValueError("Não há pergunta aberta para receber esta resposta")
    details = {"reply_to": question["id"]} if kind == "human_response" and question else {}
    record["events"].append(
        event(kind, args.text, actor=actor, origin=origin, **details)
    )
    if kind == "suspension":
        record["status"] = "suspenso"
    elif kind == "waiver":
        record["status"] = "dispensado"
        record["tasks"][0]["status"] = "dispensado"
    save_record(directory, record)
    output(record)


def command_resume(args: argparse.Namespace) -> None:
    directory, record = load_record(Path(args.workspace).resolve(), args.study)
    record["events"].append(event("resumption", "Retomada solicitada pelo pesquisador.", actor="pesquisador", origin="observed"))
    record["status"] = "em_andamento"
    if record["tasks"] and record["tasks"][0]["status"] == "dispensado":
        record["tasks"][0]["status"] = "em_andamento"
    save_record(directory, record)
    output(record)


def summary_item(value: Any, *, field: str, event_ids: set[str]) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != {"text", "source_event_ids"}:
        raise ValueError(f"Item inválido em {field}")
    text = value["text"]
    sources = value["source_event_ids"]
    if not isinstance(text, str) or not text.strip():
        raise ValueError(f"Texto vazio em {field}")
    if not isinstance(sources, list) or not all(isinstance(item, str) for item in sources):
        raise ValueError(f"source_event_ids inválido em {field}")
    unknown = set(sources) - event_ids
    if unknown:
        raise ValueError(f"Evento-fonte inexistente em {field}: {sorted(unknown)[0]}")
    return {"text": text, "source_event_ids": sources}


def load_summary(path: Path, record: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Resumo de escopo inválido: {path}") from exc
    expected = {*SUMMARY_FIELDS, "next_task"}
    if not isinstance(payload, dict) or set(payload) != expected:
        raise ValueError("Resumo de escopo deve conter apenas as categorias e a próxima tarefa previstas")

    events_by_id = {item["id"]: item for item in record["events"]}
    summary: dict[str, Any] = {}
    for field in SUMMARY_FIELDS:
        values = payload[field]
        if not isinstance(values, list):
            raise ValueError(f"A categoria {field} deve ser uma lista")
        summary[field] = [
            summary_item(value, field=field, event_ids=set(events_by_id))
            for value in values
        ]

    for item in summary["decisions"]:
        if not item["source_event_ids"]:
            raise ValueError("Decisão atribuída ao pesquisador exige evento-fonte")
        if any(
            events_by_id[source]["actor"] != "pesquisador"
            or events_by_id[source]["origin"] != "observed"
            for source in item["source_event_ids"]
        ):
            raise ValueError("Decisão atribuída ao pesquisador exige evento observado do pesquisador")

    task = payload["next_task"]
    if not isinstance(task, dict) or set(task) != {"id", "delivery", "dependencies"}:
        raise ValueError("Próxima tarefa inválida")
    if not isinstance(task["id"], str) or not task["id"].strip():
        raise ValueError("ID da próxima tarefa inválido")
    if not isinstance(task["delivery"], str) or not task["delivery"].strip():
        raise ValueError("Entrega da próxima tarefa inválida")
    if not isinstance(task["dependencies"], list) or not all(
        isinstance(item, str) and item.strip() for item in task["dependencies"]
    ):
        raise ValueError("Dependências da próxima tarefa inválidas")
    return summary, {
        "id": task["id"],
        "status": "pendente",
        "delivery": task["delivery"],
        "dependencies": task["dependencies"],
    }


def command_summarize(args: argparse.Namespace) -> None:
    directory, record = load_record(Path(args.workspace).resolve(), args.study)
    summary, task = load_summary(Path(args.scope_file), record)
    summary_event = event(
        "scope_summary",
        "Resumo derivado do escopo registrado.",
        actor="assistente",
        origin="model_derived",
    )
    record["events"].append(summary_event)
    record["derived_summary"] = {
        "kind": "derived_summary",
        "origin": "model_derived",
        "source_event_id": summary_event["id"],
        "notice": "Não substitui eventos observados nem declara decisões do pesquisador.",
        **summary,
    }
    record["tasks"] = [task]
    save_record(directory, record)
    output(record)


def command_model_policy(args: argparse.Namespace) -> None:
    directory, record = load_record(Path(args.workspace).resolve(), args.study)
    legacy_values = (
        args.conductor_model,
        args.conductor_effort,
        args.reviewer_model,
        args.reviewer_effort,
    )
    decision: dict[str, Any] = event(
        DECISION_KIND, args.text, actor="pesquisador", origin="observed"
    )
    if args.profile is not None:
        if any(value is not None for value in legacy_values):
            raise ValueError("O perfil e os campos legados de modelo são mutuamente exclusivos")
        if args.profile != PROFILE_ID:
            raise ValueError(f"Perfil não suportado: {args.profile}")
        # Materializar valida as classes antes de alterar o registro.
        from academic_research.model_policy import profile_policy

        profile_policy(args.approve_mechanical_class)
        decision.update(
            profile_id=args.profile,
            approved_mechanical_classes=list(dict.fromkeys(args.approve_mechanical_class)),
        )
    else:
        if args.approve_mechanical_class:
            raise ValueError("Classes mecânicas aprovadas exigem o perfil acadêmico")
        if any(value is None for value in legacy_values):
            raise ValueError(
                "A política legada exige conductor/reviewer model e effort, ou use --profile"
            )
        decision["policy"] = validate_policy(
            {
                "conductor": {
                    "model": args.conductor_model,
                    "effort": args.conductor_effort,
                },
                "reviewer": {
                    "model": args.reviewer_model,
                    "effort": args.reviewer_effort,
                },
            }
        )
    record["events"].append(decision)
    save_record(directory, record)
    output(record)


def command_orchestration_start(args: argparse.Namespace) -> None:
    workspace = Path(args.workspace).resolve()
    directory = study_path(workspace, args.study)
    request_id = args.request_id or f"pedido-{uuid.uuid4()}"
    with orchestration.study_lock(directory):
        directory, record = load_record(workspace, args.study)
        item, changed = orchestration.start_request(
            record,
            request_id=request_id,
            coverage=args.capability,
            mode=args.mode,
            review_required=args.review_required,
        )
        if changed:
            save_record(directory, record)
    print(json.dumps({"request": item, "notice": "O ledger só aceita contabilidade supervisionada; não lança, intercepta nem controla ferramentas nativas."}, ensure_ascii=False))


def command_orchestration_reserve(args: argparse.Namespace) -> None:
    workspace = Path(args.workspace).resolve()
    directory = study_path(workspace, args.study)
    with orchestration.study_lock(directory):
        directory, record = load_record(workspace, args.study)
        reservation, changed = orchestration.reserve(
            record,
            request_id=args.request,
            operation_id=args.operation_id,
            kind=args.kind,
            unit_id=args.unit,
            role=args.role,
            model=args.model,
            effort=args.effort,
            input_hash=args.input_hash,
            delivery=args.delivery,
            agent_id=args.agent_id,
            attempt=args.attempt,
            depth=args.depth,
            ttl_seconds=args.ttl_seconds,
            escalation=args.escalation,
            mechanical_class=args.mechanical_class,
            pilot=args.pilot,
            review_phase=args.review_phase,
        )
        if changed:
            save_record(directory, record)
    print(json.dumps({"reservation": reservation, "notice": "Reserva contábil; nenhum despacho foi executado."}, ensure_ascii=False))


def _command_orchestration_outcome(args: argparse.Namespace, *, reconciliation: bool) -> None:
    workspace = Path(args.workspace).resolve()
    directory = study_path(workspace, args.study)
    operation_fn = orchestration.reconcile if reconciliation else orchestration.settle
    with orchestration.study_lock(directory):
        directory, record = load_record(workspace, args.study)
        operation, changed = operation_fn(
            record,
            request_id=args.request,
            operation_id=args.operation_id,
            outcome=args.outcome,
            reason=args.reason,
            transport_status=args.transport_status,
            observed_model=args.observed_model,
            observed_effort=args.observed_effort,
            session_id=args.session_id,
            verification_gaps=args.verification_gap,
        )
        if changed:
            save_record(directory, record)
    print(json.dumps({"operation": operation}, ensure_ascii=False))


def command_orchestration_expire(args: argparse.Namespace) -> None:
    workspace = Path(args.workspace).resolve()
    directory = study_path(workspace, args.study)
    with orchestration.study_lock(directory):
        directory, record = load_record(workspace, args.study)
        operation_ids, changed = orchestration.expire(record, request_id=args.request)
        if changed:
            save_record(directory, record)
    print(json.dumps({"expired_operation_ids": operation_ids}, ensure_ascii=False))


def command_orchestration_show(args: argparse.Namespace) -> None:
    workspace = Path(args.workspace).resolve()
    directory = study_path(workspace, args.study)
    with orchestration.study_lock(directory):
        _, record = load_record(workspace, args.study)
        item = orchestration.request(record, args.request)
    print(json.dumps({"request": item, "notice": "Estado contábil; não comprova execução de ferramenta nativa."}, ensure_ascii=False))


def parser() -> argparse.ArgumentParser:
    # Os módulos reutilizam as primitivas deste arquivo; a importação tardia evita
    # um ciclo durante a inicialização e mantém cada CLI pontual executável.
    from . import (
        abnt_docx,
        acquisition,
        analysis,
        argument,
        audit,
        bibliography,
        coordinator,
        corpus,
        discussion,
        federation,
        fichamento,
        gates,
        repository,
        revision,
        roast,
        snowball,
        sources,
        writing,
    )

    root = argparse.ArgumentParser(
        description="Coordena o percurso local e retomável de estudos acadêmicos."
    )
    commands = root.add_subparsers(dest="command", required=True)

    opening = commands.add_parser("open")
    opening.add_argument("--workspace", required=True)
    opening.add_argument("--idea", required=True, type=nonempty_text)
    opening.add_argument("--mode", choices=("leve", "gerenciada"), default="leve")
    opening.add_argument(
        "--question",
        type=nonempty_text,
        help="Pergunta efetivamente formulada pela skill ou assistente.",
    )
    opening.set_defaults(handler=command_open)

    for name, kind, actor, origin, description in (
        ("ask", "assistant_question", "assistente", "model_proposal", "Registra uma pergunta formulada pelo assistente."),
        ("respond", "human_response", "pesquisador", "observed", "Registra uma resposta efetivamente recebida."),
        ("suspend", "suspension", "pesquisador", "observed", "Registra suspensão expressa sem concluir a etapa."),
        ("waive", "waiver", "pesquisador", "observed", "Registra dispensa expressa sem declarar a etapa concluída."),
    ):
        item = commands.add_parser(name, description=description)
        item.add_argument("--workspace", required=True)
        item.add_argument("--study", required=True)
        item.add_argument("--text", required=True, type=nonempty_text)
        item.set_defaults(handler=lambda args, k=kind, a=actor, o=origin: append_event(args, k, a, o))

    resumption = commands.add_parser("resume")
    resumption.add_argument("--workspace", required=True)
    resumption.add_argument("--study", required=True)
    resumption.set_defaults(handler=command_resume)

    summarize = commands.add_parser(
        "summarize", description="Registra uma síntese derivada e sua próxima entrega."
    )
    summarize.add_argument("--workspace", required=True)
    summarize.add_argument("--study", required=True)
    summarize.add_argument("--scope-file", required=True)
    summarize.set_defaults(handler=command_summarize)

    policy = commands.add_parser(
        "model-policy",
        description=(
            "Registra a política de modelos decidida pelo pesquisador para este estudo; "
            "a última decisão substitui o padrão do plugin."
        ),
    )
    policy.add_argument("--workspace", required=True)
    policy.add_argument("--study", required=True)
    policy.add_argument(
        "--text",
        required=True,
        type=nonempty_text,
        help="Manifestação literal do pesquisador que fundamenta a política.",
    )
    policy.add_argument("--profile", choices=(PROFILE_ID,))
    policy.add_argument("--approve-mechanical-class", action="append", default=[])
    model_help = "Modelo exato, ou modelo-do-host para o modelo do host em que a operação rodar."
    policy.add_argument("--conductor-model", help=model_help)
    policy.add_argument("--conductor-effort")
    policy.add_argument("--reviewer-model", help=model_help)
    policy.add_argument("--reviewer-effort")
    policy.set_defaults(handler=command_model_policy)

    orchestration_start = commands.add_parser(
        "orchestration-start",
        description=(
            "Inicia contabilidade supervisionada persistente; não cria sessões, "
            "não executa modelos e rejeita modo autônomo nesta versão."
        ),
    )
    orchestration_start.add_argument("--workspace", required=True)
    orchestration_start.add_argument("--study", required=True)
    orchestration_start.add_argument("--request-id")
    orchestration_start.add_argument(
        "--capability", choices=("exact", "partial", "unavailable"), required=True
    )
    orchestration_start.add_argument(
        "--mode", choices=("autonomous", "supervised"), required=True
    )
    orchestration_start.add_argument("--review-required", action="store_true")
    orchestration_start.set_defaults(handler=command_orchestration_start)

    orchestration_reserve = commands.add_parser(
        "orchestration-reserve",
        description="Reserva cotas atomicamente antes de um despacho externo supervisionado.",
    )
    orchestration_reserve.add_argument("--workspace", required=True)
    orchestration_reserve.add_argument("--study", required=True)
    orchestration_reserve.add_argument("--request", required=True)
    orchestration_reserve.add_argument("--operation-id", required=True)
    orchestration_reserve.add_argument(
        "--kind", choices=("create", "dispatch", "main-correction"), required=True
    )
    orchestration_reserve.add_argument("--unit", required=True)
    orchestration_reserve.add_argument(
        "--role",
        choices=("main", "review", "worker", "mechanical", "escalation"),
        required=True,
    )
    orchestration_reserve.add_argument("--model", required=True)
    orchestration_reserve.add_argument("--effort", required=True)
    orchestration_reserve.add_argument("--input-hash", required=True)
    orchestration_reserve.add_argument("--delivery", required=True, type=nonempty_text)
    orchestration_reserve.add_argument("--agent-id")
    orchestration_reserve.add_argument(
        "--attempt", choices=("initial", "correction"), default="initial"
    )
    orchestration_reserve.add_argument("--depth", type=int, default=1)
    orchestration_reserve.add_argument(
        "--ttl-seconds",
        type=int,
        help=(
            "Prazo da reserva em segundos. O padrão é 900 para papéis ordinários; "
            "revisões não expiram automaticamente."
        ),
    )
    orchestration_reserve.add_argument("--escalation", action="store_true")
    orchestration_reserve.add_argument("--mechanical-class")
    orchestration_reserve.add_argument("--pilot", action="store_true")
    orchestration_reserve.add_argument("--review-phase", choices=("review", "recheck"))
    orchestration_reserve.set_defaults(handler=command_orchestration_reserve)

    for name, reconciliation in (
        ("orchestration-settle", False),
        ("orchestration-reconcile", True),
    ):
        item = commands.add_parser(name)
        item.add_argument("--workspace", required=True)
        item.add_argument("--study", required=True)
        item.add_argument("--request", required=True)
        item.add_argument("--operation-id", required=True)
        item.add_argument(
            "--outcome",
            choices=(
                "started",
                "completed",
                "failed",
                "failed_creation",
                "ambiguous",
                "expired",
                "cancelled",
            ),
            required=True,
        )
        item.add_argument("--reason", required=True, type=nonempty_text)
        item.add_argument(
            "--transport-status",
            choices=("observed", "unavailable", "unverified", "ambiguous"),
        )
        item.add_argument("--observed-model")
        item.add_argument("--observed-effort")
        item.add_argument("--session-id")
        item.add_argument("--verification-gap", action="append", default=[])
        item.set_defaults(
            handler=lambda args, value=reconciliation: _command_orchestration_outcome(
                args, reconciliation=value
            )
        )

    orchestration_expire = commands.add_parser("orchestration-expire")
    orchestration_expire.add_argument("--workspace", required=True)
    orchestration_expire.add_argument("--study", required=True)
    orchestration_expire.add_argument("--request", required=True)
    orchestration_expire.set_defaults(handler=command_orchestration_expire)

    orchestration_show = commands.add_parser("orchestration-show")
    orchestration_show.add_argument("--workspace", required=True)
    orchestration_show.add_argument("--study", required=True)
    orchestration_show.add_argument("--request", required=True)
    orchestration_show.set_defaults(handler=command_orchestration_show)

    for module in (
        repository,
        coordinator,
        bibliography,
        federation,
        acquisition,
        snowball,
        corpus,
        sources,
        fichamento,
        discussion,
        argument,
        analysis,
        writing,
        gates,
        roast,
        revision,
        audit,
        abnt_docx,
    ):
        module.add_commands(commands)
    return root


def main(argv: list[str] | None = None) -> int:
    from . import audit, repository, revision

    args = parser().parse_args(argv)
    try:
        result = args.handler(args)
    except (
        repository.ReconciliationRequired,
        revision.ReconciliationRequired,
        audit.ReconciliationRequired,
    ) as error:
        print(json.dumps(error.details, ensure_ascii=False), file=sys.stderr)
        return 3
    except revision.ApplicationFailed as error:
        print(json.dumps(error.details, ensure_ascii=False), file=sys.stderr)
        return 4
    except (OSError, ValueError) as error:
        print(f"erro: {error}", file=sys.stderr)
        return 2
    return result if isinstance(result, int) else 0


if __name__ == "__main__":
    raise SystemExit(main())
