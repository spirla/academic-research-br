import json
import shutil
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "academic_research", *args],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def test_abertura_cria_estudo_gerenciado_e_uma_pergunta_de_escopo(tmp_path: Path) -> None:
    result = run_cli(
        "open",
        "--workspace",
        str(tmp_path),
        "--idea",
        "Quero investigar como a escrita com IA altera a revisão acadêmica.",
        "--mode",
        "gerenciada",
        "--question",
        "Que aspecto da revisão acadêmica muda no caso que você quer estudar?",
    )

    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)
    assert output["mode"] == "gerenciada"
    assert output["next_question"] == "Que aspecto da revisão acadêmica muda no caso que você quer estudar?"
    study_dir = tmp_path / "estudos" / output["study_id"]
    record = json.loads((study_dir / "registro.json").read_text(encoding="utf-8"))
    assert record["schema_version"] == 1
    assert record["events"][0]["kind"] == "human_input"
    assert record["events"][0]["text"] == "Quero investigar como a escrita com IA altera a revisão acadêmica."
    assert record["events"][1]["kind"] == "assistant_question"
    assert record["events"][1]["text"] == output["next_question"]
    assert (study_dir / "escopo.md").is_file()


def test_auxiliar_funciona_fora_da_raiz_depois_de_mover_o_plugin(tmp_path: Path) -> None:
    plugin_root = tmp_path / "plugin-movido"
    shutil.copytree(PROJECT_ROOT / "academic_research", plugin_root / "academic_research")
    shutil.copytree(PROJECT_ROOT / "scripts", plugin_root / "scripts")
    article_root = tmp_path / "repositorio-do-artigo"
    article_root.mkdir()
    workspace = tmp_path / "registros"

    result = subprocess.run(
        [
            sys.executable,
            str(plugin_root / "scripts" / "academic-research"),
            "open",
            "--workspace",
            str(workspace),
            "--idea",
            "Pedido pontual já delimitado.",
            "--mode",
            "leve",
        ],
        cwd=article_root,
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)
    assert output["mode"] == "leve"
    assert (workspace / "estudos" / output["study_id"] / "registro.json").is_file()


def test_suspensao_e_retomada_preservam_dialogo_e_pergunta_aberta(tmp_path: Path) -> None:
    opening = run_cli(
        "open",
        "--workspace",
        str(tmp_path),
        "--idea",
        "Quero estudar como pesquisadores revisam texto com IA.",
        "--mode",
        "gerenciada",
        "--question",
        "Qual problema observado torna esse estudo necessário?",
    )
    opened = json.loads(opening.stdout)
    study_id = opened["study_id"]

    response = run_cli(
        "respond",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--text",
        "Não sei se a revisão melhora o argumento ou apenas a fluência.",
    )
    assert json.loads(response.stdout)["next_question"] is None

    question = "Que evidência distinguiria melhora do argumento de mera fluência?"
    asked = run_cli(
        "ask",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--text",
        question,
    )
    assert json.loads(asked.stdout)["next_question"] == question

    suspended = run_cli(
        "suspend",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--text",
        "Preciso localizar exemplos antes de responder.",
    )
    assert json.loads(suspended.stdout)["status"] == "suspenso"

    resumed_result = run_cli(
        "resume", "--workspace", str(tmp_path), "--study", study_id
    )
    assert resumed_result.returncode == 0, resumed_result.stderr
    resumed = json.loads(resumed_result.stdout)
    assert resumed["status"] == "em_andamento"
    assert resumed["next_question"] == question
    assert resumed["context"]["idea_literal"] == "Quero estudar como pesquisadores revisam texto com IA."
    assert [item["kind"] for item in resumed["context"]["events"]] == [
        "human_input",
        "assistant_question",
        "human_response",
        "assistant_question",
        "suspension",
        "resumption",
    ]
    assert resumed["context"]["responses"][0]["text"] == (
        "Não sei se a revisão melhora o argumento ou apenas a fluência."
    )

    study_dir = tmp_path / "estudos" / study_id
    snapshots = sorted((study_dir / "versoes").glob("*.json"))
    assert [path.name for path in snapshots] == [
        "000001.json",
        "000002.json",
        "000003.json",
        "000004.json",
        "000005.json",
    ]
    first_version = json.loads(snapshots[0].read_text(encoding="utf-8"))
    assert first_version["version"] == 1
    assert len(first_version["events"]) == 2


def test_cli_nao_fabrica_resposta_nem_empilha_perguntas(tmp_path: Path) -> None:
    opening = run_cli(
        "open",
        "--workspace",
        str(tmp_path),
        "--idea",
        "Quero examinar uma edição pontual.",
    )
    opened = json.loads(opening.stdout)
    study_id = opened["study_id"]

    response_without_question = run_cli(
        "respond",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--text",
        "Uma resposta que não foi solicitada.",
    )
    assert response_without_question.returncode == 2
    assert "pergunta aberta" in response_without_question.stderr

    first_question = run_cli(
        "ask",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--text",
        "Qual é a mudança delimitada?",
    )
    assert first_question.returncode == 0

    empty_response = run_cli(
        "respond",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--text",
        "",
    )
    assert empty_response.returncode == 2
    assert "vazio" in empty_response.stderr

    stacked_question = run_cli(
        "ask",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--text",
        "Qual é o público?",
    )
    assert stacked_question.returncode == 2
    assert "pergunta aberta" in stacked_question.stderr

    study_dir = tmp_path / "estudos" / study_id
    record = json.loads((study_dir / "registro.json").read_text(encoding="utf-8"))
    assert record["version"] == 2
    assert [item["kind"] for item in record["events"]] == [
        "human_input",
        "assistant_question",
    ]


def test_estudo_fica_confinado_e_versao_existente_nao_e_sobrescrita(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "workspace"
    opening = run_cli(
        "open",
        "--workspace",
        str(workspace),
        "--idea",
        "Ideia controlada.",
    )
    opened = json.loads(opening.stdout)
    study_id = opened["study_id"]
    study_dir = workspace / "estudos" / study_id

    outside = tmp_path / "outside"
    outside.mkdir()
    outside_record = outside / "registro.json"
    outside_record.write_text("sentinela\n", encoding="utf-8")
    escaped = run_cli(
        "resume",
        "--workspace",
        str(workspace),
        "--study",
        "../../outside",
    )
    assert escaped.returncode == 2
    assert "identificador" in escaped.stderr
    assert outside_record.read_text(encoding="utf-8") == "sentinela\n"

    symlink = workspace / "estudos" / "estudo-00000000-0000-0000-0000-000000000000"
    symlink.symlink_to(outside, target_is_directory=True)
    linked = run_cli(
        "resume",
        "--workspace",
        str(workspace),
        "--study",
        symlink.name,
    )
    assert linked.returncode == 2
    assert outside_record.read_text(encoding="utf-8") == "sentinela\n"

    notes = study_dir / "notas-pesquisador.md"
    notes.write_text("Anotação preservada.\n", encoding="utf-8")
    collision = study_dir / "versoes" / "000002.json"
    collision.write_text("versão preexistente\n", encoding="utf-8")
    failed_update = run_cli(
        "ask",
        "--workspace",
        str(workspace),
        "--study",
        study_id,
        "--text",
        "Qual é o problema?",
    )
    assert failed_update.returncode == 2
    assert "versão 2" in failed_update.stderr
    assert collision.read_text(encoding="utf-8") == "versão preexistente\n"
    assert notes.read_text(encoding="utf-8") == "Anotação preservada.\n"
    current = json.loads((study_dir / "registro.json").read_text(encoding="utf-8"))
    assert current["version"] == 1
    assert [item["kind"] for item in current["events"]] == ["human_input"]


def test_dispensa_expressa_fecha_pergunta_sem_marcar_entrega_concluida(
    tmp_path: Path,
) -> None:
    opening = run_cli(
        "open",
        "--workspace",
        str(tmp_path),
        "--idea",
        "Quero apenas revisar um parágrafo já delimitado.",
        "--question",
        "Você quer ampliar isso para um projeto gerenciado?",
    )
    opened = json.loads(opening.stdout)

    waived_result = run_cli(
        "waive",
        "--workspace",
        str(tmp_path),
        "--study",
        opened["study_id"],
        "--text",
        "Dispenso o grilling adicional para este pedido pontual.",
    )

    assert waived_result.returncode == 0, waived_result.stderr
    waived = json.loads(waived_result.stdout)
    assert waived["status"] == "dispensado"
    assert waived["next_question"] is None
    assert waived["context"]["tasks"][0]["status"] == "dispensado"
    assert "concluido" not in json.dumps(waived, ensure_ascii=False).lower()
    assert waived["context"]["events"][-1]["kind"] == "waiver"
    assert waived["context"]["events"][-1]["text"] == (
        "Dispenso o grilling adicional para este pedido pontual."
    )

    resumed_result = run_cli(
        "resume", "--workspace", str(tmp_path), "--study", opened["study_id"]
    )
    resumed = json.loads(resumed_result.stdout)
    assert resumed["status"] == "em_andamento"
    assert resumed["context"]["tasks"][0]["status"] == "em_andamento"


def test_resumo_derivado_separa_categorias_e_delimita_proxima_entrega(
    tmp_path: Path,
) -> None:
    opening = run_cli(
        "open",
        "--workspace",
        str(tmp_path),
        "--idea",
        "Quero estudar revisão acadêmica com IA.",
        "--mode",
        "gerenciada",
        "--question",
        "Qual mudança você pretende examinar?",
    )
    opened = json.loads(opening.stdout)
    study_id = opened["study_id"]
    response = run_cli(
        "respond",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--text",
        "Quero examinar a qualidade das objeções durante a revisão.",
    )
    response_event = json.loads(response.stdout)["context"]["events"][-1]
    scope_file = tmp_path / "escopo-derivado.json"
    scope_file.write_text(
        json.dumps(
            {
                "decisions": [
                    {
                        "text": "Examinar a qualidade das objeções durante a revisão.",
                        "source_event_ids": [response_event["id"]],
                    }
                ],
                "proposals": [
                    {
                        "text": "Comparar revisões com e sem grilling.",
                        "source_event_ids": [],
                    }
                ],
                "rival_hypotheses": [
                    {
                        "text": "O ganho observado pode decorrer apenas de mais tempo de revisão.",
                        "source_event_ids": [],
                    }
                ],
                "open_questions": [
                    {
                        "text": "Como avaliar a qualidade de uma objeção?",
                        "source_event_ids": [],
                    }
                ],
                "next_task": {
                    "id": "definir-criterio-objeção",
                    "delivery": "Definir um critério examinável para a qualidade das objeções.",
                    "dependencies": ["selecionar-exemplos-de-revisão"],
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    summarized_result = run_cli(
        "summarize",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--scope-file",
        str(scope_file),
    )

    assert summarized_result.returncode == 0, summarized_result.stderr
    summarized = json.loads(summarized_result.stdout)
    summary = summarized["context"]["derived_summary"]
    assert summary["origin"] == "model_derived"
    assert summary["decisions"][0]["source_event_ids"] == [response_event["id"]]
    assert summary["proposals"][0]["text"] == "Comparar revisões com e sem grilling."
    assert summary["rival_hypotheses"][0]["text"].startswith("O ganho observado")
    assert summary["open_questions"][0]["text"] == "Como avaliar a qualidade de uma objeção?"
    assert summarized["context"]["tasks"] == [
        {
            "id": "definir-criterio-objeção",
            "status": "pendente",
            "delivery": "Definir um critério examinável para a qualidade das objeções.",
            "dependencies": ["selecionar-exemplos-de-revisão"],
        }
    ]
    assert summarized["context"]["events"][-1]["kind"] == "scope_summary"

    scope_markdown = (
        tmp_path / "estudos" / study_id / "escopo.md"
    ).read_text(encoding="utf-8")
    assert "Arquivo gerado" in scope_markdown
    assert "## Decisões atribuídas ao pesquisador" in scope_markdown
    assert response_event["id"] in scope_markdown
    assert "## Propostas da IA" in scope_markdown
    assert "## Hipóteses rivais" in scope_markdown
    assert "## Pendências" in scope_markdown
    assert "## Próxima tarefa" in scope_markdown


def test_retomada_rejeita_registro_adulterado_sem_criar_nova_versao(
    tmp_path: Path,
) -> None:
    opening = run_cli(
        "open",
        "--workspace",
        str(tmp_path),
        "--idea",
        "Ideia que deve permanecer ligada ao identificador original.",
    )
    opened = json.loads(opening.stdout)
    study_dir = tmp_path / "estudos" / opened["study_id"]
    current_path = study_dir / "registro.json"
    current = json.loads(current_path.read_text(encoding="utf-8"))
    current["study_id"] = "estudo-00000000-0000-0000-0000-000000000000"
    current_path.write_text(
        json.dumps(current, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    resumed = run_cli(
        "resume",
        "--workspace",
        str(tmp_path),
        "--study",
        opened["study_id"],
    )

    assert resumed.returncode == 2
    assert "identidade" in resumed.stderr
    assert not (study_dir / "versoes" / "000002.json").exists()
    first_version = json.loads(
        (study_dir / "versoes" / "000001.json").read_text(encoding="utf-8")
    )
    assert first_version["study_id"] == opened["study_id"]


def test_atualizacao_rejeita_projecao_em_symlink_sem_tocar_destino(
    tmp_path: Path,
) -> None:
    opening = run_cli(
        "open",
        "--workspace",
        str(tmp_path / "workspace"),
        "--idea",
        "Ideia controlada.",
    )
    opened = json.loads(opening.stdout)
    study_dir = tmp_path / "workspace" / "estudos" / opened["study_id"]
    outside = tmp_path / "fora.md"
    outside.write_text("não alterar\n", encoding="utf-8")
    projection = study_dir / "escopo.md"
    projection.unlink()
    projection.symlink_to(outside)

    update = run_cli(
        "ask",
        "--workspace",
        str(tmp_path / "workspace"),
        "--study",
        opened["study_id"],
        "--text",
        "Qual é o recorte?",
    )

    assert update.returncode == 2
    assert "projeção" in update.stderr
    assert outside.read_text(encoding="utf-8") == "não alterar\n"
    assert not (study_dir / "versoes" / "000002.json").exists()


def test_falha_de_escrita_nao_reserva_versao_futura(tmp_path: Path) -> None:
    opening = run_cli(
        "open",
        "--workspace",
        str(tmp_path),
        "--idea",
        "Ideia controlada.",
    )
    opened = json.loads(opening.stdout)
    study_dir = tmp_path / "estudos" / opened["study_id"]
    current = study_dir / "registro.json"
    current.chmod(0o400)
    try:
        failed = run_cli(
            "ask",
            "--workspace",
            str(tmp_path),
            "--study",
            opened["study_id"],
            "--text",
            "Qual é o recorte?",
        )
        assert failed.returncode == 2
        assert not (study_dir / "versoes" / "000002.json").exists()
    finally:
        current.chmod(0o600)

    retry = run_cli(
        "ask",
        "--workspace",
        str(tmp_path),
        "--study",
        opened["study_id"],
        "--text",
        "Qual é o recorte?",
    )
    assert retry.returncode == 0, retry.stderr
    assert json.loads(retry.stdout)["version"] == 2
