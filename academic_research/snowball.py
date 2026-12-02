"""Snowball acadêmico de exatamente uma camada sobre seleção multibase."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any, Optional, Sequence, Tuple

from academic_research.__main__ import load_record
from academic_research.federation import (
    SAFE_HEADER_NAMES,
    digest_bytes,
    digest_file,
    digest_json,
    get_path,
    http_snapshot,
    identifier,
    load_run,
    nonempty,
    normalize_doi,
    now,
    origin,
    run_path,
    timestamp,
    validate_url,
    write_exclusive,
)


SCHEMA_VERSION = 1
NOTICE = (
    "O auxiliar preserva listas, identidades e estados de uma camada; não certifica "
    "exaustividade, impacto, pertinência, autoria ou decisão humana."
)
ROUTE_KINDS = {"local_json", "http_json", "pending"}
COMPLETENESS = {"complete", "incomplete"}
PAGINATION_KINDS = {"none", "page", "offset", "cursor"}
DECISIONS = {"selected", "uncertain", "discarded"}
ROLES = {"conceptual", "methodological", "empirical", "counterpoint", "other"}
PRIORITIES = {"core", "counterpoint", "update", "complementary"}


def read_json(path: Path, field: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"JSON inválido em {field}: {path}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{field} deve conter objeto JSON")
    return value


def atomic_replace_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}-", dir=path.parent)
    temporary_path = Path(temporary)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_path, path)
    except Exception:
        temporary_path.unlink(missing_ok=True)
        raise


def write_bytes_exclusive(path: Path, body: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor: Optional[int] = None
    created = False
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        created = True
        with os.fdopen(descriptor, "wb") as stream:
            descriptor = None
            stream.write(body)
            stream.flush()
            os.fsync(stream.fileno())
    except Exception:
        if descriptor is not None:
            os.close(descriptor)
        if created:
            path.unlink(missing_ok=True)
        raise


def snowball_path(directory: Path, run_id: str, snowball_id: str) -> Path:
    identifier(snowball_id, "snowball_id")
    root = run_path(directory, run_id) / "snowballs"
    if root.is_symlink():
        raise ValueError("Pasta de snowballs não pode ser link simbólico")
    candidate = root / snowball_id
    if candidate.is_symlink() or candidate.resolve().parent != root.resolve():
        raise ValueError("Snowball fora da pasta da execução")
    return candidate


def load_ranking(
    directory: Path,
    run: dict[str, Any],
    ranking_id: str,
    expected_sha256: str,
) -> tuple[Path, dict[str, Any]]:
    identifier(ranking_id, "ranking_id")
    rankings = run_path(directory, run["run_id"]) / "rankings"
    if rankings.is_symlink():
        raise ValueError("Pasta de ordenações não pode ser link simbólico")
    path = rankings / f"{ranking_id}.json"
    if path.is_symlink() or not path.is_file() or path.resolve().parent != rankings.resolve():
        raise ValueError("Ordenação selecionada inexistente")
    if digest_file(path) != expected_sha256:
        raise ValueError("Ordenação selecionada diverge do hash informado")
    ranking = read_json(path, "ordenação selecionada")
    if (
        ranking.get("ranking_id") != ranking_id
        or ranking.get("run_id") != run["run_id"]
        or ranking.get("run_sha256") != run["artifact_sha256"]
    ):
        raise ValueError("Ordenação não corresponde à coleta multibase")
    selected = ranking.get("selected_works")
    if not isinstance(selected, list) or not selected:
        raise ValueError("Snowball exige ao menos uma obra efetivamente selecionada")
    works = {work["work_id"]: work for work in run["works"]}
    for item in selected:
        if not isinstance(item, dict) or item.get("selection_status") != "selected":
            raise ValueError("Semente deve vir de selected_works")
        work = works.get(item.get("work_id"))
        versions = item.get("selected_version_ids")
        if work is None or not isinstance(versions, list) or not versions:
            raise ValueError("Semente ou versão selecionada inválida")
        available = {version["version_id"] for version in work["versions"]}
        if not set(versions).issubset(available):
            raise ValueError("Versão da semente não pertence à obra selecionada")
    return path, ranking


def validate_mapping(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict) or not isinstance(value.get("items_path"), list):
        raise ValueError("Mapeamento da lista de referências inválido")
    fields = value.get("fields")
    if not isinstance(fields, dict) or "raw_text" not in fields:
        raise ValueError("Mapeamento exige o texto original da referência")
    for name, configuration in fields.items():
        if not isinstance(configuration, dict) or not isinstance(configuration.get("path"), list):
            raise ValueError(f"Mapeamento inválido para {name}")
    return value


def validate_route(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict) or value.get("kind") not in ROUTE_KINDS:
        raise ValueError("Rota de referências inválida")
    if value["kind"] == "pending":
        nonempty(value.get("reason"), "route.reason")
        nonempty(value.get("location"), "route.location")
        return value
    timestamp(value.get("observed_at"), "route.observed_at")
    nonempty(value.get("location"), "route.location")
    if value.get("completeness") not in COMPLETENESS:
        raise ValueError("Estado de completude da lista inválido")
    nonempty(value.get("limitation"), "route.limitation")
    validate_mapping(value.get("mapping"))
    if value["kind"] == "local_json":
        configured_path = Path(nonempty(value.get("path"), "route.path"))
        if not configured_path.is_absolute():
            raise ValueError(
                "Rota local exige caminho absoluto para permitir invocação independente"
            )
        nonempty(value.get("sha256"), "route.sha256")
        return value
    endpoint = nonempty(value.get("endpoint"), "route.endpoint")
    validate_url(endpoint, allow_http=True)
    allowed_origins = value.get("allowed_origins")
    if not isinstance(allowed_origins, list) or not allowed_origins:
        raise ValueError("Rota HTTP exige origens permitidas")
    allowed = {origin(nonempty(item, "allowed_origins")) for item in allowed_origins}
    if origin(endpoint) not in allowed:
        raise ValueError("Endpoint de referências fora das origens permitidas")
    nonempty(value.get("query_parameter"), "route.query_parameter")
    if value.get("seed_query_value") not in {"doi", "work_id", "version_id"}:
        raise ValueError("Identidade de consulta da semente inválida")
    if not isinstance(value.get("fixed_parameters"), dict):
        raise ValueError("Parâmetros HTTP fixos devem formar objeto")
    headers = value.setdefault("headers", {"Accept": "application/json"})
    if not isinstance(headers, dict) or any(
        str(name).lower() not in SAFE_HEADER_NAMES for name in headers
    ):
        raise ValueError("Cabeçalho HTTP de referências não autorizado")
    for name, lower, upper, default in (
        ("timeout_seconds", 1, 60, None),
        ("max_bytes", 1, 20_000_000, None),
        ("max_pages", 1, 20, None),
        ("max_redirects", 0, 10, 3),
    ):
        if default is not None and name not in value:
            value[name] = default
        number = value.get(name)
        if not isinstance(number, int) or isinstance(number, bool) or not lower <= number <= upper:
            raise ValueError(f"Limite HTTP inválido: {name}")
    pagination = value.setdefault("pagination", {"kind": "none"})
    if not isinstance(pagination, dict) or pagination.get("kind") not in PAGINATION_KINDS:
        raise ValueError("Paginação da lista de referências inválida")
    if pagination["kind"] == "none":
        if value["max_pages"] != 1:
            raise ValueError("Mais de uma página exige descritor de paginação")
    else:
        nonempty(pagination.get("parameter"), "pagination.parameter")
        if pagination["kind"] in {"page", "offset"}:
            start, step = pagination.get("start"), pagination.get("step")
            if not isinstance(start, int) or isinstance(start, bool) or start < 0:
                raise ValueError("Início da paginação inválido")
            if not isinstance(step, int) or isinstance(step, bool) or step < 1:
                raise ValueError("Passo da paginação inválido")
        else:
            nonempty(pagination.get("initial"), "pagination.initial")
            if not isinstance(pagination.get("next_path"), list):
                raise ValueError("Caminho do cursor seguinte inválido")
    return value


def seed_pairs(ranking: dict[str, Any]) -> set[Tuple[str, str]]:
    return {
        (item["work_id"], version_id)
        for item in ranking["selected_works"]
        for version_id in item["selected_version_ids"]
    }


def seed_snapshot(run: dict[str, Any], ranking: dict[str, Any], ranking_sha256: str) -> dict[str, Any]:
    works = {work["work_id"]: work for work in run["works"]}
    selected: list[dict[str, Any]] = []
    for item in ranking["selected_works"]:
        work = works[item["work_id"]]
        selected.append(
            {
                "work_id": item["work_id"],
                "selected_version_ids": list(item["selected_version_ids"]),
                "canonical_reference": work["canonical_reference"],
                "selection_origin": "initial_ranking",
                "source_reference_ids": [],
            }
        )
    return {
        "run_id": run["run_id"],
        "run_sha256": run["artifact_sha256"],
        "ranking_id": ranking["ranking_id"],
        "ranking_sha256": ranking_sha256,
        "selected_works": selected,
        "frozen_at": now(),
    }


def load_protocol(
    path: Path, directory: Path, run: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, Any]]:
    value = read_json(path, "protocolo de snowball")
    if value.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Versão de protocolo de snowball não suportada")
    identifier(value.get("snowball_id"), "snowball_id")
    nonempty(value.get("case"), "case")
    if value.get("run_id") != run["run_id"] or value.get("run_sha256") != run["artifact_sha256"]:
        raise ValueError("Protocolo não corresponde à coleta multibase")
    ranking_id = identifier(value.get("ranking_id"), "ranking_id")
    ranking_sha = nonempty(value.get("ranking_sha256"), "ranking_sha256")
    _, ranking = load_ranking(directory, run, ranking_id, ranking_sha)
    routes = value.get("routes")
    if not isinstance(routes, list):
        raise ValueError("Rotas das sementes devem formar lista")
    expected = seed_pairs(ranking)
    actual: set[Tuple[str, str]] = set()
    for item in routes:
        if not isinstance(item, dict):
            raise ValueError("Rota de semente inválida")
        pair = (
            nonempty(item.get("seed_work_id"), "seed_work_id"),
            nonempty(item.get("seed_version_id"), "seed_version_id"),
        )
        if pair in actual:
            raise ValueError("Rota de semente duplicada")
        actual.add(pair)
        validate_route(item.get("route"))
    if actual != expected:
        raise ValueError("As rotas devem corresponder exatamente às sementes congeladas")
    resolutions = value.setdefault("resolutions", [])
    if not isinstance(resolutions, list):
        raise ValueError("Resoluções explícitas devem formar lista")
    resolution_ids: set[str] = set()
    resolution_keys: set[Tuple[str, str, int]] = set()
    for resolution in resolutions:
        if not isinstance(resolution, dict):
            raise ValueError("Resolução explícita inválida")
        resolution_id = identifier(resolution.get("resolution_id"), "resolution_id")
        if resolution_id in resolution_ids:
            raise ValueError("Identificador de resolução duplicado")
        resolution_ids.add(resolution_id)
        reference = resolution.get("reference")
        if not isinstance(reference, dict):
            raise ValueError("Localização da referência a resolver ausente")
        position = reference.get("position_in_list")
        if not isinstance(position, int) or isinstance(position, bool) or position < 1:
            raise ValueError("Posição da referência a resolver inválida")
        resolution_key = (
            nonempty(reference.get("seed_work_id"), "resolution.seed_work_id"),
            nonempty(reference.get("seed_version_id"), "resolution.seed_version_id"),
            position,
        )
        if resolution_key[:2] not in expected:
            raise ValueError("Resolução deve apontar para uma semente congelada")
        if resolution_key in resolution_keys:
            raise ValueError("Referência recebeu mais de uma resolução")
        resolution_keys.add(resolution_key)
        if resolution.get("status") not in {"resolved", "ambiguous", "unresolved"}:
            raise ValueError("Estado de resolução explícita inválido")
        nonempty(resolution.get("reason"), "resolution.reason")
        if resolution["status"] == "resolved":
            identity = resolution.get("identity")
            target = resolution.get("target")
            evidence = resolution.get("evidence")
            if not isinstance(identity, dict) or not isinstance(target, dict) or not isinstance(evidence, dict):
                raise ValueError("Resolução concluída exige identidade, alvo e evidência")
            nonempty(identity.get("scheme"), "resolution.identity.scheme")
            nonempty(identity.get("value"), "resolution.identity.value")
            if target.get("kind") not in {"existing_work", "external_identity"}:
                raise ValueError("Alvo da resolução explícita inválido")
            if target["kind"] == "existing_work":
                nonempty(target.get("work_id"), "resolution.target.work_id")
                nonempty(target.get("version_id"), "resolution.target.version_id")
            else:
                nonempty(target.get("version_kind"), "resolution.target.version_kind")
                language = target.get("publication_language")
                if language is not None:
                    nonempty(language, "resolution.target.publication_language")
            evidence_path = Path(
                nonempty(evidence.get("path"), "resolution.evidence.path")
            )
            if not evidence_path.is_absolute():
                raise ValueError("Evidência de resolução exige caminho absoluto")
            nonempty(evidence.get("sha256"), "resolution.evidence.sha256")
            nonempty(evidence.get("locator"), "resolution.evidence.locator")
    return value, ranking


def field(item: dict[str, Any], mapping: dict[str, Any], name: str) -> Any:
    configuration = mapping["fields"].get(name)
    return get_path(item, configuration["path"]) if isinstance(configuration, dict) else None


def optional_text(value: Any) -> Optional[str]:
    return value.strip() if isinstance(value, str) and value.strip() else None


def optional_year(value: Any) -> Optional[int]:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None


def federation_work_id(identity_key: str) -> str:
    return "work-" + hashlib.sha256(identity_key.encode()).hexdigest()[:20]


def federation_version_id(identity_key: str, kind: str, language: Optional[str]) -> str:
    return "version-" + hashlib.sha256(
        f"{identity_key}\0{kind}\0{language or ''}".encode()
    ).hexdigest()[:20]


def known_works(run: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    by_doi: dict[str, dict[str, Any]] = {}
    by_id: dict[str, dict[str, Any]] = {}
    for work in run["works"]:
        by_id[work["work_id"]] = work
        doi = work["identity"].get("doi")
        if isinstance(doi, str):
            by_doi[doi] = work
    return by_doi, by_id


def normalize_reference(
    item: Any,
    *,
    position: int,
    seed_work_id: str,
    seed_version_id: str,
    route: dict[str, Any],
    raw_snapshot: dict[str, Any],
    run: dict[str, Any],
) -> dict[str, Any]:
    if not isinstance(item, dict):
        raise ValueError("Entrada de referência não é objeto")
    mapping = route["mapping"]
    raw_text = nonempty(field(item, mapping, "raw_text"), "reference.raw_text")
    doi = normalize_doi(field(item, mapping, "doi"))
    title = optional_text(field(item, mapping, "title"))
    language = optional_text(field(item, mapping, "publication_language"))
    year = optional_year(field(item, mapping, "publication_year"))
    version_kind = optional_text(field(item, mapping, "version_kind")) or "unspecified"
    publication_url = optional_text(field(item, mapping, "publication_url"))
    locator = optional_text(field(item, mapping, "locator")) or route["location"]
    seed = f"{seed_work_id}\0{seed_version_id}\0{position}\0{raw_text}"
    reference_id = "ref-" + hashlib.sha256(seed.encode()).hexdigest()[:20]
    by_doi, _ = known_works(run)
    if doi is None:
        identity_key = None
        work_id = None
        version_id = None
        resolution_status = "unresolved"
    else:
        identity_key = f"doi:{doi}"
        known = by_doi.get(doi)
        work_id = known["work_id"] if known is not None else federation_work_id(identity_key)
        version_id = federation_version_id(identity_key, version_kind, language)
        if known is not None:
            matching = [
                version["version_id"]
                for version in known["versions"]
                if version["version_kind"] == version_kind
                and version["publication_language"] == language
            ]
            if matching:
                version_id = matching[0]
                resolution_status = "resolved_existing_work_and_version"
            else:
                resolution_status = "resolved_existing_work_version_pending_confirmation"
        else:
            resolution_status = "resolved_external_doi_metadata_pending"
    return {
        "reference_id": reference_id,
        "seed_work_id": seed_work_id,
        "seed_version_id": seed_version_id,
        "position_in_list": position,
        "raw_text": raw_text,
        "locator": locator,
        "source_location": route["location"],
        "raw_snapshot": raw_snapshot,
        "resolution_status": resolution_status,
        "identity": {"kind": "doi" if doi else "unresolved", "doi": doi},
        "work_id": work_id,
        "version_id": version_id,
        "title": title,
        "publication_language": language,
        "publication_year": year,
        "version_kind": version_kind,
        "canonical_reference": {
            "doi": doi,
            "publication_urls": (
                [{"url": publication_url, "status": "reported_in_reference_pending_verification"}]
                if publication_url
                else []
            ),
            "verification_status": (
                "doi_observed_publication_url_pending_verification"
                if doi
                else "official_publication_or_repository_reference_pending"
            ),
        },
    }


def route_key(item: dict[str, Any]) -> str:
    return f"{item['seed_work_id']}::{item['seed_version_id']}"


def normalize_references(
    references: list[Any],
    *,
    item: dict[str, Any],
    route: dict[str, Any],
    raw_snapshot: dict[str, Any],
    run: dict[str, Any],
    position_offset: int = 0,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    normalized: list[dict[str, Any]] = []
    malformed: list[dict[str, Any]] = []
    for local_position, reference in enumerate(references, 1):
        position = position_offset + local_position
        try:
            normalized.append(
                normalize_reference(
                    reference,
                    position=position,
                    seed_work_id=item["seed_work_id"],
                    seed_version_id=item["seed_version_id"],
                    route=route,
                    raw_snapshot=raw_snapshot,
                    run=run,
                )
            )
        except ValueError as exc:
            malformed.append(
                {
                    "position_in_list": position,
                    "entry_sha256": digest_json(reference),
                    "error": str(exc),
                    "raw_snapshot": raw_snapshot,
                }
            )
    return normalized, malformed


def read_local_route(
    item: dict[str, Any],
    *,
    run: dict[str, Any],
    snowball_directory: Path,
    attempt_number: int,
) -> dict[str, Any]:
    route = item["route"]
    key = route_key(item)
    report = {
        "route_key": key,
        "seed_work_id": item["seed_work_id"],
        "seed_version_id": item["seed_version_id"],
        "route_fingerprint": digest_json(route),
        "collected_in_attempt": attempt_number,
        "source_location": route["location"],
    }
    if route["kind"] == "pending":
        return {
            **report,
            "status": "pending",
            "limitation": route["reason"],
            "references": [],
            "malformed_entries": [],
        }
    source = Path(route["path"])
    try:
        body = source.read_bytes()
        if digest_bytes(body) != route["sha256"]:
            raise ValueError("lista observada diverge do hash configurado")
        payload = json.loads(body.decode("utf-8"))
        references = get_path(payload, route["mapping"]["items_path"])
        if not isinstance(references, list):
            raise ValueError("items_path não aponta para lista de referências")
        raw_path = (
            snowball_directory
            / "raw"
            / item["seed_work_id"]
            / item["seed_version_id"]
            / f"attempt-{attempt_number:04d}.json"
        )
        if raw_path.parent.is_symlink():
            raise ValueError("Pasta de snapshot não pode ser link simbólico")
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        if raw_path.exists():
            raise ValueError("Snapshot da tentativa já existe")
        write_bytes_exclusive(raw_path, body)
        raw_receipt = {
            "relative_path": str(raw_path.relative_to(snowball_directory)),
            "sha256": digest_bytes(body),
            "bytes": len(body),
            "observed_source_path": str(source),
            "observed_at": route["observed_at"],
        }
        normalized, malformed = normalize_references(
            references,
            item=item,
            route=route,
            raw_snapshot=raw_receipt,
            run=run,
        )
        return {
            **report,
            "status": (
                "collected"
                if route["completeness"] == "complete" and not malformed
                else "incomplete"
            ),
            "completeness": route["completeness"],
            "limitation": route["limitation"],
            "raw_snapshot": raw_receipt,
            "reference_count": len(normalized),
            "references": normalized,
            "malformed_entries": malformed,
        }
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        return {
            **report,
            "status": "failed",
            "limitation": str(exc),
            "references": [],
            "malformed_entries": [],
        }


def seed_query_value(item: dict[str, Any], route: dict[str, Any], run: dict[str, Any]) -> str:
    kind = route["seed_query_value"]
    if kind == "work_id":
        return item["seed_work_id"]
    if kind == "version_id":
        return item["seed_version_id"]
    _, by_id = known_works(run)
    work = by_id[item["seed_work_id"]]
    doi = work["identity"].get("doi")
    if not isinstance(doi, str):
        raise ValueError("Rota exige DOI, mas a semente não possui DOI resolvido")
    return doi


def read_http_route(
    item: dict[str, Any],
    *,
    run: dict[str, Any],
    snowball_directory: Path,
    attempt_number: int,
) -> dict[str, Any]:
    route = item["route"]
    key = route_key(item)
    report = {
        "route_key": key,
        "seed_work_id": item["seed_work_id"],
        "seed_version_id": item["seed_version_id"],
        "route_fingerprint": digest_json(route),
        "collected_in_attempt": attempt_number,
        "source_location": route["location"],
    }
    normalized: list[dict[str, Any]] = []
    malformed: list[dict[str, Any]] = []
    pages: list[dict[str, Any]] = []
    completion = "not_started"
    try:
        query = {
            "query": seed_query_value(item, route, run),
            "parameters": {},
        }
        pagination = route["pagination"]
        cursor_value: Any = pagination.get("initial")
        numeric_value = pagination.get("start")
        seen_cursors: set[str] = set()
        for page_index in range(route["max_pages"]):
            page_parameters: dict[str, Any] = {}
            if pagination["kind"] in {"page", "offset"}:
                page_parameters[pagination["parameter"]] = numeric_value
            elif pagination["kind"] == "cursor":
                cursor = nonempty(cursor_value, "pagination.cursor")
                if cursor in seen_cursors:
                    raise ValueError("Ciclo de cursor detectado na lista de referências")
                seen_cursors.add(cursor)
                page_parameters[pagination["parameter"]] = cursor
            body, transport = http_snapshot(route, query, page_parameters)
            raw_path = (
                snowball_directory
                / "raw"
                / item["seed_work_id"]
                / item["seed_version_id"]
                / f"attempt-{attempt_number:04d}-page-{page_index + 1:04d}.json"
            )
            write_bytes_exclusive(raw_path, body)
            raw_receipt = {
                "relative_path": str(raw_path.relative_to(snowball_directory)),
                "sha256": digest_bytes(body),
                "bytes": len(body),
                "observed_source_path": None,
                "observed_at": now(),
            }
            page_record = {
                "page_index": page_index + 1,
                "pagination_parameters": page_parameters,
                "transport": transport,
                "raw_snapshot": raw_receipt,
                "reference_count": None,
            }
            pages.append(page_record)
            payload = json.loads(body.decode("utf-8"))
            references = get_path(payload, route["mapping"]["items_path"])
            if not isinstance(references, list):
                raise ValueError("items_path não aponta para lista de referências")
            page_normalized, page_malformed = normalize_references(
                references,
                item=item,
                route=route,
                raw_snapshot=raw_receipt,
                run=run,
                position_offset=len(normalized) + len(malformed),
            )
            normalized.extend(page_normalized)
            malformed.extend(page_malformed)
            page_record["reference_count"] = len(page_normalized)
            if not references:
                completion = "exhausted_empty_page"
                break
            if pagination["kind"] in {"page", "offset"}:
                numeric_value += pagination["step"]
            elif pagination["kind"] == "cursor":
                next_cursor = get_path(payload, pagination["next_path"])
                if not isinstance(next_cursor, str) or not next_cursor:
                    completion = "exhausted_no_next_cursor"
                    break
                cursor_value = next_cursor
            else:
                completion = "single_page_configured"
                break
        else:
            completion = "limit_reached"
        incomplete = (
            route["completeness"] == "incomplete"
            or completion == "limit_reached"
            or bool(malformed)
        )
        return {
            **report,
            "status": "incomplete" if incomplete else "collected",
            "completeness": route["completeness"],
            "limitation": route["limitation"],
            "pagination": {
                "kind": pagination["kind"],
                "max_pages": route["max_pages"],
                "pages_retrieved": len(pages),
                "completion": completion,
            },
            "pages": pages,
            "reference_count": len(normalized),
            "references": normalized,
            "malformed_entries": malformed,
        }
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        return {
            **report,
            "status": "incomplete" if normalized else "failed",
            "completeness": "incomplete",
            "limitation": str(exc),
            "pagination": {
                "kind": route["pagination"]["kind"],
                "max_pages": route["max_pages"],
                "pages_retrieved": len(pages),
                "completion": "failed",
            },
            "pages": pages,
            "reference_count": len(normalized),
            "references": normalized,
            "malformed_entries": malformed,
        }


def group_references(
    references: list[dict[str, Any]], seed_ids: set[str]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for reference in references:
        key = reference["work_id"] or f"unresolved:{reference['reference_id']}"
        grouped.setdefault(key, []).append(reference)
    groups: list[dict[str, Any]] = []
    candidates: list[dict[str, Any]] = []
    for key in sorted(grouped):
        members = grouped[key]
        work_id = members[0]["work_id"]
        reference_ids = [member["reference_id"] for member in members]
        seed_work_ids = sorted({member["seed_work_id"] for member in members})
        version_ids = sorted(
            {member["version_id"] for member in members if member["version_id"] is not None}
        )
        candidate_id = "candidate-" + hashlib.sha256(key.encode()).hexdigest()[:20]
        group = {
            "candidate_id": candidate_id,
            "work_id": work_id,
            "version_ids": version_ids,
            "version_id": version_ids[0] if len(version_ids) == 1 else None,
            "identity": members[0]["identity"],
            "titles_observed": sorted(
                {member["title"] for member in members if member["title"] is not None}
            ),
            "reference_ids": reference_ids,
            "seed_work_ids": seed_work_ids,
            "seed_reference_count": len(seed_work_ids),
            "external_impact": None,
            "canonical_reference": members[0]["canonical_reference"],
        }
        groups.append(group)
        if work_id not in seed_ids:
            candidates.append(group)
    return groups, candidates


def apply_resolutions(
    reports: list[dict[str, Any]],
    resolutions: list[dict[str, Any]],
    run: dict[str, Any],
) -> list[dict[str, Any]]:
    references = {
        (
            reference["seed_work_id"],
            reference["seed_version_id"],
            reference["position_in_list"],
        ): reference
        for report in reports
        for reference in report["references"]
    }
    _, works_by_id = known_works(run)
    outcomes: list[dict[str, Any]] = []
    for resolution in resolutions:
        reference_key = (
            resolution["reference"]["seed_work_id"],
            resolution["reference"]["seed_version_id"],
            resolution["reference"]["position_in_list"],
        )
        reference = references.get(reference_key)
        if reference is None:
            outcomes.append(
                {
                    "resolution_id": resolution["resolution_id"],
                    "status": "pending_reference_not_recovered",
                    "reference": resolution["reference"],
                    "reason": resolution["reason"],
                }
            )
            continue
        if resolution["status"] != "resolved":
            reference["resolution_status"] = f"explicit_{resolution['status']}"
            reference["resolution"] = {
                "resolution_id": resolution["resolution_id"],
                "reason": resolution["reason"],
            }
            outcomes.append(
                {
                    "resolution_id": resolution["resolution_id"],
                    "status": resolution["status"],
                    "reference_id": reference["reference_id"],
                    "reason": resolution["reason"],
                }
            )
            continue
        evidence = resolution["evidence"]
        evidence_path = Path(evidence["path"])
        if not evidence_path.is_file() or digest_file(evidence_path) != evidence["sha256"]:
            reference["resolution_status"] = "explicit_resolution_evidence_pending"
            outcomes.append(
                {
                    "resolution_id": resolution["resolution_id"],
                    "status": "pending_evidence",
                    "reference_id": reference["reference_id"],
                    "reason": resolution["reason"],
                }
            )
            continue
        identity = resolution["identity"]
        identity_key = f"identifier:{identity['scheme']}:{identity['value']}"
        target = resolution["target"]
        if target["kind"] == "existing_work":
            work = works_by_id.get(target["work_id"])
            if work is None or target["version_id"] not in {
                version["version_id"] for version in work["versions"]
            }:
                raise ValueError("Resolução aponta para obra ou versão conhecida inexistente")
            work_id = target["work_id"]
            version_id = target["version_id"]
            canonical_reference = work["canonical_reference"]
            status = "resolved_explicit_existing_work"
        else:
            work_id = federation_work_id(identity_key)
            version_kind = nonempty(
                target.get("version_kind"), "resolution.target.version_kind"
            )
            version_id = federation_version_id(
                identity_key,
                version_kind,
                target.get("publication_language"),
            )
            canonical_reference = reference["canonical_reference"]
            status = "resolved_explicit_external_identifier"
        reference["identity"] = {
            "kind": identity["scheme"],
            "doi": reference["identity"].get("doi"),
            "value": identity["value"],
        }
        reference["work_id"] = work_id
        reference["version_id"] = version_id
        reference["version_kind"] = target.get(
            "version_kind", reference["version_kind"]
        )
        reference["publication_language"] = target.get(
            "publication_language", reference["publication_language"]
        )
        reference["canonical_reference"] = {
            **canonical_reference,
            "other_identifiers": [
                {
                    "scheme": identity["scheme"],
                    "value": identity["value"],
                    "status": "observed_in_explicit_resolution",
                }
            ],
        }
        reference["resolution_status"] = status
        reference["resolution"] = {
            "resolution_id": resolution["resolution_id"],
            "reason": resolution["reason"],
            "evidence": {
                "path": str(evidence_path),
                "sha256": evidence["sha256"],
                "locator": evidence["locator"],
            },
        }
        outcomes.append(
            {
                "resolution_id": resolution["resolution_id"],
                "status": status,
                "reference_id": reference["reference_id"],
                "work_id": work_id,
                "version_id": version_id,
                "reason": resolution["reason"],
            }
        )
    return outcomes


def sign(value: dict[str, Any]) -> dict[str, Any]:
    signed = dict(value)
    signed["artifact_sha256"] = digest_json(value)
    return signed


def validate_raw_snapshot(snowball_directory: Path, receipt: dict[str, Any]) -> None:
    relative = Path(nonempty(receipt.get("relative_path"), "raw.relative_path"))
    path = snowball_directory / relative
    if (
        relative.is_absolute()
        or path.is_symlink()
        or not path.is_file()
        or snowball_directory.resolve() not in path.resolve().parents
    ):
        raise ValueError("Snapshot da lista de referências ausente ou fora do snowball")
    body = path.read_bytes()
    if digest_bytes(body) != receipt.get("sha256") or len(body) != receipt.get("bytes"):
        raise ValueError("Snapshot da lista de referências diverge do vínculo registrado")


def cleanup_attempt_outputs(
    snowball_directory: Path,
    reports: list[dict[str, Any]],
    attempt_number: int,
) -> None:
    """Remove somente snapshots criados pela tentativa que não pôde ser publicada."""

    receipts: list[dict[str, Any]] = []
    for report in reports:
        if report.get("collected_in_attempt") != attempt_number:
            continue
        if isinstance(report.get("raw_snapshot"), dict):
            receipts.append(report["raw_snapshot"])
        receipts.extend(
            page["raw_snapshot"]
            for page in report.get("pages", [])
            if isinstance(page, dict) and isinstance(page.get("raw_snapshot"), dict)
        )
    for receipt in receipts:
        relative = Path(str(receipt.get("relative_path", "")))
        path = snowball_directory / relative
        if (
            relative.is_absolute()
            or snowball_directory.resolve() not in path.resolve().parents
        ):
            continue
        if path.is_file() and digest_file(path) == receipt.get("sha256"):
            path.unlink()


def load_collection(
    directory: Path, run_id: str, snowball_id: str
) -> tuple[Path, dict[str, Any]]:
    _, run = load_run(directory, run_id)
    snowball_directory = snowball_path(directory, run_id, snowball_id)
    path = snowball_directory / "collection.json"
    if path.is_symlink() or not path.is_file():
        raise ValueError("Coleta de snowball inexistente")
    collection = read_json(path, "coleta de snowball")
    expected = collection.get("artifact_sha256")
    unsigned = dict(collection)
    unsigned.pop("artifact_sha256", None)
    if expected != digest_json(unsigned):
        raise ValueError("Coleta de snowball diverge de seu hash")
    if (
        collection.get("artifact_type") != "snowball_collection"
        or collection.get("layer_count") != 1
        or collection.get("run_id") != run_id
        or collection.get("run_sha256") != run["artifact_sha256"]
    ):
        raise ValueError("Coleta não corresponde à execução ou a uma camada")
    seeds_path = snowball_directory / "seeds.json"
    if (
        seeds_path.is_symlink()
        or not seeds_path.is_file()
        or digest_file(seeds_path) != collection.get("seed_snapshot_file_sha256")
    ):
        raise ValueError("Snapshot das sementes diverge da coleta")
    ranking_reference = collection["ranking"]
    _, ranking = load_ranking(
        directory,
        run,
        ranking_reference["ranking_id"],
        ranking_reference["sha256"],
    )
    seeds = read_json(seeds_path, "snapshot das sementes")
    if seeds != collection.get("seed_snapshot"):
        raise ValueError("Snapshot das sementes diverge do conteúdo incorporado")
    expected_seeds = seed_snapshot(run, ranking, ranking_reference["sha256"])
    expected_seeds["frozen_at"] = seeds.get("frozen_at")
    if seeds != expected_seeds:
        raise ValueError("Sementes ou versões não correspondem à ordenação vigente")
    for reference in collection["reference_occurrences"]:
        validate_raw_snapshot(snowball_directory, reference["raw_snapshot"])
        resolution = reference.get("resolution")
        if isinstance(resolution, dict) and isinstance(resolution.get("evidence"), dict):
            evidence = resolution["evidence"]
            evidence_path = Path(nonempty(evidence.get("path"), "resolution.evidence.path"))
            if not evidence_path.is_file() or digest_file(evidence_path) != evidence.get("sha256"):
                raise ValueError("Evidência de resolução diverge do vínculo registrado")
    for report in collection["route_reports"]:
        if isinstance(report.get("raw_snapshot"), dict):
            validate_raw_snapshot(snowball_directory, report["raw_snapshot"])
        for page in report.get("pages", []):
            if isinstance(page, dict) and isinstance(page.get("raw_snapshot"), dict):
                validate_raw_snapshot(snowball_directory, page["raw_snapshot"])
    return path, collection


def build_collection(
    *,
    study_id: str,
    run: dict[str, Any],
    protocol: dict[str, Any],
    ranking: dict[str, Any],
    seeds: dict[str, Any],
    reports: list[dict[str, Any]],
    resolution_outcomes: list[dict[str, Any]],
    attempt_number: int,
    previous_history: list[dict[str, Any]],
    seed_file_sha256: str,
    recovered_interrupted_path: Optional[str],
) -> dict[str, Any]:
    references = [reference for report in reports for reference in report["references"]]
    seed_ids = {item["work_id"] for item in seeds["selected_works"]}
    groups, candidates = group_references(references, seed_ids)
    failures = [
        report
        for report in reports
        if report["status"] == "failed"
        or report.get("pagination", {}).get("completion") == "failed"
    ]
    incomplete = [report for report in reports if report["status"] in {"incomplete", "pending"}]
    unresolved = [
        reference
        for reference in references
        if not reference["resolution_status"].startswith("resolved")
    ]
    malformed = [entry for report in reports for entry in report.get("malformed_entries", [])]
    if failures:
        status = "partial_failure"
    elif incomplete or unresolved:
        status = "complete_with_pending"
    else:
        status = "complete"
    history = [
        *previous_history,
        {
            "attempt_number": attempt_number,
            "protocol_sha256": digest_json(protocol),
            "recorded_at": now(),
            "changed_route_keys": [
                report["route_key"]
                for report in reports
                if report["collected_in_attempt"] == attempt_number
            ],
        },
    ]
    output = {
        "schema_version": SCHEMA_VERSION,
        "artifact_type": "snowball_collection",
        "snowball_id": protocol["snowball_id"],
        "study_id": study_id,
        "run_id": run["run_id"],
        "run_sha256": run["artifact_sha256"],
        "ranking": {
            "ranking_id": ranking["ranking_id"],
            "sha256": protocol["ranking_sha256"],
        },
        "seed_snapshot": seeds,
        "seed_snapshot_file_sha256": seed_file_sha256,
        "layer_count": 1,
        "expanded_seed_work_ids": sorted(seed_ids),
        "route_reports": reports,
        "reference_occurrences": references,
        "resolution_outcomes": resolution_outcomes,
        "edges": [
            {
                "seed_work_id": reference["seed_work_id"],
                "seed_version_id": reference["seed_version_id"],
                "reference_id": reference["reference_id"],
                "reference_work_id": reference["work_id"],
            }
            for reference in references
        ],
        "reference_groups": groups,
        "common_references": [group for group in groups if group["seed_reference_count"] > 1],
        "complement_candidates": candidates,
        "not_expanded_work_ids": sorted(
            {candidate["work_id"] for candidate in candidates if candidate["work_id"] is not None}
        ),
        "pending": {
            "failed_route_keys": [report["route_key"] for report in failures],
            "incomplete_route_keys": [report["route_key"] for report in incomplete],
            "unresolved_reference_ids": [reference["reference_id"] for reference in unresolved],
            "resolution_pending_ids": [
                outcome["resolution_id"]
                for outcome in resolution_outcomes
                if not outcome["status"].startswith("resolved")
            ],
            "malformed_entries": malformed,
        },
        "collection_status": status,
        "attempt_history": history,
        "latest_protocol_sha256": digest_json(protocol),
        "recovered_interrupted_path": recovered_interrupted_path,
        "recorded_at": now(),
        "notice": NOTICE,
    }
    return sign(output)


def command_collect(args: argparse.Namespace) -> None:
    directory, _ = load_record(Path(args.workspace).resolve(), args.study)
    _, run = load_run(directory, args.run)
    protocol, ranking = load_protocol(Path(args.protocol).resolve(), directory, run)
    snowball_directory = snowball_path(directory, args.run, protocol["snowball_id"])
    current_path = snowball_directory / "collection.json"
    recovered_interrupted_path: Optional[str] = None
    if snowball_directory.exists() and not current_path.is_file():
        interrupted_path = snowball_directory.with_name(
            f".{snowball_directory.name}.interrupted-{uuid.uuid4().hex}"
        )
        os.replace(snowball_directory, interrupted_path)
        recovered_interrupted_path = str(
            interrupted_path.relative_to(run_path(directory, args.run))
        )
    if current_path.is_file():
        _, current = load_collection(directory, args.run, protocol["snowball_id"])
        if (
            current["latest_protocol_sha256"] == digest_json(protocol)
            and current["collection_status"] != "partial_failure"
        ):
            print(json.dumps({"snowball": current, "resume": "existing_collection_reused"}, ensure_ascii=False))
            return
        seeds = current["seed_snapshot"]
        expected_seeds = seed_snapshot(run, ranking, protocol["ranking_sha256"])
        expected_seeds["frozen_at"] = seeds["frozen_at"]
        if expected_seeds != seeds:
            raise ValueError("Nova tentativa alteraria as sementes congeladas")
        previous_reports = {report["route_key"]: report for report in current["route_reports"]}
        previous_history = current["attempt_history"]
        recovered_interrupted_path = current.get("recovered_interrupted_path")
    else:
        snowball_directory.mkdir(parents=True, exist_ok=False)
        seeds = seed_snapshot(run, ranking, protocol["ranking_sha256"])
        write_exclusive(snowball_directory / "seeds.json", seeds)
        previous_reports = {}
        previous_history = []
    seed_file_sha = digest_file(snowball_directory / "seeds.json")
    attempts = snowball_directory / "attempts"
    if attempts.is_symlink():
        raise ValueError("Pasta de tentativas não pode ser link simbólico")
    attempts.mkdir(exist_ok=True)
    attempt_number = len(list(attempts.glob("*.json"))) + 1
    reports: list[dict[str, Any]] = []
    for item in protocol["routes"]:
        key = route_key(item)
        relevant_resolutions = [
            resolution
            for resolution in protocol["resolutions"]
            if resolution["reference"]["seed_work_id"] == item["seed_work_id"]
            and resolution["reference"]["seed_version_id"] == item["seed_version_id"]
        ]
        fingerprint = digest_json(
            {"route": item["route"], "resolutions": relevant_resolutions}
        )
        prior = previous_reports.get(key)
        if (
            prior is not None
            and prior["route_fingerprint"] == fingerprint
            and prior["status"] in {"collected", "incomplete", "pending"}
            and prior.get("pagination", {}).get("completion") != "failed"
        ):
            reports.append(prior)
        else:
            reader = read_http_route if item["route"]["kind"] == "http_json" else read_local_route
            report = reader(
                item,
                run=run,
                snowball_directory=snowball_directory,
                attempt_number=attempt_number,
            )
            report["route_fingerprint"] = fingerprint
            reports.append(report)
    attempt = {
        "attempt_number": attempt_number,
        "protocol": protocol,
        "protocol_sha256": digest_json(protocol),
        "route_results": [
            {
                "route_key": report["route_key"],
                "status": report["status"],
                "collected_in_attempt": report["collected_in_attempt"],
            }
            for report in reports
        ],
        "recorded_at": now(),
    }
    attempt_path = attempts / f"{attempt_number:06d}.json"
    attempt_written = False
    try:
        resolution_outcomes = apply_resolutions(
            reports, protocol["resolutions"], run
        )
        collection = build_collection(
            study_id=args.study,
            run=run,
            protocol=protocol,
            ranking=ranking,
            seeds=seeds,
            reports=reports,
            resolution_outcomes=resolution_outcomes,
            attempt_number=attempt_number,
            previous_history=previous_history,
            seed_file_sha256=seed_file_sha,
            recovered_interrupted_path=recovered_interrupted_path,
        )
        write_exclusive(attempt_path, attempt)
        attempt_written = True
        atomic_replace_json(current_path, collection)
    except Exception:
        if attempt_written:
            attempt_path.unlink(missing_ok=True)
        cleanup_attempt_outputs(snowball_directory, reports, attempt_number)
        raise
    print(json.dumps({"snowball": collection, "resume": "attempt_recorded"}, ensure_ascii=False))


def validate_selection(value: dict[str, Any], collection: dict[str, Any]) -> dict[str, Any]:
    if value.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Versão de seleção de complementos não suportada")
    identifier(value.get("selection_id"), "selection_id")
    if value.get("collection_sha256") != collection["artifact_sha256"]:
        raise ValueError("Seleção não corresponde ao snapshot da coleta")
    timestamp(value.get("assessed_at"), "assessed_at")
    assessment_origin = value.get("assessment_origin")
    if not isinstance(assessment_origin, dict):
        raise ValueError("Origem da avaliação ausente")
    nonempty(assessment_origin.get("kind"), "assessment_origin.kind")
    nonempty(assessment_origin.get("identifier"), "assessment_origin.identifier")
    if not isinstance(assessment_origin.get("synthetic"), bool):
        raise ValueError("Origem deve declarar se é sintética")
    context = value.get("question_argument_context")
    if not isinstance(context, dict):
        raise ValueError("Contexto de pergunta e argumento ausente")
    nonempty(context.get("question"), "context.question")
    nonempty(context.get("argument"), "context.argument")
    candidates = {
        candidate["candidate_id"]: candidate
        for candidate in collection["complement_candidates"]
    }
    items = value.get("items")
    if not isinstance(items, list):
        raise ValueError("Seleções de complementos inválidas")
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Seleção de complemento inválida")
        candidate_id = nonempty(item.get("candidate_id"), "candidate_id")
        if candidate_id in seen or candidate_id not in candidates:
            raise ValueError("Seleção aponta para candidato duplicado ou desconhecido")
        seen.add(candidate_id)
        if item.get("decision") not in DECISIONS or item.get("role") not in ROLES:
            raise ValueError("Decisão ou função do complemento inválida")
        priority = item.get("priority")
        if item["decision"] == "selected":
            if priority not in PRIORITIES:
                raise ValueError("Complemento selecionado exige prioridade acadêmica")
        elif priority is not None:
            raise ValueError("Complemento não selecionado não recebe prioridade")
        reason = nonempty(item.get("reason"), "reason")
        nonempty(item.get("frequency_not_determinative_note"), "frequency_not_determinative_note")
        evidence = item.get("evidence_reference_ids")
        if not isinstance(evidence, list) or not evidence or not set(evidence).issubset(candidates[candidate_id]["reference_ids"]):
            raise ValueError("Seleção não aponta para referências do candidato")
        versions = item.get("selected_version_ids")
        if not isinstance(versions, list):
            raise ValueError("Versões do complemento inválidas")
        if item["decision"] == "selected":
            candidate = candidates[candidate_id]
            if candidate["work_id"] is None or not versions:
                raise ValueError("Complemento sem identidade resolvida não pode ser selecionado")
            if not set(versions).issubset(candidate["version_ids"]):
                raise ValueError("Seleção aponta para versão desconhecida do complemento")
        elif versions:
            raise ValueError("Complemento não selecionado não escolhe versão")
        if len(reason) < 8:
            raise ValueError("Fundamento do complemento é insuficiente")
    if seen != set(candidates):
        raise ValueError("Seleção deve conservar todos os complementos candidatos")
    return value


def command_select(args: argparse.Namespace) -> None:
    directory, _ = load_record(Path(args.workspace).resolve(), args.study)
    _, collection = load_collection(directory, args.run, args.snowball)
    selection = validate_selection(read_json(Path(args.input), "seleção de complementos"), collection)
    snowball_directory = snowball_path(directory, args.run, args.snowball)
    versions_directory = snowball_directory / "manifests"
    if versions_directory.is_symlink():
        raise ValueError("Pasta de versões do manifesto não pode ser link simbólico")
    version_path = versions_directory / f"{selection['selection_id']}.json"
    canonical_path = snowball_directory / "manifest.json"
    if canonical_path.is_symlink() or version_path.is_symlink():
        raise ValueError("Manifesto canônico ou versionado não pode ser link simbólico")
    if version_path.is_file():
        existing = read_json(version_path, "versão do manifesto de snowball")
        unsigned_existing = dict(existing)
        existing_sha = unsigned_existing.pop("artifact_sha256", None)
        if existing_sha != digest_json(unsigned_existing):
            raise ValueError("Versão histórica do manifesto diverge de seu hash")
        if existing.get("collection", {}).get("sha256") != collection["artifact_sha256"]:
            raise ValueError("selection_id já pertence a outra versão da coleta")
        if existing.get("selection", {}).get("input_sha256") != digest_json(selection):
            raise ValueError("selection_id já pertence a outra avaliação")
        if canonical_path.is_file():
            current = read_json(canonical_path, "manifesto canônico de snowball")
            if current != existing:
                previous = existing.get("previous_manifest")
                if (
                    not isinstance(previous, dict)
                    or previous.get("sha256") != current.get("artifact_sha256")
                ):
                    raise ValueError(
                        "Versão histórica não pode substituir o manifesto canônico vigente"
                    )
        atomic_replace_json(canonical_path, existing)
        print(json.dumps(existing, ensure_ascii=False))
        return
    initial = collection["seed_snapshot"]["selected_works"]
    candidates = {
        candidate["candidate_id"]: candidate
        for candidate in collection["complement_candidates"]
    }
    complement_selected: list[dict[str, Any]] = []
    for decision in selection["items"]:
        if decision["decision"] != "selected":
            continue
        candidate = candidates[decision["candidate_id"]]
        complement_selected.append(
            {
                "work_id": candidate["work_id"],
                "selected_version_ids": decision["selected_version_ids"],
                "selection_origin": "snowball_complement",
                "canonical_reference": candidate["canonical_reference"],
                "source_reference_ids": decision["evidence_reference_ids"],
                "priority": decision["priority"],
                "selection_assessment": {
                    "role": decision["role"],
                    "reason": decision["reason"],
                    "evidence_reference_ids": decision["evidence_reference_ids"],
                    "frequency_not_determinative_note": decision[
                        "frequency_not_determinative_note"
                    ],
                    "question_argument_context": selection[
                        "question_argument_context"
                    ],
                },
            }
        )
    selected_works = [*initial, *complement_selected]
    pending_decisions = [
        item["candidate_id"]
        for item in selection["items"]
        if item["decision"] == "uncertain"
    ]
    previous_manifest: Optional[dict[str, Any]] = None
    if canonical_path.is_file():
        current_manifest = read_json(canonical_path, "manifesto anterior de snowball")
        unsigned_current = dict(current_manifest)
        current_sha = unsigned_current.pop("artifact_sha256", None)
        if current_sha != digest_json(unsigned_current):
            raise ValueError("Manifesto anterior diverge de seu hash")
        previous_selection_id = identifier(
            current_manifest.get("selection", {}).get("selection_id"),
            "manifest.selection_id",
        )
        previous_path = versions_directory / f"{previous_selection_id}.json"
        if previous_path.is_file():
            if read_json(previous_path, "manifesto histórico") != current_manifest:
                raise ValueError("Histórico de manifesto colide com a versão anterior")
        else:
            write_exclusive(previous_path, current_manifest)
        previous_manifest = {
            "relative_path": str(previous_path.relative_to(snowball_directory)),
            "sha256": current_manifest["artifact_sha256"],
            "selection_id": previous_selection_id,
        }
    output = {
        "schema_version": SCHEMA_VERSION,
        "artifact_type": "snowball_manifest",
        "study_id": args.study,
        "run_id": collection["run_id"],
        "run_sha256": collection["run_sha256"],
        "ranking": collection["ranking"],
        "snowball_id": collection["snowball_id"],
        "layer_count": 1,
        "collection": {
            "relative_path": "collection.json",
            "sha256": collection["artifact_sha256"],
            "status": collection["collection_status"],
        },
        "initial_selected_works": initial,
        "complement_selections": selection["items"],
        "selected_works": selected_works,
        "pending": {
            **collection["pending"],
            "uncertain_candidate_ids": pending_decisions,
        },
        "not_expanded_work_ids": collection["not_expanded_work_ids"],
        "selection": {
            "selection_id": selection["selection_id"],
            "assessed_at": selection["assessed_at"],
            "assessment_origin": selection["assessment_origin"],
            "question_argument_context": selection["question_argument_context"],
            "input_sha256": digest_json(selection),
        },
        "previous_manifest": previous_manifest,
        "snowball_status": (
            "completed_one_layer_with_pending"
            if collection["collection_status"] != "complete" or pending_decisions
            else "completed_one_layer"
        ),
        "recorded_at": now(),
        "notice": NOTICE,
    }
    manifest = sign(output)
    write_exclusive(version_path, manifest)
    atomic_replace_json(canonical_path, manifest)
    print(json.dumps(manifest, ensure_ascii=False))


def validate_manifest(
    path: Path,
    *,
    directory: Path,
    expected_study_id: str,
    expected_run_id: str,
    expected_run_sha256: str,
) -> dict[str, Any]:
    snowballs = run_path(directory, expected_run_id) / "snowballs"
    resolved = path.resolve()
    if path.is_symlink() or not path.is_file() or snowballs.resolve() not in resolved.parents:
        raise ValueError("Manifesto de snowball deve pertencer à mesma execução")
    manifest = read_json(path, "manifesto de snowball")
    expected = manifest.get("artifact_sha256")
    unsigned = dict(manifest)
    unsigned.pop("artifact_sha256", None)
    if expected != digest_json(unsigned):
        raise ValueError("Manifesto de snowball diverge de seu hash")
    if (
        manifest.get("artifact_type") != "snowball_manifest"
        or manifest.get("study_id") != expected_study_id
        or manifest.get("run_id") != expected_run_id
        or manifest.get("run_sha256") != expected_run_sha256
        or manifest.get("layer_count") != 1
    ):
        raise ValueError("Manifesto não corresponde ao estudo, coleta ou camada")
    snowball_id = identifier(manifest.get("snowball_id"), "snowball_id")
    expected_path = snowball_path(directory, expected_run_id, snowball_id) / "manifest.json"
    if resolved != expected_path.resolve():
        raise ValueError("Manifesto não ocupa o caminho canônico do snowball")
    collection_path, collection = load_collection(
        directory, expected_run_id, snowball_id
    )
    if (
        manifest.get("collection", {}).get("relative_path") != "collection.json"
        or manifest.get("collection", {}).get("sha256") != collection["artifact_sha256"]
        or manifest.get("collection", {}).get("status") != collection["collection_status"]
        or collection_path != expected_path.parent / "collection.json"
        or manifest.get("ranking") != collection["ranking"]
    ):
        raise ValueError("Manifesto diverge da coleta de uma camada")
    initial = collection["seed_snapshot"]["selected_works"]
    if manifest.get("initial_selected_works") != initial:
        raise ValueError("Manifesto diverge das sementes e versões congeladas")
    selection_metadata = manifest.get("selection")
    if not isinstance(selection_metadata, dict):
        raise ValueError("Manifesto não contém metadados da seleção")
    validated_selection = validate_selection(
        {
            "schema_version": SCHEMA_VERSION,
            "selection_id": selection_metadata.get("selection_id"),
            "collection_sha256": collection["artifact_sha256"],
            "assessed_at": selection_metadata.get("assessed_at"),
            "assessment_origin": selection_metadata.get("assessment_origin"),
            "question_argument_context": selection_metadata.get(
                "question_argument_context"
            ),
            "items": manifest.get("complement_selections"),
        },
        collection,
    )
    if selection_metadata.get("input_sha256") != digest_json(validated_selection):
        raise ValueError("Manifesto diverge do documento de seleção")
    candidates = {
        candidate["candidate_id"]: candidate
        for candidate in collection["complement_candidates"]
    }
    expected_complements: list[dict[str, Any]] = []
    for decision in validated_selection["items"]:
        if decision["decision"] != "selected":
            continue
        candidate = candidates[decision["candidate_id"]]
        expected_complements.append(
            {
                "work_id": candidate["work_id"],
                "selected_version_ids": decision["selected_version_ids"],
                "selection_origin": "snowball_complement",
                "canonical_reference": candidate["canonical_reference"],
                "source_reference_ids": decision["evidence_reference_ids"],
                "priority": decision["priority"],
                "selection_assessment": {
                    "role": decision["role"],
                    "reason": decision["reason"],
                    "evidence_reference_ids": decision[
                        "evidence_reference_ids"
                    ],
                    "frequency_not_determinative_note": decision[
                        "frequency_not_determinative_note"
                    ],
                    "question_argument_context": validated_selection[
                        "question_argument_context"
                    ],
                },
            }
        )
    if manifest.get("selected_works") != [*initial, *expected_complements]:
        raise ValueError("Manifesto diverge das decisões, identidades ou versões")
    if manifest.get("not_expanded_work_ids") != collection["not_expanded_work_ids"]:
        raise ValueError("Manifesto diverge da fronteira de uma camada")
    previous_manifest = manifest.get("previous_manifest")
    if previous_manifest is not None:
        if not isinstance(previous_manifest, dict):
            raise ValueError("Vínculo com manifesto anterior inválido")
        relative_previous = Path(
            nonempty(previous_manifest.get("relative_path"), "previous_manifest.relative_path")
        )
        previous_selection_id = identifier(
            previous_manifest.get("selection_id"), "previous_manifest.selection_id"
        )
        previous_path = expected_path.parent / relative_previous
        if (
            relative_previous.is_absolute()
            or previous_path.is_symlink()
            or not previous_path.is_file()
            or expected_path.parent.resolve() not in previous_path.resolve().parents
            or previous_path.resolve()
            != (expected_path.parent / "manifests" / f"{previous_selection_id}.json").resolve()
        ):
            raise ValueError("Manifesto anterior diverge do vínculo histórico")
        previous_value = read_json(previous_path, "manifesto anterior")
        unsigned_previous = dict(previous_value)
        previous_sha = unsigned_previous.pop("artifact_sha256", None)
        if (
            previous_sha != previous_manifest.get("sha256")
            or previous_sha != digest_json(unsigned_previous)
        ):
            raise ValueError("Manifesto anterior diverge do vínculo histórico")
    if any(
        item["selection_origin"] == "snowball_complement"
        and item["work_id"] not in manifest["not_expanded_work_ids"]
        for item in manifest["selected_works"]
    ):
        raise ValueError("Complemento selecionado não conserva a fronteira sem recrawl")
    return manifest


def command_show(args: argparse.Namespace) -> None:
    directory, _ = load_record(Path(args.workspace).resolve(), args.study)
    _, collection = load_collection(directory, args.run, args.snowball)
    manifest_path = snowball_path(directory, args.run, args.snowball) / "manifest.json"
    manifest = None
    if manifest_path.is_file():
        manifest = validate_manifest(
            manifest_path,
            directory=directory,
            expected_study_id=args.study,
            expected_run_id=args.run,
            expected_run_sha256=collection["run_sha256"],
        )
    print(json.dumps({"snowball": collection, "manifest": manifest}, ensure_ascii=False))


def add_snowball_commands(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    collecting = subparsers.add_parser("collect")
    collecting.add_argument("--workspace", required=True)
    collecting.add_argument("--study", required=True)
    collecting.add_argument("--run", required=True)
    collecting.add_argument("--protocol", required=True)
    collecting.set_defaults(handler=command_collect)

    selecting = subparsers.add_parser("select")
    selecting.add_argument("--workspace", required=True)
    selecting.add_argument("--study", required=True)
    selecting.add_argument("--run", required=True)
    selecting.add_argument("--snowball", required=True)
    selecting.add_argument("--input", required=True)
    selecting.set_defaults(handler=command_select)

    showing = subparsers.add_parser("show")
    showing.add_argument("--workspace", required=True)
    showing.add_argument("--study", required=True)
    showing.add_argument("--run", required=True)
    showing.add_argument("--snowball", required=True)
    showing.set_defaults(handler=command_show)


def add_commands(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Adiciona o grupo ``snowball`` a um parser hospedeiro."""

    group = subparsers.add_parser(
        "snowball", description="Coleta referências de sementes em exatamente uma camada."
    )
    add_snowball_commands(group.add_subparsers(dest="snowball_command", required=True))


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        description="Coleta uma camada de referências e registra complementos."
    )
    add_snowball_commands(root.add_subparsers(dest="command", required=True))
    return root


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parser().parse_args(argv)
    try:
        args.handler(args)
    except (OSError, ValueError) as error:
        print(f"erro: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
    origin,
