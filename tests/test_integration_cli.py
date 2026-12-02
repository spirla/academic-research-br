import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from academic_research import __main__ as central
from academic_research import audit, revision


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT_ROOT / "scripts" / "academic-research"


def run_central(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=cwd or PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def artifact(root: Path, name: str, content: str) -> dict[str, str]:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return {"path": name, "sha256": sha256(path)}


def integrated_manifest(root: Path) -> Path:
    stage_artifact = artifact(root, "artifacts/study.json", "{}\n")
    stages = [
        {"id": stage, "status": "completed", "artifact": stage_artifact}
        for stage in (
            "opening",
            "repository",
            "bibliography_collection",
            "bibliography_ranking",
            "seed_acquisition",
            "seed_corpus",
            "snowball",
            "consensus_contrast",
            "complement_acquisition",
            "corpus",
            "fichamento",
            "argument",
            "analysis",
            "writing",
            "gates_review",
            "roast",
            "decision",
            "application",
            "gates_final",
            "audit",
            "resume",
        )
    ]
    trace = []
    previous: str | None = None
    for kind in (
        "source",
        "note",
        "claim",
        "writing",
        "roast",
        "decision",
        "authorization",
        "version",
        "audit",
    ):
        trace_id = f"trace-{kind}"
        refs = [previous] if previous else []
        item = {
            "id": trace_id,
            "kind": kind,
            **artifact(
                root,
                f"trace/{kind}.json",
                json.dumps(
                    {
                        "id": trace_id,
                        "kind": kind,
                        "refs": refs,
                        "study_id": "estudo-11111111-1111-4111-8111-111111111111",
                    }
                )
                + "\n",
            ),
            "id_path": ["id"],
            **(
                {"study_id_path": ["study_id"]}
                if kind in {"source", "note", "claim", "writing"}
                else {}
            ),
            "refers_to": refs,
            "link_checks": ([{"trace_id": previous, "json_path": ["refs"]}] if previous else []),
        }
        trace.append(item)
        previous = trace_id
    ruleset = {"ruleset_id": "academic-writing-gates", "ruleset_version": "1.0.2", "sha256": "a" * 64}
    payload = {
        "schema_version": 1,
        "study_id": "estudo-11111111-1111-4111-8111-111111111111",
        "synthetic": True,
        "scope": "integrated",
        "stages": stages,
        "trace": trace,
        "gates": {"review": ruleset, "final": dict(ruleset)},
        "human_choices": [
            {
                "text": "Escolha substantiva da fixture, sem alegar manifestação real.",
                "origin": "synthetic_fixture",
            }
        ],
        "observations": {
            "models": [
                {
                    "name": "gpt-6-astra/high",
                    "status": "synthetic_fixture_not_executed",
                    "limit": "Nenhuma sessão de modelo foi invocada.",
                }
            ],
            "services": [
                {
                    "name": "Consensus",
                    "status": "unavailable_not_executed",
                    "limit": "Sem conector observado na fixture.",
                }
            ],
        },
        "pending": ["Conferência científica humana."],
        "limitations": ["Hashes não certificam apoio semântico."],
    }
    path = root / "manifest.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def test_wrapper_relocavel_expoe_comandos_centrais_e_pontuais(tmp_path: Path) -> None:
    help_result = run_central("--help", cwd=tmp_path)
    assert help_result.returncode == 0, help_result.stderr
    for command in (
        "open",
        "source-add",
        "federation",
        "snowball",
        "corpus",
        "analysis-plan-record",
        "roast-prepare",
        "revision-apply",
        "audit-prepare",
        "project-report",
    ):
        assert command in help_result.stdout

    opened = run_central(
        "open",
        "--workspace",
        str(tmp_path / "workspace"),
        "--idea",
        "CASO SINTÉTICO: testar o parser integrado.",
        "--mode",
        "gerenciada",
        cwd=tmp_path,
    )
    assert opened.returncode == 0, opened.stderr
    assert json.loads(opened.stdout)["study_id"].startswith("estudo-")


def test_central_preserva_codigo_do_gate(tmp_path: Path) -> None:
    source = tmp_path / "gate-input.json"
    source.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "operation": "draft",
                "language": "pt-BR",
                "text": "Este ponto é crucial para o argumento.",
                "previous_text": None,
                "protected_spans": [],
                "contextual_assessments": [],
            }
        ),
        encoding="utf-8",
    )
    result = run_central("evaluate", "--input", str(source))
    assert result.returncode == 2
    assert json.loads(result.stdout)["delivery_status"] == "blocked"


def test_central_preserva_codigo_e_json_de_falha_de_aplicacao(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    details = {
        "status": "partial",
        "remaining": ["change-2"],
        "message": "Aplicação parcial sintética.",
    }

    def fail(_: argparse.Namespace) -> None:
        raise revision.ApplicationFailed(details)

    class FakeParser:
        def parse_args(self, _: list[str] | None = None) -> argparse.Namespace:
            return argparse.Namespace(handler=fail)

    monkeypatch.setattr(central, "parser", lambda: FakeParser())
    assert central.main([]) == 4
    assert json.loads(capsys.readouterr().err) == details


def test_relatorio_integrado_confere_ordem_hashes_trilha_e_gates(tmp_path: Path) -> None:
    manifest = integrated_manifest(tmp_path)
    report = tmp_path / "report.md"
    result = run_central(
        "project-report", "--manifest", str(manifest), "--output", str(report)
    )
    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)
    assert output["valid"] is True
    assert output["stage_count"] == 21
    assert output["trace_count"] == 9
    assert list(tmp_path.glob(f".{report.name}.*")) == []
    rendered = report.read_text(encoding="utf-8")
    assert "sintético e controlado" in rendered
    assert "synthetic_fixture_not_executed" in rendered
    assert "unavailable_not_executed" in rendered

    existing = run_central(
        "project-report", "--manifest", str(manifest), "--output", str(report)
    )
    assert existing.returncode == 2
    assert "já existe" in existing.stderr

    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["gates"]["final"]["sha256"] = "b" * 64
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    rejected = run_central(
        "project-report", "--manifest", str(manifest), "--output", str(report)
    )
    assert rejected.returncode == 2
    assert "mesmo ruleset e hash" in rejected.stderr


def test_relatorio_pontual_aceita_estudo_observado_e_etapa_inaplicavel(
    tmp_path: Path,
) -> None:
    source = artifact(
        tmp_path,
        "source.json",
        '{"source_id":"fonte-observada","study_id":"estudo-11111111-1111-4111-8111-111111111111"}\n',
    )
    payload = {
        "schema_version": 1,
        "scope": "point",
        "study_id": "estudo-11111111-1111-4111-8111-111111111111",
        "synthetic": False,
        "stages": [
            {"id": "fichamento", "status": "completed", "artifact": source},
            {"id": "analysis", "status": "waived", "reason": "Estudo teórico; dados não são pertinentes."},
        ],
        "trace": [
            {
                "id": "fonte-observada",
                "kind": "source",
                **source,
                "id_path": ["source_id"],
                "study_id_path": ["study_id"],
                "refers_to": [],
                "link_checks": [],
            }
        ],
        "human_choices": [],
        "observations": {"models": [], "services": []},
        "pending": [],
        "limitations": [],
    }
    manifest = tmp_path / "point.json"
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    result = run_central(
        "project-report",
        "--manifest",
        str(manifest),
        "--output",
        str(tmp_path / "point.md"),
    )
    assert result.returncode == 0, result.stderr


def test_relatorio_rejeita_registro_especializado_de_outro_estudo(
    tmp_path: Path,
) -> None:
    source_path = tmp_path / "source.json"
    source_path.write_text(
        '{"source_id":"fonte-observada","study_id":"estudo-22222222-2222-4222-8222-222222222222"}\n',
        encoding="utf-8",
    )
    source = {"path": "source.json", "sha256": sha256(source_path)}
    payload = {
        "schema_version": 1,
        "scope": "point",
        "study_id": "estudo-11111111-1111-4111-8111-111111111111",
        "synthetic": False,
        "stages": [{"id": "fichamento", "status": "completed", "artifact": source}],
        "trace": [
            {
                "id": "fonte-observada",
                "kind": "source",
                **source,
                "id_path": ["source_id"],
                "study_id_path": ["study_id"],
                "refers_to": [],
                "link_checks": [],
            }
        ],
        "human_choices": [],
        "observations": {"models": [], "services": []},
        "pending": [],
        "limitations": [],
    }
    manifest = tmp_path / "point.json"
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    result = run_central(
        "project-report",
        "--manifest",
        str(manifest),
        "--output",
        str(tmp_path / "point.md"),
    )
    assert result.returncode == 2
    assert "pertence a outro estudo" in result.stderr


def test_auditoria_inclui_escrita_e_analise_registradas_na_declaracao(
    tmp_path: Path,
) -> None:
    analysis_path = tmp_path / "analysis.json"
    analysis_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "result_id": "resultado-local",
                "execution": {"status": "executed"},
            }
        ),
        encoding="utf-8",
    )
    writing_path = tmp_path / "writing.json"
    writing_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "writing_id": "escrita-local",
                "ai_assistance": {
                    "mode": "synthetic_fixture",
                    "model": None,
                },
            }
        ),
        encoding="utf-8",
    )
    operations = audit.registered_operations(
        {},
        [],
        [
            {"role": "analysis", "path": str(analysis_path)},
            {"role": "writing", "path": str(writing_path)},
        ],
    )
    assert operations == [
        {
            "operation_id": "analysis-resultado-local",
            "kind": "academic_analysis",
            "origin": "recorded_analysis_result",
            "synthetic": None,
            "model": None,
            "mode": "executed",
        },
        {
            "operation_id": "writing-escrita-local",
            "kind": "academic_writing",
            "origin": "recorded_writing_unit",
            "synthetic": True,
            "model": None,
            "mode": "synthetic_fixture",
        },
    ]
