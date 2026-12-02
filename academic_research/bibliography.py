"""Registro local de buscas bibliográficas produzidas pela skill acadêmica."""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Sequence

from academic_research.__main__ import event, load_record, now, save_record


NOTICE = (
    "Resultados bibliográficos são candidatos: JSON válido não comprova qualidade, "
    "semântica nem leitura da fonte. Simulação controlada não comprova execução do serviço real."
)

ELIGIBILITY = {"eligible", "excluded", "uncertain"}
PRIORITIES = {"core", "counterpoint", "update", "complementary", "excluded"}
ACCESS_STATES = {"available", "inaccessible", "unknown", "not_sought", "failed"}
PRIORITY_DIMENSIONS = {
    "relevance",
    "provisional_quality",
    "conceptual_importance",
    "currency",
    "counterpoint",
    "contextual_influence",
}
PAYLOAD_FIELDS = {
    "case",
    "question",
    "review_design",
    "strategies",
    "language_coverage",
    "connector",
    "candidates",
    "selection",
    "protocol_changes",
    "reference_chaining",
    "notes",
}


def nonempty(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Campo obrigatório inválido: {field}")
    return value


def nonempty_string_list(value: Any, field: str) -> list[str]:
    if not isinstance(value, list) or not value:
        raise ValueError(f"Lista obrigatória inválida: {field}")
    return [nonempty(item, field) for item in value]


def timestamp(value: Any, field: str, *, nullable: bool = False) -> str | None:
    if value is None and nullable:
        return None
    text = nonempty(value, field)
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Data inválida: {field}") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"Data sem fuso horário: {field}")
    return text


def load_payload(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Entrada bibliográfica inválida: {path}") from exc
    if not isinstance(payload, dict):
        raise ValueError("A entrada bibliográfica deve ser um objeto JSON")
    unexpected = set(payload) - PAYLOAD_FIELDS
    if unexpected:
        raise ValueError(f"Campos inesperados na entrada: {sorted(unexpected)[0]}")
    missing = PAYLOAD_FIELDS - set(payload)
    if missing:
        raise ValueError(f"Campo ausente na entrada: {sorted(missing)[0]}")

    nonempty(payload.get("case"), "case")
    nonempty(payload.get("question"), "question")
    strategies = payload.get("strategies")
    if not isinstance(strategies, list) or not strategies:
        raise ValueError("A busca deve registrar estratégias")
    query_ids: set[str] = set()
    query_language_by_id: dict[str, str] = {}
    languages: set[str] = set()
    publication_targets: set[str] = set()
    for position, item in enumerate(strategies):
        if not isinstance(item, dict):
            raise ValueError(f"Estratégia inválida: {position}")
        query_id = nonempty(item.get("query_id"), f"strategies[{position}].query_id")
        if query_id in query_ids:
            raise ValueError(f"Estratégia {query_id}: identificador duplicado")
        query_ids.add(query_id)
        try:
            nonempty(item.get("query"), "query")
            nonempty(item.get("database"), "database")
            timestamp(item.get("searched_at"), "searched_at")
            if not isinstance(item.get("filters"), dict):
                raise ValueError("filtros devem formar um objeto")
            query_language = item.get("query_language")
            if query_language not in {"pt", "en"}:
                raise ValueError("idioma da consulta deve ser pt ou en")
            targets = nonempty_string_list(
                item.get("publication_language_targets"),
                "publication_language_targets",
            )
            nonempty_string_list(item.get("synonyms"), "synonyms")
            nonempty_string_list(
                item.get("technical_vocabulary"), "technical_vocabulary"
            )
        except ValueError as exc:
            raise ValueError(f"Estratégia {query_id}: {exc}") from exc
        languages.add(query_language)
        query_language_by_id[query_id] = query_language
        publication_targets.update(targets)
    if not {"pt", "en"}.issubset(languages):
        raise ValueError("A busca deve registrar estratégias em português e inglês")
    if not {"pt", "en"}.issubset(publication_targets):
        raise ValueError("A busca deve procurar publicações em português e inglês")

    selection = payload.get("selection")
    if not isinstance(selection, list):
        raise ValueError("A fila bibliográfica deve ser uma lista")
    for position, item in enumerate(selection):
        if not isinstance(item, dict):
            raise ValueError(f"Item inválido na fila bibliográfica: {position}")
        reasons = item.get("reasons")
        if not isinstance(reasons, list) or not reasons:
            raise ValueError(
                f"Item {position} da prioridade exige justificativa explícita"
            )
        eligibility = item.get("eligibility")
        priority = item.get("priority")
        if eligibility not in ELIGIBILITY:
            raise ValueError(f"Elegibilidade inválida na seleção {position}")
        if priority not in PRIORITIES:
            raise ValueError(f"Prioridade inválida na seleção {position}")
        if (eligibility == "excluded") != (priority == "excluded"):
            raise ValueError(
                f"Seleção {position}: elegibilidade e prioridade de exclusão divergem"
            )
        exclusion_reason = item.get("exclusion_reason")
        if eligibility == "excluded":
            nonempty(exclusion_reason, f"selection[{position}].exclusion_reason")
        elif exclusion_reason is not None:
            raise ValueError(
                f"Seleção {position}: motivo de exclusão só cabe a estudo excluído"
            )
        if item.get("access") not in ACCESS_STATES:
            raise ValueError(f"Estado de acesso inválido na seleção {position}")
        roles = item.get("roles")
        if not isinstance(roles, list) or not roles:
            raise ValueError(f"Papéis bibliográficos inválidos na seleção {position}")
        for role in roles:
            nonempty(role, f"selection[{position}].roles")
        for reason_position, reason in enumerate(reasons):
            if not isinstance(reason, dict):
                raise ValueError(f"Justificativa inválida na seleção {position}")
            if reason.get("dimension") not in PRIORITY_DIMENSIONS:
                raise ValueError(
                    f"Dimensão de prioridade inválida na seleção {position}"
                )
            nonempty(
                reason.get("statement"),
                f"selection[{position}].reasons[{reason_position}].statement",
            )

    candidates = payload.get("candidates")
    if not isinstance(candidates, list):
        raise ValueError("Os candidatos bibliográficos devem formar uma lista")
    candidate_ids: set[str] = set()
    discovery_origins: set[str] = set()
    for position, item in enumerate(candidates):
        if not isinstance(item, dict):
            raise ValueError(f"Candidato bibliográfico inválido: {position}")
        candidate_id = nonempty(
            item.get("candidate_id"), f"candidates[{position}].candidate_id"
        )
        if candidate_id in candidate_ids:
            raise ValueError(f"Candidato duplicado: {candidate_id}")
        candidate_ids.add(candidate_id)
        nonempty(item.get("study_key"), f"candidates[{position}].study_key")
        nonempty(item.get("version_key"), f"candidates[{position}].version_key")
        if item.get("representation") not in {"original_record", "translation"}:
            raise ValueError(f"Representação inválida no candidato {candidate_id}")
        nonempty(item.get("title"), f"candidates[{position}].title")
        nonempty(
            item.get("publication_language"),
            f"candidates[{position}].publication_language",
        )
        year = item.get("publication_year")
        if (
            year is not None
            and (
                not isinstance(year, int)
                or isinstance(year, bool)
                or year < 1
            )
        ):
            raise ValueError(f"Ano inválido no candidato {candidate_id}")
        identifiers = item.get("identifiers")
        if not isinstance(identifiers, dict) or not all(
            isinstance(key, str)
            and key.strip()
            and isinstance(value, str)
            and value.strip()
            for key, value in identifiers.items()
        ):
            raise ValueError(f"Identificadores inválidos no candidato {candidate_id}")
        if item.get("consulted_material") not in {
            "metadata",
            "abstract",
            "snippet",
            "full_text",
        }:
            raise ValueError(f"Extensão de leitura inválida no candidato {candidate_id}")
        discoveries = item.get("discoveries")
        if not isinstance(discoveries, list) or not discoveries:
            raise ValueError(f"Candidato {candidate_id} sem origem de descoberta")
        for discovery_position, discovery in enumerate(discoveries):
            if not isinstance(discovery, dict):
                raise ValueError(f"Proveniência inválida no candidato {candidate_id}")
            discovery_query = discovery.get("query_id")
            if discovery_query not in query_ids:
                raise ValueError(
                    f"Candidato {candidate_id}: consulta de origem inexistente"
                )
            discovery_origin = nonempty(
                discovery.get("origin"),
                f"candidates[{position}].discoveries[{discovery_position}].origin",
            )
            discovery_origins.add(discovery_origin)
            timestamp(
                discovery.get("retrieved_at"),
                f"candidates[{position}].discoveries[{discovery_position}].retrieved_at",
            )
            nonempty(
                discovery.get("locator"),
                f"candidates[{position}].discoveries[{discovery_position}].locator",
            )
        metric = item.get("citation_metric")
        if metric is None:
            continue
        if (
            not isinstance(metric, dict)
            or set(metric) != {"count", "source", "observed_at"}
            or not isinstance(metric["count"], int)
            or isinstance(metric["count"], bool)
            or metric["count"] < 0
            or not isinstance(metric["source"], str)
            or not metric["source"].strip()
            or not isinstance(metric["observed_at"], str)
            or not metric["observed_at"].strip()
        ):
            raise ValueError(
                f"Candidato {position}: métrica de citação exige contagem, base e data"
            )
        timestamp(metric["observed_at"], f"candidates[{position}].citation_metric.observed_at")

    candidate_studies = {
        nonempty(item.get("study_key"), f"candidates[{position}].study_key")
        for position, item in enumerate(candidates)
    }
    selected_studies = [
        nonempty(item.get("study_key"), f"selection[{position}].study_key")
        for position, item in enumerate(selection)
    ]
    if len(selected_studies) != len(set(selected_studies)) or set(selected_studies) != candidate_studies:
        raise ValueError(
            "A fila deve conter exatamente uma seleção para cada estudo candidato"
        )

    language_coverage = payload.get("language_coverage")
    if not isinstance(language_coverage, dict) or set(language_coverage) != {"pt", "en"}:
        raise ValueError("A cobertura deve registrar separadamente português e inglês")
    original_candidate_languages = {
        item["publication_language"]
        for item in candidates
        if item["representation"] == "original_record"
        and item["publication_language"] in {"pt", "en"}
    }
    for language in ("pt", "en"):
        coverage = language_coverage[language]
        if not isinstance(coverage, dict):
            raise ValueError(f"Cobertura inválida para o idioma {language}")
        status = coverage.get("status")
        if status not in {
            "results_found",
            "no_pertinent_results",
            "search_failed",
            "not_executed",
        }:
            raise ValueError(f"Estado de cobertura inválido para o idioma {language}")
        coverage_queries = nonempty_string_list(
            coverage.get("query_ids"), f"language_coverage.{language}.query_ids"
        )
        if any(query_language_by_id.get(query_id) != language for query_id in coverage_queries):
            raise ValueError(f"Cobertura {language} aponta para consulta incompatível")
        nonempty(coverage.get("note"), f"language_coverage.{language}.note")
        if status == "results_found" and language not in original_candidate_languages:
            raise ValueError(
                f"Cobertura {language} declara resultados sem candidato originalmente "
                "publicado no idioma"
            )
        if status != "results_found" and language in original_candidate_languages:
            raise ValueError(
                f"Cobertura {language} omite resultado candidato originalmente publicado "
                "no idioma"
            )

    connector = payload.get("connector")
    if not isinstance(connector, dict):
        raise ValueError("O estado do conector deve ser registrado")
    observation = connector.get("capability_observation")
    execution = connector.get("execution")
    if not isinstance(observation, dict) or not isinstance(execution, dict):
        raise ValueError("Observação e execução do conector são obrigatórias")
    tools = observation.get("tools")
    if not isinstance(tools, list):
        raise ValueError("O inventário observado de ferramentas deve ser uma lista")
    observed_names: set[str] = set()
    observed_parameters: dict[str, set[str]] = {}
    for position, tool in enumerate(tools):
        if not isinstance(tool, dict):
            raise ValueError(f"Ferramenta observada inválida: {position}")
        name = nonempty(tool.get("name"), f"connector.tools[{position}].name")
        parameters = tool.get("parameters")
        if not isinstance(parameters, list) or not all(
            isinstance(parameter, str) and parameter.strip() for parameter in parameters
        ):
            raise ValueError(f"Parâmetros observados inválidos para a ferramenta {name}")
        observed_names.add(name)
        observed_parameters[name] = set(parameters)
    availability = connector.get("availability")
    if availability not in {"available", "unavailable", "error", "not_checked"}:
        raise ValueError("Estado de disponibilidade do conector inválido")
    timestamp(
        observation.get("observed_at"),
        "connector.capability_observation.observed_at",
        nullable=not tools and availability == "not_checked",
    )
    method = observation.get("method")
    if tools or availability != "not_checked":
        nonempty(method, "connector.capability_observation.method")
    elif method is not None:
        raise ValueError("Método de descoberta não pode existir sem observação")
    if availability in {"unavailable", "not_checked"} and tools:
        raise ValueError("Conector ausente ou não verificado não pode listar ferramentas")

    mode = execution.get("mode")
    if mode not in {
        "controlled_simulation",
        "provided_results",
        "real_service",
        "real_service_error",
        "not_executed",
    }:
        raise ValueError("Modo de execução do conector inválido")
    execution_parameters = execution.get("parameters")
    if not isinstance(execution_parameters, dict):
        raise ValueError("Parâmetros usados pelo conector devem formar um objeto")
    execution_tool = execution.get("tool")
    if mode in {"real_service", "real_service_error"}:
        if not isinstance(execution_tool, str) or execution_tool not in observed_names:
            raise ValueError("A execução real exige ferramenta observada e conector disponível")
        unknown_parameters = set(execution_parameters) - observed_parameters[execution_tool]
        if unknown_parameters:
            raise ValueError(
                f"Execução usa parâmetro não observado: {sorted(unknown_parameters)[0]}"
            )
    if mode == "real_service":
        if availability != "available":
            raise ValueError(
                "A execução real exige ferramenta observada e conector disponível"
            )
    elif mode == "real_service_error":
        if availability != "error":
            raise ValueError("Falha real exige estado de erro do conector")
    elif execution_tool is not None:
        raise ValueError("O modo informado não admite ferramenta executada")
    timestamp(
        execution.get("observed_at"),
        "connector.execution.observed_at",
        nullable=mode == "not_executed",
    )
    if mode == "not_executed" and execution_parameters:
        raise ValueError("Execução ausente não pode registrar parâmetros usados")
    if mode == "not_executed" and any(
        language_coverage[language]["status"] != "not_executed"
        for language in ("pt", "en")
    ):
        raise ValueError(
            "Busca não executada não pode declarar ausência pertinente ou resultado"
        )
    if mode == "controlled_simulation" and not payload["case"].startswith("synthetic_"):
        raise ValueError("Simulação controlada deve ser identificada como caso sintético")
    if mode == "controlled_simulation" and discovery_origins - {"controlled_simulation"}:
        raise ValueError("Resultado tem proveniência incompatível com simulação controlada")
    if mode == "provided_results" and discovery_origins - {"provided_results"}:
        raise ValueError("Resultado fornecido tem proveniência incompatível")

    error = connector.get("error")
    if availability == "error":
        nonempty(error, "connector.error")
    elif error is not None:
        raise ValueError("Erro só pode ser registrado no estado de erro do conector")
    nonempty_string_list(connector.get("coverage_limits"), "connector.coverage_limits")

    chaining = payload.get("reference_chaining")
    if not isinstance(chaining, dict):
        raise ValueError("Estado do encadeamento de referências inválido")
    chaining_status = chaining.get("status")
    if chaining_status not in {"performed", "not_performed"}:
        raise ValueError("Estado do encadeamento de referências inválido")
    nonempty(chaining.get("note"), "reference_chaining.note")
    if chaining_status == "performed":
        if chaining.get("tool") not in observed_names:
            raise ValueError("O encadeamento exige capacidade observada no host")
    elif chaining.get("tool") is not None:
        raise ValueError("Encadeamento não realizado não pode declarar ferramenta usada")

    changes = payload.get("protocol_changes")
    if not isinstance(changes, list):
        raise ValueError("Mudanças de protocolo devem formar uma lista")
    for position, change in enumerate(changes):
        if not isinstance(change, dict):
            raise ValueError(f"Mudança de protocolo {position} inválida")
        try:
            nonempty(change.get("change"), "change")
            nonempty(change.get("reason"), "reason")
            timestamp(change.get("recorded_at"), "recorded_at")
        except ValueError as exc:
            raise ValueError(f"Mudança de protocolo {position}: {exc}") from exc

    notes = payload.get("notes")
    if not isinstance(notes, list) or not all(
        isinstance(note, str) and note.strip() for note in notes
    ):
        raise ValueError("Notas bibliográficas devem formar uma lista de textos")
    nonempty(payload.get("review_design"), "review_design")
    return payload


def emit(study_id: str, record: dict[str, Any], run: dict[str, Any]) -> None:
    print(
        json.dumps(
            {
                "study_id": study_id,
                "run_id": run["run_id"],
                "version": record["version"],
                "bibliography": run,
                "notice": NOTICE,
            },
            ensure_ascii=False,
        )
    )


def command_record(args: argparse.Namespace) -> None:
    directory, record = load_record(Path(args.workspace).resolve(), args.study)
    payload = load_payload(Path(args.input))
    run = {
        **payload,
        "run_id": f"busca-{uuid.uuid4()}",
        "recorded_at": now(),
    }
    runs = record.setdefault("bibliography_runs", [])
    if not isinstance(runs, list):
        raise ValueError("Lista de buscas bibliográficas inválida")
    runs.append(run)
    record["events"].append(
        event(
            "bibliography_run",
            "Execução bibliográfica registrada pelo auxiliar.",
            actor="assistente",
            origin=payload["connector"]["execution"]["mode"],
            run_id=run["run_id"],
        )
    )
    save_record(directory, record)
    emit(args.study, record, run)


def command_show(args: argparse.Namespace) -> None:
    _, record = load_record(Path(args.workspace).resolve(), args.study)
    runs = record.get("bibliography_runs", [])
    if not isinstance(runs, list) or not runs:
        raise ValueError("O estudo não possui busca bibliográfica registrada")
    if args.run:
        selected = [item for item in runs if item.get("run_id") == args.run]
        if not selected:
            raise ValueError(f"Busca bibliográfica inexistente: {args.run}")
        run = selected[-1]
    else:
        run = runs[-1]
    emit(args.study, record, run)


def add_commands(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Adiciona o grupo ``bibliography`` a um parser hospedeiro."""

    bibliography = subparsers.add_parser(
        "bibliography", description="Registra buscas bilíngues e filas de leitura."
    )
    add_bibliography_commands(bibliography.add_subparsers(dest="bibliography_command", required=True))


def add_bibliography_commands(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    recording = subparsers.add_parser("record")
    recording.add_argument("--workspace", required=True)
    recording.add_argument("--study", required=True)
    recording.add_argument("--input", required=True)
    recording.set_defaults(handler=command_record)

    showing = subparsers.add_parser("show")
    showing.add_argument("--workspace", required=True)
    showing.add_argument("--study", required=True)
    showing.add_argument("--run")
    showing.set_defaults(handler=command_show)


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        description="Registra buscas bibliográficas de um estudo acadêmico."
    )
    add_bibliography_commands(root.add_subparsers(dest="command", required=True))
    return root


def main(argv: Sequence[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        args.handler(args)
    except (OSError, ValueError) as error:
        print(f"erro: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
