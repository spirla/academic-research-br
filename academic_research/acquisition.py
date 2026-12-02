"""Aquisição local autorizada e estado retomável da integração bibliográfica."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Sequence

from academic_research.__main__ import event, load_record, now, save_record


NOTICE = (
    "O verificador limitado confere estrutura e metadados: não certifica validade científica, "
    "conteúdo, autenticidade ou compatibilidade integral do documento. A biblioteca "
    "controlada não comprova execução do Zotero real; recibos do host têm esquema e "
    "integridade conferidos, mas não são autenticados pelo auxiliar."
)
ROUTE_ORDER = (
    "existing_attachment",
    "open_publication",
    "repository",
    "authorized_manuscript",
    "authenticated_institutional",
)
ROUTE_STATES = {"available", "unavailable", "failed"}
ZOTERO_MODES = {"controlled_simulation", "host_observed_receipts", "not_executed"}
HOST_OPERATIONS = {
    "search_candidates",
    "resolve_ambiguity",
    "create_item",
    "reconsult_item",
    "attach_document",
    "reconsult_attachment",
}
MUTATING_HOST_OPERATIONS = {"create_item", "attach_document"}
HOST_RECEIPT_STATES = {"succeeded", "failed"}
SAFE_ID = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
SAFE_CITEKEY = re.compile(r"^[A-Za-z0-9_:.+-]+$")
SHA256 = re.compile(r"^[0-9a-f]{64}$")
SECRET_PARAMETER = re.compile(
    r"(^|[_-])(api[_-]?key|authorization|credential|password|secret|token)([_-]|$)",
    re.IGNORECASE,
)


class DocumentValidationError(ValueError):
    """Falha acompanhada dos controles que chegaram a ser executados."""

    def __init__(self, message: str, checks: dict[str, str]) -> None:
        super().__init__(message)
        self.checks = checks


class HttpDownloadError(ValueError):
    """Falha de transporte acompanhada do que foi observado na resposta."""

    def __init__(self, message: str, details: dict[str, Any]) -> None:
        super().__init__(message)
        self.details = details


def canonical_sha256(value: Any) -> str:
    return sha256_bytes(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode(
            "utf-8"
        )
    )


def url_origin(value: str, field: str) -> tuple[str, str, int]:
    try:
        parsed = urllib.parse.urlsplit(value)
        port = parsed.port
    except ValueError as exc:
        raise ValueError(f"URL inválida: {field}") from exc
    if parsed.scheme not in {"http", "https"} or parsed.hostname is None:
        raise ValueError(f"{field} deve usar HTTP ou HTTPS com host explícito")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError(f"{field} não admite credenciais na URL")
    return parsed.scheme, parsed.hostname.casefold(), port or (443 if parsed.scheme == "https" else 80)


def validate_allowed_origin(value: Any, field: str) -> tuple[str, str, int]:
    text = required_text(value, field)
    parsed = urllib.parse.urlsplit(text)
    origin = url_origin(text, field)
    if parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
        raise ValueError(f"{field} deve conter somente a origem autorizada")
    return origin


def required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Campo obrigatório inválido: {field}")
    return value.strip()


def reject_unexpected(value: dict[str, Any], allowed: set[str], field: str) -> None:
    unexpected = set(value) - allowed
    if unexpected:
        raise ValueError(f"Campo inesperado em {field}: {sorted(unexpected)[0]}")


def timestamp(value: Any, field: str) -> str:
    text = required_text(value, field)
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Data inválida: {field}") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"Data sem fuso horário: {field}")
    return text


def safe_relative_path(root: Path, raw: Any, field: str) -> Path:
    text = required_text(raw, field)
    candidate = Path(text)
    if candidate.is_absolute():
        raise ValueError(f"{field} deve ser relativo à pasta do estudo")
    resolved = (root / candidate).resolve()
    if resolved != root.resolve() and root.resolve() not in resolved.parents:
        raise ValueError(f"{field} aponta para fora da pasta do estudo")
    return resolved


def read_json_object(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"{label} inválido: {path}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{label} deve ser um objeto JSON")
    return value


def validate_payload(payload: dict[str, Any], study_directory: Path) -> dict[str, Any]:
    reject_unexpected(
        payload,
        {"schema_version", "batch_id", "case", "policy", "zotero", "works"},
        "lote",
    )
    if payload.get("schema_version") != 1:
        raise ValueError("Versão do lote de aquisição não suportada")
    batch_id = required_text(payload.get("batch_id"), "batch_id")
    if not SAFE_ID.fullmatch(batch_id):
        raise ValueError("batch_id contém caracteres não permitidos")
    case = required_text(payload.get("case"), "case")

    policy = payload.get("policy")
    if not isinstance(policy, dict) or policy.get("authorized") is not True:
        raise ValueError("O lote exige política de aquisição explicitamente autorizada")
    reject_unexpected(
        policy,
        {
            "authorized",
            "destination",
            "allowed_routes",
            "max_attempts_per_route",
            "direct_http",
            "library",
            "zotero_write_authorized",
        },
        "policy",
    )
    safe_relative_path(study_directory, policy.get("destination"), "policy.destination")
    allowed_routes = policy.get("allowed_routes")
    if (
        not isinstance(allowed_routes, list)
        or not allowed_routes
        or any(route not in ROUTE_ORDER for route in allowed_routes)
    ):
        raise ValueError("Rotas autorizadas inválidas")
    positions = [ROUTE_ORDER.index(route) for route in allowed_routes]
    if positions != sorted(set(positions)):
        raise ValueError("Rotas autorizadas devem ser únicas e seguir a ordem de aquisição")
    max_attempts = policy.get("max_attempts_per_route")
    if not isinstance(max_attempts, int) or isinstance(max_attempts, bool) or not 1 <= max_attempts <= 5:
        raise ValueError("max_attempts_per_route deve estar entre 1 e 5")
    direct_http = policy.get("direct_http")
    if direct_http is not None:
        if not isinstance(direct_http, dict):
            raise ValueError("policy.direct_http deve ser um objeto")
        reject_unexpected(
            direct_http,
            {"allowed_origins", "max_bytes", "timeout_seconds", "max_redirects"},
            "policy.direct_http",
        )
        allowed_origins = direct_http.get("allowed_origins")
        if not isinstance(allowed_origins, list) or not allowed_origins:
            raise ValueError("policy.direct_http.allowed_origins deve delimitar ao menos uma origem")
        normalized_origins = [
            validate_allowed_origin(origin, f"policy.direct_http.allowed_origins[{index}]")
            for index, origin in enumerate(allowed_origins)
        ]
        if len(normalized_origins) != len(set(normalized_origins)):
            raise ValueError("Origens HTTP autorizadas devem ser únicas")
        max_bytes = direct_http.get("max_bytes")
        if (
            not isinstance(max_bytes, int)
            or isinstance(max_bytes, bool)
            or not 1 <= max_bytes <= 100 * 1024 * 1024
        ):
            raise ValueError("policy.direct_http.max_bytes deve estar entre 1 byte e 100 MiB")
        timeout_seconds = direct_http.get("timeout_seconds")
        if (
            not isinstance(timeout_seconds, int)
            or isinstance(timeout_seconds, bool)
            or not 1 <= timeout_seconds <= 60
        ):
            raise ValueError("policy.direct_http.timeout_seconds deve estar entre 1 e 60")
        max_redirects = direct_http.get("max_redirects")
        if (
            not isinstance(max_redirects, int)
            or isinstance(max_redirects, bool)
            or not 0 <= max_redirects <= 5
        ):
            raise ValueError("policy.direct_http.max_redirects deve estar entre 0 e 5")
    library = policy.get("library")
    if not isinstance(library, dict):
        raise ValueError("O destino Zotero deve informar biblioteca e coleção")
    reject_unexpected(library, {"library_key", "collection_key"}, "policy.library")
    required_text(library.get("library_key"), "policy.library.library_key")
    required_text(library.get("collection_key"), "policy.library.collection_key")
    if not isinstance(policy.get("zotero_write_authorized"), bool):
        raise ValueError("A autorização de escrita Zotero deve ser explícita")

    zotero = payload.get("zotero")
    if not isinstance(zotero, dict) or zotero.get("mode") not in ZOTERO_MODES:
        raise ValueError("Modo Zotero inválido")
    reject_unexpected(
        zotero,
        {"mode", "capability_observation", "simulation", "receipts", "export"},
        "zotero",
    )
    observation = zotero.get("capability_observation")
    if not isinstance(observation, dict):
        raise ValueError("O inventário observado de capacidades Zotero é obrigatório")
    reject_unexpected(
        observation, {"observed_at", "method", "tools"}, "zotero.capability_observation"
    )
    timestamp(observation.get("observed_at"), "zotero.capability_observation.observed_at")
    required_text(observation.get("method"), "zotero.capability_observation.method")
    tools = observation.get("tools")
    if not isinstance(tools, list):
        raise ValueError("As ferramentas Zotero observadas devem formar uma lista")
    observed_tool_names: set[str] = set()
    for index, tool in enumerate(tools):
        if not isinstance(tool, dict):
            raise ValueError(f"Ferramenta Zotero observada inválida: {index}")
        reject_unexpected(tool, {"name", "parameters"}, f"zotero.tools[{index}]")
        tool_name = required_text(tool.get("name"), f"zotero.tools[{index}].name")
        if tool_name in observed_tool_names:
            raise ValueError(f"Ferramenta Zotero observada repetida: {tool_name}")
        observed_tool_names.add(tool_name)
        parameters = tool.get("parameters")
        if not isinstance(parameters, list) or not all(
            isinstance(parameter, str) and parameter.strip() for parameter in parameters
        ):
            raise ValueError(f"Parâmetros observados inválidos: zotero.tools[{index}]")
        if len(parameters) != len(set(parameters)):
            raise ValueError(f"Parâmetros observados repetidos: zotero.tools[{index}]")
    if zotero["mode"] == "controlled_simulation":
        if not case.startswith("synthetic_"):
            raise ValueError("Biblioteca simulada exige caso explicitamente sintético")
        simulation = zotero.get("simulation")
        if not isinstance(simulation, dict):
            raise ValueError("Configuração da biblioteca simulada ausente")
        reject_unexpected(
            simulation,
            {"library_path", "fail_after_item_creation_once"},
            "zotero.simulation",
        )
        library_path = Path(required_text(simulation.get("library_path"), "simulation.library_path"))
        if not library_path.is_absolute():
            raise ValueError("simulation.library_path deve ser absoluto e controlado")
        workspace_root = study_directory.parent.parent.resolve()
        if workspace_root != library_path.resolve() and workspace_root not in library_path.resolve().parents:
            raise ValueError("simulation.library_path deve permanecer no workspace controlado")
        injected_failures = simulation.get("fail_after_item_creation_once", [])
        if not isinstance(injected_failures, list) or not all(
            isinstance(work_id, str) and work_id.strip() for work_id in injected_failures
        ):
            raise ValueError("Falhas controladas devem listar work_ids")
    elif zotero.get("simulation") is not None:
        raise ValueError("Modo Zotero sem simulação não admite simulation")
    if zotero["mode"] == "host_observed_receipts":
        if not tools:
            raise ValueError("Recibos do host exigem ao menos uma capacidade Zotero observada")
        receipts = zotero.get("receipts")
        if not isinstance(receipts, list):
            raise ValueError("Recibos Zotero observados devem formar uma lista")
    elif zotero.get("receipts") is not None:
        raise ValueError("Somente host_observed_receipts admite recibos do host")
    export = zotero.get("export")
    if not isinstance(export, dict):
        raise ValueError("A rota de exportação bibliográfica é obrigatória")
    reject_unexpected(export, {"path"}, "zotero.export")
    safe_relative_path(study_directory, export.get("path"), "zotero.export.path")

    works = payload.get("works")
    if not isinstance(works, list) or not works:
        raise ValueError("O lote deve conter ao menos uma obra")
    work_ids: set[str] = set()
    identities: set[tuple[str, str]] = set()
    citekeys: set[str] = set()
    for index, work in enumerate(works):
        if not isinstance(work, dict):
            raise ValueError(f"Obra inválida: {index}")
        reject_unexpected(
            work,
            {
                "work_id",
                "study_key",
                "version_key",
                "title",
                "authors",
                "year",
                "importance",
                "identifiers",
                "expected_document",
                "routes",
            },
            f"works[{index}]",
        )
        work_id = required_text(work.get("work_id"), f"works[{index}].work_id")
        if not SAFE_ID.fullmatch(work_id) or work_id in work_ids:
            raise ValueError(f"work_id inválido ou duplicado: {work_id}")
        work_ids.add(work_id)
        study_key = required_text(work.get("study_key"), f"works[{index}].study_key")
        version_key = required_text(work.get("version_key"), f"works[{index}].version_key")
        if (study_key, version_key) in identities:
            raise ValueError("O lote não pode repetir a mesma obra e versão")
        identities.add((study_key, version_key))
        required_text(work.get("title"), f"works[{index}].title")
        authors = work.get("authors")
        if not isinstance(authors, list) or not authors or not all(
            isinstance(author, str) and author.strip() for author in authors
        ):
            raise ValueError(f"Autoria bibliográfica inválida: {work_id}")
        year = work.get("year")
        if not isinstance(year, int) or isinstance(year, bool) or year < 1:
            raise ValueError(f"Ano bibliográfico inválido: {work_id}")
        required_text(work.get("importance"), f"works[{index}].importance")
        identifiers = work.get("identifiers")
        if not isinstance(identifiers, dict) or set(identifiers) != {
            "doi",
            "library_key",
            "item_key",
            "citekey",
        }:
            raise ValueError(f"Identificadores incompletos: {work_id}")
        doi = identifiers.get("doi")
        item_key = identifiers.get("item_key")
        if doi is not None:
            required_text(doi, f"works[{index}].identifiers.doi")
        if item_key is not None:
            required_text(item_key, f"works[{index}].identifiers.item_key")
        if identifiers.get("library_key") != library["library_key"]:
            raise ValueError(f"Obra fora da biblioteca autorizada: {work_id}")
        citekey = required_text(identifiers.get("citekey"), f"works[{index}].identifiers.citekey")
        populated_identifiers = [
            str(value).casefold()
            for value in (
                identifiers.get("doi"),
                identifiers.get("library_key"),
                identifiers.get("item_key"),
                identifiers.get("citekey"),
            )
            if value is not None
        ]
        if len(populated_identifiers) != len(set(populated_identifiers)):
            raise ValueError(
                f"DOI, library_key, item_key e citekey pertencem a domínios distintos: {work_id}"
            )
        if not SAFE_CITEKEY.fullmatch(citekey) or citekey in citekeys:
            raise ValueError(f"Chave bibliográfica inválida ou duplicada: {citekey}")
        citekeys.add(citekey)
        expected = work.get("expected_document")
        if not isinstance(expected, dict) or expected.get("media_type") != "application/pdf":
            raise ValueError(f"Documento esperado inválido: {work_id}")
        reject_unexpected(expected, {"media_type", "title", "doi"}, "expected_document")
        if required_text(expected.get("title"), "expected_document.title") != work["title"]:
            raise ValueError(f"Título esperado diverge da obra: {work_id}")
        if expected.get("doi") != doi:
            raise ValueError(f"DOI esperado diverge da obra: {work_id}")
        routes = work.get("routes")
        if not isinstance(routes, list):
            raise ValueError(f"Rotas de aquisição inválidas: {work_id}")
        route_positions: list[int] = []
        route_kinds: set[str] = set()
        for route_index, route in enumerate(routes):
            if not isinstance(route, dict):
                raise ValueError(f"Rota inválida: {work_id}/{route_index}")
            reject_unexpected(
                route,
                {
                    "kind",
                    "status",
                    "origin",
                    "retrieved_at",
                    "access_type",
                    "source_path",
                    "url",
                    "controlled_response",
                    "authenticated_session_observed",
                },
                f"works[{index}].routes[{route_index}]",
            )
            kind = route.get("kind")
            if kind not in allowed_routes:
                raise ValueError(f"Rota fora da política autorizada: {kind}")
            kind_text = str(kind)
            if kind_text in route_kinds:
                raise ValueError(f"Rota repetida para a obra: {work_id}/{kind_text}")
            route_kinds.add(kind_text)
            route_positions.append(ROUTE_ORDER.index(kind_text))
            if route.get("status") not in ROUTE_STATES:
                raise ValueError(f"Estado de rota inválido: {work_id}/{kind}")
            required_text(route.get("origin"), f"works[{index}].routes[{route_index}].origin")
            timestamp(route.get("retrieved_at"), f"works[{index}].routes[{route_index}].retrieved_at")
            required_text(route.get("access_type"), f"works[{index}].routes[{route_index}].access_type")
            if route["status"] == "available":
                source_value = route.get("source_path")
                url_value = route.get("url")
                controlled_response = route.get("controlled_response")
                if sum(value is not None for value in (source_value, url_value, controlled_response)) != 1:
                    raise ValueError(
                        "Rota disponível exige exatamente source_path, url ou controlled_response"
                    )
                if url_value is not None:
                    if kind_text not in {"open_publication", "repository"}:
                        raise ValueError("URL direta só é admitida em publicação aberta ou repositório")
                    if direct_http is None:
                        raise ValueError("URL direta exige limites em policy.direct_http")
                    url_text = required_text(url_value, "route.url")
                    if urllib.parse.urlsplit(url_text).fragment:
                        raise ValueError("route.url não admite fragmento")
                    if url_origin(url_text, "route.url") not in {
                        validate_allowed_origin(origin, "policy.direct_http.allowed_origins")
                        for origin in direct_http["allowed_origins"]
                    }:
                        raise ValueError("route.url está fora das origens HTTP autorizadas")
                if controlled_response is not None:
                    if (
                        kind_text == "authenticated_institutional"
                        or
                        zotero["mode"] != "controlled_simulation"
                        or not case.startswith("synthetic_")
                        or not isinstance(controlled_response, dict)
                        or set(controlled_response) != {"status", "media_type", "body_path"}
                        or controlled_response.get("status") != 200
                        or controlled_response.get("media_type") != "application/pdf"
                    ):
                        raise ValueError("Resposta de serviço controlado inválida")
                    source_value = controlled_response.get("body_path")
                if source_value is not None:
                    source_path = Path(required_text(source_value, "route.source_path"))
                    if not source_path.is_absolute():
                        raise ValueError("route.source_path deve ser absoluto")
                if (
                    kind_text == "authenticated_institutional"
                    and route.get("authenticated_session_observed") is not True
                ):
                    raise ValueError(
                        "Rota institucional exige sessão autenticada observada; "
                        "autenticação não será simulada"
                    )
            elif any(
                route.get(field) is not None for field in ("source_path", "url", "controlled_response")
            ):
                raise ValueError("Rota sem arquivo não pode declarar fonte")
        if route_positions != sorted(route_positions):
            raise ValueError(f"Rotas fora da ordem de aquisição: {work_id}")
    if zotero["mode"] == "host_observed_receipts":
        validate_host_receipts(
            zotero["receipts"],
            tools,
            works,
            library,
            write_authorized=policy["zotero_write_authorized"],
        )
    return payload


def sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def validate_host_result(operation: str, result: Any, field: str) -> None:
    if not isinstance(result, dict):
        raise ValueError(f"{field} deve ser um objeto")
    if operation == "search_candidates":
        reject_unexpected(result, {"candidates"}, field)
        candidates = result.get("candidates")
        if not isinstance(candidates, list):
            raise ValueError(f"{field}.candidates deve ser uma lista")
        keys: set[str] = set()
        for index, candidate in enumerate(candidates):
            candidate_field = f"{field}.candidates[{index}]"
            if not isinstance(candidate, dict):
                raise ValueError(f"{candidate_field} deve ser um objeto")
            reject_unexpected(candidate, {"item_key", "title", "doi", "citekey"}, candidate_field)
            item_key = required_text(candidate.get("item_key"), f"{candidate_field}.item_key")
            if item_key in keys:
                raise ValueError(f"Candidato Zotero repetido: {item_key}")
            keys.add(item_key)
            required_text(candidate.get("title"), f"{candidate_field}.title")
            for optional in ("doi", "citekey"):
                if candidate.get(optional) is not None:
                    required_text(candidate.get(optional), f"{candidate_field}.{optional}")
        return
    if operation == "resolve_ambiguity":
        reject_unexpected(
            result,
            {"candidate_item_keys", "selected_item_key", "decision_reference"},
            field,
        )
        candidates = result.get("candidate_item_keys")
        if (
            not isinstance(candidates, list)
            or len(candidates) < 2
            or not all(isinstance(key, str) and key.strip() for key in candidates)
            or len(candidates) != len(set(candidates))
        ):
            raise ValueError("Resolução de ambiguidade exige ao menos dois candidatos únicos")
        selected = required_text(result.get("selected_item_key"), f"{field}.selected_item_key")
        if selected not in candidates:
            raise ValueError("Item resolvido deve pertencer aos candidatos observados")
        required_text(result.get("decision_reference"), f"{field}.decision_reference")
        return
    if operation == "create_item":
        reject_unexpected(result, {"item_key"}, field)
        required_text(result.get("item_key"), f"{field}.item_key")
        return
    if operation == "reconsult_item":
        reject_unexpected(
            result,
            {"found", "item_key", "title", "doi", "citekey", "collection_keys"},
            field,
        )
        if not isinstance(result.get("found"), bool):
            raise ValueError(f"{field}.found deve ser booleano")
        required_text(result.get("item_key"), f"{field}.item_key")
        if result["found"]:
            required_text(result.get("title"), f"{field}.title")
            if result.get("doi") is not None:
                required_text(result.get("doi"), f"{field}.doi")
            required_text(result.get("citekey"), f"{field}.citekey")
            collections = result.get("collection_keys")
            if not isinstance(collections, list) or not all(
                isinstance(key, str) and key.strip() for key in collections
            ):
                raise ValueError(f"{field}.collection_keys deve ser uma lista de chaves")
        return
    if operation in {"attach_document", "reconsult_attachment"}:
        allowed = {"item_key", "attachment_key", "version_key", "sha256"}
        if operation == "reconsult_attachment":
            allowed.add("present")
        reject_unexpected(result, allowed, field)
        for key in ("item_key", "version_key"):
            required_text(result.get(key), f"{field}.{key}")
        if operation == "attach_document" or result.get("present") is True:
            required_text(result.get("attachment_key"), f"{field}.attachment_key")
        elif result.get("attachment_key") is not None:
            raise ValueError(f"{field}.attachment_key deve ser nulo quando o anexo está ausente")
        digest = required_text(result.get("sha256"), f"{field}.sha256")
        if not SHA256.fullmatch(digest):
            raise ValueError(f"{field}.sha256 inválido")
        if operation == "reconsult_attachment" and not isinstance(result.get("present"), bool):
            raise ValueError(f"{field}.present deve ser booleano")
        return
    raise ValueError(f"Operação Zotero do host inválida: {operation}")


def validate_host_receipts(
    receipts: list[Any],
    tools: list[Any],
    works: list[Any],
    library: dict[str, Any],
    *,
    write_authorized: bool,
) -> None:
    observed_tools = {
        tool["name"]: set(tool["parameters"])
        for tool in tools
        if isinstance(tool, dict)
    }
    work_ids = {work["work_id"] for work in works if isinstance(work, dict)}
    receipt_ids: set[str] = set()
    successful_mutations: set[tuple[str, str]] = set()
    for index, receipt in enumerate(receipts):
        field = f"zotero.receipts[{index}]"
        if not isinstance(receipt, dict):
            raise ValueError(f"{field} deve ser um objeto")
        reject_unexpected(
            receipt,
            {
                "receipt_id",
                "work_id",
                "operation",
                "observed_at",
                "status",
                "scope",
                "tool",
                "result",
                "error",
                "evidence",
            },
            field,
        )
        receipt_id = required_text(receipt.get("receipt_id"), f"{field}.receipt_id")
        if not SAFE_ID.fullmatch(receipt_id) or receipt_id in receipt_ids:
            raise ValueError(f"receipt_id inválido ou duplicado: {receipt_id}")
        receipt_ids.add(receipt_id)
        work_id = required_text(receipt.get("work_id"), f"{field}.work_id")
        if work_id not in work_ids:
            raise ValueError(f"Recibo referencia obra ausente do lote: {work_id}")
        operation = receipt.get("operation")
        if operation not in HOST_OPERATIONS:
            raise ValueError(f"Operação Zotero do host inválida: {operation}")
        if operation in MUTATING_HOST_OPERATIONS and not write_authorized:
            raise ValueError(
                "A política Zotero não autoriza operação mutável registrada em recibo: "
                f"{operation}"
            )
        timestamp(receipt.get("observed_at"), f"{field}.observed_at")
        status = receipt.get("status")
        if status not in HOST_RECEIPT_STATES:
            raise ValueError(f"Estado de recibo Zotero inválido: {status}")
        scope = receipt.get("scope")
        if not isinstance(scope, dict):
            raise ValueError(f"{field}.scope deve ser um objeto")
        reject_unexpected(scope, {"library_key", "collection_key"}, f"{field}.scope")
        if scope != library:
            raise ValueError("Recibo Zotero está fora da biblioteca ou coleção autorizada")
        tool = receipt.get("tool")
        if operation == "resolve_ambiguity":
            if status != "succeeded" or tool is not None:
                raise ValueError("Resolução de ambiguidade exige decisão registrada, não chamada de ferramenta")
        else:
            if not isinstance(tool, dict):
                raise ValueError(f"{field}.tool deve ser um objeto")
            reject_unexpected(tool, {"name", "parameters"}, f"{field}.tool")
            tool_name = required_text(tool.get("name"), f"{field}.tool.name")
            if tool_name not in observed_tools:
                raise ValueError(f"Ferramenta Zotero não consta do inventário observado: {tool_name}")
            parameters = tool.get("parameters")
            if not isinstance(parameters, dict):
                raise ValueError(f"{field}.tool.parameters deve ser um objeto")
            unknown_parameters = set(parameters) - observed_tools[tool_name]
            if unknown_parameters:
                raise ValueError(
                    f"Parâmetro não observado para {tool_name}: {sorted(unknown_parameters)[0]}"
                )
            secret_parameters = [name for name in parameters if SECRET_PARAMETER.search(name)]
            if secret_parameters:
                raise ValueError(
                    f"Recibo não deve persistir credencial: {sorted(secret_parameters)[0]}"
                )
        evidence = receipt.get("evidence")
        if not isinstance(evidence, dict):
            raise ValueError(f"{field}.evidence deve ser um objeto")
        reject_unexpected(evidence, {"source", "observation_sha256"}, f"{field}.evidence")
        expected_source = (
            "researcher_decision_record"
            if operation == "resolve_ambiguity"
            else "host_tool_result"
        )
        if evidence.get("source") != expected_source:
            raise ValueError(f"A origem do recibo deve ser {expected_source}")
        observation_sha256 = required_text(
            evidence.get("observation_sha256"), f"{field}.evidence.observation_sha256"
        )
        if not SHA256.fullmatch(observation_sha256):
            raise ValueError("Hash da observação inválido")
        if status == "failed":
            error = required_text(receipt.get("error"), f"{field}.error")
            if receipt.get("result") is not None:
                raise ValueError("Recibo de falha não admite resultado")
            if observation_sha256 != canonical_sha256({"error": error}):
                raise ValueError("Hash do recibo não corresponde ao erro tipado")
        else:
            if receipt.get("error") is not None:
                raise ValueError("Recibo bem-sucedido não admite erro")
            validate_host_result(str(operation), receipt.get("result"), f"{field}.result")
            if observation_sha256 != canonical_sha256(receipt["result"]):
                raise ValueError("Hash do recibo não corresponde ao resultado tipado")
            if operation in {"create_item", "attach_document"}:
                mutation = (work_id, str(operation))
                if mutation in successful_mutations:
                    raise ValueError(f"Operação mutável bem-sucedida repetida: {work_id}/{operation}")
                successful_mutations.add(mutation)
    works_by_id = {
        work["work_id"]: work
        for work in works
        if isinstance(work, dict) and isinstance(work.get("work_id"), str)
    }
    for work_id in work_ids:
        candidates: list[str] | None = None
        selected_item_key: str | None = None
        item_reconsulted = False
        attachment_absence_observed = False
        work_receipts = [receipt for receipt in receipts if receipt["work_id"] == work_id]
        for receipt_index, receipt in enumerate(work_receipts):
            operation = receipt["operation"]
            if receipt["status"] == "failed":
                if operation == "attach_document":
                    if not item_reconsulted:
                        raise ValueError(
                            "Falha de anexo foi registrada antes da reconciliação do item"
                        )
                    if not attachment_absence_observed:
                        raise ValueError(
                            "Falha de anexo foi registrada sem consulta anterior de ausência"
                        )
                    attachment_absence_observed = False
                continue
            result = receipt["result"]
            if operation == "search_candidates":
                if candidates is not None or selected_item_key is not None:
                    raise ValueError("Busca Zotero bem-sucedida foi repetida fora da sequência")
                candidates = [candidate["item_key"] for candidate in result["candidates"]]
                if len(candidates) == 1:
                    selected_item_key = candidates[0]
            elif operation == "resolve_ambiguity":
                if candidates is None or len(candidates) < 2:
                    raise ValueError("Resolução foi registrada sem ambiguidade observada")
                if result["candidate_item_keys"] != candidates:
                    raise ValueError("Resolução não corresponde à lista de candidatos observada")
                selected_item_key = result["selected_item_key"]
            elif operation == "create_item":
                if candidates != [] or selected_item_key is not None:
                    raise ValueError("Criação foi registrada sem busca anterior sem candidatos")
                selected_item_key = result["item_key"]
            elif operation == "reconsult_item":
                if selected_item_key is None or result["item_key"] != selected_item_key:
                    raise ValueError("Reconsulta de item não corresponde ao item selecionado ou criado")
                item_reconsulted = result["found"] is True
            elif operation == "attach_document":
                if not item_reconsulted or result["item_key"] != selected_item_key:
                    raise ValueError("Anexo foi registrado antes da reconsulta do item")
                legacy_reconsulted = any(
                    later["status"] == "succeeded"
                    and later["operation"] == "reconsult_attachment"
                    and later["result"].get("present") is True
                    and later["result"].get("item_key") == result["item_key"]
                    and later["result"].get("attachment_key") == result["attachment_key"]
                    and later["result"].get("version_key") == result["version_key"]
                    and later["result"].get("sha256") == result["sha256"]
                    for later in work_receipts[receipt_index + 1 :]
                )
                if not attachment_absence_observed and not legacy_reconsulted:
                    raise ValueError(
                        "Anexo foi registrado sem consulta anterior de ausência"
                    )
                attachment_absence_observed = False
            elif operation == "reconsult_attachment":
                if not item_reconsulted or result["item_key"] != selected_item_key:
                    raise ValueError(
                        "Reconsulta de anexo não corresponde ao item reconciliado"
                    )
                if result["version_key"] != works_by_id[work_id]["version_key"]:
                    raise ValueError(
                        "Reconsulta de anexo não corresponde à versão da obra"
                    )
                attachment_absence_observed = result["present"] is False


class RestrictedRedirectHandler(urllib.request.HTTPRedirectHandler):
    def __init__(self, allowed_origins: set[tuple[str, str, int]], max_redirects: int) -> None:
        super().__init__()
        self.allowed_origins = allowed_origins
        self.max_redirects = max_redirects
        self.redirects = 0

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> urllib.request.Request | None:
        self.redirects += 1
        if self.redirects > self.max_redirects:
            raise HttpDownloadError(
                "resposta excedeu o limite de redirecionamentos",
                {"http_status": code, "redirects": self.redirects},
            )
        try:
            redirected_origin = url_origin(newurl, "redirecionamento HTTP")
        except ValueError as exc:
            raise HttpDownloadError(
                "redirecionamento apresentou URL inválida",
                {"http_status": code, "redirects": self.redirects, "final_url": newurl},
            ) from exc
        if redirected_origin not in self.allowed_origins:
            raise HttpDownloadError(
                "redirecionamento saiu das origens autorizadas",
                {"http_status": code, "redirects": self.redirects, "final_url": newurl},
            )
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download_http(
    url: str,
    policy: dict[str, Any],
    staging_path: Path,
) -> tuple[dict[str, Any], Path]:
    allowed_origins = {
        validate_allowed_origin(origin, "policy.direct_http.allowed_origins")
        for origin in policy["allowed_origins"]
    }
    redirect_handler = RestrictedRedirectHandler(allowed_origins, policy["max_redirects"])
    opener = urllib.request.build_opener(redirect_handler)
    request = urllib.request.Request(
        url,
        headers={"Accept": "application/pdf", "User-Agent": "academic-research-br/1"},
        method="GET",
    )
    try:
        with opener.open(request, timeout=policy["timeout_seconds"]) as response:
            status = int(response.status)
            final_url = response.geturl()
            try:
                final_origin = url_origin(final_url, "URL final HTTP")
            except ValueError as exc:
                raise HttpDownloadError(
                    "resposta final apresentou URL inválida",
                    {"http_status": status, "final_url": final_url},
                ) from exc
            if final_origin not in allowed_origins:
                raise HttpDownloadError(
                    "resposta final saiu das origens autorizadas",
                    {"http_status": status, "final_url": final_url},
                )
            raw_length = response.headers.get("Content-Length")
            if raw_length is not None and raw_length.isdigit() and int(raw_length) > policy["max_bytes"]:
                raise HttpDownloadError(
                    "resposta excede o limite HTTP declarado",
                    {"http_status": status, "final_url": final_url, "content_length": int(raw_length)},
                )
            content = response.read(policy["max_bytes"] + 1)
            if len(content) > policy["max_bytes"]:
                raise HttpDownloadError(
                    "resposta excedeu o limite HTTP durante leitura",
                    {"http_status": status, "final_url": final_url, "bytes_received": len(content)},
                )
            media_type = response.headers.get_content_type()
            details = {
                "http_status": status,
                "requested_url": url,
                "final_url": final_url,
                "response_media_type": media_type,
                "bytes_received": len(content),
                "redirects": redirect_handler.redirects,
                "received_at": now(),
            }
    except HttpDownloadError:
        raise
    except urllib.error.HTTPError as exc:
        raise HttpDownloadError(
            f"resposta HTTP rejeitada com status {exc.code}",
            {"http_status": exc.code, "requested_url": url},
        ) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise HttpDownloadError(
            f"falha no download HTTP: {exc}",
            {"http_status": None, "requested_url": url},
        ) from exc
    staging_path.parent.mkdir(parents=True, exist_ok=True)
    staging_path.write_bytes(content)
    return details, staging_path


def inspect_pdf(path: Path, expected: dict[str, Any]) -> tuple[dict[str, str], bytes]:
    if path.is_symlink() or not path.is_file():
        raise ValueError("arquivo de origem ausente ou não regular")
    if path.stat().st_size > 100 * 1024 * 1024:
        raise ValueError("arquivo excede o limite local de 100 MiB")
    content = path.read_bytes()
    checks = {
        "magic_bytes": "passed" if re.match(rb"%PDF-[0-9]+\.[0-9]+", content) else "failed",
        "pdf_structure": "not_checked",
        "opened": "not_checked",
        "metadata_compatibility": "not_checked",
    }
    if checks["magic_bytes"] == "failed":
        raise DocumentValidationError("assinatura PDF ausente", checks)
    parser_path = shutil.which("pdfinfo")
    if parser_path is None:
        raise DocumentValidationError(
            "abertura PDF não conferida: pdfinfo indisponível", checks
        )
    try:
        parsed = subprocess.run(
            [parser_path, str(path)],
            text=True,
            capture_output=True,
            check=False,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        checks["opened"] = "failed"
        raise DocumentValidationError(f"falha ao abrir PDF com pdfinfo: {exc}", checks) from exc
    pages_match = re.search(r"^Pages:\s+(\d+)\s*$", parsed.stdout, re.MULTILINE)
    if parsed.returncode != 0 or pages_match is None or int(pages_match.group(1)) < 1:
        checks["pdf_structure"] = "failed"
        checks["opened"] = "failed"
        raise DocumentValidationError("pdfinfo rejeitou o documento ou não encontrou páginas", checks)
    checks["pdf_structure"] = "passed"
    checks["opened"] = "passed"
    # [ \t]* e não \s*: com o campo vazio, \s* atravessaria a quebra de linha e leria o campo seguinte.
    title_match = re.search(r"^Title:[ \t]*(.*?)[ \t]*$", parsed.stdout, re.MULTILINE)
    observed_title = title_match.group(1).strip() if title_match is not None else ""
    if not observed_title:
        checks["metadata_compatibility"] = "not_checked"
        return checks, content
    if " ".join(observed_title.casefold().split()) != " ".join(
        str(expected["title"]).casefold().split()
    ):
        checks["metadata_compatibility"] = "failed"
        raise DocumentValidationError(
            "título do PDF incompatível com a obra esperada", checks
        )
    doi = expected.get("doi")
    if doi is not None:
        subject_match = re.search(r"^Subject:[ \t]*(.*?)[ \t]*$", parsed.stdout, re.MULTILINE)
        observed_subject = subject_match.group(1).strip() if subject_match is not None else ""
        if not observed_subject:
            checks["metadata_compatibility"] = "not_checked"
            return checks, content
        if str(doi).casefold() not in observed_subject.casefold():
            checks["metadata_compatibility"] = "failed"
            raise DocumentValidationError("DOI do PDF incompatível com a obra esperada", checks)
    checks["metadata_compatibility"] = "passed"
    return checks, content


def load_simulated_library(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"schema_version": 1, "kind": "synthetic_zotero_library", "items": []}
    library = read_json_object(path, "Biblioteca simulada")
    if (
        library.get("schema_version") != 1
        or library.get("kind") != "synthetic_zotero_library"
        or not isinstance(library.get("items"), list)
    ):
        raise ValueError("Biblioteca simulada possui estrutura inválida")
    for index, item in enumerate(library["items"]):
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("item_key"), str)
            or not isinstance(item.get("library_key"), str)
            or not isinstance(item.get("title"), str)
            or not isinstance(item.get("identifiers"), dict)
            or not isinstance(item.get("collections"), list)
            or not isinstance(item.get("attachments"), list)
        ):
            raise ValueError(f"Item inválido na biblioteca simulada: {index}")
    return library


def save_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def resolve_simulated_item(
    library: dict[str, Any], work: dict[str, Any], destination: dict[str, Any]
) -> tuple[dict[str, Any] | None, list[str]]:
    identifiers = work["identifiers"]
    matches: list[dict[str, Any]] = []
    for item in library["items"]:
        if not isinstance(item, dict) or item.get("library_key") != destination["library_key"]:
            continue
        item_identifiers = item.get("identifiers", {})
        matched = (
            identifiers.get("item_key") is not None
            and item.get("item_key") == identifiers["item_key"]
        ) or (
            identifiers.get("doi") is not None
            and item_identifiers.get("doi") == identifiers["doi"]
        ) or item_identifiers.get("citekey") == identifiers["citekey"]
        if matched:
            matches.append(item)
    unique = {str(item.get("item_key")): item for item in matches}
    if len(unique) > 1:
        return None, sorted(unique)
    return (next(iter(unique.values())) if unique else None), []


def create_simulated_item(
    library: dict[str, Any], work: dict[str, Any], destination: dict[str, Any]
) -> dict[str, Any]:
    seed = f"{destination['library_key']}:{work['study_key']}:{work['identifiers']['citekey']}"
    item_key = "SIM" + hashlib.sha256(seed.encode("utf-8")).hexdigest()[:9].upper()
    item = {
        "item_key": item_key,
        "library_key": destination["library_key"],
        "title": work["title"],
        "identifiers": {
            "doi": work["identifiers"].get("doi"),
            "citekey": work["identifiers"]["citekey"],
        },
        "collections": [destination["collection_key"]],
        "attachments": [],
    }
    library["items"].append(item)
    return item


def bibtex_entry(work: dict[str, Any]) -> str:
    def clean(value: str) -> str:
        return value.replace("\\", "").replace("{", "").replace("}", "").replace("\n", " ")

    identifiers = work["identifiers"]
    lines = [
        f"@article{{{identifiers['citekey']},",
        f"  title = {{{clean(work['title'])}}},",
        f"  author = {{{' and '.join(clean(author) for author in work['authors'])}}},",
        f"  year = {{{work['year']}}},",
    ]
    if identifiers.get("doi"):
        lines.append(f"  doi = {{{clean(identifiers['doi'])}}},")
    lines.append("}")
    return "\n".join(lines)


def initial_work_state(work: dict[str, Any]) -> dict[str, Any]:
    return {
        "work_id": work["work_id"],
        "study_key": work["study_key"],
        "version_key": work["version_key"],
        "title": work["title"],
        "importance": work["importance"],
        "identifiers": dict(work["identifiers"]),
        "status": "pending",
        "access_state": "pending",
        "route_attempts": [],
        "document": None,
        "zotero": {
            "mode": "pending",
            "item_key": work["identifiers"].get("item_key"),
            "item_state": "pending",
            "collection_state": "pending",
            "attachment_state": "pending",
            "candidates": [],
        },
        "export_state": "pending",
    }


def acquire_document(
    work: dict[str, Any],
    state: dict[str, Any],
    destination: Path,
    max_attempts: int,
    direct_http_policy: dict[str, Any] | None,
) -> None:
    document = state.get("document")
    if isinstance(document, dict) and Path(document["path"]).is_file():
        checks = document.get("checks", {})
        reusable = (
            document.get("quarantined") is False
            and checks.get("opened") == "passed"
            and checks.get("metadata_compatibility") in {"passed", "not_checked"}
        )
        if reusable and sha256_bytes(Path(document["path"]).read_bytes()) == document["sha256"]:
            return
        state["document"] = None
    attempts_by_route = {
        attempt["kind"]: sum(1 for previous in state["route_attempts"] if previous["kind"] == attempt["kind"])
        for attempt in work["routes"]
    }
    for route in work["routes"]:
        if attempts_by_route[route["kind"]] >= max_attempts:
            continue
        attempt = {
            "kind": route["kind"],
            "origin": route["origin"],
            "retrieved_at": route["retrieved_at"],
            "access_type": route["access_type"],
            "declared_state": route["status"],
            "attempted_at": now(),
        }
        state["route_attempts"].append(attempt)
        if route["status"] != "available":
            attempt["result"] = route["status"]
            continue
        controlled_response = route.get("controlled_response")
        source_url = route.get("url")
        staging = destination / ".staging" / f"{work['work_id']}-{work['version_key']}.response"
        http_details: dict[str, Any] | None = None
        if source_url is not None:
            try:
                http_details, source = download_http(
                    source_url,
                    direct_http_policy or {},
                    staging,
                )
            except HttpDownloadError as exc:
                attempt["result"] = "failed"
                attempt["reason"] = str(exc)
                attempt["http"] = exc.details
                continue
            transport = "direct_http"
            response_media_type = http_details["response_media_type"]
        else:
            source = Path(
                controlled_response["body_path"]
                if isinstance(controlled_response, dict)
                else route["source_path"]
            )
            transport = "controlled_fixture" if isinstance(controlled_response, dict) else "local_file"
            response_media_type = (
                controlled_response["media_type"]
                if isinstance(controlled_response, dict)
                else None
            )
        try:
            if response_media_type is not None and response_media_type != "application/pdf":
                raise DocumentValidationError(
                    f"tipo de mídia incompatível: {response_media_type}",
                    {
                        "magic_bytes": "not_checked",
                        "pdf_structure": "not_checked",
                        "opened": "not_checked",
                        "metadata_compatibility": "not_checked",
                    },
                )
            checks, content = inspect_pdf(source, work["expected_document"])
        except ValueError as exc:
            quarantine = destination / "quarentena" / f"{work['work_id']}-{work['version_key']}.bin"
            if source.is_file() and not source.is_symlink():
                quarantine.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, quarantine)
                state["document"] = {
                    "path": str(quarantine),
                    "sha256": sha256_bytes(quarantine.read_bytes()),
                    "source_path": None if source_url is not None else str(source),
                    "source_url": source_url,
                    "transport": transport,
                    "response_media_type": response_media_type,
                    "http": http_details,
                    "parser": {
                        "name": "pdfinfo",
                        "path": shutil.which("pdfinfo"),
                    },
                    "provenance": {key: route[key] for key in ("kind", "origin", "retrieved_at", "access_type")},
                    "checks": (
                        exc.checks
                        if isinstance(exc, DocumentValidationError)
                        else {
                            "magic_bytes": "not_checked",
                            "pdf_structure": "not_checked",
                            "opened": "failed",
                            "metadata_compatibility": "not_checked",
                        }
                    ),
                    "quarantined": True,
                    "reason": str(exc),
                }
            attempt["result"] = "incompatible"
            attempt["reason"] = str(exc)
            if http_details is not None:
                attempt["http"] = http_details
            if source_url is not None and staging.exists():
                staging.unlink()
            continue
        target = destination / "arquivos" / f"{work['work_id']}-{work['version_key']}.pdf"
        target.parent.mkdir(parents=True, exist_ok=True)
        digest = sha256_bytes(content)
        if target.exists() and sha256_bytes(target.read_bytes()) != digest:
            raise ValueError(f"Destino já contém arquivo divergente: {target}")
        if not target.exists():
            shutil.copyfile(source, target)
        if source_url is not None and staging.exists():
            staging.unlink()
        state["document"] = {
            "path": str(target),
            "sha256": digest,
            "bytes": len(content),
            "source_path": None if source_url is not None else str(source),
            "source_url": source_url,
            "transport": transport,
            "response_media_type": response_media_type,
            "http": http_details,
            "parser": {
                "name": "pdfinfo",
                "path": shutil.which("pdfinfo"),
            },
            "provenance": {key: route[key] for key in ("kind", "origin", "retrieved_at", "access_type")},
            "checks": checks,
            "quarantined": False,
        }
        metadata_state = checks["metadata_compatibility"]
        state["access_state"] = (
            "verified" if metadata_state == "passed" else "acquired_metadata_not_checked"
        )
        attempt["result"] = (
            "verified" if metadata_state == "passed" else "acquired_metadata_not_checked"
        )
        if http_details is not None:
            attempt["http"] = http_details
        return
    final_counts = {
        route["kind"]: sum(
            1 for previous in state["route_attempts"] if previous["kind"] == route["kind"]
        )
        for route in work["routes"]
    }
    state["access_state"] = (
        "attempts_exhausted"
        if work["routes"]
        and all(final_counts[route["kind"]] >= max_attempts for route in work["routes"])
        else "pending"
    )


def integrate_simulated_zotero(
    payload: dict[str, Any],
    work: dict[str, Any],
    state: dict[str, Any],
    library: dict[str, Any],
    library_path: Path,
    batch: dict[str, Any],
) -> None:
    destination = payload["policy"]["library"]
    write_authorized = payload["policy"]["zotero_write_authorized"] is True
    item, ambiguous = resolve_simulated_item(library, work, destination)
    zotero_state = state["zotero"]
    zotero_state["mode"] = "controlled_simulation"
    zotero_state["write_authorization"] = (
        "authorized" if write_authorized else "not_authorized"
    )
    if ambiguous:
        zotero_state.update(
            item_state="blocked_ambiguous",
            collection_state="not_checked",
            attachment_state="not_attempted",
            candidates=ambiguous,
            decision="researcher_resolution_required",
        )
        state["status"] = "blocked_ambiguous"
        return
    created = False
    if item is None:
        declared_item_key = work["identifiers"].get("item_key")
        if declared_item_key is not None:
            zotero_state.update(
                item_key=declared_item_key,
                item_state="not_found",
                metadata_state="not_checked",
                collection_state="not_checked",
                attachment_state="not_attempted",
                candidates=[],
            )
            state["status"] = "blocked_item_not_found"
            if write_authorized:
                save_json(library_path, library)
            return
        if not write_authorized:
            zotero_state.update(
                item_state="write_not_authorized",
                metadata_state="not_checked",
                collection_state="not_attempted",
                attachment_state="not_attempted",
                candidates=[],
            )
            state["status"] = "partial_zotero"
            return
        item = create_simulated_item(library, work, destination)
        created = True
        save_json(library_path, library)
    item_identifiers = item.get("identifiers", {})
    metadata_compatible = (
        isinstance(item.get("title"), str)
        and " ".join(item["title"].casefold().split())
        == " ".join(work["title"].casefold().split())
        and item_identifiers.get("doi") == work["identifiers"].get("doi")
        and item_identifiers.get("citekey") == work["identifiers"]["citekey"]
    )
    if not metadata_compatible:
        zotero_state.update(
            item_key=item.get("item_key"),
            item_state="reconciled_existing",
            metadata_state="incompatible",
            collection_state="not_checked",
            attachment_state="not_attempted",
            candidates=[item.get("item_key")],
        )
        state["status"] = "blocked_zotero_metadata"
        return
    collection = destination["collection_key"]
    collection_present = collection in item["collections"]
    document = state.get("document")
    attachments = item["attachments"]
    matches = [
        attachment
        for attachment in attachments
        if attachment.get("version_key") == work["version_key"]
    ]
    if not write_authorized:
        zotero_state.update(
            item_key=item["item_key"],
            item_state="reconciled_existing",
            metadata_state="verified",
            collection_state=("present" if collection_present else "missing_write_not_authorized"),
            candidates=[item["item_key"]],
        )
        state["identifiers"]["item_key"] = item["item_key"]
        if not isinstance(document, dict) or document.get("quarantined"):
            zotero_state["attachment_state"] = "pending_document"
            state["status"] = "quarantined" if isinstance(document, dict) else "pending_access"
            return
        if matches and any(
            attachment.get("sha256") != document["sha256"] for attachment in matches
        ):
            zotero_state["attachment_state"] = "blocked_version_conflict"
            state["status"] = "blocked_version_conflict"
            return
        zotero_state["attachment_state"] = (
            "reconciled_existing" if matches else "write_not_authorized"
        )
        zotero_state["read_verification"] = {
            "item": "verified",
            "metadata": "verified",
            "collection": "verified" if collection_present else "missing",
            "attachment": "verified" if matches else "missing",
        }
        state["status"] = (
            "complete" if collection_present and matches else "partial_zotero"
        )
        return
    if collection not in item["collections"]:
        item["collections"].append(collection)
        collection_state = "added"
    else:
        collection_state = "present"
    zotero_state.update(
        item_key=item["item_key"],
        item_state="created" if created else "reconciled_existing",
        metadata_state="verified",
        collection_state=collection_state,
        candidates=[item["item_key"]],
    )
    state["identifiers"]["item_key"] = item["item_key"]

    simulation = payload["zotero"]["simulation"]
    failures = simulation.get("fail_after_item_creation_once", [])
    failure_key = f"after_item_creation:{work['work_id']}"
    if created and work["work_id"] in failures and failure_key not in batch["controlled_failures_triggered"]:
        batch["controlled_failures_triggered"].append(failure_key)
        zotero_state["attachment_state"] = "failed_after_item_creation"
        state["status"] = "partial_zotero"
        save_json(library_path, library)
        return

    if not isinstance(document, dict) or document.get("quarantined"):
        zotero_state["attachment_state"] = "pending_document"
        state["status"] = "quarantined" if isinstance(document, dict) else "pending_access"
        save_json(library_path, library)
        return
    if matches and any(attachment.get("sha256") != document["sha256"] for attachment in matches):
        zotero_state["attachment_state"] = "blocked_version_conflict"
        state["status"] = "blocked_version_conflict"
        save_json(library_path, library)
        return
    if not matches:
        attachments.append(
            {
                "version_key": work["version_key"],
                "sha256": document["sha256"],
                "path": document["path"],
            }
        )
        zotero_state["attachment_state"] = "attached"
    else:
        zotero_state["attachment_state"] = "reconciled_existing"
    save_json(library_path, library)
    persisted = load_simulated_library(library_path)
    verified_items = [
        candidate
        for candidate in persisted["items"]
        if candidate.get("item_key") == item["item_key"]
    ]
    verified_item = verified_items[0] if len(verified_items) == 1 else None
    verified_metadata = bool(
        verified_item
        and verified_item.get("title") == work["title"]
        and verified_item.get("identifiers", {}).get("doi")
        == work["identifiers"].get("doi")
        and verified_item.get("identifiers", {}).get("citekey")
        == work["identifiers"]["citekey"]
    )
    verified_attachment = bool(
        verified_item
        and any(
            attachment.get("version_key") == work["version_key"]
            and attachment.get("sha256") == document["sha256"]
            for attachment in verified_item.get("attachments", [])
        )
    )
    zotero_state["post_write_verification"] = {
        "item": "verified" if verified_item else "failed",
        "metadata": "verified" if verified_metadata else "failed",
        "attachment": "verified" if verified_attachment else "failed",
    }
    state["status"] = (
        "complete"
        if verified_item and verified_metadata and verified_attachment
        else "partial_zotero_verification"
    )


def host_next_action(operation: str, reason: str) -> dict[str, str]:
    return {"operation": operation, "reason": reason, "execution_by": "host"}


def integrate_host_receipts(
    payload: dict[str, Any],
    work: dict[str, Any],
    state: dict[str, Any],
    receipts: list[dict[str, Any]],
) -> None:
    destination = payload["policy"]["library"]
    write_authorized = payload["policy"]["zotero_write_authorized"] is True
    document = state.get("document")
    zotero_state = {
        "mode": "host_observed_receipts",
        "item_key": work["identifiers"].get("item_key"),
        "item_state": "pending",
        "metadata_state": "not_checked",
        "collection_state": "not_checked",
        "attachment_state": "pending",
        "write_authorization": "authorized" if write_authorized else "not_authorized",
        "candidates": [],
        "receipt_ids": [receipt["receipt_id"] for receipt in receipts],
        "execution_boundary": {
            "calls_conducted_by": "host",
            "python_helper": "record_and_reconcile_only",
            "remote_authenticity": "not_authenticated_by_helper",
            "receipt_validation": "schema_scope_sequence_and_result_hash_only",
        },
    }
    state["zotero"] = zotero_state
    successful = [receipt for receipt in receipts if receipt["status"] == "succeeded"]
    failures = [receipt for receipt in receipts if receipt["status"] == "failed"]
    zotero_state["failed_operations"] = [
        {
            "receipt_id": receipt["receipt_id"],
            "operation": receipt["operation"],
            "error": receipt["error"],
        }
        for receipt in failures
    ]
    search_receipts = [
        receipt for receipt in successful if receipt["operation"] == "search_candidates"
    ]
    if not search_receipts:
        zotero_state["next_action"] = host_next_action(
            "search_candidates", "buscar por identificadores na biblioteca autorizada"
        )
        state["status"] = "partial_zotero"
        return
    candidates = search_receipts[-1]["result"]["candidates"]
    candidate_keys = [candidate["item_key"] for candidate in candidates]
    zotero_state["candidates"] = candidate_keys
    selected_item_key: str | None = candidate_keys[0] if len(candidate_keys) == 1 else None
    if len(candidate_keys) > 1:
        resolutions = [
            receipt for receipt in successful if receipt["operation"] == "resolve_ambiguity"
        ]
        valid_resolutions = [
            receipt
            for receipt in resolutions
            if receipt["result"]["candidate_item_keys"] == candidate_keys
        ]
        if not valid_resolutions:
            zotero_state.update(
                item_state="blocked_ambiguous",
                collection_state="not_checked",
                attachment_state="not_attempted",
                decision="researcher_resolution_required",
                next_action=host_next_action(
                    "resolve_ambiguity", "registrar uma decisão real entre os candidatos observados"
                ),
            )
            state["status"] = "blocked_ambiguous"
            return
        resolution = valid_resolutions[-1]
        selected_item_key = resolution["result"]["selected_item_key"]
        zotero_state["decision_reference"] = resolution["result"]["decision_reference"]
    declared_item_key = work["identifiers"].get("item_key")
    if (
        declared_item_key is not None
        and selected_item_key is not None
        and selected_item_key != declared_item_key
    ):
        zotero_state.update(
            item_state="blocked_declared_item_mismatch",
            collection_state="not_checked",
            attachment_state="not_attempted",
        )
        state["status"] = "blocked_item_not_found"
        return
    create_receipts = [
        receipt for receipt in successful if receipt["operation"] == "create_item"
    ]
    created = bool(create_receipts)
    if selected_item_key is None:
        if work["identifiers"].get("item_key") is not None:
            zotero_state.update(
                item_state="not_found",
                collection_state="not_checked",
                attachment_state="not_attempted",
                next_action=host_next_action(
                    "search_candidates", "reconsultar o item_key explícito; não criar substituto"
                ),
            )
            state["status"] = "blocked_item_not_found"
            return
        if not created:
            if not write_authorized:
                zotero_state.update(
                    item_state="write_not_authorized",
                    collection_state="not_attempted",
                    attachment_state="not_attempted",
                )
                state["status"] = "partial_zotero"
                return
            zotero_state["next_action"] = host_next_action(
                "create_item", "nenhum candidato foi observado e a escrita está autorizada"
            )
            state["status"] = "partial_zotero"
            return
        selected_item_key = create_receipts[-1]["result"]["item_key"]
    elif created and create_receipts[-1]["result"]["item_key"] != selected_item_key:
        zotero_state.update(item_state="blocked_unexpected_creation", attachment_state="not_attempted")
        state["status"] = "blocked_zotero_sequence"
        return
    zotero_state["item_key"] = selected_item_key
    state["identifiers"]["item_key"] = selected_item_key
    reconsulted_items = [
        receipt
        for receipt in successful
        if receipt["operation"] == "reconsult_item"
        and receipt["result"]["item_key"] == selected_item_key
    ]
    if not reconsulted_items:
        zotero_state.update(
            item_state="created_unverified" if created else "reconciled_unverified",
            collection_state="not_checked",
            next_action=host_next_action(
                "reconsult_item", "reconsultar item, metadados e coleção depois da seleção ou criação"
            ),
        )
        state["status"] = "partial_zotero"
        return
    observed_item = reconsulted_items[-1]["result"]
    if not observed_item["found"]:
        zotero_state.update(
            item_state="not_found_after_write",
            collection_state="not_checked",
            attachment_state="not_attempted",
        )
        state["status"] = "partial_zotero_verification"
        return
    metadata_compatible = (
        " ".join(observed_item["title"].casefold().split())
        == " ".join(work["title"].casefold().split())
        and observed_item.get("doi") == work["identifiers"].get("doi")
        and observed_item.get("citekey") == work["identifiers"]["citekey"]
    )
    collection_present = destination["collection_key"] in observed_item["collection_keys"]
    zotero_state.update(
        item_state="created_and_reconsulted" if created else "reconciled_existing",
        metadata_state="verified" if metadata_compatible else "incompatible",
        collection_state=(
            "present"
            if collection_present
            else ("missing" if write_authorized else "missing_write_not_authorized")
        ),
    )
    if not metadata_compatible:
        zotero_state["attachment_state"] = "not_attempted"
        state["status"] = "blocked_zotero_metadata"
        return
    if not collection_present:
        zotero_state["attachment_state"] = "not_attempted"
        state["status"] = (
            "blocked_zotero_collection" if write_authorized else "partial_zotero"
        )
        return
    if not isinstance(document, dict) or document.get("quarantined"):
        zotero_state["attachment_state"] = "pending_document"
        state["status"] = "quarantined" if isinstance(document, dict) else "pending_access"
        return
    indexed_receipts = list(enumerate(receipts))
    attachment_observations = [
        (index, receipt)
        for index, receipt in indexed_receipts
        if receipt["status"] == "succeeded"
        and receipt["operation"] == "reconsult_attachment"
        and receipt["result"]["item_key"] == selected_item_key
        and receipt["result"]["version_key"] == work["version_key"]
    ]
    conflicting_attachments = [
        receipt["result"]
        for _, receipt in attachment_observations
        if receipt["result"]["present"] is True
        and receipt["result"]["sha256"] != document["sha256"]
    ]
    if conflicting_attachments:
        zotero_state.update(
            attachment_state="conflicting_hash_same_version",
            conflicting_attachment_keys=[
                attachment["attachment_key"] for attachment in conflicting_attachments
            ],
        )
        state["status"] = "blocked_zotero_attachment_conflict"
        return
    exact_observations = [
        (index, receipt)
        for index, receipt in attachment_observations
        if receipt["result"]["sha256"] == document["sha256"]
    ]
    if not exact_observations:
        zotero_state.update(
            attachment_state="not_checked",
            next_action=host_next_action(
                "reconsult_attachment",
                "consultar anexos existentes para a versão e o hash antes de qualquer escrita",
            ),
        )
        state["status"] = "partial_zotero"
        return
    observation_index, observed_attachment_receipt = exact_observations[-1]
    observed_attachment = observed_attachment_receipt["result"]
    if observed_attachment["present"] is True:
        matching_writes = [
            receipt
            for index, receipt in indexed_receipts
            if index < observation_index
            and receipt["status"] == "succeeded"
            and receipt["operation"] == "attach_document"
            and receipt["result"]["item_key"] == selected_item_key
            and receipt["result"]["attachment_key"] == observed_attachment["attachment_key"]
            and receipt["result"]["version_key"] == work["version_key"]
            and receipt["result"]["sha256"] == document["sha256"]
        ]
        zotero_state["attachment_state"] = (
            "verified" if matching_writes else "reconciled_existing"
        )
        zotero_state["attachment_key"] = observed_attachment["attachment_key"]
        zotero_state["post_write_verification"] = {
            "item": "verified",
            "metadata": "verified",
            "attachment": "verified",
        }
        state["status"] = "complete"
        return
    attachments_after_observation = [
        receipt
        for index, receipt in indexed_receipts
        if index > observation_index
        and receipt["status"] == "succeeded"
        and receipt["operation"] == "attach_document"
        and receipt["result"]["item_key"] == selected_item_key
        and receipt["result"]["version_key"] == work["version_key"]
        and receipt["result"]["sha256"] == document["sha256"]
    ]
    if attachments_after_observation:
        attached = attachments_after_observation[-1]["result"]
        zotero_state.update(
            attachment_state="attached_unverified",
            attachment_key=attached["attachment_key"],
            next_action=host_next_action(
                "reconsult_attachment", "reconsultar filhos ou anexos depois da escrita"
            ),
        )
        state["status"] = "partial_zotero_verification"
        return
    failed_writes_after_observation = any(
        index > observation_index
        and receipt["status"] == "failed"
        and receipt["operation"] == "attach_document"
        for index, receipt in indexed_receipts
    )
    if failed_writes_after_observation:
        zotero_state.update(
            attachment_state="write_outcome_unknown",
            next_action=host_next_action(
                "reconsult_attachment",
                "reconsultar anexos após a falha antes de decidir por nova escrita",
            ),
        )
        state["status"] = "partial_zotero_verification"
        return
    if not write_authorized:
        zotero_state["attachment_state"] = "absent_write_not_authorized"
        state["status"] = "partial_zotero"
        return
    zotero_state.update(
        attachment_state="absent",
        next_action=host_next_action(
            "attach_document", "anexar somente após a ausência observada para versão e hash"
        ),
    )
    state["status"] = "partial_zotero"


def write_export(path: Path, works: list[dict[str, Any]]) -> str:
    text = "\n\n".join(bibtex_entry(work) for work in works) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or path.read_text(encoding="utf-8") != text:
        path.write_text(text, encoding="utf-8")
    return sha256_bytes(text.encode("utf-8"))


def payload_fingerprint(payload: dict[str, Any]) -> str:
    fingerprint_payload = payload
    if payload["zotero"]["mode"] == "host_observed_receipts":
        fingerprint_payload = dict(payload)
        fingerprint_payload["zotero"] = dict(payload["zotero"])
        fingerprint_payload["zotero"].pop("receipts", None)
    return sha256_bytes(
        json.dumps(
            fingerprint_payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    )


def emit(study_id: str, record: dict[str, Any], batch: dict[str, Any]) -> None:
    print(
        json.dumps(
            {
                "study_id": study_id,
                "batch_id": batch["batch_id"],
                "version": record["version"],
                "batch": batch,
                "notice": NOTICE,
            },
            ensure_ascii=False,
        )
    )


def command_run(args: argparse.Namespace) -> None:
    directory, record = load_record(Path(args.workspace).resolve(), args.study)
    payload = validate_payload(read_json_object(Path(args.input), "Lote de aquisição"), directory)
    fingerprint = payload_fingerprint(payload)
    batches = record.setdefault("acquisition_batches", [])
    if not isinstance(batches, list):
        raise ValueError("Lista de lotes de aquisição inválida")
    matches = [batch for batch in batches if batch.get("batch_id") == payload["batch_id"]]
    if len(matches) > 1:
        raise ValueError("Registro contém lote de aquisição duplicado")
    if matches:
        batch = matches[0]
        if batch.get("input_fingerprint") != fingerprint:
            raise ValueError("A retomada não admite alterar o conteúdo do lote existente")
        if payload["zotero"]["mode"] == "host_observed_receipts":
            recorded_receipts = batch.get("host_receipts", [])
            submitted_receipts = payload["zotero"]["receipts"]
            if (
                not isinstance(recorded_receipts, list)
                or len(submitted_receipts) < len(recorded_receipts)
                or submitted_receipts[: len(recorded_receipts)] != recorded_receipts
            ):
                raise ValueError(
                    "A retomada exige conservar os recibos anteriores e apenas acrescentar observações"
                )
            batch["host_receipts"] = submitted_receipts
        batch["run_count"] += 1
        batch["resumed_at"] = now()
    else:
        batch = {
            "schema_version": 1,
            "batch_id": payload["batch_id"],
            "case": payload["case"],
            "input_fingerprint": fingerprint,
            "created_at": now(),
            "resumed_at": None,
            "run_count": 1,
            "policy": payload["policy"],
            "zotero_contract": {
                "mode": payload["zotero"]["mode"],
                "availability_state": (
                    "controlled_simulation"
                    if payload["zotero"]["mode"] == "controlled_simulation"
                    else (
                        "observed_on_host"
                        if payload["zotero"]["mode"] == "host_observed_receipts"
                        else "not_exposed"
                    )
                ),
                "installation_inference": "none",
                "capability_observation": payload["zotero"]["capability_observation"],
                "execution_boundary": {
                    "python_helper": (
                        "record_and_reconcile_only"
                        if payload["zotero"]["mode"] == "host_observed_receipts"
                        else (
                            "controlled_simulation"
                            if payload["zotero"]["mode"] == "controlled_simulation"
                            else "not_executed"
                        )
                    ),
                    "receipt_authenticity": (
                        "not_authenticated_by_helper"
                        if payload["zotero"]["mode"] == "host_observed_receipts"
                        else "not_applicable"
                    ),
                },
            },
            "host_receipts": (
                payload["zotero"]["receipts"]
                if payload["zotero"]["mode"] == "host_observed_receipts"
                else []
            ),
            "controlled_failures_triggered": [],
            "attempt_history": [],
            "works": [initial_work_state(work) for work in payload["works"]],
            "export": {},
        }
        version_inventory: dict[str, list[str]] = {}
        for work in payload["works"]:
            version_inventory.setdefault(work["study_key"], []).append(work["version_key"])
        batch["version_inventory"] = version_inventory
        batches.append(batch)

    destination = safe_relative_path(directory, payload["policy"]["destination"], "policy.destination")
    state_by_id = {state["work_id"]: state for state in batch["works"]}
    library: dict[str, Any] | None = None
    library_path: Path | None = None
    if payload["zotero"]["mode"] == "controlled_simulation":
        library_path = Path(payload["zotero"]["simulation"]["library_path"])
        library = load_simulated_library(library_path)
    for work in payload["works"]:
        state = state_by_id[work["work_id"]]
        acquire_document(
            work,
            state,
            destination,
            payload["policy"]["max_attempts_per_route"],
            payload["policy"].get("direct_http"),
        )
        if library is not None and library_path is not None:
            integrate_simulated_zotero(payload, work, state, library, library_path, batch)
        elif payload["zotero"]["mode"] == "host_observed_receipts":
            integrate_host_receipts(
                payload,
                work,
                state,
                [
                    receipt
                    for receipt in payload["zotero"]["receipts"]
                    if receipt["work_id"] == work["work_id"]
                ],
            )
        else:
            state["zotero"].update(
                mode="not_executed",
                item_state="not_executed",
                collection_state="not_executed",
                attachment_state="not_executed",
            )
            state["status"] = (
                "partial_zotero_unavailable"
                if isinstance(state.get("document"), dict) and not state["document"].get("quarantined")
                else "pending_access"
            )

    export_path = safe_relative_path(directory, payload["zotero"]["export"]["path"], "zotero.export.path")
    export_sha = write_export(export_path, payload["works"])
    batch["export"] = {
        "path": str(export_path),
        "sha256": export_sha,
        "entries": len(payload["works"]),
        "state": "verified",
    }
    for state in batch["works"]:
        state["export_state"] = "verified"
    batch["status"] = "complete" if all(
        state["status"] == "complete" for state in batch["works"]
    ) else "partial"
    batch["updated_at"] = now()
    batch["attempt_history"].append(
        {
            "run": batch["run_count"],
            "observed_at": batch["updated_at"],
            "status": batch["status"],
            "work_states": {
                state["work_id"]: state["status"] for state in batch["works"]
            },
        }
    )
    record["events"].append(
        event(
            "acquisition_batch",
            "Lote de aquisição autorizado processado pelo auxiliar.",
            actor="assistente",
            origin=payload["zotero"]["mode"],
            batch_id=batch["batch_id"],
        )
    )
    save_record(directory, record)
    emit(args.study, record, batch)


def command_show(args: argparse.Namespace) -> None:
    _, record = load_record(Path(args.workspace).resolve(), args.study)
    batches = record.get("acquisition_batches", [])
    if not isinstance(batches, list) or not batches:
        raise ValueError("O estudo não possui lote de aquisição registrado")
    if args.batch:
        matches = [batch for batch in batches if batch.get("batch_id") == args.batch]
        if not matches:
            raise ValueError(f"Lote de aquisição inexistente: {args.batch}")
        batch = matches[-1]
    else:
        batch = batches[-1]
    emit(args.study, record, batch)


def add_acquisition_commands(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    running = subparsers.add_parser("run")
    running.add_argument("--workspace", required=True)
    running.add_argument("--study", required=True)
    running.add_argument("--input", required=True)
    running.set_defaults(handler=command_run)

    showing = subparsers.add_parser("show")
    showing.add_argument("--workspace", required=True)
    showing.add_argument("--study", required=True)
    showing.add_argument("--batch")
    showing.set_defaults(handler=command_show)


def add_commands(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Adiciona o grupo ``acquisition`` a um parser hospedeiro."""

    acquisition = subparsers.add_parser(
        "acquisition", description="Processa aquisição bibliográfica autorizada e retomável."
    )
    add_acquisition_commands(
        acquisition.add_subparsers(dest="acquisition_command", required=True)
    )


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        description="Processa aquisição bibliográfica autorizada e retomável."
    )
    add_acquisition_commands(root.add_subparsers(dest="command", required=True))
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
