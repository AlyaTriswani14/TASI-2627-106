"""Referensi wilayah (T037; contracts/api.md §3.3, FR-013, research R13)."""

import pytest

from tests.conftest import DISTRICT_1, DISTRICT_2, VILLAGE_A, VILLAGE_A2, World

VERSION = {"version_label": "uji-contoh", "source": "Referensi wilayah sintetis (uji)",
           "is_example": True}


@pytest.mark.parametrize("actor", ["operator_a", "staf", "pimpinan"])
def test_districts_for_all_roles(world: World, as_user, actor: str) -> None:
    response = as_user(getattr(world.users, actor)).get("/api/reference/districts")
    assert response.status_code == 200
    assert response.json() == {
        "version": VERSION,
        "items": [
            {"code": DISTRICT_1, "name": "Kecamatan Uji Satu"},
            {"code": DISTRICT_2, "name": "Kecamatan Uji Dua"},
        ],
    }


@pytest.mark.parametrize("actor", ["operator_a", "staf", "pimpinan"])
def test_villages_by_district(world: World, as_user, actor: str) -> None:
    response = as_user(getattr(world.users, actor)).get(
        "/api/reference/villages", params={"district_code": DISTRICT_1}
    )
    assert response.status_code == 200
    assert response.json() == {
        "version": VERSION,
        "items": [
            {"code": VILLAGE_A, "name": "Desa Uji A", "district_code": DISTRICT_1},
            {"code": VILLAGE_A2, "name": "Desa Uji A2", "district_code": DISTRICT_1},
        ],
    }


@pytest.mark.parametrize("params", [{"district_code": "99.99.77"}, {"district_code": "x"}, {}])
def test_villages_unknown_or_missing_district_422(world: World, as_user, params: dict) -> None:
    response = as_user(world.users.staf).get("/api/reference/villages", params=params)
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert [f["field"] for f in error["fields"]] == ["district_code"]


@pytest.mark.parametrize(
    "path", ["/api/reference/districts", f"/api/reference/villages?district_code={DISTRICT_1}"]
)
def test_reference_requires_session(world: World, as_user, path: str) -> None:
    response = as_user(None).get(path)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


# --- Pilihan formulir (T053; FR-010, FR-015, KT-13, KT-14) -----------------------------------


@pytest.mark.parametrize("actor", ["operator_a", "staf"])
def test_form_options_for_operator_and_staff(world: World, as_user, actor: str) -> None:
    response = as_user(getattr(world.users, actor)).get("/api/reference/form-options")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "contoh, menunggu konfirmasi dinas"
    assert body["required_status"] == "aturan sementara, menunggu keputusan dinas"
    assert body["required_submit_fields"] == [
        "owner_name", "district_code", "village_code", "business_type_raw", "capital_idr", "nik",
    ]
    for key in ("annual_sales_bands", "marketing_channels", "training_history"):
        assert body[key] and all(set(item) == {"code", "label"} for item in body[key])
    assert [s["code"] for s in body["operational_statuses"]] == ["AKTIF", "BERHENTI", "PINDAH"]
    # Daftar tertutup dari data-model.md, bukan konfigurasi bebas.
    assert [r["code"] for r in body["change_reasons"]] == ["KOREKSI_ISIAN", "PEMUTAKHIRAN_USAHA"]
    assert [r["code"] for r in body["status_change_reasons"]] == [
        "KOREKSI_STATUS", "PERUBAHAN_KEADAAN_USAHA",
    ]
    assert all(r["label"] for r in body["change_reasons"] + body["status_change_reasons"])


def test_form_options_required_fields_follow_settings(
    world: World, as_user, monkeypatch
) -> None:
    from app.settings import get_settings

    monkeypatch.setattr(get_settings(), "REQUIRED_SUBMIT_FIELDS", ["owner_name", "phone"])
    body = as_user(world.users.operator_a).get("/api/reference/form-options").json()
    assert body["required_submit_fields"] == ["owner_name", "phone"]


@pytest.mark.parametrize(
    ("actor", "status"), [("pimpinan", 403), ("operator_tanpa_desa", 403), (None, 401)]
)
def test_form_options_denied(world: World, as_user, actor, status: int) -> None:
    user = getattr(world.users, actor) if actor else None
    assert as_user(user).get("/api/reference/form-options").status_code == status
