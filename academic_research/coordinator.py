"""Confere e apresenta a trilha integrada sem duplicar os registros especializados."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Sequence


SCHEMA_VERSION = 1
STAGE_ORDER = (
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
STAGE_STATUSES = {"completed", "pending", "waived", "unavailable"}
TRACE_KINDS = (
    "source",
    "note",
    "claim",
    "writing",
    "roast",
    "decision",
    "authorization",
    "version",
    "audit",
)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON inválido: {path}") from exc
    if not isinstance(value, dict):
        raise ValueError("O manifesto integrado deve ser um objeto JSON")
    return value


def required_text(item: dict[str, Any], field: str, context: str) -> str:
    value = item.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{context}: campo {field} ausente ou vazio")
    return value


def confined_file(root: Path, relative: str, context: str) -> Path:
    candidate = root / relative
    if candidate.is_symlink() or not candidate.is_file():
        raise ValueError(f"{context}: arquivo ausente ou inválido: {relative}")
    resolved = candidate.resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise ValueError(f"{context}: caminho fora da demonstração: {relative}") from exc
    return resolved


def validate_file_reference(root: Path, item: dict[str, Any], context: str) -> Path:
    relative = required_text(item, "path", context)
    expected = required_text(item, "sha256", context)
    path = confined_file(root, relative, context)
    if digest(path) != expected:
        raise ValueError(f"{context}: hash divergente: {relative}")
    return path


def json_value(document: Any, pointer: list[str | int], context: str) -> Any:
    value = document
    for part in pointer:
        try:
            if isinstance(part, int) and isinstance(value, list):
                value = value[part]
            elif isinstance(part, str) and isinstance(value, dict):
                value = value[part]
            else:
                raise KeyError(part)
        except (IndexError, KeyError) as exc:
            raise ValueError(f"{context}: caminho JSON não encontrado: {pointer}") from exc
    return value


def contains_reference(value: Any, reference: str) -> bool:
    if value == reference:
        return True
    if isinstance(value, list):
        return any(contains_reference(item, reference) for item in value)
    if isinstance(value, dict):
        return any(contains_reference(item, reference) for item in value.values())
    return False


def validate_manifest(path: Path) -> tuple[dict[str, Any], list[tuple[str, Path]]]:
    if path.is_symlink() or not path.is_file():
        raise ValueError("Manifesto integrado ausente ou inválido")
    root = path.resolve().parent
    manifest = load_json(path)
    if manifest.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Versão de manifesto integrado não suportada")
    study_id = required_text(manifest, "study_id", "manifesto")
    if not study_id.startswith("estudo-"):
        raise ValueError("Identidade de estudo inválida")
    scope = manifest.get("scope")
    if scope not in {"integrated", "point"}:
        raise ValueError("O manifesto deve declarar scope integrated ou point")
    if not isinstance(manifest.get("synthetic"), bool):
        raise ValueError("O manifesto deve distinguir caso sintético de estudo observado")

    stage_items = manifest.get("stages")
    if not isinstance(stage_items, list) or not stage_items:
        raise ValueError("O manifesto deve conter etapas")
    indices: list[int] = []
    files: list[tuple[str, Path]] = []
    seen_stages: set[str] = set()
    for position, item in enumerate(stage_items):
        context = f"etapa {position + 1}"
        if not isinstance(item, dict):
            raise ValueError(f"{context}: entrada inválida")
        stage_id = required_text(item, "id", context)
        if stage_id not in STAGE_ORDER or stage_id in seen_stages:
            raise ValueError(f"{context}: identidade desconhecida ou repetida: {stage_id}")
        seen_stages.add(stage_id)
        indices.append(STAGE_ORDER.index(stage_id))
        status = item.get("status")
        if status not in STAGE_STATUSES:
            raise ValueError(f"{context}: estado inválido")
        if status in {"pending", "waived", "unavailable"}:
            required_text(item, "reason", context)
        artifact = item.get("artifact")
        if artifact is not None:
            if not isinstance(artifact, dict):
                raise ValueError(f"{context}: referência de artefato inválida")
            files.append((context, validate_file_reference(root, artifact, context)))
        elif status == "completed":
            raise ValueError(f"{context}: conclusão sem artefato verificável")
    if indices != sorted(indices):
        raise ValueError("As etapas não respeitam a ordem do percurso")
    if scope == "integrated" and set(seen_stages) != set(STAGE_ORDER):
        raise ValueError("O percurso integrado deve informar todas as etapas")

    trace = manifest.get("trace")
    if not isinstance(trace, list):
        raise ValueError("A trilha integrada deve ser uma lista")
    trace_ids: set[str] = set()
    specialized_ids: dict[str, str] = {}
    specialized_hashes: dict[str, str] = {}
    trace_kinds: list[str] = []
    for position, item in enumerate(trace):
        context = f"trilha {position + 1}"
        if not isinstance(item, dict):
            raise ValueError(f"{context}: entrada inválida")
        trace_id = required_text(item, "id", context)
        kind = required_text(item, "kind", context)
        if trace_id in trace_ids or kind not in TRACE_KINDS:
            raise ValueError(f"{context}: identidade repetida ou tipo desconhecido")
        trace_kinds.append(kind)
        artifact_path = validate_file_reference(root, item, context)
        files.append((context, artifact_path))
        id_path = item.get("id_path")
        if (
            not isinstance(id_path, list)
            or not id_path
            or not all(isinstance(part, (str, int)) and not isinstance(part, bool) for part in id_path)
        ):
            raise ValueError(f"{context}: id_path inválido")
        document = load_json(artifact_path)
        artifact_id = json_value(document, id_path, context)
        if artifact_id != trace_id:
            raise ValueError(f"{context}: ID declarado diverge do registro especializado")
        study_id_path = item.get("study_id_path")
        if kind in {"source", "note", "claim", "writing"}:
            if not isinstance(study_id_path, list) or not study_id_path:
                raise ValueError(f"{context}: localizador de study_id ausente")
            if json_value(document, study_id_path, context) != study_id:
                raise ValueError(f"{context}: registro especializado pertence a outro estudo")
        elif study_id_path is not None:
            if not isinstance(study_id_path, list) or not study_id_path:
                raise ValueError(f"{context}: localizador de study_id inválido")
            if json_value(document, study_id_path, context) != study_id:
                raise ValueError(f"{context}: registro especializado pertence a outro estudo")
        refs = item.get("refers_to", [])
        if not isinstance(refs, list) or not all(isinstance(ref, str) for ref in refs):
            raise ValueError(f"{context}: vínculos inválidos")
        if any(ref not in trace_ids for ref in refs):
            raise ValueError(f"{context}: vínculo aponta para item posterior ou ausente")
        checks = item.get("link_checks", [])
        if not isinstance(checks, list):
            raise ValueError(f"{context}: conferências de vínculo inválidas")
        checked_refs: set[str] = set()
        for check in checks:
            if not isinstance(check, dict):
                raise ValueError(f"{context}: conferência de vínculo inválida")
            target = required_text(check, "trace_id", context)
            pointer = check.get("json_path")
            target_field = check.get("target_field", "id")
            if target not in refs or not isinstance(pointer, list):
                raise ValueError(f"{context}: conferência não corresponde aos vínculos")
            if target_field not in {"id", "sha256"}:
                raise ValueError(f"{context}: tipo de vínculo desconhecido")
            expected_reference = (
                specialized_ids[target]
                if target_field == "id"
                else specialized_hashes[target]
            )
            if not contains_reference(
                json_value(document, pointer, context), expected_reference
            ):
                raise ValueError(f"{context}: vínculo não consta do registro especializado")
            checked_refs.add(target)
        if checked_refs != set(refs):
            raise ValueError(f"{context}: nem todos os vínculos foram conferidos")
        trace_ids.add(trace_id)
        specialized_ids[trace_id] = artifact_id
        specialized_hashes[trace_id] = item["sha256"]
    expected_trace = list(TRACE_KINDS)
    positions = [expected_trace.index(kind) for kind in trace_kinds]
    if positions != sorted(positions) or len(set(trace_kinds)) != len(trace_kinds):
        raise ValueError("A trilha especializada está repetida ou fora de ordem")
    if scope == "integrated" and trace_kinds != expected_trace:
        raise ValueError("A trilha fonte–auditoria está incompleta ou fora de ordem")

    gates = manifest.get("gates")
    gate_stages = {"gates_review", "gates_final"} & seen_stages
    if gate_stages or scope == "integrated":
        if not isinstance(gates, dict):
            raise ValueError("Registro dos gates ausente")
        review = gates.get("review")
        final = gates.get("final")
        if not isinstance(review, dict) or not isinstance(final, dict):
            raise ValueError("Os gates de revisão e conferência final são obrigatórios")
        for field in ("ruleset_id", "ruleset_version", "sha256"):
            if required_text(review, field, "gates de revisão") != required_text(
                final, field, "gates finais"
            ):
                raise ValueError("Revisão e conferência final devem usar o mesmo ruleset e hash")
    elif gates is not None:
        raise ValueError("Consulta pontual sem gates executados não deve declarar regras aplicadas")

    human_choices = manifest.get("human_choices")
    if not isinstance(human_choices, list) or (scope == "integrated" and not human_choices):
        raise ValueError("Escolhas substantivas do percurso integrado devem permanecer visíveis")
    for choice in human_choices:
        if not isinstance(choice, dict) or choice.get("origin") not in {
            "synthetic_fixture",
            "reported_observation",
        }:
            raise ValueError("Escolha sem origem operacional explícita")
        if manifest["synthetic"] and choice.get("origin") != "synthetic_fixture":
            raise ValueError("Caso sintético não pode alegar escolha humana observada")

    observations = manifest.get("observations")
    if not isinstance(observations, dict):
        raise ValueError("Observações de modelos e serviços ausentes")
    for group in ("models", "services"):
        entries = observations.get(group)
        if not isinstance(entries, list):
            raise ValueError(f"Observações de {group} inválidas")
        for entry in entries:
            if not isinstance(entry, dict):
                raise ValueError(f"Observação de {group} inválida")
            required_text(entry, "name", f"observação de {group}")
            required_text(entry, "status", f"observação de {group}")

    return manifest, files


def render_report(manifest: dict[str, Any], files: list[tuple[str, Path]]) -> str:
    lines = [
        "# Relatório do percurso integrado",
        "",
        f"- Estudo: `{manifest['study_id']}`",
        (
            "- Caso: sintético e controlado; não representa manifestação humana real."
            if manifest["synthetic"]
            else "- Caso: registro operacional informado; atribuições não autenticam identidade."
        ),
        f"- Escopo do relatório: `{manifest['scope']}`",
        f"- Arquivos com identidade conferida: {len(files)}",
        "",
        "## Etapas",
        "",
    ]
    for item in manifest["stages"]:
        suffix = f" — {item['reason']}" if item.get("reason") else ""
        lines.append(f"- `{item['id']}`: **{item['status']}**{suffix}")
    lines.extend(["", "## Trilha verificável", ""])
    for item in manifest["trace"]:
        refs = ", ".join(f"`{ref}`" for ref in item.get("refers_to", [])) or "origem"
        lines.append(
            f"- `{item['kind']}` `{item['id']}` → {item['path']} (liga-se a {refs})"
        )
    lines.extend(["", "## Escolhas e pendências", ""])
    for item in manifest["human_choices"]:
        lines.append(f"- {item['text']} (`{item['origin']}`)")
    for item in manifest.get("pending", []):
        lines.append(f"- Pendente: {item}")
    lines.extend(["", "## Modelos e serviços", ""])
    for group, label in (("models", "Modelo"), ("services", "Serviço")):
        for item in manifest["observations"][group]:
            limit = f" — {item['limit']}" if item.get("limit") else ""
            lines.append(f"- {label} `{item['name']}`: `{item['status']}`{limit}")
    lines.extend(
        [
            "",
            "## Limites",
            "",
            *[f"- {item}" for item in manifest.get("limitations", [])],
            "",
            "A conferência valida estrutura, ordem, identidades e hashes. Ela não certifica "
            "apoio semântico, qualidade científica, originalidade, autoria ou aprovação editorial.",
            "",
        ]
    )
    return "\n".join(lines)


def exclusive_write(path: Path, content: str) -> None:
    if path.exists() or path.is_symlink():
        raise ValueError(f"O relatório já existe: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temporary, path)
        except FileExistsError as exc:
            raise ValueError(f"O relatório já existe: {path}") from exc
    finally:
        Path(temporary).unlink(missing_ok=True)


def command_report(args: argparse.Namespace) -> None:
    manifest_path = Path(args.manifest).resolve()
    manifest, files = validate_manifest(manifest_path)
    output = Path(args.output).resolve()
    protected = {manifest_path, *(artifact for _, artifact in files)}
    if output in protected:
        raise ValueError("O relatório não pode sobrescrever o manifesto ou um insumo")
    exclusive_write(output, render_report(manifest, files))
    print(
        json.dumps(
            {
                "valid": True,
                "study_id": manifest["study_id"],
                "stage_count": len(manifest["stages"]),
                "trace_count": len(manifest["trace"]),
                "verified_file_count": len(files),
                "report": str(output),
            },
            ensure_ascii=False,
        )
    )


def add_commands(subparsers: Any) -> None:
    report = subparsers.add_parser(
        "project-report",
        description="Confere referências do percurso integrado e produz relatório legível.",
    )
    report.add_argument("--manifest", required=True)
    report.add_argument("--output", required=True)
    report.set_defaults(handler=command_report)


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description="Confere a trilha integrada de um estudo.")
    commands = root.add_subparsers(dest="command", required=True)
    local = commands.add_parser("report")
    local.add_argument("--manifest", required=True)
    local.add_argument("--output", required=True)
    local.set_defaults(handler=command_report)
    return root


def main(argv: Sequence[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        args.handler(args)
    except (OSError, ValueError) as error:
        print(f"erro: {error}", file=__import__("sys").stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
