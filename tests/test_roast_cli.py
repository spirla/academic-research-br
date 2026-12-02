import argparse
import hashlib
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


def run_roast(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "academic_research.roast", *args],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def lenses(*additional: dict[str, str]) -> list[dict[str, str]]:
    return [
        {
            "id": lens_id,
            "status": "applied",
            "justification": "Lente examinada na fixture sintética sem presumir resultado.",
        }
        for lens_id in CORE_LENSES
    ] + list(additional)


def synthetic_report(
    packet: dict[str, Any],
    *,
    design: str,
    best_defense: str,
    report_lenses: list[dict[str, str]],
    findings: list[dict[str, Any]],
    outcome: str,
) -> dict[str, Any]:
    return {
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
        "design": design,
        "best_defense": {
            "text": best_defense,
            "artifact_refs": ["manuscript"],
        },
        "lenses": report_lenses,
        "findings": findings,
        "outcome": outcome,
        "limitations": [
            "Fixture sintética: não constitui avaliação científica nem execução de modelo."
        ],
    }


def test_roast_teorico_reconstroi_defesa_e_retira_objecao_refutada(
    tmp_path: Path,
) -> None:
    manuscript = tmp_path / "ensaio-teorico-sintetico.md"
    manuscript.write_text(
        "# Ensaio sintético\n\n"
        "§1 A tese limitada é que revisão humana continua necessária.\n\n"
        "§2 A tese não afirma que toda intervenção de IA diminui a qualidade; "
        "ela trata apenas da responsabilidade pela conferência final.\n",
        encoding="utf-8",
    )
    context = tmp_path / "contexto-sintetico.txt"
    context.write_text(
        "Material sintético autorizado: o escopo limita a conclusão à conferência final.\n",
        encoding="utf-8",
    )
    originals = {path: path.read_bytes() for path in (manuscript, context)}
    packet_file = tmp_path / "pacote-teorico.json"

    prepared = run_roast(
        "prepare",
        "--manuscript",
        str(manuscript),
        "--manuscript-version",
        "v1-sintetica",
        "--material",
        f"context={context}",
        "--packet-file",
        str(packet_file),
    )

    assert prepared.returncode == 0, prepared.stderr
    packet = json.loads(packet_file.read_text(encoding="utf-8"))
    assert json.loads(prepared.stdout) == packet
    assert packet["manuscript"] == {
        "artifact_id": "manuscript",
        "path": str(manuscript.resolve()),
        "version": "v1-sintetica",
        "sha256": sha256(manuscript),
        "bytes": len(originals[manuscript]),
    }
    assert packet["materials"][0]["artifact_id"] == "context"
    assert packet["materials"][0]["sha256"] == sha256(context)
    assert packet["review_policy"] == {
        "model": "modelo-do-host",
        "effort": "high",
        "independent_context": True,
        "access": "read_only",
        "source": {"kind": "plugin_default"},
    }

    report_file = tmp_path / "parecer-teorico-sintetico.json"
    report = synthetic_report(
        packet,
        design="theoretical",
        best_defense=(
            "A melhor defesa limita a contribuição à responsabilidade pela conferência "
            "final e rejeita uma generalização sobre toda intervenção de IA."
        ),
        report_lenses=lenses(
            {
                "id": "data_results_traceability",
                "status": "excluded",
                "justification": "O caso teórico não apresenta dados nem resultados empíricos.",
            }
        ),
        findings=[
            {
                "finding_id": "objecao-generalizacao",
                "classification": "open_concern",
                "location": {
                    "artifact_id": "manuscript",
                    "locator": "§1",
                    "excerpt": "A tese limitada é que revisão humana continua necessária.",
                },
                "basis": {
                    "text": "Isolado, o primeiro parágrafo poderia parecer universal.",
                    "artifact_refs": ["manuscript"],
                },
                "consequence": "Uma leitura universal exigiria apoio que o ensaio não oferece.",
                "best_response": {
                    "text": "O §2 restringe expressamente a tese à conferência final.",
                    "artifact_refs": ["manuscript", "context"],
                },
                "status": "withdrawn",
                "final_classification": None,
            }
        ],
        outcome="no_relevant_failure",
    )
    report_file.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
    destination = tmp_path / "pareceres"

    recorded = run_roast(
        "record",
        "--packet-file",
        str(packet_file),
        "--report-file",
        str(report_file),
        "--destination",
        str(destination),
    )

    assert recorded.returncode == 0, recorded.stderr
    output = json.loads(recorded.stdout)
    stored = json.loads(Path(output["record_path"]).read_text(encoding="utf-8"))
    markdown = Path(output["report_path"]).read_text(encoding="utf-8")
    assert stored["report"] == report
    assert stored["states"] == {
        "report": "recorded",
        "application": "not_authorized",
        "submission": "not_authorized",
    }
    assert stored["report"]["findings"][0]["status"] == "withdrawn"
    assert stored["report"]["outcome"] == "no_relevant_failure"
    assert markdown.index("## Melhor defesa") < markdown.index("## Achados")
    assert "Nenhuma falha relevante demonstrada" in markdown
    assert all(path.read_bytes() == content for path, content in originals.items())


def test_roast_empirico_registra_preocupacao_sem_promove_la_a_falha(
    tmp_path: Path,
) -> None:
    manuscript = tmp_path / "relato-empirico-sintetico.md"
    manuscript.write_text(
        "# Relato empírico sintético\n\n"
        "§1 Foram observadas quatro revisões em duas condições.\n\n"
        "§2 A tabela registra duas correções e dois erros preservados.\n\n"
        "§3 O resultado sugere variação entre casos; não estima efeito causal.\n",
        encoding="utf-8",
    )
    data = tmp_path / "dados-sinteticos.csv"
    data.write_text(
        "caso,condicao,resultado\n1,A,corrigiu\n2,A,preservou\n3,B,corrigiu\n4,B,preservou\n",
        encoding="utf-8",
    )
    originals = {path: path.read_bytes() for path in (manuscript, data)}
    packet_file = tmp_path / "pacote-empirico.json"
    prepared = run_roast(
        "prepare",
        "--manuscript",
        str(manuscript),
        "--manuscript-version",
        "resultado-v2-sintetico",
        "--material",
        f"data={data}",
        "--packet-file",
        str(packet_file),
    )
    assert prepared.returncode == 0, prepared.stderr
    packet = json.loads(prepared.stdout)
    report_file = tmp_path / "parecer-empirico-sintetico.json"
    report = synthetic_report(
        packet,
        design="empirical",
        best_defense=(
            "O relato descreve observações pequenas e mantém a conclusão no nível de "
            "variação entre casos, sem reivindicar causalidade."
        ),
        report_lenses=lenses(
            {
                "id": "data_results_traceability",
                "status": "applied",
                "justification": "O manuscrito faz afirmações ligadas à tabela sintética.",
            }
        ),
        findings=[
            {
                "finding_id": "preocupacao-selecao",
                "classification": "open_concern",
                "location": {
                    "artifact_id": "manuscript",
                    "locator": "§1",
                    "excerpt": "Foram observadas quatro revisões em duas condições.",
                },
                "basis": {
                    "text": "Os materiais não explicam como os quatro casos foram escolhidos.",
                    "artifact_refs": ["manuscript", "data"],
                },
                "consequence": "A extensão das observações a outros casos permanece incerta.",
                "best_response": {
                    "text": "A conclusão já evita generalização e inferência causal.",
                    "artifact_refs": ["manuscript"],
                },
                "status": "sustained",
                "final_classification": None,
            },
            {
                "finding_id": "objecao-causalidade",
                "classification": "interpretive_disagreement",
                "location": {
                    "artifact_id": "manuscript",
                    "locator": "§3",
                    "excerpt": "não estima efeito causal",
                },
                "basis": {
                    "text": "A objeção supõe que o texto declare efeito causal.",
                    "artifact_refs": ["manuscript"],
                },
                "consequence": "Se sobrevivesse, a conclusão excederia o desenho descrito.",
                "best_response": {
                    "text": "O §3 nega expressamente uma estimativa causal.",
                    "artifact_refs": ["manuscript"],
                },
                "status": "withdrawn",
                "final_classification": None,
            },
        ],
        outcome="issues_for_researcher",
    )
    report_file.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")

    recorded = run_roast(
        "record",
        "--packet-file",
        str(packet_file),
        "--report-file",
        str(report_file),
        "--destination",
        str(tmp_path / "pareceres-empiricos"),
    )

    assert recorded.returncode == 0, recorded.stderr
    stored = json.loads(Path(json.loads(recorded.stdout)["record_path"]).read_text())
    concern, withdrawn = stored["report"]["findings"]
    assert concern["classification"] == "open_concern"
    assert concern["status"] == "sustained"
    assert withdrawn["classification"] == "interpretive_disagreement"
    assert withdrawn["status"] == "withdrawn"
    assert stored["artifacts"]["data"]["sha256"] == sha256(data)
    assert all(path.read_bytes() == content for path, content in originals.items())


def test_reclassificacao_controla_resultado_e_aparece_no_markdown(tmp_path: Path) -> None:
    manuscript = tmp_path / "manuscrito-reclassificacao-sintetico.md"
    manuscript.write_text(
        "# Caso sintético\n\n§1 A conclusão permanece limitada ao material examinado.\n",
        encoding="utf-8",
    )
    packet_file = tmp_path / "pacote-reclassificacao.json"
    prepared = run_roast(
        "prepare",
        "--manuscript",
        str(manuscript),
        "--manuscript-version",
        "v1-reclassificacao-sintetica",
        "--packet-file",
        str(packet_file),
    )
    assert prepared.returncode == 0, prepared.stderr
    packet = json.loads(prepared.stdout)

    def finding(original: str, final: str) -> dict[str, Any]:
        return {
            "finding_id": "achado-reclassificado",
            "classification": original,
            "location": {
                "artifact_id": "manuscript",
                "locator": "§1",
                "excerpt": "A conclusão permanece limitada ao material examinado.",
            },
            "basis": {
                "text": "O alcance da conclusão é o objeto da classificação sintética.",
                "artifact_refs": ["manuscript"],
            },
            "consequence": "A categoria efetiva muda o resultado geral permitido.",
            "best_response": {
                "text": "A limitação expressa deve ser considerada antes da categoria final.",
                "artifact_refs": ["manuscript"],
            },
            "status": "reclassified",
            "final_classification": final,
        }

    conflicting_report = synthetic_report(
        packet,
        design="theoretical",
        best_defense="A conclusão é expressamente limitada ao material examinado.",
        report_lenses=lenses(),
        findings=[finding("open_concern", "demonstrated_failure")],
        outcome="no_relevant_failure",
    )
    conflicting_file = tmp_path / "parecer-conflitante.json"
    conflicting_file.write_text(
        json.dumps(conflicting_report, ensure_ascii=False), encoding="utf-8"
    )
    conflicting_destination = tmp_path / "saida-conflitante"

    rejected = run_roast(
        "record",
        "--packet-file",
        str(packet_file),
        "--report-file",
        str(conflicting_file),
        "--destination",
        str(conflicting_destination),
    )

    assert rejected.returncode == 2
    assert "contradiz falha demonstrada" in rejected.stderr
    assert not conflicting_destination.exists()

    issues_report = {
        **conflicting_report,
        "outcome": "issues_for_researcher",
    }
    issues_file = tmp_path / "parecer-com-falha.json"
    issues_file.write_text(json.dumps(issues_report, ensure_ascii=False), encoding="utf-8")
    recorded_issues = run_roast(
        "record",
        "--packet-file",
        str(packet_file),
        "--report-file",
        str(issues_file),
        "--destination",
        str(tmp_path / "saida-com-falha"),
    )
    assert recorded_issues.returncode == 0, recorded_issues.stderr
    issues_markdown = Path(
        json.loads(recorded_issues.stdout)["report_path"]
    ).read_text(encoding="utf-8")
    assert "Classificação original: `open_concern`" in issues_markdown
    assert "Classificação efetiva: `demonstrated_failure`" in issues_markdown

    concern_report = synthetic_report(
        packet,
        design="theoretical",
        best_defense="A conclusão é expressamente limitada ao material examinado.",
        report_lenses=lenses(),
        findings=[finding("demonstrated_failure", "open_concern")],
        outcome="no_relevant_failure",
    )
    concern_file = tmp_path / "parecer-sem-falha-demonstrada.json"
    concern_file.write_text(
        json.dumps(concern_report, ensure_ascii=False), encoding="utf-8"
    )
    recorded_concern = run_roast(
        "record",
        "--packet-file",
        str(packet_file),
        "--report-file",
        str(concern_file),
        "--destination",
        str(tmp_path / "saida-preocupacao"),
    )
    assert recorded_concern.returncode == 0, recorded_concern.stderr
    concern_markdown = Path(
        json.loads(recorded_concern.stdout)["report_path"]
    ).read_text(encoding="utf-8")
    assert "Classificação original: `demonstrated_failure`" in concern_markdown
    assert "Classificação efetiva: `open_concern`" in concern_markdown
    assert "Nenhuma falha relevante demonstrada" in concern_markdown


def test_add_commands_expoe_integracao_sem_alterar_parser_central() -> None:
    from academic_research.roast import add_commands

    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)
    add_commands(subparsers)

    prepared = parser.parse_args(
        [
            "roast-prepare",
            "--manuscript",
            "/tmp/manuscrito-sintetico.md",
            "--manuscript-version",
            "v1",
            "--packet-file",
            "/tmp/pacote-sintetico.json",
        ]
    )
    recorded = parser.parse_args(
        [
            "roast-record",
            "--packet-file",
            "/tmp/pacote-sintetico.json",
            "--report-file",
            "/tmp/parecer-sintetico.json",
            "--destination",
            "/tmp/saida-sintetica",
        ]
    )

    assert prepared.command == "roast-prepare"
    assert recorded.command == "roast-record"
    assert callable(prepared.handler)
    assert callable(recorded.handler)


def test_roast_avulso_fixa_politica_da_sessao_sem_criar_estudo(tmp_path):
    from academic_research.roast import validate_review_policy
    manuscript = tmp_path / "texto.md"
    manuscript.write_text("Texto sintético de teste.")
    packet = tmp_path / "packet.json"
    result = run_roast("prepare", "--manuscript", str(manuscript), "--manuscript-version", "v1", "--packet-file", str(packet), "--reviewer-model", "gpt-6.1-sol", "--reviewer-effort", "medium", "--policy-text", "Teste sintético de política explícita Sol medium.")
    assert result.returncode == 0, result.stderr
    policy = json.loads(packet.read_text())["review_policy"]
    assert policy["model"] == "gpt-6.1-sol" and policy["effort"] == "medium"
    assert validate_review_policy(policy) == policy
    assert not (tmp_path / "estudos").exists()
    policy["model"] = "gpt-6-astra"
    try:
        validate_review_policy(policy)
    except ValueError:
        pass
    else:
        raise AssertionError("Configuração divergente da manifestação foi aceita")
    missing = tmp_path / "missing.json"
    result = run_roast("prepare", "--manuscript", str(manuscript), "--manuscript-version", "v1", "--packet-file", str(missing), "--reviewer-model", "gpt-6.1-sol")
    assert result.returncode != 0 and not missing.exists()
