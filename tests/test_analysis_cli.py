import argparse
import pytest
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from academic_research import analysis


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def run_open(workspace: Path) -> tuple[str, Path]:
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "academic_research",
            "open",
            "--workspace",
            str(workspace),
            "--idea",
            "Examinar um conjunto sintético sem selecionar resultados favoráveis.",
        ],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    study_id = json.loads(result.stdout)["study_id"]
    return study_id, workspace / "estudos" / study_id


def write_json(path: Path, value: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def artifact(study: Path, path: Path, artifact_id: str, version: str) -> dict[str, str]:
    return {
        "artifact_id": artifact_id,
        "relative_path": path.relative_to(study).as_posix(),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "version": version,
    }


def quantitative_plan(study: Path) -> dict[str, Any]:
    dataset = study / "dados" / "observacoes.csv"
    dataset.parent.mkdir(exist_ok=True)
    dataset.write_text(
        "participant_id,group,score\n"
        "p1,A,10\n"
        "p2,A,\n"
        "p3,B,14\n"
        "p3,B,14\n",
        encoding="utf-8",
    )
    dictionary = write_json(
        study / "dados" / "dicionario.json",
        {
            "participant_id": "identificador sintético da unidade",
            "group": "grupo descritivo",
            "score": "medida sintética; vazio significa ausente",
        },
    )
    record = json.loads((study / "registro.json").read_text(encoding="utf-8"))
    return {
        "schema_version": 1,
        "study_version": record["version"],
        "supersedes": None,
        "analysis_type": "quantitative",
        "question": "Como os escores observados se distribuem nos dois grupos sintéticos?",
        "design": "Descrição exploratória de um pequeno conjunto sintético; sem inferência causal.",
        "unit_of_analysis": "Uma linha por participante sintético antes da inspeção de duplicatas.",
        "data_inputs": [artifact(study, dataset, "dados-observacoes", "fixture-1")],
        "data_dictionary": artifact(study, dictionary, "dicionario-observacoes", "fixture-1"),
        "exclusion_criteria": [
            "Nenhuma exclusão antes de inspecionar ausências e identificadores repetidos."
        ],
        "phase": "exploratory",
        "plan": {
            "methods": [
                "Contar linhas, ausências e identificadores repetidos.",
                "Resumir os valores observados sem imputação.",
            ],
            "parameters": {"missing_policy": "preserve", "duplicate_policy": "flag_only"},
            "assumptions": ["Os escores são apenas exemplos sintéticos."],
            "selection_rule": "Executar o plano registrado, independentemente da direção do resultado.",
        },
        "desired_outputs": ["result_table", "static_figure", "executable_code"],
        "permissions": {
            "read_inputs": True,
            "write_analysis_outputs": True,
            "modify_inputs": False,
            "apply_exclusions": False,
            "send_to_additional_services": False,
        },
        "specialists": [
            {
                "skill": "analyze-data-quality",
                "decision": "use",
                "availability": "verified_local_skill",
                "task": "Examinar granularidade, ausências e duplicatas sem reparar os dados.",
                "review_mode": "authoring",
            },
            {
                "skill": "jupyter-notebooks",
                "decision": "unavailable",
                "availability": "missing_runtime_dependencies",
                "task": "Executar um notebook somente se Jupyter e um kernel estiverem disponíveis.",
                "review_mode": "authoring",
            },
            {
                "skill": "visualize-data",
                "decision": "use",
                "availability": "verified_local_skill",
                "task": "Criar somente uma figura que ajude a comparar os valores observados.",
                "review_mode": "authoring",
            },
            {
                "skill": "validate-data",
                "decision": "use",
                "availability": "verified_local_skill",
                "task": "Recalcular os números consequenciais e conferir limites.",
                "review_mode": "read_only",
            },
        ],
    }


def qualitative_plan(study: Path) -> dict[str, Any]:
    passages = study / "dados" / "passagens.txt"
    passages.parent.mkdir(exist_ok=True)
    passages.write_text(
        "p1|A ferramenta facilitou localizar trechos relevantes.\n"
        "p2|A ferramenta também omitiu um contraponto importante.\n"
        "p3|O ganho dependeu da conferência manual do pesquisador.\n",
        encoding="utf-8",
    )
    dictionary = write_json(
        study / "dados" / "criterios-qualitativos.json",
        {
            "unit": "passagem identificada por linha",
            "categories": ["facilitacao", "limite", "dependencia_de_conferencia"],
            "contrary_case": "passagem que contraria uma leitura de benefício sem ressalvas",
        },
    )
    record = json.loads((study / "registro.json").read_text(encoding="utf-8"))
    return {
        "schema_version": 1,
        "study_version": record["version"],
        "supersedes": None,
        "analysis_type": "qualitative",
        "question": "Como as passagens sintéticas qualificam a utilidade da ferramenta?",
        "design": "Leitura qualitativa exploratória de corpus fechado e sintético.",
        "unit_of_analysis": "Passagem identificada por linha no corpus sintético.",
        "data_inputs": [artifact(study, passages, "corpus-passagens", "fixture-1")],
        "data_dictionary": artifact(study, dictionary, "criterios-corpus", "fixture-1"),
        "exclusion_criteria": ["Nenhuma passagem do pequeno corpus será excluída."],
        "phase": "exploratory",
        "plan": {
            "methods": [
                "Aplicar categorias pelos critérios registrados.",
                "Conservar ao menos um caso contrário à interpretação principal.",
            ],
            "parameters": {"corpus": "closed", "statistics": "not_applicable"},
            "assumptions": ["As passagens são sintéticas e não representam participantes reais."],
            "selection_rule": "Examinar todas as passagens, inclusive as contrárias.",
        },
        "desired_outputs": ["qualitative_trace"],
        "permissions": {
            "read_inputs": True,
            "write_analysis_outputs": True,
            "modify_inputs": False,
            "apply_exclusions": False,
            "send_to_additional_services": False,
        },
        "specialists": [
            {
                "skill": "analyze-data-quality",
                "decision": "not_needed",
                "availability": "verified_local_skill",
                "task": "Não aplicar perfil quantitativo a passagens qualitativas delimitadas.",
                "review_mode": "authoring",
            },
            {
                "skill": "jupyter-notebooks",
                "decision": "not_needed",
                "availability": "missing_runtime_dependencies",
                "task": "Não exigir notebook para este percurso interpretativo curto.",
                "review_mode": "authoring",
            },
            {
                "skill": "visualize-data",
                "decision": "not_needed",
                "availability": "verified_local_skill",
                "task": "Não criar figura quantitativa sem relação numérica pertinente.",
                "review_mode": "authoring",
            },
            {
                "skill": "validate-data",
                "decision": "use",
                "availability": "verified_local_skill",
                "task": "Conferir pergunta, critérios, passagens, caso contrário e limites.",
                "review_mode": "read_only",
            },
        ],
    }


def run_analysis(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "academic_research.analysis", *args],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def run_analysis_with_file_limit(
    limit: int, *args: str
) -> subprocess.CompletedProcess[str]:
    launcher = (
        "import os,resource,signal,sys;"
        "resource.setrlimit(resource.RLIMIT_FSIZE,(int(sys.argv[1]),int(sys.argv[1])));"
        "signal.signal(signal.SIGXFSZ,signal.SIG_IGN);"
        "os.execv(sys.executable,[sys.executable,'-m','academic_research.analysis',*sys.argv[2:]])"
    )
    return subprocess.run(
        [sys.executable, "-c", launcher, str(limit), *args],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def record_quantitative_plan(
    workspace: Path, study_id: str, study: Path
) -> dict[str, Any]:
    payload = quantitative_plan(study)
    plan_file = write_json(workspace / "plano.json", payload)
    result = run_analysis(
        "analysis-plan-record",
        "--workspace",
        str(workspace),
        "--study",
        study_id,
        "--plan-file",
        str(plan_file),
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)["plan"]


def minimal_quantitative_result(
    study: Path, plan: dict[str, Any], suffix: str
) -> dict[str, Any]:
    output_root = study / "analises" / f"execucao-minima-{suffix}"
    output_root.mkdir()
    code = output_root / "analisar.py"
    code.write_text(
        "import json, pathlib, sys\n"
        "table, figure = map(pathlib.Path, sys.argv[1:])\n"
        "table.write_text(json.dumps({'rows': 4, 'observed': 3}) + '\\n', encoding='utf-8')\n"
        "figure.write_text('<svg xmlns=\"http://www.w3.org/2000/svg\"><title>Resultado sintético</title></svg>\\n', encoding='utf-8')\n",
        encoding="utf-8",
    )
    table = output_root / "resultado.json"
    figure = output_root / "resultado.svg"
    executed = subprocess.run(
        [sys.executable, str(code), str(table), str(figure)],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    assert executed.returncode == 0, executed.stderr
    environment = write_json(
        output_root / "ambiente.json", {"python": sys.version.split()[0], "stdlib": True}
    )
    specialist_records = []
    for item in plan["specialists"]:
        status = {
            "use": "pending_read_only_review"
            if item["skill"] == "validate-data"
            else "applied",
            "unavailable": "unavailable",
            "not_needed": "not_needed",
        }[item["decision"]]
        specialist_records.append(
            {
                "skill": item["skill"],
                "status": status,
                "scope": item["task"],
            }
        )
    return {
        "schema_version": 1,
        "plan_id": plan["plan_id"],
        "analysis_type": "quantitative",
        "input_artifact_ids": [
            plan["data_inputs"][0]["artifact_id"],
            plan["data_dictionary"]["artifact_id"],
        ],
        "execution": {
            "status": "executed",
            "command": [
                sys.executable,
                code.relative_to(study).as_posix(),
                table.relative_to(study).as_posix(),
                figure.relative_to(study).as_posix(),
            ],
            "exit_code": executed.returncode,
            "code_artifact_id": f"codigo-{suffix}",
            "environment_artifact_id": f"ambiente-{suffix}",
            "notebook": {
                "status": "unavailable",
                "artifact_id": None,
                "reason": "Runtime Jupyter indisponível no ambiente sintético.",
            },
        },
        "artifacts": [
            {**artifact(study, code, f"codigo-{suffix}", "1"), "role": "code"},
            {
                **artifact(study, table, f"tabela-{suffix}", "1"),
                "role": "result_table",
            },
            {
                **artifact(study, figure, f"figura-{suffix}", "1"),
                "role": "figure",
            },
            {
                **artifact(study, environment, f"ambiente-{suffix}", "1"),
                "role": "environment",
            },
        ],
        "transformations": [],
        "quality_findings": [],
        "results": [
            {
                "result_id": f"resultado-local-{suffix}",
                "statement": "Três de quatro linhas sintéticas contêm valor observado.",
                "evidence_artifact_ids": [f"tabela-{suffix}"],
            }
        ],
        "interpretations": [
            {
                "interpretation_id": f"interpretacao-{suffix}",
                "statement": "O resultado permanece descritivo e local.",
                "result_ids": [f"resultado-local-{suffix}"],
            }
        ],
        "limitations": ["Fixture pequena e sintética; nenhuma generalização autorizada."],
        "uncertainty": {
            "statement": "Não há inferência estatística neste registro mínimo.",
            "method": "not_applicable",
        },
        "claim_support": {
            "supported": ["Descrever as quatro linhas sintéticas."],
            "unsupported": ["Inferir efeito ou causalidade."],
        },
        "specialist_records": specialist_records,
    }


def test_registra_plano_antes_de_resultados_e_vincula_entradas(tmp_path: Path) -> None:
    study_id, study = run_open(tmp_path)
    payload = quantitative_plan(study)
    plan_file = write_json(tmp_path / "plano-quantitativo.json", payload)

    result = run_analysis(
        "analysis-plan-record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--plan-file",
        str(plan_file),
    )

    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)
    recorded = output["plan"]
    assert recorded["plan_version"] == 1
    assert recorded["registered_before_results"] is True
    assert recorded["data_inputs"] == payload["data_inputs"]
    assert recorded["data_dictionary"] == payload["data_dictionary"]
    assert recorded["permissions"]["modify_inputs"] is False
    assert recorded["specialists"][-1]["review_mode"] == "read_only"
    registry = json.loads(
        (study / "analises" / "registro.json").read_text(encoding="utf-8")
    )
    assert registry["study_id"] == study_id
    assert registry["current_plan_id"] == recorded["plan_id"]
    assert registry["results"] == []
    assert len(list((study / "analises" / "planos").glob("plano-*.json"))) == 1


def test_revisa_plano_com_motivo_explicito_sem_selecao_por_resultado(
    tmp_path: Path,
) -> None:
    study_id, study = run_open(tmp_path)
    initial_file = write_json(tmp_path / "plano-inicial.json", quantitative_plan(study))
    initial_result = run_analysis(
        "analysis-plan-record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--plan-file",
        str(initial_file),
    )
    assert initial_result.returncode == 0, initial_result.stderr
    initial = json.loads(initial_result.stdout)["plan"]

    revised_payload = quantitative_plan(study)
    revised_payload["supersedes"] = initial["plan_id"]
    revised_payload["plan"]["parameters"]["duplicate_policy"] = "retain_and_report"
    revised_payload["change"] = {
        "reason": "A inspeção de qualidade encontrou identificador repetido; preservar as linhas evita uma exclusão automática.",
        "trigger": "data_quality_review",
        "timing": "before_results",
        "result_informed": False,
        "selection_basis": "data_quality",
        "affected_parts": ["parameters", "limitations"],
    }
    revised_file = write_json(tmp_path / "plano-revisado.json", revised_payload)

    revised_result = run_analysis(
        "analysis-plan-revise",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--plan-file",
        str(revised_file),
    )

    assert revised_result.returncode == 0, revised_result.stderr
    revised = json.loads(revised_result.stdout)["plan"]
    assert revised["plan_version"] == 2
    assert revised["supersedes"] == initial["plan_id"]
    assert revised["change"]["timing"] == "before_results"
    assert revised["change"]["selection_basis"] == "data_quality"
    assert revised["data_inputs"] == initial["data_inputs"]
    assert (study / "analises" / "planos" / f"{initial['plan_id']}.json").is_file()
    registry = json.loads(
        (study / "analises" / "registro.json").read_text(encoding="utf-8")
    )
    assert registry["current_plan_id"] == revised["plan_id"]
    assert registry["plans"] == [initial["plan_id"], revised["plan_id"]]

    disallowed = dict(revised_payload)
    disallowed["supersedes"] = revised["plan_id"]
    disallowed["change"] = dict(revised_payload["change"])
    disallowed["change"]["selection_basis"] = "favorable_result"
    disallowed["change"]["timing"] = "after_results"
    disallowed["change"]["result_informed"] = True
    disallowed_file = write_json(tmp_path / "plano-selecao-favoravel.json", disallowed)

    rejected = run_analysis(
        "analysis-plan-revise",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--plan-file",
        str(disallowed_file),
    )

    assert rejected.returncode == 2
    assert "resultado favorável" in rejected.stderr.lower()
    unchanged = json.loads(
        (study / "analises" / "registro.json").read_text(encoding="utf-8")
    )
    assert unchanged == registry


def test_registra_resultado_quantitativo_realmente_executado_e_rastreavel(
    tmp_path: Path,
) -> None:
    study_id, study = run_open(tmp_path)
    plan = record_quantitative_plan(tmp_path, study_id, study)
    output_root = study / "analises" / "execucao-quantitativa"
    output_root.mkdir()
    script = output_root / "analisar.py"
    script.write_text(
        "import csv, json, pathlib, sys\n"
        "source, table_path, figure_path = map(pathlib.Path, sys.argv[1:])\n"
        "with source.open(encoding='utf-8', newline='') as handle:\n"
        "    rows = list(csv.DictReader(handle))\n"
        "observed = [float(row['score']) for row in rows if row['score']]\n"
        "ids = [row['participant_id'] for row in rows]\n"
        "summary = {'rows': len(rows), 'observed_scores': len(observed), "
        "'missing_scores': len(rows) - len(observed), "
        "'duplicate_extra_rows': len(ids) - len(set(ids)), "
        "'mean_observed': sum(observed) / len(observed)}\n"
        "table_path.write_text(json.dumps(summary, sort_keys=True) + '\\n', encoding='utf-8')\n"
        "bars = ''.join(f'<rect x=\\\"{20+i*45}\\\" y=\\\"{120-v*6}\\\" width=\\\"24\\\" height=\\\"{v*6}\\\" fill=\\\"#315f85\\\"/>' for i, v in enumerate(observed))\n"
        "figure_path.write_text(f'<svg xmlns=\\\"http://www.w3.org/2000/svg\\\" width=\\\"180\\\" height=\\\"140\\\" role=\\\"img\\\" aria-label=\\\"Escores sintéticos observados\\\"><title>Escores sintéticos observados</title>{bars}</svg>\\n', encoding='utf-8')\n",
        encoding="utf-8",
    )
    table = output_root / "resumo.json"
    figure = output_root / "escores.svg"
    executed = subprocess.run(
        [
            sys.executable,
            str(script),
            str(study / plan["data_inputs"][0]["relative_path"]),
            str(table),
            str(figure),
        ],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    assert executed.returncode == 0, executed.stderr
    summary = json.loads(table.read_text(encoding="utf-8"))
    assert summary == {
        "duplicate_extra_rows": 1,
        "mean_observed": 38 / 3,
        "missing_scores": 1,
        "observed_scores": 3,
        "rows": 4,
    }
    environment = write_json(
        output_root / "ambiente.json",
        {
            "python": sys.version.split()[0],
            "libraries": {
                "jupyter": "unavailable",
                "matplotlib": "unavailable",
                "pandas": "unavailable",
                "python_stdlib": "available",
            },
        },
    )
    artifacts = [
        {**artifact(study, script, "codigo-quantitativo", "1"), "role": "code"},
        {**artifact(study, table, "resultado-tabela", "1"), "role": "result_table"},
        {**artifact(study, figure, "figura-escores", "1"), "role": "figure"},
        {**artifact(study, environment, "ambiente-execucao", "1"), "role": "environment"},
    ]
    result_payload = {
        "schema_version": 1,
        "plan_id": plan["plan_id"],
        "analysis_type": "quantitative",
        "input_artifact_ids": [
            plan["data_inputs"][0]["artifact_id"],
            plan["data_dictionary"]["artifact_id"],
        ],
        "execution": {
            "status": "executed",
            "command": [
                sys.executable,
                script.relative_to(study).as_posix(),
                plan["data_inputs"][0]["relative_path"],
            ],
            "exit_code": executed.returncode,
            "code_artifact_id": "codigo-quantitativo",
            "environment_artifact_id": "ambiente-execucao",
            "notebook": {
                "status": "unavailable",
                "artifact_id": None,
                "reason": "Jupyter, nbformat, nbclient e ipykernel não estão instalados no ambiente verificado.",
            },
        },
        "artifacts": artifacts,
        "transformations": [
            {
                "transformation_id": "parse-score",
                "description": "Converter apenas escores não vazios para número.",
                "input_artifact_ids": ["dados-observacoes"],
                "output_artifact_ids": ["resultado-tabela", "figura-escores"],
                "excluded_rows": 0,
            }
        ],
        "quality_findings": [
            {
                "finding_id": "ausencia-score",
                "statement": "Uma de quatro linhas não contém score.",
                "severity": "medium",
                "evidence_artifact_ids": ["resultado-tabela"],
                "proposed_repair": "Definir imputação somente se o desenho a justificar.",
                "repair_applied": False,
            },
            {
                "finding_id": "id-repetido",
                "statement": "Há uma linha excedente para um identificador repetido.",
                "severity": "high",
                "evidence_artifact_ids": ["resultado-tabela"],
                "proposed_repair": "Investigar a duplicata antes de qualquer exclusão.",
                "repair_applied": False,
            },
        ],
        "results": [
            {
                "result_id": "media-observada",
                "statement": "A média dos três escores observados é 12,67.",
                "evidence_artifact_ids": ["resultado-tabela", "figura-escores"],
            }
        ],
        "interpretations": [
            {
                "interpretation_id": "descricao-local",
                "statement": "O valor descreve somente as linhas sintéticas observadas.",
                "result_ids": ["media-observada"],
            }
        ],
        "limitations": [
            "A ausência e a duplicata impedem tratar quatro linhas como quatro participantes independentes.",
            "O conjunto pequeno e sintético não sustenta generalização nem causalidade.",
        ],
        "uncertainty": {
            "statement": "Não foi calculado intervalo inferencial porque o exemplo é descritivo, pequeno e sintético.",
            "method": "not_applicable",
        },
        "claim_support": {
            "supported": ["Descrever os três escores observados e os problemas de qualidade encontrados."],
            "unsupported": ["Afirmar diferença populacional, efeito causal ou confirmação de hipótese."],
        },
        "specialist_records": [
            {
                "skill": "analyze-data-quality",
                "status": "applied",
                "scope": "Ausências e duplicatas; nenhuma correção aplicada.",
            },
            {
                "skill": "jupyter-notebooks",
                "status": "unavailable",
                "scope": "Dependências locais ausentes; nenhum notebook alegado como executado.",
            },
            {
                "skill": "visualize-data",
                "status": "applied",
                "scope": "Figura SVG estática e descritiva, gerada pelo código registrado.",
            },
            {
                "skill": "validate-data",
                "status": "pending_read_only_review",
                "scope": "Recalcular números e conferir limites sem editar artefatos.",
            },
        ],
    }
    result_file = write_json(tmp_path / "resultado-quantitativo.json", result_payload)
    input_before = (study / plan["data_inputs"][0]["relative_path"]).read_bytes()

    recorded_result = run_analysis(
        "analysis-result-record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--result-file",
        str(result_file),
    )

    assert recorded_result.returncode == 0, recorded_result.stderr
    output = json.loads(recorded_result.stdout)
    recorded = output["result"]
    assert recorded["plan_id"] == plan["plan_id"]
    assert recorded["input_artifacts"] == [
        plan["data_inputs"][0],
        plan["data_dictionary"],
    ]
    assert recorded["results"][0]["evidence_artifact_ids"] == [
        "resultado-tabela",
        "figura-escores",
    ]
    assert recorded["quality_findings"][1]["repair_applied"] is False
    assert recorded["execution"]["status"] == "executed"
    assert (study / plan["data_inputs"][0]["relative_path"]).read_bytes() == input_before
    registry = json.loads(
        (study / "analises" / "registro.json").read_text(encoding="utf-8")
    )
    assert registry["results"][0]["result_id"] == recorded["result_id"]
    result_path = study / registry["results"][0]["relative_path"]
    assert hashlib.sha256(result_path.read_bytes()).hexdigest() == registry["results"][0]["sha256"]


@pytest.mark.parametrize("separate_dictionary", [True, False])
def test_registra_percurso_qualitativo_com_caso_contrario_sem_forcar_estatistica(
    tmp_path: Path, separate_dictionary: bool,
) -> None:
    study_id, study = run_open(tmp_path)
    plan_payload = qualitative_plan(study)
    if not separate_dictionary:
        plan_payload["data_dictionary"] = None
    plan_file = write_json(tmp_path / "plano-qualitativo.json", plan_payload)
    plan_result = run_analysis(
        "analysis-plan-record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--plan-file",
        str(plan_file),
    )
    assert plan_result.returncode == 0, plan_result.stderr
    plan = json.loads(plan_result.stdout)["plan"]
    trace_file = write_json(
        study / "analises" / "execucao-qualitativa" / "trilha.json",
        {
            "attribution": "model_derived",
            "independence": "not_claimed",
            "category_assignments": {
                "p1": ["facilitacao"],
                "p2": ["limite"],
                "p3": ["dependencia_de_conferencia"],
            },
        },
    )
    trace_artifact = {
        **artifact(study, trace_file, "trilha-qualitativa", "1"),
        "role": "passages",
    }
    payload = {
        "schema_version": 1,
        "plan_id": plan["plan_id"],
        "analysis_type": "qualitative",
        "input_artifact_ids": ["corpus-passagens", "criterios-corpus"] if separate_dictionary else ["corpus-passagens"],
        "execution": {
            "status": "model_interpretation",
            "command": [],
            "exit_code": None,
            "code_artifact_id": None,
            "environment_artifact_id": None,
            "notebook": {
                "status": "not_needed",
                "artifact_id": None,
                "reason": "O desenho usa leitura categorial de três passagens, sem cálculo ou notebook.",
            },
        },
        "artifacts": [trace_artifact],
        "transformations": [],
        "quality_findings": [],
        "results": [
            {
                "result_id": "qualificacao-utilidade",
                "statement": "A utilidade aparece condicionada por omissões e conferência manual.",
                "evidence_artifact_ids": ["trilha-qualitativa"],
            }
        ],
        "interpretations": [
            {
                "interpretation_id": "utilidade-condicionada",
                "statement": "A facilitação localizada não autoriza concluir benefício sem ressalvas.",
                "result_ids": ["qualificacao-utilidade"],
            }
        ],
        "limitations": [
            "Corpus sintético de três passagens; não representa saturação, frequência ou população."
        ],
        "uncertainty": {
            "statement": "Incerteza registrada como limite interpretativo, não como intervalo estatístico.",
            "method": "qualitative_not_statistical",
        },
        "claim_support": {
            "supported": ["Descrever a tensão presente nestas três passagens sintéticas."],
            "unsupported": ["Quantificar prevalência, saturação ou efeito da ferramenta."],
        },
        "specialist_records": [
            {
                "skill": "analyze-data-quality",
                "status": "not_needed",
                "scope": "O corpus curto foi examinado por passagens, não por perfil tabular.",
            },
            {
                "skill": "jupyter-notebooks",
                "status": "not_needed",
                "scope": "Nenhum cálculo exigiu notebook.",
            },
            {
                "skill": "visualize-data",
                "status": "not_needed",
                "scope": "Nenhuma relação quantitativa justificou figura.",
            },
            {
                "skill": "validate-data",
                "status": "pending_read_only_review",
                "scope": "Revisão posterior de critérios e limites sem alteração.",
            },
        ],
        "qualitative_trace": {
            "attribution": "model_derived",
            "independence": "not_claimed",
            "criteria": [
                "facilitacao quando a passagem relata apoio localizado",
                "limite quando a passagem registra omissão ou falha",
                "dependencia_de_conferencia quando a passagem condiciona o ganho à revisão humana",
            ],
            "categories": [
                {"category_id": "facilitacao", "definition": "Apoio localizado à tarefa."},
                {"category_id": "limite", "definition": "Omissão ou falha pertinente."},
                {
                    "category_id": "dependencia_de_conferencia",
                    "definition": "Resultado condicionado à conferência manual.",
                },
            ],
            "passages": [
                {
                    "passage_id": "p1",
                    "input_artifact_id": "corpus-passagens",
                    "locator": "linha 1",
                    "excerpt": "A ferramenta facilitou localizar trechos relevantes.",
                    "category_ids": ["facilitacao"],
                    "case_role": "supporting",
                },
                {
                    "passage_id": "p2",
                    "input_artifact_id": "corpus-passagens",
                    "locator": "linha 2",
                    "excerpt": "A ferramenta também omitiu um contraponto importante.",
                    "category_ids": ["limite"],
                    "case_role": "contrary",
                },
                {
                    "passage_id": "p3",
                    "input_artifact_id": "corpus-passagens",
                    "locator": "linha 3",
                    "excerpt": "O ganho dependeu da conferência manual do pesquisador.",
                    "category_ids": ["dependencia_de_conferencia"],
                    "case_role": "qualifying",
                },
            ],
            "contrary_case_status": "found",
            "contrary_passage_ids": ["p2"],
            "interpretive_steps": [
                "Ler todas as passagens do corpus fechado.",
                "Aplicar categorias pelos critérios registrados.",
                "Confrontar a facilitação com o caso contrário e a condição de conferência.",
            ],
        },
    }
    result_file = write_json(tmp_path / "resultado-qualitativo.json", payload)

    result = run_analysis(
        "analysis-result-record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--result-file",
        str(result_file),
    )

    assert result.returncode == 0, result.stderr
    recorded = json.loads(result.stdout)["result"]
    trace = recorded["qualitative_trace"]
    assert trace["independence"] == "not_claimed"
    assert trace["contrary_passage_ids"] == ["p2"]
    assert {item["passage_id"] for item in trace["passages"]} == {"p1", "p2", "p3"}
    assert recorded["execution"]["status"] == "model_interpretation"
    assert recorded["uncertainty"]["method"] == "qualitative_not_statistical"


def test_revisao_read_only_recusa_reparo_automatico_e_preserva_artefatos(
    tmp_path: Path,
) -> None:
    study_id, study = run_open(tmp_path)
    plan = record_quantitative_plan(tmp_path, study_id, study)
    output_root = study / "analises" / "execucao-revisao"
    output_root.mkdir()
    code = output_root / "calcular.py"
    code.write_text(
        "import json, pathlib\n"
        "result_path, figure_path = map(pathlib.Path, __import__('sys').argv[1:])\n"
        "result_path.write_text(json.dumps({'mean': 12.666666666666666}) + '\\n', encoding='utf-8')\n"
        "figure_path.write_text('<svg xmlns=\"http://www.w3.org/2000/svg\"><title>Média sintética</title></svg>\\n', encoding='utf-8')\n",
        encoding="utf-8",
    )
    table = output_root / "resultado.json"
    figure = output_root / "resultado.svg"
    execution = subprocess.run(
        [sys.executable, str(code), str(table), str(figure)],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    assert execution.returncode == 0, execution.stderr
    environment = write_json(
        output_root / "ambiente.json", {"python": sys.version.split()[0], "stdlib": True}
    )
    artifacts = [
        {**artifact(study, code, "codigo-revisao", "1"), "role": "code"},
        {**artifact(study, table, "tabela-revisao", "1"), "role": "result_table"},
        {**artifact(study, figure, "figura-revisao", "1"), "role": "figure"},
        {**artifact(study, environment, "ambiente-revisao", "1"), "role": "environment"},
    ]
    result_file = write_json(
        tmp_path / "resultado-para-revisao.json",
        {
            "schema_version": 1,
            "plan_id": plan["plan_id"],
            "analysis_type": "quantitative",
            "input_artifact_ids": ["dados-observacoes", "dicionario-observacoes"],
            "execution": {
                "status": "executed",
                    "command": [
                        sys.executable,
                        code.relative_to(study).as_posix(),
                        table.relative_to(study).as_posix(),
                        figure.relative_to(study).as_posix(),
                    ],
                "exit_code": 0,
                "code_artifact_id": "codigo-revisao",
                "environment_artifact_id": "ambiente-revisao",
                "notebook": {
                    "status": "unavailable",
                    "artifact_id": None,
                    "reason": "Runtime Jupyter indisponível no ambiente verificado.",
                },
            },
            "artifacts": artifacts,
            "transformations": [],
            "quality_findings": [
                {
                    "finding_id": "duplicata",
                    "statement": "O identificador p3 ocorre em duas linhas.",
                    "severity": "high",
                    "evidence_artifact_ids": ["tabela-revisao"],
                    "proposed_repair": "Excluir uma linha automaticamente.",
                    "repair_applied": False,
                }
            ],
            "results": [
                {
                    "result_id": "media",
                    "statement": "A média dos três valores observados é 12,67.",
                    "evidence_artifact_ids": ["tabela-revisao"],
                }
            ],
            "interpretations": [
                {
                    "interpretation_id": "descricao",
                    "statement": "A média é apenas descritiva.",
                    "result_ids": ["media"],
                }
            ],
            "limitations": ["Ausência e duplicata limitam a interpretação."],
            "uncertainty": {
                "statement": "Sem intervalo inferencial no exemplo sintético.",
                "method": "not_applicable",
            },
            "claim_support": {
                "supported": ["Descrever valores observados."],
                "unsupported": ["Confirmar hipótese ou inferir causalidade."],
            },
            "specialist_records": [
                {
                    "skill": "analyze-data-quality",
                    "status": "applied",
                    "scope": "Sinalizou a duplicata sem corrigi-la.",
                },
                {
                    "skill": "jupyter-notebooks",
                    "status": "unavailable",
                    "scope": "Runtime não disponível.",
                },
                {
                    "skill": "visualize-data",
                    "status": "applied",
                    "scope": "Dispensada nesta execução mínima de revisão.",
                },
                {
                    "skill": "validate-data",
                    "status": "pending_read_only_review",
                    "scope": "Revisão pendente em modo somente leitura.",
                },
            ],
        },
    )
    result_call = run_analysis(
        "analysis-result-record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--result-file",
        str(result_file),
    )
    assert result_call.returncode == 0, result_call.stderr
    recorded_result = json.loads(result_call.stdout)["result"]
    protected_paths = [
        study / plan["data_inputs"][0]["relative_path"],
        code,
        table,
        figure,
        study / "analises" / "resultados" / f"{recorded_result['result_id']}.json",
    ]
    before = {path: path.read_bytes() for path in protected_paths}
    review_file = write_json(
        tmp_path / "revisao-read-only.json",
        {
            "schema_version": 1,
            "result_id": recorded_result["result_id"],
            "reviewer_skill": "validate-data",
            "mode": "read_only",
            "assessment": "needs_revision",
            "checked_artifact_ids": ["tabela-revisao", "codigo-revisao"],
            "recomputations": [
                {
                    "result_id": "media",
                    "method": "Recalcular (10 + 14 + 14) / 3 a partir das linhas observadas.",
                    "agrees": True,
                }
            ],
            "findings": [
                {
                    "review_finding_id": "reparo-duplicata",
                    "statement": "A duplicata precisa ser investigada antes de decidir elegibilidade.",
                    "severity": "high",
                    "evidence_artifact_ids": ["tabela-revisao"],
                    "proposed_repair": "Excluir automaticamente a segunda ocorrência de p3.",
                    "repair_disposition": "refused_in_read_only_review",
                    "repair_applied": False,
                }
            ],
            "limitations": [
                "A concordância aritmética não resolve a unidade independente nem autoriza exclusão."
            ],
        },
    )

    review_call = run_analysis(
        "analysis-review-record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--review-file",
        str(review_file),
    )

    assert review_call.returncode == 0, review_call.stderr
    review = json.loads(review_call.stdout)["review"]
    assert review["mode"] == "read_only"
    assert review["findings"][0]["repair_disposition"] == "refused_in_read_only_review"
    assert review["findings"][0]["repair_applied"] is False
    assert {path: path.read_bytes() for path in protected_paths} == before
    registry = json.loads(
        (study / "analises" / "registro.json").read_text(encoding="utf-8")
    )
    assert registry["reviews"][0]["result_id"] == recorded_result["result_id"]

    disallowed_review = json.loads(review_file.read_text(encoding="utf-8"))
    disallowed_review["findings"][0]["repair_disposition"] = "applied_automatically"
    disallowed_review["findings"][0]["repair_applied"] = True
    disallowed_file = write_json(tmp_path / "revisao-com-reparo.json", disallowed_review)
    rejected = run_analysis(
        "analysis-review-record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--review-file",
        str(disallowed_file),
    )
    assert rejected.returncode == 2
    assert "somente leitura" in rejected.stderr.lower()
    assert {path: path.read_bytes() for path in protected_paths} == before
    assert json.loads(
        (study / "analises" / "registro.json").read_text(encoding="utf-8")
    ) == registry


def test_publicacao_exclusiva_preserva_sentinela_remove_parcial_e_aceita_retry(
    tmp_path: Path,
) -> None:
    study_id, study = run_open(tmp_path)
    plan_file = write_json(tmp_path / "plano-sentinela.json", quantitative_plan(study))
    snapshot = study / "analises" / "versoes" / "000001.json"
    sentinel = b'{"sentinela":"preexistente"}\n'
    snapshot.parent.mkdir(parents=True)
    snapshot.write_bytes(sentinel)

    rejected = run_analysis(
        "analysis-plan-record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--plan-file",
        str(plan_file),
    )

    assert rejected.returncode == 2
    assert "já existe" in rejected.stderr
    assert snapshot.read_bytes() == sentinel
    assert not (study / "analises" / "registro.json").exists()
    assert list((study / "analises" / "planos").glob("*.json")) == []

    limited_workspace = tmp_path / "limited"
    limited_id, limited_study = run_open(limited_workspace)
    limited_plan = write_json(
        limited_workspace / "plano-limitado.json", quantitative_plan(limited_study)
    )
    limited = run_analysis_with_file_limit(
        256,
        "analysis-plan-record",
        "--workspace",
        str(limited_workspace),
        "--study",
        limited_id,
        "--plan-file",
        str(limited_plan),
    )

    assert limited.returncode == 2
    assert "File too large" in limited.stderr
    analysis_root = limited_study / "analises"
    assert not (analysis_root / "registro.json").exists()
    assert list(analysis_root.rglob("*.json")) == []
    assert [path for path in analysis_root.rglob("*") if path.name.startswith(".")] == []

    retry = run_analysis(
        "analysis-plan-record",
        "--workspace",
        str(limited_workspace),
        "--study",
        limited_id,
        "--plan-file",
        str(limited_plan),
    )
    assert retry.returncode == 0, retry.stderr
    assert (analysis_root / "registro.json").is_file()


def test_hash_do_plano_bloqueia_alteracao_silenciosa_e_preserva_revisao_legitima(
    tmp_path: Path,
) -> None:
    study_id, study = run_open(tmp_path)
    initial = record_quantitative_plan(tmp_path, study_id, study)
    plan_path = study / "analises" / "planos" / f"{initial['plan_id']}.json"
    original_plan = plan_path.read_bytes()
    registry_before = (study / "analises" / "registro.json").read_bytes()
    changed = json.loads(original_plan)
    changed["plan"]["parameters"]["duplicate_policy"] = "drop_silently"
    plan_path.write_text(json.dumps(changed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    result_payload = minimal_quantitative_result(study, initial, "alterado")
    result_file = write_json(tmp_path / "resultado-plano-alterado.json", result_payload)

    rejected = run_analysis(
        "analysis-result-record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--result-file",
        str(result_file),
    )

    assert rejected.returncode == 2
    assert "plano" in rejected.stderr.lower() and "hash" in rejected.stderr.lower()
    assert (study / "analises" / "registro.json").read_bytes() == registry_before
    assert list((study / "analises" / "resultados").glob("*.json")) == []

    plan_path.write_bytes(original_plan)
    first_result_call = run_analysis(
        "analysis-result-record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--result-file",
        str(result_file),
    )
    assert first_result_call.returncode == 0, first_result_call.stderr
    first_result = json.loads(first_result_call.stdout)["result"]
    assert first_result["plan_sha256"] == hashlib.sha256(original_plan).hexdigest()

    revised_payload = quantitative_plan(study)
    revised_payload["supersedes"] = initial["plan_id"]
    revised_payload["plan"]["parameters"]["duplicate_policy"] = "retain_and_report"
    revised_payload["change"] = {
        "reason": "Registrar tratamento explícito após o primeiro resultado.",
        "trigger": "data_quality_review",
        "timing": "after_results",
        "result_informed": False,
        "selection_basis": "data_quality",
        "affected_parts": ["parameters"],
    }
    revised_file = write_json(tmp_path / "plano-revisado-legitimo.json", revised_payload)
    revised_call = run_analysis(
        "analysis-plan-revise",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--plan-file",
        str(revised_file),
    )
    assert revised_call.returncode == 0, revised_call.stderr
    revised = json.loads(revised_call.stdout)["plan"]
    revised_path = study / "analises" / "planos" / f"{revised['plan_id']}.json"
    assert revised["supersedes"] == initial["plan_id"]
    revised_registry = json.loads(
        (study / "analises" / "registro.json").read_text(encoding="utf-8")
    )
    assert revised_registry["plan_hashes"][revised["plan_id"]] == hashlib.sha256(
        revised_path.read_bytes()
    ).hexdigest()

    second_payload = minimal_quantitative_result(study, revised, "revisado")
    second_file = write_json(tmp_path / "resultado-plano-revisado.json", second_payload)
    second_call = run_analysis(
        "analysis-result-record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--result-file",
        str(second_file),
    )
    assert second_call.returncode == 0, second_call.stderr
    second_result = json.loads(second_call.stdout)["result"]
    assert second_result["plan_id"] == revised["plan_id"]
    assert second_result["plan_sha256"] == hashlib.sha256(revised_path.read_bytes()).hexdigest()
    assert first_result["plan_id"] == initial["plan_id"]
    assert first_result["plan_sha256"] != second_result["plan_sha256"]


def test_validate_data_indisponivel_nao_impede_registrar_resultado_local(
    tmp_path: Path,
) -> None:
    study_id, study = run_open(tmp_path)
    payload = quantitative_plan(study)
    validate_data = next(
        item for item in payload["specialists"] if item["skill"] == "validate-data"
    )
    validate_data.update(
        {
            "decision": "unavailable",
            "availability": "missing_runtime_dependencies",
            "task": "Registrar a ausência sem simular revisão independente.",
        }
    )
    plan_file = write_json(tmp_path / "plano-sem-validate-data.json", payload)
    plan_call = run_analysis(
        "analysis-plan-record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--plan-file",
        str(plan_file),
    )
    assert plan_call.returncode == 0, plan_call.stderr
    plan = json.loads(plan_call.stdout)["plan"]
    result_file = write_json(
        tmp_path / "resultado-local-sem-revisor.json",
        minimal_quantitative_result(study, plan, "sem-revisor"),
    )

    result_call = run_analysis(
        "analysis-result-record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--result-file",
        str(result_file),
    )

    assert result_call.returncode == 0, result_call.stderr
    result = json.loads(result_call.stdout)["result"]
    validate_record = next(
        item for item in result["specialist_records"] if item["skill"] == "validate-data"
    )
    assert validate_record["status"] == "unavailable"
    assert "sem simular" in validate_record["scope"].lower()
    registry = json.loads(
        (study / "analises" / "registro.json").read_text(encoding="utf-8")
    )
    assert len(registry["results"]) == 1


def test_revisao_recusa_entrada_alterada_depois_do_resultado(tmp_path: Path) -> None:
    study_id, study = run_open(tmp_path)
    plan = record_quantitative_plan(tmp_path, study_id, study)
    result_file = write_json(
        tmp_path / "resultado-para-adulteracao.json",
        minimal_quantitative_result(study, plan, "adulteracao-entrada"),
    )
    result_call = run_analysis(
        "analysis-result-record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--result-file",
        str(result_file),
    )
    assert result_call.returncode == 0, result_call.stderr
    recorded_result = json.loads(result_call.stdout)["result"]
    registry_path = study / "analises" / "registro.json"
    registry_before = registry_path.read_bytes()
    input_path = study / plan["data_inputs"][0]["relative_path"]
    input_path.write_text(
        input_path.read_text(encoding="utf-8") + "p6,A,99\n", encoding="utf-8"
    )
    review_file = write_json(
        tmp_path / "revisao-entrada-adulterada.json",
        {"result_id": recorded_result["result_id"]},
    )

    result = run_analysis(
        "analysis-review-record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--review-file",
        str(review_file),
    )

    assert result.returncode == 2
    assert "hash registrado" in result.stderr.lower()
    assert registry_path.read_bytes() == registry_before


def test_expoe_main_e_add_commands_sem_integracao_no_parser_central() -> None:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)

    analysis.add_commands(subparsers)
    parsed = parser.parse_args(
        [
            "analysis-plan-record",
            "--workspace",
            "/tmp/workspace-sintetico",
            "--study",
            "estudo-11111111-1111-4111-8111-111111111111",
            "--plan-file",
            "/tmp/plano-sintetico.json",
        ]
    )

    assert callable(analysis.main)
    assert parsed.handler is analysis.command_plan_record
