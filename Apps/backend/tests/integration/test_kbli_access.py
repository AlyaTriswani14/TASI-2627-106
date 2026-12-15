"""Matriks akses referensi KBLI (fitur 003 T050; kontrak §4; FR-007; Prinsip II; US2 #8; KT-179).

Publik tanpa sesi maupun semua peran yang masuk boleh membaca kamus, termasuk operator tanpa
penugasan desa, dan isinya identik karena kamus tidak memuat data usaha. Endpoint usaha dan
benchmark tetap mewajibkan sesi (`401`).
"""

import pytest

from app.services.standardization import kbli_ingest
from tests.conftest import World

URLS = (
    "/api/reference/kbli/version",
    "/api/reference/kbli/categories",
    "/api/reference/kbli?q=keripik&level=KELOMPOK",
    "/api/reference/kbli?q=107",
    "/api/reference/kbli/10794",
    "/api/reference/kbli/C",
)
ROLES = ("operator_a", "operator_b", "operator_tanpa_desa", "staf", "pimpinan")
BUSINESS_KEYS = {"business", "businesses", "business_name", "village", "village_code", "nik",
                 "owner_name", "district", "phone", "nib"}


@pytest.fixture
def kbli_world(world: World) -> World:
    kbli_ingest.ingest_file(world.session, kbli_ingest.OFFICIAL_FILE)
    world.session.commit()
    return world


def _keys(value) -> set[str]:
    found: set[str] = set()
    if isinstance(value, dict):
        for key, inner in value.items():
            found.add(key.lower())
            found |= _keys(inner)
    elif isinstance(value, list):
        for inner in value:
            found |= _keys(inner)
    return found


def test_without_session_200_and_no_business_keys(kbli_world: World, as_user) -> None:
    anon = as_user(None)
    operator_client = as_user(kbli_world.users.operator_a)
    for url in URLS:
        response = anon.get(url)
        assert response.status_code == 200, (url, response.text)
        body = response.json()
        assert not (_keys(body) & BUSINESS_KEYS), url
        assert body == operator_client.get(url).json(), url

    assert anon.get("/api/businesses").status_code == 401


def test_all_roles_200_and_no_business_keys(kbli_world: World, as_user) -> None:
    for who in ROLES:
        client = as_user(getattr(kbli_world.users, who))
        for url in URLS:
            response = client.get(url)
            assert response.status_code == 200, (who, url, response.text)
            assert not (_keys(response.json()) & BUSINESS_KEYS), (who, url)


def test_operators_of_different_villages_get_identical_responses(
    kbli_world: World, as_user
) -> None:
    a = as_user(kbli_world.users.operator_a)
    b = as_user(kbli_world.users.operator_b)
    nobody = as_user(kbli_world.users.operator_tanpa_desa)
    for url in URLS:
        body_a = a.get(url).json()
        assert b.get(url).json() == body_a, url
        assert nobody.get(url).json() == body_a, url


def test_leader_still_denied_businesses(kbli_world: World, as_user) -> None:
    response = as_user(kbli_world.users.pimpinan).get("/api/businesses")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ACCESS_DENIED"
