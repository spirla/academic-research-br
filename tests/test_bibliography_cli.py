import argparse
import json
import subprocess
import sys
from pathlib import Path

from academic_research import bibliography


PROJECT_ROOT = Path(__file__).resolve().parents[1]
FIXTURES = PROJECT_ROOT / "tests" / "fixtures" / "bibliografia"


def run_project_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "academic_research", *args],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def run_bibliography_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "academic_research.bibliography", *args],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def open_study(workspace: Path) -> str:
    result = run_project_cli(
        "open",
        "--workspace",
        str(workspace),
        "--idea",
        "[CASO SINTÉTICO] Examinar revisão acadêmica assistida por IA.",
        "--mode",
        "gerenciada",
    )
    assert result.returncode == 0, result.stderr
    return str(json.loads(result.stdout)["study_id"])


def test_registra_busca_bilingue_controlada_e_recupera_fila(tmp_path: Path) -> None:
    study_id = open_study(tmp_path)

    recorded = run_bibliography_cli(
        "record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--input",
        str(FIXTURES / "resposta-controlada-bilingue.json"),
    )

    assert recorded.returncode == 0, recorded.stderr
    output = json.loads(recorded.stdout)
    assert output["study_id"] == study_id
    assert output["bibliography"]["case"] == "synthetic_controlled_response"
    assert {item["query_language"] for item in output["bibliography"]["strategies"]} == {
        "pt",
        "en",
    }
    assert output["bibliography"]["connector"]["execution"]["mode"] == (
        "controlled_simulation"
    )
    assert "não comprova execução do serviço real" in output["notice"]

    shown = run_bibliography_cli(
        "show", "--workspace", str(tmp_path), "--study", study_id
    )
    assert shown.returncode == 0, shown.stderr
    assert json.loads(shown.stdout)["bibliography"]["run_id"] == output["run_id"]
    shown_by_id = run_bibliography_cli(
        "show",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--run",
        output["run_id"],
    )
    assert shown_by_id.returncode == 0, shown_by_id.stderr
    assert json.loads(shown_by_id.stdout)["run_id"] == output["run_id"]

    record = json.loads(
        (tmp_path / "estudos" / study_id / "registro.json").read_text(encoding="utf-8")
    )
    assert record["bibliography_runs"][-1]["run_id"] == output["run_id"]
    assert record["events"][-1]["kind"] == "bibliography_run"
    assert record["events"][-1]["run_id"] == output["run_id"]
    assert record["events"][-1]["origin"] == "controlled_simulation"
    assert record["version"] == 2
    candidates = output["bibliography"]["candidates"]
    assert len(candidates) == 5
    assert [item["study_key"] for item in candidates].count(
        "obra-sintetica-en-central"
    ) == 2
    recent = next(item for item in candidates if item["candidate_id"] == "cand-en-recente")
    assert recent["citation_metric"] is None
    queue = output["bibliography"]["selection"]
    central = next(item for item in queue if item["study_key"] == "obra-sintetica-en-central")
    counterpoint = next(
        item for item in queue if item["study_key"] == "obra-sintetica-en-contraponto"
    )
    assert (central["priority"], central["access"]) == ("core", "inaccessible")
    assert "counterpoint" in counterpoint["roles"]


def test_rejeita_prioridade_sem_justificativa_antes_de_versionar(tmp_path: Path) -> None:
    study_id = open_study(tmp_path)
    payload = json.loads(
        (FIXTURES / "resposta-controlada-bilingue.json").read_text(encoding="utf-8")
    )
    payload["selection"][0]["reasons"] = []
    invalid_input = tmp_path / "fila-sem-justificativa.json"
    invalid_input.write_text(json.dumps(payload), encoding="utf-8")

    result = run_bibliography_cli(
        "record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--input",
        str(invalid_input),
    )

    assert result.returncode == 2
    assert "prioridade exige justificativa" in result.stderr
    record = json.loads(
        (tmp_path / "estudos" / study_id / "registro.json").read_text(encoding="utf-8")
    )
    assert record["version"] == 1
    assert "bibliography_runs" not in record


def test_rejeita_metrica_de_citacao_sem_base_e_data(tmp_path: Path) -> None:
    study_id = open_study(tmp_path)
    payload = json.loads(
        (FIXTURES / "resposta-controlada-bilingue.json").read_text(encoding="utf-8")
    )
    payload["candidates"][1]["citation_metric"] = {"count": 0}
    invalid_input = tmp_path / "metrica-sem-proveniencia.json"
    invalid_input.write_text(json.dumps(payload), encoding="utf-8")

    result = run_bibliography_cli(
        "record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--input",
        str(invalid_input),
    )

    assert result.returncode == 2
    assert "métrica de citação exige contagem, base e data" in result.stderr


def test_rejeita_execucao_real_com_ferramenta_nao_observada(tmp_path: Path) -> None:
    study_id = open_study(tmp_path)
    payload = json.loads(
        (FIXTURES / "resposta-controlada-bilingue.json").read_text(encoding="utf-8")
    )
    payload["case"] = "reported_real_service"
    payload["connector"]["execution"] = {
        "mode": "real_service",
        "tool": "consensus.search_inventado",
        "parameters": {"query": "..."},
        "observed_at": "2026-09-13T12:06:00+00:00",
    }
    invalid_input = tmp_path / "ferramenta-nao-observada.json"
    invalid_input.write_text(json.dumps(payload), encoding="utf-8")

    result = run_bibliography_cli(
        "record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--input",
        str(invalid_input),
    )

    assert result.returncode == 2
    assert "execução real exige ferramenta observada" in result.stderr


def test_rejeita_fila_que_perde_estudo_ao_deduplicar(tmp_path: Path) -> None:
    study_id = open_study(tmp_path)
    payload = json.loads(
        (FIXTURES / "resposta-controlada-bilingue.json").read_text(encoding="utf-8")
    )
    payload["selection"] = payload["selection"][:-1]
    invalid_input = tmp_path / "deduplicacao-com-perda.json"
    invalid_input.write_text(json.dumps(payload), encoding="utf-8")

    result = run_bibliography_cli(
        "record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--input",
        str(invalid_input),
    )

    assert result.returncode == 2
    assert "uma seleção para cada estudo candidato" in result.stderr


def test_rejeita_estudo_elegivel_marcado_como_excluido(tmp_path: Path) -> None:
    study_id = open_study(tmp_path)
    payload = json.loads(
        (FIXTURES / "resposta-controlada-bilingue.json").read_text(encoding="utf-8")
    )
    payload["selection"][0]["priority"] = "excluded"
    invalid_input = tmp_path / "elegibilidade-confundida-com-prioridade.json"
    invalid_input.write_text(json.dumps(payload), encoding="utf-8")

    result = run_bibliography_cli(
        "record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--input",
        str(invalid_input),
    )

    assert result.returncode == 2
    assert "elegibilidade e prioridade de exclusão divergem" in result.stderr


def test_rejeita_estrategia_sem_vocabulario_e_rastreabilidade(tmp_path: Path) -> None:
    study_id = open_study(tmp_path)
    payload = json.loads(
        (FIXTURES / "resposta-controlada-bilingue.json").read_text(encoding="utf-8")
    )
    payload["strategies"][0]["technical_vocabulary"] = []
    del payload["strategies"][0]["searched_at"]
    invalid_input = tmp_path / "estrategia-incompleta.json"
    invalid_input.write_text(json.dumps(payload), encoding="utf-8")

    result = run_bibliography_cli(
        "record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--input",
        str(invalid_input),
    )

    assert result.returncode == 2
    assert "Estratégia consulta-pt-1" in result.stderr


def test_rejeita_resultado_sem_vinculo_com_consulta_registrada(tmp_path: Path) -> None:
    study_id = open_study(tmp_path)
    payload = json.loads(
        (FIXTURES / "resposta-controlada-bilingue.json").read_text(encoding="utf-8")
    )
    payload["candidates"][0]["discoveries"][0]["query_id"] = "consulta-inexistente"
    invalid_input = tmp_path / "proveniencia-sem-consulta.json"
    invalid_input.write_text(json.dumps(payload), encoding="utf-8")

    result = run_bibliography_cli(
        "record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--input",
        str(invalid_input),
    )

    assert result.returncode == 2
    assert "consulta de origem inexistente" in result.stderr


def test_registra_ferramenta_ausente_e_falha_sem_fabricar_resultados(
    tmp_path: Path,
) -> None:
    study_id = open_study(tmp_path)

    unavailable = run_bibliography_cli(
        "record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--input",
        str(FIXTURES / "ferramenta-ausente.json"),
    )
    failed = run_bibliography_cli(
        "record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--input",
        str(FIXTURES / "falha-conector.json"),
    )

    assert unavailable.returncode == 0, unavailable.stderr
    assert failed.returncode == 0, failed.stderr
    unavailable_run = json.loads(unavailable.stdout)["bibliography"]
    failed_run = json.loads(failed.stdout)["bibliography"]
    assert unavailable_run["connector"]["availability"] == "unavailable"
    assert unavailable_run["candidates"] == []
    assert {item["status"] for item in unavailable_run["language_coverage"].values()} == {
        "not_executed"
    }
    assert failed_run["connector"]["availability"] == "error"
    assert failed_run["connector"]["error"].startswith("[ERRO SINTÉTICO]")
    assert failed_run["connector"]["execution"]["mode"] == "controlled_simulation"
    assert failed_run["candidates"] == []


def test_rejeita_ausencia_pertinente_quando_busca_nao_foi_executada(
    tmp_path: Path,
) -> None:
    study_id = open_study(tmp_path)
    payload = json.loads(
        (FIXTURES / "ferramenta-ausente.json").read_text(encoding="utf-8")
    )
    for coverage in payload["language_coverage"].values():
        coverage["status"] = "no_pertinent_results"
    invalid_input = tmp_path / "ausencia-sem-execucao.json"
    invalid_input.write_text(json.dumps(payload), encoding="utf-8")

    result = run_bibliography_cli(
        "record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--input",
        str(invalid_input),
    )

    assert result.returncode == 2
    assert "não executada não pode declarar ausência pertinente" in result.stderr
    record = json.loads(
        (tmp_path / "estudos" / study_id / "registro.json").read_text(encoding="utf-8")
    )
    assert record["version"] == 1
    assert "bibliography_runs" not in record


def test_rejeita_cobertura_que_declara_resultado_inexistente(tmp_path: Path) -> None:
    study_id = open_study(tmp_path)
    payload = json.loads(
        (FIXTURES / "resposta-controlada-bilingue.json").read_text(encoding="utf-8")
    )
    payload["candidates"] = [
        item for item in payload["candidates"] if item["publication_language"] != "pt"
    ]
    payload["selection"] = [
        item for item in payload["selection"] if item["study_key"] != "obra-sintetica-pt"
    ]
    invalid_input = tmp_path / "cobertura-inconsistente.json"
    invalid_input.write_text(json.dumps(payload), encoding="utf-8")

    result = run_bibliography_cli(
        "record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--input",
        str(invalid_input),
    )

    assert result.returncode == 2
    assert "declara resultados sem candidato" in result.stderr


def test_traducao_nao_conta_como_publicacao_original_e_permanece_ocorrencia(
    tmp_path: Path,
) -> None:
    study_id = open_study(tmp_path)
    payload = json.loads(
        (FIXTURES / "resposta-controlada-bilingue.json").read_text(encoding="utf-8")
    )
    portuguese_candidate = next(
        candidate
        for candidate in payload["candidates"]
        if candidate["candidate_id"] == "cand-pt-original"
    )
    portuguese_candidate["representation"] = "translation"
    portuguese_candidate["study_key"] = "obra-sintetica-en-central"
    payload["selection"] = [
        item
        for item in payload["selection"]
        if item["study_key"] != "obra-sintetica-pt"
    ]
    invalid_input = tmp_path / "traducao-como-cobertura-original.json"
    invalid_input.write_text(json.dumps(payload), encoding="utf-8")

    result = run_bibliography_cli(
        "record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--input",
        str(invalid_input),
    )

    assert result.returncode == 2
    assert "sem candidato originalmente publicado no idioma" in result.stderr
    record = json.loads(
        (tmp_path / "estudos" / study_id / "registro.json").read_text(encoding="utf-8")
    )
    assert record["version"] == 1
    assert "bibliography_runs" not in record

    payload["language_coverage"]["pt"] = {
        "status": "no_pertinent_results",
        "query_ids": ["consulta-pt-1"],
        "note": "A ocorrência em português é tradução da obra central inglesa.",
    }
    valid_input = tmp_path / "traducao-preservada.json"
    valid_input.write_text(json.dumps(payload), encoding="utf-8")

    accepted = run_bibliography_cli(
        "record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--input",
        str(valid_input),
    )

    assert accepted.returncode == 0, accepted.stderr
    bibliography_run = json.loads(accepted.stdout)["bibliography"]
    translation = next(
        candidate
        for candidate in bibliography_run["candidates"]
        if candidate["candidate_id"] == "cand-pt-original"
    )
    assert translation["representation"] == "translation"
    assert translation["study_key"] == "obra-sintetica-en-central"
    assert [
        item["study_key"] for item in bibliography_run["selection"]
    ].count("obra-sintetica-en-central") == 1


def test_aceita_ausencia_pertinente_em_um_idioma_sem_quota(tmp_path: Path) -> None:
    study_id = open_study(tmp_path)
    payload = json.loads(
        (FIXTURES / "resposta-controlada-bilingue.json").read_text(encoding="utf-8")
    )
    payload["candidates"] = [
        item for item in payload["candidates"] if item["publication_language"] != "pt"
    ]
    payload["selection"] = [
        item for item in payload["selection"] if item["study_key"] != "obra-sintetica-pt"
    ]
    payload["language_coverage"]["pt"] = {
        "status": "no_pertinent_results",
        "query_ids": ["consulta-pt-1"],
        "note": "A tentativa sintética em português não devolveu material pertinente.",
    }
    input_path = tmp_path / "ausencia-pertinente-pt.json"
    input_path.write_text(json.dumps(payload), encoding="utf-8")

    result = run_bibliography_cli(
        "record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--input",
        str(input_path),
    )

    assert result.returncode == 0, result.stderr
    recorded = json.loads(result.stdout)["bibliography"]
    assert recorded["language_coverage"]["pt"]["status"] == "no_pertinent_results"
    assert recorded["language_coverage"]["pt"]["query_ids"] == ["consulta-pt-1"]


def test_rejeita_encadeamento_sem_capacidade_observada(tmp_path: Path) -> None:
    study_id = open_study(tmp_path)
    payload = json.loads(
        (FIXTURES / "resposta-controlada-bilingue.json").read_text(encoding="utf-8")
    )
    payload["reference_chaining"] = {
        "status": "performed",
        "tool": "consensus.citations_inventado",
        "note": "Declaração inválida para o teste.",
    }
    invalid_input = tmp_path / "encadeamento-nao-observado.json"
    invalid_input.write_text(json.dumps(payload), encoding="utf-8")

    result = run_bibliography_cli(
        "record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--input",
        str(invalid_input),
    )

    assert result.returncode == 2
    assert "encadeamento exige capacidade observada" in result.stderr


def test_rejeita_mudanca_de_protocolo_sem_motivo(tmp_path: Path) -> None:
    study_id = open_study(tmp_path)
    payload = json.loads(
        (FIXTURES / "resposta-controlada-bilingue.json").read_text(encoding="utf-8")
    )
    payload["protocol_changes"] = [
        {
            "change": "[CASO SINTÉTICO] Ampliar intervalo temporal.",
            "reason": "",
            "recorded_at": "2026-09-13T15:00:00+00:00",
        }
    ]
    invalid_input = tmp_path / "mudanca-sem-motivo.json"
    invalid_input.write_text(json.dumps(payload), encoding="utf-8")

    result = run_bibliography_cli(
        "record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--input",
        str(invalid_input),
    )

    assert result.returncode == 2
    assert "Mudança de protocolo 0" in result.stderr


def test_aceita_resultados_fornecidos_sem_declarar_execucao_do_conector(
    tmp_path: Path,
) -> None:
    study_id = open_study(tmp_path)
    payload = json.loads(
        (FIXTURES / "resposta-controlada-bilingue.json").read_text(encoding="utf-8")
    )
    payload["case"] = "synthetic_provided_results"
    payload["connector"]["availability"] = "unavailable"
    payload["connector"]["capability_observation"] = {
        "observed_at": "2026-09-13T16:00:00+00:00",
        "method": "synthetic_host_tool_inventory",
        "tools": [],
    }
    payload["connector"]["execution"] = {
        "mode": "provided_results",
        "tool": None,
        "parameters": {},
        "observed_at": "2026-09-13T16:01:00+00:00",
    }
    for candidate in payload["candidates"]:
        for discovery in candidate["discoveries"]:
            discovery["origin"] = "provided_results"
    input_path = tmp_path / "resultados-fornecidos.json"
    input_path.write_text(json.dumps(payload), encoding="utf-8")

    result = run_bibliography_cli(
        "record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--input",
        str(input_path),
    )

    assert result.returncode == 0, result.stderr
    connector = json.loads(result.stdout)["bibliography"]["connector"]
    assert connector["availability"] == "unavailable"
    assert connector["execution"]["mode"] == "provided_results"


def test_add_commands_oferece_integracao_sem_alterar_parser_central(
    tmp_path: Path,
) -> None:
    study_id = open_study(tmp_path)
    host = argparse.ArgumentParser()
    bibliography.add_commands(host.add_subparsers(dest="command", required=True))
    args = host.parse_args(
        ["bibliography", "show", "--workspace", str(tmp_path), "--study", study_id]
    )
    assert args.command == "bibliography"
    assert args.bibliography_command == "show"

    result = bibliography.main(
        [
            "record",
            "--workspace",
            str(tmp_path),
            "--study",
            study_id,
            "--input",
            str(FIXTURES / "ferramenta-ausente.json"),
        ]
    )
    assert result == 0
    args.handler(args)


def test_rejeita_parametro_que_nao_consta_da_ferramenta_observada(
    tmp_path: Path,
) -> None:
    study_id = open_study(tmp_path)
    payload = json.loads(
        (FIXTURES / "resposta-controlada-bilingue.json").read_text(encoding="utf-8")
    )
    payload["case"] = "reported_real_service"
    payload["connector"]["availability"] = "available"
    payload["connector"]["capability_observation"] = {
        "observed_at": "2026-09-13T17:00:00+00:00",
        "method": "host_tool_inventory",
        "tools": [{"name": "observed.search", "parameters": ["query"]}],
    }
    payload["connector"]["execution"] = {
        "mode": "real_service",
        "tool": "observed.search",
        "parameters": {"query": "termos", "invented_limit": 25},
        "observed_at": "2026-09-13T17:01:00+00:00",
    }
    invalid_input = tmp_path / "parametro-nao-observado.json"
    invalid_input.write_text(json.dumps(payload), encoding="utf-8")

    result = run_bibliography_cli(
        "record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--input",
        str(invalid_input),
    )

    assert result.returncode == 2
    assert "parâmetro não observado" in result.stderr


def test_rejeita_sobrescrita_da_identidade_da_execucao(tmp_path: Path) -> None:
    study_id = open_study(tmp_path)
    payload = json.loads(
        (FIXTURES / "resposta-controlada-bilingue.json").read_text(encoding="utf-8")
    )
    payload["run_id"] = "busca-injetada"
    invalid_input = tmp_path / "identidade-injetada.json"
    invalid_input.write_text(json.dumps(payload), encoding="utf-8")

    result = run_bibliography_cli(
        "record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--input",
        str(invalid_input),
    )

    assert result.returncode == 2
    assert "Campos inesperados" in result.stderr


def test_rejeita_proveniencia_remota_em_simulacao_controlada(tmp_path: Path) -> None:
    study_id = open_study(tmp_path)
    payload = json.loads(
        (FIXTURES / "resposta-controlada-bilingue.json").read_text(encoding="utf-8")
    )
    payload["candidates"][0]["discoveries"][0]["origin"] = "claimed_remote_service"
    invalid_input = tmp_path / "simulacao-com-origem-remota.json"
    invalid_input.write_text(json.dumps(payload), encoding="utf-8")

    result = run_bibliography_cli(
        "record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--input",
        str(invalid_input),
    )

    assert result.returncode == 2
    assert "proveniência incompatível com simulação" in result.stderr
