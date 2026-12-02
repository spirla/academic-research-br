import argparse
import hashlib
import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import parse_qs, urlparse

import pytest

from academic_research import federation


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def run_cli(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(PROJECT_ROOT)
    return subprocess.run(
        [sys.executable, "-m", "academic_research.federation", *args],
        cwd=cwd or PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
        env=environment,
    )


def open_study(workspace: Path) -> str:
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "academic_research",
            "open",
            "--workspace",
            str(workspace),
            "--idea",
            "[CASO SINTÉTICO] Comparar práticas de revisão científica.",
            "--mode",
            "gerenciada",
        ],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return str(json.loads(result.stdout)["study_id"])


class SearchHandler(BaseHTTPRequestHandler):
    requests: list[dict[str, Any]] = []

    def do_GET(self) -> None:  # noqa: N802 - assinatura da stdlib
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        payload: dict[str, Any]
        self.__class__.requests.append({"path": parsed.path, "query": query})
        if parsed.path == "/repositorio-a":
            payload = {
                "records": [
                    {
                        "id": "a-1",
                        "title": "Revisão científica assistida",
                        "doi": "10.1234/EXAMPLE.1",
                        "language": "pt",
                        "year": 2025,
                        "authors": [{"name": "Autora Um"}],
                        "citations": 2,
                        "version": "published",
                        "url": "https://publicacao.example/10.1234/example.1",
                    }
                ]
            }
        elif parsed.path == "/arquivo-b":
            payload = {
                "items": [
                    {
                        "key": "b-9",
                        "name": "AI-assisted scientific review",
                        "doi_value": "https://doi.org/10.1234/example.1",
                        "lang": "en",
                        "published": 2025,
                        "creators": [{"display": "Author One"}],
                        "landing": "https://outro.example/work/b-9",
                        "record_kind": "translation",
                    }
                ]
            }
        elif parsed.path == "/paged":
            page = (
                int(query["offset"][0]) + 1
                if "offset" in query
                else int(query.get("page", ["1"])[0])
            )
            records = []
            if page in {1, 2}:
                records = [
                    {
                        "id": f"page-{page}",
                        "title": f"Resultado relevante da página {page}",
                        "doi": f"10.9999/page.{page}",
                        "language": "pt" if page == 1 else "en",
                        "year": 2026,
                        "authors": [{"name": "Autoria Sintética"}],
                        "citations": None,
                        "url": f"https://publicacao.example/page/{page}",
                        "version": "published",
                    }
                ]
            payload = {"records": records}
        elif parsed.path in {"/cursor-cycle", "/cursor-limit"}:
            cursor = query.get("cursor", ["*"])[0]
            serial = 1 if cursor == "*" else 2
            next_cursor = "next" if parsed.path == "/cursor-cycle" else f"next-{serial}"
            payload = {
                "records": [
                    {
                        "id": f"cursor-{serial}",
                        "title": f"Resultado por cursor {serial}",
                        "doi": f"10.9999/cursor.{serial}",
                        "language": "en",
                        "year": 2026,
                        "authors": [{"name": "Autoria Sintética"}],
                        "citations": serial,
                        "version": "published",
                    }
                ],
                "meta": {"next": next_cursor},
            }
        elif parsed.path == "/mixed":
            if "AI-assisted" in query.get("query", [""])[0]:
                self.send_response(503)
                self.end_headers()
                return
            payload = {
                "items": [
                    {
                        "key": "mixed-1",
                        "name": "Resultado parcial preservado",
                        "doi_value": "10.9999/mixed.1",
                        "lang": "pt",
                        "published": 2026,
                        "creators": [{"display": "Autoria Sintética"}],
                        "record_kind": "published",
                    }
                ]
            }
        else:
            self.send_response(500)
            self.end_headers()
            return
        body = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        return


@pytest.fixture
def search_server() -> Iterator[str]:
    SearchHandler.requests = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), SearchHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        thread.join()


def field(path: list[str | int], **extra: object) -> dict[str, object]:
    return {"path": path, **extra}


def protocol(base_url: str) -> dict[str, Any]:
    common_catalog = {
        "provenance": "official",
        "installation_status": "not_applicable",
        "connection_status": "not_tested",
        "observed_at": "2026-09-13T12:00:00+00:00",
        "documentation_url": "https://docs.example/api",
        "prerequisites": [],
        "license_note": "Metadados públicos no caso controlado.",
    }
    queries = [
        {
            "query_id": "q-pt",
            "query_language": "pt",
            "publication_language_targets": ["pt"],
            "query": "revisão científica assistida",
            "filters": {"from_year": 2020},
            "parameters": {"language": "pt"},
        },
        {
            "query_id": "q-en",
            "query_language": "en",
            "publication_language_targets": ["en"],
            "query": "AI-assisted scientific review",
            "filters": {"from_year": 2020},
            "parameters": {"language": "en"},
        },
    ]
    return {
        "schema_version": 2,
        "protocol_id": "protocol-synthetic-multibase",
        "case": "synthetic_multibase_http",
        "study_context": {
            "area_or_object": "metodologia científica",
            "question": "Como a assistência afeta a revisão?",
        },
        "criteria": {
            "version": "criteria-1",
            "ordering_dimensions": [
                "pertinence",
                "examined_contribution_quality",
                "contextual_influence",
            ],
            "weights": None,
            "note": "A ordenação depende de exame acadêmico posterior.",
        },
        "sources": [
            {
                "source_id": "repositorio-verde",
                "label": "Repositório Verde",
                "catalog": dict(common_catalog),
                "route": {
                    "kind": "http_json",
                    "endpoint": f"{base_url}/repositorio-a",
                    "allowed_origins": [base_url],
                    "query_parameter": "search",
                    "fixed_parameters": {"rows": 5},
                    "timeout_seconds": 5,
                    "max_bytes": 100_000,
                    "max_pages": 1,
                    "mapping": {
                        "items_path": ["records"],
                        "fields": {
                            "remote_id": field(["id"]),
                            "title": field(["title"]),
                            "doi": field(["doi"]),
                            "publication_language": field(["language"]),
                            "publication_year": field(["year"]),
                            "authors": field(["authors"], each_path=["name"]),
                            "citation_count": field(["citations"]),
                            "official_url": field(["url"]),
                            "version_kind": field(["version"]),
                        },
                    },
                },
                "queries": queries,
            },
            {
                "source_id": "arquivo-azul",
                "label": "Arquivo Azul",
                "catalog": dict(common_catalog),
                "route": {
                    "kind": "http_json",
                    "endpoint": f"{base_url}/arquivo-b",
                    "allowed_origins": [base_url],
                    "query_parameter": "query",
                    "fixed_parameters": {"per_page": 5},
                    "timeout_seconds": 5,
                    "max_bytes": 100_000,
                    "max_pages": 1,
                    "mapping": {
                        "items_path": ["items"],
                        "fields": {
                            "remote_id": field(["key"]),
                            "title": field(["name"]),
                            "doi": field(["doi_value"]),
                            "publication_language": field(["lang"]),
                            "publication_year": field(["published"]),
                            "authors": field(
                                ["creators"], each_path=["display"]
                            ),
                            "citation_count": field(["missing"]),
                            "official_url": field(["landing"]),
                            "version_kind": field(["record_kind"]),
                        },
                    },
                },
                "queries": queries,
            },
            {
                "source_id": "base-institucional",
                "label": "Base institucional informada",
                "catalog": {
                    **common_catalog,
                    "installation_status": "not_observed",
                    "connection_status": "prerequisite_pending",
                    "prerequisites": ["sessão institucional ainda não observada"],
                },
                "route": {
                    "kind": "pending",
                    "channel": "browser",
                    "reason": "acesso institucional pendente",
                },
                "queries": queries,
            },
        ],
    }


def write_json(path: Path, value: object) -> Path:
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    return path


def execute_run(tmp_path: Path, search_server: str) -> tuple[str, dict[str, Any]]:
    study_id = open_study(tmp_path)
    input_path = write_json(tmp_path / "protocol.json", protocol(search_server))
    outside = tmp_path / "outside"
    outside.mkdir()
    result = run_cli(
        "run",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--protocol",
        str(input_path),
        cwd=outside,
    )
    assert result.returncode == 0, result.stderr
    return study_id, json.loads(result.stdout)


def test_executa_fontes_configuradas_preserva_brutos_e_expoe_pendencia(
    tmp_path: Path, search_server: str
) -> None:
    study_id, output = execute_run(tmp_path, search_server)

    assert output["schema_version"] == 2
    assert output["collection_status"] == "complete_with_pending"
    reports = {item["source_id"]: item for item in output["source_reports"]}
    assert set(reports) == {
        "repositorio-verde",
        "arquivo-azul",
        "base-institucional",
    }
    assert reports["repositorio-verde"]["status"] == "executed_with_results"
    assert reports["arquivo-azul"]["status"] == "executed_with_results"
    assert reports["base-institucional"]["status"] == "prerequisite_pending"
    assert len(reports["base-institucional"]["attempts"]) == 2
    assert all(
        item["status"] == "pending"
        for item in reports["base-institucional"]["attempts"]
    )

    assert {request["query"]["search"][0] for request in SearchHandler.requests if request["path"] == "/repositorio-a"} == {
        "revisão científica assistida",
        "AI-assisted scientific review",
    }
    assert len(output["occurrences"]) == 4
    assert len(output["works"]) == 1
    work = output["works"][0]
    assert work["identity"]["doi"] == "10.1234/example.1"
    assert {origin["source_id"] for origin in work["origins"]} == {
        "repositorio-verde",
        "arquivo-azul",
    }
    assert {item["version_kind"] for item in work["versions"]} == {
        "published",
        "translation",
    }
    assert any(item["citation_metric"] is None for item in output["occurrences"])
    assert all(item["raw_snapshot"]["sha256"] for item in output["occurrences"])
    run_dir = (
        tmp_path / "estudos" / study_id / "federation" / "runs" / output["run_id"]
    )
    assert (run_dir / "run.json").is_file()
    assert len(list((run_dir / "raw").rglob("*.json"))) == 4
    assert "não certifica pertinência" in output["notice"]


def test_ordenacao_recebe_julgamento_comparativo_e_nao_usa_citacao_como_nota(
    tmp_path: Path, search_server: str
) -> None:
    study_id, run = execute_run(tmp_path, search_server)
    work_id = run["works"][0]["work_id"]
    version_ids = [item["version_id"] for item in run["works"][0]["versions"]]
    occurrence_ids = [item["occurrence_id"] for item in run["occurrences"]]
    ranking = {
        "schema_version": 1,
        "ranking_id": "ranking-synthetic-1",
        "run_id": run["run_id"],
        "run_sha256": run["artifact_sha256"],
        "criteria_version": "criteria-1",
        "assessed_at": "2026-09-13T13:00:00+00:00",
        "assessment_origin": {
            "kind": "model_assessment",
            "identifier": "synthetic-test-assessment",
            "synthetic": True,
        },
        "items": [
            {
                "work_id": work_id,
                "position": 1,
                "eligibility": "eligible",
                "priority": "core",
                "access": "unknown",
                "selection_status": "selected",
                "selected_version_ids": version_ids,
                "roles": ["base conceitual"],
                "pertinence": {
                    "status": "examined",
                    "basis": "O título e os metadados tratam diretamente do objeto sintético.",
                    "evidence_occurrence_ids": occurrence_ids,
                },
                "contribution_quality": {
                    "status": "provisional",
                    "basis": "Somente metadados foram consultados; qualidade integral segue pendente.",
                    "evidence_occurrence_ids": occurrence_ids,
                },
                "influence": {
                    "status": "contextualized",
                    "basis": "A contagem observada é contextual e não decidiu a posição.",
                    "evidence_occurrence_ids": occurrence_ids,
                    "metrics": [
                        {
                            "source_id": "repositorio-verde",
                            "count": 2,
                            "observed_at": "2026-09-13T13:00:00+00:00",
                            "context": "Contagem fornecida pela fonte no momento da consulta.",
                            "comparison_limit": "Sem normalização por campo ou idade.",
                        }
                    ],
                },
                "comparative_justification": "Única obra reconciliada; prioridade provisória até leitura integral e contraste.",
            }
        ],
    }
    ranking_path = write_json(tmp_path / "ranking.json", ranking)
    result = run_cli(
        "rank",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--run",
        run["run_id"],
        "--input",
        str(ranking_path),
    )
    assert result.returncode == 0, result.stderr
    ordered = json.loads(result.stdout)
    assert ordered["reading_order"][0]["work_id"] == work_id
    assert ordered["reading_order"][0]["position"] == 1
    assert ordered["selected_works"][0]["selected_version_ids"] == version_ids
    assert ordered["method"] == "explicit_academic_assessment"

    ranking["ranking_id"] = "ranking-synthetic-invalid-version"
    ranking["items"][0]["selected_version_ids"] = ["version-unknown"]
    write_json(ranking_path, ranking)
    invalid = run_cli(
        "rank",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--run",
        run["run_id"],
        "--input",
        str(ranking_path),
    )
    assert invalid.returncode == 2
    assert "versão desconhecida" in invalid.stderr


def test_contraste_exige_snowball_concluido_e_nao_chama_sobreposicao_de_validacao(
    tmp_path: Path, search_server: str
) -> None:
    study_id, run = execute_run(tmp_path, search_server)
    work_id = run["works"][0]["work_id"]
    contrast = {
        "schema_version": 1,
        "contrast_id": "contrast-synthetic-1",
        "run_id": run["run_id"],
        "run_sha256": run["artifact_sha256"],
        "recorded_at": "2026-09-13T14:00:00+00:00",
        "snowball": {
            "status": "not_completed",
            "layer_count": 0,
            "artifact_path": None,
            "sha256": None,
        },
        "consensus": {
            "status": "not_executed",
            "reason": "A etapa de uma camada ainda não terminou.",
            "capability_observation": {
                "observed_at": "2026-09-13T14:00:00+00:00",
                "method": "host_inventory",
                "tools": [],
            },
        },
        "matches": [],
        "exclusive_candidates": [],
        "corpus_exclusive_work_ids": [work_id],
        "divergences": [],
    }
    path = write_json(tmp_path / "contrast.json", contrast)
    blocked = run_cli(
        "contrast",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--run",
        run["run_id"],
        "--input",
        str(path),
    )
    assert blocked.returncode == 2
    assert "snowball de uma camada" in blocked.stderr

    snowball = tmp_path / "snowball.json"
    snowball.write_text('{"schema_version":1,"layer_count":1}', encoding="utf-8")
    contrast["snowball"] = {
        "status": "completed",
        "layer_count": 1,
        "artifact_path": str(snowball),
        "sha256": hashlib.sha256(snowball.read_bytes()).hexdigest(),
    }
    contrast["consensus"] = {
        "status": "performed_controlled",
        "reason": "Contraste controlado; não representa serviço real.",
        "capability_observation": {
            "observed_at": "2026-09-13T14:01:00+00:00",
            "method": "controlled_fixture",
            "tools": [],
        },
    }
    contrast["matches"] = [
        {
            "candidate_id": "consensus-synthetic-1",
            "work_id": work_id,
            "basis": "DOI idêntico no caso controlado.",
            "independent_confirmation": False,
        }
    ]
    write_json(path, contrast)
    recorded = run_cli(
        "contrast",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--run",
        run["run_id"],
        "--input",
        str(path),
    )
    assert recorded.returncode == 2
    assert "mesma execução" in recorded.stderr


def test_falha_de_uma_fonte_permanece_no_relatorio(tmp_path: Path, search_server: str) -> None:
    study_id = open_study(tmp_path)
    value = protocol(search_server)
    value["sources"][1]["route"]["endpoint"] = f"{search_server}/falha"
    path = write_json(tmp_path / "failure.json", value)
    result = run_cli(
        "run",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--protocol",
        str(path),
    )
    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)
    report = next(item for item in output["source_reports"] if item["source_id"] == "arquivo-azul")
    assert report["status"] == "failed"
    assert len(report["attempts"]) == 2
    assert all(item["status"] == "failed" for item in report["attempts"])


def test_sucesso_de_uma_consulta_nao_oculta_falha_da_outra(
    tmp_path: Path, search_server: str
) -> None:
    study_id = open_study(tmp_path)
    value = protocol(search_server)
    value["sources"] = [value["sources"][1]]
    value["sources"][0]["route"]["endpoint"] = f"{search_server}/mixed"
    path = write_json(tmp_path / "partial.json", value)
    result = run_cli(
        "run", "--workspace", str(tmp_path), "--study", study_id, "--protocol", str(path)
    )
    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)
    assert output["collection_status"] == "partial_failure"
    assert output["source_reports"][0]["status"] == "partial_failure"
    assert {item["status"] for item in output["source_reports"][0]["attempts"]} == {
        "results",
        "failed",
    }
    assert len(output["works"]) == 1


def test_paginacao_por_pagina_preserva_segundo_lote_e_fim_explicito(
    tmp_path: Path, search_server: str
) -> None:
    study_id = open_study(tmp_path)
    value = protocol(search_server)
    value["sources"] = [value["sources"][0]]
    route = value["sources"][0]["route"]
    route["endpoint"] = f"{search_server}/paged"
    route["max_pages"] = 3
    route["pagination"] = {"kind": "page", "parameter": "page", "start": 1, "step": 1}
    path = write_json(tmp_path / "paged.json", value)
    result = run_cli(
        "run", "--workspace", str(tmp_path), "--study", study_id, "--protocol", str(path)
    )
    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)
    assert len(output["works"]) == 2
    attempts = output["source_reports"][0]["attempts"]
    assert all(item["pagination"]["completion"] == "exhausted_empty_page" for item in attempts)
    assert all(item["pagination"]["pages_retrieved"] == 3 for item in attempts)
    run_dir = tmp_path / "estudos" / study_id / "federation" / "runs" / output["run_id"]
    assert len(list((run_dir / "raw").rglob("*.json"))) == 6

    value["protocol_id"] = "protocol-synthetic-offset"
    route["pagination"] = {
        "kind": "offset",
        "parameter": "offset",
        "start": 0,
        "step": 1,
    }
    offset_path = write_json(tmp_path / "offset.json", value)
    offset = run_cli(
        "run", "--workspace", str(tmp_path), "--study", study_id, "--protocol", str(offset_path)
    )
    assert offset.returncode == 0, offset.stderr
    offset_output = json.loads(offset.stdout)
    assert len(offset_output["works"]) == 2
    assert all(
        item["pagination"]["kind"] == "offset"
        and item["pagination"]["completion"] == "exhausted_empty_page"
        for item in offset_output["source_reports"][0]["attempts"]
    )


def test_cursor_registra_ciclo_e_limite_sem_omitir_resultados(
    tmp_path: Path, search_server: str
) -> None:
    study_id = open_study(tmp_path)
    value = protocol(search_server)
    value["sources"] = [value["sources"][0]]
    route = value["sources"][0]["route"]
    route["endpoint"] = f"{search_server}/cursor-cycle"
    route["max_pages"] = 4
    route["pagination"] = {
        "kind": "cursor",
        "parameter": "cursor",
        "initial": "*",
        "next_path": ["meta", "next"],
    }
    cycle_path = write_json(tmp_path / "cursor-cycle.json", value)
    cycle = run_cli(
        "run", "--workspace", str(tmp_path), "--study", study_id, "--protocol", str(cycle_path)
    )
    assert cycle.returncode == 0, cycle.stderr
    cycle_output = json.loads(cycle.stdout)
    assert cycle_output["collection_status"] == "partial_failure"
    assert all(
        "Ciclo de cursor" in item["error"]
        for item in cycle_output["source_reports"][0]["attempts"]
    )
    assert len(cycle_output["works"]) == 2

    value["protocol_id"] = "protocol-synthetic-cursor-limit"
    route["endpoint"] = f"{search_server}/cursor-limit"
    route["max_pages"] = 2
    limit_path = write_json(tmp_path / "cursor-limit.json", value)
    limited = run_cli(
        "run", "--workspace", str(tmp_path), "--study", study_id, "--protocol", str(limit_path)
    )
    assert limited.returncode == 0, limited.stderr
    limited_output = json.loads(limited.stdout)
    assert all(
        item["pagination"]["completion"] == "limit_reached"
        for item in limited_output["source_reports"][0]["attempts"]
    )


def test_show_e_rank_rejeitam_snapshot_bruto_ou_protocolo_corrompido(
    tmp_path: Path, search_server: str
) -> None:
    study_id, run = execute_run(tmp_path, search_server)
    run_dir = tmp_path / "estudos" / study_id / "federation" / "runs" / run["run_id"]
    raw_path = next((run_dir / "raw").rglob("*.json"))
    original_raw = raw_path.read_bytes()
    raw_path.write_bytes(b"{}")
    shown = run_cli(
        "show", "--workspace", str(tmp_path), "--study", study_id, "--run", run["run_id"]
    )
    assert shown.returncode == 2
    assert "Snapshot bruto diverge" in shown.stderr

    raw_path.write_bytes(original_raw)
    protocol_path = run_dir / "protocol.json"
    protocol_path.write_text("{}", encoding="utf-8")
    ranked = run_cli(
        "rank",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--run",
        run["run_id"],
        "--input",
        str(tmp_path / "unused.json"),
    )
    assert ranked.returncode == 2
    assert "Snapshot do protocolo multibase diverge" in ranked.stderr


def test_redirecionamento_fora_da_origem_e_bloqueado_antes_do_destino(
    tmp_path: Path,
) -> None:
    class SinkHandler(BaseHTTPRequestHandler):
        received = 0

        def do_GET(self) -> None:  # noqa: N802
            self.__class__.received += 1
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"records":[]}')

        def log_message(self, format: str, *args: object) -> None:
            return

    sink = ThreadingHTTPServer(("127.0.0.1", 0), SinkHandler)
    sink_thread = threading.Thread(target=sink.serve_forever, daemon=True)
    sink_thread.start()
    sink_url = f"http://127.0.0.1:{sink.server_port}"

    class RedirectHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            self.send_response(302)
            self.send_header("Location", f"{sink_url}/must-not-receive")
            self.end_headers()

        def log_message(self, format: str, *args: object) -> None:
            return

    redirect = ThreadingHTTPServer(("127.0.0.1", 0), RedirectHandler)
    redirect_thread = threading.Thread(target=redirect.serve_forever, daemon=True)
    redirect_thread.start()
    redirect_url = f"http://127.0.0.1:{redirect.server_port}"
    try:
        study_id = open_study(tmp_path)
        value = protocol(redirect_url)
        value["sources"] = [value["sources"][0]]
        value["sources"][0]["route"]["endpoint"] = f"{redirect_url}/start"
        value["sources"][0]["route"]["allowed_origins"] = [redirect_url]
        path = write_json(tmp_path / "redirect.json", value)
        result = run_cli(
            "run",
            "--workspace",
            str(tmp_path),
            "--study",
            study_id,
            "--protocol",
            str(path),
        )
        assert result.returncode == 0, result.stderr
        output = json.loads(result.stdout)
        assert output["collection_status"] == "partial_failure"
        assert all(
            "Redirecionamento saiu" in item["error"]
            for item in output["source_reports"][0]["attempts"]
        )
        assert SinkHandler.received == 0
    finally:
        redirect.shutdown()
        sink.shutdown()
        redirect_thread.join()
        sink_thread.join()


def test_registros_sem_identificador_nao_sao_fundidos_por_heuristica(
    tmp_path: Path, search_server: str
) -> None:
    study_id = open_study(tmp_path)
    value = protocol(search_server)
    value["sources"] = value["sources"][:2]
    for source in value["sources"]:
        source["route"]["mapping"]["fields"]["doi"] = {"path": ["absent"]}
    path = write_json(tmp_path / "ambiguous-identities.json", value)
    result = run_cli(
        "run",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--protocol",
        str(path),
    )
    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)
    assert len(output["works"]) == 2
    assert {item["identity"]["kind"] for item in output["works"]} == {
        "source_record"
    }


def test_add_commands_e_parser_publico() -> None:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="group", required=True)
    federation.add_commands(subparsers)
    args = parser.parse_args(["federation", "show", "--workspace", "/tmp/w", "--study", "estudo-00000000-0000-0000-0000-000000000000"])
    assert args.group == "federation"
    assert args.federation_command == "show"
