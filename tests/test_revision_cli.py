import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CORE_LENSES = (
    "question_conclusion_alignment",
    "method_inference",
    "sources_counterpoints",
    "contribution_dialogue",
    "structure_clarity",
    "attribution_transparency",
)


def run_module(module: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", module, *args],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def run_revision(*args: str) -> subprocess.CompletedProcess[str]:
    return run_module("academic_research.revision", *args)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def files_under(directory: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(directory)): path.read_bytes()
        for path in directory.rglob("*")
        if path.is_file()
    }


def create_roast_record(tmp_path: Path) -> tuple[Path, Path, Path, bytes, bytes]:
    manuscript = tmp_path / "manuscrito-base-sintetico.md"
    manuscript.write_text(
        "# Manuscrito sintético\n\n"
        "§1 Introdução ampla.\n\n"
        "§2 Método sem detalhe.\n\n"
        "§3 Conclusão forte.\n\n"
        "§4 Nota editorial.\n",
        encoding="utf-8",
    )
    evidence = tmp_path / "evidencia-sintetica.txt"
    evidence.write_text(
        "Material sintético: a conclusão deve permanecer limitada.\n",
        encoding="utf-8",
    )
    original_manuscript = manuscript.read_bytes()
    original_evidence = evidence.read_bytes()
    packet_file = tmp_path / "pacote-roast.json"
    prepared = run_module(
        "academic_research.roast",
        "prepare",
        "--manuscript",
        str(manuscript),
        "--manuscript-version",
        "v1-sintetica",
        "--material",
        f"evidence={evidence}",
        "--packet-file",
        str(packet_file),
    )
    assert prepared.returncode == 0, prepared.stderr
    packet = json.loads(prepared.stdout)

    def finding(
        finding_id: str, classification: str, locator: str, excerpt: str
    ) -> dict[str, Any]:
        return {
            "finding_id": finding_id,
            "classification": classification,
            "location": {
                "artifact_id": "manuscript",
                "locator": locator,
                "excerpt": excerpt,
            },
            "basis": {
                "text": "Fundamento sintético localizado nos materiais autorizados.",
                "artifact_refs": ["manuscript", "evidence"],
            },
            "consequence": "Consequência sintética delimitada para decisão.",
            "best_response": {
                "text": "Melhor resposta sintética considerada sem aplicar mudança.",
                "artifact_refs": ["manuscript"],
            },
            "status": "sustained",
            "final_classification": None,
        }

    report = {
        "schema_version": 1,
        "review_id": packet["review_id"],
        "synthetic": True,
        "execution": {
            "mode": "synthetic_fixture",
            "model": None,
            "effort": None,
            "session_id": None,
            "independent_context": False,
            "read_only": True,
        },
        "design": "theoretical",
        "best_defense": {
            "text": "A melhor defesa sintética limita o alcance da conclusão.",
            "artifact_refs": ["manuscript", "evidence"],
        },
        "lenses": [
            {
                "id": lens_id,
                "status": "applied",
                "justification": "Lente exercitada na fixture sintética.",
            }
            for lens_id in CORE_LENSES
        ],
        "findings": [
            finding("achado-aceito", "demonstrated_failure", "§1", "Introdução ampla."),
            finding("achado-rejeitado", "open_concern", "§2", "Método sem detalhe."),
            finding("achado-adiado", "interpretive_disagreement", "§3", "Conclusão forte."),
            finding("achado-sem-mudanca", "editorial_preference", "§4", "Nota editorial."),
        ],
        "outcome": "issues_for_researcher",
        "limitations": ["Fixture sintética; não houve nova avaliação modelada."],
    }
    report_file = tmp_path / "parecer-roast-sintetico.json"
    report_file.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
    recorded = run_module(
        "academic_research.roast",
        "record",
        "--packet-file",
        str(packet_file),
        "--report-file",
        str(report_file),
        "--destination",
        str(tmp_path / "roast-registrado"),
    )
    assert recorded.returncode == 0, recorded.stderr
    roast_record = Path(json.loads(recorded.stdout)["record_path"])
    return roast_record, manuscript, evidence, original_manuscript, original_evidence


def open_revision(tmp_path: Path) -> tuple[Path, Path, Path, bytes, bytes]:
    roast_record, manuscript, evidence, manuscript_bytes, evidence_bytes = (
        create_roast_record(tmp_path)
    )
    revision = tmp_path / "revisao"
    opened = run_revision(
        "open",
        "--roast-record",
        str(roast_record),
        "--destination",
        str(revision),
    )
    assert opened.returncode == 0, opened.stderr
    return revision, manuscript, evidence, manuscript_bytes, evidence_bytes


def decide(
    revision: Path, finding_id: str, state: str, text: str
) -> subprocess.CompletedProcess[str]:
    return run_revision(
        "decide",
        "--revision",
        str(revision),
        "--finding-id",
        finding_id,
        "--state",
        state,
        "--text",
        text,
        "--synthetic",
    )


def make_plan(revision: Path, manuscript: Path, path: Path) -> Path:
    resumed = run_revision("resume", "--revision", str(revision))
    assert resumed.returncode == 0, resumed.stderr
    state = json.loads(resumed.stdout)["state"]
    content = manuscript.read_bytes()
    accepted = b"Introdu\xc3\xa7\xc3\xa3o ampla."
    rejected = b"M\xc3\xa9todo sem detalhe."
    plan = {
        "schema_version": 1,
        "review_id": state["review_id"],
        "base_manuscript_version": state["manuscript"]["version"],
        "base_manuscript_sha256": state["manuscript"]["sha256"],
        "synthetic": True,
        "summary": "Propostas sintéticas separadas por achado.",
        "changes": [
            {
                "change_id": "mudanca-aceita",
                "finding_id": "achado-aceito",
                "start_byte": content.index(accepted),
                "end_byte": content.index(accepted) + len(accepted),
                "replacement": "Introdução delimitada.",
            },
            {
                "change_id": "mudanca-rejeitada",
                "finding_id": "achado-rejeitado",
                "start_byte": content.index(rejected),
                "end_byte": content.index(rejected) + len(rejected),
                "replacement": "Método detalhado por proposta não autorizada.",
            },
        ],
        "associated_writes": [
            {
                "write_id": "bibliografia-aceita",
                "finding_id": "achado-aceito",
                "scope": "bibliography",
                "relative_path": "referencias-sinteticas.md",
                "expected_sha256": None,
                "content": "# Referências sintéticas autorizadas\n",
            },
            {
                "write_id": "anexo-rejeitado",
                "finding_id": "achado-rejeitado",
                "scope": "attachment",
                "relative_path": "anexo-sintetico.md",
                "expected_sha256": None,
                "content": "Anexo não autorizado.\n",
            },
        ],
    }
    path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    return path


def prepare_authorization(
    tmp_path: Path, revision: Path, manuscript: Path
) -> tuple[str, str]:
    accepted = decide(
        revision,
        "achado-aceito",
        "accept",
        "DECISÃO SINTÉTICA: concordo com o achado aceito.",
    )
    assert accepted.returncode == 0, accepted.stderr
    accepted_event = json.loads(accepted.stdout)["decision_event_id"]
    plan_file = make_plan(revision, manuscript, tmp_path / "proposta.json")
    proposed = run_revision(
        "propose",
        "--revision",
        str(revision),
        "--proposal-file",
        str(plan_file),
    )
    assert proposed.returncode == 0, proposed.stderr
    proposal_id = json.loads(proposed.stdout)["proposal_id"]
    resumed = json.loads(
        run_revision("resume", "--revision", str(revision)).stdout
    )["state"]
    order = {
        "schema_version": 1,
        "review_id": resumed["review_id"],
        "proposal_id": proposal_id,
        "base_manuscript_version": resumed["manuscript"]["version"],
        "base_manuscript_sha256": resumed["manuscript"]["sha256"],
        "change_ids": ["mudanca-aceita"],
        "associated_write_ids": ["bibliografia-aceita"],
        "source_decision_event_ids": [accepted_event],
    }
    order_file = tmp_path / "ordem.json"
    order_file.write_text(json.dumps(order), encoding="utf-8")
    authorized = run_revision(
        "authorize",
        "--revision",
        str(revision),
        "--order-file",
        str(order_file),
        "--text",
        "ORDEM SINTÉTICA: aplique apenas a mudança e a bibliografia enumeradas.",
        "--synthetic",
    )
    assert authorized.returncode == 0, authorized.stderr
    return proposal_id, json.loads(authorized.stdout)["authorization_event_id"]


def test_decisoes_aceita_rejeita_adia_e_nao_modifica_sem_ordem(tmp_path: Path) -> None:
    revision, manuscript, evidence, manuscript_bytes, evidence_bytes = open_revision(
        tmp_path
    )
    decisions = [
        ("achado-aceito", "accept", "Concordância sintética sem ordem de aplicar."),
        ("achado-rejeitado", "reject", "Rejeição sintética preservada."),
        ("achado-adiado", "defer", "Adiamento sintético preservado."),
        (
            "achado-sem-mudanca",
            "no_change",
            "Decisão sintética de não modificar o texto.",
        ),
    ]
    for finding_id, state, text in decisions:
        result = decide(revision, finding_id, state, text)
        assert result.returncode == 0, result.stderr

    resumed = run_revision("resume", "--revision", str(revision))

    assert resumed.returncode == 0, resumed.stderr
    state = json.loads(resumed.stdout)["state"]
    assert {item["finding_id"]: item["state"] for item in state["decisions"]} == {
        "achado-aceito": "accept",
        "achado-rejeitado": "reject",
        "achado-adiado": "defer",
        "achado-sem-mudanca": "no_change",
    }
    assert state["manuscript"]["version"] == 1
    assert state["applications"] == []
    assert len(list((revision / "versions").glob("*"))) == 1
    assert manuscript.read_bytes() == manuscript_bytes
    assert evidence.read_bytes() == evidence_bytes


def test_ordem_delimitada_aplica_so_mudanca_e_escrita_autorizadas(
    tmp_path: Path,
) -> None:
    revision, manuscript, evidence, manuscript_bytes, evidence_bytes = open_revision(
        tmp_path
    )
    rejected = decide(
        revision,
        "achado-rejeitado",
        "reject",
        "DECISÃO SINTÉTICA: rejeito este achado.",
    )
    deferred = decide(
        revision,
        "achado-adiado",
        "defer",
        "DECISÃO SINTÉTICA: adio este achado.",
    )
    assert rejected.returncode == deferred.returncode == 0
    _, authorization_id = prepare_authorization(tmp_path, revision, manuscript)
    bibliography_root = tmp_path / "bibliografia-autorizada"
    attachment_root = tmp_path / "anexos-nao-autorizados"

    applied = run_revision(
        "apply",
        "--revision",
        str(revision),
        "--authorization",
        authorization_id,
        "--associated-root",
        f"bibliography={bibliography_root}",
        "--associated-root",
        f"attachment={attachment_root}",
    )

    assert applied.returncode == 0, applied.stderr
    output = json.loads(applied.stdout)
    new_version = Path(output["manuscript_path"])
    new_text = new_version.read_text(encoding="utf-8")
    assert "Introdução delimitada." in new_text
    assert "Introdução ampla." not in new_text
    assert "Método sem detalhe." in new_text
    assert "Método detalhado por proposta não autorizada." not in new_text
    assert (bibliography_root / "referencias-sinteticas.md").read_text() == (
        "# Referências sintéticas autorizadas\n"
    )
    assert not (attachment_root / "anexo-sintetico.md").exists()
    assert output["applied_change_ids"] == ["mudanca-aceita"]
    assert output["applied_associated_write_ids"] == ["bibliografia-aceita"]
    assert Path(output["comparison_path"]).is_file()
    state = json.loads(
        run_revision("resume", "--revision", str(revision)).stdout
    )["state"]
    assert state["manuscript"]["version"] == 2
    assert {item["finding_id"]: item["state"] for item in state["decisions"]}[
        "achado-rejeitado"
    ] == "reject"
    assert manuscript.read_bytes() == manuscript_bytes
    assert evidence.read_bytes() == evidence_bytes
    assert (revision / "versions" / "000001.md").read_bytes() == manuscript_bytes


@pytest.mark.parametrize(
    ("changed", "expected_id"),
    (
        ("manuscript", "manuscript"),
        ("evidence", "evidence"),
        ("review_record", "review_record"),
    ),
)
def test_mudanca_na_base_bloqueia_aplicacao_antes_de_nova_versao(
    tmp_path: Path, changed: str, expected_id: str
) -> None:
    revision, manuscript, evidence, manuscript_bytes, _ = open_revision(tmp_path)
    _, authorization_id = prepare_authorization(tmp_path, revision, manuscript)
    state_before = json.loads(
        run_revision("resume", "--revision", str(revision)).stdout
    )["state"]
    changed_path = {
        "manuscript": manuscript,
        "evidence": evidence,
        "review_record": Path(state_before["source"]["roast_record_path"]),
    }[changed]
    changed_path.write_bytes(changed_path.read_bytes() + b"\nMUDANCA EXTERNA SINTETICA.\n")

    blocked = run_revision(
        "apply",
        "--revision",
        str(revision),
        "--authorization",
        authorization_id,
        "--associated-root",
        f"bibliography={tmp_path / 'bibliografia'}",
    )

    assert blocked.returncode == 3
    diagnostic = json.loads(blocked.stderr)
    assert diagnostic["status"] == "needs_reconciliation"
    assert diagnostic["changed_artifacts"] == [expected_id]
    state = json.loads(
        run_revision("resume", "--revision", str(revision)).stdout
    )["state"]
    assert state["manuscript"]["version"] == 1
    assert state["applications"] == []
    assert len(list((revision / "versions").glob("*"))) == 1


def test_falha_de_escrita_nao_corrompe_versao_e_fica_retomavel(tmp_path: Path) -> None:
    revision, manuscript, _, manuscript_bytes, _ = open_revision(tmp_path)
    _, authorization_id = prepare_authorization(tmp_path, revision, manuscript)
    comparisons = revision / "comparisons"
    comparisons.chmod(0o500)
    try:
        failed = run_revision(
            "apply",
            "--revision",
            str(revision),
            "--authorization",
            authorization_id,
            "--associated-root",
            f"bibliography={tmp_path / 'bibliografia'}",
        )
    finally:
        comparisons.chmod(0o700)

    assert failed.returncode == 4
    failure = json.loads(failed.stderr)
    assert failure["status"] == "failed"
    assert failure["completed"] == []
    assert failure["resumable"] is True
    state = json.loads(
        run_revision("resume", "--revision", str(revision)).stdout
    )["state"]
    assert state["manuscript"]["version"] == 1
    assert state["applications"][-1]["status"] == "failed"
    assert state["applications"][-1]["resumable"] is True
    assert len(list((revision / "versions").glob("*"))) == 1
    assert manuscript.read_bytes() == manuscript_bytes


def test_proposta_obsoleta_nao_pode_ser_reautorizada_sobre_versao_nova(
    tmp_path: Path,
) -> None:
    revision, manuscript, _, manuscript_bytes, _ = open_revision(tmp_path)
    proposal_id, authorization_id = prepare_authorization(
        tmp_path, revision, manuscript
    )
    first_apply = run_revision(
        "apply",
        "--revision",
        str(revision),
        "--authorization",
        authorization_id,
        "--associated-root",
        f"bibliography={tmp_path / 'bibliografia-primeira'}",
    )
    assert first_apply.returncode == 0, first_apply.stderr
    state = json.loads(
        run_revision("resume", "--revision", str(revision)).stdout
    )["state"]
    accepted_event = next(
        item["decision_event_id"]
        for item in state["decisions"]
        if item["finding_id"] == "achado-aceito"
    )
    stale_order = {
        "schema_version": 1,
        "review_id": state["review_id"],
        "proposal_id": proposal_id,
        "base_manuscript_version": state["manuscript"]["version"],
        "base_manuscript_sha256": state["manuscript"]["sha256"],
        "change_ids": ["mudanca-aceita"],
        "associated_write_ids": [],
        "source_decision_event_ids": [accepted_event],
    }
    order_file = tmp_path / "ordem-obsoleta.json"
    order_file.write_text(json.dumps(stale_order), encoding="utf-8")
    before = files_under(revision)

    blocked = run_revision(
        "authorize",
        "--revision",
        str(revision),
        "--order-file",
        str(order_file),
        "--text",
        "ORDEM SINTÉTICA inválida sobre proposta obsoleta.",
        "--synthetic",
    )

    assert blocked.returncode == 2
    assert "Proposta pertence a outra versão" in blocked.stderr
    assert files_under(revision) == before
    assert len(list((revision / "versions").glob("*.md"))) == 2
    assert manuscript.read_bytes() == manuscript_bytes


def test_destino_associado_nao_pode_colidir_com_artefato_interno(
    tmp_path: Path,
) -> None:
    revision, manuscript, evidence, manuscript_bytes, evidence_bytes = open_revision(
        tmp_path
    )
    accepted = decide(
        revision,
        "achado-aceito",
        "accept",
        "DECISÃO SINTÉTICA: aceito para testar colisão.",
    )
    assert accepted.returncode == 0, accepted.stderr
    decision_event = json.loads(accepted.stdout)["decision_event_id"]
    plan_file = make_plan(revision, manuscript, tmp_path / "proposta-colisao.json")
    plan = json.loads(plan_file.read_text(encoding="utf-8"))
    plan["associated_writes"][0]["relative_path"] = "versions/000002.md"
    plan_file.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    proposed = run_revision(
        "propose",
        "--revision",
        str(revision),
        "--proposal-file",
        str(plan_file),
    )
    assert proposed.returncode == 0, proposed.stderr
    proposal_id = json.loads(proposed.stdout)["proposal_id"]
    state = json.loads(
        run_revision("resume", "--revision", str(revision)).stdout
    )["state"]
    order = {
        "schema_version": 1,
        "review_id": state["review_id"],
        "proposal_id": proposal_id,
        "base_manuscript_version": state["manuscript"]["version"],
        "base_manuscript_sha256": state["manuscript"]["sha256"],
        "change_ids": ["mudanca-aceita"],
        "associated_write_ids": ["bibliografia-aceita"],
        "source_decision_event_ids": [decision_event],
    }
    order_file = tmp_path / "ordem-colisao.json"
    order_file.write_text(json.dumps(order), encoding="utf-8")
    authorized = run_revision(
        "authorize",
        "--revision",
        str(revision),
        "--order-file",
        str(order_file),
        "--text",
        "ORDEM SINTÉTICA: alcance colidente para regressão.",
        "--synthetic",
    )
    assert authorized.returncode == 0, authorized.stderr
    authorization_id = json.loads(authorized.stdout)["authorization_event_id"]
    before = files_under(revision)

    blocked = run_revision(
        "apply",
        "--revision",
        str(revision),
        "--authorization",
        authorization_id,
        "--associated-root",
        f"bibliography={revision}",
    )

    assert blocked.returncode == 2
    assert "artefato protegido" in blocked.stderr
    assert files_under(revision) == before
    assert not (revision / "versions" / "000002.md").exists()
    assert manuscript.read_bytes() == manuscript_bytes
    assert evidence.read_bytes() == evidence_bytes


def test_aliases_de_escopos_associados_nao_podem_apontar_ao_mesmo_destino(
    tmp_path: Path,
) -> None:
    revision, manuscript, _, manuscript_bytes, _ = open_revision(tmp_path)
    accepted_events: list[str] = []
    for finding_id in ("achado-aceito", "achado-rejeitado"):
        accepted = decide(
            revision,
            finding_id,
            "accept",
            f"DECISÃO SINTÉTICA: aceito {finding_id} para testar alias.",
        )
        assert accepted.returncode == 0, accepted.stderr
        accepted_events.append(json.loads(accepted.stdout)["decision_event_id"])
    plan_file = make_plan(revision, manuscript, tmp_path / "proposta-alias.json")
    plan = json.loads(plan_file.read_text(encoding="utf-8"))
    for write in plan["associated_writes"]:
        write["relative_path"] = "mesmo-destino.md"
    plan_file.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    proposed = run_revision(
        "propose",
        "--revision",
        str(revision),
        "--proposal-file",
        str(plan_file),
    )
    assert proposed.returncode == 0, proposed.stderr
    state = json.loads(
        run_revision("resume", "--revision", str(revision)).stdout
    )["state"]
    order = {
        "schema_version": 1,
        "review_id": state["review_id"],
        "proposal_id": json.loads(proposed.stdout)["proposal_id"],
        "base_manuscript_version": state["manuscript"]["version"],
        "base_manuscript_sha256": state["manuscript"]["sha256"],
        "change_ids": [],
        "associated_write_ids": ["bibliografia-aceita", "anexo-rejeitado"],
        "source_decision_event_ids": accepted_events,
    }
    order_file = tmp_path / "ordem-alias.json"
    order_file.write_text(json.dumps(order), encoding="utf-8")
    authorized = run_revision(
        "authorize",
        "--revision",
        str(revision),
        "--order-file",
        str(order_file),
        "--text",
        "ORDEM SINTÉTICA: dois escopos para o mesmo destino.",
        "--synthetic",
    )
    assert authorized.returncode == 0, authorized.stderr
    authorization_id = json.loads(authorized.stdout)["authorization_event_id"]
    shared_root = tmp_path / "destino-compartilhado"
    before = files_under(revision)

    blocked = run_revision(
        "apply",
        "--revision",
        str(revision),
        "--authorization",
        authorization_id,
        "--associated-root",
        f"bibliography={shared_root}",
        "--associated-root",
        f"attachment={shared_root}",
    )

    assert blocked.returncode == 2
    assert "mesmo destino" in blocked.stderr
    assert files_under(revision) == before
    assert not (shared_root / "mesmo-destino.md").exists()
    assert manuscript.read_bytes() == manuscript_bytes


def test_add_commands_expoe_integracao_sem_alterar_parser_central() -> None:
    from academic_research.revision import add_commands

    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)
    add_commands(subparsers)
    parsed = parser.parse_args(
        [
            "revision-open",
            "--roast-record",
            "/tmp/parecer-sintetico.json",
            "--destination",
            "/tmp/revisao-sintetica",
        ]
    )
    assert parsed.command == "revision-open"
    assert callable(parsed.handler)


def test_formatacao_mecanica_cria_saida_recibo_diff_e_preserva_original(
    tmp_path: Path,
) -> None:
    target = tmp_path / "texto-original.txt"
    output = tmp_path / "texto-formatado.txt"
    target.write_text("A conclusão não excede a fonte.  [12]\n", encoding="utf-8")
    target.chmod(0o640)
    plan = {
        "schema_version": 1,
        "operation": "mechanical_format",
        "target_sha256": digest(target),
        "formatted_text": "A conclusão não excede a fonte. [12]\n",
        "authorization": {
            "scope": "mechanical_format",
            "text": "Autorizo somente a normalização mecânica de espaços desta fixture.",
            "synthetic": True,
        },
    }
    plan_file = tmp_path / "plano-mecanico.json"
    plan_file.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    original = target.read_bytes()

    applied = run_revision(
        "mechanical-apply", "--target", str(target), "--plan-file", str(plan_file),
        "--output", str(output),
    )
    assert applied.returncode == 0, applied.stderr
    assert output.read_text(encoding="utf-8") == plan["formatted_text"]
    assert target.read_bytes() == original
    assert digest(target) == plan["target_sha256"]
    assert target.stat().st_mode & 0o777 == 0o640
    receipt = json.loads(applied.stdout)
    assert receipt["roast_required"] is False
    assert json.loads(Path(receipt["receipt_path"]).read_text(encoding="utf-8")) == receipt
    assert receipt["application_id"]
    assert receipt["authorization_text"] == plan["authorization"]["text"]
    assert receipt["before_sha256"] == digest(target)
    assert receipt["after_sha256"] == digest(output)
    assert "-A conclusão não excede a fonte.  [12]" in receipt["diff"]
    assert "+A conclusão não excede a fonte. [12]" in receipt["diff"]

    for destination in (target, output):
        refused = run_revision(
            "mechanical-apply", "--target", str(target), "--plan-file", str(plan_file),
            "--output", str(destination),
        )
        assert refused.returncode == 2
        assert "NOVO" in refused.stderr
        assert target.read_bytes() == original
        assert output.read_text(encoding="utf-8") == plan["formatted_text"]

    plan["target_sha256"] = digest(target)
    plan["formatted_text"] = "A conclusão excede a fonte. [12]\n"
    plan_file.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    before = target.read_bytes()
    refused = run_revision(
        "mechanical-apply", "--target", str(target), "--plan-file", str(plan_file),
        "--output", str(tmp_path / "recusado.txt"),
    )
    assert refused.returncode == 2
    assert "conteúdo não mecânico" in refused.stderr
    assert target.read_bytes() == before
    assert not (tmp_path / "recusado.txt").exists()


@pytest.mark.parametrize("case", ["markdown", "missing_output", "authorization", "hash", "receipt_exists"])
def test_formatacao_mecanica_rejeita_entrada_insegura_sem_escritas(tmp_path: Path, case: str) -> None:
    target = tmp_path / ("original.md" if case == "markdown" else "original.txt")
    target.write_bytes(b"# x  \nTexto.\n")
    output = tmp_path / "saida.txt"
    plan = {
        "schema_version": 1,
        "operation": "mechanical_format",
        "target_sha256": "0" * 64 if case == "hash" else digest(target),
        "formatted_text": "#\nx\nTexto.\n",
        "authorization": {"scope": "mechanical_format", "text": "" if case == "authorization" else "Autorizo esta formatação da fixture.", "synthetic": True},
    }
    plan_file = tmp_path / "plano.json"
    plan_file.write_text(json.dumps(plan), encoding="utf-8")
    if case == "receipt_exists":
        output.with_name(output.name + ".receipt.json").write_bytes(b"recibo anterior")
    before = files_under(tmp_path)
    args = ["mechanical-apply", "--target", str(target), "--plan-file", str(plan_file)]
    if case != "missing_output":
        args += ["--output", str(output)]
    result = run_revision(*args)
    assert result.returncode == (3 if case == "hash" else 2), result.stderr
    assert files_under(tmp_path) == before
