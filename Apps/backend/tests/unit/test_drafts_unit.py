"""Uji unit logika draf: pemisahan identitas, label bawaan, batas 64 KB, koersi peringatan."""

import pytest

from app.schemas.errors import AppError
from app.services.drafts import (
    DEFAULT_LABEL,
    MAX_DRAFT_BYTES,
    _coerce_for_validation,
    _reject_invalid_region,
    check_size,
    draft_label,
    split_payload,
)


def test_split_payload_separates_identity_from_business() -> None:
    raw = {
        "owner_name": "Pengusaha A",
        "nik": "0999010101900001",
        "phone": "0800123",
        "address": "Jalan A",
        "business_name": "Usaha A",
        "capital_idr": "2500000",
    }
    business, identity = split_payload(raw)
    assert set(identity) == {"owner_name", "nik", "phone", "address"}
    assert set(business) == {"business_name", "capital_idr"}


def test_draft_label_uses_business_name_or_fallback() -> None:
    assert draft_label({"business_name": "  Tenun Toba  "}) == "Tenun Toba"
    assert draft_label({"business_name": ""}) == DEFAULT_LABEL
    assert draft_label({"business_name": "   "}) == DEFAULT_LABEL
    assert draft_label({}) == DEFAULT_LABEL


def test_check_size_enforces_64kb_limit() -> None:
    check_size({"main_product_description": "a" * 1000})
    with pytest.raises(AppError) as err:
        check_size({"main_product_description": "a" * (MAX_DRAFT_BYTES + 1)})
    assert err.value.code == "VALIDATION_ERROR"


def test_coerce_for_validation_handles_form_strings() -> None:
    coerced = _coerce_for_validation(
        {
            "capital_idr": "2500000",
            "years_operating": "",
            "has_nib": "ya",
            "has_pirt": "tidak",
            "has_halal": "",
            "annual_sales_band": "",
        },
        default_district="99.99.01",
        default_village="99.99.01.2001",
    )
    assert coerced["capital_idr"] == 2_500_000
    assert coerced["years_operating"] is None
    assert coerced["has_nib"] is True
    assert coerced["has_pirt"] is False
    assert coerced["has_halal"] is None
    assert coerced["annual_sales_band"] is None

    invalid = _coerce_for_validation(
        {"capital_idr": "2,5 jt"},
        default_district="99.99.01",
        default_village="99.99.01.2001",
    )
    assert invalid["capital_idr"] == "2,5 jt"


def test_reject_invalid_region_checks_assignment() -> None:
    districts = frozenset({"99.99.01", "99.99.02"})
    villages = {"99.99.01.2001": "99.99.01", "99.99.01.2002": "99.99.01"}
    _reject_invalid_region(
        {"district_code": "99.99.01", "village_code": "99.99.01.2001"},
        assigned_village="99.99.01.2001",
        districts=districts,
        villages=villages,
    )
    with pytest.raises(AppError):
        _reject_invalid_region(
            {"district_code": "99.99.01", "village_code": "99.99.01.2002"},
            assigned_village="99.99.01.2001",
            districts=districts,
            villages=villages,
        )
