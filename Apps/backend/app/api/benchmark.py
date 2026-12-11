"""Endpoint benchmark pengembangan khusus staf dinas (fitur 003 T111; contracts §3, §4).

Seluruh rute `/api/benchmark/**` dijaga `require_staff` (sesi 401 -> peran 403 -> objek 404).
Operator desa dan pimpinan mendapat 403 identik tanpa isi.
"""

import uuid

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.access import require_staff
from app.db import get_db
from app.models.benchmark import BenchmarkRecordResult, BenchmarkRun, DevManifest, ModelCall
from app.models.retrieval import RetrievalIndex
from app.models.users import User
from app.models.wilayah import ReferenceVersion
from app.schemas.benchmark import (
    AdapterOptionOut,
    AvailableManifestItemOut,
    AvailableManifestsOut,
    BenchmarkExportOut,
    BenchmarkLimitsOut,
    BenchmarkOptionsOut,
    BenchmarkRecordItemOut,
    BenchmarkRecordPageOut,
    BenchmarkRunCreateInput,
    BenchmarkRunDetailOut,
    BenchmarkRunListItemOut,
    BenchmarkRunListOut,
    Bm25IndexOptionOut,
    DevManifestListOut,
    DevManifestOut,
    DinasRuleOptionOut,
    EmbeddingIndexOptionOut,
    GlossaryFixtureOptionOut,
    IndexesOptionOut,
    KbliOptionOut,
    ModelCallItemOut,
    ModelCallPageOut,
    PromptOptionOut,
    RegisterManifestInput,
    RejectionReasonOut,
    RunManifestRefOut,
    RunProgressOut,
)
from app.schemas.errors import AppError, error_responses
from app.schemas.imports import UserRef
from app.services.standardization import (
    adapters,
    dinas_rules,
    manifests,
    prompts,
    runner,
)
from app.services.standardization.vector_store import detect_vector_backend
from app.settings import get_settings

router = APIRouter(prefix="/api/benchmark", dependencies=[Depends(require_staff)])
IdempotencyKey = Header(alias="Idempotency-Key")


def _user_refs(db: Session, user_ids: set[uuid.UUID]) -> dict[uuid.UUID, UserRef]:
    if not user_ids:
        return {}
    rows = db.execute(select(User.id, User.display_name).where(User.id.in_(user_ids))).all()
    return {uid: UserRef(id=uid, display_name=name) for uid, name in rows}


def _manifest_out(row: DevManifest, users: dict[uuid.UUID, UserRef]) -> DevManifestOut:
    return DevManifestOut(
        id=row.id,
        kind=row.kind,
        filename=row.filename,
        directory_key=row.directory_key,
        sha256=row.sha256,
        record_count=row.record_count,
        dataset_label=row.dataset_label,
        labels_available=row.labels_available,
        warnings=list(row.warnings or []),
        registered_by=users.get(row.registered_by, UserRef(id=row.registered_by, display_name="-")),
        registered_at=row.registered_at,
        is_active=row.is_active,
    )


def _load_run(db: Session, run_id: uuid.UUID) -> BenchmarkRun:
    run = db.get(BenchmarkRun, run_id)
    if run is None:
        raise AppError("RUN_NOT_FOUND")
    return run


def _run_detail_out(db: Session, run: BenchmarkRun) -> BenchmarkRunDetailOut:
    manifest = db.get(DevManifest, run.manifest_id)
    users = _user_refs(db, {run.created_by})
    return BenchmarkRunDetailOut(
        id=run.id,
        status=run.status,
        mode=run.mode,
        config=run.config,
        config_sha256=run.config_sha256,
        manifest=RunManifestRefOut(
            id=run.manifest_id,
            filename=manifest.filename if manifest else "-",
            sha256=run.manifest_sha256,
            dataset_label=manifest.dataset_label if manifest else "-",
        ),
        is_simulated=run.is_simulated,
        simulation_label=run.simulation_label,
        rejection_reasons=[RejectionReasonOut(**r) for r in (run.rejection_reasons or [])],
        error_summary=run.error_summary,
        progress=RunProgressOut(done=run.progress_done, total=run.progress_total),
        summary=run.summary,
        created_by=users.get(run.created_by, UserRef(id=run.created_by, display_name="-")),
        created_at=run.created_at,
        started_at=run.started_at,
        finished_at=run.finished_at,
    )


def _record_out(row: BenchmarkRecordResult) -> BenchmarkRecordItemOut:
    return BenchmarkRecordItemOut(
        id=row.id,
        config_key=row.config_key,
        record_id=row.record_id,
        payload=row.payload,
        masking_counts=row.masking_counts,
        retrieval_status=row.retrieval_status,
        candidates=row.candidates,
        raw_output=row.raw_output,
        raw_output_masking_counts=row.raw_output_masking_counts,
        violations=row.violations,
        predicted_class=row.predicted_class,
        predicted_major_group=row.predicted_major_group,
        output_status=row.output_status,
        is_abstain=row.is_abstain,
        label_major_group=row.label_major_group,
        label_class=row.label_class,
        exclusion_reason=row.exclusion_reason,
        created_at=row.created_at,
    )


def _call_out(row: ModelCall) -> ModelCallItemOut:
    return ModelCallItemOut(
        id=row.id,
        record_id=row.record_id,
        config_key=row.config_key,
        call_kind=row.call_kind,
        attempt=row.attempt,
        sample_index=row.sample_index,
        adapter_kind=row.adapter_kind,
        adapter_name=row.adapter_name,
        model_version=row.model_version,
        params=row.params,
        status=row.status,
        duration_ms=row.duration_ms,
        tokens_in=row.tokens_in,
        tokens_out=row.tokens_out,
        token_null_reason=row.token_null_reason,
        cost=row.cost,
        cost_currency=row.cost_currency,
        tariff_ref=row.tariff_ref,
        cost_null_reason=row.cost_null_reason,
        cache_used=row.cache_used,
        created_at=row.created_at,
    )


@router.get("/options", responses=error_responses(401, 403))
def benchmark_options(request: Request, db: Session = Depends(get_db)) -> BenchmarkOptionsOut:
    settings = get_settings()
    vb = getattr(request.app.state, "vector_backend", None) or detect_vector_backend(db)
    kbli = db.scalar(
        select(ReferenceVersion).where(
            ReferenceVersion.kind == "KBLI", ReferenceVersion.is_active.is_(True)
        )
    )
    bm25_idx = (
        db.scalar(
            select(RetrievalIndex)
            .where(RetrievalIndex.kind == "BM25", RetrievalIndex.kbli_version_id == kbli.id)
            .order_by(RetrievalIndex.created_at.desc())
            .limit(1)
        )
        if kbli
        else None
    )
    emb_idx = (
        db.scalar(
            select(RetrievalIndex)
            .where(RetrievalIndex.kind == "EMBEDDING", RetrievalIndex.kbli_version_id == kbli.id)
            .order_by(RetrievalIndex.created_at.desc())
            .limit(1)
        )
        if kbli
        else None
    )
    rules = dinas_rules.load_dinas_rules(db)
    rule_order = ("GLOSARIUM_P2A", "ATURAN_PENGODEAN_KBLI", "PADANAN_KLASTER")
    return BenchmarkOptionsOut(
        mode=settings.APP_MODE,
        vector_backend=vb,
        kbli=(
            KbliOptionOut(
                version_label=kbli.version_label,
                pdf_match_status=kbli.pdf_match_status or "BELUM_DICOCOKKAN",
            )
            if kbli
            else None
        ),
        indexes=IndexesOptionOut(
            bm25=Bm25IndexOptionOut(id=bm25_idx.id, content_sha256=bm25_idx.content_sha256)
            if bm25_idx
            else None,
            embedding=(
                EmbeddingIndexOptionOut(
                    id=emb_idx.id,
                    model_name=emb_idx.embedding_model_name or "-",
                    is_simulated=emb_idx.is_simulated,
                )
                if emb_idx
                else None
            ),
        ),
        adapters=[AdapterOptionOut(**item) for item in adapters.adapter_options(settings)],
        simulation_scenarios=list(adapters.SIMULATION_SCENARIOS),
        conditions=["B0", "B1", "P1", "P2a", "P2b"],
        k_values=[5, 10, 20],
        fusion_methods=["RRF", "LINEAR"],
        retrieval_modes=["HIBRIDA", "BM25_SAJA"],
        fewshot_counts=[3, 5, 8],
        prompts=[
            PromptOptionOut(file=p.file, sha256=p.sha256, conditions=p.conditions)
            for p in prompts.list_prompts()
        ],
        dinas_rules=[
            DinasRuleOptionOut(
                kind=rules[k].kind, status=rules[k].status, version_label=rules[k].version_label
            )
            for k in rule_order
        ],
        glossary_fixtures=[
            GlossaryFixtureOptionOut(**g)
            for g in runner.list_glossary_fixtures(settings.APP_MODE, settings)
        ],
        limits=BenchmarkLimitsOut(),
    )


@router.get("/manifests/available", responses=error_responses(401, 403))
def available_manifests(db: Session = Depends(get_db)) -> AvailableManifestsOut:
    items = manifests.list_available_manifests(db, get_settings())
    return AvailableManifestsOut(items=[AvailableManifestItemOut(**i) for i in items])


@router.get("/manifests", responses=error_responses(401, 403))
def list_manifests(db: Session = Depends(get_db)) -> DevManifestListOut:
    rows = db.scalars(select(DevManifest).order_by(DevManifest.registered_at.desc())).all()
    users = _user_refs(db, {r.registered_by for r in rows})
    return DevManifestListOut(items=[_manifest_out(r, users) for r in rows])


@router.post("/manifests", status_code=201, responses=error_responses(401, 403, 422, 503))
def register_manifest(
    body: RegisterManifestInput,
    idempotency_key: uuid.UUID = IdempotencyKey,
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> DevManifestOut:
    row = manifests.register_manifest(
        db,
        user,
        directory=body.directory,
        filename=body.filename,
        kind=body.kind,
        idempotency_key=idempotency_key,
        settings=get_settings(),
    )
    users = _user_refs(db, {row.registered_by})
    return _manifest_out(row, users)


@router.get("/runs", responses=error_responses(401, 403, 422))
def list_runs(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db),
) -> BenchmarkRunListOut:
    total = db.scalar(select(func.count()).select_from(BenchmarkRun)) or 0
    rows = db.scalars(
        select(BenchmarkRun)
        .order_by(BenchmarkRun.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    users = _user_refs(db, {r.created_by for r in rows})
    items = [
        BenchmarkRunListItemOut(
            id=r.id,
            status=r.status,
            mode=r.mode,
            conditions=r.config.get("conditions", []),
            k_values=r.config.get("k_values", []),
            fusion=r.config.get("fusion", {}),
            adapter=r.config.get("adapter", {}),
            is_simulated=r.is_simulated,
            simulation_label=r.simulation_label,
            progress=RunProgressOut(done=r.progress_done, total=r.progress_total),
            created_by=users.get(r.created_by, UserRef(id=r.created_by, display_name="-")),
            created_at=r.created_at,
            started_at=r.started_at,
            finished_at=r.finished_at,
        )
        for r in rows
    ]
    return BenchmarkRunListOut(items=items, page=page, page_size=page_size, total=total)


@router.post("/runs", status_code=201, responses=error_responses(401, 403, 422, 503))
def create_run(
    request: Request,
    body: BenchmarkRunCreateInput,
    idempotency_key: uuid.UUID = IdempotencyKey,
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> BenchmarkRunDetailOut:
    vb = getattr(request.app.state, "vector_backend", None)
    run = runner.create_run(
        db,
        user,
        body,
        idempotency_key=idempotency_key,
        vector_backend=vb,
        settings=get_settings(),
    )
    bg_worker = getattr(request.app.state, "benchmark_worker", None)
    if bg_worker is not None and run.status == "ANTRE":
        bg_worker.notify()
    return _run_detail_out(db, run)


@router.get("/runs/{run_id}", responses=error_responses(401, 403, 404, 422))
def get_run(run_id: uuid.UUID, db: Session = Depends(get_db)) -> BenchmarkRunDetailOut:
    run = _load_run(db, run_id)
    return _run_detail_out(db, run)


@router.get("/runs/{run_id}/records", responses=error_responses(401, 403, 404, 422))
def list_run_records(
    run_id: uuid.UUID,
    config_key: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db),
) -> BenchmarkRecordPageOut:
    _load_run(db, run_id)
    conds = [BenchmarkRecordResult.run_id == run_id]
    if config_key:
        conds.append(BenchmarkRecordResult.config_key == config_key)
    total = db.scalar(select(func.count()).select_from(BenchmarkRecordResult).where(*conds)) or 0
    rows = db.scalars(
        select(BenchmarkRecordResult)
        .where(*conds)
        .order_by(BenchmarkRecordResult.created_at.asc(), BenchmarkRecordResult.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return BenchmarkRecordPageOut(
        items=[_record_out(r) for r in rows], page=page, page_size=page_size, total=total
    )


@router.get("/runs/{run_id}/calls", responses=error_responses(401, 403, 404, 422))
def list_run_calls(
    run_id: uuid.UUID,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db),
) -> ModelCallPageOut:
    _load_run(db, run_id)
    total = (
        db.scalar(select(func.count()).select_from(ModelCall).where(ModelCall.run_id == run_id))
        or 0
    )
    rows = db.scalars(
        select(ModelCall)
        .where(ModelCall.run_id == run_id)
        .order_by(ModelCall.created_at.asc(), ModelCall.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return ModelCallPageOut(
        items=[_call_out(c) for c in rows], page=page, page_size=page_size, total=total
    )


@router.get("/runs/{run_id}/manifest", responses=error_responses(401, 403, 404, 422))
def download_run_manifest(run_id: uuid.UUID, db: Session = Depends(get_db)) -> JSONResponse:
    run = _load_run(db, run_id)
    payload = dict(run.run_manifest or {})
    if "label" not in payload:
        payload["label"] = run.simulation_label
    return JSONResponse(
        content=payload,
        headers={"Content-Disposition": f'attachment; filename="run-manifest-{run.id}.json"'},
    )


@router.get(
    "/runs/{run_id}/export",
    response_model=BenchmarkExportOut,
    responses=error_responses(401, 403, 404, 422),
)
def export_run(run_id: uuid.UUID, db: Session = Depends(get_db)) -> JSONResponse:
    run = _load_run(db, run_id)
    run_detail = _run_detail_out(db, run)
    recs = db.scalars(
        select(BenchmarkRecordResult)
        .where(BenchmarkRecordResult.run_id == run_id)
        .order_by(BenchmarkRecordResult.created_at.asc(), BenchmarkRecordResult.id.asc())
    ).all()
    calls = db.scalars(
        select(ModelCall)
        .where(ModelCall.run_id == run_id)
        .order_by(ModelCall.created_at.asc(), ModelCall.id.asc())
    ).all()
    body = BenchmarkExportOut(
        label=run.simulation_label,
        run=run_detail,
        summary=run.summary,
        records=[_record_out(r) for r in recs],
        calls=[_call_out(c) for c in calls],
        run_manifest=run.run_manifest,
    )
    return JSONResponse(
        content=body.model_dump(mode="json"),
        headers={"Content-Disposition": f'attachment; filename="benchmark-export-{run.id}.json"'},
    )
