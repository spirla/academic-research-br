"""Coleta multibase configurável e registro de ordenação acadêmica explícita.

O módulo executa somente rotas HTTP JSON descritas pelo protocolo. Resultados
obtidos por ferramentas do host podem ser importados como snapshots observados,
e resultados coletados no navegador do pesquisador entram como snapshot bruto
de rota ``browser``; o auxiliar não chama nem autentica essas ferramentas. Julgamento de pertinência,
qualidade e influência chega pelo comando ``rank`` e nunca é inferido por texto.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Sequence, Tuple

from academic_research.__main__ import load_record


SCHEMA_VERSION = 2
NOTICE = (
    "A coleta registra transporte, snapshots e identidades mecânicas; não certifica "
    "pertinência, qualidade, autoria, leitura integral ou independência científica."
)
ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9._-]{1,79}$")
SAFE_HEADER_NAMES = {"accept", "user-agent"}
CATALOG_PROVENANCE = {"official", "community", "unspecified"}
INSTALLATION_STATES = {"observed_available", "not_observed", "not_applicable"}
CONNECTION_STATES = {
    "tested_available",
    "tested_error",
    "not_tested",
    "prerequisite_pending",
}
ROUTE_KINDS = {"http_json", "observed_json", "browser", "pending"}
BROWSER_RESULT_FIELDS = {
    "query",
    "page",
    "position",
    "title",
    "url",
    "byline",
    "snippet",
    "cited_by",
    "full_text_link",
    "cluster_id",
    "collected_at",
}
BROWSER_COLLECTED = {"depth_reached", "results_exhausted"}
BROWSER_BLOCKED = {"blocked_captcha", "blocked_verification"}
BROWSER_COMPLETIONS = BROWSER_COLLECTED | BROWSER_BLOCKED | {"not_collected"}
BROWSER_MATCH_FIELDS = {"title", "first_author", "year"}
SCHOLAR_TAG_PREFIX = re.compile(r"^(?:\[[^\]]{1,20}\]\s*)+")
PAGINATION_KINDS = {"none", "page", "offset", "cursor"}
ORDER_DIMENSIONS = {
    "pertinence",
    "examined_contribution_quality",
    "contextual_influence",
}
ELIGIBILITY = {"eligible", "excluded", "uncertain"}
PRIORITIES = {"core", "counterpoint", "update", "complementary", "excluded"}
ACCESS = {"available", "inaccessible", "unknown", "not_sought", "failed"}
SELECTION_STATES = {"selected", "candidate_only", "excluded"}
CONSENSUS_REPRESENTATIONS = {"original_record", "translation"}
CONSENSUS_MATERIALS = {"metadata", "abstract", "snippet", "full_text"}
CONSENSUS_VERSION_KINDS = {
    "published",
    "publishedVersion",
    "accepted",
    "acceptedManuscript",
    "preprint",
    "derived",
    "unspecified",
}


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def nonempty(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Campo obrigatório inválido: {field}")
    return value.strip()


def identifier(value: Any, field: str) -> str:
    text = nonempty(value, field)
    if ID_PATTERN.fullmatch(text) is None:
        raise ValueError(f"Identificador inválido: {field}")
    return text


def timestamp(value: Any, field: str) -> str:
    text = nonempty(value, field)
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Data inválida: {field}") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"Data sem fuso horário: {field}")
    return text


def read_json(path: Path, field: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"JSON inválido em {field}: {path}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{field} deve conter um objeto JSON")
    return value


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def digest_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def digest_json(value: Any) -> str:
    return digest_bytes(canonical_bytes(value))


def digest_file(path: Path) -> str:
    return digest_bytes(path.read_bytes())


def write_json(path: Path, value: Any) -> None:
    serialized = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    path.write_text(serialized, encoding="utf-8")


def write_exclusive(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor: Optional[int] = None
    created = False
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        created = True
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            descriptor = None
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
    except Exception:
        if descriptor is not None:
            os.close(descriptor)
        if created:
            path.unlink(missing_ok=True)
        raise


def validate_string_list(value: Any, field: str, *, allow_empty: bool = False) -> list[str]:
    if not isinstance(value, list) or (not value and not allow_empty):
        raise ValueError(f"Lista inválida: {field}")
    return [nonempty(item, field) for item in value]


def validate_catalog(value: Any, source_id: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"Fonte {source_id}: catálogo documental ausente")
    if value.get("provenance") not in CATALOG_PROVENANCE:
        raise ValueError(f"Fonte {source_id}: proveniência de catálogo inválida")
    if value.get("installation_status") not in INSTALLATION_STATES:
        raise ValueError(f"Fonte {source_id}: estado de instalação inválido")
    if value.get("connection_status") not in CONNECTION_STATES:
        raise ValueError(f"Fonte {source_id}: estado de conexão inválido")
    timestamp(value.get("observed_at"), f"sources.{source_id}.catalog.observed_at")
    documentation_url = value.get("documentation_url")
    if documentation_url is not None:
        validate_url(nonempty(documentation_url, "documentation_url"), allow_http=True)
    validate_string_list(value.get("prerequisites"), "prerequisites", allow_empty=True)
    nonempty(value.get("license_note"), "license_note")
    return value


def validate_url(value: str, *, allow_http: bool = False) -> urllib.parse.ParseResult:
    parsed = urllib.parse.urlparse(value)
    schemes = {"https"}
    if allow_http:
        schemes.add("http")
    if parsed.scheme not in schemes or not parsed.netloc:
        raise ValueError(f"URL HTTP inválida: {value}")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("URL não pode conter credencial")
    return parsed


def origin(value: str) -> str:
    parsed = validate_url(value, allow_http=True)
    return f"{parsed.scheme}://{parsed.netloc}"


def validate_mapping(value: Any, source_id: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"Fonte {source_id}: mapeamento ausente")
    items_path = value.get("items_path")
    if not isinstance(items_path, list):
        raise ValueError(f"Fonte {source_id}: items_path inválido")
    fields = value.get("fields")
    required = {"remote_id", "title"}
    if not isinstance(fields, dict) or not required.issubset(fields):
        raise ValueError(f"Fonte {source_id}: campos remote_id e title são obrigatórios")
    for name, configuration in fields.items():
        if not isinstance(configuration, dict) or not isinstance(configuration.get("path"), list):
            raise ValueError(f"Fonte {source_id}: mapeamento inválido para {name}")
        each_path = configuration.get("each_path")
        if each_path is not None and not isinstance(each_path, list):
            raise ValueError(f"Fonte {source_id}: each_path inválido para {name}")
    return value


def validate_queries(value: Any, source_id: str) -> list[dict[str, Any]]:
    if not isinstance(value, list) or not value:
        raise ValueError(f"Fonte {source_id}: consultas ausentes")
    result: list[dict[str, Any]] = []
    ids: set[str] = set()
    languages: set[str] = set()
    targets: set[str] = set()
    for position, query in enumerate(value):
        if not isinstance(query, dict):
            raise ValueError(f"Fonte {source_id}: consulta {position} inválida")
        query_id = identifier(query.get("query_id"), "query_id")
        if query_id in ids:
            raise ValueError(f"Fonte {source_id}: query_id duplicado")
        ids.add(query_id)
        language = query.get("query_language")
        if language not in {"pt", "en"}:
            raise ValueError(f"Fonte {source_id}: idioma de consulta inválido")
        languages.add(language)
        publication_targets = validate_string_list(
            query.get("publication_language_targets"), "publication_language_targets"
        )
        targets.update(publication_targets)
        nonempty(query.get("query"), "query")
        if not isinstance(query.get("filters"), dict):
            raise ValueError(f"Fonte {source_id}: filtros devem formar objeto")
        parameters = query.get("parameters")
        if not isinstance(parameters, dict):
            raise ValueError(f"Fonte {source_id}: parâmetros devem formar objeto")
        result.append(query)
    if languages != {"pt", "en"} or not {"pt", "en"}.issubset(targets):
        raise ValueError(
            f"Fonte {source_id}: estratégias e alvos de publicação devem cobrir pt e en"
        )
    return result


def validate_route(value: Any, source_id: str, query_ids: set[str]) -> dict[str, Any]:
    if not isinstance(value, dict) or value.get("kind") not in ROUTE_KINDS:
        raise ValueError(f"Fonte {source_id}: rota inválida")
    kind = value["kind"]
    if kind == "pending":
        nonempty(value.get("channel"), "channel")
        nonempty(value.get("reason"), "reason")
        return value
    if kind == "browser":
        return value
    validate_mapping(value.get("mapping"), source_id)
    if kind == "observed_json":
        responses = value.get("responses")
        if not isinstance(responses, dict) or set(responses) != query_ids:
            raise ValueError(f"Fonte {source_id}: snapshots observados incompletos")
        for query_id, configured_receipts in responses.items():
            receipts = configured_receipts if isinstance(configured_receipts, list) else [configured_receipts]
            if not receipts:
                raise ValueError(f"Fonte {source_id}: recibo {query_id} vazio")
            for receipt in receipts:
                if not isinstance(receipt, dict):
                    raise ValueError(f"Fonte {source_id}: recibo {query_id} inválido")
                path = Path(nonempty(receipt.get("path"), "path"))
                expected = nonempty(receipt.get("sha256"), "sha256")
                if not path.is_file() or digest_file(path) != expected:
                    raise ValueError(f"Fonte {source_id}: snapshot observado divergente")
                timestamp(receipt.get("observed_at"), "observed_at")
                nonempty(receipt.get("tool"), "tool")
                if not isinstance(receipt.get("parameters"), dict):
                    raise ValueError(f"Fonte {source_id}: parâmetros observados inválidos")
            responses[query_id] = receipts
        value.setdefault("pagination", {"kind": "none"})
        return value

    endpoint = nonempty(value.get("endpoint"), "endpoint")
    validate_url(endpoint, allow_http=True)
    allowed = validate_string_list(value.get("allowed_origins"), "allowed_origins")
    if origin(endpoint) not in {origin(item) for item in allowed}:
        raise ValueError(f"Fonte {source_id}: endpoint fora das origens permitidas")
    nonempty(value.get("query_parameter"), "query_parameter")
    fixed = value.get("fixed_parameters")
    if not isinstance(fixed, dict):
        raise ValueError(f"Fonte {source_id}: parâmetros fixos inválidos")
    headers = value.get("headers", {"Accept": "application/json"})
    if not isinstance(headers, dict) or any(
        str(name).lower() not in SAFE_HEADER_NAMES for name in headers
    ):
        raise ValueError(f"Fonte {source_id}: cabeçalho não autorizado")
    for field, lower, upper in (
        ("timeout_seconds", 1, 60),
        ("max_bytes", 1, 20_000_000),
        ("max_pages", 1, 20),
        ("max_redirects", 0, 10),
    ):
        if field == "max_redirects" and field not in value:
            value[field] = 3
        number = value.get(field)
        if not isinstance(number, int) or isinstance(number, bool) or not lower <= number <= upper:
            raise ValueError(f"Fonte {source_id}: {field} inválido")
    pagination = value.setdefault("pagination", {"kind": "none"})
    if not isinstance(pagination, dict) or pagination.get("kind") not in PAGINATION_KINDS:
        raise ValueError(f"Fonte {source_id}: descritor de paginação inválido")
    pagination_kind = pagination["kind"]
    if pagination_kind == "none":
        if value["max_pages"] != 1:
            raise ValueError(f"Fonte {source_id}: max_pages maior que um exige paginação")
    else:
        nonempty(pagination.get("parameter"), "pagination.parameter")
        if pagination_kind in {"page", "offset"}:
            start = pagination.get("start")
            step = pagination.get("step")
            if not isinstance(start, int) or isinstance(start, bool) or start < 0:
                raise ValueError(f"Fonte {source_id}: início de paginação inválido")
            if not isinstance(step, int) or isinstance(step, bool) or step < 1:
                raise ValueError(f"Fonte {source_id}: passo de paginação inválido")
        else:
            nonempty(pagination.get("initial"), "pagination.initial")
            if not isinstance(pagination.get("next_path"), list):
                raise ValueError(f"Fonte {source_id}: caminho do próximo cursor inválido")
    return value


def load_protocol(path: Path) -> dict[str, Any]:
    value = read_json(path, "protocolo")
    if value.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Versão de protocolo multibase não suportada")
    identifier(value.get("protocol_id"), "protocol_id")
    nonempty(value.get("case"), "case")
    context = value.get("study_context")
    if not isinstance(context, dict):
        raise ValueError("Contexto do estudo ausente")
    nonempty(context.get("area_or_object"), "study_context.area_or_object")
    nonempty(context.get("question"), "study_context.question")
    criteria = value.get("criteria")
    if not isinstance(criteria, dict):
        raise ValueError("Critérios de ordenação ausentes")
    identifier(criteria.get("version"), "criteria.version")
    dimensions = validate_string_list(
        criteria.get("ordering_dimensions"), "ordering_dimensions"
    )
    if set(dimensions) != ORDER_DIMENSIONS:
        raise ValueError("Critérios devem separar pertinência, contribuição/qualidade e influência")
    weights = criteria.get("weights")
    if weights is not None and not isinstance(weights, dict):
        raise ValueError("Ponderações devem ser nulas ou formar objeto")
    nonempty(criteria.get("note"), "criteria.note")

    sources = value.get("sources")
    if not isinstance(sources, list) or not sources:
        raise ValueError("O protocolo deve informar ao menos uma fonte")
    source_ids: set[str] = set()
    for source in sources:
        if not isinstance(source, dict):
            raise ValueError("Fonte configurada inválida")
        source_id = identifier(source.get("source_id"), "source_id")
        if source_id in source_ids:
            raise ValueError(f"Fonte duplicada: {source_id}")
        source_ids.add(source_id)
        nonempty(source.get("label"), f"sources.{source_id}.label")
        catalog = validate_catalog(source.get("catalog"), source_id)
        queries = validate_queries(source.get("queries"), source_id)
        route = validate_route(
            source.get("route"), source_id, {item["query_id"] for item in queries}
        )
        if route["kind"] == "browser":
            validate_browser_route(route, source_id, catalog, queries)
    return value


def normalize_title(value: str) -> str:
    """Normaliza título para agrupamento interno e cruzamento assistido."""

    text = SCHOLAR_TAG_PREFIX.sub("", value.strip())
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join(re.sub(r"[^0-9a-z]+", " ", stripped.casefold()).split())


def browser_result_key(result: dict[str, Any]) -> str:
    cluster = text_or_none(result.get("cluster_id"))
    if cluster is not None:
        return f"cluster:{cluster}"
    return "title:" + normalize_title(result["title"])


def bounded_integer(value: Any, field: str, lower: int, upper: int) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not lower <= value <= upper:
        raise ValueError(f"Valor inteiro inválido: {field}")
    return value


def optional_text(value: Any, field: str) -> Optional[str]:
    if value is None:
        return None
    return nonempty(value, field)


def load_browser_results(
    route: dict[str, Any], source_id: str, queries: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    snapshot = route["snapshot"]
    path = Path(nonempty(snapshot.get("path"), "snapshot.path"))
    if not path.is_file() or digest_file(path) != nonempty(snapshot.get("sha256"), "snapshot.sha256"):
        raise ValueError(f"Fonte {source_id}: snapshot de navegador divergente")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Fonte {source_id}: snapshot de navegador ilegível") from exc
    if not isinstance(payload, list):
        raise ValueError(f"Fonte {source_id}: snapshot de navegador deve ser lista de resultados")
    query_ids_by_text = {query["query"]: query["query_id"] for query in queries}
    log = route["query_log"]
    seen: set[tuple[str, int, int]] = set()
    results: list[dict[str, Any]] = []
    for index, result in enumerate(payload):
        if not isinstance(result, dict) or set(result) != BROWSER_RESULT_FIELDS:
            raise ValueError(
                f"Fonte {source_id}: resultado {index} fora do formato do snapshot de navegador"
            )
        query_text = nonempty(result.get("query"), "result.query")
        if query_text not in query_ids_by_text:
            raise ValueError(f"Fonte {source_id}: resultado {index} de consulta fora do protocolo")
        query_id = query_ids_by_text[query_text]
        entry = log[query_id]
        page = bounded_integer(result.get("page"), "result.page", 1, route["max_pages"])
        if page > entry["pages_visited"]:
            raise ValueError(f"Fonte {source_id}: resultado {index} além das páginas visitadas")
        position = bounded_integer(
            result.get("position"), "result.position", 1, route["results_per_page"]
        )
        if (query_id, page, position) in seen:
            raise ValueError(f"Fonte {source_id}: posição repetida na página {page}")
        seen.add((query_id, page, position))
        nonempty(result.get("title"), "result.title")
        for field in ("url", "byline", "snippet", "full_text_link", "cluster_id"):
            optional_text(result.get(field), f"result.{field}")
        for field in ("url", "full_text_link"):
            if result.get(field) is not None:
                validate_url(result[field], allow_http=True)
        cited_by = result.get("cited_by")
        if cited_by is not None:
            bounded_integer(cited_by, "result.cited_by", 0, 10**9)
        timestamp(result.get("collected_at"), "result.collected_at")
        results.append({**result, "query_id": query_id})
    return results


def validate_browser_route(
    route: dict[str, Any],
    source_id: str,
    catalog: dict[str, Any],
    queries: list[dict[str, Any]],
) -> None:
    nonempty(route.get("channel"), "route.channel")
    route["max_pages"] = bounded_integer(route.get("max_pages"), "route.max_pages", 1, 20)
    route["results_per_page"] = bounded_integer(
        route.get("results_per_page"), "route.results_per_page", 1, 100
    )
    texts = [query["query"] for query in queries]
    if len(set(texts)) != len(texts):
        raise ValueError(f"Fonte {source_id}: consultas de navegador exigem textos distintos")
    log = route.get("query_log")
    query_ids = {query["query_id"] for query in queries}
    if not isinstance(log, dict) or set(log) != query_ids:
        raise ValueError(f"Fonte {source_id}: registro de coleta deve cobrir cada consulta")
    collected = False
    for query_id, entry in log.items():
        if not isinstance(entry, dict) or entry.get("completion") not in BROWSER_COMPLETIONS:
            raise ValueError(f"Fonte {source_id}: desfecho de coleta inválido em {query_id}")
        pages = bounded_integer(
            entry.get("pages_visited"), f"query_log.{query_id}.pages_visited", 0, route["max_pages"]
        )
        completion = entry["completion"]
        if completion == "not_collected" and pages != 0:
            raise ValueError(f"Fonte {source_id}: consulta não coletada não tem páginas")
        if completion == "depth_reached" and pages != route["max_pages"]:
            raise ValueError(f"Fonte {source_id}: profundidade declarada não alcançada em {query_id}")
        if completion in BROWSER_COLLECTED and pages < 1:
            raise ValueError(f"Fonte {source_id}: coleta concluída exige página visitada")
        if completion in BROWSER_BLOCKED | {"not_collected"}:
            nonempty(entry.get("note"), f"query_log.{query_id}.note")
        if completion != "not_collected":
            timestamp(entry.get("observed_at"), f"query_log.{query_id}.observed_at")
        collected = collected or pages > 0
    snapshot = route.get("snapshot")
    if collected:
        if catalog.get("installation_status") != "observed_available":
            raise ValueError(
                f"Fonte {source_id}: coleta por navegador exige instalação observada"
            )
        if not isinstance(snapshot, dict):
            raise ValueError(f"Fonte {source_id}: páginas visitadas exigem snapshot bruto")
        timestamp(snapshot.get("collected_at"), "snapshot.collected_at")
        nonempty(snapshot.get("tool"), "snapshot.tool")
    elif snapshot is not None:
        raise ValueError(f"Fonte {source_id}: snapshot sem página visitada")
    results = load_browser_results(route, source_id, queries) if collected else []
    keys = {browser_result_key(result) for result in results}
    resolutions = route.setdefault("doi_resolutions", [])
    if not isinstance(resolutions, list):
        raise ValueError(f"Fonte {source_id}: resoluções de DOI inválidas")
    resolved_keys: set[str] = set()
    for resolution in resolutions:
        if not isinstance(resolution, dict):
            raise ValueError(f"Fonte {source_id}: resolução de DOI inválida")
        key = nonempty(resolution.get("result_key"), "doi_resolutions.result_key")
        if key not in keys or key in resolved_keys:
            raise ValueError(f"Fonte {source_id}: resolução de DOI para resultado desconhecido ou repetido")
        resolved_keys.add(key)
        if normalize_doi(resolution.get("doi")) is None:
            raise ValueError(f"Fonte {source_id}: DOI resolvido inválido")
        nonempty(resolution.get("resolved_via"), "doi_resolutions.resolved_via")
        nonempty(resolution.get("matched_record"), "doi_resolutions.matched_record")
        timestamp(resolution.get("resolved_at"), "doi_resolutions.resolved_at")
        match = resolution.get("match")
        if not isinstance(match, dict) or set(match) != BROWSER_MATCH_FIELDS or not all(
            value is True for value in match.values()
        ):
            raise ValueError(
                f"Fonte {source_id}: resolução de DOI exige correspondência forte de título, primeiro autor e ano"
            )


def execute_browser_source(
    source: dict[str, Any], raw_root: Path
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    source_id = source["source_id"]
    route = source["route"]
    log = route["query_log"]
    collected = any(entry["pages_visited"] > 0 for entry in log.values())
    results = load_browser_results(route, source_id, source["queries"]) if collected else []
    raw_receipt: Optional[dict[str, Any]] = None
    if collected:
        body = Path(route["snapshot"]["path"]).read_bytes()
        if digest_bytes(body) != route["snapshot"]["sha256"]:
            raise ValueError(f"Fonte {source_id}: snapshot de navegador mudou depois da validação")
        raw_path = raw_root / source_id / "browser-snapshot.json"
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        raw_path.write_bytes(body)
        raw_receipt = {
            "relative_path": str(raw_path.relative_to(raw_root.parent)),
            "sha256": digest_bytes(body),
            "bytes": len(body),
            "kind": "browser_snapshot",
        }
    doi_by_key = {
        item["result_key"]: normalize_doi(item["doi"]) for item in route["doi_resolutions"]
    }
    transport = {
        "mode": "browser_snapshot",
        "channel": route["channel"],
        "tool": route["snapshot"]["tool"] if collected else None,
        "collected_at": route["snapshot"]["collected_at"] if collected else None,
        "helper_boundary": "snapshot_not_authenticated_by_helper",
    }
    attempts: list[dict[str, Any]] = []
    occurrences: list[dict[str, Any]] = []
    for query in source["queries"]:
        entry = log[query["query_id"]]
        query_results = sorted(
            (item for item in results if item["query_id"] == query["query_id"]),
            key=lambda item: (item["page"], item["position"]),
        )
        pages = []
        for page_index in range(1, entry["pages_visited"] + 1):
            pages.append(
                {
                    "page_index": page_index,
                    "result_count": sum(1 for item in query_results if item["page"] == page_index),
                    "transport": transport,
                    "raw_snapshot": raw_receipt,
                }
            )
        for item in query_results:
            key = browser_result_key(item)
            doi = doi_by_key.get(key)
            remote_id = key
            seed = f"{source_id}\0{query['query_id']}\0{item['page']}\0{item['position']}"
            metric = None
            if item["cited_by"] is not None:
                metric = {
                    "count": item["cited_by"],
                    "source_id": source_id,
                    "observed_at": item["collected_at"],
                    "context": "Contagem \"citado por\" exibida na página de resultados da consulta registrada.",
                    "comparison_limit": "Cobertura própria da base, sem normalização por campo, idade ou tipo de documento.",
                }
            occurrences.append(
                {
                    "occurrence_id": "occ-" + hashlib.sha256(seed.encode()).hexdigest()[:20],
                    "source_id": source_id,
                    "query_id": query["query_id"],
                    "transport": "browser_snapshot",
                    "retrieved_at": item["collected_at"],
                    "raw_snapshot": raw_receipt,
                    "remote_id": remote_id,
                    "identity_key": f"doi:{doi}" if doi else f"source:{source_id}:{key}",
                    "title": item["title"],
                    "authors": [],
                    "publication_year": None,
                    "publication_language": None,
                    "version_kind": "unspecified",
                    "canonical_reference": {
                        "doi": doi,
                        "publication_url": item["url"],
                        "publication_url_status": (
                            "reported_by_source_pending_verification"
                            if item["url"] is not None
                            else "pending_official_publication_or_repository_url"
                        ),
                        "download_url": None,
                        "obtained_version": None,
                    },
                    "consulted_material": "snippet" if item["snippet"] else "metadata",
                    "citation_metric": metric,
                    "browser_result": {
                        "page": item["page"],
                        "position": item["position"],
                        "byline": item["byline"],
                        "snippet": item["snippet"],
                        "cited_by": item["cited_by"],
                        "full_text_link": item["full_text_link"],
                        "cluster_id": item["cluster_id"],
                        "normalized_title": normalize_title(item["title"]),
                        "result_key": key,
                        "doi_resolution": "strong_match" if doi else "not_resolved",
                    },
                }
            )
        completion = entry["completion"]
        if completion in BROWSER_COLLECTED:
            status = "results" if query_results else "empty"
        elif completion in BROWSER_BLOCKED:
            status = "blocked_partial" if query_results else "blocked"
        else:
            status = "pending"
        attempt = {
            "query_id": query["query_id"],
            "query": query["query"],
            "query_language": query["query_language"],
            "publication_language_targets": query["publication_language_targets"],
            "filters": query["filters"],
            "parameters": query["parameters"],
            "status": status,
            "result_count": len(query_results),
            "pages": pages,
            "pagination": {
                "kind": "browser_page",
                "max_pages": route["max_pages"],
                "results_per_page": route["results_per_page"],
                "pages_retrieved": entry["pages_visited"],
                "completion": completion,
            },
        }
        if completion != "not_collected":
            attempt["observed_at"] = entry["observed_at"]
        if completion in BROWSER_BLOCKED | {"not_collected"}:
            attempt["pending_note"] = entry["note"]
        attempts.append(attempt)
    statuses = {item["status"] for item in attempts}
    open_statuses = {"blocked", "blocked_partial", "pending"}
    if not statuses - open_statuses and not any(item["result_count"] for item in attempts):
        status = "prerequisite_pending"
    elif statuses & open_statuses:
        status = "partial_pending"
    elif "results" in statuses:
        status = "executed_with_results"
    else:
        status = "executed_empty"
    return {
        "source_id": source_id,
        "label": source["label"],
        "catalog": source["catalog"],
        "route_kind": "browser",
        "status": status,
        "connection_observed_during_run": (
            "browser_snapshot_observed" if collected else "not_executed"
        ),
        "attempts": attempts,
    }, occurrences


def cross_source_summary(
    source_reports: list[dict[str, Any]],
    occurrences: list[dict[str, Any]],
    works: list[dict[str, Any]],
) -> dict[str, Any]:
    per_source: dict[str, dict[str, Any]] = {}
    for report in source_reports:
        per_source[report["source_id"]] = {
            "occurrences": 0,
            "works": 0,
            "shared_works": 0,
            "exclusive_works": 0,
        }
    for occurrence in occurrences:
        per_source[occurrence["source_id"]]["occurrences"] += 1
    shared: list[dict[str, Any]] = []
    for work in works:
        sources = sorted({origin["source_id"] for origin in work["origins"]})
        for source_id in sources:
            per_source[source_id]["works"] += 1
            key = "shared_works" if len(sources) > 1 else "exclusive_works"
            per_source[source_id][key] += 1
        if len(sources) > 1:
            shared.append({"work_id": work["work_id"], "source_ids": sources})
    return {
        "method": "identity_by_doi_or_source_record",
        "sources": per_source,
        "shared_works": shared,
        "independent_confirmation": False,
    }


def get_path(value: Any, path: list[Any]) -> Any:
    current = value
    for part in path:
        if isinstance(part, int):
            if not isinstance(current, list) or part < 0 or part >= len(current):
                return None
            current = current[part]
        else:
            if not isinstance(part, str) or not isinstance(current, dict) or part not in current:
                return None
            current = current[part]
    return current


def mapped_field(item: Any, configuration: Any) -> Any:
    if not isinstance(configuration, dict):
        return None
    value = get_path(item, configuration["path"])
    each_path = configuration.get("each_path")
    if each_path is None:
        return value
    if not isinstance(value, list):
        return []
    return [candidate for entry in value if (candidate := get_path(entry, each_path)) is not None]


def normalize_doi(value: Any) -> Optional[str]:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip().lower()
    for prefix in ("https://doi.org/", "http://doi.org/", "doi:"):
        if text.startswith(prefix):
            text = text[len(prefix) :]
    return text if text.startswith("10.") and "/" in text else None


def text_or_none(value: Any) -> Optional[str]:
    return value.strip() if isinstance(value, str) and value.strip() else None


def integer_or_none(value: Any) -> Optional[int]:
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return None


def normalize_item(
    item: Any,
    *,
    mapping: dict[str, Any],
    source_id: str,
    query: dict[str, Any],
    retrieved_at: str,
    raw_snapshot: dict[str, Any],
    transport: str,
    page_index: int,
) -> dict[str, Any]:
    if not isinstance(item, dict):
        raise ValueError(f"Fonte {source_id}: item retornado não é objeto")
    fields = mapping["fields"]
    remote_id = text_or_none(mapped_field(item, fields["remote_id"]))
    title = text_or_none(mapped_field(item, fields["title"]))
    if remote_id is None or title is None:
        raise ValueError(f"Fonte {source_id}: item sem identidade remota ou título")
    doi = normalize_doi(mapped_field(item, fields.get("doi")))
    authors_value = mapped_field(item, fields.get("authors"))
    authors = [str(entry).strip() for entry in authors_value if str(entry).strip()] if isinstance(authors_value, list) else []
    language = text_or_none(mapped_field(item, fields.get("publication_language")))
    year = integer_or_none(mapped_field(item, fields.get("publication_year")))
    count = integer_or_none(mapped_field(item, fields.get("citation_count")))
    publication_url = text_or_none(mapped_field(item, fields.get("publication_url")))
    if publication_url is None:
        publication_url = text_or_none(mapped_field(item, fields.get("official_url")))
    version_kind = text_or_none(mapped_field(item, fields.get("version_kind")))
    identity_key = f"doi:{doi}" if doi is not None else f"source:{source_id}:{remote_id}"
    occurrence_seed = f"{source_id}\0{query['query_id']}\0{page_index}\0{remote_id}"
    occurrence_id = "occ-" + hashlib.sha256(occurrence_seed.encode()).hexdigest()[:20]
    metric = None
    if count is not None:
        metric = {
            "count": count,
            "source_id": source_id,
            "observed_at": retrieved_at,
            "context": "Contagem exposta pela fonte na consulta registrada.",
            "comparison_limit": "Sem normalização automática por campo, idade ou cobertura.",
        }
    return {
        "occurrence_id": occurrence_id,
        "source_id": source_id,
        "query_id": query["query_id"],
        "transport": transport,
        "retrieved_at": retrieved_at,
        "raw_snapshot": raw_snapshot,
        "remote_id": remote_id,
        "identity_key": identity_key,
        "title": title,
        "authors": authors,
        "publication_year": year,
        "publication_language": language,
        "version_kind": version_kind or "unspecified",
        "canonical_reference": {
            "doi": doi,
            "publication_url": publication_url,
            "publication_url_status": (
                "reported_by_source_pending_verification"
                if publication_url is not None
                else "pending_official_publication_or_repository_url"
            ),
            "download_url": None,
            "obtained_version": None,
        },
        "consulted_material": "metadata",
        "citation_metric": metric,
    }


class RestrictedRedirectHandler(urllib.request.HTTPRedirectHandler):
    def __init__(self, allowed_origins: set[str], max_redirects: int) -> None:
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
    ) -> Optional[urllib.request.Request]:
        self.redirects += 1
        if self.redirects > self.max_redirects:
            raise ValueError("Resposta excedeu o limite de redirecionamentos")
        if origin(newurl) not in self.allowed_origins:
            raise ValueError("Redirecionamento saiu das origens permitidas")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def http_snapshot(
    route: dict[str, Any], query: dict[str, Any], page_parameters: dict[str, Any]
) -> tuple[bytes, dict[str, Any]]:
    parameters = dict(route["fixed_parameters"])
    parameters.update(query["parameters"])
    parameters.update(page_parameters)
    parameters[route["query_parameter"]] = query["query"]
    encoded = urllib.parse.urlencode(parameters, doseq=True)
    separator = "&" if urllib.parse.urlparse(route["endpoint"]).query else "?"
    requested_url = route["endpoint"] + separator + encoded
    request = urllib.request.Request(requested_url, headers=route.get("headers", {"Accept": "application/json"}))
    allowed_origins = {origin(item) for item in route["allowed_origins"]}
    redirect_handler = RestrictedRedirectHandler(
        allowed_origins, route["max_redirects"]
    )
    opener = urllib.request.build_opener(redirect_handler)
    with opener.open(request, timeout=route["timeout_seconds"]) as response:
        content_type = response.headers.get_content_type()
        if content_type != "application/json":
            raise ValueError(f"Resposta HTTP não é JSON: {content_type}")
        body = response.read(route["max_bytes"] + 1)
        if len(body) > route["max_bytes"]:
            raise ValueError("Resposta HTTP excede max_bytes")
        receipt = {
            "mode": "real_http_json",
            "requested_url": requested_url,
            "final_url": response.geturl(),
            "status": response.status,
            "content_type": content_type,
            "bytes": len(body),
            "redirects": redirect_handler.redirects,
        }
        return body, receipt


def observed_snapshot(
    route: dict[str, Any], query: dict[str, Any], page_index: int
) -> tuple[bytes, dict[str, Any]]:
    receipts = route["responses"][query["query_id"]]
    if page_index >= len(receipts):
        raise ValueError("Snapshot observado não possui a página registrada")
    receipt = receipts[page_index]
    path = Path(receipt["path"])
    body = path.read_bytes()
    if digest_bytes(body) != receipt["sha256"]:
        raise ValueError("Snapshot observado mudou depois da validação")
    return body, {
        "mode": "host_observed_snapshot",
        "tool": receipt["tool"],
        "parameters": receipt["parameters"],
        "evidence_path": str(path),
        "evidence_sha256": receipt["sha256"],
        "helper_boundary": "receipt_not_authenticated_by_helper",
    }


def execute_source(source: dict[str, Any], raw_root: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    source_id = source["source_id"]
    route = source["route"]
    if route["kind"] == "browser":
        return execute_browser_source(source, raw_root)
    attempts: list[dict[str, Any]] = []
    occurrences: list[dict[str, Any]] = []
    if route["kind"] == "pending":
        for query in source["queries"]:
            attempts.append(
                {
                    "query_id": query["query_id"],
                    "query": query["query"],
                    "query_language": query["query_language"],
                    "publication_language_targets": query["publication_language_targets"],
                    "filters": query["filters"],
                    "parameters": query["parameters"],
                    "status": "pending",
                    "reason": route["reason"],
                }
            )
        return {
            "source_id": source_id,
            "label": source["label"],
            "catalog": source["catalog"],
            "route_kind": "pending",
            "status": "prerequisite_pending",
            "connection_observed_during_run": "not_executed",
            "attempts": attempts,
        }, occurrences

    for query in source["queries"]:
        base_attempt = {
            "query_id": query["query_id"],
            "query": query["query"],
            "query_language": query["query_language"],
            "publication_language_targets": query["publication_language_targets"],
            "filters": query["filters"],
            "parameters": query["parameters"],
            "attempted_at": now(),
        }
        page_receipts: list[dict[str, Any]] = []
        result_count = 0
        completion = "not_started"
        try:
            if route["kind"] == "observed_json":
                page_total = len(route["responses"][query["query_id"]])
            else:
                page_total = route["max_pages"]
            pagination = route["pagination"]
            cursor_value: Any = pagination.get("initial")
            numeric_value = pagination.get("start")
            seen_cursors: set[str] = set()
            for page_index in range(page_total):
                page_parameters: dict[str, Any] = {}
                if pagination["kind"] in {"page", "offset"}:
                    page_parameters[pagination["parameter"]] = numeric_value
                elif pagination["kind"] == "cursor":
                    cursor_text = nonempty(cursor_value, "pagination.cursor")
                    if cursor_text in seen_cursors:
                        raise ValueError("Ciclo de cursor detectado na paginação")
                    seen_cursors.add(cursor_text)
                    page_parameters[pagination["parameter"]] = cursor_text
                if route["kind"] == "http_json":
                    body, transport_receipt = http_snapshot(
                        route, query, page_parameters
                    )
                    transport = "real_http_json"
                else:
                    body, transport_receipt = observed_snapshot(
                        route, query, page_index
                    )
                    transport = "host_observed_snapshot"
                retrieved_at = now()
                raw_path = (
                    raw_root
                    / source_id
                    / query["query_id"]
                    / f"page-{page_index + 1:04d}.json"
                )
                raw_path.parent.mkdir(parents=True, exist_ok=True)
                raw_path.write_bytes(body)
                raw_receipt = {
                    "relative_path": str(raw_path.relative_to(raw_root.parent)),
                    "sha256": digest_bytes(body),
                    "bytes": len(body),
                    "page_index": page_index + 1,
                }
                page_record = {
                    "page_index": page_index + 1,
                    "result_count": None,
                    "pagination_parameters": page_parameters,
                    "transport": transport_receipt,
                    "raw_snapshot": raw_receipt,
                }
                page_receipts.append(page_record)
                payload = json.loads(body.decode("utf-8"))
                items = get_path(payload, route["mapping"]["items_path"])
                if not isinstance(items, list):
                    raise ValueError("items_path não aponta para uma lista")
                normalized = [
                    normalize_item(
                        item,
                        mapping=route["mapping"],
                        source_id=source_id,
                        query=query,
                        retrieved_at=retrieved_at,
                        raw_snapshot=raw_receipt,
                        transport=transport,
                        page_index=page_index + 1,
                    )
                    for item in items
                ]
                occurrences.extend(normalized)
                result_count += len(normalized)
                page_record["result_count"] = len(normalized)
                if not items:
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
                elif route["kind"] == "observed_json":
                    completion = (
                        "observed_snapshots_exhausted"
                        if page_index + 1 == page_total
                        else completion
                    )
                else:
                    completion = "single_page_configured"
                    break
            else:
                completion = (
                    "observed_snapshots_exhausted"
                    if route["kind"] == "observed_json"
                    else "limit_reached"
                )
            attempts.append(
                {
                    **base_attempt,
                    "status": "results" if result_count else "empty",
                    "result_count": result_count,
                    "pages": page_receipts,
                    "pagination": {
                        "kind": pagination["kind"],
                        "max_pages": page_total,
                        "pages_retrieved": len(page_receipts),
                        "completion": completion,
                    },
                }
            )
        except (OSError, ValueError, UnicodeDecodeError, json.JSONDecodeError, urllib.error.URLError) as exc:
            attempts.append(
                {
                    **base_attempt,
                    "status": "partial_failure" if result_count else "failed",
                    "result_count": result_count,
                    "pages": page_receipts,
                    "pagination": {
                        "kind": route["pagination"]["kind"],
                        "max_pages": page_total,
                        "pages_retrieved": len(page_receipts),
                        "completion": "failed",
                    },
                    "error": str(exc),
                }
            )
    statuses = {item["status"] for item in attempts}
    if statuses & {"failed", "partial_failure"} and statuses & {"results", "partial_failure"}:
        status = "partial_failure"
    elif "failed" in statuses:
        status = "failed"
    elif "results" in statuses:
        status = "executed_with_results"
    elif statuses == {"empty"}:
        status = "executed_empty"
    else:
        status = "failed"
    return {
        "source_id": source_id,
        "label": source["label"],
        "catalog": source["catalog"],
        "route_kind": route["kind"],
        "status": status,
        "connection_observed_during_run": (
            "tested_error" if status in {"failed", "partial_failure"} else "tested_available"
        ),
        "attempts": attempts,
    }, occurrences


def reconcile(occurrences: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for occurrence in occurrences:
        grouped.setdefault(occurrence["identity_key"], []).append(occurrence)
    works: list[dict[str, Any]] = []
    for identity_key in sorted(grouped):
        members = grouped[identity_key]
        doi = members[0]["canonical_reference"]["doi"]
        work_id = "work-" + hashlib.sha256(identity_key.encode()).hexdigest()[:20]
        version_groups: dict[Tuple[str, Optional[str]], list[str]] = {}
        for member in members:
            version_key = (member["version_kind"], member["publication_language"])
            version_groups.setdefault(version_key, []).append(member["occurrence_id"])
        versions = [
            {
                "version_id": "version-"
                + hashlib.sha256(
                    f"{identity_key}\0{kind}\0{language or ''}".encode()
                ).hexdigest()[:20],
                "version_kind": kind,
                "publication_language": language,
                "occurrence_ids": ids,
            }
            for (kind, language), ids in sorted(
                version_groups.items(), key=lambda item: (item[0][0], item[0][1] or "")
            )
        ]
        publication_urls = [
            {
                "url": member["canonical_reference"]["publication_url"],
                "source_id": member["source_id"],
                "status": member["canonical_reference"]["publication_url_status"],
            }
            for member in members
            if member["canonical_reference"]["publication_url"] is not None
        ]
        works.append(
            {
                "work_id": work_id,
                "identity": {"kind": "doi" if doi else "source_record", "doi": doi},
                "titles_observed": sorted({member["title"] for member in members}),
                "versions": versions,
                "origins": [
                    {
                        "source_id": member["source_id"],
                        "query_id": member["query_id"],
                        "occurrence_id": member["occurrence_id"],
                    }
                    for member in members
                ],
                "canonical_reference": {
                    "doi": doi,
                    "publication_urls": publication_urls,
                    "verification_status": (
                        "doi_observed_publication_url_pending_verification"
                        if doi is not None
                        else "official_publication_or_repository_reference_pending"
                    ),
                },
                "acquisition_contract": {
                    "download_url": None,
                    "download_origin": None,
                    "obtained_version": None,
                    "status": "not_part_of_ticket_15",
                },
            }
        )
    return works


def federation_root(directory: Path) -> Path:
    root = directory / "federation"
    if root.is_symlink():
        raise ValueError("Pasta de federação não pode ser link simbólico")
    return root


def run_path(directory: Path, run_id: str) -> Path:
    identifier(run_id, "run_id")
    root = federation_root(directory)
    runs = root / "runs"
    if runs.is_symlink():
        raise ValueError("Pasta de execuções não pode ser link simbólico")
    candidate = runs / run_id
    if candidate.is_symlink() or candidate.resolve().parent != runs.resolve():
        raise ValueError("Execução fora da pasta de federação")
    return candidate


def load_run(directory: Path, run_id: str) -> tuple[Path, dict[str, Any]]:
    directory_path = run_path(directory, run_id)
    path = directory_path / "run.json"
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Execução multibase inexistente: {run_id}")
    value = read_json(path, "execução multibase")
    expected = value.get("artifact_sha256")
    unsigned = dict(value)
    unsigned.pop("artifact_sha256", None)
    if expected != digest_json(unsigned):
        raise ValueError("Execução multibase diverge de seu hash")
    protocol_path = directory_path / "protocol.json"
    if protocol_path.is_symlink() or not protocol_path.is_file():
        raise ValueError("Snapshot do protocolo multibase ausente")
    protocol_snapshot = read_json(protocol_path, "snapshot do protocolo")
    if (
        digest_json(protocol_snapshot) != value.get("protocol_sha256")
        or protocol_snapshot != value.get("protocol")
    ):
        raise ValueError("Snapshot do protocolo multibase diverge da execução")

    record_snapshot = value.get("study_record")
    if not isinstance(record_snapshot, dict):
        raise ValueError("Vínculo com o registro do estudo ausente")
    relative_record = Path(nonempty(record_snapshot.get("snapshot_path"), "snapshot_path"))
    if relative_record.is_absolute():
        raise ValueError("Snapshot do estudo deve usar caminho relativo")
    study_root = directory.resolve()
    snapshot_path = directory / relative_record
    if (
        snapshot_path.is_symlink()
        or not snapshot_path.is_file()
        or study_root not in snapshot_path.resolve().parents
        or digest_file(snapshot_path) != record_snapshot.get("sha256")
    ):
        raise ValueError("Snapshot imutável do estudo diverge da abertura da coleta")

    raw_receipts: list[dict[str, Any]] = []
    for occurrence in value.get("occurrences", []):
        if isinstance(occurrence, dict) and isinstance(occurrence.get("raw_snapshot"), dict):
            raw_receipts.append(occurrence["raw_snapshot"])
    for report in value.get("source_reports", []):
        if not isinstance(report, dict):
            continue
        for attempt in report.get("attempts", []):
            if not isinstance(attempt, dict):
                continue
            if isinstance(attempt.get("raw_snapshot"), dict):
                raw_receipts.append(attempt["raw_snapshot"])
            for page in attempt.get("pages", []):
                if isinstance(page, dict) and isinstance(page.get("raw_snapshot"), dict):
                    raw_receipts.append(page["raw_snapshot"])
    checked: set[str] = set()
    for receipt in raw_receipts:
        relative = Path(nonempty(receipt.get("relative_path"), "raw.relative_path"))
        if relative.is_absolute():
            raise ValueError("Snapshot bruto deve usar caminho relativo")
        relative_text = str(relative)
        if relative_text in checked:
            continue
        checked.add(relative_text)
        raw_path = directory_path / relative
        if (
            raw_path.is_symlink()
            or not raw_path.is_file()
            or directory_path.resolve() not in raw_path.resolve().parents
        ):
            raise ValueError("Snapshot bruto ausente ou fora da execução")
        body = raw_path.read_bytes()
        if digest_bytes(body) != receipt.get("sha256") or len(body) != receipt.get("bytes"):
            raise ValueError("Snapshot bruto diverge do vínculo registrado")
    return path, value


def command_run(args: argparse.Namespace) -> None:
    directory, record = load_record(Path(args.workspace).resolve(), args.study)
    protocol = load_protocol(Path(args.protocol).resolve())
    run_id = "federation-" + str(uuid.uuid4())
    final = run_path(directory, run_id)
    final.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=f".{run_id}-", dir=final.parent))
    try:
        source_reports: list[dict[str, Any]] = []
        occurrences: list[dict[str, Any]] = []
        for source in protocol["sources"]:
            report, discovered = execute_source(source, stage / "raw")
            source_reports.append(report)
            occurrences.extend(discovered)
        works = reconcile(occurrences)
        statuses = {item["status"] for item in source_reports}
        if statuses & {"failed", "partial_failure"}:
            collection_status = "partial_failure"
        elif statuses & {"prerequisite_pending", "partial_pending"}:
            collection_status = "complete_with_pending"
        else:
            collection_status = "complete"
        record_path = directory / "registro.json"
        output = {
            "schema_version": SCHEMA_VERSION,
            "run_id": run_id,
            "recorded_at": now(),
            "study_id": args.study,
            "study_record": {
                "version": record["version"],
                "sha256": digest_file(record_path),
                "snapshot_path": f"versoes/{record['version']:06d}.json",
            },
            "protocol": protocol,
            "protocol_sha256": digest_json(protocol),
            "source_reports": source_reports,
            "occurrences": occurrences,
            "works": works,
            "cross_source_summary": cross_source_summary(
                source_reports, occurrences, works
            ),
            "collection_status": collection_status,
            "ranking_status": "pending_explicit_academic_assessment",
            "snowball_status": "pending_ticket_16",
            "consensus_contrast_status": "pending_after_one_layer_snowball",
            "notice": NOTICE,
        }
        output["artifact_sha256"] = digest_json(output)
        write_json(stage / "protocol.json", protocol)
        write_json(stage / "run.json", output)
        os.replace(stage, final)
    except Exception:
        shutil.rmtree(stage, ignore_errors=True)
        raise
    print(json.dumps(output, ensure_ascii=False))


def validate_assessment(value: dict[str, Any], run: dict[str, Any]) -> dict[str, Any]:
    if value.get("schema_version") != 1:
        raise ValueError("Versão de ordenação não suportada")
    identifier(value.get("ranking_id"), "ranking_id")
    if value.get("run_id") != run["run_id"] or value.get("run_sha256") != run["artifact_sha256"]:
        raise ValueError("Ordenação não corresponde ao snapshot da coleta")
    if value.get("criteria_version") != run["protocol"]["criteria"]["version"]:
        raise ValueError("Versão de critérios diverge do protocolo")
    timestamp(value.get("assessed_at"), "assessed_at")
    origin_value = value.get("assessment_origin")
    if not isinstance(origin_value, dict):
        raise ValueError("Origem da avaliação ausente")
    nonempty(origin_value.get("kind"), "assessment_origin.kind")
    nonempty(origin_value.get("identifier"), "assessment_origin.identifier")
    if not isinstance(origin_value.get("synthetic"), bool):
        raise ValueError("Origem deve declarar se o caso é sintético")
    items = value.get("items")
    if not isinstance(items, list):
        raise ValueError("Itens da ordenação inválidos")
    expected_ids = {item["work_id"] for item in run["works"]}
    occurrence_ids_by_work = {
        work["work_id"]: {origin["occurrence_id"] for origin in work["origins"]}
        for work in run["works"]
    }
    version_ids_by_work = {
        work["work_id"]: {version["version_id"] for version in work["versions"]}
        for work in run["works"]
    }
    actual_ids: set[str] = set()
    positions: list[int] = []
    for position, item in enumerate(items):
        if not isinstance(item, dict):
            raise ValueError(f"Ordenação {position} inválida")
        work_id = nonempty(item.get("work_id"), "work_id")
        if work_id in actual_ids or work_id not in expected_ids:
            raise ValueError("Ordenação contém obra duplicada ou desconhecida")
        actual_ids.add(work_id)
        eligibility = item.get("eligibility")
        priority = item.get("priority")
        if eligibility not in ELIGIBILITY or priority not in PRIORITIES:
            raise ValueError("Elegibilidade ou prioridade inválida")
        if item.get("access") not in ACCESS:
            raise ValueError("Estado de acesso inválido")
        validate_string_list(item.get("roles"), "roles")
        selection_status = item.get("selection_status")
        if selection_status not in SELECTION_STATES:
            raise ValueError("Estado de seleção inválido")
        selected_versions = validate_string_list(
            item.get("selected_version_ids"),
            "selected_version_ids",
            allow_empty=selection_status != "selected",
        )
        if not set(selected_versions).issubset(version_ids_by_work[work_id]):
            raise ValueError("Seleção aponta para versão desconhecida")
        if selection_status != "selected" and selected_versions:
            raise ValueError("Somente obra selecionada pode escolher versões")
        rank_position = item.get("position")
        if eligibility == "excluded":
            if (
                rank_position is not None
                or priority != "excluded"
                or selection_status != "excluded"
            ):
                raise ValueError("Obra excluída não pode ocupar posição")
        elif selection_status == "excluded":
            raise ValueError("Obra não excluída não pode usar seleção excluded")
        else:
            if not isinstance(rank_position, int) or isinstance(rank_position, bool) or rank_position < 1:
                raise ValueError("Obra não excluída exige posição positiva")
            positions.append(rank_position)
        for field in ("pertinence", "contribution_quality", "influence"):
            assessment = item.get(field)
            if not isinstance(assessment, dict):
                raise ValueError(f"Dimensão ausente: {field}")
            nonempty(assessment.get("status"), f"{field}.status")
            nonempty(assessment.get("basis"), f"{field}.basis")
            evidence_ids = validate_string_list(
                assessment.get("evidence_occurrence_ids"),
                f"{field}.evidence_occurrence_ids",
            )
            if not set(evidence_ids).issubset(occurrence_ids_by_work[work_id]):
                raise ValueError(f"Dimensão {field} aponta para ocorrência desconhecida")
        metrics = item["influence"].get("metrics")
        if not isinstance(metrics, list):
            raise ValueError("Influência deve registrar lista de métricas, ainda que vazia")
        for metric in metrics:
            if not isinstance(metric, dict):
                raise ValueError("Métrica contextual inválida")
            count = metric.get("count")
            if not isinstance(count, int) or isinstance(count, bool) or count < 0:
                raise ValueError("Contagem de influência inválida")
            nonempty(metric.get("source_id"), "metric.source_id")
            timestamp(metric.get("observed_at"), "metric.observed_at")
            nonempty(metric.get("context"), "metric.context")
            nonempty(metric.get("comparison_limit"), "metric.comparison_limit")
        nonempty(item.get("comparative_justification"), "comparative_justification")
    if actual_ids != expected_ids:
        raise ValueError("Ordenação deve contabilizar todas as obras reconciliadas")
    if sorted(positions) != list(range(1, len(positions) + 1)):
        raise ValueError("Posições da lista de leitura devem ser contíguas e únicas")
    return value


def command_rank(args: argparse.Namespace) -> None:
    directory, _ = load_record(Path(args.workspace).resolve(), args.study)
    _, run = load_run(directory, args.run)
    value = validate_assessment(read_json(Path(args.input), "ordenação"), run)
    artifact = {
        **value,
        "method": "explicit_academic_assessment",
        "recorded_by_helper_at": now(),
        "reading_order": sorted(
            [item for item in value["items"] if item["position"] is not None],
            key=lambda item: item["position"],
        ),
        "selected_works": [
            item for item in value["items"] if item["selection_status"] == "selected"
        ],
        "excluded": [item for item in value["items"] if item["position"] is None],
        "notice": NOTICE,
    }
    rankings = run_path(directory, args.run) / "rankings"
    if rankings.is_symlink():
        raise ValueError("Pasta de ordenações não pode ser link simbólico")
    path = rankings / f"{value['ranking_id']}.json"
    write_exclusive(path, artifact)
    print(json.dumps(artifact, ensure_ascii=False))


def consensus_identity_key(value: Any) -> tuple[str, dict[str, str]]:
    if not isinstance(value, dict) or set(value) != {"scheme", "value"}:
        raise ValueError("Identidade de candidato exclusivo inválida")
    scheme = nonempty(value.get("scheme"), "exclusive.identity.scheme").lower()
    raw = nonempty(value.get("value"), "exclusive.identity.value")
    normalized = normalize_doi(raw) if scheme == "doi" else raw.strip()
    if normalized is None:
        raise ValueError("DOI de candidato exclusivo inválido")
    return (
        f"doi:{normalized}" if scheme == "doi" else f"identifier:{scheme}:{normalized}",
        {"scheme": scheme, "value": normalized},
    )


def consensus_work_id(identity_key: str) -> str:
    return "work-" + hashlib.sha256(identity_key.encode()).hexdigest()[:20]


def consensus_version_id(identity_key: str, kind: str, language: str) -> str:
    return "version-" + hashlib.sha256(
        f"{identity_key}\0{kind}\0{language}".encode()
    ).hexdigest()[:20]


def validate_consensus_exclusives(
    value: dict[str, Any],
    run: dict[str, Any],
    snowball_manifest: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    candidates = value.get("exclusive_candidates")
    if not isinstance(candidates, list):
        raise ValueError("Candidatos exclusivos do Consensus inválidos")
    if not candidates:
        if value.get("exclusive_selection") not in (None, {}):
            raise ValueError("Seleção exclusiva não pode existir sem candidatos")
        return [], []

    known_work_ids = {
        work["work_id"] for work in run["works"] if isinstance(work, dict)
    } | {
        work["work_id"]
        for work in snowball_manifest["selected_works"]
        if isinstance(work, dict) and isinstance(work.get("work_id"), str)
    }
    candidate_ids: set[str] = set()
    by_identity: dict[str, list[dict[str, Any]]] = {}
    for position, candidate in enumerate(candidates):
        if not isinstance(candidate, dict):
            raise ValueError(f"Candidato exclusivo {position} inválido")
        candidate_id = identifier(candidate.get("candidate_id"), "candidate_id")
        if candidate_id in candidate_ids:
            raise ValueError("candidate_id exclusivo duplicado")
        candidate_ids.add(candidate_id)
        identity_key, identity = consensus_identity_key(candidate.get("identity"))
        work_id = consensus_work_id(identity_key)
        if work_id in known_work_ids:
            raise ValueError("Candidato declarado exclusivo já pertence ao corpus conhecido")
        kind = nonempty(candidate.get("version_kind"), "exclusive.version_kind")
        if kind not in CONSENSUS_VERSION_KINDS:
            raise ValueError("Tipo de versão do candidato exclusivo inválido")
        publication_language = nonempty(
            candidate.get("publication_language"),
            "exclusive.publication_language",
        )
        representation = candidate.get("representation")
        if (
            not isinstance(representation, dict)
            or set(representation) != {"kind", "language"}
            or representation.get("kind") not in CONSENSUS_REPRESENTATIONS
        ):
            raise ValueError("Representação do candidato exclusivo inválida")
        nonempty(representation.get("language"), "exclusive.representation.language")
        if candidate.get("consulted_material") not in CONSENSUS_MATERIALS:
            raise ValueError("Extensão consultada do candidato exclusivo inválida")
        nonempty(candidate.get("title"), "exclusive.title")
        nonempty(candidate.get("identity_basis"), "exclusive.identity_basis")
        canonical_reference = candidate.get("canonical_reference")
        if not isinstance(canonical_reference, dict):
            raise ValueError("Referência canônica do candidato exclusivo ausente")
        if identity["scheme"] == "doi":
            reference_doi = normalize_doi(canonical_reference.get("doi"))
            if reference_doi != identity["value"]:
                raise ValueError("Referência canônica diverge do DOI reconciliado")
        normalized = {
            **candidate,
            "identity": identity,
            "identity_key": identity_key,
            "work_id": work_id,
            "version_id": consensus_version_id(
                identity_key, kind, publication_language
            ),
        }
        by_identity.setdefault(identity_key, []).append(normalized)

    selection = value.get("exclusive_selection")
    if not isinstance(selection, dict) or selection.get("schema_version") != 1:
        raise ValueError("Candidatos exclusivos exigem seleção explícita")
    identifier(selection.get("selection_id"), "exclusive_selection.selection_id")
    if selection.get("criteria_version") != run["protocol"]["criteria"]["version"]:
        raise ValueError("Exclusivos não foram avaliados pelos mesmos critérios")
    timestamp(selection.get("assessed_at"), "exclusive_selection.assessed_at")
    assessment_origin = selection.get("assessment_origin")
    if (
        not isinstance(assessment_origin, dict)
        or set(assessment_origin) != {"kind", "identifier", "synthetic"}
        or not isinstance(assessment_origin.get("synthetic"), bool)
    ):
        raise ValueError("Origem da avaliação de exclusivos inválida")
    nonempty(assessment_origin.get("kind"), "assessment_origin.kind")
    nonempty(assessment_origin.get("identifier"), "assessment_origin.identifier")
    nonempty(
        selection.get("question_argument_context"),
        "exclusive_selection.question_argument_context",
    )
    items = selection.get("items")
    if not isinstance(items, list) or len(items) != len(by_identity):
        raise ValueError("Seleção deve contabilizar cada identidade exclusiva")

    normalized_works: list[dict[str, Any]] = []
    selected_works: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    positions: list[int] = []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Decisão sobre candidato exclusivo inválida")
        identity_key, identity = consensus_identity_key(item.get("identity"))
        members = by_identity.get(identity_key)
        if members is None or identity_key in seen_keys:
            raise ValueError("Seleção exclusiva contém identidade desconhecida ou duplicada")
        seen_keys.add(identity_key)
        selection_status = item.get("selection_status")
        eligibility = item.get("eligibility")
        priority = item.get("priority")
        access = item.get("access")
        if (
            selection_status not in SELECTION_STATES
            or eligibility not in ELIGIBILITY
            or priority not in PRIORITIES
            or access not in ACCESS
        ):
            raise ValueError("Decisão acadêmica de exclusivo inválida")
        validate_string_list(item.get("roles"), "exclusive.roles")
        selected_candidate_ids = validate_string_list(
            item.get("selected_candidate_ids"),
            "selected_candidate_ids",
            allow_empty=selection_status != "selected",
        )
        member_ids = {member["candidate_id"] for member in members}
        if not set(selected_candidate_ids).issubset(member_ids):
            raise ValueError("Seleção exclusiva aponta para candidato de outra obra")
        if selection_status != "selected" and selected_candidate_ids:
            raise ValueError("Exclusivo não selecionado não pode escolher versão")
        rank_position = item.get("position")
        if eligibility == "excluded":
            if rank_position is not None or priority != "excluded" or selection_status != "excluded":
                raise ValueError("Exclusivo excluído não pode ocupar posição")
        elif selection_status == "excluded":
            raise ValueError("Exclusivo não excluído não pode usar seleção excluded")
        else:
            if not isinstance(rank_position, int) or isinstance(rank_position, bool) or rank_position < 1:
                raise ValueError("Exclusivo não excluído exige posição positiva")
            positions.append(rank_position)
        for field in ("pertinence", "contribution_quality", "influence"):
            assessment = item.get(field)
            if not isinstance(assessment, dict):
                raise ValueError(f"Dimensão ausente no exclusivo: {field}")
            nonempty(assessment.get("status"), f"exclusive.{field}.status")
            nonempty(assessment.get("basis"), f"exclusive.{field}.basis")
            evidence_ids = validate_string_list(
                assessment.get("evidence_candidate_ids"),
                f"exclusive.{field}.evidence_candidate_ids",
            )
            if not set(evidence_ids).issubset(member_ids):
                raise ValueError(f"Dimensão {field} aponta para candidato de outra obra")
        metrics = item["influence"].get("metrics")
        if not isinstance(metrics, list):
            raise ValueError("Influência do exclusivo deve registrar métricas")
        for metric in metrics:
            if not isinstance(metric, dict):
                raise ValueError("Métrica de exclusivo inválida")
            count = metric.get("count")
            if not isinstance(count, int) or isinstance(count, bool) or count < 0:
                raise ValueError("Contagem de influência do exclusivo inválida")
            nonempty(metric.get("source_id"), "exclusive.metric.source_id")
            timestamp(metric.get("observed_at"), "exclusive.metric.observed_at")
            nonempty(metric.get("context"), "exclusive.metric.context")
            nonempty(metric.get("comparison_limit"), "exclusive.metric.comparison_limit")
        nonempty(item.get("comparative_justification"), "exclusive.comparative_justification")

        versions_by_id: dict[str, dict[str, Any]] = {}
        if len({digest_json(member["canonical_reference"]) for member in members}) != 1:
            raise ValueError("Representações da mesma obra divergem na referência canônica")
        for member in members:
            version_id = member["version_id"]
            version = versions_by_id.setdefault(
                version_id,
                {
                    "version_id": version_id,
                    "version_kind": member["version_kind"],
                    "publication_language": member["publication_language"],
                    "candidate_ids": [],
                },
            )
            version["candidate_ids"].append(member["candidate_id"])
        selected_version_ids = sorted(
            {
                member["version_id"]
                for member in members
                if member["candidate_id"] in selected_candidate_ids
            }
        )
        work = {
            "work_id": consensus_work_id(identity_key),
            "identity": identity,
            "titles_observed": sorted({member["title"] for member in members}),
            "versions": sorted(versions_by_id.values(), key=lambda entry: entry["version_id"]),
            "canonical_reference": members[0]["canonical_reference"],
            "candidate_ids": sorted(member_ids),
            "assessment": item,
        }
        normalized_works.append(work)
        if selection_status == "selected":
            selected_works.append(
                {
                    "work_id": work["work_id"],
                    "selected_version_ids": selected_version_ids,
                    "selection_origin": "consensus_complement",
                    "canonical_reference": work["canonical_reference"],
                    "source_reference_ids": sorted(member_ids),
                    "titles_observed": work["titles_observed"],
                    "versions": work["versions"],
                    "priority": {
                        "position": rank_position,
                        "class": priority,
                        "justification": item["comparative_justification"],
                    },
                    "selection_assessment": {
                        "criteria_version": selection["criteria_version"],
                        "question_argument_context": selection["question_argument_context"],
                        "pertinence": item["pertinence"],
                        "contribution_quality": item["contribution_quality"],
                        "influence": item["influence"],
                        "roles": item["roles"],
                        "access": access,
                    },
                    "crawl_action": "none_after_one_layer",
                }
            )
    if seen_keys != set(by_identity):
        raise ValueError("Seleção não contabiliza todas as identidades exclusivas")
    if sorted(positions) != list(range(1, len(positions) + 1)):
        raise ValueError("Posições dos exclusivos devem ser contíguas e únicas")
    return normalized_works, selected_works


def validate_contrast(
    value: dict[str, Any],
    run: dict[str, Any],
    *,
    directory: Path,
    study_id: str,
) -> dict[str, Any]:
    if value.get("schema_version") != 1:
        raise ValueError("Versão de contraste não suportada")
    identifier(value.get("contrast_id"), "contrast_id")
    if value.get("run_id") != run["run_id"] or value.get("run_sha256") != run["artifact_sha256"]:
        raise ValueError("Contraste não corresponde ao snapshot da coleta")
    timestamp(value.get("recorded_at"), "recorded_at")
    snowball = value.get("snowball")
    if not isinstance(snowball, dict) or snowball.get("status") != "completed" or snowball.get("layer_count") != 1:
        raise ValueError("Contraste exige snowball de uma camada concluído")
    snowball_path = snowball.get("artifact_path")
    if not isinstance(snowball_path, str) or not Path(snowball_path).is_file():
        raise ValueError("Artefato do snowball de uma camada ausente")
    if snowball.get("sha256") != digest_file(Path(snowball_path)):
        raise ValueError("Artefato do snowball diverge do hash informado")
    from academic_research.snowball import validate_manifest

    snowball_manifest = validate_manifest(
        Path(snowball_path),
        directory=directory,
        expected_study_id=study_id,
        expected_run_id=run["run_id"],
        expected_run_sha256=run["artifact_sha256"],
    )
    consensus = value.get("consensus")
    if not isinstance(consensus, dict) or consensus.get("status") not in {
        "performed_observed",
        "performed_controlled",
        "not_executed",
        "failed",
    }:
        raise ValueError("Estado de contraste Consensus inválido")
    nonempty(consensus.get("reason"), "consensus.reason")
    observation = consensus.get("capability_observation")
    if not isinstance(observation, dict) or not isinstance(observation.get("tools"), list):
        raise ValueError("Inventário de capacidade Consensus ausente")
    timestamp(observation.get("observed_at"), "capability_observation.observed_at")
    nonempty(observation.get("method"), "capability_observation.method")
    matches = value.get("matches")
    if not isinstance(matches, list):
        raise ValueError("Coincidências do contraste inválidas")
    work_ids = {item["work_id"] for item in snowball_manifest["selected_works"]}
    for match in matches:
        if not isinstance(match, dict) or match.get("work_id") not in work_ids:
            raise ValueError("Coincidência aponta para obra desconhecida")
        nonempty(match.get("candidate_id"), "candidate_id")
        nonempty(match.get("basis"), "basis")
        if match.get("independent_confirmation") is not False:
            raise ValueError("Sobreposição não é confirmação científica independente")
    exclusive = value.get("exclusive_candidates")
    corpus_exclusive = value.get("corpus_exclusive_work_ids")
    divergences = value.get("divergences")
    if not isinstance(exclusive, list) or not isinstance(corpus_exclusive, list) or not isinstance(divergences, list):
        raise ValueError("Contraste deve separar exclusivos e divergências")
    if any(work_id not in work_ids for work_id in corpus_exclusive):
        raise ValueError("Obra exclusiva do corpus desconhecida")
    if consensus["status"] == "not_executed" and (matches or exclusive or divergences):
        raise ValueError("Consensus não executado não pode declarar resultados")
    if consensus["status"] == "failed" and (matches or exclusive or divergences):
        raise ValueError("Consensus com falha não pode declarar resultados")
    exclusive_works, selected_exclusive_works = validate_consensus_exclusives(
        value, run, snowball_manifest
    )
    origin_value = (value.get("exclusive_selection") or {}).get("assessment_origin", {})
    if consensus["status"] == "performed_controlled" and exclusive and origin_value.get("synthetic") is not True:
        raise ValueError("Fixture controlada deve ser identificada como sintética")
    if consensus["status"] == "performed_observed" and exclusive:
        if origin_value.get("synthetic") is not False or not observation["tools"]:
            raise ValueError("Resultado observado exige ferramenta real inventariada e origem não sintética")
    value["exclusive_works"] = exclusive_works
    value["selected_exclusive_works"] = selected_exclusive_works
    value["snowball_manifest"] = {
        "snowball_id": snowball_manifest["snowball_id"],
        "artifact_sha256": snowball_manifest["artifact_sha256"],
        "selected_work_ids": sorted(work_ids),
        "status": snowball_manifest["snowball_status"],
    }
    return value


def command_contrast(args: argparse.Namespace) -> None:
    directory, _ = load_record(Path(args.workspace).resolve(), args.study)
    _, run = load_run(directory, args.run)
    value = validate_contrast(
        read_json(Path(args.input), "contraste"),
        run,
        directory=directory,
        study_id=args.study,
    )
    artifact = {
        **value,
        "study_id": args.study,
        "helper_boundary": "records_observed_or_controlled_receipt_without_semantic_certification",
        "notice": NOTICE,
    }
    artifact["artifact_sha256"] = digest_json(artifact)
    contrasts = run_path(directory, args.run) / "contrasts"
    if contrasts.is_symlink():
        raise ValueError("Pasta de contrastes não pode ser link simbólico")
    path = contrasts / f"{value['contrast_id']}.json"
    write_exclusive(path, artifact)
    print(json.dumps(artifact, ensure_ascii=False))


def load_contrast_artifact(
    path: Path,
    *,
    directory: Path,
    expected_study_id: str,
    expected_run_id: str,
    expected_run_sha256: str,
) -> dict[str, Any]:
    expected_root = run_path(directory, expected_run_id) / "contrasts"
    resolved = path.resolve()
    if path.is_symlink() or not path.is_file() or resolved.parent != expected_root.resolve():
        raise ValueError("Contraste deve ocupar o caminho canônico da mesma execução")
    artifact = read_json(path, "contraste Consensus")
    contrast_id = identifier(artifact.get("contrast_id"), "contrast_id")
    if resolved != (expected_root / f"{contrast_id}.json").resolve():
        raise ValueError("Nome do artefato de contraste diverge da identidade")
    expected_hash = artifact.get("artifact_sha256")
    unsigned = dict(artifact)
    unsigned.pop("artifact_sha256", None)
    if expected_hash != digest_json(unsigned):
        raise ValueError("Contraste Consensus diverge de seu hash")
    if artifact.get("study_id") != expected_study_id:
        raise ValueError("Contraste Consensus pertence a outro estudo")
    _, run = load_run(directory, expected_run_id)
    if run["artifact_sha256"] != expected_run_sha256:
        raise ValueError("Coleta-base do corpus diverge do contraste")
    source = dict(unsigned)
    for generated in (
        "exclusive_works",
        "selected_exclusive_works",
        "snowball_manifest",
        "study_id",
        "helper_boundary",
        "notice",
    ):
        source.pop(generated, None)
    validated = validate_contrast(
        source, run, directory=directory, study_id=expected_study_id
    )
    rebuilt = {
        **validated,
        "study_id": expected_study_id,
        "helper_boundary": "records_observed_or_controlled_receipt_without_semantic_certification",
        "notice": NOTICE,
    }
    if rebuilt != unsigned:
        raise ValueError("Contraste diverge das identidades ou decisões revalidadas")
    return artifact


def command_show(args: argparse.Namespace) -> None:
    directory, _ = load_record(Path(args.workspace).resolve(), args.study)
    runs_root = federation_root(directory) / "runs"
    if args.run:
        _, selected = load_run(directory, args.run)
    else:
        paths = sorted(runs_root.glob("*/run.json"), key=lambda path: path.stat().st_mtime)
        if not paths:
            raise ValueError("O estudo não possui coleta multibase")
        _, selected = load_run(directory, paths[-1].parent.name)
    print(json.dumps(selected, ensure_ascii=False))


def add_federation_commands(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    running = subparsers.add_parser("run")
    running.add_argument("--workspace", required=True)
    running.add_argument("--study", required=True)
    running.add_argument("--protocol", required=True)
    running.set_defaults(handler=command_run)

    ranking = subparsers.add_parser("rank")
    ranking.add_argument("--workspace", required=True)
    ranking.add_argument("--study", required=True)
    ranking.add_argument("--run", required=True)
    ranking.add_argument("--input", required=True)
    ranking.set_defaults(handler=command_rank)

    contrasting = subparsers.add_parser("contrast")
    contrasting.add_argument("--workspace", required=True)
    contrasting.add_argument("--study", required=True)
    contrasting.add_argument("--run", required=True)
    contrasting.add_argument("--input", required=True)
    contrasting.set_defaults(handler=command_contrast)

    showing = subparsers.add_parser("show")
    showing.add_argument("--workspace", required=True)
    showing.add_argument("--study", required=True)
    showing.add_argument("--run")
    showing.set_defaults(handler=command_show)


def add_commands(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Adiciona o grupo ``federation`` a um parser hospedeiro."""

    group = subparsers.add_parser(
        "federation", description="Executa e registra busca multibase configurável."
    )
    add_federation_commands(
        group.add_subparsers(dest="federation_command", required=True)
    )


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        description="Executa coleta multibase e registra ordenação e contraste."
    )
    add_federation_commands(root.add_subparsers(dest="command", required=True))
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
