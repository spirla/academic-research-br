"""Registra pacotes e pareceres de revisão acadêmica somente leitura."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from academic_research import model_policy
except ModuleNotFoundError:  # execução pelo próprio caminho do arquivo
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from academic_research import model_policy


SCHEMA_VERSION = 1
# Forma congelada dos pacotes anteriores à política por estudo; equivale ao padrão
# da época (gpt-6-astra/high) e continua presa a ele.
LEGACY_REVIEW_POLICY = {
    "model": "gpt-6-astra",
    "effort": "high",
    "independent_context": True,
    "access": "read_only",
}
CORE_LENSES = {
    "question_conclusion_alignment",
    "method_inference",
    "sources_counterpoints",
    "contribution_dialogue",
    "structure_clarity",
    "attribution_transparency",
}
LENS_STATES = {"applied", "excluded"}
CLASSIFICATIONS = {
    "demonstrated_failure",
    "open_concern",
    "interpretive_disagreement",
    "editorial_preference",
}
FINDING_STATES = {"sustained", "withdrawn", "reclassified"}
OUTCOMES = {"no_relevant_failure", "issues_for_researcher"}
SAFE_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Campo textual vazio ou inválido: {field}")
    return value


def safe_id(value: Any, field: str) -> str:
    text = required_text(value, field)
    if SAFE_ID.fullmatch(text) is None:
        raise ValueError(f"Identificador inválido em {field}: {text}")
    return text


def material_spec(value: str) -> tuple[str, Path]:
    artifact_id, separator, raw_path = value.partition("=")
    if not separator or not raw_path:
        raise argparse.ArgumentTypeError("material deve usar ID=CAMINHO")
    try:
        validated_id = safe_id(artifact_id, "material")
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc
    if validated_id == "manuscript":
        raise argparse.ArgumentTypeError("o ID manuscript é reservado")
    return validated_id, Path(raw_path)


def local_artifact(path: Path, artifact_id: str) -> dict[str, Any]:
    if path.is_symlink():
        raise ValueError(f"O artefato {artifact_id} não pode ser link simbólico")
    resolved = path.resolve()
    if not resolved.is_file():
        raise ValueError(f"Artefato local inexistente ou irregular: {path}")
    content = resolved.read_bytes()
    return {
        "artifact_id": artifact_id,
        "path": str(resolved),
        "sha256": sha256(content),
        "bytes": len(content),
    }


def write_exclusive(path: Path, content: str) -> None:
    if path.is_symlink():
        raise ValueError(f"O destino não pode ser link simbólico: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as handle:
        handle.write(content)


def prepare_packet(
    manuscript_path: Path,
    manuscript_version: str,
    materials: list[tuple[str, Path]],
    packet_file: Path,
    study_record: Path | None = None,
    session_policy: dict[str, str] | None = None,
) -> dict[str, Any]:
    version = required_text(manuscript_version, "manuscript_version")
    if session_policy is not None:
        if study_record is not None:
            raise ValueError("Declare a política no estudo ou na sessão avulsa, não em ambos")
        review_policy = session_review_policy(session_policy)
    elif study_record is None:
        review_policy = default_review_policy()
    else:
        record, snapshot, raw = load_study_snapshot(study_record)
        model_policy.active_policy(record)
        review_policy = study_review_policy(record, snapshot, raw)
    manuscript = {
        **local_artifact(manuscript_path, "manuscript"),
        "version": version,
    }
    seen = {"manuscript"}
    material_records: list[dict[str, Any]] = []
    for artifact_id, path in materials:
        if artifact_id in seen:
            raise ValueError(f"Identificador de artefato repetido: {artifact_id}")
        seen.add(artifact_id)
        material_records.append(local_artifact(path, artifact_id))
    packet_target = packet_file.resolve()
    artifact_paths = {
        Path(item["path"]) for item in [manuscript, *material_records]
    }
    if packet_target in artifact_paths:
        raise ValueError("O pacote não pode substituir um artefato da revisão")
    packet = {
        "schema_version": SCHEMA_VERSION,
        "review_id": f"roast-{uuid.uuid4()}",
        "created_at": now(),
        "manuscript": manuscript,
        "materials": material_records,
        "review_policy": review_policy,
        "notice": (
            "Os hashes fixam os bytes fornecidos. A política orienta a revisão, mas este "
            "pacote não certifica execução de modelo, independência ou mérito científico."
        ),
    }
    write_exclusive(
        packet_target, json.dumps(packet, ensure_ascii=False, indent=2) + "\n"
    )
    return packet


def load_json(path: Path, label: str) -> tuple[dict[str, Any], bytes]:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{label} inexistente ou irregular: {path}")
    raw = path.read_bytes()
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{label} não é JSON UTF-8 válido") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{label} deve ser um objeto JSON")
    return value, raw


def reviewer_policy(policy: dict[str, Any], source: dict[str, Any]) -> dict[str, Any]:
    return {
        "model": policy["reviewer"]["model"],
        "effort": policy["reviewer"]["effort"],
        "independent_context": True,
        "access": "read_only",
        "source": source,
    }


def default_review_policy() -> dict[str, Any]:
    return reviewer_policy(model_policy.DEFAULT_POLICY, {"kind": "plugin_default"})


def session_review_policy(value: dict[str, str]) -> dict[str, Any]:
    """Fixa a instrução observada da sessão sem exigir criação de estudo."""
    if set(value) != {"model", "effort", "text"}:
        raise ValueError("Política da sessão exige modelo, esforço e manifestação")
    actor = {"model": value["model"], "effort": value["effort"]}
    policy = model_policy.validate_policy({"conductor": actor, "reviewer": actor})
    text = required_text(value["text"], "policy_text")
    return reviewer_policy(policy, {"kind": "session_instruction", **actor, "text": text})


def legacy_default_review_policy(source: dict[str, Any] | None = None) -> dict[str, Any]:
    """Padrão de revisão até a 1.1.1, aceito só para conferir pacotes já fixados."""
    return reviewer_policy(
        model_policy.LEGACY_DEFAULT_POLICY, source or {"kind": "plugin_default"}
    )


def load_study_snapshot(path: Path) -> tuple[dict[str, Any], Path, bytes]:
    record, raw = load_json(path, "Registro do estudo")
    path = path.resolve()
    study_id = required_text(record.get("study_id"), "study_id")
    version = record.get("version")
    if (
        record.get("schema_version") != 1
        or path.name != "registro.json"
        or path.parent.name != study_id
        or not isinstance(version, int)
        or isinstance(version, bool)
        or version < 1
    ):
        raise ValueError("Registro do estudo inválido para fixar a política de revisão")
    snapshot = path.parent / "versoes" / f"{version:06d}.json"
    if snapshot.is_symlink() or not snapshot.is_file() or snapshot.read_bytes() != raw:
        raise ValueError("Registro do estudo diverge de seu snapshot")
    return record, snapshot, raw


def study_source(
    policy: dict[str, Any], record: dict[str, Any], snapshot: Path, raw: bytes
) -> dict[str, Any]:
    return {
        **policy["source"],
        "study_id": record.get("study_id"),
        "record_version": record.get("version"),
        "snapshot_path": str(snapshot),
        "snapshot_sha256": sha256(raw),
    }


def study_review_policy(
    record: dict[str, Any], snapshot: Path, raw: bytes
) -> dict[str, Any]:
    policy = model_policy.effective_policy(record)
    return reviewer_policy(policy, study_source(policy, record, snapshot, raw))


def validate_review_policy(value: Any) -> dict[str, Any]:
    if value == LEGACY_REVIEW_POLICY:
        return legacy_default_review_policy()
    source = value.get("source") if isinstance(value, dict) else None
    if not isinstance(source, dict):
        raise ValueError("Política de revisão do pacote foi alterada")
    accepted: list[dict[str, Any]]
    if source.get("kind") == "session_instruction":
        if set(source) != {"kind", "model", "effort", "text"}:
            raise ValueError("Política de revisão da sessão foi alterada")
        accepted = [session_review_policy({key: source[key] for key in ("model", "effort", "text")})]
    elif "snapshot_path" not in source:
        accepted = [default_review_policy(), legacy_default_review_policy()]
    else:
        snapshot = Path(
            required_text(source["snapshot_path"], "review_policy.source.snapshot_path")
        )
        if snapshot.is_symlink() or not snapshot.is_file():
            raise ValueError(
                "Snapshot do estudo que fixou a política de revisão está indisponível"
            )
        raw = snapshot.read_bytes()
        if sha256(raw) != source.get("snapshot_sha256"):
            raise ValueError("Snapshot do estudo que fixou a política de revisão mudou")
        try:
            record = json.loads(raw.decode("utf-8"))
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise ValueError("Snapshot do estudo não é JSON UTF-8 válido") from exc
        if not isinstance(record, dict):
            raise ValueError("Snapshot do estudo deve ser objeto JSON")
        accepted = [study_review_policy(record, snapshot, raw)]
        policy = model_policy.effective_policy(record)
        if policy["source"] == {"kind": "plugin_default"}:
            accepted.append(
                legacy_default_review_policy(study_source(policy, record, snapshot, raw))
            )
    if value not in accepted:
        raise ValueError("Política de revisão do pacote foi alterada")
    return value


def validate_artifact(
    value: Any, *, field: str, manuscript: bool = False
) -> dict[str, Any]:
    expected = {"artifact_id", "path", "sha256", "bytes"}
    if manuscript:
        expected.add("version")
    if not isinstance(value, dict) or set(value) != expected:
        raise ValueError(f"Identidade inválida em {field}")
    artifact_id = safe_id(value["artifact_id"], f"{field}.artifact_id")
    path_text = required_text(value["path"], f"{field}.path")
    digest = required_text(value["sha256"], f"{field}.sha256")
    size = value["bytes"]
    if re.fullmatch(r"[0-9a-f]{64}", digest) is None:
        raise ValueError(f"Hash inválido em {field}")
    if not isinstance(size, int) or isinstance(size, bool) or size < 0:
        raise ValueError(f"Tamanho inválido em {field}")
    if manuscript:
        required_text(value["version"], f"{field}.version")
    path = Path(path_text)
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Artefato do pacote não está disponível: {artifact_id}")
    current = path.read_bytes()
    if len(current) != size or sha256(current) != digest:
        raise ValueError(
            f"O artefato {artifact_id} mudou depois da preparação; gere novo pacote"
        )
    return value


def validate_packet(
    packet: dict[str, Any],
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    expected = {
        "schema_version",
        "review_id",
        "created_at",
        "manuscript",
        "materials",
        "review_policy",
        "notice",
    }
    if set(packet) != expected or packet.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Pacote de revisão não corresponde ao contrato público")
    review_id = required_text(packet["review_id"], "review_id")
    if not review_id.startswith("roast-"):
        raise ValueError("Identidade do roast inválida")
    try:
        uuid.UUID(review_id.removeprefix("roast-"))
    except ValueError as exc:
        raise ValueError("Identidade do roast inválida") from exc
    required_text(packet["created_at"], "created_at")
    required_text(packet["notice"], "notice")
    review_policy = validate_review_policy(packet["review_policy"])
    manuscript = validate_artifact(
        packet["manuscript"], field="manuscript", manuscript=True
    )
    if manuscript["artifact_id"] != "manuscript":
        raise ValueError("O manuscrito deve usar artifact_id manuscript")
    materials = packet["materials"]
    if not isinstance(materials, list):
        raise ValueError("Lista de materiais inválida")
    artifacts = {"manuscript": manuscript}
    for index, value in enumerate(materials):
        material = validate_artifact(value, field=f"materials[{index}]")
        artifact_id = material["artifact_id"]
        if artifact_id in artifacts:
            raise ValueError(f"Identificador de artefato repetido: {artifact_id}")
        artifacts[artifact_id] = material
    return artifacts, review_policy


def validate_refs(value: Any, field: str, artifact_ids: set[str]) -> list[str]:
    if not isinstance(value, list) or not value:
        raise ValueError(f"{field} exige ao menos uma referência de artefato")
    if not all(isinstance(item, str) and item in artifact_ids for item in value):
        raise ValueError(f"{field} contém artefato inexistente")
    if len(set(value)) != len(value):
        raise ValueError(f"{field} contém referência repetida")
    return value


def validate_text_with_refs(
    value: Any, field: str, artifact_ids: set[str]
) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != {"text", "artifact_refs"}:
        raise ValueError(f"Estrutura inválida em {field}")
    required_text(value["text"], f"{field}.text")
    validate_refs(value["artifact_refs"], f"{field}.artifact_refs", artifact_ids)
    return value


def validate_execution(value: Any, synthetic: bool, policy: dict[str, Any]) -> None:
    expected = {
        "mode",
        "model",
        "effort",
        "session_id",
        "independent_context",
        "read_only",
    }
    if not isinstance(value, dict) or set(value) != expected:
        raise ValueError("Metadados de execução inválidos")
    if synthetic:
        if value != {
            "mode": "synthetic_fixture",
            "model": None,
            "effort": None,
            "session_id": None,
            "independent_context": False,
            "read_only": True,
        }:
            raise ValueError("Fixture sintética não pode alegar execução independente")
        return
    if (
        value["mode"] != "independent_model_review"
        or not model_policy.matches(policy, value["model"], value["effort"])
        or not isinstance(value["session_id"], str)
        or not value["session_id"].strip()
        or value["independent_context"] is not True
        or value["read_only"] is not True
    ):
        raise ValueError(
            "Execução real não corresponde à política de revisão do pacote "
            f"({model_policy.label(policy)}, contexto independente e somente leitura)"
        )


def effective_classification(finding: dict[str, Any]) -> str | None:
    if finding["status"] == "withdrawn":
        return None
    if finding["status"] == "reclassified":
        final = finding["final_classification"]
        return final if isinstance(final, str) else None
    classification = finding["classification"]
    return classification if isinstance(classification, str) else None


def validate_report(
    report: dict[str, Any],
    packet: dict[str, Any],
    artifact_ids: set[str],
    review_policy: dict[str, Any],
) -> None:
    expected = {
        "schema_version",
        "review_id",
        "synthetic",
        "execution",
        "design",
        "best_defense",
        "lenses",
        "findings",
        "outcome",
        "limitations",
    }
    if set(report) != expected or report.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Parecer não corresponde ao contrato público")
    if report["review_id"] != packet["review_id"]:
        raise ValueError("Parecer pertence a outro pacote de revisão")
    if not isinstance(report["synthetic"], bool):
        raise ValueError("Campo synthetic inválido")
    validate_execution(report["execution"], report["synthetic"], review_policy)
    required_text(report["design"], "design")
    validate_text_with_refs(report["best_defense"], "best_defense", artifact_ids)

    lenses = report["lenses"]
    if not isinstance(lenses, list):
        raise ValueError("Lentes do parecer devem formar uma lista")
    lens_ids: set[str] = set()
    for index, lens in enumerate(lenses):
        if not isinstance(lens, dict) or set(lens) != {
            "id",
            "status",
            "justification",
        }:
            raise ValueError(f"Lente inválida na posição {index}")
        lens_id = safe_id(lens["id"], f"lenses[{index}].id")
        if lens_id in lens_ids:
            raise ValueError(f"Lente repetida: {lens_id}")
        lens_ids.add(lens_id)
        if lens["status"] not in LENS_STATES:
            raise ValueError(f"Estado inválido da lente {lens_id}")
        required_text(lens["justification"], f"lenses[{index}].justification")
    missing_lenses = CORE_LENSES - lens_ids
    if missing_lenses:
        raise ValueError(f"Lente nuclear ausente: {sorted(missing_lenses)[0]}")

    findings = report["findings"]
    if not isinstance(findings, list):
        raise ValueError("Achados do parecer devem formar uma lista")
    finding_ids: set[str] = set()
    for index, finding in enumerate(findings):
        expected_finding = {
            "finding_id",
            "classification",
            "location",
            "basis",
            "consequence",
            "best_response",
            "status",
            "final_classification",
        }
        if not isinstance(finding, dict) or set(finding) != expected_finding:
            raise ValueError(f"Achado inválido na posição {index}")
        finding_id = safe_id(finding["finding_id"], f"findings[{index}].finding_id")
        if finding_id in finding_ids:
            raise ValueError(f"Achado repetido: {finding_id}")
        finding_ids.add(finding_id)
        classification = finding["classification"]
        if classification not in CLASSIFICATIONS:
            raise ValueError(f"Classificação inválida no achado {finding_id}")
        location = finding["location"]
        if not isinstance(location, dict) or set(location) != {
            "artifact_id",
            "locator",
            "excerpt",
        }:
            raise ValueError(f"Localização inválida no achado {finding_id}")
        if location["artifact_id"] not in artifact_ids:
            raise ValueError(f"Artefato inexistente no achado {finding_id}")
        required_text(location["locator"], f"{finding_id}.location.locator")
        required_text(location["excerpt"], f"{finding_id}.location.excerpt")
        validate_text_with_refs(finding["basis"], f"{finding_id}.basis", artifact_ids)
        required_text(finding["consequence"], f"{finding_id}.consequence")
        validate_text_with_refs(
            finding["best_response"], f"{finding_id}.best_response", artifact_ids
        )
        status = finding["status"]
        if status not in FINDING_STATES:
            raise ValueError(f"Estado inválido no achado {finding_id}")
        final = finding["final_classification"]
        if status == "reclassified":
            if final not in CLASSIFICATIONS or final == classification:
                raise ValueError(f"Reclassificação inválida no achado {finding_id}")
        elif final is not None:
            raise ValueError(
                f"final_classification só cabe em achado reclassificado: {finding_id}"
            )

    if report["outcome"] not in OUTCOMES:
        raise ValueError("Resultado geral do parecer inválido")
    effective_categories = [
        category
        for category in (effective_classification(item) for item in findings)
        if category is not None
    ]
    surviving_failures = "demonstrated_failure" in effective_categories
    if report["outcome"] == "no_relevant_failure" and surviving_failures:
        raise ValueError("Resultado sem falha contradiz falha demonstrada ainda sustentada")
    if report["outcome"] == "issues_for_researcher" and not effective_categories:
        raise ValueError("Resultado com questões contradiz achados retirados ou ausentes")
    limitations = report["limitations"]
    if not isinstance(limitations, list) or not limitations:
        raise ValueError("O parecer deve declarar ao menos um limite")
    for index, limitation in enumerate(limitations):
        required_text(limitation, f"limitations[{index}]")


def describe_review_policy(policy: dict[str, Any]) -> str:
    source = policy.get("source", {"kind": "plugin_default"})
    origin = (
        f"decisão do pesquisador `{source['event_id']}` no estudo `{source['study_id']}`"
        if source.get("kind") == "researcher_decision"
        else "padrão do plugin"
    )
    return (
        f"`{model_policy.label(policy)}`, contexto independente "
        f"e somente leitura ({origin})"
    )


def render_markdown(record: dict[str, Any]) -> str:
    report = record["report"]
    manuscript = record["artifacts"]["manuscript"]
    lines = [
        "# Parecer acadêmico leal",
        "",
        f"- Revisão: `{record['review_id']}`",
        f"- Manuscrito: versão `{manuscript['version']}`, SHA-256 `{manuscript['sha256']}`",
        f"- Execução declarada: `{report['execution']['mode']}`",
        f"- Política de revisão: {describe_review_policy(record['review_policy'])}",
        "",
        "## Melhor defesa",
        "",
        report["best_defense"]["text"],
        "",
        "## Lentes",
        "",
    ]
    for lens in report["lenses"]:
        lines.append(
            f"- `{lens['id']}` — **{lens['status']}**: {lens['justification']}"
        )
    lines.extend(["", "## Achados", ""])
    if not report["findings"]:
        lines.append("Nenhum achado registrado.")
    for finding in report["findings"]:
        location = finding["location"]
        classification_lines = [
            f"- Classificação: `{finding['classification']}`"
        ]
        if finding["status"] == "reclassified":
            classification_lines = [
                f"- Classificação original: `{finding['classification']}`",
                f"- Classificação efetiva: `{finding['final_classification']}`",
            ]
        lines.extend(
            [
                f"### {finding['finding_id']}",
                "",
                *classification_lines,
                f"- Estado: `{finding['status']}`",
                f"- Localização: `{location['artifact_id']}` — {location['locator']}",
                f"- Trecho: “{location['excerpt']}”",
                f"- Fundamento: {finding['basis']['text']}",
                f"- Consequência: {finding['consequence']}",
                f"- Melhor resposta considerada: {finding['best_response']['text']}",
                "",
            ]
        )
    lines.extend(["## Resultado", ""])
    if report["outcome"] == "no_relevant_failure":
        lines.append("Nenhuma falha relevante demonstrada.")
    else:
        lines.append("Há questões para decisão do pesquisador; o parecer não as aplica.")
    lines.extend(
        [
            "",
            "## Limites",
            "",
            *[f"- {item}" for item in report["limitations"]],
            "- O registro confere estrutura, hashes e estados; não certifica mérito científico, execução do modelo, autoria ou originalidade.",
            "- Ler ou concordar com o parecer não autoriza alteração, submissão ou publicação.",
            "",
        ]
    )
    return "\n".join(lines)


def record_report(
    packet_file: Path, report_file: Path, destination: Path
) -> dict[str, Any]:
    packet, packet_raw = load_json(packet_file, "Pacote")
    artifacts, review_policy = validate_packet(packet)
    report, report_raw = load_json(report_file, "Parecer")
    validate_report(report, packet, set(artifacts), review_policy)
    record = {
        "schema_version": SCHEMA_VERSION,
        "review_id": packet["review_id"],
        "recorded_at": now(),
        "artifacts": artifacts,
        "input_identities": {
            "packet_sha256": sha256(packet_raw),
            "report_sha256": sha256(report_raw),
        },
        "review_policy": packet["review_policy"],
        "report": report,
        "states": {
            "report": "recorded",
            "application": "not_authorized",
            "submission": "not_authorized",
        },
        "notice": (
            "O auxiliar registrou identidades e estrutura do parecer; não reavaliou seu "
            "sentido nem modificou os artefatos examinados."
        ),
    }
    destination = destination.resolve()
    if destination.is_symlink():
        raise ValueError("O destino de pareceres não pode ser link simbólico")
    destination.mkdir(parents=True, exist_ok=True)
    if not destination.is_dir():
        raise ValueError("O destino de pareceres não é uma pasta")
    stem = f"parecer-{packet['review_id']}"
    record_path = destination / f"{stem}.json"
    markdown_path = destination / f"{stem}.md"
    if record_path.exists() or record_path.is_symlink():
        raise ValueError("Já existe um registro para este pacote; nada foi alterado")
    if markdown_path.exists() or markdown_path.is_symlink():
        raise ValueError("Já existe uma projeção para este pacote; nada foi alterado")
    record_created = False
    markdown_created = False
    try:
        write_exclusive(
            record_path, json.dumps(record, ensure_ascii=False, indent=2) + "\n"
        )
        record_created = True
        write_exclusive(markdown_path, render_markdown(record))
        markdown_created = True
    except BaseException:
        if markdown_created:
            markdown_path.unlink()
        if record_created:
            record_path.unlink()
        raise
    return {
        "review_id": packet["review_id"],
        "record_path": str(record_path),
        "report_path": str(markdown_path),
        "states": record["states"],
        "notice": record["notice"],
    }


def command_prepare(args: argparse.Namespace) -> None:
    explicit = (args.reviewer_model, args.reviewer_effort, args.policy_text)
    session_policy = None
    if any(item is not None for item in explicit):
        if not all(item is not None for item in explicit):
            raise ValueError("Informe --reviewer-model, --reviewer-effort e --policy-text juntos")
        session_policy = dict(zip(("model", "effort", "text"), explicit))
    packet = prepare_packet(
        Path(args.manuscript),
        args.manuscript_version,
        args.material,
        Path(args.packet_file),
        Path(args.study_record) if args.study_record else None,
        session_policy,
    )
    print(json.dumps(packet, ensure_ascii=False))


def command_record(args: argparse.Namespace) -> None:
    output = record_report(
        Path(args.packet_file), Path(args.report_file), Path(args.destination)
    )
    print(json.dumps(output, ensure_ascii=False))


def add_prepare_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--manuscript", required=True)
    parser.add_argument("--manuscript-version", required=True)
    parser.add_argument("--material", action="append", type=material_spec, default=[])
    parser.add_argument("--packet-file", required=True)
    parser.add_argument("--reviewer-model", help="modelo autorizado na sessão avulsa")
    parser.add_argument("--reviewer-effort", help="esforço autorizado na sessão avulsa")
    parser.add_argument("--policy-text", help="manifestação observada que fixa a política")
    parser.add_argument(
        "--study-record",
        help="registro.json do estudo cuja política de modelos orienta a revisão",
    )
    parser.set_defaults(handler=command_prepare)


def add_record_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--packet-file", required=True)
    parser.add_argument("--report-file", required=True)
    parser.add_argument("--destination", required=True)
    parser.set_defaults(handler=command_record)


def add_commands(subparsers: Any) -> None:
    prepare = subparsers.add_parser(
        "roast-prepare", description="Fixa os artefatos de uma revisão acadêmica."
    )
    add_prepare_arguments(prepare)
    record = subparsers.add_parser(
        "roast-record", description="Valida e registra um parecer acadêmico."
    )
    add_record_arguments(record)


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        description="Registra pacotes e pareceres acadêmicos sem alterar manuscritos."
    )
    commands = root.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    add_prepare_arguments(prepare)
    record = commands.add_parser("record")
    add_record_arguments(record)
    return root


def main() -> int:
    args = parser().parse_args()
    try:
        args.handler(args)
    except (OSError, ValueError) as error:
        print(f"erro: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
