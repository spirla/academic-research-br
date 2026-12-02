import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import parse_qs, urlparse

import pytest

from academic_research import snowball


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def run_module(module: str, *args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(PROJECT_ROOT)
    return subprocess.run(
        [sys.executable, "-m", module, *args],
        cwd=cwd or PROJECT_ROOT,
        env=environment,
        text=True,
        capture_output=True,
        check=False,
    )


def write_json(path: Path, value: object) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class SeedHandler(BaseHTTPRequestHandler):
    reference_queries: list[str] = []

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/references":
            seed = parse_qs(parsed.query).get("seed", [""])[0]
            self.__class__.reference_queries.append(seed)
            if seed == "10.1000/seed.1":
                references = [
                    {"raw": "Referência comum, 2020.", "doi": "10.2000/common.1", "title": "Referência comum", "language": "en", "year": 2020, "version": "published", "publication_url": "https://publisher.example/common.1", "locator": "references[1]"},
                    {"raw": "Complemento pertinente, 2021.", "doi": "10.2000/relevant.1", "title": "Complemento pertinente", "language": "pt", "year": 2021, "version": "published", "publication_url": "https://publisher.example/relevant.1", "locator": "references[2]", "nested_references": [{"doi": "10.3000/second-layer.must-not-expand"}]},
                    {"raw": "Item impertinente, 2010.", "doi": "10.2000/irrelevant.1", "title": "Item impertinente", "language": "en", "year": 2010, "version": "published", "publication_url": "https://publisher.example/irrelevant.1", "locator": "references[3]"},
                    {"raw": "Sobrenome, Título ambíguo, sem identificador.", "doi": None, "title": "Título ambíguo", "language": None, "year": None, "version": None, "publication_url": None, "locator": "references[4]"},
                    {"title": "Entrada malformada sem texto original"},
                ]
            elif seed == "10.1000/seed.2":
                references = [
                    {"raw": "Referência comum, 2020.", "doi": "https://doi.org/10.2000/common.1", "title": "Referência comum", "language": "en", "year": 2020, "version": "published", "publication_url": "https://publisher.example/common.1", "locator": "references[7]"},
                    {"raw": "Semente um, 2024.", "doi": "10.1000/seed.1", "title": "Semente sintética um", "language": "pt", "year": 2024, "version": "published", "publication_url": "https://publisher.example/seed.1", "locator": "references[8]"},
                ]
            else:
                references = [{"raw": "SEGUNDA CAMADA PROIBIDA", "doi": "10.3000/second-layer"}]
            body = json.dumps({"references": references}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if parsed.path != "/works":
            self.send_response(404)
            self.end_headers()
            return
        payload = {
            "records": [
                {
                    "id": "seed-1",
                    "title": "Semente sintética um",
                    "doi": "10.1000/seed.1",
                    "language": "pt",
                    "year": 2024,
                    "version": "published",
                    "url": "https://publisher.example/seed.1",
                },
                {
                    "id": "seed-2",
                    "title": "Semente sintética dois",
                    "doi": "10.1000/seed.2",
                    "language": "en",
                    "year": 2023,
                    "version": "published",
                    "url": "https://publisher.example/seed.2",
                },
            ]
        }
        body = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        return


@pytest.fixture
def seed_server() -> Iterator[str]:
    SeedHandler.reference_queries = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), SeedHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        thread.join()


def open_study(workspace: Path) -> str:
    result = run_module(
        "academic_research",
        "open",
        "--workspace",
        str(workspace),
        "--idea",
        "[CASO SINTÉTICO] Examinar duas sementes e uma camada de referências.",
        "--mode",
        "gerenciada",
    )
    assert result.returncode == 0, result.stderr
    return str(json.loads(result.stdout)["study_id"])


def prepare_selected_run(tmp_path: Path, base_url: str) -> tuple[str, dict[str, Any], dict[str, Any]]:
    study_id = open_study(tmp_path)
    protocol = {
        "schema_version": 2,
        "protocol_id": "snowball-seeds-protocol",
        "case": "synthetic_snowball",
        "study_context": {"area_or_object": "objeto sintético", "question": "Quais lacunas permanecem?"},
        "criteria": {
            "version": "snowball-criteria-1",
            "ordering_dimensions": ["pertinence", "examined_contribution_quality", "contextual_influence"],
            "weights": None,
            "note": "Critérios controlados para testar o contrato.",
        },
        "sources": [
            {
                "source_id": "source-configured-by-study",
                "label": "Fonte configurada pelo caso",
                "catalog": {
                    "provenance": "official",
                    "installation_status": "not_applicable",
                    "connection_status": "not_tested",
                    "observed_at": "2026-09-13T12:00:00+00:00",
                    "documentation_url": base_url,
                    "prerequisites": [],
                    "license_note": "Servidor controlado do teste.",
                },
                "route": {
                    "kind": "http_json",
                    "endpoint": f"{base_url}/works",
                    "allowed_origins": [base_url],
                    "query_parameter": "query",
                    "fixed_parameters": {},
                    "timeout_seconds": 5,
                    "max_bytes": 100000,
                    "max_pages": 1,
                    "max_redirects": 0,
                    "pagination": {"kind": "none"},
                    "mapping": {
                        "items_path": ["records"],
                        "fields": {
                            "remote_id": {"path": ["id"]},
                            "title": {"path": ["title"]},
                            "doi": {"path": ["doi"]},
                            "publication_language": {"path": ["language"]},
                            "publication_year": {"path": ["year"]},
                            "authors": {"path": ["authors"]},
                            "citation_count": {"path": ["citations"]},
                            "publication_url": {"path": ["url"]},
                            "version_kind": {"path": ["version"]},
                        },
                    },
                },
                "queries": [
                    {"query_id": "seed-pt", "query_language": "pt", "publication_language_targets": ["pt"], "query": "sementes", "filters": {}, "parameters": {}},
                    {"query_id": "seed-en", "query_language": "en", "publication_language_targets": ["en"], "query": "seeds", "filters": {}, "parameters": {}},
                ],
            }
        ],
    }
    protocol_path = write_json(tmp_path / "federation.json", protocol)
    collected = run_module(
        "academic_research.federation",
        "run", "--workspace", str(tmp_path), "--study", study_id, "--protocol", str(protocol_path),
    )
    assert collected.returncode == 0, collected.stderr
    run = json.loads(collected.stdout)
    occurrences = {item["occurrence_id"]: item for item in run["occurrences"]}
    items = []
    for position, work in enumerate(run["works"], 1):
        evidence = [origin["occurrence_id"] for origin in work["origins"]]
        items.append(
            {
                "work_id": work["work_id"],
                "position": position,
                "eligibility": "eligible",
                "priority": "core",
                "access": "available",
                "selection_status": "selected",
                "selected_version_ids": [version["version_id"] for version in work["versions"]],
                "roles": ["semente sintética"],
                "pertinence": {"status": "examined_fixture", "basis": "Seleção fornecida pelo caso sintético.", "evidence_occurrence_ids": evidence},
                "contribution_quality": {"status": "examined_fixture", "basis": "Qualidade é apenas premissa controlada do teste.", "evidence_occurrence_ids": evidence},
                "influence": {"status": "unknown", "basis": "Influência externa não observada.", "evidence_occurrence_ids": evidence, "metrics": []},
                "comparative_justification": f"Semente {position} selecionada no caso controlado, sem autenticar decisão humana.",
            }
        )
    assert all(occurrences[item_id]["consulted_material"] == "metadata" for item in items for item_id in item["pertinence"]["evidence_occurrence_ids"])
    ranking_input = {
        "schema_version": 1,
        "ranking_id": "snowball-ranking-1",
        "run_id": run["run_id"],
        "run_sha256": run["artifact_sha256"],
        "criteria_version": "snowball-criteria-1",
        "assessed_at": "2026-09-13T13:00:00+00:00",
        "assessment_origin": {"kind": "controlled_fixture", "identifier": "synthetic-selection", "synthetic": True},
        "items": items,
    }
    ranking_path = write_json(tmp_path / "ranking.json", ranking_input)
    ranked = run_module(
        "academic_research.federation",
        "rank", "--workspace", str(tmp_path), "--study", study_id, "--run", run["run_id"], "--input", str(ranking_path),
    )
    assert ranked.returncode == 0, ranked.stderr
    ranking = json.loads(ranked.stdout)
    return study_id, run, ranking


def reference_mapping() -> dict[str, Any]:
    return {
        "items_path": ["references"],
        "fields": {
            "raw_text": {"path": ["raw"]},
            "doi": {"path": ["doi"]},
            "title": {"path": ["title"]},
            "publication_language": {"path": ["language"]},
            "publication_year": {"path": ["year"]},
            "version_kind": {"path": ["version"]},
            "publication_url": {"path": ["publication_url"]},
            "locator": {"path": ["locator"]},
        },
    }


def reference_documents(tmp_path: Path) -> tuple[Path, Path]:
    first = write_json(
        tmp_path / "seed-1-references.json",
        {
            "references": [
                {"raw": "Referência comum, 2020.", "doi": "10.2000/common.1", "title": "Referência comum", "language": "en", "year": 2020, "version": "published", "publication_url": "https://publisher.example/common.1", "locator": "references[1]"},
                {"raw": "Complemento pertinente, 2021.", "doi": "10.2000/relevant.1", "title": "Complemento pertinente", "language": "pt", "year": 2021, "version": "published", "publication_url": "https://publisher.example/relevant.1", "locator": "references[2]", "nested_references": [{"doi": "10.3000/second-layer.must-not-expand"}]},
                {"raw": "Item impertinente, 2010.", "doi": "10.2000/irrelevant.1", "title": "Item impertinente", "language": "en", "year": 2010, "version": "published", "publication_url": "https://publisher.example/irrelevant.1", "locator": "references[3]"},
                {"raw": "Livro compartilhado. ISBN 9780000000001.", "doi": None, "title": "Livro compartilhado", "language": "pt", "year": 2018, "version": "published", "publication_url": None, "locator": "references[4]"},
                {"raw": "Sobrenome, Título ambíguo, sem identificador.", "doi": None, "title": "Título ambíguo", "language": None, "year": None, "version": None, "publication_url": None, "locator": "references[5]"},
            ]
        },
    )
    second = write_json(
        tmp_path / "seed-2-references.json",
        {
            "references": [
                {"raw": "Referência comum, 2020.", "doi": "https://doi.org/10.2000/common.1", "title": "Referência comum", "language": "en", "year": 2020, "version": "published", "publication_url": "https://publisher.example/common.1", "locator": "references[7]"},
                {"raw": "Semente um, 2024.", "doi": "10.1000/seed.1", "title": "Semente sintética um", "language": "pt", "year": 2024, "version": "published", "publication_url": "https://publisher.example/seed.1", "locator": "references[8]"},
                {"raw": "Livro compartilhado. ISBN 9780000000001.", "doi": None, "title": "Livro compartilhado", "language": "pt", "year": 2018, "version": "published", "publication_url": None, "locator": "references[9]"},
            ]
        },
    )
    return first, second


def snowball_protocol(
    tmp_path: Path, run: dict[str, Any], ranking: dict[str, Any], first: Path, second: Path
) -> dict[str, Any]:
    selected = ranking["selected_works"]
    routes = []
    for position, (selection, document) in enumerate(zip(selected, (first, second))):
        routes.append(
            {
                "seed_work_id": selection["work_id"],
                "seed_version_id": selection["selected_version_ids"][0],
                "route": {
                    "kind": "local_json",
                    "path": str(document),
                    "sha256": sha(document),
                    "observed_at": "2026-09-13T14:00:00+00:00",
                    "location": f"lista de referências da semente {position + 1}",
                    "completeness": "complete" if position == 0 else "incomplete",
                    "limitation": "Lista integral da fixture." if position == 0 else "Fixture declara lista interrompida após duas entradas.",
                    "mapping": reference_mapping(),
                },
            }
        )
    return {
        "schema_version": 1,
        "snowball_id": "snowball-synthetic-1",
        "case": "synthetic_two_seeds_one_layer",
        "run_id": run["run_id"],
        "run_sha256": run["artifact_sha256"],
        "ranking_id": ranking["ranking_id"],
        "ranking_sha256": hashlib.sha256(
            json.dumps(ranking, ensure_ascii=False, indent=2).encode()
        ).hexdigest(),
        "routes": routes,
    }


def snowball_http_protocol(
    run: dict[str, Any], ranking: dict[str, Any], ranking_sha256: str, base_url: str
) -> dict[str, Any]:
    works = {work["work_id"]: work for work in run["works"]}
    routes = []
    for selection in ranking["selected_works"]:
        assert works[selection["work_id"]]["identity"]["doi"] is not None
        routes.append(
            {
                "seed_work_id": selection["work_id"],
                "seed_version_id": selection["selected_version_ids"][0],
                "route": {
                    "kind": "http_json",
                    "endpoint": f"{base_url}/references",
                    "allowed_origins": [base_url],
                    "query_parameter": "seed",
                    "seed_query_value": "doi",
                    "fixed_parameters": {},
                    "headers": {"Accept": "application/json"},
                    "timeout_seconds": 5,
                    "max_bytes": 100000,
                    "max_pages": 1,
                    "max_redirects": 0,
                    "pagination": {"kind": "none"},
                    "observed_at": "2026-09-13T14:00:00+00:00",
                    "location": "endpoint controlado /references ligado ao DOI da semente",
                    "completeness": "complete",
                    "limitation": "Servidor controlado retorna a lista declarada do caso.",
                    "mapping": reference_mapping(),
                },
            }
        )
    return {
        "schema_version": 1,
        "snowball_id": "snowball-synthetic-1",
        "case": "synthetic_two_seeds_one_layer_http",
        "run_id": run["run_id"],
        "run_sha256": run["artifact_sha256"],
        "ranking_id": ranking["ranking_id"],
        "ranking_sha256": ranking_sha256,
        "routes": routes,
        "resolutions": [],
    }


def collect_case(tmp_path: Path, seed_server: str) -> tuple[str, dict[str, Any], dict[str, Any], dict[str, Any], Path]:
    study_id, run, ranking = prepare_selected_run(tmp_path, seed_server)
    ranking_file = tmp_path / "estudos" / study_id / "federation" / "runs" / run["run_id"] / "rankings" / f"{ranking['ranking_id']}.json"
    protocol = snowball_http_protocol(run, ranking, sha(ranking_file), seed_server)
    protocol_path = write_json(tmp_path / "snowball-protocol.json", protocol)
    outside = tmp_path / "outside"
    outside.mkdir()
    result = run_module(
        "academic_research.snowball",
        "collect", "--workspace", str(tmp_path), "--study", study_id, "--run", run["run_id"], "--protocol", str(protocol_path),
        cwd=outside,
    )
    assert result.returncode == 0, result.stderr
    return study_id, run, ranking, json.loads(result.stdout)["snowball"], protocol_path


def uncertain_selection(collection: dict[str, Any], selection_id: str) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "selection_id": selection_id,
        "collection_sha256": collection["artifact_sha256"],
        "assessed_at": "2026-09-13T15:00:00+00:00",
        "assessment_origin": {
            "kind": "controlled_fixture",
            "identifier": "synthetic-pending-assessment",
            "synthetic": True,
        },
        "question_argument_context": {
            "question": "Quais lacunas permanecem?",
            "argument": "Argumento sintético ainda em exame.",
        },
        "items": [
            {
                "candidate_id": candidate["candidate_id"],
                "decision": "uncertain",
                "role": "other",
                "priority": None,
                "selected_version_ids": [],
                "reason": "A contribuição permanece pendente no caso controlado.",
                "evidence_reference_ids": candidate["reference_ids"],
                "frequency_not_determinative_note": "Frequência local não decide pertinência ou impacto.",
            }
            for candidate in collection["complement_candidates"]
        ],
    }


def test_coleta_duas_sementes_uma_camada_e_preserva_lista_incompleta(
    tmp_path: Path, seed_server: str
) -> None:
    study_id, run, ranking, collection, protocol_path = collect_case(tmp_path, seed_server)
    assert collection["layer_count"] == 1
    assert collection["collection_status"] == "complete_with_pending"
    assert len(collection["seed_snapshot"]["selected_works"]) == 2
    assert len(collection["edges"]) == 6
    assert len(collection["reference_occurrences"]) == 6
    common = next(item for item in collection["reference_groups"] if item["identity"]["doi"] == "10.2000/common.1")
    assert common["seed_reference_count"] == 2
    assert common["external_impact"] is None
    assert any(item["resolution_status"] == "unresolved" for item in collection["reference_occurrences"])
    assert len(collection["pending"]["malformed_entries"]) == 1
    assert all("10.3000/second-layer.must-not-expand" not in json.dumps(item) for item in collection["reference_occurrences"])
    assert set(collection["expanded_seed_work_ids"]) == {item["work_id"] for item in ranking["selected_works"]}
    assert collection["not_expanded_work_ids"]
    assert set(SeedHandler.reference_queries) == {"10.1000/seed.1", "10.1000/seed.2"}
    snowball_dir = tmp_path / "estudos" / study_id / "federation" / "runs" / run["run_id"] / "snowballs" / collection["snowball_id"]
    assert len(list((snowball_dir / "raw").rglob("*.json"))) == 2

    repeated = run_module(
        "academic_research.snowball",
        "collect", "--workspace", str(tmp_path), "--study", study_id, "--run", run["run_id"], "--protocol", str(protocol_path),
    )
    assert repeated.returncode == 0, repeated.stderr
    assert json.loads(repeated.stdout)["resume"] == "existing_collection_reused"
    assert len(list((snowball_dir / "attempts").glob("*.json"))) == 1


def test_selecao_fundamentada_adiciona_complemento_sem_promover_semente(
    tmp_path: Path, seed_server: str
) -> None:
    study_id, run, ranking, collection, _ = collect_case(tmp_path, seed_server)
    items = []
    relevant_work_id = ""
    for candidate in collection["complement_candidates"]:
        doi = candidate["identity"].get("doi")
        if doi == "10.2000/relevant.1":
            decision, role = "selected", "conceptual"
            priority = "complementary"
            relevant_work_id = candidate["work_id"]
            versions = [candidate["version_id"]]
            reason = "Preenche a lacuna conceitual indicada no caso sintético."
        elif doi == "10.2000/irrelevant.1":
            decision, role, versions = "discarded", "other", []
            priority = None
            reason = "O caso sintético o declara fora do objeto; a frequência não decide."
        else:
            decision, role, versions = "uncertain", "counterpoint", []
            priority = None
            reason = "Identidade ou contribuição ainda precisa ser resolvida."
        items.append(
            {
                "candidate_id": candidate["candidate_id"],
                "decision": decision,
                "role": role,
                "priority": priority,
                "selected_version_ids": versions,
                "reason": reason,
                "evidence_reference_ids": candidate["reference_ids"],
                "frequency_not_determinative_note": "Repetição entre sementes é frequência local, não impacto externo nem indispensabilidade.",
            }
        )
    selection = {
        "schema_version": 1,
        "selection_id": "snowball-selection-synthetic-1",
        "collection_sha256": collection["artifact_sha256"],
        "assessed_at": "2026-09-13T15:00:00+00:00",
        "assessment_origin": {"kind": "controlled_fixture", "identifier": "synthetic-complement-assessment", "synthetic": True},
        "question_argument_context": {"question": "Quais lacunas permanecem?", "argument": "Argumento sintético para testar seleção."},
        "items": items,
    }
    selection_path = write_json(tmp_path / "selection.json", selection)
    selected = run_module(
        "academic_research.snowball",
        "select", "--workspace", str(tmp_path), "--study", study_id, "--run", run["run_id"], "--snowball", collection["snowball_id"], "--input", str(selection_path),
    )
    assert selected.returncode == 0, selected.stderr
    manifest = json.loads(selected.stdout)
    assert manifest["layer_count"] == 1
    assert len(manifest["initial_selected_works"]) == 2
    assert len(manifest["selected_works"]) == 3
    complement = next(item for item in manifest["selected_works"] if item["selection_origin"] == "snowball_complement")
    assert complement["work_id"] == relevant_work_id
    assert complement["source_reference_ids"]
    assert complement["priority"] == "complementary"
    assert complement["selection_assessment"]["role"] == "conceptual"
    assert "lacuna conceitual" in complement["selection_assessment"]["reason"]
    assert relevant_work_id in manifest["not_expanded_work_ids"]
    assert any(item["decision"] == "discarded" for item in manifest["complement_selections"])
    assert any(item["decision"] == "uncertain" for item in manifest["complement_selections"])
    repeated = run_module(
        "academic_research.snowball", "select", "--workspace", str(tmp_path), "--study", study_id,
        "--run", run["run_id"], "--snowball", collection["snowball_id"], "--input", str(selection_path),
    )
    assert repeated.returncode == 0, repeated.stderr
    assert json.loads(repeated.stdout) == manifest


def test_contraste_federado_aceita_manifesto_real_e_inclui_complemento(
    tmp_path: Path, seed_server: str
) -> None:
    study_id, run, _, collection, _ = collect_case(tmp_path, seed_server)
    candidates = collection["complement_candidates"]
    relevant = next(item for item in candidates if item["identity"].get("doi") == "10.2000/relevant.1")
    items = []
    for candidate in candidates:
        selected = candidate["candidate_id"] == relevant["candidate_id"]
        items.append({
            "candidate_id": candidate["candidate_id"], "decision": "selected" if selected else "uncertain",
            "role": "methodological" if selected else "other",
            "priority": "core" if selected else None,
            "selected_version_ids": [candidate["version_id"]] if selected else [],
            "reason": "Complemento controlado selecionado." if selected else "Permanece pendente no caso controlado.",
            "evidence_reference_ids": candidate["reference_ids"],
            "frequency_not_determinative_note": "Frequência local não certifica impacto.",
        })
    selection_path = write_json(tmp_path / "contrast-selection.json", {
        "schema_version": 1, "selection_id": "selection-for-contrast", "collection_sha256": collection["artifact_sha256"],
        "assessed_at": "2026-09-13T15:10:00+00:00", "assessment_origin": {"kind": "controlled_fixture", "identifier": "synthetic-contrast", "synthetic": True},
        "question_argument_context": {"question": "Pergunta sintética", "argument": "Argumento sintético"}, "items": items,
    })
    selected = run_module(
        "academic_research.snowball", "select", "--workspace", str(tmp_path), "--study", study_id, "--run", run["run_id"], "--snowball", collection["snowball_id"], "--input", str(selection_path),
    )
    assert selected.returncode == 0, selected.stderr
    manifest = json.loads(selected.stdout)
    manifest_path = tmp_path / "estudos" / study_id / "federation" / "runs" / run["run_id"] / "snowballs" / collection["snowball_id"] / "manifest.json"
    complement_id = relevant["work_id"]
    contrast = {
        "schema_version": 1, "contrast_id": "contrast-after-real-snowball", "run_id": run["run_id"], "run_sha256": run["artifact_sha256"],
        "recorded_at": "2026-09-13T15:20:00+00:00",
        "snowball": {"status": "completed", "layer_count": 1, "artifact_path": str(manifest_path), "sha256": sha(manifest_path)},
        "consensus": {"status": "performed_controlled", "reason": "Fixture de integração; não representa serviço.", "capability_observation": {"observed_at": "2026-09-13T15:20:00+00:00", "method": "controlled_fixture", "tools": []}},
        "matches": [{"candidate_id": "controlled-match", "work_id": complement_id, "basis": "DOI igual no caso controlado.", "independent_confirmation": False}],
        "exclusive_candidates": [],
        "corpus_exclusive_work_ids": [item["work_id"] for item in manifest["selected_works"]],
        "divergences": [],
    }
    contrast_path = write_json(tmp_path / "contrast.json", contrast)
    result = run_module(
        "academic_research.federation", "contrast", "--workspace", str(tmp_path), "--study", study_id, "--run", run["run_id"], "--input", str(contrast_path),
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["snowball_manifest"]["snowball_id"] == collection["snowball_id"]

    contrast["contrast_id"] = "contrast-invalid-independent"
    contrast["matches"][0]["independent_confirmation"] = True
    write_json(contrast_path, contrast)
    invalid = run_module(
        "academic_research.federation", "contrast", "--workspace", str(tmp_path), "--study", study_id, "--run", run["run_id"], "--input", str(contrast_path),
    )
    assert invalid.returncode == 2
    assert "confirmação científica independente" in invalid.stderr


@pytest.mark.skipif(
    any(shutil.which(tool) is None for tool in ("pdfinfo", "pdftotext")),
    reason="prova integrada do exclusivo exige conversores locais observados",
)
def test_exclusivo_consensus_selecionado_entra_no_mesmo_corpus_sem_recrawl(
    tmp_path: Path, seed_server: str
) -> None:
    study_id, run, ranking, collection, _ = collect_case(tmp_path, seed_server)
    candidates = collection["complement_candidates"]
    relevant = next(item for item in candidates if item["identity"].get("doi") == "10.2000/relevant.1")
    decisions = []
    for candidate in candidates:
        chosen = candidate["candidate_id"] == relevant["candidate_id"]
        decisions.append({
            "candidate_id": candidate["candidate_id"],
            "decision": "selected" if chosen else "uncertain",
            "role": "conceptual" if chosen else "other",
            "priority": "complementary" if chosen else None,
            "selected_version_ids": [candidate["version_id"]] if chosen else [],
            "reason": "Lacuna conceitual selecionada no caso controlado." if chosen else "Candidato mantido pendente.",
            "evidence_reference_ids": candidate["reference_ids"],
            "frequency_not_determinative_note": "Frequência não decide a seleção.",
        })
    selection_path = write_json(tmp_path / "selection-exclusive-flow.json", {
        "schema_version": 1,
        "selection_id": "selection-exclusive-flow",
        "collection_sha256": collection["artifact_sha256"],
        "assessed_at": "2026-09-13T20:00:00+00:00",
        "assessment_origin": {"kind": "controlled_fixture", "identifier": "synthetic-snowball-selection", "synthetic": True},
        "question_argument_context": {"question": "Pergunta sintética", "argument": "Argumento sintético"},
        "items": decisions,
    })
    selected = run_module(
        "academic_research.snowball", "select", "--workspace", str(tmp_path), "--study", study_id,
        "--run", run["run_id"], "--snowball", collection["snowball_id"], "--input", str(selection_path),
    )
    assert selected.returncode == 0, selected.stderr
    snowball_manifest = json.loads(selected.stdout)
    snowball_path = tmp_path / "estudos" / study_id / "federation" / "runs" / run["run_id"] / "snowballs" / collection["snowball_id"] / "manifest.json"
    assert len(snowball_manifest["selected_works"]) == 3
    calls_after_one_layer = list(SeedHandler.reference_queries)

    shared_title = "Corpus sintético PT EN"
    exclusive_candidates = [
        {
            "candidate_id": "consensus-exclusive-original-pt",
            "identity": {"scheme": "doi", "value": "10.0000/synthetic.corpus"},
            "version_kind": "published",
            "publication_language": "pt",
            "representation": {"kind": "original_record", "language": "pt"},
            "title": shared_title,
            "consulted_material": "metadata",
            "identity_basis": "DOI literal no registro sintético controlado.",
            "canonical_reference": {"doi": "10.0000/synthetic.corpus", "publication_urls": [], "verification_status": "pending"},
        },
        {
            "candidate_id": "consensus-exclusive-translation-en",
            "identity": {"scheme": "doi", "value": "https://doi.org/10.0000/synthetic.corpus"},
            "version_kind": "published",
            "publication_language": "pt",
            "representation": {"kind": "translation", "language": "en"},
            "title": shared_title,
            "consulted_material": "metadata",
            "identity_basis": "A tradução conserva o DOI da obra e da versão subjacente.",
            "canonical_reference": {"doi": "10.0000/synthetic.corpus", "publication_urls": [], "verification_status": "pending"},
        },
        {
            "candidate_id": "consensus-not-selected-same-title",
            "identity": {"scheme": "doi", "value": "10.0000/not-selected"},
            "version_kind": "published",
            "publication_language": "en",
            "representation": {"kind": "original_record", "language": "en"},
            "title": shared_title,
            "consulted_material": "metadata",
            "identity_basis": "DOI diferente apesar do mesmo título sintético.",
            "canonical_reference": {"doi": "10.0000/not-selected", "publication_urls": [], "verification_status": "pending"},
        },
    ]
    def assessment(identity: dict[str, str], ids: list[str], selected_status: bool, position: int) -> dict[str, Any]:
        return {
            "identity": identity,
            "position": position,
            "eligibility": "eligible",
            "priority": "complementary",
            "access": "available" if selected_status else "not_sought",
            "selection_status": "selected" if selected_status else "candidate_only",
            "selected_candidate_ids": ids if selected_status else [],
            "roles": ["complemento sintético"],
            "pertinence": {"status": "examined_fixture", "basis": "Pertinência avaliada no contexto sintético.", "evidence_candidate_ids": ids},
            "contribution_quality": {"status": "provisional_metadata", "basis": "Qualidade integral não inferida dos metadados.", "evidence_candidate_ids": ids},
            "influence": {"status": "unknown", "basis": "Impacto não observado e não convertido em zero.", "evidence_candidate_ids": ids, "metrics": []},
            "comparative_justification": "Decisão contextualizada pelos mesmos critérios da coleta inicial.",
        }
    contrast = {
        "schema_version": 1,
        "contrast_id": "contrast-exclusive-flow",
        "run_id": run["run_id"],
        "run_sha256": run["artifact_sha256"],
        "recorded_at": "2026-09-13T20:10:00+00:00",
        "snowball": {"status": "completed", "layer_count": 1, "artifact_path": str(snowball_path), "sha256": sha(snowball_path)},
        "consensus": {"status": "performed_controlled", "reason": "Fixture local; não representa chamada real ao Consensus.", "capability_observation": {"observed_at": "2026-09-13T20:10:00+00:00", "method": "controlled_fixture", "tools": []}},
        "matches": [],
        "exclusive_candidates": exclusive_candidates,
        "exclusive_selection": {
            "schema_version": 1,
            "selection_id": "consensus-exclusive-selection",
            "criteria_version": run["protocol"]["criteria"]["version"],
            "assessed_at": "2026-09-13T20:11:00+00:00",
            "assessment_origin": {"kind": "controlled_fixture", "identifier": "synthetic-consensus-assessment", "synthetic": True},
            "question_argument_context": "Mesmo objeto, pergunta e argumento da coleta inicial sintética.",
            "items": [
                assessment({"scheme": "doi", "value": "10.0000/synthetic.corpus"}, ["consensus-exclusive-original-pt", "consensus-exclusive-translation-en"], True, 1),
                assessment({"scheme": "doi", "value": "10.0000/not-selected"}, ["consensus-not-selected-same-title"], False, 2),
            ],
        },
        "corpus_exclusive_work_ids": [item["work_id"] for item in snowball_manifest["selected_works"]],
        "divergences": [],
    }
    contrast_input = write_json(tmp_path / "contrast-exclusive-input.json", contrast)
    contrasted = run_module(
        "academic_research.federation", "contrast", "--workspace", str(tmp_path), "--study", study_id,
        "--run", run["run_id"], "--input", str(contrast_input),
    )
    assert contrasted.returncode == 0, contrasted.stderr
    contrast_artifact = json.loads(contrasted.stdout)
    assert len(contrast_artifact["exclusive_works"]) == 2
    selected_exclusive = contrast_artifact["selected_exclusive_works"][0]
    assert len(selected_exclusive["versions"]) == 1
    assert set(selected_exclusive["source_reference_ids"]) == {"consensus-exclusive-original-pt", "consensus-exclusive-translation-en"}
    canonical_contrast = tmp_path / "estudos" / study_id / "federation" / "runs" / run["run_id"] / "contrasts" / "contrast-exclusive-flow.json"

    initialized = run_module(
        "academic_research.corpus", "init", "--workspace", str(tmp_path), "--study", study_id,
        "--run", run["run_id"], "--ranking", ranking["ranking_id"],
    )
    assert initialized.returncode == 0, initialized.stderr
    snowball_added = run_module(
        "academic_research.corpus", "additions", "--workspace", str(tmp_path), "--study", study_id,
        "--snowball-manifest", str(snowball_path),
    )
    assert snowball_added.returncode == 0, snowball_added.stderr
    assert len(json.loads(snowball_added.stdout)["manifest"]["items"]) == 3
    consensus_added = run_module(
        "academic_research.corpus", "additions", "--workspace", str(tmp_path), "--study", study_id,
        "--consensus-contrast", str(canonical_contrast),
    )
    assert consensus_added.returncode == 0, consensus_added.stderr
    supplemented = json.loads(consensus_added.stdout)
    assert supplemented["added"] == 1
    assert len(supplemented["manifest"]["items"]) == 4
    work_ids = {item["work_id"] for item in supplemented["manifest"]["items"]}
    assert selected_exclusive["work_id"] in work_ids
    not_selected_work = next(work["work_id"] for work in contrast_artifact["exclusive_works"] if work["work_id"] != selected_exclusive["work_id"])
    assert not_selected_work not in work_ids
    repeated = run_module(
        "academic_research.corpus", "additions", "--workspace", str(tmp_path), "--study", study_id,
        "--consensus-contrast", str(canonical_contrast),
    )
    assert repeated.returncode == 0, repeated.stderr
    assert json.loads(repeated.stdout)["added"] == 0
    assert SeedHandler.reference_queries == calls_after_one_layer

    exclusive_version = selected_exclusive["selected_version_ids"][0]
    acquisition_input = write_json(tmp_path / "exclusive-acquisition.json", {
        "schema_version": 1,
        "batch_id": "batch-exclusive-consensus",
        "case": "synthetic_consensus_exclusive",
        "policy": {"authorized": True, "destination": "fontes-adquiridas", "allowed_routes": ["open_publication"], "max_attempts_per_route": 1, "library": {"library_key": "users/0", "collection_key": "CONSENSUS-SYNTHETIC"}, "zotero_write_authorized": False},
        "zotero": {"mode": "not_executed", "capability_observation": {"observed_at": "2026-09-13T20:20:00+00:00", "method": "Nenhum serviço Zotero foi chamado.", "tools": []}, "export": {"path": "referencias/consensus-exclusive.bib"}},
        "works": [{
            "work_id": selected_exclusive["work_id"], "study_key": selected_exclusive["work_id"], "version_key": exclusive_version,
            "title": shared_title, "authors": ["Autoria Sintética"], "year": 2026, "importance": "complementary",
            "identifiers": {"doi": "10.0000/synthetic.corpus", "library_key": "users/0", "item_key": None, "citekey": "consensusExclusive"},
            "expected_document": {"media_type": "application/pdf", "title": shared_title, "doi": "10.0000/synthetic.corpus"},
            "routes": [{"kind": "open_publication", "status": "available", "source_path": str(PROJECT_ROOT / "examples" / "corpus" / "textual-pt-en.pdf"), "origin": "controlled_local_fixture", "retrieved_at": "2026-09-13T20:20:00+00:00", "access_type": "local_controlled"}],
        }],
    })
    acquired = run_module(
        "academic_research.acquisition", "run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(acquisition_input),
    )
    assert acquired.returncode == 0, acquired.stderr
    ingested = run_module(
        "academic_research.corpus", "ingest", "--workspace", str(tmp_path), "--study", study_id,
        "--work", selected_exclusive["work_id"], "--version", exclusive_version, "--batch", "batch-exclusive-consensus",
    )
    assert ingested.returncode == 0, ingested.stderr
    assert json.loads(ingested.stdout)["item"]["markdown"]["status"] == "generated"

    alternate_ranking_input = json.loads((tmp_path / "ranking.json").read_text(encoding="utf-8"))
    alternate_ranking_input["ranking_id"] = "snowball-ranking-alternate"
    alternate_input_path = write_json(tmp_path / "ranking-alternate.json", alternate_ranking_input)
    alternate_ranked = run_module(
        "academic_research.federation", "rank", "--workspace", str(tmp_path), "--study", study_id,
        "--run", run["run_id"], "--input", str(alternate_input_path),
    )
    assert alternate_ranked.returncode == 0, alternate_ranked.stderr
    alternate_ranking = json.loads(alternate_ranked.stdout)
    first_references, second_references = reference_documents(tmp_path)
    alternate_protocol = snowball_protocol(
        tmp_path, run, alternate_ranking, first_references, second_references
    )
    alternate_protocol["snowball_id"] = "snowball-alternate-ranking"
    alternate_ranking_path = tmp_path / "estudos" / study_id / "federation" / "runs" / run["run_id"] / "rankings" / "snowball-ranking-alternate.json"
    alternate_protocol["ranking_sha256"] = sha(alternate_ranking_path)
    alternate_protocol_path = write_json(tmp_path / "snowball-alternate-protocol.json", alternate_protocol)
    alternate_collected = run_module(
        "academic_research.snowball", "collect", "--workspace", str(tmp_path), "--study", study_id,
        "--run", run["run_id"], "--protocol", str(alternate_protocol_path),
    )
    assert alternate_collected.returncode == 0, alternate_collected.stderr
    alternate_collection = json.loads(alternate_collected.stdout)["snowball"]
    alternate_selection_path = write_json(
        tmp_path / "snowball-alternate-selection.json",
        uncertain_selection(alternate_collection, "selection-alternate-ranking"),
    )
    alternate_selected = run_module(
        "academic_research.snowball", "select", "--workspace", str(tmp_path), "--study", study_id,
        "--run", run["run_id"], "--snowball", alternate_collection["snowball_id"], "--input", str(alternate_selection_path),
    )
    assert alternate_selected.returncode == 0, alternate_selected.stderr
    alternate_manifest_path = tmp_path / "estudos" / study_id / "federation" / "runs" / run["run_id"] / "snowballs" / alternate_collection["snowball_id"] / "manifest.json"
    alternate_contrast_input = write_json(tmp_path / "contrast-alternate-ranking-input.json", {
        "schema_version": 1,
        "contrast_id": "contrast-alternate-ranking",
        "run_id": run["run_id"],
        "run_sha256": run["artifact_sha256"],
        "recorded_at": "2026-09-13T20:30:00+00:00",
        "snowball": {"status": "completed", "layer_count": 1, "artifact_path": str(alternate_manifest_path), "sha256": sha(alternate_manifest_path)},
        "consensus": {"status": "not_executed", "reason": "Contraste alternativo só prova a guarda de ranking.", "capability_observation": {"observed_at": "2026-09-13T20:30:00+00:00", "method": "host_inventory", "tools": []}},
        "matches": [],
        "exclusive_candidates": [],
        "corpus_exclusive_work_ids": [item["work_id"] for item in json.loads(alternate_selected.stdout)["selected_works"]],
        "divergences": [],
    })
    alternate_contrasted = run_module(
        "academic_research.federation", "contrast", "--workspace", str(tmp_path), "--study", study_id,
        "--run", run["run_id"], "--input", str(alternate_contrast_input),
    )
    assert alternate_contrasted.returncode == 0, alternate_contrasted.stderr
    alternate_contrast_path = tmp_path / "estudos" / study_id / "federation" / "runs" / run["run_id"] / "contrasts" / "contrast-alternate-ranking.json"
    corpus_manifest_path = tmp_path / "estudos" / study_id / "corpus" / "manifest.json"
    corpus_before_wrong_ranking = sha(corpus_manifest_path)
    rejected_ranking = run_module(
        "academic_research.corpus", "additions", "--workspace", str(tmp_path), "--study", study_id,
        "--consensus-contrast", str(alternate_contrast_path),
    )
    assert rejected_ranking.returncode == 2
    assert "seleção inicial congelada" in rejected_ranking.stderr
    assert sha(corpus_manifest_path) == corpus_before_wrong_ranking

    original = canonical_contrast.read_bytes()
    tampered = json.loads(original)
    tampered["selected_exclusive_works"][0]["priority"]["justification"] = "adulterado"
    canonical_contrast.write_text(json.dumps(tampered), encoding="utf-8")
    rejected = run_module(
        "academic_research.corpus", "additions", "--workspace", str(tmp_path), "--study", study_id,
        "--consensus-contrast", str(canonical_contrast),
    )
    assert rejected.returncode == 2
    assert "diverge de seu hash" in rejected.stderr
    canonical_contrast.write_bytes(original)
    wrong_study = json.loads(original)
    wrong_study["study_id"] = "estudo-outro"
    wrong_study.pop("artifact_sha256")
    from academic_research.federation import digest_json

    wrong_study["artifact_sha256"] = digest_json(wrong_study)
    canonical_contrast.write_text(json.dumps(wrong_study), encoding="utf-8")
    rejected_study = run_module(
        "academic_research.corpus", "additions", "--workspace", str(tmp_path), "--study", study_id,
        "--consensus-contrast", str(canonical_contrast),
    )
    assert rejected_study.returncode == 2
    assert "pertence a outro estudo" in rejected_study.stderr
    canonical_contrast.write_bytes(original)


def test_falha_de_lista_pode_ser_retomada_sem_reler_rota_concluida(
    tmp_path: Path, seed_server: str
) -> None:
    study_id, run, ranking = prepare_selected_run(tmp_path, seed_server)
    first, second = reference_documents(tmp_path)
    missing = tmp_path / "missing.json"
    protocol = snowball_protocol(tmp_path, run, ranking, first, second)
    ranking_file = tmp_path / "estudos" / study_id / "federation" / "runs" / run["run_id"] / "rankings" / f"{ranking['ranking_id']}.json"
    protocol["ranking_sha256"] = sha(ranking_file)
    protocol["routes"][1]["route"]["path"] = str(missing)
    protocol_path = write_json(tmp_path / "retry.json", protocol)
    failed = run_module(
        "academic_research.snowball", "collect", "--workspace", str(tmp_path), "--study", study_id, "--run", run["run_id"], "--protocol", str(protocol_path),
    )
    assert failed.returncode == 0, failed.stderr
    first_collection = json.loads(failed.stdout)["snowball"]
    assert first_collection["collection_status"] == "partial_failure"
    first_report = next(item for item in first_collection["route_reports"] if item["status"] != "failed")
    first_selection_path = write_json(
        tmp_path / "selection-partial.json",
        uncertain_selection(first_collection, "selection-before-retry"),
    )
    first_selected = run_module(
        "academic_research.snowball", "select", "--workspace", str(tmp_path), "--study", study_id,
        "--run", run["run_id"], "--snowball", protocol["snowball_id"], "--input", str(first_selection_path),
    )
    assert first_selected.returncode == 0, first_selected.stderr
    first_manifest = json.loads(first_selected.stdout)

    missing.write_bytes(second.read_bytes())
    retried = run_module(
        "academic_research.snowball", "collect", "--workspace", str(tmp_path), "--study", study_id, "--run", run["run_id"], "--protocol", str(protocol_path),
    )
    assert retried.returncode == 0, retried.stderr
    second_collection = json.loads(retried.stdout)["snowball"]
    assert second_collection["collection_status"] == "complete_with_pending"
    reused = next(item for item in second_collection["route_reports"] if item["seed_work_id"] == first_report["seed_work_id"])
    assert reused["collected_in_attempt"] == first_report["collected_in_attempt"]
    snowball_dir = tmp_path / "estudos" / study_id / "federation" / "runs" / run["run_id"] / "snowballs" / protocol["snowball_id"]
    assert len(list((snowball_dir / "attempts").glob("*.json"))) == 2
    second_selection_path = write_json(
        tmp_path / "selection-after-retry.json",
        uncertain_selection(second_collection, "selection-after-retry"),
    )
    second_selected = run_module(
        "academic_research.snowball", "select", "--workspace", str(tmp_path), "--study", study_id,
        "--run", run["run_id"], "--snowball", protocol["snowball_id"], "--input", str(second_selection_path),
    )
    assert second_selected.returncode == 0, second_selected.stderr
    second_manifest = json.loads(second_selected.stdout)
    assert second_manifest["collection"]["sha256"] == second_collection["artifact_sha256"]
    assert second_manifest["previous_manifest"]["sha256"] == first_manifest["artifact_sha256"]
    historical = snowball_dir / second_manifest["previous_manifest"]["relative_path"]
    assert json.loads(historical.read_text()) == first_manifest
    assert json.loads((snowball_dir / "manifest.json").read_text()) == second_manifest


def test_resolucao_explicita_cruza_referencia_sem_doi_sem_fusao_por_titulo(
    tmp_path: Path, seed_server: str
) -> None:
    study_id, run, ranking = prepare_selected_run(tmp_path, seed_server)
    first, second = reference_documents(tmp_path)
    protocol = snowball_protocol(tmp_path, run, ranking, first, second)
    ranking_file = tmp_path / "estudos" / study_id / "federation" / "runs" / run["run_id"] / "rankings" / f"{ranking['ranking_id']}.json"
    protocol["ranking_sha256"] = sha(ranking_file)
    positions = ((ranking["selected_works"][0], first, 4), (ranking["selected_works"][1], second, 3))
    protocol["resolutions"] = [
        {
            "resolution_id": f"isbn-resolution-{index}",
            "reference": {
                "seed_work_id": selection["work_id"],
                "seed_version_id": selection["selected_version_ids"][0],
                "position_in_list": position,
            },
            "status": "resolved",
            "reason": "O ISBN literal foi conferido na entrada observada da fixture.",
            "identity": {"scheme": "isbn", "value": "9780000000001"},
            "target": {
                "kind": "external_identity",
                "version_kind": "published",
                "publication_language": "pt",
            },
            "evidence": {
                "path": str(document),
                "sha256": sha(document),
                "locator": f"references[{position}]",
            },
        }
        for index, (selection, document, position) in enumerate(positions, 1)
    ]
    protocol_path = write_json(tmp_path / "isbn-resolution.json", protocol)
    result = run_module(
        "academic_research.snowball", "collect", "--workspace", str(tmp_path), "--study", study_id,
        "--run", run["run_id"], "--protocol", str(protocol_path),
    )
    assert result.returncode == 0, result.stderr
    collection = json.loads(result.stdout)["snowball"]
    shared = next(
        item for item in collection["common_references"]
        if item["identity"].get("kind") == "isbn"
    )
    assert shared["identity"]["value"] == "9780000000001"
    assert shared["seed_reference_count"] == 2
    assert shared["work_id"] is not None
    assert len(shared["version_ids"]) == 1
    assert any(
        item["resolution_status"] == "unresolved"
        for item in collection["reference_occurrences"]
    )


def test_retomada_preserva_diretorio_de_primeira_tentativa_interrompida(
    tmp_path: Path, seed_server: str
) -> None:
    study_id, run, ranking = prepare_selected_run(tmp_path, seed_server)
    ranking_file = tmp_path / "estudos" / study_id / "federation" / "runs" / run["run_id"] / "rankings" / f"{ranking['ranking_id']}.json"
    protocol = snowball_http_protocol(run, ranking, sha(ranking_file), seed_server)
    protocol_path = write_json(tmp_path / "interrupted.json", protocol)
    snowball_root = ranking_file.parent.parent / "snowballs"
    partial = snowball_root / protocol["snowball_id"]
    partial.mkdir(parents=True)
    write_json(partial / "seeds.json", {"partial": "written before interruption"})
    write_json(partial / "attempts" / "000001.json", {"partial": True})

    resumed = run_module(
        "academic_research.snowball", "collect", "--workspace", str(tmp_path), "--study", study_id,
        "--run", run["run_id"], "--protocol", str(protocol_path),
    )
    assert resumed.returncode == 0, resumed.stderr
    collection = json.loads(resumed.stdout)["snowball"]
    recovery = collection["recovered_interrupted_path"]
    assert isinstance(recovery, str)
    preserved = ranking_file.parent.parent / recovery
    assert json.loads((preserved / "seeds.json").read_text())["partial"] == "written before interruption"
    assert json.loads((preserved / "attempts" / "000001.json").read_text())["partial"] is True
    assert (partial / "collection.json").is_file()


def test_rejeita_rota_para_descoberto_e_detecta_corrupcao_da_lista(
    tmp_path: Path, seed_server: str
) -> None:
    study_id, run, _, collection, protocol_path = collect_case(tmp_path, seed_server)
    protocol = json.loads(protocol_path.read_text())
    sentinel = write_json(tmp_path / "second-layer-sentinel.json", {"references": [{"raw": "não ler"}]})
    protocol["routes"].append({
        "seed_work_id": collection["not_expanded_work_ids"][0],
        "seed_version_id": "version-not-a-seed",
        "route": {"kind": "local_json", "path": str(sentinel), "sha256": sha(sentinel), "observed_at": "2026-09-13T16:00:00+00:00", "location": "segunda camada proibida", "completeness": "complete", "limitation": "sentinela", "mapping": reference_mapping()},
    })
    invalid_path = write_json(tmp_path / "second-layer-invalid.json", protocol)
    blocked = run_module(
        "academic_research.snowball", "collect", "--workspace", str(tmp_path), "--study", study_id, "--run", run["run_id"], "--protocol", str(invalid_path),
    )
    assert blocked.returncode == 2
    assert "exatamente às sementes congeladas" in blocked.stderr
    assert sentinel.read_text(encoding="utf-8") == json.dumps({"references": [{"raw": "não ler"}]}, ensure_ascii=False, indent=2) + "\n"

    snowball_dir = tmp_path / "estudos" / study_id / "federation" / "runs" / run["run_id"] / "snowballs" / collection["snowball_id"]
    raw = next((snowball_dir / "raw").rglob("*.json"))
    raw.write_text("{}", encoding="utf-8")
    shown = run_module(
        "academic_research.snowball", "show", "--workspace", str(tmp_path), "--study", study_id, "--run", run["run_id"], "--snowball", collection["snowball_id"],
    )
    assert shown.returncode == 2
    assert "snapshot da lista" in shown.stderr.lower()


def test_add_commands_publico() -> None:
    import argparse

    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="group", required=True)
    snowball.add_commands(subparsers)
    args = parser.parse_args(["snowball", "show", "--workspace", "/tmp/w", "--study", "estudo-00000000-0000-0000-0000-000000000000", "--run", "federation-example", "--snowball", "snowball-example"])
    assert args.group == "snowball"
    assert args.snowball_command == "show"
