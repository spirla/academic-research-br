"""Gates locais de escrita: triagem mecânica e registro de julgamento contextual."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any, Iterable


INPUT_SCHEMA_VERSION = 1
OPERATIONS = {"draft", "edit", "translate", "review", "final_check"}
LANGUAGES = {"pt-BR", "en"}
PROTECTED_KINDS = {"quotation", "citation", "source_title", "technical_term"}
ASSESSMENT_STATES = {
    "confirmed",
    "false_positive",
    "requires_human_choice",
    "meaning_change",
}
CLASSIFICATION_DIMENSIONS = {
    "purpose",
    "classification",
    "scope",
    "languages",
    "severity",
    "stages",
    "verification",
    "protected_contexts",
    "exceptions",
    "rationale",
    "problematic_example",
    "legitimate_counterexample",
}
RULE_FIELDS = CLASSIFICATION_DIMENSIONS | {"rule_id", "provenance"}
BLOCK_IF_CONFIRMED = "block_if_confirmed"
CANDIDATE_MODES = {
    "mechanical",
    "lexical_candidate_then_semantic_judgment",
    "pattern_candidate_then_semantic_judgment",
    "metric_candidate_then_semantic_judgment",
}
ABBREVIATIONS = {
    "art", "arts", "inc", "incs", "al", "p", "pp", "n", "nº", "fl", "fls", "v", "vol",
    "cap", "ed", "org", "orgs", "coord", "coords", "cf", "min", "rel", "des", "dr",
    "dra", "sr", "sra", "ex", "exa", "trad", "reg", "dec", "res", "cons", "proc",
}
WORD_PATTERN = re.compile(r"\w+(?:[-'’]\w+)*")
INPUT_FIELDS = {
    "schema_version",
    "operation",
    "language",
    "text",
    "previous_text",
    "protected_spans",
    "contextual_assessments",
}


def canonical_rules_path() -> Path:
    return (
        Path(__file__).resolve().parents[1]
        / "skills"
        / "academico-escrita"
        / "references"
        / "gates-escrita-v2.4.json"
    )


def _required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Texto vazio ou inválido em {field}")
    return value


def _load_json(path: Path, label: str) -> Any:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{label} ausente ou inválido: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{label} deve ser JSON UTF-8 válido") from exc


def load_ruleset() -> tuple[dict[str, Any], str, bytes]:
    path = canonical_rules_path()
    raw = path.read_bytes()
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Conjunto canônico de gates inválido") from exc
    if not isinstance(value, dict):
        raise ValueError("Conjunto canônico de gates inválido")
    required = {
        "schema_version",
        "ruleset_id",
        "ruleset_version",
        "exported_at",
        "classification_dimensions",
        "source_documents",
        "rules",
        "limits",
    }
    if set(value) != required or value["schema_version"] != 1:
        raise ValueError("Contrato do conjunto canônico de gates inválido")
    dimensions = value["classification_dimensions"]
    if not isinstance(dimensions, list) or set(dimensions) != CLASSIFICATION_DIMENSIONS:
        raise ValueError("O conjunto canônico deve declarar as doze dimensões")
    sources = value["source_documents"]
    if not isinstance(sources, list):
        raise ValueError("Proveniência do conjunto canônico inválida")
    source_ids: set[str] = set()
    for index, source in enumerate(sources):
        expected = {
            "source_id",
            "role",
            "logical_path",
            "sha256_at_import",
            "content_state",
        }
        if not isinstance(source, dict) or set(source) != expected:
            raise ValueError(f"Fonte inválida em source_documents[{index}]")
        source_id = _required_text(source["source_id"], f"source_documents[{index}].source_id")
        digest = _required_text(
            source["sha256_at_import"], f"source_documents[{index}].sha256_at_import"
        )
        if source_id in source_ids or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError(f"Fonte inválida em source_documents[{index}]")
        source_ids.add(source_id)
        for field in ("role", "logical_path", "content_state"):
            _required_text(source[field], f"source_documents[{index}].{field}")
        if source["logical_path"].startswith(("/", "~")):
            raise ValueError("Proveniência exportada não pode depender de caminho pessoal")
    rules = value["rules"]
    if not isinstance(rules, list) or not rules:
        raise ValueError("O conjunto canônico não contém regras")
    rule_ids: set[str] = set()
    for index, rule in enumerate(rules):
        if not isinstance(rule, dict) or set(rule) != RULE_FIELDS:
            raise ValueError(f"Regra inválida em rules[{index}]")
        rule_id = _required_text(rule["rule_id"], f"rules[{index}].rule_id")
        if rule_id in rule_ids:
            raise ValueError(f"Regra repetida: {rule_id}")
        rule_ids.add(rule_id)
        for field in (
            "purpose",
            "classification",
            "scope",
            "severity",
            "rationale",
            "problematic_example",
            "legitimate_counterexample",
        ):
            _required_text(rule[field], f"rules[{index}].{field}")
        for field in ("languages", "stages", "protected_contexts", "exceptions", "provenance"):
            if not isinstance(rule[field], list):
                raise ValueError(f"Lista inválida em rules[{index}].{field}")
        if not rule["languages"] or any(language not in LANGUAGES for language in rule["languages"]):
            raise ValueError(f"Idioma inválido em rules[{index}]")
        if not rule["stages"] or any(stage not in OPERATIONS for stage in rule["stages"]):
            raise ValueError(f"Etapa inválida em rules[{index}]")
        if any(kind not in PROTECTED_KINDS for kind in rule["protected_contexts"]):
            raise ValueError(f"Contexto protegido inválido em rules[{index}]")
        if not rule["provenance"] or any(item not in source_ids for item in rule["provenance"]):
            raise ValueError(f"Proveniência inválida em rules[{index}]")
        verification = rule["verification"]
        if not isinstance(verification, dict) or not isinstance(verification.get("mode"), str):
            raise ValueError(f"Verificação inválida em rules[{index}]")
        if rule["severity"] == BLOCK_IF_CONFIRMED and verification["mode"] == "mechanical":
            raise ValueError(
                f"Bloqueio condicionado à confirmação exige julgamento contextual em rules[{index}]"
            )
        if verification["mode"] == "metric_candidate_then_semantic_judgment" and rule["severity"] in {
            "block",
            BLOCK_IF_CONFIRMED,
        }:
            raise ValueError(
                f"Métrica de prosa só localiza candidato e não pode bloquear em rules[{index}]"
            )
    if not isinstance(value["limits"], list) or not all(
        isinstance(item, str) and item for item in value["limits"]
    ):
        raise ValueError("Limites do conjunto canônico inválidos")
    digest = hashlib.sha256(raw).hexdigest()
    return value, digest, raw


def _validate_protected_spans(value: Any, text: str) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise ValueError("protected_spans deve ser uma lista")
    spans: list[dict[str, Any]] = []
    for index, span in enumerate(value):
        fields = {"start", "end", "kind", "label"}
        if not isinstance(span, dict) or set(span) != fields:
            raise ValueError(f"Contexto protegido inválido em protected_spans[{index}]")
        start, end = span["start"], span["end"]
        if (
            not isinstance(start, int)
            or isinstance(start, bool)
            or not isinstance(end, int)
            or isinstance(end, bool)
            or start < 0
            or end <= start
            or end > len(text)
            or span["kind"] not in PROTECTED_KINDS
        ):
            raise ValueError(f"Contexto protegido inválido em protected_spans[{index}]")
        spans.append(
            {
                "start": start,
                "end": end,
                "kind": span["kind"],
                "label": _required_text(span["label"], f"protected_spans[{index}].label"),
            }
        )
    spans.sort(key=lambda item: (item["start"], item["end"]))
    if any(left["end"] > right["start"] for left, right in zip(spans, spans[1:])):
        raise ValueError("Contextos protegidos não podem se sobrepor")
    return spans


def _validate_assessments(
    value: Any,
    text: str,
    previous_text: str | None,
    operation: str,
    language: str,
    rules: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise ValueError("contextual_assessments deve ser uma lista")
    assessments: list[dict[str, Any]] = []
    assessed_locations: set[tuple[str, str, int, int]] = set()
    for index, item in enumerate(value):
        fields = {
            "rule_id",
            "status",
            "excerpt",
            "start",
            "end",
            "text_version",
            "reason",
            "suggestion",
        }
        if not isinstance(item, dict) or set(item) != fields:
            raise ValueError(f"Avaliação contextual inválida em contextual_assessments[{index}]")
        rule_id = item["rule_id"]
        rule = rules.get(rule_id)
        if rule is None or rule["verification"]["mode"] == "mechanical":
            raise ValueError(f"Regra contextual inválida em contextual_assessments[{index}]")
        if language not in rule["languages"] or operation not in rule["stages"]:
            raise ValueError(
                "Regra contextual inaplicável ao idioma ou etapa em "
                f"contextual_assessments[{index}]"
            )
        excerpt = _required_text(item["excerpt"], f"contextual_assessments[{index}].excerpt")
        text_version = item["text_version"]
        if text_version not in {"current", "previous"}:
            raise ValueError(
                f"Versão textual inválida em contextual_assessments[{index}]"
            )
        assessed_text = text if text_version == "current" else previous_text
        if assessed_text is None:
            raise ValueError(
                f"Versão textual ausente em contextual_assessments[{index}]"
            )
        start, end = item["start"], item["end"]
        if (
            not isinstance(start, int)
            or isinstance(start, bool)
            or not isinstance(end, int)
            or isinstance(end, bool)
            or start < 0
            or end <= start
            or end > len(assessed_text)
            or assessed_text[start:end] != excerpt
        ):
            raise ValueError(
                f"Localização contextual não corresponde ao trecho em contextual_assessments[{index}]"
            )
        location = (rule_id, text_version, start, end)
        if location in assessed_locations:
            raise ValueError(
                f"Avaliação contextual repetida em contextual_assessments[{index}]"
            )
        assessed_locations.add(location)
        status = item["status"]
        if status not in ASSESSMENT_STATES:
            raise ValueError(f"Estado contextual inválido em contextual_assessments[{index}]")
        suggestion = item["suggestion"]
        if suggestion is not None:
            suggestion = _required_text(suggestion, f"contextual_assessments[{index}].suggestion")
        if text_version == "previous" and suggestion is not None:
            raise ValueError(
                "Avaliação da versão anterior não pode propor correção para a versão atual em "
                f"contextual_assessments[{index}]"
            )
        assessments.append(
            {
                "rule_id": rule_id,
                "status": status,
                "excerpt": excerpt,
                "start": start,
                "end": end,
                "text_version": text_version,
                "reason": _required_text(item["reason"], f"contextual_assessments[{index}].reason"),
                "suggestion": suggestion,
            }
        )
    return assessments


def validate_input(value: Any, rules: dict[str, dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != INPUT_FIELDS:
        raise ValueError("Entrada não corresponde ao contrato público dos gates")
    if value["schema_version"] != INPUT_SCHEMA_VERSION:
        raise ValueError("Versão de entrada não suportada")
    operation = value["operation"]
    language = value["language"]
    if operation not in OPERATIONS:
        raise ValueError("Operação de gate inválida")
    if language not in LANGUAGES:
        raise ValueError("Idioma de gate inválido")
    text = _required_text(value["text"], "text")
    previous_text = value["previous_text"]
    if previous_text is not None:
        previous_text = _required_text(previous_text, "previous_text")
    if operation == "draft" and previous_text is not None:
        raise ValueError("Rascunho não recebe versão anterior")
    spans = _validate_protected_spans(value["protected_spans"], text)
    assessments = _validate_assessments(
        value["contextual_assessments"],
        text,
        previous_text,
        operation,
        language,
        rules,
    )
    return {
        "schema_version": INPUT_SCHEMA_VERSION,
        "operation": operation,
        "language": language,
        "text": text,
        "previous_text": previous_text,
        "protected_spans": spans,
        "contextual_assessments": assessments,
    }


def _word_matches(text: str, word: str) -> Iterable[re.Match[str]]:
    return re.finditer(rf"(?<!\w){re.escape(word)}(?!\w)", text, flags=re.IGNORECASE)


def _sentences(text: str) -> Iterable[tuple[int, int]]:
    """Delimita períodos por pontuação final ou quebra de linha, sem cortar abreviaturas."""
    start = 0
    for match in re.finditer(r"[.!?…]+[\"”’)\]]*(?=\s)|\n", text):
        if match.group(0) != "\n":
            before = re.search(r"(\w+)\W*$", text[start : match.start() + 1])
            following = text[match.end() :].lstrip(" \t")
            if before and before.group(1).casefold() in ABBREVIATIONS:
                continue
            if following[:1].islower() or following[:1].isdigit():
                continue
        end = match.end() if match.group(0) != "\n" else match.start()
        if text[start:end].strip():
            yield start, end
        start = match.end()
    if text[start:].strip():
        yield start, len(text)


EXCLUDED_FROM_COUNT = {
    "double_quoted_passage": re.compile(r"\"[^\"\n]*\"|“[^”\n]*”"),
    "parenthetical_with_year": re.compile(r"\((?=[^()\n]*\b\d{4}[a-z]?\b)[^()\n]*\)"),
}


def _words_outside(
    text: str,
    start: int,
    end: int,
    spans: list[dict[str, Any]],
    allowed: list[str],
    excluded: list[str],
) -> int:
    ignored = [
        match.span()
        for name in excluded
        for match in EXCLUDED_FROM_COUNT[name].finditer(text, start, end)
    ]
    return sum(
        1
        for word in WORD_PATTERN.finditer(text, start, end)
        if _protecting_span(word.start(), word.end(), spans, allowed) is None
        and not any(left <= word.start() and word.end() <= right for left, right in ignored)
    )


def _metric_matches(
    rule: dict[str, Any], text: str, spans: list[dict[str, Any]]
) -> Iterable[tuple[int, int]]:
    verification = rule["verification"]
    matcher = verification.get("matcher")
    allowed = rule["protected_contexts"]
    if matcher == "sentence_length":
        limit = verification["max_words"]
        for start, end in _sentences(text):
            trimmed_start = start + len(text[start:end]) - len(text[start:end].lstrip())
            trimmed_end = start + len(text[start:end].rstrip())
            excluded = verification.get("excluded_from_count", [])
            if _words_outside(text, trimmed_start, trimmed_end, spans, allowed, excluded) > limit:
                yield trimmed_start, trimmed_end
    elif matcher == "frequency":
        total = len(WORD_PATTERN.findall(text))
        window = verification["per_words"]
        allowance = verification["max_per_window"] * max(1, -(-total // window))
        for group in verification["groups"]:
            occurrences = sorted(
                (match.start(), match.end())
                for word in group
                for match in _word_matches(text, word)
                if _protecting_span(match.start(), match.end(), spans, allowed) is None
            )
            yield from occurrences[allowance:]


def _matches(rule: dict[str, Any], text: str) -> Iterable[re.Match[str]]:
    verification = rule["verification"]
    matcher = verification.get("matcher")
    if matcher in {"word", "phrase"}:
        yield from _word_matches(text, verification["value"])
    elif matcher == "word_list":
        for word in verification["values"]:
            yield from _word_matches(text, word)
        for pattern in verification.get("patterns", []):
            yield from re.finditer(pattern, text, flags=re.IGNORECASE | re.DOTALL)
    elif matcher == "regex":
        yield from re.finditer(verification["value"], text, flags=re.IGNORECASE | re.DOTALL)


def _protecting_span(
    start: int, end: int, spans: list[dict[str, Any]], allowed: list[str]
) -> dict[str, Any] | None:
    for span in spans:
        if span["kind"] in allowed and start < span["end"] and end > span["start"]:
            return span
    return None


def _mechanical_findings(
    payload: dict[str, Any], rules: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    for rule in rules:
        if payload["language"] not in rule["languages"] or payload["operation"] not in rule["stages"]:
            continue
        mode = rule["verification"]["mode"]
        if mode not in CANDIDATE_MODES:
            continue
        if mode == "metric_candidate_then_semantic_judgment":
            locations = list(_metric_matches(rule, payload["text"], payload["protected_spans"]))
        else:
            locations = [(match.start(), match.end()) for match in _matches(rule, payload["text"])]
        seen: set[tuple[int, int]] = set()
        for start, end in sorted(locations):
            if (start, end) in seen:
                continue
            seen.add((start, end))
            protected = _protecting_span(
                start, end, payload["protected_spans"], rule["protected_contexts"]
            )
            if protected is not None:
                consequence = "preserve_and_signal"
                disposition = "protected_conflict"
            elif rule["severity"] == "block" and mode == "mechanical":
                consequence = "block_delivery"
                disposition = "blocking"
            elif rule["severity"] == BLOCK_IF_CONFIRMED and payload["operation"] == "final_check":
                consequence = "block_delivery_until_assessed"
                disposition = "assessment_required"
            elif rule["severity"] == BLOCK_IF_CONFIRMED and payload["operation"] == "review":
                consequence = "impediment_to_resolve_in_authorized_application"
                disposition = "contextual_candidate"
            else:
                consequence = "semantic_review_required"
                disposition = "contextual_candidate"
            findings.append(
                {
                    "rule_id": rule["rule_id"],
                    "classification": rule["classification"],
                    "severity": rule["severity"],
                    "verification_mode": mode,
                    "origin": "mechanical_match",
                    "text_version": "current",
                    "excerpt": payload["text"][start:end],
                    "start": start,
                    "end": end,
                    "protected_context": protected,
                    "disposition": disposition,
                    "reason": rule["rationale"],
                    "consequence": consequence,
                    "suggestion": None,
                }
            )
    return findings


def _comparison_findings(
    payload: dict[str, Any], rules: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    previous = payload["previous_text"]
    if previous is None or payload["operation"] not in {"edit", "translate", "review", "final_check"}:
        return []
    rule = rules["SENTIDO-CAUSALIDADE-INSUFICIENCIA"]
    previous_folded = previous.casefold()
    text_folded = payload["text"].casefold()
    findings: list[dict[str, Any]] = []
    for pair in rule["verification"]["pairs"]:
        source = pair["source"]
        candidate = pair["candidate"]
        if source.casefold() in previous_folded and candidate.casefold() in text_folded:
            start = text_folded.index(candidate.casefold())
            end = start + len(candidate)
            protected = _protecting_span(
                start,
                end,
                payload["protected_spans"],
                rule["protected_contexts"],
            )
            if protected is None:
                disposition = "human_choice_required"
                consequence = "do_not_apply_without_semantic_decision"
                suggestion = (
                    "Com estes dados, os relatos não são suficientes para atribuir causalidade ao uso da ferramenta."
                    if payload["language"] == "pt-BR"
                    else "With these data, the reports are not sufficient to attribute the improvement causally to use of the tool."
                )
            else:
                disposition = "protected_conflict"
                consequence = "preserve_and_signal"
                suggestion = None
            findings.append(
                {
                    "rule_id": rule["rule_id"],
                    "classification": rule["classification"],
                    "severity": rule["severity"],
                    "verification_mode": rule["verification"]["mode"],
                    "origin": "comparison_candidate",
                    "text_version": "current",
                    "excerpt": payload["text"][start:end],
                    "start": start,
                    "end": end,
                    "protected_context": protected,
                    "disposition": disposition,
                    "reason": rule["rationale"],
                    "consequence": consequence,
                    "suggestion": suggestion,
                }
            )
    return findings


def _assessment_findings(
    payload: dict[str, Any], rules: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    for assessment in payload["contextual_assessments"]:
        rule = rules[assessment["rule_id"]]
        status = assessment["status"]
        protected = None
        if assessment["text_version"] == "current":
            protected = _protecting_span(
                assessment["start"],
                assessment["end"],
                payload["protected_spans"],
                rule["protected_contexts"],
            )
        if protected is not None and status != "false_positive":
            disposition = "protected_conflict"
            consequence = "preserve_and_signal"
            suggestion = None
        elif status == "false_positive":
            disposition = "dismissed_false_positive"
            consequence = "preserve_text"
            suggestion = None
        elif status in {"requires_human_choice", "meaning_change"}:
            disposition = "human_choice_required"
            consequence = "do_not_apply_without_human_choice"
            suggestion = assessment["suggestion"]
        elif rule["severity"] == BLOCK_IF_CONFIRMED:
            disposition = "blocking"
            consequence = "block_delivery"
            suggestion = assessment["suggestion"]
        else:
            disposition = "confirmed_contextual_issue"
            consequence = "revise_within_authorized_scope"
            suggestion = assessment["suggestion"]
        findings.append(
            {
                "rule_id": rule["rule_id"],
                "classification": rule["classification"],
                "severity": rule["severity"],
                "verification_mode": rule["verification"]["mode"],
                "origin": "contextual_assessment",
                "assessment_status": status,
                "text_version": assessment["text_version"],
                "excerpt": assessment["excerpt"],
                "start": assessment["start"],
                "end": assessment["end"],
                "protected_context": protected,
                "disposition": disposition,
                "reason": assessment["reason"],
                "consequence": consequence,
                "suggestion": suggestion,
            }
        )
    return findings


def evaluate(payload: dict[str, Any], ruleset: dict[str, Any], digest: str) -> dict[str, Any]:
    rules = {rule["rule_id"]: rule for rule in ruleset["rules"]}
    mechanical = _mechanical_findings(payload, ruleset["rules"])
    assessed_current_locations = {
        (item["rule_id"], item["start"], item["end"])
        for item in payload["contextual_assessments"]
        if item["text_version"] == "current"
    }
    mechanical = [
        finding
        for finding in mechanical
        if finding["verification_mode"] == "mechanical"
        or (finding["rule_id"], finding["start"], finding["end"])
        not in assessed_current_locations
    ]
    comparison = [
        finding
        for finding in _comparison_findings(payload, rules)
        if (finding["rule_id"], finding["start"], finding["end"])
        not in assessed_current_locations
    ]
    findings = [
        *mechanical,
        *comparison,
        *_assessment_findings(payload, rules),
    ]
    blocking = sum(item["disposition"] == "blocking" for item in findings)
    unassessed_prohibited = sum(
        item["origin"] == "mechanical_match"
        and item["severity"] == BLOCK_IF_CONFIRMED
        and item["disposition"] in {"assessment_required", "contextual_candidate"}
        for item in findings
    )
    protected = sum(item["disposition"] == "protected_conflict" for item in findings)
    human_choice = sum(item["disposition"] == "human_choice_required" for item in findings)
    contextual = sum(
        item["disposition"] in {"contextual_candidate", "confirmed_contextual_issue"}
        for item in findings
    )
    if blocking:
        status = "blocked"
    elif unassessed_prohibited and payload["operation"] == "final_check":
        status = "assessment_required"
    elif contextual or human_choice or protected or unassessed_prohibited:
        status = "review_required"
    else:
        status = "pass"
    language_limits = [
        rule["rule_id"]
        for rule in ruleset["rules"]
        if rule["classification"] == "language_limit" and payload["language"] in rule["languages"]
    ]
    return {
        "schema_version": 1,
        "ruleset": {
            "ruleset_id": ruleset["ruleset_id"],
            "ruleset_version": ruleset["ruleset_version"],
            "sha256": digest,
        },
        "operation": payload["operation"],
        "language": payload["language"],
        "delivery_status": status,
        "text_sha256": hashlib.sha256(payload["text"].encode("utf-8")).hexdigest(),
        "previous_text_sha256": (
            hashlib.sha256(payload["previous_text"].encode("utf-8")).hexdigest()
            if payload["previous_text"] is not None
            else None
        ),
        "text_unchanged": True,
        "findings": findings,
        "counts": {
            "blocking": blocking,
            "contextual": contextual,
            "protected_conflicts": protected,
            "human_choice": human_choice,
            "unassessed_prohibited": unassessed_prohibited,
        },
        "language_limits": language_limits,
        "limits": ruleset["limits"],
    }


def _write_new(path: Path, content: bytes, label: str) -> None:
    if path.exists() or path.is_symlink():
        raise ValueError(f"{label} já existe: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, staged_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    staged = Path(staged_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            written = handle.write(content)
            if written != len(content):
                raise OSError(f"{label} teve escrita parcial")
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(staged, path)
        except FileExistsError as error:
            raise ValueError(f"{label} já existe: {path}") from error
    finally:
        staged.unlink(missing_ok=True)


def command_evaluate(args: argparse.Namespace) -> int:
    ruleset, digest, _ = load_ruleset()
    rule_index = {rule["rule_id"]: rule for rule in ruleset["rules"]}
    payload = validate_input(_load_json(Path(args.input), "Entrada"), rule_index)
    report = evaluate(payload, ruleset, digest)
    serialized = (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if args.report:
        _write_new(Path(args.report), serialized, "Relatório")
    print(serialized.decode("utf-8"), end="")
    return 2 if report["delivery_status"] in {"blocked", "assessment_required"} else 0


def command_export(args: argparse.Namespace) -> int:
    ruleset, digest, raw = load_ruleset()
    destination = Path(args.output)
    _write_new(destination, raw, "Exportação")
    print(
        json.dumps(
            {
                "exported": True,
                "ruleset_id": ruleset["ruleset_id"],
                "ruleset_version": ruleset["ruleset_version"],
                "sha256": digest,
                "output": str(destination),
            },
            ensure_ascii=False,
        )
    )
    return 0


def add_commands(subparsers: Any) -> None:
    evaluate_parser = subparsers.add_parser(
        "evaluate",
        description="Avalia texto sem alterá-lo e distingue veto, alerta e escolha humana.",
    )
    evaluate_parser.add_argument("--input", required=True)
    evaluate_parser.add_argument("--report")
    evaluate_parser.set_defaults(handler=command_evaluate)

    export_parser = subparsers.add_parser(
        "export",
        description="Exporta a versão canônica dos gates com hash rastreável.",
    )
    export_parser.add_argument("--output", required=True)
    export_parser.set_defaults(handler=command_export)


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        description="Gates de escrita acadêmica sem correção automática do texto."
    )
    commands = root.add_subparsers(dest="command", required=True)
    add_commands(commands)
    return root


def main() -> int:
    args = parser().parse_args()
    try:
        return int(args.handler(args))
    except (OSError, ValueError) as error:
        print(f"erro: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
