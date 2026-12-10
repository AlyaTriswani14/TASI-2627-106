"""Uji unit modul prompt eksperimen (fitur 003 T091; R13, US5 #3)."""

import hashlib

import pytest

from app.services.standardization import masking, prompts


def test_list_and_load_official_prompts() -> None:
    items = prompts.list_prompts()
    files = {p.file: p for p in items}
    assert {"kbli-b1-v0.txt", "kbli-p1-v0.txt"} <= set(files)
    assert files["kbli-b1-v0.txt"].conditions == ["B1"]
    assert files["kbli-p1-v0.txt"].conditions == ["P1", "P2a", "P2b"]
    expected_sha = hashlib.sha256(files["kbli-p1-v0.txt"].content.encode("utf-8")).hexdigest()
    assert files["kbli-p1-v0.txt"].sha256 == expected_sha


def test_sha256_changes_if_one_character_differs(tmp_path, monkeypatch) -> None:
    p1 = tmp_path / "kbli-p1-v0.txt"
    p1.write_text("versi awal pengembangan\n{{data_usaha}}", encoding="utf-8")
    monkeypatch.setattr(prompts, "PROMPTS_DIR", tmp_path)
    t1 = prompts.load_prompt("kbli-p1-v0.txt")

    p1.write_text("versi awal pengembangan!\n{{data_usaha}}", encoding="utf-8")
    t2 = prompts.load_prompt("kbli-p1-v0.txt")
    assert t1.sha256 != t2.sha256
    assert t2.content.startswith("versi awal pengembangan!")


@pytest.mark.parametrize(
    "bad_name",
    ["../secret.txt", "sub/a.txt", "sub\\a.txt", "foo..bar.txt", "/etc/passwd", "nonexistent.txt"],
)
def test_files_outside_prompts_dir_rejected(bad_name: str) -> None:
    with pytest.raises(prompts.PromptError):
        prompts.load_prompt(bad_name)


def test_render_prompt_places_slots_by_condition() -> None:
    tmpl = prompts.load_prompt("kbli-p1-v0.txt")
    masked = masking.build_payload(
        business_type="jual keripik",
        product_description="kemasan 250g",
        district_name="Kecamatan A",
    )
    rendered_p1 = prompts.render_prompt(
        tmpl,
        condition="P1",
        masked_payload=masked,
        candidates=[{"rank": 1, "code": "10794", "title": "Industri Makanan Lainnya"}],
        glossary_entries=[{"istilah": "tes", "padanan": "padanan"}],
        fewshot_examples=[{"jenis_usaha": "contoh_p2b_saja", "label_kelompok": "10794"}],
    )
    assert "10794" in rendered_p1
    assert "padanan" not in rendered_p1  # glosarium tidak masuk P1
    assert "contoh_p2b_saja" not in rendered_p1  # contoh P2b tidak masuk P1

    rendered_p2a = prompts.render_prompt(
        tmpl,
        condition="P2a",
        masked_payload=masked,
        candidates=[{"rank": 1, "code": "10794", "title": "Industri Makanan Lainnya"}],
        glossary_entries=[{"istilah": "istilah-uji-1", "padanan": "padanan sintetis 1"}],
    )
    assert "istilah-uji-1" in rendered_p2a
    assert "padanan sintetis 1" in rendered_p2a
