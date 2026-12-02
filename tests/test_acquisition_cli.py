import argparse
import copy
import json
import shutil
import subprocess
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from academic_research import acquisition


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def open_study(workspace: Path) -> str:
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "academic_research",
            "open",
            "--workspace",
            str(workspace),
            "--idea",
            "[CASO SINTÉTICO] Testar aquisição autorizada.",
            "--mode",
            "gerenciada",
        ],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return str(json.loads(result.stdout)["study_id"])


def synthetic_pdf(
    path: Path,
    *,
    title: str,
    doi: str,
    complete: bool = True,
    metadata: bool = True,
    info: dict[str, str] | None = None,
) -> None:
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R >>",
        b"<< /Length 0 >>\nstream\n\nendstream",
    ]
    if metadata:
        entries = info if info is not None else {"Title": title, "Subject": f"DOI: {doi}"}
        fields = " ".join(f"/{key} ({value})" for key, value in entries.items())
        objects.append(f"<< {fields} >>".encode("ascii"))
    content = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number, body in enumerate(objects, start=1):
        offsets.append(len(content))
        content.extend(f"{number} 0 obj\n".encode("ascii"))
        content.extend(body)
        content.extend(b"\nendobj\n")
    xref_offset = len(content)
    content.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    content.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        content.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    content.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R"
            f"{' /Info 5 0 R' if metadata else ''} >>\n"
            f"startxref\n{xref_offset}\n"
        ).encode("ascii")
    )
    content.extend(b"%%EOF\n" if complete else b"")
    path.write_bytes(bytes(content))


@contextmanager
def controlled_http_server(
    responses: list[tuple[str, bytes]],
) -> Iterator[tuple[str, dict[str, int]]]:
    state = {"requests": 0}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            index = min(state["requests"], len(responses) - 1)
            media_type, body = responses[index]
            state["requests"] += 1
            self.send_response(200)
            self.send_header("Content-Type", media_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            return

    try:
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    except PermissionError:
        pytest.skip("runtime impede bind de servidor HTTP local controlado")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        address = server.server_address
        raw_host, raw_port = address[0], address[1]
        host = raw_host.decode("ascii") if isinstance(raw_host, bytes) else str(raw_host)
        port = int(raw_port)
        yield f"http://{host}:{port}/documento.pdf", state
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def observed_receipt(
    *,
    receipt_id: str,
    work_id: str,
    operation: str,
    tool_name: str | None,
    parameters: dict[str, Any],
    result: dict[str, Any] | None = None,
    error: str | None = None,
) -> dict[str, Any]:
    receipt: dict[str, Any] = {
        "receipt_id": receipt_id,
        "work_id": work_id,
        "operation": operation,
        "observed_at": "2026-09-13T17:00:00+00:00",
        "status": "failed" if error is not None else "succeeded",
        "scope": {"library_key": "users/0", "collection_key": "COLL-SYNTHETIC"},
        "result": result,
        "error": error,
        "evidence": {
            "source": (
                "researcher_decision_record"
                if operation == "resolve_ambiguity"
                else "host_tool_result"
            ),
            "observation_sha256": (
                acquisition.canonical_sha256({"error": error})
                if result is None
                else acquisition.canonical_sha256(result)
            ),
        },
    }
    if tool_name is not None:
        receipt["tool"] = {"name": tool_name, "parameters": parameters}
    return receipt


def use_host_receipts(payload: dict[str, object], receipts: list[dict[str, Any]]) -> None:
    payload["zotero"] = {
        "mode": "host_observed_receipts",
        "capability_observation": {
            "observed_at": "2026-09-13T16:00:00+00:00",
            "method": "inventario_controlado_de_ferramentas_do_host",
            "tools": [
                {
                    "name": "synthetic_zotero_search",
                    "parameters": ["query", "library_key", "collection_key"],
                },
                {
                    "name": "synthetic_zotero_create",
                    "parameters": ["record", "library_key", "collection_key"],
                },
                {
                    "name": "synthetic_zotero_item",
                    "parameters": ["item_key", "library_key"],
                },
                {
                    "name": "synthetic_zotero_attach",
                    "parameters": ["item_key", "file_path", "collection_key"],
                },
                {
                    "name": "synthetic_zotero_children",
                    "parameters": ["item_key", "library_key"],
                },
            ],
        },
        "receipts": receipts,
        "export": {"path": "referencias/references.bib"},
    }


def base_payload(tmp_path: Path, source: Path) -> dict[str, object]:
    return {
        "schema_version": 1,
        "batch_id": "lote-sintetico-05",
        "case": "synthetic_ticket_05",
        "policy": {
            "authorized": True,
            "destination": "fontes-adquiridas",
            "allowed_routes": [
                "existing_attachment",
                "open_publication",
                "repository",
                "authorized_manuscript",
                "authenticated_institutional",
            ],
            "max_attempts_per_route": 2,
            "library": {
                "library_key": "users/0",
                "collection_key": "COLL-SYNTHETIC",
            },
            "zotero_write_authorized": True,
        },
        "zotero": {
            "mode": "controlled_simulation",
            "capability_observation": {
                "observed_at": "2026-09-13T16:00:00+00:00",
                "method": "inventario_de_ferramentas_do_host",
                "tools": [],
            },
            "simulation": {"library_path": str(tmp_path / "biblioteca-simulada.json")},
            "export": {"path": "referencias/references.bib"},
        },
        "works": [
            {
                "work_id": "obra-central-v1",
                "study_key": "obra-central",
                "version_key": "versao-publicada",
                "title": "Documento sintetico central",
                "authors": ["Autoria Sintetica"],
                "year": 2026,
                "importance": "core",
                "identifiers": {
                    "doi": "doi:synthetic-central",
                    "library_key": "users/0",
                    "item_key": None,
                    "citekey": "syntheticCentral2026",
                },
                "expected_document": {
                    "media_type": "application/pdf",
                    "title": "Documento sintetico central",
                    "doi": "doi:synthetic-central",
                },
                "routes": [
                    {
                        "kind": "open_publication",
                        "status": "available",
                        "source_path": str(source),
                        "origin": "controlled_local_document",
                        "retrieved_at": "2026-09-13T16:01:00+00:00",
                        "access_type": "open",
                    }
                ],
            }
        ],
    }


def write_payload(path: Path, payload: dict[str, object]) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def test_lote_autorizado_verifica_documento_e_organiza_biblioteca_simulada(
    tmp_path: Path, capsys: object
) -> None:
    study_id = open_study(tmp_path)
    source = tmp_path / "documento-controlado.pdf"
    synthetic_pdf(
        source,
        title="Documento sintetico central",
        doi="doi:synthetic-central",
    )
    payload_path = tmp_path / "lote.json"
    write_payload(payload_path, base_payload(tmp_path, source))

    result = acquisition.main(
        [
            "run",
            "--workspace",
            str(tmp_path),
            "--study",
            study_id,
            "--input",
            str(payload_path),
        ]
    )

    assert result == 0
    output = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    work = output["batch"]["works"][0]
    assert work["status"] == "complete"
    assert work["document"]["checks"] == {
        "magic_bytes": "passed",
        "pdf_structure": "passed",
        "opened": "passed",
        "metadata_compatibility": "passed",
    }
    assert Path(work["document"]["path"]).is_file()
    assert work["document"]["parser"]["name"] == "pdfinfo"
    assert Path(work["document"]["parser"]["path"]).is_file()
    assert work["identifiers"] == {
        "doi": "doi:synthetic-central",
        "library_key": "users/0",
        "item_key": work["zotero"]["item_key"],
        "citekey": "syntheticCentral2026",
    }
    assert work["zotero"]["post_write_verification"] == {
        "item": "verified",
        "metadata": "verified",
        "attachment": "verified",
    }
    library = json.loads((tmp_path / "biblioteca-simulada.json").read_text())
    assert len(library["items"]) == 1
    assert library["items"][0]["collections"] == ["COLL-SYNTHETIC"]
    assert len(library["items"][0]["attachments"]) == 1
    exported = tmp_path / "estudos" / study_id / "referencias" / "references.bib"
    assert exported.read_text(encoding="utf-8").count("@article{") == 1

    shown = acquisition.main(
        [
            "show",
            "--workspace",
            str(tmp_path),
            "--study",
            study_id,
            "--batch",
            "lote-sintetico-05",
        ]
    )
    assert shown == 0
    shown_output = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    assert shown_output["batch"]["input_fingerprint"] == output["batch"]["input_fingerprint"]


def test_add_commands_expoe_grupo_para_integracao_futura() -> None:
    root = argparse.ArgumentParser()
    subparsers = root.add_subparsers(dest="command", required=True)
    acquisition.add_commands(subparsers)

    args = root.parse_args(
        [
            "acquisition",
            "show",
            "--workspace",
            "/tmp/controlado",
            "--study",
            "estudo-00000000-0000-0000-0000-000000000000",
            "--batch",
            "lote-sintetico-05",
        ]
    )

    assert args.handler is acquisition.command_show


def test_lote_preserva_inacessivel_e_quarentena_incompativel(
    tmp_path: Path, capsys: object
) -> None:
    study_id = open_study(tmp_path)
    valid = tmp_path / "valido.pdf"
    synthetic_pdf(valid, title="Documento sintetico central", doi="doi:synthetic-central")
    incompatible = tmp_path / "resposta-incompativel.pdf"
    synthetic_pdf(
        incompatible,
        title="Outro documento sintetico",
        doi="doi:synthetic-other",
    )
    payload = base_payload(tmp_path, valid)
    template = copy.deepcopy(payload["works"][0])  # type: ignore[index]
    inaccessible = copy.deepcopy(template)
    inaccessible.update(
        work_id="obra-inacessivel",
        study_key="obra-inacessivel",
        version_key="versao-registro",
        title="Obra sintetica central inacessivel",
        identifiers={
            "doi": "doi:synthetic-inaccessible",
            "library_key": "users/0",
            "item_key": None,
            "citekey": "syntheticInaccessible2026",
        },
        expected_document={
            "media_type": "application/pdf",
            "title": "Obra sintetica central inacessivel",
            "doi": "doi:synthetic-inaccessible",
        },
        routes=[
            {
                "kind": "open_publication",
                "status": "unavailable",
                "origin": "controlled_local_service",
                "retrieved_at": "2026-09-13T16:02:00+00:00",
                "access_type": "open",
            },
            {
                "kind": "repository",
                "status": "unavailable",
                "origin": "controlled_local_service",
                "retrieved_at": "2026-09-13T16:03:00+00:00",
                "access_type": "repository",
            },
        ],
    )
    mismatched = copy.deepcopy(template)
    mismatched.update(
        work_id="obra-incompativel",
        study_key="obra-incompativel",
        version_key="versao-resposta",
        title="Documento sintetico esperado",
        identifiers={
            "doi": "doi:synthetic-expected",
            "library_key": "users/0",
            "item_key": None,
            "citekey": "syntheticExpected2026",
        },
        expected_document={
            "media_type": "application/pdf",
            "title": "Documento sintetico esperado",
            "doi": "doi:synthetic-expected",
        },
        routes=[
            {
                "kind": "repository",
                "status": "available",
                "source_path": str(incompatible),
                "origin": "controlled_local_document",
                "retrieved_at": "2026-09-13T16:04:00+00:00",
                "access_type": "repository",
            }
        ],
    )
    payload["works"] = [template, inaccessible, mismatched]
    payload_path = tmp_path / "lote-com-pendencias.json"
    write_payload(payload_path, payload)

    result = acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    )

    assert result == 0
    output = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    states = {work["work_id"]: work for work in output["batch"]["works"]}
    assert states["obra-inacessivel"]["status"] == "pending_access"
    assert states["obra-inacessivel"]["document"] is None
    assert [attempt["kind"] for attempt in states["obra-inacessivel"]["route_attempts"]] == [
        "open_publication",
        "repository",
    ]
    assert states["obra-inacessivel"]["importance"] == "core"
    assert states["obra-incompativel"]["status"] == "quarantined"
    assert states["obra-incompativel"]["document"]["quarantined"] is True
    assert "incompatível" in states["obra-incompativel"]["document"]["reason"]
    assert output["batch"]["status"] == "partial"


def test_retomada_reconcilia_item_criado_antes_da_falha_sem_duplicar(
    tmp_path: Path, capsys: object
) -> None:
    study_id = open_study(tmp_path)
    source = tmp_path / "documento-controlado.pdf"
    synthetic_pdf(source, title="Documento sintetico central", doi="doi:synthetic-central")
    payload = base_payload(tmp_path, source)
    payload["zotero"]["simulation"]["fail_after_item_creation_once"] = [  # type: ignore[index]
        "obra-central-v1"
    ]
    payload_path = tmp_path / "lote-retomavel.json"
    write_payload(payload_path, payload)

    first = acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    )
    first_output = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    first_item_key = first_output["batch"]["works"][0]["zotero"]["item_key"]
    library_after_failure = json.loads(
        (tmp_path / "biblioteca-simulada.json").read_text(encoding="utf-8")
    )

    second = acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    )
    second_output = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    library_after_resume = json.loads(
        (tmp_path / "biblioteca-simulada.json").read_text(encoding="utf-8")
    )

    assert first == second == 0
    assert first_output["batch"]["works"][0]["status"] == "partial_zotero"
    assert library_after_failure["items"][0]["attachments"] == []
    resumed = second_output["batch"]
    assert resumed["run_count"] == 2
    assert resumed["works"][0]["status"] == "complete"
    assert resumed["works"][0]["zotero"]["item_state"] == "reconciled_existing"
    assert resumed["works"][0]["zotero"]["item_key"] == first_item_key
    assert len(resumed["works"][0]["route_attempts"]) == 1
    assert len(library_after_resume["items"]) == 1
    assert len(library_after_resume["items"][0]["attachments"]) == 1
    assert [entry["status"] for entry in resumed["attempt_history"]] == [
        "partial",
        "complete",
    ]


def test_correspondencia_zotero_ambigua_bloqueia_escolha_do_primeiro_item(
    tmp_path: Path, capsys: object
) -> None:
    study_id = open_study(tmp_path)
    source = tmp_path / "documento-controlado.pdf"
    synthetic_pdf(source, title="Documento sintetico central", doi="doi:synthetic-central")
    payload = base_payload(tmp_path, source)
    library_path = tmp_path / "biblioteca-simulada.json"
    library_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "kind": "synthetic_zotero_library",
                "items": [
                    {
                        "item_key": "ITEM-A",
                        "library_key": "users/0",
                        "title": "Documento sintetico central",
                        "identifiers": {
                            "doi": "doi:synthetic-central",
                            "citekey": "syntheticCentral2026",
                        },
                        "collections": ["COLL-SYNTHETIC"],
                        "attachments": [],
                    },
                    {
                        "item_key": "ITEM-B",
                        "library_key": "users/0",
                        "title": "Registro duplicado controlado",
                        "identifiers": {
                            "doi": "doi:synthetic-central",
                            "citekey": "outraChave2026",
                        },
                        "collections": ["COLL-SYNTHETIC"],
                        "attachments": [],
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    payload_path = tmp_path / "lote-ambiguo.json"
    write_payload(payload_path, payload)

    result = acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    )

    assert result == 0
    output = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    work = output["batch"]["works"][0]
    assert work["status"] == "blocked_ambiguous"
    assert work["zotero"]["candidates"] == ["ITEM-A", "ITEM-B"]
    assert work["zotero"]["decision"] == "researcher_resolution_required"
    assert work["identifiers"] == {
        "doi": "doi:synthetic-central",
        "library_key": "users/0",
        "item_key": None,
        "citekey": "syntheticCentral2026",
    }
    persisted = json.loads(library_path.read_text(encoding="utf-8"))
    assert len(persisted["items"]) == 2
    assert all(item["attachments"] == [] for item in persisted["items"])


def test_sem_conector_mantem_arquivo_exportacao_e_contrato_sem_inferir_desinstalacao(
    tmp_path: Path, capsys: object
) -> None:
    study_id = open_study(tmp_path)
    source = tmp_path / "documento-controlado.pdf"
    synthetic_pdf(source, title="Documento sintetico central", doi="doi:synthetic-central")
    payload = base_payload(tmp_path, source)
    payload["zotero"] = {
        "mode": "not_executed",
        "capability_observation": {
            "observed_at": "2026-09-13T16:00:00+00:00",
            "method": "inventario_de_ferramentas_do_host",
            "tools": [],
        },
        "export": {"path": "referencias/references.bib"},
    }
    payload_path = tmp_path / "lote-sem-conector.json"
    write_payload(payload_path, payload)

    result = acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    )

    assert result == 0
    output = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    batch = output["batch"]
    assert batch["works"][0]["status"] == "partial_zotero_unavailable"
    assert batch["works"][0]["document"]["checks"]["metadata_compatibility"] == "passed"
    assert batch["export"]["state"] == "verified"
    assert Path(batch["export"]["path"]).is_file()
    assert batch["zotero_contract"]["availability_state"] == "not_exposed"
    assert batch["zotero_contract"]["installation_inference"] == "none"
    assert batch["zotero_contract"]["execution_boundary"] == {
        "python_helper": "not_executed",
        "receipt_authenticity": "not_applicable",
    }
    assert not (tmp_path / "biblioteca-simulada.json").exists()


def test_magic_bytes_pdf_nao_bastam_para_declarar_documento_compativel(
    tmp_path: Path, capsys: object
) -> None:
    study_id = open_study(tmp_path)
    source = tmp_path / "somente-assinatura.pdf"
    source.write_bytes(b"%PDF-1.7\nconteudo truncado")
    payload_path = tmp_path / "lote-pdf-truncado.json"
    write_payload(payload_path, base_payload(tmp_path, source))

    result = acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    )

    assert result == 0
    output = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    work = output["batch"]["works"][0]
    assert work["status"] == "quarantined"
    assert work["document"]["checks"] == {
        "magic_bytes": "passed",
        "pdf_structure": "failed",
        "opened": "failed",
        "metadata_compatibility": "not_checked",
    }
    assert "verificador limitado" in output["notice"]


def test_marcadores_pdf_sem_abertura_real_nao_passam_como_documento(
    tmp_path: Path, capsys: object
) -> None:
    study_id = open_study(tmp_path)
    source = tmp_path / "pseudo-documento.pdf"
    source.write_bytes(
        b"%PDF-1.4\n1 0 obj\n<< /Title (Documento sintetico central) "
        b"/Subject (DOI: doi:synthetic-central) >>\nendobj\n"
        b"xref\ntrailer\nstartxref\n0\n%%EOF\n"
    )
    payload_path = tmp_path / "lote-pseudo-pdf.json"
    write_payload(payload_path, base_payload(tmp_path, source))

    result = acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    )

    assert result == 0
    output = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    checks = output["batch"]["works"][0]["document"]["checks"]
    assert checks["magic_bytes"] == "passed"
    assert checks["opened"] == "failed"
    assert output["batch"]["works"][0]["status"] == "quarantined"


def test_pdf_2_valido_e_aberto_nao_depende_de_marcadores_pdf_1(
    tmp_path: Path, capsys: object
) -> None:
    study_id = open_study(tmp_path)
    source = tmp_path / "documento-pdf-2.pdf"
    synthetic_pdf(
        source,
        title="Documento sintetico central",
        doi="doi:synthetic-central",
    )
    content = source.read_bytes()
    assert content.startswith(b"%PDF-1.4")
    source.write_bytes(b"%PDF-2.0" + content[len(b"%PDF-1.4") :])
    payload_path = tmp_path / "lote-pdf-2.json"
    write_payload(payload_path, base_payload(tmp_path, source))

    assert acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    ) == 0
    work = json.loads(capsys.readouterr().out)["batch"]["works"][0]  # type: ignore[attr-defined]

    assert work["document"]["checks"]["magic_bytes"] == "passed"
    assert work["document"]["checks"]["pdf_structure"] == "passed"
    assert work["document"]["checks"]["opened"] == "passed"


def test_retomada_nunca_reutiliza_quarentena_como_documento_verificado(
    tmp_path: Path, capsys: object
) -> None:
    study_id = open_study(tmp_path)
    source = tmp_path / "documento-corrigivel.pdf"
    synthetic_pdf(source, title="Titulo incompativel", doi="doi:synthetic-other")
    payload = base_payload(tmp_path, source)
    payload_path = tmp_path / "lote-corrigivel.json"
    write_payload(payload_path, payload)

    assert acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    ) == 0
    first = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    assert first["batch"]["works"][0]["status"] == "quarantined"

    synthetic_pdf(source, title="Documento sintetico central", doi="doi:synthetic-central")
    assert acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    ) == 0
    resumed = json.loads(capsys.readouterr().out)["batch"]["works"][0]  # type: ignore[attr-defined]

    assert resumed["status"] == "complete"
    assert resumed["document"]["quarantined"] is False
    assert resumed["document"]["checks"]["opened"] == "passed"
    assert len(resumed["route_attempts"]) == 2


def test_versoes_da_mesma_obra_permanecem_distintas_no_lote(
    tmp_path: Path, capsys: object
) -> None:
    study_id = open_study(tmp_path)
    published = tmp_path / "publicada.pdf"
    manuscript = tmp_path / "manuscrito.pdf"
    synthetic_pdf(published, title="Documento sintetico central", doi="doi:synthetic-central")
    synthetic_pdf(
        manuscript,
        title="Documento sintetico central - manuscrito",
        doi="doi:synthetic-manuscript",
    )
    payload = base_payload(tmp_path, published)
    second = copy.deepcopy(payload["works"][0])  # type: ignore[index]
    second.update(
        work_id="obra-central-manuscrito",
        version_key="manuscrito-autorizado",
        title="Documento sintetico central - manuscrito",
        identifiers={
            "doi": "doi:synthetic-manuscript",
            "library_key": "users/0",
            "item_key": None,
            "citekey": "syntheticCentralManuscript2026",
        },
        expected_document={
            "media_type": "application/pdf",
            "title": "Documento sintetico central - manuscrito",
            "doi": "doi:synthetic-manuscript",
        },
        routes=[
            {
                "kind": "authorized_manuscript",
                "status": "available",
                "source_path": str(manuscript),
                "origin": "controlled_local_document",
                "retrieved_at": "2026-09-13T16:05:00+00:00",
                "access_type": "authorized_manuscript",
            }
        ],
    )
    payload["works"] = [payload["works"][0], second]  # type: ignore[index]
    payload_path = tmp_path / "lote-versoes.json"
    write_payload(payload_path, payload)

    result = acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    )

    assert result == 0
    output = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    batch = output["batch"]
    assert batch["version_inventory"] == {
        "obra-central": ["versao-publicada", "manuscrito-autorizado"]
    }
    assert len({work["document"]["path"] for work in batch["works"]}) == 2
    assert len({work["document"]["sha256"] for work in batch["works"]}) == 2
    library = json.loads((tmp_path / "biblioteca-simulada.json").read_text())
    assert len(library["items"]) == 2


def test_rota_institucional_sem_sessao_autenticada_observada_e_rejeitada(
    tmp_path: Path, capsys: object
) -> None:
    study_id = open_study(tmp_path)
    source = tmp_path / "documento-controlado.pdf"
    synthetic_pdf(source, title="Documento sintetico central", doi="doi:synthetic-central")
    payload = base_payload(tmp_path, source)
    payload["works"][0]["routes"] = [  # type: ignore[index]
        {
            "kind": "authenticated_institutional",
            "status": "available",
            "source_path": str(source),
            "origin": "controlled_local_document",
            "retrieved_at": "2026-09-13T16:06:00+00:00",
            "access_type": "institutional",
        }
    ]
    payload_path = tmp_path / "lote-sem-autenticacao-observada.json"
    write_payload(payload_path, payload)

    result = acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    )

    assert result == 2
    assert "sessão autenticada observada" in capsys.readouterr().err  # type: ignore[attr-defined]
    study_dir = tmp_path / "estudos" / study_id
    assert not (study_dir / "fontes-adquiridas").exists()
    assert not (tmp_path / "biblioteca-simulada.json").exists()


def test_tentativas_de_acesso_sao_delimitadas_entre_retomadas(
    tmp_path: Path, capsys: object
) -> None:
    study_id = open_study(tmp_path)
    unused = tmp_path / "nao-usado.pdf"
    payload = base_payload(tmp_path, unused)
    payload["works"][0]["routes"] = [  # type: ignore[index]
        {
            "kind": "repository",
            "status": "unavailable",
            "origin": "controlled_local_service",
            "retrieved_at": "2026-09-13T16:07:00+00:00",
            "access_type": "repository",
        }
    ]
    payload_path = tmp_path / "lote-tentativas.json"
    write_payload(payload_path, payload)

    outputs = []
    for _ in range(3):
        assert acquisition.main(
            ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
        ) == 0
        outputs.append(json.loads(capsys.readouterr().out))  # type: ignore[attr-defined]

    final_work = outputs[-1]["batch"]["works"][0]
    assert len(final_work["route_attempts"]) == 2
    assert final_work["access_state"] == "attempts_exhausted"
    assert outputs[-1]["batch"]["run_count"] == 3


def test_item_identificado_mas_com_metadados_incompativeis_nao_recebe_anexo(
    tmp_path: Path, capsys: object
) -> None:
    study_id = open_study(tmp_path)
    source = tmp_path / "documento-controlado.pdf"
    synthetic_pdf(source, title="Documento sintetico central", doi="doi:synthetic-central")
    payload = base_payload(tmp_path, source)
    library_path = tmp_path / "biblioteca-simulada.json"
    library_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "kind": "synthetic_zotero_library",
                "items": [
                    {
                        "item_key": "ITEM-WRONG-METADATA",
                        "library_key": "users/0",
                        "title": "Título incompatível",
                        "identifiers": {
                            "doi": "doi:synthetic-central",
                            "citekey": "syntheticCentral2026",
                        },
                        "collections": ["COLL-SYNTHETIC"],
                        "attachments": [],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    payload_path = tmp_path / "lote-metadados-incompativeis.json"
    write_payload(payload_path, payload)

    result = acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    )

    assert result == 0
    output = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    work = output["batch"]["works"][0]
    assert work["status"] == "blocked_zotero_metadata"
    assert work["zotero"]["item_key"] == "ITEM-WRONG-METADATA"
    assert work["zotero"]["metadata_state"] == "incompatible"
    assert work["zotero"]["attachment_state"] == "not_attempted"
    persisted = json.loads(library_path.read_text(encoding="utf-8"))
    assert persisted["items"][0]["attachments"] == []


def test_lote_sem_autorizacao_explicita_falha_antes_de_qualquer_escrita(
    tmp_path: Path, capsys: object
) -> None:
    study_id = open_study(tmp_path)
    source = tmp_path / "documento-controlado.pdf"
    synthetic_pdf(source, title="Documento sintetico central", doi="doi:synthetic-central")
    payload = base_payload(tmp_path, source)
    payload["policy"]["authorized"] = False  # type: ignore[index]
    payload_path = tmp_path / "lote-nao-autorizado.json"
    write_payload(payload_path, payload)

    result = acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    )

    assert result == 2
    assert "explicitamente autorizada" in capsys.readouterr().err  # type: ignore[attr-defined]
    record = json.loads(
        (tmp_path / "estudos" / study_id / "registro.json").read_text(encoding="utf-8")
    )
    assert record["version"] == 1
    assert "acquisition_batches" not in record
    assert not (tmp_path / "biblioteca-simulada.json").exists()


def test_fixture_controlado_nao_e_rotulado_como_download_http(
    tmp_path: Path, capsys: object
) -> None:
    study_id = open_study(tmp_path)
    source = tmp_path / "resposta-do-servico.pdf"
    synthetic_pdf(source, title="Documento sintetico central", doi="doi:synthetic-central")
    payload = base_payload(tmp_path, source)
    route = payload["works"][0]["routes"][0]  # type: ignore[index]
    route.pop("source_path")
    route["controlled_response"] = {
        "status": 200,
        "media_type": "application/pdf",
        "body_path": str(source),
    }
    route["origin"] = "controlled_local_service"
    payload_path = tmp_path / "lote-servico-controlado.json"
    write_payload(payload_path, payload)

    result = acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    )

    assert result == 0
    output = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    document = output["batch"]["works"][0]["document"]
    assert document["transport"] == "controlled_fixture"
    assert document["response_media_type"] == "application/pdf"
    assert document["provenance"]["origin"] == "controlled_local_service"


def test_credencial_inesperada_e_rejeitada_sem_persistencia(
    tmp_path: Path, capsys: object
) -> None:
    study_id = open_study(tmp_path)
    source = tmp_path / "documento-controlado.pdf"
    synthetic_pdf(source, title="Documento sintetico central", doi="doi:synthetic-central")
    payload = base_payload(tmp_path, source)
    payload["zotero"]["api_key"] = "SEGREDO-SINTETICO-NAO-PERSISTIR"  # type: ignore[index]
    payload_path = tmp_path / "lote-com-credencial.json"
    write_payload(payload_path, payload)

    result = acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    )

    assert result == 2
    assert "Campo inesperado" in capsys.readouterr().err  # type: ignore[attr-defined]
    record_text = (tmp_path / "estudos" / study_id / "registro.json").read_text(encoding="utf-8")
    assert "SEGREDO-SINTETICO-NAO-PERSISTIR" not in record_text


def test_identificadores_de_dominios_distintos_nao_podem_reutilizar_o_mesmo_valor(
    tmp_path: Path, capsys: object
) -> None:
    study_id = open_study(tmp_path)
    source = tmp_path / "documento-controlado.pdf"
    synthetic_pdf(source, title="Documento sintetico central", doi="doi:synthetic-central")
    payload = base_payload(tmp_path, source)
    identifiers = payload["works"][0]["identifiers"]  # type: ignore[index]
    identifiers["item_key"] = identifiers["citekey"]
    payload_path = tmp_path / "lote-identificadores-confundidos.json"
    write_payload(payload_path, payload)

    result = acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    )

    assert result == 2
    assert "domínios distintos" in capsys.readouterr().err  # type: ignore[attr-defined]


def test_item_key_explicito_ausente_nao_e_substituido_por_novo_item(
    tmp_path: Path, capsys: object
) -> None:
    study_id = open_study(tmp_path)
    source = tmp_path / "documento-controlado.pdf"
    synthetic_pdf(source, title="Documento sintetico central", doi="doi:synthetic-central")
    payload = base_payload(tmp_path, source)
    payload["works"][0]["identifiers"]["item_key"] = "ITEM-DECLARADO"  # type: ignore[index]
    payload_path = tmp_path / "lote-item-ausente.json"
    write_payload(payload_path, payload)

    result = acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    )

    assert result == 0
    output = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    work = output["batch"]["works"][0]
    assert work["status"] == "blocked_item_not_found"
    assert work["zotero"]["item_key"] == "ITEM-DECLARADO"
    assert work["zotero"]["item_state"] == "not_found"
    library = json.loads((tmp_path / "biblioteca-simulada.json").read_text())
    assert library["items"] == []


def test_download_http_local_quarentena_resposta_incompativel_e_repete_ate_sucesso(
    tmp_path: Path, capsys: object
) -> None:
    study_id = open_study(tmp_path)
    valid = tmp_path / "resposta-valida.pdf"
    synthetic_pdf(valid, title="Documento sintetico central", doi="doi:synthetic-central")
    responses = [("text/html", b"<html>resposta incompativel</html>"), ("application/pdf", valid.read_bytes())]
    with controlled_http_server(responses) as (url, server_state):
        payload = base_payload(tmp_path, valid)
        route = payload["works"][0]["routes"][0]  # type: ignore[index]
        route.pop("source_path")
        route["url"] = url
        route["origin"] = url
        payload["policy"]["direct_http"] = {  # type: ignore[index]
            "allowed_origins": [url.rsplit("/", 1)[0]],
            "max_bytes": 1024 * 1024,
            "timeout_seconds": 5,
            "max_redirects": 0,
        }
        payload_path = tmp_path / "lote-http-local.json"
        write_payload(payload_path, payload)

        assert acquisition.main(
            ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
        ) == 0
        first = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
        assert first["batch"]["works"][0]["status"] == "quarantined"
        assert first["batch"]["works"][0]["document"]["transport"] == "direct_http"
        assert first["batch"]["works"][0]["document"]["response_media_type"] == "text/html"

        assert acquisition.main(
            ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
        ) == 0
        resumed = json.loads(capsys.readouterr().out)["batch"]["works"][0]  # type: ignore[attr-defined]

    assert server_state["requests"] == 2
    assert resumed["status"] == "complete"
    assert resumed["document"]["transport"] == "direct_http"
    assert resumed["document"]["source_path"] is None
    assert resumed["document"]["source_url"] == url
    assert resumed["document"]["http"]["http_status"] == 200
    assert resumed["document"]["http"]["final_url"] == url
    assert resumed["document"]["checks"]["opened"] == "passed"
    assert len(resumed["route_attempts"]) == 2


def test_pdf_sem_metadado_examinavel_permanece_nao_conferido(
    tmp_path: Path, capsys: object
) -> None:
    study_id = open_study(tmp_path)
    source = tmp_path / "documento-sem-metadados.pdf"
    synthetic_pdf(
        source,
        title="Documento sintetico central",
        doi="doi:synthetic-central",
        metadata=False,
    )
    payload_path = tmp_path / "lote-sem-metadados.json"
    write_payload(payload_path, base_payload(tmp_path, source))

    assert acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    ) == 0
    work = json.loads(capsys.readouterr().out)["batch"]["works"][0]  # type: ignore[attr-defined]

    assert work["status"] == "complete"
    assert work["access_state"] == "acquired_metadata_not_checked"
    assert work["document"]["checks"]["opened"] == "passed"
    assert work["document"]["checks"]["metadata_compatibility"] == "not_checked"


@pytest.mark.parametrize(
    ("info", "following_field"),
    [
        pytest.param(
            {"Title": "", "Subject": "DOI: doi:synthetic-central"},
            "Subject",
            id="titulo-vazio-subject-preenchido",
        ),
        pytest.param(
            {"Title": "", "Creator": "Acrobat PDFMaker 25 for Word"},
            "Creator",
            id="titulo-vazio-seguido-de-creator",
        ),
        pytest.param(
            {
                "Title": "Documento sintetico central",
                "Subject": "",
                "Creator": "Acrobat PDFMaker 25 for Word",
            },
            "Creator",
            id="subject-vazio-seguido-de-creator",
        ),
    ],
)
def test_campo_vazio_do_pdfinfo_permanece_nao_conferido_sem_ler_a_linha_seguinte(
    tmp_path: Path, capsys: object, info: dict[str, str], following_field: str
) -> None:
    study_id = open_study(tmp_path)
    source = tmp_path / "documento-campo-vazio.pdf"
    synthetic_pdf(
        source,
        title="Documento sintetico central",
        doi="doi:synthetic-central",
        info=info,
    )
    # A fixture precisa reproduzir o formato real: campo vazio e, logo abaixo, outro campo.
    empty_field = next(field for field, value in info.items() if not value)
    parser_path = shutil.which("pdfinfo")
    assert parser_path is not None
    lines = subprocess.run(
        [parser_path, str(source)], text=True, capture_output=True, check=True
    ).stdout.splitlines()
    empty_index = next(
        index for index, line in enumerate(lines) if line.startswith(f"{empty_field}:")
    )
    assert lines[empty_index].strip() == f"{empty_field}:"
    assert lines[empty_index + 1].startswith(f"{following_field}:")
    payload_path = tmp_path / "lote-campo-vazio.json"
    write_payload(payload_path, base_payload(tmp_path, source))

    assert acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    ) == 0
    work = json.loads(capsys.readouterr().out)["batch"]["works"][0]  # type: ignore[attr-defined]

    assert work["status"] == "complete"
    assert work["access_state"] == "acquired_metadata_not_checked"
    assert work["document"]["checks"]["opened"] == "passed"
    assert work["document"]["checks"]["metadata_compatibility"] == "not_checked"


def test_recibos_controlados_do_host_retomam_apos_falha_sem_repetir_criacao(
    tmp_path: Path, capsys: object
) -> None:
    study_id = open_study(tmp_path)
    source = tmp_path / "documento-controlado.pdf"
    synthetic_pdf(source, title="Documento sintetico central", doi="doi:synthetic-central")
    digest = acquisition.sha256_bytes(source.read_bytes())
    receipts = [
        observed_receipt(
            receipt_id="busca-sem-candidato",
            work_id="obra-central-v1",
            operation="search_candidates",
            tool_name="synthetic_zotero_search",
            parameters={"query": "doi:synthetic-central", "library_key": "users/0"},
            result={"candidates": []},
        ),
        observed_receipt(
            receipt_id="item-criado",
            work_id="obra-central-v1",
            operation="create_item",
            tool_name="synthetic_zotero_create",
            parameters={
                "record": "syntheticCentral2026",
                "library_key": "users/0",
                "collection_key": "COLL-SYNTHETIC",
            },
            result={"item_key": "ITEM-HOST-1"},
        ),
        observed_receipt(
            receipt_id="item-reconsultado",
            work_id="obra-central-v1",
            operation="reconsult_item",
            tool_name="synthetic_zotero_item",
            parameters={"item_key": "ITEM-HOST-1", "library_key": "users/0"},
            result={
                "found": True,
                "item_key": "ITEM-HOST-1",
                "title": "Documento sintetico central",
                "doi": "doi:synthetic-central",
                "citekey": "syntheticCentral2026",
                "collection_keys": ["COLL-SYNTHETIC"],
            },
        ),
        observed_receipt(
            receipt_id="anexo-ausente-antes-da-escrita",
            work_id="obra-central-v1",
            operation="reconsult_attachment",
            tool_name="synthetic_zotero_children",
            parameters={"item_key": "ITEM-HOST-1", "library_key": "users/0"},
            result={
                "present": False,
                "item_key": "ITEM-HOST-1",
                "attachment_key": None,
                "version_key": "versao-publicada",
                "sha256": digest,
            },
        ),
        observed_receipt(
            receipt_id="anexo-falhou",
            work_id="obra-central-v1",
            operation="attach_document",
            tool_name="synthetic_zotero_attach",
            parameters={
                "item_key": "ITEM-HOST-1",
                "file_path": "arquivo-controlado.pdf",
                "collection_key": "COLL-SYNTHETIC",
            },
            error="falha controlada depois da criação e antes do anexo",
        ),
    ]
    payload = base_payload(tmp_path, source)
    use_host_receipts(payload, receipts)
    payload_path = tmp_path / "lote-recibos-host.json"
    write_payload(payload_path, payload)

    assert acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    ) == 0
    first = json.loads(capsys.readouterr().out)["batch"]  # type: ignore[attr-defined]
    assert first["works"][0]["status"] == "partial_zotero_verification"
    assert first["works"][0]["zotero"]["item_state"] == "created_and_reconsulted"
    assert first["works"][0]["zotero"]["attachment_state"] == "write_outcome_unknown"
    assert first["works"][0]["zotero"]["next_action"]["operation"] == (
        "reconsult_attachment"
    )

    receipts.extend(
        [
            observed_receipt(
                receipt_id="anexo-ausente-apos-falha",
                work_id="obra-central-v1",
                operation="reconsult_attachment",
                tool_name="synthetic_zotero_children",
                parameters={"item_key": "ITEM-HOST-1", "library_key": "users/0"},
                result={
                    "present": False,
                    "item_key": "ITEM-HOST-1",
                    "attachment_key": None,
                    "version_key": "versao-publicada",
                    "sha256": digest,
                },
            ),
            observed_receipt(
                receipt_id="anexo-criado",
                work_id="obra-central-v1",
                operation="attach_document",
                tool_name="synthetic_zotero_attach",
                parameters={
                    "item_key": "ITEM-HOST-1",
                    "file_path": "arquivo-controlado.pdf",
                    "collection_key": "COLL-SYNTHETIC",
                },
                result={
                    "item_key": "ITEM-HOST-1",
                    "attachment_key": "ATT-HOST-1",
                    "version_key": "versao-publicada",
                    "sha256": digest,
                },
            ),
            observed_receipt(
                receipt_id="anexo-reconsultado",
                work_id="obra-central-v1",
                operation="reconsult_attachment",
                tool_name="synthetic_zotero_children",
                parameters={"item_key": "ITEM-HOST-1", "library_key": "users/0"},
                result={
                    "present": True,
                    "item_key": "ITEM-HOST-1",
                    "attachment_key": "ATT-HOST-1",
                    "version_key": "versao-publicada",
                    "sha256": digest,
                },
            ),
        ]
    )
    write_payload(payload_path, payload)
    assert acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    ) == 0
    resumed = json.loads(capsys.readouterr().out)["batch"]  # type: ignore[attr-defined]

    assert resumed["run_count"] == 2
    assert resumed["works"][0]["status"] == "complete"
    assert resumed["works"][0]["zotero"]["post_write_verification"] == {
        "item": "verified",
        "metadata": "verified",
        "attachment": "verified",
    }
    assert [receipt["operation"] for receipt in resumed["host_receipts"]].count("create_item") == 1
    assert resumed["zotero_contract"]["execution_boundary"] == {
        "python_helper": "record_and_reconcile_only",
        "receipt_authenticity": "not_authenticated_by_helper",
    }
    assert not (tmp_path / "biblioteca-simulada.json").exists()


@pytest.mark.parametrize("write_authorized", [True, False])
def test_host_reconcilia_anexo_existente_sem_fabricar_escrita(
    tmp_path: Path, capsys: object, write_authorized: bool
) -> None:
    study_id = open_study(tmp_path)
    source = tmp_path / "documento-controlado.pdf"
    synthetic_pdf(source, title="Documento sintetico central", doi="doi:synthetic-central")
    digest = acquisition.sha256_bytes(source.read_bytes())
    receipts = [
        observed_receipt(
            receipt_id="busca-item-existente",
            work_id="obra-central-v1",
            operation="search_candidates",
            tool_name="synthetic_zotero_search",
            parameters={"query": "doi:synthetic-central", "library_key": "users/0"},
            result={
                "candidates": [
                    {
                        "item_key": "ITEM-EXISTING",
                        "title": "Documento sintetico central",
                        "doi": "doi:synthetic-central",
                        "citekey": "syntheticCentral2026",
                    }
                ]
            },
        ),
        observed_receipt(
            receipt_id="item-existente-reconsultado",
            work_id="obra-central-v1",
            operation="reconsult_item",
            tool_name="synthetic_zotero_item",
            parameters={"item_key": "ITEM-EXISTING", "library_key": "users/0"},
            result={
                "found": True,
                "item_key": "ITEM-EXISTING",
                "title": "Documento sintetico central",
                "doi": "doi:synthetic-central",
                "citekey": "syntheticCentral2026",
                "collection_keys": ["COLL-SYNTHETIC"],
            },
        ),
        observed_receipt(
            receipt_id="anexo-existente-reconsultado",
            work_id="obra-central-v1",
            operation="reconsult_attachment",
            tool_name="synthetic_zotero_children",
            parameters={"item_key": "ITEM-EXISTING", "library_key": "users/0"},
            result={
                "present": True,
                "item_key": "ITEM-EXISTING",
                "attachment_key": "ATT-EXISTING",
                "version_key": "versao-publicada",
                "sha256": digest,
            },
        ),
    ]
    payload = base_payload(tmp_path, source)
    payload["policy"]["zotero_write_authorized"] = write_authorized  # type: ignore[index]
    use_host_receipts(payload, receipts)
    payload_path = tmp_path / "lote-anexo-existente.json"
    write_payload(payload_path, payload)

    assert acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    ) == 0
    work = json.loads(capsys.readouterr().out)["batch"]["works"][0]  # type: ignore[attr-defined]

    assert work["status"] == "complete"
    assert work["zotero"]["attachment_state"] == "reconciled_existing"
    assert work["zotero"]["attachment_key"] == "ATT-EXISTING"
    assert "next_action" not in work["zotero"]
    assert [receipt["operation"] for receipt in receipts].count("attach_document") == 0


def test_host_consulta_ausencia_antes_de_anexar_e_reconcilia_resposta_perdida(
    tmp_path: Path, capsys: object
) -> None:
    study_id = open_study(tmp_path)
    source = tmp_path / "documento-controlado.pdf"
    synthetic_pdf(source, title="Documento sintetico central", doi="doi:synthetic-central")
    digest = acquisition.sha256_bytes(source.read_bytes())
    receipts = [
        observed_receipt(
            receipt_id="busca-antes-de-consultar-anexo",
            work_id="obra-central-v1",
            operation="search_candidates",
            tool_name="synthetic_zotero_search",
            parameters={"query": "doi:synthetic-central", "library_key": "users/0"},
            result={
                "candidates": [
                    {
                        "item_key": "ITEM-RESUME",
                        "title": "Documento sintetico central",
                        "doi": "doi:synthetic-central",
                        "citekey": "syntheticCentral2026",
                    }
                ]
            },
        ),
        observed_receipt(
            receipt_id="item-antes-de-consultar-anexo",
            work_id="obra-central-v1",
            operation="reconsult_item",
            tool_name="synthetic_zotero_item",
            parameters={"item_key": "ITEM-RESUME", "library_key": "users/0"},
            result={
                "found": True,
                "item_key": "ITEM-RESUME",
                "title": "Documento sintetico central",
                "doi": "doi:synthetic-central",
                "citekey": "syntheticCentral2026",
                "collection_keys": ["COLL-SYNTHETIC"],
            },
        ),
    ]
    payload = base_payload(tmp_path, source)
    use_host_receipts(payload, receipts)
    payload_path = tmp_path / "lote-resposta-anexo-perdida.json"
    write_payload(payload_path, payload)

    assert acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    ) == 0
    first = json.loads(capsys.readouterr().out)["batch"]["works"][0]  # type: ignore[attr-defined]
    assert first["zotero"]["next_action"]["operation"] == "reconsult_attachment"

    receipts.append(
        observed_receipt(
            receipt_id="anexo-sem-consulta-previa",
            work_id="obra-central-v1",
            operation="attach_document",
            tool_name="synthetic_zotero_attach",
            parameters={
                "item_key": "ITEM-RESUME",
                "file_path": "arquivo-controlado.pdf",
                "collection_key": "COLL-SYNTHETIC",
            },
            result={
                "item_key": "ITEM-RESUME",
                "attachment_key": "ATT-PREMATURE",
                "version_key": "versao-publicada",
                "sha256": digest,
            },
        )
    )
    write_payload(payload_path, payload)
    assert acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    ) == 2
    assert "sem consulta anterior de ausência" in capsys.readouterr().err  # type: ignore[attr-defined]
    receipts.pop()

    receipts.append(
        observed_receipt(
            receipt_id="anexo-ausente-observado",
            work_id="obra-central-v1",
            operation="reconsult_attachment",
            tool_name="synthetic_zotero_children",
            parameters={"item_key": "ITEM-RESUME", "library_key": "users/0"},
            result={
                "present": False,
                "item_key": "ITEM-RESUME",
                "attachment_key": None,
                "version_key": "versao-publicada",
                "sha256": digest,
            },
        )
    )
    write_payload(payload_path, payload)
    assert acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    ) == 0
    absent = json.loads(capsys.readouterr().out)["batch"]["works"][0]  # type: ignore[attr-defined]
    assert absent["zotero"]["attachment_state"] == "absent"
    assert absent["zotero"]["next_action"]["operation"] == "attach_document"

    # A chamada de anexo ocorreu, mas sua resposta se perdeu. A retomada registra apenas
    # a nova consulta observada e deve reconciliar o efeito, sem ordenar outro anexo.
    receipts.append(
        observed_receipt(
            receipt_id="anexo-encontrado-na-retomada",
            work_id="obra-central-v1",
            operation="reconsult_attachment",
            tool_name="synthetic_zotero_children",
            parameters={"item_key": "ITEM-RESUME", "library_key": "users/0"},
            result={
                "present": True,
                "item_key": "ITEM-RESUME",
                "attachment_key": "ATT-RECOVERED",
                "version_key": "versao-publicada",
                "sha256": digest,
            },
        )
    )
    write_payload(payload_path, payload)
    assert acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    ) == 0
    resumed = json.loads(capsys.readouterr().out)["batch"]["works"][0]  # type: ignore[attr-defined]
    assert resumed["status"] == "complete"
    assert resumed["zotero"]["attachment_state"] == "reconciled_existing"
    assert "next_action" not in resumed["zotero"]
    assert [receipt["operation"] for receipt in receipts].count("attach_document") == 0


def test_host_bloqueia_hash_divergente_na_mesma_versao(
    tmp_path: Path, capsys: object
) -> None:
    study_id = open_study(tmp_path)
    source = tmp_path / "documento-controlado.pdf"
    synthetic_pdf(source, title="Documento sintetico central", doi="doi:synthetic-central")
    receipts = [
        observed_receipt(
            receipt_id="busca-antes-do-conflito",
            work_id="obra-central-v1",
            operation="search_candidates",
            tool_name="synthetic_zotero_search",
            parameters={"query": "doi:synthetic-central", "library_key": "users/0"},
            result={
                "candidates": [
                    {
                        "item_key": "ITEM-CONFLICT",
                        "title": "Documento sintetico central",
                        "doi": "doi:synthetic-central",
                        "citekey": "syntheticCentral2026",
                    }
                ]
            },
        ),
        observed_receipt(
            receipt_id="item-antes-do-conflito",
            work_id="obra-central-v1",
            operation="reconsult_item",
            tool_name="synthetic_zotero_item",
            parameters={"item_key": "ITEM-CONFLICT", "library_key": "users/0"},
            result={
                "found": True,
                "item_key": "ITEM-CONFLICT",
                "title": "Documento sintetico central",
                "doi": "doi:synthetic-central",
                "citekey": "syntheticCentral2026",
                "collection_keys": ["COLL-SYNTHETIC"],
            },
        ),
        observed_receipt(
            receipt_id="anexo-conflitante-observado",
            work_id="obra-central-v1",
            operation="reconsult_attachment",
            tool_name="synthetic_zotero_children",
            parameters={"item_key": "ITEM-CONFLICT", "library_key": "users/0"},
            result={
                "present": True,
                "item_key": "ITEM-CONFLICT",
                "attachment_key": "ATT-CONFLICT",
                "version_key": "versao-publicada",
                "sha256": "0" * 64,
            },
        ),
    ]
    payload = base_payload(tmp_path, source)
    use_host_receipts(payload, receipts)
    payload_path = tmp_path / "lote-conflito-anexo.json"
    write_payload(payload_path, payload)

    assert acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    ) == 0
    work = json.loads(capsys.readouterr().out)["batch"]["works"][0]  # type: ignore[attr-defined]

    assert work["status"] == "blocked_zotero_attachment_conflict"
    assert work["zotero"]["attachment_state"] == "conflicting_hash_same_version"
    assert work["zotero"]["conflicting_attachment_keys"] == ["ATT-CONFLICT"]
    assert "next_action" not in work["zotero"]


def test_recibos_do_host_bloqueiam_ambiguidade_ate_resolucao_controlada(
    tmp_path: Path, capsys: object
) -> None:
    study_id = open_study(tmp_path)
    source = tmp_path / "documento-controlado.pdf"
    synthetic_pdf(source, title="Documento sintetico central", doi="doi:synthetic-central")
    digest = acquisition.sha256_bytes(source.read_bytes())
    candidates = [
        {
            "item_key": "ITEM-A",
            "title": "Documento sintetico central",
            "doi": "doi:synthetic-central",
            "citekey": "syntheticCentral2026",
        },
        {
            "item_key": "ITEM-B",
            "title": "Registro controlado duplicado",
            "doi": "doi:synthetic-central",
            "citekey": "syntheticDuplicate2026",
        },
    ]
    receipts = [
        observed_receipt(
            receipt_id="busca-ambigua",
            work_id="obra-central-v1",
            operation="search_candidates",
            tool_name="synthetic_zotero_search",
            parameters={"query": "doi:synthetic-central", "library_key": "users/0"},
            result={"candidates": candidates},
        )
    ]
    payload = base_payload(tmp_path, source)
    use_host_receipts(payload, receipts)
    payload_path = tmp_path / "lote-ambiguo-host.json"
    write_payload(payload_path, payload)

    assert acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    ) == 0
    blocked = json.loads(capsys.readouterr().out)["batch"]["works"][0]  # type: ignore[attr-defined]
    assert blocked["status"] == "blocked_ambiguous"
    assert blocked["zotero"]["candidates"] == ["ITEM-A", "ITEM-B"]

    receipts.extend(
        [
            observed_receipt(
                receipt_id="ambiguidade-resolvida",
                work_id="obra-central-v1",
                operation="resolve_ambiguity",
                tool_name=None,
                parameters={},
                result={
                    "candidate_item_keys": ["ITEM-A", "ITEM-B"],
                    "selected_item_key": "ITEM-A",
                    "decision_reference": "synthetic-controlled-choice",
                },
            ),
            observed_receipt(
                receipt_id="item-a-reconsultado",
                work_id="obra-central-v1",
                operation="reconsult_item",
                tool_name="synthetic_zotero_item",
                parameters={"item_key": "ITEM-A", "library_key": "users/0"},
                result={
                    "found": True,
                    "item_key": "ITEM-A",
                    "title": "Documento sintetico central",
                    "doi": "doi:synthetic-central",
                    "citekey": "syntheticCentral2026",
                    "collection_keys": ["COLL-SYNTHETIC"],
                },
            ),
            observed_receipt(
                receipt_id="anexo-item-a",
                work_id="obra-central-v1",
                operation="attach_document",
                tool_name="synthetic_zotero_attach",
                parameters={"item_key": "ITEM-A", "file_path": "arquivo-controlado.pdf"},
                result={
                    "item_key": "ITEM-A",
                    "attachment_key": "ATT-A",
                    "version_key": "versao-publicada",
                    "sha256": digest,
                },
            ),
            observed_receipt(
                receipt_id="anexo-item-a-reconsultado",
                work_id="obra-central-v1",
                operation="reconsult_attachment",
                tool_name="synthetic_zotero_children",
                parameters={"item_key": "ITEM-A", "library_key": "users/0"},
                result={
                    "present": True,
                    "item_key": "ITEM-A",
                    "attachment_key": "ATT-A",
                    "version_key": "versao-publicada",
                    "sha256": digest,
                },
            ),
        ]
    )
    write_payload(payload_path, payload)
    assert acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    ) == 0
    resolved = json.loads(capsys.readouterr().out)["batch"]["works"][0]  # type: ignore[attr-defined]

    assert resolved["status"] == "complete"
    assert resolved["zotero"]["item_key"] == "ITEM-A"
    assert resolved["zotero"]["decision_reference"] == "synthetic-controlled-choice"


def test_recibo_do_host_rejeita_parametro_nao_observado_sem_persistir_lote(
    tmp_path: Path, capsys: object
) -> None:
    study_id = open_study(tmp_path)
    source = tmp_path / "documento-controlado.pdf"
    synthetic_pdf(source, title="Documento sintetico central", doi="doi:synthetic-central")
    receipts = [
        observed_receipt(
            receipt_id="busca-parametro-inventado",
            work_id="obra-central-v1",
            operation="search_candidates",
            tool_name="synthetic_zotero_search",
            parameters={"query": "doi:synthetic-central", "inventado": True},
            result={"candidates": []},
        )
    ]
    payload = base_payload(tmp_path, source)
    use_host_receipts(payload, receipts)
    payload_path = tmp_path / "lote-parametro-inventado.json"
    write_payload(payload_path, payload)

    assert acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    ) == 2
    assert "Parâmetro não observado" in capsys.readouterr().err  # type: ignore[attr-defined]
    record = json.loads(
        (tmp_path / "estudos" / study_id / "registro.json").read_text(encoding="utf-8")
    )
    assert "acquisition_batches" not in record


def test_url_direta_fora_da_origem_autorizada_falha_antes_de_escrever(
    tmp_path: Path, capsys: object
) -> None:
    study_id = open_study(tmp_path)
    source = tmp_path / "nao-usado.pdf"
    payload = base_payload(tmp_path, source)
    route = payload["works"][0]["routes"][0]  # type: ignore[index]
    route.pop("source_path")
    route["url"] = "http://127.0.0.1:49101/documento.pdf"
    payload["policy"]["direct_http"] = {  # type: ignore[index]
        "allowed_origins": ["http://127.0.0.1:49102"],
        "max_bytes": 1024,
        "timeout_seconds": 1,
        "max_redirects": 0,
    }
    payload_path = tmp_path / "lote-origem-nao-autorizada.json"
    write_payload(payload_path, payload)

    assert acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    ) == 2
    assert "fora das origens HTTP autorizadas" in capsys.readouterr().err  # type: ignore[attr-defined]
    record = json.loads(
        (tmp_path / "estudos" / study_id / "registro.json").read_text(encoding="utf-8")
    )
    assert "acquisition_batches" not in record


def test_fixture_nao_pode_simular_sessao_institucional_autenticada(
    tmp_path: Path, capsys: object
) -> None:
    study_id = open_study(tmp_path)
    source = tmp_path / "documento-controlado.pdf"
    synthetic_pdf(source, title="Documento sintetico central", doi="doi:synthetic-central")
    payload = base_payload(tmp_path, source)
    payload["works"][0]["routes"] = [  # type: ignore[index]
        {
            "kind": "authenticated_institutional",
            "status": "available",
            "origin": "controlled_fixture",
            "retrieved_at": "2026-09-13T18:00:00+00:00",
            "access_type": "institutional",
            "controlled_response": {
                "status": 200,
                "media_type": "application/pdf",
                "body_path": str(source),
            },
            "authenticated_session_observed": True,
        }
    ]
    payload_path = tmp_path / "lote-autenticacao-simulada.json"
    write_payload(payload_path, payload)

    assert acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    ) == 2
    assert "Resposta de serviço controlado inválida" in capsys.readouterr().err  # type: ignore[attr-defined]


def test_escrita_zotero_desautorizada_nao_muta_item_existente_nem_cria_na_retomada(
    tmp_path: Path, capsys: object
) -> None:
    study_id = open_study(tmp_path)
    existing_source = tmp_path / "documento-existente.pdf"
    synthetic_pdf(
        existing_source,
        title="Documento sintetico central",
        doi="doi:synthetic-central",
    )
    new_source = tmp_path / "documento-novo.pdf"
    synthetic_pdf(
        new_source,
        title="Documento sintetico novo",
        doi="doi:synthetic-new",
    )
    payload = base_payload(tmp_path, existing_source)
    payload["policy"]["zotero_write_authorized"] = False  # type: ignore[index]
    new_work = copy.deepcopy(payload["works"][0])  # type: ignore[index]
    new_work.update(
        work_id="obra-nova-v1",
        study_key="obra-nova",
        title="Documento sintetico novo",
        identifiers={
            "doi": "doi:synthetic-new",
            "library_key": "users/0",
            "item_key": None,
            "citekey": "syntheticNew2026",
        },
        expected_document={
            "media_type": "application/pdf",
            "title": "Documento sintetico novo",
            "doi": "doi:synthetic-new",
        },
    )
    new_work["routes"][0]["source_path"] = str(new_source)
    works = payload["works"]
    assert isinstance(works, list)
    works.append(new_work)
    library_path = tmp_path / "biblioteca-simulada.json"
    library_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "kind": "synthetic_zotero_library",
                "items": [
                    {
                        "item_key": "ITEM-EXISTING",
                        "library_key": "users/0",
                        "title": "Documento sintetico central",
                        "identifiers": {
                            "doi": "doi:synthetic-central",
                            "citekey": "syntheticCentral2026",
                        },
                        "collections": [],
                        "attachments": [],
                    }
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    original_library = library_path.read_bytes()
    payload_path = tmp_path / "lote-sem-escrita-zotero.json"
    write_payload(payload_path, payload)

    outputs = []
    for _ in range(2):
        assert acquisition.main(
            ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
        ) == 0
        outputs.append(json.loads(capsys.readouterr().out))  # type: ignore[attr-defined]

    states = {work["work_id"]: work for work in outputs[-1]["batch"]["works"]}
    existing = states["obra-central-v1"]
    assert existing["status"] == "partial_zotero"
    assert existing["zotero"]["item_state"] == "reconciled_existing"
    assert existing["zotero"]["metadata_state"] == "verified"
    assert existing["zotero"]["collection_state"] == "missing_write_not_authorized"
    assert existing["zotero"]["attachment_state"] == "write_not_authorized"
    missing = states["obra-nova-v1"]
    assert missing["status"] == "partial_zotero"
    assert missing["zotero"]["item_state"] == "write_not_authorized"
    assert missing["zotero"]["collection_state"] == "not_attempted"
    assert missing["zotero"]["attachment_state"] == "not_attempted"
    assert outputs[-1]["batch"]["run_count"] == 2
    assert library_path.read_bytes() == original_library


def test_host_sem_escrita_reconsulta_item_sem_ordenar_anexo_mesmo_na_retomada(
    tmp_path: Path, capsys: object
) -> None:
    study_id = open_study(tmp_path)
    source = tmp_path / "documento-controlado.pdf"
    synthetic_pdf(source, title="Documento sintetico central", doi="doi:synthetic-central")
    digest = acquisition.sha256_bytes(source.read_bytes())
    receipts = [
        observed_receipt(
            receipt_id="busca-item-existente-sem-escrita",
            work_id="obra-central-v1",
            operation="search_candidates",
            tool_name="synthetic_zotero_search",
            parameters={"query": "doi:synthetic-central", "library_key": "users/0"},
            result={
                "candidates": [
                    {
                        "item_key": "ITEM-READ-ONLY",
                        "title": "Documento sintetico central",
                        "doi": "doi:synthetic-central",
                        "citekey": "syntheticCentral2026",
                    }
                ]
            },
        ),
        observed_receipt(
            receipt_id="reconsulta-item-existente-sem-escrita",
            work_id="obra-central-v1",
            operation="reconsult_item",
            tool_name="synthetic_zotero_item",
            parameters={"item_key": "ITEM-READ-ONLY", "library_key": "users/0"},
            result={
                "found": True,
                "item_key": "ITEM-READ-ONLY",
                "title": "Documento sintetico central",
                "doi": "doi:synthetic-central",
                "citekey": "syntheticCentral2026",
                "collection_keys": ["COLL-SYNTHETIC"],
            },
        ),
    ]
    payload = base_payload(tmp_path, source)
    payload["policy"]["zotero_write_authorized"] = False  # type: ignore[index]
    use_host_receipts(payload, receipts)
    payload_path = tmp_path / "lote-host-sem-escrita.json"
    write_payload(payload_path, payload)

    assert acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    ) == 0
    first = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    assert first["batch"]["works"][0]["zotero"]["attachment_state"] == "not_checked"
    assert first["batch"]["works"][0]["zotero"]["next_action"]["operation"] == (
        "reconsult_attachment"
    )

    receipts.append(
        observed_receipt(
            receipt_id="anexo-ausente-sem-escrita",
            work_id="obra-central-v1",
            operation="reconsult_attachment",
            tool_name="synthetic_zotero_children",
            parameters={"item_key": "ITEM-READ-ONLY", "library_key": "users/0"},
            result={
                "present": False,
                "item_key": "ITEM-READ-ONLY",
                "attachment_key": None,
                "version_key": "versao-publicada",
                "sha256": digest,
            },
        )
    )
    write_payload(payload_path, payload)
    assert acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    ) == 0
    output = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    work = output["batch"]["works"][0]
    assert output["batch"]["run_count"] == 2
    assert work["status"] == "partial_zotero"
    assert work["zotero"]["item_state"] == "reconciled_existing"
    assert work["zotero"]["metadata_state"] == "verified"
    assert work["zotero"]["collection_state"] == "present"
    assert work["zotero"]["attachment_state"] == "absent_write_not_authorized"
    assert "next_action" not in work["zotero"]
    assert work["zotero"]["execution_boundary"]["remote_authenticity"] == (
        "not_authenticated_by_helper"
    )


def test_host_sem_escrita_conserva_colecao_ausente_sem_emitir_ordem_mutavel(
    tmp_path: Path, capsys: object
) -> None:
    study_id = open_study(tmp_path)
    source = tmp_path / "documento-controlado.pdf"
    synthetic_pdf(source, title="Documento sintetico central", doi="doi:synthetic-central")
    receipts = [
        observed_receipt(
            receipt_id="busca-item-fora-da-colecao",
            work_id="obra-central-v1",
            operation="search_candidates",
            tool_name="synthetic_zotero_search",
            parameters={"query": "doi:synthetic-central", "library_key": "users/0"},
            result={
                "candidates": [
                    {
                        "item_key": "ITEM-WITHOUT-COLLECTION",
                        "title": "Documento sintetico central",
                        "doi": "doi:synthetic-central",
                        "citekey": "syntheticCentral2026",
                    }
                ]
            },
        ),
        observed_receipt(
            receipt_id="reconsulta-item-fora-da-colecao",
            work_id="obra-central-v1",
            operation="reconsult_item",
            tool_name="synthetic_zotero_item",
            parameters={"item_key": "ITEM-WITHOUT-COLLECTION", "library_key": "users/0"},
            result={
                "found": True,
                "item_key": "ITEM-WITHOUT-COLLECTION",
                "title": "Documento sintetico central",
                "doi": "doi:synthetic-central",
                "citekey": "syntheticCentral2026",
                "collection_keys": [],
            },
        ),
    ]
    payload = base_payload(tmp_path, source)
    payload["policy"]["zotero_write_authorized"] = False  # type: ignore[index]
    use_host_receipts(payload, receipts)
    payload_path = tmp_path / "lote-host-colecao-sem-escrita.json"
    write_payload(payload_path, payload)

    assert acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    ) == 0
    work = json.loads(capsys.readouterr().out)["batch"]["works"][0]  # type: ignore[attr-defined]

    assert work["status"] == "partial_zotero"
    assert work["zotero"]["item_state"] == "reconciled_existing"
    assert work["zotero"]["metadata_state"] == "verified"
    assert work["zotero"]["collection_state"] == "missing_write_not_authorized"
    assert work["zotero"]["attachment_state"] == "not_attempted"
    assert "next_action" not in work["zotero"]


@pytest.mark.parametrize("mutation", ["create_item", "attach_document"])
def test_recibo_de_mutacao_nao_substitui_autorizacao_de_escrita_zotero(
    tmp_path: Path, capsys: object, mutation: str
) -> None:
    study_id = open_study(tmp_path)
    source = tmp_path / "documento-controlado.pdf"
    synthetic_pdf(source, title="Documento sintetico central", doi="doi:synthetic-central")
    search_result: dict[str, Any] = {"candidates": []}
    receipts = [
        observed_receipt(
            receipt_id="busca-antes-de-mutacao-sem-escrita",
            work_id="obra-central-v1",
            operation="search_candidates",
            tool_name="synthetic_zotero_search",
            parameters={"query": "doi:synthetic-central", "library_key": "users/0"},
            result=search_result,
        )
    ]
    if mutation == "create_item":
        receipts.append(
            observed_receipt(
                receipt_id="criacao-sem-autorizacao",
                work_id="obra-central-v1",
                operation="create_item",
                tool_name="synthetic_zotero_create",
                parameters={"record": "syntheticCentral2026", "library_key": "users/0"},
                result={"item_key": "ITEM-UNAUTHORIZED"},
            )
        )
    else:
        search_result["candidates"] = [
            {
                "item_key": "ITEM-READ-ONLY",
                "title": "Documento sintetico central",
                "doi": "doi:synthetic-central",
                "citekey": "syntheticCentral2026",
            }
        ]
        receipts[0]["evidence"]["observation_sha256"] = acquisition.canonical_sha256(
            search_result
        )
        receipts.extend(
            [
                observed_receipt(
                    receipt_id="reconsulta-antes-de-anexo-sem-escrita",
                    work_id="obra-central-v1",
                    operation="reconsult_item",
                    tool_name="synthetic_zotero_item",
                    parameters={"item_key": "ITEM-READ-ONLY", "library_key": "users/0"},
                    result={
                        "found": True,
                        "item_key": "ITEM-READ-ONLY",
                        "title": "Documento sintetico central",
                        "doi": "doi:synthetic-central",
                        "citekey": "syntheticCentral2026",
                        "collection_keys": ["COLL-SYNTHETIC"],
                    },
                ),
                observed_receipt(
                    receipt_id="anexo-sem-autorizacao",
                    work_id="obra-central-v1",
                    operation="attach_document",
                    tool_name="synthetic_zotero_attach",
                    parameters={"item_key": "ITEM-READ-ONLY", "file_path": "controlado.pdf"},
                    result={
                        "item_key": "ITEM-READ-ONLY",
                        "attachment_key": "ATT-UNAUTHORIZED",
                        "version_key": "versao-publicada",
                        "sha256": acquisition.sha256_bytes(source.read_bytes()),
                    },
                ),
            ]
        )
    payload = base_payload(tmp_path, source)
    payload["policy"]["zotero_write_authorized"] = False  # type: ignore[index]
    use_host_receipts(payload, receipts)
    payload_path = tmp_path / f"lote-recibo-{mutation}-sem-escrita.json"
    write_payload(payload_path, payload)

    assert acquisition.main(
        ["run", "--workspace", str(tmp_path), "--study", study_id, "--input", str(payload_path)]
    ) == 2
    assert "não autoriza operação mutável" in capsys.readouterr().err  # type: ignore[attr-defined]
    record = json.loads(
        (tmp_path / "estudos" / study_id / "registro.json").read_text(encoding="utf-8")
    )
    assert "acquisition_batches" not in record
