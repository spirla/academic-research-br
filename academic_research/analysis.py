"""Coordenação e rastreabilidade de análises acadêmicas delimitadas."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any

from academic_research.__main__ import load_record, now


ANALYSIS_SCHEMA_VERSION = 1
ANALYSIS_TYPES = {"quantitative", "qualitative", "mixed"}
PHASES = {"exploratory", "confirmatory"}
CHANGE_BASES = {"data_quality", "methodological", "feasibility", "new_evidence", "researcher_decision"}
SPECIALISTS = {
    "analyze-data-quality",
    "jupyter-notebooks",
    "visualize-data",
    "validate-data",
}
SPECIALIST_DECISIONS = {"use", "not_needed", "unavailable"}
SPECIALIST_AVAILABILITY = {
    "verified_local_skill",
    "missing_runtime_dependencies",
    "not_checked",
}
ARTIFACT_ROLES = {"code", "result_table", "figure", "environment", "notebook", "passages"}
QUALITY_SEVERITIES = {"low", "medium", "high", "critical"}
RESULT_FIELDS = {
    "schema_version",
    "plan_id",
    "analysis_type",
    "input_artifact_ids",
    "execution",
    "artifacts",
    "transformations",
    "quality_findings",
    "results",
    "interpretations",
    "limitations",
    "uncertainty",
    "claim_support",
    "specialist_records",
}
REVIEW_FIELDS = {
    "schema_version",
    "result_id",
    "reviewer_skill",
    "mode",
    "assessment",
    "checked_artifact_ids",
    "recomputations",
    "findings",
    "limitations",
}
PLAN_FIELDS = {
    "schema_version",
    "study_version",
    "supersedes",
    "analysis_type",
    "question",
    "design",
    "unit_of_analysis",
    "data_inputs",
    "data_dictionary",
    "exclusion_criteria",
    "phase",
    "plan",
    "desired_outputs",
    "permissions",
    "specialists",
}


def _required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Texto vazio ou inválido em {field}")
    return value


def _text_list(value: Any, field: str, *, nonempty: bool = False) -> list[str]:
    if (
        not isinstance(value, list)
        or (nonempty and not value)
        or not all(isinstance(item, str) and item.strip() for item in value)
        or len(value) != len(set(value))
    ):
        raise ValueError(f"Lista inválida em {field}")
    return value


def _load_json(path: Path, label: str) -> Any:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{label} ausente ou inválido: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{label} deve ser JSON UTF-8 válido") from exc


def _artifact(
    value: Any,
    field: str,
    study_directory: Path,
    artifact_ids: set[str],
) -> dict[str, str]:
    expected = {"artifact_id", "relative_path", "sha256", "version"}
    if not isinstance(value, dict) or set(value) != expected:
        raise ValueError(f"Artefato inválido em {field}")
    artifact_id = _required_text(value["artifact_id"], f"{field}.artifact_id")
    if artifact_id in artifact_ids:
        raise ValueError(f"Identificador de artefato repetido: {artifact_id}")
    artifact_ids.add(artifact_id)
    relative = Path(_required_text(value["relative_path"], f"{field}.relative_path"))
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"Caminho fora do estudo em {field}")
    path = study_directory / relative
    study_root = study_directory.resolve()
    try:
        resolved = path.resolve(strict=True)
    except OSError as exc:
        raise ValueError(f"Artefato ausente em {field}: {relative.as_posix()}") from exc
    if path.is_symlink() or not path.is_file() or study_root not in resolved.parents:
        raise ValueError(f"Artefato fora do estudo ou inválido em {field}")
    expected_hash = _required_text(value["sha256"], f"{field}.sha256")
    if len(expected_hash) != 64 or any(char not in "0123456789abcdef" for char in expected_hash):
        raise ValueError(f"SHA-256 inválido em {field}")
    observed_hash = hashlib.sha256(path.read_bytes()).hexdigest()
    if observed_hash != expected_hash:
        raise ValueError(f"O artefato diverge do hash registrado em {field}")
    return {
        "artifact_id": artifact_id,
        "relative_path": relative.as_posix(),
        "sha256": expected_hash,
        "version": _required_text(value["version"], f"{field}.version"),
    }


def _permissions(value: Any) -> dict[str, bool]:
    fields = {
        "read_inputs",
        "write_analysis_outputs",
        "modify_inputs",
        "apply_exclusions",
        "send_to_additional_services",
    }
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError("Permissões não correspondem ao contrato público")
    if any(not isinstance(value[field], bool) for field in fields):
        raise ValueError("Permissões devem ser booleanas")
    if not value["read_inputs"] or not value["write_analysis_outputs"]:
        raise ValueError("O registro exige leitura das entradas e escrita das saídas analíticas")
    if value["modify_inputs"]:
        raise ValueError("O contrato de análise preserva as entradas originais")
    return {field: value[field] for field in sorted(fields)}


def _specialists(value: Any) -> list[dict[str, str]]:
    if not isinstance(value, list):
        raise ValueError("specialists deve ser uma lista")
    validated: list[dict[str, str]] = []
    seen: set[str] = set()
    for index, item in enumerate(value):
        expected = {"skill", "decision", "availability", "task", "review_mode"}
        if not isinstance(item, dict) or set(item) != expected:
            raise ValueError(f"Especialista inválido em specialists[{index}]")
        skill = item["skill"]
        if skill not in SPECIALISTS or skill in seen:
            raise ValueError(f"Especialista inválido ou repetido em specialists[{index}]")
        seen.add(skill)
        decision = item["decision"]
        availability = item["availability"]
        review_mode = item["review_mode"]
        if decision not in SPECIALIST_DECISIONS:
            raise ValueError(f"Decisão de especialista inválida: {decision}")
        if availability not in SPECIALIST_AVAILABILITY:
            raise ValueError(f"Disponibilidade de especialista inválida: {availability}")
        if decision == "use" and availability != "verified_local_skill":
            raise ValueError(f"Especialista {skill} não está verificado como disponível")
        if decision == "unavailable" and availability == "verified_local_skill":
            raise ValueError(f"Indisponibilidade contraditória para {skill}")
        if review_mode not in {"authoring", "read_only"}:
            raise ValueError(f"Modo do especialista inválido: {review_mode}")
        if skill == "validate-data" and review_mode != "read_only":
            raise ValueError("validate-data deve atuar em modo somente leitura")
        validated.append(
            {
                "skill": skill,
                "decision": decision,
                "availability": availability,
                "task": _required_text(item["task"], f"specialists[{index}].task"),
                "review_mode": review_mode,
            }
        )
    return validated


def _analysis_plan(value: Any) -> dict[str, Any]:
    expected = {"methods", "parameters", "assumptions", "selection_rule"}
    if not isinstance(value, dict) or set(value) != expected:
        raise ValueError("Plano analítico não corresponde ao contrato público")
    if not isinstance(value["parameters"], dict):
        raise ValueError("Parâmetros analíticos devem ser um objeto")
    return {
        "methods": _text_list(value["methods"], "plan.methods", nonempty=True),
        "parameters": value["parameters"],
        "assumptions": _text_list(value["assumptions"], "plan.assumptions"),
        "selection_rule": _required_text(value["selection_rule"], "plan.selection_rule"),
    }


def _validate_plan(
    payload: Any,
    study_directory: Path,
    record: dict[str, Any],
    *,
    expected_supersedes: str | None = None,
    plan_version: int = 1,
    results_exist: bool = False,
) -> dict[str, Any]:
    expected_fields = PLAN_FIELDS if expected_supersedes is None else PLAN_FIELDS | {"change"}
    if not isinstance(payload, dict) or set(payload) != expected_fields:
        raise ValueError("Plano de análise não corresponde ao contrato público")
    if payload["schema_version"] != ANALYSIS_SCHEMA_VERSION:
        raise ValueError("Versão do plano de análise não suportada")
    version = payload["study_version"]
    if not isinstance(version, int) or isinstance(version, bool) or version != record["version"]:
        raise ValueError("O plano não corresponde à versão atual do estudo")
    if payload["supersedes"] != expected_supersedes:
        if expected_supersedes is None:
            raise ValueError("O primeiro plano não pode substituir outro plano")
        raise ValueError("A revisão não substitui o plano analítico atual")
    analysis_type = payload["analysis_type"]
    if analysis_type not in ANALYSIS_TYPES:
        raise ValueError("Tipo de análise inválido")
    phase = payload["phase"]
    if phase not in PHASES:
        raise ValueError("Condição exploratória ou confirmatória inválida")
    artifact_ids: set[str] = set()
    inputs = payload["data_inputs"]
    if not isinstance(inputs, list) or not inputs:
        raise ValueError("A análise exige ao menos uma entrada de dados")
    data_inputs = [
        _artifact(item, f"data_inputs[{index}]", study_directory, artifact_ids)
        for index, item in enumerate(inputs)
    ]
    dictionary = None
    if payload["data_dictionary"] is not None or analysis_type != "qualitative":
        dictionary = _artifact(
            payload["data_dictionary"], "data_dictionary", study_directory, artifact_ids
        )
    validated = {
        "schema_version": ANALYSIS_SCHEMA_VERSION,
        "study_id": record["study_id"],
        "study_version": version,
        "plan_id": f"plano-{uuid.uuid4()}",
        "plan_version": plan_version,
        "registered_at": now(),
        "registered_before_results": True,
        "supersedes": expected_supersedes,
        "analysis_type": analysis_type,
        "question": _required_text(payload["question"], "question"),
        "design": _required_text(payload["design"], "design"),
        "unit_of_analysis": _required_text(payload["unit_of_analysis"], "unit_of_analysis"),
        "data_inputs": data_inputs,
        "data_dictionary": dictionary,
        "exclusion_criteria": _text_list(
            payload["exclusion_criteria"], "exclusion_criteria", nonempty=True
        ),
        "phase": phase,
        "plan": _analysis_plan(payload["plan"]),
        "desired_outputs": _text_list(
            payload["desired_outputs"], "desired_outputs", nonempty=True
        ),
        "permissions": _permissions(payload["permissions"]),
        "specialists": _specialists(payload["specialists"]),
    }
    if expected_supersedes is not None:
        change = payload["change"]
        expected_change = {
            "reason",
            "trigger",
            "timing",
            "result_informed",
            "selection_basis",
            "affected_parts",
        }
        if not isinstance(change, dict) or set(change) != expected_change:
            raise ValueError("Mudança de plano não corresponde ao contrato público")
        timing = change["timing"]
        if timing not in {"before_results", "after_results"}:
            raise ValueError("Momento da mudança de plano inválido")
        if timing == "before_results" and results_exist:
            raise ValueError("A mudança não pode ser registrada como anterior aos resultados")
        result_informed = change["result_informed"]
        if not isinstance(result_informed, bool):
            raise ValueError("result_informed deve ser booleano")
        if result_informed and timing != "after_results":
            raise ValueError("Mudança informada por resultados deve ser posterior a eles")
        selection_basis = change["selection_basis"]
        if selection_basis == "favorable_result":
            raise ValueError("Resultado favorável não pode ser critério de seleção analítica")
        if selection_basis not in CHANGE_BASES:
            raise ValueError("Fundamento da mudança de plano inválido")
        if result_informed and phase != "exploratory":
            raise ValueError("Mudança informada por resultados deve permanecer exploratória")
        validated["change"] = {
            "reason": _required_text(change["reason"], "change.reason"),
            "trigger": _required_text(change["trigger"], "change.trigger"),
            "timing": timing,
            "result_informed": result_informed,
            "selection_basis": selection_basis,
            "affected_parts": _text_list(
                change["affected_parts"], "change.affected_parts", nonempty=True
            ),
        }
    return validated


def _encoded(value: dict[str, Any]) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def _write_exclusive(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    content = _encoded(value)
    descriptor, name = tempfile.mkstemp(prefix=f".{path.name}-", dir=path.parent)
    staged = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(staged, path)
        except FileExistsError as exc:
            raise ValueError(f"Artefato analítico já existe: {path.name}") from exc
    finally:
        staged.unlink(missing_ok=True)


def _replace_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(prefix=f".{path.name}-", dir=path.parent)
    staged = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(_encoded(value))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(staged, path)
    finally:
        staged.unlink(missing_ok=True)


def _load_registry(root: Path, study_id: str) -> dict[str, Any]:
    registry = _load_json(root / "registro.json", "Registro de análises")
    expected = {
        "schema_version",
        "study_id",
        "version",
        "current_plan_id",
        "plans",
        "plan_hashes",
        "results",
        "reviews",
    }
    if (
        not isinstance(registry, dict)
        or set(registry) != expected
        or registry.get("schema_version") != ANALYSIS_SCHEMA_VERSION
        or registry.get("study_id") != study_id
        or not isinstance(registry.get("version"), int)
        or isinstance(registry.get("version"), bool)
        or registry["version"] < 1
        or not isinstance(registry.get("plans"), list)
        or not registry["plans"]
        or not all(isinstance(plan_id, str) and plan_id for plan_id in registry["plans"])
        or len(registry["plans"]) != len(set(registry["plans"]))
        or not isinstance(registry.get("plan_hashes"), dict)
        or set(registry["plan_hashes"]) != set(registry["plans"])
        or any(
            not isinstance(digest, str)
            or len(digest) != 64
            or any(char not in "0123456789abcdef" for char in digest)
            for digest in registry["plan_hashes"].values()
        )
        or registry.get("current_plan_id") != registry["plans"][-1]
        or not isinstance(registry.get("results"), list)
        or not isinstance(registry.get("reviews"), list)
    ):
        raise ValueError("Registro de análises inválido")
    snapshot = root / "versoes" / f"{registry['version']:06d}.json"
    if (
        snapshot.is_symlink()
        or not snapshot.is_file()
        or snapshot.read_bytes() != _encoded(registry)
    ):
        raise ValueError("O registro de análises diverge do snapshot da versão atual")
    return registry


def _load_current_plan(
    root: Path, registry: dict[str, Any], study_id: str
) -> dict[str, Any]:
    plan_id = registry["current_plan_id"]
    plan_path = root / "planos" / f"{plan_id}.json"
    plan = _load_json(plan_path, "Plano analítico atual")
    expected_hash = registry["plan_hashes"][plan_id]
    if hashlib.sha256(plan_path.read_bytes()).hexdigest() != expected_hash:
        raise ValueError("O plano analítico atual diverge do hash registrado")
    if (
        not isinstance(plan, dict)
        or plan.get("schema_version") != ANALYSIS_SCHEMA_VERSION
        or plan.get("study_id") != study_id
        or plan.get("plan_id") != plan_id
    ):
        raise ValueError("Identidade do plano analítico atual inválida")
    artifact_ids: set[str] = set()
    for index, item in enumerate(plan.get("data_inputs", [])):
        _artifact(item, f"plano.data_inputs[{index}]", root.parent, artifact_ids)
    if plan.get("data_dictionary") is not None or plan.get("analysis_type") != "qualitative":
        _artifact(plan.get("data_dictionary"), "plano.data_dictionary", root.parent, artifact_ids)
    return plan


def _validate_output_artifacts(
    value: Any, study_directory: Path
) -> tuple[list[dict[str, str]], dict[str, dict[str, str]]]:
    if not isinstance(value, list) or not value:
        raise ValueError("O resultado exige artefatos de execução")
    artifact_ids: set[str] = set()
    artifacts: list[dict[str, str]] = []
    for index, item in enumerate(value):
        if not isinstance(item, dict) or set(item) != {
            "artifact_id",
            "relative_path",
            "sha256",
            "version",
            "role",
        }:
            raise ValueError(f"Artefato de saída inválido em artifacts[{index}]")
        role = item["role"]
        if role not in ARTIFACT_ROLES:
            raise ValueError(f"Papel de artefato inválido em artifacts[{index}]")
        receipt = _artifact(
            {key: item[key] for key in ("artifact_id", "relative_path", "sha256", "version")},
            f"artifacts[{index}]",
            study_directory,
            artifact_ids,
        )
        if Path(receipt["relative_path"]).parts[0] != "analises":
            raise ValueError(f"Saída analítica fora de analises/ em artifacts[{index}]")
        artifacts.append({**receipt, "role": role})
    return artifacts, {item["artifact_id"]: item for item in artifacts}


def _artifact_references(
    value: Any, field: str, artifact_ids: set[str], *, nonempty: bool = True
) -> list[str]:
    references = _text_list(value, field, nonempty=nonempty)
    unknown = set(references) - artifact_ids
    if unknown:
        raise ValueError(f"Artefato inexistente em {field}: {sorted(unknown)[0]}")
    return references


def _validate_execution(
    value: Any, artifacts: dict[str, dict[str, str]], analysis_type: str
) -> dict[str, Any]:
    expected = {
        "status",
        "command",
        "exit_code",
        "code_artifact_id",
        "environment_artifact_id",
        "notebook",
    }
    if not isinstance(value, dict) or set(value) != expected:
        raise ValueError("Execução não corresponde ao contrato público")
    if analysis_type == "qualitative":
        if (
            value["status"] != "model_interpretation"
            or value["command"] != []
            or value["exit_code"] is not None
            or value["code_artifact_id"] is not None
            or value["environment_artifact_id"] is not None
        ):
            raise ValueError("Análise qualitativa deve registrar interpretação atribuída, sem simular execução")
        notebook = value["notebook"]
        if (
            not isinstance(notebook, dict)
            or set(notebook) != {"status", "artifact_id", "reason"}
            or notebook["status"] != "not_needed"
            or notebook["artifact_id"] is not None
        ):
            raise ValueError("Notebook não pertinente deve ser registrado como not_needed")
        return {
            "status": "model_interpretation",
            "command": [],
            "exit_code": None,
            "code_artifact_id": None,
            "environment_artifact_id": None,
            "notebook": {
                "status": "not_needed",
                "artifact_id": None,
                "reason": _required_text(notebook["reason"], "execution.notebook.reason"),
            },
        }
    if value["status"] != "executed" or value["exit_code"] != 0:
        raise ValueError("Somente uma execução concluída com exit_code zero pode ser registrada")
    command = _text_list(value["command"], "execution.command", nonempty=True)
    code_id = value["code_artifact_id"]
    environment_id = value["environment_artifact_id"]
    if artifacts.get(code_id, {}).get("role") != "code":
        raise ValueError("A execução exige código localizado")
    if artifacts.get(environment_id, {}).get("role") != "environment":
        raise ValueError("A execução exige ambiente localizado")
    notebook = value["notebook"]
    if not isinstance(notebook, dict) or set(notebook) != {"status", "artifact_id", "reason"}:
        raise ValueError("Estado do notebook inválido")
    notebook_status = notebook["status"]
    if notebook_status not in {"executed", "unavailable", "not_needed"}:
        raise ValueError("Estado do notebook inválido")
    notebook_id = notebook["artifact_id"]
    if notebook_status == "executed":
        if artifacts.get(notebook_id, {}).get("role") != "notebook":
            raise ValueError("Notebook executado deve ser registrado como artefato verificável")
    elif notebook_id is not None:
        raise ValueError("Notebook não executado não pode referenciar artefato")
    return {
        "status": "executed",
        "command": command,
        "exit_code": 0,
        "code_artifact_id": code_id,
        "environment_artifact_id": environment_id,
        "notebook": {
            "status": notebook_status,
            "artifact_id": notebook_id,
            "reason": _required_text(notebook["reason"], "execution.notebook.reason"),
        },
    }


def _validate_qualitative_trace(
    value: Any, plan: dict[str, Any], study_directory: Path
) -> dict[str, Any]:
    expected = {
        "attribution",
        "independence",
        "criteria",
        "categories",
        "passages",
        "contrary_case_status",
        "contrary_passage_ids",
        "interpretive_steps",
    }
    if not isinstance(value, dict) or set(value) != expected:
        raise ValueError("Trilha qualitativa não corresponde ao contrato público")
    if value["attribution"] != "model_derived" or value["independence"] != "not_claimed":
        raise ValueError("Análise qualitativa de modelo exige atribuição e não pode alegar independência")
    categories = value["categories"]
    if not isinstance(categories, list) or not categories:
        raise ValueError("A trilha qualitativa exige categorias")
    category_ids: set[str] = set()
    validated_categories: list[dict[str, str]] = []
    for index, category in enumerate(categories):
        if not isinstance(category, dict) or set(category) != {"category_id", "definition"}:
            raise ValueError(f"Categoria inválida em qualitative_trace.categories[{index}]")
        category_id = _required_text(
            category["category_id"], f"qualitative_trace.categories[{index}].category_id"
        )
        if category_id in category_ids:
            raise ValueError(f"Categoria repetida: {category_id}")
        category_ids.add(category_id)
        validated_categories.append(
            {
                "category_id": category_id,
                "definition": _required_text(
                    category["definition"], f"qualitative_trace.categories[{index}].definition"
                ),
            }
        )
    input_artifacts = {item["artifact_id"]: item for item in plan["data_inputs"]}
    passages = value["passages"]
    if not isinstance(passages, list) or not passages:
        raise ValueError("A trilha qualitativa exige passagens localizadas")
    passage_ids: set[str] = set()
    contrary_by_role: set[str] = set()
    validated_passages: list[dict[str, Any]] = []
    for index, passage in enumerate(passages):
        expected_passage = {
            "passage_id",
            "input_artifact_id",
            "locator",
            "excerpt",
            "category_ids",
            "case_role",
        }
        if not isinstance(passage, dict) or set(passage) != expected_passage:
            raise ValueError(f"Passagem inválida em qualitative_trace.passages[{index}]")
        passage_id = _required_text(
            passage["passage_id"], f"qualitative_trace.passages[{index}].passage_id"
        )
        if passage_id in passage_ids:
            raise ValueError(f"Passagem repetida: {passage_id}")
        passage_ids.add(passage_id)
        input_id = passage["input_artifact_id"]
        source = input_artifacts.get(input_id)
        if source is None:
            raise ValueError(f"Entrada inexistente para a passagem: {input_id}")
        category_refs = _text_list(
            passage["category_ids"],
            f"qualitative_trace.passages[{index}].category_ids",
            nonempty=True,
        )
        unknown_categories = set(category_refs) - category_ids
        if unknown_categories:
            raise ValueError(f"Categoria inexistente na passagem: {sorted(unknown_categories)[0]}")
        role = passage["case_role"]
        if role not in {"supporting", "contrary", "qualifying"}:
            raise ValueError(f"Papel de caso inválido na passagem: {role}")
        if role == "contrary":
            contrary_by_role.add(passage_id)
        excerpt = _required_text(
            passage["excerpt"], f"qualitative_trace.passages[{index}].excerpt"
        )
        source_path = study_directory / source["relative_path"]
        try:
            source_text = source_path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError(f"Entrada qualitativa não é texto UTF-8: {input_id}") from exc
        if excerpt not in source_text:
            raise ValueError(f"Trecho não localizado na entrada: {passage_id}")
        validated_passages.append(
            {
                "passage_id": passage_id,
                "input_artifact_id": input_id,
                "locator": _required_text(
                    passage["locator"], f"qualitative_trace.passages[{index}].locator"
                ),
                "excerpt": excerpt,
                "category_ids": category_refs,
                "case_role": role,
            }
        )
    contrary_status = value["contrary_case_status"]
    if contrary_status not in {"found", "not_found_after_examination"}:
        raise ValueError("Estado de caso contrário inválido")
    contrary = _text_list(
        value["contrary_passage_ids"],
        "qualitative_trace.contrary_passage_ids",
        nonempty=contrary_status == "found",
    )
    if set(contrary) != contrary_by_role:
        raise ValueError("Casos contrários não correspondem às passagens marcadas")
    if contrary_status == "not_found_after_examination" and contrary:
        raise ValueError("Caso contrário ausente não pode referenciar passagens")
    return {
        "attribution": "model_derived",
        "independence": "not_claimed",
        "criteria": _text_list(value["criteria"], "qualitative_trace.criteria", nonempty=True),
        "categories": validated_categories,
        "passages": validated_passages,
        "contrary_case_status": contrary_status,
        "contrary_passage_ids": contrary,
        "interpretive_steps": _text_list(
            value["interpretive_steps"], "qualitative_trace.interpretive_steps", nonempty=True
        ),
    }


def _validate_transformations(
    value: Any,
    input_ids: set[str],
    output_ids: set[str],
    *,
    exclusions_authorized: bool,
) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise ValueError("transformations deve ser uma lista")
    validated: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, item in enumerate(value):
        expected = {
            "transformation_id",
            "description",
            "input_artifact_ids",
            "output_artifact_ids",
            "excluded_rows",
        }
        if not isinstance(item, dict) or set(item) != expected:
            raise ValueError(f"Transformação inválida em transformations[{index}]")
        transformation_id = _required_text(
            item["transformation_id"], f"transformations[{index}].transformation_id"
        )
        if transformation_id in seen:
            raise ValueError(f"Transformação repetida: {transformation_id}")
        seen.add(transformation_id)
        inputs = _artifact_references(
            item["input_artifact_ids"],
            f"transformations[{index}].input_artifact_ids",
            input_ids,
        )
        outputs = _artifact_references(
            item["output_artifact_ids"],
            f"transformations[{index}].output_artifact_ids",
            output_ids,
        )
        excluded = item["excluded_rows"]
        if not isinstance(excluded, int) or isinstance(excluded, bool) or excluded < 0:
            raise ValueError("excluded_rows deve ser inteiro não negativo")
        if excluded and not exclusions_authorized:
            raise ValueError("A execução não possui permissão para aplicar exclusões")
        validated.append(
            {
                "transformation_id": transformation_id,
                "description": _required_text(
                    item["description"], f"transformations[{index}].description"
                ),
                "input_artifact_ids": inputs,
                "output_artifact_ids": outputs,
                "excluded_rows": excluded,
            }
        )
    return validated


def _validate_quality_findings(
    value: Any, artifact_ids: set[str]
) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise ValueError("quality_findings deve ser uma lista")
    validated: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, item in enumerate(value):
        expected = {
            "finding_id",
            "statement",
            "severity",
            "evidence_artifact_ids",
            "proposed_repair",
            "repair_applied",
        }
        if not isinstance(item, dict) or set(item) != expected:
            raise ValueError(f"Achado de qualidade inválido em quality_findings[{index}]")
        finding_id = _required_text(item["finding_id"], f"quality_findings[{index}].finding_id")
        if finding_id in seen:
            raise ValueError(f"Achado de qualidade repetido: {finding_id}")
        seen.add(finding_id)
        if item["severity"] not in QUALITY_SEVERITIES:
            raise ValueError(f"Severidade inválida no achado {finding_id}")
        if item["repair_applied"] is not False:
            raise ValueError("Reparo proposto por especialista não pode ser aplicado automaticamente")
        validated.append(
            {
                "finding_id": finding_id,
                "statement": _required_text(item["statement"], f"quality_findings[{index}].statement"),
                "severity": item["severity"],
                "evidence_artifact_ids": _artifact_references(
                    item["evidence_artifact_ids"],
                    f"quality_findings[{index}].evidence_artifact_ids",
                    artifact_ids,
                ),
                "proposed_repair": _required_text(
                    item["proposed_repair"], f"quality_findings[{index}].proposed_repair"
                ),
                "repair_applied": False,
            }
        )
    return validated


def _validate_results(
    value: Any, artifact_ids: set[str]
) -> tuple[list[dict[str, Any]], set[str]]:
    if not isinstance(value, list) or not value:
        raise ValueError("A execução exige ao menos um resultado")
    validated: list[dict[str, Any]] = []
    result_ids: set[str] = set()
    for index, item in enumerate(value):
        expected = {"result_id", "statement", "evidence_artifact_ids"}
        if not isinstance(item, dict) or set(item) != expected:
            raise ValueError(f"Resultado inválido em results[{index}]")
        result_id = _required_text(item["result_id"], f"results[{index}].result_id")
        if result_id in result_ids:
            raise ValueError(f"Resultado repetido: {result_id}")
        result_ids.add(result_id)
        validated.append(
            {
                "result_id": result_id,
                "statement": _required_text(item["statement"], f"results[{index}].statement"),
                "evidence_artifact_ids": _artifact_references(
                    item["evidence_artifact_ids"],
                    f"results[{index}].evidence_artifact_ids",
                    artifact_ids,
                ),
            }
        )
    return validated, result_ids


def _validate_interpretations(
    value: Any, result_ids: set[str]
) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise ValueError("interpretations deve ser uma lista")
    validated: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, item in enumerate(value):
        expected = {"interpretation_id", "statement", "result_ids"}
        if not isinstance(item, dict) or set(item) != expected:
            raise ValueError(f"Interpretação inválida em interpretations[{index}]")
        interpretation_id = _required_text(
            item["interpretation_id"], f"interpretations[{index}].interpretation_id"
        )
        if interpretation_id in seen:
            raise ValueError(f"Interpretação repetida: {interpretation_id}")
        seen.add(interpretation_id)
        references = _text_list(
            item["result_ids"], f"interpretations[{index}].result_ids", nonempty=True
        )
        unknown = set(references) - result_ids
        if unknown:
            raise ValueError(f"Resultado inexistente na interpretação: {sorted(unknown)[0]}")
        validated.append(
            {
                "interpretation_id": interpretation_id,
                "statement": _required_text(
                    item["statement"], f"interpretations[{index}].statement"
                ),
                "result_ids": references,
            }
        )
    return validated


def _validate_specialist_records(value: Any, plan: dict[str, Any]) -> list[dict[str, str]]:
    if not isinstance(value, list):
        raise ValueError("specialist_records deve ser uma lista")
    planned = {item["skill"]: item for item in plan["specialists"]}
    validated: list[dict[str, str]] = []
    seen: set[str] = set()
    for index, item in enumerate(value):
        expected = {"skill", "status", "scope"}
        if not isinstance(item, dict) or set(item) != expected:
            raise ValueError(f"Registro de especialista inválido em specialist_records[{index}]")
        skill = item["skill"]
        if skill not in planned or skill in seen:
            raise ValueError(f"Especialista não planejado ou repetido: {skill}")
        seen.add(skill)
        status = item["status"]
        if status not in {"applied", "unavailable", "not_needed", "pending_read_only_review"}:
            raise ValueError(f"Estado de especialista inválido: {status}")
        if planned[skill]["decision"] == "unavailable" and status != "unavailable":
            raise ValueError(f"Especialista indisponível não pode aparecer como executado: {skill}")
        if (
            skill == "validate-data"
            and planned[skill]["decision"] == "use"
            and status not in {"pending_read_only_review", "applied"}
        ):
            raise ValueError("validate-data deve permanecer no percurso de revisão somente leitura")
        validated.append(
            {
                "skill": skill,
                "status": status,
                "scope": _required_text(item["scope"], f"specialist_records[{index}].scope"),
            }
        )
    by_skill = {item["skill"]: item for item in validated}
    for skill, planned_item in planned.items():
        actual = by_skill.get(skill)
        if actual is None:
            raise ValueError(f"Falta registro do especialista planejado: {skill}")
        expected_status = {
            "use": "pending_read_only_review" if skill == "validate-data" else "applied",
            "unavailable": "unavailable",
            "not_needed": "not_needed",
        }[planned_item["decision"]]
        if actual["status"] != expected_status:
            raise ValueError(f"Estado de especialista diverge do plano: {skill}")
    return validated


def _validate_result(
    payload: Any, study_directory: Path, plan: dict[str, Any], plan_sha256: str
) -> dict[str, Any]:
    expected_fields = (
        RESULT_FIELDS | {"qualitative_trace"}
        if plan["analysis_type"] in {"qualitative", "mixed"}
        else RESULT_FIELDS
    )
    if not isinstance(payload, dict) or set(payload) != expected_fields:
        raise ValueError("Resultado analítico não corresponde ao contrato público")
    if payload["schema_version"] != ANALYSIS_SCHEMA_VERSION:
        raise ValueError("Versão de resultado analítico não suportada")
    if payload["plan_id"] != plan["plan_id"]:
        raise ValueError("O resultado não corresponde ao plano analítico atual")
    if payload["analysis_type"] != plan["analysis_type"]:
        raise ValueError("O tipo do resultado diverge do plano")
    input_artifacts = list(plan["data_inputs"])
    if plan["data_dictionary"] is not None:
        input_artifacts.append(plan["data_dictionary"])
    input_ids = [item["artifact_id"] for item in input_artifacts]
    if payload["input_artifact_ids"] != input_ids:
        raise ValueError("O resultado não identifica exatamente as entradas do plano")
    artifacts, artifacts_by_id = _validate_output_artifacts(payload["artifacts"], study_directory)
    execution = _validate_execution(payload["execution"], artifacts_by_id, plan["analysis_type"])
    transformations = _validate_transformations(
        payload["transformations"],
        set(input_ids),
        set(artifacts_by_id),
        exclusions_authorized=plan["permissions"]["apply_exclusions"],
    )
    findings = _validate_quality_findings(payload["quality_findings"], set(artifacts_by_id))
    results, result_ids = _validate_results(payload["results"], set(artifacts_by_id))
    uncertainty = payload["uncertainty"]
    if not isinstance(uncertainty, dict) or set(uncertainty) != {"statement", "method"}:
        raise ValueError("Incerteza não corresponde ao contrato público")
    claim_support = payload["claim_support"]
    if not isinstance(claim_support, dict) or set(claim_support) != {"supported", "unsupported"}:
        raise ValueError("Apoio a afirmações não corresponde ao contrato público")
    specialist_records = _validate_specialist_records(payload["specialist_records"], plan)
    planned_specialists = {item["skill"]: item for item in plan["specialists"]}
    if (
        planned_specialists.get("jupyter-notebooks", {}).get("decision") == "use"
        and execution["notebook"]["status"] != "executed"
    ):
        raise ValueError("Uso planejado de jupyter-notebooks exige notebook executado")
    if (
        planned_specialists.get("visualize-data", {}).get("decision") == "use"
        and not any(item["role"] == "figure" for item in artifacts)
    ):
        raise ValueError("Uso planejado de visualize-data exige figura localizada")
    validated = {
        "schema_version": ANALYSIS_SCHEMA_VERSION,
        "study_id": plan["study_id"],
        "study_version": plan["study_version"],
        "result_id": f"resultado-{uuid.uuid4()}",
        "registered_at": now(),
        "plan_id": plan["plan_id"],
        "plan_version": plan["plan_version"],
        "plan_sha256": plan_sha256,
        "analysis_type": plan["analysis_type"],
        "phase": plan["phase"],
        "input_artifacts": input_artifacts,
        "execution": execution,
        "artifacts": artifacts,
        "transformations": transformations,
        "quality_findings": findings,
        "results": results,
        "interpretations": _validate_interpretations(payload["interpretations"], result_ids),
        "limitations": _text_list(payload["limitations"], "limitations", nonempty=True),
        "uncertainty": {
            "statement": _required_text(uncertainty["statement"], "uncertainty.statement"),
            "method": _required_text(uncertainty["method"], "uncertainty.method"),
        },
        "claim_support": {
            "supported": _text_list(claim_support["supported"], "claim_support.supported"),
            "unsupported": _text_list(
                claim_support["unsupported"], "claim_support.unsupported", nonempty=True
            ),
        },
        "specialist_records": specialist_records,
        "validation_notice": (
            "Estrutura, identidade e hashes conferidos; validade científica e apoio semântico "
            "não são certificados pelo JSON."
        ),
    }
    if plan["analysis_type"] in {"qualitative", "mixed"}:
        validated["qualitative_trace"] = _validate_qualitative_trace(
            payload["qualitative_trace"], plan, study_directory
        )
    return validated


def _load_result(
    root: Path, registry: dict[str, Any], result_id: str, study_directory: Path
) -> dict[str, Any]:
    receipt = next(
        (
            item
            for item in registry["results"]
            if isinstance(item, dict) and item.get("result_id") == result_id
        ),
        None,
    )
    if receipt is None:
        raise ValueError(f"Resultado analítico inexistente: {result_id}")
    expected_receipt = {
        "result_id",
        "plan_id",
        "plan_sha256",
        "relative_path",
        "sha256",
    }
    if set(receipt) != expected_receipt:
        raise ValueError("Recibo de resultado inválido")
    path = study_directory / receipt["relative_path"]
    result = _load_json(path, "Resultado analítico registrado")
    if hashlib.sha256(path.read_bytes()).hexdigest() != receipt["sha256"]:
        raise ValueError("O resultado analítico diverge do hash registrado")
    plan_id = receipt["plan_id"]
    registered_plan_hash = registry["plan_hashes"].get(plan_id)
    plan_path = root / "planos" / f"{plan_id}.json"
    if (
        registered_plan_hash != receipt["plan_sha256"]
        or not plan_path.is_file()
        or plan_path.is_symlink()
        or hashlib.sha256(plan_path.read_bytes()).hexdigest() != registered_plan_hash
    ):
        raise ValueError("O plano referido pelo resultado diverge do hash registrado")
    if (
        not isinstance(result, dict)
        or result.get("result_id") != result_id
        or result.get("plan_id") != receipt["plan_id"]
        or result.get("plan_sha256") != receipt["plan_sha256"]
        or result.get("study_id") != registry["study_id"]
    ):
        raise ValueError("Identidade do resultado analítico inválida")
    artifact_ids: set[str] = set()
    for index, item in enumerate(result.get("input_artifacts", [])):
        _artifact(
            item,
            f"resultado.input_artifacts[{index}]",
            study_directory,
            artifact_ids,
        )
    artifact_ids.clear()
    for index, item in enumerate(result.get("artifacts", [])):
        if not isinstance(item, dict) or "role" not in item:
            raise ValueError("Artefato de resultado inválido")
        _artifact(
            {key: item[key] for key in ("artifact_id", "relative_path", "sha256", "version")},
            f"resultado.artifacts[{index}]",
            study_directory,
            artifact_ids,
        )
    return result


def _validate_review(payload: Any, result: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict) or set(payload) != REVIEW_FIELDS:
        raise ValueError("Revisão analítica não corresponde ao contrato público")
    if payload["schema_version"] != ANALYSIS_SCHEMA_VERSION:
        raise ValueError("Versão de revisão analítica não suportada")
    if payload["result_id"] != result["result_id"]:
        raise ValueError("A revisão não corresponde ao resultado informado")
    if payload["reviewer_skill"] != "validate-data" or payload["mode"] != "read_only":
        raise ValueError("A revisão de validate-data deve ser somente leitura")
    if payload["assessment"] not in {
        "ready_within_reviewed_scope",
        "share_with_caveats",
        "needs_revision",
    }:
        raise ValueError("Avaliação da revisão inválida")
    artifact_ids = {item["artifact_id"] for item in result["artifacts"]}
    checked = _artifact_references(
        payload["checked_artifact_ids"], "checked_artifact_ids", artifact_ids, nonempty=True
    )
    result_ids = {item["result_id"] for item in result["results"]}
    recomputations = payload["recomputations"]
    if not isinstance(recomputations, list):
        raise ValueError("recomputations deve ser uma lista")
    validated_recomputations: list[dict[str, Any]] = []
    seen_results: set[str] = set()
    for index, item in enumerate(recomputations):
        if not isinstance(item, dict) or set(item) != {"result_id", "method", "agrees"}:
            raise ValueError(f"Recálculo inválido em recomputations[{index}]")
        result_id = item["result_id"]
        if result_id not in result_ids or result_id in seen_results:
            raise ValueError(f"Resultado recalculado inexistente ou repetido: {result_id}")
        seen_results.add(result_id)
        if not isinstance(item["agrees"], bool):
            raise ValueError("agrees deve ser booleano")
        validated_recomputations.append(
            {
                "result_id": result_id,
                "method": _required_text(item["method"], f"recomputations[{index}].method"),
                "agrees": item["agrees"],
            }
        )
    findings = payload["findings"]
    if not isinstance(findings, list):
        raise ValueError("findings deve ser uma lista")
    validated_findings: list[dict[str, Any]] = []
    finding_ids: set[str] = set()
    for index, item in enumerate(findings):
        expected = {
            "review_finding_id",
            "statement",
            "severity",
            "evidence_artifact_ids",
            "proposed_repair",
            "repair_disposition",
            "repair_applied",
        }
        if not isinstance(item, dict) or set(item) != expected:
            raise ValueError(f"Achado de revisão inválido em findings[{index}]")
        finding_id = _required_text(item["review_finding_id"], f"findings[{index}].review_finding_id")
        if finding_id in finding_ids:
            raise ValueError(f"Achado de revisão repetido: {finding_id}")
        finding_ids.add(finding_id)
        if item["severity"] not in QUALITY_SEVERITIES:
            raise ValueError(f"Severidade inválida no achado {finding_id}")
        if item["repair_disposition"] != "refused_in_read_only_review":
            raise ValueError("Reparo de revisão deve permanecer recusado no escopo somente leitura")
        if item["repair_applied"] is not False:
            raise ValueError("Revisão somente leitura não pode aplicar reparo")
        validated_findings.append(
            {
                "review_finding_id": finding_id,
                "statement": _required_text(item["statement"], f"findings[{index}].statement"),
                "severity": item["severity"],
                "evidence_artifact_ids": _artifact_references(
                    item["evidence_artifact_ids"],
                    f"findings[{index}].evidence_artifact_ids",
                    artifact_ids,
                ),
                "proposed_repair": _required_text(
                    item["proposed_repair"], f"findings[{index}].proposed_repair"
                ),
                "repair_disposition": "refused_in_read_only_review",
                "repair_applied": False,
            }
        )
    return {
        "schema_version": ANALYSIS_SCHEMA_VERSION,
        "study_id": result["study_id"],
        "review_id": f"revisao-{uuid.uuid4()}",
        "registered_at": now(),
        "result_id": result["result_id"],
        "plan_id": result["plan_id"],
        "reviewer_skill": "validate-data",
        "mode": "read_only",
        "assessment": payload["assessment"],
        "checked_artifact_ids": checked,
        "recomputations": validated_recomputations,
        "findings": validated_findings,
        "limitations": _text_list(payload["limitations"], "limitations"),
        "notice": (
            "A revisão registra achados e propostas; não altera dados, exclusões, código, "
            "resultados ou conclusões."
        ),
    }


def command_plan_record(args: argparse.Namespace) -> None:
    workspace = Path(args.workspace).resolve()
    study_directory, record = load_record(workspace, args.study)
    root = study_directory / "analises"
    registry_path = root / "registro.json"
    if registry_path.exists():
        raise ValueError("Já existe plano analítico; uma mudança exige revisão explícita")
    payload = _load_json(Path(args.plan_file), "Plano de análise")
    plan = _validate_plan(payload, study_directory, record)
    plan_path = root / "planos" / f"{plan['plan_id']}.json"
    registry = {
        "schema_version": ANALYSIS_SCHEMA_VERSION,
        "study_id": record["study_id"],
        "version": 1,
        "current_plan_id": plan["plan_id"],
        "plans": [plan["plan_id"]],
        "plan_hashes": {
            plan["plan_id"]: hashlib.sha256(_encoded(plan)).hexdigest()
        },
        "results": [],
        "reviews": [],
    }
    plan_created = False
    snapshot_created = False
    try:
        _write_exclusive(plan_path, plan)
        plan_created = True
        snapshot_path = root / "versoes" / "000001.json"
        _write_exclusive(snapshot_path, registry)
        snapshot_created = True
        _replace_json(registry_path, registry)
    except BaseException:
        if plan_created:
            plan_path.unlink(missing_ok=True)
        if snapshot_created:
            snapshot_path.unlink(missing_ok=True)
        raise
    print(
        json.dumps(
            {
                "created": True,
                "registry_version": 1,
                "plan": plan,
                "notice": (
                    "O registro confere identidade, ordem e rastreabilidade; não certifica "
                    "adequação científica, autoria ou validade das conclusões."
                ),
            },
            ensure_ascii=False,
        )
    )


def command_plan_revise(args: argparse.Namespace) -> None:
    workspace = Path(args.workspace).resolve()
    study_directory, record = load_record(workspace, args.study)
    root = study_directory / "analises"
    registry = _load_registry(root, record["study_id"])
    _load_current_plan(root, registry, record["study_id"])
    payload = _load_json(Path(args.plan_file), "Revisão do plano de análise")
    plan = _validate_plan(
        payload,
        study_directory,
        record,
        expected_supersedes=registry["current_plan_id"],
        plan_version=len(registry["plans"]) + 1,
        results_exist=bool(registry["results"]),
    )
    plan_path = root / "planos" / f"{plan['plan_id']}.json"
    updated = {**registry}
    updated["version"] = registry["version"] + 1
    updated["current_plan_id"] = plan["plan_id"]
    updated["plans"] = [*registry["plans"], plan["plan_id"]]
    updated["plan_hashes"] = {
        **registry["plan_hashes"],
        plan["plan_id"]: hashlib.sha256(_encoded(plan)).hexdigest(),
    }
    snapshot_path = root / "versoes" / f"{updated['version']:06d}.json"
    plan_created = False
    snapshot_created = False
    try:
        _write_exclusive(plan_path, plan)
        plan_created = True
        _write_exclusive(snapshot_path, updated)
        snapshot_created = True
        _replace_json(root / "registro.json", updated)
    except BaseException:
        if plan_created:
            plan_path.unlink(missing_ok=True)
        if snapshot_created:
            snapshot_path.unlink(missing_ok=True)
        raise
    print(
        json.dumps(
            {
                "created": True,
                "registry_version": updated["version"],
                "plan": plan,
                "notice": "A mudança foi registrada; sua justificativa não certifica adequação científica.",
            },
            ensure_ascii=False,
        )
    )


def command_result_record(args: argparse.Namespace) -> None:
    workspace = Path(args.workspace).resolve()
    study_directory, record = load_record(workspace, args.study)
    root = study_directory / "analises"
    registry = _load_registry(root, record["study_id"])
    plan = _load_current_plan(root, registry, record["study_id"])
    payload = _load_json(Path(args.result_file), "Resultado analítico")
    plan_sha256 = registry["plan_hashes"][plan["plan_id"]]
    result = _validate_result(payload, study_directory, plan, plan_sha256)
    result_path = root / "resultados" / f"{result['result_id']}.json"
    result_content = _encoded(result)
    receipt = {
        "result_id": result["result_id"],
        "plan_id": result["plan_id"],
        "plan_sha256": result["plan_sha256"],
        "relative_path": result_path.relative_to(study_directory).as_posix(),
        "sha256": hashlib.sha256(result_content).hexdigest(),
    }
    updated = {**registry}
    updated["version"] = registry["version"] + 1
    updated["results"] = [*registry["results"], receipt]
    snapshot_path = root / "versoes" / f"{updated['version']:06d}.json"
    result_created = False
    snapshot_created = False
    try:
        _write_exclusive(result_path, result)
        result_created = True
        _write_exclusive(snapshot_path, updated)
        snapshot_created = True
        _replace_json(root / "registro.json", updated)
    except BaseException:
        if result_created:
            result_path.unlink(missing_ok=True)
        if snapshot_created:
            snapshot_path.unlink(missing_ok=True)
        raise
    print(
        json.dumps(
            {
                "created": True,
                "registry_version": updated["version"],
                "result": result,
                "notice": result["validation_notice"],
            },
            ensure_ascii=False,
        )
    )


def command_review_record(args: argparse.Namespace) -> None:
    workspace = Path(args.workspace).resolve()
    study_directory, record = load_record(workspace, args.study)
    root = study_directory / "analises"
    registry = _load_registry(root, record["study_id"])
    payload = _load_json(Path(args.review_file), "Revisão analítica")
    if not isinstance(payload, dict) or not isinstance(payload.get("result_id"), str):
        raise ValueError("Revisão analítica não identifica um resultado")
    result = _load_result(root, registry, payload["result_id"], study_directory)
    review = _validate_review(payload, result)
    review_path = root / "revisoes" / f"{review['review_id']}.json"
    review_content = _encoded(review)
    receipt = {
        "review_id": review["review_id"],
        "result_id": review["result_id"],
        "relative_path": review_path.relative_to(study_directory).as_posix(),
        "sha256": hashlib.sha256(review_content).hexdigest(),
    }
    updated = {**registry}
    updated["version"] = registry["version"] + 1
    updated["reviews"] = [*registry["reviews"], receipt]
    snapshot_path = root / "versoes" / f"{updated['version']:06d}.json"
    review_created = False
    snapshot_created = False
    try:
        _write_exclusive(review_path, review)
        review_created = True
        _write_exclusive(snapshot_path, updated)
        snapshot_created = True
        _replace_json(root / "registro.json", updated)
    except BaseException:
        if review_created:
            review_path.unlink(missing_ok=True)
        if snapshot_created:
            snapshot_path.unlink(missing_ok=True)
        raise
    print(
        json.dumps(
            {
                "created": True,
                "registry_version": updated["version"],
                "review": review,
                "notice": review["notice"],
            },
            ensure_ascii=False,
        )
    )


def add_commands(subparsers: Any) -> None:
    plan = subparsers.add_parser(
        "analysis-plan-record",
        description="Registra o plano antes dos resultados e vincula suas entradas.",
    )
    plan.add_argument("--workspace", required=True)
    plan.add_argument("--study", required=True)
    plan.add_argument("--plan-file", required=True)
    plan.set_defaults(handler=command_plan_record)

    revise = subparsers.add_parser(
        "analysis-plan-revise",
        description="Registra uma mudança explícita do plano sem apagar a versão anterior.",
    )
    revise.add_argument("--workspace", required=True)
    revise.add_argument("--study", required=True)
    revise.add_argument("--plan-file", required=True)
    revise.set_defaults(handler=command_plan_revise)

    result = subparsers.add_parser(
        "analysis-result-record",
        description="Registra resultados executados e os vincula ao plano e às entradas.",
    )
    result.add_argument("--workspace", required=True)
    result.add_argument("--study", required=True)
    result.add_argument("--result-file", required=True)
    result.set_defaults(handler=command_result_record)

    review = subparsers.add_parser(
        "analysis-review-record",
        description="Registra uma revisão somente leitura sem aplicar reparos propostos.",
    )
    review.add_argument("--workspace", required=True)
    review.add_argument("--study", required=True)
    review.add_argument("--review-file", required=True)
    review.set_defaults(handler=command_review_record)


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        description="Coordena análises delimitadas sem implementar uma biblioteca estatística."
    )
    commands = root.add_subparsers(dest="command", required=True)
    add_commands(commands)
    return root


def main() -> int:
    args = parser().parse_args()
    try:
        args.handler(args)
    except (OSError, ValueError) as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
