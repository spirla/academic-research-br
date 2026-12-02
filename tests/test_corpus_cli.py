import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from academic_research import acquisition, corpus
from academic_research.federation import digest_json


PROJECT_ROOT = Path(__file__).resolve().parents[1]
FIXTURES = PROJECT_ROOT / "examples" / "corpus"


def open_study(workspace: Path) -> str:
    result = subprocess.run(
        [sys.executable, "-m", "academic_research", "open", "--workspace", str(workspace), "--idea", "[CASO SINTÉTICO] Corpus PDF e Markdown."],
        cwd=PROJECT_ROOT, text=True, capture_output=True, check=False,
    )
    assert result.returncode == 0, result.stderr
    return str(json.loads(result.stdout)["study_id"])


def install_selection(workspace: Path, study_id: str) -> tuple[str, str, list[dict[str, str]]]:
    study = workspace / "estudos" / study_id
    identities = [
        {"work_id": "work-textual", "version_id": "version-published", "title": "Corpus sintético PT EN", "language": "pt", "version_kind": "publishedVersion"},
        {"work_id": "work-scanned", "version_id": "version-accepted", "title": "Corpus escaneado PT EN", "language": "en", "version_kind": "acceptedManuscript"},
        {"work_id": "work-corrupt", "version_id": "version-preprint", "title": "Corpus corrompido", "language": "pt", "version_kind": "preprint"},
    ]
    protocol = {"criteria": {"version": "criteria-synthetic"}}
    run_id = "federation-corpus-synthetic"
    run_dir = study / "federation" / "runs" / run_id
    run_dir.mkdir(parents=True)
    record_path = study / "registro.json"
    run: dict[str, Any] = {
        "schema_version": 2,
        "run_id": run_id,
        "study_record": {
            "version": 1,
            "sha256": hashlib.sha256(record_path.read_bytes()).hexdigest(),
            "snapshot_path": "versoes/000001.json",
        },
        "protocol": protocol,
        "protocol_sha256": digest_json(protocol),
        "source_reports": [],
        "occurrences": [],
        "works": [
            {
                "work_id": entry["work_id"],
                "titles_observed": [entry["title"]],
                "versions": [{
                    "version_id": entry["version_id"],
                    "version_kind": entry["version_kind"],
                    "publication_language": entry["language"],
                    "occurrence_ids": [f"occ-{entry['work_id']}"],
                }],
                "origins": [],
                "canonical_reference": {
                    "doi": "10.0000/synthetic.corpus" if entry["work_id"] == "work-textual" else None,
                    "publication_urls": [],
                    "verification_status": "doi_observed_publication_url_pending_verification",
                },
            }
            for entry in identities
        ],
    }
    run["artifact_sha256"] = digest_json(run)
    (run_dir / "protocol.json").write_text(json.dumps(protocol), encoding="utf-8")
    (run_dir / "run.json").write_text(json.dumps(run), encoding="utf-8")
    ranking_id = "ranking-corpus-synthetic"
    selected = [
        {
            "work_id": entry["work_id"], "position": position, "priority": "core",
            "comparative_justification": f"Prioridade sintética {position}.",
            "selection_status": "selected", "selected_version_ids": [entry["version_id"]],
        }
        for position, entry in enumerate(identities, start=1)
    ]
    ranking = {
        "schema_version": 1,
        "ranking_id": ranking_id,
        "run_id": run_id,
        "run_sha256": run["artifact_sha256"],
        "selected_works": selected,
        "reading_order": [*selected, {"work_id": "work-candidate-only", "selection_status": "candidate_only"}],
    }
    ranking_dir = run_dir / "rankings"
    ranking_dir.mkdir()
    (ranking_dir / f"{ranking_id}.json").write_text(json.dumps(ranking), encoding="utf-8")
    return run_id, ranking_id, identities


def acquisition_payload(tmp_path: Path, identities: list[dict[str, str]]) -> dict[str, Any]:
    paths = [FIXTURES / "textual-pt-en.pdf", FIXTURES / "scanned-pt-en.pdf", FIXTURES / "corrupt.pdf"]
    return {
        "schema_version": 1,
        "batch_id": "batch-corpus-synthetic",
        "case": "synthetic_ticket_17",
        "policy": {
            "authorized": True,
            "destination": "fontes-adquiridas",
            "allowed_routes": ["open_publication"],
            "max_attempts_per_route": 2,
            "library": {"library_key": "users/0", "collection_key": "CORPUS-SYNTHETIC"},
            "zotero_write_authorized": False,
        },
        "zotero": {
            "mode": "not_executed",
            "capability_observation": {
                "observed_at": "2026-09-13T18:00:00+00:00",
                "method": "Nenhum serviço Zotero foi chamado nesta prova local.",
                "tools": [],
            },
            "export": {"path": "referencias/corpus.bib"},
        },
        "works": [
            {
                "work_id": entry["work_id"],
                "study_key": entry["work_id"],
                "version_key": entry["version_id"],
                "title": entry["title"],
                "authors": ["Autoria Sintética"],
                "year": 2026,
                "importance": f"priority-{index + 1}",
                "identifiers": {
                    "doi": "10.0000/synthetic.corpus" if index == 0 else None,
                    "library_key": "users/0", "item_key": None, "citekey": f"corpusSynthetic{index + 1}",
                },
                "expected_document": {
                    "media_type": "application/pdf", "title": entry["title"],
                    "doi": "10.0000/synthetic.corpus" if index == 0 else None,
                },
                "routes": [{
                    "kind": "open_publication", "status": "available", "source_path": str(paths[index]),
                    "origin": "controlled_local_fixture", "retrieved_at": "2026-09-13T18:01:00+00:00", "access_type": "local_controlled",
                }],
            }
            for index, entry in enumerate(identities)
        ],
    }


def write_note_and_register(workspace: Path, study_id: str, source: dict[str, Any]) -> dict[str, Any]:
    stored = workspace / "estudos" / study_id / source["stored_relative_path"]
    lines = stored.read_text(encoding="utf-8").splitlines()
    line_number = next(index for index, line in enumerate(lines, start=1) if "Pagina textual em portugues" in line)
    note = {
        "source_id": source["source_id"], "source_sha256": source["content_sha256"],
        "claim": "A página textual contém uma sentença em português.", "support": "direct",
        "passage": {"text": "Pagina textual em portugues para fichamento conferivel.", "start_line": line_number, "end_line": line_number},
        "source_position": "A frase integra o fixture textual.",
        "interpretation": "A passagem demonstra retorno conferível ao texto derivado.",
        "hypothesis": None,
        "assessment": {
            "relevance": {"status": "examined", "text": "Pertinente à prova sintética."},
            "method": {"status": "not_examined", "text": "Método científico não se aplica ao fixture."},
            "limitations": {"status": "examined", "text": "Conteúdo inteiramente sintético."},
            "quality_status": "provisional",
        },
    }
    note_path = workspace / "note.json"
    note_path.write_text(json.dumps(note), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "-m", "academic_research.sources", "source-note", "--workspace", str(workspace), "--study", study_id, "--note-file", str(note_path)],
        cwd=PROJECT_ROOT, text=True, capture_output=True, check=False,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)["note"]


@pytest.mark.skipif(
    any(shutil.which(tool) is None for tool in ("pdfinfo", "pdftotext", "pdftoppm", "tesseract")),
    reason="prova de conversão exige as quatro CLIs locais observadas",
)
def test_selecao_aquisicao_conversao_ocr_fichamento_e_retomada(tmp_path: Path, capsys: Any) -> None:
    study_id = open_study(tmp_path)
    run_id, ranking_id, identities = install_selection(tmp_path, study_id)
    assert corpus.main(["init", "--workspace", str(tmp_path), "--study", study_id, "--run", run_id, "--ranking", ranking_id]) == 0
    initialized = json.loads(capsys.readouterr().out)["manifest"]
    assert [item["work_id"] for item in initialized["items"]] == [entry["work_id"] for entry in identities]
    assert initialized["counts"]["selected_versions"] == 3
    assert initialized["status"] == "incomplete"

    marker = tmp_path / "estudos" / study_id / "corpus" / "preexisting.txt"
    marker.write_text("preservar\n", encoding="utf-8")
    payload_path = tmp_path / "acquisition.json"
    payload_path.write_text(json.dumps(acquisition_payload(tmp_path, identities)), encoding="utf-8")
    assert acquisition.main(["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]) == 0
    capsys.readouterr()

    outputs: list[dict[str, Any]] = []
    for entry in identities[:2]:
        assert corpus.main([
            "ingest", "--workspace", str(tmp_path), "--study", study_id,
            "--work", entry["work_id"], "--version", entry["version_id"], "--batch", "batch-corpus-synthetic",
        ]) == 0
        outputs.append(json.loads(capsys.readouterr().out))
    textual, scanned = (output["item"] for output in outputs)
    assert textual["markdown"]["diagnostics"] == {
        "page_count": 1, "text_layer_pages": 1, "ocr_pages": 0,
        "empty_pages_after_conversion": 0, "ocr_status": "not_performed_text_layer_observed",
    }
    assert scanned["markdown"]["diagnostics"]["ocr_pages"] == 1
    scanned_md = tmp_path / "estudos" / study_id / scanned["markdown"]["relative_path"]
    scanned_text = scanned_md.read_text(encoding="utf-8")
    assert "portugues recuperado por OCR" in scanned_text
    assert "English sentence recovered" in scanned_text
    assert scanned["quality"]["ocr"] == "performed_pending_technical_review"
    assert scanned["quality"]["tables"] == "pending_technical_review"
    assert textual["canonical_reference"]["verification_status"] == "pending_official_reference_verification"
    assert textual["acquisition"]["download"] == {
        "transport": "local_file", "requested_url": None, "final_url": None,
        "declared_route_origin": "controlled_local_fixture", "route_kind": "open_publication",
        "retrieved_at": "2026-09-13T18:01:00+00:00", "access_type": "local_controlled",
        "local_source_locator": "omitted_nonportable",
    }
    assert textual["source_registration"]["return_to_pdf"] == textual["pdf"]["relative_path"]
    note = write_note_and_register(tmp_path, study_id, {
        "source_id": textual["source_registration"]["source_id"],
        "content_sha256": textual["source_registration"]["source_sha256"],
        "stored_relative_path": textual["source_registration"]["stored_relative_path"],
    })
    assert note["passage"]["locator_status"] == "verified_against_ingested_text"
    assert note["source_reference"]["work_id"] == "work-textual"
    registered_md = tmp_path / "estudos" / study_id / textual["source_registration"]["stored_relative_path"]
    link = "../../corpus/pdf/" + Path(textual["pdf"]["relative_path"]).name
    assert link in registered_md.read_text(encoding="utf-8")
    assert (registered_md.parent / link).resolve().is_file()

    assert corpus.main([
        "ingest", "--workspace", str(tmp_path), "--study", study_id,
        "--work", "work-textual", "--version", "version-published", "--batch", "batch-corpus-synthetic",
    ]) == 0
    resumed = json.loads(capsys.readouterr().out)
    assert resumed["reused"] is True
    assert marker.read_text(encoding="utf-8") == "preservar\n"

    first_md = tmp_path / "estudos" / study_id / textual["markdown"]["relative_path"]
    first_md_sha = hashlib.sha256(first_md.read_bytes()).hexdigest()
    assert corpus.main([
        "ingest", "--workspace", str(tmp_path), "--study", study_id,
        "--work", "work-textual", "--version", "version-published", "--batch", "batch-corpus-synthetic",
        "--ocr-languages", "eng",
    ]) == 0
    reprofiled = json.loads(capsys.readouterr().out)["item"]
    assert reprofiled["markdown"]["relative_path"] != textual["markdown"]["relative_path"]
    assert reprofiled["markdown_history"][-1]["sha256"] == textual["markdown"]["sha256"]
    assert first_md.is_file() and hashlib.sha256(first_md.read_bytes()).hexdigest() == first_md_sha
    review_path = tmp_path / "technical-review.json"
    review_path.write_text(json.dumps({
        "schema_version": 1, "review_id": "review-textual-model",
        "work_id": "work-textual", "version_id": "version-published",
        "pdf_sha256": reprofiled["pdf"]["sha256"],
        "markdown_sha256": reprofiled["markdown"]["sha256"],
        "recorded_at": "2026-09-13T19:00:00+00:00",
        "reviewer": {"kind": "model", "identifier": "gpt-5.6-sol", "origin": "controlled_fixture_review"},
        "checks": {
            "pagination": {"status": "verified", "note": "Uma página comparada ao PDF."},
            "hierarchy": {"status": "verified", "note": "Título e corpo simples comparados."},
            "references": {"status": "verified", "note": "Linha de referência sintética comparada."},
            "tables": {"status": "not_applicable", "note": "Fixture sem tabela."},
            "formulas": {"status": "not_applicable", "note": "Fixture sem fórmula."},
            "figures": {"status": "not_applicable", "note": "Fixture sem figura."},
            "ocr": {"status": "not_applicable", "note": "A camada textual foi usada sem OCR."},
        },
        "canonical_reference": None,
    }), encoding="utf-8")
    assert corpus.main(["review", "--workspace", str(tmp_path), "--study", study_id, "--input", str(review_path)]) == 0
    reviewed = json.loads(capsys.readouterr().out)
    assert reviewed["review"]["reviewer"]["kind"] == "model"
    assert reviewed["review"]["fidelity"] == "verified"
    assert reviewed["manifest"]["status"] == "incomplete"
    reviewed_text = next(item for item in reviewed["manifest"]["items"] if item["work_id"] == "work-textual")
    assert reviewed_text["pending"] == ["official_reference_verification"]

    assert corpus.main([
        "ingest", "--workspace", str(tmp_path), "--study", study_id,
        "--work", "work-corrupt", "--version", "version-preprint", "--batch", "batch-corpus-synthetic",
    ]) == 2
    assert "ainda não foi obtido" in capsys.readouterr().err
    assert corpus.main(["show", "--workspace", str(tmp_path), "--study", study_id]) == 0
    final = json.loads(capsys.readouterr().out)["manifest"]
    assert final["status"] == "incomplete"
    assert final["counts"] == {
        "selected_versions": 3, "pdf_preserved": 2, "markdown_generated": 2,
        "sources_registered": 2, "quality_verified": 1, "pending_versions": 3,
    }
    corrupt = next(item for item in final["items"] if item["work_id"] == "work-corrupt")
    assert corrupt["pdf"]["status"] == "pending"
    assert corrupt["acquisition"]["status"] == "blocked"
    assert corrupt["acquisition_attempts"][-1]["status"] == "blocked"


def test_adicoes_consumem_so_selected_works_e_exigem_nao_expansao(
    tmp_path: Path, capsys: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    study_id = open_study(tmp_path)
    run_id, ranking_id, _ = install_selection(tmp_path, study_id)
    assert corpus.main(["init", "--workspace", str(tmp_path), "--study", study_id, "--run", run_id, "--ranking", ranking_id]) == 0
    base = json.loads(capsys.readouterr().out)["manifest"]["base_selection"]
    snowball_dir = tmp_path / "estudos" / study_id / "federation" / "runs" / run_id / "snowballs" / "snowball-one"
    snowball_dir.mkdir(parents=True)
    artifact: dict[str, Any] = {
        "schema_version": 1, "artifact_type": "snowball_manifest", "study_id": study_id,
        "run_id": run_id, "run_sha256": base["run_sha256"],
        "ranking": {"ranking_id": ranking_id, "sha256": base["ranking_sha256"]},
        "snowball_id": "snowball-one", "layer_count": 1,
        "collection": {"relative_path": "collection.json", "sha256": "synthetic", "status": "partial"},
        "initial_selected_works": [], "complement_selections": [{"work_id": "ignored-candidate"}],
        "selected_works": [{
            "work_id": "work-complement", "selected_version_ids": ["version-complement"],
            "selection_origin": "snowball_complement",
            "canonical_reference": {"doi": None, "publication_urls": [], "verification_status": "pending"},
            "source_reference_ids": ["ref-seed-page-4"],
            "priority": "complementary",
            "selection_assessment": {
                "role": "lacuna conceitual", "reason": "Complemento sintético explicitamente escolhido.",
                "evidence_reference_ids": ["ref-seed-page-4"],
                "frequency_not_determinative_note": "Uma repetição não decide a seleção.",
                "question_argument_context": "Teste controlado.",
            },
        }],
        "pending": [], "not_expanded_work_ids": ["work-complement"],
    }
    artifact["artifact_sha256"] = digest_json(artifact)
    path = snowball_dir / "manifest.json"
    path.write_text(json.dumps(artifact), encoding="utf-8")
    calls: list[dict[str, Any]] = []
    def shared_validator(candidate: Path, **kwargs: Any) -> dict[str, Any]:
        calls.append({"path": candidate, **kwargs})
        return artifact
    monkeypatch.setattr(corpus, "validate_snowball_manifest", shared_validator)
    assert corpus.main(["additions", "--workspace", str(tmp_path), "--study", study_id, "--snowball-manifest", str(path)]) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["added"] == 1
    complement = next(item for item in output["manifest"]["items"] if item["work_id"] == "work-complement")
    assert complement["selection_origin"] == "snowball_complement"
    assert complement["source_reference_ids"] == ["ref-seed-page-4"]
    assert complement["priority"]["class"] == "complementary"
    assert complement["selection_basis"] == artifact["selected_works"][0]["selection_assessment"]
    assert "ignored-candidate" not in {item["work_id"] for item in output["manifest"]["items"]}
    assert output["manifest"]["selection_inputs"][-1]["crawl_action"] == "none_complements_not_expanded"
    assert calls == [{
        "path": path.resolve(),
        "directory": tmp_path / "estudos" / study_id,
        "expected_study_id": study_id,
        "expected_run_id": run_id,
        "expected_run_sha256": base["run_sha256"],
    }]


def test_referencia_so_confirma_com_doi_url_oficial_e_fundamento() -> None:
    incomplete = corpus.normalize_reference({
        "doi": None, "publication_urls": [], "verification_status": "confirmed_official",
        "verification_basis": "Alegação sem identificadores.",
    })
    assert incomplete["verification_status"] == "pending_official_reference_verification"
    reported_only = corpus.normalize_reference({
        "doi": "10.0000/example",
        "publication_urls": [{"url": "https://mirror.invalid/file", "status": "reported_by_source_pending_verification"}],
        "verification_status": "confirmed_official", "verification_basis": "Origem não conferida.",
    })
    assert reported_only["verification_status"] == "pending_official_reference_verification"
    confirmed = corpus.normalize_reference({
        "doi": "10.0000/example",
        "publication_urls": [{"url": "https://publisher.invalid/article", "status": "confirmed_official"}],
        "verification_status": "confirmed_official", "verification_basis": "Página responsável conferida na revisão atribuída.",
    })
    assert confirmed["verification_status"] == "confirmed_official"
    assert corpus.normalize_reference(confirmed)["verification_status"] == "confirmed_official"
    official_without_doi = corpus.normalize_reference({
        "doi": None,
        "publication_urls": [{"url": "http://responsible-repository.invalid/record", "status": "confirmed_responsible_repository"}],
        "verification_status": "confirmed_responsible_repository",
        "verification_basis": "Registro oficial sem DOI conferido na revisão atribuída.",
    })
    assert official_without_doi["verification_status"] == "confirmed_responsible_repository"
    assert official_without_doi["doi"] is None


@pytest.mark.skipif(
    any(shutil.which(tool) is None for tool in ("pdfinfo", "pdftotext")),
    reason="prova da versão pendente exige conversores locais observados",
)
def test_versao_desconhecida_impede_complete_ate_revisao_atribuida(
    tmp_path: Path, capsys: Any
) -> None:
    study_id = open_study(tmp_path)
    run_id, ranking_id, identities = install_selection(tmp_path, study_id)
    study = tmp_path / "estudos" / study_id
    run_path = study / "federation" / "runs" / run_id / "run.json"
    run = json.loads(run_path.read_text(encoding="utf-8"))
    selected_work = run["works"][0]
    selected_work["versions"][0]["version_kind"] = "unspecified"
    unsigned = dict(run)
    unsigned.pop("artifact_sha256")
    run["artifact_sha256"] = digest_json(unsigned)
    run_path.write_text(json.dumps(run), encoding="utf-8")
    ranking_path = study / "federation" / "runs" / run_id / "rankings" / f"{ranking_id}.json"
    ranking = json.loads(ranking_path.read_text(encoding="utf-8"))
    ranking["run_sha256"] = run["artifact_sha256"]
    ranking["selected_works"] = [ranking["selected_works"][0]]
    ranking_path.write_text(json.dumps(ranking), encoding="utf-8")

    assert corpus.main(["init", "--workspace", str(tmp_path), "--study", study_id, "--run", run_id, "--ranking", ranking_id]) == 0
    initialized = json.loads(capsys.readouterr().out)["manifest"]
    item = initialized["items"][0]
    assert item["version_kind"] == "unspecified"
    assert "version_identification" in item["pending"]

    payload = acquisition_payload(tmp_path, identities)
    payload["works"] = [payload["works"][0]]
    payload_path = tmp_path / "version-pending-acquisition.json"
    payload_path.write_text(json.dumps(payload), encoding="utf-8")
    assert acquisition.main(["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]) == 0
    capsys.readouterr()
    assert corpus.main([
        "ingest", "--workspace", str(tmp_path), "--study", study_id,
        "--work", item["work_id"], "--version", item["version_id"],
        "--batch", "batch-corpus-synthetic", "--version-kind", "published",
    ]) == 0
    ingested = json.loads(capsys.readouterr().out)["item"]
    assert ingested["version_kind"] == "unspecified"
    assert ingested["version_identification"]["acquisition_observation"]["kind"] == "published"
    assert "version_identification" in ingested["pending"]

    base_review = {
        "schema_version": 1,
        "review_id": "review-version-unavailable",
        "work_id": item["work_id"],
        "version_id": item["version_id"],
        "pdf_sha256": ingested["pdf"]["sha256"],
        "markdown_sha256": ingested["markdown"]["sha256"],
        "recorded_at": "2026-09-13T21:00:00+00:00",
        "reviewer": {"kind": "model", "identifier": "gpt-5.6-sol", "origin": "controlled_fixture_review"},
        "checks": {
            "pagination": {"status": "verified", "note": "Página comparada."},
            "hierarchy": {"status": "verified", "note": "Estrutura comparada."},
            "references": {"status": "verified", "note": "Referências comparadas."},
            "tables": {"status": "not_applicable", "note": "Sem tabelas."},
            "formulas": {"status": "not_applicable", "note": "Sem fórmulas."},
            "figures": {"status": "not_applicable", "note": "Sem figuras."},
            "ocr": {"status": "not_applicable", "note": "Camada textual usada."},
        },
        "canonical_reference": {
            "doi": "10.0000/synthetic.corpus",
            "publication_urls": [{"url": "https://publisher.invalid/synthetic.corpus", "status": "confirmed_official"}],
            "verification_status": "confirmed_official",
            "verification_basis": "Página oficial sintética conferida na revisão atribuída.",
        },
        "obtained_version": {
            "status": "confirmation_unavailable",
            "kind": None,
            "basis": "Os metadados locais não permitem confirmar a versão obtida.",
        },
    }
    unavailable_path = tmp_path / "version-unavailable-review.json"
    unavailable_path.write_text(json.dumps(base_review), encoding="utf-8")
    assert corpus.main(["review", "--workspace", str(tmp_path), "--study", study_id, "--input", str(unavailable_path)]) == 0
    unavailable = json.loads(capsys.readouterr().out)["manifest"]
    unresolved = unavailable["items"][0]
    assert unavailable["status"] == "incomplete"
    assert unresolved["quality"]["fidelity"] == "verified"
    assert unresolved["canonical_reference"]["verification_status"] == "confirmed_official"
    assert unresolved["version_identification"]["status"] == "confirmation_unavailable_pending"
    assert unresolved["pending"] == ["version_identification"]
    (tmp_path / "version-unavailable-manifest.json").write_text(
        json.dumps(unavailable, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    confirmed_review = {
        **base_review,
        "review_id": "review-version-confirmed",
        "recorded_at": "2026-09-13T21:10:00+00:00",
        "obtained_version": {
            "status": "confirmed",
            "kind": "published",
            "basis": "Folha editorial e metadados do PDF sintético foram comparados na revisão atribuída.",
        },
    }
    confirmed_path = tmp_path / "version-confirmed-review.json"
    confirmed_path.write_text(json.dumps(confirmed_review), encoding="utf-8")
    assert corpus.main(["review", "--workspace", str(tmp_path), "--study", study_id, "--input", str(confirmed_path)]) == 0
    confirmed = json.loads(capsys.readouterr().out)["manifest"]
    resolved = confirmed["items"][0]
    assert confirmed["status"] == "complete"
    assert confirmed["counts"]["pending_versions"] == 0
    assert resolved["version_id"] == item["version_id"]
    assert resolved["version_kind"] == "published"
    assert resolved["version_identification"]["status"] == "confirmed_by_attributed_review"
    assert resolved["version_identification"]["history"]

    reopened_review = {
        **base_review,
        "review_id": "review-version-reopened",
        "recorded_at": "2026-09-13T21:20:00+00:00",
        "obtained_version": {
            "status": "confirmation_unavailable",
            "kind": None,
            "basis": "Nova conferência atribuída não conseguiu confirmar que os bytes são a edição publicada.",
        },
    }
    reopened_path = tmp_path / "version-reopened-review.json"
    reopened_path.write_text(json.dumps(reopened_review), encoding="utf-8")
    assert corpus.main(["review", "--workspace", str(tmp_path), "--study", study_id, "--input", str(reopened_path)]) == 0
    reopened = json.loads(capsys.readouterr().out)["manifest"]
    reopened_item = reopened["items"][0]
    assert reopened["status"] == "incomplete"
    assert reopened_item["version_kind"] == "published"
    assert reopened_item["version_identification"]["status"] == "confirmation_unavailable_pending"
    assert reopened_item["version_identification"]["history"][-1]["status"] == "confirmed_by_attributed_review"
    assert reopened_item["pending"] == ["version_identification"]
    assert [review["review_id"] for review in reopened_item["reviews"]] == [
        "review-version-unavailable",
        "review-version-confirmed",
        "review-version-reopened",
    ]
    (tmp_path / "version-reopened-manifest.json").write_text(
        json.dumps(reopened, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    reconfirmed_review = {
        **base_review,
        "review_id": "review-version-reconfirmed",
        "recorded_at": "2026-09-13T21:30:00+00:00",
        "obtained_version": {
            "status": "confirmed",
            "kind": "published",
            "basis": "A nova conferência atribuída comparou folha editorial e metadados suficientes.",
        },
    }
    reconfirmed_path = tmp_path / "version-reconfirmed-review.json"
    reconfirmed_path.write_text(json.dumps(reconfirmed_review), encoding="utf-8")
    assert corpus.main(["review", "--workspace", str(tmp_path), "--study", study_id, "--input", str(reconfirmed_path)]) == 0
    reconfirmed = json.loads(capsys.readouterr().out)["manifest"]
    reconfirmed_item = reconfirmed["items"][0]
    assert reconfirmed["status"] == "complete"
    assert reconfirmed_item["version_id"] == item["version_id"]
    assert reconfirmed_item["pending"] == []
    assert [entry["status"] for entry in reconfirmed_item["version_identification"]["history"]][-2:] == [
        "confirmed_by_attributed_review",
        "confirmation_unavailable_pending",
    ]
    assert [review["review_id"] for review in reconfirmed_item["reviews"]] == [
        "review-version-unavailable",
        "review-version-confirmed",
        "review-version-reopened",
        "review-version-reconfirmed",
    ]
    (tmp_path / "version-reconfirmed-manifest.json").write_text(
        json.dumps(reconfirmed, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


@pytest.mark.skipif(
    any(shutil.which(tool) is None for tool in ("pdfinfo", "pdftotext")),
    reason="prova textual exige pdfinfo e pdftotext",
)
def test_ocr_ausente_so_bloqueia_pagina_sem_texto_e_falha_persiste(
    tmp_path: Path, capsys: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    study_id = open_study(tmp_path)
    run_id, ranking_id, identities = install_selection(tmp_path, study_id)
    assert corpus.main(["init", "--workspace", str(tmp_path), "--study", study_id, "--run", run_id, "--ranking", ranking_id]) == 0
    capsys.readouterr()
    payload_path = tmp_path / "acquisition.json"
    payload_path.write_text(json.dumps(acquisition_payload(tmp_path, identities)), encoding="utf-8")
    assert acquisition.main(["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]) == 0
    capsys.readouterr()

    limited = tmp_path / "limited-bin"
    limited.mkdir()
    for tool in ("pdfinfo", "pdftotext"):
        target = shutil.which(tool)
        assert target is not None
        (limited / tool).symlink_to(target)
    previous_path = os.environ.get("PATH", "")
    monkeypatch.setenv("PATH", str(limited))
    assert corpus.main([
        "ingest", "--workspace", str(tmp_path), "--study", study_id,
        "--work", "work-textual", "--version", "version-published", "--batch", "batch-corpus-synthetic",
    ]) == 0
    assert json.loads(capsys.readouterr().out)["item"]["markdown"]["status"] == "generated"
    assert corpus.main([
        "ingest", "--workspace", str(tmp_path), "--study", study_id,
        "--work", "work-scanned", "--version", "version-accepted", "--batch", "batch-corpus-synthetic",
    ]) == 2
    assert "OCR local solicitado" in capsys.readouterr().err
    manifest = json.loads((tmp_path / "estudos" / study_id / "corpus" / "manifest.json").read_text())
    failed = next(item for item in manifest["items"] if item["work_id"] == "work-scanned")
    assert failed["pdf"]["status"] == "preserved"
    assert failed["markdown"]["status"] == "failed"
    assert failed["conversion_attempts"][-1]["status"] == "failed"
    monkeypatch.setenv("PATH", previous_path)
    if all(shutil.which(tool) is not None for tool in ("pdftoppm", "tesseract")):
        assert corpus.main([
            "ingest", "--workspace", str(tmp_path), "--study", study_id,
            "--work", "work-scanned", "--version", "version-accepted", "--batch", "batch-corpus-synthetic",
        ]) == 0
        resumed = json.loads(capsys.readouterr().out)["item"]
        assert resumed["markdown"]["status"] == "generated"
        assert [attempt["status"] for attempt in resumed["conversion_attempts"][-2:]] == ["failed", "succeeded"]


REPLACEMENT_BATCH = "batch-corpus-replacement"


def textual_pdf(title: str, subject: str, lines: list[str]) -> bytes:
    """Monta um PDF textual de uma página; ReportLab só é exigido pelo gerador dos fixtures."""
    commands = ["BT", "/F1 12 Tf", "72 780 Td"]
    for index, line in enumerate(lines):
        if index:
            commands.append("0 -20 Td")
        commands.append(f"({line}) Tj")
    commands.append("ET")
    stream = "\n".join(commands).encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Title (" + title.encode("latin-1") + b") /Subject (" + subject.encode("latin-1") + b") >>",
    ]
    content = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(content))
        content += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(content)
    content += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    content += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    content += b"trailer\n<< /Size %d /Root 1 0 R /Info 6 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return bytes(content)


def acquire_textual(
    tmp_path: Path, study_id: str, identities: list[dict[str, str]], batch_id: str, source: Path
) -> int:
    """Adquire, em lote próprio, outro arquivo para a mesma obra e versão textual."""
    payload = acquisition_payload(tmp_path, identities)
    payload["batch_id"] = batch_id
    payload["policy"]["destination"] = f"aquisicao/{batch_id}"
    payload["zotero"]["export"]["path"] = f"referencias/{batch_id}.bib"
    payload["works"] = [payload["works"][0]]
    payload["works"][0]["routes"][0]["source_path"] = str(source)
    payload_path = tmp_path / f"{batch_id}.json"
    payload_path.write_text(json.dumps(payload), encoding="utf-8")
    return acquisition.main(["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)])


def textual_ingest(tmp_path: Path, study_id: str, batch_id: str) -> list[str]:
    return [
        "ingest", "--workspace", str(tmp_path), "--study", study_id,
        "--work", "work-textual", "--version", "version-published", "--batch", batch_id,
    ]


def textual_item(tmp_path: Path, study_id: str) -> dict[str, Any]:
    manifest = json.loads((tmp_path / "estudos" / study_id / "corpus" / "manifest.json").read_text(encoding="utf-8"))
    return next(item for item in manifest["items"] if item["work_id"] == "work-textual")


def verified_review(tmp_path: Path, item: dict[str, Any], review_id: str, recorded_at: str) -> Path:
    path = tmp_path / f"{review_id}.json"
    path.write_text(json.dumps({
        "schema_version": 1, "review_id": review_id,
        "work_id": item["work_id"], "version_id": item["version_id"],
        "pdf_sha256": item["pdf"]["sha256"], "markdown_sha256": item["markdown"]["sha256"],
        "recorded_at": recorded_at,
        "reviewer": {"kind": "model", "identifier": "gpt-5.6-sol", "origin": "controlled_fixture_review"},
        "checks": {
            "pagination": {"status": "verified", "note": "Página comparada ao PDF."},
            "hierarchy": {"status": "verified", "note": "Título e corpo comparados."},
            "references": {"status": "verified", "note": "Linha de referência comparada."},
            "tables": {"status": "not_applicable", "note": "Fixture sem tabela."},
            "formulas": {"status": "not_applicable", "note": "Fixture sem fórmula."},
            "figures": {"status": "not_applicable", "note": "Fixture sem figura."},
            "ocr": {"status": "not_applicable", "note": "A camada textual foi usada sem OCR."},
        },
        "canonical_reference": None,
    }), encoding="utf-8")
    return path


def ingest_then_acquire_complete(
    tmp_path: Path, capsys: Any
) -> tuple[str, list[dict[str, str]], dict[str, Any], Path]:
    """Ingere o PDF textual e adquire, em outro lote, uma impressão completa da mesma versão."""
    study_id = open_study(tmp_path)
    run_id, ranking_id, identities = install_selection(tmp_path, study_id)
    assert corpus.main(["init", "--workspace", str(tmp_path), "--study", study_id, "--run", run_id, "--ranking", ranking_id]) == 0
    payload_path = tmp_path / "acquisition.json"
    payload_path.write_text(json.dumps(acquisition_payload(tmp_path, identities)), encoding="utf-8")
    assert acquisition.main(["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]) == 0
    capsys.readouterr()
    assert corpus.main(textual_ingest(tmp_path, study_id, "batch-corpus-synthetic")) == 0
    first = json.loads(capsys.readouterr().out)["item"]
    complete = tmp_path / "textual-completo.pdf"
    complete.write_bytes(textual_pdf(identities[0]["title"], "DOI: 10.0000/synthetic.corpus", [
        "Corpus sintetico PT EN",
        "Pagina textual em portugues para fichamento conferivel.",
        "Resposta completa do FAQ recuperada na nova impressao.",
    ]))
    assert acquire_textual(tmp_path, study_id, identities, REPLACEMENT_BATCH, complete) == 0
    capsys.readouterr()
    return study_id, identities, first, complete


@pytest.mark.skipif(
    any(shutil.which(tool) is None for tool in ("pdfinfo", "pdftotext")),
    reason="prova da substituição exige pdfinfo e pdftotext",
)
def test_substituicao_expressa_preserva_pdf_anterior_e_reabre_conferencia(tmp_path: Path, capsys: Any) -> None:
    study_id, _, first, complete = ingest_then_acquire_complete(tmp_path, capsys)
    study = tmp_path / "estudos" / study_id
    manifest_file = study / "corpus" / "manifest.json"
    review_command = ["review", "--workspace", str(tmp_path), "--study", study_id, "--input"]
    before_review = verified_review(tmp_path, first, "review-before-replacement", "2026-09-14T10:00:00+00:00")
    assert corpus.main([*review_command, str(before_review)]) == 0
    capsys.readouterr()

    unchanged = manifest_file.read_bytes()
    replacing = textual_ingest(tmp_path, study_id, REPLACEMENT_BATCH)
    reason = "PDF impresso com o FAQ recolhido; o novo lote traz as respostas."
    refusals = [
        (replacing, (
            "Destino preexistente diverge e foi preservado: work-textual-version-published.pdf; "
            "para substituir o PDF desta versão, repita com --replace --reason"
        )),
        ([*replacing, "--reason", reason], "--reason só acompanha --replace"),
        ([*replacing, "--replace"], "--replace exige --reason"),
        ([*replacing, "--replace", "--reason", "   "], "--replace exige --reason"),
        ([
            "ingest", "--workspace", str(tmp_path), "--study", study_id, "--work", "work-scanned",
            "--version", "version-accepted", "--batch", "batch-corpus-synthetic", "--replace", "--reason", reason,
        ], "Não há PDF preservado a substituir"),
    ]
    for argv, message in refusals:
        assert corpus.main(argv) == 2
        assert message in capsys.readouterr().err
    assert manifest_file.read_bytes() == unchanged

    assert corpus.main([*replacing, "--replace", "--reason", reason]) == 0
    output = json.loads(capsys.readouterr().out)
    replaced = output["item"]
    old_sha = first["pdf"]["sha256"]
    new_sha = hashlib.sha256(complete.read_bytes()).hexdigest()
    new_pdf = f"corpus/pdf/work-textual-version-published-{new_sha[:12]}.pdf"
    assert (replaced["pdf"]["sha256"], replaced["pdf"]["relative_path"]) == (new_sha, new_pdf)
    assert replaced["acquisition"]["batch_id"] == REPLACEMENT_BATCH
    assert replaced["acquisition_attempts"][-1]["operation"] == "replace"
    assert replaced["acquisition_attempts"][-1]["replaced_sha256"] == old_sha

    old_pdf = study / first["pdf"]["relative_path"]
    assert hashlib.sha256(old_pdf.read_bytes()).hexdigest() == old_sha
    [superseded] = replaced["pdf_history"]
    assert superseded["status"] == "superseded"
    assert (superseded["relative_path"], superseded["sha256"]) == (first["pdf"]["relative_path"], old_sha)
    assert superseded["acquisition"]["batch_id"] == "batch-corpus-synthetic"
    record = superseded["replacement"]
    assert output["replacement"] == record
    assert datetime.fromisoformat(record["recorded_at"]).tzinfo is not None
    assert record["reason"] == reason
    assert (record["batch_id"], record["previous_batch_id"]) == (REPLACEMENT_BATCH, "batch-corpus-synthetic")
    assert (record["previous_sha256"], record["new_sha256"], record["new_relative_path"]) == (old_sha, new_sha, new_pdf)
    assert record["superseded_markdown_sha256"] == first["markdown"]["sha256"]
    assert record["superseded_source_id"] == first["source_registration"]["source_id"]
    assert record["reviews_bound_to_previous_bytes"] == ["review-before-replacement"]

    new_md = study / replaced["markdown"]["relative_path"]
    assert new_md.name.startswith(f"work-textual-version-published-{new_sha[:12]}-")
    assert "Resposta completa do FAQ" in new_md.read_text(encoding="utf-8")
    assert f"../../corpus/pdf/{Path(new_pdf).name}#page=1" in new_md.read_text(encoding="utf-8")
    old_md = study / first["markdown"]["relative_path"]
    assert hashlib.sha256(old_md.read_bytes()).hexdigest() == first["markdown"]["sha256"]
    assert f"../../corpus/pdf/{old_pdf.name}#page=1" in old_md.read_text(encoding="utf-8")
    assert replaced["markdown_history"][-1]["sha256"] == first["markdown"]["sha256"]
    assert replaced["markdown_history"][-1]["superseded_cause"] == "pdf_replacement"
    assert replaced["source_registration"]["source_id"] != first["source_registration"]["source_id"]
    assert replaced["source_registration"]["return_to_pdf"] == new_pdf
    assert replaced["source_registration_history"][-1]["source_id"] == first["source_registration"]["source_id"]
    assert (study / first["source_registration"]["stored_relative_path"]).is_file()

    assert replaced["quality"]["fidelity"] == "pending_technical_review"
    assert replaced["pending"] == ["conversion_quality_review", "official_reference_verification"]
    assert [review["review_id"] for review in replaced["reviews"]] == ["review-before-replacement"]
    stored = json.loads(manifest_file.read_text(encoding="utf-8"))
    assert stored["artifact_sha256"] == digest_json(corpus.unsigned_manifest(stored))
    assert corpus.main(["show", "--workspace", str(tmp_path), "--study", study_id]) == 0
    capsys.readouterr()

    stale_review = verified_review(tmp_path, first, "review-stale-bytes", "2026-09-14T11:00:00+00:00")
    assert corpus.main([*review_command, str(stale_review)]) == 2
    assert "Revisão não corresponde aos bytes atuais" in capsys.readouterr().err
    fresh_review = verified_review(tmp_path, replaced, "review-after-replacement", "2026-09-14T11:10:00+00:00")
    assert corpus.main([*review_command, str(fresh_review)]) == 0
    capsys.readouterr()
    reviewed = textual_item(tmp_path, study_id)
    assert reviewed["quality"]["fidelity"] == "verified"
    assert reviewed["pending"] == ["official_reference_verification"]

    assert corpus.main(replacing) == 0
    assert json.loads(capsys.readouterr().out)["reused"] is True
    assert corpus.main([*replacing, "--replace", "--reason", reason]) == 2
    assert "já é o PDF preservado desta versão" in capsys.readouterr().err
    assert corpus.main(textual_ingest(tmp_path, study_id, "batch-corpus-synthetic")) == 2
    assert "Destino preexistente diverge e foi preservado" in capsys.readouterr().err
    current = textual_item(tmp_path, study_id)
    assert current["pdf"]["sha256"] == new_sha
    assert len(current["pdf_history"]) == 1

    old_pdf.write_bytes(b"%PDF-1.4\nadulterado\n")
    assert corpus.main(["show", "--workspace", str(tmp_path), "--study", study_id]) == 2
    assert "Artefato pdf_history diverge do manifesto" in capsys.readouterr().err


@pytest.mark.skipif(
    any(shutil.which(tool) is None for tool in ("pdfinfo", "pdftotext")),
    reason="prova da substituição exige pdfinfo e pdftotext",
)
def test_substituicao_bloqueada_ou_interrompida_preserva_estado_e_retoma_pela_ingestao_comum(
    tmp_path: Path, capsys: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    study_id, identities, first, complete = ingest_then_acquire_complete(tmp_path, capsys)
    reason = "Impressão incompleta da página oficial."
    assert acquire_textual(tmp_path, study_id, identities, "batch-corpus-corrupt", FIXTURES / "corrupt.pdf") == 0
    capsys.readouterr()
    assert corpus.main([*textual_ingest(tmp_path, study_id, "batch-corpus-corrupt"), "--replace", "--reason", reason]) == 2
    assert "ainda não foi obtido" in capsys.readouterr().err
    blocked = textual_item(tmp_path, study_id)
    assert blocked["pdf"] == first["pdf"]
    assert (blocked["acquisition"]["status"], blocked["acquisition"]["batch_id"]) == ("acquired", "batch-corpus-synthetic")
    assert blocked["acquisition_attempts"][-1]["status"] == "blocked"
    assert blocked["acquisition_attempts"][-1]["operation"] == "replace"
    assert "pdf_history" not in blocked

    replacing = textual_ingest(tmp_path, study_id, REPLACEMENT_BATCH)

    def interrupted(*args: Any, **kwargs: Any) -> Any:
        raise ValueError("conversão interrompida no caso sintético")

    with monkeypatch.context() as patch:
        patch.setattr(corpus, "run_conversion", interrupted)
        assert corpus.main([*replacing, "--replace", "--reason", reason]) == 2
    assert "conversão interrompida" in capsys.readouterr().err
    halted = textual_item(tmp_path, study_id)
    new_sha = hashlib.sha256(complete.read_bytes()).hexdigest()
    assert halted["pdf"]["sha256"] == new_sha
    assert [entry["sha256"] for entry in halted["pdf_history"]] == [first["pdf"]["sha256"]]
    assert halted["markdown"]["status"] == "failed"
    assert halted["source_registration"]["status"] == "pending"
    assert halted["markdown_history"][-1]["sha256"] == first["markdown"]["sha256"]
    assert {"markdown_conversion", "source_registration", "conversion_quality_review"} <= set(halted["pending"])
    assert halted["conversion_attempts"][-1]["status"] == "failed"

    assert corpus.main(replacing) == 0
    resumed = json.loads(capsys.readouterr().out)
    assert resumed["reused"] is False
    assert "replacement" not in resumed
    item = resumed["item"]
    assert item["pdf"]["copy_state"] == "reused_same_hash"
    assert item["markdown"]["status"] == "generated"
    assert (len(item["pdf_history"]), len(item["markdown_history"])) == (1, 1)
    assert item["pending"] == ["conversion_quality_review", "official_reference_verification"]
