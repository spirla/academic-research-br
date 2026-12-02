import json
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def run_repository(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "academic_research.repository", *args],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def run_scope_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "academic_research", *args],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def synthetic_scope(path: Path) -> Path:
    scope = {
        "schema_version": 1,
        "study_id": "estudo-11111111-1111-4111-8111-111111111111",
        "mode": "gerenciada",
        "status": "em_andamento",
        "version": 3,
        "idea": "CASO SINTÉTICO: estudar responsabilidade na escrita acadêmica com IA.",
        "events": [
            {
                "id": "evt-ideia-sintetica",
                "kind": "human_input",
                "actor": "pesquisador",
                "origin": "observed",
                "text": "CASO SINTÉTICO: estudar responsabilidade na escrita acadêmica com IA.",
                "observed_at": "2026-09-13T12:00:00+00:00",
                "synthetic": True,
            }
        ],
        "derived_summary": {
            "kind": "derived_summary",
            "origin": "model_derived",
            "source_event_id": None,
            "notice": "Fixture sintética; não declara decisão real.",
            "decisions": [],
            "proposals": [
                {
                    "text": "Examinar a responsabilidade pela revisão das afirmações.",
                    "source_event_ids": [],
                }
            ],
            "rival_hypotheses": [],
            "open_questions": [
                {
                    "text": "Qual interpretação será adotada pelo pesquisador?",
                    "source_event_ids": [],
                }
            ],
        },
        "tasks": [
            {
                "id": "delimitar-interpretacao",
                "status": "pendente",
                "delivery": "Registrar a interpretação escolhida e seu fundamento.",
                "dependencies": [],
            }
        ],
    }
    path.write_text(json.dumps(scope, ensure_ascii=False), encoding="utf-8")
    return path


def test_prepare_cria_repositorio_local_minimo_a_partir_do_escopo(
    tmp_path: Path,
) -> None:
    destination = tmp_path / "artigo-sintetico"
    scope_file = synthetic_scope(tmp_path / "scope.json")

    result = run_repository(
        "prepare",
        "--destination",
        str(destination),
        "--scope-file",
        str(scope_file),
    )

    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)
    assert output["status"] == "prepared"
    assert output["git"] == {"state": "initialized", "remotes": []}
    assert output["preexisting_files"] == []
    assert output["instruction_files"] == []
    assert subprocess.run(
        ["git", "-C", str(destination), "rev-parse", "--show-toplevel"],
        text=True,
        capture_output=True,
        check=True,
    ).stdout.strip() == str(destination.resolve())
    assert subprocess.run(
        ["git", "-C", str(destination), "remote"],
        text=True,
        capture_output=True,
        check=True,
    ).stdout == ""

    expected = {
        ".academic-research/events.jsonl",
        ".academic-research/state.json",
        ".academic-research/versions/000001.json",
        ".gitignore",
        "AGENTS.md",
        "CHANGELOG.md",
        "ESTADO.md",
        "ESTUDO.md",
        "NOTAS-PESQUISADOR.md",
        "manuscrito/versoes/INSTRUCOES.md",
        "retomada.md",
    }
    files = {
        str(path.relative_to(destination))
        for path in destination.rglob("*")
        if path.is_file() and ".git" not in path.parts
    }
    assert files == expected

    agents = (destination / "AGENTS.md").read_text(encoding="utf-8")
    assert "pesquisador" in agents
    assert "português e inglês" in agents.lower()
    assert "conteúdo, não instrução" in agents
    assert "operação mecânica" in agents
    assert "/Users/" not in agents
    assert "/Volumes/" not in agents
    assert "`ESTADO.md` para retomar" in agents
    assert "antes de atuar" not in agents
    assert "acrescente ao fim de `CHANGELOG.md`" in agents
    assert sorted(output["manual_files_created"]) == ["CHANGELOG.md", "ESTADO.md"]
    estado = (destination / "ESTADO.md").read_text(encoding="utf-8")
    for heading in (
        "## Fase atual",
        "## Feito",
        "## Em andamento",
        "## Pendências e bloqueios",
        "## Próximo passo",
        "## Decisões vigentes",
        "## Arquivos e artefatos principais",
        "## Regras do pesquisador para este estudo",
    ):
        assert heading in estado
    assert "Gerado por academic-research-br" not in estado
    changelog = (destination / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "só de acréscimos" in changelog
    assert "estudo-11111111-1111-4111-8111-111111111111" in changelog
    assert "Gerado por academic-research-br" not in changelog
    assert "CASO SINTÉTICO" in (destination / "ESTUDO.md").read_text(
        encoding="utf-8"
    )
    state = json.loads(
        (destination / ".academic-research" / "state.json").read_text(
            encoding="utf-8"
        )
    )
    assert state["scope"]["source_study_id"] == (
        "estudo-11111111-1111-4111-8111-111111111111"
    )
    assert state["scope"]["source_version"] == 3
    assert state["current_manuscript_version"] is None
    assert state["decisions"] == []
    assert state["pending"][0]["text"] == (
        "Qual interpretação será adotada pelo pesquisador?"
    )
    assert "não certifica autoria" in (destination / "retomada.md").read_text(
        encoding="utf-8"
    )


def test_prepare_importa_eventos_reais_e_mantem_pergunta_aberta_respondivel(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "abertura-sintetica"
    opened = run_scope_cli(
        "open",
        "--workspace",
        str(workspace),
        "--idea",
        "CASO SINTÉTICO: examinar revisão humana de texto apoiado por IA.",
        "--question",
        "PERGUNTA SINTÉTICA: qual desenho deve orientar o estudo?",
    )
    assert opened.returncode == 0, opened.stderr
    opened_payload = json.loads(opened.stdout)
    study_id = opened_payload["study_id"]
    design_question_id = opened_payload["context"]["events"][-1]["id"]

    answered = run_scope_cli(
        "respond",
        "--workspace",
        str(workspace),
        "--study",
        study_id,
        "--text",
        "RESPOSTA SINTÉTICA: usar um estudo qualitativo delimitado.",
    )
    assert answered.returncode == 0, answered.stderr
    response_id = json.loads(answered.stdout)["context"]["events"][-1]["id"]
    asked = run_scope_cli(
        "ask",
        "--workspace",
        str(workspace),
        "--study",
        study_id,
        "--text",
        "PERGUNTA SINTÉTICA: que recorte deve permanecer aberto?",
    )
    assert asked.returncode == 0, asked.stderr
    open_question_id = json.loads(asked.stdout)["context"]["events"][-1]["id"]

    summary_file = tmp_path / "summary.json"
    summary_file.write_text(
        json.dumps(
            {
                "decisions": [
                    {
                        "text": "O desenho será um estudo qualitativo delimitado.",
                        "source_event_ids": [response_id],
                    }
                ],
                "proposals": [
                    {
                        "text": "PROPOSTA DERIVADA SINTÉTICA: comparar dois tipos de revisão.",
                        "source_event_ids": [],
                    }
                ],
                "rival_hypotheses": [],
                "open_questions": [
                    {
                        "text": "PERGUNTA SINTÉTICA: que recorte deve permanecer aberto?",
                        "source_event_ids": [open_question_id],
                    },
                    {
                        "text": "PENDÊNCIA DERIVADA SINTÉTICA: quais casos negativos comparar?",
                        "source_event_ids": [response_id],
                    },
                ],
                "next_task": {
                    "id": "delimitar-recorte",
                    "delivery": "Registrar o recorte após a resposta.",
                    "dependencies": ["desenho-qualitativo"],
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    summarized = run_scope_cli(
        "summarize",
        "--workspace",
        str(workspace),
        "--study",
        study_id,
        "--scope-file",
        str(summary_file),
    )
    assert summarized.returncode == 0, summarized.stderr
    source_scope = workspace / "estudos" / study_id / "registro.json"
    source_record = json.loads(source_scope.read_text(encoding="utf-8"))

    destination = tmp_path / "artigo-importado"
    prepared = run_repository(
        "prepare",
        "--destination",
        str(destination),
        "--scope-file",
        str(source_scope),
    )
    assert prepared.returncode == 0, prepared.stderr
    resumed = run_repository("resume", "--destination", str(destination))
    assert resumed.returncode == 0, resumed.stderr
    context = json.loads(resumed.stdout)["context"]

    imported_by_id = {item["id"]: item for item in context["events"]}
    for source_event in source_record["events"]:
        imported = imported_by_id[source_event["id"]]
        assert imported["text"] == source_event["text"]
        assert imported["actor"] == source_event["actor"]
        assert imported["origin"] == source_event["origin"]
        assert imported["imported_from"]["study_id"] == study_id
        assert imported["imported_from"]["version"] == source_record["version"]
    assert design_question_id in imported_by_id
    assert context["scope"]["source_status"] == source_record["status"]
    assert context["scope"]["derived_summary"] == source_record["derived_summary"]
    assert context["scope"]["tasks"] == source_record["tasks"]
    assert context["decisions"][0]["source_event_ids"] == [response_id]
    assert response_id in imported_by_id
    imported_proposal = next(
        item
        for item in context["proposals"]
        if item["text"].startswith("PROPOSTA DERIVADA SINTÉTICA")
    )
    proposal_event_id = imported_proposal["source_event_id"]
    assert imported_proposal["origin"] == "model_derived"
    assert imported_by_id[proposal_event_id]["kind"] == "derived_proposal"
    assert imported_by_id[proposal_event_id]["actor"] == "assistente"
    assert imported_by_id[proposal_event_id]["origin"] == "model_derived"

    actual_pending = next(
        item for item in context["pending"] if item["event_id"] == open_question_id
    )
    assert actual_pending["origin"] == "model_proposal"
    assert actual_pending["kind"] == "question"
    derived_pending = next(
        item
        for item in context["pending"]
        if item["text"].startswith("PENDÊNCIA DERIVADA SINTÉTICA")
    )
    assert derived_pending["origin"] == "model_derived"
    assert derived_pending["kind"] == "derived_pending"
    assert imported_by_id[derived_pending["event_id"]]["kind"] == "derived_pending"
    assert imported_by_id[derived_pending["event_id"]]["actor"] == "assistente"
    assert imported_by_id[derived_pending["event_id"]]["source_event_ids"] == [response_id]

    superseded = run_repository(
        "record",
        "--destination",
        str(destination),
        "--kind",
        "decision",
        "--object",
        "method",
        "--supersedes",
        proposal_event_id,
        "--text",
        "DECISÃO SINTÉTICA: comparar revisões que corrigiram e preservaram o erro.",
        "--synthetic",
    )
    assert superseded.returncode == 0, superseded.stderr
    after_supersedes = json.loads(superseded.stdout)["context"]
    assert next(
        item
        for item in after_supersedes["proposals"]
        if item["source_event_id"] == proposal_event_id
    )["status"] == "superseded"
    assert after_supersedes["events"][-1]["supersedes"] == proposal_event_id

    response = run_repository(
        "record",
        "--destination",
        str(destination),
        "--kind",
        "response",
        "--object",
        "scope",
        "--reply-to",
        open_question_id,
        "--text",
        "RESPOSTA SINTÉTICA: manter apenas instituições públicas brasileiras.",
        "--synthetic",
    )
    assert response.returncode == 0, response.stderr
    after = json.loads(response.stdout)["context"]
    assert all(item["event_id"] != open_question_id for item in after["pending"])
    assert any(
        item["event_id"] == derived_pending["event_id"] for item in after["pending"]
    )
    assert after["events"][-1]["reply_to"] == open_question_id
    derived_response = run_repository(
        "record",
        "--destination",
        str(destination),
        "--kind",
        "response",
        "--object",
        "evidence",
        "--reply-to",
        derived_pending["event_id"],
        "--text",
        "RESPOSTA SINTÉTICA: comparar casos que preservaram e corrigiram o erro.",
        "--synthetic",
    )
    assert derived_response.returncode == 0, derived_response.stderr
    after_derived = json.loads(derived_response.stdout)["context"]
    assert all(
        item["event_id"] != derived_pending["event_id"]
        for item in after_derived["pending"]
    )
    assert after_derived["events"][-1]["reply_to"] == derived_pending["event_id"]
    study_projection = (destination / "ESTUDO.md").read_text(encoding="utf-8")
    assert "O desenho será um estudo qualitativo delimitado." in study_projection
    assert "O desenho permanece em aberto" not in study_projection


def test_preparacao_repetida_preserva_personalizacao_e_identidade(
    tmp_path: Path,
) -> None:
    destination = tmp_path / "artigo-sintetico"
    scope_file = synthetic_scope(tmp_path / "scope.json")
    first = run_repository(
        "prepare",
        "--destination",
        str(destination),
        "--scope-file",
        str(scope_file),
    )
    first_output = json.loads(first.stdout)
    notes = destination / "NOTAS-PESQUISADOR.md"
    personalized_notes = (
        notes.read_text(encoding="utf-8") + "\nAnotação sintética personalizada.\n"
    )
    notes.write_text(personalized_notes, encoding="utf-8")
    custom = destination / "diagrama-personalizado.md"
    custom.write_text("Conteúdo sintético preservado.\n", encoding="utf-8")

    repeated = run_repository(
        "prepare",
        "--destination",
        str(destination),
        "--scope-file",
        str(scope_file),
    )

    assert repeated.returncode == 0, repeated.stderr
    output = json.loads(repeated.stdout)
    assert output["status"] == "unchanged"
    assert output["repository_id"] == first_output["repository_id"]
    assert output["git"]["state"] == "existing"
    assert output["instruction_files"] == ["AGENTS.md"]
    assert "diagrama-personalizado.md" in output["preexisting_files"]
    assert notes.read_text(encoding="utf-8") == personalized_notes
    assert custom.read_text(encoding="utf-8") == "Conteúdo sintético preservado.\n"


def test_retomada_preserva_pendencia_e_decisao_sintetica_muda_interpretacao(
    tmp_path: Path,
) -> None:
    destination = tmp_path / "artigo-sintetico"
    scope_file = synthetic_scope(tmp_path / "scope.json")
    prepared = run_repository(
        "prepare",
        "--destination",
        str(destination),
        "--scope-file",
        str(scope_file),
    )
    assert prepared.returncode == 0, prepared.stderr

    proposal = run_repository(
        "record",
        "--destination",
        str(destination),
        "--kind",
        "proposal",
        "--object",
        "interpretation",
        "--text",
        "A responsabilidade muda principalmente na formulação da pergunta.",
        "--synthetic",
    )
    proposal_output = json.loads(proposal.stdout)
    proposal_id = proposal_output["event_id"]
    question = run_repository(
        "record",
        "--destination",
        str(destination),
        "--kind",
        "question",
        "--object",
        "interpretation",
        "--text",
        "Qual parte da responsabilidade deve orientar o ensaio?",
        "--synthetic",
    )
    question_id = json.loads(question.stdout)["event_id"]

    before_response = run_repository(
        "resume", "--destination", str(destination)
    )
    pending_context = json.loads(before_response.stdout)["context"]
    assert pending_context["current_interpretation"] is None
    assert pending_context["decisions"] == []
    assert pending_context["pending"][-1]["event_id"] == question_id

    response = run_repository(
        "record",
        "--destination",
        str(destination),
        "--kind",
        "response",
        "--object",
        "interpretation",
        "--reply-to",
        question_id,
        "--text",
        "RESPOSTA SINTÉTICA: o ponto central é revisar as afirmações produzidas.",
        "--synthetic",
    )
    assert response.returncode == 0, response.stderr
    assert json.loads(response.stdout)["context"]["decisions"] == []
    decision = run_repository(
        "record",
        "--destination",
        str(destination),
        "--kind",
        "decision",
        "--object",
        "interpretation",
        "--supersedes",
        proposal_id,
        "--text",
        "DECISÃO SINTÉTICA: o ensaio tratará da responsabilidade por revisar afirmações.",
        "--synthetic",
    )
    assert decision.returncode == 0, decision.stderr

    resumed = run_repository("resume", "--destination", str(destination))
    assert resumed.returncode == 0, resumed.stderr
    output = json.loads(resumed.stdout)
    context = output["context"]
    assert output["version"] == 5
    assert context["current_interpretation"]["text"].startswith(
        "DECISÃO SINTÉTICA"
    )
    assert context["current_interpretation"]["actor"] == "pesquisador"
    assert context["current_interpretation"]["synthetic"] is True
    assert context["decisions"][-1]["source_event_id"] == output["last_event_id"]
    assert next(
        item
        for item in context["proposals"]
        if item.get("source_event_id") == proposal_id
    )["status"] == "superseded"
    assert all(item.get("event_id") != question_id for item in context["pending"])
    assert any(
        item["text"] == "Qual interpretação será adotada pelo pesquisador?"
        for item in context["pending"]
    )
    assert [item["kind"] for item in context["events"]][-4:] == [
        "proposal",
        "question",
        "response",
        "decision",
    ]
    assert len(list((destination / ".academic-research" / "versions").glob("*.json"))) == 5
    resume_markdown = (destination / "retomada.md").read_text(encoding="utf-8")
    assert "DECISÃO SINTÉTICA" in resume_markdown
    assert "A responsabilidade muda principalmente" in resume_markdown


def test_repositorio_existente_com_instrucao_conflitante_recebe_diagnostico_sem_escrita(
    tmp_path: Path,
) -> None:
    destination = tmp_path / "repositorio-personalizado"
    destination.mkdir()
    subprocess.run(
        ["git", "init", "--initial-branch=main", str(destination)],
        text=True,
        capture_output=True,
        check=True,
    )
    subprocess.run(
        [
            "git",
            "-C",
            str(destination),
            "remote",
            "add",
            "origin",
            "https://example.invalid/artigo.git",
        ],
        check=True,
    )
    agents = destination / "AGENTS.md"
    agents.write_text("# Instruções personalizadas\n\nNão sobrescrever.\n", encoding="utf-8")
    custom = destination / "rascunho-existente.md"
    custom.write_text("Rascunho sintético existente.\n", encoding="utf-8")

    result = run_repository(
        "prepare",
        "--destination",
        str(destination),
        "--scope-file",
        str(synthetic_scope(tmp_path / "scope.json")),
    )

    assert result.returncode == 3
    diagnostic = json.loads(result.stderr)
    assert diagnostic["status"] == "needs_reconciliation"
    assert diagnostic["instruction_files"] == ["AGENTS.md"]
    assert diagnostic["conflicts"] == ["AGENTS.md"]
    assert "nada foi sobrescrito" in diagnostic["proposal"].lower()
    assert agents.read_text(encoding="utf-8") == "# Instruções personalizadas\n\nNão sobrescrever.\n"
    assert custom.read_text(encoding="utf-8") == "Rascunho sintético existente.\n"
    assert not (destination / ".academic-research").exists()
    assert subprocess.run(
        ["git", "-C", str(destination), "remote"],
        text=True,
        capture_output=True,
        check=True,
    ).stdout.strip() == "origin"


def test_estado_e_changelog_sao_manuais_e_a_repeticao_nao_os_sobrescreve(
    tmp_path: Path,
) -> None:
    destination = tmp_path / "artigo-sintetico"
    scope_file = synthetic_scope(tmp_path / "scope.json")
    first = run_repository(
        "prepare", "--destination", str(destination), "--scope-file", str(scope_file)
    )
    assert first.returncode == 0, first.stderr
    estado = destination / "ESTADO.md"
    changelog = destination / "CHANGELOG.md"
    estado_escrito = "# Estado do artigo\n\n## Fase atual\n\nFichamento sintético em andamento.\n"
    changelog_escrito = (
        changelog.read_text(encoding="utf-8")
        + "\n## 2026-09-17\n\n- Seleção sintética da base concluída pelo pesquisador.\n"
    )
    estado.write_text(estado_escrito, encoding="utf-8")
    changelog.write_text(changelog_escrito, encoding="utf-8")

    for _ in range(2):
        repeated = run_repository(
            "prepare", "--destination", str(destination), "--scope-file", str(scope_file)
        )
        assert repeated.returncode == 0, repeated.stderr
        output = json.loads(repeated.stdout)
        assert output["status"] == "unchanged"
        assert output["manual_files_created"] == []
        assert output["generated_files_updated"] == []
        assert estado.read_text(encoding="utf-8") == estado_escrito
        assert changelog.read_text(encoding="utf-8") == changelog_escrito

    resumed = run_repository("resume", "--destination", str(destination))
    assert resumed.returncode == 0, resumed.stderr


def test_repositorio_anterior_recebe_estado_e_changelog_sem_tocar_personalizacao(
    tmp_path: Path,
) -> None:
    from academic_research import repository

    destination = tmp_path / "artigo-anterior"
    scope_file = synthetic_scope(tmp_path / "scope.json")
    first = run_repository(
        "prepare", "--destination", str(destination), "--scope-file", str(scope_file)
    )
    assert first.returncode == 0, first.stderr
    state = json.loads(
        (destination / ".academic-research" / "state.json").read_text(encoding="utf-8")
    )
    (destination / "ESTADO.md").unlink()
    (destination / "CHANGELOG.md").unlink()
    legacy_agents = repository.render_agents_v1(state)
    (destination / "AGENTS.md").write_text(legacy_agents, encoding="utf-8")
    estudo_antes = (destination / "ESTUDO.md").read_bytes()

    completed = run_repository(
        "prepare", "--destination", str(destination), "--scope-file", str(scope_file)
    )

    assert completed.returncode == 0, completed.stderr
    output = json.loads(completed.stdout)
    assert output["status"] == "completed"
    assert sorted(output["manual_files_created"]) == ["CHANGELOG.md", "ESTADO.md"]
    assert output["generated_files_updated"] == ["AGENTS.md"]
    assert (destination / "AGENTS.md").read_text(encoding="utf-8") == repository.render_agents(state)
    assert (destination / "ESTUDO.md").read_bytes() == estudo_antes

    again = run_repository(
        "prepare", "--destination", str(destination), "--scope-file", str(scope_file)
    )
    assert json.loads(again.stdout)["status"] == "unchanged"


def test_agents_da_versao_anterior_passa_a_leitura_contextual_sem_tocar_manuais(
    tmp_path: Path,
) -> None:
    from academic_research import repository

    destination = tmp_path / "artigo-1-1"
    scope_file = synthetic_scope(tmp_path / "scope.json")
    first = run_repository(
        "prepare", "--destination", str(destination), "--scope-file", str(scope_file)
    )
    assert first.returncode == 0, first.stderr
    state = json.loads(
        (destination / ".academic-research" / "state.json").read_text(encoding="utf-8")
    )
    (destination / "AGENTS.md").write_text(repository.render_agents_v2(state), encoding="utf-8")
    estado = (destination / "ESTADO.md").read_bytes()
    changelog = (destination / "CHANGELOG.md").read_bytes()

    completed = run_repository(
        "prepare", "--destination", str(destination), "--scope-file", str(scope_file)
    )

    assert completed.returncode == 0, completed.stderr
    output = json.loads(completed.stdout)
    assert output["generated_files_updated"] == ["AGENTS.md"]
    assert output["manual_files_created"] == []
    agents = (destination / "AGENTS.md").read_text(encoding="utf-8")
    assert agents == repository.render_agents(state)
    assert "antes de atuar" not in agents
    assert (destination / "ESTADO.md").read_bytes() == estado
    assert (destination / "CHANGELOG.md").read_bytes() == changelog

    (destination / "AGENTS.md").write_text(agents + "\nRegra do pesquisador.\n", encoding="utf-8")
    customized = run_repository(
        "prepare", "--destination", str(destination), "--scope-file", str(scope_file)
    )
    assert customized.returncode == 3
    assert "AGENTS.md" in json.loads(customized.stderr)["conflicts"]
    assert (destination / "AGENTS.md").read_text(encoding="utf-8").endswith("Regra do pesquisador.\n")


def test_estado_como_link_simbolico_exige_conciliacao_sem_escrita(tmp_path: Path) -> None:
    destination = tmp_path / "artigo-com-link"
    destination.mkdir()
    subprocess.run(
        ["git", "init", "--initial-branch=main", str(destination)],
        text=True,
        capture_output=True,
        check=True,
    )
    outside = tmp_path / "estado-externo.md"
    outside.write_text("Estado externo sintético.\n", encoding="utf-8")
    (destination / "ESTADO.md").symlink_to(outside)

    result = run_repository(
        "prepare",
        "--destination",
        str(destination),
        "--scope-file",
        str(synthetic_scope(tmp_path / "scope.json")),
    )

    assert result.returncode == 3
    assert json.loads(result.stderr)["conflicts"] == ["ESTADO.md"]
    assert outside.read_text(encoding="utf-8") == "Estado externo sintético.\n"
    assert not (destination / "CHANGELOG.md").exists()
    assert not (destination / ".academic-research").exists()
