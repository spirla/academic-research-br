import argparse
import hashlib
import html
import json
import subprocess
import sys
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CORE_LENSES = (
    "question_conclusion_alignment",
    "method_inference",
    "sources_counterpoints",
    "contribution_dialogue",
    "structure_clarity",
    "attribution_transparency",
)


def synthetic_continuation() -> str:
    """Três páginas marcadas de continuação neutra, acima de 1000 palavras.

    Uma fonte full_text exige evidência observável de texto integral. A fonte
    sintética recebe esta continuação depois da linha fichada, sem alterar o
    localizador; abaixo desse mínimo o registro correto é abstract ou excerpt.
    """
    lines = []
    for page in (2, 3, 4):
        lines.append(f"<!-- page: {page} -->")
        lines.extend(
            f"Continuação sintética da página {page}, parágrafo {paragraph}, com texto neutro "
            "que compõe a extensão integral do caso."
            for paragraph in range(1, 26)
        )
    return "\n".join(lines) + "\n"


def run_module(module: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", module, *args],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def run_audit(*args: str) -> subprocess.CompletedProcess[str]:
    return run_module("academic_research.audit", *args)


def run_audit_with_file_limit(
    limit: int, *args: str
) -> subprocess.CompletedProcess[str]:
    launcher = (
        "import os,resource,signal,sys;"
        "resource.setrlimit(resource.RLIMIT_FSIZE,(int(sys.argv[1]),int(sys.argv[1])));"
        "signal.signal(signal.SIGXFSZ,signal.SIG_IGN);"
        "os.execv(sys.executable,[sys.executable,'-m','academic_research.audit',*sys.argv[2:]])"
    )
    return subprocess.run(
        [sys.executable, "-c", launcher, str(limit), *args],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def tracked_bytes(paths: list[Path]) -> dict[str, bytes]:
    return {str(path): path.read_bytes() for path in paths}


def create_scope_and_contrary_note(tmp_path: Path) -> tuple[Path, Path]:
    workspace = tmp_path / "workspace"
    opened = run_module(
        "academic_research",
        "open",
        "--workspace",
        str(workspace),
        "--idea",
        "IDEIA SINTÉTICA: examinar limites de uma ferramenta de revisão.",
        "--mode",
        "gerenciada",
    )
    assert opened.returncode == 0, opened.stderr
    study_id = json.loads(opened.stdout)["study_id"]
    scope = workspace / "estudos" / study_id / "registro.json"
    source_file = tmp_path / "evidencia-contraria-sintetica.txt"
    source_file.write_text(
        "O caso sintético preservou erros em parte das revisões observadas.\n"
        + synthetic_continuation(),
        encoding="utf-8",
    )
    added = run_module(
        "academic_research.sources",
        "source-add",
        "--workspace",
        str(workspace),
        "--study",
        study_id,
        "--file",
        str(source_file),
        "--work-id",
        "evidencia-contraria-sintetica",
        "--title",
        "Evidência contrária sintética",
        "--language",
        "pt",
        "--access",
        "full_text",
    )
    assert added.returncode == 0, added.stderr
    source = json.loads(added.stdout)["source"]
    note_payload = {
        "source_id": source["source_id"],
        "source_sha256": source["content_sha256"],
        "claim": "A ferramenta melhora todas as revisões.",
        "support": "contrary",
        "passage": {
            "text": "O caso sintético preservou erros em parte das revisões observadas.",
            "start_line": 1,
            "end_line": 1,
        },
        "source_position": "A fonte sintética relata contraexemplos.",
        "interpretation": "A passagem contraria a formulação universal.",
        "hypothesis": None,
        "assessment": {
            "relevance": {"status": "examined", "text": "Trata da afirmação."},
            "method": {"status": "examined", "text": "Relato observacional."},
            "limitations": {"status": "examined", "text": "Caso sintético."},
            "quality_status": "assessed",
        },
    }
    note_input = tmp_path / "fichamento-input.json"
    note_input.write_text(json.dumps(note_payload, ensure_ascii=False), encoding="utf-8")
    noted = run_module(
        "academic_research.sources",
        "source-note",
        "--workspace",
        str(workspace),
        "--study",
        study_id,
        "--note-file",
        str(note_input),
    )
    assert noted.returncode == 0, noted.stderr
    note = json.loads(noted.stdout)["note"]
    note_path = workspace / "estudos" / study_id / "fichamentos" / f"{note['note_id']}.json"
    return scope, note_path


def create_applied_revision(tmp_path: Path) -> tuple[Path, Path, Path]:
    manuscript = tmp_path / "manuscrito-roast-v1.md"
    old_conclusion = "Conclusão: A ferramenta melhora todas as revisões."
    manuscript.write_text(
        "# Artigo sintético\n\n"
        "Pergunta: Em quais condições a ferramenta auxilia a revisão?\n\n"
        "Resumo: O caso sintético examina condições delimitadas.\n\n"
        "Argumento: A utilidade depende do contexto e da conferência.\n\n"
        f"{old_conclusion}\n\n"
        "Referências: Fonte inicial sintética.\n",
        encoding="utf-8",
    )
    evidence = tmp_path / "evidencia-roast-v1.txt"
    evidence.write_text("Material inicial sintético e limitado.\n", encoding="utf-8")
    roast_packet = tmp_path / "roast-packet.json"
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
        str(roast_packet),
    )
    assert prepared.returncode == 0, prepared.stderr
    packet = json.loads(prepared.stdout)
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
            "text": "A melhor defesa restringe a conclusão às condições examinadas.",
            "artifact_refs": ["manuscript", "evidence"],
        },
        "lenses": [
            {
                "id": lens,
                "status": "applied",
                "justification": "Lente aplicada no cenário sintético.",
            }
            for lens in CORE_LENSES
        ],
        "findings": [
            {
                "finding_id": "conclusao-ampla",
                "classification": "demonstrated_failure",
                "location": {
                    "artifact_id": "manuscript",
                    "locator": "Conclusão",
                    "excerpt": old_conclusion,
                },
                "basis": {
                    "text": "A conclusão excede o material sintético inicial.",
                    "artifact_refs": ["manuscript", "evidence"],
                },
                "consequence": "O alcance universal não está sustentado.",
                "best_response": {
                    "text": "Delimitar a conclusão.",
                    "artifact_refs": ["manuscript"],
                },
                "status": "sustained",
                "final_classification": None,
            }
        ],
        "outcome": "issues_for_researcher",
        "limitations": ["Cenário inteiramente sintético."],
    }
    report_file = tmp_path / "roast-report.json"
    report_file.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
    recorded = run_module(
        "academic_research.roast",
        "record",
        "--packet-file",
        str(roast_packet),
        "--report-file",
        str(report_file),
        "--destination",
        str(tmp_path / "roast"),
    )
    assert recorded.returncode == 0, recorded.stderr
    roast_record = Path(json.loads(recorded.stdout)["record_path"])
    revision = tmp_path / "revision"
    opened_revision = run_module(
        "academic_research.revision",
        "open",
        "--roast-record",
        str(roast_record),
        "--destination",
        str(revision),
    )
    assert opened_revision.returncode == 0, opened_revision.stderr
    decision = run_module(
        "academic_research.revision",
        "decide",
        "--revision",
        str(revision),
        "--finding-id",
        "conclusao-ampla",
        "--state",
        "accept",
        "--text",
        "DECISÃO SINTÉTICA: aceito delimitar a conclusão.",
        "--synthetic",
    )
    assert decision.returncode == 0, decision.stderr
    decision_id = json.loads(decision.stdout)["decision_event_id"]
    state = json.loads(
        run_module(
            "academic_research.revision", "resume", "--revision", str(revision)
        ).stdout
    )["state"]
    base = manuscript.read_bytes()
    literal = old_conclusion.encode("utf-8")
    proposal_file = tmp_path / "proposal.json"
    proposal_file.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "review_id": state["review_id"],
                "base_manuscript_version": 1,
                "base_manuscript_sha256": state["manuscript"]["sha256"],
                "synthetic": True,
                "summary": "Delimitação sintética da conclusão.",
                "changes": [
                    {
                        "change_id": "delimitar-conclusao",
                        "finding_id": "conclusao-ampla",
                        "start_byte": base.index(literal),
                        "end_byte": base.index(literal) + len(literal),
                        "replacement": (
                            "Conclusão: A ferramenta pode auxiliar em condições "
                            "delimitadas e com conferência."
                        ),
                    }
                ],
                "associated_writes": [],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    proposed = run_module(
        "academic_research.revision",
        "propose",
        "--revision",
        str(revision),
        "--proposal-file",
        str(proposal_file),
    )
    assert proposed.returncode == 0, proposed.stderr
    proposal_id = json.loads(proposed.stdout)["proposal_id"]
    order_file = tmp_path / "order.json"
    order_file.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "review_id": state["review_id"],
                "proposal_id": proposal_id,
                "base_manuscript_version": 1,
                "base_manuscript_sha256": state["manuscript"]["sha256"],
                "change_ids": ["delimitar-conclusao"],
                "associated_write_ids": [],
                "source_decision_event_ids": [decision_id],
            }
        ),
        encoding="utf-8",
    )
    authorized = run_module(
        "academic_research.revision",
        "authorize",
        "--revision",
        str(revision),
        "--order-file",
        str(order_file),
        "--text",
        "ORDEM SINTÉTICA: aplique somente a delimitação da conclusão.",
        "--synthetic",
    )
    assert authorized.returncode == 0, authorized.stderr
    applied = run_module(
        "academic_research.revision",
        "apply",
        "--revision",
        str(revision),
        "--authorization",
        json.loads(authorized.stdout)["authorization_event_id"],
    )
    assert applied.returncode == 0, applied.stderr
    return revision, manuscript, Path(json.loads(applied.stdout)["manuscript_path"])


def create_audit_packet(tmp_path: Path) -> dict[str, Any]:
    revision, original, version = create_applied_revision(tmp_path)
    scope, contrary_note = create_scope_and_contrary_note(tmp_path)
    delivered = tmp_path / "entrega-final.md"
    delivered.write_bytes(version.read_bytes())
    argument = tmp_path / "argumento-sintetico.json"
    argument.write_text(
        json.dumps({"schema_version": 1, "status": "synthetic_argument"}),
        encoding="utf-8",
    )
    references = tmp_path / "referencias-sinteticas.md"
    references.write_text("Fonte inicial sintética.\n", encoding="utf-8")
    converted = tmp_path / "entrega-final.html"
    converter = tmp_path / "conversor-local-sintetico.py"
    converter.write_text(
        "import html, pathlib, sys\n"
        "source = pathlib.Path(sys.argv[1]).read_text(encoding='utf-8')\n"
        "pathlib.Path(sys.argv[2]).write_text('<!doctype html><html><head>' "
        "+ '<style>conteudo-nao-visivel</style><script>outro-nao-visivel</script>' "
        "+ '</head><body><pre>' + html.escape(source) + '</pre></body></html>', "
        "encoding='utf-8')\n",
        encoding="utf-8",
    )
    converted_result = subprocess.run(
        [sys.executable, str(converter), str(delivered), str(converted)],
        text=True,
        capture_output=True,
        check=False,
    )
    assert converted_result.returncode == 0, converted_result.stderr
    assert html.escape("Conclusão: A ferramenta pode auxiliar") in converted.read_text(
        encoding="utf-8"
    )
    unsupported = tmp_path / "entrega-final.pdf"
    unsupported.write_text(
        "%PDF-1.4\n% fixture sintética sem conversor PDF\n", encoding="utf-8"
    )
    packet_file = tmp_path / "audit-packet.json"
    revision_state = json.loads((revision / "state.json").read_text(encoding="utf-8"))
    prior_inputs = [
        Path(item["path"])
        for item in revision_state["source"]["artifacts"].values()
    ]
    inputs = [
        original,
        version,
        scope,
        contrary_note,
        delivered,
        argument,
        references,
        converted,
        unsupported,
        *prior_inputs,
        *(path for path in revision.rglob("*") if path.is_file()),
        *(path for path in (tmp_path / "workspace").rglob("*") if path.is_file()),
    ]
    inputs = list(dict.fromkeys(inputs))
    before = tracked_bytes(inputs)
    prepared = run_audit(
        "prepare",
        "--revision",
        str(revision),
        "--delivery",
        str(delivered),
        "--scope-record",
        str(scope),
        "--source-note",
        str(contrary_note),
        "--material",
        f"argument={argument}",
        "--material",
        f"references={references}",
        "--format",
        f"html={converted}",
        "--format",
        f"pdf={unsupported}",
        "--packet-file",
        str(packet_file),
    )
    assert prepared.returncode == 0, prepared.stderr
    assert tracked_bytes(inputs) == before
    packet = json.loads(prepared.stdout)
    packet["_packet_file"] = str(packet_file)
    packet["_input_paths"] = [str(path) for path in inputs]
    packet["_input_bytes"] = before
    return packet


def assessment_for(packet: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "audit_id": packet["audit_id"],
        "synthetic": True,
        "consistency": [
            {
                "check_id": check_id,
                "status": status,
                "basis": basis,
                "artifact_refs": refs,
            }
            for check_id, status, basis, refs in (
                (
                    "question_summary",
                    "consistent",
                    "Pergunta e resumo mantêm o recorte sintético.",
                    ["delivery", "scope"],
                ),
                (
                    "summary_argument",
                    "consistent",
                    "Resumo e argumento permanecem delimitados.",
                    ["delivery", "material:argument"],
                ),
                (
                    "argument_conclusion",
                    "concern",
                    "A nova evidência exige conferir novamente a conclusão.",
                    ["delivery", packet["source_notes"][0]["artifact_id"]],
                ),
                (
                    "references_claims",
                    "concern",
                    "A evidência contrária ainda não aparece nas referências.",
                    ["material:references", packet["source_notes"][0]["artifact_id"]],
                ),
                (
                    "associated_materials",
                    "consistent",
                    "Os materiais sintéticos estão identificados por hash.",
                    ["delivery", "format:html"],
                ),
            )
        ],
        "changes": [
            {
                "change_id": "conclusao-v2",
                "kind": "substantive",
                "domain": "conclusion",
                "description": "A conclusão foi delimitada depois do roast.",
                "artifact_refs": ["delivery", "prior-review:manuscript"],
            },
            {
                "change_id": "evidencia-contraria-nova",
                "kind": "new_evidence",
                "domain": "central_evidence",
                "description": "Foi acrescentado fichamento contrário após o roast.",
                "artifact_refs": [packet["source_notes"][0]["artifact_id"]],
            },
        ],
        "reopenings": [
            {
                "reopening_id": "reabrir-alinhamento",
                "change_ids": ["conclusao-v2"],
                "target_type": "lens",
                "target_id": "question_conclusion_alignment",
                "basis": "A conclusão entregue difere da versão examinada no roast.",
            },
            {
                "reopening_id": "reabrir-contrapontos",
                "change_ids": ["evidencia-contraria-nova"],
                "target_type": "lens",
                "target_id": "sources_counterpoints",
                "basis": "A nova passagem contrária afeta o exame das fontes.",
            },
            {
                "reopening_id": "reabrir-entrega-argumento",
                "change_ids": ["evidencia-contraria-nova"],
                "target_type": "delivery",
                "target_id": "argument",
                "basis": "O argumento depende da evidência acrescentada.",
            },
            {
                "reopening_id": "nova-lente-contextual",
                "change_ids": ["evidencia-contraria-nova"],
                "target_type": "lens",
                "target_id": "contextual_validity",
                "basis": "A evidência nova torna pertinente uma lente contextual adicional.",
            },
        ],
        "editorial_requirements": [
            {
                "requirement_id": "politica-ia-destino",
                "status": "pending",
                "description": "Política de declaração de IA do destino ainda não conferida.",
                "source": None,
                "checked_at": None,
                "scope": None,
            }
        ],
        "ai_use_declaration": {
            "status": "draft",
            "text": "Rascunho sintético baseado apenas nas operações registradas.",
            "operation_refs": [item["operation_id"] for item in packet["operations"]],
        },
        "limitations": [
            "A política editorial não foi consultada neste cenário sem pesquisa externa."
        ],
    }


def test_audita_versao_entregue_formato_e_reabertura_seletiva_sem_mudar_entradas(
    tmp_path: Path,
) -> None:
    packet = create_audit_packet(tmp_path)
    assessment = assessment_for(packet)
    assessment_file = tmp_path / "assessment.json"
    assessment_file.write_text(
        json.dumps(assessment, ensure_ascii=False), encoding="utf-8"
    )
    inputs = [Path(value) for value in packet.pop("_input_paths")]
    expected = packet.pop("_input_bytes")
    packet_file = Path(packet.pop("_packet_file"))

    recorded = run_audit(
        "record",
        "--packet-file",
        str(packet_file),
        "--assessment-file",
        str(assessment_file),
        "--destination",
        str(tmp_path / "audit"),
    )

    assert recorded.returncode == 0, recorded.stderr
    output = json.loads(recorded.stdout)
    record = json.loads(Path(output["record_path"]).read_text(encoding="utf-8"))
    assert record["delivery"]["sha256"] == packet["delivery"]["sha256"]
    assert record["delivery"]["revision_version"] == 2
    formats = {item["format_id"]: item for item in record["formats"]}
    assert formats["html"]["inspection"]["status"] == "inspected"
    assert formats["html"]["inspection"]["inspected_artifact_id"] == "format:html"
    assert formats["html"]["inspection"]["limitation"] == "not_visual_rendering"
    assert formats["html"]["inspection"]["visible_text_sha256"] == hashlib.sha256(
        Path(packet["delivery"]["path"]).read_text(encoding="utf-8").encode("utf-8")
    ).hexdigest()
    assert formats["pdf"]["inspection"] == {
        "status": "not_inspected",
        "reason": "unsupported_format",
        "inspector": None,
        "inspected_artifact_id": None,
    }
    reopened = {(item["target_type"], item["target_id"]) for item in record["reopenings"]}
    assert reopened == {
        ("lens", "question_conclusion_alignment"),
        ("lens", "sources_counterpoints"),
        ("lens", "contextual_validity"),
        ("delivery", "argument"),
    }
    assert ("lens", "structure_clarity") not in reopened
    assert next(
        item for item in record["reopenings"] if item["target_id"] == "contextual_validity"
    )["lens_history"] == "new_for_current_change"
    assert record["prior_review"]["status"] == "historical_only"
    assert record["status"] == {
        "technical": "completed",
        "knowledge": "pending",
    }
    assert record["editorial_requirements"][0]["status"] == "pending"
    assert record["ai_use_declaration"]["operation_refs"] == [
        item["operation_id"] for item in packet["operations"]
    ]
    assert tracked_bytes(inputs) == expected

    resumed = run_audit("resume", "--record", output["record_path"])
    assert resumed.returncode == 0, resumed.stderr
    assert json.loads(resumed.stdout)["status"]["knowledge"] == "pending"


def test_mudanca_substantiva_sem_reabertura_e_referencia_de_operacao_inventada_falham(
    tmp_path: Path,
) -> None:
    packet = create_audit_packet(tmp_path)
    assessment = assessment_for(packet)
    assessment["reopenings"] = [
        item
        for item in assessment["reopenings"]
        if "conclusao-v2" not in item["change_ids"]
    ]
    next(
        item
        for item in assessment["reopenings"]
        if item["target_type"] == "delivery"
    )["change_ids"].append("conclusao-v2")
    assessment_file = tmp_path / "assessment-invalida.json"
    assessment_file.write_text(
        json.dumps(assessment, ensure_ascii=False), encoding="utf-8"
    )

    rejected = run_audit(
        "record",
        "--packet-file",
        packet["_packet_file"],
        "--assessment-file",
        str(assessment_file),
        "--destination",
        str(tmp_path / "audit-invalida"),
    )

    assert rejected.returncode == 2
    assert "lente fundamentada" in rejected.stderr
    assert not (tmp_path / "audit-invalida").exists()

    assessment = assessment_for(packet)
    assessment["ai_use_declaration"]["operation_refs"].append("operacao-inventada")
    operation_file = tmp_path / "assessment-operacao-invalida.json"
    operation_file.write_text(
        json.dumps(assessment, ensure_ascii=False), encoding="utf-8"
    )
    rejected_operation = run_audit(
        "record",
        "--packet-file",
        packet["_packet_file"],
        "--assessment-file",
        str(operation_file),
        "--destination",
        str(tmp_path / "audit-operacao-invalida"),
    )
    assert rejected_operation.returncode == 2
    assert "operação não registrada" in rejected_operation.stderr
    assert not (tmp_path / "audit-operacao-invalida").exists()


def test_artefato_mudado_depois_do_pacote_exige_reconciliacao(tmp_path: Path) -> None:
    packet = create_audit_packet(tmp_path)
    assessment_file = tmp_path / "assessment-stale.json"
    assessment_file.write_text(
        json.dumps(assessment_for(packet), ensure_ascii=False), encoding="utf-8"
    )
    delivery = Path(packet["delivery"]["path"])
    delivery.write_bytes(delivery.read_bytes() + b"\nMUDANCA POSTERIOR SINTETICA.\n")

    blocked = run_audit(
        "record",
        "--packet-file",
        packet["_packet_file"],
        "--assessment-file",
        str(assessment_file),
        "--destination",
        str(tmp_path / "audit-stale"),
    )

    assert blocked.returncode == 3
    diagnostic = json.loads(blocked.stderr)
    assert diagnostic["status"] == "needs_reconciliation"
    assert diagnostic["changed_artifacts"] == ["delivery"]
    assert not (tmp_path / "audit-stale").exists()


def test_falha_real_de_escrita_nao_deixa_pacote_ou_relatorio_parcial_e_permite_retry(
    tmp_path: Path,
) -> None:
    packet = create_audit_packet(tmp_path)
    retry_packet = tmp_path / "audit-packet-retry.json"
    prepare_args = [
        "prepare",
        "--revision",
        packet["revision"]["path"],
        "--delivery",
        packet["delivery"]["path"],
    ]
    if packet["scope"] is not None:
        prepare_args.extend(["--scope-record", packet["scope"]["path"]])
    for note in packet["source_notes"]:
        prepare_args.extend(["--source-note", note["path"]])
    for material in packet["materials"]:
        prepare_args.extend(
            ["--material", f"{material['role']}={material['path']}"]
        )
    for delivered_format in packet["formats"]:
        prepare_args.extend(
            [
                "--format",
                f"{delivered_format['format_id']}={delivered_format['path']}",
            ]
        )
    prepare_args.extend(["--packet-file", str(retry_packet)])

    limited_packet = run_audit_with_file_limit(256, *prepare_args)

    assert limited_packet.returncode == 2
    assert not retry_packet.exists()
    assert not list(tmp_path.glob(f".{retry_packet.name}.*.tmp"))
    retried_packet = run_audit(*prepare_args)
    assert retried_packet.returncode == 0, retried_packet.stderr
    retry_payload = json.loads(retried_packet.stdout)

    assessment_file = tmp_path / "assessment-retry.json"
    assessment_file.write_text(
        json.dumps(assessment_for(retry_payload), ensure_ascii=False), encoding="utf-8"
    )
    destination = tmp_path / "audit-retry"
    record_args = (
        "record",
        "--packet-file",
        str(retry_packet),
        "--assessment-file",
        str(assessment_file),
        "--destination",
        str(destination),
    )
    limited_record = run_audit_with_file_limit(256, *record_args)

    assert limited_record.returncode == 2
    assert not destination.exists()
    assert not list(tmp_path.glob(f".{destination.name}-*.tmp"))
    retried_record = run_audit(*record_args)
    assert retried_record.returncode == 0, retried_record.stderr
    assert Path(json.loads(retried_record.stdout)["record_path"]).is_file()


def test_add_commands_expoe_integracao_sem_alterar_parser_central() -> None:
    from academic_research.audit import add_commands

    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)
    add_commands(subparsers)
    parsed = parser.parse_args(
        [
            "audit-prepare",
            "--revision",
            "/tmp/revisao-sintetica",
            "--delivery",
            "/tmp/entrega-sintetica.md",
            "--packet-file",
            "/tmp/auditoria-sintetica.json",
        ]
    )
    assert parsed.command == "audit-prepare"
    assert callable(parsed.handler)


def test_declaracao_de_ia_pendente_mantem_conhecimento_pendente() -> None:
    from academic_research.audit import knowledge_status

    packet: dict[str, Any] = {
        "formats": [
            {"inspection": {"status": "inspected"}},
        ]
    }
    assessment: dict[str, Any] = {
        "reopenings": [],
        "consistency": [{"status": "consistent"}],
        "editorial_requirements": [{"status": "verified"}],
        "ai_use_declaration": {"status": "pending"},
    }

    assert knowledge_status(packet, assessment) == "pending"
