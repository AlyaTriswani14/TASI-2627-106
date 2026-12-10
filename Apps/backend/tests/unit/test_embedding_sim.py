"""Embedding simulasi `simulasi-hash-v1` (fitur 003 T069; research R8, KT-133; FR-022).

Simulasi berlabel; adapter embedding nyata hanya antarmuka berstatus "tidak dikonfigurasi".
"""

import math

import pytest

from app.services.standardization import embedding


@pytest.fixture
def sim() -> embedding.SimulatedHashEmbedding:
    return embedding.SimulatedHashEmbedding()


def test_dimension_and_unit_norm(sim: embedding.SimulatedHashEmbedding) -> None:
    (vector,) = sim.embed(["industri keripik pisang"])
    assert len(vector) == embedding.DIM == 256
    assert math.sqrt(sum(v * v for v in vector)) == pytest.approx(1.0, abs=1e-9)


def test_deterministic(sim: embedding.SimulatedHashEmbedding) -> None:
    a = sim.embed(["perdagangan eceran kopi", "tenun ulos"])
    b = embedding.SimulatedHashEmbedding().embed(["perdagangan eceran kopi", "tenun ulos"])
    assert a == b
    assert a[0] != a[1]


def test_normalized_text_equivalence(sim: embedding.SimulatedHashEmbedding) -> None:
    # Teks dinormalisasi `teks-v1` lebih dulu: huruf besar/tanda baca/kata fungsi tidak berpengaruh.
    assert sim.embed(["Kopi, dan TEH!"]) == sim.embed(["kopi teh"])


def test_lexical_overlap_gives_higher_cosine(sim: embedding.SimulatedHashEmbedding) -> None:
    q, near, far = sim.embed(["keripik pisang", "industri keripik pisang", "jasa angkutan laut"])
    def cos(a, b):
        return sum(x * y for x, y in zip(a, b, strict=True))
    assert cos(q, near) > cos(q, far)


def test_empty_text_gives_zero_vector(sim: embedding.SimulatedHashEmbedding) -> None:
    (vector,) = sim.embed(["  ---  "])
    assert vector == [0.0] * 256
    assert sim.embed([]) == []


def test_simulated_adapter_labelled(sim: embedding.SimulatedHashEmbedding) -> None:
    assert sim.model_name == "simulasi-hash-v1"
    assert sim.model_version
    assert sim.is_simulated is True
    assert sim.status == embedding.STATUS_READY
    assert "simulasi" in sim.label.lower()
    assert sim.dim == 256
    assert isinstance(sim, embedding.EmbeddingAdapter)


def test_real_adapter_not_configured() -> None:
    real = embedding.UnconfiguredEmbeddingAdapter()
    assert real.status == embedding.STATUS_NOT_CONFIGURED == "TIDAK_DIKONFIGURASI"
    assert real.is_simulated is False
    assert isinstance(real, embedding.EmbeddingAdapter)
    with pytest.raises(embedding.EmbeddingNotConfigured):
        real.embed(["kopi"])


def test_adapter_lookup_by_model_name() -> None:
    assert isinstance(embedding.adapter_for("simulasi-hash-v1"), embedding.SimulatedHashEmbedding)
    assert isinstance(embedding.adapter_for("model-lain"), embedding.UnconfiguredEmbeddingAdapter)
