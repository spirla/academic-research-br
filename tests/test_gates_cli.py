import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def run_gates(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "academic_research.gates", *args],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def write_input(path: Path, **changes: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "schema_version": 1,
        "operation": "draft",
        "language": "pt-BR",
        "text": "O resultado é direto.",
        "previous_text": None,
        "protected_spans": [],
        "contextual_assessments": [],
    }
    payload.update(changes)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return payload


def read_stdout(result: subprocess.CompletedProcess[str]) -> dict[str, Any]:
    value = json.loads(result.stdout)
    assert isinstance(value, dict)
    return value


def test_veto_expresso_bloqueia_texto_pt_fora_de_contexto_protegido(
    tmp_path: Path,
) -> None:
    source = tmp_path / "entrada.json"
    write_input(source, text="Este ponto é crucial para o argumento.")

    result = run_gates("evaluate", "--input", str(source))

    assert result.returncode == 2
    report = read_stdout(result)
    assert report["delivery_status"] == "blocked"
    assert report["text_unchanged"] is True
    assert report["counts"] == {
        "blocking": 1,
        "contextual": 0,
        "protected_conflicts": 0,
        "human_choice": 0,
        "unassessed_prohibited": 0,
    }
    finding = report["findings"][0]
    assert finding["rule_id"] == "VETO-PT-CRUCIAL"
    assert finding["classification"] == "explicit_veto"
    assert finding["consequence"] == "block_delivery"


def test_avaliacao_contextual_afasta_falso_positivo_tecnico(tmp_path: Path) -> None:
    source = tmp_path / "entrada.json"
    text = "O modelo usa um estimador robusto à heterocedasticidade."
    write_input(
        source,
        operation="review",
        text=text,
        contextual_assessments=[
            {
                "rule_id": "ALERTA-PT-ENFASE-VAZIA",
                "status": "false_positive",
                "excerpt": "robusto",
                "start": text.index("robusto"),
                "end": text.index("robusto") + len("robusto"),
                "text_version": "current",
                "reason": "Robusto qualifica o estimador no sentido técnico.",
                "suggestion": None,
            }
        ],
    )

    result = run_gates("evaluate", "--input", str(source))

    assert result.returncode == 0
    report = read_stdout(result)
    assert report["delivery_status"] == "pass"
    assert report["counts"] == {
        "blocking": 0,
        "contextual": 0,
        "protected_conflicts": 0,
        "human_choice": 0,
        "unassessed_prohibited": 0,
    }
    assert [item["disposition"] for item in report["findings"]] == [
        "dismissed_false_positive"
    ]
    assert report["findings"][0]["text_version"] == "current"
    assert report["findings"][0]["start"] == text.index("robusto")


def test_duas_ocorrencias_recebem_juizos_contextuais_independentes(
    tmp_path: Path,
) -> None:
    source = tmp_path / "entrada.json"
    text = (
        "O estimador robusto segue a definição técnica. "
        "O impacto social será robusto."
    )
    first = text.index("robusto")
    second = text.rindex("robusto")
    write_input(
        source,
        operation="review",
        text=text,
        contextual_assessments=[
            {
                "rule_id": "ALERTA-PT-ENFASE-VAZIA",
                "status": "false_positive",
                "excerpt": "robusto",
                "start": first,
                "end": first + len("robusto"),
                "text_version": "current",
                "reason": "A primeira ocorrência qualifica o estimador no sentido técnico.",
                "suggestion": None,
            },
            {
                "rule_id": "ALERTA-PT-ENFASE-VAZIA",
                "status": "confirmed",
                "excerpt": "robusto",
                "start": second,
                "end": second + len("robusto"),
                "text_version": "current",
                "reason": "A segunda ocorrência enfatiza o impacto sem indicar a dimensão avaliada.",
                "suggestion": "Nomear a dimensão do impacto, se houver fundamento.",
            },
        ],
    )

    result = run_gates("evaluate", "--input", str(source))

    assert result.returncode == 0
    report = read_stdout(result)
    assert report["delivery_status"] == "review_required"
    assert report["counts"]["contextual"] == 1
    assert [item["disposition"] for item in report["findings"]] == [
        "dismissed_false_positive",
        "confirmed_contextual_issue",
    ]
    assert [item["start"] for item in report["findings"]] == [first, second]
    assert [item["assessment_status"] for item in report["findings"]] == [
        "false_positive",
        "confirmed",
    ]
    assert report["findings"][1]["reason"].startswith("A segunda ocorrência")


def test_avaliacao_da_versao_anterior_nao_resolve_ocorrencia_atual(
    tmp_path: Path,
) -> None:
    source = tmp_path / "entrada.json"
    previous = (
        "Os relatos não permitem atribuir causalidade ao uso da ferramenta."
    )
    current = "A redação impede atribuí-la causalmente ao uso da ferramenta."
    excerpt = "não permitem atribuir causalidade"
    start = previous.index(excerpt)
    write_input(
        source,
        operation="review",
        previous_text=previous,
        text=current,
        contextual_assessments=[
            {
                "rule_id": "SENTIDO-CAUSALIDADE-INSUFICIENCIA",
                "status": "false_positive",
                "excerpt": excerpt,
                "start": start,
                "end": start + len(excerpt),
                "text_version": "previous",
                "reason": "A avaliação se limita à formulação da versão anterior.",
                "suggestion": None,
            }
        ],
    )

    result = run_gates("evaluate", "--input", str(source))

    assert result.returncode == 0
    report = read_stdout(result)
    assert report["delivery_status"] == "review_required"
    assert report["counts"]["human_choice"] == 1
    assert {item["text_version"] for item in report["findings"]} == {
        "current",
        "previous",
    }
    current_finding = next(
        item for item in report["findings"] if item["text_version"] == "current"
    )
    assert current_finding["disposition"] == "human_choice_required"
    assert current_finding["origin"] == "comparison_candidate"


def test_avaliacao_contextual_protegida_nao_emite_correcao(tmp_path: Path) -> None:
    source = tmp_path / "entrada.json"
    text = "A fonte define o termo técnico robusto."
    start = text.index("robusto")
    end = start + len("robusto")
    write_input(
        source,
        operation="review",
        text=text,
        protected_spans=[
            {
                "start": start,
                "end": end,
                "kind": "technical_term",
                "label": "termo técnico da fonte",
            }
        ],
        contextual_assessments=[
            {
                "rule_id": "ALERTA-PT-ENFASE-VAZIA",
                "status": "confirmed",
                "excerpt": "robusto",
                "start": start,
                "end": end,
                "text_version": "current",
                "reason": "O termo foi examinado no contexto protegido da fonte.",
                "suggestion": "Trocar por forte.",
            }
        ],
    )

    result = run_gates("evaluate", "--input", str(source))

    assert result.returncode == 0
    report = read_stdout(result)
    assert report["delivery_status"] == "review_required"
    assert report["counts"]["protected_conflicts"] == 1
    assert len(report["findings"]) == 1
    finding = report["findings"][0]
    assert finding["disposition"] == "protected_conflict"
    assert finding["protected_context"]["kind"] == "technical_term"
    assert finding["suggestion"] is None


def test_avaliacao_contextual_recusa_regra_inaplicavel_ao_idioma(
    tmp_path: Path,
) -> None:
    source = tmp_path / "entrada.json"
    text = "The impact is robust."
    start = text.index("robust")
    write_input(
        source,
        operation="review",
        language="en",
        text=text,
        contextual_assessments=[
            {
                "rule_id": "ALERTA-PT-ENFASE-VAZIA",
                "status": "confirmed",
                "excerpt": "robust",
                "start": start,
                "end": start + len("robust"),
                "text_version": "current",
                "reason": "Avaliação indevida de regra exclusiva do português.",
                "suggestion": None,
            }
        ],
    )

    result = run_gates("evaluate", "--input", str(source))

    assert result.returncode == 2
    assert result.stdout == ""
    assert "idioma ou etapa" in result.stderr


def test_avaliacao_contextual_ambigua_sem_localizacao_e_recusada(
    tmp_path: Path,
) -> None:
    source = tmp_path / "entrada.json"
    write_input(
        source,
        operation="review",
        text=(
            "O estimador robusto segue a definição técnica. "
            "O impacto social será robusto."
        ),
        contextual_assessments=[
            {
                "rule_id": "ALERTA-PT-ENFASE-VAZIA",
                "status": "false_positive",
                "excerpt": "robusto",
                "reason": "Apenas a primeira ocorrência foi examinada.",
                "suggestion": None,
            }
        ],
    )

    result = run_gates("evaluate", "--input", str(source))

    assert result.returncode == 2
    assert result.stdout == ""
    assert "Avaliação contextual inválida" in result.stderr


def test_tres_vetos_pessoais_permanecem_absolutos_na_prosa_pt(
    tmp_path: Path,
) -> None:
    cases = {
        "crucial": "VETO-PT-CRUCIAL",
        "Em conclusão": "VETO-PT-EM-CONCLUSAO",
        "em síntese": "VETO-PT-EM-SINTESE",
    }
    for index, (term, rule_id) in enumerate(cases.items()):
        source = tmp_path / f"entrada-{index}.json"
        write_input(source, text=f"{term}, a hipótese foi mantida.")

        result = run_gates("evaluate", "--input", str(source))

        assert result.returncode == 2
        report = read_stdout(result)
        assert report["delivery_status"] == "blocked"
        assert report["findings"][0]["rule_id"] == rule_id


def test_termo_vetado_em_citacao_e_preservado_e_sinalizado(tmp_path: Path) -> None:
    source = tmp_path / "entrada.json"
    text = "A fonte afirma: “A distinção é crucial para o resultado”."
    start = text.index("A distinção")
    end = text.index("”.")
    write_input(
        source,
        operation="review",
        text=text,
        protected_spans=[
            {
                "start": start,
                "end": end,
                "kind": "quotation",
                "label": "citação literal da fonte",
            }
        ],
    )

    result = run_gates("evaluate", "--input", str(source))

    assert result.returncode == 0
    report = read_stdout(result)
    assert report["delivery_status"] == "review_required"
    assert report["counts"]["blocking"] == 0
    assert report["counts"]["protected_conflicts"] == 1
    finding = report["findings"][0]
    assert finding["rule_id"] == "VETO-PT-CRUCIAL"
    assert finding["consequence"] == "preserve_and_signal"
    assert finding["protected_context"]["kind"] == "quotation"
    assert report["text_sha256"] == hashlib.sha256(text.encode()).hexdigest()


def test_alerta_contextual_nao_bloqueia_sem_julgamento_semantico(
    tmp_path: Path,
) -> None:
    source = tmp_path / "entrada.json"
    write_input(source, text="O método robusto sustenta o recorte.")

    result = run_gates("evaluate", "--input", str(source))

    assert result.returncode == 0
    report = read_stdout(result)
    assert report["delivery_status"] == "review_required"
    assert report["counts"]["blocking"] == 0
    assert report["counts"]["contextual"] == 1
    assert report["findings"][0]["classification"] == "contextual_alert"
    assert report["findings"][0]["consequence"] == "semantic_review_required"


def test_vetos_pt_nao_sao_traduzidos_mecanicamente_para_ingles(
    tmp_path: Path,
) -> None:
    source = tmp_path / "entrada.json"
    write_input(
        source,
        operation="translate",
        language="en",
        previous_text="A questão exige exame.",
        text="This is a crucial question.",
    )

    result = run_gates("evaluate", "--input", str(source))

    assert result.returncode == 0
    report = read_stdout(result)
    assert report["delivery_status"] == "pass"
    assert report["findings"] == []
    assert report["language_limits"] == ["LIMITE-EN-SEM-TRADUCAO-MECANICA"]


def test_comparacao_pt_sinaliza_mudanca_ambigua_de_insuficiencia_causal(
    tmp_path: Path,
) -> None:
    source = tmp_path / "entrada.json"
    previous = (
        "Os relatos sugerem melhora, mas não permitem atribuir causalidade ao uso da ferramenta."
    )
    current = (
        "Os relatos sugerem melhora, mas impede atribuí-la causalmente ao uso da ferramenta."
    )
    write_input(
        source,
        operation="edit",
        text=current,
        previous_text=previous,
    )

    result = run_gates("evaluate", "--input", str(source))

    assert result.returncode == 0
    report = read_stdout(result)
    assert report["delivery_status"] == "review_required"
    assert report["counts"]["human_choice"] == 1
    finding = report["findings"][0]
    assert finding["rule_id"] == "SENTIDO-CAUSALIDADE-INSUFICIENCIA"
    assert finding["classification"] == "semantic_safeguard"
    assert finding["consequence"] == "do_not_apply_without_semantic_decision"
    assert finding["suggestion"] == (
        "Com estes dados, os relatos não são suficientes para atribuir causalidade ao uso da ferramenta."
    )


def test_comparacao_en_sinaliza_mudanca_ambigua_sem_importar_veto_pt(
    tmp_path: Path,
) -> None:
    source = tmp_path / "entrada.json"
    write_input(
        source,
        operation="translate",
        language="en",
        previous_text=(
            "The reports are not sufficient to attribute causality to use of the tool."
        ),
        text="The reports rules out attributing causally to use of the tool.",
    )

    result = run_gates("evaluate", "--input", str(source))

    assert result.returncode == 0
    report = read_stdout(result)
    assert report["counts"]["human_choice"] == 1
    assert report["counts"]["blocking"] == 0
    assert report["findings"][0]["suggestion"].startswith("With these data")


def test_edicao_autorizada_precisa_passa_e_conserva_comparacao(
    tmp_path: Path,
) -> None:
    source = tmp_path / "entrada.json"
    previous = "O resultado é crucial para a discussão."
    current = "O resultado delimita a discussão."
    write_input(
        source,
        operation="edit",
        previous_text=previous,
        text=current,
    )

    result = run_gates("evaluate", "--input", str(source))

    assert result.returncode == 0
    report = read_stdout(result)
    assert report["delivery_status"] == "pass"
    assert report["text_sha256"] == hashlib.sha256(current.encode()).hexdigest()
    assert report["previous_text_sha256"] == hashlib.sha256(previous.encode()).hexdigest()
    assert report["text_unchanged"] is True


def test_revisao_e_final_check_gravam_so_parecer_e_preservam_entrada(
    tmp_path: Path,
) -> None:
    for operation in ("review", "final_check"):
        source = tmp_path / f"entrada-{operation}.json"
        report_path = tmp_path / f"parecer-{operation}.json"
        write_input(
            source,
            operation=operation,
            text="O método robusto sustenta o recorte.",
        )
        before = source.read_bytes()

        result = run_gates(
            "evaluate",
            "--input",
            str(source),
            "--report",
            str(report_path),
        )

        assert result.returncode == 0
        assert source.read_bytes() == before
        assert report_path.read_text(encoding="utf-8") == result.stdout
        assert read_stdout(result)["text_unchanged"] is True


def test_export_e_fonte_canonicamente_versionada_e_sem_path_pessoal(
    tmp_path: Path,
) -> None:
    output = tmp_path / "gates-v1.json"

    result = run_gates("export", "--output", str(output))

    assert result.returncode == 0
    receipt = read_stdout(result)
    exported = json.loads(output.read_text(encoding="utf-8"))
    assert exported["ruleset_version"] == "2.4.0"
    assert len(exported["classification_dimensions"]) == 12
    dimensions = set(exported["classification_dimensions"])
    for rule in exported["rules"]:
        assert dimensions <= set(rule)
    serialized = output.read_bytes()
    assert receipt["sha256"] == hashlib.sha256(serialized).hexdigest()
    assert "/Users/" not in output.read_text(encoding="utf-8")
    assert "Rafa`s Second Brain" not in output.read_text(encoding="utf-8")


def test_saida_existente_nao_e_sobrescrita(tmp_path: Path) -> None:
    source = tmp_path / "entrada.json"
    report_path = tmp_path / "parecer.json"
    write_input(source)
    report_path.write_text("preservar", encoding="utf-8")

    result = run_gates(
        "evaluate", "--input", str(source), "--report", str(report_path)
    )

    assert result.returncode == 2
    assert "já existe" in result.stderr
    assert report_path.read_text(encoding="utf-8") == "preservar"


def test_falha_parcial_de_export_remove_so_arquivo_criado_na_tentativa(
    tmp_path: Path,
) -> None:
    output = tmp_path / "gates-v1.json"
    script = "\n".join(
        [
            "import resource",
            "import signal",
            "import sys",
            "signal.signal(signal.SIGXFSZ, signal.SIG_IGN)",
            "resource.setrlimit(resource.RLIMIT_FSIZE, (256, 256))",
            "from academic_research.gates import main",
            "raise SystemExit(main())",
        ]
    )

    limited = subprocess.run(
        [
            sys.executable,
            "-c",
            script,
            "export",
            "--output",
            str(output),
        ],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )

    assert limited.returncode == 2
    assert "File too large" in limited.stderr
    assert not output.exists()
    assert list(tmp_path.iterdir()) == []

    retry = run_gates("export", "--output", str(output))

    assert retry.returncode == 0
    assert output.exists()


def contextual(rule_id: str, text: str, excerpt: str, status: str, reason: str) -> dict[str, Any]:
    start = text.index(excerpt)
    return {
        "rule_id": rule_id,
        "status": status,
        "excerpt": excerpt,
        "start": start,
        "end": start + len(excerpt),
        "text_version": "current",
        "reason": reason,
        "suggestion": None,
    }


def test_construcoes_proibidas_viram_candidatas_sem_bloqueio_antes_da_leitura(
    tmp_path: Path,
) -> None:
    source = tmp_path / "entrada.json"
    text = (
        "Este artigo pergunta se a confiança mútua basta. "
        "Com base nos resumos consultados, a tese parece plausível. "
        "O fichamento sustenta a conclusão. "
        "O dispositivo que governa a matéria cria um framework."
    )
    write_input(source, operation="review", text=text)

    result = run_gates("evaluate", "--input", str(source))

    assert result.returncode == 0
    report = read_stdout(result)
    assert report["delivery_status"] == "review_required"
    found = {(item["rule_id"], item["excerpt"]) for item in report["findings"]}
    assert ("PROIBIDO-PT-METADISCURSO", "Este artigo") in found
    assert ("PROIBIDO-PT-META-PESQUISA", "Com base nos resumos") in found
    assert ("PROIBIDO-PT-DISCURSO-INTERNO", "fichamento") in found
    assert ("PROIBIDO-PT-JARGAO-ENGENHARIA", "governa") in found
    assert ("PROIBIDO-PT-JARGAO-ENGENHARIA", "framework") in found
    assert all(
        item["disposition"] == "contextual_candidate" for item in report["findings"]
    )


def test_construcao_proibida_confirmada_bloqueia_entrega(tmp_path: Path) -> None:
    source = tmp_path / "entrada.json"
    text = "A seguir, a seção examina a jurisprudência do Tribunal."
    write_input(
        source,
        operation="final_check",
        text=text,
        contextual_assessments=[
            contextual(
                "PROIBIDO-PT-METADISCURSO",
                text,
                "A seguir",
                "confirmed",
                "Anuncia o movimento do texto sem afirmar a proposição.",
            )
        ],
    )

    result = run_gates("evaluate", "--input", str(source))

    assert result.returncode == 2
    report = read_stdout(result)
    assert report["delivery_status"] == "blocked"
    assert report["counts"]["blocking"] == 1
    finding = report["findings"][0]
    assert finding["rule_id"] == "PROIBIDO-PT-METADISCURSO"
    assert finding["disposition"] == "blocking"
    assert finding["consequence"] == "block_delivery"
    assert report["text_unchanged"] is True


def test_meta_pesquisa_na_secao_de_metodo_e_afastada_com_razao(tmp_path: Path) -> None:
    source = tmp_path / "entrada.json"
    text = "Esta pesquisa examinou as decisões publicadas entre 2015 e 2024."
    write_input(
        source,
        operation="review",
        text=text,
        contextual_assessments=[
            contextual(
                "PROIBIDO-PT-META-PESQUISA",
                text,
                "Esta pesquisa",
                "false_positive",
                "Trecho da seção de método, em registro factual.",
            )
        ],
    )

    result = run_gates("evaluate", "--input", str(source))

    assert result.returncode == 0
    report = read_stdout(result)
    assert report["delivery_status"] == "pass"
    assert [item["disposition"] for item in report["findings"]] == [
        "dismissed_false_positive"
    ]


def test_termo_do_objeto_protegido_nao_bloqueia_mesmo_confirmado(tmp_path: Path) -> None:
    source = tmp_path / "entrada.json"
    text = "O estudo mede como prompts padronizados alteram a fundamentação."
    start = text.index("prompts")
    write_input(
        source,
        operation="review",
        text=text,
        protected_spans=[
            {
                "start": start,
                "end": start + len("prompts"),
                "kind": "technical_term",
                "label": "objeto do artigo",
            }
        ],
        contextual_assessments=[
            contextual(
                "PROIBIDO-PT-DISCURSO-INTERNO",
                text,
                "prompts",
                "confirmed",
                "Avaliação registrada sobre termo que o artigo estuda.",
            )
        ],
    )

    result = run_gates("evaluate", "--input", str(source))

    assert result.returncode == 0
    report = read_stdout(result)
    assert report["counts"]["blocking"] == 0
    assert [item["disposition"] for item in report["findings"]] == [
        "protected_conflict"
    ]


def test_texto_afirmativo_passa_sem_candidatos(tmp_path: Path) -> None:
    source = tmp_path / "entrada.json"
    write_input(
        source,
        operation="final_check",
        text=(
            "A Tabela 2 reúne as decisões por Estado-Membro. "
            "O Regulamento disciplina o reconhecimento das decisões estrangeiras."
        ),
    )

    result = run_gates("evaluate", "--input", str(source))

    assert result.returncode == 0
    report = read_stdout(result)
    assert report["delivery_status"] == "pass"
    assert report["findings"] == []


REFERENCES = PROJECT_ROOT / "skills" / "academico-escrita" / "references"


def load_reference(name: str) -> dict[str, Any]:
    value = json.loads((REFERENCES / name).read_text(encoding="utf-8"))
    assert isinstance(value, dict)
    return value


def test_versoes_publicadas_anteriores_ficam_preservadas_e_so_a_2_4_e_vigente() -> None:
    current = load_reference("gates-escrita-v2.4.json")
    v23_raw = (REFERENCES / "gates-escrita-v2.3.json").read_bytes()
    v23 = json.loads(v23_raw)
    v22_raw = (REFERENCES / "gates-escrita-v2.2.json").read_bytes()
    v22 = json.loads(v22_raw)
    v21_raw = (REFERENCES / "gates-escrita-v2.1.json").read_bytes()
    v2_raw = (REFERENCES / "gates-escrita-v2.json").read_bytes()
    v1_raw = (REFERENCES / "gates-escrita-v1.json").read_bytes()
    v21 = json.loads(v21_raw)
    v2 = json.loads(v2_raw)
    v1 = json.loads(v1_raw)
    superseded = {
        item["source_id"]: item["sha256_at_import"]
        for item in current["source_documents"]
        if item["role"] == "superseded_ruleset"
    }
    assert current["ruleset_version"] == "2.4.0"
    assert v23["ruleset_version"] == "2.3.0"
    assert v22["ruleset_version"] == "2.2.0"
    assert v21["ruleset_version"] == "2.1.0"
    assert v2["ruleset_version"] == "2.0.0"
    assert v1["ruleset_version"] == "1.0.2"
    assert superseded == {
        "gates-escrita-1.0.2": hashlib.sha256(v1_raw).hexdigest(),
        "gates-escrita-2.0.0": hashlib.sha256(v2_raw).hexdigest(),
        "gates-escrita-2.1.0": hashlib.sha256(v21_raw).hexdigest(),
        "gates-escrita-2.2.0": hashlib.sha256(v22_raw).hexdigest(),
        "gates-escrita-2.3.0": hashlib.sha256(v23_raw).hexdigest(),
    }
    v2_rules = {rule["rule_id"]: rule for rule in v2["rules"]}
    for rule in v1["rules"]:
        assert v2_rules[rule["rule_id"]] == rule
    current_ids = {rule["rule_id"] for rule in current["rules"]}
    assert set(v2_rules) <= current_ids
    assert len(current_ids) == len(v2_rules) + 7
    assert current["rules"] == v21["rules"] == v22["rules"] == v23["rules"]
    gates_module = (PROJECT_ROOT / "academic_research" / "gates.py").read_text(encoding="utf-8")
    assert '"gates-escrita-v2.4.json"' in gates_module
    assert '"gates-escrita-v2.3.json"' not in gates_module
    assert '"gates-escrita-v2.2.json"' not in gates_module
    assert '"gates-escrita-v2.1.json"' not in gates_module
    assert '"gates-escrita-v2.json"' not in gates_module
    assert '"gates-escrita-v1.json"' not in gates_module


def test_hash_da_regua_registrado_no_conjunto_vigente_confere_com_o_arquivo() -> None:
    current = load_reference("gates-escrita-v2.4.json")
    source = next(
        item
        for item in current["source_documents"]
        if item["source_id"] == "academico-prosa-academica"
    )
    regua = REFERENCES / "prosa-academica.md"
    assert source["logical_path"] == "skills/academico-escrita/references/prosa-academica.md"
    assert source["sha256_at_import"] == hashlib.sha256(regua.read_bytes()).hexdigest()


def test_metricas_de_prosa_nunca_bloqueiam_a_entrega() -> None:
    current = load_reference("gates-escrita-v2.4.json")
    metric = [
        rule
        for rule in current["rules"]
        if rule["verification"]["mode"] == "metric_candidate_then_semantic_judgment"
    ]
    assert {rule["rule_id"] for rule in metric} == {
        "ALERTA-PT-PERIODO-LONGO",
        "ALERTA-PT-CACOETE",
    }
    assert all(rule["severity"] == "warn" for rule in metric)
    for rule_id in ("ALERTA-PT-ENUMERACAO-AMBIGUA", "ALERTA-PT-CADEIA"):
        rule = next(item for item in current["rules"] if item["rule_id"] == rule_id)
        assert rule["severity"] == "warn"


def evaluate_text(
    tmp_path: Path, text: str, operation: str = "review", **changes: Any
) -> tuple[subprocess.CompletedProcess[str], dict[str, Any]]:
    source = tmp_path / f"entrada-{len(list(tmp_path.iterdir()))}.json"
    write_input(source, operation=operation, text=text, **changes)
    result = run_gates("evaluate", "--input", str(source))
    return result, read_stdout(result)


def found_pairs(report: dict[str, Any]) -> set[tuple[str, str]]:
    return {(item["rule_id"], item["excerpt"]) for item in report["findings"]}


def test_conferencia_final_trava_candidato_proibido_sem_avaliacao(tmp_path: Path) -> None:
    text = "Este artigo sustenta que a confiança mútua depende da independência judicial."

    result, report = evaluate_text(tmp_path, text, operation="final_check")

    assert result.returncode == 2
    assert report["delivery_status"] == "assessment_required"
    assert report["counts"]["unassessed_prohibited"] == 1
    assert report["counts"]["blocking"] == 0
    finding = report["findings"][0]
    assert finding["rule_id"] == "PROIBIDO-PT-METADISCURSO"
    assert finding["disposition"] == "assessment_required"
    assert finding["consequence"] == "block_delivery_until_assessed"


def test_conferencia_final_passa_quando_candidato_e_dispensado_com_razao(
    tmp_path: Path,
) -> None:
    text = "Este artigo sustenta que a confiança mútua depende da independência judicial."
    assessment = contextual(
        "PROIBIDO-PT-METADISCURSO",
        text,
        "Este artigo",
        "false_positive",
        "Frase de objetivo na parte metodológica, exigida pelo periódico, que afirma a tese.",
    )

    result, report = evaluate_text(
        tmp_path, text, operation="final_check", contextual_assessments=[assessment]
    )

    assert result.returncode == 0
    assert report["delivery_status"] == "pass"
    assert report["counts"]["unassessed_prohibited"] == 0


def test_revisao_emite_parecer_com_impedimento_sem_travar_a_emissao(tmp_path: Path) -> None:
    text = "Este artigo sustenta que a confiança mútua depende da independência judicial."

    result, report = evaluate_text(tmp_path, text, operation="review")

    assert result.returncode == 0
    assert report["delivery_status"] == "review_required"
    assert report["counts"]["unassessed_prohibited"] == 1
    finding = report["findings"][0]
    assert finding["disposition"] == "contextual_candidate"
    assert finding["consequence"] == "impediment_to_resolve_in_authorized_application"


def test_escolha_humana_e_mudanca_de_sentido_contam_como_avaliacao_sem_bloquear(
    tmp_path: Path,
) -> None:
    text = "Este artigo sustenta a tese. O dispositivo que governa a matéria fixa prazo."
    assessments = [
        contextual(
            "PROIBIDO-PT-METADISCURSO",
            text,
            "Este artigo",
            "requires_human_choice",
            "A reescrita depende de o pesquisador escolher entre afirmar a tese e mover a frase ao método.",
        ),
        contextual(
            "PROIBIDO-PT-JARGAO-ENGENHARIA",
            text,
            "governa",
            "meaning_change",
            "Trocar por rege pode ampliar o alcance normativo atribuído ao dispositivo.",
        ),
    ]

    result, report = evaluate_text(
        tmp_path, text, operation="final_check", contextual_assessments=assessments
    )

    assert result.returncode == 0
    assert report["delivery_status"] == "review_required"
    assert report["counts"]["human_choice"] == 2
    assert report["counts"]["unassessed_prohibited"] == 0
    assert report["counts"]["blocking"] == 0
    assert {item["disposition"] for item in report["findings"]} == {"human_choice_required"}


def test_avaliacao_da_versao_anterior_nao_dispensa_candidato_proibido_atual(
    tmp_path: Path,
) -> None:
    previous = "Este artigo pergunta se a confiança basta."
    current = "Este artigo sustenta que a confiança não basta."
    assessment = contextual(
        "PROIBIDO-PT-METADISCURSO",
        previous,
        "Este artigo",
        "false_positive",
        "Avaliação limitada à formulação anterior.",
    )
    assessment["text_version"] = "previous"

    result, report = evaluate_text(
        tmp_path,
        current,
        operation="final_check",
        previous_text=previous,
        contextual_assessments=[assessment],
    )

    assert result.returncode == 2
    assert report["delivery_status"] == "assessment_required"
    assert report["counts"]["unassessed_prohibited"] == 1
    assert {item["text_version"] for item in report["findings"]} == {"current", "previous"}


def test_confirmacao_prevalece_sobre_falta_de_avaliacao(tmp_path: Path) -> None:
    text = "Este artigo pergunta se a confiança basta. O dispositivo que governa a matéria fixa prazo."
    assessment = contextual(
        "PROIBIDO-PT-JARGAO-ENGENHARIA",
        text,
        "governa",
        "confirmed",
        "Decalque de the provision that governs; o português tem rege.",
    )

    result, report = evaluate_text(
        tmp_path, text, operation="final_check", contextual_assessments=[assessment]
    )

    assert result.returncode == 2
    assert report["delivery_status"] == "blocked"
    assert report["counts"]["blocking"] == 1
    assert report["counts"]["unassessed_prohibited"] == 1


def test_regressao_frases_do_artigo_v1(tmp_path: Path) -> None:
    linha_9 = (
        "Este artigo pergunta que arranjos de governança sustentam essa cooperação direta "
        "e que condições e tensões a literatura associa a eles. As obras externas foram "
        "examinadas pelos resumos, limite declarado ao longo do texto."
    )
    linha_29 = (
        "O artigo está dividido em oito seções além desta introdução. A seção 2 descreve o "
        "método da revisão. A seção 3 constrói a lente teórica a partir da governança "
        "judicial, da governação em rede e da inovação institucional. As seções 4 a 7 "
        "examinam os quatro arranjos. A seção 8 reúne os parâmetros de governança e seus "
        "impactos para a prestação jurisdicional, e a seção 9 apresenta as conclusões e os "
        "limites do estudo."
    )
    linha_33 = (
        "O percurso foi registrado passo a passo em repositório próprio, com os dados brutos "
        "de cada consulta e o hash de cada arquivo, o que permite refazer as decisões de seleção."
    )
    linha_143 = (
        "As obras externas foram examinadas pelos resumos, e as normas por excertos dos "
        "dispositivos. A busca não foi exaustiva, a literatura em alemão e italiano foi "
        "apenas sondada, e bases por assinatura não foram consultadas."
    )
    linha_145 = (
        "Para a dissertação a que este estudo se vincula, a tarefa seguinte é verificar em "
        "que medida esses parâmetros ajudam a avaliar desenhos de cooperação judicial."
    )

    _, report_9 = evaluate_text(tmp_path, linha_9)
    assert {
        ("PROIBIDO-PT-METADISCURSO", "Este artigo"),
        ("PROIBIDO-PT-METADISCURSO", "ao longo do texto"),
        ("PROIBIDO-PT-META-PESQUISA", "examinadas pelos resumos"),
    } <= found_pairs(report_9)

    _, report_29 = evaluate_text(tmp_path, linha_29)
    assert {
        ("PROIBIDO-PT-METADISCURSO", "O artigo está dividido em"),
        ("PROIBIDO-PT-METADISCURSO", "desta introdução"),
        ("PROIBIDO-PT-METADISCURSO", "A seção 2 descreve"),
        ("PROIBIDO-PT-METADISCURSO", "A seção 3 constrói"),
        ("PROIBIDO-PT-METADISCURSO", "As seções 4 a 7 examinam"),
        ("PROIBIDO-PT-METADISCURSO", "A seção 8 reúne"),
        ("PROIBIDO-PT-METADISCURSO", "a seção 9 apresenta"),
    } <= found_pairs(report_29)

    _, report_33 = evaluate_text(tmp_path, linha_33)
    assert not [
        item for item in report_33["findings"] if item["rule_id"].startswith("PROIBIDO-PT-")
    ]

    _, report_143 = evaluate_text(tmp_path, linha_143)
    assert {
        ("PROIBIDO-PT-META-PESQUISA", "examinadas pelos resumos"),
        ("PROIBIDO-PT-META-PESQUISA", "não foi exaustiva"),
    } <= found_pairs(report_143)

    result_145, report_145 = evaluate_text(tmp_path, linha_145, operation="final_check")
    assert ("PROIBIDO-PT-META-PESQUISA", "este estudo") in found_pairs(report_145)
    assert result_145.returncode == 2
    assert report_145["delivery_status"] == "assessment_required"


def test_detectores_sinteticos_de_metadiscurso_e_meta_pesquisa(tmp_path: Path) -> None:
    cases = [
        ("Estas seções examinam a confiança mútua.", "PROIBIDO-PT-METADISCURSO", "Estas seções"),
        ("Examina-se adiante a transmissão direta.", "PROIBIDO-PT-METADISCURSO", "Examina-se adiante"),
        ("Veremos que a rede depende de pontos de contato.", "PROIBIDO-PT-METADISCURSO", "Veremos"),
        ("Note-se que o prazo é de dez dias.", "PROIBIDO-PT-METADISCURSO", "Note-se"),
        ("Impõe-se registrar que o prazo é curto.", "PROIBIDO-PT-METADISCURSO", "Impõe-se registrar"),
        ("Pretende-se demonstrar que a confiança é condicionada.", "PROIBIDO-PT-METADISCURSO", "Pretende-se demonstrar"),
        ("Como já se disse, a confiança é condicionada.", "PROIBIDO-PT-METADISCURSO", "Como já se disse"),
        ("Pelas razões expostas, a recusa é excepcional.", "PROIBIDO-PT-METADISCURSO", "Pelas razões expostas"),
        ("Passa-se a analisar a digitalização.", "PROIBIDO-PT-METADISCURSO", "Passa-se a analisar"),
        ("O presente texto trata da rede.", "PROIBIDO-PT-METADISCURSO", "O presente texto"),
        (
            "A pesquisa bibliográfica em bases nacionais não localizou estudos sobre o tema.",
            "PROIBIDO-PT-META-PESQUISA",
            "pesquisa bibliográfica em bases nacionais não localizou",
        ),
        (
            "O levantamento não encontrou decisões anteriores a 2010.",
            "PROIBIDO-PT-META-PESQUISA",
            "levantamento não encontrou",
        ),
        ("Reconhece-se que o tema é amplo.", "PROIBIDO-PT-META-PESQUISA", "Reconhece-se que"),
        ("O dispositivo que governou a matéria foi revogado.", "PROIBIDO-PT-JARGAO-ENGENHARIA", "governou"),
        ("O reconhecimento é governado pelo Regulamento.", "PROIBIDO-PT-JARGAO-ENGENHARIA", "governado"),
        ("O modelo redigiu a introdução.", "PROIBIDO-PT-DISCURSO-INTERNO", "O modelo redigiu"),
        ("A IA sugeriu a estrutura do argumento.", "PROIBIDO-PT-DISCURSO-INTERNO", "A IA sugeriu"),
        ("O pesquisador sustenta a tese.", "PROIBIDO-PT-DISCURSO-INTERNO", "O pesquisador"),
    ]
    for text, rule_id, excerpt in cases:
        _, report = evaluate_text(tmp_path, text)
        assert (rule_id, excerpt) in found_pairs(report), text


def test_detectores_nao_marcam_falsos_positivos_conhecidos(tmp_path: Path) -> None:
    texts = [
        "O percurso foi registrado passo a passo.",
        "O texto do Regulamento fixa o prazo.",
        "Esta parte do Regulamento trata dos formulários.",
        "O modelo europeu de cooperação dispensa a legalização.",
        "Os parâmetros propostos na seção 8 orientam a avaliação.",
    ]
    for text in texts:
        _, report = evaluate_text(tmp_path, text)
        prohibited = [
            item for item in report["findings"] if item["rule_id"].startswith("PROIBIDO-PT-")
        ]
        assert prohibited == [], text


def test_alertas_lexicais_novos_localizam_candidatos_sem_bloquear(tmp_path: Path) -> None:
    text = (
        "Outrossim, o artigo mergulha fundo no panorama da cooperação. "
        "O exame profundo mostra um resultado fascinante. "
        "O candidato demonstrou notável saber jurídico e apresentou documento verdadeiro."
    )

    result, report = evaluate_text(tmp_path, text, operation="final_check")

    assert result.returncode == 0
    assert report["delivery_status"] == "review_required"
    pairs = found_pairs(report)
    assert ("ALERTA-PT-CONECTOR-EMPOLADO", "Outrossim") in pairs
    assert ("ALERTA-PT-MOLDURA-MARKETING", "mergulha fundo") in pairs
    assert ("ALERTA-PT-SUBSTANTIVO-DECORATIVO", "panorama") in pairs
    assert ("ALERTA-PT-ENFASE-VAZIA", "profundo") in pairs
    assert ("ALERTA-PT-ENFASE-VAZIA", "fascinante") in pairs
    assert not {excerpt for _, excerpt in pairs} & {"notável", "verdadeiro"}

    _, marketing = evaluate_text(tmp_path, "No cenário atual, a rede busca alavancar a cooperação.")
    assert ("ALERTA-PT-MOLDURA-MARKETING", "No cenário atual") in found_pairs(marketing)
    assert ("ALERTA-PT-MOLDURA-MARKETING", "alavancar") in found_pairs(marketing)


def test_periodo_longo_e_candidato_de_leitura_e_ignora_citacao(tmp_path: Path) -> None:
    longo = " ".join(["palavra"] * 41) + "."
    limite = " ".join(["palavra"] * 40) + "."
    com_citacao = (
        " ".join(["palavra"] * 30)
        + ' "'
        + " ".join(["citado"] * 20)
        + '" (AUTOR, 2020, p. 10), conforme o art. 3.º do Regulamento.'
    )

    result, report = evaluate_text(tmp_path, longo, operation="final_check")
    assert result.returncode == 0
    assert report["delivery_status"] == "review_required"
    assert [item["rule_id"] for item in report["findings"]] == ["ALERTA-PT-PERIODO-LONGO"]
    assert report["findings"][0]["disposition"] == "contextual_candidate"

    _, report_limite = evaluate_text(tmp_path, limite)
    assert report_limite["findings"] == []

    _, report_citacao = evaluate_text(tmp_path, com_citacao)
    assert report_citacao["findings"] == []


def test_enumeracao_ambigua_e_cadeias_viram_candidatos(tmp_path: Path) -> None:
    _, enumeracao = evaluate_text(
        tmp_path, "A rede reúne juízes e servidores e peritos."
    )
    assert "ALERTA-PT-ENUMERACAO-AMBIGUA" in {item["rule_id"] for item in enumeracao["findings"]}

    _, lista = evaluate_text(tmp_path, "A rede reúne juízes, servidores e peritos.")
    assert lista["findings"] == []

    _, gerundio = evaluate_text(
        tmp_path,
        "O Tribunal decidiu considerando a confiança mútua e reconhecendo a autonomia do juiz.",
    )
    assert "ALERTA-PT-CADEIA" in {item["rule_id"] for item in gerundio["findings"]}

    _, relativos = evaluate_text(
        tmp_path,
        "O juiz emitiu o mandado, o qual seguiu ao Estado cujo tribunal recusou a entrega.",
    )
    assert "ALERTA-PT-CADEIA" in {item["rule_id"] for item in relativos["findings"]}

    _, legitimo = evaluate_text(
        tmp_path,
        "Segundo o qual, quando o pedido chega, o juiz responde em dez dias.",
    )
    assert "ALERTA-PT-CADEIA" not in {item["rule_id"] for item in legitimo["findings"]}


def test_cacoete_marca_repeticao_acima_da_dose(tmp_path: Path) -> None:
    text = "O próprio Tribunal decidiu. A regra própria do Regulamento incide."

    result, report = evaluate_text(tmp_path, text, operation="final_check")

    assert result.returncode == 0
    cacoete = [item for item in report["findings"] if item["rule_id"] == "ALERTA-PT-CACOETE"]
    assert [item["excerpt"] for item in cacoete] == ["própria"]
    assert cacoete[0]["disposition"] == "contextual_candidate"
