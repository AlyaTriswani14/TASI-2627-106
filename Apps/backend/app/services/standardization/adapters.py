"""Antarmuka adapter model, adapter simulasi berskenario, dan status lokal/proprietary
(fitur 003 T104; research R11, KT-136; FR-023–FR-026).

⏳ Model open-weight lokal, model proprietary, kredensial, GPU/API, dan anggaran menunggu dipilih
(panduan §14). Modul ini tidak mengimpor atau memanggil klien HTTP apa pun; kredensial tidak pernah
diserialisasi; kegagalan lokal tidak pernah dialihkan ke proprietary.
"""

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from pydantic import SecretStr

from app.settings import Settings

KIND_SIMULASI = "SIMULASI"
KIND_LOCAL = "OPEN_WEIGHT_LOKAL"
KIND_PROPRIETARY = "PROPRIETARY"

STATUS_READY = "SIAP"
STATUS_NOT_CONFIGURED = "TIDAK_DIKONFIGURASI"
STATUS_NOT_IMPLEMENTED = "BELUM_DIIMPLEMENTASI"

SIMULATION_SCENARIOS = (
    "NORMAL",
    "JSON_RUSAK",
    "KODE_LUAR_KAMUS",
    "KODE_LUAR_KANDIDAT",
    "HIERARKI_SALAH",
    "ALASAN_PANJANG",
    "TIMEOUT_SEKALI",
    "TANPA_TOKEN",
    "ABSTAIN",
)

# Kode KBLI 2025 nyata untuk simulasi B1 / KODE_LUAR_KANDIDAT.
_FALLBACK_VALID_CODES = ("10794", "47111", "01111", "56101", "62011", "96090")


class AdapterNotReadyError(RuntimeError):
    """Adapter nyata belum dikonfigurasi atau klien HTTP-nya belum diimplementasikan."""


@dataclass(frozen=True)
class AdapterRequest:
    record_id: str
    condition: str
    call_kind: str
    attempt: int
    sample_index: int | None
    prompt: str
    candidates: list[dict[str, Any]]
    temperature: float
    timeout_seconds: int
    record_index: int | None = None


@dataclass(frozen=True)
class AdapterResponse:
    raw_text: str | None
    tokens_in: int | None
    tokens_out: int | None
    token_null_reason: str | None
    status: str  # BERHASIL | GAGAL | TIMEOUT
    error_code: str | None = None


@runtime_checkable
class ModelAdapter(Protocol):
    kind: str
    name: str | None
    model_version: str
    is_simulated: bool

    def status(self) -> str: ...

    def params(self, request: AdapterRequest) -> dict[str, Any]: ...

    def generate(self, request: AdapterRequest) -> AdapterResponse: ...


def _seed_int(request: AdapterRequest) -> int:
    key = f"{request.record_id}|{request.call_kind}|{request.sample_index or 0}"
    digest = hashlib.sha256(key.encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big")


class SimulatedModelAdapter:
    """Adapter simulasi deterministik per (ID record, jenis panggilan, indeks sampel)."""

    kind = KIND_SIMULASI
    name = "simulasi-v1"
    model_version = "simulasi-v1"
    is_simulated = True

    def __init__(
        self,
        scenario: str = "NORMAL",
        *,
        scenarios: Sequence[str] | None = None,
    ) -> None:
        if scenario not in SIMULATION_SCENARIOS:
            raise ValueError(f"Skenario simulasi tidak dikenal: {scenario}")
        if scenarios is not None:
            if not scenarios or any(s not in SIMULATION_SCENARIOS for s in scenarios):
                raise ValueError("Daftar skenario simulasi tidak sah.")
            self.scenarios: tuple[str, ...] = tuple(scenarios)
        else:
            self.scenarios = (scenario,)
        self.scenario = self.scenarios[0]

    def status(self) -> str:
        return STATUS_READY

    def _pick_scenario(self, request: AdapterRequest) -> str:
        if len(self.scenarios) == 1:
            return self.scenarios[0]
        idx = request.record_index if request.record_index is not None else _seed_int(request)
        return self.scenarios[idx % len(self.scenarios)]

    def params(self, request: AdapterRequest) -> dict[str, Any]:
        return {
            "temperature": request.temperature,
            "timeout_seconds": request.timeout_seconds,
            "simulation_scenario": self._pick_scenario(request),
        }

    def _choose_candidate_code(self, request: AdapterRequest) -> str | None:
        codes = [str(c["code"]) for c in request.candidates if "code" in c]
        if not codes:
            return _FALLBACK_VALID_CODES[0] if request.condition == "B1" else None
        if request.temperature > 0 and len(codes) > 1:
            return codes[_seed_int(request) % min(len(codes), 2)]
        return codes[0]

    def generate(self, request: AdapterRequest) -> AdapterResponse:
        scenario = self._pick_scenario(request)
        seed = _seed_int(request)
        tok_in = 110 + (seed % 40)
        tok_out = 28 + (seed % 15)

        if scenario == "TIMEOUT_SEKALI" and request.attempt == 1:
            return AdapterResponse(
                raw_text=None,
                tokens_in=None,
                tokens_out=None,
                token_null_reason="pemanggilan timeout",
                status="TIMEOUT",
                error_code="TIMEOUT",
            )

        if scenario == "JSON_RUSAK":
            return AdapterResponse(
                raw_text='{"kode_kbli": "10794", tidak valid',
                tokens_in=tok_in,
                tokens_out=tok_out,
                token_null_reason=None,
                status="BERHASIL",
            )

        if scenario == "ABSTAIN":
            payload = {
                "kode_kbli": None,
                "golongan_pokok": None,
                "status": "PERLU_VERIFIKASI",
                "keyakinan": 0.25,
                "alasan": "Informasi usaha belum mencukupi untuk menentukan kode secara pasti.",
            }
            return AdapterResponse(
                raw_text=json.dumps(payload, ensure_ascii=False),
                tokens_in=tok_in,
                tokens_out=tok_out,
                token_null_reason=None,
                status="BERHASIL",
            )

        code = self._choose_candidate_code(request)
        if code is None:
            payload = {
                "kode_kbli": None,
                "golongan_pokok": None,
                "status": "PERLU_VERIFIKASI",
                "keyakinan": 0.1,
                "alasan": "Kandidat tidak tersedia untuk kondisi retrieval ini.",
            }
            return AdapterResponse(
                raw_text=json.dumps(payload, ensure_ascii=False),
                tokens_in=tok_in,
                tokens_out=tok_out,
                token_null_reason=None,
                status="BERHASIL",
            )

        major = code[:2]
        reason = "Klasifikasi simulasi sesuai deskripsi usaha dan kandidat."
        if scenario == "KODE_LUAR_KAMUS":
            code, major = "99999", "99"
            reason = "Kode simulasi di luar kamus resmi."
        elif scenario == "KODE_LUAR_KANDIDAT":
            cand_set = {str(c.get("code")) for c in request.candidates}
            picked = next((c for c in _FALLBACK_VALID_CODES if c not in cand_set), "01111")
            code, major = picked, picked[:2]
            reason = "Kode simulasi sah di kamus tetapi di luar daftar kandidat."
        elif scenario == "HIERARKI_SALAH":
            major = "47" if code[:2] != "47" else "10"
            reason = "Golongan pokok simulasi tidak cocok dengan dua digit awal kode."
        elif scenario == "ALASAN_PANJANG":
            reason = (
                "Kalimat pertama menjelaskan usaha. "
                "Kalimat kedua menjelaskan produk. "
                "Kalimat ketiga melebihi batas dua kalimat."
            )

        payload = {
            "kode_kbli": code,
            "golongan_pokok": major,
            "status": "TERKODE",
            "keyakinan": 0.85,
            "alasan": reason,
        }
        if scenario == "TANPA_TOKEN":
            return AdapterResponse(
                raw_text=json.dumps(payload, ensure_ascii=False),
                tokens_in=None,
                tokens_out=None,
                token_null_reason="tidak dilaporkan adapter",
                status="BERHASIL",
            )
        return AdapterResponse(
            raw_text=json.dumps(payload, ensure_ascii=False),
            tokens_in=tok_in,
            tokens_out=tok_out,
            token_null_reason=None,
            status="BERHASIL",
        )


class LocalModelAdapter:
    """Adapter model open-weight lokal (belum terhubung HTTP sebelum model/server dipilih)."""

    kind = KIND_LOCAL
    is_simulated = False

    def __init__(self, *, base_url: str | None, model_name: str | None) -> None:
        self._base_url = base_url.strip() if base_url else None
        self._configured = bool(self._base_url and model_name and model_name.strip())
        self.name = model_name.strip() if self._configured and model_name else None
        self.model_version = self.name or "-"

    def __repr__(self) -> str:
        return f"LocalModelAdapter(name={self.name!r}, status={self.status()!r})"

    def status(self) -> str:
        return STATUS_NOT_IMPLEMENTED if self._configured else STATUS_NOT_CONFIGURED

    def params(self, request: AdapterRequest) -> dict[str, Any]:
        return {
            "temperature": request.temperature,
            "timeout_seconds": request.timeout_seconds,
        }

    def generate(self, request: AdapterRequest) -> AdapterResponse:
        raise AdapterNotReadyError(
            "Adapter open-weight lokal belum siap dipanggil "
            "(menunggu pemilihan model, panduan §14)."
        )


class ProprietaryModelAdapter:
    """Adapter model proprietary (belum terhubung HTTP sebelum penyedia/anggaran dipilih)."""

    kind = KIND_PROPRIETARY
    is_simulated = False

    def __init__(
        self,
        *,
        base_url: str | None,
        api_key: SecretStr | str | None,
        model_name: str | None,
    ) -> None:
        self._base_url = base_url.strip() if base_url else None
        raw_key = api_key.get_secret_value() if isinstance(api_key, SecretStr) else api_key
        self._has_key = bool(raw_key and raw_key.strip())
        self._configured = bool(
            self._base_url and self._has_key and model_name and model_name.strip()
        )
        self.name = model_name.strip() if self._configured and model_name else None
        self.model_version = self.name or "-"

    def __repr__(self) -> str:
        return f"ProprietaryModelAdapter(name={self.name!r}, status={self.status()!r})"

    def status(self) -> str:
        return STATUS_NOT_IMPLEMENTED if self._configured else STATUS_NOT_CONFIGURED

    def params(self, request: AdapterRequest) -> dict[str, Any]:
        return {
            "temperature": request.temperature,
            "timeout_seconds": request.timeout_seconds,
        }

    def generate(self, request: AdapterRequest) -> AdapterResponse:
        raise AdapterNotReadyError(
            "Adapter proprietary belum siap dipanggil "
            "(menunggu pemilihan penyedia/anggaran, panduan §14)."
        )


def build_adapter(
    kind: str,
    settings: Settings,
    *,
    scenario: str = "NORMAL",
    scenarios: Sequence[str] | None = None,
) -> ModelAdapter:
    if kind == KIND_SIMULASI:
        return SimulatedModelAdapter(scenario=scenario, scenarios=scenarios)
    if kind == KIND_LOCAL:
        return LocalModelAdapter(
            base_url=settings.LOCAL_MODEL_BASE_URL,
            model_name=settings.LOCAL_MODEL_NAME,
        )
    if kind == KIND_PROPRIETARY:
        return ProprietaryModelAdapter(
            base_url=settings.PROPRIETARY_API_BASE_URL,
            api_key=settings.PROPRIETARY_API_KEY,
            model_name=settings.PROPRIETARY_MODEL_NAME,
        )
    raise ValueError(f"Jenis adapter tidak dikenal: {kind}")


def adapter_options(settings: Settings) -> list[dict[str, Any]]:
    """Daftar ringkasan status adapter untuk `/api/benchmark/options`, tanpa URL atau kredensial."""
    adapters: list[ModelAdapter] = [
        SimulatedModelAdapter(),
        build_adapter(KIND_LOCAL, settings),
        build_adapter(KIND_PROPRIETARY, settings),
    ]
    return [{"kind": a.kind, "name": a.name, "status": a.status()} for a in adapters]
