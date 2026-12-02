#!/usr/bin/env python3
"""Constrói distribuições isoladas e determinísticas para cada harness."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path, PurePosixPath
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple


PACKAGE_NAME = "academic-research-br"
SUPPORTED_TARGETS = ("codex", "claude", "antigravity", "cursor")
RECEIPT_NAME = "distribution-receipt.json"
PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INVENTORY = PROJECT_ROOT / "docs" / "runtime-inventory.json"
NON_RUNTIME_PREFIXES = (
    ".git/",
    ".scratch/",
    ".venv/",
    ".pytest_cache/",
    ".mypy_cache/",
    "tests/",
    "docs/evidence/",
    "docs/baseline/",
    "docs/research/",
    "docs/superpowers/",
    "academic-research-lab/",
    "estudos/",
)
PROJECT_ONLY_FILES = {
    "AGENTS.md",
    "PLANO-METODO-ESCRITA-IA.md",
    "PESQUISA-BIBLIOGRAFICA-E-INTEGRACOES.md",
    "docs/INSTALACAO.md",
    "docs/REFINAMENTO-2026-09-21.md",
}
PRIVATE_NAMES = {
    ".env",
    ".env.local",
    "credentials.json",
    "cookies.json",
    "secrets.json",
    "tokens.json",
}
MARKDOWN_LINK = re.compile(r"(?<!!)\[[^\]]*\]\(([^)]+)\)")


class DistributionError(RuntimeError):
    """Erro fechado de validação ou construção da distribuição."""


def sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def relative_markdown_links(text: str) -> List[str]:
    """Retorna destinos relativos de links Markdown, sem fragmentos."""

    text = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
    text = re.sub(r"`[^`]*`", "", text)
    links: List[str] = []
    for raw in MARKDOWN_LINK.findall(text):
        target = raw.strip()
        if target.startswith("<") and target.endswith(">"):
            target = target[1:-1]
        if " \"" in target:
            target = target.split(" \"", 1)[0]
        if not target or target.startswith("#") or "://" in target or target.startswith("mailto:"):
            continue
        target = target.split("#", 1)[0].split("?", 1)[0]
        if target:
            links.append(target)
    return links


def safe_relative_path(value: Any, *, role: str) -> str:
    if not isinstance(value, str) or not value:
        raise DistributionError(f"Unsafe {role} path: expected a non-empty string")
    if "\\" in value or "\x00" in value:
        raise DistributionError(f"Unsafe {role} path: {value!r}")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in ("", ".", "..") for part in path.parts):
        raise DistributionError(f"Unsafe {role} path: {value!r}")
    normalized = path.as_posix()
    if normalized == RECEIPT_NAME:
        raise DistributionError(f"Unsafe {role} path: receipt is generated, not inventoried")
    return normalized


def classify_runtime_path(relative: str) -> None:
    lowered = relative.lower()
    if relative in PROJECT_ONLY_FILES or any(relative.startswith(prefix) for prefix in NON_RUNTIME_PREFIXES):
        raise DistributionError(f"Non-runtime inventory path rejected: {relative}")
    if any(part.lower() in PRIVATE_NAMES for part in PurePosixPath(relative).parts):
        raise DistributionError(f"Private file rejected: {relative}")
    private_fragments = ("credential", "secret", "private-key", "access-token", "refresh-token")
    if any(fragment in lowered for fragment in private_fragments):
        raise DistributionError(f"Private file rejected: {relative}")


def source_file(source_root: Path, relative: str) -> Path:
    candidate = source_root.joinpath(*PurePosixPath(relative).parts)
    current = source_root
    for part in PurePosixPath(relative).parts:
        current = current / part
        if current.is_symlink():
            raise DistributionError(f"Symlink source rejected: {relative}")
    if not candidate.exists():
        raise DistributionError(f"Missing runtime file: {relative}")
    if not candidate.is_file():
        raise DistributionError(f"Non-file runtime path rejected: {relative}")
    try:
        candidate.resolve(strict=True).relative_to(source_root)
    except ValueError as error:
        raise DistributionError(f"Runtime path resolves outside source root: {relative}") from error
    return candidate


def string_list(value: Any, *, field: str) -> List[str]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise DistributionError(f"Inventory field {field!r} must be a list of paths")
    return list(value)


def common_inventory_paths(inventory: Mapping[str, Any]) -> List[str]:
    paths = string_list(inventory.get("common_runtime_files"), field="common_runtime_files")
    documentation = string_list(inventory.get("distribution_documentation"), field="distribution_documentation")
    paths.extend(documentation)

    skills = inventory.get("skills")
    if not isinstance(skills, dict) or not skills:
        raise DistributionError("Inventory must declare at least one skill")
    for skill_name in sorted(skills):
        skill_paths = string_list(skills[skill_name], field=f"skills.{skill_name}")
        expected_entry = f"skills/{skill_name}/SKILL.md"
        if expected_entry not in skill_paths:
            raise DistributionError(f"Skill {skill_name!r} does not inventory its SKILL.md")
        paths.extend(skill_paths)

    examples = inventory.get("synthetic_examples_and_assets")
    if not isinstance(examples, dict):
        raise DistributionError("Inventory field 'synthetic_examples_and_assets' must be an object")
    paths.extend(string_list(examples.get("files"), field="synthetic_examples_and_assets.files"))
    return paths


def target_spec(inventory: Mapping[str, Any], target: str) -> Mapping[str, str]:
    targets = inventory.get("targets")
    if not isinstance(targets, dict) or target not in targets:
        raise DistributionError(f"Incompatible target: {target}")
    raw = targets[target]
    if not isinstance(raw, dict) or raw.get("status") != "buildable_isolated":
        raise DistributionError(f"Incompatible target: {target}")
    required = ("manifest_source", "manifest_destination", "harness_source", "harness_destination")
    if not all(isinstance(raw.get(key), str) for key in required):
        raise DistributionError(f"Incomplete target configuration: {target}")
    return {key: raw[key] for key in required}


def target_host_files(inventory: Mapping[str, Any], target: str) -> List[str]:
    """Arquivos próprios do host, copiados no mesmo caminho só para esse alvo."""
    raw = inventory["targets"][target]
    return string_list(raw.get("host_files", []), field=f"targets.{target}.host_files")


def copy_plan(inventory: Mapping[str, Any], target: str) -> List[Tuple[str, str]]:
    plan: List[Tuple[str, str]] = []
    for raw in common_inventory_paths(inventory):
        relative = safe_relative_path(raw, role="inventory")
        classify_runtime_path(relative)
        plan.append((relative, relative))

    spec = target_spec(inventory, target)
    for source_key, destination_key in (
        ("manifest_source", "manifest_destination"),
        ("harness_source", "harness_destination"),
    ):
        source = safe_relative_path(spec[source_key], role=f"{target} source")
        destination = safe_relative_path(spec[destination_key], role=f"{target} destination")
        classify_runtime_path(source)
        classify_runtime_path(destination)
        plan.append((source, destination))
    for raw in target_host_files(inventory, target):
        relative = safe_relative_path(raw, role=f"{target} host file")
        classify_runtime_path(relative)
        plan.append((relative, relative))

    destinations = [destination for _, destination in plan]
    duplicates = sorted({item for item in destinations if destinations.count(item) > 1})
    if duplicates:
        raise DistributionError(f"Inventory would overwrite destination(s): {', '.join(duplicates)}")
    return plan


def validate_manifest(content: bytes, *, target: str, version: str) -> None:
    try:
        payload = json.loads(content.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise DistributionError(f"Invalid {target} manifest JSON") from error
    if payload.get("name") != PACKAGE_NAME:
        raise DistributionError(f"Invalid {target} manifest name")
    if payload.get("version") != version:
        raise DistributionError(
            f"{target} manifest version {payload.get('version')!r} differs from inventory {version!r}"
        )


def validate_relative_links(package_root: Path) -> None:
    resolved_root = package_root.resolve()
    markdown_files = list((package_root / "skills").rglob("*.md")) + list(
        (package_root / "references").rglob("*.md")
    )
    for markdown in markdown_files:
        for link in relative_markdown_links(markdown.read_text(encoding="utf-8")):
            linked = markdown.parent / link
            try:
                linked.resolve().relative_to(resolved_root)
            except ValueError as error:
                raise DistributionError(f"Relative link leaves package in {markdown}: {link}") from error
            if not linked.is_file():
                raise DistributionError(f"Missing relative link in {markdown}: {link}")


def receipt_for(package_root: Path, *, target: str, version: str, inventory_hash: str) -> Dict[str, Any]:
    hashes = {
        path.relative_to(package_root).as_posix(): sha256_bytes(path.read_bytes())
        for path in sorted(package_root.rglob("*"))
        if path.is_file() and path.name != RECEIPT_NAME
    }
    return {
        "schema_version": 1,
        "package_name": PACKAGE_NAME,
        "plugin_version": version,
        "target": target,
        "inventory_sha256": inventory_hash,
        "file_count": len(hashes),
        "files": hashes,
        "limits": [
            "O recibo prova composição e hashes locais; não certifica compatibilidade nativa do host.",
            "A construção não instala, publica ou altera a fonte compartilhada em produção.",
        ],
    }


def build_distributions(
    *,
    source_root: Path,
    inventory_path: Path,
    output_dir: Path,
    targets: Sequence[str],
) -> Dict[str, int]:
    source_root = source_root.resolve(strict=True)
    if not source_root.is_dir():
        raise DistributionError(f"Source root is not a directory: {source_root}")
    if output_dir.exists() or output_dir.is_symlink():
        raise DistributionError(f"Output directory already exists: {output_dir}")
    if not targets or any(target not in SUPPORTED_TARGETS for target in targets):
        raise DistributionError(f"Incompatible target selection: {', '.join(targets)}")
    if len(set(targets)) != len(targets):
        raise DistributionError("Duplicate target selection")

    try:
        inventory_bytes = inventory_path.read_bytes()
        inventory = json.loads(inventory_bytes.decode("utf-8"))
    except FileNotFoundError as error:
        raise DistributionError(f"Missing inventory: {inventory_path}") from error
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise DistributionError(f"Invalid inventory JSON: {inventory_path}") from error
    if not isinstance(inventory, dict) or inventory.get("schema_version") != 2:
        raise DistributionError("Unsupported runtime inventory schema")
    version = inventory.get("plugin_version")
    if not isinstance(version, str) or not version:
        raise DistributionError("Inventory has no plugin_version")

    plans = {target: copy_plan(inventory, target) for target in targets}
    source_bytes: Dict[str, bytes] = {}
    for target in targets:
        for relative, _ in plans[target]:
            if relative not in source_bytes:
                source_bytes[relative] = source_file(source_root, relative).read_bytes()
    for target in targets:
        manifest_source = target_spec(inventory, target)["manifest_source"]
        validate_manifest(source_bytes[manifest_source], target=target, version=version)

    output_dir.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".academic-research-br-build-", dir=str(output_dir.parent)))
    counts: Dict[str, int] = {}
    try:
        for target in targets:
            package_root = stage / target / PACKAGE_NAME
            for source, destination in plans[target]:
                destination_path = package_root.joinpath(*PurePosixPath(destination).parts)
                destination_path.parent.mkdir(parents=True, exist_ok=True)
                destination_path.write_bytes(source_bytes[source])
            validate_relative_links(package_root)
            receipt = receipt_for(
                package_root,
                target=target,
                version=version,
                inventory_hash=sha256_bytes(inventory_bytes),
            )
            (package_root / RECEIPT_NAME).write_text(
                json.dumps(receipt, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            counts[target] = receipt["file_count"]
        os.replace(stage, output_dir)
    except Exception:
        shutil.rmtree(stage, ignore_errors=True)
        raise
    return counts


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(
        description="Constrói distribuições isoladas Codex/Claude/Antigravity a partir do inventário explícito."
    )
    result.add_argument("--source-root", type=Path, default=PROJECT_ROOT)
    result.add_argument("--inventory", type=Path, default=DEFAULT_INVENTORY)
    result.add_argument("--output-dir", type=Path, required=True)
    result.add_argument("--target", action="append", choices=SUPPORTED_TARGETS)
    return result


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parser().parse_args(argv)
    try:
        counts = build_distributions(
            source_root=args.source_root,
            inventory_path=args.inventory,
            output_dir=args.output_dir,
            targets=args.target or SUPPORTED_TARGETS,
        )
    except (DistributionError, OSError) as error:
        print(f"distribution build failed: {error}", file=sys.stderr)
        return 2
    print(json.dumps({"status": "built", "targets": counts}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
