import argparse
import copy
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from academic_research import writing


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_WORKSPACE = (
    PROJECT_ROOT / "tests" / "fixtures" / "escrita"
)


def run_writing(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "academic_research.writing", *args],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def run_writing_with_file_limit(
    limit: int, *args: str
) -> subprocess.CompletedProcess[str]:
    launcher = (
        "import os,resource,signal,sys;"
        "resource.setrlimit(resource.RLIMIT_FSIZE,(int(sys.argv[1]),int(sys.argv[1])));"
        "signal.signal(signal.SIGXFSZ,signal.SIG_IGN);"
        "os.execv(sys.executable,[sys.executable,'-m','academic_research.writing',*sys.argv[2:]])"
    )
    return subprocess.run(
        [sys.executable, "-c", launcher, str(limit), *args],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def synthetic_continuation() -> str:
    lines = []
    for page in (2, 3, 4):
        lines.append(f"<!-- page: {page} -->")
        lines.extend(
            f"Continuação sintética da página {page}, parágrafo {paragraph}, com texto neutro "
            "que compõe a extensão integral do caso."
            for paragraph in range(1, 26)
        )
    return "\n".join(lines) + "\n"


def prove_full_text_sources(study: Path) -> None:
    """Dá às fontes full_text do estudo copiado a evidência observável hoje exigida.

    O registro congelado do ticket 06 é anterior à exigência: as fontes rotuladas
    full_text têm poucas dezenas de palavras e nenhuma evidência. A cópia de teste
    acrescenta páginas marcadas de continuação depois das linhas fichadas, grava a
    evidência calculada pela regra de sources e propaga o novo hash. O resumo
    continua abstract e só aparece em pending_citations.
    """
    from academic_research.sources import full_text_evidence

    replacements: dict[str, str] = {}
    for metadata_path in sorted((study / "fontes").glob("fonte-*/metadata.json")):
        metadata = read_json(metadata_path)
        if metadata["access"]["scope"] != "full_text":
            continue
        stored = study / metadata["stored_relative_path"]
        text = stored.read_text(encoding="utf-8")
        if not text.endswith("\n"):
            text += "\n"
        text += synthetic_continuation()
        raw = text.encode("utf-8")
        stored.write_bytes(raw)
        new_hash = hashlib.sha256(raw).hexdigest()
        replacements[metadata["content_sha256"]] = new_hash
        metadata["content_sha256"] = new_hash
        metadata["access"].update(
            {
                "read_bytes": len(raw),
                "unicode_characters": len(text),
                "line_count": len(text.splitlines()),
                "evidence": full_text_evidence(text, None),
            }
        )
        metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for path in sorted(study.rglob("*.json")):
        if path.parent.parent.name == "fontes":
            continue
        content = path.read_text(encoding="utf-8")
        updated = content
        for old_hash, new_hash in replacements.items():
            updated = updated.replace(old_hash, new_hash)
        if updated != content:
            path.write_text(updated, encoding="utf-8")


def copied_study(workspace: Path) -> tuple[str, Path]:
    source = next((SOURCE_WORKSPACE / "estudos").glob("estudo-*"))
    destination = workspace / "estudos" / source.name
    destination.parent.mkdir(parents=True)
    shutil.copytree(source, destination)
    prove_full_text_sources(destination)
    return source.name, destination


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(value, dict)
    return value


def active_argument(study: Path) -> dict[str, Any]:
    registry = read_json(study / "argumentos" / "registro.json")
    return read_json(
        study / "argumentos" / f"{registry['current_argument_id']}.json"
    )


def note_by_id(study: Path, note_id: str) -> dict[str, Any]:
    return read_json(study / "fichamentos" / f"{note_id}.json")


def editorial_scope(operation: str) -> dict[str, Any]:
    authorized = {
        "draft": ["drafting"],
        "edit": ["language_edit"],
        "translate": ["translation"],
    }
    return {
        "requested_operation": operation,
        "authorized_changes": authorized[operation],
        "substantive_changes": "proposals_only",
        "roast_findings": "route_to_ticket_12",
    }


def ai_assistance(operation: str) -> dict[str, Any]:
    return {
        "mode": "synthetic_fixture",
        "model": None,
        "session_id": None,
        "operation": operation,
    }


def base_payload(study: Path) -> dict[str, Any]:
    argument = active_argument(study)
    section = next(item for item in argument["sections"] if item["section_id"] == "posicoes")
    claim_ids = [section["main_claim_id"], *section["supporting_claim_ids"]]
    claims = {
        item["claim_id"]: item
        for item in argument["claims"]
        if item["claim_id"] in claim_ids
    }
    evidence_uses: list[dict[str, Any]] = []
    bibliography: list[dict[str, Any]] = []
    seen_notes: set[str] = set()
    for claim_id in claim_ids:
        evidence = claims[claim_id]["evidence"][0]
        note = note_by_id(study, evidence["note_id"])
        if note["source_reference"]["access"]["scope"] != "full_text":
            # Resumo nunca sustenta citação: a afirmação fica em pending_citations.
            continue
        citation_id = f"ref-{len(bibliography) + 1}"
        evidence_uses.append(
            {
                "use_id": f"uso-{len(evidence_uses) + 1}",
                "claim_id": claim_id,
                "citation_id": citation_id,
                **evidence,
                "locator": {
                    "start_line": note["passage"]["start_line"],
                    "end_line": note["passage"]["end_line"],
                },
            }
        )
        if note["note_id"] not in seen_notes:
            bibliography.append(
                {
                    "citation_id": citation_id,
                    "note_id": note["note_id"],
                    "source_id": note["source_id"],
                    "source_sha256": note["source_sha256"],
                    "work_id": note["source_reference"]["work_id"],
                    "title": note["source_reference"]["title"],
                    "language": note["source_reference"]["language"],
                }
            )
            seen_notes.add(note["note_id"])
    return {
        "schema_version": 1,
        "study_version": argument["study_version"],
        "argument": {
            "argument_id": argument["argument_id"],
            "argument_version": argument["argument_version"],
        },
        "unit_key": section["section_id"],
        "operation": "draft",
        "supersedes": None,
        "translation_of": None,
        "section": section,
        "adjacent_context": {
            "before": "A seção anterior apresenta a tese universal como problema.",
            "after": "A seção seguinte examina a coexistência possível dos relatos.",
        },
        "editorial_scope": editorial_scope("draft"),
        "language": {"source": "pt-BR", "target": "pt-BR"},
        "text": (
            "No corpus sintético, a fonte em português relata melhora em parte das "
            "revisões, mas não permite atribuir causalidade à ferramenta [ref-1]. A "
            "fonte inglesa informa que várias revisões preservaram o erro original, "
            "contrariando a melhora universal na dimensão de precisão [ref-2]. O "
            "item sobre preferências de interface só foi lido pelo resumo e fica "
            "sem citação até o acesso ao texto integral."
        ),
        "claim_ids": claim_ids,
        "evidence_uses": evidence_uses,
        "results": [],
        "bibliography": bibliography,
        "pending_citations": [
            {
                "pending_id": "pendencia-texto-integral",
                "claim_id": "a4",
                "need": "Texto integral do item conhecido apenas por resumo.",
                "reason": "O fichamento registra acesso somente ao resumo.",
                "status": "pending",
            }
        ],
        "technical_terms": [
            {
                "term_id": "termo-precisao",
                "source_text": "precisão",
                "source_language": "pt-BR",
                "rendered_text": "precisão",
                "target_language": "pt-BR",
            },
            {
                "term_id": "termo-nexo-causal",
                "source_text": "nexo causal",
                "source_language": "pt-BR",
                "rendered_text": "nexo causal",
                "target_language": "pt-BR",
            },
        ],
        "qualifications": [
            {
                "qualification_id": "qualificacao-parcial",
                "claim_id": "a2",
                "text": "melhora em parte das revisões",
            },
            {
                "qualification_id": "qualificacao-precisao",
                "claim_id": "a3",
                "text": "na dimensão de precisão",
            },
        ],
        "substantive_proposals": [],
        "meaning_review": {
            "status": "pending_evidence",
            "assessment": (
                "O texto conserva o apoio parcial, o contraponto e a insuficiência do resumo."
            ),
        },
        "comparison": None,
        "roast_application": {"requested": False, "finding_ids": []},
        "ai_assistance": ai_assistance("draft"),
    }


def write_payload(path: Path, payload: dict[str, Any]) -> Path:
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def edit_payload(
    previous: dict[str, Any], *, text: str, substantive: bool = False
) -> dict[str, Any]:
    payload = {
        key: copy.deepcopy(value)
        for key, value in previous.items()
        if key
        not in {
            "study_id",
            "writing_id",
            "record_version",
            "recorded_at",
            "notice",
        }
    }
    payload["operation"] = "edit"
    payload["supersedes"] = previous["writing_id"]
    payload["translation_of"] = None
    payload["editorial_scope"] = editorial_scope("edit")
    payload["text"] = text
    payload["ai_assistance"] = ai_assistance("edit")
    payload["comparison"] = {
        "basis_writing_id": previous["writing_id"],
        "summary": "A linguagem foi revista com os vínculos e limites preservados.",
        "meaning_status": "preserved",
    }
    if substantive:
        payload["substantive_proposals"] = [
            {
                "proposal_id": "proposta-fortalecimento-universal",
                "kind": "conclusion",
                "description": "Fortalecer a conclusão para um efeito universal.",
                "proposed_text": "IA sempre melhora toda revisão acadêmica.",
                "reason": "A formulação excede o apoio parcial e ignora o contraponto.",
                "status": "awaiting_researcher_decision",
                "applied": False,
            }
        ]
        payload["meaning_review"] = {
            "status": "substantive_change_proposed",
            "assessment": (
                "O fortalecimento foi separado como proposta e não incorporado ao texto."
            ),
        }
        payload["comparison"]["meaning_status"] = "substantive_change_proposed"
    return payload


def translation_payload(previous: dict[str, Any]) -> dict[str, Any]:
    payload = {
        key: copy.deepcopy(value)
        for key, value in previous.items()
        if key
        not in {
            "study_id",
            "writing_id",
            "record_version",
            "recorded_at",
            "notice",
        }
    }
    payload["operation"] = "translate"
    payload["supersedes"] = None
    payload["translation_of"] = previous["writing_id"]
    payload["editorial_scope"] = editorial_scope("translate")
    payload["language"] = {"source": "pt-BR", "target": "en"}
    payload["text"] = (
        "In the synthetic corpus, the Portuguese source reports improvement in "
        "some revisions but does not support causal attribution to the tool [ref-1]. "
        "The English source reports that several revisions retained the original "
        "error, contradicting universal improvement in accuracy [ref-2]. The "
        "item on interface preferences was read only through its abstract and "
        "remains uncited until the full text is accessed."
    )
    payload["pending_citations"] = [
        {
            "pending_id": "pendencia-texto-integral",
            "claim_id": "a4",
            "need": "Full text of the item known only through its abstract.",
            "reason": "The note records abstract-only access.",
            "status": "pending",
        }
    ]
    payload["technical_terms"] = [
        {
            "term_id": "termo-precisao",
            "source_text": "precisão",
            "source_language": "pt-BR",
            "rendered_text": "accuracy",
            "target_language": "en",
        },
        {
            "term_id": "termo-nexo-causal",
            "source_text": "nexo causal",
            "source_language": "pt-BR",
            "rendered_text": "causal attribution",
            "target_language": "en",
        },
    ]
    payload["qualifications"] = [
        {
            "qualification_id": "qualificacao-parcial",
            "claim_id": "a2",
            "text": "improvement in some revisions",
        },
        {
            "qualification_id": "qualificacao-precisao",
            "claim_id": "a3",
            "text": "in the accuracy dimension",
        },
    ]
    payload["substantive_proposals"] = []
    payload["meaning_review"] = {
        "status": "pending_evidence",
        "assessment": "The translation keeps the qualifications, references, and pending item.",
    }
    payload["comparison"] = {
        "basis_writing_id": previous["writing_id"],
        "summary": "Tradução vinculada ao texto português, sem ampliar a conclusão.",
        "meaning_status": "preserved",
    }
    payload["ai_assistance"] = ai_assistance("translate")
    return payload


def record_payload(
    workspace: Path, study_id: str, name: str, payload: dict[str, Any]
) -> tuple[subprocess.CompletedProcess[str], dict[str, Any]]:
    payload_path = write_payload(workspace / name, payload)
    result = run_writing(
        "writing-record",
        "--workspace",
        str(workspace),
        "--study",
        study_id,
        "--writing-file",
        str(payload_path),
    )
    output = json.loads(result.stdout) if result.returncode == 0 else {}
    return result, output


def test_redige_edita_marca_fortalecimento_e_traduz_unidade_real(
    tmp_path: Path,
) -> None:
    study_id, study = copied_study(tmp_path)
    argument = active_argument(study)

    drafted_result, drafted_output = record_payload(
        tmp_path, study_id, "rascunho.json", base_payload(study)
    )
    assert drafted_result.returncode == 0, drafted_result.stderr
    drafted = drafted_output["writing"]
    assert drafted["record_version"] == 1
    assert drafted["argument"] == {
        "argument_id": argument["argument_id"],
        "argument_version": argument["argument_version"],
    }
    assert drafted["section"]["function"] == next(
        item["function"]
        for item in argument["sections"]
        if item["section_id"] == "posicoes"
    )
    assert {item["support"] for item in drafted["evidence_uses"]} == {
        "partial",
        "contrary",
    }
    assert drafted["pending_citations"][0]["status"] == "pending"
    assert drafted["pending_citations"][0]["claim_id"] == "a4"
    assert "a4" not in {item["claim_id"] for item in drafted["evidence_uses"]}
    draft_path = study / "escrita" / f"{drafted['writing_id']}.json"
    draft_bytes = draft_path.read_bytes()

    edited_text = drafted["text"].replace(
        "fica sem citação", "permanece sem citação"
    )
    edited_input = edit_payload(drafted, text=edited_text)
    edited_result, edited_output = record_payload(
        tmp_path, study_id, "edicao.json", edited_input
    )
    assert edited_result.returncode == 0, edited_result.stderr
    edited = edited_output["writing"]
    assert edited["record_version"] == 2
    assert edited["supersedes"] == drafted["writing_id"]
    assert edited["bibliography"] == drafted["bibliography"]
    assert draft_path.read_bytes() == draft_bytes

    strengthened_input = edit_payload(edited, text=edited["text"], substantive=True)
    strengthened_result, strengthened_output = record_payload(
        tmp_path, study_id, "fortalecimento.json", strengthened_input
    )
    assert strengthened_result.returncode == 0, strengthened_result.stderr
    strengthened = strengthened_output["writing"]
    proposal = strengthened["substantive_proposals"][0]
    assert proposal["status"] == "awaiting_researcher_decision"
    assert proposal["applied"] is False
    assert proposal["proposed_text"] not in strengthened["text"]
    assert strengthened["comparison"]["meaning_status"] == "substantive_change_proposed"

    translated_input = translation_payload(strengthened)
    translated_result, translated_output = record_payload(
        tmp_path, study_id, "traducao.json", translated_input
    )
    assert translated_result.returncode == 0, translated_result.stderr
    translated = translated_output["writing"]
    assert translated["record_version"] == 4
    assert translated["translation_of"] == strengthened["writing_id"]
    assert translated["language"] == {"source": "pt-BR", "target": "en"}
    assert translated["bibliography"] == strengthened["bibliography"]
    assert {item["qualification_id"] for item in translated["qualifications"]} == {
        item["qualification_id"] for item in strengthened["qualifications"]
    }
    assert {item["term_id"] for item in translated["technical_terms"]} == {
        item["term_id"] for item in strengthened["technical_terms"]
    }
    registry = read_json(study / "escrita" / "registro.json")
    assert registry["version"] == 4
    assert registry["current_by_unit"]["posicoes"] == {
        "en": translated["writing_id"],
        "pt-BR": strengthened["writing_id"],
    }
    assert len(registry["history"]) == 4
    for version in range(1, 5):
        assert (study / "escrita" / "versoes" / f"{version:06d}.json").is_file()


def test_resumo_nao_sustenta_citacao_e_fica_em_pendencia(tmp_path: Path) -> None:
    study_id, study = copied_study(tmp_path)
    argument = active_argument(study)
    claim = next(item for item in argument["claims"] if item["claim_id"] == "a4")
    evidence = claim["evidence"][0]
    note = note_by_id(study, evidence["note_id"])
    assert note["source_reference"]["access"]["scope"] == "abstract"

    payload = base_payload(study)
    payload["pending_citations"] = []
    payload["evidence_uses"].append(
        {
            "use_id": "uso-resumo",
            "claim_id": "a4",
            "citation_id": "ref-resumo",
            **evidence,
            "locator": {
                "start_line": note["passage"]["start_line"],
                "end_line": note["passage"]["end_line"],
            },
        }
    )
    payload["bibliography"].append(
        {
            "citation_id": "ref-resumo",
            "note_id": note["note_id"],
            "source_id": note["source_id"],
            "source_sha256": note["source_sha256"],
            "work_id": note["source_reference"]["work_id"],
            "title": note["source_reference"]["title"],
            "language": note["source_reference"]["language"],
        }
    )
    payload["text"] += " O resumo trata de preferências de interface [ref-resumo]."
    refused, _ = record_payload(tmp_path, study_id, "citacao-resumo.json", payload)

    assert refused.returncode == 2
    assert "Fichamento sem texto integral não sustenta afirmação" in refused.stderr
    assert "pending_citations" in refused.stderr
    assert not (study / "escrita").exists()

    accepted, output = record_payload(tmp_path, study_id, "pendencia-resumo.json", base_payload(study))
    assert accepted.returncode == 0, accepted.stderr
    assert output["writing"]["pending_citations"][0]["claim_id"] == "a4"


def test_parafrase_usa_literal_no_dossie_sem_transcreve_lo_na_prosa(tmp_path: Path) -> None:
    study_id, study = copied_study(tmp_path)
    payload = base_payload(study)
    first_note = note_by_id(study, payload["evidence_uses"][0]["note_id"])
    assert first_note["passage"]["text"] not in payload["text"]

    result, output = record_payload(tmp_path, study_id, "parafrase-documentada.json", payload)

    assert result.returncode == 0, result.stderr
    assert output["writing"]["evidence_uses"][0]["locator"] == {
        "start_line": first_note["passage"]["start_line"],
        "end_line": first_note["passage"]["end_line"],
    }


def test_edicao_e_traducao_preservam_identidade_das_qualificacoes(tmp_path: Path) -> None:
    study_id, study = copied_study(tmp_path)
    drafted_result, drafted_output = record_payload(
        tmp_path, study_id, "rascunho-protegido.json", base_payload(study)
    )
    assert drafted_result.returncode == 0, drafted_result.stderr
    drafted = drafted_output["writing"]

    for operation, payload in (
        ("edicao", edit_payload(drafted, text=drafted["text"])),
        ("traducao", translation_payload(drafted)),
    ):
        payload["qualifications"].pop()
        result, _ = record_payload(tmp_path, study_id, f"{operation}-sem-qualificacao.json", payload)
        assert result.returncode == 2
        assert "qualificações" in result.stderr

    alterada = translation_payload(drafted)
    alterada["qualifications"][0]["claim_id"] = "a3"
    result, _ = record_payload(tmp_path, study_id, "qualificacao-outra-afirmacao.json", alterada)
    assert result.returncode == 2
    assert "qualificações" in result.stderr

    alterada = edit_payload(drafted, text=drafted["text"])
    alterada["evidence_uses"][0]["locator"]["end_line"] += 1
    result, _ = record_payload(tmp_path, study_id, "localizador-alterado.json", alterada)
    assert result.returncode == 2
    assert "Localizador" in result.stderr

    result, output = record_payload(tmp_path, study_id, "traducao-valida.json", translation_payload(drafted))
    assert result.returncode == 0, result.stderr
    assert output["writing"]["qualifications"][0]["text"] != drafted["qualifications"][0]["text"]


def test_edicao_fiel_nao_e_julgada_por_negacoes_ou_ordem_lexical(tmp_path: Path) -> None:
    study_id, study = copied_study(tmp_path)
    payload = base_payload(study)
    payload["text"] += " O limite não é irrelevante."
    result, output = record_payload(tmp_path, study_id, "base-negacao.json", payload)
    assert result.returncode == 0, result.stderr
    drafted = output["writing"]
    # Reordenar as frases inteiras conserva a atribuição de cada remissão.
    sentences = drafted["text"].split(". ")
    sentences[0], sentences[1] = sentences[1], sentences[0]
    edited = edit_payload(drafted, text=". ".join(sentences).replace("não é irrelevante", "é relevante"))
    edited["meaning_review"]["assessment"] = "A revisão declarada conserva o limite e as atribuições ao reordenar as frases e eliminar a dupla negação."
    result, output = record_payload(tmp_path, study_id, "edicao-fiel.json", edited)
    assert result.returncode == 0, result.stderr
    assert "é relevante" in output["writing"]["text"]
    assert "não certifica apoio semântico" in output["writing"]["notice"]

    invalid = edit_payload(output["writing"], text=output["writing"]["text"])
    invalid["comparison"]["meaning_status"] = "changed"
    result, _ = record_payload(tmp_path, study_id, "declaracao-incompativel.json", invalid)
    assert result.returncode == 2
    assert "Comparação" in result.stderr


def test_fonte_inexistente_vira_pendencia_sem_citacao_inventada(
    tmp_path: Path,
) -> None:
    study_id, study = copied_study(tmp_path)
    invalid = base_payload(study)
    invalid["evidence_uses"][0]["note_id"] = (
        "fichamento-11111111-1111-4111-8111-111111111111"
    )
    invalid_result, _ = record_payload(
        tmp_path, study_id, "citacao-inexistente.json", invalid
    )

    assert invalid_result.returncode == 2
    assert "fichamento" in invalid_result.stderr.lower()
    assert not (study / "escrita").exists()

    pending = base_payload(study)
    removed = pending["evidence_uses"].pop(0)
    pending["bibliography"] = [
        item
        for item in pending["bibliography"]
        if item["citation_id"] != removed["citation_id"]
    ]
    pending["pending_citations"].append(
        {
            "pending_id": "pendencia-fonte-a2",
            "claim_id": "a2",
            "need": "Fonte adicional para sustentar a extensão pretendida.",
            "reason": "Nenhuma fonte existente foi julgada suficiente para esse uso.",
            "status": "pending",
        }
    )
    valid_result, valid_output = record_payload(
        tmp_path, study_id, "citacao-pendente.json", pending
    )

    assert valid_result.returncode == 0, valid_result.stderr
    recorded = valid_output["writing"]
    assert "pendencia-fonte-a2" in {
        item["pending_id"] for item in recorded["pending_citations"]
    }
    assert removed["note_id"] not in {
        item["note_id"] for item in recorded["bibliography"]
    }


def test_rejeita_troca_de_citation_id_e_preserva_caso_valido(
    tmp_path: Path,
) -> None:
    study_id, study = copied_study(tmp_path)
    swapped = base_payload(study)
    first_id = swapped["bibliography"][0]["citation_id"]
    second_id = swapped["bibliography"][1]["citation_id"]
    swapped["bibliography"][0]["citation_id"] = second_id
    swapped["bibliography"][1]["citation_id"] = first_id

    swapped_result, _ = record_payload(
        tmp_path, study_id, "bibliografia-trocada.json", swapped
    )

    assert swapped_result.returncode == 2
    assert "citation_id" in swapped_result.stderr
    assert not (study / "escrita").exists()

    valid_result, valid_output = record_payload(
        tmp_path, study_id, "bibliografia-valida.json", base_payload(study)
    )
    assert valid_result.returncode == 0, valid_result.stderr
    assert valid_output["writing"]["bibliography"] == base_payload(study)["bibliography"]


def test_falha_por_limite_remove_parcial_e_permite_nova_tentativa(
    tmp_path: Path,
) -> None:
    study_id, study = copied_study(tmp_path)
    payload_path = write_payload(tmp_path / "rascunho-limitado.json", base_payload(study))
    args = (
        "writing-record",
        "--workspace",
        str(tmp_path),
        "--study",
        study_id,
        "--writing-file",
        str(payload_path),
    )

    limited = run_writing_with_file_limit(256, *args)

    assert limited.returncode == 2
    writing_root = study / "escrita"
    assert not writing_root.exists() or not any(
        path.is_file() for path in writing_root.rglob("*")
    )

    retried = run_writing(*args)
    assert retried.returncode == 0, retried.stderr
    output = json.loads(retried.stdout)
    assert output["registry_version"] == 1
    assert len(list(writing_root.glob("escrita-*.json"))) == 1


def test_aceita_resultado_fornecido_com_proveniencia_local(tmp_path: Path) -> None:
    study_id, study = copied_study(tmp_path)
    result_path = study / "resultados" / "resultado-sintetico.json"
    result_path.parent.mkdir()
    result_path.write_bytes(b'{"medida": "sintetica"}\n')
    payload = base_payload(study)
    payload["results"] = [
        {
            "result_id": "resultado-sintetico",
            "statement": "Resultado fornecido apenas para testar a trilha local.",
            "artifact": {
                "relative_path": result_path.relative_to(study).as_posix(),
                "sha256": hashlib.sha256(result_path.read_bytes()).hexdigest(),
                "version": "fixture-1",
            },
        }
    ]

    result, output = record_payload(tmp_path, study_id, "com-resultado.json", payload)

    assert result.returncode == 0, result.stderr
    assert output["writing"]["results"] == payload["results"]


def test_recusa_aplicar_achado_de_roast_e_remete_ao_ticket_12(
    tmp_path: Path,
) -> None:
    study_id, study = copied_study(tmp_path)
    payload = base_payload(study)
    payload["roast_application"] = {
        "requested": True,
        "finding_ids": ["achado-1"],
    }

    result, _ = record_payload(tmp_path, study_id, "aplicar-roast.json", payload)

    assert result.returncode == 2
    assert "ticket 12" in result.stderr.lower()
    assert not (study / "escrita").exists()


def test_expoe_main_e_add_commands_sem_integracao_no_parser_central() -> None:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)

    writing.add_commands(subparsers)
    parsed = parser.parse_args(
        [
            "writing-record",
            "--workspace",
            "/tmp/workspace-sintetico",
            "--study",
            "estudo-11111111-1111-4111-8111-111111111111",
            "--writing-file",
            "/tmp/unidade-sintetica.json",
        ]
    )

    assert callable(writing.main)
    assert parsed.handler is writing.command_writing_record
