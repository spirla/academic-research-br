#!/usr/bin/env python3
"""Executa um miniestudo científico sintético pelas interfaces públicas do plugin."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse


PLUGIN_ROOT = Path(__file__).resolve().parents[2]
CLI = PLUGIN_ROOT / "scripts" / "academic-research"
NOW = "2026-09-13T20:00:00+00:00"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path: Path, value: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def write_text_pdf(path: Path, title: str, doi: str, lines: list[str]) -> Path:
    """Cria um PDF textual mínimo e determinístico para a demonstração sintética."""

    def escaped(value: str) -> str:
        return value.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    commands = ["BT", "/F1 11 Tf", "72 760 Td"]
    for index, line in enumerate(lines):
        if index:
            commands.append("0 -22 Td")
        commands.append(f"({escaped(line)}) Tj")
    commands.append("ET")
    stream = ("\n".join(commands) + "\n").encode("ascii")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode("ascii") + b" >>\nstream\n" + stream + b"endstream",
        (
            f"<< /Title ({escaped(title)}) /Author (Synthetic fixture) "
            f"/Subject ({escaped(doi)}) >>"
        ).encode("ascii"),
    ]
    content = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number, item in enumerate(objects, 1):
        offsets.append(len(content))
        content.extend(f"{number} 0 obj\n".encode("ascii"))
        content.extend(item)
        content.extend(b"\nendobj\n")
    xref = len(content)
    content.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    content.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        content.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    content.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R /Info 6 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode(
            "ascii"
        )
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


class Demo:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.workspace = root / "workspace"
        self.inputs = root / "inputs"
        self.commands: list[dict[str, Any]] = []

    def run(self, *args: str, expected: int = 0) -> dict[str, Any]:
        command = [sys.executable, str(CLI), *args]
        result = subprocess.run(
            command,
            cwd=self.root,
            text=True,
            capture_output=True,
            check=False,
        )
        self.commands.append(
            {
                "kind": "plugin_cli",
                "command": command,
                "args": list(args),
                "exit_code": result.returncode,
                "stdout": result.stdout,
                "stderr": result.stderr,
            }
        )
        if result.returncode != expected:
            raise RuntimeError(
                f"comando falhou ({result.returncode}, esperado {expected}): {args}\n{result.stderr}"
            )
        return json.loads(result.stdout) if result.stdout.strip() else {}

    def run_external(
        self, command: list[str], *, purpose: str, expected: int = 0
    ) -> subprocess.CompletedProcess[str]:
        result = subprocess.run(
            command,
            cwd=self.root,
            text=True,
            capture_output=True,
            check=False,
        )
        self.commands.append(
            {
                "kind": "local_process",
                "purpose": purpose,
                "command": command,
                "args": command[1:],
                "exit_code": result.returncode,
                "stdout": result.stdout,
                "stderr": result.stderr,
            }
        )
        if result.returncode != expected:
            raise RuntimeError(
                f"processo local falhou ({result.returncode}, esperado {expected}): "
                f"{command}\n{result.stderr}"
            )
        return result


class FixtureHandler(BaseHTTPRequestHandler):
    requests: list[dict[str, Any]] = []

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        self.__class__.requests.append({"path": parsed.path, "query": query})
        if parsed.path == "/works":
            payload = {
                "records": [
                    {
                        "id": "seed-pt",
                        "title": "Revisao assistida e conferencia humana",
                        "doi": "10.5555/demo.seed.pt",
                        "language": "pt",
                        "year": 2025,
                        "version": "published",
                        "url": "https://publicacao.example/demo.seed.pt",
                        "citations": 3,
                    },
                    {
                        "id": "seed-en",
                        "title": "Assisted review and human verification",
                        "doi": "10.5555/demo.seed.en",
                        "language": "en",
                        "year": 2024,
                        "version": "published",
                        "url": "https://repository.example/demo.seed.en",
                        "citations": None,
                    },
                ]
            }
        elif parsed.path == "/references":
            seed = query.get("seed", [""])[0]
            common = {
                "raw": "Limites da revisão automatizada, 2022.",
                "doi": "10.5555/demo.counterpoint",
                "title": "Limites da revisão automatizada",
                "language": "pt",
                "year": 2022,
                "version": "published",
                "publication_url": "https://publicacao.example/demo.counterpoint",
                "locator": "referências[1]",
            }
            payload = {"references": [common]}
            if seed.endswith(".pt"):
                payload["references"].append(
                    {
                        "raw": "Manual verification in assisted writing, 2023.",
                        "doi": "10.5555/demo.complement",
                        "title": "Manual verification in assisted writing",
                        "language": "en",
                        "year": 2023,
                        "version": "published",
                        "publication_url": "https://repository.example/demo.complement",
                        "locator": "referências[2]",
                    }
                )
        else:
            self.send_response(404)
            self.end_headers()
            return
        body = json.dumps(payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        return


def federation_protocol(base_url: str) -> dict[str, Any]:
    def field(path: list[str], **extra: Any) -> dict[str, Any]:
        return {"path": path, **extra}

    queries = [
        {
            "query_id": "revisao-pt",
            "query_language": "pt",
            "publication_language_targets": ["pt"],
            "query": "revisão científica assistida conferência humana",
            "filters": {"from_year": 2020},
            "parameters": {},
        },
        {
            "query_id": "review-en",
            "query_language": "en",
            "publication_language_targets": ["en"],
            "query": "AI-assisted scientific review human verification",
            "filters": {"from_year": 2020},
            "parameters": {},
        },
    ]
    route = {
        "kind": "http_json",
        "endpoint": f"{base_url}/works",
        "allowed_origins": [base_url],
        "query_parameter": "query",
        "fixed_parameters": {},
        "timeout_seconds": 5,
        "max_bytes": 100_000,
        "max_pages": 1,
        "max_redirects": 0,
        "pagination": {"kind": "none"},
        "mapping": {
            "items_path": ["records"],
            "fields": {
                "remote_id": field(["id"]),
                "title": field(["title"]),
                "doi": field(["doi"]),
                "publication_language": field(["language"]),
                "publication_year": field(["year"]),
                "authors": field(["authors"]),
                "citation_count": field(["citations"]),
                "publication_url": field(["url"]),
                "version_kind": field(["version"]),
            },
        },
    }
    catalog = {
        "provenance": "official",
        "installation_status": "not_applicable",
        "connection_status": "not_tested",
        "observed_at": NOW,
        "documentation_url": base_url,
        "prerequisites": [],
        "license_note": "Servidor local da demonstração; metadados inteiramente sintéticos.",
    }
    return {
        "schema_version": 2,
        "protocol_id": "demo-multibase-v1",
        "case": "synthetic_integrated_demo",
        "study_context": {
            "area_or_object": "escrita acadêmica assistida",
            "question": "Em que condições a assistência ajuda sem dispensar conferência?",
        },
        "criteria": {
            "version": "demo-criteria-v1",
            "ordering_dimensions": [
                "pertinence",
                "examined_contribution_quality",
                "contextual_influence",
            ],
            "weights": None,
            "note": "Julgamento comparativo explícito no caso sintético.",
        },
        "sources": [
            {
                "source_id": "repositorio-local-configurado",
                "label": "Repositório local configurado para a demonstração",
                "catalog": catalog,
                "route": route,
                "queries": queries,
            },
            {
                "source_id": "base-institucional-informada",
                "label": "Base institucional informada no estudo",
                "catalog": {
                    **catalog,
                    "installation_status": "not_observed",
                    "connection_status": "prerequisite_pending",
                    "prerequisites": ["sessão institucional não observada"],
                },
                "route": {
                    "kind": "pending",
                    "channel": "browser",
                    "reason": "Acesso institucional não foi usado na demonstração local.",
                },
                "queries": queries,
            },
        ],
    }


def ranking_input(run: dict[str, Any]) -> dict[str, Any]:
    items = []
    for position, work in enumerate(run["works"], 1):
        occurrence_ids = [item["occurrence_id"] for item in work["origins"]]
        items.append(
            {
                "work_id": work["work_id"],
                "position": position,
                "eligibility": "eligible",
                "priority": "core" if position == 1 else "counterpoint",
                "access": "available",
                "selection_status": "selected",
                "selected_version_ids": [item["version_id"] for item in work["versions"]],
                "roles": ["fundamento" if position == 1 else "contraponto"],
                "pertinence": {
                    "status": "examined_fixture",
                    "basis": "O metadado sintético trata diretamente da pergunta.",
                    "evidence_occurrence_ids": occurrence_ids,
                },
                "contribution_quality": {
                    "status": "provisional",
                    "basis": "A qualidade permanece provisória até o exame do texto integral.",
                    "evidence_occurrence_ids": occurrence_ids,
                },
                "influence": {
                    "status": "contextualized" if position == 1 else "unknown",
                    "basis": "A métrica contextual não determinou a seleção.",
                    "evidence_occurrence_ids": occurrence_ids,
                    "metrics": (
                        [
                            {
                                "source_id": "repositorio-local-configurado",
                                "count": 3,
                                "observed_at": NOW,
                                "context": "Contagem sintética do servidor local.",
                                "comparison_limit": "Sem normalização por idade ou campo.",
                            }
                        ]
                        if position == 1
                        else []
                    ),
                },
                "comparative_justification": (
                    "Primeiro por tratar da condição central; o segundo permanece selecionado "
                    "como contraponto, apesar de métrica desconhecida."
                ),
            }
        )
    return {
        "schema_version": 1,
        "ranking_id": "demo-ranking-v1",
        "run_id": run["run_id"],
        "run_sha256": run["artifact_sha256"],
        "criteria_version": "demo-criteria-v1",
        "assessed_at": NOW,
        "assessment_origin": {
            "kind": "controlled_fixture",
            "identifier": "demo-human-choice-fixture",
            "synthetic": True,
        },
        "items": items,
    }


def acquisition_input(works: list[dict[str, Any]], batch_id: str) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "batch_id": batch_id,
        "case": "synthetic_integrated_demo",
        "policy": {
            "authorized": True,
            "destination": "fontes-adquiridas",
            "allowed_routes": ["open_publication"],
            "max_attempts_per_route": 2,
            "library": {"library_key": "users/0", "collection_key": "DEMO-SYNTHETIC"},
            "zotero_write_authorized": False,
        },
        "zotero": {
            "mode": "not_executed",
            "capability_observation": {
                "observed_at": NOW,
                "method": "Inventário controlado da demonstração; nenhum conector chamado.",
                "tools": [],
            },
            "export": {"path": f"referencias/{batch_id}.bib"},
        },
        "works": [
            {
                "work_id": work["work_id"],
                "study_key": work["work_id"],
                "version_key": work["version_id"],
                "title": work["title"],
                "authors": ["Autoria Sintética"],
                "year": 2026,
                "importance": work["priority"],
                "identifiers": {
                    "doi": work["doi"],
                    "library_key": "users/0",
                    "item_key": None,
                    "citekey": f"demo{batch_id.replace('-', '')}{index}",
                },
                "expected_document": {
                    "media_type": "application/pdf",
                    "title": work["title"],
                    "doi": work["doi"],
                },
                "routes": [
                    {
                        "kind": "open_publication",
                        "status": "available",
                        "source_path": str(work["pdf_path"]),
                        "origin": "controlled_local_fixture",
                        "retrieved_at": NOW,
                        "access_type": "local_controlled",
                    }
                ],
            }
            for index, work in enumerate(works, 1)
        ],
    }


def snowball_protocol(
    base_url: str, run: dict[str, Any], ranking: dict[str, Any], ranking_file: Path
) -> dict[str, Any]:
    mapping = {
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
    doi_by_work = {
        work["work_id"]: work["identity"]["doi"] for work in run["works"]
    }
    routes = []
    for selected in ranking["selected_works"]:
        for version_id in selected["selected_version_ids"]:
            routes.append(
                {
                    "seed_work_id": selected["work_id"],
                    "seed_version_id": version_id,
                    "route": {
                        "kind": "http_json",
                        "endpoint": f"{base_url}/references",
                        "allowed_origins": [base_url],
                        "query_parameter": "seed",
                        "seed_query_value": "doi",
                        "fixed_parameters": {},
                        "headers": {"Accept": "application/json"},
                        "timeout_seconds": 5,
                        "max_bytes": 100_000,
                        "max_pages": 1,
                        "max_redirects": 0,
                        "pagination": {"kind": "none"},
                        "observed_at": NOW,
                        "location": f"lista sintética de {doi_by_work[selected['work_id']]}",
                        "completeness": "complete",
                        "limitation": "Servidor local retorna a lista declarada do caso.",
                        "mapping": mapping,
                    },
                }
            )
    return {
        "schema_version": 1,
        "snowball_id": "demo-snowball-one-layer",
        "case": "synthetic_integrated_demo",
        "run_id": run["run_id"],
        "run_sha256": run["artifact_sha256"],
        "ranking_id": ranking["ranking_id"],
        "ranking_sha256": sha(ranking_file),
        "routes": routes,
        "resolutions": [],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    root = args.output.resolve()
    if root.exists():
        raise SystemExit(f"o destino já existe: {root}")
    root.mkdir(parents=True)
    demo = Demo(root)
    demo.run_external(
        ["git", "init", "--initial-branch=main", str(root)],
        purpose="initialize_synthetic_article_repository",
    )
    server = ThreadingHTTPServer(("127.0.0.1", 0), FixtureHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_port}"
    try:
        opened = demo.run(
            "open",
            "--workspace",
            str(demo.workspace),
            "--idea",
            "CASO SINTÉTICO: examinar quando a assistência ajuda a revisão sem dispensar conferência.",
            "--mode",
            "gerenciada",
            "--question",
            "PERGUNTA SINTÉTICA: qual limite substantivo deve orientar o estudo?",
        )
        study_id = opened["study_id"]
        demo.run(
            "respond",
            "--workspace",
            str(demo.workspace),
            "--study",
            study_id,
            "--text",
            "RESPOSTA SINTÉTICA: resultados assistidos só entram após conferência da fonte.",
        )
        study = demo.workspace / "estudos" / study_id
        record = json.loads((study / "registro.json").read_text(encoding="utf-8"))
        response_id = next(
            item["id"] for item in reversed(record["events"]) if item["kind"] == "human_response"
        )
        summary = write_json(
            demo.inputs / "scope-summary.json",
            {
                "decisions": [
                    {
                        "text": "Resultados assistidos exigem conferência da fonte.",
                        "source_event_ids": [response_id],
                    }
                ],
                "proposals": [
                    {
                        "text": "Comparar assistência com conferência e com erro preservado.",
                        "source_event_ids": [],
                    }
                ],
                "rival_hypotheses": [
                    {
                        "text": "O ganho observado pode decorrer do protocolo de conferência.",
                        "source_event_ids": [],
                    }
                ],
                "open_questions": [],
                "next_task": {
                    "id": "buscar-fontes",
                    "delivery": "Coleta PT/EN e seleção fundamentada.",
                    "dependencies": [],
                },
            },
        )
        demo.run(
            "summarize",
            "--workspace",
            str(demo.workspace),
            "--study",
            study_id,
            "--scope-file",
            str(summary),
        )

        repository = root
        repository_preparation = demo.run(
            "repository-prepare",
            "--destination",
            str(repository),
            "--scope-file",
            str(study / "registro.json"),
        )
        repository_decision = demo.run(
            "repository-record",
            "--destination",
            str(repository),
            "--kind",
            "decision",
            "--object",
            "limite-do-estudo",
            "--text",
            "DECISÃO SINTÉTICA: conferir fontes antes de sustentar afirmações.",
            "--source-ref",
            response_id,
            "--synthetic",
        )
        demo.run("repository-resume", "--destination", str(repository))

        protocol_file = write_json(demo.inputs / "federation-protocol.json", federation_protocol(base_url))
        run = demo.run(
            "federation",
            "run",
            "--workspace",
            str(demo.workspace),
            "--study",
            study_id,
            "--protocol",
            str(protocol_file),
        )
        ranking_file_input = write_json(demo.inputs / "ranking-input.json", ranking_input(run))
        ranking = demo.run(
            "federation",
            "rank",
            "--workspace",
            str(demo.workspace),
            "--study",
            study_id,
            "--run",
            run["run_id"],
            "--input",
            str(ranking_file_input),
        )
        ranking_file = (
            study
            / "federation"
            / "runs"
            / run["run_id"]
            / "rankings"
            / f"{ranking['ranking_id']}.json"
        )
        demo.run(
            "corpus",
            "init",
            "--workspace",
            str(demo.workspace),
            "--study",
            study_id,
            "--run",
            run["run_id"],
            "--ranking",
            ranking["ranking_id"],
        )
        selected = []
        works_by_id = {item["work_id"]: item for item in run["works"]}
        for item in ranking["selected_works"]:
            work = works_by_id[item["work_id"]]
            for version_id in item["selected_version_ids"]:
                is_english = work["identity"]["doi"].endswith(".en")
                title = work["titles_observed"][0]
                pdf_path = demo.inputs / "pdf" / f"{item['work_id']}-{version_id}.pdf"
                write_text_pdf(
                    pdf_path,
                    title,
                    work["identity"]["doi"],
                    (
                        [
                            "The assisted review preserved an error.",
                            "The error changed only after the source was checked.",
                            "Synthetic scientific fixture in English.",
                        ]
                        if is_english
                        else [
                            "A revisao assistida localizou trechos relevantes.",
                            "A conclusao ainda exigiu conferencia manual da fonte.",
                            "Fixture cientifica sintetica em portugues.",
                        ]
                    ),
                )
                selected.append(
                    {
                        "work_id": item["work_id"],
                        "version_id": version_id,
                        "priority": item["priority"],
                        "doi": work["identity"]["doi"],
                        "title": title,
                        "pdf_path": pdf_path,
                    }
                )
        seed_batch_id = "demo-seeds-batch"
        seed_batch = write_json(
            demo.inputs / "seed-acquisition.json", acquisition_input(selected, seed_batch_id)
        )
        demo.run(
            "acquisition",
            "run",
            "--workspace",
            str(demo.workspace),
            "--study",
            study_id,
            "--input",
            str(seed_batch),
        )
        seed_corpus_items = []
        for item in selected:
            ingested = demo.run(
                "corpus",
                "ingest",
                "--workspace",
                str(demo.workspace),
                "--study",
                study_id,
                "--work",
                item["work_id"],
                "--version",
                item["version_id"],
                "--batch",
                seed_batch_id,
            )
            seed_corpus_items.append(ingested["item"])

        snowball_input = write_json(
            demo.inputs / "snowball-protocol.json",
            snowball_protocol(base_url, run, ranking, ranking_file),
        )
        collection_output = demo.run(
            "snowball",
            "collect",
            "--workspace",
            str(demo.workspace),
            "--study",
            study_id,
            "--run",
            run["run_id"],
            "--protocol",
            str(snowball_input),
        )
        collection = collection_output["snowball"]
        selections = []
        for candidate in collection["complement_candidates"]:
            selected_candidate = candidate["identity"].get("doi") == "10.5555/demo.complement"
            selections.append(
                {
                    "candidate_id": candidate["candidate_id"],
                    "decision": "selected" if selected_candidate else "uncertain",
                    "role": "counterpoint" if selected_candidate else "other",
                    "priority": "counterpoint" if selected_candidate else None,
                    "selected_version_ids": [candidate["version_id"]] if selected_candidate else [],
                    "reason": (
                        "Contrapõe a interpretação universal no caso sintético."
                        if selected_candidate
                        else "A pertinência permanece incerta na demonstração."
                    ),
                    "evidence_reference_ids": candidate["reference_ids"],
                    "frequency_not_determinative_note": "Frequência local não determina seleção nem impacto.",
                }
            )
        selection_file = write_json(
            demo.inputs / "snowball-selection.json",
            {
                "schema_version": 1,
                "selection_id": "demo-complement-selection",
                "collection_sha256": collection["artifact_sha256"],
                "assessed_at": NOW,
                "assessment_origin": {
                    "kind": "controlled_fixture",
                    "identifier": "demo-complement-choice",
                    "synthetic": True,
                },
                "question_argument_context": {
                    "question": "Em que condições a assistência ajuda?",
                    "argument": "Uma conclusão universal deve ser testada contra falhas preservadas.",
                },
                "items": selections,
            },
        )
        snowball_manifest = demo.run(
            "snowball",
            "select",
            "--workspace",
            str(demo.workspace),
            "--study",
            study_id,
            "--run",
            run["run_id"],
            "--snowball",
            collection["snowball_id"],
            "--input",
            str(selection_file),
        )
        snowball_manifest_path = (
            study
            / "federation"
            / "runs"
            / run["run_id"]
            / "snowballs"
            / collection["snowball_id"]
            / "manifest.json"
        )
        contrast_file = write_json(
            demo.inputs / "consensus-contrast.json",
            {
                "schema_version": 1,
                "contrast_id": "demo-consensus-unavailable",
                "run_id": run["run_id"],
                "run_sha256": run["artifact_sha256"],
                "recorded_at": NOW,
                "snowball": {
                    "status": "completed",
                    "layer_count": 1,
                    "artifact_path": str(snowball_manifest_path),
                    "sha256": sha(snowball_manifest_path),
                },
                "consensus": {
                    "status": "not_executed",
                    "reason": "Nenhum conector Consensus foi observado nesta execução local.",
                    "capability_observation": {
                        "observed_at": NOW,
                        "method": "controlled_runtime_inventory",
                        "tools": [],
                    },
                },
                "matches": [],
                "exclusive_candidates": [],
                "corpus_exclusive_work_ids": [item["work_id"] for item in snowball_manifest["selected_works"]],
                "divergences": [],
            },
        )
        contrast = demo.run(
            "federation",
            "contrast",
            "--workspace",
            str(demo.workspace),
            "--study",
            study_id,
            "--run",
            run["run_id"],
            "--input",
            str(contrast_file),
        )
        demo.run(
            "corpus",
            "additions",
            "--workspace",
            str(demo.workspace),
            "--study",
            study_id,
            "--snowball-manifest",
            str(snowball_manifest_path),
        )
        complement = next(
            item for item in snowball_manifest["selected_works"] if item["selection_origin"] == "snowball_complement"
        )
        complement_work = {
            "work_id": complement["work_id"],
            "version_id": complement["selected_version_ids"][0],
            "priority": complement["priority"],
            "doi": complement["canonical_reference"]["doi"],
            "title": "Manual verification in assisted writing",
            "pdf_path": demo.inputs / "pdf" / "complement.pdf",
        }
        write_text_pdf(
            complement_work["pdf_path"],
            complement_work["title"],
            complement_work["doi"],
            [
                "Manual verification changed the initial interpretation.",
                "The source contradicted the universal benefit claim.",
                "Synthetic scientific complement in English.",
            ],
        )
        complement_batch_id = "demo-complement-batch"
        complement_batch = write_json(
            demo.inputs / "complement-acquisition.json",
            acquisition_input([complement_work], complement_batch_id),
        )
        demo.run(
            "acquisition",
            "run",
            "--workspace",
            str(demo.workspace),
            "--study",
            study_id,
            "--input",
            str(complement_batch),
        )
        complement_corpus = demo.run(
            "corpus",
            "ingest",
            "--workspace",
            str(demo.workspace),
            "--study",
            study_id,
            "--work",
            complement_work["work_id"],
            "--version",
            complement_work["version_id"],
            "--batch",
            complement_batch_id,
            "--language",
            "en",
            "--version-kind",
            "publishedVersion",
        )["item"]

        # A segunda metade liga fichamento, argumento, análise, escrita e revisão.
        complete_late_stages(
            demo,
            study_id,
            study,
            repository,
            repository_preparation,
            repository_decision,
            run,
            ranking,
            seed_corpus_items,
            complement_corpus,
            snowball_manifest_path,
            contrast,
        )
    finally:
        server.shutdown()
        thread.join()
    return 0


def complete_late_stages(
    demo: Demo,
    study_id: str,
    study: Path,
    repository: Path,
    repository_preparation: dict[str, Any],
    repository_decision: dict[str, Any],
    run: dict[str, Any],
    ranking: dict[str, Any],
    seed_items: list[dict[str, Any]],
    complement_item: dict[str, Any],
    snowball_manifest_path: Path,
    contrast: dict[str, Any],
) -> None:
    contrary_item = next(
        item
        for item in seed_items
        if item["canonical_reference"].get("doi") == "10.5555/demo.seed.en"
    )
    source_id = contrary_item["source_registration"]["source_id"]
    source_sha = contrary_item["source_registration"]["source_sha256"]
    source_md = study / contrary_item["source_registration"]["stored_relative_path"]
    lines = source_md.read_text(encoding="utf-8").splitlines()
    passage = "The assisted review preserved an error."
    passage_line = next(index for index, line in enumerate(lines, 1) if passage in line)
    note_input = write_json(
        demo.inputs / "source-note.json",
        {
            "source_id": source_id,
            "source_sha256": source_sha,
            "claim": "A revisão assistida sempre elimina erros.",
            "support": "contrary",
            "passage": {
                "text": passage,
                "start_line": passage_line,
                "end_line": passage_line,
            },
            "source_position": "O caso sintético preservou um erro até a conferência da fonte.",
            "interpretation": "A passagem contraria o benefício universal inicialmente proposto.",
            "hypothesis": "A utilidade depende da conferência e do tipo de tarefa.",
            "assessment": {
                "relevance": {"status": "examined", "text": "Incide diretamente sobre a proposição universal."},
                "method": {"status": "not_examined", "text": "A fixture não sustenta inferência metodológica."},
                "limitations": {"status": "examined", "text": "Conteúdo científico inteiramente sintético."},
                "quality_status": "provisional",
            },
        },
    )
    note = demo.run(
        "source-note",
        "--workspace",
        str(demo.workspace),
        "--study",
        study_id,
        "--note-file",
        str(note_input),
    )["note"]
    note_path = study / "fichamentos" / f"{note['note_id']}.json"

    execution_file = write_json(
        demo.inputs / "discussion-execution.json",
        {
            "schema_version": 1,
            "synthetic": True,
            "conductor": {
                "model": None,
                "effort": None,
                "session_id": None,
                "read_only": False,
                "transport_status": "not_executed_fixture",
                "evidence_path": None,
            },
            "participants": [
                {
                    "participant_id": "interlocutor-simulado",
                    "label": "Interlocutor simulado",
                    "role": "questioner",
                    "context_kind": "simulated_role",
                    "model": None,
                    "effort": None,
                    "session_id": None,
                    "read_only": True,
                    "transport_status": "simulated",
                    "evidence_path": None,
                }
            ],
        },
    )
    discussion_dir = demo.root / "discussion"
    discussion = demo.run(
        "discussion-open",
        "--study-record",
        str(study / "registro.json"),
        "--kind",
        "debate",
        "--evidence-scope",
        "single_source",
        "--object",
        "A revisão assistida sempre elimina erros.",
        "--source-note",
        str(note_path),
        "--execution-file",
        str(execution_file),
        "--destination",
        str(discussion_dir),
    )
    discussion_id = discussion["session_id"]
    discussion_event = write_json(
        demo.inputs / "discussion-event.json",
        {
            "schema_version": 1,
            "session_id": discussion_id,
            "synthetic": True,
            "kind": "position",
            "actor": "participant",
            "origin": "model_derived",
            "text": "A fonte contradiz a formulação universal; a posição fica preservada.",
            "participant_id": "interlocutor-simulado",
            "reply_to": None,
            "source_refs": [note["note_id"]],
            "relation_refs": [],
        },
    )
    demo.run(
        "discussion-record",
        "--session",
        str(discussion_dir),
        "--event-file",
        str(discussion_event),
    )
    demo.run("discussion-resume", "--session", str(discussion_dir))

    record = json.loads((study / "registro.json").read_text(encoding="utf-8"))
    response_id = next(
        item["id"] for item in record["events"] if item["kind"] == "human_response"
    )
    evidence = {
        "note_id": note["note_id"],
        "source_id": note["source_id"],
        "source_sha256": note["source_sha256"],
        "support": note["support"],
    }

    def attributed(
        text: str, attribution: str = "model_proposal", sources: list[str] | None = None
    ) -> dict[str, Any]:
        return {"text": text, "attribution": attribution, "source_event_ids": sources or []}

    claim_id = "claim-benefit-qualified"
    argument_input = write_json(
        demo.inputs / "argument.json",
        {
            "study_version": record["version"],
            "supersedes": None,
            "change": {"kinds": [], "reason": None, "source_event_ids": [], "reopen_record_ids": []},
            "question": attributed(record["idea"], "researcher_observed", [record["events"][0]["id"]]),
            "design": attributed("Estudo sintético com fonte contrária e análise descritiva curta."),
            "researcher_decisions": [
                attributed(
                    "Conferir a fonte antes de sustentar resultados assistidos.",
                    "researcher_observed",
                    [response_id],
                )
            ],
            "intended_contribution": attributed(
                "Propor que a assistência pode ajudar sob conferência, sem benefício universal."
            ),
            "claims": [
                {
                    "claim_id": claim_id,
                    "claim_type": "interpretation",
                    "statement": attributed(
                        "A evidência sintética exige qualificar a utilidade pela conferência da fonte.",
                        "model_derived",
                    ),
                    "evidence": [evidence],
                }
            ],
            "literature_comparison": {
                "examined_note_ids": [note["note_id"]],
                "positions_and_methods": "A passagem registra erro preservado até a conferência.",
                "counterpoints_and_limits": "Uma fixture e uma análise descritiva não autorizam generalização.",
                "originality_status": "not_certified",
            },
            "objections": [
                {
                    "objection_id": "universalidade-contradita",
                    "best_alternative": "O ganho decorre da conferência, não da assistência isolada.",
                    "evidence": [evidence],
                    "effect_on_scope": "Restringe a conclusão às condições examinadas.",
                    "could_change_conclusion": "Fontes comparativas adicionais poderiam alterar o alcance.",
                }
            ],
            "sections": [
                {
                    "section_id": "resultado-e-limite",
                    "function": "Integrar fonte contrária e resultado descritivo.",
                    "main_claim_id": claim_id,
                    "supporting_claim_ids": [],
                    "development": "Mostrar o erro preservado e qualificar a conclusão.",
                    "transition_to": None,
                }
            ],
            "intended_conclusion": attributed(
                "A assistência pode localizar material, mas a conferência permanece necessária."
            ),
            "format": {
                "kind": "empirical_article",
                "rationale": "A demonstração contém uma análise descritiva mínima e uma fonte contrária.",
            },
        },
    )
    argument = demo.run(
        "argument-record",
        "--workspace",
        str(demo.workspace),
        "--study",
        study_id,
        "--argument-file",
        str(argument_input),
    )["argument"]
    argument_path = study / "argumentos" / f"{argument['argument_id']}.json"

    data = study / "dados" / "observacoes.csv"
    data.parent.mkdir(exist_ok=True)
    data.write_text("case,located,verified\na,1,1\nb,1,0\nc,0,0\n", encoding="utf-8")
    dictionary = write_json(
        study / "dados" / "dicionario.json",
        {"case": "caso sintético", "located": "trecho localizado", "verified": "trecho conferido"},
    )
    artifact = lambda path, artifact_id: {
        "artifact_id": artifact_id,
        "relative_path": path.relative_to(study).as_posix(),
        "sha256": sha(path),
        "version": "fixture-1",
    }
    plan_input = write_json(
        demo.inputs / "analysis-plan.json",
        {
            "schema_version": 1,
            "study_version": record["version"],
            "supersedes": None,
            "analysis_type": "quantitative",
            "question": "Quantos casos localizaram e conferiram o trecho?",
            "design": "Descrição exploratória de três casos sintéticos.",
            "unit_of_analysis": "Uma linha por caso sintético.",
            "data_inputs": [artifact(data, "data-cases")],
            "data_dictionary": artifact(dictionary, "data-dictionary"),
            "exclusion_criteria": ["Nenhuma linha excluída."],
            "phase": "exploratory",
            "plan": {
                "methods": ["Somar indicadores binários."],
                "parameters": {"missing_policy": "preserve", "duplicate_policy": "flag_only"},
                "assumptions": ["Os valores são fixtures sintéticas."],
                "selection_rule": "Executar independentemente da direção do resultado.",
            },
            "desired_outputs": ["result_table", "static_figure", "executable_code"],
            "permissions": {
                "read_inputs": True,
                "write_analysis_outputs": True,
                "modify_inputs": False,
                "apply_exclusions": False,
                "send_to_additional_services": False,
            },
            "specialists": [
                {
                    "skill": "analyze-data-quality",
                    "decision": "use",
                    "availability": "verified_local_skill",
                    "task": "Conferir linhas e valores sem modificar dados.",
                    "review_mode": "authoring",
                },
                {
                    "skill": "jupyter-notebooks",
                    "decision": "unavailable",
                    "availability": "missing_runtime_dependencies",
                    "task": "Notebook não é necessário para as somas.",
                    "review_mode": "authoring",
                },
                {
                    "skill": "visualize-data",
                    "decision": "use",
                    "availability": "verified_local_skill",
                    "task": "Gerar figura SVG simples.",
                    "review_mode": "authoring",
                },
                {
                    "skill": "validate-data",
                    "decision": "use",
                    "availability": "verified_local_skill",
                    "task": "Recalcular somas e conferir limites.",
                    "review_mode": "read_only",
                },
            ],
        },
    )
    plan = demo.run(
        "analysis-plan-record",
        "--workspace",
        str(demo.workspace),
        "--study",
        study_id,
        "--plan-file",
        str(plan_input),
    )["plan"]
    execution = study / "analises" / "demo-execution"
    execution.mkdir()
    analysis_code = execution / "analyze.py"
    analysis_code.write_text(
        "import csv,json,pathlib,sys\n"
        "source,out,figure=map(pathlib.Path,sys.argv[1:])\n"
        "rows=list(csv.DictReader(source.open(encoding='utf-8')))\n"
        "value={'cases':len(rows),'located':sum(int(r['located']) for r in rows),'verified':sum(int(r['verified']) for r in rows)}\n"
        "out.write_text(json.dumps(value,sort_keys=True)+'\\n',encoding='utf-8')\n"
        "figure.write_text('<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"320\" height=\"180\"><title>Casos localizados e conferidos</title><rect x=\"60\" y=\"40\" width=\"70\" height=\"100\"/><rect x=\"190\" y=\"90\" width=\"70\" height=\"50\"/></svg>\\n',encoding='utf-8')\n",
        encoding="utf-8",
    )
    result_table = execution / "result.json"
    figure = execution / "figure.svg"
    demo.run_external(
        [sys.executable, str(analysis_code), str(data), str(result_table), str(figure)],
        purpose="execute_synthetic_analysis",
    )
    environment = write_json(
        execution / "environment.json",
        {"python": sys.version.split()[0], "runtime": "stdlib", "external_services": "not_used"},
    )
    result_input = write_json(
        demo.inputs / "analysis-result.json",
        {
            "schema_version": 1,
            "plan_id": plan["plan_id"],
            "analysis_type": "quantitative",
            "input_artifact_ids": ["data-cases", "data-dictionary"],
            "execution": {
                "status": "executed",
                "command": [
                    sys.executable,
                    analysis_code.relative_to(study).as_posix(),
                    data.relative_to(study).as_posix(),
                ],
                "exit_code": 0,
                "code_artifact_id": "analysis-code",
                "environment_artifact_id": "analysis-environment",
                "notebook": {
                    "status": "unavailable",
                    "artifact_id": None,
                    "reason": "Jupyter não foi requerido nem usado no runtime local.",
                },
            },
            "artifacts": [
                {**artifact(analysis_code, "analysis-code"), "role": "code"},
                {**artifact(result_table, "analysis-table"), "role": "result_table"},
                {**artifact(figure, "analysis-figure"), "role": "figure"},
                {**artifact(environment, "analysis-environment"), "role": "environment"},
            ],
            "transformations": [
                {
                    "transformation_id": "sum-binary",
                    "description": "Somar os indicadores sem alterar a entrada.",
                    "input_artifact_ids": ["data-cases"],
                    "output_artifact_ids": ["analysis-table", "analysis-figure"],
                    "excluded_rows": 0,
                }
            ],
            "quality_findings": [],
            "results": [
                {
                    "result_id": "observed-cases",
                    "statement": "Dois de três casos localizaram o trecho; um o conferiu.",
                    "evidence_artifact_ids": ["analysis-table", "analysis-figure"],
                }
            ],
            "interpretations": [
                {
                    "interpretation_id": "verification-gap",
                    "statement": "Localização não equivale a conferência no pequeno caso sintético.",
                    "result_ids": ["observed-cases"],
                }
            ],
            "limitations": ["Três casos sintéticos não sustentam generalização ou causalidade."],
            "uncertainty": {"statement": "Sem inferência estatística.", "method": "not_applicable"},
            "claim_support": {
                "supported": ["Descrever dois casos localizados e um conferido."],
                "unsupported": ["Afirmar benefício universal."],
            },
            "specialist_records": [
                {"skill": "analyze-data-quality", "status": "applied", "scope": "Conferência das três linhas."},
                {"skill": "jupyter-notebooks", "status": "unavailable", "scope": "Runtime não usado."},
                {"skill": "visualize-data", "status": "applied", "scope": "SVG gerado pelo código."},
                {"skill": "validate-data", "status": "pending_read_only_review", "scope": "Recalcular valores sem editar."},
            ],
        },
    )
    analysis_result = demo.run(
        "analysis-result-record",
        "--workspace",
        str(demo.workspace),
        "--study",
        study_id,
        "--result-file",
        str(result_input),
    )["result"]
    analysis_result_path = study / "analises" / "resultados" / f"{analysis_result['result_id']}.json"

    section = argument["sections"][0]
    writing_input = write_json(
        demo.inputs / "writing.json",
        {
            "schema_version": 1,
            "study_version": argument["study_version"],
            "argument": {"argument_id": argument["argument_id"], "argument_version": argument["argument_version"]},
            "unit_key": section["section_id"],
            "operation": "draft",
            "supersedes": None,
            "translation_of": None,
            "section": section,
            "adjacent_context": {"before": "A pergunta foi delimitada.", "after": "A conclusão explicita o limite."},
            "editorial_scope": {
                "requested_operation": "draft",
                "authorized_changes": ["drafting"],
                "substantive_changes": "proposals_only",
                "roast_findings": "route_to_ticket_12",
            },
            "language": {"source": "pt-BR", "target": "pt-BR"},
            "text": (
                "A fonte sintética registra que a revisão assistida preservou um erro até a "
                "conferência [ref-1]. Na análise descritiva, dois de três casos localizaram o "
                "trecho, mas somente um o conferiu. Esses resultados permitem descrever uma "
                "diferença entre localizar e conferir; não sustentam benefício universal."
            ),
            "claim_ids": [claim_id],
            "evidence_uses": [
                {
                    "use_id": "use-contrary-source",
                    "claim_id": claim_id,
                    "citation_id": "ref-1",
                    **evidence,
                    "locator": {"start_line": passage_line, "end_line": passage_line},
                }
            ],
            "results": [
                {
                    "result_id": analysis_result["result_id"],
                    "statement": analysis_result["results"][0]["statement"],
                    "artifact": {
                        "relative_path": analysis_result_path.relative_to(study).as_posix(),
                        "sha256": sha(analysis_result_path),
                        "version": "recorded-1",
                    },
                }
            ],
            "bibliography": [
                {
                    "citation_id": "ref-1",
                    "note_id": note["note_id"],
                    "source_id": note["source_id"],
                    "source_sha256": note["source_sha256"],
                    "work_id": note["source_reference"]["work_id"],
                    "title": note["source_reference"]["title"],
                    "language": note["source_reference"]["language"],
                }
            ],
            "pending_citations": [],
            "technical_terms": [],
            "qualifications": [
                {"qualification_id": "scope-limit", "claim_id": claim_id, "text": "não sustentam benefício universal"}
            ],
            "substantive_proposals": [],
            "meaning_review": {"status": "aligned", "assessment": "O texto mantém a fonte contrária e o limite inferencial."},
            "comparison": None,
            "roast_application": {"requested": False, "finding_ids": []},
            "ai_assistance": {"mode": "synthetic_fixture", "model": None, "session_id": None, "operation": "draft"},
        },
    )
    writing = demo.run(
        "writing-record",
        "--workspace",
        str(demo.workspace),
        "--study",
        study_id,
        "--writing-file",
        str(writing_input),
    )["writing"]
    writing_path = study / "escrita" / f"{writing['writing_id']}.json"
    manuscript = repository / "manuscrito" / "versoes" / "demo-v1.md"
    manuscript.write_text(
        "# Estudo sintético\n\n"
        "Pergunta: Em que condições a assistência ajuda sem dispensar conferência?\n\n"
        + writing["text"]
        + "\n\nConclusão: A revisão assistida sempre elimina erros.\n",
        encoding="utf-8",
    )
    gate_input = write_json(
        demo.inputs / "gates-review.json",
        {
            "schema_version": 1,
            "operation": "review",
            "language": "pt-BR",
            "text": manuscript.read_text(encoding="utf-8"),
            "previous_text": None,
            "protected_spans": [],
            "contextual_assessments": [],
        },
    )
    gates_review_path = demo.root / "gates-review.report.json"
    gates_review = demo.run(
        "evaluate", "--input", str(gate_input), "--report", str(gates_review_path)
    )

    roast_packet_path = demo.root / "roast-packet.json"
    roast_packet = demo.run(
        "roast-prepare",
        "--manuscript",
        str(manuscript),
        "--manuscript-version",
        "demo-v1",
        "--material",
        f"writing-record={writing_path}",
        "--material",
        f"source-note={note_path}",
        "--material",
        f"analysis-result={analysis_result_path}",
        "--packet-file",
        str(roast_packet_path),
    )
    core_lenses = [
        "question_conclusion_alignment",
        "method_inference",
        "sources_counterpoints",
        "contribution_dialogue",
        "structure_clarity",
        "attribution_transparency",
    ]
    report_input = write_json(
        demo.inputs / "roast-report.json",
        {
            "schema_version": 1,
            "review_id": roast_packet["review_id"],
            "synthetic": True,
            "execution": {
                "mode": "synthetic_fixture",
                "model": None,
                "effort": None,
                "session_id": None,
                "independent_context": False,
                "read_only": True,
            },
            "design": "empirical",
            "best_defense": {
                "text": "O texto distingue localização, conferência e limite inferencial.",
                "artifact_refs": ["manuscript", "writing-record", "source-note", "analysis-result"],
            },
            "lenses": [
                {"id": lens, "status": "applied", "justification": "Lente exercitada na fixture sintética."}
                for lens in core_lenses
            ]
            + [
                {
                    "id": "data_results_traceability",
                    "status": "applied",
                    "justification": "Valores e figura foram ligados ao resultado registrado.",
                }
            ],
            "findings": [
                {
                    "finding_id": "finding-universal-claim",
                    "classification": "demonstrated_failure",
                    "location": {
                        "artifact_id": "manuscript",
                        "locator": "conclusão",
                        "excerpt": "A revisão assistida sempre elimina erros.",
                    },
                    "basis": {
                        "text": "A fonte contrária e o resultado descritivo não sustentam universalidade.",
                        "artifact_refs": ["manuscript", "source-note", "analysis-result"],
                    },
                    "consequence": "A conclusão excede o alcance da evidência sintética.",
                    "best_response": {
                        "text": "Qualificar a conclusão pela necessidade de conferência.",
                        "artifact_refs": ["writing-record", "source-note"],
                    },
                    "status": "sustained",
                    "final_classification": None,
                },
                {
                    "finding_id": "finding-extra-benchmark",
                    "classification": "open_concern",
                    "location": {
                        "artifact_id": "manuscript",
                        "locator": "método",
                        "excerpt": "Na análise descritiva",
                    },
                    "basis": {
                        "text": "Um benchmark externo poderia ampliar a comparação, mas não foi autorizado.",
                        "artifact_refs": ["manuscript", "analysis-result"],
                    },
                    "consequence": "A comparação permanece limitada ao caso sintético.",
                    "best_response": {
                        "text": "Manter a limitação sem fabricar novos dados.",
                        "artifact_refs": ["manuscript"],
                    },
                    "status": "sustained",
                    "final_classification": None,
                },
            ],
            "outcome": "issues_for_researcher",
            "limitations": [
                "Fixture controlada; nenhuma sessão Astra high foi executada nesta demonstração."
            ],
        },
    )
    roast_destination = demo.root / "roast"
    roast_record_output = demo.run(
        "roast-record",
        "--packet-file",
        str(roast_packet_path),
        "--report-file",
        str(report_input),
        "--destination",
        str(roast_destination),
    )
    roast_record_path = Path(roast_record_output["record_path"])
    revision_dir = demo.root / "revision"
    demo.run(
        "revision-open",
        "--roast-record",
        str(roast_record_path),
        "--destination",
        str(revision_dir),
    )
    decision = demo.run(
        "revision-decide",
        "--revision",
        str(revision_dir),
        "--finding-id",
        "finding-universal-claim",
        "--state",
        "accept",
        "--text",
        "DECISÃO SINTÉTICA: aceitar a crítica à formulação universal.",
        "--synthetic",
    )
    revision_state = json.loads((revision_dir / "state.json").read_text(encoding="utf-8"))
    base_path = revision_dir / revision_state["manuscript"]["relative_path"]
    base_bytes = base_path.read_bytes()
    old = "A revisão assistida sempre elimina erros.".encode("utf-8")
    start = base_bytes.index(old)
    benchmark_anchor = "Na análise descritiva".encode("utf-8")
    benchmark_start = base_bytes.index(benchmark_anchor)
    proposal_input = write_json(
        demo.inputs / "revision-proposal.json",
        {
            "schema_version": 1,
            "review_id": revision_state["review_id"],
            "base_manuscript_version": revision_state["manuscript"]["version"],
            "base_manuscript_sha256": revision_state["manuscript"]["sha256"],
            "synthetic": True,
            "summary": "Qualificar a conclusão; conservar sem aplicação a recomendação de benchmark.",
            "changes": [
                {
                    "change_id": "change-qualify-conclusion",
                    "finding_id": "finding-universal-claim",
                    "start_byte": start,
                    "end_byte": start + len(old),
                    "replacement": "A assistência pode ajudar, mas a conferência da fonte permanece necessária.",
                },
                {
                    "change_id": "change-add-benchmark",
                    "finding_id": "finding-extra-benchmark",
                    "start_byte": benchmark_start,
                    "end_byte": benchmark_start + len(benchmark_anchor),
                    "replacement": "Após benchmark externo ainda não autorizado, na análise descritiva",
                },
            ],
            "associated_writes": [],
        },
    )
    proposed = demo.run(
        "revision-propose",
        "--revision",
        str(revision_dir),
        "--proposal-file",
        str(proposal_input),
    )
    order_input = write_json(
        demo.inputs / "revision-order.json",
        {
            "schema_version": 1,
            "review_id": revision_state["review_id"],
            "proposal_id": proposed["proposal_id"],
            "base_manuscript_version": revision_state["manuscript"]["version"],
            "base_manuscript_sha256": revision_state["manuscript"]["sha256"],
            "change_ids": ["change-qualify-conclusion"],
            "associated_write_ids": [],
            "source_decision_event_ids": [decision["decision_event_id"]],
        },
    )
    authorization = demo.run(
        "revision-authorize",
        "--revision",
        str(revision_dir),
        "--order-file",
        str(order_input),
        "--text",
        "AUTORIZAÇÃO SINTÉTICA: aplicar somente a qualificação da conclusão.",
        "--synthetic",
    )
    applied = demo.run(
        "revision-apply",
        "--revision",
        str(revision_dir),
        "--authorization",
        authorization["authorization_event_id"],
    )
    demo.run("revision-resume", "--revision", str(revision_dir))
    revision_state = json.loads((revision_dir / "state.json").read_text(encoding="utf-8"))
    delivery = revision_dir / revision_state["manuscript"]["relative_path"]
    gate_final_input = write_json(
        demo.inputs / "gates-final.json",
        {
            "schema_version": 1,
            "operation": "review",
            "language": "pt-BR",
            "text": delivery.read_text(encoding="utf-8"),
            "previous_text": manuscript.read_text(encoding="utf-8"),
            "protected_spans": [],
            "contextual_assessments": [],
        },
    )
    gates_final_path = demo.root / "gates-final.report.json"
    gates_final = demo.run(
        "evaluate", "--input", str(gate_final_input), "--report", str(gates_final_path)
    )
    if (
        gates_review["ruleset"]["ruleset_id"],
        gates_review["ruleset"]["ruleset_version"],
        gates_review["ruleset"]["sha256"],
    ) != (
        gates_final["ruleset"]["ruleset_id"],
        gates_final["ruleset"]["ruleset_version"],
        gates_final["ruleset"]["sha256"],
    ):
        raise RuntimeError("gates divergiram entre revisão e conferência final")

    audit_packet_path = demo.root / "audit-packet.json"
    audit_packet = demo.run(
        "audit-prepare",
        "--revision",
        str(revision_dir),
        "--delivery",
        str(delivery),
        "--scope-record",
        str(study / "registro.json"),
        "--source-note",
        str(note_path),
        "--material",
        f"argument={argument_path}",
        "--material",
        f"analysis={analysis_result_path}",
        "--material",
        f"writing={writing_path}",
        "--material",
        f"references={study / 'referencias' / 'demo-seeds-batch.bib'}",
        "--packet-file",
        str(audit_packet_path),
    )
    operation_ids = [item["operation_id"] for item in audit_packet["operations"]]
    audit_assessment_input = write_json(
        demo.inputs / "audit-assessment.json",
        {
            "schema_version": 1,
            "audit_id": audit_packet["audit_id"],
            "synthetic": True,
            "consistency": [
                {
                    "check_id": check,
                    "status": "consistent",
                    "basis": "Relação conferida no caso sintético pelos artefatos indicados.",
                    "artifact_refs": ["delivery", "scope"],
                }
                for check in (
                    "question_summary",
                    "summary_argument",
                    "argument_conclusion",
                    "references_claims",
                    "associated_materials",
                )
            ],
            "changes": [
                {
                    "change_id": "qualified-conclusion-v2",
                    "kind": "substantive",
                    "domain": "conclusion",
                    "description": "A conclusão universal foi substituída por formulação condicionada.",
                    "artifact_refs": ["delivery", "prior-review:manuscript"],
                }
            ],
            "reopenings": [
                {
                    "reopening_id": "reopen-question-conclusion",
                    "change_ids": ["qualified-conclusion-v2"],
                    "target_type": "lens",
                    "target_id": "question_conclusion_alignment",
                    "basis": "A mudança de conclusão exige reexaminar somente o alinhamento afetado.",
                }
            ],
            "editorial_requirements": [
                {
                    "requirement_id": "destination-policy",
                    "status": "pending",
                    "description": "Destino editorial não informado na demonstração.",
                    "source": None,
                    "checked_at": None,
                    "scope": None,
                }
            ],
            "ai_use_declaration": {
                "status": "pending",
                "text": "Rascunho: houve escrita e análise em fixture, roast controlado e aplicação local autorizada.",
                "operation_refs": operation_ids,
            },
            "limitations": [
                "A auditoria estrutural não certifica a correção científica do miniestudo."
            ],
        },
    )
    audit_destination = demo.root / "audit"
    audit_output = demo.run(
        "audit-record",
        "--packet-file",
        str(audit_packet_path),
        "--assessment-file",
        str(audit_assessment_input),
        "--destination",
        str(audit_destination),
    )
    audit_path = Path(audit_output["record_path"])

    theoretical_workspace = demo.root / "theoretical-workspace"
    theoretical = demo.run(
        "open",
        "--workspace",
        str(theoretical_workspace),
        "--idea",
        "CASO SINTÉTICO TEÓRICO: reconstruir um conceito sem dados empíricos.",
        "--mode",
        "leve",
    )
    demo.run(
        "waive",
        "--workspace",
        str(theoretical_workspace),
        "--study",
        theoretical["study_id"],
        "--text",
        "DISPENSA SINTÉTICA: análise de dados não é pertinente ao desenho teórico.",
    )
    theoretical_record = (
        theoretical_workspace / "estudos" / theoretical["study_id"] / "registro.json"
    )
    write_json(
        demo.root / "theoretical-route.json",
        {
            "synthetic": True,
            "study_id": theoretical["study_id"],
            "analysis": {
                "status": "waived",
                "reason": "O desenho teórico não contém dados nem pergunta empírica.",
                "record_path": str(theoretical_record.relative_to(demo.root)),
                "record_sha256": sha(theoretical_record),
            },
        },
    )

    final_resume_path = capture_final_resumption(
        demo,
        repository,
        repository_preparation,
        repository_decision,
        revision_dir,
        decision,
        authorization,
        audit_path,
        study,
        seed_items,
        complement_item,
    )

    create_integrated_manifest(
        demo,
        study_id,
        study,
        repository,
        run,
        ranking,
        seed_items,
        complement_item,
        snowball_manifest_path,
        contrast,
        note,
        note_path,
        argument,
        argument_path,
        analysis_result,
        analysis_result_path,
        writing,
        writing_path,
        roast_record_path,
        revision_dir,
        decision,
        authorization,
        applied,
        audit_path,
        gates_review,
        gates_review_path,
        gates_final,
        gates_final_path,
        final_resume_path,
    )
    preserve_git_receipt_and_remove_metadata(
        demo, seed_items, complement_item, snowball_manifest_path
    )


def capture_final_resumption(
    demo: Demo,
    repository: Path,
    repository_preparation: dict[str, Any],
    repository_decision: dict[str, Any],
    revision_dir: Path,
    decision: dict[str, Any],
    authorization: dict[str, Any],
    audit_path: Path,
    study: Path,
    seed_items: list[dict[str, Any]],
    complement_item: dict[str, Any],
) -> Path:
    revision_state = json.loads((revision_dir / "state.json").read_text(encoding="utf-8"))
    manuscript = revision_state["manuscript"]
    application = revision_state["applications"][-1]
    audit_record = json.loads(audit_path.read_text(encoding="utf-8"))
    summary = demo.run(
        "repository-record",
        "--destination",
        str(repository),
        "--kind",
        "derived-summary",
        "--object",
        "encerramento",
        "--text",
        (
            "SÍNTESE DERIVADA SINTÉTICA: a crítica à conclusão universal foi aceita; "
            "somente a qualificação autorizada entrou na versão entregue. A proposta de "
            "benchmark continua sem autorização. A auditoria preserva a política editorial "
            "e a declaração final de uso de IA como pendências e reabre apenas a lente de "
            "alinhamento entre pergunta e conclusão."
        ),
        "--context",
        (
            f"Versão {manuscript['label']} em {manuscript['relative_path']}, "
            f"SHA-256 {manuscript['sha256']}; auditoria {audit_record['audit_id']}. "
            "A síntese não substitui as decisões e operações referenciadas."
        ),
        "--version-ref",
        manuscript["label"],
        "--source-ref",
        repository_decision["event_id"],
        "--source-ref",
        decision["decision_event_id"],
        "--source-ref",
        authorization["authorization_event_id"],
        "--source-ref",
        application["event_id"],
        "--source-ref",
        audit_record["audit_id"],
        "--synthetic",
    )

    resume_dir = demo.root / "retomadas-finais"
    repository_resume = demo.run("repository-resume", "--destination", str(repository))
    repository_resume_path = write_json(resume_dir / "repository-resume.json", repository_resume)
    revision_resume = demo.run("revision-resume", "--revision", str(revision_dir))
    revision_resume_path = write_json(resume_dir / "revision-resume.json", revision_resume)
    audit_resume = demo.run("audit-resume", "--record", str(audit_path))
    audit_resume_path = write_json(resume_dir / "audit-resume.json", audit_resume)

    proposal_path = revision_dir / revision_state["proposals"][-1]["relative_path"]
    proposal = json.loads(proposal_path.read_text(encoding="utf-8"))
    authorization_path = revision_dir / next(
        item["relative_path"]
        for item in revision_state["authorizations"]
        if item["authorization_event_id"] == authorization["authorization_event_id"]
    )
    authorization_record = json.loads(authorization_path.read_text(encoding="utf-8"))
    unauthorized_change_ids = sorted(
        {item["change_id"] for item in proposal["changes"]}
        - set(authorization_record["change_ids"])
    )
    corpus_files = [
        study / item["pdf"]["relative_path"]
        for item in [*seed_items, complement_item]
    ] + [
        study / item["markdown"]["relative_path"]
        for item in [*seed_items, complement_item]
    ]
    canonical_paths = [
        demo.workspace,
        study,
        *corpus_files,
        revision_dir,
        audit_path,
        revision_dir / manuscript["relative_path"],
    ]
    if not all(path.resolve().is_relative_to(demo.root) for path in canonical_paths):
        raise RuntimeError("um artefato canônico ficou fora da raiz do artigo")

    return write_json(
        resume_dir / "index.json",
        {
            "schema_version": 1,
            "synthetic": True,
            "article_root": ".",
            "single_article_root_verified": True,
            "repository_preparation": {
                "destination": ".",
                "git_state": repository_preparation["git"]["state"],
                "remotes": repository_preparation["git"]["remotes"],
            },
            "canonical_locations": [
                path.relative_to(demo.root).as_posix() for path in canonical_paths
            ],
            "repository": {
                "resume": {
                    "path": repository_resume_path.relative_to(demo.root).as_posix(),
                    "sha256": sha(repository_resume_path),
                },
                "repository_id": repository_resume["repository_id"],
                "state_version": repository_resume["version"],
                "last_event_id": repository_resume["last_event_id"],
                "derived_summary_event_id": summary["event_id"],
                "derived_summary_version_ref": manuscript["label"],
                "derived_summary_source_refs": repository_resume["context"]["events"][-1][
                    "source_refs"
                ],
            },
            "revision": {
                "resume": {
                    "path": revision_resume_path.relative_to(demo.root).as_posix(),
                    "sha256": sha(revision_resume_path),
                },
                "revision_id": revision_resume["revision_id"],
                "decision_event_id": decision["decision_event_id"],
                "authorization_event_id": authorization["authorization_event_id"],
                "application_event_id": application["event_id"],
                "applied_change_ids": application["applied_change_ids"],
                "unauthorized_change_ids": unauthorized_change_ids,
                "delivered_version": manuscript,
            },
            "audit": {
                "resume": {
                    "path": audit_resume_path.relative_to(demo.root).as_posix(),
                    "sha256": sha(audit_resume_path),
                },
                "audit_id": audit_resume["audit_id"],
                "delivery_sha256": audit_resume["delivery"]["sha256"],
                "technical_status": audit_resume["status"]["technical"],
                "knowledge_status": audit_resume["status"]["knowledge"],
                "reopenings": audit_resume["reopenings"],
                "editorial_requirements": audit_resume["editorial_requirements"],
            },
            "limits": [
                "Todos os conteúdos científicos e eventos atribuídos ao pesquisador são sintéticos.",
                "O HTTP observado foi local; Consensus, Zotero e modelos remotos não foram executados.",
                "As retomadas preservam registros e hashes, sem certificar apoio semântico ou autoria.",
            ],
        },
    )


def preserve_git_receipt_and_remove_metadata(
    demo: Demo,
    seed_items: list[dict[str, Any]],
    complement_item: dict[str, Any],
    snowball_manifest_path: Path,
) -> None:
    top_level = demo.run_external(
        ["git", "-C", str(demo.root), "rev-parse", "--show-toplevel"],
        purpose="verify_synthetic_git_root",
    ).stdout.strip()
    branch = demo.run_external(
        ["git", "-C", str(demo.root), "symbolic-ref", "--short", "HEAD"],
        purpose="verify_synthetic_git_branch",
    ).stdout.strip()
    remotes = demo.run_external(
        ["git", "-C", str(demo.root), "remote"],
        purpose="verify_synthetic_git_has_no_remote",
    ).stdout.splitlines()
    head_probe = demo.run_external(
        ["git", "-C", str(demo.root), "rev-parse", "--verify", "HEAD"],
        purpose="verify_synthetic_git_has_no_commit",
        expected=128,
    )
    if Path(top_level).resolve() != demo.root or remotes or head_probe.stdout.strip():
        raise RuntimeError("o recibo Git sintético não corresponde à raiz local sem remoto e sem commit")
    write_json(
        demo.root / "git-local-receipt.json",
        {
            "schema_version": 1,
            "synthetic": True,
            "article_root": ".",
            "observed_top_level": top_level,
            "same_as_article_root": True,
            "branch": branch,
            "remotes": remotes,
            "head_exists": False,
            "commit_created": False,
            "publication_performed": False,
            "git_metadata_removed_after_receipt": True,
        },
    )
    write_json(
        demo.root / "execution.json",
        {
            "synthetic": True,
            "commands": demo.commands,
            "local_http_requests": FixtureHandler.requests,
            "selected_counts": {
                "initial": len(seed_items),
                "after_snowball": len(seed_items) + 1,
                "pdf_md_complete": sum(
                    1
                    for item in [*seed_items, complement_item]
                    if item["pdf"]["status"] == "preserved"
                    and item["markdown"]["status"] == "generated"
                ),
            },
            "snowball": {
                "layer_count": 1,
                "manifest": {
                    "path": snowball_manifest_path.relative_to(demo.root).as_posix(),
                    "sha256": sha(snowball_manifest_path),
                },
            },
            "git_metadata": {
                "receipt": "git-local-receipt.json",
                "removed_after_receipt": True,
            },
        },
    )
    git_dir = demo.root / ".git"
    if git_dir.is_symlink() or not git_dir.is_dir() or git_dir.parent != demo.root:
        raise RuntimeError("metadados Git sintéticos ausentes ou inseguros para remoção")
    shutil.rmtree(git_dir)


def create_integrated_manifest(
    demo: Demo,
    study_id: str,
    study: Path,
    repository: Path,
    run: dict[str, Any],
    ranking: dict[str, Any],
    seed_items: list[dict[str, Any]],
    complement_item: dict[str, Any],
    snowball_manifest_path: Path,
    contrast: dict[str, Any],
    note: dict[str, Any],
    note_path: Path,
    argument: dict[str, Any],
    argument_path: Path,
    analysis_result: dict[str, Any],
    analysis_result_path: Path,
    writing: dict[str, Any],
    writing_path: Path,
    roast_record_path: Path,
    revision_dir: Path,
    decision: dict[str, Any],
    authorization: dict[str, Any],
    applied: dict[str, Any],
    audit_path: Path,
    gates_review: dict[str, Any],
    gates_review_path: Path,
    gates_final: dict[str, Any],
    gates_final_path: Path,
    final_resume_path: Path,
) -> None:
    def file_ref(path: Path) -> dict[str, str]:
        return {"path": path.relative_to(demo.root).as_posix(), "sha256": sha(path)}

    run_path = study / "federation" / "runs" / run["run_id"] / "run.json"
    ranking_path = (
        study
        / "federation"
        / "runs"
        / run["run_id"]
        / "rankings"
        / f"{ranking['ranking_id']}.json"
    )
    contrast_path = (
        study
        / "federation"
        / "runs"
        / run["run_id"]
        / "contrasts"
        / f"{contrast['contrast_id']}.json"
    )
    corpus_path = study / "corpus" / "manifest.json"
    revision_state_path = revision_dir / "state.json"
    revision_state = json.loads(revision_state_path.read_text(encoding="utf-8"))
    authorization_id = authorization["authorization_event_id"]
    authorization_path = revision_dir / "authorizations" / f"{authorization_id}.json"
    application_event_id = revision_state["applications"][-1]["event_id"]
    source_metadata = (
        study / "fontes" / note["source_id"] / "metadata.json"
    )
    stages = [
        ("opening", study / "registro.json"),
        ("repository", repository / ".academic-research" / "state.json"),
        ("bibliography_collection", run_path),
        ("bibliography_ranking", ranking_path),
        ("seed_acquisition", study / "registro.json"),
        ("seed_corpus", corpus_path),
        ("snowball", snowball_manifest_path),
        ("consensus_contrast", contrast_path),
        ("complement_acquisition", study / "registro.json"),
        ("corpus", corpus_path),
        ("fichamento", note_path),
        ("argument", argument_path),
        ("analysis", analysis_result_path),
        ("writing", writing_path),
        ("gates_review", gates_review_path),
        ("roast", roast_record_path),
        ("decision", revision_state_path),
        ("application", revision_state_path),
        ("gates_final", gates_final_path),
        ("audit", audit_path),
        ("resume", final_resume_path),
    ]
    trace = [
        {
            "id": note["source_id"],
            "kind": "source",
            **file_ref(source_metadata),
            "id_path": ["source_id"],
            "study_id_path": ["study_id"],
            "refers_to": [],
            "link_checks": [],
        },
        {
            "id": note["note_id"],
            "kind": "note",
            **file_ref(note_path),
            "id_path": ["note_id"],
            "study_id_path": ["study_id"],
            "refers_to": [note["source_id"]],
            "link_checks": [
                {"trace_id": note["source_id"], "json_path": ["source_id"]}
            ],
        },
        {
            "id": argument["claims"][0]["claim_id"],
            "kind": "claim",
            **file_ref(argument_path),
            "id_path": ["claims", 0, "claim_id"],
            "study_id_path": ["study_id"],
            "refers_to": [note["note_id"]],
            "link_checks": [
                {
                    "trace_id": note["note_id"],
                    "json_path": ["claims", 0, "evidence"],
                }
            ],
        },
        {
            "id": writing["writing_id"],
            "kind": "writing",
            **file_ref(writing_path),
            "id_path": ["writing_id"],
            "study_id_path": ["study_id"],
            "refers_to": [argument["claims"][0]["claim_id"]],
            "link_checks": [
                {
                    "trace_id": argument["claims"][0]["claim_id"],
                    "json_path": ["claim_ids"],
                }
            ],
        },
        {
            "id": json.loads(roast_record_path.read_text(encoding="utf-8"))["review_id"],
            "kind": "roast",
            **file_ref(roast_record_path),
            "id_path": ["review_id"],
            "refers_to": [writing["writing_id"]],
            "link_checks": [
                {
                    "trace_id": writing["writing_id"],
                    "json_path": ["artifacts", "writing-record", "sha256"],
                    "target_field": "sha256",
                }
            ],
        },
        {
            "id": decision["decision_event_id"],
            "kind": "decision",
            **file_ref(revision_state_path),
            "id_path": ["decisions", 0, "decision_event_id"],
            "refers_to": [json.loads(roast_record_path.read_text(encoding="utf-8"))["review_id"]],
            "link_checks": [
                {
                    "trace_id": json.loads(roast_record_path.read_text(encoding="utf-8"))["review_id"],
                    "json_path": ["review_id"],
                }
            ],
        },
        {
            "id": authorization_id,
            "kind": "authorization",
            **file_ref(authorization_path),
            "id_path": ["authorization_event_id"],
            "refers_to": [decision["decision_event_id"]],
            "link_checks": [
                {
                    "trace_id": decision["decision_event_id"],
                    "json_path": ["source_decision_event_ids"],
                }
            ],
        },
        {
            "id": application_event_id,
            "kind": "version",
            **file_ref(revision_state_path),
            "id_path": ["applications", 0, "event_id"],
            "refers_to": [authorization_id],
            "link_checks": [
                {
                    "trace_id": authorization_id,
                    "json_path": ["applications", 0, "authorization_event_id"],
                }
            ],
        },
        {
            "id": json.loads(audit_path.read_text(encoding="utf-8"))["audit_id"],
            "kind": "audit",
            **file_ref(audit_path),
            "id_path": ["audit_id"],
            "refers_to": [application_event_id],
            "link_checks": [
                {
                    "trace_id": application_event_id,
                    "json_path": ["revision", "state_sha256"],
                    "target_field": "sha256",
                }
            ],
        },
    ]
    manifest_path = demo.root / "integrated-manifest.json"
    write_json(
        manifest_path,
        {
            "schema_version": 1,
            "scope": "integrated",
            "study_id": study_id,
            "synthetic": True,
            "stages": [
                {
                    "id": stage_id,
                    "status": (
                        "unavailable" if stage_id == "consensus_contrast" else "completed"
                    ),
                    "artifact": file_ref(path),
                    **(
                        {
                            "reason": "Contraste registrado depois do snowball; nenhum conector Consensus foi observado."
                        }
                        if stage_id == "consensus_contrast"
                        else {}
                    ),
                }
                for stage_id, path in stages
            ],
            "trace": trace,
            "gates": {
                "review": gates_review["ruleset"],
                "final": gates_final["ruleset"],
            },
            "human_choices": [
                {
                    "text": "Conferir fontes antes de sustentar resultados assistidos.",
                    "origin": "synthetic_fixture",
                },
                {
                    "text": "Aplicar somente a qualificação da conclusão; benchmark permaneceu sem autorização.",
                    "origin": "synthetic_fixture",
                },
            ],
            "observations": {
                "models": [
                    {
                        "name": "gpt-6-astra/high",
                        "status": "synthetic_fixture_not_executed",
                        "limit": "O parecer prova o contrato controlado, não uma sessão real de modelo.",
                    }
                ],
                "services": [
                    {
                        "name": "multibase-http-local",
                        "status": "observed_local_transport",
                        "limit": "Servidor local com metadados científicos sintéticos.",
                    },
                    {
                        "name": "Consensus",
                        "status": "unavailable_not_executed",
                        "limit": "Nenhum conector foi observado; contraste ficou sem resultados.",
                    },
                    {
                        "name": "Zotero",
                        "status": "unavailable_not_executed",
                        "limit": "PDFs e BibTeX foram preservados sem operação de biblioteca.",
                    },
                    {
                        "name": "Data Analytics",
                        "status": "local_stdlib_execution",
                        "limit": "Cálculo e SVG executados; revisão read-only permaneceu pendente.",
                    },
                ],
            },
            "pending": [
                "Referências oficiais permanecem pendentes de verificação no caso sintético.",
                "Acesso institucional, Consensus, Zotero e revisão Data Analytics não foram executados.",
                "Política editorial e declaração final de uso de IA dependem do pesquisador.",
            ],
            "limitations": [
                "Todos os conteúdos científicos e eventos humanos são fixtures sintéticas.",
                "Os três selecionados têm PDF e Markdown, mas qualidade e procedência oficial não foram certificadas.",
                "A trilha confere IDs e hashes; não certifica apoio semântico, autoria ou originalidade.",
                "O HTML não foi gerado e nenhum PDF de entrega foi inspecionado visualmente.",
            ],
        },
    )
    report_path = demo.root / "integrated-report.md"
    demo.run(
        "project-report",
        "--manifest",
        str(manifest_path),
        "--output",
        str(report_path),
    )


if __name__ == "__main__":
    raise SystemExit(main())
