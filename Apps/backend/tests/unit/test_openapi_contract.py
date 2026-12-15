"""Perbandingan skema OpenAPI (`/api/openapi.json`) dengan contracts/api.md (T099, KT-47).

Fitur 002 Fase 3 menambah rute impor (contracts 002 §3.1); Fase 4 (US2) menambah `DELETE`,
`source-file`, dan `GET /api/businesses/{id}/import-source` (§3.2); Fase 5 (US3) menambah
`/api/duplicate-pairs/**` (§3.3); Fase 7 (US5) menambah `/api/reference/scale-rule` dan
`/api/scale-preview` (§3.4). Fase 9 (T106) menyelaraskan penuh dengan contracts 002: kode galat
dan alasan penolakan (§1), atribut objek bersama (§2), parameter query/header, model respons, dan
varian aksi baris (§3).
"""

from app.main import app

EXPECTED_CONTRACT_RESPONSES: dict[tuple[str, str], set[str]] = {
    ("get", "/api/health"): {"200", "503"},
    ("get", "/api/meta"): {"200", "503"},
    ("post", "/api/auth/login"): {"200", "401", "422", "503"},
    ("post", "/api/auth/logout"): {"204", "401"},
    ("get", "/api/auth/me"): {"200", "401"},
    ("get", "/api/reference/districts"): {"200", "401", "503"},
    ("get", "/api/reference/villages"): {"200", "401", "422", "503"},
    ("get", "/api/reference/form-options"): {"200", "401", "403"},
    # Fitur 003 Fase 3 (contracts 003 §2.1, publik tanpa 401 per KT-179).
    ("get", "/api/reference/kbli/version"): {"200", "503"},
    # Fitur 003 Fase 4 (contracts 003 §2.2–§2.4, publik tanpa 401 per KT-179).
    ("get", "/api/reference/kbli/categories"): {"200", "503"},
    ("get", "/api/reference/kbli"): {"200", "422", "503"},
    ("get", "/api/reference/kbli/{code}"): {"200", "404", "422", "503"},
    # Fitur 003 Fase 6 (contracts 003 §3.1–§3.8; penyelarasan penuh di T124 Fase 7).
    ("get", "/api/benchmark/options"): {"200", "401", "403"},
    ("get", "/api/benchmark/manifests/available"): {"200", "401", "403"},
    ("get", "/api/benchmark/manifests"): {"200", "401", "403"},
    ("post", "/api/benchmark/manifests"): {"201", "401", "403", "422", "503"},
    ("get", "/api/benchmark/runs"): {"200", "401", "403", "422"},
    ("post", "/api/benchmark/runs"): {"201", "401", "403", "422", "503"},
    ("get", "/api/benchmark/runs/{run_id}"): {"200", "401", "403", "404", "422"},
    ("get", "/api/benchmark/runs/{run_id}/records"): {"200", "401", "403", "404", "422"},
    ("get", "/api/benchmark/runs/{run_id}/calls"): {"200", "401", "403", "404", "422"},
    ("get", "/api/benchmark/runs/{run_id}/manifest"): {"200", "401", "403", "404", "422"},
    ("get", "/api/benchmark/runs/{run_id}/export"): {"200", "401", "403", "404", "422"},
    ("get", "/api/businesses"): {"200", "401", "403", "422"},
    ("post", "/api/businesses"): {"201", "401", "403", "409", "422", "503"},
    ("get", "/api/businesses/{business_id}"): {"200", "401", "403", "404", "422"},
    ("put", "/api/businesses/{business_id}"): {"200", "401", "403", "404", "409", "422", "503"},
    ("post", "/api/businesses/{business_id}/status"): {
        "200", "401", "403", "404", "409", "422", "503"
    },
    ("get", "/api/businesses/{business_id}/audit-events"): {"200", "401", "403", "404", "422"},
    ("get", "/api/businesses/{business_id}/duplicate-checks"): {"200", "401", "403", "404", "422"},
    ("get", "/api/drafts"): {"200", "401", "403"},
    ("post", "/api/drafts"): {"201", "401", "403", "404", "422", "503"},
    ("get", "/api/drafts/{draft_id}"): {"200", "401", "403", "404", "422"},
    ("put", "/api/drafts/{draft_id}"): {"200", "401", "403", "404", "409", "422", "503"},
    ("delete", "/api/drafts/{draft_id}"): {"204", "401", "403", "404", "422"},
    # Fitur 002 (contracts 002 §3.1).
    ("post", "/api/imports"): {"201", "401", "403", "413", "422", "503"},
    ("get", "/api/imports"): {"200", "401", "403", "422"},
    ("get", "/api/imports/{batch_id}"): {"200", "401", "403", "404", "422"},
    ("post", "/api/imports/{batch_id}/header"): {"200", "401", "403", "404", "409", "422"},
    ("put", "/api/imports/{batch_id}/preview"): {
        "200", "401", "403", "404", "409", "422", "503"
    },
    ("get", "/api/imports/{batch_id}/preview"): {"200", "401", "403", "404", "422"},
    ("get", "/api/imports/{batch_id}/rows"): {"200", "401", "403", "404", "422"},
    ("patch", "/api/imports/{batch_id}/rows/{row_number}"): {
        "200", "401", "403", "404", "409", "422", "503"
    },
    ("post", "/api/imports/{batch_id}/commit"): {
        "200", "401", "403", "404", "409", "422", "503"
    },
    # Fitur 002 Fase 4 (contracts 002 §3.1–§3.2).
    ("delete", "/api/imports/{batch_id}"): {"204", "401", "403", "404", "409", "422", "503"},
    ("get", "/api/imports/{batch_id}/source-file"): {"200", "401", "403", "404", "422"},
    ("get", "/api/businesses/{business_id}/import-source"): {"200", "401", "403", "404", "422"},
    # Fitur 002 Fase 5 (contracts 002 §3.3).
    ("get", "/api/duplicate-pairs"): {"200", "401", "403", "422"},
    ("get", "/api/duplicate-pairs/{pair_id}"): {"200", "401", "403", "404", "422"},
    ("post", "/api/duplicate-pairs/{pair_id}/markings"): {
        "200", "401", "403", "404", "409", "422", "503"
    },
    # Fitur 002 Fase 7 (contracts 002 §3.4).
    ("get", "/api/reference/scale-rule"): {"200", "401", "403"},
    ("get", "/api/scale-preview"): {"200", "401", "403", "422"},
}


def test_openapi_paths_and_responses_match_contract() -> None:
    spec = app.openapi()
    actual: dict[tuple[str, str], set[str]] = {}
    for path, methods in spec["paths"].items():
        for method, op in methods.items():
            actual[(method.lower(), path)] = set(op["responses"].keys())

    assert actual == EXPECTED_CONTRACT_RESPONSES
    assert "ErrorEnvelope" in spec["components"]["schemas"]
    upload = spec["paths"]["/api/imports"]["post"]["requestBody"]["content"]
    assert set(upload) == {"application/octet-stream"}


def test_source_file_documented_as_xlsx_binary() -> None:
    responses = app.openapi()["paths"]["/api/imports/{batch_id}/source-file"]["get"]["responses"]
    assert set(responses["200"]["content"]) == {
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    }


# --- T106: keselarasan penuh dengan contracts 002 (kode galat §1, objek §2, endpoint §3) ---

IMPORT_BATCH_FIELDS = {
    "id", "status", "file_name", "file_sha256", "file_size", "sheet_name", "header_row",
    "summary", "previous_batch", "reimport_reason", "uploaded_by", "uploaded_at", "committed_by",
    "committed_at", "created_count", "capital_rule_version", "synonyms_version",
}
SCALE_RESULT_FIELDS = {
    "by_capital", "by_sales", "rule_version", "rule_is_example", "single_policy_status", "note",
}
PAIR_ITEM_FIELDS = {
    "id", "source", "match_reasons", "staff_status", "staff_status_label", "staff_status_version",
    "village", "business", "candidate", "created_at",
}
PROVENANCE_OPERATOR = {"imported_at", "row_number", "incomplete", "findings"}

# Skema komponen → atribut wajib menurut contracts 002 §2–§3 (set sama persis).
EXPECTED_SCHEMA_PROPERTIES: dict[str, set[str]] = {
    # §2 ImportBatch: daftar tanpa sheets/mapping (§3.1 GET /api/imports).
    "ImportBatchOut": IMPORT_BATCH_FIELDS | {"sheets", "mapping"},
    "ImportBatchListItem": IMPORT_BATCH_FIELDS,
    "ImportBatchDetail": IMPORT_BATCH_FIELDS | {"sheets", "mapping", "events"},
    "PreviewOut": IMPORT_BATCH_FIELDS | {"sheets", "mapping", "stale_corrections",
                                         "cancelled_corrections"},
    "PreviewState": {"batch", "stale_corrections"},
    "SheetOut": {"name", "hidden", "row_count", "previously_imported"},
    "PreviousBatch": {"id", "committed_at", "committed_by", "created_count"},
    "HeaderOut": {"columns", "suggested_mapping", "unmapped_duplicates", "reimport"},
    "ColumnOut": {"key", "header", "label"},
    # §2 ImportRow.
    "ImportRowOut": {"row_number", "status", "source", "mapped", "findings", "corrections",
                     "duplicate_matches", "duplicate_decision"},
    "FindingOut": {"field", "code", "severity", "message"},
    "RowPage": {"items", "page", "page_size", "total"},
    "BatchPage": {"items", "page", "page_size", "total"},
    "RowActionOut": {"rows", "summary"},
    # §2 ScaleResult; pratinjau tanpa computed_at (§3.4).
    "ScaleResult": SCALE_RESULT_FIELDS | {"computed_at"},
    "ScalePreviewOut": SCALE_RESULT_FIELDS,
    "ScaleCriterion": {"value", "label", "reason", "reason_label"},
    "ScaleRuleOut": {"version", "source_reference", "is_example", "capital_upper_bounds",
                     "sales_upper_bounds", "sales_band_ranges", "single_policy", "note"},
    "SinglePolicyOut": {"status"},
    # §2 ImportProvenance per peran.
    "ImportProvenance": PROVENANCE_OPERATOR,
    "ImportProvenanceStaff": PROVENANCE_OPERATOR | {"batch_id", "sheet_name", "file_name",
                                                     "imported_by"},
    "ProvenanceFinding": {"field", "code", "message"},
    # §3.2 nilai sumber impor (staf).
    "ImportSourceOut": {"batch_id", "sheet_name", "row_number", "source", "header_columns",
                        "mapping", "corrections", "capital_source_text"},
    # §3.3 pasangan duplikat.
    "DuplicatePairItem": PAIR_ITEM_FIELDS,
    "DuplicatePairDetail": PAIR_ITEM_FIELDS | {"markings", "decision", "decided_at",
                                               "continue_reason", "continue_reason_label",
                                               "has_operator_explanation"},
    "DuplicatePairPage": {"items", "page", "page_size", "total"},
    "BusinessSummary": {"id", "owner_name", "business_name", "business_type_raw", "data_origin"},
    "MarkingOut": {"version", "status", "status_label", "reason", "reason_label", "decided_by",
                   "decided_at"},
    "MarkingInput": {"status", "reason", "expected_version"},
    # Isi permintaan §3.1.
    "HeaderInput": {"sheet_name", "header_row"},
    "PreviewInput": {"sheet_name", "header_row", "mapping", "reimport_ack"},
    "ReimportAck": {"reason"},
    "CommitInput": set(),
}


def _schemas() -> dict:
    return app.openapi()["components"]["schemas"]


def _ref_name(schema: dict) -> str:
    return schema["$ref"].rsplit("/", 1)[-1]


def test_component_schemas_match_contract_objects() -> None:
    schemas = _schemas()
    for name, expected in EXPECTED_SCHEMA_PROPERTIES.items():
        assert name in schemas, name
        assert set(schemas[name].get("properties", {})) == expected, name
    # FR-025: tidak ada atribut skala tunggal pada objek apa pun.
    for name, schema in schemas.items():
        for prop in schema.get("properties", {}):
            assert prop not in {"scale_single", "single_scale", "business_scale"}, (name, prop)
    # Nilai sumber identitas tidak pernah ada di ImportProvenance (§2).
    assert "source" not in schemas["ImportProvenanceStaff"]["properties"]


def test_business_objects_extended_for_import_and_scale() -> None:
    schemas = _schemas()
    detail = set(schemas["BusinessDetail"]["properties"])
    assert {"data_origin", "scale", "import", "capital_origin", "capital_source_text"} <= detail
    item = set(schemas["BusinessListItem"]["properties"])
    assert {"data_origin", "scale", "import_incomplete"} <= item


def test_error_codes_and_reject_reasons_match_contract() -> None:
    from app.schemas.errors import ERROR_CODES, FILE_REJECTED_MESSAGES

    expected = {
        "FILE_REJECTED": (422, "Berkas tidak dapat diimpor."),
        "FILE_TOO_LARGE": (413, "Ukuran berkas melebihi 10 MB."),
        "REIMPORT_CONFIRMATION_REQUIRED": (409, "Berkas dan sheet ini sudah pernah diimpor."),
        "ROWS_UNRESOLVED": (
            409, "Masih ada baris bermasalah. Perbaiki atau kecualikan sebelum konfirmasi."
        ),
        "BATCH_STATE_CONFLICT": (409, "Status impor sudah berubah. Muat ulang halaman."),
    }
    for code, value in expected.items():
        assert ERROR_CODES[code] == value, code
    assert ERROR_CODES["DUPLICATE_REVIEW_REQUIRED"][0] == 409
    assert set(FILE_REJECTED_MESSAGES) == {
        "BUKAN_XLSX", "RUSAK", "TERLINDUNGI_ATAU_XLS", "TIDAK_AMAN", "TANPA_DATA",
        "TERLALU_BANYAK_BARIS",
    }
    error_body = set(_schemas()["ErrorBodySchema"]["properties"])
    assert {"code", "message", "reason", "row_numbers", "total", "previous_batch"} <= error_body


def _operation(method: str, path: str) -> dict:
    return app.openapi()["paths"][path][method]


def _params(method: str, path: str, where: str) -> dict[str, dict]:
    return {p["name"]: p for p in _operation(method, path).get("parameters", [])
            if p["in"] == where}


def test_query_and_header_parameters_match_contract() -> None:
    expected_query = {
        ("get", "/api/imports"): {"status", "page", "page_size"},
        ("get", "/api/imports/{batch_id}/rows"): {"status", "page", "page_size"},
        ("get", "/api/duplicate-pairs"): {"district_code", "village_code", "staff_status",
                                          "source", "page", "page_size"},
        ("get", "/api/scale-preview"): {"capital_idr", "annual_sales_band"},
    }
    for (method, path), names in expected_query.items():
        assert set(_params(method, path, "query")) == names, path
    assert "data_origin" in _params("get", "/api/businesses", "query")

    # `status` dan `staff_status` boleh berulang (array).
    rows_status = _params("get", "/api/imports/{batch_id}/rows", "query")["status"]["schema"]
    assert "array" in str(rows_status)
    staff_status = _params("get", "/api/duplicate-pairs", "query")["staff_status"]["schema"]
    assert "array" in str(staff_status)
    page_size = _params("get", "/api/imports/{batch_id}/rows", "query")["page_size"]["schema"]
    assert page_size.get("minimum") == 1 and page_size.get("maximum") == 100
    assert page_size.get("default") == 50

    # Header wajib (§3.1, §3.3).
    upload_headers = {name.lower() for name in _params("post", "/api/imports", "header")}
    assert {"x-nama-berkas", "idempotency-key"} <= upload_headers
    for method, path in (("post", "/api/imports/{batch_id}/commit"),
                         ("post", "/api/duplicate-pairs/{pair_id}/markings")):
        assert "idempotency-key" in {n.lower() for n in _params(method, path, "header")}, path


def test_response_models_match_contract_endpoints() -> None:
    expected = {
        ("post", "/api/imports", "201"): "ImportBatchOut",
        ("get", "/api/imports", "200"): "BatchPage",
        ("get", "/api/imports/{batch_id}", "200"): "ImportBatchDetail",
        ("post", "/api/imports/{batch_id}/header", "200"): "HeaderOut",
        ("put", "/api/imports/{batch_id}/preview", "200"): "PreviewOut",
        ("get", "/api/imports/{batch_id}/preview", "200"): "PreviewState",
        ("get", "/api/imports/{batch_id}/rows", "200"): "RowPage",
        ("patch", "/api/imports/{batch_id}/rows/{row_number}", "200"): "RowActionOut",
        ("post", "/api/imports/{batch_id}/commit", "200"): "ImportBatchOut",
        ("get", "/api/businesses/{business_id}/import-source", "200"): "ImportSourceOut",
        ("get", "/api/duplicate-pairs", "200"): "DuplicatePairPage",
        ("get", "/api/duplicate-pairs/{pair_id}", "200"): "DuplicatePairDetail",
        ("post", "/api/duplicate-pairs/{pair_id}/markings", "200"): "DuplicatePairDetail",
        ("get", "/api/reference/scale-rule", "200"): "ScaleRuleOut",
        ("get", "/api/scale-preview", "200"): "ScalePreviewOut",
    }
    for (method, path, status), name in expected.items():
        content = _operation(method, path)["responses"][status]["content"]["application/json"]
        assert _ref_name(content["schema"]) == name, (method, path)
    # Galat memakai amplop bersama.
    for status in ("403", "409", "413", "422"):
        response = _operation("post", "/api/imports")["responses"].get(status)
        if response and "content" in response:
            schema = response["content"]["application/json"]["schema"]
            assert _ref_name(schema) == "ErrorEnvelope", status


def test_row_patch_actions_match_contract() -> None:
    body = _operation("patch", "/api/imports/{batch_id}/rows/{row_number}")["requestBody"]
    schema = body["content"]["application/json"]["schema"]
    variants = {_ref_name(v) for v in schema.get("oneOf") or schema.get("anyOf")}
    schemas = _schemas()
    actions = set()
    for name in variants:
        action = schemas[name]["properties"]["action"]
        actions.add(action.get("const") or action["enum"][0])
    assert actions == {"PILIH_DESA", "ISI_MODAL", "MODAL_KOSONG", "KECUALIKAN",
                       "BATAL_KECUALIKAN", "DUPLIKAT_IMPOR_TERPISAH", "DUPLIKAT_KECUALIKAN"}
    assert set(schemas["ChooseVillage"]["properties"]) == {"action", "village_code",
                                                           "apply_to_same_source"}
    assert set(schemas["FillCapital"]["properties"]) == {"action", "capital_idr"}
    assert schemas["FillCapital"]["properties"]["capital_idr"].get("minimum") == 0
    assert set(schemas["DuplicateSeparate"]["properties"]["reason"]["enum"]) == {
        "USAHA_BERBEDA_MENURUT_SUMBER", "PERLU_PENINJAUAN_STAF"
    }
    assert set(schemas["MarkingInput"]["properties"]["status"]["enum"]) == {
        "USAHA_SAMA", "USAHA_BERBEDA", "BELUM_PASTI"
    }


# --- T124: penyelarasan penuh dengan contracts 003 §1–§3 (galat, penolakan, parameter, skema) ---

EXPECTED_SCHEMA_PROPERTIES_003: dict[str, set[str]] = {
    # §2 Referensi KBLI.
    "KbliVersionOut": {
        "version_label", "publication", "source_filename", "source_sha256",
        "entry_counts", "pdf_match_status", "pdf_matched_at", "loaded_at",
    },
    "KbliVersionBrief": {"version_label", "publication", "pdf_match_status"},
    "KbliCategoryOut": {"code", "title", "major_group_count"},
    "KbliCategoriesOut": {"version", "items"},
    "KbliSearchItem": {"level", "code", "title", "match", "snippet"},
    "KbliSearchOut": {"items", "total", "page", "page_size"},
    "KbliEntryOut": {"level", "code", "title", "description", "book_page", "pdf_page"},
    "KbliPathItem": {"level", "code", "title", "current"},
    "KbliChildItem": {"level", "code", "title"},
    "KbliDetailOut": {"entry", "path", "children", "version"},
    # §3.1 Options.
    "KbliOptionOut": {"version_label", "pdf_match_status"},
    "Bm25IndexOptionOut": {"id", "content_sha256"},
    "EmbeddingIndexOptionOut": {"id", "model_name", "is_simulated"},
    "IndexesOptionOut": {"bm25", "embedding"},
    "AdapterOptionOut": {"kind", "name", "status"},
    "PromptOptionOut": {"file", "sha256", "conditions"},
    "DinasRuleOptionOut": {"kind", "status", "version_label"},
    "GlossaryFixtureOptionOut": {"file", "label"},
    "BenchmarkLimitsOut": {
        "timeout_seconds_max", "max_retries_max", "repeats_max", "samples_max",
    },
    "BenchmarkOptionsOut": {
        "mode", "vector_backend", "kbli", "indexes", "adapters", "simulation_scenarios",
        "conditions", "k_values", "fusion_methods", "retrieval_modes", "fewshot_counts",
        "prompts", "dinas_rules", "glossary_fixtures", "limits",
    },
    # §3.2 Manifests.
    "AvailableManifestItemOut": {"directory", "filename", "registered"},
    "AvailableManifestsOut": {"items"},
    "RegisterManifestInput": {"directory", "filename", "kind"},
    "DevManifestOut": {
        "id", "kind", "filename", "directory_key", "sha256", "record_count", "dataset_label",
        "labels_available", "warnings", "registered_by", "registered_at", "is_active",
    },
    "DevManifestListOut": {"items"},
    # §3.3–§3.5 Runs.
    "FusionConfigInput": {"method", "rrf_c", "linear_weight_bm25", "pool_size"},
    "AdapterConfigInput": {"kind", "simulation_scenario"},
    "GlossaryConfigInput": {"source", "fixture_file"},
    "BenchmarkRunCreateInput": {
        "manifest_id", "conditions", "k_values", "fusion", "retrieval_mode", "adapter",
        "prompt_file", "temperature", "repeats", "consistency_samples", "sample_temperature",
        "fewshot_count", "fewshot_seed", "glossary", "timeout_seconds", "max_retries",
    },
    "RunProgressOut": {"done", "total"},
    "RunManifestRefOut": {"id", "filename", "sha256", "dataset_label"},
    "RejectionReasonOut": {"code", "message"},
    "BenchmarkRunListItemOut": {
        "id", "status", "mode", "conditions", "k_values", "fusion", "adapter", "is_simulated",
        "simulation_label", "progress", "created_by", "created_at", "started_at", "finished_at",
    },
    "BenchmarkRunListOut": {"items", "page", "page_size", "total"},
    "BenchmarkRunDetailOut": {
        "id", "status", "mode", "config", "config_sha256", "manifest", "is_simulated",
        "simulation_label", "rejection_reasons", "error_summary", "progress", "summary",
        "created_by", "created_at", "started_at", "finished_at",
    },
    # §3.6–§3.8 Records, Calls, Export.
    "BenchmarkRecordItemOut": {
        "id", "config_key", "record_id", "payload", "masking_counts", "retrieval_status",
        "candidates", "raw_output", "raw_output_masking_counts", "violations", "predicted_class",
        "predicted_major_group", "output_status", "is_abstain", "label_major_group",
        "label_class", "exclusion_reason", "created_at",
    },
    "BenchmarkRecordPageOut": {"items", "page", "page_size", "total"},
    "ModelCallItemOut": {
        "id", "record_id", "config_key", "call_kind", "attempt", "sample_index",
        "adapter_kind", "adapter_name", "model_version", "params", "status", "duration_ms",
        "tokens_in", "tokens_out", "token_null_reason", "cost", "cost_currency", "tariff_ref",
        "cost_null_reason", "cache_used", "created_at",
    },
    "ModelCallPageOut": {"items", "page", "page_size", "total"},
    "BenchmarkExportOut": {"label", "run", "summary", "records", "calls", "run_manifest"},
}


def test_fitur_003_component_schemas_match_contract() -> None:
    schemas = _schemas()
    for name, expected in EXPECTED_SCHEMA_PROPERTIES_003.items():
        assert name in schemas, name
        assert set(schemas[name].get("properties", {})) == expected, name
    # Tanpa kredensial, URL layanan, konteks nama, atau kata "pemenang" pada skema fitur 003.
    forbidden = {
        "api_key", "base_url", "konteks_penyamaran", "owner_name", "business_name",
        "pemenang", "winner", "risk", "perizinan", "oss", "kbli_2020",
    }
    for name in EXPECTED_SCHEMA_PROPERTIES_003:
        props = set(schemas[name].get("properties", {}))
        assert not (props & forbidden), (name, props & forbidden)


def test_fitur_003_error_and_rejection_codes_match_contract() -> None:
    from app.schemas.errors import ERROR_CODES
    from app.services.standardization import manifests, research_guard

    expected_errors = {
        "KBLI_NOT_FOUND": (404, "Kode tidak ditemukan pada KBLI 2025."),
        "KBLI_NOT_LOADED": (503, "Kamus KBLI 2025 belum dimuat."),
        "MANIFEST_REJECTED": (422, "Manifest tidak dapat didaftarkan."),
        "RUN_NOT_FOUND": (404, "Run tidak ditemukan."),
    }
    for code, value in expected_errors.items():
        assert ERROR_CODES[code] == value, code
    assert "violations" in set(_schemas()["ErrorBodySchema"]["properties"])

    assert set(manifests.VIOLATION_MESSAGES) == {
        "FORMAT_TIDAK_DIKENAL", "SPLIT_BUKAN_PENGEMBANGAN", "ID_UJI_TERKUNCI", "ID_GANDA",
        "TEKS_WAJIB_KOSONG", "LABEL_TIDAK_SAH", "BERKAS_TIDAK_ADA", "NAMA_BERKAS_TIDAK_SAH",
        "SUDAH_TERDAFTAR",
    }

    assert set(research_guard.MESSAGES) == {
        "MANIFEST_BERUBAH", "MANIFEST_ID_UJI", "KAMUS_BELUM_DICOCOKKAN", "INDEKS_TIDAK_SEPASANG",
        "ADAPTER_SIMULASI_RESEARCH", "EMBEDDING_SIMULASI_RESEARCH", "BM25_SAJA_RESEARCH",
        "VECTOR_BACKEND_RESEARCH", "DATASET_SINTETIS_RESEARCH", "DAFTAR_ID_UJI_TIDAK_ADA",
        "DAFTAR_ID_UJI_SINTETIS_RESEARCH", "ADAPTER_TIDAK_SIAP",
        "GLOSARIUM_MENUNGGU_DOKUMEN_DINAS", "FIXTURE_GLOSARIUM_BUKAN_DEVELOPMENT",
        "JUMLAH_MANIFEST_BUKAN_100", "CONTOH_P2B_TIDAK_CUKUP",
    }


def test_fitur_003_query_and_header_parameters_match_contract() -> None:
    expected_query = {
        ("get", "/api/reference/kbli"): {"q", "level", "page", "page_size"},
        ("get", "/api/benchmark/runs"): {"page", "page_size"},
        ("get", "/api/benchmark/runs/{run_id}/records"): {"config_key", "page", "page_size"},
        ("get", "/api/benchmark/runs/{run_id}/calls"): {"page", "page_size"},
    }
    for (method, path), names in expected_query.items():
        qparams = _params(method, path, "query")
        assert set(qparams) == names, path
        ps = qparams["page_size"]["schema"]
        assert ps.get("minimum") == 1 and ps.get("maximum") == 50 and ps.get("default") == 20, path
        pg = qparams["page"]["schema"]
        assert pg.get("minimum") == 1 and pg.get("default") == 1, path

    kbli_level = _params("get", "/api/reference/kbli", "query")["level"]["schema"]
    assert kbli_level.get("default") == "SEMUA"
    assert set(kbli_level.get("enum", [])) == {
        "SEMUA", "KATEGORI", "GOLONGAN_POKOK", "GOLONGAN", "SUBGOLONGAN", "KELOMPOK",
    }

    for path in ("/api/benchmark/manifests", "/api/benchmark/runs"):
        headers = {n.lower(): p for n, p in _params("post", path, "header").items()}
        assert "idempotency-key" in headers, path
        assert headers["idempotency-key"].get("required") is True, path


def test_fitur_003_response_models_match_contract() -> None:
    expected = {
        ("get", "/api/reference/kbli/version", "200"): "KbliVersionOut",
        ("get", "/api/reference/kbli/categories", "200"): "KbliCategoriesOut",
        ("get", "/api/reference/kbli", "200"): "KbliSearchOut",
        ("get", "/api/reference/kbli/{code}", "200"): "KbliDetailOut",
        ("get", "/api/benchmark/options", "200"): "BenchmarkOptionsOut",
        ("get", "/api/benchmark/manifests/available", "200"): "AvailableManifestsOut",
        ("get", "/api/benchmark/manifests", "200"): "DevManifestListOut",
        ("post", "/api/benchmark/manifests", "201"): "DevManifestOut",
        ("get", "/api/benchmark/runs", "200"): "BenchmarkRunListOut",
        ("post", "/api/benchmark/runs", "201"): "BenchmarkRunDetailOut",
        ("get", "/api/benchmark/runs/{run_id}", "200"): "BenchmarkRunDetailOut",
        ("get", "/api/benchmark/runs/{run_id}/records", "200"): "BenchmarkRecordPageOut",
        ("get", "/api/benchmark/runs/{run_id}/calls", "200"): "ModelCallPageOut",
        ("get", "/api/benchmark/runs/{run_id}/export", "200"): "BenchmarkExportOut",
    }
    for (method, path, status), name in expected.items():
        content = _operation(method, path)["responses"][status]["content"]["application/json"]
        assert _ref_name(content["schema"]) == name, (method, path)

    manifest_content = _operation("get", "/api/benchmark/runs/{run_id}/manifest")["responses"][
        "200"
    ]["content"]
    assert "application/json" in manifest_content

