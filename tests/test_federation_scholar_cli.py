import copy
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from academic_research import federation


PROJECT_ROOT = Path(__file__).resolve().parents[1]
COLLECTED_AT = "2026-09-16T10:00:00-03:00"


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(PROJECT_ROOT)
    return subprocess.run(
        [sys.executable, "-m", "academic_research.federation", *args],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
        env=environment,
    )


def open_study(workspace: Path) -> str:
    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(PROJECT_ROOT)
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "academic_research",
            "open",
            "--workspace",
            str(workspace),
            "--idea",
            "[CASO SINTÉTICO] Cooperação judicial e busca em base acadêmica.",
            "--mode",
            "gerenciada",
        ],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
        env=environment,
    )
    assert result.returncode == 0, result.stderr
    return str(json.loads(result.stdout)["study_id"])


def write_json(path: Path, value: object) -> Path:
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    return path


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


QUERIES = [
    {
        "query_id": "scholar-pt",
        "query_language": "pt",
        "publication_language_targets": ["pt"],
        "query": "cooperação judicial sintética",
        "filters": {},
        "parameters": {"hl": "pt-BR"},
    },
    {
        "query_id": "scholar-en",
        "query_language": "en",
        "publication_language_targets": ["en"],
        "query": "synthetic judicial cooperation",
        "filters": {},
        "parameters": {"hl": "en"},
    },
]


def result(query: str, page: int, position: int, **extra: object) -> dict[str, object]:
    base: dict[str, object] = {
        "query": query,
        "page": page,
        "position": position,
        "title": f"Resultado sintético {page}.{position}",
        "url": f"https://publicacao.example/{page}/{position}",
        "byline": "A Autora - Revista Sintética, 2024 - publicacao.example",
        "snippet": "Trecho exibido na página de resultados.",
        "cited_by": 3,
        "full_text_link": None,
        "cluster_id": f"cluster-{page}-{position}",
        "collected_at": COLLECTED_AT,
    }
    base.update(extra)
    return base


def scholar_results() -> list[dict[str, object]]:
    return [
        result(
            "cooperação judicial sintética",
            1,
            1,
            title="[PDF][PDF] Cooperação Judicial Sintética",
            cluster_id="111",
            cited_by=12,
        ),
        result("cooperação judicial sintética", 1, 2, cluster_id=None, title="Estudo sem cluster"),
        result("cooperação judicial sintética", 2, 1, cluster_id="222", cited_by=None),
        result(
            "synthetic judicial cooperation",
            1,
            1,
            title="[HTML] Estudo  sem   cluster",
            cluster_id=None,
        ),
    ]


def observed_source(tmp_path: Path) -> dict[str, Any]:
    payload = {
        "results": [
            {"id": "W1", "title": "Cooperação judicial sintética", "doi": "10.5555/synthetic.1"},
            {"id": "W2", "title": "Outro registro", "doi": "10.5555/synthetic.2"},
        ]
    }
    responses = {}
    for query in QUERIES:
        path = write_json(tmp_path / f"observed-{query['query_id']}.json", payload)
        responses[f"base-{query['query_id']}"] = {
            "path": str(path),
            "sha256": sha256(path),
            "observed_at": COLLECTED_AT,
            "tool": "synthetic_metadata_tool",
            "parameters": {"search": query["query"]},
        }
    return {
        "source_id": "base-metadados",
        "label": "Base de metadados sintética",
        "catalog": {
            "provenance": "unspecified",
            "installation_status": "observed_available",
            "connection_status": "tested_available",
            "observed_at": COLLECTED_AT,
            "prerequisites": [],
            "license_note": "Caso sintético.",
        },
        "route": {
            "kind": "observed_json",
            "responses": responses,
            "mapping": {
                "items_path": ["results"],
                "fields": {
                    "remote_id": {"path": ["id"]},
                    "title": {"path": ["title"]},
                    "doi": {"path": ["doi"]},
                },
            },
        },
        "queries": [
            {**query, "query_id": f"base-{query['query_id']}"} for query in QUERIES
        ],
    }


def scholar_source(tmp_path: Path, results: list[dict[str, object]]) -> dict[str, Any]:
    snapshot = write_json(tmp_path / "scholar-snapshot.json", results)
    return {
        "source_id": "google-scholar",
        "label": "Google Scholar",
        "catalog": {
            "provenance": "official",
            "installation_status": "observed_available",
            "connection_status": "tested_available",
            "observed_at": COLLECTED_AT,
            "documentation_url": "https://scholar.google.com/",
            "prerequisites": ["navegador do pesquisador com Claude in Chrome"],
            "license_note": "Consulta pela interface pública, sem API.",
        },
        "route": {
            "kind": "browser",
            "channel": "claude_in_chrome",
            "max_pages": 2,
            "results_per_page": 10,
            "snapshot": {
                "path": str(snapshot),
                "sha256": sha256(snapshot),
                "collected_at": COLLECTED_AT,
                "tool": "javascript_tool",
            },
            "query_log": {
                "scholar-pt": {
                    "pages_visited": 2,
                    "completion": "depth_reached",
                    "observed_at": COLLECTED_AT,
                },
                "scholar-en": {
                    "pages_visited": 1,
                    "completion": "results_exhausted",
                    "observed_at": COLLECTED_AT,
                },
            },
            "doi_resolutions": [
                {
                    "result_key": "cluster:111",
                    "doi": "https://doi.org/10.5555/SYNTHETIC.1",
                    "resolved_via": "base-metadados",
                    "matched_record": "W1",
                    "resolved_at": COLLECTED_AT,
                    "match": {"title": True, "first_author": True, "year": True},
                }
            ],
        },
        "queries": copy.deepcopy(QUERIES),
    }


def protocol(tmp_path: Path, scholar: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": 2,
        "protocol_id": "protocol-synthetic-scholar",
        "case": "synthetic_scholar_browser",
        "study_context": {
            "area_or_object": "cooperação judicial",
            "question": "Como a literatura trata a cooperação judicial?",
        },
        "criteria": {
            "version": "criteria-1",
            "ordering_dimensions": [
                "pertinence",
                "examined_contribution_quality",
                "contextual_influence",
            ],
            "weights": None,
            "note": "Ordenação posterior ao exame acadêmico.",
        },
        "sources": [observed_source(tmp_path), scholar],
    }


def execute(tmp_path: Path, scholar: dict[str, Any]) -> tuple[str, subprocess.CompletedProcess[str]]:
    study_id = open_study(tmp_path)
    path = write_json(tmp_path / "protocol.json", protocol(tmp_path, scholar))
    return study_id, run_cli(
        "run", "--workspace", str(tmp_path), "--study", study_id, "--protocol", str(path)
    )


def test_scholar_por_navegador_soma_se_a_outra_base_e_cruza_por_doi_forte(tmp_path: Path) -> None:
    study_id, result_process = execute(tmp_path, scholar_source(tmp_path, scholar_results()))
    assert result_process.returncode == 0, result_process.stderr
    run = json.loads(result_process.stdout)

    assert run["collection_status"] == "complete"
    reports = {report["source_id"]: report for report in run["source_reports"]}
    assert set(reports) == {"base-metadados", "google-scholar"}
    scholar = reports["google-scholar"]
    assert scholar["route_kind"] == "browser"
    assert scholar["status"] == "executed_with_results"
    attempts = {attempt["query_id"]: attempt for attempt in scholar["attempts"]}
    assert attempts["scholar-pt"]["query_language"] == "pt"
    assert attempts["scholar-en"]["query_language"] == "en"
    assert attempts["scholar-pt"]["pagination"]["completion"] == "depth_reached"
    assert [page["result_count"] for page in attempts["scholar-pt"]["pages"]] == [2, 1]

    raw = attempts["scholar-pt"]["pages"][0]["raw_snapshot"]
    stored = tmp_path / "estudos" / study_id / "federation" / "runs" / run["run_id"] / raw["relative_path"]
    assert sha256(stored) == raw["sha256"] == sha256(tmp_path / "scholar-snapshot.json")

    scholar_occurrences = [item for item in run["occurrences"] if item["source_id"] == "google-scholar"]
    first = next(item for item in scholar_occurrences if item["browser_result"]["cluster_id"] == "111")
    assert first["identity_key"] == "doi:10.5555/synthetic.1"
    assert first["browser_result"]["normalized_title"] == "cooperacao judicial sintetica"
    assert first["citation_metric"]["count"] == 12
    assert first["canonical_reference"]["download_url"] is None
    unresolved = next(item for item in scholar_occurrences if item["browser_result"]["cluster_id"] == "222")
    assert unresolved["citation_metric"] is None
    assert unresolved["identity_key"] == "source:google-scholar:cluster:222"

    shared_work = next(
        work for work in run["works"] if work["identity"]["doi"] == "10.5555/synthetic.1"
    )
    assert {origin["source_id"] for origin in shared_work["origins"]} == {
        "base-metadados",
        "google-scholar",
    }
    no_cluster = [
        work
        for work in run["works"]
        if {origin["query_id"] for origin in work["origins"]} == {"scholar-pt", "scholar-en"}
    ]
    assert len(no_cluster) == 1
    no_cluster_keys = {
        item["browser_result"]["result_key"]
        for item in scholar_occurrences
        if item["browser_result"]["cluster_id"] is None
    }
    assert no_cluster_keys == {"title:estudo sem cluster"}

    summary = run["cross_source_summary"]
    assert summary["independent_confirmation"] is False
    assert summary["sources"]["google-scholar"] == {
        "occurrences": 4,
        "works": 3,
        "shared_works": 1,
        "exclusive_works": 2,
    }
    assert summary["sources"]["base-metadados"]["exclusive_works"] == 1

    shown = run_cli("show", "--workspace", str(tmp_path), "--study", study_id, "--run", run["run_id"])
    assert shown.returncode == 0, shown.stderr
    stored.write_text("[]", encoding="utf-8")
    corrupted = run_cli("show", "--workspace", str(tmp_path), "--study", study_id, "--run", run["run_id"])
    assert corrupted.returncode == 2
    assert "Snapshot bruto diverge" in corrupted.stderr


def test_captcha_encerra_consulta_como_pendencia_sem_ocultar_resultados(tmp_path: Path) -> None:
    results = [item for item in scholar_results() if item["page"] == 1]
    scholar = scholar_source(tmp_path, results)
    scholar["route"]["query_log"]["scholar-pt"] = {
        "pages_visited": 1,
        "completion": "blocked_captcha",
        "observed_at": COLLECTED_AT,
        "note": "CAPTCHA na página 2; coleta interrompida.",
    }
    study_id, process = execute(tmp_path, scholar)
    assert process.returncode == 0, process.stderr
    run = json.loads(process.stdout)
    report = next(item for item in run["source_reports"] if item["source_id"] == "google-scholar")
    attempts = {attempt["query_id"]: attempt for attempt in report["attempts"]}
    assert attempts["scholar-pt"]["status"] == "blocked_partial"
    assert attempts["scholar-pt"]["result_count"] == 2
    assert attempts["scholar-pt"]["pending_note"].startswith("CAPTCHA")
    assert report["status"] == "partial_pending"
    assert run["collection_status"] == "complete_with_pending"


def test_scholar_nao_coletado_permanece_no_plano_como_pendencia(tmp_path: Path) -> None:
    scholar = scholar_source(tmp_path, [])
    scholar["catalog"]["installation_status"] = "not_observed"
    scholar["route"]["snapshot"] = None
    scholar["route"]["doi_resolutions"] = []
    scholar["route"]["query_log"] = {
        query["query_id"]: {
            "pages_visited": 0,
            "completion": "not_collected",
            "note": "Claude in Chrome não observado no host.",
        }
        for query in QUERIES
    }
    _, process = execute(tmp_path, scholar)
    assert process.returncode == 0, process.stderr
    run = json.loads(process.stdout)
    report = next(item for item in run["source_reports"] if item["source_id"] == "google-scholar")
    assert report["status"] == "prerequisite_pending"
    assert report["connection_observed_during_run"] == "not_executed"
    assert {attempt["status"] for attempt in report["attempts"]} == {"pending"}
    assert run["collection_status"] == "complete_with_pending"


def mutate(tmp_path: Path, change: str) -> dict[str, Any]:
    results = scholar_results()
    if change == "extra_field":
        results[0]["doi"] = "10.5555/x"
    elif change == "page_beyond_log":
        results[3]["page"] = 2
    elif change == "unknown_query":
        results[0]["query"] = "consulta fora do protocolo"
    scholar = scholar_source(tmp_path, results)
    route = scholar["route"]
    if change == "installation_not_observed":
        scholar["catalog"]["installation_status"] = "not_observed"
    elif change == "hash":
        route["snapshot"]["sha256"] = "0" * 64
    elif change == "weak_doi":
        route["doi_resolutions"][0]["match"]["first_author"] = False
    elif change == "depth_not_reached":
        route["query_log"]["scholar-en"]["completion"] = "depth_reached"
    elif change == "missing_log":
        del route["query_log"]["scholar-en"]
    elif change == "blocked_without_note":
        route["query_log"]["scholar-en"]["completion"] = "blocked_verification"
    return scholar


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ("extra_field", "fora do formato"),
        ("page_beyond_log", "além das páginas visitadas"),
        ("unknown_query", "fora do protocolo"),
        ("installation_not_observed", "instalação observada"),
        ("hash", "snapshot de navegador divergente"),
        ("weak_doi", "correspondência forte"),
        ("depth_not_reached", "profundidade declarada"),
        ("missing_log", "cada consulta"),
        ("blocked_without_note", "note"),
    ],
)
def test_protocolo_de_navegador_recusa_snapshot_ou_registro_inconsistente(
    tmp_path: Path, change: str, message: str
) -> None:
    _, process = execute(tmp_path, mutate(tmp_path, change))
    assert process.returncode == 2
    assert message in process.stderr


def test_normalizacao_de_titulo_remove_marcas_da_base_acentos_e_pontuacao() -> None:
    assert federation.normalize_title("[LIVRO][B] Cooperação  Judicial: Europa!") == (
        "cooperacao judicial europa"
    )
    assert federation.browser_result_key(
        {"cluster_id": None, "title": "[CITAÇÃO][C] Título"}
    ) == federation.browser_result_key({"cluster_id": None, "title": "titulo"})
