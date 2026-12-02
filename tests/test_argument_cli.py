import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from academic_research import argument


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_STUDIES = PROJECT_ROOT / "tests" / "fixtures" / "estudos"


def run_argument(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "academic_research.argument", *args],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def run_argument_with_file_limit(
    limit: int, *args: str
) -> subprocess.CompletedProcess[str]:
    launcher = (
        "import os,resource,signal,sys;"
        "resource.setrlimit(resource.RLIMIT_FSIZE,(int(sys.argv[1]),int(sys.argv[1])));"
        "signal.signal(signal.SIGXFSZ,signal.SIG_IGN);"
        "os.execv(sys.executable,[sys.executable,'-m','academic_research.argument',*sys.argv[2:]])"
    )
    return subprocess.run(
        [sys.executable, "-c", launcher, str(limit), *args],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def copied_study(workspace: Path) -> tuple[str, Path]:
    source = next(SOURCE_STUDIES.glob("estudo-*"))
    destination = workspace / "estudos" / source.name
    destination.parent.mkdir(parents=True)
    shutil.copytree(source, destination)
    return source.name, destination


def notes_by_support(study: Path) -> dict[str, dict[str, Any]]:
    notes: dict[str, dict[str, Any]] = {}
    for path in (study / "fichamentos").glob("*.json"):
        note = json.loads(path.read_text(encoding="utf-8"))
        notes[note["support"]] = note
    return notes


def evidence_reference(note: dict[str, Any]) -> dict[str, str]:
    return {
        "note_id": note["note_id"],
        "source_id": note["source_id"],
        "source_sha256": note["source_sha256"],
        "support": note["support"],
    }


def attributed(
    text: str,
    attribution: str = "model_proposal",
    source_event_ids: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "text": text,
        "attribution": attribution,
        "source_event_ids": source_event_ids or [],
    }


def initial_payload(study: Path) -> dict[str, Any]:
    record = json.loads((study / "registro.json").read_text(encoding="utf-8"))
    partial = notes_by_support(study)["partial"]
    reference = evidence_reference(partial)
    return {
        "study_version": record["version"],
        "supersedes": None,
        "change": {
            "kinds": [],
            "reason": None,
            "source_event_ids": [],
            "reopen_record_ids": [],
        },
        "question": attributed(
            record["idea"], "researcher_observed", [record["events"][0]["id"]]
        ),
        "design": attributed(
            "Ensaio teórico sintético que confronta a proposição com os fichamentos disponíveis."
        ),
        "researcher_decisions": [],
        "intended_contribution": attributed(
            "Propor, para exame, que IA melhora toda revisão acadêmica."
        ),
        "claims": [
            {
                "claim_id": "afirmacao-universal",
                "claim_type": "interpretation",
                "statement": attributed(
                    "A proposição universal excede o apoio localizado no fichamento parcial.",
                    "model_derived",
                ),
                "evidence": [reference],
            }
        ],
        "literature_comparison": {
            "examined_note_ids": [partial["note_id"]],
            "positions_and_methods": "O texto sintético relata melhora em parte das revisões e não descreve método suficiente para causalidade.",
            "counterpoints_and_limits": "O apoio é parcial; generalização e causalidade permanecem sem sustentação.",
            "originality_status": "not_certified",
        },
        "objections": [
            {
                "objection_id": "alternativa-contextual",
                "best_alternative": "A melhora percebida pode depender do contexto e não da ferramenta.",
                "evidence": [reference],
                "effect_on_scope": "Exige reduzir população e dimensão de qualidade antes da conclusão.",
                "could_change_conclusion": "Evidência comparativa ou medidas de qualidade poderiam alterar a conclusão.",
            }
        ],
        "sections": [
            {
                "section_id": "problema-e-limite",
                "function": "Apresentar a proposição e delimitar o que foi efetivamente examinado.",
                "main_claim_id": "afirmacao-universal",
                "supporting_claim_ids": [],
                "development": "Contrastar o alcance universal com o apoio parcial localizado.",
                "transition_to": None,
            }
        ],
        "intended_conclusion": attributed(
            "A formulação universal não é defensável com o material examinado.",
            "model_derived",
        ),
        "format": {
            "kind": "theoretical_essay",
            "rationale": "A tarefa organiza um confronto conceitual; não pressupõe relato empírico em IMRAD.",
        },
    }


def write_payload(path: Path, payload: dict[str, Any]) -> Path:
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def revised_payload(study: Path, previous_id: str) -> dict[str, Any]:
    payload = initial_payload(study)
    notes = notes_by_support(study)
    partial = notes["partial"]
    contrary = notes["contrary"]
    contextual = notes["contextual"]
    payload["supersedes"] = previous_id
    payload["change"] = {
        "kinds": ["evidence", "interpretation"],
        "reason": (
            "O apoio parcial e o contraponto alteram o alcance da contribuição proposta."
        ),
        "source_event_ids": [],
        "reopen_record_ids": [previous_id],
    }
    payload["intended_contribution"] = attributed(
        "Propor que, no contexto delimitado, a revisão assistida pode melhorar clareza percebida sem demonstrar melhora universal ou causal."
    )
    payload["claims"] = [
        {
            "claim_id": "apoio-parcial",
            "claim_type": "interpretation",
            "statement": attributed(
                "O material permite discutir melhora observada apenas em parte das revisões.",
                "model_derived",
            ),
            "evidence": [evidence_reference(partial)],
        },
        {
            "claim_id": "contraponto-precisao",
            "claim_type": "source_position",
            "statement": attributed(
                "O contraponto preserva casos em que o erro original permaneceu.",
                "model_derived",
            ),
            "evidence": [evidence_reference(contrary)],
        },
        {
            "claim_id": "interface-contextual",
            "claim_type": "source_position",
            "statement": attributed(
                "O resumo sobre preferências de interface é apenas contextual e não demonstra melhora da revisão acadêmica.",
                "model_derived",
            ),
            "evidence": [evidence_reference(contextual)],
        },
    ]
    payload["literature_comparison"] = {
        "examined_note_ids": [
            partial["note_id"],
            contrary["note_id"],
            contextual["note_id"],
        ],
        "positions_and_methods": (
            "Uma fonte relata melhora parcial sem base causal; outra contraria a universalidade na dimensão de precisão. Nenhuma descreve método suficiente para generalização."
        ),
        "counterpoints_and_limits": (
            "Clareza percebida e precisão não são equivalentes, e o contexto sintético não sustenta efeito universal da ferramenta."
        ),
        "originality_status": "not_certified",
    }
    payload["objections"] = [
        {
            "objection_id": "dimensoes-divergentes",
            "best_alternative": (
                "A revisão pode favorecer uma dimensão percebida e preservar erros em outra."
            ),
            "evidence": [evidence_reference(partial), evidence_reference(contrary)],
            "effect_on_scope": (
                "A contribuição passa de melhora universal para possibilidade contextual e dimensional."
            ),
            "could_change_conclusion": (
                "Comparação controlada com medidas separadas de clareza e precisão poderia modificar a conclusão."
            ),
        }
    ]
    payload["sections"] = [
        {
            "section_id": "apoio-e-limites",
            "function": "Delimitar o apoio parcial e os limites do material examinado.",
            "main_claim_id": "apoio-parcial",
            "supporting_claim_ids": ["interface-contextual"],
            "development": "Comparar a melhora observada com a ausência de base causal.",
            "transition_to": "contraponto-e-alcance",
        },
        {
            "section_id": "contraponto-e-alcance",
            "function": "Examinar a melhor alternativa e ajustar a contribuição.",
            "main_claim_id": "contraponto-precisao",
            "supporting_claim_ids": ["apoio-parcial"],
            "development": "Distinguir dimensões de qualidade e justificar o alcance contextual.",
            "transition_to": None,
        },
    ]
    payload["intended_conclusion"] = attributed(
        "Os casos sintéticos justificam apenas uma hipótese contextual sobre certas dimensões da revisão; não demonstram melhora universal, causalidade ou originalidade.",
        "model_derived",
    )
    return payload


def test_registra_roteiro_argumentativo_ligado_ao_fichamento_real(
    tmp_path: Path,
) -> None:
    study_id, study = copied_study(tmp_path)
    payload = initial_payload(study)
    payload_path = write_payload(tmp_path / "argumento-inicial.json", payload)

    result = run_argument(
        "argument-record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--argument-file",
        str(payload_path),
    )

    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)
    assert output["created"] is True
    assert output["registry_version"] == 1
    assert output["reopened"] == []
    argument = output["argument"]
    assert argument["study_id"] == study_id
    assert argument["argument_version"] == 1
    assert argument["format"]["kind"] == "theoretical_essay"
    assert argument["claims"][0]["claim_type"] == "interpretation"
    assert argument["claims"][0]["evidence"][0]["support"] == "partial"
    assert argument["question"]["attribution"] == "researcher_observed"
    assert argument["intended_contribution"]["attribution"] == "model_proposal"
    assert argument["researcher_decisions"] == []
    assert argument["literature_comparison"]["originality_status"] == "not_certified"
    assert "não certifica" in argument["notice"].lower()

    argument_path = study / "argumentos" / f"{argument['argument_id']}.json"
    assert json.loads(argument_path.read_text(encoding="utf-8")) == argument
    registry = json.loads(
        (study / "argumentos" / "registro.json").read_text(encoding="utf-8")
    )
    assert registry["current_argument_id"] == argument["argument_id"]
    assert registry["events"][0]["kind"] == "argument_recorded"
    assert json.loads(
        (study / "argumentos" / "versoes" / "000001.json").read_text(
            encoding="utf-8"
        )
    ) == registry


def test_revisao_com_contraponto_reabre_e_preserva_versao_anterior(
    tmp_path: Path,
) -> None:
    study_id, study = copied_study(tmp_path)
    first_payload = write_payload(
        tmp_path / "argumento-inicial.json", initial_payload(study)
    )
    first = run_argument(
        "argument-record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--argument-file",
        str(first_payload),
    )
    assert first.returncode == 0, first.stderr
    first_argument = json.loads(first.stdout)["argument"]
    first_path = study / "argumentos" / f"{first_argument['argument_id']}.json"
    first_bytes = first_path.read_bytes()

    revision = write_payload(
        tmp_path / "argumento-revisado.json",
        revised_payload(study, first_argument["argument_id"]),
    )
    result = run_argument(
        "argument-record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--argument-file",
        str(revision),
    )

    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)
    assert output["registry_version"] == 2
    assert output["reopened"] == [first_argument["argument_id"]]
    revised = output["argument"]
    assert revised["argument_version"] == 2
    assert revised["supersedes"] == first_argument["argument_id"]
    assert revised["change"]["kinds"] == ["evidence", "interpretation"]
    assert {item["support"] for item in revised["evidence_identity"]} == {
        "partial",
        "contrary",
        "contextual",
    }
    assert first_path.read_bytes() == first_bytes

    registry = json.loads(
        (study / "argumentos" / "registro.json").read_text(encoding="utf-8")
    )
    assert registry["version"] == 2
    assert registry["history"][0]["status"] == "superseded"
    assert registry["history"][1]["status"] == "active"
    assert [event["kind"] for event in registry["events"]] == [
        "argument_recorded",
        "dependent_reopened",
        "argument_recorded",
    ]
    assert registry["events"][1]["record_ids"] == [first_argument["argument_id"]]
    snapshot_one = json.loads(
        (study / "argumentos" / "versoes" / "000001.json").read_text(
            encoding="utf-8"
        )
    )
    assert snapshot_one["current_argument_id"] == first_argument["argument_id"]
    assert json.loads(
        (study / "argumentos" / "versoes" / "000002.json").read_text(
            encoding="utf-8"
        )
    ) == registry


def test_colisao_de_snapshot_preserva_todos_os_artefatos_preexistentes(
    tmp_path: Path,
) -> None:
    study_id, study = copied_study(tmp_path)
    first_payload = write_payload(
        tmp_path / "argumento-inicial.json", initial_payload(study)
    )
    first = run_argument(
        "argument-record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--argument-file",
        str(first_payload),
    )
    assert first.returncode == 0, first.stderr
    first_argument = json.loads(first.stdout)["argument"]

    argument_root = study / "argumentos"
    sentinel_path = argument_root / "versoes" / "000002.json"
    sentinel_path.write_bytes(b"snapshot preexistente\n")
    preexisting = {
        path.relative_to(argument_root): path.read_bytes()
        for path in argument_root.rglob("*")
        if path.is_file()
    }
    revision = write_payload(
        tmp_path / "argumento-revisado.json",
        revised_payload(study, first_argument["argument_id"]),
    )

    result = run_argument(
        "argument-record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--argument-file",
        str(revision),
    )

    assert result.returncode == 2
    assert "000002.json" in result.stderr
    after_failure = {
        path.relative_to(argument_root): path.read_bytes()
        for path in argument_root.rglob("*")
        if path.is_file()
    }
    assert after_failure == preexisting


def test_falha_por_limite_remove_json_parcial_e_permite_nova_tentativa(
    tmp_path: Path,
) -> None:
    study_id, study = copied_study(tmp_path)
    payload_path = write_payload(
        tmp_path / "argumento-limitado.json", initial_payload(study)
    )
    args = (
        "argument-record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--argument-file",
        str(payload_path),
    )

    limited = run_argument_with_file_limit(256, *args)

    assert limited.returncode == 2
    argument_root = study / "argumentos"
    assert not argument_root.exists() or not any(
        path.is_file() for path in argument_root.rglob("*")
    )

    retried = run_argument(*args)
    assert retried.returncode == 0, retried.stderr
    output = json.loads(retried.stdout)
    assert output["registry_version"] == 1
    assert len(list(argument_root.glob("argumento-*.json"))) == 1


def test_rejeita_identidade_de_evidencia_divergente_sem_criar_registro(
    tmp_path: Path,
) -> None:
    study_id, study = copied_study(tmp_path)
    payload = initial_payload(study)
    payload["claims"][0]["evidence"][0]["source_sha256"] = "0" * 64
    argument_file = write_payload(tmp_path / "evidencia-divergente.json", payload)

    result = run_argument(
        "argument-record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--argument-file",
        str(argument_file),
    )

    assert result.returncode == 2
    assert "não corresponde ao fichamento" in result.stderr
    assert not (study / "argumentos").exists()


def test_rejeita_proposta_registrada_como_decisao_do_pesquisador(
    tmp_path: Path,
) -> None:
    study_id, study = copied_study(tmp_path)
    payload = initial_payload(study)
    payload["researcher_decisions"] = [
        attributed("Adotar a interpretação proposta.", "model_proposal")
    ]
    argument_file = write_payload(tmp_path / "decisao-inventada.json", payload)

    result = run_argument(
        "argument-record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--argument-file",
        str(argument_file),
    )

    assert result.returncode == 2
    assert "decisão do pesquisador exige atribuição" in result.stderr.lower()
    assert not (study / "argumentos").exists()


def test_expoe_main_e_add_commands_sem_integracao_no_parser_central() -> None:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)

    argument.add_commands(subparsers)
    parsed = parser.parse_args(
        [
            "argument-record",
            "--workspace",
            "/tmp/workspace-sintetico",
            "--study",
            "estudo-11111111-1111-4111-8111-111111111111",
            "--argument-file",
            "/tmp/argumento-sintetico.json",
        ]
    )

    assert callable(argument.main)
    assert parsed.handler is argument.command_argument_record
