from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from academic_research import orchestration as ledger_api


PROJECT_ROOT = Path(__file__).resolve().parents[1]
INPUT_HASH = hashlib.sha256(b"pacote-sintetico").hexdigest()


def review_fixture():
    record = {"events": [{"kind": "model_policy_decision", "id": "synthetic-policy", "actor": "pesquisador", "origin": "observed", "text": "Fixture sintética, não autorização real", "profile_id": "academico-intelectual-v2"}]}
    ledger_api.start_request(record, request_id="proof", coverage="partial", mode="supervised", review_required=True)
    def reserve_op(op, unit, **overrides):
        spec = dict(request_id="proof", operation_id=op, kind="create", unit_id=unit, role="worker", model="claude-opus-5-5", effort="high", input_hash=INPUT_HASH, delivery=unit, agent_id=op, attempt="initial", depth=1, ttl_seconds=0, escalation=False, mechanical_class=None, pilot=False, review_phase=None)
        spec.update(overrides)
        return ledger_api.reserve(record, **spec)
    return record, reserve_op


def test_recibo_ambiguo_nao_libera_vaga_nem_reconciliacao():
    record, reserve_op = review_fixture()
    reserve_op("worker", "unit")
    with pytest.raises(ValueError, match="ambíguo"):
        ledger_api.settle(record, request_id="proof", operation_id="worker", outcome="completed", reason="fixture", transport_status="ambiguous")
    ledger_api.settle(record, request_id="proof", operation_id="worker", outcome="ambiguous", reason="fixture", transport_status="ambiguous")
    with pytest.raises(ValueError, match="ambíguo"):
        ledger_api.reconcile(record, request_id="proof", operation_id="worker", outcome="completed", reason="fixture", transport_status="ambiguous")
    assert ledger_api.request(record, "proof")["counters"]["active"] == 1


def test_correcao_da_unidade_exige_encerramento_inclusive_pelo_principal():
    record, reserve_op = review_fixture()
    reserve_op("worker", "unit")
    ledger_api.expire(record, request_id="proof")
    with pytest.raises(ValueError, match="encerramento conclusivo"):
        reserve_op("main-fix", "unit", kind="main-correction", role="main", model="gpt-6-astra", agent_id=None, attempt="correction")
    with pytest.raises(ValueError, match="encerramento conclusivo"):
        reserve_op("other-worker", "unit", attempt="correction")
    ledger_api.reconcile(record, request_id="proof", operation_id="worker", outcome="completed", reason="encerramento confirmado")
    reserve_op("main-fix", "unit", kind="main-correction", role="main", model="gpt-6-astra", agent_id=None, attempt="correction")


def test_revisao_rejeita_identidade_e_sessao_produtora():
    record, reserve_op = review_fixture()
    reserve_op("worker", "production", model="gpt-6-astra")
    ledger_api.settle(record, request_id="proof", operation_id="worker", outcome="completed", reason="fixture", session_id="same-session")
    with pytest.raises(ValueError, match="independentes"):
        reserve_op("review-reused", "review", kind="dispatch", role="review", model="gpt-6-astra", agent_id="worker", review_phase="review")
    reserve_op("reviewer", "review", role="review", model="gpt-6-astra", review_phase="review")
    with pytest.raises(ValueError, match="independentes"):
        ledger_api.settle(record, request_id="proof", operation_id="reviewer", outcome="completed", reason="fixture", session_id="same-session")
    ledger_api.settle(record, request_id="proof", operation_id="reviewer", outcome="completed", reason="fixture", session_id="independent-session")


def test_recibo_final_idempotente_rejeita_conteudo_divergente():
    record, reserve_op = review_fixture()
    reserve_op("worker", "unit")
    args = dict(request_id="proof", operation_id="worker", outcome="completed", reason="fixture", session_id="session-a")
    first, changed = ledger_api.settle(record, **args)
    repeated, changed_again = ledger_api.settle(record, **args)
    assert changed and not changed_again and first == repeated
    with pytest.raises(ValueError, match="conflitante"):
        ledger_api.settle(record, **{**args, "reason": "outro motivo"})
    with pytest.raises(ValueError, match="diverge"):
        ledger_api.settle(record, **{**args, "session_id": "session-b"})


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "academic_research", *args],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def prepared(tmp_path: Path, *, capability: str = "exact", mode: str = "supervised", review: bool = False) -> tuple[Path, str, str]:
    workspace = tmp_path / "workspace"
    opened = run("open", "--workspace", str(workspace), "--idea", "Estudo sintético", "--mode", "gerenciada")
    assert opened.returncode == 0, opened.stderr
    study = json.loads(opened.stdout)["study_id"]
    policy = run(
        "model-policy", "--workspace", str(workspace), "--study", study,
        "--text", "Aprovo o perfil para este estudo.",
        "--profile", "academico-intelectual-v2",
        "--approve-mechanical-class", "normalizacao",
    )
    assert policy.returncode == 0, policy.stderr
    args = [
        "orchestration-start", "--workspace", str(workspace), "--study", study,
        "--request-id", "pedido-sintetico", "--capability", capability, "--mode", mode,
    ]
    if review:
        args.append("--review-required")
    started = run(*args)
    assert started.returncode == 0, started.stderr
    return workspace, study, "pedido-sintetico"


def reserve(
    workspace: Path,
    study: str,
    request: str,
    operation: str,
    unit: str,
    *,
    kind: str = "create",
    role: str = "worker",
    model: str = "gpt-6-astra",
    effort: str = "high",
    attempt: str = "initial",
    extra: tuple[str, ...] = (),
) -> subprocess.CompletedProcess[str]:
    return run(
        "orchestration-reserve", "--workspace", str(workspace), "--study", study,
        "--request", request, "--operation-id", operation, "--kind", kind,
        "--unit", unit, "--role", role, "--model", model, "--effort", effort,
        "--input-hash", INPUT_HASH, "--delivery", f"Entrega {unit}",
        "--agent-id", f"agente-{unit}", "--attempt", attempt, *extra,
    )


def show(workspace: Path, study: str, request: str) -> dict:
    result = run("orchestration-show", "--workspace", str(workspace), "--study", study, "--request", request)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)["request"]


def settle(workspace: Path, study: str, request: str, operation: str, outcome: str) -> subprocess.CompletedProcess[str]:
    return run(
        "orchestration-settle", "--workspace", str(workspace), "--study", study,
        "--request", request, "--operation-id", operation, "--outcome", outcome,
        "--reason", f"resultado {outcome}",
    )


def test_autonomia_e_bloqueada_incondicionalmente_mas_contabilidade_supervisionada_permanece(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    opened = run("open", "--workspace", str(workspace), "--idea", "Estudo sintético")
    study = json.loads(opened.stdout)["study_id"]
    policy = run(
        "model-policy", "--workspace", str(workspace), "--study", study,
        "--text", "Aprovo o perfil.", "--profile", "academico-intelectual-v2",
    )
    assert policy.returncode == 0

    blocked_partial = run(
        "orchestration-start", "--workspace", str(workspace), "--study", study,
        "--request-id", "pedido-autonomo", "--capability", "partial", "--mode", "autonomous",
    )
    blocked_exact = run(
        "orchestration-start", "--workspace", str(workspace), "--study", study,
        "--request-id", "pedido-autonomo-exact", "--capability", "exact", "--mode", "autonomous",
    )
    supervised = run(
        "orchestration-start", "--workspace", str(workspace), "--study", study,
        "--request-id", "pedido-supervisionado", "--capability", "partial", "--mode", "supervised",
    )
    assert blocked_partial.returncode == 2
    assert blocked_exact.returncode == 2
    assert "controle real" in blocked_exact.stderr
    assert supervised.returncode == 0, supervised.stderr
    assert json.loads(supervised.stdout)["request"]["coverage"] == "partial"
    assert json.loads(supervised.stdout)["request"]["autonomous_enabled"] is False
    assert json.loads(supervised.stdout)["request"]["capability_claim"] == {
        "coverage": "partial",
        "source": "operator_declared",
        "native_dispatch_control": "not_implemented",
    }
    assert "não são interceptados" in json.loads(supervised.stdout)["request"]["concurrency_control"]["limitation"]


def test_matriz_usa_modelo_do_host_em_high_e_low_e_exige_piloto_ou_classe_aprovada(tmp_path: Path) -> None:
    workspace, study, request = prepared(tmp_path)
    klass = ("--mechanical-class", "normalizacao")
    rejected = {
        "mecanico-em-high": reserve(workspace, study, request, "op-high", "u-high", role="mechanical", effort="high", extra=klass),
        "modelo-retirado": reserve(workspace, study, request, "op-luna", "u-luna", role="mechanical", model="gpt-5.6-luna", effort="xhigh", extra=klass),
        "esforco-fora-da-matriz": reserve(workspace, study, request, "op-xhigh", "u-xhigh", effort="xhigh"),
        "trabalhador-em-low": reserve(workspace, study, request, "op-worker-low", "u-worker-low", effort="low"),
        "classe-nao-aprovada": reserve(workspace, study, request, "op-unknown", "u-unknown", role="mechanical", effort="low", extra=("--mechanical-class", "classe-nao-aprovada")),
    }
    for name, result in rejected.items():
        assert result.returncode == 2, name
    assert "fora da matriz" in rejected["modelo-retirado"].stderr
    retired_role = reserve(workspace, study, request, "op-max", "u-max", role="max", effort="max")
    assert retired_role.returncode == 2
    for model in ("gpt-6-astra", "claude-opus-5-5"):
        approved = reserve(workspace, study, request, f"op-ok-{model}", f"u-ok-{model}", role="mechanical", model=model, effort="low", extra=klass)
        assert approved.returncode == 0, approved.stderr
    assert show(workspace, study, request)["counters"]["creations"] == 2


def test_perfil_retirado_nao_abre_pedido_no_ledger():
    record = {"events": [{"kind": "model_policy_decision", "id": "synthetic-policy", "actor": "pesquisador", "origin": "observed", "text": "Fixture sintética do perfil anterior", "profile_id": "academico-intelectual-v1"}]}
    with pytest.raises(ValueError, match="retirado"):
        ledger_api.start_request(record, request_id="proof", coverage="partial", mode="supervised", review_required=False)


def test_idempotencia_falha_de_criacao_e_reconciliacao_preservam_contadores(tmp_path: Path) -> None:
    workspace, study, request = prepared(tmp_path)
    first = reserve(workspace, study, request, "op-1", "u-1")
    repeated = reserve(workspace, study, request, "op-1", "u-1")
    assert first.returncode == repeated.returncode == 0
    assert json.loads(first.stdout)["reservation"] == json.loads(repeated.stdout)["reservation"]
    assert show(workspace, study, request)["counters"] == {"creations": 1, "dispatches": 1, "active": 1, "main_corrections": 0}

    ambiguous = settle(workspace, study, request, "op-1", "ambiguous")
    assert ambiguous.returncode == 0
    assert show(workspace, study, request)["operations"]["op-1"]["status"] == "reconciliation_required"
    reconciled = run(
        "orchestration-reconcile", "--workspace", str(workspace), "--study", study,
        "--request", request, "--operation-id", "op-1", "--outcome", "failed_creation",
        "--reason", "o transporte confirmou que a sessão não iniciou",
    )
    assert reconciled.returncode == 0, reconciled.stderr
    counters = show(workspace, study, request)["counters"]
    assert counters == {"creations": 1, "dispatches": 1, "active": 0, "main_corrections": 0}


def test_limites_correcao_escalada_reserva_de_revisao_e_retomada(tmp_path: Path) -> None:
    workspace, study, request = prepared(tmp_path, review=True)
    klass = ("--mechanical-class", "normalizacao")
    created = reserve(workspace, study, request, "op-0", "u-0", role="mechanical", effort="low", extra=klass)
    assert created.returncode == 0, created.stderr
    assert settle(workspace, study, request, "op-0", "failed").returncode == 0
    for index in (1, 2):
        created = reserve(workspace, study, request, f"op-{index}", f"u-{index}")
        assert created.returncode == 0, created.stderr
        assert settle(workspace, study, request, f"op-{index}", "completed").returncode == 0
    blocked_by_review_reserve = reserve(workspace, study, request, "op-3", "u-3")
    assert blocked_by_review_reserve.returncode == 2
    assert "revisão" in blocked_by_review_reserve.stderr

    same_level = reserve(
        workspace, study, request, "op-low-retry", "u-0", kind="dispatch",
        role="mechanical", effort="low", attempt="correction", extra=klass,
    )
    assert same_level.returncode == 2
    assert "mesmo nível" in same_level.stderr
    escalation_of_high = reserve(
        workspace, study, request, "op-escalation-high", "u-1", kind="dispatch",
        role="escalation", attempt="correction", extra=("--escalation",),
    )
    assert escalation_of_high.returncode == 2
    assert "iniciada em low" in escalation_of_high.stderr

    correction = reserve(
        workspace, study, request, "op-correction", "u-0", kind="dispatch",
        role="escalation", attempt="correction", extra=("--escalation",),
    )
    repeated_correction = reserve(
        workspace, study, request, "op-correction-2", "u-0", kind="dispatch",
        role="escalation", attempt="correction", extra=("--escalation",),
    )
    assert correction.returncode == 0, correction.stderr
    assert json.loads(correction.stdout)["reservation"]["effort"] == "high"
    assert repeated_correction.returncode == 2

    resumed = run("resume", "--workspace", str(workspace), "--study", study)
    assert resumed.returncode == 0
    assert json.loads(resumed.stdout)["orchestration"]["requests"][request]["counters"]["creations"] == 3


def test_reserva_atomica_limita_dois_ativos_e_expira_sem_reembolsar_criacao(tmp_path: Path) -> None:
    workspace, study, request = prepared(tmp_path)
    commands = []
    for index in range(3):
        commands.append([
            sys.executable, "-m", "academic_research", "orchestration-reserve",
            "--workspace", str(workspace), "--study", study, "--request", request,
            "--operation-id", f"race-{index}", "--kind", "create", "--unit", f"race-unit-{index}",
            "--role", "worker", "--model", "gpt-6-astra", "--effort", "high",
            "--input-hash", INPUT_HASH, "--delivery", "Entrega concorrente",
            "--agent-id", f"race-agent-{index}", "--ttl-seconds", "0",
        ])
    processes = [subprocess.Popen(command, cwd=PROJECT_ROOT, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for command in commands]
    results = [process.communicate() + (process.returncode,) for process in processes]
    assert sum(code == 0 for _, _, code in results) == 2
    state = show(workspace, study, request)
    assert state["counters"]["active"] == 2
    assert state["counters"]["creations"] == 2

    expired = run("orchestration-expire", "--workspace", str(workspace), "--study", study, "--request", request)
    assert expired.returncode == 0, expired.stderr
    state = show(workspace, study, request)
    assert state["counters"]["active"] == 2
    assert state["counters"]["creations"] == 2
    assert all(op["status"] == "reconciliation_required" for op in state["operations"].values())
    assert reserve(workspace, study, request, "after-expiry", "after-expiry").returncode == 2


def test_quinta_criacao_e_nono_acionamento_sao_bloqueados(tmp_path: Path) -> None:
    workspace, study, request = prepared(tmp_path)
    for index in range(4):
        created = reserve(workspace, study, request, f"create-{index}", f"create-unit-{index}")
        assert created.returncode == 0, created.stderr
        assert settle(workspace, study, request, f"create-{index}", "completed").returncode == 0
    fifth = reserve(workspace, study, request, "create-4", "create-unit-4")
    assert fifth.returncode == 2
    assert "criações" in fifth.stderr

    workspace2, study2, request2 = prepared(tmp_path / "dispatches")
    assert reserve(workspace2, study2, request2, "untracked", "untracked", kind="dispatch").returncode == 2
    assert reserve(workspace2, study2, request2, "created", "shared").returncode == 0
    assert settle(workspace2, study2, request2, "created", "completed").returncode == 0
    for index in range(7):
        dispatched = reserve(
            workspace2, study2, request2, f"dispatch-{index}", f"dispatch-unit-{index}", kind="dispatch",
            extra=("--agent-id", "agente-shared"),
        )
        assert dispatched.returncode == 0, dispatched.stderr
        assert settle(workspace2, study2, request2, f"dispatch-{index}", "completed").returncode == 0
    ninth = reserve(workspace2, study2, request2, "dispatch-8", "dispatch-unit-8", kind="dispatch", extra=("--agent-id", "agente-shared"))
    assert ninth.returncode == 2
    assert "acionamentos" in ninth.stderr


def test_revisao_e_observacao_de_transporte_sao_idempotentes_e_exatas(tmp_path: Path) -> None:
    workspace, study, request = prepared(tmp_path, review=True)
    review = reserve(
        workspace, study, request, "review-1", "review-unit", role="review",
        model="gpt-6-astra", effort="high", extra=("--review-phase", "review"),
    )
    repeated = reserve(
        workspace, study, request, "review-1", "review-unit", role="review",
        model="gpt-6-astra", effort="high", extra=("--review-phase", "review"),
    )
    assert review.returncode == repeated.returncode == 0
    assert json.loads(review.stdout)["reservation"] == json.loads(repeated.stdout)["reservation"]

    divergent = run(
        "orchestration-settle", "--workspace", str(workspace), "--study", study,
        "--request", request, "--operation-id", "review-1", "--outcome", "started",
        "--reason", "recibo observado", "--transport-status", "observed",
        "--observed-model", "claude-opus-5-5", "--observed-effort", "high",
    )
    exact = run(
        "orchestration-settle", "--workspace", str(workspace), "--study", study,
        "--request", request, "--operation-id", "review-1", "--outcome", "started",
        "--reason", "recibo observado", "--transport-status", "observed",
        "--observed-model", "gpt-6-astra", "--observed-effort", "high",
        "--session-id", "sessao-revisora",
    )
    assert divergent.returncode == 2
    assert "substituição silenciosa" in divergent.stderr
    assert exact.returncode == 0, exact.stderr
    transport = json.loads(exact.stdout)["operation"]["settlement"]["transport"]
    assert transport["observed"] == {"model": "gpt-6-astra", "effort": "high"}
    assert transport["session_id"] == "sessao-revisora"


def test_revisor_sem_prazo_nao_expira_e_admite_conclusao_e_cancelamento(tmp_path: Path) -> None:
    workspace, study, request = prepared(tmp_path, review=True)
    review = reserve(
        workspace, study, request, "review-no-deadline", "review-unit", role="review",
        model="gpt-6-astra", effort="high", extra=("--review-phase", "review"),
    )
    assert review.returncode == 0, review.stderr
    reservation = json.loads(review.stdout)["reservation"]
    assert reservation["ttl_seconds"] is None
    assert reservation["expires_at"] is None

    expired = run(
        "orchestration-expire", "--workspace", str(workspace), "--study", study,
        "--request", request,
    )
    assert expired.returncode == 0, expired.stderr
    assert json.loads(expired.stdout)["expired_operation_ids"] == []
    assert show(workspace, study, request)["operations"]["review-no-deadline"]["status"] == "reserved"

    completed = settle(workspace, study, request, "review-no-deadline", "completed")
    assert completed.returncode == 0, completed.stderr

    recheck = reserve(
        workspace, study, request, "recheck-no-deadline", "recheck-unit", role="review",
        model="gpt-6-astra", effort="high", extra=("--review-phase", "recheck"),
    )
    assert recheck.returncode == 0, recheck.stderr
    cancelled = settle(workspace, study, request, "recheck-no-deadline", "cancelled")
    assert cancelled.returncode == 0, cancelled.stderr
    state = show(workspace, study, request)
    assert state["operations"]["review-no-deadline"]["status"] == "completed"
    assert state["operations"]["recheck-no-deadline"]["status"] == "cancelled"
    assert state["counters"]["active"] == 0


def test_papel_ordinario_preserva_ttl_padrao_e_revisor_legado_preserva_expiracao() -> None:
    record, reserve_op = review_fixture()
    ordinary, _ = reserve_op("ordinary", "ordinary-unit", ttl_seconds=None)
    assert ordinary["ttl_seconds"] == ledger_api.DEFAULT_TTL_SECONDS
    assert ordinary["expires_at"] is not None

    ledger_api.settle(
        record,
        request_id="proof",
        operation_id="ordinary",
        outcome="completed",
        reason="libera a vaga da fixture",
    )
    legacy_review, _ = reserve_op(
        "legacy-review",
        "legacy-review-unit",
        role="review",
        model="gpt-6-astra",
        review_phase="review",
        ttl_seconds=60,
    )
    assert legacy_review["expires_at"] is not None
    repeated_legacy_review, repeated_changed = reserve_op(
        "legacy-review",
        "legacy-review-unit",
        role="review",
        model="gpt-6-astra",
        review_phase="review",
        ttl_seconds=None,
    )
    assert not repeated_changed
    assert repeated_legacy_review == legacy_review

    observed_at = datetime.fromisoformat(legacy_review["expires_at"]) + timedelta(seconds=1)
    expired, changed = ledger_api.expire(
        record,
        request_id="proof",
        observed_at=observed_at.astimezone(timezone.utc),
    )
    assert changed
    assert expired == ["legacy-review"]
    assert ledger_api.request(record, "proof")["operations"]["legacy-review"]["status"] == "reconciliation_required"


def test_escritor_concorrente_nao_apaga_reserva_confirmada(tmp_path: Path) -> None:
    workspace, study, request = prepared(tmp_path)
    reserve_command = [
        sys.executable, "-m", "academic_research", "orchestration-reserve",
        "--workspace", str(workspace), "--study", study, "--request", request,
        "--operation-id", "race-reservation", "--kind", "create", "--unit", "race-reservation-unit",
        "--role", "worker", "--model", "gpt-6-astra", "--effort", "high",
        "--input-hash", INPUT_HASH, "--delivery", "Reserva concorrente",
        "--agent-id", "race-reservation-agent",
    ]
    ask_command = [
        sys.executable, "-m", "academic_research", "ask",
        "--workspace", str(workspace), "--study", study, "--text", "Pergunta concorrente?",
    ]
    reserve_process = subprocess.Popen(
        reserve_command, cwd=PROJECT_ROOT, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    ask_process = subprocess.Popen(
        ask_command, cwd=PROJECT_ROOT, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    reserve_stdout, reserve_stderr = reserve_process.communicate()
    ask_process.communicate()

    if reserve_process.returncode == 0:
        assert json.loads(reserve_stdout)["reservation"]["operation_id"] == "race-reservation"
        state = show(workspace, study, request)
        assert state["operations"]["race-reservation"]["status"] == "reserved"
        assert state["counters"]["creations"] == 1
    else:
        assert "file exists" in reserve_stderr.lower() or "versão" in reserve_stderr.lower()
