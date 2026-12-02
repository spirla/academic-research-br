import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def run_module(module: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", module, *args],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def run_discussion(*args: str) -> subprocess.CompletedProcess[str]:
    return run_module("academic_research.discussion", *args)


def open_study(tmp_path: Path) -> Path:
    workspace = tmp_path / "workspace"
    opened = run_module(
        "academic_research",
        "open",
        "--workspace",
        str(workspace),
        "--idea",
        "IDEIA SINTÉTICA: comparar duas explicações sem confirmar novidade.",
        "--mode",
        "leve",
        "--question",
        "Qual explicação você prefere inicialmente?",
    )
    assert opened.returncode == 0, opened.stderr
    study_id = json.loads(opened.stdout)["study_id"]
    answered = run_module(
        "academic_research",
        "respond",
        "--workspace",
        str(workspace),
        "--study",
        study_id,
        "--text",
        "RESPOSTA SINTÉTICA INICIAL: as explicações fazem previsões diferentes.",
    )
    assert answered.returncode == 0, answered.stderr
    asked = run_module(
        "academic_research",
        "ask",
        "--workspace",
        str(workspace),
        "--study",
        study_id,
        "--text",
        "Qual alternativa rival deve permanecer em aberto?",
    )
    assert asked.returncode == 0, asked.stderr
    return workspace / "estudos" / study_id / "registro.json"


def simulated_execution(path: Path) -> Path:
    payload = {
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
            },
            {
                "participant_id": "defensor-simulado",
                "label": "Defensor simulado",
                "role": "defender",
                "context_kind": "simulated_role",
                "model": None,
                "effort": None,
                "session_id": None,
                "read_only": True,
                "transport_status": "simulated",
                "evidence_path": None,
            },
        ],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def event_file(
    path: Path,
    session_id: str,
    *,
    kind: str,
    actor: str,
    origin: str,
    text: str,
    participant_id: str | None = None,
    reply_to: str | None = None,
    source_refs: list[str] | None = None,
    relation_refs: list[str] | None = None,
) -> Path:
    payload: dict[str, Any] = {
        "schema_version": 1,
        "session_id": session_id,
        "synthetic": True,
        "kind": kind,
        "actor": actor,
        "origin": origin,
        "text": text,
        "participant_id": participant_id,
        "reply_to": reply_to,
        "source_refs": source_refs or [],
        "relation_refs": relation_refs or [],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def record_event(session: Path, payload: Path) -> subprocess.CompletedProcess[str]:
    return run_discussion(
        "record", "--session", str(session), "--event-file", str(payload)
    )


def test_grilling_sem_fontes_reutiliza_abertura_suspende_e_retoma_sem_resposta_inventada(
    tmp_path: Path,
) -> None:
    study_record = open_study(tmp_path)
    study_before = study_record.read_bytes()
    execution = simulated_execution(tmp_path / "execution.json")
    session = tmp_path / "discussion"
    opened = run_discussion(
        "open",
        "--study-record",
        str(study_record),
        "--kind",
        "grilling",
        "--evidence-scope",
        "idea_only",
        "--object",
        "IDEIA SINTÉTICA: comparar duas explicações.",
        "--execution-file",
        str(execution),
        "--destination",
        str(session),
    )
    assert opened.returncode == 0, opened.stderr
    session_id = json.loads(opened.stdout)["session_id"]
    initial_resume = json.loads(
        run_discussion("resume", "--session", str(session)).stdout
    )
    imported_question = initial_resume["open_question"]
    assert imported_question == initial_resume["state"]["study_context"]["open_question"]
    answer_text = (
        "RESPOSTA SINTÉTICA DO PESQUISADOR: a alternativa rival seria uma "
        "diferença prévia entre os casos."
    )
    answered = record_event(
        session,
        event_file(
            tmp_path / "answer.json",
            session_id,
            kind="researcher_response",
            actor="researcher",
            origin="reported_observation",
            text=answer_text,
            reply_to=imported_question["id"],
        ),
    )
    assert answered.returncode == 0, answered.stderr
    second_question = record_event(
        session,
        event_file(
            tmp_path / "question-2.json",
            session_id,
            kind="assistant_question",
            actor="assistant",
            origin="model_derived",
            text="PERGUNTA SINTÉTICA: qual observação enfraqueceria sua explicação preferida?",
            participant_id="interlocutor-simulado",
        ),
    )
    assert second_question.returncode == 0, second_question.stderr
    second_question_id = json.loads(second_question.stdout)["event_id"]
    suspended = record_event(
        session,
        event_file(
            tmp_path / "suspend.json",
            session_id,
            kind="suspend",
            actor="researcher",
            origin="reported_observation",
            text="PEDIDO SINTÉTICO: pausar e retomar depois.",
        ),
    )
    assert suspended.returncode == 0, suspended.stderr

    resumed = run_discussion("resume", "--session", str(session))

    assert resumed.returncode == 0, resumed.stderr
    output = json.loads(resumed.stdout)
    state = output["state"]
    assert state["kind"] == "grilling"
    assert state["evidence_scope"] == "idea_only"
    assert state["empirical_status"] == "not_assessed_without_sources"
    assert state["status"] == "suspended"
    assert output["open_question"]["id"] == second_question_id
    researcher_responses = [
        item["text"] for item in state["events"] if item["kind"] == "researcher_response"
    ]
    assert researcher_responses == [answer_text]
    assert state["study_context"]["open_question"]["text"] == (
        "Qual alternativa rival deve permanecer em aberto?"
    )
    assert [
        item["text"]
        for item in state["study_context"]["events"]
        if item["kind"] == "human_response"
    ] == ["RESPOSTA SINTÉTICA INICIAL: as explicações fazem previsões diferentes."]
    assert state["execution"]["participants"][0]["context_kind"] == "simulated_role"
    assert state["execution"]["participants"][0]["model"] is None
    assert study_record.read_bytes() == study_before

    continued = record_event(
        session,
        event_file(
            tmp_path / "continue.json",
            session_id,
            kind="resume",
            actor="researcher",
            origin="reported_observation",
            text="PEDIDO SINTÉTICO: retomar mantendo a pergunta aberta.",
        ),
    )
    assert continued.returncode == 0, continued.stderr
    after_continue = json.loads(
        run_discussion("resume", "--session", str(session)).stdout
    )
    assert after_continue["state"]["status"] == "active"
    assert after_continue["open_question"]["id"] == second_question_id
    assert [
        item["text"]
        for item in after_continue["state"]["events"]
        if item["kind"] == "researcher_response"
    ] == [answer_text]
    state_before_invalid_summary = (session / "state.json").read_bytes()
    invalid_summary = record_event(
        session,
        event_file(
            tmp_path / "summary-without-sources.json",
            session_id,
            kind="summary",
            actor="assistant",
            origin="model_derived",
            text="SÍNTESE SINTÉTICA sem eventos-fonte.",
        ),
    )
    assert invalid_summary.returncode == 2
    assert (session / "state.json").read_bytes() == state_before_invalid_summary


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


def create_contrary_note(
    tmp_path: Path, study_record: Path, suffix: str = "um"
) -> tuple[Path, Path]:
    study_id = study_record.parent.name
    workspace = study_record.parents[2]
    source_path = tmp_path / f"fonte-contraria-{suffix}.txt"
    passage = (
        f"Passagem contrária sintética {suffix}: parte dos casos preservou o erro original."
    )
    source_path.write_text(passage + "\n" + synthetic_continuation(), encoding="utf-8")
    added = run_module(
        "academic_research.sources",
        "source-add",
        "--workspace",
        str(workspace),
        "--study",
        study_id,
        "--file",
        str(source_path),
        "--work-id",
        f"obra-contraria-{suffix}",
        "--title",
        f"Obra contrária sintética {suffix}",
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
        "claim": "A explicação preferida vale em todos os casos.",
        "support": "contrary",
        "passage": {"text": passage, "start_line": 1, "end_line": 1},
        "source_position": "A fonte sintética registra contraexemplo.",
        "interpretation": "A passagem limita a generalização debatida.",
        "hypothesis": "Outra condição pode explicar a variação.",
        "assessment": {
            "relevance": {"status": "examined", "text": "Passagem pertinente."},
            "method": {"status": "examined", "text": "Caso observacional."},
            "limitations": {"status": "examined", "text": "Fixture sintética."},
            "quality_status": "assessed",
        },
    }
    note_input = tmp_path / f"note-input-{suffix}.json"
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
    note_path = study_record.parent / "fichamentos" / f"{note['note_id']}.json"
    stored_source = study_record.parent / note["source_reference"]["stored_relative_path"]
    return note_path, stored_source


def unavailable_independent_execution(
    path: Path, receipt: Path, *, model: str = "gpt-6-astra"
) -> Path:
    receipt.write_text(
        json.dumps(
            {
                "synthetic": True,
                "status": "unavailable",
                "reason": "Transporte sintético indisponível; nenhum modelo executado.",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    payload = {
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
                "participant_id": "revisor-independente",
                "label": "Revisor independente indisponível",
                "role": "challenger",
                "context_kind": "independent_context",
                "model": model,
                "effort": "high",
                "session_id": None,
                "read_only": True,
                "transport_status": "unavailable",
                "evidence_path": str(receipt),
            }
        ],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def observed_execution(
    path: Path,
    *,
    conductor_evidence: Path | None,
    participants: list[dict[str, Any]],
) -> Path:
    payload = {
        "schema_version": 1,
        "synthetic": True,
        "conductor": {
            "model": "gpt-6-astra",
            "effort": "high",
            "session_id": "conducao-sintetica-observada",
            "read_only": False,
            "transport_status": "observed",
            "evidence_path": (
                str(conductor_evidence) if conductor_evidence is not None else None
            ),
        },
        "participants": participants,
    }
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def test_debate_fonte_unica_liga_passagem_contraria_objecao_melhor_resposta_e_dissenso(
    tmp_path: Path,
) -> None:
    study_record = open_study(tmp_path)
    note_path, stored_source = create_contrary_note(tmp_path, study_record)
    protected = {
        str(path): path.read_bytes()
        for path in (study_record, note_path, stored_source)
    }
    execution = simulated_execution(tmp_path / "execution-debate.json")
    session = tmp_path / "debate"
    opened = run_discussion(
        "open",
        "--study-record",
        str(study_record),
        "--kind",
        "debate",
        "--evidence-scope",
        "single_source",
        "--object",
        "QUESTÃO SINTÉTICA: a explicação preferida vale sem qualificação?",
        "--object-version",
        "questao-v1",
        "--source-note",
        str(note_path),
        "--execution-file",
        str(execution),
        "--destination",
        str(session),
    )
    assert opened.returncode == 0, opened.stderr
    session_id = json.loads(opened.stdout)["session_id"]
    state = json.loads(
        run_discussion("resume", "--session", str(session)).stdout
    )["state"]
    note_id = state["evidence"][0]["note_id"]
    position = record_event(
        session,
        event_file(
            tmp_path / "position.json",
            session_id,
            kind="position",
            actor="participant",
            origin="model_derived",
            text="POSIÇÃO SINTÉTICA: a explicação é defensável sob condição delimitada.",
            participant_id="defensor-simulado",
            source_refs=[note_id],
        ),
    )
    assert position.returncode == 0, position.stderr
    position_id = json.loads(position.stdout)["event_id"]
    objection = record_event(
        session,
        event_file(
            tmp_path / "objection.json",
            session_id,
            kind="objection",
            actor="participant",
            origin="model_derived",
            text="OBJEÇÃO SINTÉTICA: a passagem contrária impede a generalização.",
            participant_id="interlocutor-simulado",
            source_refs=[note_id],
            relation_refs=[position_id],
        ),
    )
    assert objection.returncode == 0, objection.stderr
    objection_id = json.loads(objection.stdout)["event_id"]
    response = record_event(
        session,
        event_file(
            tmp_path / "best-response.json",
            session_id,
            kind="best_response",
            actor="participant",
            origin="model_derived",
            text="MELHOR RESPOSTA SINTÉTICA: restringir o alcance e conservar o contraexemplo.",
            participant_id="defensor-simulado",
            source_refs=[note_id],
            relation_refs=[objection_id],
        ),
    )
    assert response.returncode == 0, response.stderr
    response_id = json.loads(response.stdout)["event_id"]
    dissent = record_event(
        session,
        event_file(
            tmp_path / "dissent.json",
            session_id,
            kind="dissent",
            actor="participant",
            origin="model_derived",
            text="DISSENSO SINTÉTICO: permanece aberta a extensão da condição.",
            participant_id="interlocutor-simulado",
            source_refs=[note_id],
            relation_refs=[position_id, response_id],
        ),
    )
    assert dissent.returncode == 0, dissent.stderr
    suspended = record_event(
        session,
        event_file(
            tmp_path / "suspend-debate.json",
            session_id,
            kind="suspend",
            actor="researcher",
            origin="reported_observation",
            text="PEDIDO SINTÉTICO: suspender sem declarar consenso.",
        ),
    )
    assert suspended.returncode == 0, suspended.stderr

    resumed = run_discussion("resume", "--session", str(session))

    assert resumed.returncode == 0, resumed.stderr
    output = json.loads(resumed.stdout)
    assert output["state"]["status"] == "suspended"
    assert output["state"]["evidence_scope"] == "single_source"
    assert output["state"]["evidence"][0]["passage"]["locator_status"] == (
        "verified_against_ingested_text"
    )
    assert [item["text"] for item in output["dissents"]] == [
        "DISSENSO SINTÉTICO: permanece aberta a extensão da condição."
    ]
    events = {item["kind"]: item for item in output["state"]["events"]}
    assert events["objection"]["relation_refs"] == [position_id]
    assert events["best_response"]["relation_refs"] == [objection_id]
    assert events["best_response"]["source_refs"] == [note_id]
    assert {path: Path(path).read_bytes() for path in protected} == protected

    continued = record_event(
        session,
        event_file(
            tmp_path / "resume-debate.json",
            session_id,
            kind="resume",
            actor="researcher",
            origin="reported_observation",
            text="PEDIDO SINTÉTICO: retomar para encerrar o debate.",
        ),
    )
    assert continued.returncode == 0, continued.stderr
    closed = record_event(
        session,
        event_file(
            tmp_path / "close-debate.json",
            session_id,
            kind="close",
            actor="assistant",
            origin="model_derived",
            text="JULGAMENTO SINTÉTICO DO MODELO: ganho suficiente para encerrar.",
            relation_refs=[response_id, json.loads(dissent.stdout)["event_id"]],
        ),
    )
    assert closed.returncode == 0, closed.stderr
    assert json.loads(closed.stdout)["status"] == "closed"

    session_before_tamper = (session / "state.json").read_bytes()
    stored_source.write_bytes(stored_source.read_bytes() + b"\nALTERACAO SINTETICA.\n")
    stale = run_discussion("resume", "--session", str(session))
    assert stale.returncode == 2
    assert "Fonte mudou" in stale.stderr
    assert (session / "state.json").read_bytes() == session_before_tamper


def test_corpus_e_pesquisa_aberta_sao_distintos_e_indisponibilidade_nao_vira_fallback(
    tmp_path: Path,
) -> None:
    study_record = open_study(tmp_path)
    first_note, _ = create_contrary_note(tmp_path, study_record, "um")
    second_note, _ = create_contrary_note(tmp_path, study_record, "dois")
    execution = simulated_execution(tmp_path / "execution-corpus.json")
    corpus = tmp_path / "corpus-discussion"
    opened_corpus = run_discussion(
        "open",
        "--study-record",
        str(study_record),
        "--kind",
        "debate",
        "--evidence-scope",
        "closed_corpus",
        "--object",
        "QUESTÃO SINTÉTICA: como os dois contraexemplos limitam a posição?",
        "--source-note",
        str(first_note),
        "--source-note",
        str(second_note),
        "--execution-file",
        str(execution),
        "--destination",
        str(corpus),
    )
    assert opened_corpus.returncode == 0, opened_corpus.stderr
    corpus_state = json.loads(
        run_discussion("resume", "--session", str(corpus)).stdout
    )["state"]
    assert corpus_state["evidence_scope"] == "closed_corpus"
    assert len(corpus_state["evidence"]) == 2
    assert corpus_state["empirical_status"] == "bounded_by_registered_evidence"

    receipt = tmp_path / "transport-unavailable.json"
    unavailable = unavailable_independent_execution(
        tmp_path / "execution-unavailable.json", receipt
    )
    open_research = tmp_path / "open-research-discussion"
    opened_research = run_discussion(
        "open",
        "--study-record",
        str(study_record),
        "--kind",
        "debate",
        "--evidence-scope",
        "open_research",
        "--object",
        "QUESTÃO SINTÉTICA: quais evidências ainda precisariam ser buscadas?",
        "--execution-file",
        str(unavailable),
        "--destination",
        str(open_research),
    )
    assert opened_research.returncode == 0, opened_research.stderr
    research_state = json.loads(
        run_discussion("resume", "--session", str(open_research)).stdout
    )["state"]
    participant = research_state["execution"]["participants"][0]
    assert research_state["evidence_scope"] == "open_research"
    assert research_state["empirical_status"] == "research_open_not_completed"
    assert participant["model"] == "gpt-6-astra"
    assert participant["transport_status"] == "unavailable"
    assert participant["session_id"] is None
    assert participant["evidence"]["sha256"]

    unavailable_state_before = (open_research / "state.json").read_bytes()
    false_contribution = record_event(
        open_research,
        event_file(
            tmp_path / "false-independent-position.json",
            json.loads(opened_research.stdout)["session_id"],
            kind="position",
            actor="participant",
            origin="model_derived",
            text="POSIÇÃO SINTÉTICA indevidamente atribuída à sessão ausente.",
            participant_id="revisor-independente",
        ),
    )
    assert false_contribution.returncode == 2
    assert "indisponível não pode receber contribuição" in false_contribution.stderr
    assert (open_research / "state.json").read_bytes() == unavailable_state_before

    limitation = record_event(
        open_research,
        event_file(
            tmp_path / "transport-limitation.json",
            json.loads(opened_research.stdout)["session_id"],
            kind="open_question",
            actor="assistant",
            origin="model_derived",
            text=(
                "LIMITAÇÃO SINTÉTICA DO CONDUTOR: o desafio independente não ocorreu; "
                "a questão permanece aberta."
            ),
        ),
    )
    assert limitation.returncode == 0, limitation.stderr

    wrong_model = unavailable_independent_execution(
        tmp_path / "execution-fallback.json",
        tmp_path / "transport-fallback.json",
        model="gpt-5.6-sol",
    )
    fallback = run_discussion(
        "open",
        "--study-record",
        str(study_record),
        "--kind",
        "debate",
        "--evidence-scope",
        "open_research",
        "--object",
        "QUESTÃO SINTÉTICA: fallback indevido?",
        "--execution-file",
        str(wrong_model),
        "--destination",
        str(tmp_path / "fallback-nao-criado"),
    )
    assert fallback.returncode == 2
    assert "modelo do host" in fallback.stderr
    assert not (tmp_path / "fallback-nao-criado").exists()


def test_execucao_observada_exige_recibo_e_sessoes_independentes_distintas(
    tmp_path: Path,
) -> None:
    study_record = open_study(tmp_path)
    simulated_participant = simulated_execution(tmp_path / "base.json")
    participant = json.loads(simulated_participant.read_text(encoding="utf-8"))[
        "participants"
    ][0]
    missing_receipt = observed_execution(
        tmp_path / "execution-without-receipt.json",
        conductor_evidence=None,
        participants=[participant],
    )
    missing_destination = tmp_path / "missing-receipt-discussion"
    rejected_receipt = run_discussion(
        "open",
        "--study-record",
        str(study_record),
        "--kind",
        "debate",
        "--evidence-scope",
        "idea_only",
        "--object",
        "QUESTÃO SINTÉTICA: execução sem recibo?",
        "--execution-file",
        str(missing_receipt),
        "--destination",
        str(missing_destination),
    )
    assert rejected_receipt.returncode == 2
    assert "Condução observada exige evidência" in rejected_receipt.stderr
    assert not missing_destination.exists()

    conductor_receipt = tmp_path / "conductor-receipt.json"
    conductor_receipt.write_text('{"synthetic":true}\n', encoding="utf-8")
    repeated_session = "astra-sintetica-repetida"
    independent_participants: list[dict[str, Any]] = []
    for suffix in ("um", "dois"):
        receipt = tmp_path / f"astra-receipt-{suffix}.json"
        receipt.write_text('{"synthetic":true}\n', encoding="utf-8")
        independent_participants.append(
            {
                "participant_id": f"revisor-{suffix}",
                "label": f"Revisor sintético {suffix}",
                "role": "challenger",
                "context_kind": "independent_context",
                "model": "gpt-6-astra",
                "effort": "high",
                "session_id": repeated_session,
                "read_only": True,
                "transport_status": "observed",
                "evidence_path": str(receipt),
            }
        )
    repeated = observed_execution(
        tmp_path / "execution-repeated-session.json",
        conductor_evidence=conductor_receipt,
        participants=independent_participants,
    )
    repeated_destination = tmp_path / "repeated-session-discussion"
    rejected_session = run_discussion(
        "open",
        "--study-record",
        str(study_record),
        "--kind",
        "debate",
        "--evidence-scope",
        "idea_only",
        "--object",
        "QUESTÃO SINTÉTICA: sessões independentes repetidas?",
        "--execution-file",
        str(repeated),
        "--destination",
        str(repeated_destination),
    )
    assert rejected_session.returncode == 2
    assert "repetir session_id" in rejected_session.stderr
    assert not repeated_destination.exists()


def test_retomada_usa_snapshot_de_abertura_e_mostra_avanco_do_estudo(
    tmp_path: Path,
) -> None:
    study_record = open_study(tmp_path)
    opening_version = json.loads(study_record.read_text(encoding="utf-8"))["version"]
    session = tmp_path / "historical-discussion"
    opened = run_discussion(
        "open",
        "--study-record",
        str(study_record),
        "--kind",
        "grilling",
        "--evidence-scope",
        "idea_only",
        "--object",
        "IDEIA SINTÉTICA: discussão vinculada à versão de abertura.",
        "--execution-file",
        str(simulated_execution(tmp_path / "historical-execution.json")),
        "--destination",
        str(session),
    )
    assert opened.returncode == 0, opened.stderr
    state_before_progress = (session / "state.json").read_bytes()

    create_contrary_note(tmp_path, study_record, "posterior")
    current_version = json.loads(study_record.read_text(encoding="utf-8"))["version"]
    assert current_version == opening_version

    resumed = run_discussion("resume", "--session", str(session))

    assert resumed.returncode == 0, resumed.stderr
    output = json.loads(resumed.stdout)
    assert (session / "state.json").read_bytes() == state_before_progress
    assert output["state"]["study"]["record_version"] == opening_version
    assert output["study_progress"] == {
        "opening_version": opening_version,
        "current_version": current_version,
        "status": "advanced",
        "reconciliation": "required_if_scope_or_object_affected",
        "notice": (
            "O estudo avançou após a abertura; a discussão preserva o snapshot "
            "histórico e não trata essa versão como atual."
        ),
    }


def test_add_commands_expoe_integracao_sem_alterar_parser_central() -> None:
    from academic_research.discussion import add_commands

    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)
    add_commands(subparsers)
    parsed = parser.parse_args(
        [
            "discussion-open",
            "--study-record",
            "/tmp/estudo/registro.json",
            "--kind",
            "debate",
            "--evidence-scope",
            "open_research",
            "--object",
            "Questão sintética",
            "--execution-file",
            "/tmp/execution.json",
            "--destination",
            "/tmp/discussion",
        ]
    )
    assert parsed.command == "discussion-open"
    assert callable(parsed.handler)
