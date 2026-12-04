"""Perbandingan skema OpenAPI (`/api/openapi.json`) dengan contracts/api.md (T099, KT-47)."""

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
}


def test_openapi_paths_and_responses_match_contract() -> None:
    spec = app.openapi()
    actual: dict[tuple[str, str], set[str]] = {}
    for path, methods in spec["paths"].items():
        for method, op in methods.items():
            actual[(method.lower(), path)] = set(op["responses"].keys())

    assert actual == EXPECTED_CONTRACT_RESPONSES
    assert "ErrorEnvelope" in spec["components"]["schemas"]
