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
