"""Adapter embedding (fitur 003 T079; research R8, KT-133; FR-022).

- `SimulatedHashEmbedding` (`simulasi-hash-v1`): *feature hashing* 256 dimensi. Untuk setiap token
  `teks-v1` dan setiap trigram karakter token (dengan penanda tepi `#`), indeks dan tanda diambil
  dari SHA-256, dijumlahkan, lalu dinormalisasi L2. Tanpa jaringan, GPU, atau keacakan: teks sama →
  vektor sama. Selalu berlabel simulasi dan dikecualikan dari hasil penelitian.
- `UnconfiguredEmbeddingAdapter`: antarmuka model embedding nyata berstatus "tidak dikonfigurasi".
  ⏳ Model embedding multibahasa belum dipilih (panduan §14); tidak ada unduhan model.
"""

import hashlib
import math
from collections.abc import Sequence
from functools import lru_cache
from typing import Protocol, runtime_checkable

from app.services.standardization import text_normalizer

DIM = 256
SIMULATED_MODEL_NAME = "simulasi-hash-v1"
SIMULATED_MODEL_VERSION = f"{DIM}d-{text_normalizer.VERSION}"
STATUS_READY = "SIAP"
STATUS_NOT_CONFIGURED = "TIDAK_DIKONFIGURASI"
SIMULATION_LABEL = "simulasi — bukan hasil penelitian"


class EmbeddingNotConfigured(Exception):
    """Model embedding nyata belum dikonfigurasi."""


@runtime_checkable
class EmbeddingAdapter(Protocol):
    model_name: str
    model_version: str
    dim: int
    is_simulated: bool
    status: str
    label: str

    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


@lru_cache(maxsize=200_000)
def _feature(feature: str) -> tuple[int, float]:
    digest = hashlib.sha256(feature.encode("utf-8")).digest()
    index = int.from_bytes(digest[:4], "big") % DIM
    sign = 1.0 if digest[4] & 1 == 0 else -1.0
    return index, sign


def _features(tokens: Sequence[str]) -> list[str]:
    feats: list[str] = []
    for token in tokens:
        feats.append(f"t:{token}")
        padded = f"#{token}#"
        feats.extend(f"g:{padded[i:i + 3]}" for i in range(len(padded) - 2))
    return feats


class SimulatedHashEmbedding:
    model_name = SIMULATED_MODEL_NAME
    model_version = SIMULATED_MODEL_VERSION
    dim = DIM
    is_simulated = True
    status = STATUS_READY
    label = SIMULATION_LABEL

    def embed_one(self, text: str) -> list[float]:
        vector = [0.0] * DIM
        for feat in _features(text_normalizer.tokenize(text)):
            index, sign = _feature(feat)
            vector[index] += sign
        norm = math.sqrt(sum(v * v for v in vector))
        if norm == 0.0:
            return [0.0] * DIM
        return [v / norm for v in vector]

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [self.embed_one(t) for t in texts]


class UnconfiguredEmbeddingAdapter:
    model_name = "belum-dipilih"
    model_version = "-"
    dim = DIM
    is_simulated = False
    status = STATUS_NOT_CONFIGURED
    label = "model embedding nyata — tidak dikonfigurasi"

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        raise EmbeddingNotConfigured(
            "Model embedding nyata belum dikonfigurasi (menunggu pemilihan model, panduan §14)."
        )


def adapter_for(model_name: str | None) -> EmbeddingAdapter:
    """Adapter untuk nama model indeks; selain simulasi → "tidak dikonfigurasi"."""
    if model_name == SIMULATED_MODEL_NAME:
        return SimulatedHashEmbedding()
    return UnconfiguredEmbeddingAdapter()
