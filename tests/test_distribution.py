from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
BUILD_SCRIPT = PROJECT_ROOT / "scripts" / "build_distribution.py"
INVENTORY = PROJECT_ROOT / "docs" / "runtime-inventory.json"
PACKAGE_NAME = "academic-research-br"
EXPECTED_VERSION = json.loads((PROJECT_ROOT / ".codex-plugin/plugin.json").read_text())["version"]
EXPECTED_SKILLS = set(json.loads(INVENTORY.read_text())["skills"])


def run_builder(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", str(BUILD_SCRIPT), *args],
        cwd=cwd or PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def package_files(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def load_builder():
    spec = importlib.util.spec_from_file_location("build_distribution", BUILD_SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def inventory_copy(tmp_path: Path, mutate) -> Path:
    payload = json.loads(INVENTORY.read_text(encoding="utf-8"))
    mutate(payload)
    tmp_path.mkdir(parents=True, exist_ok=True)
    path = tmp_path / "runtime-inventory.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def test_build_is_deterministic_filtered_and_core_is_equal(tmp_path: Path) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"

    for output in (first, second):
        result = run_builder("--output-dir", str(output))
        assert result.returncode == 0, result.stderr

    codex = first / "codex" / PACKAGE_NAME
    claude = first / "claude" / PACKAGE_NAME
    assert package_files(first) == package_files(second)

    assert (codex / ".codex-plugin/plugin.json").is_file()
    assert not (codex / ".claude-plugin").exists()
    assert not (codex / ".cursor-plugin").exists()
    assert (claude / ".claude-plugin/plugin.json").is_file()
    assert not (claude / ".codex-plugin").exists()
    assert not (claude / ".cursor-plugin").exists()
    assert (codex / "references/harness.md").read_bytes() == (PROJECT_ROOT / "adapters/codex.md").read_bytes()
    assert (claude / "references/harness.md").read_bytes() == (PROJECT_ROOT / "adapters/claude.md").read_bytes()

    claude_agents = {"agents/executor.md", "agents/advisor.md"}
    codex_agents = {
        f"examples/codex-agents/academico-{role}.toml" for role in ("redator", "advisor", "mecanico")
    }
    assert not (codex / "agents").exists()
    assert not (claude / "examples/codex-agents").exists()
    for agent in codex_agents:
        assert (codex / agent).read_bytes() == (PROJECT_ROOT / agent).read_bytes()
    for agent in claude_agents:
        assert (claude / agent).read_bytes() == (PROJECT_ROOT / agent).read_bytes()
    excluded = {
        ".codex-plugin/plugin.json",
        ".claude-plugin/plugin.json",
        "references/harness.md",
        "distribution-receipt.json",
        *claude_agents,
        *codex_agents,
    }
    codex_core = {key: value for key, value in package_files(codex).items() if key not in excluded}
    claude_core = {key: value for key, value in package_files(claude).items() if key not in excluded}
    assert codex_core == claude_core

    for target, package in (("codex", codex), ("claude", claude)):
        receipt = json.loads((package / "distribution-receipt.json").read_text(encoding="utf-8"))
        assert receipt["target"] == target
        assert receipt["plugin_version"] == EXPECTED_VERSION
        assert "distribution-receipt.json" not in receipt["files"]
        assert receipt["file_count"] == len(receipt["files"])
        for relative, digest in receipt["files"].items():
            assert hashlib.sha256((package / relative).read_bytes()).hexdigest() == digest


def test_distribution_has_inventoried_skills_valid_links_and_runtime_updates(tmp_path: Path) -> None:
    output = tmp_path / "dist"
    result = run_builder("--output-dir", str(output))
    assert result.returncode == 0, result.stderr

    for target in ("codex", "claude", "antigravity"):
        package = output / target / PACKAGE_NAME
        assert {path.name for path in (package / "skills").iterdir() if (path / "SKILL.md").is_file()} == EXPECTED_SKILLS
        assert (package / "skills/academico-passagens-enfam/SKILL.md").is_file()
        assert (package / "academic_research/orchestration.py").is_file()
        assert (package / "skills/academico-escrita/references/gates-escrita-v2.4.json").is_file()
        assert (package / "skills/academico-escrita/references/gates-escrita-v2.3.json").is_file()
        assert (package / "references/fase-final-de-prosa.md").is_file()
        assert (package / "skills/academico-escrita/references/gates-escrita-v2.2.json").is_file()
        assert (package / "skills/academico-fichamento/references/exportacao-word-zotero.md").is_file()

        for markdown in [*(package / "skills").rglob("*.md"), *(package / "references").rglob("*.md")]:
            for link in load_builder().relative_markdown_links(markdown.read_text(encoding="utf-8")):
                assert (markdown.parent / link).resolve().is_file(), f"link ausente em {markdown}: {link}"


def test_built_wrapper_runs_from_outside_package(tmp_path: Path) -> None:
    output = tmp_path / "dist"
    assert run_builder("--output-dir", str(output)).returncode == 0
    outside = tmp_path / "outside"
    outside.mkdir()

    for target in ("codex", "claude", "antigravity"):
        wrapper = output / target / PACKAGE_NAME / "scripts" / "academic-research"
        result = subprocess.run(
            [sys.executable, "-B", str(wrapper), "--help"],
            cwd=outside,
            text=True,
            capture_output=True,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        assert "project-report" in result.stdout


@pytest.mark.parametrize("target", ["inexistente", "codex,claude", ""])
def test_incompatible_target_is_rejected_without_output(tmp_path: Path, target: str) -> None:
    output = tmp_path / "dist"
    result = run_builder("--output-dir", str(output), "--target", target)
    assert result.returncode != 0
    assert not output.exists()


@pytest.mark.parametrize(
    ("unsafe_path", "message"),
    [
        ("../outside.md", "unsafe"),
        ("/tmp/outside.md", "unsafe"),
        ("tests/private-fixture.json", "non-runtime"),
        (".env", "private"),
    ],
)
def test_unsafe_inventory_paths_are_rejected_before_writing(
    tmp_path: Path, unsafe_path: str, message: str
) -> None:
    inventory = inventory_copy(tmp_path, lambda payload: payload["common_runtime_files"].append(unsafe_path))
    output = tmp_path / "dist"
    result = run_builder(
        "--source-root",
        str(PROJECT_ROOT),
        "--inventory",
        str(inventory),
        "--output-dir",
        str(output),
    )
    assert result.returncode != 0
    assert message in result.stderr.lower()
    assert not output.exists()


def test_missing_file_and_symlink_are_rejected(tmp_path: Path) -> None:
    missing = inventory_copy(
        tmp_path / "missing",
        lambda payload: payload["common_runtime_files"].append("references/does-not-exist.md"),
    )
    missing_result = run_builder(
        "--source-root", str(PROJECT_ROOT), "--inventory", str(missing), "--output-dir", str(tmp_path / "out-missing")
    )
    assert missing_result.returncode != 0
    assert "missing" in missing_result.stderr.lower()

    source = tmp_path / "source"
    source.mkdir()
    link = source / "linked.md"
    link.symlink_to(PROJECT_ROOT / "README.md")
    symlink_inventory = inventory_copy(
        tmp_path / "symlink",
        lambda payload: payload.__setitem__("common_runtime_files", ["linked.md"]),
    )
    symlink_result = run_builder(
        "--source-root", str(source), "--inventory", str(symlink_inventory), "--output-dir", str(tmp_path / "out-link")
    )
    assert symlink_result.returncode != 0
    assert "symlink" in symlink_result.stderr.lower()


def test_existing_output_is_never_overwritten(tmp_path: Path) -> None:
    output = tmp_path / "dist"
    output.mkdir()
    sentinel = output / "keep.txt"
    sentinel.write_text("preserve\n", encoding="utf-8")

    result = run_builder("--output-dir", str(output))
    assert result.returncode != 0
    assert "already exists" in result.stderr.lower()
    assert sentinel.read_text(encoding="utf-8") == "preserve\n"
    assert list(output.iterdir()) == [sentinel]


def test_versions_and_inventory_reconciliation_are_truthful(tmp_path: Path) -> None:
    inventory = json.loads(INVENTORY.read_text(encoding="utf-8"))
    assert inventory["plugin_version"] == EXPECTED_VERSION
    assert inventory["inventory_state"] == "isolated_build_verified"
    assert inventory["final_reconciliation"]["status"] == "isolated_build_verified"
    assert inventory["final_reconciliation"]["required"] is True
    output = tmp_path / "reconciled-build"
    result = run_builder("--output-dir", str(output))
    assert result.returncode == 0, result.stderr
    for target in ("codex", "claude", "antigravity"):
        receipt = json.loads((output / target / PACKAGE_NAME / "distribution-receipt.json").read_text())
        assert receipt["file_count"] == inventory["final_reconciliation"]["listed_files"][target]
    assert inventory["writing_gates"]["operational_ruleset_version"] == "2.4.0"
    assert inventory["targets"]["cursor"]["status"] == "buildable_isolated"

    assert json.loads((PROJECT_ROOT / ".codex-plugin/plugin.json").read_text())["version"] == EXPECTED_VERSION
    assert json.loads((PROJECT_ROOT / ".claude-plugin/plugin.json").read_text())["version"] == EXPECTED_VERSION
    assert json.loads((PROJECT_ROOT / ".cursor-plugin/plugin.json").read_text())["version"] == EXPECTED_VERSION
    assert f'version = "{EXPECTED_VERSION}"' in (PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8")


def test_agentes_do_claude_fixam_modelo_do_host_e_esforco() -> None:
    expected = {
        "executor.md": ("model: claude-haiku-5-5", "effort: high", None),
        "advisor.md": ("model: claude-opus-5-5", "effort: high", "disallowedTools: Write, Edit, NotebookEdit"),
    }
    for name, (model, effort, tools) in expected.items():
        header = (PROJECT_ROOT / "agents" / name).read_text(encoding="utf-8").split("---")[1]
        assert model in header
        assert effort in header
        if tools:
            assert tools in header


def test_antigravity_is_native_and_contains_all_skills(tmp_path):
    output = tmp_path / "native"
    result = run_builder("--output-dir", str(output), "--target", "antigravity")
    assert result.returncode == 0, result.stderr
    package = output / "antigravity" / PACKAGE_NAME
    assert json.loads((package / "plugin.json").read_text())["version"] == EXPECTED_VERSION
    assert {path.parent.name for path in (package / "skills").glob("*/SKILL.md")} == EXPECTED_SKILLS
    assert not any(p.is_symlink() for p in package.rglob("*"))
    assert not (package / ".claude-plugin").exists()
    assert not (package / ".codex-plugin").exists()
