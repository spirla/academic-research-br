from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DECISION_TEXT = (
    "DECISÃO SINTÉTICA: condução por Claude Opus 5 com esforço xhigh; revisão "
    "independente e somente leitura por GPT 6 Astra com esforço xhigh."
)
CORE_LENSES = (
    "question_conclusion_alignment",
    "method_inference",
    "sources_counterpoints",
    "contribution_dialogue",
    "structure_clarity",
    "attribution_transparency",
)


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "academic_research", *args],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def open_study(workspace: Path) -> tuple[str, Path]:
    opened = run(
        "open",
        "--workspace",
        str(workspace),
        "--idea",
        "IDEIA SINTÉTICA: política de modelos declarada por estudo.",
        "--mode",
        "gerenciada",
    )
    assert opened.returncode == 0, opened.stderr
    study_id = json.loads(opened.stdout)["study_id"]
    return study_id, workspace / "estudos" / study_id / "registro.json"


def declare(
    workspace: Path,
    study_id: str,
    *,
    conductor: tuple[str, str] = ("claude-opus-5", "xhigh"),
    reviewer: tuple[str, str] = ("gpt-6-astra", "xhigh"),
    text: str = DECISION_TEXT,
) -> subprocess.CompletedProcess[str]:
    return run(
        "model-policy",
        "--workspace",
        str(workspace),
        "--study",
        study_id,
        "--text",
        text,
        "--conductor-model",
        conductor[0],
        "--conductor-effort",
        conductor[1],
        "--reviewer-model",
        reviewer[0],
        "--reviewer-effort",
        reviewer[1],
    )


def receipt(path: Path) -> Path:
    path.write_text('{"synthetic": true}\n', encoding="utf-8")
    return path


def conductor_actor(
    tmp_path: Path, model: str, effort: str, *, session: str = "conducao-sintetica"
) -> dict[str, Any]:
    return {
        "model": model,
        "effort": effort,
        "session_id": session,
        "read_only": False,
        "transport_status": "observed",
        "evidence_path": str(receipt(tmp_path / f"recibo-{session}.json")),
    }


def independent(
    tmp_path: Path,
    model: str,
    effort: str,
    *,
    session: str = "revisao-sintetica",
    read_only: bool = True,
    transport: str = "observed",
    with_receipt: bool = True,
) -> dict[str, Any]:
    evidence = receipt(tmp_path / f"recibo-{session}-{transport}.json")
    return {
        "participant_id": "revisor-independente",
        "label": "Revisor independente sintético",
        "role": "challenger",
        "context_kind": "independent_context",
        "model": model,
        "effort": effort,
        "session_id": session if transport == "observed" else None,
        "read_only": read_only,
        "transport_status": transport,
        "evidence_path": str(evidence) if with_receipt else None,
    }


def execution_file(
    tmp_path: Path,
    name: str,
    conductor: dict[str, Any],
    participants: list[dict[str, Any]],
) -> Path:
    path = tmp_path / f"execucao-{name}.json"
    payload = {
        "schema_version": 1,
        "synthetic": True,
        "conductor": conductor,
        "participants": participants,
    }
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def open_discussion(
    tmp_path: Path, record: Path, execution: Path, name: str
) -> tuple[subprocess.CompletedProcess[str], Path]:
    destination = tmp_path / f"discussao-{name}"
    result = run(
        "discussion-open",
        "--study-record",
        str(record),
        "--kind",
        "debate",
        "--evidence-scope",
        "idea_only",
        "--object",
        "QUESTÃO SINTÉTICA: a política declarada no estudo é seguida?",
        "--execution-file",
        str(execution),
        "--destination",
        str(destination),
    )
    return result, destination


def test_decisao_do_pesquisador_registra_politica_no_estudo(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    study_id, record_path = open_study(workspace)
    scope = record_path.parent / "escopo.md"
    default_scope = scope.read_text(encoding="utf-8")
    assert "## Política de modelos" in default_scope
    assert "Condução: `modelo do host (gpt-6-astra no Codex, claude-opus-5-5 no Claude Code)/high`" in default_scope
    assert "somente leitura: `modelo do host (gpt-6-astra no Codex, claude-opus-5-5 no Claude Code)/high`" in default_scope
    assert "gpt-5.6-sol" not in default_scope
    assert "padrão do plugin; nenhuma decisão registrada" in default_scope

    declared = declare(workspace, study_id)

    assert declared.returncode == 0, declared.stderr
    decision = json.loads(record_path.read_text(encoding="utf-8"))["events"][-1]
    assert decision["kind"] == "model_policy_decision"
    assert decision["actor"] == "pesquisador"
    assert decision["origin"] == "observed"
    assert decision["text"] == DECISION_TEXT
    assert decision["policy"] == {
        "conductor": {"model": "claude-opus-5", "effort": "xhigh"},
        "reviewer": {"model": "gpt-6-astra", "effort": "xhigh"},
    }
    assert json.loads(declared.stdout)["model_policy"] == {
        **decision["policy"],
        "source": {
            "kind": "researcher_decision",
            "event_id": decision["id"],
            "observed_at": decision["observed_at"],
        },
    }
    declared_scope = scope.read_text(encoding="utf-8")
    assert "`claude-opus-5/xhigh`" in declared_scope
    assert "`gpt-6-astra/xhigh`" in declared_scope
    assert f"decisão do pesquisador `{decision['id']}`" in declared_scope
    assert f"> {DECISION_TEXT}" in declared_scope


def test_politica_invalida_nao_altera_o_estudo(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    study_id, record_path = open_study(workspace)
    before = record_path.read_bytes()

    malformed = declare(workspace, study_id, reviewer=("gpt-6-astra", "X HIGH"))
    blank = declare(workspace, study_id, text="   ")

    assert malformed.returncode == 2
    assert "reviewer.effort" in malformed.stderr
    assert blank.returncode == 2
    assert record_path.read_bytes() == before


def test_perfil_academico_opt_in_usa_modelo_do_host_em_high_e_low(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "workspace"
    study_id, record_path = open_study(workspace)

    default = json.loads(run("resume", "--workspace", str(workspace), "--study", study_id).stdout)
    assert default["model_policy"] == {
        "conductor": {"model": "modelo-do-host", "effort": "high"},
        "reviewer": {"model": "modelo-do-host", "effort": "high"},
        "source": {"kind": "plugin_default"},
    }

    retired = run(
        "model-policy",
        "--workspace",
        str(workspace),
        "--study",
        study_id,
        "--text",
        "Tentativa sintética de ativar o perfil retirado.",
        "--profile",
        "academico-intelectual-v1",
    )
    assert retired.returncode == 2
    before = record_path.read_bytes()

    activated = run(
        "model-policy",
        "--workspace",
        str(workspace),
        "--study",
        study_id,
        "--text",
        "Aprovo expressamente o perfil acadêmico intelectual.",
        "--profile",
        "academico-intelectual-v2",
        "--approve-mechanical-class",
        "normalizacao-bibliografica",
    )

    assert activated.returncode == 0, activated.stderr
    assert record_path.read_bytes() != before
    policy = json.loads(activated.stdout)["model_policy"]
    host = {"model": "modelo-do-host", "effort": "high"}
    assert policy["profile_id"] == "academico-intelectual-v2"
    assert policy["host_models"] == {"codex": "gpt-6-astra", "claude-code": "claude-opus-5-5"}
    assert policy["conductor"] == host
    assert policy["reviewer"] == host
    assert policy["roles"] == {
        "main": host,
        "review": host,
        "worker": host,
        "mechanical": {"model": "modelo-do-host", "effort": "low"},
        "escalation": host,
    }
    efforts = {item["effort"] for item in policy["matrix"]}
    assert efforts == {"high", "low"}
    assert policy["approved_mechanical_classes"] == ["normalizacao-bibliografica"]
    event = json.loads(record_path.read_text(encoding="utf-8"))["events"][-1]
    assert event["profile_id"] == "academico-intelectual-v2"
    assert "policy" not in event


def test_perfil_retirado_continua_legivel_mas_nao_abre_operacao_nova(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "workspace"
    study_id, record_path = open_study(workspace)
    record = json.loads(record_path.read_text(encoding="utf-8"))
    record["events"].append(
        {
            "id": "evt-perfil-v1-sintetico",
            "kind": "model_policy_decision",
            "actor": "pesquisador",
            "origin": "observed",
            "text": "DECISÃO SINTÉTICA ANTERIOR: perfil v1.",
            "observed_at": "2026-09-21T12:00:00+00:00",
            "profile_id": "academico-intelectual-v1",
            "approved_mechanical_classes": [],
        }
    )
    record["version"] += 1
    serialized = json.dumps(record, ensure_ascii=False, indent=2) + "\n"
    record_path.write_text(serialized, encoding="utf-8")
    (record_path.parent / "versoes" / f"{record['version']:06d}.json").write_text(
        serialized, encoding="utf-8"
    )

    resumed = run("resume", "--workspace", str(workspace), "--study", study_id)
    assert resumed.returncode == 0, resumed.stderr
    assert json.loads(resumed.stdout)["model_policy"]["roles"]["mechanical"] == {
        "model": "gpt-5.6-luna",
        "effort": "xhigh",
    }

    manuscript = manuscript_file(tmp_path)
    blocked = run(
        "roast-prepare",
        "--manuscript",
        str(manuscript),
        "--manuscript-version",
        "v1-sintetica",
        "--packet-file",
        str(tmp_path / "pacote-v1.json"),
        "--study-record",
        str(record_path),
    )
    assert blocked.returncode == 2
    assert "academico-intelectual-v2" in blocked.stderr
    assert not (tmp_path / "pacote-v1.json").exists()

    ledger = run(
        "orchestration-start",
        "--workspace",
        str(workspace),
        "--study",
        study_id,
        "--request-id",
        "pedido-v1",
        "--capability",
        "partial",
        "--mode",
        "supervised",
    )
    assert ledger.returncode == 2
    assert "retirado" in ledger.stderr


def test_perfil_e_campos_legados_sao_mutuamente_exclusivos(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    study_id, record_path = open_study(workspace)
    before = record_path.read_bytes()

    result = run(
        "model-policy",
        "--workspace",
        str(workspace),
        "--study",
        study_id,
        "--text",
        "Decisão inválida por misturar contratos.",
        "--profile",
        "academico-intelectual-v2",
        "--conductor-model",
        "gpt-6-astra",
    )

    assert result.returncode == 2
    assert record_path.read_bytes() == before


def test_discussao_segue_politica_declarada_sem_substituto_silencioso(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "workspace"
    study_id, record_path = open_study(workspace)
    assert declare(workspace, study_id).returncode == 0

    accepted_execution = execution_file(
        tmp_path,
        "aceita",
        conductor_actor(tmp_path, "claude-opus-5", "xhigh"),
        [independent(tmp_path, "gpt-6-astra", "xhigh")],
    )
    accepted, session = open_discussion(
        tmp_path, record_path, accepted_execution, "aceita"
    )
    assert accepted.returncode == 0, accepted.stderr
    state = json.loads(run("discussion-resume", "--session", str(session)).stdout)[
        "state"
    ]
    assert state["model_policy"]["conductor"] == {
        "model": "claude-opus-5",
        "effort": "xhigh",
    }
    assert state["model_policy"]["reviewer"] == {
        "model": "gpt-6-astra",
        "effort": "xhigh",
    }
    assert state["model_policy"]["source"]["kind"] == "researcher_decision"
    assert state["execution"]["participants"][0]["evidence"]["sha256"]

    opus = conductor_actor(tmp_path, "claude-opus-5", "xhigh")
    rejections = {
        "padrao-anterior": (
            conductor_actor(tmp_path, "gpt-5.6-sol", "high"),
            [independent(tmp_path, "gpt-6-astra", "xhigh")],
            "claude-opus-5/xhigh",
        ),
        "esforco-divergente": (
            opus,
            [independent(tmp_path, "gpt-6-astra", "high")],
            "gpt-6-astra/xhigh",
        ),
        "escrita": (
            opus,
            [independent(tmp_path, "gpt-6-astra", "xhigh", read_only=False)],
            "somente leitura",
        ),
        "sessao-repetida": (
            conductor_actor(tmp_path, "claude-opus-5", "xhigh", session="sessao-unica"),
            [independent(tmp_path, "gpt-6-astra", "xhigh", session="sessao-unica")],
            "repetir session_id",
        ),
        "sem-recibo": (
            opus,
            [independent(tmp_path, "gpt-6-astra", "xhigh", with_receipt=False)],
            "exige evidência",
        ),
        "substituto-indisponivel": (
            opus,
            [
                independent(
                    tmp_path, "claude-opus-5", "xhigh", transport="unavailable"
                )
            ],
            "gpt-6-astra/xhigh",
        ),
        "papel-simulado-com-modelo": (
            opus,
            [
                {
                    "participant_id": "papel-simulado",
                    "label": "Papel simulado",
                    "role": "questioner",
                    "context_kind": "simulated_role",
                    "model": "gpt-6-astra",
                    "effort": "xhigh",
                    "session_id": None,
                    "read_only": True,
                    "transport_status": "simulated",
                    "evidence_path": None,
                }
            ],
            "Papel simulado não pode alegar modelo",
        ),
    }
    for name, (conductor, participants, message) in rejections.items():
        execution = execution_file(tmp_path, name, conductor, participants)
        result, destination = open_discussion(tmp_path, record_path, execution, name)
        assert result.returncode == 2, name
        assert message in result.stderr, (name, result.stderr)
        assert not destination.exists(), name

    unavailable_execution = execution_file(
        tmp_path,
        "indisponivel",
        opus,
        [independent(tmp_path, "gpt-6-astra", "xhigh", transport="unavailable")],
    )
    unavailable, unavailable_session = open_discussion(
        tmp_path, record_path, unavailable_execution, "indisponivel"
    )
    assert unavailable.returncode == 0, unavailable.stderr
    contribution = tmp_path / "contribuicao-indevida.json"
    contribution.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "session_id": json.loads(unavailable.stdout)["session_id"],
                "synthetic": True,
                "kind": "position",
                "actor": "participant",
                "origin": "model_derived",
                "text": "POSIÇÃO SINTÉTICA atribuída à sessão que não ocorreu.",
                "participant_id": "revisor-independente",
                "reply_to": None,
                "source_refs": [],
                "relation_refs": [],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    recorded = run(
        "discussion-record",
        "--session",
        str(unavailable_session),
        "--event-file",
        str(contribution),
    )
    assert recorded.returncode == 2
    assert "indisponível não pode receber contribuição" in recorded.stderr


def test_sem_decisao_usa_modelo_do_host_em_high(tmp_path: Path) -> None:
    _, record_path = open_study(tmp_path / "workspace")
    for name, conductor_model, reviewer_model in (
        ("padrao-claude", "claude-opus-5-5", "claude-opus-5-5"),
        ("padrao-codex", "gpt-6-astra", "gpt-6-astra"),
    ):
        execution = execution_file(
            tmp_path,
            name,
            conductor_actor(tmp_path, conductor_model, "high", session=f"conducao-{name}"),
            [independent(tmp_path, reviewer_model, "high", session=f"revisao-{name}")],
        )
        accepted, session = open_discussion(tmp_path, record_path, execution, name)
        assert accepted.returncode == 0, accepted.stderr
        state = json.loads(run("discussion-resume", "--session", str(session)).stdout)[
            "state"
        ]
        assert state["model_policy"]["source"] == {"kind": "plugin_default"}

    for name, conductor, reviewer in (
        ("padrao-anterior-sol", ("gpt-5.6-sol", "high"), ("gpt-6-astra", "high")),
        ("esforco-baixo", ("claude-opus-5-5", "low"), ("claude-opus-5-5", "high")),
        ("revisor-baixo", ("gpt-6-astra", "high"), ("gpt-6-astra", "low")),
    ):
        execution = execution_file(
            tmp_path,
            name,
            conductor_actor(tmp_path, *conductor),
            [independent(tmp_path, *reviewer)],
        )
        rejected, destination = open_discussion(tmp_path, record_path, execution, name)
        assert rejected.returncode == 2, name
        assert "modelo do host" in rejected.stderr, (name, rejected.stderr)
        assert not destination.exists(), name


def test_politica_da_discussao_fica_presa_ao_snapshot_de_abertura(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "workspace"
    study_id, record_path = open_study(workspace)
    assert declare(workspace, study_id).returncode == 0
    execution = execution_file(
        tmp_path,
        "abertura",
        conductor_actor(tmp_path, "claude-opus-5", "xhigh"),
        [independent(tmp_path, "gpt-6-astra", "xhigh")],
    )
    opened, session = open_discussion(tmp_path, record_path, execution, "abertura")
    assert opened.returncode == 0, opened.stderr

    changed = declare(
        workspace,
        study_id,
        conductor=("gpt-5.6-sol", "high"),
        reviewer=("gpt-6-astra", "high"),
        text="DECISÃO SINTÉTICA POSTERIOR: voltar ao padrão.",
    )
    assert changed.returncode == 0, changed.stderr
    resumed = run("discussion-resume", "--session", str(session))
    assert resumed.returncode == 0, resumed.stderr
    state = json.loads(resumed.stdout)["state"]
    assert state["model_policy"]["conductor"]["model"] == "claude-opus-5"
    assert json.loads(resumed.stdout)["study_progress"]["status"] == "advanced"

    state["model_policy"]["conductor"]["effort"] = "high"
    forged = json.dumps(state, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
    (session / "state.json").write_bytes(forged)
    (session / "versions" / "000001.json").write_bytes(forged)
    tampered = run("discussion-resume", "--session", str(session))
    assert tampered.returncode == 2
    assert "diverge do snapshot de abertura" in tampered.stderr


def test_discussao_aberta_sob_padrao_anterior_continua_retomavel(tmp_path: Path) -> None:
    _, record_path = open_study(tmp_path / "workspace")
    execution = execution_file(
        tmp_path,
        "host",
        conductor_actor(tmp_path, "gpt-6-astra", "high"),
        [independent(tmp_path, "gpt-6-astra", "high")],
    )
    opened, session = open_discussion(tmp_path, record_path, execution, "host")
    assert opened.returncode == 0, opened.stderr
    state = json.loads(run("discussion-resume", "--session", str(session)).stdout)["state"]

    def forge(policy: dict[str, Any]) -> subprocess.CompletedProcess[str]:
        state["model_policy"] = policy
        forged = json.dumps(state, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
        (session / "state.json").write_bytes(forged)
        (session / "versions" / "000001.json").write_bytes(forged)
        return run("discussion-resume", "--session", str(session))

    legacy = {
        "conductor": {"model": "gpt-5.6-sol", "effort": "high"},
        "reviewer": {"model": "gpt-6-astra", "effort": "high"},
        "source": {"kind": "plugin_default"},
    }
    assert forge(legacy).returncode == 0
    altered = forge({**legacy, "reviewer": {"model": "gpt-6-astra", "effort": "low"}})
    assert altered.returncode == 2
    assert "diverge do snapshot de abertura" in altered.stderr


def roast_report(
    packet: dict[str, Any], execution: dict[str, Any], *, synthetic: bool
) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "review_id": packet["review_id"],
        "synthetic": synthetic,
        "execution": execution,
        "design": "theoretical",
        "best_defense": {
            "text": "DEFESA SINTÉTICA: a conclusão permanece limitada ao material.",
            "artifact_refs": ["manuscript"],
        },
        "lenses": [
            {
                "id": lens,
                "status": "applied",
                "justification": "Lente considerada no teste de contrato.",
            }
            for lens in CORE_LENSES
        ],
        "findings": [],
        "outcome": "no_relevant_failure",
        "limitations": [
            "Teste de contrato: nenhuma sessão de modelo foi executada; os metadados "
            "exercitam somente a validação."
        ],
    }


def declared_review(model: str, effort: str) -> dict[str, Any]:
    return {
        "mode": "independent_model_review",
        "model": model,
        "effort": effort,
        "session_id": "sessao-de-revisao-declarada",
        "independent_context": True,
        "read_only": True,
    }


FIXTURE_EXECUTION = {
    "mode": "synthetic_fixture",
    "model": None,
    "effort": None,
    "session_id": None,
    "independent_context": False,
    "read_only": True,
}


def manuscript_file(tmp_path: Path) -> Path:
    path = tmp_path / "manuscrito-sintetico.md"
    path.write_text(
        "# Caso sintético\n\n§1 A conclusão permanece limitada ao material.\n",
        encoding="utf-8",
    )
    return path


def prepare(
    tmp_path: Path, manuscript: Path, name: str, record: Path | None = None
) -> tuple[Path, dict[str, Any]]:
    packet_file = tmp_path / f"{name}.json"
    args = [
        "roast-prepare",
        "--manuscript",
        str(manuscript),
        "--manuscript-version",
        "v1-sintetica",
        "--packet-file",
        str(packet_file),
    ]
    if record is not None:
        args.extend(["--study-record", str(record)])
    prepared = run(*args)
    assert prepared.returncode == 0, prepared.stderr
    return packet_file, json.loads(prepared.stdout)


def record_roast(
    tmp_path: Path, packet_file: Path, report: dict[str, Any], name: str
) -> tuple[subprocess.CompletedProcess[str], Path]:
    report_file = tmp_path / f"{name}-parecer.json"
    report_file.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
    destination = tmp_path / f"{name}-saida"
    result = run(
        "roast-record",
        "--packet-file",
        str(packet_file),
        "--report-file",
        str(report_file),
        "--destination",
        str(destination),
    )
    return result, destination


def test_roast_fixa_politica_do_estudo_e_recusa_divergencia(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    study_id, record_path = open_study(workspace)
    assert declare(workspace, study_id).returncode == 0
    record = json.loads(record_path.read_text(encoding="utf-8"))
    decision = record["events"][-1]
    snapshot = record_path.parent / "versoes" / f"{record['version']:06d}.json"

    packet_file, packet = prepare(
        tmp_path, manuscript_file(tmp_path), "pacote-estudo", record_path
    )

    assert packet["review_policy"] == {
        "model": "gpt-6-astra",
        "effort": "xhigh",
        "independent_context": True,
        "access": "read_only",
        "source": {
            "kind": "researcher_decision",
            "event_id": decision["id"],
            "observed_at": decision["observed_at"],
            "study_id": study_id,
            "record_version": record["version"],
            "snapshot_path": str(snapshot.resolve()),
            "snapshot_sha256": sha256(snapshot),
        },
    }
    accepted, _ = record_roast(
        tmp_path,
        packet_file,
        roast_report(packet, declared_review("gpt-6-astra", "xhigh"), synthetic=False),
        "aceito",
    )
    assert accepted.returncode == 0, accepted.stderr
    markdown = Path(json.loads(accepted.stdout)["report_path"]).read_text(
        encoding="utf-8"
    )
    assert "`gpt-6-astra/xhigh`" in markdown
    assert f"decisão do pesquisador `{decision['id']}`" in markdown

    divergent, divergent_destination = record_roast(
        tmp_path,
        packet_file,
        roast_report(packet, declared_review("gpt-6-astra", "high"), synthetic=False),
        "divergente",
    )
    assert divergent.returncode == 2
    assert "gpt-6-astra/xhigh" in divergent.stderr
    assert not divergent_destination.exists()

    # Uma decisão posterior do estudo não reescreve o pacote já fixado.
    assert declare(workspace, study_id, reviewer=("gpt-6-astra", "high")).returncode == 0
    later, _ = record_roast(
        tmp_path,
        packet_file,
        roast_report(packet, declared_review("gpt-6-astra", "xhigh"), synthetic=False),
        "posterior",
    )
    assert later.returncode == 0, later.stderr

    tampered = json.loads(packet_file.read_text(encoding="utf-8"))
    tampered["review_policy"]["effort"] = "high"
    tampered_file = tmp_path / "pacote-adulterado.json"
    tampered_file.write_text(json.dumps(tampered, ensure_ascii=False), encoding="utf-8")
    altered, altered_destination = record_roast(
        tmp_path,
        tampered_file,
        roast_report(packet, declared_review("gpt-6-astra", "high"), synthetic=False),
        "adulterado",
    )
    assert altered.returncode == 2
    assert "Política de revisão do pacote foi alterada" in altered.stderr
    assert not altered_destination.exists()


def test_roast_sem_decisao_usa_modelo_do_host_e_pacote_anterior_fica_preso(
    tmp_path: Path,
) -> None:
    manuscript = manuscript_file(tmp_path)
    packet_file, packet = prepare(tmp_path, manuscript, "pacote-padrao")
    assert packet["review_policy"] == {
        "model": "modelo-do-host",
        "effort": "high",
        "independent_context": True,
        "access": "read_only",
        "source": {"kind": "plugin_default"},
    }
    for model in ("claude-opus-5-5", "gpt-6-astra"):
        accepted, _ = record_roast(
            tmp_path,
            packet_file,
            roast_report(packet, declared_review(model, "high"), synthetic=False),
            f"host-{model}",
        )
        assert accepted.returncode == 0, accepted.stderr
    for name, model, effort in (
        ("esforco-baixo", "claude-opus-5-5", "low"),
        ("modelo-retirado", "gpt-5.6-sol", "high"),
    ):
        rejected, _ = record_roast(
            tmp_path,
            packet_file,
            roast_report(packet, declared_review(model, effort), synthetic=False),
            name,
        )
        assert rejected.returncode == 2, name
        assert "modelo do host" in rejected.stderr

    _, record_path = open_study(tmp_path / "workspace")
    _, study_packet = prepare(tmp_path, manuscript, "pacote-estudo-sem-decisao", record_path)
    assert study_packet["review_policy"]["model"] == "modelo-do-host"
    assert study_packet["review_policy"]["effort"] == "high"
    assert study_packet["review_policy"]["source"]["kind"] == "plugin_default"
    assert study_packet["review_policy"]["source"]["study_id"] == record_path.parent.name

    # Pacotes fixados até a 1.1.1 continuam presos a gpt-6-astra/high.
    for name, policy in (
        (
            "anterior-sem-origem",
            {
                "model": "gpt-6-astra",
                "effort": "high",
                "independent_context": True,
                "access": "read_only",
            },
        ),
        ("anterior-1-1", {**packet["review_policy"], "model": "gpt-6-astra"}),
    ):
        legacy = {**packet, "review_policy": policy}
        legacy_file = tmp_path / f"pacote-{name}.json"
        legacy_file.write_text(json.dumps(legacy, ensure_ascii=False), encoding="utf-8")
        recorded, _ = record_roast(
            tmp_path,
            legacy_file,
            roast_report(legacy, FIXTURE_EXECUTION, synthetic=True),
            name,
        )
        assert recorded.returncode == 0, recorded.stderr
        markdown = Path(json.loads(recorded.stdout)["report_path"]).read_text(
            encoding="utf-8"
        )
        assert "`gpt-6-astra/high`" in markdown
        assert "padrão do plugin" in markdown
        opus, _ = record_roast(
            tmp_path,
            legacy_file,
            roast_report(legacy, declared_review("claude-opus-5-5", "high"), synthetic=False),
            f"{name}-opus",
        )
        assert opus.returncode == 2
        assert "gpt-6-astra/high" in opus.stderr


def test_modulos_continuam_executaveis_pelo_proprio_caminho(tmp_path: Path) -> None:
    for module in ("discussion.py", "roast.py"):
        result = subprocess.run(
            [sys.executable, str(PROJECT_ROOT / "academic_research" / module), "--help"],
            cwd=tmp_path,
            text=True,
            capture_output=True,
            check=False,
        )
        assert result.returncode == 0, (module, result.stderr)
