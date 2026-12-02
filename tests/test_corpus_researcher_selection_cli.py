from __future__ import annotations

import copy
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from academic_research import acquisition, corpus  # noqa: E402
from academic_research.federation import digest_json  # noqa: E402


RUN_ID = "federation-researcher-synthetic"
RANKING_ID = "ranking-researcher-synthetic"
BATCH_ID = "batch-researcher-synthetic"
CONVERSION_TOOLS = ("pdfinfo", "pdftotext")
pytestmark = pytest.mark.skipif(
    shutil.which("pdfinfo") is None, reason="o lote de aquisição confere a abertura do PDF com pdfinfo local"
)


def cli(workspace: Path, *argv: str) -> dict[str, Any]:
    result = subprocess.run(
        [sys.executable, "-m", "academic_research", argv[0], "--workspace", str(workspace), *argv[1:]],
        cwd=PROJECT_ROOT, text=True, capture_output=True, check=False,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def record(workspace: Path, study_id: str) -> dict[str, Any]:
    return json.loads((workspace / "estudos" / study_id / "registro.json").read_text(encoding="utf-8"))


def ask_and_answer(workspace: Path, study_id: str, question: str, answer: str) -> tuple[str, str]:
    cli(workspace, "ask", "--study", study_id, "--text", question)
    cli(workspace, "respond", "--study", study_id, "--text", answer)
    events = record(workspace, study_id)["events"]
    return events[-2]["id"], events[-1]["id"]


def textual_pdf(title: str, lines: list[str]) -> bytes:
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
        b"<< /Title (" + title.encode("latin-1") + b") >>",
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


def install_selection(workspace: Path, study_id: str) -> Path:
    """Coleta e ordenação sintéticas: uma obra publicada e uma submittedVersion (rótulo Unpaywall)."""
    study = workspace / "estudos" / study_id
    run_dir = study / "federation" / "runs" / RUN_ID
    run_dir.mkdir(parents=True)
    protocol = {"criteria": {"version": "criteria-synthetic"}}
    identities = [
        ("work-published", "version-published", "publishedVersion", "10.0000/synthetic.published"),
        ("work-submitted", "version-submitted", "submittedVersion", None),
    ]
    run: dict[str, Any] = {
        "schema_version": 2,
        "run_id": RUN_ID,
        "study_record": {
            "version": 1,
            "sha256": hashlib.sha256((study / "registro.json").read_bytes()).hexdigest(),
            "snapshot_path": "versoes/000001.json",
        },
        "protocol": protocol,
        "protocol_sha256": digest_json(protocol),
        "source_reports": [],
        "occurrences": [],
        "works": [
            {
                "work_id": work_id,
                "titles_observed": [f"Obra sintetica {work_id}"],
                "versions": [{
                    "version_id": version_id, "version_kind": kind,
                    "publication_language": "en", "occurrence_ids": [f"occ-{work_id}"],
                }],
                "origins": [],
                "canonical_reference": {"doi": doi, "publication_urls": [], "verification_status": "pending"},
            }
            for work_id, version_id, kind, doi in identities
        ],
    }
    run["artifact_sha256"] = digest_json(run)
    (run_dir / "protocol.json").write_text(json.dumps(protocol), encoding="utf-8")
    (run_dir / "run.json").write_text(json.dumps(run), encoding="utf-8")
    selected = [
        {
            "work_id": work_id, "position": position, "priority": "core",
            "comparative_justification": f"Prioridade sintética {position}.",
            "selection_status": "selected", "selected_version_ids": [version_id],
        }
        for position, (work_id, version_id, _, _) in enumerate(identities, start=1)
    ]
    ranking = {
        "schema_version": 1, "ranking_id": RANKING_ID, "run_id": RUN_ID,
        "run_sha256": run["artifact_sha256"], "selected_works": selected, "reading_order": selected,
    }
    (run_dir / "rankings").mkdir()
    (run_dir / "rankings" / f"{RANKING_ID}.json").write_text(json.dumps(ranking), encoding="utf-8")
    return run_dir


def acquire(workspace: Path, study_id: str, pdfs: dict[tuple[str, str], Path]) -> None:
    payload = {
        "schema_version": 1,
        "batch_id": BATCH_ID,
        "case": "synthetic_researcher_selection",
        "policy": {
            "authorized": True, "destination": "corpus/pdf/arquivos", "allowed_routes": ["existing_attachment"],
            "max_attempts_per_route": 2,
            "library": {"library_key": "users/0", "collection_key": "RESEARCHER-SYNTHETIC"},
            "zotero_write_authorized": False,
        },
        "zotero": {
            "mode": "not_executed",
            "capability_observation": {
                "observed_at": "2026-09-16T12:00:00+00:00",
                "method": "Nenhum serviço Zotero foi chamado nesta prova local.", "tools": [],
            },
            "export": {"path": "referencias/researcher.bib"},
        },
        "works": [
            {
                "work_id": work_id, "study_key": work_id, "version_key": version_key,
                "title": f"Documento sintetico {work_id}", "authors": ["Autoria Sintética"], "year": 2026,
                "importance": "priority-1",
                "identifiers": {"doi": None, "library_key": "users/0", "item_key": None, "citekey": work_id},
                "expected_document": {"media_type": "application/pdf", "title": f"Documento sintetico {work_id}", "doi": None},
                "routes": [{
                    "kind": "existing_attachment", "status": "available", "source_path": str(path),
                    "origin": "controlled_local_fixture", "retrieved_at": "2026-09-16T12:01:00+00:00",
                    "access_type": "local_controlled",
                }],
            }
            for (work_id, version_key), path in pdfs.items()
        ],
    }
    payload_path = workspace / "acquisition.json"
    payload_path.write_text(json.dumps(payload), encoding="utf-8")
    assert acquisition.main(["run", "--workspace", str(workspace), "--study", study_id, "--input", str(payload_path)]) == 0


def sign(artifact: dict[str, Any]) -> dict[str, Any]:
    unsigned = dict(artifact)
    unsigned.pop("artifact_sha256", None)
    return {**unsigned, "artifact_sha256": digest_json(unsigned)}


def basis(decision: str, question: str) -> dict[str, str]:
    return {"decision_event_id": decision, "question_event_id": question, "decided_by": "pesquisador", "decided_on": "2026-09-16"}


def researcher_work(work_id: str, decision: str, question: str, **overrides: Any) -> dict[str, Any]:
    work = {
        "work_id": work_id,
        "selected_version_ids": [f"{work_id}-versao"],
        "selection_origin": "researcher_decision",
        "selection_status": "selected",
        "title": f"Obra decidida {work_id}",
        "document_kind": "judicial_decision",
        "publication_language": "pt",
        "version_kind": "published",
        "canonical_reference": {
            "doi": None, "official_url": "https://eur-lex.europa.eu/synthetic",
            "other_identifier": f"ECLI:SYNTH:{work_id}", "verification_status": "pending_official_reference_verification",
        },
        "selection_basis": basis(decision, question),
        "acquisition_identities": [],
        "full_text_source_ids": [],
        "other_source_ids": [],
        "acquisition_status": "pending_pdf",
    }
    work.update(overrides)
    return work


class Study:
    def __init__(self, workspace: Path, capsys: Any) -> None:
        self.workspace = workspace
        self.capsys = capsys
        self.study_id = str(cli(workspace, "open", "--idea", "[CASO SINTÉTICO] Seleção por decisão do pesquisador.")["study_id"])
        self.study = workspace / "estudos" / self.study_id
        self.run_dir = install_selection(workspace, self.study_id)
        assert self.corpus("init", "--run", RUN_ID, "--ranking", RANKING_ID) == 0
        self.base = json.loads(capsys.readouterr().out)["manifest"]
        self.question, self.decision = ask_and_answer(
            workspace, self.study_id, "Incluir as obras decididas nesta sessão?", "Sim, incluir; obra-fora fica fora."
        )
        self.version_question, self.version_decision = ask_and_answer(
            workspace, self.study_id, "Vale a versão publicada obtida?", "Versão publicada."
        )
        pdfs = {}
        for key in (("work-local-tjue", "version-local-tjue"), ("work-submitted", "version-submitted"), ("work-published", "version-published")):
            pdf = workspace / f"{key[0]}.pdf"
            pdf.write_bytes(textual_pdf(f"Documento sintetico {key[0]}", [f"Texto sintetico de {key[0]}.", "Segunda linha conferivel."]))
            pdfs[key] = pdf
        acquire(workspace, self.study_id, pdfs)
        capsys.readouterr()

    def corpus(self, *argv: str) -> int:
        return corpus.main([argv[0], "--workspace", str(self.workspace), "--study", self.study_id, *argv[1:]])

    @property
    def manifest_file(self) -> Path:
        return self.study / "corpus" / "manifest.json"

    def artifact(self, **overrides: Any) -> dict[str, Any]:
        ranking_input = self.base["selection_inputs"][0]
        value = {
            "schema_version": 1,
            "artifact_type": "researcher_selection_complement",
            "artifact_version": 1,
            "previous_artifact_sha256": None,
            "study_id": self.study_id,
            "run_id": RUN_ID,
            "run_sha256": self.base["base_selection"]["run_sha256"],
            "ranking": {"ranking_id": RANKING_ID, "sha256": self.base["base_selection"]["ranking_sha256"]},
            "frozen_selection_inputs": [
                {"kind": "initial_ranking", "relative_path": ranking_input["relative_path"], "sha256": ranking_input["sha256"]}
            ],
            "frozen_selection_rewritten": False,
            "crawl_action": "none",
            "selected_works": [
                researcher_work(
                    "tjue-sintetico", self.decision, self.question,
                    acquisition_identities=[{"batch_id": BATCH_ID, "work_id": "work-local-tjue", "version_key": "version-local-tjue"}],
                    acquisition_status="pdf_obtained",
                ),
                researcher_work(
                    "livro-pendente", self.decision, self.question, document_kind="edited_book",
                    publication_language="en", version_kind="unspecified",
                    canonical_reference={
                        "doi": "10.0000/synthetic.book", "official_url": None, "other_identifier": None,
                        "verification_status": "pending_official_reference_verification",
                    },
                ),
            ],
            "version_decisions": [{
                "citekey": "submetida-2019",
                "frozen_selection": {
                    "work_id": "work-submitted", "version_id": "version-submitted",
                    "version_kind_in_selection": "submittedVersion", "origin": "initial_ranking",
                },
                "decision": {
                    "obtained_version_valid": "published",
                    "basis": "PDF do repositório identificado como versão do editor.",
                    "decision_event_id": self.version_decision, "question_event_id": self.version_question,
                    "decided_by": "pesquisador", "decided_on": "2026-09-16",
                },
                "inclusion_decision_event_id": self.decision,
                "acquisition_identities": [],
                "full_text_source_ids": [],
            }],
            "excluded": [{
                "work_id": "obra-fora", "decision": "fora da seleção", "decision_event_id": self.decision,
                "decided_by": "pesquisador", "decided_on": "2026-09-16", "note": "Registros preservados.",
            }],
            "recorded_at": "2026-09-16T16:02:32+00:00",
            "recorded_by": "assistente, a partir das respostas registradas do pesquisador",
            "notice": "Artefato complementar; não reescreve a seleção congelada.",
        }
        value.update(overrides)
        return sign(value)

    def write(self, artifact: dict[str, Any], name: str = "complemento-v1.json", signed: bool = True) -> Path:
        directory = self.run_dir / "selections"
        directory.mkdir(exist_ok=True)
        path = directory / name
        path.write_text(json.dumps(sign(artifact) if signed else artifact, ensure_ascii=False), encoding="utf-8")
        return path

    def refuse(self, path: Path, message: str) -> None:
        before = self.manifest_file.read_bytes()
        assert self.corpus("additions", "--researcher-selection", str(path)) == 2
        assert message in self.capsys.readouterr().err
        assert self.manifest_file.read_bytes() == before


def test_selecao_do_pesquisador_entra_sem_semente_documenta_exclusao_e_pendencia(tmp_path: Path, capsys: Any) -> None:
    study = Study(tmp_path, capsys)
    path = study.write(study.artifact())
    ranking = study.run_dir / "rankings" / f"{RANKING_ID}.json"
    ranking_bytes = ranking.read_bytes()
    artifact_bytes = path.read_bytes()

    assert study.corpus("additions", "--researcher-selection", str(path)) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["added"] == 2
    manifest = output["manifest"]
    added = {item["work_id"]: item for item in manifest["items"] if item["selection_origin"] == "researcher_decision"}
    assert set(added) == {"tjue-sintetico", "livro-pendente"}
    tjue = added["tjue-sintetico"]
    assert tjue["crawl_boundary"] == "not_seeded_not_expanded_researcher_decision"
    assert tjue["identifiers"]["other_identifier"] == "ECLI:SYNTH:tjue-sintetico"
    assert tjue["document_kind"] == "judicial_decision"
    assert tjue["selection_basis"]["decision_event_id"] == study.decision
    assert tjue["acquisition_identities"][0]["work_id"] == "work-local-tjue"
    assert tjue["canonical_reference"]["official_publication_urls"][0]["url"] == "https://eur-lex.europa.eu/synthetic"
    pending = added["livro-pendente"]
    assert pending["declared_acquisition_status"] == "pending_pdf"
    assert "version_identification" in pending["pending"] and "pdf_acquisition" in pending["pending"]
    receipt = manifest["selection_inputs"][-1]
    assert receipt["kind"] == "researcher_selection_additions"
    assert receipt["crawl_action"] == "none_researcher_decision_no_seed_promotion"
    assert receipt["pending_pdf_work_ids"] == ["livro-pendente"]
    assert receipt["excluded"][0]["work_id"] == "obra-fora" and receipt["excluded"][0]["status"] == "documented_not_added"
    assert "obra-fora" not in {item["work_id"] for item in manifest["items"]}
    submitted = next(item for item in manifest["items"] if item["work_id"] == "work-submitted")
    assert submitted["version_kind"] == "submittedVersion"
    assert submitted["researcher_version_decisions"][0]["obtained_kind"] == "published"
    assert ranking.read_bytes() == ranking_bytes and path.read_bytes() == artifact_bytes

    assert study.corpus("additions", "--researcher-selection", str(path)) == 0
    again = json.loads(capsys.readouterr().out)
    assert again["added"] == 0
    assert len(again["manifest"]["selection_inputs"]) == len(manifest["selection_inputs"])
    assert study.corpus("show") == 0
    assert json.loads(capsys.readouterr().out)["manifest"]["counts"]["selected_versions"] == 4


def test_hash_adulterado_e_tipo_errado_sao_recusados(tmp_path: Path, capsys: Any) -> None:
    study = Study(tmp_path, capsys)
    tampered = study.artifact()
    tampered["selected_works"][0]["title"] = "Título trocado depois da assinatura"
    study.refuse(study.write(tampered, signed=False), "diverge de seu hash")
    study.refuse(study.write(study.artifact(artifact_type="snowball_manifest")), "Tipo de artefato inválido")
    outside = study.study / "complemento-fora.json"
    outside.write_text(json.dumps(study.artifact()), encoding="utf-8")
    study.refuse(outside, "selections/ da execução congelada")


def test_evento_inexistente_ou_que_nao_e_resposta_humana(tmp_path: Path, capsys: Any) -> None:
    study = Study(tmp_path, capsys)
    missing = study.artifact()
    missing["selected_works"][0]["selection_basis"]["decision_event_id"] = "evt-00000000-0000-0000-0000-000000000000"
    study.refuse(study.write(missing), "evento inexistente no registro do estudo: evt-00000000")
    question = study.artifact()
    question["selected_works"][0]["selection_basis"]["decision_event_id"] = study.question
    study.refuse(study.write(question), "exige-se human_response")
    exclusion = study.artifact()
    exclusion["excluded"][0]["decision_event_id"] = "evt-inexistente"
    study.refuse(study.write(exclusion), "excluded[0].decision_event_id aponta para evento inexistente")
    version = study.artifact()
    version["version_decisions"][0]["decision"]["decision_event_id"] = "evt-inexistente"
    study.refuse(study.write(version), "version_decisions[0].decision.decision_event_id")


def test_execucao_ou_ordenacao_divergentes(tmp_path: Path, capsys: Any) -> None:
    study = Study(tmp_path, capsys)
    study.refuse(study.write(study.artifact(run_sha256="0" * 64)), "execução congelada do corpus")
    study.refuse(
        study.write(study.artifact(ranking={"ranking_id": RANKING_ID, "sha256": "f" * 64})),
        "ordenação congelada do corpus",
    )
    inputs = study.artifact()["frozen_selection_inputs"]
    inputs[0]["sha256"] = "a" * 64
    study.refuse(study.write(study.artifact(frozen_selection_inputs=inputs)), "Entrada congelada não consta do manifesto")
    study.refuse(study.write(study.artifact(crawl_action="snowball")), "não abre coleta nem camada de snowball")
    study.refuse(study.write(study.artifact(frozen_selection_rewritten=True)), "não pode reescrever a seleção congelada")


def test_obra_duplicada_com_a_selecao_e_exclusao_contraditoria(tmp_path: Path, capsys: Any) -> None:
    study = Study(tmp_path, capsys)
    same_id = study.artifact()
    same_id["selected_works"][0]["work_id"] = "work-published"
    same_id["selected_works"][0]["selected_version_ids"] = ["version-published"]
    study.refuse(study.write(same_id), "já consta do corpus: work-published (origem initial_ranking)")
    same_doi = study.artifact()
    same_doi["selected_works"][1]["canonical_reference"]["doi"] = "10.0000/SYNTHETIC.published"
    study.refuse(study.write(same_doi), "duplica pelo DOI 10.0000/synthetic.published a obra work-published")
    repeated = study.artifact()
    repeated["selected_works"].append(copy.deepcopy(repeated["selected_works"][1]))
    study.refuse(study.write(repeated), "Obra repetida na seleção do pesquisador: livro-pendente")
    contradictory = study.artifact()
    contradictory["excluded"][0]["work_id"] = "livro-pendente"
    study.refuse(study.write(contradictory), "ao mesmo tempo selecionada e excluída: livro-pendente")
    frozen = study.artifact()
    frozen["excluded"][0]["work_id"] = "work-published"
    study.refuse(study.write(frozen), "Exclusão não retira obra já presente no corpus congelado")
    pending_with_pdf = study.artifact()
    pending_with_pdf["selected_works"][1]["acquisition_identities"] = pending_with_pdf["selected_works"][0]["acquisition_identities"]
    study.refuse(study.write(pending_with_pdf), "pendente de PDF não pode declarar aquisição")


@pytest.mark.skipif(
    any(shutil.which(tool) is None for tool in CONVERSION_TOOLS),
    reason="a ingestão converte com pdfinfo e pdftotext locais",
)
def test_ingestao_por_identidade_declarada_pendente_de_pdf_e_versao_divergente(tmp_path: Path, capsys: Any) -> None:
    study = Study(tmp_path, capsys)
    path = study.write(study.artifact())
    assert study.corpus("additions", "--researcher-selection", str(path)) == 0
    capsys.readouterr()

    def ingest(work: str, version: str, *extra: str) -> int:
        return study.corpus("ingest", "--work", work, "--version", version, "--batch", BATCH_ID, *extra)

    assert ingest("tjue-sintetico", "tjue-sintetico-versao") == 0
    tjue = json.loads(capsys.readouterr().out)["item"]
    assert tjue["pdf"]["status"] == "preserved" and tjue["markdown"]["status"] == "generated"
    assert tjue["acquisition"]["download"]["route_kind"] == "existing_attachment"
    assert tjue["source_registration"]["status"] == "registered"

    assert ingest("livro-pendente", "livro-pendente-versao") == 2
    assert "pendente de PDF na seleção do pesquisador" in capsys.readouterr().err

    assert ingest("work-submitted", "version-submitted") == 0
    submitted = json.loads(capsys.readouterr().out)["item"]
    identification = submitted["version_identification"]
    assert submitted["version_kind"] == "published"
    assert submitted["version_kind_selected"] == "submittedVersion"
    assert identification["status"] == "obtained_version_decided_by_researcher"
    [divergence] = identification["selection_divergences"]
    assert (divergence["selection_kind"], divergence["selection_kind_class"]) == ("submittedVersion", "preprint")
    assert divergence["obtained_kind"] == "published"
    assert divergence["decision_event_id"] == study.version_decision
    assert divergence["declared_by"] == "researcher_selection_artifact"
    assert identification["history"][0]["kind"] == "submittedVersion"
    assert "version_identification" not in submitted["pending"]
    ranking = json.loads((study.run_dir / "rankings" / f"{RANKING_ID}.json").read_text(encoding="utf-8"))
    assert ranking["selected_works"][1]["selected_version_ids"] == ["version-submitted"]
    assert ingest("work-submitted", "version-submitted") == 0
    resumed = json.loads(capsys.readouterr().out)["item"]
    assert len(resumed["version_identification"]["selection_divergences"]) == 1

    before = study.manifest_file.read_bytes()
    assert ingest("work-published", "version-published", "--version-kind", "acceptedVersion") == 2
    assert "Versão obtida (acceptedVersion) diverge da seleção (publishedVersion); informe --version-reason" in capsys.readouterr().err
    assert ingest(
        "work-published", "version-published", "--version-kind", "acceptedVersion",
        "--version-reason", "Manuscrito aceito do repositório.", "--decision-event", study.question,
    ) == 2
    assert "exige-se human_response" in capsys.readouterr().err
    assert study.manifest_file.read_bytes() == before
    assert ingest(
        "work-published", "version-published", "--version-kind", "acceptedVersion",
        "--version-reason", "Manuscrito aceito do repositório.", "--decision-event", study.version_decision,
    ) == 0
    accepted = json.loads(capsys.readouterr().out)["item"]
    assert accepted["version_kind"] == "acceptedVersion"
    assert accepted["version_kind_selected"] == "publishedVersion"
    assert accepted["version_identification"]["selection_divergences"][0]["declared_by"] == "ingest_argument"


@pytest.mark.skipif(
    any(shutil.which(tool) is None for tool in CONVERSION_TOOLS),
    reason="a ingestão converte com pdfinfo e pdftotext locais",
)
def test_submitted_version_da_selecao_e_aceita_sem_divergencia(tmp_path: Path, capsys: Any) -> None:
    study = Study(tmp_path, capsys)
    assert study.corpus("ingest", "--work", "work-submitted", "--version", "version-submitted", "--batch", BATCH_ID) == 0
    item = json.loads(capsys.readouterr().out)["item"]
    assert item["version_kind"] == "submittedVersion"
    assert item["version_identification"]["status"] == "identified_from_selection"
    assert "selection_divergences" not in item["version_identification"]
    assert item["pdf"]["status"] == "preserved"
