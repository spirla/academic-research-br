"""Manifesto e ingestão local dos PDFs escolhidos para um estudo.

O módulo compõe a seleção multibase, a aquisição e o cadastro de fontes já
existentes. Ele não pesquisa, não baixa documentos e não toma decisões de
seleção. A conversão conserva os bytes do PDF e registra seus limites.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Sequence

from academic_research.__main__ import load_record, nonempty_text
from academic_research.federation import digest_json, load_contrast_artifact, load_run
from academic_research.snowball import validate_manifest as validate_snowball_manifest
from academic_research.sources import command_source_add


SCHEMA_VERSION = 1
SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,159}$")
# Vocabulário do módulo mais os rótulos do Unpaywall/OpenAlex (submittedVersion,
# acceptedVersion, publishedVersion). Cada rótulo pertence a uma classe; a
# comparação entre seleção e versão obtida é feita pela classe, nunca pelo rótulo.
VERSION_KIND_CLASSES = {
    "published": "published",
    "publishedVersion": "published",
    "accepted": "accepted",
    "acceptedManuscript": "accepted",
    "acceptedVersion": "accepted",
    "preprint": "preprint",
    "submittedVersion": "preprint",
    "derived": "derived",
    "unspecified": "unspecified",
}
VERSION_KINDS = set(VERSION_KIND_CLASSES)
RESEARCHER_SELECTION_TYPE = "researcher_selection_complement"
QUALITY_FIELDS = ("pagination", "hierarchy", "references", "tables", "formulas", "figures", "ocr")
NOTICE = (
    "O manifesto comprova arquivos, hashes e execuções locais observadas; não "
    "certifica fidelidade da conversão, qualidade científica, apoio semântico, "
    "autoria ou originalidade."
)


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def read_object(path: Path, label: str) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{label} ausente ou inválido: {path}")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{label} deve ser JSON UTF-8 válido: {path}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{label} deve conter um objeto JSON")
    return value


def safe_id(value: Any, field: str) -> str:
    text = value.strip() if isinstance(value, str) else ""
    if not text or SAFE_ID.fullmatch(text) is None:
        raise ValueError(f"Identificador inválido: {field}")
    return text


def inside(root: Path, path: Path, field: str) -> Path:
    resolved_root = root.resolve()
    resolved = path.resolve()
    if resolved != resolved_root and resolved_root not in resolved.parents:
        raise ValueError(f"{field} aponta para fora da pasta do estudo")
    return resolved


def corpus_root(study_directory: Path) -> Path:
    root = study_directory / "corpus"
    if root.is_symlink():
        raise ValueError("A pasta do corpus não pode ser link simbólico")
    root.mkdir(exist_ok=True)
    if not root.is_dir():
        raise ValueError("O destino do corpus não é uma pasta")
    return root


def manifest_path(study_directory: Path) -> Path:
    return corpus_root(study_directory) / "manifest.json"


def unsigned_manifest(value: dict[str, Any]) -> dict[str, Any]:
    unsigned = dict(value)
    unsigned.pop("artifact_sha256", None)
    return unsigned


def save_manifest(path: Path, value: dict[str, Any]) -> None:
    value["updated_at"] = now()
    value["artifact_sha256"] = digest_json(unsigned_manifest(value))
    serialized = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    descriptor, name = tempfile.mkstemp(prefix=".manifest-", dir=path.parent)
    staged = Path(name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(serialized)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(staged, path)
    finally:
        staged.unlink(missing_ok=True)


def load_manifest(study_directory: Path, study_id: str) -> dict[str, Any]:
    path = manifest_path(study_directory)
    value = read_object(path, "manifesto do corpus")
    if value.get("schema_version") != SCHEMA_VERSION or value.get("study_id") != study_id:
        raise ValueError("Identidade ou versão do manifesto do corpus inválida")
    if value.get("artifact_sha256") != digest_json(unsigned_manifest(value)):
        raise ValueError("Manifesto do corpus diverge de seu hash")
    if not isinstance(value.get("items"), list) or not isinstance(value.get("selection_inputs"), list):
        raise ValueError("Estrutura do manifesto do corpus inválida")
    identities: set[tuple[str, str]] = set()
    for item in value["items"]:
        if not isinstance(item, dict):
            raise ValueError("Item inválido no manifesto do corpus")
        identity = (safe_id(item.get("work_id"), "work_id"), safe_id(item.get("version_id"), "version_id"))
        if identity in identities:
            raise ValueError("Obra e versão duplicadas no manifesto do corpus")
        identities.add(identity)
        artifacts = [("pdf", item.get("pdf")), ("markdown", item.get("markdown"))]
        artifacts.extend(("markdown_history", artifact) for artifact in item.get("markdown_history", []))
        artifacts.extend(("pdf_history", artifact) for artifact in item.get("pdf_history", []))
        for field, artifact in artifacts:
            if not isinstance(artifact, dict) or not isinstance(artifact.get("status"), str):
                raise ValueError(f"Estado {field} inválido no manifesto do corpus")
            relative = artifact.get("relative_path")
            digest = artifact.get("sha256")
            if relative is not None:
                target = inside(study_directory, study_directory / str(relative), field)
                if target.is_symlink() or not target.is_file() or sha256_file(target) != digest:
                    raise ValueError(f"Artefato {field} diverge do manifesto: {identity[0]}")
    return value


def normalize_reference(value: Any) -> dict[str, Any]:
    source = value if isinstance(value, dict) else {}
    doi = source.get("doi") if isinstance(source.get("doi"), str) else None
    urls = source.get("publication_urls")
    if not isinstance(urls, list):
        urls = source.get("official_publication_urls")
    if not isinstance(urls, list):
        one_url = source.get("publication_url")
        urls = ([{"url": one_url, "status": source.get("publication_url_status", "pending_verification")}]
                if isinstance(one_url, str) and one_url else [])
    clean_urls: list[dict[str, str]] = []
    for entry in urls:
        if isinstance(entry, dict) and isinstance(entry.get("url"), str) and entry["url"].strip():
            clean_urls.append({
                "url": entry["url"].strip(),
                "status": str(entry.get("status") or "pending_verification"),
                **({"source_id": str(entry["source_id"])} if entry.get("source_id") else {}),
            })
    status = source.get("verification_status")
    doi_value = doi.strip() if isinstance(doi, str) and doi.strip() else None
    confirmed_urls = [
        entry for entry in clean_urls
        if entry["status"] in {"confirmed_official", "confirmed_official_publication", "confirmed_responsible_repository"}
        and urllib.parse.urlsplit(entry["url"]).scheme in {"http", "https"}
        and bool(urllib.parse.urlsplit(entry["url"]).netloc)
    ]
    confirmed = (
        status in {"confirmed_official", "confirmed_official_publication", "confirmed_responsible_repository"}
        and (doi_value is None or doi_value.startswith("10."))
        and bool(confirmed_urls)
        and isinstance(source.get("verification_basis"), str)
        and bool(source["verification_basis"].strip())
    )
    if not confirmed:
        status = "pending_official_reference_verification"
    return {
        "doi": doi_value,
        "official_publication_urls": clean_urls,
        "verification_status": status,
        "verification_basis": source.get("verification_basis") if confirmed else None,
        "rule": "DOI/página da editora ou repositório responsável; origem da cópia é registrada separadamente.",
    }


def pending_item(
    *,
    work_id: str,
    version_id: str,
    selection_origin: str,
    canonical_reference: Any,
    source_reference_ids: list[str],
    title: Optional[str] = None,
    language: Optional[str] = None,
    version_kind: Optional[str] = None,
    priority: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    reference = normalize_reference(canonical_reference)
    pending = ["pdf_acquisition", "markdown_conversion", "source_registration", "conversion_quality_review"]
    if reference["verification_status"] == "pending_official_reference_verification":
        pending.append("official_reference_verification")
    normalized_version_kind = version_kind or "unspecified"
    if normalized_version_kind == "unspecified":
        pending.append("version_identification")
    return {
        "work_id": work_id,
        "version_id": version_id,
        "selection_origin": selection_origin,
        "source_reference_ids": source_reference_ids,
        "selection_basis": None,
        "title": title,
        "language": language,
        "version_kind": normalized_version_kind,
        "version_identification": {
            "status": (
                "pending_attributed_verification"
                if normalized_version_kind == "unspecified"
                else "identified_from_selection"
            ),
            "kind": None if normalized_version_kind == "unspecified" else normalized_version_kind,
            "basis": None if normalized_version_kind == "unspecified" else "Versão informada pela seleção que originou o corpus.",
            "reviewer": None,
            "history": [],
        },
        "priority": priority or {"position": None, "class": None, "justification": "pending_from_selection"},
        "canonical_reference": reference,
        "acquisition": {"status": "pending", "batch_id": None, "document_sha256": None, "download": None, "zotero": None},
        "acquisition_attempts": [],
        "pdf": {"status": "pending", "relative_path": None, "sha256": None, "bytes": None},
        "markdown": {"status": "pending", "relative_path": None, "sha256": None, "conversion_profile_sha256": None},
        "markdown_history": [],
        "conversion_attempts": [],
        "source_registration": {"status": "pending", "source_id": None, "source_sha256": None},
        "source_registration_history": [],
        "reviews": [],
        "quality": pending_quality(),
        "pending": pending,
    }


def pending_quality() -> dict[str, str]:
    return {
        "fidelity": "pending_technical_review",
        "pagination": "pending_conversion",
        "hierarchy": "pending_conversion",
        "references": "pending_conversion",
        "tables": "pending_technical_review",
        "formulas": "pending_technical_review",
        "figures": "pending_technical_review",
        "ocr": "pending_detection",
    }


def version_identification_pending(item: dict[str, Any]) -> bool:
    identification = item.get("version_identification")
    status = identification.get("status") if isinstance(identification, dict) else None
    return item.get("version_kind") == "unspecified" or status in {
        "pending_attributed_verification",
        "confirmation_unavailable_pending",
    }


def ranking_file(study_directory: Path, run_id: str, ranking_id: str) -> Path:
    candidate = study_directory / "federation" / "runs" / run_id / "rankings" / f"{ranking_id}.json"
    inside(study_directory, candidate, "ranking")
    return candidate


def command_init(args: argparse.Namespace) -> None:
    study_directory, _ = load_record(Path(args.workspace).resolve(), args.study)
    _, run = load_run(study_directory, args.run)
    ranking_id = safe_id(args.ranking, "ranking_id")
    ranking_path = ranking_file(study_directory, args.run, ranking_id)
    ranking = read_object(ranking_path, "ordenação")
    if ranking.get("ranking_id") != ranking_id or ranking.get("run_id") != args.run:
        raise ValueError("Ordenação não corresponde à identidade informada")
    if ranking.get("run_sha256") != run["artifact_sha256"]:
        raise ValueError("Ordenação não corresponde ao hash da coleta")
    selected = ranking.get("selected_works")
    if not isinstance(selected, list):
        raise ValueError("Ordenação não expõe selected_works")
    works = {work["work_id"]: work for work in run["works"]}
    items: list[dict[str, Any]] = []
    for selected_work in selected:
        if not isinstance(selected_work, dict) or selected_work.get("selection_status") != "selected":
            raise ValueError("selected_works contém item sem seleção explícita")
        work_id = safe_id(selected_work.get("work_id"), "selected_works.work_id")
        work = works.get(work_id)
        if work is None:
            raise ValueError("Seleção aponta para obra ausente da coleta")
        selected_versions = selected_work.get("selected_version_ids")
        if not isinstance(selected_versions, list) or not selected_versions:
            raise ValueError("Obra selecionada exige selected_version_ids")
        versions = {version["version_id"]: version for version in work["versions"]}
        for raw_version_id in selected_versions:
            version_id = safe_id(raw_version_id, "selected_version_ids")
            version = versions.get(version_id)
            if version is None:
                raise ValueError("Seleção aponta para versão ausente da coleta")
            items.append(pending_item(
                work_id=work_id,
                version_id=version_id,
                selection_origin="initial_ranking",
                canonical_reference=work.get("canonical_reference"),
                source_reference_ids=list(version.get("occurrence_ids", [])),
                title=(work.get("titles_observed") or [None])[0],
                language=version.get("publication_language"),
                version_kind=version.get("version_kind"),
                priority={
                    "position": selected_work.get("position"),
                    "class": selected_work.get("priority"),
                    "justification": selected_work.get("comparative_justification"),
                },
            ))
    path = manifest_path(study_directory)
    ranking_sha = sha256_file(ranking_path)
    if path.exists():
        existing = load_manifest(study_directory, args.study)
        base = existing.get("base_selection", {})
        if base.get("run_id") != args.run or base.get("ranking_sha256") != ranking_sha:
            raise ValueError("O corpus existente pertence a outra seleção congelada")
        print(json.dumps({"created": False, "manifest": existing}, ensure_ascii=False))
        return
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "study_id": args.study,
        "created_at": now(),
        "updated_at": now(),
        "base_selection": {
            "run_id": args.run,
            "run_sha256": run["artifact_sha256"],
            "ranking_id": ranking_id,
            "ranking_sha256": ranking_sha,
            "ranking_relative_path": ranking_path.relative_to(study_directory).as_posix(),
        },
        "selection_inputs": [{
            "kind": "initial_ranking",
            "relative_path": ranking_path.relative_to(study_directory).as_posix(),
            "sha256": ranking_sha,
            "selected_item_count": len(items),
            "crawl_action": "none",
        }],
        "items": items,
        "status": "incomplete",
        "counts": {},
        "notice": NOTICE,
    }
    refresh_status(manifest)
    save_manifest(path, manifest)
    print(json.dumps({"created": True, "manifest": manifest}, ensure_ascii=False))


def validate_snowball(path: Path, manifest: dict[str, Any], study_directory: Path) -> dict[str, Any]:
    value = validate_snowball_manifest(
        path,
        directory=study_directory,
        expected_study_id=manifest["study_id"],
        expected_run_id=manifest["base_selection"]["run_id"],
        expected_run_sha256=manifest["base_selection"]["run_sha256"],
    )
    ranking = value.get("ranking")
    if not isinstance(ranking, dict) or ranking.get("ranking_id") != manifest["base_selection"]["ranking_id"] or ranking.get("sha256") != manifest["base_selection"]["ranking_sha256"]:
        raise ValueError("Snowball não corresponde à seleção inicial congelada")
    if not isinstance(value.get("selected_works"), list) or not isinstance(value.get("not_expanded_work_ids"), list):
        raise ValueError("Snowball não expõe seleção e limite de expansão")
    return value


def command_additions(args: argparse.Namespace) -> None:
    study_directory, record = load_record(Path(args.workspace).resolve(), args.study)
    manifest = load_manifest(study_directory, args.study)
    if args.researcher_selection:
        added = add_researcher_selections(
            manifest,
            study_directory,
            record,
            Path(args.researcher_selection).absolute(),
        )
    elif args.snowball_manifest:
        added = add_snowball_selections(
            manifest,
            study_directory,
            Path(args.snowball_manifest).resolve(),
        )
    else:
        added = add_consensus_selections(
            manifest,
            study_directory,
            Path(args.consensus_contrast).resolve(),
        )
    refresh_status(manifest)
    save_manifest(manifest_path(study_directory), manifest)
    print(json.dumps({"added": added, "manifest": manifest}, ensure_ascii=False))


def add_snowball_selections(
    manifest: dict[str, Any], study_directory: Path, path: Path
) -> int:
    snowball = validate_snowball(path, manifest, study_directory)
    not_expanded = set(snowball["not_expanded_work_ids"])
    existing = {(item["work_id"], item["version_id"]) for item in manifest["items"]}
    added = 0
    for selected in snowball["selected_works"]:
        if not isinstance(selected, dict):
            raise ValueError("Seleção do snowball inválida")
        work_id = safe_id(selected.get("work_id"), "snowball.selected_works.work_id")
        origin = selected.get("selection_origin")
        if origin not in {"initial_ranking", "snowball_complement"}:
            raise ValueError("Origem de seleção do snowball inválida")
        if origin == "snowball_complement" and work_id not in not_expanded:
            raise ValueError("Complemento não registra a proibição de recrawl")
        versions = selected.get("selected_version_ids")
        refs = selected.get("source_reference_ids")
        if not isinstance(versions, list) or not versions or not isinstance(refs, list):
            raise ValueError("Seleção do snowball não informa versões e referências")
        for raw_version_id in versions:
            version_id = safe_id(raw_version_id, "snowball.selected_version_ids")
            identity = (work_id, version_id)
            if identity in existing:
                continue
            manifest["items"].append(pending_item(
                work_id=work_id,
                version_id=version_id,
                selection_origin=origin,
                canonical_reference=selected.get("canonical_reference"),
                source_reference_ids=[str(item) for item in refs],
                title=selected.get("title") if isinstance(selected.get("title"), str) else None,
                language=selected.get("publication_language") if isinstance(selected.get("publication_language"), str) else None,
                version_kind=selected.get("version_kind") if isinstance(selected.get("version_kind"), str) else None,
                priority=(
                    selected["priority"]
                    if isinstance(selected.get("priority"), dict)
                    else {
                        "position": selected.get("position"),
                        "class": selected.get("priority"),
                        "justification": selected.get("selection_reason") or selected.get("comparative_justification") or "pending_from_selection",
                    }
                ),
            ))
            manifest["items"][-1]["selection_basis"] = (
                selected.get("selection_assessment")
                or selected.get("selection_basis")
                or selected.get("selection_reason")
            )
            existing.add(identity)
            added += 1
    receipt = {
        "kind": "snowball_selected_additions",
        "relative_path": path.relative_to(study_directory).as_posix(),
        "sha256": sha256_file(path),
        "artifact_sha256": snowball["artifact_sha256"],
        "snowball_id": snowball.get("snowball_id"),
        "layer_count": 1,
        "selected_item_count": len(snowball["selected_works"]),
        "added_version_count": added,
        "crawl_action": "none_complements_not_expanded",
    }
    if not any(item.get("sha256") == receipt["sha256"] for item in manifest["selection_inputs"]):
        manifest["selection_inputs"].append(receipt)
    return added


def add_consensus_selections(
    manifest: dict[str, Any], study_directory: Path, path: Path
) -> int:
    base = manifest["base_selection"]
    contrast = load_contrast_artifact(
        path,
        directory=study_directory,
        expected_study_id=manifest["study_id"],
        expected_run_id=base["run_id"],
        expected_run_sha256=base["run_sha256"],
    )
    snowball_reference = contrast.get("snowball")
    if not isinstance(snowball_reference, dict) or not isinstance(
        snowball_reference.get("artifact_path"), str
    ):
        raise ValueError("Contraste não conserva o manifesto de snowball")
    validated_snowball = validate_snowball(
        Path(snowball_reference["artifact_path"]).resolve(),
        manifest,
        study_directory,
    )
    if validated_snowball.get("artifact_sha256") != contrast.get(
        "snowball_manifest", {}
    ).get("artifact_sha256"):
        raise ValueError("Contraste e corpus divergem no snowball validado")
    selected = contrast.get("selected_exclusive_works")
    if not isinstance(selected, list):
        raise ValueError("Contraste não expõe seleção suplementar validada")
    existing = {(item["work_id"], item["version_id"]) for item in manifest["items"]}
    existing_work_ids = {item["work_id"] for item in manifest["items"]}
    added = 0
    for work in selected:
        work_id = safe_id(work.get("work_id"), "consensus.selected.work_id")
        versions = {
            version["version_id"]: version
            for version in work.get("versions", [])
            if isinstance(version, dict) and isinstance(version.get("version_id"), str)
        }
        selected_version_ids = [
            safe_id(raw_version_id, "consensus.selected.version_id")
            for raw_version_id in work.get("selected_version_ids", [])
        ]
        existing_versions = {
            version_id for current_work_id, version_id in existing if current_work_id == work_id
        }
        if work_id in existing_work_ids:
            if set(selected_version_ids).issubset(existing_versions):
                continue
            raise ValueError("Exclusivo do Consensus duplica obra já presente no corpus")
        for version_id in selected_version_ids:
            version = versions.get(version_id)
            if version is None:
                raise ValueError("Seleção Consensus aponta para versão não reconciliada")
            identity = (work_id, version_id)
            if identity in existing:
                continue
            item = pending_item(
                work_id=work_id,
                version_id=version_id,
                selection_origin="consensus_complement",
                canonical_reference=work.get("canonical_reference"),
                source_reference_ids=[str(entry) for entry in work.get("source_reference_ids", [])],
                title=(work.get("titles_observed") or [None])[0],
                language=version.get("publication_language"),
                version_kind=version.get("version_kind"),
                priority=work.get("priority"),
            )
            item["selection_basis"] = work.get("selection_assessment")
            item["crawl_boundary"] = "not_seeded_not_expanded_after_one_layer"
            manifest["items"].append(item)
            existing.add(identity)
            added += 1
        existing_work_ids.add(work_id)
    receipt = {
        "kind": "consensus_selected_additions",
        "relative_path": path.relative_to(study_directory).as_posix(),
        "sha256": sha256_file(path),
        "artifact_sha256": contrast["artifact_sha256"],
        "contrast_id": contrast["contrast_id"],
        "run_id": contrast["run_id"],
        "run_sha256": contrast["run_sha256"],
        "snowball_artifact_sha256": contrast["snowball_manifest"]["artifact_sha256"],
        "selected_work_count": len(selected),
        "added_version_count": added,
        "crawl_action": "none_after_one_layer_no_seed_promotion",
    }
    if not any(entry.get("sha256") == receipt["sha256"] for entry in manifest["selection_inputs"]):
        manifest["selection_inputs"].append(receipt)
    return added


def version_kind_class(value: Any) -> Optional[str]:
    return VERSION_KIND_CLASSES.get(value) if isinstance(value, str) else None


def human_response_event(record: dict[str, Any], event_id: Any, field: str) -> dict[str, Any]:
    """Confere que a decisão aponta para resposta humana existente no registro do estudo."""
    if not isinstance(event_id, str) or not event_id.strip():
        raise ValueError(f"{field} ausente: a decisão do pesquisador exige o id de um evento human_response")
    matches = [event for event in record.get("events", []) if isinstance(event, dict) and event.get("id") == event_id]
    if not matches:
        raise ValueError(f"{field} aponta para evento inexistente no registro do estudo: {event_id}")
    if matches[0].get("kind") != "human_response":
        raise ValueError(
            f"{field} aponta para evento {event_id} do tipo {matches[0].get('kind')!r}; exige-se human_response"
        )
    return matches[0]


def question_event(record: dict[str, Any], decision: dict[str, Any], question_id: Any, field: str) -> None:
    if question_id is None:
        return
    matches = [event for event in record.get("events", []) if isinstance(event, dict) and event.get("id") == question_id]
    if not matches or matches[0].get("kind") != "assistant_question":
        raise ValueError(f"{field} não aponta para pergunta registrada no estudo: {question_id}")
    if decision.get("reply_to") not in {None, question_id}:
        raise ValueError(f"{field} diverge da pergunta a que a resposta {decision.get('id')} se refere")


def require_keys(value: Any, required: set[str], optional: set[str], label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{label} deve ser objeto JSON")
    missing = required - set(value)
    unexpected = set(value) - required - optional
    if missing:
        raise ValueError(f"{label} sem campos obrigatórios: {', '.join(sorted(missing))}")
    if unexpected:
        raise ValueError(f"{label} com campos fora do contrato: {', '.join(sorted(unexpected))}")
    return value


def required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Campo obrigatório vazio: {field}")
    return value.strip()


def optional_text(value: Any, field: str) -> Optional[str]:
    if value is None:
        return None
    return required_text(value, field)


def decided_on(value: Any, field: str) -> str:
    text = required_text(value, field)
    try:
        datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Data inválida em {field}: {text}") from exc
    return text


def batch_identity(record: dict[str, Any], entry: Any, field: str) -> dict[str, str]:
    identity = require_keys(entry, {"batch_id", "work_id", "version_key"}, set(), field)
    batch_id = required_text(identity["batch_id"], f"{field}.batch_id")
    work_id = safe_id(identity["work_id"], f"{field}.work_id")
    version_key = safe_id(identity["version_key"], f"{field}.version_key")
    batches = [
        batch for batch in record.get("acquisition_batches") or []
        if isinstance(batch, dict) and batch.get("batch_id") == batch_id
    ]
    if len(batches) != 1:
        raise ValueError(f"{field} aponta para lote de aquisição inexistente ou ambíguo: {batch_id}")
    if not any(
        isinstance(work, dict) and work.get("work_id") == work_id and work.get("version_key") == version_key
        for work in batches[0].get("works") or []
    ):
        raise ValueError(f"{field}: o lote {batch_id} não contém {work_id}/{version_key}")
    return {"batch_id": batch_id, "work_id": work_id, "version_key": version_key}


def source_ids(study_directory: Path, value: Any, field: str) -> list[str]:
    if not isinstance(value, list):
        raise ValueError(f"{field} deve ser lista")
    result: list[str] = []
    for raw in value:
        source_id = safe_id(raw, field)
        metadata = study_directory / "fontes" / source_id / "metadata.json"
        if metadata.is_symlink() or not metadata.is_file():
            raise ValueError(f"{field} aponta para fonte não cadastrada no estudo: {source_id}")
        result.append(source_id)
    return result


def normalized_doi(value: Any) -> Optional[str]:
    return value.strip().lower() if isinstance(value, str) and value.strip() else None


def load_researcher_selection(
    path: Path, manifest: dict[str, Any], study_directory: Path, record: dict[str, Any]
) -> dict[str, Any]:
    """Valida o artefato de seleção por decisão do pesquisador contra o corpus congelado."""
    base = manifest["base_selection"]
    expected_root = study_directory / "federation" / "runs" / base["run_id"] / "selections"
    if path.is_symlink() or not path.is_file() or path.suffix != ".json" or path.resolve().parent != expected_root.resolve():
        raise ValueError(
            "Seleção do pesquisador deve ser arquivo .json em "
            f"federation/runs/{base['run_id']}/selections/ da execução congelada do corpus"
        )
    artifact = read_object(path, "seleção do pesquisador")
    unsigned = dict(artifact)
    declared_hash = unsigned.pop("artifact_sha256", None)
    if declared_hash != digest_json(unsigned):
        raise ValueError("Seleção do pesquisador diverge de seu hash (artifact_sha256); o artefato foi alterado depois de assinado")
    require_keys(
        artifact,
        {
            "schema_version", "artifact_type", "artifact_version", "previous_artifact_sha256", "study_id",
            "run_id", "run_sha256", "ranking", "frozen_selection_inputs", "frozen_selection_rewritten",
            "crawl_action", "selected_works", "excluded", "recorded_at", "recorded_by", "artifact_sha256",
        },
        {"version_decisions", "manifest_link", "notice"},
        "Seleção do pesquisador",
    )
    if artifact["schema_version"] != 1 or artifact["artifact_type"] != RESEARCHER_SELECTION_TYPE:
        raise ValueError(f"Tipo de artefato inválido: esperado {RESEARCHER_SELECTION_TYPE} com schema_version 1")
    version = artifact["artifact_version"]
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise ValueError("artifact_version deve ser inteiro positivo")
    previous = artifact["previous_artifact_sha256"]
    if version == 1 and previous is not None:
        raise ValueError("artifact_version 1 não aponta para artefato anterior")
    if version > 1 and not (isinstance(previous, str) and re.fullmatch(r"[0-9a-f]{64}", previous)):
        raise ValueError("artifact_version posterior à 1 exige previous_artifact_sha256")
    if artifact["study_id"] != manifest["study_id"]:
        raise ValueError("Seleção do pesquisador pertence a outro estudo")
    if artifact["run_id"] != base["run_id"] or artifact["run_sha256"] != base["run_sha256"]:
        raise ValueError("Seleção do pesquisador diverge da execução congelada do corpus (run_id/run_sha256)")
    _, run = load_run(study_directory, base["run_id"])
    if run["artifact_sha256"] != base["run_sha256"]:
        raise ValueError("Execução multibase atual diverge do hash congelado no corpus")
    ranking = require_keys(artifact["ranking"], {"ranking_id", "sha256"}, set(), "ranking")
    if ranking["ranking_id"] != base["ranking_id"] or ranking["sha256"] != base["ranking_sha256"]:
        raise ValueError("Seleção do pesquisador diverge da ordenação congelada do corpus (ranking_id/sha256)")
    if artifact["frozen_selection_rewritten"] is not False:
        raise ValueError("Seleção do pesquisador não pode reescrever a seleção congelada")
    if artifact["crawl_action"] != "none":
        raise ValueError("Seleção do pesquisador não abre coleta nem camada de snowball (crawl_action deve ser none)")
    required_text(artifact["recorded_at"], "recorded_at")
    required_text(artifact["recorded_by"], "recorded_by")

    inputs = artifact["frozen_selection_inputs"]
    if not isinstance(inputs, list) or not inputs:
        raise ValueError("frozen_selection_inputs deve listar as entradas congeladas conferidas")
    manifest_inputs = {(entry.get("kind"), entry.get("relative_path"), entry.get("sha256")) for entry in manifest["selection_inputs"]}
    kinds: set[str] = set()
    for index, raw_input in enumerate(inputs):
        entry = require_keys(raw_input, {"kind", "relative_path", "sha256"}, set(), f"frozen_selection_inputs[{index}]")
        if (entry["kind"], entry["relative_path"], entry["sha256"]) not in manifest_inputs:
            raise ValueError(f"Entrada congelada não consta do manifesto do corpus: {entry['relative_path']}")
        target = inside(study_directory, study_directory / str(entry["relative_path"]), "frozen_selection_inputs")
        if target.is_symlink() or not target.is_file() or sha256_file(target) != entry["sha256"]:
            raise ValueError(f"Entrada congelada diverge do hash registrado: {entry['relative_path']}")
        kinds.add(str(entry["kind"]))
    if "initial_ranking" not in kinds:
        raise ValueError("frozen_selection_inputs deve incluir a ordenação inicial congelada")

    run_works = {work["work_id"]: work for work in run["works"]}
    selected = artifact["selected_works"]
    if not isinstance(selected, list):
        raise ValueError("selected_works deve ser lista")
    seen: set[str] = set()
    for index, raw_work in enumerate(selected):
        label = f"selected_works[{index}]"
        work = require_keys(
            raw_work,
            {
                "work_id", "selected_version_ids", "selection_origin", "selection_status", "title", "document_kind",
                "publication_language", "version_kind", "canonical_reference", "selection_basis",
                "acquisition_identities", "full_text_source_ids", "other_source_ids", "acquisition_status",
            },
            {"title_metadata_source"},
            label,
        )
        work_id = safe_id(work["work_id"], f"{label}.work_id")
        if work_id in seen:
            raise ValueError(f"Obra repetida na seleção do pesquisador: {work_id}")
        seen.add(work_id)
        if work["selection_origin"] != "researcher_decision" or work["selection_status"] != "selected":
            raise ValueError(f"{label} exige selection_origin researcher_decision e selection_status selected")
        versions = work["selected_version_ids"]
        if not isinstance(versions, list) or not versions:
            raise ValueError(f"{label} exige selected_version_ids")
        for raw_version in versions:
            version_id = safe_id(raw_version, f"{label}.selected_version_ids")
            if work_id in run_works and version_id not in {v["version_id"] for v in run_works[work_id]["versions"]}:
                raise ValueError(f"{label}: obra presente na coleta com versão ausente dela: {version_id}")
        if len(set(versions)) != len(versions):
            raise ValueError(f"{label}: versão repetida")
        required_text(work["title"], f"{label}.title")
        required_text(work["document_kind"], f"{label}.document_kind")
        required_text(work["publication_language"], f"{label}.publication_language")
        if work["version_kind"] not in VERSION_KINDS:
            raise ValueError(f"{label}: tipo de versão inválido {work['version_kind']!r}; aceitos: {', '.join(sorted(VERSION_KINDS))}")
        reference = require_keys(
            work["canonical_reference"], {"doi", "official_url", "other_identifier", "verification_status"}, set(),
            f"{label}.canonical_reference",
        )
        doi = optional_text(reference["doi"], f"{label}.canonical_reference.doi")
        if doi is not None and not doi.startswith("10."):
            raise ValueError(f"{label}: DOI inválido {doi}")
        url = optional_text(reference["official_url"], f"{label}.canonical_reference.official_url")
        if url is not None and urllib.parse.urlsplit(url).scheme not in {"http", "https"}:
            raise ValueError(f"{label}: official_url deve ser http(s)")
        optional_text(reference["other_identifier"], f"{label}.canonical_reference.other_identifier")
        if doi is None and url is None and reference["other_identifier"] is None:
            raise ValueError(f"{label}: identidade explícita exige DOI, URL oficial ou outro identificador")
        basis = require_keys(
            work["selection_basis"], {"decision_event_id", "decided_by", "decided_on"}, {"question_event_id"},
            f"{label}.selection_basis",
        )
        decision = human_response_event(record, basis["decision_event_id"], f"{label}.selection_basis.decision_event_id")
        question_event(record, decision, basis.get("question_event_id"), f"{label}.selection_basis.question_event_id")
        required_text(basis["decided_by"], f"{label}.selection_basis.decided_by")
        decided_on(basis["decided_on"], f"{label}.selection_basis.decided_on")
        identities = work["acquisition_identities"]
        if not isinstance(identities, list):
            raise ValueError(f"{label}.acquisition_identities deve ser lista")
        for position, identity in enumerate(identities):
            batch_identity(record, identity, f"{label}.acquisition_identities[{position}]")
        source_ids(study_directory, work["full_text_source_ids"], f"{label}.full_text_source_ids")
        source_ids(study_directory, work["other_source_ids"], f"{label}.other_source_ids")
        if work["acquisition_status"] not in {"pdf_obtained", "pending_pdf"}:
            raise ValueError(f"{label}.acquisition_status deve ser pdf_obtained ou pending_pdf")
        if work["acquisition_status"] == "pending_pdf" and (identities or work["full_text_source_ids"]):
            raise ValueError(f"{label}: obra pendente de PDF não pode declarar aquisição ou texto integral")

    excluded = artifact["excluded"]
    if not isinstance(excluded, list):
        raise ValueError("excluded deve ser lista")
    manifest_work_ids = {item["work_id"] for item in manifest["items"]}
    excluded_ids: set[str] = set()
    for index, raw_exclusion in enumerate(excluded):
        label = f"excluded[{index}]"
        exclusion = require_keys(
            raw_exclusion, {"work_id", "decision", "decision_event_id", "decided_by", "decided_on"}, {"note"}, label
        )
        work_id = safe_id(exclusion["work_id"], f"{label}.work_id")
        if work_id in seen:
            raise ValueError(f"Obra ao mesmo tempo selecionada e excluída: {work_id}")
        if work_id in manifest_work_ids:
            raise ValueError(
                f"Exclusão não retira obra já presente no corpus congelado: {work_id}; a seleção congelada não é reescrita"
            )
        if work_id in excluded_ids:
            raise ValueError(f"Exclusão repetida: {work_id}")
        excluded_ids.add(work_id)
        required_text(exclusion["decision"], f"{label}.decision")
        human_response_event(record, exclusion["decision_event_id"], f"{label}.decision_event_id")
        required_text(exclusion["decided_by"], f"{label}.decided_by")
        decided_on(exclusion["decided_on"], f"{label}.decided_on")
        optional_text(exclusion.get("note"), f"{label}.note")

    decisions = artifact.get("version_decisions", [])
    if not isinstance(decisions, list):
        raise ValueError("version_decisions deve ser lista")
    for index, raw_decision in enumerate(decisions):
        label = f"version_decisions[{index}]"
        entry = require_keys(
            raw_decision, {"frozen_selection", "decision"},
            {"citekey", "inclusion_decision_event_id", "acquisition_identities", "full_text_source_ids", "manifest_link_status"},
            label,
        )
        frozen = require_keys(
            entry["frozen_selection"], {"work_id", "version_id", "version_kind_in_selection"}, {"origin"},
            f"{label}.frozen_selection",
        )
        item = find_item(
            manifest, safe_id(frozen["work_id"], f"{label}.work_id"), safe_id(frozen["version_id"], f"{label}.version_id")
        )
        if frozen["version_kind_in_selection"] != item.get("version_kind_selected", item.get("version_kind")):
            raise ValueError(f"{label}: version_kind_in_selection diverge do tipo registrado na seleção congelada")
        if frozen.get("origin") not in {None, item.get("selection_origin")}:
            raise ValueError(f"{label}: origem diverge da seleção congelada")
        decision = require_keys(
            entry["decision"], {"obtained_version_valid", "basis", "decision_event_id", "decided_by", "decided_on"},
            {"question_event_id"}, f"{label}.decision",
        )
        if version_kind_class(decision["obtained_version_valid"]) in {None, "unspecified"}:
            raise ValueError(f"{label}: obtained_version_valid deve identificar publicada, aceita, preprint ou derivada")
        required_text(decision["basis"], f"{label}.decision.basis")
        answer = human_response_event(record, decision["decision_event_id"], f"{label}.decision.decision_event_id")
        question_event(record, answer, decision.get("question_event_id"), f"{label}.decision.question_event_id")
        required_text(decision["decided_by"], f"{label}.decision.decided_by")
        decided_on(decision["decided_on"], f"{label}.decision.decided_on")
        if entry.get("inclusion_decision_event_id") is not None:
            human_response_event(record, entry["inclusion_decision_event_id"], f"{label}.inclusion_decision_event_id")
        for position, identity in enumerate(entry.get("acquisition_identities") or []):
            batch_identity(record, identity, f"{label}.acquisition_identities[{position}]")
        source_ids(study_directory, entry.get("full_text_source_ids") or [], f"{label}.full_text_source_ids")
    return artifact


def add_researcher_selections(
    manifest: dict[str, Any], study_directory: Path, record: dict[str, Any], path: Path
) -> int:
    artifact = load_researcher_selection(path, manifest, study_directory, record)
    relative_path = path.resolve().relative_to(study_directory.resolve()).as_posix()
    file_sha = sha256_file(path)
    if any(entry.get("sha256") == file_sha for entry in manifest["selection_inputs"]):
        return 0
    previous = artifact["previous_artifact_sha256"]
    if previous is not None and not any(
        entry.get("kind") == "researcher_selection_additions" and entry.get("artifact_sha256") == previous
        for entry in manifest["selection_inputs"]
    ):
        raise ValueError("previous_artifact_sha256 não corresponde a seleção do pesquisador já aplicada ao corpus")
    existing = {(item["work_id"], item["version_id"]): item for item in manifest["items"]}
    by_work: dict[str, list[dict[str, Any]]] = {}
    for item in manifest["items"]:
        by_work.setdefault(item["work_id"], []).append(item)
    dois = {
        normalized_doi(item["canonical_reference"].get("doi")): item
        for item in manifest["items"] if normalized_doi(item["canonical_reference"].get("doi"))
    }

    def carried_over(item: dict[str, Any]) -> bool:
        return (
            previous is not None
            and item.get("selection_origin") == "researcher_decision"
            and (item.get("researcher_selection") or {}).get("artifact_sha256") == previous
        )

    staged: list[dict[str, Any]] = []
    for work in artifact["selected_works"]:
        work_id = work["work_id"]
        current = by_work.get(work_id, [])
        if current and not all(carried_over(item) for item in current):
            raise ValueError(
                f"Obra da seleção do pesquisador já consta do corpus: {work_id} "
                f"(origem {current[0].get('selection_origin')})"
            )
        doi = normalized_doi(work["canonical_reference"]["doi"])
        if doi in dois and dois[doi]["work_id"] != work_id:
            raise ValueError(
                f"Obra da seleção do pesquisador duplica pelo DOI {doi} a obra {dois[doi]['work_id']} já presente no corpus"
            )
        for identity in work["acquisition_identities"]:
            twin = existing.get((identity["work_id"], identity["version_key"]))
            if twin is not None and twin["work_id"] != work_id:
                raise ValueError(
                    f"Identidade de aquisição {identity['work_id']}/{identity['version_key']} já pertence à obra "
                    f"{twin['work_id']} do corpus"
                )
        reference = work["canonical_reference"]
        for version_id in work["selected_version_ids"]:
            if (work_id, version_id) in existing:
                continue
            item = pending_item(
                work_id=work_id,
                version_id=version_id,
                selection_origin="researcher_decision",
                canonical_reference={
                    "doi": reference["doi"],
                    "publication_urls": (
                        [{"url": reference["official_url"], "status": "pending_verification"}]
                        if reference["official_url"] else []
                    ),
                    "verification_status": "pending_official_reference_verification",
                },
                source_reference_ids=[],
                title=work["title"].strip(),
                language=work["publication_language"].strip(),
                version_kind=work["version_kind"],
                priority={
                    "position": None,
                    "class": "researcher_decision",
                    "justification": f"Decisão do pesquisador ({work['selection_basis']['decision_event_id']}).",
                },
            )
            item["selection_basis"] = dict(work["selection_basis"])
            item["document_kind"] = work["document_kind"].strip()
            item["identifiers"] = {
                "doi": reference["doi"],
                "official_url": reference["official_url"],
                "other_identifier": reference["other_identifier"],
            }
            item["acquisition_identities"] = [dict(identity) for identity in work["acquisition_identities"]]
            item["related_source_ids"] = {
                "full_text": list(work["full_text_source_ids"]),
                "other": list(work["other_source_ids"]),
            }
            item["declared_acquisition_status"] = work["acquisition_status"]
            item["researcher_selection"] = {
                "artifact_sha256": artifact["artifact_sha256"],
                "artifact_version": artifact["artifact_version"],
                "relative_path": relative_path,
            }
            item["crawl_boundary"] = "not_seeded_not_expanded_researcher_decision"
            staged.append(item)
            existing[(work_id, version_id)] = item
    recorded_decisions: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for entry in artifact.get("version_decisions", []):
        frozen = entry["frozen_selection"]
        item = find_item(manifest, frozen["work_id"], frozen["version_id"])
        decision = entry["decision"]
        recorded = {
            "artifact_sha256": artifact["artifact_sha256"],
            "relative_path": relative_path,
            "selection_kind": frozen["version_kind_in_selection"],
            "obtained_kind": decision["obtained_version_valid"],
            "basis": decision["basis"].strip(),
            "decision_event_id": decision["decision_event_id"],
            "question_event_id": decision.get("question_event_id"),
            "decided_by": decision["decided_by"],
            "decided_on": decision["decided_on"],
            "acquisition_identities": [dict(identity) for identity in entry.get("acquisition_identities") or []],
            "status": "recorded_applies_at_ingest",
        }
        recorded_decisions.append((item, recorded))
    # Só grava depois de validar tudo: uma recusa não deixa o manifesto parcialmente alterado.
    manifest["items"].extend(staged)
    for item, recorded in recorded_decisions:
        item.setdefault("researcher_version_decisions", []).append(recorded)
        known = {(identity.get("batch_id"), identity.get("work_id"), identity.get("version_key")) for identity in item.get("acquisition_identities", [])}
        for identity in recorded["acquisition_identities"]:
            if (identity["batch_id"], identity["work_id"], identity["version_key"]) not in known:
                item.setdefault("acquisition_identities", []).append(identity)
    manifest["selection_inputs"].append({
        "kind": "researcher_selection_additions",
        "relative_path": relative_path,
        "sha256": file_sha,
        "artifact_sha256": artifact["artifact_sha256"],
        "artifact_version": artifact["artifact_version"],
        "previous_artifact_sha256": previous,
        "selected_work_count": len(artifact["selected_works"]),
        "added_version_count": len(staged),
        "pending_pdf_work_ids": [
            work["work_id"] for work in artifact["selected_works"] if work["acquisition_status"] == "pending_pdf"
        ],
        "excluded": [
            {
                "work_id": exclusion["work_id"],
                "decision": exclusion["decision"],
                "decision_event_id": exclusion["decision_event_id"],
                "note": exclusion.get("note"),
                "status": "documented_not_added",
            }
            for exclusion in artifact["excluded"]
        ],
        "version_decisions": [
            {"work_id": item["work_id"], "version_id": item["version_id"], "obtained_kind": recorded["obtained_kind"],
             "decision_event_id": recorded["decision_event_id"]}
            for item, recorded in recorded_decisions
        ],
        "crawl_action": "none_researcher_decision_no_seed_promotion",
    })
    return len(staged)


def tool_version(path: str, args: list[str]) -> str:
    try:
        result = subprocess.run([path, *args], text=True, capture_output=True, timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError(f"Não foi possível observar a versão de {Path(path).name}: {exc}") from exc
    line = (result.stdout + result.stderr).splitlines()
    if not line:
        raise ValueError(f"{Path(path).name} não informou sua versão")
    return line[0].strip()


def converter_profile(ocr_languages: str) -> tuple[dict[str, Any], dict[str, str]]:
    executables: dict[str, str] = {}
    for name in ("pdfinfo", "pdftotext"):
        found = shutil.which(name)
        if found is None:
            raise ValueError(f"Capacidade local necessária indisponível: {name}")
        executables[name] = found
    for name in ("pdftoppm", "tesseract"):
        found = shutil.which(name)
        if found is not None:
            executables[name] = found
    requested = [item for item in ocr_languages.split("+") if item]
    if not requested:
        raise ValueError("Ao menos um idioma OCR deve ser informado")
    languages: set[str] = set()
    if "tesseract" in executables:
        available = subprocess.run(
            [executables["tesseract"], "--list-langs"], text=True, capture_output=True, timeout=10, check=False
        )
        if available.returncode == 0:
            languages = {line.strip() for line in available.stdout.splitlines()[1:] if line.strip()}
    ocr_ready = (
        "pdftoppm" in executables
        and "tesseract" in executables
        and set(requested).issubset(languages)
    )
    profile = {
        "schema_version": 1,
        "text": {"tool": "pdftotext", "version": tool_version(executables["pdftotext"], ["-v"]), "layout": True, "per_page": True},
        "render": {
            "tool": "pdftoppm",
            "availability": "observed_available" if "pdftoppm" in executables else "not_observed",
            "version": tool_version(executables["pdftoppm"], ["-v"]) if "pdftoppm" in executables else None,
            "format": "png", "dpi": 300,
        },
        "ocr": {
            "tool": "tesseract",
            "availability": "ready" if ocr_ready else "not_ready",
            "version": tool_version(executables["tesseract"], ["--version"]) if "tesseract" in executables else None,
            "languages": requested, "page_segmentation_mode": 6,
        },
        "pdf_validation": {"tool": "pdfinfo", "version": tool_version(executables["pdfinfo"], ["-v"])},
        "markdown": {"encoding": "utf-8", "page_markers": True},
    }
    return profile, executables


def pdf_pages(pdf: Path, pdfinfo: str) -> int:
    result = subprocess.run([pdfinfo, str(pdf)], text=True, capture_output=True, timeout=20, check=False)
    match = re.search(r"^Pages:\s+(\d+)\s*$", result.stdout, re.MULTILINE)
    if result.returncode != 0 or match is None or int(match.group(1)) < 1:
        raise ValueError("pdfinfo não abriu o PDF ou não encontrou páginas")
    return int(match.group(1))


def run_conversion(pdf: Path, title: str, profile: dict[str, Any], executables: dict[str, str]) -> tuple[bytes, dict[str, Any]]:
    pages = pdf_pages(pdf, executables["pdfinfo"])
    extracted: list[tuple[str, str]] = []
    with tempfile.TemporaryDirectory(prefix="academic-corpus-") as raw_tmp:
        tmp = Path(raw_tmp)
        for page in range(1, pages + 1):
            text_path = tmp / f"page-{page}.txt"
            result = subprocess.run(
                [executables["pdftotext"], "-f", str(page), "-l", str(page), "-layout", "-enc", "UTF-8", str(pdf), str(text_path)],
                text=True, capture_output=True, timeout=30, check=False,
            )
            if result.returncode != 0:
                raise ValueError(f"pdftotext falhou na página {page}: {result.stderr.strip()}")
            text = text_path.read_text(encoding="utf-8").strip() if text_path.exists() else ""
            method = "text_layer"
            if not text:
                if profile["ocr"]["availability"] != "ready":
                    raise ValueError(
                        f"página {page} sem camada textual; OCR local solicitado, mas pdftoppm/Tesseract/idiomas não estão prontos"
                    )
                image_prefix = tmp / f"page-{page}"
                rendered = subprocess.run(
                    [executables["pdftoppm"], "-f", str(page), "-l", str(page), "-singlefile", "-png", "-r", "300", str(pdf), str(image_prefix)],
                    text=True, capture_output=True, timeout=60, check=False,
                )
                image = image_prefix.with_suffix(".png")
                if rendered.returncode != 0 or not image.is_file():
                    raise ValueError(f"pdftoppm falhou na página {page}: {rendered.stderr.strip()}")
                ocr = subprocess.run(
                    [executables["tesseract"], str(image), "stdout", "-l", "+".join(profile["ocr"]["languages"]), "--psm", "6"],
                    text=True, capture_output=True, timeout=90, check=False,
                )
                if ocr.returncode != 0:
                    raise ValueError(f"tesseract falhou na página {page}: {ocr.stderr.strip()}")
                text = ocr.stdout.strip()
                method = "ocr"
            extracted.append((method, text))
    lines = [
        f"# {title}", "",
        "<!-- Markdown derivado de PDF local. Confira citações, tabelas, fórmulas e figuras no PDF preservado. -->", "",
    ]
    for page, (method, text) in enumerate(extracted, start=1):
        lines.extend([
            f"## Página {page}", "",
            f"<!-- pdf-page:{page}; extraction:{method} -->", "",
            f"[Conferir esta página no PDF](../../corpus/pdf/{pdf.name}#page={page})", "",
            text or "[SEM TEXTO EXTRAÍDO — CONFERÊNCIA PENDENTE]", "",
        ])
    content = ("\n".join(lines).rstrip() + "\n").encode("utf-8")
    methods = [method for method, _ in extracted]
    diagnostics = {
        "page_count": pages,
        "text_layer_pages": methods.count("text_layer"),
        "ocr_pages": methods.count("ocr"),
        "empty_pages_after_conversion": sum(1 for _, text in extracted if not text),
        "ocr_status": "performed_pending_technical_review" if "ocr" in methods else "not_performed_text_layer_observed",
    }
    return content, diagnostics


def find_item(manifest: dict[str, Any], work_id: str, version_id: str) -> dict[str, Any]:
    matches = [item for item in manifest["items"] if item["work_id"] == work_id and item["version_id"] == version_id]
    if len(matches) != 1:
        raise ValueError("Obra/versão não consta da seleção do corpus")
    return matches[0]


def acquisition_state(
    record: dict[str, Any], batch_id: str, work_id: str, version_id: str, item: Optional[dict[str, Any]] = None
) -> tuple[dict[str, Any], dict[str, Any]]:
    batches = record.get("acquisition_batches")
    if not isinstance(batches, list):
        raise ValueError("O estudo não possui aquisição registrada")
    matching_batches = [batch for batch in batches if isinstance(batch, dict) and batch.get("batch_id") == batch_id]
    if len(matching_batches) != 1:
        raise ValueError("Lote de aquisição inexistente ou ambíguo")
    batch = matching_batches[0]
    works = batch.get("works")
    if not isinstance(works, list):
        raise ValueError("Lote de aquisição sem inventário de obras")
    # A seleção do pesquisador pode ligar a obra a identidades locais do lote
    # (work-local-*), declaradas em acquisition_identities e conferidas na adição.
    accepted = {(work_id, version_id)}
    for identity in (item or {}).get("acquisition_identities") or []:
        if isinstance(identity, dict) and identity.get("batch_id") == batch_id:
            accepted.add((str(identity.get("work_id")), str(identity.get("version_key"))))
    matches = [
        work for work in works
        if isinstance(work, dict) and (work.get("work_id"), work.get("version_key")) in accepted
    ]
    if len(matches) != 1 and (item or {}).get("declared_acquisition_status") == "pending_pdf":
        raise ValueError(
            f"Obra {work_id} está pendente de PDF na seleção do pesquisador e o lote {batch_id} não a contém; "
            "adquira o PDF num lote com a própria identidade da obra ou declare a identidade do lote em nova versão do artefato"
        )
    if len(matches) != 1:
        declared = sorted(accepted - {(work_id, version_id)})
        raise ValueError(
            f"Lote {batch_id} não contém exatamente a obra e versão selecionadas ({work_id}/{version_id}"
            + (f"; identidades declaradas: {', '.join('/'.join(pair) for pair in declared)}" if declared else "")
            + ")"
        )
    return batch, matches[0]


def copy_exact(source: Path, destination: Path, expected_sha: str) -> bool:
    if destination.exists():
        if destination.is_symlink() or not destination.is_file() or sha256_file(destination) != expected_sha:
            raise ValueError(f"Destino preexistente diverge e foi preservado: {destination.name}")
        return False
    destination.parent.mkdir(exist_ok=True)
    descriptor, name = tempfile.mkstemp(prefix=f".{destination.name}-", dir=destination.parent)
    os.close(descriptor)
    staged = Path(name)
    try:
        shutil.copyfile(source, staged)
        if sha256_file(staged) != expected_sha:
            raise ValueError("Cópia do PDF divergiu do hash de aquisição")
        os.replace(staged, destination)
    finally:
        staged.unlink(missing_ok=True)
    return True


def write_exact(content: bytes, destination: Path, expected_sha: str) -> bool:
    if destination.exists():
        if destination.is_symlink() or not destination.is_file() or sha256_file(destination) != expected_sha:
            raise ValueError(f"Markdown preexistente diverge e foi preservado: {destination.name}")
        return False
    destination.parent.mkdir(exist_ok=True)
    descriptor, name = tempfile.mkstemp(prefix=f".{destination.name}-", dir=destination.parent)
    staged = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        if sha256_file(staged) != expected_sha:
            raise ValueError("Escrita do Markdown divergiu do hash calculado")
        os.replace(staged, destination)
    finally:
        staged.unlink(missing_ok=True)
    return True


def register_markdown(study_directory: Path, study_id: str, item: dict[str, Any], md_path: Path) -> dict[str, Any]:
    namespace = argparse.Namespace(
        workspace=str(study_directory.parent.parent), study=study_id, file=str(md_path),
        work_id=item["work_id"], title=item["title"], language=item["language"],
        access=(
            "full_text"
            if item["markdown"]["diagnostics"]["empty_pages_after_conversion"] == 0
            else "excerpt"
        ),
        variant="original", related_source=None,
        _corpus_extraction={
            "status": "available",
            "encoding": "utf-8",
            "locator_scheme": "line",
            "limitations": {
                "ocr": item["quality"]["ocr"],
                "tables": item["quality"]["tables"],
                "pagination": (
                    "page markers linked to " + item["pdf"]["relative_path"]
                ),
            },
        },
        _corpus_derivation={
            "kind": "pdf_to_markdown",
            "source_artifact": item["pdf"]["relative_path"],
            "source_sha256": item["pdf"]["sha256"],
            "conversion_profile_sha256": item["markdown"]["conversion_profile_sha256"],
            "diagnostics": item["markdown"]["diagnostics"],
        },
    )
    captured = io.StringIO()
    with contextlib.redirect_stdout(captured):
        command_source_add(namespace)
    result = json.loads(captured.getvalue())
    return result["source"]


def replacement_reason(args: argparse.Namespace) -> Optional[str]:
    """Exige motivo na substituição expressa; sem --replace, a ingestão segue inalterada."""
    if not args.replace:
        if args.reason is not None:
            raise ValueError("--reason só acompanha --replace")
        return None
    reason = args.reason.strip() if isinstance(args.reason, str) else ""
    if not reason:
        raise ValueError("--replace exige --reason com o motivo da substituição")
    return reason


def resolve_pdf_target(study_directory: Path, item: dict[str, Any], document_sha256: str, *, replacing: bool) -> Path:
    """Escolhe onde preservar o PDF do lote sem sobrescrever bytes já ingeridos."""
    current = item["pdf"]
    pdf_directory = corpus_root(study_directory) / "pdf"
    stem = f"{item['work_id']}-{item['version_id']}"
    if current.get("status") != "preserved":
        if replacing:
            raise ValueError("Não há PDF preservado a substituir nesta obra e versão; use ingest sem --replace")
        return pdf_directory / f"{stem}.pdf"
    if current.get("sha256") == document_sha256:
        if replacing:
            raise ValueError(
                "O PDF do lote já é o PDF preservado desta versão; para retomar a conversão, use ingest sem --replace"
            )
        preserved = study_directory / str(current["relative_path"])
        inside(study_directory, preserved, "pdf")
        return preserved
    if not replacing:
        raise ValueError(
            f"Destino preexistente diverge e foi preservado: {Path(str(current['relative_path'])).name}; "
            'para substituir o PDF desta versão, repita com --replace --reason "<motivo>"'
        )
    # O hash no nome deixa o PDF anterior no lugar: o Markdown antigo e os fichamentos
    # feitos sobre ele continuam apontando para os bytes de que derivaram.
    return pdf_directory / f"{stem}-{document_sha256[:12]}.pdf"


def supersede_pdf(
    item: dict[str, Any], *, reason: str, batch_id: str, new_sha256: str, new_relative_path: str
) -> dict[str, Any]:
    """Leva o PDF vigente e seus derivados ao histórico e reabre a conferência.

    Nada é apagado: PDF, Markdown e cadastro anteriores continuam no disco, e
    load_manifest revalida pelo hash os PDFs de pdf_history.
    """
    recorded_at = now()
    previous_pdf = item["pdf"]
    previous_markdown = item["markdown"]
    previous_registration = item["source_registration"]
    markdown_generated = previous_markdown.get("status") == "generated"
    registered = previous_registration.get("status") == "registered"
    replacement = {
        "recorded_at": recorded_at,
        "reason": reason,
        "batch_id": batch_id,
        "previous_batch_id": item["acquisition"].get("batch_id"),
        "previous_sha256": previous_pdf["sha256"],
        "new_sha256": new_sha256,
        "new_relative_path": new_relative_path,
        "superseded_markdown_sha256": previous_markdown.get("sha256") if markdown_generated else None,
        "superseded_source_id": previous_registration.get("source_id") if registered else None,
        "reviews_bound_to_previous_bytes": [
            review.get("review_id") for review in item.get("reviews", [])
            if review.get("pdf_sha256") == previous_pdf["sha256"]
        ],
        "attribution_limit": (
            "O motivo é registrado como informado; não certifica a fidelidade dos novos bytes "
            "nem quem decidiu a substituição."
        ),
    }
    item.setdefault("pdf_history", []).append({
        **previous_pdf, "status": "superseded", "acquisition": item["acquisition"], "replacement": replacement,
    })
    superseded = {"superseded_at": recorded_at, "superseded_cause": "pdf_replacement"}
    if markdown_generated:
        item["markdown_history"].append({**previous_markdown, **superseded})
    if registered:
        item["source_registration_history"].append({**previous_registration, **superseded})
    item["markdown"] = {"status": "pending", "relative_path": None, "sha256": None, "conversion_profile_sha256": None}
    item["source_registration"] = {"status": "pending", "source_id": None, "source_sha256": None}
    item["quality"] = pending_quality()
    item["pending"] = ["markdown_conversion", "source_registration", "conversion_quality_review"]
    if item["canonical_reference"]["verification_status"] == "pending_official_reference_verification":
        item["pending"].append("official_reference_verification")
    if version_identification_pending(item):
        item["pending"].append("version_identification")
    return replacement


def resolve_ingest_version(
    record: dict[str, Any], item: dict[str, Any], args: argparse.Namespace
) -> tuple[str, dict[str, Any]]:
    """Confronta a versão da seleção com a versão declarada como obtida.

    A seleção não é reescrita: o rótulo original fica em version_kind_selected
    e a divergência, com razão e evento de decisão, entra em
    version_identification.selection_divergences.
    """
    selected_kind = item.get("version_kind_selected", item.get("version_kind"))
    selected_class = version_kind_class(selected_kind)
    current_kind = item.get("version_kind")
    current_class = version_kind_class(current_kind)
    reason = args.version_reason.strip() if isinstance(getattr(args, "version_reason", None), str) else None
    event_id = getattr(args, "decision_event", None)
    if (reason is not None or event_id is not None) and args.version_kind is None:
        raise ValueError("--version-reason e --decision-event só acompanham --version-kind")
    if event_id is not None and not reason:
        raise ValueError("--decision-event exige --version-reason com a razão da versão obtida")
    declared_kind = args.version_kind
    decision_record: Optional[dict[str, Any]] = None
    recorded_decisions = item.get("researcher_version_decisions") or []
    if declared_kind is None and recorded_decisions:
        decision_record = recorded_decisions[-1]
        declared_kind = decision_record["obtained_kind"]
    elif declared_kind is not None and reason is None and recorded_decisions:
        matching = [entry for entry in recorded_decisions if version_kind_class(entry.get("obtained_kind")) == version_kind_class(declared_kind)]
        if matching:
            decision_record = matching[-1]
    version_identification = item.setdefault(
        "version_identification",
        {
            "status": "pending_attributed_verification" if current_kind == "unspecified" else "identified_from_selection",
            "kind": None if current_kind == "unspecified" else current_kind,
            "basis": None if current_kind == "unspecified" else "Versão informada pela seleção que originou o corpus.",
            "reviewer": None,
            "history": [],
        },
    )
    if declared_kind is None:
        if current_class is None:
            raise ValueError(
                f"Tipo de versão da seleção não reconhecido: {current_kind!r}; aceitos: {', '.join(sorted(VERSION_KINDS))}. "
                'Declare a versão obtida com --version-kind <tipo> --version-reason "<razão>"'
            )
        return str(current_kind), version_identification
    declared_class = version_kind_class(declared_kind)
    if declared_class is None:
        raise ValueError(f"Tipo de versão obtida inválido: {declared_kind!r}; aceitos: {', '.join(sorted(VERSION_KINDS))}")
    if version_identification.get("selection_divergences") and declared_class == current_class:
        # Divergência já registrada numa ingestão anterior: a retomada não duplica o registro.
        return str(current_kind), version_identification
    if current_class == "unspecified" and decision_record is None and reason is None:
        version_identification["acquisition_observation"] = {
            "kind": declared_kind,
            "recorded_at": now(),
            "status": "pending_attributed_verification",
            "basis": "Parâmetro de ingestão sem fundamento atribuído; não resolve por si só a identidade da versão.",
        }
        return str(current_kind), version_identification
    if declared_class == current_class and decision_record is None and reason is None:
        version_identification["acquisition_observation"] = {
            "kind": declared_kind,
            "recorded_at": now(),
            "status": "consistent_with_selection",
            "basis": "Parâmetro de ingestão sem fundamento atribuído; não resolve por si só a identidade da versão.",
        }
        return str(current_kind), version_identification
    if declared_class == current_class and declared_class == selected_class and decision_record is not None:
        # A decisão confirma a própria seleção: nada diverge.
        return str(current_kind), version_identification
    if decision_record is None:
        if not reason:
            raise ValueError(
                f"Versão obtida ({declared_kind}) diverge da seleção ({selected_kind}); "
                'informe --version-reason "<razão>" e, havendo decisão registrada, --decision-event <id do human_response>'
            )
        if event_id is not None:
            human_response_event(record, event_id, "--decision-event")
        divergence = {
            "recorded_at": now(),
            "selection_kind": selected_kind,
            "selection_kind_class": selected_class,
            "obtained_kind": declared_kind,
            "obtained_kind_class": declared_class,
            "reason": reason,
            "decision_event_id": event_id,
            "declared_by": "ingest_argument",
            "artifact_sha256": None,
        }
    else:
        human_response_event(record, decision_record["decision_event_id"], "researcher_version_decisions.decision_event_id")
        divergence = {
            "recorded_at": now(),
            "selection_kind": selected_kind,
            "selection_kind_class": selected_class,
            "obtained_kind": declared_kind,
            "obtained_kind_class": declared_class,
            "reason": decision_record["basis"],
            "decision_event_id": decision_record["decision_event_id"],
            "declared_by": "researcher_selection_artifact",
            "artifact_sha256": decision_record["artifact_sha256"],
        }
    previous = {
        "status": version_identification.get("status"),
        "kind": version_identification.get("kind"),
        "basis": version_identification.get("basis"),
        "reviewer": version_identification.get("reviewer"),
    }
    if any(previous.values()):
        version_identification.setdefault("history", []).append(previous)
    version_identification.setdefault("selection_divergences", []).append(divergence)
    decided = divergence["decision_event_id"] is not None
    version_identification.update({
        "status": "obtained_version_decided_by_researcher" if decided else "pending_attributed_verification",
        "kind": declared_kind,
        "basis": divergence["reason"],
        "reviewer": (
            {"kind": "researcher", "identifier": "pesquisador", "origin": divergence["decision_event_id"]}
            if decided else None
        ),
    })
    item.setdefault("version_kind_selected", selected_kind)
    return str(declared_kind), version_identification


def command_ingest(args: argparse.Namespace) -> None:
    reason = replacement_reason(args)
    workspace = Path(args.workspace).resolve()
    study_directory, record = load_record(workspace, args.study)
    manifest = load_manifest(study_directory, args.study)
    work_id = safe_id(args.work, "work_id")
    version_id = safe_id(args.version, "version_id")
    item = find_item(manifest, work_id, version_id)
    try:
        batch, state = acquisition_state(record, args.batch, work_id, version_id, item)
        document = state.get("document")
        if not isinstance(document, dict) or document.get("quarantined") is not False:
            raise ValueError("PDF selecionado ainda não foi obtido como documento compatível")
        checks = document.get("checks")
        if not isinstance(checks, dict) or checks.get("opened") != "passed":
            raise ValueError("PDF selecionado não possui abertura conferida")
        raw_source = Path(str(document.get("path")))
        # Recibo com caminho relativo é lido a partir da pasta do estudo, não do diretório corrente.
        source = inside(
            study_directory, raw_source if raw_source.is_absolute() else study_directory / raw_source, "PDF adquirido"
        )
        if source.is_symlink() or not source.is_file() or sha256_file(source) != document.get("sha256"):
            raise ValueError("PDF adquirido diverge do recibo de aquisição")
    except ValueError as exc:
        attempt = {"batch_id": args.batch, "observed_at": now(), "status": "blocked", "diagnostic": str(exc)}
        if reason is None:
            item["acquisition"] = {
                "status": "blocked", "batch_id": args.batch, "document_sha256": None,
                "download": None, "zotero": None, "diagnostic": str(exc),
            }
        else:
            # O PDF preservado continua válido: o lote recusado entra no histórico sem rebaixar a aquisição vigente.
            attempt["operation"] = "replace"
        item["acquisition_attempts"].append(attempt)
        refresh_status(manifest)
        save_manifest(manifest_path(study_directory), manifest)
        raise
    title = item.get("title") or state.get("title")
    language = item.get("language") or args.language
    if not isinstance(title, str) or not title.strip():
        raise ValueError("Título da obra permanece ausente")
    if not isinstance(language, str) or not language.strip():
        raise ValueError("Idioma da versão permanece ausente; informe --language")
    version_kind, version_identification = resolve_ingest_version(record, item, args)
    pdf_target = resolve_pdf_target(study_directory, item, document["sha256"], replacing=reason is not None)
    copied = copy_exact(source, pdf_target, document["sha256"])
    replacement = None
    if reason is not None:
        replacement = supersede_pdf(
            item, reason=reason, batch_id=batch["batch_id"], new_sha256=document["sha256"],
            new_relative_path=pdf_target.relative_to(study_directory).as_posix(),
        )
    item["title"] = title.strip()
    item["language"] = language.strip()
    item["version_kind"] = version_kind
    item["acquisition"] = {
        "status": "acquired",
        "batch_id": batch["batch_id"],
        "document_sha256": document["sha256"],
        "download": {
            "transport": document.get("transport"),
            "requested_url": document.get("source_url"),
            "final_url": (document.get("http") or {}).get("final_url"),
            "declared_route_origin": (document.get("provenance") or {}).get("origin"),
            "route_kind": (document.get("provenance") or {}).get("kind"),
            "retrieved_at": (document.get("provenance") or {}).get("retrieved_at"),
            "access_type": (document.get("provenance") or {}).get("access_type"),
            "local_source_locator": "omitted_nonportable" if document.get("source_path") else None,
        },
        "zotero": {
            "mode": (state.get("zotero") or {}).get("mode"),
            "item_key": (state.get("zotero") or {}).get("item_key"),
            "attachment_key": (state.get("zotero") or {}).get("attachment_key"),
            "state": (state.get("zotero") or {}).get("attachment_state"),
        },
    }
    item["pdf"] = {
        "status": "preserved", "relative_path": pdf_target.relative_to(study_directory).as_posix(),
        "sha256": document["sha256"], "bytes": pdf_target.stat().st_size,
        "copy_state": "created" if copied else "reused_same_hash",
        "immutability": "exact_copy_of_acquisition_document",
    }
    item["acquisition_attempts"].append({
        "batch_id": batch["batch_id"], "observed_at": now(), "status": "acquired",
        "document_sha256": document["sha256"],
        **({"operation": "replace", "replaced_sha256": replacement["previous_sha256"]} if replacement else {}),
    })
    item["pending"] = [entry for entry in item["pending"] if entry != "pdf_acquisition"]
    refresh_status(manifest)
    save_manifest(manifest_path(study_directory), manifest)
    try:
        profile, executables = converter_profile(args.ocr_languages)
        profile_sha = digest_json(profile)
        if (
            item["markdown"].get("status") == "generated"
            and item["markdown"].get("conversion_profile_sha256") == profile_sha
        ):
            print(json.dumps({"reused": True, "item": item, "manifest": manifest}, ensure_ascii=False))
            return
        # O radical do PDF separa o Markdown de cada substituição; sem substituição, é <work>-<version>.
        md_name = f"{pdf_target.stem}-{profile_sha[:12]}.md"
        md_target = corpus_root(study_directory) / "md" / md_name
        content, diagnostics = run_conversion(pdf_target, title.strip(), profile, executables)
        md_sha = sha256_bytes(content)
        write_exact(content, md_target, md_sha)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        item["conversion_attempts"].append({
            "observed_at": now(), "status": "failed", "diagnostic": str(exc),
            "conversion_profile": locals().get("profile"),
            "conversion_profile_sha256": locals().get("profile_sha"),
        })
        if item["markdown"].get("status") != "generated":
            item["markdown"] = {
                "status": "failed", "relative_path": None, "sha256": None,
                "conversion_profile_sha256": locals().get("profile_sha"),
                "diagnostic": str(exc),
            }
        if "markdown_conversion" not in item["pending"]:
            item["pending"].append("markdown_conversion")
        refresh_status(manifest)
        save_manifest(manifest_path(study_directory), manifest)
        raise
    previous_markdown = item["markdown"]
    previous_registration = item["source_registration"]
    if previous_markdown.get("status") == "generated":
        item["markdown_history"].append(previous_markdown)
    if previous_registration.get("status") == "registered":
        item["source_registration_history"].append(previous_registration)
    item["markdown"] = {
        "status": "generated", "relative_path": md_target.relative_to(study_directory).as_posix(),
        "sha256": md_sha, "conversion_profile_sha256": profile_sha,
        "profile": profile, "diagnostics": diagnostics,
    }
    item["quality"] = {
        "fidelity": "pending_technical_review",
        "pagination": "page_markers_generated_from_pdf_page_count",
        "hierarchy": "not_verified_plain_text_extraction",
        "references": "not_verified_against_pdf",
        "tables": "pending_technical_review",
        "formulas": "pending_technical_review",
        "figures": "pending_technical_review",
        "ocr": diagnostics["ocr_status"],
    }
    source_record = register_markdown(study_directory, args.study, item, md_target)
    item["source_registration"] = {
        "status": "registered", "source_id": source_record["source_id"],
        "source_sha256": source_record["content_sha256"],
        "stored_relative_path": source_record["stored_relative_path"],
        "return_to_pdf": item["pdf"]["relative_path"],
    }
    item["conversion_attempts"].append({
        "observed_at": now(), "status": "succeeded", "conversion_profile_sha256": profile_sha,
        "markdown_sha256": md_sha, "diagnostics": diagnostics,
    })
    item["pending"] = ["conversion_quality_review"]
    if item["canonical_reference"]["verification_status"] == "pending_official_reference_verification":
        item["pending"].append("official_reference_verification")
    if version_identification_pending(item):
        item["pending"].append("version_identification")
    refresh_status(manifest)
    save_manifest(manifest_path(study_directory), manifest)
    output: dict[str, Any] = {"reused": False, "item": item, "manifest": manifest}
    if replacement is not None:
        output["replacement"] = replacement
    print(json.dumps(output, ensure_ascii=False))


def command_review(args: argparse.Namespace) -> None:
    study_directory, _ = load_record(Path(args.workspace).resolve(), args.study)
    manifest = load_manifest(study_directory, args.study)
    payload = read_object(Path(args.input).resolve(), "registro de revisão do corpus")
    expected = {
        "schema_version", "review_id", "work_id", "version_id", "pdf_sha256",
        "markdown_sha256", "recorded_at", "reviewer", "checks", "canonical_reference",
    }
    if set(payload) not in {frozenset(expected), frozenset({*expected, "obtained_version"})} or payload.get("schema_version") != 1:
        raise ValueError("Registro de revisão não corresponde ao contrato público")
    review_id = safe_id(payload.get("review_id"), "review_id")
    item = find_item(
        manifest,
        safe_id(payload.get("work_id"), "work_id"),
        safe_id(payload.get("version_id"), "version_id"),
    )
    if item["pdf"].get("status") != "preserved" or item["markdown"].get("status") != "generated":
        raise ValueError("Revisão exige PDF e Markdown atuais preservados")
    if payload.get("pdf_sha256") != item["pdf"].get("sha256") or payload.get("markdown_sha256") != item["markdown"].get("sha256"):
        raise ValueError("Revisão não corresponde aos bytes atuais")
    recorded_at = payload.get("recorded_at")
    if not isinstance(recorded_at, str):
        raise ValueError("Data da revisão ausente")
    try:
        parsed_at = datetime.fromisoformat(recorded_at)
    except ValueError as exc:
        raise ValueError("Data da revisão inválida") from exc
    if parsed_at.tzinfo is None:
        raise ValueError("Data da revisão deve incluir fuso horário")
    reviewer = payload.get("reviewer")
    if (
        not isinstance(reviewer, dict)
        or set(reviewer) != {"kind", "identifier", "origin"}
        or reviewer.get("kind") not in {"model", "researcher", "tool"}
        or not all(isinstance(reviewer.get(field), str) and reviewer[field].strip() for field in ("identifier", "origin"))
    ):
        raise ValueError("Atribuição da revisão inválida")
    checks = payload.get("checks")
    if not isinstance(checks, dict) or set(checks) != set(QUALITY_FIELDS):
        raise ValueError("Revisão deve registrar todos os elementos de qualidade")
    normalized_checks: dict[str, dict[str, str]] = {}
    for field in QUALITY_FIELDS:
        check = checks[field]
        if (
            not isinstance(check, dict)
            or set(check) != {"status", "note"}
            or check.get("status") not in {"verified", "not_applicable", "pending", "failed"}
            or not isinstance(check.get("note"), str)
            or not check["note"].strip()
        ):
            raise ValueError(f"Revisão de qualidade inválida: {field}")
        normalized_checks[field] = {"status": check["status"], "note": check["note"].strip()}
    ocr_pages = item["markdown"].get("diagnostics", {}).get("ocr_pages")
    if isinstance(ocr_pages, int) and ocr_pages > 0 and normalized_checks["ocr"]["status"] == "not_applicable":
        raise ValueError("OCR executado não pode ser marcado como não aplicável")
    fidelity = (
        "verified"
        if all(check["status"] in {"verified", "not_applicable"} for check in normalized_checks.values())
        else "limitations_or_review_pending"
    )
    reference_payload = payload.get("canonical_reference")
    if reference_payload is not None:
        reference = normalize_reference(reference_payload)
        item["canonical_reference"] = reference
    version_identification = item.setdefault(
        "version_identification",
        {
            "status": "pending_attributed_verification" if item.get("version_kind") == "unspecified" else "identified_from_selection",
            "kind": None if item.get("version_kind") == "unspecified" else item.get("version_kind"),
            "basis": None,
            "reviewer": None,
            "history": [],
        },
    )
    obtained_version = payload.get("obtained_version")
    if obtained_version is not None:
        if (
            not isinstance(obtained_version, dict)
            or set(obtained_version) != {"status", "kind", "basis"}
            or obtained_version.get("status") not in {"confirmed", "confirmation_unavailable"}
            or not isinstance(obtained_version.get("basis"), str)
            or not obtained_version["basis"].strip()
        ):
            raise ValueError("Identificação da versão obtida inválida")
        version_status = obtained_version["status"]
        identified_kind = obtained_version.get("kind")
        if version_status == "confirmed":
            if identified_kind not in VERSION_KINDS - {"unspecified"}:
                raise ValueError("Versão confirmada deve identificar publicada, aceita, preprint ou derivada")
            previous = {
                "status": version_identification.get("status"),
                "kind": version_identification.get("kind"),
                "basis": version_identification.get("basis"),
                "reviewer": version_identification.get("reviewer"),
            }
            if any(previous.values()):
                version_identification.setdefault("history", []).append(previous)
            item.setdefault("version_kind_selected", item.get("version_kind"))
            item["version_kind"] = identified_kind
            version_identification.update(
                {
                    "status": "confirmed_by_attributed_review",
                    "kind": identified_kind,
                    "basis": obtained_version["basis"].strip(),
                    "reviewer": reviewer,
                }
            )
        else:
            if identified_kind is not None:
                raise ValueError("Confirmação indisponível não pode atribuir um tipo de versão")
            previous = {
                "status": version_identification.get("status"),
                "kind": version_identification.get("kind"),
                "basis": version_identification.get("basis"),
                "reviewer": version_identification.get("reviewer"),
            }
            if any(previous.values()):
                version_identification.setdefault("history", []).append(previous)
            version_identification.update(
                {
                    "status": "confirmation_unavailable_pending",
                    "kind": None,
                    "basis": obtained_version["basis"].strip(),
                    "reviewer": reviewer,
                }
            )
    item["quality"] = {
        "fidelity": fidelity,
        **{field: normalized_checks[field]["status"] for field in QUALITY_FIELDS},
    }
    review = {
        "review_id": review_id,
        "recorded_at": recorded_at,
        "reviewer": reviewer,
        "pdf_sha256": payload["pdf_sha256"],
        "markdown_sha256": payload["markdown_sha256"],
        "checks": normalized_checks,
        "fidelity": fidelity,
        "canonical_reference": item["canonical_reference"],
        "obtained_version": {
            "version_id": item["version_id"],
            "version_kind": item["version_kind"],
            "identification": version_identification,
        },
        "attribution_limit": "A estrutura registra a atribuição informada; não autentica identidade ou julgamento.",
    }
    reviews = item.setdefault("reviews", [])
    if any(previous.get("review_id") == review_id for previous in reviews):
        raise ValueError("review_id já registrado")
    reviews.append(review)
    item["pending"] = [
        entry for entry in item["pending"]
        if entry not in {"conversion_quality_review", "official_reference_verification", "version_identification"}
    ]
    if fidelity != "verified":
        item["pending"].append("conversion_quality_review")
    if item["canonical_reference"]["verification_status"] == "pending_official_reference_verification":
        item["pending"].append("official_reference_verification")
    if version_identification_pending(item):
        item["pending"].append("version_identification")
    refresh_status(manifest)
    save_manifest(manifest_path(study_directory), manifest)
    print(json.dumps({"recorded": True, "review": review, "manifest": manifest}, ensure_ascii=False))


def refresh_status(manifest: dict[str, Any]) -> None:
    items = manifest["items"]
    for item in items:
        if version_identification_pending(item) and "version_identification" not in item.get("pending", []):
            item.setdefault("pending", []).append("version_identification")
    selected = len(items)
    pdf_count = sum(item["pdf"].get("status") == "preserved" for item in items)
    md_count = sum(item["markdown"].get("status") == "generated" for item in items)
    registered = sum(item["source_registration"].get("status") == "registered" for item in items)
    quality_verified = sum(item["quality"].get("fidelity") == "verified" for item in items)
    manifest["counts"] = {
        "selected_versions": selected,
        "pdf_preserved": pdf_count,
        "markdown_generated": md_count,
        "sources_registered": registered,
        "quality_verified": quality_verified,
        "pending_versions": sum(bool(item.get("pending")) for item in items),
    }
    unidentified_versions = any(version_identification_pending(item) for item in items)
    if selected == 0 or min(pdf_count, md_count, registered) < selected or unidentified_versions:
        manifest["status"] = "incomplete"
    elif quality_verified < selected or any(item.get("pending") for item in items):
        manifest["status"] = "files_complete_quality_pending"
    else:
        manifest["status"] = "complete"


def command_show(args: argparse.Namespace) -> None:
    study_directory, _ = load_record(Path(args.workspace).resolve(), args.study)
    manifest = load_manifest(study_directory, args.study)
    refresh_status(manifest)
    print(json.dumps({"manifest": manifest}, ensure_ascii=False))


def add_corpus_commands(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    initializing = subparsers.add_parser("init", description="Cria o manifesto somente com selected_works/selected_version_ids.")
    initializing.add_argument("--workspace", required=True)
    initializing.add_argument("--study", required=True)
    initializing.add_argument("--run", required=True)
    initializing.add_argument("--ranking", required=True)
    initializing.set_defaults(handler=command_init)

    additions = subparsers.add_parser("additions", description="Acrescenta seleções posteriores sem nova expansão.")
    additions.add_argument("--workspace", required=True)
    additions.add_argument("--study", required=True)
    addition_source = additions.add_mutually_exclusive_group(required=True)
    addition_source.add_argument("--snowball-manifest")
    addition_source.add_argument("--consensus-contrast")
    addition_source.add_argument(
        "--researcher-selection",
        help="Artefato researcher_selection_complement em federation/runs/<run>/selections/, com hash e eventos human_response.",
    )
    additions.set_defaults(handler=command_additions)

    ingesting = subparsers.add_parser(
        "ingest",
        description=(
            "Converte um PDF já adquirido e cadastra o Markdown como fonte. Com --replace e --reason, "
            "substitui o PDF já preservado da obra e versão, conservando o anterior no histórico."
        ),
    )
    ingesting.add_argument("--workspace", required=True)
    ingesting.add_argument("--study", required=True)
    ingesting.add_argument("--work", required=True)
    ingesting.add_argument("--version", required=True)
    ingesting.add_argument("--batch", required=True)
    ingesting.add_argument("--language")
    ingesting.add_argument(
        "--version-kind",
        choices=tuple(sorted(VERSION_KINDS)),
        help="Versão efetivamente obtida; aceita também submittedVersion, acceptedVersion e publishedVersion.",
    )
    ingesting.add_argument(
        "--version-reason",
        help="Razão da versão obtida quando diverge da seleção; a seleção não é reescrita.",
    )
    ingesting.add_argument(
        "--decision-event",
        help="Id do evento human_response do registro que decidiu a versão obtida.",
    )
    ingesting.add_argument("--ocr-languages", default="por+eng")
    ingesting.add_argument(
        "--replace", action="store_true",
        help="Substitui o PDF preservado desta obra e versão pelo documento do lote; exige --reason.",
    )
    ingesting.add_argument("--reason", help="Motivo da substituição, registrado no histórico do manifesto.")
    ingesting.set_defaults(handler=command_ingest)

    reviewing = subparsers.add_parser("review", description="Registra conferência atribuída dos derivados e da referência oficial.")
    reviewing.add_argument("--workspace", required=True)
    reviewing.add_argument("--study", required=True)
    reviewing.add_argument("--input", required=True)
    reviewing.set_defaults(handler=command_review)

    showing = subparsers.add_parser("show")
    showing.add_argument("--workspace", required=True)
    showing.add_argument("--study", required=True)
    showing.set_defaults(handler=command_show)


def add_commands(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    corpus = subparsers.add_parser("corpus", description="Mantém o corpus PDF/Markdown da seleção acadêmica.")
    add_corpus_commands(corpus.add_subparsers(dest="corpus_command", required=True))


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description="Mantém o corpus PDF/Markdown da seleção acadêmica.")
    add_corpus_commands(root.add_subparsers(dest="command", required=True))
    return root


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parser().parse_args(argv)
    try:
        args.handler(args)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"erro: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
